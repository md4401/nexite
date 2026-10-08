"""Exercise a restore: load a backup made by tools/backup.py into a fresh local database and compare.

    python tools/restore_check.py --backup backup

Nothing touches the production database: the copy is rebuilt in a temporary SQLite file
with the application's own schema and then read back through the application.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--backup', type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads((args.backup / 'manifest.json').read_text(encoding='utf-8'))
    with tempfile.TemporaryDirectory() as folder:
        os.environ['VITRINE_DB'] = str(Path(folder) / 'restore.sqlite3')
        for key in ('NEXITE_DATABASE_URL', 'DATABASE_URL'):
            os.environ.pop(key, None)
        import database
        import server
        server.init_db()
        server.DISCOVERY.init()
        with server.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS cloud_rate_limits (id TEXT PRIMARY KEY, hits INTEGER NOT NULL, expires_at REAL NOT NULL)')
            for table, (columns, _key) in database._TABLES.items():
                rows = json.loads((args.backup / f'{table}.json').read_text(encoding='utf-8'))
                db.execute(f'DELETE FROM {table}')
                db.executemany(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
                               [tuple(row[name] for name in columns) for row in rows])
        with server.connect() as db:
            restored = {table: db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0] for table in database._TABLES}
            # Reading through the application proves the content is usable, not just present.
            readable = sum(1 for row in db.execute('SELECT data FROM leads') if server.enriched(json.loads(row['data'])))
            server.settings(db), server.COMMERCE.config(db)
        jobs = len(server.DISCOVERY.jobs(full=True))
    if restored != manifest or readable != manifest['leads'] or jobs != manifest['discovery_jobs']:
        raise SystemExit(f'Restore differs from the backup: {restored} vs {manifest}')
    print(json.dumps({'restored': True, 'tables': len(restored), 'leads_readable': readable, 'research_readable': jobs}))


if __name__ == '__main__':
    main()
