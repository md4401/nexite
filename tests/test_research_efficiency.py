import sqlite3
import tempfile
from contextlib import contextmanager
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import research_efficiency as research


class ResearchEfficiencyTests(unittest.TestCase):
    def test_canonical_url_preserves_identity_query_and_query_key_semantics(self):
        self.assertEqual(
            research.canonical_url("HTTPS://Shop.Example/item?id=42&utm_source=mail&variant=blue#reviews"),
            "https://shop.example/item?id=42&variant=blue",
        )
        self.assertEqual(research.canonical_url("https://[2001:db8::1]:443/?id=1"),
                         "https://[2001:db8::1]/?id=1")
        self.assertEqual(research.canonical_url("http://[broken"), "http://[broken")
        self.assertNotEqual(research.query_key('"barbearia farol"', "web", 1),
                            research.query_key("barbearia farol", "web", 1))
        self.assertEqual(research.query_key("Farol   Osasco", "web", 1),
                         research.query_key(" farol osasco ", "WEB", 1))

    def test_query_memo_is_bounded_and_preserves_rows(self):
        job = {}
        key = research.query_key('"Farol" Osasco', "web", 1)
        rows = [{"title": "Farol", "url": "https://example.test/?id=9", "at": "original"}]
        research.remember_query(job, key, rows)
        rows[0]["title"] = "mutated"
        self.assertEqual(research.cached_query(job, key)[0]["title"], "Farol")
        self.assertIsNone(research.cached_query(job, "missing"))
        self.assertEqual(job["_query_cache"][key]["source"], "web")
        cached_at = datetime.fromisoformat(job["_query_cache"][key]["at"])
        self.assertIsNone(research.cached_query(job, key, cached_at + timedelta(days=8)))
        stale = {"_query_cache": {key: {"rows": [], "source": "web"}}}
        self.assertIsNone(research.cached_query(stale, key))

    def test_persistent_reservations_are_provider_namespaced_and_atomic(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rate.sqlite3"
            @contextmanager
            def connect():
                db = sqlite3.connect(path, timeout=10)
                db.row_factory = sqlite3.Row
                try:
                    with db:
                        yield db
                finally:
                    db.close()

            with connect() as db:
                db.execute("CREATE TABLE cloud_rate_limits(id TEXT PRIMARY KEY, hits INTEGER, expires_at REAL)")
            instant = lambda: 100.0
            with ThreadPoolExecutor(max_workers=8) as pool:
                waits = list(pool.map(lambda _: research.reserve_query_slot(connect, "web", 1, instant), range(8)))
            self.assertEqual(sorted(waits), list(map(float, range(8))))
            self.assertEqual(research.reserve_query_slot(connect, "maps", 1, instant), 0.0)
            with connect() as db:
                rows = list(db.execute("SELECT id,hits FROM cloud_rate_limits"))
            self.assertEqual(len(rows), 2)
            web = next(row for row in rows if row["hits"] == 8)
            self.assertTrue(web["id"].startswith("research-query:"))
            self.assertNotIn("web", web["id"])

    def test_snapshot_expiry_force_refresh_identity_and_maps_filter(self):
        current = datetime(2026, 10, 7, tzinfo=timezone.utc)
        candidate = {
            "name": "Barbearia Farol",
            "city": "Osasco",
            "researched_at": current.isoformat(),
            "site_expires_at": (current + timedelta(days=7)).isoformat(),
            "website_assessment": "not_found",
            "site_verdict": {"status": "no_site_found"},
            "website_check_complete": True,
            "sources": [
                {"source": "web", "url": "https://farol.example", "at": "original-source-time"},
                {"source": "maps", "snippet": "transient address"},
            ],
            "facts": [{"field": "phone", "value": "1", "verified": False},
                      {"field": "phone", "value": "2", "verified": True}],
            "maps_url": "https://maps.example/",
            "place_id": "transient-place-id",
        }
        snapshot = research.candidate_snapshot(candidate, current)
        self.assertEqual(snapshot["at"], current.isoformat())
        self.assertEqual(snapshot["expires_at"], candidate["site_expires_at"])
        self.assertNotIn("maps_url", snapshot["data"])
        self.assertEqual([source["source"] for source in snapshot["data"]["sources"]], ["web"])
        self.assertEqual(snapshot["data"]["sources"][0]["at"], "original-source-time")
        self.assertEqual(len(snapshot["data"]["facts"]), 1)
        lead = {"discovery": {"research_snapshot": snapshot}}
        identity = lambda saved, _lead, city: "same" if saved["name"] == "Barbearia Farol" and city == "Osasco" else "different"
        reused = research.reusable_candidate(lead, candidate, "Osasco", identity, current)
        self.assertEqual(reused["at"], snapshot["at"])
        self.assertIsNot(reused, snapshot)
        self.assertIsNone(research.reusable_candidate(lead, candidate, "Osasco", lambda *_: "different", current))
        self.assertIsNone(research.reusable_candidate(lead, candidate, "Osasco", lambda *_: "ambiguous", current))
        self.assertIsNone(research.reusable_candidate(lead, {**candidate, "force_refresh": True}, "Osasco", identity, current))
        expired = {**snapshot, "expires_at": (current - timedelta(seconds=1)).isoformat()}
        self.assertIsNone(research.reusable_candidate({"discovery": {"research_snapshot": expired}}, candidate,
                                                       "Osasco", identity, current))
        old_candidate = {**candidate, "researched_at": (current - timedelta(days=8)).isoformat(),
                         "site_expires_at": (current - timedelta(days=1)).isoformat()}
        old = research.candidate_snapshot(old_candidate, current)
        self.assertIsNone(research.reusable_candidate({"discovery": {"research_snapshot": old}}, candidate,
                                                       "Osasco", identity, current))
        missing_timestamp = {k: v for k, v in snapshot.items() if k != "at"}
        self.assertIsNone(research.reusable_candidate({"discovery": {"research_snapshot": missing_timestamp}},
                                                       candidate, "Osasco", identity, current))
        for status in ("possible_site", "unresolved", "failed"):
            inconclusive = {**snapshot, "data": {**snapshot["data"], "site_verdict": {"status": status}}}
            self.assertIsNone(research.reusable_candidate({"discovery": {"research_snapshot": inconclusive}},
                                                           candidate, "Osasco", identity, current))


if __name__ == "__main__":
    unittest.main()
