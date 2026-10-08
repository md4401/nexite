import os
import sqlite3
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import database


class _FakeCursor:
    description = None
    rowcount = 1

    def fetchone(self):
        return (1,)

    def fetchall(self):
        return [(1,)]

    def __iter__(self):
        return iter(((1,),))


class _FakeInfo:
    transaction_status = 0


class _FakePgConnection:
    def __init__(self):
        self.info = _FakeInfo()
        self.calls = []
        self.closed = False

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        self.info.transaction_status = 2
        return _FakeCursor()

    def commit(self):
        self.calls.append(("COMMIT", ()))
        self.info.transaction_status = 0

    def rollback(self):
        self.calls.append(("ROLLBACK", ()))
        self.info.transaction_status = 0

    def close(self):
        self.closed = True


class DatabaseAdapterTests(unittest.TestCase):
    def test_sqlite_remains_default_and_uses_sqlite_row_behavior(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {}, clear=True):
            path = Path(temp) / "nested" / "local.sqlite3"
            with database.open_database(path) as db:
                db.execute("CREATE TABLE sample (id INTEGER, value TEXT)")
                db.execute("INSERT INTO sample VALUES (?, ?)", (7, "local"))
            with database.open_database(path) as db:
                row = db.execute("SELECT id, value FROM sample").fetchone()
                self.assertEqual(row[0], 7)
                self.assertEqual(row["value"], "local")

    def test_postgres_dsn_requires_tls_for_remote_and_allows_local_testing(self):
        remote = "postgresql://nexite_app:pw@pool.example.test:6543/postgres"
        self.assertIn("sslmode=require", database.postgres_dsn(remote))
        self.assertIn("sslmode=require", database.postgres_dsn(remote + "?application_name=nexite"))
        with self.assertRaises(ValueError):
            database.postgres_dsn(remote + "?sslmode=disable")
        local = database.postgres_dsn("postgresql://app:pw@localhost:5432/test")
        self.assertIn("sslmode=disable", local)
        self.assertEqual(database.postgres_dsn("postgresql://app:pw@localhost:5432/test?sslmode=require").split("?")[1], "sslmode=require")

    def test_translates_known_sqlite_conflict_rowid_and_null_syntax(self):
        converted = database.translate_sql("INSERT OR IGNORE INTO commerce_config VALUES (1, ?)")
        self.assertEqual(converted, "INSERT INTO commerce_config (id, data) VALUES (1, %s) ON CONFLICT DO NOTHING")
        replaced = database.translate_sql("INSERT OR REPLACE INTO leads VALUES (?, ?)")
        self.assertIn("INSERT INTO leads (id, data) VALUES (%s, %s)", replaced)
        self.assertIn("ON CONFLICT (id) DO UPDATE SET data=EXCLUDED.data", replaced)
        self.assertIn("_sequence=nextval(pg_get_serial_sequence('nexite.leads','_sequence'))", replaced)
        self.assertEqual(database.translate_sql("SELECT * FROM events ORDER BY rowid DESC LIMIT ?"),
                         "SELECT id, at, lead_id, title FROM events ORDER BY _sequence DESC LIMIT %s")
        self.assertEqual(database.translate_sql("INSERT INTO commerce_webhooks VALUES (?, ?)"),
                         "INSERT INTO commerce_webhooks (id, at) VALUES (%s, %s)")
        self.assertEqual(database.translate_sql("INSERT INTO cloud_rate_limits VALUES (?, ?, ?)"),
                         "INSERT INTO cloud_rate_limits (id, hits, expires_at) VALUES (%s, %s, %s)")
        self.assertEqual(database.translate_sql("SELECT * FROM commerce_tasks WHERE status=?"),
                         "SELECT id, task_key, lead_id, kind, status, attempts, due_at, error, created_at FROM commerce_tasks WHERE status=%s")
        self.assertEqual(database.translate_sql("SELECT id FROM commerce_exceptions WHERE lead_id IS ?"),
                         "SELECT id FROM commerce_exceptions WHERE lead_id IS NOT DISTINCT FROM %s")
        self.assertEqual(database.translate_sql("SELECT id FROM t WHERE first=? AND second IS ?"),
                         "SELECT id FROM t WHERE first=%s AND second IS NOT DISTINCT FROM %s")

    def test_placeholder_translation_does_not_touch_literals_or_comments(self):
        sql = "SELECT '?', \"?\" FROM t WHERE id=? -- ? comment\nAND note='it''s ?' /* ? block */"
        self.assertEqual(database.translate_sql(sql),
                         "SELECT '?', \"?\" FROM t WHERE id=%s -- ? comment\nAND note='it''s ?' /* ? block */")
        dollar_quoted = "SELECT $$?$$, $body$?$body$, ?"
        self.assertEqual(database.translate_sql(dollar_quoted), "SELECT $$?$$, $body$?$body$, %s")

    def test_rejects_unknown_sqlite_emulation_and_unregistered_replace(self):
        with self.assertRaises(database.DatabaseError):
            database.translate_sql("PRAGMA integrity_check")
        with self.assertRaises(database.DatabaseError):
            database.translate_sql("INSERT OR REPLACE INTO arbitrary_table VALUES (?)")

    def test_row_supports_mapping_and_positional_indexing(self):
        row = database.Row(("id", "value"), (9, "data"))
        self.assertEqual(row[0], 9)
        self.assertEqual(row["value"], "data")
        self.assertEqual(dict(row), {"id": 9, "value": "data"})

    def test_postgres_uses_transaction_lock_private_search_path_and_resets_after_commit(self):
        fake_connection = _FakePgConnection()
        connect = unittest.mock.Mock(return_value=fake_connection)
        fake_psycopg = types.SimpleNamespace(connect=connect)
        with patch.dict(os.environ, {"NEXITE_DATABASE_URL": "postgresql://app:pw@pool.example.test:6543/postgres"}, clear=True), \
             patch.dict(sys.modules, {"psycopg": fake_psycopg}):
            with database.open_database(Path("unused.sqlite3")) as db:
                db.execute("SELECT ?", (1,))
                db.commit()
                db.execute("SELECT ?", (2,))
        connect.assert_called_once()
        self.assertEqual(connect.call_args.kwargs, {
            "autocommit": False,
            "prepare_threshold": None,
            "connect_timeout": 10,
        })
        self.assertIn("sslmode=require", connect.call_args.args[0])
        statements = [sql for sql, _params in fake_connection.calls]
        self.assertEqual(statements.count("SET LOCAL statement_timeout = '30s'"), 2)
        self.assertEqual(statements.count("SET LOCAL lock_timeout = '25s'"), 2)
        self.assertEqual(statements.count("SELECT pg_advisory_xact_lock(%s)"), 2)
        self.assertEqual(statements.count("SET LOCAL search_path TO nexite, pg_catalog"), 2)
        for index, statement in enumerate(statements):
            if statement == "SELECT pg_advisory_xact_lock(%s)":
                self.assertEqual(statements[index - 2:index], [
                    "SET LOCAL statement_timeout = '30s'",
                    "SET LOCAL lock_timeout = '25s'",
                ])
        self.assertTrue(fake_connection.closed)

    def test_postgres_schema_scripts_are_allowlisted_and_version_checked(self):
        fake_connection = _FakePgConnection()
        db = database.PostgresConnection(fake_connection)
        db.executescript(database._CORE_SCHEMA_SCRIPT)
        self.assertIn(("SELECT 1 FROM nexite.schema_migrations WHERE version = %s", (database.SCHEMA_VERSION,)), fake_connection.calls)
        db.execute(database._DISCOVERY_CREATE_SQL)
        with self.assertRaises(database.SchemaError):
            db.executescript("DROP TABLE leads;")
        with self.assertRaises(database.SchemaError):
            db.executescript(database._COMMERCE_SCHEMA_SCRIPT + "CREATE TABLE injected(x text);")
        with self.assertRaises(database.SchemaError):
            db.execute("DROP TABLE leads")

    def test_postgres_driver_errors_do_not_expose_credentials(self):
        fake_psycopg = types.SimpleNamespace(connect=unittest.mock.Mock(side_effect=RuntimeError("connection failed for postgres://user:secret@example.test")))
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://user:secret@example.test/db"}, clear=True), \
             patch.dict(sys.modules, {"psycopg": fake_psycopg}):
            with self.assertRaises(database.DatabaseError) as error:
                with database.open_database("unused.sqlite3"):
                    pass
        self.assertNotIn("secret", str(error.exception))
        self.assertNotIn("example.test", str(error.exception))

    def test_postgres_transaction_setup_errors_are_sanitized(self):
        class BrokenConnection(_FakePgConnection):
            def execute(self, sql, params=()):
                raise RuntimeError("postgres://user:secret@example.test password rejected")

        db = database.PostgresConnection(BrokenConnection())
        with self.assertRaises(database.DatabaseError) as error:
            db.execute("SELECT 1")
        self.assertNotIn("secret", str(error.exception))
        self.assertNotIn("example.test", str(error.exception))


if __name__ == "__main__":
    unittest.main()
