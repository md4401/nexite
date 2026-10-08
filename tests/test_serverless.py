import os
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from api.index import configuration_issues, handler


class ServerlessTests(unittest.TestCase):
    def test_static_output_is_limited_to_public(self):
        root = Path(__file__).resolve().parents[1]
        config = json.loads((root / 'vercel.json').read_text(encoding='utf-8'))
        self.assertEqual(config['outputDirectory'], 'public')
        self.assertTrue((root / 'public' / 'robots.txt').is_file())
        self.assertFalse(any(path.suffix in ('.py', '.sql', '.md') or path.name.startswith('.env')
                             for path in (root / 'public').rglob('*') if path.is_file()))

    def setUp(self):
        self.request = handler.__new__(handler)
        self.request.reply = Mock()
        self.request.path = '/api/state'
        self.request.headers = {}
        self.request.host_ok = Mock(return_value=True)
        self.env = {
            'VITRINE_OPERATOR_PASSWORD': 'test-password-only-123456',
            'VITRINE_SESSION_SECRET': 's' * 40,
            'VITRINE_PUBLIC_BASE': 'https://nexite.example',
            'NEXITE_DATABASE_URL': 'postgresql://test:example@db.example/postgres',
            'CRON_SECRET': 'c' * 40,
        }

    def test_cloud_fails_closed_without_required_configuration(self):
        with patch.dict(os.environ, {}, clear=True), patch('server.Handler.do_GET') as local:
            self.request.do_GET()
        self.assertEqual(self.request.reply.call_args.args[0], 503)
        local.assert_not_called()

    def test_valid_config_keeps_existing_operator_authentication(self):
        with patch.dict(os.environ, self.env, clear=True), patch('server.Handler.do_GET') as local:
            self.assertEqual(configuration_issues(), [])
            self.request.do_GET()
        local.assert_called_once()

    def test_cron_requires_exact_secret_and_never_runs_on_missing_auth(self):
        self.request.path = '/api/cron'
        with patch.dict(os.environ, self.env, clear=True), patch('api.index.tick') as tick:
            self.request.do_GET()
            self.assertEqual(self.request.reply.call_args.args[0], 401)
            tick.assert_not_called()
            self.request.headers['Authorization'] = 'Bearer ' + self.env['CRON_SECRET']
            tick.return_value = {'ok': True}
            self.request.do_GET()
            tick.assert_called_once()
            self.assertEqual(self.request.reply.call_args.args, (200, {'ok': True}))

    def test_invalid_host_and_database_error_are_safe(self):
        with patch.dict(os.environ, self.env, clear=True), patch('server.Handler.do_GET', side_effect=RuntimeError('private password')):
            self.request.host_ok.return_value = False
            self.request.do_GET()
            self.assertEqual(self.request.reply.call_args.args[0], 403)
            self.request.host_ok.return_value = True
            self.request.do_GET()
            self.assertEqual(self.request.reply.call_args.args[0], 503)
            self.assertNotIn('private password', str(self.request.reply.call_args))

    def test_worker_tick_leaves_a_heartbeat_for_the_panel(self):
        import tempfile
        import api.index as cloud
        import server
        with tempfile.TemporaryDirectory() as folder, patch.object(server, 'DB_PATH', Path(folder) / 'tick.sqlite3'):
            server.init_db()
            server.DISCOVERY.init()
            result = cloud.tick()
            with server.connect() as db:
                saved = server.COMMERCE.config(db)
        self.assertEqual((result['ok'], result['research']['claimed']), (True, False))
        self.assertRegex(saved['last_tick_at'], r'^20\d\d-\d\d-\d\dT')
        # Writing the heartbeat must not disturb what the operator configured.
        self.assertEqual((saved['enabled'], saved['research_enabled']), (False, False))


if __name__ == '__main__':
    unittest.main()
