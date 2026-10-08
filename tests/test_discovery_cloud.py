import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import discovery


class CloudDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = Path(self.temp.name) / 'cloud-discovery.sqlite3'

        @contextmanager
        def connect():
            db = sqlite3.connect(self.database)
            db.row_factory = sqlite3.Row
            try:
                with db:
                    yield db
            finally:
                db.close()

        self.connect = connect

        def event(db, lead_id, title):
            db.execute('INSERT INTO events(lead_id,title) VALUES(?,?)', (lead_id, title))

        self.service = discovery.DiscoveryService(connect, lambda *args: None,
                                                  lambda *args: None, event)
        with self.connect() as db:
            db.execute('CREATE TABLE leads (id TEXT PRIMARY KEY, data TEXT NOT NULL)')
            db.execute('CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id TEXT, title TEXT)')
        self.cloud = patch.dict(os.environ, {'NEXITE_SERVERLESS': '1'})
        self.cloud.start()
        self.addCleanup(self.cloud.stop)
        self.service.init()

    def tearDown(self):
        self.temp.cleanup()

    def make_job(self, status='queued', **changes):
        created = discovery.timestamp()
        job = {'id': 'cloudjob01', 'status': status, 'progress': 0, 'phase': 'queued',
               'city': 'Osasco', 'segment': 'Barbearias', 'neighborhood': '',
               'sources': ['web'], 'limit': 1, 'auto_import': False, 'lead_id': '',
               'created_at': created, 'queued_at': created, 'ended_at': None,
               'results': [], 'warnings': [], 'queries': 0, 'added': 0, 'updated': 0,
               'source_counts': dict.fromkeys(discovery.SOURCE_NAMES, 0),
               'page_limit': 1, 'search_pages': 1, 'max_queries': 10,
               'neighborhoods': [], 'retries': 0, 'pages_read': 0}
        job.update(changes)
        with self.connect() as db:
            self.service.save(db, job)
        return job

    def test_cloud_start_only_enqueues_without_thread(self):
        with patch('discovery.service_status', return_value={'available': True}):
            job = self.service.start({'city': 'Osasco', 'segment': 'Barbearias', 'limit': 1,
                                      'sources': ['web'], 'auto_import': False})
        self.assertEqual(job['status'], 'queued')
        self.assertIsNone(self.service.worker)
        self.assertEqual(self.service.read(job['id'])['status'], 'queued')

    def test_active_lease_is_not_claimed_and_expired_lease_is_recovered(self):
        active = self.make_job('running', lease_owner='another-invocation',
                               lease_until=(datetime.now(timezone.utc) + timedelta(minutes=2)).isoformat())
        self.assertEqual(self.service.run_cloud_once(), {'ok': True, 'claimed': False})
        with self.connect() as db:
            self.service.save(db, {**active, 'lease_until': (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()})

        def complete(job, stop):
            self.assertTrue(job.get('lease_owner'))
            self.service.progress(job, stop, status='completed', phase='done', ended_at=discovery.timestamp())

        with patch.object(self.service, 'run', side_effect=complete):
            result = self.service.run_cloud_once()
        self.assertTrue(result['claimed'])
        self.assertEqual(result['status'], 'completed')

    def test_deadline_requeues_and_preserves_completed_and_active_partial_data(self):
        completed = {'name': 'Barbearia já salva', 'sources': [], 'site_filter': {'eligible': False}}
        self.make_job(candidates=[{'name': 'Barbearia Farol de teste', 'sources': []}],
                      results=[completed])

        def expire(query, source, job, page=1):
            job['queries'] += 1
            stop = discovery.RUNNING[job['id']]
            self.service.progress(job, stop)
            raise discovery.CloudDeadlineExceeded()

        with patch.object(self.service, 'query', side_effect=expire):
            result = self.service.run_cloud_once()
        saved = self.service.read('cloudjob01')
        self.assertEqual(result['status'], 'queued')
        self.assertEqual(saved['status'], 'queued')
        self.assertGreaterEqual(saved['queries'], 1)
        self.assertEqual(saved['results'][0]['name'], completed['name'])
        self.assertFalse(saved['results'][0]['site_filter']['eligible'])
        self.assertEqual(saved['active_candidate']['name'], 'Barbearia Farol de teste')
        self.assertTrue(any('Limite desta execução' in warning for warning in saved['warnings']))

    def test_cloud_slice_runs_real_workflow_with_mocked_search_and_page_reads(self):
        name = 'Barbearia Farol de teste'
        seed = {'name': name, 'sources': [{'title': name, 'url': 'https://instagram.com/farolteste/',
                                          'snippet': 'Barbearia em Osasco', 'source': 'instagram'}]}
        self.make_job(candidates=[seed])
        indexed = {'title': name, 'url': 'https://guiafacil.com/site/farolteste',
                   'snippet': 'Barbearia em Osasco', 'source': 'web', 'at': discovery.timestamp()}
        with patch.object(discovery, 'QUERY_INTERVAL', 0), patch.object(discovery, 'RETRY_DELAY', 0), \
             patch('discovery.search', return_value=[indexed]), \
             patch('discovery.robots_allows', return_value=False):
            result = self.service.run_cloud_once()
        saved = self.service.read('cloudjob01')
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(saved['status'], 'completed')
        self.assertEqual(len(saved['results']), 1)
        self.assertTrue(saved['results'][0]['website_check_complete'])
        self.assertEqual(saved['results'][0]['site_filter']['status'], 'no_site_found')

    def test_cancel_from_another_invocation_is_observed_before_next_checkpoint(self):
        name = 'Barbearia Farol de teste'
        seed = {'name': name, 'sources': [{'title': name, 'url': 'https://instagram.com/farolteste/',
                                          'snippet': 'Barbearia em Osasco', 'source': 'instagram'}]}
        self.make_job(candidates=[seed])
        indexed = {'title': name, 'url': 'https://guiafacil.com/site/farolteste',
                   'snippet': 'Barbearia em Osasco', 'source': 'web', 'at': discovery.timestamp()}

        def cancel_then_return(*args, **kwargs):
            with self.connect() as db:
                row = db.execute('SELECT data FROM discovery_jobs WHERE id=?', ('cloudjob01',)).fetchone()
                job = json.loads(row['data'])
                job.update(status='cancelled', phase='cancelled')
                db.execute('UPDATE discovery_jobs SET data=? WHERE id=?',
                           (json.dumps(job, ensure_ascii=False), 'cloudjob01'))
            return [indexed]

        with patch.object(discovery, 'QUERY_INTERVAL', 0), patch.object(discovery, 'RETRY_DELAY', 0), \
             patch('discovery.search', side_effect=cancel_then_return):
            result = self.service.run_cloud_once()
        self.assertEqual(result['status'], 'cancelled')
        self.assertEqual(self.service.read('cloudjob01')['status'], 'cancelled')

    def test_cloud_init_does_not_interpret_live_lease_as_local_restart(self):
        running = self.make_job('running', lease_owner='invocation',
                                lease_until=(datetime.now(timezone.utc) + timedelta(minutes=2)).isoformat())
        self.service.init()
        self.assertEqual(self.service.read(running['id'])['status'], 'running')

    def test_prune_keeps_recent_and_unfinished_research(self):
        for index in range(6):
            self.make_job('queued' if index == 0 else 'completed', id=f'job{index}')
        self.assertEqual(self.service.prune(keep=2), 3)
        with self.connect() as db:
            kept = {row['id'] for row in db.execute('SELECT id FROM discovery_jobs')}
        self.assertEqual(kept, {'job0', 'job4', 'job5'})

    def test_stored_results_read_the_lead_table_once(self):
        results = [{'name': f'Barbearia {index}', 'sources': [], 'website_check_complete': True,
                    'website_assessment': 'not_found'} for index in range(5)]
        self.make_job('completed', results=results)
        statements = []
        inner = self.service.connect

        @contextmanager
        def counting():
            with inner() as db:
                db.set_trace_callback(statements.append)
                yield db
        self.service.connect = counting
        self.assertEqual(len(self.service.jobs()[0]['results']), 5)
        self.assertEqual(sum('FROM leads' in sql for sql in statements), 1)

    def test_accented_page_address_is_percent_encoded(self):
        self.assertEqual(discovery.clean_url('https://example.com/barbearia-são-joão'),
                         'https://example.com/barbearia-s%C3%A3o-jo%C3%A3o')
        self.assertEqual(discovery.clean_url('https://example.com/a%20b'), 'https://example.com/a%20b')


if __name__ == '__main__':
    unittest.main()
