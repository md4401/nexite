import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from envconfig import load_env, save_env_value


class LoadEnvTests(unittest.TestCase):
    def test_comments_quotes_existing_values_and_literal_expansion(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {'EXISTING': 'process'}, clear=True):
            path = Path(directory) / '.env'
            path.write_text('\n# comment\nA=plain value\nB="quoted value"\nC=\'single\'\n'
                            'D=${A}\nE=with#hash\nEXISTING=file\n', encoding='utf-8')
            self.assertEqual(load_env(path), 5)
            self.assertEqual(os.environ['A'], 'plain value')
            self.assertEqual(os.environ['B'], 'quoted value')
            self.assertEqual(os.environ['C'], 'single')
            self.assertEqual(os.environ['D'], '${A}')
            self.assertEqual(os.environ['E'], 'with#hash')
            self.assertEqual(os.environ['EXISTING'], 'process')
            self.assertEqual(load_env(path), 0)
            self.assertEqual(os.environ['EXISTING'], 'process')

    def test_malformed_line_reports_only_line_number_and_loads_nothing(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            path = Path(directory) / '.env'
            path.write_text('SAFE=would-have-loaded\nSECRET=do-not-print\nBROKEN\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, '3') as error:
                load_env(path)
            self.assertNotIn('do-not-print', str(error.exception))
            self.assertNotIn('would-have-loaded', str(error.exception))
            self.assertNotIn('SAFE', os.environ)
            self.assertNotIn('SECRET', os.environ)

    def test_mismatched_quotes_are_rejected_without_partial_load(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            path = Path(directory) / '.env'
            path.write_text('GOOD=ok\nBAD="unclosed\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, '2'):
                load_env(path)
            self.assertNotIn('GOOD', os.environ)

    def test_missing_file_is_a_noop(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(load_env(Path(directory) / 'missing.env'), 0)

    def test_save_preserves_other_lines_replaces_duplicates_and_does_not_execute(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            path = Path(directory) / '.env'
            path.write_text('# keep this comment\nOLD=first\nOTHER=${OLD}\nOLD=second\n', encoding='utf-8')
            save_env_value(path, 'OLD', '$LITERAL # still a value')
            content = path.read_text(encoding='utf-8')
            self.assertIn('# keep this comment\n', content)
            self.assertIn('OTHER=${OLD}\n', content)
            self.assertEqual(content.count('OLD='), 1)
            self.assertEqual(load_env(path), 2)
            self.assertEqual(os.environ['OLD'], '$LITERAL # still a value')
            self.assertEqual(os.environ['OTHER'], '${OLD}')

    def test_empty_value_removes_all_assignments_and_preserves_comments(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / '.env'
            path.write_text('# MAP_KEY=example\nMAP_KEY=one\nOTHER=value\nMAP_KEY=two\n', encoding='utf-8')
            save_env_value(path, 'MAP_KEY', '')
            content = path.read_text(encoding='utf-8')
            self.assertEqual(content, '# MAP_KEY=example\nOTHER=value\n')

    def test_save_rejects_invalid_key_and_newline_without_changing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / '.env'
            path.write_text('# preserve\n', encoding='utf-8')
            for key, value in (('lowercase', 'x'), ('BAD-KEY', 'x'), ('GOOD_KEY', 'x\ny')):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    save_env_value(path, key, value)
            self.assertEqual(path.read_text(encoding='utf-8'), '# preserve\n')
            self.assertEqual(list(Path(directory).glob('*.tmp')), [])


if __name__ == '__main__':
    unittest.main()
