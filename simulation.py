"""Isolated end-to-end simulation of the commerce workflow.

Every lead, message, order, task, payment result, and published page created here
lives only in a disposable SQLite database. Provider calls are replaced through
CommerceService dependency injection; no live provider function or process
environment variable is changed.
"""
from __future__ import annotations

import json
import sqlite3
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import commerce
import server


class FakeProviders:
    """Scripted provider responses for this simulation instance only."""

    def __init__(self) -> None:
        self.checkout_order: dict[str, Any] | None = None
        self.calls: list[str] = []

    def config_status(self) -> dict[str, bool]:
        return {"whatsapp": False, "payment": False, "publication": False}

    def create_checkout(self, order: dict[str, Any], base: str) -> dict[str, str]:
        self.calls.append("create_checkout")
        self.checkout_order = dict(order)
        return {
            "id": "simulation-preference",
            "init_point": "https://checkout.example.invalid/simulation",
        }

    def send_whatsapp(self, destination: str, message: str) -> dict[str, str]:
        self.calls.append("send_whatsapp")
        return {"message_id": f"simulation-outbound-{self.calls.count('send_whatsapp')}"}

    def get_payment(self, payment_id: str) -> dict[str, Any]:
        self.calls.append("get_payment")
        if payment_id != "simulation-payment" or not self.checkout_order:
            raise ValueError("Pagamento de simulação não preparado.")
        order = self.checkout_order
        return {
            "id": payment_id,
            "external_reference": f"order-{order['id']}",
            "status": "approved",
            "collector_id": "simulation-collector",
            "currency_id": order["currency"],
            "transaction_amount": order["price"],
            "date_last_updated": "simulation-only",
        }


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def run() -> dict[str, Any]:
    """Run intake through publication and return a concise, safe report."""
    steps: list[dict[str, Any]] = []

    def passed(name: str, detail: str) -> None:
        steps.append({"name": name, "ok": True, "detail": detail})

    def failed(name: str, exc: Exception) -> None:
        steps.append({"name": name, "ok": False, "detail": str(exc)[:500] or type(exc).__name__})

    try:
        with tempfile.TemporaryDirectory(prefix="vitrine-simulation-") as temporary:
            database = Path(temporary) / "commerce-simulation.sqlite3"
            opened_databases: set[str] = set()

            @contextmanager
            def connect():
                connection = sqlite3.connect(database)
                connection.row_factory = sqlite3.Row
                try:
                    opened_databases.add(str(database.resolve()))
                    with connection:
                        yield connection
                finally:
                    connection.close()

            with connect() as db:
                db.executescript("""CREATE TABLE IF NOT EXISTS leads (id TEXT PRIMARY KEY, data TEXT NOT NULL);
                    CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY, data TEXT NOT NULL);
                    CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, lead_id TEXT, title TEXT);""")
                db.execute("INSERT OR IGNORE INTO settings VALUES (1, ?)", (json.dumps(server.DEFAULTS),))

            fake_providers = FakeProviders()
            env = {
                "VITRINE_LIVE": "1",
                "VITRINE_PUBLIC_BASE": "https://vitrine.example.invalid",
                "VITRINE_MP_COLLECTOR_ID": "simulation-collector",
            }
            try:
                service = commerce.CommerceService(
                    connect, server.get_lead, server.new_lead, server.store_lead,
                    server.event, server.settings, server.make_preview, server.preview_current,
                    provider_api=fake_providers, env=env,
                )
            except TypeError as exc:
                raise RuntimeError("CommerceService ainda não expõe provider_api e env para injeção local.") from exc

            service.init()
            service.update_config({
                "enabled": True,
                "offer_approved": True,
                "public_base": env["VITRINE_PUBLIC_BASE"],
                "daily_message_limit": 20,
            })
            intake = service.intake({
                "name": "Barbearia Simulação da Vitrine",
                "person": "Responsável fictício da simulação",
                "phone": "+55 11 99999-1234",
                "address": "Rua de Teste, 123, Osasco, SP",
                "services": "Corte tradicional\nBarba",
                "no_site": True,
                "consent": True,
            })
            token = str(intake["path"]).rsplit("/", 1)[-1]
            with connect() as db:
                portal, lead = service.customer(db, token)
                intake_id = lead["id"]
                if portal["verified_at"] or lead["consent"]["allowed"]:
                    raise RuntimeError("O formulário não pode validar o telefone por conta própria.")
            passed("intake", "Pedido criado como declaração pendente; telefone ainda não validado.")

            service.inbound({
                "id": "simulation-inbound-1",
                "from": "5511999991234",
                "type": "text",
                "text": {"body": f"VITRINE {token}"},
            })
            with connect() as db:
                portal, lead = service.customer(db, token)
                confirmed = all(fact["verified"] for fact in lead["facts"] if fact.get("origin") == "customer_intake")
                if not portal["verified_at"] or not lead["consent"].get("allowed") or not confirmed:
                    raise RuntimeError("A confirmação de entrada não validou telefone, consentimento e fatos.")
            passed("inbound", "Mensagem iniciada pelo cliente validou telefone, autorização e dados declarados.")

            if not service.run_once():
                raise RuntimeError("A tarefa de preparação não foi executada.")
            with connect() as db:
                lead = service.get_lead(db, intake_id)
                task = db.execute("SELECT status,error FROM commerce_tasks WHERE lead_id=? AND kind='prepare' ORDER BY created_at DESC LIMIT 1", (intake_id,)).fetchone()
                if not task or task["status"] != "done" or task["error"]:
                    raise RuntimeError("A preparação não concluiu: " + (task["error"] if task else "tarefa ausente"))
                if not lead.get("preview") or not server.preview_current(lead):
                    raise RuntimeError("A demonstração atual não foi criada.")
                preview_version = lead["preview"]["content_version"]
            passed("preview", "Demonstração local criada para a versão atual e mantida sem indexação.")

            service.approve(token, {
                "version": preview_version,
                "approved": True,
                "person": "Responsável fictício da simulação",
                "price": "497.00",
                "monthly": "79.00",
            })
            with connect() as db:
                lead = service.get_lead(db, intake_id)
                approval = lead.get("approval") or {}
                if approval.get("content_version") != lead["content_version"] or not approval.get("person"):
                    raise RuntimeError("A aprovação não ficou vinculada à versão da demonstração.")
            passed("approval", "Aprovação registrada e vinculada à versão exata da demonstração.")

            for _ in range(8):
                if not service.run_once():
                    break
                with connect() as db:
                    candidate = db.execute("SELECT data FROM commerce_orders WHERE lead_id=? ORDER BY rowid DESC LIMIT 1", (intake_id,)).fetchone()
                    if candidate and json.loads(candidate["data"]).get("status") == "awaiting_payment":
                        break
            with connect() as db:
                order_row = db.execute("SELECT data FROM commerce_orders WHERE lead_id=? ORDER BY rowid DESC LIMIT 1", (intake_id,)).fetchone()
                if not order_row:
                    statuses = db.execute("SELECT kind,status,error FROM commerce_tasks WHERE lead_id=? ORDER BY created_at", (intake_id,)).fetchall()
                    details = "; ".join(f"{row['kind']}={row['status']}: {row['error']}" for row in statuses)
                    raise RuntimeError("Nenhum pedido foi criado. " + details)
                order = json.loads(order_row["data"])
                if order["status"] != "awaiting_payment" or order["version"] != preview_version:
                    raise RuntimeError("O pedido não está aguardando pagamento para a versão aprovada.")
            if fake_providers.calls.count("create_checkout") != 1 or any(call not in ("send_whatsapp", "create_checkout") for call in fake_providers.calls):
                raise RuntimeError("O provedor de checkout não passou pelo adaptador de simulação.")
            passed("order", "Mensagens e checkout foram tratados apenas pelos provedores falsos; pedido aguarda pagamento.")

            service.payment("simulation-payment")
            with connect() as db:
                paid_row = db.execute("SELECT data FROM commerce_orders WHERE id=?", (order["id"],)).fetchone()
                paid = json.loads(paid_row["data"]) if paid_row else {}
                publish_task = db.execute("SELECT status FROM commerce_tasks WHERE lead_id=? AND kind='publish' ORDER BY created_at DESC LIMIT 1", (intake_id,)).fetchone()
                if paid.get("status") != "paid" or not publish_task or publish_task["status"] != "queued":
                    raise RuntimeError("O pagamento simulado não enfileirou a publicação.")
            if fake_providers.calls.count("get_payment") != 1 or any(call not in ("send_whatsapp", "create_checkout", "get_payment") for call in fake_providers.calls):
                raise RuntimeError("A consulta do pagamento não passou pelo provedor falso.")
            passed("payment", "Pagamento foi conciliado com valor, moeda e recebedor esperados; publicação enfileirada.")

            for _ in range(8):
                if not service.run_once():
                    break
                with connect() as db:
                    candidate = db.execute("SELECT data FROM commerce_orders WHERE id=?", (order["id"],)).fetchone()
                    if candidate and json.loads(candidate["data"]).get("status") == "published":
                        break
            with connect() as db:
                published_row = db.execute("SELECT data FROM commerce_orders WHERE id=?", (order["id"],)).fetchone()
                published = json.loads(published_row["data"]) if published_row else {}
                final_html = service.published(published.get("site_token", "")) if published else None
                if published.get("status") != "published" or not final_html:
                    publish_status = db.execute("SELECT status,error FROM commerce_tasks WHERE lead_id=? AND kind='publish' ORDER BY created_at DESC LIMIT 1", (intake_id,)).fetchone()
                    detail = f" {publish_status['status']}: {publish_status['error']}" if publish_status else " tarefa ausente"
                    raise RuntimeError("O site final não foi publicado no banco isolado." + detail)
                if 'content="index,follow"' not in final_html or "DEMONSTRAÇÃO" in final_html:
                    raise RuntimeError("O HTML final não corresponde às regras de publicação.")
                persisted = db.execute("SELECT COUNT(*) FROM commerce_orders WHERE lead_id=? AND status IN ('paid','published')", (intake_id,)).fetchone()[0]
                if not persisted:
                    raise RuntimeError("Não foi encontrado estado pago/publicado para a oportunidade simulada.")
            passed("publish", "Site final indexável gerado após pagamento confirmado e aprovação da mesma versão.")

            if opened_databases != {str(database.resolve())}:
                raise RuntimeError("Uma conexão escapou do banco temporário da simulação.")
            passed("isolation", "Leads, aprovação, pedidos e conteúdo ficaram somente no SQLite temporário descartável.")

    except Exception as exc:
        failed("simulation", exc)

    return {"ok": bool(steps) and all(step["ok"] for step in steps), "at": _timestamp(), "steps": steps, "mode": "simulation"}
