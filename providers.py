"""Small stdlib adapters for Meta WhatsApp and Mercado Pago.

Callers must gate outbound messages on live-mode, recipient consent, an HTTPS
public base URL, and their own spend/rate budgets. These functions validate
inputs and configuration but do not enforce business authorization.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import time
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen


class ProviderError(RuntimeError):
    """A provider operation failed; messages intentionally contain no secrets."""


_SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_PHONE = re.compile(r"^\+?[1-9][0-9]{7,14}$")
_VERSION = re.compile(r"^v[0-9]+\.[0-9]+$")
_CURRENCY = re.compile(r"^[A-Z]{3}$")
_MP_SIGNATURE_MAX_AGE = 300


def config_status() -> dict[str, bool]:
    """Report whether adapter configuration is present, never exposing values."""
    return {
        "meta_webhook": bool(os.environ.get("META_APP_SECRET", "").strip()),
        "whatsapp": all(
            os.environ.get(key, "").strip()
            for key in (
                "WHATSAPP_ACCESS_TOKEN",
                "WHATSAPP_PHONE_NUMBER_ID",
                "WHATSAPP_API_VERSION",
            )
        ),
        "mercadopago": bool(os.environ.get("MERCADOPAGO_ACCESS_TOKEN", "").strip()),
        "mercadopago_collector": bool(os.environ.get("VITRINE_MP_COLLECTOR_ID", "").strip()),
    }


def verify_meta_signature(raw_body: bytes, header: str, secret: str) -> bool:
    """Check Meta's X-Hub-Signature-256 HMAC over the exact raw request bytes."""
    if not isinstance(raw_body, bytes) or not isinstance(header, str) or not isinstance(secret, str):
        return False
    if not secret or "\r" in header or "\n" in header:
        return False
    match = re.fullmatch(r"sha256=([0-9a-fA-F]{64})", header.strip())
    if not match:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, match.group(1).lower())


def verify_mp_signature(data_id: str, request_id: str, header: str, secret: str) -> bool:
    """Verify Mercado Pago's signed webhook manifest and reject stale timestamps.

    The signed manifest is ``id:{lowercase data id};request-id:{request id};ts:{timestamp};``.
    The accepted timestamp window is five minutes in either direction.
    """
    if not all(isinstance(v, str) for v in (data_id, request_id, header, secret)):
        return False
    if not secret or not _SAFE_ID.fullmatch(data_id) or not request_id or "\r" in request_id or "\n" in request_id:
        return False
    if len(request_id) > 256 or "\r" in header or "\n" in header:
        return False
    fields: dict[str, str] = {}
    for part in header.split(","):
        key, sep, value = part.strip().partition("=")
        if sep and key in ("ts", "v1") and key not in fields:
            fields[key] = value
    ts, signature = fields.get("ts", ""), fields.get("v1", "")
    # Mercado Pago uses epoch milliseconds in current webhook docs; accept the
    # older epoch-seconds form too. Keep the original text for the HMAC below.
    if not re.fullmatch(r"(?:[0-9]{10}|[0-9]{13})", ts) or not re.fullmatch(r"[0-9a-fA-F]{64}", signature):
        return False
    timestamp = int(ts)
    if len(ts) == 13:
        timestamp //= 1000
    if abs(int(time.time()) - timestamp) > _MP_SIGNATURE_MAX_AGE:
        return False
    manifest = f"id:{data_id.lower()};request-id:{request_id};ts:{ts};"
    expected = hmac.new(secret.encode("utf-8"), manifest.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.lower())


def _required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value or "\r" in value or "\n" in value:
        raise ProviderError("Provider is not configured")
    return value


def _json_request(url: str, method: str, payload: dict | None, headers: dict[str, str]) -> dict:
    data = None if payload is None else json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    request = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(request, timeout=15) as response:
            raw = response.read(1_000_001)
        if len(raw) > 1_000_000:
            raise ProviderError("Provider response was invalid")
        result = json.loads(raw.decode("utf-8"))
    except ProviderError:
        raise
    except (HTTPError, URLError, TimeoutError, OSError, UnicodeError, json.JSONDecodeError, ValueError):
        # Avoid including provider exception bodies, URLs, or credentials.
        raise ProviderError("Provider request failed") from None
    if not isinstance(result, dict):
        raise ProviderError("Provider response was invalid")
    return result


def send_whatsapp(phone: str, text: str) -> dict:
    """Send a text message through WhatsApp Cloud API.

    Caller preconditions: verify live mode, recipient consent, budget, and that
    sending this exact message is allowed by WhatsApp's conversation rules.
    Required env: WHATSAPP_ACCESS_TOKEN, WHATSAPP_PHONE_NUMBER_ID,
    WHATSAPP_API_VERSION (for example ``v23.0``).
    """
    if not isinstance(phone, str) or not _PHONE.fullmatch(phone):
        raise ValueError("Invalid recipient phone number")
    if not isinstance(text, str) or not text.strip() or len(text) > 4096 or any(ord(ch) < 32 and ch not in "\n\t\r" for ch in text):
        raise ValueError("Invalid message text")
    token = _required_env("WHATSAPP_ACCESS_TOKEN")
    phone_id = _required_env("WHATSAPP_PHONE_NUMBER_ID")
    version = _required_env("WHATSAPP_API_VERSION")
    if not _SAFE_ID.fullmatch(phone_id) or not _VERSION.fullmatch(version):
        raise ProviderError("Provider configuration is invalid")
    url = f"https://graph.facebook.com/{version}/{quote(phone_id, safe='')}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": phone.lstrip("+"),
        "type": "text",
        "text": {"preview_url": False, "body": text},
    }
    response = _json_request(url, "POST", payload, {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    })
    messages = response.get("messages")
    if not isinstance(messages, list) or not messages or not isinstance(messages[0], dict) or not isinstance(messages[0].get("id"), str):
        raise ProviderError("Provider response was invalid")
    return {"message_id": messages[0]["id"]}


def _https_base(public_base: str) -> str:
    if not isinstance(public_base, str):
        raise ValueError("Public base URL must use HTTPS")
    parsed = urlsplit(public_base)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Public base URL must use HTTPS")
    return public_base.rstrip("/")


def _price(value: object) -> str:
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise ValueError("Order price must be a decimal amount")
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        raise ValueError("Order price must be a decimal amount") from None
    if not amount.is_finite() or amount <= 0 or amount.as_tuple().exponent < -2:
        raise ValueError("Order price must be a positive amount with at most two decimals")
    return format(amount.quantize(Decimal("0.01")), "f")


def create_checkout(order: dict, public_base: str) -> dict:
    """Create Mercado Pago Checkout Pro from an immutable order snapshot.

    ``order`` must contain ``id``, ``price`` (major-unit decimal), ``currency``
    (three uppercase letters), and ``description``. The caller must pass only
    an internally persisted order, and enforce live-mode/public URL/budget gates.
    Required env: MERCADOPAGO_ACCESS_TOKEN.
    """
    if not isinstance(order, dict):
        raise ValueError("Invalid order snapshot")
    order_id = order.get("id")
    currency = order.get("currency")
    description = order.get("description")
    if not isinstance(order_id, str) or not _SAFE_ID.fullmatch(order_id):
        raise ValueError("Invalid order snapshot")
    if not isinstance(currency, str) or not _CURRENCY.fullmatch(currency):
        raise ValueError("Invalid order snapshot")
    if not isinstance(description, str) or not description.strip() or len(description) > 200 or any(ord(ch) < 32 for ch in description):
        raise ValueError("Invalid order snapshot")
    amount = _price(order.get("price"))
    base = _https_base(public_base)
    token = _required_env("MERCADOPAGO_ACCESS_TOKEN")
    external_reference = f"order-{order_id}"
    payload = {
        "items": [{
            "id": order_id,
            "title": description.strip(),
            "quantity": 1,
            "currency_id": currency,
            "unit_price": float(amount),
        }],
        "external_reference": external_reference,
        "auto_return": "approved",
        "back_urls": {
            "success": f"{base}/checkout/return?status=success",
            "pending": f"{base}/checkout/return?status=pending",
            "failure": f"{base}/checkout/return?status=failure",
        },
        "notification_url": f"{base}/webhooks/mercadopago",
    }
    idempotency_key = hashlib.sha256(f"checkout:{order_id}".encode("utf-8")).hexdigest()
    response = _json_request("https://api.mercadopago.com/checkout/preferences", "POST", payload, {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-Idempotency-Key": idempotency_key,
    })
    pref_id = response.get("id")
    init_point = response.get("init_point")
    if not isinstance(pref_id, (str, int)) or not str(pref_id) or not isinstance(init_point, str) or urlsplit(init_point).scheme != "https":
        raise ProviderError("Provider response was invalid")
    result = {"id": str(pref_id), "init_point": init_point, "external_reference": external_reference}
    sandbox = response.get("sandbox_init_point")
    if isinstance(sandbox, str) and urlsplit(sandbox).scheme == "https":
        result["sandbox_init_point"] = sandbox
    return result


def get_payment(payment_id: str) -> dict:
    """Fetch payment status and amount from Mercado Pago's authoritative API.

    Caller must use this response (not a browser return URL or webhook body) to
    decide whether an order is paid. Required env: MERCADOPAGO_ACCESS_TOKEN.
    """
    if not isinstance(payment_id, str) or not _SAFE_ID.fullmatch(payment_id):
        raise ValueError("Invalid payment identifier")
    token = _required_env("MERCADOPAGO_ACCESS_TOKEN")
    response = _json_request(f"https://api.mercadopago.com/v1/payments/{quote(payment_id, safe='')}", "GET", None, {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    })
    if str(response.get("id", "")) != payment_id or not isinstance(response.get("status"), str):
        raise ProviderError("Provider response was invalid")
    # Keep this intentionally narrow: omit payer data, card data, and raw provider fields.
    return {
        "id": str(response["id"]),
        "status": response["status"],
        "status_detail": response.get("status_detail") if isinstance(response.get("status_detail"), str) else None,
        "external_reference": response.get("external_reference") if isinstance(response.get("external_reference"), str) else None,
        "transaction_amount": response.get("transaction_amount"),
        "currency_id": response.get("currency_id") if isinstance(response.get("currency_id"), str) else None,
        "date_approved": response.get("date_approved") if isinstance(response.get("date_approved"), str) else None,
        "date_last_updated": response.get("date_last_updated") if isinstance(response.get("date_last_updated"), str) else None,
        "collector_id": response.get("collector_id") if isinstance(response.get("collector_id"), (str, int)) else None,
    }
