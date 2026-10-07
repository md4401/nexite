"""Deterministic Portuguese sales/support replies; no provider or I/O access."""
from __future__ import annotations

import re
import unicodedata


_STOP_PHRASES = {
    "parar", "pare", "sair", "cancelar", "stop", "unsubscribe",
    "nao quero receber mensagens", "nao quero mais mensagens",
    "nao me mande mensagens", "nao me envie mensagens",
    "pare de me enviar mensagens", "cancele minhas mensagens",
}


def _normalize(text: object) -> str:
    value = unicodedata.normalize("NFKD", str(text or "").casefold())
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


def classify(text: str) -> str:
    """Map a message to a fixed intent; opt-out phrases must match exactly."""
    message = _normalize(text)
    if message in _STOP_PHRASES:
        return "stop"
    if any(term in message for term in ("humano", "atendente", "pessoa", "falar com alguem", "reclamacao", "reclamar", "reembolso", "estorno", "devolver dinheiro")):
        return "human"
    if any(term in message for term in ("pagamento", "paguei", "pagar", "pix", "cartao", "cobranca", "boleto")):
        return "payment"
    if any(term in message for term in ("entrega", "publicado", "publicacao", "site pronto", "site no ar", "esta no ar", "receber o site", "link do site", "meu site")):
        return "delivery"
    if any(term in message for term in ("aprovar", "aprovacao", "aprovo", "aprovar o site", "link privado")):
        return "approval"
    if any(term in message for term in ("alterar", "mudar", "trocar", "corrigir", "ajustar", "mudanca", "alteracao", "cor", "texto", "foto", "logo")):
        return "changes"
    if any(term in message for term in ("dominio", "endereco do site", "url do site", "hospedagem", "dns")):
        return "domain"
    if any(term in message for term in ("manutencao", "mensalidade", "mensal", "recorrente", "suporte mensal")):
        return "maintenance"
    if any(term in message for term in ("preco", "valor", "quanto custa", "quanto fica", "orcamento", "investimento")):
        return "price"
    return "unknown"


def _value(context: dict, key: str) -> str:
    value = context.get(key)
    if value is None:
        return ""
    return str(value).strip()


def answer(text: str, context: dict) -> dict:
    """Return a factual response from supplied order/lead context only."""
    context = context if isinstance(context, dict) else {}
    intent = classify(text)
    name = _value(context, "name")
    greeting = f"{name}, " if name else ""
    price = _value(context, "price")
    monthly = _value(context, "monthly")
    preview_url = _value(context, "preview_url")
    portal_url = _value(context, "portal_url")
    checkout_url = _value(context, "checkout_url")
    site_url = _value(context, "site_url")
    status = _value(context, "status").casefold()
    prefix = "Sou o assistente automático da Nexite. "
    handoff = False

    if intent == "stop":
        response = "Entendi. Seu pedido para parar as mensagens foi registrado."
    elif intent == "human":
        response = greeting + "vou encaminhar sua solicitação para atendimento humano."
        handoff = True
    elif intent == "price":
        parts = []
        if price:
            parts.append(f"A implantação informada para esta proposta é R$ {price}.")
        if monthly:
            parts.append(f"A manutenção proposta é R$ {monthly} por mês; a cobrança recorrente ainda não está ativada.")
        if preview_url:
            parts.append(f"Você pode conferir a demonstração aqui: {preview_url}")
        response = " ".join(parts) if parts else "Não tenho um valor confirmado nesta proposta. Posso encaminhar a dúvida para a equipe."
        handoff = not bool(parts)
    elif intent == "domain":
        response = "O domínio e a configuração de hospedagem ainda precisam ser confirmados com a equipe. Vou encaminhar essa dúvida."
        handoff = True
    elif intent == "maintenance":
        response = (f"A manutenção proposta é R$ {monthly} por mês; a cobrança recorrente ainda não está ativada."
                    if monthly else "A cobrança de manutenção recorrente ainda não está ativada. A equipe pode confirmar os detalhes da proposta.")
        handoff = not bool(monthly)
    elif intent == "changes":
        response = "Vou encaminhar seu pedido de alteração para a equipe conferir a demonstração e combinar os ajustes."
        handoff = True
    elif intent == "approval":
        if portal_url:
            response = f"A aprovação da versão atual pode ser feita pelo seu link privado: {portal_url}"
        else:
            response = "A aprovação deve ser feita pelo link privado enviado para você. Se não o encontrar, posso encaminhar a solicitação à equipe."
            handoff = True
    elif intent == "payment":
        if status in ("paid", "published"):
            response = "O pagamento consta como confirmado no pedido."
            if status == "published" and site_url:
                response += f" Seu site está disponível aqui: {site_url}"
        elif checkout_url:
            response = f"Ainda não consta confirmação do pagamento. Se desejar concluir, use o link seguro: {checkout_url}"
        else:
            response = "Não consigo confirmar o recebimento do pagamento com os dados disponíveis. Vou encaminhar para conferência pela equipe."
            handoff = True
    elif intent == "delivery":
        if site_url and status == "published":
            response = f"Seu site publicado está disponível aqui: {site_url}"
        elif status == "paid":
            response = "O pagamento está confirmado e a entrega ainda está sendo preparada. A equipe pode informar o andamento."
            handoff = True
        else:
            response = "Não há um endereço de site publicado confirmado neste pedido. Vou encaminhar a consulta à equipe."
            handoff = True
    else:
        response = "Posso ajudar com preço, demonstração ou pagamento. Se preferir, encaminho sua mensagem para uma pessoa da equipe."

    return {"intent": intent, "text": prefix + response, "handoff": handoff}
