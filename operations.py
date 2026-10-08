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
from datetime import datetime, timezone
from urllib.parse import urlsplit


# ponytail: fixed 15-minute delay threshold; tune from observed research durations if it proves noisy.
_HEALTH_DELAY_SECONDS = 15 * 60


def _health_datetime(value):
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
        except ValueError:
            return None
    else:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _age_seconds(record, fields, instant):
    for field in fields:
        then = _health_datetime(record.get(field))
        if then is not None:
            return max(0, int((instant - then).total_seconds()))
    return None


def _task_cause(task):
    text = str(task.get('error') or '').casefold()
    if task.get('status') == 'reconcile' or any(word in text for word in ('provedor', 'integração', 'integracao', 'execução interrompida')):
        return 'revisão', 'Confira a execução e o provedor antes de repetir.'
    if any(word in text for word in ('configura', 'desativad', 'habilita', 'https público', 'https publico', 'oferta aprovada', 'vitrine_live')):
        return 'configuração', 'Revise as configurações necessárias para esta tarefa.'
    if any(word in text for word in ('conteúdo', 'conteudo', 'dados', 'telefone', 'qualific', 'versão', 'versao', 'pedido')):
        return 'dados', 'Revise os dados e a aprovação associados à tarefa.'
    return 'erro', 'Revise a tarefa e decida se ela pode ser retomada.'


def operational_health(tasks, jobs, orders, now=None):
    """Summarize actionable workflow delays without inferring worker health."""
    instant = _health_datetime(now) if now is not None else datetime.now(timezone.utc)
    if instant is None:
        raise ValueError('now must be an ISO timestamp or datetime')
    tasks = tasks if isinstance(tasks, (list, tuple)) else ()
    jobs = jobs if isinstance(jobs, (list, tuple)) else ()
    orders = orders if isinstance(orders, (list, tuple)) else ()
    items = []

    for task in tasks:
        if not isinstance(task, dict) or task.get('status') not in ('blocked', 'failed', 'reconcile'):
            continue
        cause, action = _task_cause(task)
        item = {'type': 'task', 'status': task['status'], 'kind': str(task.get('kind') or 'task'),
                'age_seconds': _age_seconds(task, ('created_at', 'due_at'), instant),
                'next_action': action, 'error': cause}
        if task.get('id') is not None:
            item['id'] = str(task['id'])
        if task.get('lead_id') is not None:
            item['lead_id'] = str(task['lead_id'])
        items.append(item)

    for job in jobs:
        if not isinstance(job, dict) or job.get('status') not in ('queued', 'running'):
            continue
        phase = str(job.get('phase') or '').casefold()
        if job.get('status') == 'queued' and ('pausada para continuar' in phase or 'aguardando retomada' in phase):
            continue
        age = _age_seconds(job, ('queued_at', 'created_at'), instant)
        lease = _health_datetime(job.get('lease_until'))
        expired_lease = job.get('status') == 'running' and lease is not None and lease <= instant
        delayed = (job.get('status') == 'queued' and age is not None and age >= _HEALTH_DELAY_SECONDS) or expired_lease
        if job.get('status') == 'running' and lease is None and age is not None and age >= _HEALTH_DELAY_SECONDS:
            delayed = True
        if not delayed:
            continue
        item = {'type': 'research', 'status': job['status'], 'kind': 'research', 'age_seconds': age,
                'next_action': 'Confira o andamento e o histórico da pesquisa; a idade não confirma falha do worker.'}
        if job.get('id') is not None:
            item['id'] = str(job['id'])
        items.append(item)

    for order in orders:
        if not isinstance(order, dict) or order.get('status') != 'paid':
            continue
        item = {'type': 'order', 'status': 'paid', 'kind': 'delivery',
                'age_seconds': _age_seconds(order, ('paid_at', 'at'), instant),
                'next_action': 'Confira a tarefa de publicação e conclua a entrega.'}
        if order.get('id') is not None:
            item['id'] = str(order['id'])
        if order.get('lead_id') is not None:
            item['lead_id'] = str(order['lead_id'])
        items.append(item)

    counts = {'tasks': sum(item['type'] == 'task' for item in items),
              'jobs': sum(item['type'] == 'research' for item in items),
              'orders': sum(item['type'] == 'order' for item in items), 'actionable': len(items)}
    return {'status': 'attention' if items else 'ok', 'counts': counts, 'items': items}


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
