import json
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_path = server.DB_PATH
        server.DB_PATH = Path(self.temp.name) / 'test.sqlite3'
        server.init_db()
        self.handler = object.__new__(server.Handler)
        with server.connect() as db:
            self.lead = server.new_lead(db, {'name': 'Barbearia de teste', 'city': 'Osasco'})

    def tearDown(self):
        server.DB_PATH = self.old_path
        self.temp.cleanup()

    def read(self):
        with server.connect() as db:
            return server.get_lead(db, self.lead['id'])

    def act(self, action, **data):
        with server.connect() as db:
            lead = server.get_lead(db, self.lead['id'])
            return self.handler.mutate(db, f"/api/leads/{lead['id']}/{action}", {'revision':lead['revision'], **data})

    def ready(self):
        self.act('edit', website_state='not_found', research_evidence='Pesquisa de teste com fonte registrada')
        for field, value in [('name', 'Barbearia de teste'), ('address','Rua de teste, 123'), ('services','Corte')]:
            self.act('fact',field=field,value=value,source='Responsável confirmou no teste',verified=True)

    def test_blocks_preview_without_verified_sources(self):
        with self.assertRaisesRegex(ValueError, 'Antes de gerar'):
            self.act('preview')
        self.act('fact',field='services',value='Corte',source='Fonte sem verificação',verified=False)
        self.assertTrue(server.blockers(self.read()))

    def test_offer_values_require_cents_and_preserve_settings_on_rejection(self):
        with server.connect() as db:
            original = server.settings(db)
        for field, value in [('price', '497.001'), ('monthly', '39.999'), ('price', 0), ('monthly', -1), ('price', 'NaN')]:
            with self.subTest(field=field, value=value), server.connect() as db:
                with self.assertRaises(ValueError):
                    self.handler.mutate(db, '/api/settings', {field: value})
                self.assertEqual(server.settings(db), original)
        with server.connect() as db:
            updated = self.handler.mutate(db, '/api/settings', {'price': '349.99', 'monthly': 0})
            self.assertEqual(updated['price'], 349.99)
            self.assertEqual(updated['monthly'], 0)

    def test_public_phone_does_not_allow_message(self):
        self.ready()
        self.act('edit',phone='11999990000',website_state='not_found',research_evidence='Pesquisa de teste registrada')
        self.act('preview')
        with self.assertRaisesRegex(ValueError, 'autorização'):
            self.act('message')
        with self.assertRaises(ValueError):
            self.act('proposal')

    def test_consent_revocation_blocks_prepared_contact(self):
        self.ready()
        self.act('preview')
        self.act('consent',allowed=True,evidence='Autorização registrada em formulário de teste')
        message = self.act('message')
        self.assertFalse(message['sent'])
        self.act('proposal')
        self.act('consent',allowed=False,evidence='Responsável pediu para parar')
        with self.assertRaises(ValueError):
            self.act('message')

    def test_editing_facts_invalidates_approval_and_quote(self):
        self.ready()
        self.act('preview')
        self.act('approve',person='Responsável teste',evidence='Aprovou a versão atual no formulário de teste')
        self.act('consent',allowed=True,evidence='Autorização de teste registrada em formulário')
        self.act('proposal')
        self.act('fact',field='hours',value='09h às 18h',source='Responsável confirmou no teste',verified=True)
        lead = self.read()
        self.assertFalse(server.preview_current(lead))
        self.assertIsNone(lead['approval'])
        self.assertIsNone(lead['proposal'])

    def test_new_preview_requires_new_approval(self):
        self.ready()
        self.act('preview')
        token = self.read()['preview']['token']
        self.act('approve',person='Responsável teste',evidence='Aprovação registrada no formulário de teste')
        self.act('preview')
        self.assertNotEqual(token, self.read()['preview']['token'])
        self.assertIsNone(self.read()['approval'])

    def test_auto_preview_only_when_eligible(self):
        with server.connect() as db:
            self.handler.mutate(db, '/api/settings', {'auto_preview':True})
        self.ready()
        self.assertTrue(server.preview_current(self.read()))
        self.act('edit',website_state='exists',research_evidence='Site próprio encontrado na pesquisa de teste')
        self.assertFalse(server.preview_current(self.read()))
        with self.assertRaises(ValueError):
            self.act('preview')

    def test_demo_cannot_get_contact_permission(self):
        with server.connect() as db:
            demo = server.new_lead(db, {'name':'Comércio fictício'}, demo=True)
            with self.assertRaisesRegex(ValueError, 'fictícios'):
                self.handler.mutate(db,f"/api/leads/{demo['id']}/consent",{'revision':demo['revision'],'allowed':True,'evidence':'Consentimento fictício não serve'})

    def test_quote_is_snapshot_not_current_settings(self):
        self.ready()
        self.act('preview')
        self.act('consent',allowed=True,evidence='Permissão registrada no formulário de teste')
        self.act('proposal')
        original = self.read()['proposal']['price']
        with server.connect() as db:
            self.handler.mutate(db,'/api/settings',{'price':999})
        self.assertEqual(self.read()['proposal']['price'],original)

    def test_sources_cannot_inject_preview_html(self):
        self.ready()
        self.act('fact',field='services',value='<script>alert(1)</script>',source='Fonte de teste registrada',verified=True)
        rendered = server.render_preview(self.read())
        self.assertNotIn('<script>',rendered)
        self.assertIn('&lt;script&gt;',rendered)

    def test_duplicate_and_csv_import(self):
        with server.connect() as db:
            result=self.handler.mutate(db,'/api/import',{'csv':'name,city\nBarbearia de teste,Osasco\nOutra de teste,Osasco\n'})
            self.assertEqual(result['added'],1)
            self.assertEqual(len(result['rejected']),1)

    def test_stale_update_is_rejected(self):
        original = self.read()['revision']
        self.act('edit')
        with server.connect() as db:
            with self.assertRaisesRegex(ValueError, 'atualizada'):
                self.handler.mutate(db,f"/api/leads/{self.lead['id']}/edit",{'revision':original})

    def test_archiving_revokes_permission(self):
        self.act('consent',allowed=True,evidence='Permissão do formulário de teste')
        self.act('archive')
        self.assertFalse(server.enriched(self.read())['contact_allowed'])
        self.act('archive')
        self.assertFalse(self.read()['consent']['allowed'])

    def test_expired_preview_is_not_current(self):
        self.ready()
        self.act('preview')
        lead = self.read()
        lead['preview']['expires_at'] = '2000-01-01T00:00:00+00:00'
        self.assertFalse(server.preview_current(lead))

    def test_conflicting_addresses_block_regeneration(self):
        self.ready()
        self.act('preview')
        self.act('fact',field='address',value='Outro endereço de teste, 999',source='Segunda fonte de teste',verified=True)
        self.assertFalse(server.preview_current(self.read()))
        with self.assertRaisesRegex(ValueError, 'conflitantes'):
            self.act('preview')

    def test_bulk_confirmation_only_takes_values_two_sources_agree_on(self):
        for source in ('https://guia-um.example/p', 'https://guia-dois.example/p'):
            self.act('fact', field='address', value='Rua de teste, 123', source=source, verified=False)
            self.act('fact', field='services', value='Corte', source=source, verified=False)
        self.act('fact', field='services', value='Barba', source='https://guia-um.example/p', verified=False)
        self.act('confirm-corroborated')
        confirmed = {(fact['field'], fact['value']) for fact in self.read()['facts'] if fact['verified']}
        self.assertEqual(confirmed, {('address', 'Rua de teste, 123'), ('services', 'Corte')})
        with self.assertRaisesRegex(ValueError, 'duas fontes'):
            self.act('confirm-corroborated')


if __name__ == '__main__':
    unittest.main()
