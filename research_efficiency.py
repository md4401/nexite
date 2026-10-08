"""Small, persistent helpers for discovery query and candidate reuse."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import sqlite3
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


WORKFLOW_VERSION = 2
SNAPSHOT_TTL = timedelta(days=7)
QUERY_CACHE_LIMIT = 64
_TRACKING = frozenset({
    "gclid", "dclid", "gbraid", "wbraid", "fbclid", "igshid", "msclkid",
    "mc_cid", "mc_eid", "_ga", "_gl", "vero_id", "oly_anon_id",
    "_hsenc", "_hsmi", "mkt_tok",
})


def canonical_url(url: str) -> str:
    """Drop known tracking parameters while preserving identity-bearing query data."""
    original = str(url).strip()
    try:
        parts = urlsplit(original)
        port = parts.port
    except ValueError:
        return original
    query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
             if key.casefold() not in _TRACKING and not key.casefold().startswith("utm_")]
    host = parts.hostname.lower() if parts.hostname else ""
    if ":" in host:
        host = f"[{host}]"
    if port and not ((parts.scheme.lower() == "http" and port == 80)
                     or (parts.scheme.lower() == "https" and port == 443)):
        host += f":{port}"
    if parts.username or parts.password:
        auth = parts.username or ""
        if parts.password:
            auth += ":" + parts.password
        host = auth + "@" + host
    return urlunsplit((parts.scheme.lower(), host, parts.path, urlencode(query), ""))


def query_key(query: str, source: str, page: int) -> str:
    """Build a non-PII memo key; quoted phrase boundaries remain significant."""
    normalized = " ".join(str(query).split()).casefold()
    source_key = " ".join(str(source).split()).casefold()
    page_key = int(page)
    digest = hashlib.sha256(f"{source_key}\0{page_key}\0{normalized}".encode()).hexdigest()
    return f"{source_key}:{page_key}:{digest}"


def cached_query(job: dict, key: str, now=None) -> list | None:
    return _cached_query(job, key, now)


def remember_query(job: dict, key: str, rows: list) -> None:
    """Remember successful rows (including an empty result), retaining source timestamps."""
    if not isinstance(rows, list) or not isinstance(job, dict):
        return
    cache = job.setdefault("_query_cache", {})
    if not isinstance(cache, dict):
        cache = job["_query_cache"] = {}
    source = str(key).split(":", 1)[0][:40]
    cache.pop(key, None)
    at = _utc_now()
    cache[key] = {"source": source, "at": at.isoformat(),
                  "expires_at": (at + SNAPSHOT_TTL).isoformat(), "rows": deepcopy(rows)}
    while len(cache) > QUERY_CACHE_LIMIT:
        del cache[next(iter(cache))]


def reserve_query_slot(connect, provider: str = "web", interval: float = 1.0,
                       clock=time.time) -> float:
    """Atomically reserve a provider slot across workers; return seconds to wait."""
    if isinstance(interval, bool) or not isinstance(interval, (int, float)) or interval < 0:
        raise ValueError("interval must be a non-negative number")
    provider_key = _provider_key("research-query:", provider)
    now = float(clock())
    interval = float(interval)
    with connect() as db:
        if isinstance(db, sqlite3.Connection):
            db.execute("CREATE TABLE IF NOT EXISTS cloud_rate_limits "
                       "(id TEXT PRIMARY KEY, hits INTEGER NOT NULL, expires_at REAL NOT NULL)")
        scheduled_end = db.execute(
            "INSERT INTO cloud_rate_limits(id,hits,expires_at) VALUES(?,1,?) "
            "ON CONFLICT(id) DO UPDATE SET "
            "hits=cloud_rate_limits.hits+1, "
            "expires_at=(CASE WHEN cloud_rate_limits.expires_at>excluded.expires_at-? "
            "THEN cloud_rate_limits.expires_at ELSE excluded.expires_at-? END)+? "
            "RETURNING expires_at",
            (provider_key, now + interval, interval, interval, interval),
        ).fetchone()[0]
    return max(0.0, float(scheduled_end) - interval - now)


def query_cooldown(connect, provider: str = "web", clock=time.time) -> float:
    """Return the remaining shared provider cooldown, if any."""
    now = float(clock())
    with connect() as db:
        if isinstance(db, sqlite3.Connection):
            db.execute("CREATE TABLE IF NOT EXISTS cloud_rate_limits "
                       "(id TEXT PRIMARY KEY, hits INTEGER NOT NULL, expires_at REAL NOT NULL)")
        row = db.execute("SELECT expires_at FROM cloud_rate_limits WHERE id=?",
                          (_provider_key("research-backoff:", provider),)).fetchone()
    return max(0.0, float(row[0]) - now) if row else 0.0


def record_query_failure(connect, provider: str = "web", base_delay: float = 5.0,
                         max_delay: float = 30.0, clock=time.time) -> float:
    """Increase a shared, capped exponential cooldown after provider failures."""
    if (isinstance(base_delay, bool) or isinstance(max_delay, bool)
            or not isinstance(base_delay, (int, float)) or not isinstance(max_delay, (int, float))
            or base_delay < 0 or max_delay < base_delay):
        raise ValueError("cooldown delays must be non-negative and max_delay >= base_delay")
    now = float(clock())
    key = _provider_key("research-backoff:", provider)
    with connect() as db:
        if isinstance(db, sqlite3.Connection):
            db.execute("CREATE TABLE IF NOT EXISTS cloud_rate_limits "
                       "(id TEXT PRIMARY KEY, hits INTEGER NOT NULL, expires_at REAL NOT NULL)")
        failures = int(db.execute(
            "INSERT INTO cloud_rate_limits(id,hits,expires_at) VALUES(?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET hits=cloud_rate_limits.hits+1 "
            "RETURNING hits", (key, 1, now)).fetchone()[0])
        delay = min(float(max_delay), float(base_delay) * (2 ** min(failures - 1, 30)))
        db.execute("UPDATE cloud_rate_limits SET expires_at=? WHERE id=?", (now + delay, key))
    return delay


def clear_query_failures(connect, provider: str = "web") -> None:
    """Clear the shared provider cooldown after a successful search."""
    with connect() as db:
        db.execute("DELETE FROM cloud_rate_limits WHERE id=?",
                   (_provider_key("research-backoff:", provider),))


def _provider_key(prefix: str, provider: str) -> str:
    digest = hashlib.sha256(str(provider).strip().casefold().encode()).hexdigest()
    return prefix + digest


def candidate_snapshot(candidate: dict, now=None) -> dict:
    """Create a v2 snapshot without Maps response content or verified/manual facts."""
    at = _as_datetime(candidate.get("researched_at") or now)
    expires = _as_datetime(candidate.get("site_expires_at")) if candidate.get("site_expires_at") else at + SNAPSHOT_TTL
    saved = deepcopy(candidate)
    saved.pop("maps", None)
    saved.pop("maps_url", None)
    saved.pop("place_id", None)
    if isinstance(saved.get("sources"), list):
        saved["sources"] = [source for source in saved["sources"]
                            if isinstance(source, dict) and source.get("source") != "maps"]
    if isinstance(saved.get("facts"), list):
        saved["facts"] = [fact for fact in saved["facts"] if isinstance(fact, dict)
                          and not fact.get("verified") and fact.get("origin") != "manual"]
    return {
        "workflow_version": WORKFLOW_VERSION,
        "at": at.isoformat(),
        "expires_at": expires.isoformat(),
        "data": saved,
    }


def reusable_candidate(lead: dict, candidate: dict, city: str, match, now=None) -> dict | None:
    """Return a fresh matching v2 snapshot, preserving its original timestamps."""
    if not isinstance(lead, dict) or not isinstance(candidate, dict):
        return None
    discovery = lead.get("discovery") if isinstance(lead.get("discovery"), dict) else {}
    snapshot = discovery.get("research_snapshot")
    if not isinstance(snapshot, dict) or snapshot.get("workflow_version") != WORKFLOW_VERSION:
        return None
    if (lead.get("force_refresh") or discovery.get("force_refresh") or candidate.get("force_refresh")
            or candidate.get("job_force_refresh")):
        return None
    saved_candidate = snapshot.get("data")
    if not isinstance(saved_candidate, dict):
        return None
    if not snapshot.get("at") or not snapshot.get("expires_at"):
        return None
    try:
        at, expires = _as_datetime(snapshot.get("at")), _as_datetime(snapshot.get("expires_at"))
        current = _as_datetime(now)
    except (TypeError, ValueError, OverflowError):
        return None
    if at > current or expires <= current or current - at > SNAPSHOT_TTL or expires - at > SNAPSHOT_TTL:
        return None
    status = _candidate_status(saved_candidate)
    if status not in ("no_site_found", "with_site"):
        return None
    if status == "no_site_found" and saved_candidate.get("website_check_complete") is not True:
        return None
    try:
        if match(candidate, lead, city) != "same" or match(saved_candidate, lead, city) != "same":
            return None
    except Exception:
        return None
    return deepcopy(snapshot)


def _candidate_status(candidate: dict) -> str:
    verdict = candidate.get("site_verdict")
    status = verdict.get("status") if isinstance(verdict, dict) else ""
    return status if status in ("no_site_found", "with_site") else ""


def _cached_query(job: dict, key: str, now=None) -> list | None:
    cache = job.get("_query_cache")
    entry = cache.get(key) if isinstance(cache, dict) else None
    if not isinstance(entry, dict) or not isinstance(entry.get("rows"), list):
        return None
    if not entry.get("at") or not entry.get("expires_at"):
        return None
    try:
        at, expires, current = (_as_datetime(entry["at"]), _as_datetime(entry["expires_at"]), _as_datetime(now))
    except (TypeError, ValueError, OverflowError):
        return None
    if at > current or expires <= current or current - at > SNAPSHOT_TTL or expires - at > SNAPSHOT_TTL:
        return None
    return deepcopy(entry["rows"])


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_datetime(value=None) -> datetime:
    if value is None:
        return _utc_now()
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return datetime.fromtimestamp(value, timezone.utc)
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
    raise TypeError("unsupported timestamp")
