"""Small local operations helpers for SQLite and production configuration."""
from __future__ import annotations

import argparse
from collections import OrderedDict, deque
from contextlib import closing
import ipaddress
import json
import math
import os
from pathlib import Path
import sqlite3
import stat
import threading
import time
from urllib.parse import urlsplit


def _same_file(source, target):
    if source.resolve() == target.resolve():
        return True
    try:
        return source.exists() and target.exists() and os.path.samefile(source, target)
    except OSError:
        return False


def _reserve_target(path):
    if not path.parent.is_dir():
        raise FileNotFoundError(f'Target directory does not exist: {path.parent}')
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    if os.name != 'nt':
        try:
            os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
        except OSError:
            pass


def _readonly_connection(path):
    uri = path.resolve().as_uri() + '?mode=ro'
    return sqlite3.connect(uri, uri=True)


def _integrity_check(path):
    with closing(_readonly_connection(path)) as db:
        result = [row[0] for row in db.execute('PRAGMA integrity_check')]
    if result != ['ok']:
        raise sqlite3.DatabaseError('SQLite integrity_check failed: ' + '; '.join(result[:5]))


def _copy_database(source, target):
    created = False
    try:
        _reserve_target(target)
        created = True
        with closing(_readonly_connection(source)) as src, closing(sqlite3.connect(target)) as dst:
            src.backup(dst)
        if os.name != 'nt':
            try:
                os.chmod(target, stat.S_IRUSR | stat.S_IWUSR)
            except OSError:
                pass
        _integrity_check(target)
    except Exception:
        if created:
            try:
                target.unlink()
            except FileNotFoundError:
                pass
        raise


def backup_database(source: Path, target: Path):
    source, target = Path(source), Path(target)
    if not source.is_file():
        raise FileNotFoundError(f'Source database does not exist: {source}')
    if _same_file(source, target):
        raise ValueError('Source and target must be different files.')
    _copy_database(source, target)
    return target


def restore_database(backup: Path, target: Path):
    backup, target = Path(backup), Path(target)
    if not backup.is_file():
        raise FileNotFoundError(f'Backup database does not exist: {backup}')
    if _same_file(backup, target):
        raise ValueError('Backup and target must be different files.')
    _integrity_check(backup)
    _copy_database(backup, target)
    return target


class RateLimiter:
    def __init__(self, max_keys=10_000):
        if isinstance(max_keys, bool) or not isinstance(max_keys, int) or max_keys < 1:
            raise ValueError('max_keys must be a positive integer')
        self._max_keys = max_keys
        self._entries = OrderedDict()
        self._lock = threading.Lock()

    def allow(self, key, limit=20, window=60, record=True):
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError('limit must be a positive integer')
        if isinstance(window, bool) or not isinstance(window, (int, float)) or not math.isfinite(window) or window <= 0:
            raise ValueError('window must be positive')
        instant = time.monotonic()
        with self._lock:
            hits = self._entries.pop(key, deque())
            while hits and instant - hits[0] >= window:
                hits.popleft()
            allowed = len(hits) < limit
            if allowed and record:
                hits.append(instant)
            self._entries[key] = hits
            if len(self._entries) > self._max_keys:
                self._entries.popitem(last=False)
            return allowed


def _loopback(host):
    raw = str(host or '').strip()
    parsed = urlsplit('//' + raw)
    name = (parsed.hostname or '').rstrip('.').lower()
    if name == 'localhost' or name.endswith('.localhost'):
        return True
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False


def verify_production_config(host, env=None):
    env = os.environ if env is None else env
    if _loopback(host):
        return []
    issues = []
    if len(str(env.get('VITRINE_OPERATOR_PASSWORD', ''))) < 16:
        issues.append('VITRINE_OPERATOR_PASSWORD must contain at least 16 characters for non-loopback hosts.')

    base = str(env.get('VITRINE_PUBLIC_BASE', '')).strip()
    try:
        parsed = urlsplit(base)
        valid_base = (parsed.scheme == 'https' and bool(parsed.hostname) and not any(c.isspace() for c in parsed.netloc)
                      and not parsed.username
                      and not parsed.password and parsed.path in ('', '/')
                      and not parsed.netloc.endswith(':') and not parsed.query and not parsed.fragment
                      and parsed.port != 0)
        if parsed.port is not None and not 1 <= parsed.port <= 65535:
            valid_base = False
    except ValueError:
        valid_base = False
    if not valid_base:
        issues.append('VITRINE_PUBLIC_BASE must be a valid HTTPS origin.')
    if len(str(env.get('VITRINE_SESSION_SECRET', ''))) < 32:
        issues.append('VITRINE_SESSION_SECRET must contain at least 32 characters.')
    return issues


def main(argv=None):
    parser = argparse.ArgumentParser(description='SQLite backup and restore operations')
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('backup', 'restore'):
        command = commands.add_parser(name)
        command.add_argument('--source', required=True, type=Path)
        command.add_argument('--target', required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        output = (backup_database if args.command == 'backup' else restore_database)(args.source, args.target)
        print(json.dumps({'ok': True, 'command': args.command, 'target': str(output)}))
        return 0
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    raise SystemExit(main())
