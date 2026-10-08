import sqlite3
import tempfile
import threading
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import research_efficiency as research
import discovery


class ResearchResilienceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        path = Path(self.temp.name) / "rate.sqlite3"

        @contextmanager
        def connect():
            db = sqlite3.connect(path, timeout=10)
            db.row_factory = sqlite3.Row
            try:
                with db:
                    yield db
            finally:
                db.close()

        self.connect = connect
        self.service = discovery.DiscoveryService(connect, lambda *args: None,
                                                  lambda *args: None, lambda *args: None)

    def tearDown(self):
        self.temp.cleanup()

    def test_provider_cooldown_grows_caps_and_recovers_on_success(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rate.sqlite3"
            now = [100.0]
            clock = lambda: now[0]

            @contextmanager
            def connect():
                db = sqlite3.connect(path, timeout=10)
                try:
                    with db:
                        yield db
                finally:
                    db.close()

            self.assertEqual(
                [research.record_query_failure(connect, clock=clock) for _ in range(5)],
                [5.0, 10.0, 20.0, 30.0, 30.0],
            )
            self.assertEqual(research.query_cooldown(connect, clock=clock), 30.0)
            self.assertEqual(research.query_cooldown(connect, "maps", clock), 0.0)
            now[0] += 31
            self.assertEqual(research.query_cooldown(connect, clock=clock), 0.0)
            research.clear_query_failures(connect)
            self.assertEqual(research.record_query_failure(connect, clock=clock), 5.0)
            self.assertEqual(research.query_cooldown(connect, clock=clock), 5.0)

    def test_modern_query_shares_cooldown_and_success_clears_it(self):
        job = {"id": "resilience", "workflow_version": 2, "queries": 0,
               "limit": 1, "max_queries": 10, "query_ceiling": 10}
        stop = threading.Event()
        with patch.dict(discovery.RUNNING, {job["id"]: stop}), \
             patch.object(discovery, "QUERY_INTERVAL", 0), \
             patch.object(discovery, "RETRY_DELAY", 0), \
             patch.object(stop, "wait", return_value=False) as wait, \
             patch("discovery.search", side_effect=OSError("provider unavailable")):
            _, warning = self.service.query("falha", "web", job)
        self.assertIn("após duas tentativas", warning)
        remaining = research.query_cooldown(self.connect)
        self.assertGreater(remaining, 0)

        job["id"] = "resilience-success"
        with patch.dict(discovery.RUNNING, {job["id"]: stop}), \
             patch.object(discovery, "QUERY_INTERVAL", 0), \
             patch.object(stop, "wait", return_value=False) as wait, \
             patch("discovery.search", return_value=[]):
            self.assertEqual(self.service.query("recuperada", "web", job), ([], None))
        self.assertGreater(wait.call_args_list[0].args[0], 0)
        self.assertEqual(research.query_cooldown(self.connect), 0)

    def test_optional_brave_failure_preserves_original_search_error(self):
        from ddgs.exceptions import DDGSException

        original = DDGSException("free provider failed")
        with patch("ddgs.DDGS") as ddgs, patch("enrichers.brave_search", side_effect=RuntimeError("optional failed")):
            ddgs.return_value.text.side_effect = original
            with self.assertRaises(DDGSException) as caught:
                discovery.search("consulta")
        self.assertEqual(str(caught.exception), str(original))


if __name__ == "__main__":
    unittest.main()
