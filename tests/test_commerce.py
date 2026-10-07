"""Commerce workflow tests use an isolated server database and mocked providers."""
import hashlib
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import commerce
import server


class CommerceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "commerce.sqlite3"
        self.db_path_patch = patch.object(server, "DB_PATH", self.db_path)
        self.db_path_patch.start()
        server.init_db()
        self.service = commerce.CommerceService(
            server.connect, server.get_lead, server.new_lead, server.store_lead,
            server.event, server.settings, server.make_preview, server.preview_current,
        )
        self.service.init()
        self.addCleanup(self.db_path_patch.stop)
        self.addCleanup(self.temp.cleanup)
        self.settings({"price": 497, "monthly": 79})

    def settings(self, values):
        with server.connect() as db:
            current = server.settings(db)
            current.update(values)
            db.execute("UPDATE settings SET data=? WHERE id=1", (json.dumps(current),))

    def make_lead(self, name="Barbearia Horizonte", with_facts=True):
        with server.connect() as db:
            lead = server.new_lead(db, {"name": name, "city": "Osasco", "segment": "Barbearias", "phone": "11987654321"})
            if with_facts:
                lead["website_state"] = "not_found"
                lead["research_evidence"] = "Pesquisa manual do site oficial concluída."
                lead["facts"] = [
                    {"id": "f-name", "field": "name", "value": name, "source": "Cadastro oficial validado", "verified": True},
                    {"id": "f-address", "field": "address", "value": "Rua das Flores, 123, Osasco", "source": "Cadastro oficial validado", "verified": True},
                    {"id": "f-service", "field": "services", "value": "Corte masculino", "source": "Cadastro oficial validado", "verified": True},
                ]
                lead["consent"] = {"allowed": False, "at": None, "evidence": ""}
                server.store_lead(db, lead)
            return lead

    def get_task(self, task_id):
        with server.connect() as db:
            row = db.execute("SELECT * FROM commerce_tasks WHERE id=?", (task_id,)).fetchone()
            return dict(row) if row else None

    def lead(self, lead_id):
        with server.connect() as db:
            return server.get_lead(db, lead_id)

    def create_verified_portal(self, lead):
        portal = self.service.portal(lead["id"])
        token = portal["path"].rsplit("/", 1)[-1]
        self.service.inbound({"id": "wamid-verify", "from": "5511987654321", "type": "text", "text": {"body": "VITRINE " + token}})
        return token

    def clear_tasks(self, lead_id):
        with server.connect() as db:
            db.execute("UPDATE commerce_tasks SET status='cancelled' WHERE lead_id=? AND status IN ('queued','blocked')", (lead_id,))

    def activate_live(self):
        self.service.update_config({"enabled": True, "offer_approved": True, "public_base": "https://shop.example.test"})

    def enqueue_reply(self, lead_id, message_id, text):
        lead = self.lead(lead_id)
        with server.connect() as db:
            db.execute('INSERT INTO commerce_messages VALUES(?,?,?,?,?)',
                       (message_id, lead_id, 'in', commerce.now(), json.dumps({'text': text})))
            lead['last_inbound_at'] = commerce.now()
            server.store_lead(db, lead)
            return self.service.enqueue(db, lead, 'reply', message_id)

    def create_order(self, lead, status="awaiting_payment"):
        self.service.update_config({"offer_approved": True})
        with server.connect() as db:
            current = server.get_lead(db, lead["id"])
            if not server.preview_current(current):
                server.make_preview(db, current)
            current["approval"] = {"person": "Ana", "content_version": current["content_version"], "evidence": "Portal privado", "at": commerce.now()}
            server.store_lead(db, current)
            order = self.service.new_order(db, current)
            order["status"] = status
            self.service.save_order(db, order)
        return order

    def test_queue_is_idempotent_and_worker_stays_paused_until_enabled(self):
        lead = self.make_lead()
        first = self.service.queue(lead["id"])
        second = self.service.queue(lead["id"])
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(first["task_key"], second["task_key"])
        self.assertFalse(self.service.run_once())
        self.assertEqual(self.get_task(first["id"])["status"], "queued")

    def test_qualification_block_keeps_unverified_lead_out_of_preview(self):
        lead = self.make_lead(with_facts=False)
        task = self.service.queue(lead["id"])
        self.service.update_config({"enabled": True})
        self.assertTrue(self.service.run_once())
        self.assertEqual(self.get_task(task["id"])["status"], "blocked")
        self.assertIsNone(self.lead(lead["id"])["preview"])

    def test_portal_token_hash_and_expiry(self):
        lead = self.make_lead()
        portal = self.service.portal(lead["id"])
        token = portal["path"].rsplit("/", 1)[-1]
        self.assertGreaterEqual(len(token), 32)
        self.assertNotEqual(hashlib.sha256(token.encode()).hexdigest(), token)
        with server.connect() as db:
            stored = db.execute("SELECT token_hash FROM commerce_portals").fetchone()[0]
            self.assertEqual(stored, hashlib.sha256(token.encode()).hexdigest())
            db.execute("UPDATE commerce_portals SET expires_at='2000-01-01T00:00:00+00:00'")
            with self.assertRaisesRegex(ValueError, "Link inválido"):
                self.service.customer(db, token)

    def test_public_intake_facts_stay_pending_until_matching_inbound(self):
        result = self.service.intake({
            "name": "Barbearia do Bairro", "person": "Carlos", "phone": "11987654321",
            "address": "Rua das Palmeiras, 51, Osasco", "services": "Corte", "consent": True, "no_site": True,
        })
        token = result["path"].rsplit("/", 1)[-1]
        with server.connect() as db:
            row = db.execute("SELECT lead_id FROM commerce_portals").fetchone()
            lead_id = row[0]
            lead = server.get_lead(db, lead_id)
            self.assertTrue(lead["facts"])
            self.assertTrue(all(fact["verified"] is False for fact in lead["facts"]))
        with self.assertRaisesRegex(ValueError, "não corresponde"):
            self.service.inbound({"id": "wamid-wrong", "from": "5511999999999", "type": "text", "text": {"body": "VITRINE " + token}})
        lead = self.lead(lead_id)
        self.assertTrue(all(fact["verified"] is False for fact in lead["facts"]))
        self.service.inbound({"id": "wamid-right", "from": "5511987654321", "type": "text", "text": {"body": "NEXITE " + token}})
        lead = self.lead(lead_id)
        self.assertTrue(all(fact["verified"] is True for fact in lead["facts"]))
        self.assertEqual(lead["consent"]["source"], "verified_whatsapp_inbound")

    def test_stop_message_revokes_consent(self):
        lead = self.make_lead()
        self.create_verified_portal(lead)
        self.service.inbound({"id": "wamid-stop", "from": "5511987654321", "type": "text", "text": {"body": "PARAR"}})
        self.assertFalse(self.lead(lead["id"])["consent"]["allowed"])

    def test_approval_requires_current_version_and_preserves_order_snapshot(self):
        lead = self.make_lead()
        token = self.create_verified_portal(lead)
        with server.connect() as db:
            current = server.get_lead(db, lead["id"])
            server.make_preview(db, current)
            server.store_lead(db, current)
        with self.assertRaisesRegex(ValueError, "versão atual"):
            self.service.approve(token, {"version": lead["content_version"] - 1, "approved": True, "person": "Ana"})
        current = self.lead(lead["id"])
        with self.assertRaisesRegex(ValueError, "oferta mudou"):
            self.service.approve(token, {"version": current["content_version"], "approved": True,
                                         "person": "Ana", "price": "1.00", "monthly": "79.00"})
        self.service.approve(token, {"version": current["content_version"], "approved": True,
                                     "person": "Ana", "price": "497.00", "monthly": "79.00"})
        self.service.update_config({"offer_approved": True})
        with server.connect() as db:
            order = self.service.new_order(db, server.get_lead(db, lead["id"]))
        self.settings({"price": 999, "monthly": 149})
        with server.connect() as db:
            again = self.service.new_order(db, server.get_lead(db, lead["id"]))
        self.assertEqual(order["id"], again["id"])
        self.assertEqual(order["price"], "497.00")
        self.assertEqual(order["monthly"], "79.00")

    def test_tampered_amount_or_collector_is_rejected(self):
        lead = self.make_lead()
        order = self.create_order(lead)
        env = {"VITRINE_LIVE": "1", "VITRINE_MP_COLLECTOR_ID": "collector-123"}
        base = {"id": "pay-1", "status": "approved", "status_detail": "accredited",
                "external_reference": order["id"], "transaction_amount": "497.00", "currency_id": "BRL",
                "collector_id": "collector-123", "date_last_updated": "2026-10-06T12:00:00Z"}
        for changed in (dict(base, transaction_amount="1.00"), dict(base, collector_id="other-merchant")):
            with patch.dict(os.environ, env, clear=True), patch.object(commerce.providers, "get_payment", return_value=changed):
                with self.assertRaises(ValueError):
                    self.service.payment("pay-1")
            with server.connect() as db:
                current = json.loads(db.execute("SELECT data FROM commerce_orders WHERE id=?", (order["id"],)).fetchone()[0])
            self.assertEqual(current["status"], "awaiting_payment")

    def test_paid_published_order_never_regresses_on_later_approved_event(self):
        lead = self.make_lead()
        order = self.create_order(lead, status="published")
        order.update(site_html="<h1>Publicado</h1>", site_token="opaque-token", payment_id="pay-2")
        with server.connect() as db:
            self.service.save_order(db, order)
        payment = {"id": "pay-2", "status": "approved", "status_detail": "accredited",
                   "external_reference": order["id"], "transaction_amount": "497.00", "currency_id": "BRL",
                   "collector_id": "collector-123", "date_last_updated": "2026-10-06T13:00:00Z"}
        with patch.dict(os.environ, {"VITRINE_LIVE": "1", "VITRINE_MP_COLLECTOR_ID": "collector-123"}, clear=True), \
             patch.object(commerce.providers, "get_payment", return_value=payment):
            result = self.service.payment("pay-2")
        self.assertEqual(result, {"ok": True})
        with patch.dict(os.environ, {"VITRINE_LIVE": "1", "VITRINE_MP_COLLECTOR_ID": "collector-123"}, clear=True), \
             patch.object(commerce.providers, "get_payment", return_value=payment):
            duplicate = self.service.payment("pay-2")
        self.assertEqual(duplicate, {"duplicate": True})
        with server.connect() as db:
            current = json.loads(db.execute("SELECT data FROM commerce_orders WHERE id=?", (order["id"],)).fetchone()[0])
        self.assertEqual(current["status"], "published")
        self.assertEqual(current["site_html"], "<h1>Publicado</h1>")

    def test_publish_task_requires_paid_order(self):
        lead = self.make_lead()
        order = self.create_order(lead, status="awaiting_payment")
        with server.connect() as db:
            task = self.service.enqueue(db, server.get_lead(db, lead["id"]), "publish", order["id"])
        self.service.update_config({"enabled": True})
        self.assertTrue(self.service.run_once())
        self.assertEqual(self.get_task(task["id"])["status"], "blocked")
        with server.connect() as db:
            current = json.loads(db.execute("SELECT data FROM commerce_orders WHERE id=?", (order["id"],)).fetchone()[0])
        self.assertEqual(current["status"], "awaiting_payment")

    def test_portal_correction_before_order_invalidates_previous_approval_and_preview(self):
        lead = self.make_lead()
        token = self.create_verified_portal(lead)
        self.clear_tasks(lead["id"])
        with server.connect() as db:
            current = server.get_lead(db, lead["id"])
            server.make_preview(db, current)
            current['approval'] = {'person': 'Ana', 'content_version': current['content_version']}
            server.store_lead(db, current)
        result = self.service.correct(token, {
            'version': current['content_version'], 'address': 'Avenida Nova, 45, Osasco',
            'services': 'Corte atualizado\nBarba', 'hours': 'Segunda a sábado',
        })
        self.assertEqual(result, {'ok': True, 'review_required': False})
        updated = self.lead(lead['id'])
        self.assertIsNone(updated['approval'])
        self.assertIsNone(updated['proposal'])
        self.assertFalse(server.preview_current(updated))
        self.assertEqual(updated['content_version'], current['content_version'] + 1)
        self.assertTrue(any(f['field'] == 'address' and f['value'] == 'Avenida Nova, 45, Osasco' and f['verified'] for f in updated['facts']))
        with server.connect() as db:
            task = db.execute("SELECT * FROM commerce_tasks WHERE lead_id=? AND kind='prepare' AND status='queued'", (lead['id'],)).fetchone()
        self.assertIsNotNone(task)
        self.assertTrue(task['task_key'].startswith(f"{lead['id']}:prepare:{updated['content_version']}:") )

    def test_portal_correction_after_order_records_exception_without_changing_facts(self):
        lead = self.make_lead()
        token = self.create_verified_portal(lead)
        order = self.create_order(lead)
        original = self.lead(lead['id'])['facts']
        result = self.service.correct(token, {
            'version': lead['content_version'], 'address': 'Avenida Nova, 45, Osasco', 'services': 'Corte',
        })
        self.assertEqual(result, {'ok': True, 'review_required': True})
        updated = self.lead(lead['id'])
        self.assertEqual(updated['facts'], original)
        self.assertEqual(updated['content_version'], lead['content_version'])
        with server.connect() as db:
            exception = db.execute("SELECT reason FROM commerce_exceptions WHERE lead_id=? AND status='open'", (lead['id'],)).fetchone()
            persisted_order = json.loads(db.execute("SELECT data FROM commerce_orders WHERE id=?", (order['id'],)).fetchone()[0])
        self.assertIn('Correção solicitada após criação do pedido', exception['reason'])
        self.assertEqual(persisted_order['status'], 'awaiting_payment')

    def test_archived_or_individually_paused_work_never_calls_provider(self):
        self.activate_live()
        archived = self.make_lead('Barbearia Arquivada')
        with server.connect() as db:
            lead = server.get_lead(db, archived['id'])
            lead['archived'] = True
            server.store_lead(db, lead)
            archived_task = self.service.enqueue(db, lead, 'checkout')
        paused = self.make_lead('Barbearia Pausada')
        self.create_verified_portal(paused)
        self.clear_tasks(paused['id'])
        with server.connect() as db:
            lead = server.get_lead(db, paused['id'])
            lead['automation_paused'] = True
            server.store_lead(db, lead)
        paused_task = self.enqueue_reply(paused['id'], 'wamid-paused', 'Qual o preço?')
        with patch.dict(os.environ, {'VITRINE_LIVE': '1'}, clear=True), \
             patch.object(self.service.providers, 'create_checkout') as checkout, \
             patch.object(self.service.providers, 'send_whatsapp') as send:
            self.assertTrue(self.service.run_once())
            self.assertTrue(self.service.run_once())
        checkout.assert_not_called()
        send.assert_not_called()
        self.assertEqual(self.get_task(archived_task['id'])['status'], 'blocked')
        self.assertEqual(self.get_task(paused_task['id'])['status'], 'blocked')

    def test_human_handoff_reply_is_sent_once_then_persistently_suspended(self):
        lead = self.make_lead()
        self.create_verified_portal(lead)
        self.clear_tasks(lead['id'])
        task = self.enqueue_reply(lead['id'], 'wamid-human-request', 'Quero falar com um atendente')
        self.activate_live()
        with patch.dict(os.environ, {'VITRINE_LIVE': '1'}, clear=True), \
             patch.object(self.service.providers, 'send_whatsapp', return_value={'message_id': 'wamid-human-reply'}) as send:
            self.assertTrue(self.service.run_once())
            self.assertFalse(self.service.run_once())
        send.assert_called_once()
        self.assertEqual(self.get_task(task['id'])['status'], 'done')
        self.assertTrue(self.lead(lead['id'])['human_handoff'])
        with server.connect() as db:
            message = db.execute("SELECT direction,data FROM commerce_messages WHERE id='wamid-human-reply'").fetchone()
            exception = db.execute("SELECT 1 FROM commerce_exceptions WHERE lead_id=? AND status='open'", (lead['id'],)).fetchone()
            self.assertEqual(message['direction'], 'out')
            self.assertEqual(json.loads(message['data'])['intent'], 'human')
            self.assertIsNotNone(exception)
        next_task = self.enqueue_reply(lead['id'], 'wamid-human-later', 'Qual é o preço?')
        with patch.dict(os.environ, {'VITRINE_LIVE': '1'}, clear=True), \
             patch.object(self.service.providers, 'send_whatsapp') as second_send:
            self.assertTrue(self.service.run_once())
        second_send.assert_not_called()
        self.assertEqual(self.get_task(next_task['id'])['status'], 'blocked')

    def test_stale_timestamped_inbound_is_ignored_without_revoking_consent(self):
        lead = self.make_lead()
        self.create_verified_portal(lead)
        before = self.lead(lead['id'])
        result = self.service.inbound({
            'id': 'wamid-stale-stop', 'from': '5511987654321', 'type': 'text',
            'timestamp': str(int(time.time()) - 90000), 'text': {'body': 'PARAR'},
        })
        self.assertTrue(result['ignored'])
        after = self.lead(lead['id'])
        self.assertTrue(after['consent']['allowed'])
        self.assertEqual(after['last_inbound_at'], before['last_inbound_at'])
        with server.connect() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM commerce_messages WHERE id='wamid-stale-stop'").fetchone())

    def test_uncertain_provider_runtime_failure_requires_reconciliation(self):
        lead = self.make_lead()
        self.create_verified_portal(lead)
        self.clear_tasks(lead['id'])
        task = self.enqueue_reply(lead['id'], 'wamid-uncertain', 'Qual o preço?')
        self.activate_live()
        with patch.dict(os.environ, {'VITRINE_LIVE': '1'}, clear=True), \
             patch.object(self.service.providers, 'send_whatsapp', side_effect=RuntimeError('connection reset after send')) as send:
            self.assertTrue(self.service.run_once())
        send.assert_called_once()
        self.assertEqual(self.get_task(task['id'])['status'], 'reconcile')
        with self.assertRaisesRegex(ValueError, 'Apenas tarefas bloqueadas'):
            self.service.retry(task['id'])

    def test_outbound_message_statuses_are_monotonic_and_failure_never_resends(self):
        lead = self.make_lead()
        with server.connect() as db:
            for message_id in ('wamid-status-order', 'wamid-status-failure'):
                db.execute('INSERT INTO commerce_messages VALUES(?,?,?,?,?)',
                           (message_id, lead['id'], 'out', commerce.now(),
                            json.dumps({'kind': 'sales_reply', 'delivery_status': 'sent'})))
        self.assertEqual(self.service.message_status({'id': 'wamid-status-order', 'status': 'delivered'}), {'ok': True})
        self.assertEqual(self.service.message_status({'id': 'wamid-status-order', 'status': 'read'}), {'ok': True})
        self.assertEqual(self.service.message_status({'id': 'wamid-status-order', 'status': 'sent'}), {'duplicate': True})
        self.assertEqual(self.service.message_status({'id': 'wamid-status-order', 'status': 'delivered'}), {'duplicate': True})
        self.assertEqual(self.service.message_status({'id': 'wamid-status-order', 'status': 'read'}), {'duplicate': True})
        self.assertEqual(self.service.message_status({'id': 'wamid-not-found', 'status': 'read'}), {'ignored': True})
        self.assertEqual(self.service.message_status({'id': 'wamid-status-order', 'status': 'queued'}), {'ignored': True})
        with server.connect() as db:
            delivery_data = json.loads(db.execute("SELECT data FROM commerce_messages WHERE id='wamid-status-order'").fetchone()[0])
            before_tasks = db.execute('SELECT COUNT(*) FROM commerce_tasks').fetchone()[0]
        self.assertEqual(delivery_data['delivery_status'], 'read')

        with patch.object(self.service.providers, 'send_whatsapp') as send, \
             patch.object(self.service.providers, 'create_checkout') as checkout:
            self.assertEqual(self.service.message_status({'id': 'wamid-status-failure', 'status': 'failed'}), {'ok': True})
            self.assertEqual(self.service.message_status({'id': 'wamid-status-failure', 'status': 'failed'}), {'duplicate': True})
            self.assertEqual(self.service.message_status({'id': 'wamid-status-failure', 'status': 'sent'}), {'duplicate': True})
        send.assert_not_called()
        checkout.assert_not_called()
        with server.connect() as db:
            failure_data = json.loads(db.execute("SELECT data FROM commerce_messages WHERE id='wamid-status-failure'").fetchone()[0])
            exception = db.execute("SELECT reason FROM commerce_exceptions WHERE lead_id=? AND status='open'", (lead['id'],)).fetchone()
            after_tasks = db.execute('SELECT COUNT(*) FROM commerce_tasks').fetchone()[0]
        self.assertEqual(failure_data['delivery_status'], 'failed')
        self.assertIn('falha na entrega', exception['reason'])
        self.assertEqual(after_tasks, before_tasks)


if __name__ == "__main__":
    unittest.main()
