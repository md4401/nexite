"""Behaviour fixed after using the panel end to end: readable data, one no-site rule, manual validation."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import discovery
import qualification
import research_quality
import server
import site_factory

NAME = 'Augusto Barbeiro'
PROFILE = 'https://booksy.com/pt-br/126910_augusto-barbeiro_barbearias_984720_osasco'
STRUCTURED = {
    '@type': 'HairSalon', 'name': NAME,
    'address': {'@type': 'PostalAddress', 'streetAddress': 'Avenida Horácio Lafer, n.991, 06112-010, Osasco',
                'addressLocality': 'Osasco', 'addressRegion': 'São Paulo', 'postalCode': '06112-010'},
    'aggregateRating': {'ratingValue': 4.985, 'reviewCount': 487},
    'openingHoursSpecification': [{'dayOfWeek': ['Tuesday', 'Wednesday', 'Thursday', 'Friday'], 'opens': '09:00', 'closes': '19:00'},
                                  {'dayOfWeek': ['Saturday'], 'opens': '09:00', 'closes': '18:00'}],
    'makesOffer': [{'@type': 'Offer', 'name': 'Corte', 'price': 60}, {'@type': 'Offer', 'name': 'Pezinho', 'price': 25}],
}
PAGE = ('<html><head><title>Augusto Barbeiro - Osasco</title><script type="application/ld+json">' + json.dumps(STRUCTURED) +
        '</script></head><body>Augusto Barbeiro em Osasco. Veja também: Av. Prestes Maia, 739, Jardim D\'abril.</body></html>')


class ReviewFixTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_db = server.DB_PATH
        server.DB_PATH = Path(self.temp.name) / 'review.sqlite3'
        server.init_db()
        self.handler = object.__new__(server.Handler)
        self.addCleanup(self.cleanup)

    def cleanup(self):
        server.DB_PATH = self.old_db
        self.temp.cleanup()

    def act(self, lead_id, action, **data):
        with server.connect() as db:
            return self.handler.mutate(db, f'/api/leads/{lead_id}/{action}', {'revision': server.get_lead(db, lead_id)['revision'], **data})

    def test_booking_profile_gives_menu_rating_portuguese_hours_and_one_clean_address(self):
        facts, _, details, reason = discovery.extract_public_page(PAGE, PROFILE, NAME, 'Osasco')
        self.assertEqual(reason, '')
        by_field = {}
        for fact in facts:
            by_field.setdefault(fact['field'], []).append(fact['value'])
        # The neighbour's address in the running text is ignored because the page states its own.
        self.assertEqual(by_field['address'], ['Avenida Horácio Lafer, 991, Osasco, São Paulo, 06112-010'])
        self.assertEqual(by_field['hours'], ['Terça a sexta: 09:00–19:00', 'Sábado: 09:00–18:00'])
        self.assertEqual(by_field['services'], ['Corte', 'Pezinho'])
        kinds = {detail['kind']: detail['value'] for detail in details}
        self.assertEqual(kinds['rating'], '5,0 em 487 avaliações')
        self.assertIn('Corte: R$ 60', [detail['value'] for detail in details if detail['kind'] == 'price'])
        signals = research_quality.commercial_signals({'sources': [], 'facts': [], 'details': details})
        self.assertEqual(signals, {'score': 20, 'reasons': ['nota 5,0 em 487 avaliações']})

    def test_address_and_weekday_helpers(self):
        self.assertEqual(discovery.tidy_address('Av. General Pedro Pinho, Nº 832 - Pestana'), 'Av. General Pedro Pinho, 832 - Pestana')
        self.assertEqual(discovery.tidy_address('Rua A, 10, Osasco, SP, 06000-000'), 'Rua A, 10, Osasco, SP, 06000-000')
        self.assertEqual(discovery.days_label(['Monday', 'Wednesday']), 'Segunda e quarta')
        self.assertEqual(discovery.days_label(['https://schema.org/Saturday', 'https://schema.org/Sunday', 'https://schema.org/Friday']), 'Sexta a domingo')
        self.assertEqual(discovery.days_label(['Feriados']), 'Feriados')

    def research_lead(self, verdict='no_site_found', days=5):
        with server.connect() as db:
            lead = server.new_lead(db, {'name': NAME, 'city': 'Osasco'})
            lead['discovery'] = {'workflow_version': 2, 'site_verdict': {'status': verdict},
                                 'site_expires_at': (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()}
            lead['facts'] = [
                {'id': 'a1', 'field': 'address', 'value': 'Av. Horácio Lafer, 991 no bairro Jardim das Flores', 'source': 'https://www.solutudo.com.br/x', 'verified': False, 'at': server.now()},
                {'id': 'a2', 'field': 'address', 'value': 'Avenida Horácio Lafer, 991, Osasco, São Paulo, 06112-010', 'source': PROFILE, 'verified': False,
                 'confidence': 'dados estruturados do site', 'at': server.now()},
                {'id': 'p1', 'field': 'phone', 'value': '(11) 4384-8368', 'source': 'https://www.cylex.com.br/x', 'verified': False, 'at': server.now()},
                {'id': 'p2', 'field': 'phone', 'value': '+55 11 4384-8368', 'source': 'https://www.solutudo.com.br/x', 'verified': False, 'at': server.now()},
                {'id': 's1', 'field': 'services', 'value': 'Corte', 'source': PROFILE, 'verified': False, 'at': server.now()},
            ]
            server.store_lead(db, lead)
        return lead['id']

    def test_sources_agree_by_street_and_number_and_one_wording_is_confirmed(self):
        lead_id = self.research_lead()
        with server.connect() as db:
            groups = qualification.evaluate(server.get_lead(db, lead_id))['corroborated_suggestions']
        self.assertEqual(sorted(group['field'] for group in groups), ['address', 'phone'])
        self.act(lead_id, 'confirm-corroborated')
        with server.connect() as db:
            confirmed = [fact['id'] for fact in server.get_lead(db, lead_id)['facts'] if fact['verified']]
        # The structured wording wins for the address; one of the two phone spellings is enough.
        self.assertEqual(confirmed, ['a2', 'p1'])

    def test_current_automatic_check_replaces_the_manual_presence_step(self):
        lead_id = self.research_lead()
        for fact in ('a2', 's1'):
            self.act(lead_id, 'confirm-fact', fact_id=fact)
        self.act(lead_id, 'fact', field='name', value=NAME, source='Perfil conferido pelo operador', verified=True)
        with server.connect() as db:
            self.assertEqual(server.blockers(server.get_lead(db, lead_id)), [])
        self.act(lead_id, 'preview')
        for changes in ({'verdict': 'possible_site'}, {'days': -1}):
            with self.subTest(changes=changes):
                with server.connect() as db:
                    db.execute('DELETE FROM leads')
                other = self.research_lead(**changes)
                with server.connect() as db:
                    self.assertIn('Verificar a presença digital', server.blockers(server.get_lead(db, other)))

    def test_operator_can_validate_a_form_request_without_the_whatsapp_channel(self):
        path = server.COMMERCE.intake({'name': 'Barbearia do Formulário', 'person': 'Cliente Teste', 'phone': '11 98888-7777',
                                       'address': 'Rua de Teste, 100', 'services': 'Corte\nBarba', 'consent': True, 'no_site': True})['path']
        with server.connect() as db:
            lead = next(json.loads(row['data']) for row in db.execute('SELECT data FROM leads'))
        with self.assertRaisesRegex(ValueError, 'como e quando'):
            server.COMMERCE.verify_manually(lead['id'], 'ok')
        self.handler.commercial_action('/api/commerce/verify', {'lead_id': lead['id'], 'evidence': 'Ligação em 08/10 às 14h; confirmou os dados'})
        with server.connect() as db:
            lead = server.get_lead(db, lead['id'])
            portal, _ = server.COMMERCE.customer(db, path.removeprefix('/cliente/'))
        self.assertTrue(portal['verified_at'] and lead['consent']['allowed'])
        self.assertEqual(lead['consent']['source'], 'operator_manual')
        self.assertTrue(all(fact['verified'] for fact in lead['facts']))
        with self.assertRaisesRegex(ValueError, 'já foi validado'):
            server.COMMERCE.verify_manually(lead['id'], 'Ligação em 08/10 às 14h; confirmou os dados')

    def test_site_lists_a_service_once(self):
        facts = [{'field': field, 'value': value, 'verified': True} for field, value in
                 (('name', NAME), ('address', 'Rua A, 10'), ('services', 'Corte'), ('services', 'corte '), ('services', 'Barba'))]
        page = site_factory.render_site({'name': NAME, 'facts': facts})
        self.assertEqual(page.count('<article class="service">'), 2)
        self.assertLess(page.index('<h3>Corte</h3>'), page.index('<h3>Barba</h3>'))

    def test_same_place_under_different_wordings_is_one_unit(self):
        first = {'name': NAME, 'city': 'Osasco', 'facts': [
            {'field': 'address', 'value': 'Av. Horácio Lafer, 991 no bairro Jardim das Flores em Osasco - SP'},
            {'field': 'address', 'value': 'Av. Horácio Lafer, 991 - Jardim das Flores'}]}
        second = {'name': NAME, 'city': 'Osasco', 'facts': [{'field': 'address', 'value': 'Avenida Horácio Lafer, 991, Osasco, São Paulo, 06112-010'}]}
        self.assertEqual(research_quality.identity_match(first, second, 'Osasco'), 'same')
        second['facts'][0]['value'] = 'Avenida Horácio Lafer, 995, Osasco'
        self.assertEqual(research_quality.identity_match(first, second, 'Osasco'), 'different')

    def test_unlisted_guides_are_not_mistaken_for_the_business_site(self):
        for url in ('https://guiapinzon.com.br/sp/jorge-wilson-barbearia-669208', 'https://www.encontraosasco.com.br/jorge-wilson',
                    'https://portal.example/sp/osasco/jorge-wilson-barbearia-21964717'):
            with self.subTest(url=url):
                self.assertEqual(research_quality.source_kind(url, 'Jorge Wilson Barbearia em Centro, Osasco'), 'directory')
        self.assertEqual(research_quality.source_kind('https://jorgewilsonbarbearia.com.br/contato-2024', 'Jorge Wilson Barbearia'), 'web')
        self.assertEqual(research_quality.source_kind('https://estilo1945.example/', 'Jorge Wilson Barbearia'), 'web')

    def test_branch_is_checked_under_the_head_office_number_too(self):
        self.assertEqual(discovery.head_office('05506560000217'), '05506560000136')
        self.assertEqual(discovery.head_office('05506560000136'), '05506560000136')

    def test_operator_can_correct_the_name_and_confirm_a_profile_menu_at_once(self):
        with server.connect() as db:
            lead = server.new_lead(db, {'name': 'Brunos Unidade Osasco', 'city': 'Osasco'})
            other = server.new_lead(db, {'name': 'Barbearia Vizinha', 'city': 'Osasco'})
            lead['facts'] = [{'id': 'n1', 'field': 'name', 'value': 'Brunos Unidade Osasco', 'source': PROFILE, 'verified': True, 'at': server.now()}] + [
                {'id': f's{i}', 'field': 'services', 'value': value, 'source': PROFILE, 'verified': False, 'at': server.now(), 'confidence': confidence}
                for i, (value, confidence) in enumerate([('Corte', 'cardápio do perfil; conferir'), ('Barba', 'cardápio do perfil; conferir'), ('Manicure', 'trecho indexado')])]
            server.store_lead(db, lead)
        with self.assertRaisesRegex(ValueError, 'já está cadastrado'):
            self.act(lead['id'], 'rename', name=other['name'])
        self.act(lead['id'], 'rename', name="  Bruno's   Barbearia ")
        self.act(lead['id'], 'confirm-menu')
        with server.connect() as db:
            saved = server.get_lead(db, lead['id'])
        self.assertEqual(saved['name'], "Bruno's Barbearia")
        # The old confirmation was about the old spelling; the menu confirmation leaves the snippet guess pending.
        self.assertEqual([(f['id'], f['value'], f['verified']) for f in saved['facts']],
                         [('n1', "Bruno's Barbearia", False), ('s0', 'Corte', True), ('s1', 'Barba', True), ('s2', 'Manicure', False)])
        with self.assertRaisesRegex(ValueError, 'Não há serviços'):
            self.act(lead['id'], 'confirm-menu')

    def test_customer_portal_shows_the_phone_the_way_people_write_it(self):
        import commerce
        self.assertEqual(commerce.pretty_phone('5511988887777'), '(11) 98888-7777')
        self.assertEqual(commerce.pretty_phone('1133334444'), '(11) 3333-4444')
        self.assertEqual(commerce.pretty_phone('ramal 12'), 'ramal 12')
        path = server.COMMERCE.intake({'name': 'Barbearia do Portal', 'person': 'Cliente Teste', 'phone': '11 98888-7777',
                                       'address': 'Rua de Teste, 100', 'services': 'Corte', 'consent': True, 'no_site': True})['path']
        page = commerce.portal_page(server.COMMERCE, path.removeprefix('/cliente/'))
        self.assertIn('(11) 98888-7777', page)
        self.assertNotIn('5511988887777', page)

    def test_profile_states_more_about_the_business_than_contact_data(self):
        node = dict(STRUCTURED, description='Barbearia tradicional desde 2015.', logo='https://cdn.example/logo.png',
                    geo={'latitude': -23.53, 'longitude': -46.79}, paymentAccepted=['Pix', 'Cash', 'Credit Card'], priceRange='BRL 25 - 199.89',
                    employee=[{'name': 'Fulano'}, {'name': 'Beltrano'}],
                    sameAs=['https://augustobarbeiro.com', 'https://m.facebook.com/?_rdr', 'https://www.instagram.com/_augustobarbeiro/'])
        page = '<html><head><title>Augusto Barbeiro - Osasco</title><script type="application/ld+json">' + json.dumps(node) + '</script></head><body>Augusto Barbeiro em Osasco.</body></html>'
        _, _, details, reason = discovery.extract_public_page(page, PROFILE, NAME, 'Osasco')
        found = {detail['kind']: detail['value'] for detail in details}
        self.assertEqual(reason, '')
        self.assertEqual({kind: found.get(kind) for kind in ('description', 'logo', 'location', 'payment', 'price_range', 'team', 'cep', 'instagram')},
                         {'description': 'Barbearia tradicional desde 2015.', 'logo': 'https://cdn.example/logo.png', 'location': '-23.53, -46.79',
                          'payment': 'Pix, dinheiro, cartão de crédito', 'price_range': 'R$ 25 a 199,89', 'team': '2 profissionais', 'cep': '06112-010',
                          'instagram': 'https://www.instagram.com/_augustobarbeiro/'})
        # The platform's placeholder address and the people's names are not collected.
        self.assertNotIn('facebook', found)
        self.assertNotIn('Fulano', json.dumps(details))

    def test_postcode_gives_the_district_and_flags_another_city(self):
        from unittest.mock import patch
        candidate = {'facts': [{'field': 'address', 'value': 'Avenida Horácio Lafer, 991, Osasco, São Paulo, 06112-010'}], 'details': []}
        with patch('discovery.cep_lookup', return_value={'district': 'Jardim das Flores', 'city': 'Osasco', 'uf': 'SP'}) as lookup:
            discovery.DiscoveryService.locate(candidate, 'Osasco')
            discovery.DiscoveryService.locate(candidate, 'Osasco')
        lookup.assert_called_once_with('06112-010')
        self.assertEqual(candidate['details'][0]['value'], 'Jardim das Flores (Osasco/SP)')
        self.assertNotIn('page_notes', candidate)
        other = {'facts': [{'field': 'address', 'value': 'Rua A, 10, 01310-100'}], 'details': []}
        with patch('discovery.cep_lookup', return_value={'district': 'Bela Vista', 'city': 'São Paulo', 'uf': 'SP'}):
            discovery.DiscoveryService.locate(other, 'Osasco')
        self.assertIn('pertence a São Paulo/SP', other['page_notes'][0]['reason'])
        with patch('discovery.cep_lookup', side_effect=OSError('down')):
            discovery.DiscoveryService.locate({'facts': [{'field': 'address', 'value': 'Rua A, 10, 01310-100'}], 'details': []}, 'Osasco')

    def test_form_takes_hours_and_role_and_a_repeat_submission_keeps_one_request(self):
        form = {'name': 'Barbearia Repetida', 'person': 'Cliente Teste', 'phone': '11 98888-7777', 'address': 'Rua de Teste, 100',
                'services': 'Corte', 'hours': 'Terça a sábado, 9h às 19h', 'role': 'Gerente', 'consent': True, 'no_site': True}
        server.COMMERCE.intake(dict(form))
        # Sent again: no second registration and no link for whoever typed the name and the phone; the panel shows the request.
        with self.assertRaisesRegex(ValueError, 'Já recebemos este pedido'):
            server.COMMERCE.intake({**form, 'name': ' barbearia  repetida ', 'role': 'Dono do mundo'})
        with server.connect() as db:
            leads = [json.loads(row['data']) for row in db.execute('SELECT data FROM leads')]
            self.assertEqual(db.execute('SELECT COUNT(DISTINCT lead_id), COUNT(*) FROM commerce_portals').fetchone()[:2], (1, 1))
        self.assertEqual(len(leads), 1)
        self.assertTrue(leads[0]['intake']['resent_at'])
        # The operator's new link answers it.
        server.COMMERCE.portal(leads[0]['id'])
        with server.connect() as db:
            self.assertNotIn('resent_at', server.get_lead(db, leads[0]['id'])['intake'])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM commerce_portals').fetchone()[0], 2)
        self.assertEqual((leads[0]['intake']['role'], leads[0]['notes']), ('Gerente', 'Pedido pelo formulário por Cliente Teste (Gerente).'))
        self.assertIn(('hours', 'Terça a sábado, 9h às 19h', False), [(f['field'], f['value'], f['verified']) for f in leads[0]['facts']])
        # Another person's phone with the same shop name is still refused, as before.
        with self.assertRaisesRegex(ValueError, 'já está cadastrado'):
            server.COMMERCE.intake({**form, 'phone': '11 97777-6666'})
        import commerce
        page = commerce.intake_page('token')
        self.assertIn('name="hours"', page)
        self.assertIn('<option>Gerente</option>', page)

    def test_street_titles_do_not_split_one_address_in_two(self):
        pairs = [('R. Profª José Azevedo Minhoto, 196 - Km 18', 'Rua Prof Jose Azevedo Minhoto 196 KM18'),
                 ('Avenida General Pedro Pinho, 832', 'Av Gen Pedro Pinho, 832 - Pestana'),
                 ('Rua Doutor Mariano, 50', 'R. Dra. Mariano, 50')]
        for first, second in pairs:
            with self.subTest(first=first):
                self.assertEqual(research_quality._street_key(first), research_quality._street_key(second))
        self.assertNotEqual(research_quality._street_key('Rua General, 10'), research_quality._street_key('Rua Coronel, 10'))
        # A street with the title and one without it can be two streets of the same city.
        self.assertNotEqual(research_quality._street_key('Rua Padre João, 50'), research_quality._street_key('Rua João, 50'))
        self.assertNotEqual(research_quality._street_key('Rua Doutor Mariano, 50'), research_quality._street_key('Rua Doutor Mariano, 52'))


if __name__ == '__main__':
    unittest.main()
