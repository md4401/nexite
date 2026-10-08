"""Booking-listing seeds, site quality, commercial signals, source feedback and the optional keyed providers."""
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import discovery
import enrichers
import research_quality
import server

LISTING = ''.join(f'<a href="/pt-br/{number}_{slug}_barbearias_984720_osasco">x</a>'
                  for number, slug in ((1, 'barbearia-dom-camilio'), (2, 'garage-barbearia'), (3, 'barbearia')))
PROFILE = 'https://www.instagram.com/farolteste/'


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_db = server.DB_PATH
        server.DB_PATH = Path(self.temp.name) / 'sources.sqlite3'
        server.init_db()
        self.addCleanup(self.cleanup)

    def cleanup(self):
        server.DB_PATH = self.old_db
        self.temp.cleanup()

    def test_booking_listing_yields_named_unresearched_profiles(self):
        guide = ''.join(f'<a href="/empresas/sp/osasco/barbearias/{slug}">x</a>' for slug in ('barbearia-dom-camilio-21', 'barbearia-os-men-22'))
        pages = {'https://booksy.com/pt-br/s/barbearias/984720_osasco': LISTING, 'https://www.solutudo.com.br/empresas/sp/osasco/barbearias': guide}
        known = {'https://booksy.com/pt-br/2_garage-barbearia_barbearias_984720_osasco'}
        with patch('discovery.robots_allows', return_value=True), \
             patch('discovery.fetch_public', side_effect=lambda url, *a: (pages.get(url, '<html>fim</html>'), url)):
            seeds = discovery.listing_seeds('Osasco - SP', 'Barbearias', known, 5)
        # Skipped: the known profile, the name that is only the trade word, and the guide entry already seen on the booking platform.
        self.assertEqual([(seed['name'], seed['sources'][0]['url']) for seed in seeds],
                         [('Barbearia Dom Camilio', 'https://booksy.com/pt-br/1_barbearia-dom-camilio_barbearias_984720_osasco'),
                          ('Barbearia Os Men', 'https://www.solutudo.com.br/empresas/sp/osasco/barbearias/barbearia-os-men-22')])
        self.assertEqual(discovery.listing_seeds('Barueri', 'Barbearias', set(), 5), [])
        warnings = []
        with patch('discovery.robots_allows', return_value=True), patch('discovery.fetch_public', return_value=('<html>novo formato</html>', '')):
            self.assertEqual(discovery.listing_seeds('Osasco', 'Barbearias', set(), 5, warnings), [])
        self.assertEqual(len(warnings), 2)
        self.assertIn('booksy.com não trouxe nenhuma entrada', warnings[0])
        self.assertEqual(discovery.listing_seeds('Osasco', 'petshop', set(), 5), [])
        self.assertEqual(discovery.listing_seeds('Osasco', 'Barbearias', set(), 0), [])

    def test_site_issues_flag_what_a_visitor_would_notice(self):
        good = '<html><head><meta name="viewport" content="width=device-width"></head><body>' + 'Corte e barba. ' * 60 + '</body></html>'
        self.assertEqual(discovery.site_issues(good, 'https://exemplo.com.br/'), [])
        self.assertEqual(discovery.site_issues('<html><body>Site em construção</body></html>', 'http://exemplo.com.br/'),
                         ['sem conexão segura (HTTPS)', 'sem versão para celular', 'em construção ou domínio à venda'])

    def test_commercial_signals_come_from_public_evidence_only(self):
        record = {'registry': {'since': '20150301'}, 'facts': [{'field': 'phone', 'value': '11 3333-4444'}],
                  'sources': [{'url': 'https://booksy.com/pt-br/1_x', 'title': 'X'}, {'url': PROFILE, 'title': 'X'}], 'instagram': {'followers': 2500}}
        result = research_quality.commercial_signals(record, year=2026)
        self.assertEqual(result['score'], 100)
        self.assertEqual(result['reasons'], ['11 anos de CNPJ ativo', 'usa plataforma de agendamento', 'tem perfil social', '2500 seguidores', 'telefone público'])
        self.assertEqual(research_quality.commercial_signals({'sources': [], 'facts': []}), {'score': 0, 'reasons': []})

    def test_keyed_providers_stay_off_without_their_keys(self):
        with patch.dict(os.environ, {}, clear=True), patch('enrichers._json', side_effect=AssertionError('no request without a key')):
            self.assertIsNone(enrichers.brave_search('barbearia osasco'))
            self.assertEqual(enrichers.llm_facts('texto', 'Barbearia', 'Osasco'), [])
            self.assertIsNone(enrichers.instagram_profile('farolteste'))

    def test_optional_provider_failures_keep_original_search_failure_and_ignore_bad_profiles(self):
        from ddgs.exceptions import DDGSException
        with patch.dict(os.environ, {'BRAVE_SEARCH_API_KEY': 'test-key'}), patch('ddgs.DDGS') as free, \
             patch('enrichers._json', side_effect=OSError('optional provider unavailable')):
            free.return_value.text.side_effect = DDGSException('RatelimitException')
            with self.assertRaises(DDGSException):
                discovery.search('barbearia osasco')
        with patch.dict(os.environ, {'INSTAGRAM_ACCESS_TOKEN': 'test-token', 'INSTAGRAM_USER_ID': '123456'}):
            for payload in ([], {'business_discovery': {'followers_count': 'invalid'}}, {'business_discovery': {'media_count': -1}}):
                with self.subTest(payload=payload), patch('enrichers._json', return_value=payload):
                    self.assertIsNone(enrichers.instagram_profile('farolteste'))

    def test_model_extraction_keeps_only_text_that_is_on_the_page(self):
        page = 'Barbearia Farol. Atendemos na Travessa Um, 50 - Centro. Ligue (11) 3333-4444. Corte social e barba.'
        reply = {'address': 'Travessa Um, 50 - Centro', 'phone': '(11) 99999-0000', 'hours': None, 'services': ['Corte social', 'Massagem']}
        with patch.dict(os.environ, {'ANTHROPIC_API_KEY': 'test-key'}), \
             patch('enrichers._json', return_value={'content': [{'type': 'text', 'text': 'Segue: ' + json.dumps(reply)}]}) as call:
            self.assertEqual(enrichers.llm_facts(page, 'Barbearia Farol', 'Osasco'), [('address', 'Travessa Um, 50 - Centro'), ('services', 'Corte social')])
        self.assertEqual(call.call_args.args[1]['model'], 'claude-haiku-4-5')
        with patch.dict(os.environ, {'ANTHROPIC_API_KEY': 'test-key'}), patch('enrichers._json', side_effect=OSError('down')):
            self.assertEqual(enrichers.llm_facts(page, 'Barbearia Farol', 'Osasco'), [])

    def test_page_reading_uses_the_model_only_for_missing_essentials(self):
        html = '<html><title>Barbearia Farol de teste</title><body>Barbearia Farol de teste em Osasco. Estamos na Travessa Um 50.</body></html>'
        url = 'https://guia.example/barbearia-farol'
        candidate = {'name': 'Barbearia Farol de teste', 'workflow_version': 2, 'facts': [], 'website_candidates': [],
                     'sources': [{'url': url, 'title': 'Barbearia Farol de teste', 'snippet': '', 'source': 'web'}]}
        with patch('discovery.robots_allows', return_value=True), patch('discovery.fetch_public', return_value=(html, url)), \
             patch('discovery.safe_url', side_effect=lambda value: value), \
             patch('enrichers.llm_facts', return_value=[('address', 'Travessa Um 50')]) as model:
            discovery.enrich_public(candidate, 'Osasco', 1, threading.Event())
        self.assertEqual(model.call_count, 1)
        self.assertIn(('address', 'Travessa Um 50', 'extração por modelo; conferir'),
                      [(f['field'], f['value'], f['confidence']) for f in candidate['facts']])
        self.assertEqual(candidate['sources'][0]['page_identity_facts']['address'], 'Travessa Um 50')

    def test_instagram_profile_becomes_a_read_primary_source(self):
        candidate = {'name': 'Barbearia Farol Teste', 'facts': [], 'website_candidates': [], 'website_evidence': [],
                     'sources': [{'url': PROFILE, 'title': 'Barbearia Farol Teste', 'snippet': '', 'source': 'instagram', 'access': 'indexed'}]}
        profile = {'name': 'Barbearia Farol Teste', 'bio': 'Barbearia em Osasco. Rua Exemplo, 123 - Centro. Corte e barba.',
                   'website': 'https://farolteste.com.br', 'followers': 1800, 'posts': 40}
        with patch('enrichers.instagram_profile', return_value=profile) as lookup:
            discovery.DiscoveryService.instagram(candidate, 'Osasco')
            discovery.DiscoveryService.instagram(candidate, 'Osasco')
        lookup.assert_called_once_with('farolteste')
        self.assertEqual(research_quality.identity_assessment(candidate, 'Osasco')['status'], 'supported')
        self.assertEqual(candidate['instagram'], {'followers': 1800, 'posts': 40})
        self.assertEqual([(e['url'], e['kind']) for e in candidate['website_evidence']], [('https://farolteste.com.br/', 'official_link')])

    def test_paid_search_answers_when_the_free_provider_fails(self):
        from ddgs.exceptions import DDGSException
        rows = [{'title': 'Barbearia Farol', 'href': 'https://exemplo.com.br/farol', 'body': 'Osasco'}]
        with patch('ddgs.DDGS') as free:
            free.return_value.text.side_effect = DDGSException('RatelimitException')
            with patch('enrichers.brave_search', return_value=rows):
                self.assertEqual([r['url'] for r in discovery.search('barbearia osasco')], ['https://exemplo.com.br/farol'])
            with patch('enrichers.brave_search', return_value=None), self.assertRaises(DDGSException):
                discovery.search('barbearia osasco')

    def test_operator_feedback_turns_off_a_listing_site_that_keeps_being_wrong(self):
        handler = object.__new__(server.Handler)
        with server.connect() as db:
            lead = server.new_lead(db, {'name': 'Barbearia de teste', 'city': 'Osasco'})
            lead['facts'] = [{'id': f'f{i}', 'field': 'services', 'value': f'Serviço {i}', 'source': 'https://www.guia-ruim.example/p',
                              'verified': False, 'origin': 'automatic_search', 'at': server.now()} for i in range(3)]
            lead['facts'].append({'id': 'ok', 'field': 'address', 'value': 'Rua A, 1', 'source': 'https://guia-bom.example/p', 'verified': False, 'at': server.now()})
            server.store_lead(db, lead)
        for action, fact in (('remove-fact', 'f0'), ('remove-fact', 'f1'), ('remove-fact', 'f2'), ('confirm-fact', 'ok')):
            with server.connect() as db:
                handler.mutate(db, f"/api/leads/{lead['id']}/{action}", {'revision': server.get_lead(db, lead['id'])['revision'], 'fact_id': fact})
        with server.connect() as db:
            self.assertEqual(server.settings(db)['source_trust'], {'guia-ruim.example': [0, 3], 'guia-bom.example': [1, 0]})
        service = discovery.DiscoveryService(server.connect, server.new_lead, server.store_lead, server.event, server.settings)
        service.init()
        with patch('discovery.service_status', return_value={'available': True}), patch.object(service, 'ensure_worker'):
            job = service.start({'city': 'Osasco', 'segment': 'Barbearias'})
        self.assertEqual(job['distrusted_hosts'], ['guia-ruim.example'])
        listing = {'name': 'Espaço Vintage', 'city': 'Osasco', 'facts': [], 'sources': [{
            'url': 'https://www.guia-ruim.example/espaco-vintage', 'source': 'web', 'access': 'read', 'title': 'Espaço Vintage | Guia',
            'snippet': '', 'page_identity_facts': {'name': 'Espaço Vintage', 'city': 'Osasco', 'address': 'Avenida Um, 832'}}]}
        self.assertEqual(research_quality.identity_assessment(listing, 'Osasco')['status'], 'supported')
        self.assertEqual(research_quality.identity_assessment({**listing, 'distrusted_hosts': job['distrusted_hosts']}, 'Osasco')['status'], 'insufficient')

    def test_booking_profile_supports_a_short_name_and_dead_links_are_not_sites(self):
        url = 'https://booksy.com/pt-br/7_barbearia-sigmas_barbearias_984720_osasco'
        record = {'name': 'Barbearia Sigmas', 'city': 'Osasco', 'facts': [], 'website_check_complete': True,
                  'site_checks': [{'purpose': 'site', 'status': 'completed'}],
                  'website_evidence': [{'url': 'https://barbeariasigmas.com/', 'source': url, 'kind': 'official_link', 'confirmed': False}],
                  'sources': [{'url': url, 'title': 'Barbearia Sigmas', 'snippet': '', 'source': 'web', 'access': 'read',
                               'page_identity_facts': {'name': 'Barbearia Sigmas', 'city': 'Osasco', 'address': 'Rua Um, 10'}}]}
        self.assertEqual(research_quality.identity_assessment(record, 'Osasco')['status'], 'supported')
        self.assertEqual(research_quality.site_assessment(record, 'Osasco')['status'], 'possible_site')
        record['dead_hosts'] = ['barbeariasigmas.com']
        self.assertEqual(research_quality.site_assessment(record, 'Osasco')['status'], 'no_site_found')


if __name__ == '__main__':
    unittest.main()
