"""Extract one city's businesses, per segment, from the Receita Federal CNPJ open data.

Standard library only. Downloads each Estabelecimentos archive, keeps the few
matching rows and deletes the archive, so it runs on a small CI disk.

    python tools/build_registry.py --city OSASCO --out datasets
"""
from __future__ import annotations

import argparse
import base64
import csv
import io
import json
import re
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib import request

# Public share published by the Receita Federal; the token is the share id, not a credential.
SHARE = 'https://arquivos.receitafederal.gov.br/public.php/webdav/'
TOKEN = 'YggdBLfdninEJX9'
# Activity code prefixes plus the trade word required in the trade name. The word matters:
# a surname such as BARBOSA must not match, and most rows of these classes are other trades.
SEGMENTS = {
    'barbearias': (('9602',), re.compile(r'BARBEAR|BARBER|BARBEIR')),  # hairdressing and beauty treatment
    'petshops': (('4789004', '9609208'), re.compile(r'PET ?SHOP|\bPETS?\b|BANHO E TOSA')),  # pet retail and pet grooming
}
FIELDS = ('cnpj', 'name', 'street', 'number', 'complement', 'district', 'cep', 'phone', 'since')


def fetch(path, method='GET', headers=None):
    auth = base64.b64encode((TOKEN + ':').encode()).decode()
    return request.urlopen(request.Request(SHARE + path, method=method,
                                           headers={'Authorization': 'Basic ' + auth, **(headers or {})}), timeout=120)


def latest_month():
    with fetch('', 'PROPFIND', {'Depth': '1'}) as response:
        months = re.findall(r'/(20\d\d-\d\d)/?</d:href>', response.read().decode())
    if not months:
        raise SystemExit('No monthly folder found in the Receita share.')
    return max(months)


def download(path, archive):
    """Fetch into an open file, resuming where a stalled connection stopped (the share stalls often)."""
    size = failures = 0
    while True:
        try:
            with fetch(path, headers={'Range': f'bytes={size}-'} if size else None) as response:
                if size and response.status != 206:  # server ignored the range: start over
                    archive.seek(0); archive.truncate(); size = 0
                while chunk := response.read(1 << 20):
                    archive.write(chunk)
                    size += len(chunk)
                    failures = 0
            return
        except (OSError, EOFError, ValueError) as exc:  # timeouts, resets and incomplete reads
            failures += 1
            if failures > 15:
                raise
            print(f'{path}: {type(exc).__name__} at {size >> 20} MB, retry {failures}', flush=True)
            time.sleep(min(60, 5 * failures))


def rows(month, name):
    """Yield CSV rows of one archive without keeping it after the loop ends."""
    with tempfile.TemporaryFile() as archive:
        download(f'{month}/{name}', archive)
        with zipfile.ZipFile(archive) as bundle:
            for member in bundle.namelist():
                with bundle.open(member) as raw:
                    yield from csv.reader(io.TextIOWrapper(raw, encoding='latin-1', newline=''), delimiter=';')


def city_code(month, city):
    codes = [row[0] for row in rows(month, 'Municipios.zip') if row[1].strip().upper() == city.upper()]
    if len(codes) != 1:
        raise SystemExit(f'City {city!r} matched {len(codes)} municipality codes.')
    return codes[0]


def record(row):
    phone = re.sub(r'\D', '', row[21] + row[22])
    return {'cnpj': row[0] + row[1] + row[2], 'name': ' '.join(row[4].split()),
            'street': ' '.join((row[13] + ' ' + row[14]).split()), 'number': row[15].strip(),
            'complement': ' '.join(row[16].split()), 'district': ' '.join(row[17].split()),
            'cep': row[18].strip(), 'phone': phone if len(phone) in (10, 11) else '', 'since': row[10].strip()}


def segments(row, code, uf):
    """Segments an active registration of this city belongs to."""
    if len(row) != 30:
        raise SystemExit(f'Unexpected layout: {len(row)} columns instead of 30.')
    if row[20] != code or row[5] != '02':  # other city, or not an active registration
        return []
    if row[19] != uf:
        raise SystemExit('Municipality code and state disagree; the file layout changed.')
    activities = [row[11], *row[12].split(',')]
    return [name for name, (prefixes, trade) in SEGMENTS.items()
            if any(activity.startswith(prefixes) for activity in activities) and trade.search(row[4].upper())]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--city', default='OSASCO')
    parser.add_argument('--uf', default='SP')
    parser.add_argument('--out', type=Path, default=Path('datasets'), help='folder for <city>-<segment>.csv')
    parser.add_argument('--month', default='')
    parser.add_argument('--files', default='0-9', help='archive range, for a quick partial check')
    args = parser.parse_args()
    month = args.month or latest_month()
    code = city_code(month, args.city)
    first, last = (int(part) for part in args.files.split('-'))
    def collect(index):
        part = {name: {} for name in SEGMENTS}
        for row in rows(month, f'Estabelecimentos{index}.zip'):
            for name in segments(row, code, args.uf):
                item = record(row)
                part[name][item['cnpj']] = item
        print(f'Estabelecimentos{index}: ' + ', '.join(f'{name} {len(items)}' for name, items in part.items()), flush=True)
        return part

    # The share serves each connection slowly (the first archive alone took 45 minutes) and stalls when
    # pushed: four connections timed out within minutes, so two, each able to resume.
    found = {name: {} for name in SEGMENTS}
    with ThreadPoolExecutor(max_workers=2) as pool:
        for part in pool.map(collect, range(first, last + 1)):
            for name, items in part.items():
                found[name].update(items)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, items in found.items():
        target = args.out / f'{args.city.lower()}-{name}.csv'
        with target.open('w', encoding='utf-8', newline='') as handle:
            writer = csv.DictWriter(handle, FIELDS, lineterminator='\n')
            writer.writeheader()
            writer.writerows(sorted(items.values(), key=lambda item: item['cnpj']))
        prefixes, trade = SEGMENTS[name]
        target.with_suffix('.json').write_text(json.dumps(
            {'source': 'Receita Federal — Dados Abertos CNPJ', 'month': month, 'city': args.city, 'uf': args.uf, 'segment': name,
             'cnae_prefixes': prefixes, 'trade_name_pattern': trade.pattern, 'rows': len(items),
             'generated_at': datetime.now(timezone.utc).isoformat()}, indent=1) + '\n', encoding='utf-8')
        print(f'{len(items)} rows written to {target} from {month}')


if __name__ == '__main__':
    main()
