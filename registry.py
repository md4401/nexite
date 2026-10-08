"""Research seeds from the official company registry extract in datasets/<city>-<segment>.csv.

The extract is built by tools/build_registry.py from Receita Federal open data.
A registered trade name and address identify the business; whether it has a
site of its own still has to be researched.
"""
from __future__ import annotations

import csv
import json
from functools import lru_cache
from pathlib import Path

import research_quality

ROOT = Path(__file__).resolve().parent / 'datasets'
SOURCE = 'Receita Federal — cadastro CNPJ (dados abertos)'
CONFIDENCE = 'cadastro oficial (CNPJ)'


def segment_key(segment):
    """File name part for what the operator typed: "Barbearias", "petshop" and "Pet shops" all resolve."""
    text = research_quality._normalize(segment).replace(' ', '')
    return 'barbearias' if 'barb' in text else 'petshops' if 'pet' in text else ''


@lru_cache(maxsize=8)
def load(city_key, segment):
    path = ROOT / f"{city_key.replace(' ', '-')}-{segment}.csv"
    if not city_key or not segment or not path.is_file():
        return ()
    with path.open(encoding='utf-8', newline='') as source:
        return tuple(csv.DictReader(source))


def month(city, segment):
    """Month of the Receita base the extract was built from ('2026-09'), or '' without an extract."""
    path = ROOT / f"{research_quality._city_key(city).replace(' ', '-')}-{segment_key(segment)}.json"
    try:
        return str(json.loads(path.read_text(encoding='utf-8')).get('month') or '')
    except (OSError, ValueError):
        return ''


def address(row, city):
    street = ', '.join(part for part in (row['street'], row['number']) if part)
    district = ' - '.join(part for part in (street, row['district']) if part)
    cep = row['cep'][:5] + '-' + row['cep'][5:] if len(row['cep']) == 8 else ''
    return ', '.join(part for part in (district, city, cep) if part)


def seeds(city, segment, neighborhood='', skip=(), limit=5):
    """Businesses not researched yet: the requested district first, then the longest established."""
    wanted = research_quality._normalize(neighborhood)
    rows = [row for row in load(research_quality._city_key(city), segment_key(segment))
            if row['number'].isdigit() and research_quality._tokens(row['name'])]
    rows.sort(key=lambda row: (bool(wanted) and wanted not in research_quality._normalize(row['district']), row['since'] or '9', row['cnpj']))
    # A company re-registered at the same door is one business; it used to take two places in a batch.
    doors = {}
    for row in rows:
        doors.setdefault((research_quality._normalize(row['name']), research_quality._normalize(row['street']), row['number']), []).append(row)
    # A door is done once any of its registrations was researched.
    rows = [group[0] for group in doors.values() if not any(row['cnpj'] in skip for row in group)]
    return [{'name': row['name'].title(), 'sources': [], '_seed_key': 'cnpj:' + row['cnpj'],
             'registry': {'cnpj': row['cnpj'], 'name': row['name'], 'address': address(row, city),
                          'phone': row['phone'], 'since': row['since']}} for row in rows[:limit]]


def facts(candidate):
    row = candidate['registry']
    source = f"{SOURCE}, CNPJ {row['cnpj']}"
    values = [('name', candidate['name']), ('address', row['address']), ('phone', row['phone'])]
    return [{'field': field, 'value': value, 'source': source, 'verified': False, 'confidence': CONFIDENCE}
            for field, value in values if value]
