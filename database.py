"""SQLite-local / Neon-Postgres connection adapter for the Vitrine server.

Postgres mode deliberately supports only this application's known SQLite SQL
surface. Schema creation belongs to the reviewed SQL migration; arbitrary DDL is
rejected instead of being guessed or sent over a privileged connection.
"""
from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
import os
from pathlib import Path
import re
import sqlite3
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


SCHEMA_VERSION = 1
SCHEMA_NAME = "nexite"
_ADVISORY_LOCK_KEY = 84_623_810_351_173  # pilot-wide transaction serialization


class DatabaseError(RuntimeError):
    """Safe database failure message without DSN, password, or SQL details."""


class SchemaError(DatabaseError):
    """The installed Postgres schema is missing or unsupported."""


# The user-visible columns match the SQLite schema. _sequence is a private
# Postgres-only surrogate used where SQLite code previously relied on rowid.
_TABLES: dict[str, tuple[tuple[str, ...], str]] = {
    "leads": (("id", "data"), "id"),
    "settings": (("id", "data"), "id"),
    "events": (("id", "at", "lead_id", "title"), "id"),
    "commerce_config": (("id", "data"), "id"),
    "commerce_tasks": (("id", "task_key", "lead_id", "kind", "status", "attempts", "due_at", "error", "created_at"), "id"),
    "commerce_portals": (("token_hash", "lead_id", "expires_at", "phone", "verified_at"), "token_hash"),
    "commerce_orders": (("id", "lead_id", "version", "status", "data"), "id"),
    "commerce_messages": (("id", "lead_id", "direction", "at", "data"), "id"),
    "commerce_webhooks": (("id", "at"), "id"),
    "commerce_exceptions": (("id", "lead_id", "reason", "status", "at"), "id"),
    "commerce_simulations": (("id", "data"), "id"),
    "discovery_jobs": (("id", "data"), "id"),
    "cloud_rate_limits": (("id", "hits", "expires_at"), "id"),
}


_CORE_SCHEMA_SCRIPT = """
CREATE TABLE IF NOT EXISTS leads (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, lead_id TEXT, title TEXT);
"""

_COMMERCE_SCHEMA_SCRIPT = """
CREATE TABLE IF NOT EXISTS commerce_config(id INTEGER PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS commerce_tasks(id TEXT PRIMARY KEY, task_key TEXT UNIQUE NOT NULL,
  lead_id TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL, attempts INTEGER DEFAULT 0,
  due_at TEXT NOT NULL, error TEXT DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS commerce_portals(token_hash TEXT PRIMARY KEY, lead_id TEXT NOT NULL,
  expires_at TEXT NOT NULL, phone TEXT NOT NULL, verified_at TEXT);
CREATE TABLE IF NOT EXISTS commerce_orders(id TEXT PRIMARY KEY, lead_id TEXT NOT NULL,
  version INTEGER NOT NULL, status TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS commerce_messages(id TEXT PRIMARY KEY, lead_id TEXT NOT NULL,
  direction TEXT NOT NULL, at TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS commerce_webhooks(id TEXT PRIMARY KEY, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS commerce_exceptions(id TEXT PRIMARY KEY, lead_id TEXT,
  reason TEXT NOT NULL, status TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS commerce_simulations(id INTEGER PRIMARY KEY, data TEXT NOT NULL);
"""

_DISCOVERY_CREATE_SQL = "CREATE TABLE IF NOT EXISTS discovery_jobs (id TEXT PRIMARY KEY, data TEXT NOT NULL)"


def _normalize_script(sql: str) -> str:
    return re.sub(r"\s+", " ", sql).strip().rstrip(";").casefold()


_KNOWN_SCHEMA_SCRIPTS = frozenset(map(_normalize_script, (_CORE_SCHEMA_SCRIPT, _COMMERCE_SCHEMA_SCRIPT)))


def postgres_dsn(url: str) -> str:
    """Require TLS for remote Postgres while permitting local development DSNs."""
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("postgres", "postgresql") or not parts.hostname:
            raise ValueError
        local = parts.hostname.casefold() in ("localhost", "127.0.0.1", "::1")
        query = parse_qsl(parts.query, keep_blank_values=True)
        modes = [value.casefold() for key, value in query if key == "sslmode"]
        if modes and not local and modes[-1] in ("disable", "allow", "prefer"):
            raise ValueError
        if not modes:
            query.append(("sslmode", "disable" if local else "require"))
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
    except (TypeError, ValueError):
        raise ValueError("PostgreSQL URL must be valid and require TLS for remote hosts.") from None


def _translate_placeholders(sql: str) -> str:
    """Translate SQLite qmarks outside SQL strings/comments to psycopg %s."""
    out: list[str] = []
    i, n = 0, len(sql)
    state = "normal"
    dollar_end = ""
    while i < n:
        char = sql[i]
        if state == "single":
            out.append(char)
            if char == "'":
                if i + 1 < n and sql[i + 1] == "'":
                    out.append("'")
                    i += 1
                else:
                    state = "normal"
            i += 1
            continue
        if state == "double":
            out.append(char)
            if char == '"':
                if i + 1 < n and sql[i + 1] == '"':
                    out.append('"')
                    i += 1
                else:
                    state = "normal"
            i += 1
            continue
        if state == "line_comment":
            out.append(char)
            if char in "\r\n":
                state = "normal"
            i += 1
            continue
        if state == "block_comment":
            if sql.startswith("*/", i):
                out.append("*/")
                i += 2
                state = "normal"
            else:
                out.append(char)
                i += 1
            continue
        if state == "dollar":
            if sql.startswith(dollar_end, i):
                out.append(dollar_end)
                i += len(dollar_end)
                state = "normal"
            else:
                out.append(char)
                i += 1
            continue

        if sql.startswith("--", i):
            out.append("--")
            i += 2
            state = "line_comment"
        elif sql.startswith("/*", i):
            out.append("/*")
            i += 2
            state = "block_comment"
        elif char == "'":
            out.append(char)
            i += 1
            state = "single"
        elif char == '"':
            out.append(char)
            i += 1
            state = "double"
        elif char == "$":
            match = re.match(r"\$[A-Za-z_][A-Za-z0-9_]*\$|\$\$", sql[i:])
            if match:
                dollar_end = match.group(0)
                out.append(dollar_end)
                i += len(dollar_end)
                state = "dollar"
            else:
                out.append(char)
                i += 1
        elif char == "?":
            before = "".join(out)
            is_match = re.search(r"\bIS\s+$", before, flags=re.IGNORECASE)
            if is_match:
                out = [before[:is_match.start()]]
                out.append("IS NOT DISTINCT FROM %s")
            else:
                out.append("%s")
            i += 1
        else:
            out.append(char)
            i += 1
    return "".join(out)


def translate_sql(sql: str) -> str:
    """Translate the application's explicitly supported SQLite SQL patterns."""
    if not isinstance(sql, str):
        raise TypeError("SQL statement must be text")
    statement = sql.strip()
    if re.match(r"^BEGIN\s+IMMEDIATE\s*;?\s*$", statement, re.IGNORECASE):
        return "BEGIN IMMEDIATE"  # handled by PostgresConnection, never sent to PG
    if re.match(r"^(?:PRAGMA|VACUUM|ATTACH|DETACH)\b", statement, re.IGNORECASE):
        raise DatabaseError("SQLite-only maintenance SQL is unavailable on PostgreSQL.")

    replace = re.match(r"^INSERT\s+OR\s+REPLACE\s+INTO\s+([A-Za-z_][A-Za-z0-9_]*)\s*(?:\(([^)]*)\))?\s*(.*)$", statement, re.IGNORECASE | re.DOTALL)
    ignore = re.match(r"^INSERT\s+OR\s+IGNORE\s+INTO\s+([A-Za-z_][A-Za-z0-9_]*)(\s*\([^)]*\))?\s*(.*)$", statement, re.IGNORECASE | re.DOTALL)
    if replace:
        table = replace.group(1).casefold()
        registry = _TABLES.get(table)
        if not registry:
            raise DatabaseError("SQLite replace is unsupported for this table.")
        columns, primary_key = registry
        explicit_columns = replace.group(2)
        names = tuple(c.strip().strip('"`[]').casefold() for c in explicit_columns.split(",")) if explicit_columns else columns
        if not names or any(name not in columns for name in names) or primary_key not in names:
            raise DatabaseError("SQLite replace columns do not match the installed schema.")
        updates = [f"{name}=EXCLUDED.{name}" for name in names if name != primary_key]
        updates.append(f"_sequence=nextval(pg_get_serial_sequence('{SCHEMA_NAME}.{table}','_sequence'))")
        prefix = f"INSERT INTO {table} ({', '.join(names)}) {replace.group(3)}"
        statement = prefix.rstrip().rstrip(";") + f" ON CONFLICT ({primary_key}) DO UPDATE SET " + ", ".join(updates)
    elif ignore:
        table = ignore.group(1).casefold()
        registry = _TABLES.get(table)
        if not registry:
            raise DatabaseError("SQLite ignore is unsupported for this table.")
        columns, _primary_key = registry
        explicit_columns = ignore.group(2)
        target = explicit_columns or f" ({', '.join(columns)})"
        statement = f"INSERT INTO {table}{target} {ignore.group(3)}".rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
    else:
        insert = re.match(r"^INSERT\s+INTO\s+([A-Za-z_][A-Za-z0-9_]*)(\s*\([^)]*\))?\s*(.*)$", statement, re.IGNORECASE | re.DOTALL)
        if insert and insert.group(1).casefold() in _TABLES and not insert.group(2):
            table = insert.group(1).casefold()
            columns, _primary_key = _TABLES[table]
            statement = f"INSERT INTO {table} ({', '.join(columns)}) {insert.group(3)}"

    statement = re.sub(r"\browid\b", "_sequence", statement, flags=re.IGNORECASE)
    select_all = re.match(r"^(\s*SELECT\s+)\*\s+(FROM\s+)([A-Za-z_][A-Za-z0-9_]*)\b", statement, re.IGNORECASE)
    if select_all and select_all.group(3).casefold() in _TABLES:
        table = select_all.group(3).casefold()
        columns, _primary_key = _TABLES[table]
        statement = f"{select_all.group(1)}{', '.join(columns)} {select_all.group(2)}{select_all.group(3)}" + statement[select_all.end():]
    return _translate_placeholders(statement)


class Row(Mapping):
    """Mapping-like row with SQLite-compatible integer and name indexing."""
    __slots__ = ("_names", "_values", "_index")

    def __init__(self, names: tuple[str, ...], values: tuple[object, ...]):
        self._names = names
        self._values = values
        self._index = {name: index for index, name in enumerate(names)}

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return self._values[self._index[key]]

    def __iter__(self) -> Iterator[str]:
        return iter(self._names)

    def __len__(self) -> int:
        return len(self._names)


class Cursor:
    def __init__(self, cursor):
        self._cursor = cursor
        self._names = tuple(column.name for column in (cursor.description or ()))

    @property
    def rowcount(self):
        return self._cursor.rowcount

    def _row(self, values):
        return None if values is None else Row(self._names, tuple(values))

    def fetchone(self):
        return self._row(self._cursor.fetchone())

    def fetchall(self):
        return [self._row(row) for row in self._cursor.fetchall()]

    def __iter__(self):
        for values in self._cursor:
            yield self._row(values)


class PostgresConnection:
    """Small SQL adapter; the global transaction lock is a deliberate pilot ceiling."""
    def __init__(self, connection):
        self._connection = connection

    def _in_transaction(self) -> bool:
        return self._connection.info.transaction_status != 0  # libpq IDLE == 0

    def _begin(self):
        if self._in_transaction():
            return
        try:
            self._connection.execute("SET LOCAL statement_timeout = '30s'")
            self._connection.execute("SET LOCAL lock_timeout = '25s'")
            self._connection.execute("SELECT pg_advisory_xact_lock(%s)", (_ADVISORY_LOCK_KEY,))
            self._connection.execute("SET LOCAL search_path TO nexite, pg_catalog")
        except Exception:
            raise DatabaseError("PostgreSQL transaction setup failed.") from None

    def execute(self, sql: str, params=()):
        if sql == "BEGIN IMMEDIATE":
            self._begin()
            return Cursor(_empty_cursor())
        if re.match(r"^\s*(?:CREATE|ALTER|DROP|TRUNCATE|GRANT|REVOKE|COMMENT)\b", sql, re.IGNORECASE):
            if _normalize_script(sql) != _normalize_script(_DISCOVERY_CREATE_SQL):
                raise SchemaError("Unrecognized DDL; apply a reviewed migration instead.")
            self._validate_schema()
            return Cursor(_empty_cursor())
        self._begin()
        statement = translate_sql(sql)
        try:
            return Cursor(self._connection.execute(statement, params or ()))
        except Exception:
            # Driver errors can include DSNs and server details; keep them out of HTTP responses.
            raise DatabaseError("PostgreSQL operation failed.") from None

    def executescript(self, sql: str):
        if _normalize_script(sql) not in _KNOWN_SCHEMA_SCRIPTS:
            raise SchemaError("Unrecognized schema script; apply a reviewed migration instead.")
        self._validate_schema()

    def _validate_schema(self):
        self._begin()
        try:
            cursor = self._connection.execute(
                "SELECT 1 FROM nexite.schema_migrations WHERE version = %s", (SCHEMA_VERSION,)
            )
            if cursor.fetchone() is None:
                raise SchemaError("Required Nexite Postgres schema version is not installed.")
        except SchemaError:
            raise
        except Exception:
            raise SchemaError("Required Nexite Postgres schema version is not installed.") from None

    def commit(self):
        try:
            self._connection.commit()
        except Exception:
            raise DatabaseError("PostgreSQL commit failed.") from None

    def rollback(self):
        try:
            self._connection.rollback()
        except Exception:
            raise DatabaseError("PostgreSQL rollback failed.") from None

    def close(self):
        self._connection.close()


class _EmptyCursor:
    description = None
    rowcount = 0

    def fetchone(self):
        return None

    def fetchall(self):
        return []

    def __iter__(self):
        return iter(())


def _empty_cursor():
    return _EmptyCursor()


@contextmanager
def open_database(path: str | Path):
    """Open one transaction-scoped database connection.

    SQLite remains the default for local use. Set NEXITE_DATABASE_URL (preferred)
    or DATABASE_URL on the server to use the private Neon/Postgres schema.
    """
    dsn = os.environ.get("NEXITE_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not dsn:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path, timeout=30)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()
        return

    try:
        import psycopg
    except ImportError:
        raise DatabaseError("PostgreSQL mode requires psycopg 3 to be installed.") from None
    safe_dsn = postgres_dsn(dsn)
    try:
        connection = psycopg.connect(
            safe_dsn,
            autocommit=False,
            prepare_threshold=None,
            connect_timeout=10,
        )
    except Exception:
        raise DatabaseError("PostgreSQL connection failed.") from None
    db = PostgresConnection(connection)
    try:
        yield db
        db.commit()
    except Exception:
        try:
            db.rollback()
        except DatabaseError:
            pass
        raise
    finally:
        db.close()
