import base64
from hashlib import sha256
from http.client import HTTPConnection
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import zipfile
from http.server import ThreadingHTTPServer
from types import ModuleType
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import asset_storage
import brand_assets
import commerce
import operations
import server


def image_data(color=(33, 112, 82)):
    output = io.BytesIO()
    Image.new("RGB", (1000, 600), color).save(output, "PNG")
    return output.getvalue()


def archive_entries(content):
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


class VisualLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old = {
            "db": server.DB_PATH,
            "csrf": server.CSRF_SECRET,
            "rate": server.RATE_LIMITER,
        }
        self.env = patch.dict(os.environ, {
            "NEXITE_DATABASE_URL": "", "DATABASE_URL": "",
            "VERCEL": "", "NEXITE_SERVERLESS": "", "BLOB_READ_WRITE_TOKEN": "",
            "VITRINE_LIVE": "", "VITRINE_PUBLIC_BASE": "",
            "VITRINE_OPERATOR_USERNAME": "admin",
            "VITRINE_OPERATOR_PASSWORD": "visual-test-password",
            "VITRINE_SESSION_SECRET": "visual-test-session-secret",
            "META_APP_SECRET": "", "MERCADOPAGO_ACCESS_TOKEN": "",
            "WHATSAPP_ACCESS_TOKEN": "",
        })
        self.env.start()
        server.DB_PATH = Path(self.temp.name) / "visual.sqlite3"
        server.CSRF_SECRET = b"visual-test-session-secret"
        server.RATE_LIMITER = operations.RateLimiter()
        server.COMMERCE.stop.clear()
        server.init_db()
        server.DISCOVERY.init()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.host = f"127.0.0.1:{self.httpd.server_port}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)
        server.DB_PATH = self.old["db"]
        server.CSRF_SECRET = self.old["csrf"]
        server.RATE_LIMITER = self.old["rate"]
        self.env.stop()
        self.temp.cleanup()

    def request(self, method, path, data=None, authenticated=True):
        headers = {"Host": self.host}
        body = None
        if data is not None:
            body = json.dumps(data).encode()
            headers.update({"Content-Type": "application/json", "X-Vitrine-Request": "1"})
        if authenticated:
            value = base64.b64encode(b"admin:visual-test-password").decode()
            headers["Authorization"] = "Basic " + value
        connection = HTTPConnection("127.0.0.1", self.httpd.server_port, timeout=5)
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        result = response.status, dict(response.getheaders()), response.read()
        connection.close()
        return result

    def add_ready_lead(self, name="Barbearia Horizonte"):
        with server.connect() as db:
            lead = server.new_lead(db, {"name": name, "city": "Osasco", "segment": "Barbearias", "phone": "11987654321"})
            lead.update(website_state="not_found", research_evidence="Pesquisa manual do site oficial concluída.")
            lead["facts"] = [
                {"id": "f-name", "field": "name", "value": name, "source": "Cadastro oficial validado", "verified": True},
                {"id": "f-address", "field": "address", "value": "Rua das Flores, 123, Osasco", "source": "Cadastro oficial validado", "verified": True},
                {"id": "f-service", "field": "services", "value": "Corte masculino", "source": "Cadastro oficial validado", "verified": True},
            ]
            server.store_lead(db, lead)
            server.make_preview(db, lead)
            lead["approval"] = {"person": "Ana", "evidence": "Aprovação registrada no teste", "content_version": lead["content_version"]}
            server.store_lead(db, lead)
            return lead

    def lead(self, lead_id):
        with server.connect() as db:
            return server.get_lead(db, lead_id)

    def upload(self, lead, *, permission=True, color=(33, 112, 82), kind="photo"):
        data = {
            "revision": lead["revision"], "kind": kind,
            "file": base64.b64encode(image_data(color)).decode(), "alt": "Fachada da barbearia",
            "identity_confirmed": True, "identity_evidence": "Fachada confirmada pelo responsável",
            "permission_confirmed": permission, "permission_evidence": "Autorização registrada pelo responsável",
        }
        status, _, raw = self.request("POST", f"/api/leads/{lead['id']}/visual-upload", data)
        return status, json.loads(raw)

    def select_cover(self, lead, asset_id):
        status, _, raw = self.request("POST", f"/api/leads/{lead['id']}/visual", {
            "revision": lead["revision"], "selection": {"logo": "", "cover": asset_id, "gallery": []},
        })
        return status, json.loads(raw)

    def test_optional_and_configured_http_auth_for_visual_api(self):
        denied = self.request("GET", "/api/state", authenticated=False)
        self.assertEqual(denied[0], 401)
        self.assertIn("WWW-Authenticate", denied[1])
        self.assertEqual(self.request("GET", "/api/state")[0], 200)
        os.environ["VITRINE_OPERATOR_PASSWORD"] = ""
        self.assertEqual(self.request("GET", "/api/state", authenticated=False)[0], 200)

    def test_upload_is_candidate_only_then_selection_and_palette_invalidate_approval(self):
        lead = self.add_ready_lead()
        initial_version = lead["content_version"]
        initial_approval = lead["approval"]

        status, uploaded = self.upload(lead)
        self.assertEqual(status, 200)
        candidate = uploaded["visual"]["assets"][0]
        self.assertEqual(uploaded["content_version"], initial_version)
        self.assertEqual(uploaded["approval"], initial_approval)
        self.assertTrue(server.preview_current(uploaded))

        status, selected = self.select_cover(uploaded, candidate["id"])
        self.assertEqual(status, 200)
        self.assertEqual(selected["content_version"], initial_version + 1)
        self.assertIsNone(selected["approval"])

        with server.connect() as db:
            current = server.get_lead(db, lead["id"])
            server.make_preview(db, current)
            current["approval"] = {"person": "Ana", "evidence": "Nova aprovação após seleção", "content_version": current["content_version"]}
            server.store_lead(db, current)
        palette_lead = self.lead(lead["id"])
        status, _, raw = self.request("POST", f"/api/leads/{lead['id']}/visual", {
            "revision": palette_lead["revision"], "palette": {
                "background": "#F7F5F0", "text": "#202821", "accent": "#217052",
                "panel": "#ECE7DD", "confirmed": True,
            },
        })
        self.assertEqual(status, 200)
        changed = json.loads(raw)
        self.assertEqual(changed["content_version"], initial_version + 2)
        self.assertIsNone(changed["approval"])

    def test_rejects_unpermitted_crosslead_corrupt_and_active_removal_assets(self):
        lead = self.add_ready_lead()
        status, unpermitted = self.upload(lead, permission=False, color=(110, 50, 40))
        self.assertEqual(status, 200)
        bad_asset = unpermitted["visual"]["assets"][0]
        status, body = self.select_cover(unpermitted, bad_asset["id"])
        self.assertEqual(status, 400)
        self.assertIn("autorização", body["error"].lower())

        other = self.add_ready_lead("Barbearia Alameda")
        status, uploaded = self.upload(other)
        self.assertEqual(status, 200)
        foreign_asset = uploaded["visual"]["assets"][0]
        status, body = self.select_cover(self.lead(lead["id"]), foreign_asset["id"])
        self.assertEqual(status, 400)
        self.assertIn("inexistente", body["error"].lower())

        status, selected = self.select_cover(uploaded, foreign_asset["id"])
        self.assertEqual(status, 200)
        status, _, raw = self.request("POST", f"/api/leads/{other['id']}/visual-remove", {
            "revision": selected["revision"], "asset_id": foreign_asset["id"],
        })
        self.assertEqual(status, 400)
        self.assertIn("Retire a imagem da seleção", json.loads(raw)["error"])
        asset_path = server.media_root() / f"nexite/{other['id']}/{foreign_asset['storage_key']}"
        asset_path.write_bytes(b"changed bytes")
        status, _, raw = self.request("POST", f"/api/leads/{other['id']}/visual", {
            "revision": selected["revision"], "selection": {"logo": "", "cover": foreign_asset["id"], "gallery": []},
        })
        self.assertEqual(status, 400)
        self.assertIn("corrompido", json.loads(raw)["error"].lower())

    def test_missing_selected_image_blocks_preview_and_publish(self):
        lead = self.add_ready_lead()
        status, uploaded = self.upload(lead)
        self.assertEqual(status, 200)
        asset = uploaded["visual"]["assets"][0]
        status, selected = self.select_cover(uploaded, asset["id"])
        self.assertEqual(status, 200)
        path = server.media_root() / f"nexite/{lead['id']}/{asset['storage_key']}"
        path.unlink()

        status, _, raw = self.request("POST", f"/api/leads/{lead['id']}/preview", {"revision": selected["revision"]})
        self.assertEqual(status, 400)
        self.assertTrue(json.loads(raw)["error"])

        server.COMMERCE.update_config({"enabled": True, "offer_approved": True})
        with server.connect() as db:
            current = server.get_lead(db, lead["id"])
            current["approval"] = {"person": "Ana", "evidence": "Aprovação válida", "content_version": current["content_version"]}
            server.store_lead(db, current)
            order = {"id": "paid-visual", "lead_id": lead["id"], "version": current["content_version"], "status": "paid"}
            server.COMMERCE.save_order(db, order)
            task = server.COMMERCE.enqueue(db, current, "publish", order["id"])
        self.assertTrue(server.COMMERCE.run_once())
        with server.connect() as db:
            saved_task = db.execute("SELECT status FROM commerce_tasks WHERE id=?", (task["id"],)).fetchone()
            saved_order = json.loads(db.execute("SELECT data FROM commerce_orders WHERE id=?", (order["id"],)).fetchone()[0])
        self.assertEqual(saved_task["status"], "blocked")
        self.assertNotEqual(saved_order.get("status"), "published")
        self.assertNotIn("asset_manifest", saved_order)

    def test_export_and_publication_freeze_html_manifest_zip_and_media(self):
        lead = self.add_ready_lead()
        status, uploaded = self.upload(lead)
        self.assertEqual(status, 200)
        asset = uploaded["visual"]["assets"][0]
        status, selected = self.select_cover(uploaded, asset["id"])
        self.assertEqual(status, 200)
        with server.connect() as db:
            current = server.get_lead(db, lead["id"])
            server.make_preview(db, current)
            current["approval"] = {"person": "Ana", "evidence": "Aprovação atual válida", "content_version": current["content_version"]}
            server.store_lead(db, current)

        status, _, raw = self.request("GET", f"/api/export/{lead['id']}")
        self.assertEqual(status, 200)
        exported = archive_entries(raw)
        self.assertEqual(sha256(exported[f"assets/{asset['storage_key']}"]).hexdigest(), asset["hash"])
        exported_manifest = json.loads(exported["assets/manifest.json"])
        self.assertEqual(exported_manifest[0]["hash"], asset["hash"])

        server.COMMERCE.update_config({"enabled": True, "offer_approved": True})
        with server.connect() as db:
            current = server.get_lead(db, lead["id"])
            order = {"id": "paid-freeze", "lead_id": lead["id"], "version": current["content_version"], "status": "paid"}
            server.COMMERCE.save_order(db, order)
            task = server.COMMERCE.enqueue(db, current, "publish", order["id"])
        self.assertTrue(server.COMMERCE.run_once())
        with server.connect() as db:
            saved_task = db.execute("SELECT status FROM commerce_tasks WHERE id=?", (task["id"],)).fetchone()
            published = json.loads(db.execute("SELECT data FROM commerce_orders WHERE id=?", (order["id"],)).fetchone()[0])
        self.assertEqual(saved_task["status"], "done")
        original_html = published["site_html"]
        original_manifest = published["asset_manifest"]
        token = published["site_token"]
        self.assertEqual(original_manifest[0]["hash"], asset["hash"])
        self.assertIn("Barbearia Horizonte", original_html)

        with server.connect() as db:
            changed = server.get_lead(db, lead["id"])
            changed["name"] = "Nome alterado depois da publicação"
            changed["visual"]["selection"] = {"logo": "", "cover": "", "gallery": []}
            changed["visual"]["palette"] = {"background": "#FFFFFF", "text": "#202821", "accent": "#217052", "panel": "#EEEEEE", "confirmed": True}
            db.execute("UPDATE leads SET data=? WHERE id=?", (json.dumps(changed), lead["id"]))

        status, _, media = self.request("GET", f"/site/{token}/assets/{asset['id']}")
        self.assertEqual(status, 200)
        self.assertEqual(sha256(media).hexdigest(), asset["hash"])
        status, _, site = self.request("GET", f"/site/{token}")
        self.assertEqual(status, 200)
        self.assertIn(b"Barbearia Horizonte", site)
        self.assertNotIn(b"Nome alterado depois", site)
        with server.connect() as db:
            current_order = server.COMMERCE.published_order(db, token)
        self.assertEqual(current_order["asset_manifest"], original_manifest)
        self.assertEqual(current_order["site_html"], original_html)

        portal = server.COMMERCE.portal(lead["id"])
        portal_token = portal["path"].rsplit("/", 1)[-1]
        with server.connect() as db:
            token_hash = sha256(portal_token.encode()).hexdigest()
            db.execute("UPDATE commerce_portals SET verified_at=? WHERE token_hash=?", (commerce.now(), token_hash))
        status, _, download = self.request("GET", f"/public/download/{portal_token}")
        self.assertEqual(status, 200)
        delivered = archive_entries(download)
        self.assertEqual(sha256(delivered[f"assets/{asset['storage_key']}"]).hexdigest(), asset["hash"])
        self.assertEqual(json.loads(delivered["assets/manifest.json"])[0]["hash"], asset["hash"])
        self.assertIn(b"Barbearia Horizonte", delivered["index.html"])
        self.assertNotIn(b"Nome alterado depois", delivered["index.html"])

    def test_cloud_without_blob_refuses_upload_and_sdk_error_hides_secret(self):
        lead = self.add_ready_lead()
        payload = {
            "file": base64.b64encode(image_data()).decode(), "kind": "photo", "alt": "Fachada",
            "identity_confirmed": True, "identity_evidence": "Responsável confirmou",
            "permission_confirmed": True, "permission_evidence": "Autorização registrada",
        }
        with patch.dict(os.environ, {"NEXITE_SERVERLESS": "1", "BLOB_READ_WRITE_TOKEN": ""}):
            with self.assertRaisesRegex(ValueError, "Configure armazenamento privado"):
                asset_storage.upload(server.media_root(), lead, payload)
        self.assertFalse(lead.get("visual", {}).get("assets"))

        secret = "dummy-sdk-secret-never-return"
        class BrokenBlobClient:
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                return False
            def put(self, *_args, **_kwargs):
                raise RuntimeError(secret)

        vercel = ModuleType("vercel")
        blob = ModuleType("vercel.blob")
        blob.BlobClient = BrokenBlobClient
        vercel.blob = blob
        with patch.dict(os.environ, {"NEXITE_SERVERLESS": "1", "BLOB_READ_WRITE_TOKEN": "dummy-test-token"}), \
             patch.dict(sys.modules, {"vercel": vercel, "vercel.blob": blob}):
            content, metadata = __import__("brand_assets").process_image(image_data())
            item = {"hash": metadata["hash"], "storage_key": metadata["storage_key"]}
            with self.assertRaises(ValueError) as caught:
                asset_storage.write(server.media_root(), lead["id"], item, content)
        self.assertNotIn(secret, str(caught.exception))
        self.assertNotIn("dummy-test-token", str(caught.exception))

    def test_selected_file_limit_and_duplicate_hash_export_and_private_blob(self):
        lead = self.add_ready_lead()
        status, photo_lead = self.upload(lead, kind="photo")
        self.assertEqual(status, 200)
        photo = photo_lead["visual"]["assets"][0]
        status, logo_lead = self.upload(photo_lead, kind="logo")
        self.assertEqual(status, 200)
        logo = logo_lead["visual"]["assets"][1]
        self.assertEqual(photo["hash"], logo["hash"])
        self.assertNotEqual(photo["id"], logo["id"])

        selection = {"logo": logo["id"], "cover": photo["id"], "gallery": []}
        with patch.object(asset_storage, "MAX_SELECTED_BYTES", 1):
            status, _, raw = self.request("POST", f"/api/leads/{lead['id']}/visual", {
                "revision": logo_lead["revision"], "selection": selection,
            })
        self.assertEqual(status, 400)
        self.assertIn("3,5 MB", json.loads(raw)["error"])
        unchanged = self.lead(lead["id"])
        self.assertEqual(unchanged["content_version"], lead["content_version"])
        self.assertEqual(unchanged["approval"], lead["approval"])

        status, _, raw = self.request("POST", f"/api/leads/{lead['id']}/visual", {
            "revision": logo_lead["revision"], "selection": selection,
        })
        self.assertEqual(status, 200)
        selected = json.loads(raw)
        with server.connect() as db:
            current = server.get_lead(db, lead["id"])
            server.make_preview(db, current)
            current["approval"] = {"person": "Ana", "evidence": "Aprovação válida para ZIP", "content_version": current["content_version"]}
            server.store_lead(db, current)
        status, _, raw = self.request("GET", f"/api/export/{lead['id']}")
        self.assertEqual(status, 200)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            names = archive.namelist()
            self.assertEqual(names.count(f"assets/{photo['storage_key']}"), 1)
            manifest = json.loads(archive.read("assets/manifest.json"))
            self.assertEqual({item["id"] for item in manifest}, {photo["id"], logo["id"]})
            self.assertEqual(sha256(archive.read(f"assets/{photo['storage_key']}")).hexdigest(), photo["hash"])

        content = image_data()
        content, metadata = brand_assets.process_image(content)
        blob_asset = {"hash": metadata["hash"], "storage_key": metadata["storage_key"]}
        captured = {}

        class FakeBlobClient:
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                return False
            def put(self, key, value, **kwargs):
                captured["put"] = (key, kwargs)
                captured["content"] = value
            def get(self, key, **kwargs):
                captured["get"] = (key, kwargs)
                return type("BlobResult", (), {"status_code": 200, "content": captured["content"]})()

        vercel = ModuleType("vercel")
        blob = ModuleType("vercel.blob")
        blob.BlobClient = FakeBlobClient
        vercel.blob = blob
        with patch.dict(os.environ, {"NEXITE_SERVERLESS": "1", "BLOB_READ_WRITE_TOKEN": "dummy-success-token"}), \
             patch.dict(sys.modules, {"vercel": vercel, "vercel.blob": blob}):
            asset_storage.write("", lead["id"], blob_asset, content)
            loaded = asset_storage.read("", lead["id"], blob_asset)
        self.assertEqual(captured["put"][1]["access"], "private")
        self.assertEqual(captured["get"][1]["access"], "private")
        self.assertEqual(sha256(loaded).hexdigest(), blob_asset["hash"])


if __name__ == "__main__":
    unittest.main()
