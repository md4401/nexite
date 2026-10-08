"""Registry seeds, direct domain checks and their effect on the research verdicts."""
import tempfile
import threading
import unittest
import socket
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import discovery
import registry
import research_quality
import server

CSV = """cnpj,name,street,number,complement,district,cep,phone,since
11111111000101,BARBEARIA NAVALHA DE OURO,RUA DAS FLORES,100,,CENTRO,06010000,1133334444,20150301
22222222000102,BARBEARIA FAROL ALTO,AVENIDA BRASIL,55,,QUITAUNA,06186000,,20100101
33333333000103,BARBEARIA SEM NUMERO,RUA A,S/N,,CENTRO,06010000,,20090101
44444444000104,BARBEARIA,RUA B,7,,CENTRO,06010000,,20080101
"""


class RegistryTests(unittest.TestCase):
    def setUp(self):
        for name in ('QUERY_INTERVAL', 'RETRY_DELAY'):
            p = patch.object(discovery, name, 0); p.start(); self.addCleanup(p.stop)
        self.temp = tempfile.TemporaryDirectory()
        (Path(self.temp.name) / 'osasco-barbearias.csv').write_text(CSV, encoding='utf-8')
        (Path(self.temp.name) / 'osasco-petshops.csv').write_text(CSV.splitlines()[0] + '\n55555555000105,PET SHOP AMIGO FIEL,RUA C,9,,CENTRO,06010000,,20120101\n', encoding='utf-8')
        p = patch.object(registry, 'ROOT', Path(self.temp.name)); p.start(); self.addCleanup(p.stop)
        registry.load.cache_clear()
        self.addCleanup(registry.load.cache_clear)
        self.old_db = server.DB_PATH
        server.DB_PATH = Path(self.temp.name) / 'registry.sqlite3'
        server.init_db()
        self.service = discovery.DiscoveryService(server.connect, server.new_lead, server.store_lead, server.event)
        self.service.init()
        self.addCleanup(self.cleanup)

    def cleanup(self):
        if self.service.worker:
            self.service.worker.join(5)
        server.DB_PATH = self.old_db
        self.temp.cleanup()

    def research(self, owner=None, pages=None, mentioned=True, owned=0, **request):
        """Run one batch offline: `owner` answers the .br registry, `pages` maps host to (html).

        `mentioned` gives each business one public profile in the search results, the sign that it is still open;
        `owned` is how many .br domains the registry reports for its company number.
        """
        def fetch(url, max_bytes=650000):
            host = discovery.domain(url)
            if host not in (pages or {}):
                raise OSError('no such host')
            return pages[host], url

        def search(query, limit=8, page=1):
            name = query.split('"')[1] if mentioned and '"' in query else ''
            return [{'title': f'{name} | Osasco SP - Facebook', 'url': 'https://www.facebook.com/' + ''.join(filter(str.isalnum, name.lower())) + '/',
                     'snippet': f'{name}, Osasco.', 'source': 'facebook', 'at': discovery.timestamp()}] if name else []
        with patch('discovery.service_status', return_value={'available': True}), \
             patch('discovery.search', side_effect=search), \
             patch('discovery.rdap_domain_count', return_value=owned), \
             patch('discovery.rdap_lookup', side_effect=owner or (lambda host: None)), \
             patch('discovery.robots_allows', return_value=True), \
             patch('discovery.fetch_public', side_effect=fetch), \
             patch.object(self.service, 'ensure_worker'):
            job = self.service.start({'city': 'Osasco', 'segment': 'Barbearias', 'limit': 1, 'use_registry': True,
                                      'probe_domains': True, 'sources': ['web'], **request})
            self.service.run(job, threading.Event())
        return self.service.read(job['id'])

    def test_seeds_prefer_district_then_age_and_skip_unusable_or_known_rows(self):
        names = [seed['name'] for seed in registry.seeds('Osasco - SP', 'Barbearias', 'Centro', limit=5)]
        self.assertEqual(names, ['Barbearia Navalha De Ouro', 'Barbearia Farol Alto'])
        self.assertEqual([seed['name'] for seed in registry.seeds('Osasco', 'barbearia', '', limit=5)][0], 'Barbearia Farol Alto')
        self.assertEqual(len(registry.seeds('Osasco', 'Barbearias', '', skip={'11111111000101'}, limit=5)), 1)
        self.assertEqual(registry.seeds('Barueri', 'Barbearias', '', limit=5), [])
        # Each segment has its own extract, whatever spelling the operator typed.
        for typed in ('petshop', 'Pet shops', 'PET SHOP'):
            self.assertEqual([seed['name'] for seed in registry.seeds('Osasco', typed, limit=5)], ['Pet Shop Amigo Fiel'])
        self.assertEqual(registry.seeds('Osasco', 'Padarias', limit=5), [])

    def test_registered_business_without_site_is_imported_as_suggestions(self):
        saved = self.research(neighborhood='Centro')
        result = saved['results'][0]
        self.assertEqual((result['identity']['status'], result['identity']['confidence']), ('supported', 'high'))
        self.assertEqual(result['site_verdict']['status'], 'no_site_found')
        self.assertIn('endereços prováveis conferidos', result['site_verdict']['reason'])
        self.assertIn('não é titular de nenhum domínio .br', result['site_verdict']['reason'])
        self.assertTrue(result['domain_checks'])
        for check in result['domain_checks']:
            self.assertEqual(check['status'], 'free' if check['domain'].endswith('.br') else 'unavailable')
        # No seed or identity query: two site checks plus the missing services and hours.
        self.assertEqual(saved['queries'], 4)
        with server.connect() as db:
            lead = server.get_lead(db, result['lead_id'])
        self.assertEqual(lead['discovery']['registry']['cnpj'], '11111111000101')
        # The opening year and the profile found are suggested too: the site has a place for each once confirmed.
        self.assertEqual({(f['field'], f['verified']) for f in lead['facts']},
                         {('name', False), ('address', False), ('phone', False), ('since', False), ('facebook', False)})
        # The next batch moves on to a business that was not researched yet.
        self.assertEqual(self.research(neighborhood='Centro')['results'][0]['registry']['cnpj'], '22222222000102')

    def test_registry_row_without_any_public_mention_waits_for_a_human(self):
        saved = self.research(neighborhood='Centro', mentioned=False)
        result = saved['results'][0]
        self.assertEqual(result['identity']['status'], 'supported')
        self.assertEqual((result['site_filter']['status'], saved['added']), ('unresolved', 0))
        self.assertIn('em funcionamento', result['site_filter']['reason'])

    def test_company_number_holding_a_br_domain_is_a_possible_site_whatever_its_name(self):
        result = self.research(neighborhood='Centro', owned=2)['results'][0]
        self.assertEqual(result['site_verdict']['status'], 'possible_site')
        self.assertIn('titular de 2 domínio(s) .br', result['site_verdict']['reason'])
        self.assertFalse(result.get('lead_id'))

    def test_only_a_name_that_does_not_exist_marks_a_domain_as_free(self):
        missing = socket.gaierror(socket.EAI_NONAME, 'name or service not known')
        busy = socket.gaierror(socket.EAI_AGAIN, 'temporary failure')
        for error, expected in ((missing, 'free'), (busy, 'unavailable'), (TimeoutError('slow'), 'unavailable')):
            candidate = {'name': 'Barbearia Sigmas', 'city': 'Osasco', 'facts': [], 'website_candidates': [], 'website_evidence': []}
            with self.subTest(error=type(error).__name__, expected=expected), patch('discovery.rdap_lookup', return_value=None), \
                 patch('discovery.robots_allows', return_value=True), patch('discovery.fetch_public', side_effect=error):
                discovery.DiscoveryService.probe_domains(candidate, 'Osasco', threading.Event())
                self.assertEqual({check['status'] for check in candidate['domain_checks'] if check['domain'].endswith('.com')}, {expected})
                self.assertEqual('barbeariasigmas.com' in candidate.get('dead_hosts', []), expected == 'free')

    def test_sources_found_by_the_last_queries_are_read_too(self):
        page = ('<html><title>Barbearia Navalha De Ouro</title><body>Barbearia Navalha De Ouro em Osasco. '
                'Rua das Flores, 100. Corte de cabelo e barba. Segunda a sexta 9h às 19h.</body></html>')
        saved = self.research(neighborhood='Centro', pages={'facebook.com': page})
        result = saved['results'][0]
        self.assertEqual([(source['source'], source.get('access')) for source in result['sources']], [('facebook', 'read')])
        self.assertIn('services', {fact['field'] for fact in result['facts']})

    def test_domain_registered_to_the_same_company_number_is_a_confirmed_site(self):
        saved = self.research(owner=lambda host: '11111111000199' if host == 'navalhadeouro.com.br' else None, neighborhood='Centro')
        result = saved['results'][0]
        self.assertEqual(result['site_verdict']['status'], 'with_site')
        self.assertFalse(result['site_filter']['eligible'])
        self.assertEqual(saved['added'], 0)

    def test_namesake_domain_only_counts_when_its_page_is_about_the_business(self):
        other = '<html><title>Loja de ferramentas</title><body>Navalhas e tesouras para todo o Brasil</body></html>'
        saved = self.research(owner=lambda host: '99999999000100' if host == 'navalhadeouro.com.br' else None,
                              pages={'navalhadeouro.com.br': other}, neighborhood='Centro')
        result = saved['results'][0]
        self.assertIn({'navalhadeouro.com.br': 'other_content'}, [{c['domain']: c['status']} for c in result['domain_checks']])
        self.assertEqual(result['site_verdict']['status'], 'no_site_found')
        own = '<html><title>Barbearia Navalha de Ouro</title><body>Barbearia Navalha de Ouro em Osasco. Rua das Flores, 100.</body></html>'
        with server.connect() as db:
            db.execute('DELETE FROM leads'); db.execute('DELETE FROM discovery_jobs')
        result = self.research(owner=lambda host: '99999999000100' if host == 'navalhadeouro.com.br' else None,
                               pages={'navalhadeouro.com.br': own}, neighborhood='Centro')['results'][0]
        self.assertEqual(result['site_verdict']['status'], 'possible_site')

    def test_registry_outage_does_not_block_or_repeat_lookups(self):
        calls = []
        def down(host):
            calls.append(host)
            raise OSError('throttled')
        result = self.research(owner=down, neighborhood='Centro')['results'][0]
        self.assertEqual(len(calls), 1)
        self.assertEqual(result['site_verdict']['status'], 'no_site_found')
        self.assertNotIn('conferidos', result['site_verdict']['reason'])

    def test_unreadable_com_domain_does_not_discard_a_possible_website(self):
        candidate = {'name': 'Barbearia Sigmas', 'city': 'Osasco', 'facts': [],
                     'website_candidates': ['https://barbeariasigmas.com/'], 'website_evidence': []}
        with patch('discovery.rdap_lookup', return_value=None), patch('discovery.robots_allows', return_value=True), \
             patch('discovery.fetch_public', side_effect=TimeoutError('site temporarily unavailable')):
            discovery.DiscoveryService.probe_domains(candidate, 'Osasco', threading.Event())
        self.assertNotIn('barbeariasigmas.com', candidate.get('dead_hosts', []))
        self.assertEqual(research_quality.site_assessment(candidate, 'Osasco')['status'], 'possible_site')
        candidate['sources'] = [{'url': candidate['website_candidates'][0], 'source': 'web'}]
        with patch('discovery.robots_allows', return_value=True), \
             patch('discovery.fetch_public', side_effect=socket.gaierror(socket.EAI_AGAIN, 'temporary DNS failure')):
            discovery.enrich_public(candidate, 'Osasco', 1, threading.Event())
        self.assertNotIn('barbeariasigmas.com', candidate.get('dead_hosts', []))
        self.assertEqual(research_quality.site_assessment(candidate, 'Osasco')['status'], 'possible_site')

    def test_company_registered_twice_at_the_same_door_is_one_seed(self):
        extra = ('55555555000105,BARBEARIA NAVALHA DE OURO,RUA DAS FLORES,100,,CENTRO,06010000,,20200101\n'
                 '66666666000106,BARBEARIA NAVALHA DE OURO,RUA DO COMERCIO,9,,CENTRO,06010000,,20210101\n')
        (Path(self.temp.name) / 'osasco-barbearias.csv').write_text(CSV + extra, encoding='utf-8')
        registry.load.cache_clear()
        seeds = [(seed['name'], seed['registry']['cnpj']) for seed in registry.seeds('Osasco', 'Barbearias', limit=9)]
        # Same name at another address is another unit and stays; the re-registration at the same door does not.
        self.assertEqual([number for name, number in seeds if name == 'Barbearia Navalha De Ouro'], ['11111111000101', '66666666000106'])
        # Once the door was researched under one number, the other number of the same door is not offered either.
        again = [seed['registry']['cnpj'] for seed in registry.seeds('Osasco', 'Barbearias', skip={'55555555000105'}, limit=9)]
        self.assertNotIn('11111111000101', again)
        self.assertIn('66666666000106', again)

    def test_scheduled_run_rechecks_expired_inconclusive_results_before_new_ones(self):
        fresh = self.research(neighborhood='Centro', mentioned=False)
        self.assertEqual(fresh['results'][0]['site_filter']['status'], 'unresolved')
        request = {'city': 'Osasco', 'segment': 'Barbearias', 'limit': 1, 'use_registry': True, 'sources': ['web']}
        with patch('discovery.service_status', return_value={'available': True}), patch.object(self.service, 'ensure_worker'):
            # Evidence still valid: the day's run goes to a business not researched yet.
            self.assertNotEqual(self.service.start_scheduled(request)['id'], fresh['id'])
            stored = self.service.read(fresh['id'])
            stored['results'][0]['researched_at'] = '2026-01-01T00:00:00+00:00'
            with server.connect() as db:
                self.service.save(db, stored)
            retried = self.service.start_scheduled(request)
        self.assertEqual((retried['id'], retried['status'], retried.get('retry_mode')), (fresh['id'], 'queued', True))

    def test_domain_labels_need_a_distinctive_name(self):
        self.assertEqual(discovery.domain_labels('Barbearia Navalha de Ouro'),
                         ['barbearianavalhadeouro', 'navalhadeouro', 'barbearianavalhaouro', 'navalhaouro'])
        self.assertEqual(discovery.domain_labels('Barbearia Osasco'), [])
        self.assertEqual(discovery.domain_labels('Pet Shop Amigo Fiel'), ['petshopamigofiel', 'amigofiel'])

    def test_results_sharing_a_phone_and_a_name_word_are_one_business(self):
        first = {'name': 'Sr Morais barbearia', 'city': 'Osasco', 'facts': [{'field': 'phone', 'value': '(11) 99697-2262'}]}
        second = {'name': 'Douglas Morais barbearia', 'city': 'Osasco', 'facts': [{'field': 'phone', 'value': '+55 11 99697-2262'}]}
        self.assertTrue(research_quality.same_business(first, second, 'Osasco'))
        second['facts'][0]['value'] = '(11) 90000-0000'
        self.assertFalse(research_quality.same_business(first, second, 'Osasco'))
        self.assertFalse(research_quality.same_business(first, {**second, 'name': 'Barbearia Central', 'facts': first['facts']}, 'Osasco'))

    def test_shared_phone_never_overrides_conflicting_unit_identifiers(self):
        phone = {'field': 'phone', 'value': '11999998888'}
        for name in ('Barbearia Morais', 'Estudio Morais'):
            for left, right in [
                ({'registry': {'cnpj': '11111111000101'}}, {'registry': {'cnpj': '11111111000282'}}),
                ({'place_id': 'unit-one'}, {'place_id': 'unit-two'}),
                ({'facts': [phone, {'field': 'address', 'value': 'Rua Um, 10'}]},
                 {'facts': [phone, {'field': 'address', 'value': 'Rua Um, 20'}]}),
            ]:
                first = {'name': 'Barbearia Morais', 'city': 'Osasco', 'facts': [phone], **left}
                second = {'name': name, 'city': 'Osasco', 'facts': [phone], **right}
                with self.subTest(name=name, identifiers=left):
                    self.assertEqual(research_quality.identity_match(first, second, 'Osasco'), 'different')
                    self.assertFalse(research_quality.same_business(first, second, 'Osasco'))

    def test_namesake_already_registered_does_not_abort_the_batch(self):
        with server.connect() as db:
            server.new_lead(db, {'name': 'Barbearia Navalha De Ouro', 'city': 'Osasco'})
        saved = self.research(neighborhood='Centro')
        self.assertEqual(saved['status'], 'completed')
        self.assertEqual(saved['added'], 0)

    def test_scheduled_research_waits_while_the_review_queue_is_long(self):
        request = {'city': 'Osasco', 'segment': 'Barbearias', 'limit': 1, 'use_registry': True, 'sources': ['web']}
        with server.connect() as db:
            for index in range(discovery.REVIEW_BACKLOG + 1):
                lead = server.new_lead(db, {'name': f'Barbearia Fila {index}', 'city': 'Osasco', 'segment': 'Barbearias'})
                lead['discovery'] = {'at': discovery.timestamp()}
                server.store_lead(db, lead)
            # A segment that cannot be sold yet does not hold the barbershop research back.
            pet = server.new_lead(db, {'name': 'Pet Fila', 'city': 'Osasco', 'segment': 'petshop'})
            pet['discovery'] = {'at': discovery.timestamp()}
            server.store_lead(db, pet)
        self.assertEqual((server.enriched(lead)['awaiting_review'], server.enriched(pet)['awaiting_review']), (True, False))
        self.assertEqual((server.enriched(lead)['in_pilot'], server.enriched(pet)['in_pilot']), (True, False))
        with patch('discovery.service_status', return_value={'available': True}), patch.object(self.service, 'ensure_worker'):
            self.assertIsNone(self.service.start_scheduled(request))
            # One click per business shortens the queue: a checked one stops counting.
            with server.connect() as db:
                lead['website_state'] = 'not_found'
                server.store_lead(db, lead)
            started = self.service.start_scheduled(request)
        self.assertEqual((started['status'], started['scheduled']), ('queued', True))

    def test_scheduled_research_stops_for_a_week_when_the_sources_run_out(self):
        request = {'city': 'Osasco', 'segment': 'Barbearias', 'limit': 1, 'use_registry': True, 'sources': ['web']}
        with patch('registry.seeds', return_value=[]), patch('discovery.listing_seeds', return_value=[]), \
             patch('discovery.service_status', return_value={'available': True}), patch.object(self.service, 'ensure_worker'), \
             patch('discovery.search', return_value=[]) as search:
            job = self.service.start_scheduled(request)
            self.service.run(job, threading.Event())
            done = self.service.read(job['id'])
            self.assertEqual((done['sources_exhausted'], done['results'], search.call_count), (True, [], 0))
            self.assertEqual(sum('esgotadas' in warning for warning in done['warnings']), 1)
            self.assertFalse(any('Nenhum negócio' in warning for warning in done['warnings']))
            self.assertIsNone(self.service.start_scheduled(request))
            # Another city is another set of sources, and after a week the same one is tried again.
            self.assertIsNotNone(self.service.start_scheduled({**request, 'city': 'Barueri'}))
            for stored in self.service.jobs(full=True):
                if stored['id'] != job['id']:
                    with server.connect() as db:
                        db.execute('DELETE FROM discovery_jobs WHERE id=?', (stored['id'],))
            done['created_at'] = '2026-01-01T00:00:00+00:00'
            with server.connect() as db:
                self.service.save(db, done)
            self.assertIsNotNone(self.service.start_scheduled(request))

    def test_segment_without_previews_is_researched_but_not_registered_automatically(self):
        saved = self.research(segment='petshop')
        self.assertEqual((saved['auto_import'], saved['added'], len(saved['results'])), (False, 0, 1))
        self.assertEqual(sum('fora do piloto' in warning for warning in saved['warnings']), 1)
        with server.connect() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM leads').fetchone()[0], 0)

if __name__ == '__main__':
    unittest.main()
