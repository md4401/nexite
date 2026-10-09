import base64
from contextlib import closing
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlencode
from http.server import ThreadingHTTPServer

import server
import operations


class CommerceHttpTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_db_path = server.DB_PATH
        self.old_csrf_secret = server.CSRF_SECRET
        self.old_rate_limiter = server.RATE_LIMITER
        server.DB_PATH = Path(self.temp.name) / 'http-test.sqlite3'
        server.CSRF_SECRET = b'test-session-secret-for-http-tests-only'
        server.RATE_LIMITER = operations.RateLimiter()
        self.env = patch.dict(os.environ, {
            'VITRINE_OPERATOR_PASSWORD': 'local-test-password-123',
            'VITRINE_OPERATOR_USERNAME': 'admin',
            'VITRINE_PUBLIC_BASE': '',
            'VITRINE_SESSION_SECRET': 'test-session-secret-for-http-tests-only',
            'META_APP_SECRET': 'test-meta-secret',
            'MERCADOPAGO_WEBHOOK_SECRET': 'test-mp-secret',
            'VITRINE_LIVE': '0',
        })
        self.env.start()
        server.init_db()
        server.DISCOVERY.init()
        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.host = f'127.0.0.1:{self.httpd.server_port}'

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)
        server.DB_PATH = self.old_db_path
        server.CSRF_SECRET = self.old_csrf_secret
        server.RATE_LIMITER = self.old_rate_limiter
        self.env.stop()
        self.temp.cleanup()

    def request(self, method, path, body=None, headers=None, host=None):
        connection = HTTPConnection('127.0.0.1', self.httpd.server_port, timeout=3)
        request_headers = {'Host': host or self.host}
        request_headers.update(headers or {})
        connection.request(method, path, body=body, headers=request_headers)
        response = connection.getresponse()
        result = response.status, dict(response.getheaders()), response.read()
        connection.close()
        return result

    def admin_header(self):
        value = base64.b64encode(b'admin:local-test-password-123').decode()
        return {'Authorization': 'Basic ' + value}

    def ready_lead(self, name):
        """A real business with the confirmed facts a preview needs, and its preview."""
        lead = self.add_lead(name, '')
        with server.connect() as db:
            lead = server.get_lead(db, lead['id'])
            lead['website_state'] = 'not_found'
            lead['facts'] = [{'id': field, 'field': field, 'value': value, 'source': 'Fonte de teste', 'verified': True, 'at': server.now()}
                             for field, value in (('name', name), ('address', 'Rua das Flores, 100, Osasco'), ('services', 'Corte'))]
            self.assertEqual(server.blockers(lead), [])
            server.make_preview(db, lead)
            server.store_lead(db, lead)
        return lead

    def add_lead(self, name, phone):
        with server.connect() as db:
            return server.new_lead(db, {'name': name, 'city': 'Osasco', 'segment': 'Barbearias', 'phone': phone})

    def test_intake_requires_valid_origin_and_csrf_then_isolates_portals(self):
        status, _, page = self.request('GET', '/comece')
        self.assertEqual(status, 200)
        token = re.search(rb'name="csrf" value="([^"]+)"', page).group(1).decode()
        form = urlencode({
            'csrf': token, 'name': 'Barbearia Horizonte', 'person': 'Ana Silva',
            'phone': '11987654321', 'address': 'Rua das Flores, 100, Osasco',
            'services': 'Corte masculino', 'no_site': 'on', 'consent': 'on',
        })
        headers = {'Content-Type': 'application/x-www-form-urlencoded', 'Origin': 'https://attacker.example'}
        status, _, _ = self.request('POST', '/public/intake', form, headers)
        self.assertEqual(status, 403)
        headers['Origin'] = f'http://{self.host}'
        status, _, _ = self.request('POST', '/public/intake', form.replace(token, 'invalid'), headers)
        self.assertEqual(status, 400)
        status, response_headers, _ = self.request('POST', '/public/intake', form, headers)
        self.assertEqual(status, 303)
        first_path = response_headers['Location']
        status, _, first_page = self.request('GET', first_path)
        self.assertEqual(status, 200)
        self.assertIn(b'Barbearia Horizonte', first_page)

        other = self.add_lead('Barbearia Estacao', '5511987654322')
        second = server.COMMERCE.portal(other['id'])
        status, _, second_page = self.request('GET', second['path'])
        self.assertEqual(status, 200)
        self.assertIn(b'Barbearia Estacao', second_page)
        self.assertNotIn(b'Barbearia Horizonte', second_page)
        status, _, refreshed_first_page = self.request('GET', first_path)
        self.assertEqual(status, 200)
        self.assertNotIn(b'Barbearia Estacao', refreshed_first_page)
        status, _, response = self.request('GET', '/cliente/' + 'A' * 40)
        self.assertEqual(status, 404)

    def test_configured_operator_username_replaces_default(self):
        with patch.dict(os.environ, {'VITRINE_OPERATOR_USERNAME': 'custom-operator'}):
            self.assertEqual(self.request('GET', '/api/state', headers=self.admin_header())[0], 401)
            value = base64.b64encode(b'custom-operator:local-test-password-123').decode()
            self.assertEqual(self.request('GET', '/api/state', headers={'Authorization': 'Basic ' + value})[0], 200)
            value = base64.b64encode('custom-operator:wrong-senha-ç'.encode()).decode()
            self.assertEqual(self.request('GET', '/api/state', headers={'Authorization': 'Basic ' + value})[0], 401)

    def test_host_guard_private_auth_and_public_checkout_return(self):
        status, _, _ = self.request('GET', '/api/state', host='attacker.example')
        self.assertEqual(status, 403)
        status, _, _ = self.request('GET', '/api/state')
        self.assertEqual(status, 401)
        status, _, body = self.request('GET', '/api/state', headers=self.admin_header())
        self.assertEqual(status, 200)
        integrations = json.loads(body)['integrations']
        self.assertEqual(integrations['database'], 'sqlite')
        self.assertFalse(integrations['hosting'])

        lead = self.add_lead('Barbearia Horizonte', '11987654321')
        order = {'id': 'order123', 'lead_id': lead['id'], 'version': 1, 'status': 'awaiting_payment',
                 'price': '497.00', 'currency': 'BRL', 'checkout_url': 'https://pay.example/checkout'}
        with server.connect() as db:
            db.execute('INSERT INTO commerce_orders VALUES(?,?,?,?,?)',
                       (order['id'], lead['id'], 1, order['status'], json.dumps(order)))
        status, _, page = self.request('GET', '/checkout/return?collection_status=approved&external_reference=order123')
        self.assertEqual(status, 200)
        self.assertIn('não confirma o pagamento'.encode(), page)
        with closing(sqlite3.connect(server.DB_PATH)) as db:
            stored = json.loads(db.execute('SELECT data FROM commerce_orders WHERE id=?', (order['id'],)).fetchone()[0])
        self.assertEqual(stored['status'], 'awaiting_payment')

    def test_invalid_provider_signatures_do_not_process_webhooks(self):
        status, _, _ = self.request('POST', '/webhooks/whatsapp', b'{"entry":[]}', {
            'Content-Type': 'application/json', 'Content-Length': '12', 'X-Hub-Signature-256': 'sha256=' + '0' * 64,
        })
        self.assertEqual(status, 403)
        status, _, _ = self.request('POST', '/webhooks/mercadopago?data.id=12345', b'{}', {
            'Content-Type': 'application/json', 'Content-Length': '2', 'X-Request-Id': 'request-1',
            'X-Signature': 'ts=1,v1=' + '0' * 64,
        })
        self.assertEqual(status, 403)
        with closing(sqlite3.connect(server.DB_PATH)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM commerce_messages').fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM commerce_webhooks').fetchone()[0], 0)

    def test_head_requests_answer_without_a_body(self):
        status, headers, body = self.request('HEAD', '/comece')
        self.assertEqual((status, body), (200, b''))
        self.assertGreater(int(headers['Content-Length']), 0)

    def test_malformed_public_tokens_are_not_found(self):
        lead = self.add_lead('Barbearia Token', '11999990000')
        with server.connect() as db:
            lead['preview'] = {'token': 'a' * 32, 'created_at': server.now(), 'expires_at': '2999-01-01T00:00:00+00:00', 'content_version': 1}
            server.store_lead(db, lead)
        for path in ('/preview/caf\xe9', '/site/caf\xe9', '/preview/short'):
            with self.subTest(path=path):
                # http.client refuses non-ASCII request lines; real clients can still send them.
                with socket.create_connection(('127.0.0.1', self.httpd.server_port), timeout=3) as raw:
                    raw.sendall(f'GET {path} HTTP/1.1\r\nHost: {self.host}\r\n\r\n'.encode('latin-1'))
                    self.assertIn(b' 404 ', raw.recv(64))

    def test_repeated_wrong_passwords_lock_the_address_for_a_minute(self):
        server.AUTH_FAILURES = operations.RateLimiter()
        self.addCleanup(setattr, server, 'AUTH_FAILURES', operations.RateLimiter())
        wrong = {'Authorization': 'Basic ' + base64.b64encode(b'admin:wrong-password').decode()}
        self.assertEqual({self.request('GET', '/api/state', headers=wrong)[0] for _ in range(20)}, {401})
        self.assertEqual(self.request('GET', '/api/state', headers=wrong)[0], 429)
        self.assertEqual(self.request('GET', '/api/state', headers=self.admin_header())[0], 429)
        self.assertEqual(self.request('GET', '/comece')[0], 200)

    def test_panel_state_reports_the_research_funnel(self):
        # Stored research is read only for the page that shows it.
        plain = json.loads(self.request('GET', '/api/state', headers=self.admin_header())[2])
        self.assertFalse({'search_jobs', 'research_funnel'} & set(plain))
        self.assertTrue({'leads', 'settings', 'search', 'commerce'} <= set(plain))
        status, _, body = self.request('GET', '/api/state?research=1', headers=self.admin_header())
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)['search_jobs'], [])
        funnel = json.loads(body)['research_funnel']
        self.assertGreaterEqual(funnel.pop('registry_left'), 0)
        self.assertEqual([funnel.pop(key) for key in ('queries', 'pages', 'refused')], [0, 0, 0])
        self.assertRegex(funnel.pop('registry_month'), r'^(\d{4}-\d{2})?$')
        self.assertEqual(funnel, {'researched': 0, 'identity': 0, 'eligible': 0, 'imported': 0, 'confirmed': 0, 'preview': 0, 'reviewed': 0, 'had_site': 0,
                                  'review_waiting': 0, 'review_limit': 10, 'sources_exhausted': False})

    def test_panel_can_advance_its_own_search_when_hosted(self):
        headers = {**self.admin_header(), 'Content-Type': 'application/json', 'X-Vitrine-Request': '1'}
        status, _, body = self.request('POST', '/api/discovery/run', b'{}', headers)
        self.assertEqual((status, json.loads(body)), (200, {'ok': True, 'claimed': False}))
        with patch.dict(os.environ, {'NEXITE_SERVERLESS': '1'}),              patch.object(server.DISCOVERY, 'run_cloud_once', return_value={'ok': True, 'claimed': True, 'status': 'queued'}) as run:
            status, _, body = self.request('POST', '/api/discovery/run', b'{}', headers)
        self.assertEqual((status, json.loads(body)['claimed']), (200, True))
        run.assert_called_once_with(max_seconds=120)
        self.assertEqual(self.request('POST', '/api/discovery/run', b'{}', {'Content-Type': 'application/json', 'X-Vitrine-Request': '1'})[0], 401)

    def test_confirmations_record_who_made_them(self):
        lead = self.add_lead('Barbearia Autoria', '11999990000')
        headers = {**self.admin_header(), 'Content-Type': 'application/json', 'X-Vitrine-Request': '1'}
        def post(action, **data):
            with server.connect() as db:
                revision = server.get_lead(db, lead['id'])['revision']
            status, _, body = self.request('POST', f"/api/leads/{lead['id']}/{action}", json.dumps({'revision': revision, **data}).encode(), headers)
            self.assertEqual(status, 200, body)
            return json.loads(body)
        saved = post('fact', field='services', value='Corte', source='https://guia.example/p', verified=False)
        saved = post('confirm-fact', fact_id=saved['facts'][0]['id'])
        self.assertEqual(saved['facts'][0]['confirmed_by'], 'admin')
        saved = post('edit', website_state='not_found', research_evidence='Conferência de teste')
        self.assertEqual(saved['research_by'], 'admin')

    def test_preview_counts_outside_visits_and_turns_into_a_request(self):
        lead = self.ready_lead('Barbearia Do Link')
        link = '/preview/' + lead['preview']['token']
        browser = {'User-Agent': 'Mozilla/5.0 (Linux; Android 14) Chrome/130 Mobile'}
        page = self.request('GET', link, headers=browser)[2].decode()
        self.assertIn('href="/public/quero/' + lead['preview']['token'] + '"', page)
        self.assertIn('<meta property="og:title" content="Barbearia Do Link">', page)
        # Not counted: a second visit within ten minutes, the operator, a link-preview robot, a HEAD request.
        self.request('GET', link, headers=browser)
        self.request('GET', link, headers={**browser, **self.admin_header()})
        self.request('GET', link, headers={'User-Agent': 'WhatsApp/2.23'})
        self.request('HEAD', link, headers={'User-Agent': 'Mozilla/5.0 other'})
        state = json.loads(self.request('GET', '/api/state', headers=self.admin_header())[2])
        self.assertEqual(state['leads'][0]['preview_opens']['count'], 1)
        full = json.loads(self.request('GET', '/api/leads/' + lead['id'], headers=self.admin_header())[2])
        self.assertEqual(full['preview_opens']['count'], 1)
        # The owner asks for the site from the preview: same business, now a request with a private link.
        form = self.request('GET', '/public/quero/' + lead['preview']['token'])[2].decode()
        csrf = re.search(r'name="csrf" value="([^"]+)"', form)[1]
        body = urlencode({'csrf': csrf, 'person': 'Dona Teste', 'phone': '11 97777-1234', 'role': 'Gerente', 'consent': 'on'})
        headers = {'Content-Type': 'application/x-www-form-urlencoded', 'Origin': 'http://' + self.host}
        status, sent, _ = self.request('POST', '/public/claim/' + lead['preview']['token'], body, headers)
        self.assertEqual(status, 303)
        self.assertTrue(sent['Location'].startswith('/cliente/'))
        with server.connect() as db:
            saved = server.get_lead(db, lead['id'])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM leads').fetchone()[0], 1)
        self.assertEqual((saved['intake']['person'], saved['intake']['via'], saved['phone'], saved['consent']['allowed']),
                         ('Dona Teste', 'preview', '5511977771234', False))
        self.assertIn(('phone', '5511977771234', False), [(f['field'], f['value'], f['verified']) for f in saved['facts']])
        # Asked once: the button leaves the preview and a second request is refused.
        self.assertNotIn('/public/quero/', self.request('GET', link, headers=browser)[2].decode())
        self.assertEqual(self.request('POST', '/public/claim/' + lead['preview']['token'], body, headers)[0], 400)
        self.assertEqual(self.request('POST', '/public/claim/' + lead['preview']['token'], urlencode({'person': 'X', 'phone': '11 97777-1234', 'consent': 'on'}), headers)[0], 400)

    def test_calls_archive_reasons_and_bulk_archive_are_recorded(self):
        headers = {**self.admin_header(), 'Content-Type': 'application/json', 'X-Vitrine-Request': '1'}
        def post(path, data):
            status, _, body = self.request('POST', path, json.dumps(data).encode(), headers)
            return status, json.loads(body)
        lead = self.add_lead('Barbearia Da Ligacao', '11 98888-3333')
        with server.connect() as db:
            stored = server.get_lead(db, lead['id'])
            stored['discovery'] = {'details': [{'kind': 'district', 'value': 'Centro (Osasco/SP)'}]}
            server.store_lead(db, stored)
        status, saved = post(f"/api/leads/{lead['id']}/call", {'revision': stored['revision'], 'result': 'call_back', 'follow_up': '2026-10-12', 'note': '  ligar   à tarde '})
        self.assertEqual(status, 200)
        self.assertEqual((saved['calls'][0]['result'], saved['calls'][0]['note'], saved['calls'][0]['by'], saved['follow_up']), ('call_back', 'ligar à tarde', 'admin', '2026-10-12'))
        self.assertEqual(post(f"/api/leads/{lead['id']}/call", {'revision': saved['revision'], 'result': 'talked'})[0], 400)
        self.assertEqual(post(f"/api/leads/{lead['id']}/call", {'revision': saved['revision'], 'result': 'no_answer', 'follow_up': 'amanhã'})[0], 400)
        listed = json.loads(self.request('GET', '/api/state', headers=self.admin_header())[2])['leads'][0]
        self.assertEqual((listed['district'], listed['follow_up'], len(listed['calls'])), ('Centro', '2026-10-12', 1))
        # Archiving keeps why; restoring forgets it.
        status, saved = post(f"/api/leads/{lead['id']}/archive", {'revision': saved['revision'], 'reason': 'has_site'})
        self.assertEqual((saved['archived'], saved['archive_reason']), (True, 'has_site'))
        status, saved = post(f"/api/leads/{lead['id']}/archive", {'revision': saved['revision']})
        self.assertEqual((saved['archived'], saved['archive_reason']), (False, ''))
        other = self.add_lead('Pet Shop Em Lote', '')
        status, done = post('/api/bulk/archive', {'ids': [lead['id'], other['id'], other['id']], 'reason': 'out_of_pilot'})
        self.assertEqual((status, done), (200, {'archived': 2}))
        with server.connect() as db:
            self.assertEqual({server.get_lead(db, i)['archive_reason'] for i in (lead['id'], other['id'])}, {'out_of_pilot'})
        self.assertEqual(post('/api/bulk/archive', {'ids': []})[0], 400)
        self.assertEqual(post('/api/bulk/archive', {'ids': ['../x']})[0], 400)

    def test_visitor_sees_the_public_page_and_the_panel_asks_for_the_password(self):
        status, _, body = self.request('GET', '/')
        self.assertEqual(status, 200)
        self.assertIn('href="/comece"', body.decode())
        self.assertNotIn('app.js', body.decode())
        self.assertEqual(self.request('GET', '/painel')[0], 401)
        for path in ('/', '/painel'):
            status, _, body = self.request('GET', path, headers=self.admin_header())
            self.assertEqual(status, 200)
            self.assertIn('app.js', body.decode())
        # A wrong password at the front door is still a failed login, not the public page.
        wrong = {'Authorization': 'Basic ' + base64.b64encode(b'admin:wrong-password').decode()}
        self.assertEqual(self.request('GET', '/', headers=wrong)[0], 401)

    def test_customer_referral_reaches_the_form_and_names_who_referred(self):
        import commerce
        first = server.COMMERCE.intake({'name': 'Barbearia Que Indica', 'person': 'Ana', 'phone': '11 98888-0001', 'address': 'Rua Um, 100',
                                        'services': 'Corte', 'consent': True, 'no_site': True})
        with server.connect() as db:
            referrer = json.loads(db.execute('SELECT data FROM leads').fetchone()[0])
        code = commerce.referral_code(referrer['id'])
        page = self.request('GET', '/comece?ref=' + code)[2].decode()
        self.assertIn(f'name="ref" value="{code}"', page)
        self.assertIn('name="ref" value=""', self.request('GET', '/comece?ref=%22%3E%3Cscript%3E')[2].decode())
        form = {'name': 'Barbearia Indicada', 'person': 'Bia', 'phone': '11 98888-0002', 'address': 'Rua Dois, 200', 'services': 'Barba',
                'consent': True, 'no_site': True}
        server.COMMERCE.intake({**form, 'ref': code})
        server.COMMERCE.intake({**form, 'name': 'Barbearia Sem Indicacao', 'phone': '11 98888-0003', 'ref': 'ffffffffffff'})
        with server.connect() as db:
            leads = {lead['name']: lead for lead in (json.loads(row[0]) for row in db.execute('SELECT data FROM leads'))}
        self.assertEqual(leads['Barbearia Indicada']['intake']['referred_by'], {'id': referrer['id'], 'name': 'Barbearia Que Indica'})
        self.assertIn('Indicado por Barbearia Que Indica.', leads['Barbearia Indicada']['notes'])
        self.assertNotIn('referred_by', leads['Barbearia Sem Indicacao']['intake'])
        # The link is offered once the customer's phone is validated.
        self.assertNotIn('comece?ref=', self.request('GET', first['path'])[2].decode())
        server.COMMERCE.verify_manually(referrer['id'], 'Telefone conferido por ligação de teste')
        self.assertIn('comece?ref=' + code, self.request('GET', first['path'])[2].decode())

    def test_flyer_carries_a_code_for_the_preview_and_needs_the_operator(self):
        lead = self.ready_lead('Barbearia Do Folheto')
        self.assertEqual(self.request('GET', '/api/flyer/' + lead['id'])[0], 401)
        status, _, body = self.request('GET', '/api/flyer/' + lead['id'], headers=self.admin_header())
        page = body.decode()
        self.assertEqual(status, 200)
        self.assertIn('<svg', page)
        self.assertIn('/preview/' + lead['preview']['token'], page)
        self.assertIn('Barbearia Do Folheto', page)
        bare = self.add_lead('Barbearia Sem Previa', '')
        self.assertEqual(self.request('GET', '/api/flyer/' + bare['id'], headers=self.admin_header())[0], 400)

    def test_list_is_a_summary_and_the_opened_business_is_read_in_full(self):
        lead = self.add_lead('Barbearia Resumo', '11 98888-1111')
        with server.connect() as db:
            lead = server.get_lead(db, lead['id'])
            lead['research_sources'] = [{'url': 'https://example.com/a', 'title': 'x' * 500}]
            lead['discovery'] = {'commercial': {'score': 40, 'signals': ['a', 'b']}, 'details': [{'kind': 'price', 'value': 'y' * 500}]}
            server.store_lead(db, lead)
        listed = json.loads(self.request('GET', '/api/state', headers=self.admin_header())[2])['leads'][0]
        self.assertEqual(listed['discovery'], {'commercial': {'score': 40}})
        self.assertFalse({'research_sources', 'qualification'} & set(listed))
        self.assertTrue({'facts', 'blockers', 'stage', 'revision', 'website_state'} <= set(listed))
        status, _, body = self.request('GET', f"/api/leads/{lead['id']}", headers=self.admin_header())
        full = json.loads(body)
        self.assertEqual((status, full['research_sources'][0]['url'], len(full['discovery']['details'])), (200, 'https://example.com/a', 1))
        self.assertIn('qualification', full)
        self.assertEqual(self.request('GET', '/api/leads/abcdef', headers=self.admin_header())[0], 404)
        self.assertEqual(self.request('GET', f"/api/leads/{lead['id']}")[0], 401)

    def test_each_named_person_enters_with_their_own_password(self):
        def status(pair):
            return self.request('GET', '/api/state', headers={'Authorization': 'Basic ' + base64.b64encode(pair.encode()).decode()})[0]
        with patch.dict(os.environ, {'VITRINE_OPERATORS': 'ana:senha-da-ana-123456, bia:curta\ncarla:senha:com-dois-pontos'}):
            self.assertEqual([status(pair) for pair in ('ana:senha-da-ana-123456', 'carla:senha:com-dois-pontos', 'admin:local-test-password-123')], [200, 200, 200])
            # One person's password does not open another's name, and a password under 16 characters is not accepted.
            self.assertEqual([status(pair) for pair in ('ana:local-test-password-123', 'admin:senha-da-ana-123456', 'bia:curta')], [401, 401, 401])
        self.assertEqual(status('ana:senha-da-ana-123456'), 401)

    def test_wrong_passwords_seen_by_another_instance_lock_this_one(self):
        server.AUTH_FAILURES = operations.RateLimiter()
        self.addCleanup(setattr, server, 'AUTH_FAILURES', operations.RateLimiter())
        self.addCleanup(server.AUTH_OK.clear)
        with server.connect() as db:
            db.execute('CREATE TABLE cloud_rate_limits (id TEXT PRIMARY KEY, hits INTEGER NOT NULL, expires_at REAL NOT NULL)')
        wrong = {'Authorization': 'Basic ' + base64.b64encode(b'admin:wrong-password').decode()}
        with patch('server.shared_limits', return_value=True):
            self.assertEqual(self.request('GET', '/api/state', headers=self.admin_header())[0], 200)
            server.AUTH_OK.clear()
            self.assertEqual({self.request('GET', '/api/state', headers=wrong)[0] for _ in range(20)}, {401})
            # Another instance has no memory of those attempts; only the shared count can stop the right password there.
            server.AUTH_FAILURES = operations.RateLimiter()
            self.assertEqual(self.request('GET', '/api/state', headers=self.admin_header())[0], 429)
            self.assertEqual(self.request('GET', '/api/state', headers=wrong)[0], 429)
            self.assertEqual(self.request('GET', '/comece')[0], 200)


if __name__ == '__main__':
    unittest.main()
