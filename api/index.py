"""Vercel entrypoint; persistent state lives in Postgres, never in /tmp."""
import os
import secrets
import time
from urllib.parse import urlparse

import server
import operations
import research_schedule


def configuration_issues():
    issues = operations.verify_production_config('0.0.0.0')
    if not (os.environ.get('NEXITE_DATABASE_URL') or os.environ.get('DATABASE_URL')):
        issues.append('Conexão Postgres pendente.')
    return issues


def tick():
    deadline = time.monotonic() + 220
    with server.connect() as db:
        # Expired external executions need reconciliation, never a blind resend.
        db.execute("UPDATE commerce_tasks SET status='reconcile',error='Execução interrompida; conferir o provedor.' WHERE status='running' AND kind IN ('reply','checkout') AND due_at<?", (server.now(),))
        db.execute("UPDATE commerce_tasks SET status='queued' WHERE status='running' AND kind IN ('prepare','publish') AND due_at<?", (server.now(),))
        import json
        stored = json.loads(db.execute('SELECT data FROM commerce_config WHERE id=1').fetchone()[0])
        stored['last_tick_at'] = server.now()
        db.execute('UPDATE commerce_config SET data=? WHERE id=1', (json.dumps(stored),))
        cfg = server.COMMERCE.config(db) | server.settings(db)
    server.COMMERCE.scan()
    tasks = 0
    while tasks < 10 and time.monotonic() < deadline - 60 and server.COMMERCE.run_once():
        tasks += 1
    server.DISCOVERY.prune()
    # Stored research is only read when a run can actually be due.
    due = cfg.get('enabled') and cfg.get('research_enabled') and (cfg.get('next_research_at') or '') <= server.now()
    scheduled = research_schedule.plan(cfg, server.DISCOVERY.jobs(full=True)) if due else {'due': False}
    if scheduled['due']:
        # Recheck under the database transaction lock before enqueueing.
        with server.connect() as db:
            current = server.COMMERCE.config(db)
            if current.get('next_research_at') == cfg.get('next_research_at'):
                current['next_research_at'] = scheduled['next_at']
                current.pop('live', None)
                import json
                db.execute('UPDATE commerce_config SET data=? WHERE id=1', (json.dumps(current),))
                request = scheduled['request']
            else:
                request = None
        if request:
            server.DISCOVERY.start_scheduled(request)
    research = server.DISCOVERY.run_cloud_once(max_seconds=min(150, max(1, deadline - time.monotonic())))
    return {'ok': True, 'tasks': tasks, 'research': research}


class handler(server.Handler):
    def _configured(self):
        if configuration_issues():
            self.reply(503, {'error': 'Nexite em configuração. Banco e acesso privado precisam estar configurados.'})
            return False
        return True

    def _dispatch(self, method):
        if not self._configured():
            return
        path = urlparse(self.path).path
        if not self.host_ok():
            return self.reply(403, {'error': 'Endereço não autorizado.'})
        if path == '/api/cron':
            expected = os.environ.get('CRON_SECRET', '')
            supplied = self.headers.get('Authorization', '')
            if len(expected) < 32 or not secrets.compare_digest(supplied, 'Bearer ' + expected):
                return self.reply(401, {'error': 'Agendador não autorizado.'})
            return self.reply(200, tick())
        if path == '/api/health' and method == 'GET':
            import json
            with server.connect() as db:
                row = db.execute('SELECT data FROM commerce_config WHERE id=1').fetchone()
            # The time of the last worker cycle lets an outside check notice when the schedule stopped.
            return self.reply(200, {'ok': True, 'service': 'Nexite', 'database': 'postgres',
                                    'version': os.environ.get('VERCEL_GIT_COMMIT_SHA', '')[:7],
                                    'last_tick_at': json.loads(row[0]).get('last_tick_at') if row else None})
        return getattr(super(), 'do_' + method)()

    def do_GET(self):
        try:
            return self._dispatch('GET')
        except Exception as exc:
            print('Nexite request failed:', type(exc).__name__, flush=True)
            return self.reply(503, {'error': 'Serviço temporariamente indisponível.'})

    def do_POST(self):
        try:
            return self._dispatch('POST')
        except Exception as exc:
            print('Nexite request failed:', type(exc).__name__, flush=True)
            return self.reply(503, {'error': 'Serviço temporariamente indisponível.'})
