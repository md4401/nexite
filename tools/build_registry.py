"""Extract one city's barbershops from the Receita Federal CNPJ open data.

Standard library only. Downloads each Estabelecimentos archive, keeps the few
matching rows and deletes the archive, so it runs on a small CI disk.

    python tools/build_registry.py --city OSASCO --out datasets/osasco.csv
"""
from __future__ import annotations

import argparse
import base64
import csv
import io
import json
import re
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib import request

# Public share published by the Receita Federal; the token is the share id, not a credential.
SHARE = 'https://arquivos.receitafederal.gov.br/public.php/webdav/'
TOKEN = 'YggdBLfdninEJX9'
CNAE = '9602'  # class 96.02: hairdressing and other beauty treatment
# A surname such as BARBOSA must not match, so the trade word itself is required.
TRADE = re.compile(r'BARBEAR|BARBER|BARBEIR')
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


def rows(month, name):
    """Yield CSV rows of one archive without keeping it after the loop ends."""
    with tempfile.TemporaryFile() as archive:
        with fetch(f'{month}/{name}') as response:
            while chunk := response.read(1 << 20):
                archive.write(chunk)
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


def wanted(row, code, uf):
    if len(row) != 30:
        raise SystemExit(f'Unexpected layout: {len(row)} columns instead of 30.')
    if row[20] != code or row[5] != '02':  # other city, or not an active registration
        return False
    if row[19] != uf:
        raise SystemExit('Municipality code and state disagree; the file layout changed.')
    activities = [row[11], *row[12].split(',')]
    return any(activity.startswith(CNAE) for activity in activities) and bool(TRADE.search(row[4].upper()))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--city', default='OSASCO')
    parser.add_argument('--uf', default='SP')
    parser.add_argument('--out', type=Path, default=Path('datasets/osasco.csv'))
    parser.add_argument('--month', default='')
    parser.add_argument('--files', default='0-9', help='archive range, for a quick partial check')
    args = parser.parse_args()
    month = args.month or latest_month()
    code = city_code(month, args.city)
    first, last = (int(part) for part in args.files.split('-'))
    found = {}
    for index in range(first, last + 1):
        for row in rows(month, f'Estabelecimentos{index}.zip'):
            if wanted(row, code, args.uf):
                item = record(row)
                found[item['cnpj']] = item
        print(f'Estabelecimentos{index}: {len(found)} matches so far', flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open('w', encoding='utf-8', newline='') as target:
        writer = csv.DictWriter(target, FIELDS, lineterminator='\n')
        writer.writeheader()
        writer.writerows(sorted(found.values(), key=lambda item: item['cnpj']))
    args.out.with_suffix('.json').write_text(json.dumps(
        {'source': 'Receita Federal — Dados Abertos CNPJ', 'month': month, 'city': args.city, 'uf': args.uf,
         'cnae_class': CNAE, 'trade_name_pattern': TRADE.pattern, 'rows': len(found), 'generated_at': datetime.now(timezone.utc).isoformat()}, indent=1) + '\n', encoding='utf-8')
    print(f'{len(found)} rows written to {args.out} from {month}')


if __name__ == '__main__':
    main()
