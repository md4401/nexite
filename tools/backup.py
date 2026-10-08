"""Export every Nexite table to JSON files, as an off-site copy independent of the database host.

    NEXITE_DATABASE_URL=... python tools/backup.py --out backup

Read-only: it uses the application role and only runs SELECT.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import database  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, default=Path('backup'))
    args = parser.parse_args()
    if not (os.environ.get('NEXITE_DATABASE_URL') or os.environ.get('DATABASE_URL')):
        raise SystemExit('NEXITE_DATABASE_URL is not set.')
    args.out.mkdir(parents=True, exist_ok=True)
    counts = {}
    with database.open_database('unused-in-postgres-mode') as db:
        for table, (columns, _key) in database._TABLES.items():
            rows = [dict(zip(columns, row)) for row in (tuple(item[name] for name in columns)
                    for item in db.execute(f"SELECT {', '.join(columns)} FROM {table}"))]
            (args.out / f'{table}.json').write_text(json.dumps(rows, ensure_ascii=False), encoding='utf-8')
            counts[table] = len(rows)
    (args.out / 'manifest.json').write_text(json.dumps(counts, indent=1) + '\n', encoding='utf-8')
    # Row counts only: the content itself must not reach the workflow log.
    print(json.dumps(counts))


if __name__ == '__main__':
    main()
