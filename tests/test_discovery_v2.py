"""End-to-end checks for the staged research workflow (v2)."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import discovery
import server


NAME = 'Barbearia Farol de teste'
PROFILE = 'https://instagram.com/farolteste/'
ADDRESS = 'Rua Exemplo, 123'


def source(url=PROFILE, at='2026-10-01T12:00:00+00:00'):
    return {'title': NAME + ' em Osasco', 'url': url,
            'snippet': 'Barbearia em Osasco. ' + ADDRESS,
            'source': discovery.source_type(url), 'at': at,
            'access': 'read', 'page_identity_facts':
            {'name': NAME, 'city': 'Osasco', 'address': ADDRESS}}


class DiscoveryV2Tests(unittest.TestCase):
    def setUp(self):
        for name in ('QUERY_INTERVAL', 'RETRY_DELAY'):
            p = patch.object(discovery, name, 0); p.start(); self.addCleanup(p.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.old_db = server.DB_PATH
        server.DB_PATH = Path(self.temp.name) / 'v2.sqlite3'
        server.init_db()
        self.service = discovery.DiscoveryService(server.connect, server.new_lead,
                                                  server.store_lead, server.event)
        self.service.init()
        self.addCleanup(self.cleanup)

    def cleanup(self):
        if self.service.worker:
            self.service.worker.join(5)
        server.DB_PATH = self.old_db
        self.temp.cleanup()

    def job(self, name='v2job', **changes):
        data = {'id': name, 'status': 'queued', 'progress': 0, 'phase': '',
                'city': 'Osasco', 'segment': 'Barbearias', 'neighborhood': '',
                'sources': ['web'], 'limit': 1, 'auto_import': False, 'lead_id': '',
                'created_at': discovery.timestamp(), 'ended_at': None,
                'results': [], 'warnings': [], 'queries': 0, 'added': 0, 'updated': 0,
                'source_counts': dict.fromkeys(discovery.SOURCE_NAMES, 0),
                'page_limit': 4, 'search_pages': 1, 'max_queries': 30,
                'retries': 0, 'pages_read': 0, 'workflow_version': 2,
                'force_refresh': False,
                'metrics': {'queries_avoided': 0, 'reused_candidates': 0, 'stages': {}},
                'candidates': [{'name': NAME, 'sources': [source()]}]}
        data.update(changes)
        with server.connect() as db:
            self.service.save(db, data)
        return data

    def run_job(self, job):
        with patch('discovery.search', return_value=[]), \
             patch('discovery.robots_allows', return_value=False):
            self.service.run(job, threading.Event())
        return self.service.read(job['id'])

    def test_supported_primary_read_and_complete_site_checks_can_import(self):
        job = self.job(auto_import=True)
        saved = self.run_job(job)
        candidate = saved['results'][0]
        self.assertEqual(candidate['identity']['status'], 'supported')
        self.assertEqual(candidate['site_verdict']['status'], 'no_site_found')
        self.assertTrue(candidate['website_check_complete'])
        self.assertTrue(candidate['site_filter']['eligible'])
        self.assertEqual(saved['added'], 1)
        with server.connect() as db:
            lead = server.get_lead(db, candidate['lead_id'])
        self.assertEqual(lead['discovery']['workflow_version'], 2)
        self.assertEqual(lead['discovery']['site_verdict']['status'], 'no_site_found')

    def test_owned_site_stops_crawl_after_confirmed_identity(self):
        home = 'https://farolteste.example/'
        job = self.job('ownedsite', candidates=[{'name': NAME, 'sources': [source(home)]}])
        schema = {'@type': 'HairSalon', 'name': NAME,
                  'address': {'streetAddress': ADDRESS, 'addressLocality': 'Osasco'}}
        html = '<script type="application/ld+json">' + json.dumps(schema) + '</script>'
        queries = []
        with patch('discovery.search', side_effect=lambda query, limit=8, page=1: (queries.append(query) or [])), \
             patch('discovery.robots_allows', return_value=True), \
             patch('discovery.fetch_public', return_value=(html, home)) as fetch:
            self.service.run(job, threading.Event())
        candidate = self.service.read(job['id'])['results'][0]
        self.assertEqual(fetch.call_count, 1)
        self.assertTrue(any(e.get('confirmed') for e in candidate['website_evidence']))
        self.assertEqual(candidate['site_verdict']['status'], 'with_site')
        self.assertEqual(len(queries), 2)
        self.assertTrue(all('site oficial' in q or q.endswith('"Osasco"') for q in queries))

    def test_failed_site_search_remains_unresolved_and_blocks_import(self):
        job = self.job('failedsite', auto_import=True)
        def fail(query, limit=8, page=1):
            if 'site oficial' in query:
                raise TimeoutError('provider unavailable')
            return []
        with patch('discovery.search', side_effect=fail), \
             patch('discovery.robots_allows', return_value=False):
            self.service.run(job, threading.Event())
        saved = self.service.read(job['id'])
        candidate = saved['results'][0]
        self.assertEqual(candidate['site_verdict']['status'], 'unresolved')
        self.assertFalse(candidate['site_filter']['eligible'])
        self.assertEqual(saved['added'], 0)

    def test_fresh_snapshot_reuse_preserves_original_source_timestamps(self):
        first = self.run_job(self.job('first', auto_import=True))
        candidate = first['results'][0]
        self.assertEqual(first['added'], 1)
        original_at = candidate['sources'][0]['at']
        with patch.object(self.service, 'ensure_worker'), \
             patch('discovery.service_status', return_value={'available': True}):
            second = self.service.start({'city': 'Osasco', 'segment': 'Barbearias',
                                         'sources': ['web'], 'limit': 1,
                                         'auto_import': False})
        second['candidates'] = [{'name': NAME, 'sources': [source(at='2026-10-07T00:00:00+00:00')]}]
        with server.connect() as db:
            self.service.save(db, second)
        with patch('discovery.search', side_effect=AssertionError('fresh snapshot should avoid provider search')):
            with patch('discovery.robots_allows', return_value=False):
                self.service.run(second, threading.Event())
        saved = self.service.read(second['id'])
        reused = saved['results'][0]
        self.assertTrue(reused['reused'])
        self.assertEqual(reused['sources'][0]['at'], original_at)
        with server.connect() as db:
            lead = server.get_lead(db, candidate['lead_id'])
        self.assertEqual(reused['researched_at'], lead['discovery']['researched_at'])
        self.assertEqual(saved['metrics']['reused_candidates'], 1)

    def test_site_search_checks_page_two_for_owned_site(self):
        job = self.job('page2', search_pages=2)
        calls = []
        def search(query, limit=8, page=1):
            calls.append((query, page))
            if 'site oficial' in query and page == 2:
                return [{'title': NAME, 'url': 'https://farolteste.example/',
                         'snippet': 'Barbearia em Osasco', 'source': 'web',
                         'at': '2026-10-02T00:00:00+00:00'}]
            return []
        with patch('discovery.search', side_effect=search), \
             patch('discovery.robots_allows', return_value=False):
            self.service.run(job, threading.Event())
        candidate = self.service.read(job['id'])['results'][0]
        self.assertIn((f'"{NAME}" "Osasco" site oficial', 2), calls)
        self.assertEqual(candidate['site_verdict']['status'], 'possible_site')
        self.assertFalse(candidate['site_filter']['eligible'])

    def test_interrupted_candidate_resumes_without_duplicate_or_repeated_check(self):
        job = self.job('resume')
        entered = threading.Event()
        calls = []
        def search(query, limit=8, page=1):
            calls.append((query, page))
            entered.set()
            if len(calls) == 2:
                raise discovery.CloudDeadlineExceeded()
            return []
        with patch.dict('os.environ', {'NEXITE_SERVERLESS': '1'}), \
             patch('discovery.search', side_effect=search):
            first_slice = self.service.run_cloud_once()
        self.assertEqual(first_slice['status'], 'queued')
        checkpoint = self.service.read(job['id'])
        self.assertEqual(checkpoint['status'], 'queued')
        active = checkpoint.get('active_candidate')
        self.assertIsNotNone(active)
        completed_checks = list(active.get('site_checks', []))
        self.assertEqual(len(completed_checks), 1)
        before_resume = len(calls)
        before = len(calls)
        with patch.dict('os.environ', {'NEXITE_SERVERLESS': '1'}), \
             patch('discovery.search', side_effect=search), \
             patch('discovery.robots_allows', return_value=False):
            self.service.run_cloud_once()
        saved = self.service.read(job['id'])
        self.assertEqual(saved['status'], 'completed')
        self.assertEqual(len(saved['results']), 1)
        checks = saved['results'][0]['site_checks']
        site_checks = [c for c in checks if c['purpose'] == 'site']
        self.assertEqual(len(site_checks), 2)
        self.assertEqual(len({(c['query'], c['page']) for c in site_checks}), 2)
        completed_queries = {(check['query'], check.get('page', 1)) for check in completed_checks}
        self.assertFalse(completed_queries.intersection(calls[before_resume:]))
        self.assertEqual(saved['results'][0]['identity']['status'], 'supported')


if __name__ == '__main__':
    unittest.main()
