import concurrent.futures
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from operations import RateLimiter, backup_database, restore_database, verify_production_config


def create_db(path, value='kept'):
    with closing(sqlite3.connect(path)) as db:
        db.execute('CREATE TABLE sample (value TEXT)')
        db.execute('INSERT INTO sample VALUES (?)', (value,))
        db.commit()


def read_value(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute('SELECT value FROM sample').fetchone()[0]


class DatabaseOperationTests(unittest.TestCase):
    def test_backup_and_restore_integrity_and_contents(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, backup, restored = root / 'source.db', root / 'backup.db', root / 'restored.db'
            create_db(source)
            self.assertEqual(backup_database(source, backup), backup)
            self.assertEqual(read_value(backup), 'kept')
            self.assertEqual(restore_database(backup, restored), restored)
            self.assertEqual(read_value(restored), 'kept')
            if os.name != 'nt':
                self.assertEqual(backup.stat().st_mode & 0o777, 0o600)

    def test_never_overwrites_and_rejects_same_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, target = root / 'source.db', root / 'target.db'
            create_db(source)
            create_db(target, 'original')
            with self.assertRaises(FileExistsError):
                backup_database(source, target)
            self.assertEqual(read_value(target), 'original')
            with self.assertRaises(ValueError):
                backup_database(source, source)
            with self.assertRaises(FileExistsError):
                restore_database(source, target)

    def test_restore_rejects_invalid_backup_before_creating_target(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            backup, target = root / 'bad.db', root / 'restored.db'
            backup.write_text('not a database')
            with self.assertRaises(sqlite3.DatabaseError):
                restore_database(backup, target)
            self.assertFalse(target.exists())


class RateLimiterTests(unittest.TestCase):
    def test_sliding_window_and_expiration(self):
        limiter = RateLimiter()
        with patch('operations.time.monotonic', side_effect=[0, 1, 2, 11]):
            self.assertTrue(limiter.allow('a', limit=2, window=10))
            self.assertTrue(limiter.allow('a', limit=2, window=10))
            self.assertFalse(limiter.allow('a', limit=2, window=10))
            self.assertTrue(limiter.allow('a', limit=2, window=10))

    def test_concurrent_requests_are_limited(self):
        limiter = RateLimiter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
            results = list(pool.map(lambda _: limiter.allow('same', limit=7), range(100)))
        self.assertEqual(sum(results), 7)


class ProductionConfigTests(unittest.TestCase):
    def test_loopback_and_production_requirements(self):
        self.assertEqual(verify_production_config('127.0.0.1:8788', {}), [])
        self.assertEqual(verify_production_config('localhost', {}), [])
        good = {'VITRINE_PUBLIC_BASE': 'https://vitrine.example',
                'VITRINE_SESSION_SECRET': 's' * 32}
        issues = verify_production_config('0.0.0.0:8788', good)
        self.assertEqual(len(issues), 1)
        self.assertIn('PASSWORD', issues[0])
        good['VITRINE_OPERATOR_PASSWORD'] = 'p' * 16
        self.assertEqual(verify_production_config('example.com', good), [])

    def test_rejects_invalid_origin_and_short_secret(self):
        issues = verify_production_config('example.com', {
            'VITRINE_PUBLIC_BASE': 'https://example.com/path',
            'VITRINE_SESSION_SECRET': 'short',
            'VITRINE_OPERATOR_PASSWORD': 'p' * 16,
        })
        self.assertEqual(len(issues), 2)
        self.assertIn('HTTPS origin', issues[0])
        self.assertIn('32 characters', issues[1])


if __name__ == '__main__':
    unittest.main()
