import hashlib
import hmac
import json
import os
import time
import unittest
from unittest.mock import patch

import providers


class _Response:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit=-1):
        return self.payload


class ProviderTests(unittest.TestCase):
    def test_meta_signature_uses_raw_bytes_and_constant_time_comparison(self):
        body = b'{"entry": [1]} '
        secret = "test-secret"
        digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        with patch.object(providers.hmac, "compare_digest", wraps=hmac.compare_digest) as compare:
            self.assertTrue(providers.verify_meta_signature(body, f"sha256={digest}", secret))
            compare.assert_called_once()
        self.assertFalse(providers.verify_meta_signature(body.strip(), f"sha256={digest}", secret))
        self.assertFalse(providers.verify_meta_signature(body, "sha256=" + "0" * 64, secret))
        self.assertFalse(providers.verify_meta_signature(body, "sha256=" + "a" * 64 + "\r\nX: y", secret))

    def test_mp_signature_manifest_and_replay_tolerance(self):
        secret, data_id, request_id, timestamp = "secret", "123ABC", "req-7", int(time.time())
        manifest = f"id:{data_id.lower()};request-id:{request_id};ts:{timestamp};"
        digest = hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()
        header = f"ts={timestamp},v1={digest}"
        self.assertTrue(providers.verify_mp_signature(data_id, request_id, header, secret))
        self.assertFalse(providers.verify_mp_signature(data_id, "req-other", header, secret))
        old = timestamp - 301
        old_manifest = f"id:{data_id.lower()};request-id:{request_id};ts:{old};"
        old_digest = hmac.new(secret.encode(), old_manifest.encode(), hashlib.sha256).hexdigest()
        with patch.object(providers.time, "time", return_value=timestamp):
            self.assertFalse(providers.verify_mp_signature(data_id, request_id, f"ts={old},v1={old_digest}", secret))
        self.assertFalse(providers.verify_mp_signature("../../payments/1", request_id, header, secret))
        self.assertFalse(providers.verify_mp_signature(data_id, request_id + "\nInjected: yes", header, secret))

    def test_mp_millisecond_timestamp_preserves_manifest_and_enforces_window(self):
        secret, data_id, request_id = "secret", "987654", "request-xyz"
        now_seconds = int(time.time())
        now_millis = now_seconds * 1000 + 683
        ts = str(now_millis)
        manifest = f"id:{data_id.lower()};request-id:{request_id};ts:{ts};"
        digest = hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()
        header = f"ts={ts},v1={digest}"
        with patch.object(providers.time, "time", return_value=now_seconds):
            self.assertTrue(providers.verify_mp_signature(data_id, request_id, header, secret))
            # A modified timestamp remains inside the replay window but must fail HMAC.
            self.assertFalse(providers.verify_mp_signature(data_id, request_id, f"ts={now_millis + 1},v1={digest}", secret))
            stale_ms = str((now_seconds - 301) * 1000)
            stale_manifest = f"id:{data_id.lower()};request-id:{request_id};ts:{stale_ms};"
            stale_digest = hmac.new(secret.encode(), stale_manifest.encode(), hashlib.sha256).hexdigest()
            self.assertFalse(providers.verify_mp_signature(data_id, request_id, f"ts={stale_ms},v1={stale_digest}", secret))
            future_ms = str((now_seconds + 301) * 1000)
            future_manifest = f"id:{data_id.lower()};request-id:{request_id};ts:{future_ms};"
            future_digest = hmac.new(secret.encode(), future_manifest.encode(), hashlib.sha256).hexdigest()
            self.assertFalse(providers.verify_mp_signature(data_id, request_id, f"ts={future_ms},v1={future_digest}", secret))
        for malformed_ts in ("123456789", "123456789012", "12345678901234"):
            self.assertFalse(providers.verify_mp_signature(data_id, request_id, f"ts={malformed_ts},v1={digest}", secret))

    def test_config_status_returns_only_booleans(self):
        with patch.dict(os.environ, {
            "META_APP_SECRET": "private-meta",
            "WHATSAPP_ACCESS_TOKEN": "private-wa",
            "WHATSAPP_PHONE_NUMBER_ID": "12345",
            "WHATSAPP_API_VERSION": "v23.0",
            "MERCADOPAGO_ACCESS_TOKEN": "private-mp",
        }, clear=True):
            status = providers.config_status()
        self.assertEqual(status, {"meta_webhook": True, "whatsapp": True, "mercadopago": True, "mercadopago_collector": False})
        self.assertTrue(all(type(value) is bool for value in status.values()))
        self.assertNotIn("private", repr(status))

    def test_whatsapp_request_uses_configured_version_and_validates_phone(self):
        env = {"WHATSAPP_ACCESS_TOKEN": "secret-token", "WHATSAPP_PHONE_NUMBER_ID": "123456", "WHATSAPP_API_VERSION": "v23.0"}
        with patch.dict(os.environ, env, clear=True), patch.object(providers, "urlopen", return_value=_Response({"messages": [{"id": "wamid.123"}]})) as open_url:
            result = providers.send_whatsapp("+14155552671", "Olá")
        request = open_url.call_args.args[0]
        self.assertEqual(request.full_url, "https://graph.facebook.com/v23.0/123456/messages")
        self.assertEqual(request.get_header("Authorization"), "Bearer secret-token")
        self.assertEqual(json.loads(request.data)["to"], "14155552671")
        self.assertEqual(result, {"message_id": "wamid.123"})
        for bad_phone in ("+14155552671\r\nX: y", "123", "javascript:alert(1)"):
            with self.assertRaises(ValueError):
                providers.send_whatsapp(bad_phone, "hello")

    def test_checkout_uses_snapshot_external_reference_https_and_idempotency(self):
        env = {"MERCADOPAGO_ACCESS_TOKEN": "mp-secret"}
        response = {"id": 987, "init_point": "https://www.mercadopago.com/checkout/abc", "sandbox_init_point": "https://sandbox.mercadopago.com/checkout/abc"}
        order = {"id": "order_42", "price": "19.95", "currency": "BRL", "description": "Tea"}
        with patch.dict(os.environ, env, clear=True), patch.object(providers, "urlopen", return_value=_Response(response)) as open_url:
            result = providers.create_checkout(order, "https://shop.example.test")
            second = providers.create_checkout(order, "https://shop.example.test/")
        request = open_url.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(payload["external_reference"], "order-order_42")
        self.assertEqual(payload["items"][0]["unit_price"], 19.95)
        self.assertEqual(payload["notification_url"], "https://shop.example.test/webhooks/mercadopago")
        self.assertTrue(payload["back_urls"]["success"].startswith("https://"))
        self.assertEqual(result["init_point"], response["init_point"])
        self.assertEqual(second["id"], result["id"])
        self.assertEqual(open_url.call_args_list[0].args[0].get_header("X-idempotency-key"), open_url.call_args_list[1].args[0].get_header("X-idempotency-key"))
        for bad_base in ("http://shop.example.test", "https://user:pw@shop.example.test", "https://shop.example.test/?x=1"):
            with self.assertRaises(ValueError):
                providers.create_checkout(order, bad_base)
        bad_order = dict(order, id="x/../../y")
        with self.assertRaises(ValueError):
            providers.create_checkout(bad_order, "https://shop.example.test")

    def test_get_payment_returns_authoritative_whitelisted_fields(self):
        env = {"MERCADOPAGO_ACCESS_TOKEN": "private-token"}
        response = {
            "id": 123456,
            "status": "approved",
            "status_detail": "accredited",
            "external_reference": "order-1",
            "transaction_amount": 12.5,
            "currency_id": "BRL",
            "date_approved": "2026-10-06T12:00:00Z",
            "collector_id": 4321,
            "payer": {"email": "private@example.test"},
        }
        with patch.dict(os.environ, env, clear=True), patch.object(providers, "urlopen", return_value=_Response(response)) as open_url:
            result = providers.get_payment("123456")
        request = open_url.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.mercadopago.com/v1/payments/123456")
        self.assertEqual(request.get_header("Authorization"), "Bearer private-token")
        self.assertEqual(result["status"], "approved")
        self.assertEqual(result["collector_id"], 4321)
        self.assertNotIn("payer", result)
        self.assertNotIn("private@example.test", repr(result))

    def test_provider_errors_do_not_echo_upstream_body_or_token(self):
        class Broken:
            def __enter__(self):
                raise OSError("upstream echoed secret-token and private response")

            def __exit__(self, *_args):
                return False

        with patch.object(providers, "urlopen", return_value=Broken()):
            with self.assertRaises(providers.ProviderError) as err:
                providers._json_request("https://example.test", "GET", None, {"Authorization": "Bearer secret-token"})
        self.assertNotIn("secret-token", str(err.exception))
        self.assertNotIn("private response", str(err.exception))


if __name__ == "__main__":
    unittest.main()
