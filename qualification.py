"""Conservative, read-only qualification for Vitrine preview candidates."""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone
from urllib.parse import urlparse

import research_quality


SINGLE_FIELDS = ('name', 'address', 'phone', 'hours')


def _normalize(value):
    text = ''.join(c for c in unicodedata.normalize('NFKD', str(value or '')).casefold()
                   if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', ' ', text).strip()


def _key(field, value):
    if field == 'phone':
        return re.sub(r'\D', '', str(value or ''))
    return _normalize(value)


def _match_key(field, value):
    """Looser key for "do two sources say the same thing": street and number, or the phone digits."""
    if field == 'address':
        return research_quality._street_key(value) or _normalize(value)
    if field == 'phone':
        return research_quality._phone_key(value)
    return _normalize(value)


def automatic_site_check(lead, now=None):
    """True while the staged research holds a current "no site of its own found" verdict."""
    discovery = lead.get('discovery') if isinstance(lead.get('discovery'), dict) else {}
    verdict = discovery.get('site_verdict')
    verdict = verdict.get('status') if isinstance(verdict, dict) else verdict
    expiry, current = _instant(discovery.get('site_expires_at') or ''), _instant(now)
    return bool(discovery.get('workflow_version') == 2 and verdict == 'no_site_found' and expiry and current and expiry > current)


def _hostname(source):
    try:
        return (urlparse(str(source)).hostname or '').lower().removeprefix('www.')
    except ValueError:
        return ''


def _generic_name(value):
    name = _normalize(value)
    return (name in {'osasco sp', 'osasco sao paulo', 'barbearia', 'barbearias',
                     'barbearias osasco', 'barbearia osasco', 'resultados', 'diretorio'}
            or name.startswith(('barbearias em osasco', 'barbearia em osasco', 'resultados para')))


def in_pilot(segment):
    """Whether previews and the sales flow exist for this segment: barbershops only, for now."""
    return any(term in _normalize(segment) for term in ('barbearia', 'barber'))


def awaiting_review(lead):
    """A researched business the operator has not looked at: nobody checked its digital presence yet."""
    return bool(lead.get('discovery') and not lead.get('demo') and not lead.get('archived') and not lead.get('preview')
                and lead.get('website_state') == 'unknown' and in_pilot(lead.get('segment')))


def _instant(value):
    if value is None:
        return datetime.now(timezone.utc)
    if isinstance(value, datetime):
        parsed = value
    else:
        try:
            parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        except (TypeError, ValueError):
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def evaluate(lead, now=None):
    """Return qualification diagnostics without changing lead data or state."""
    facts = lead.get('facts') if isinstance(lead.get('facts'), list) else []
    facts = [fact for fact in facts if isinstance(fact, dict)]
    confirmed = [fact for fact in facts if fact.get('verified') is True]
    pending = [fact for fact in facts if fact.get('verified') is not True]
    by_field = {}
    for fact in confirmed:
        field = fact.get('field')
        value = str(fact.get('value') or '').strip()
        if field and value:
            by_field.setdefault(field, {}).setdefault(_key(field, value), []).append(value)

    conflicts = {}
    for field in SINGLE_FIELDS:
        groups = by_field.get(field, {})
        if len(groups) > 1:
            conflicts[field] = list(dict.fromkeys(value for values in groups.values() for value in values))

    name = str(lead.get('name') or '').strip()
    city = _normalize(lead.get('city'))
    segment = _normalize(lead.get('segment'))
    issues = []
    if lead.get('demo'):
        issues.append('Exemplo fictício não pode gerar prévia comercial.')
    if lead.get('archived'):
        issues.append('Oportunidade arquivada não pode gerar prévia.')
    if not name or _generic_name(name):
        issues.append('Nome genérico ou insuficiente; confirme a identidade do comércio.')
    if not city or 'osasco' not in city:
        issues.append('Cidade fora do piloto: confirme que o comércio fica em Osasco.')
    if not in_pilot(segment):
        issues.append('Segmento fora do piloto de barbearias.')

    matching_name = any(_key('name', fact.get('value')) == _key('name', name)
                        for fact in confirmed if fact.get('field') == 'name')
    if not matching_name:
        issues.append('Confirme o nome com uma fonte que corresponda ao comércio cadastrado.')
    if not by_field.get('address'):
        issues.append('Confirme o endereço com uma fonte.')
    if not by_field.get('services'):
        issues.append('Confirme ao menos um serviço com uma fonte.')
    if conflicts:
        labels = {'name': 'nome', 'address': 'endereço', 'phone': 'telefone', 'hours': 'horário'}
        issues.extend(f'Resolva as fontes confirmadas conflitantes de {labels[field]}.' for field in conflicts)

    website_state = lead.get('website_state')
    manual_evidence = len(str(lead.get('research_evidence') or '').strip()) >= 8
    discovery = lead.get('discovery') if isinstance(lead.get('discovery'), dict) else {}
    new_verdict = discovery.get('site_verdict')
    if isinstance(new_verdict, dict):
        new_verdict = new_verdict.get('status')
    is_v2 = discovery.get('workflow_version') == 2
    if website_state == 'exists':
        issues.append('Site próprio já registrado manualmente; não inclua como comércio sem site.')
    elif is_v2:
        expiry_value = discovery.get('site_expires_at')
        expiry = _instant(expiry_value) if expiry_value else None
        current = _instant(now)
        if expiry is None or current is None or expiry <= current:
            issues.append('A verificação automática de site venceu; pesquise novamente.')
        elif new_verdict != 'no_site_found':
            issues.append('A verificação atual não confirmou ausência de site próprio.')
    else:
        current_job = bool(discovery.get('job_id') and discovery.get('job_id') == discovery.get('current_job_id')
                           and discovery.get('status') == 'completed'
                           and discovery.get('website_check_complete') is True
                           and discovery.get('assessment') in ('not_found', 'social_only')
                           and not discovery.get('website_candidates'))
        if website_state not in ('not_found', 'social_only'):
            issues.append('Verifique e registre que não há site próprio identificado.')
        elif not manual_evidence and not current_job:
            issues.append('Registre evidência manual da pesquisa de site ou uma verificação completa da pesquisa atual.')

    # Suggestions are grouped as leads for review; cross-source agreement never verifies a fact.
    suggestions = {}
    for fact in pending:
        field = fact.get('field')
        value = str(fact.get('value') or '').strip()
        key = _match_key(field, value) if field and value else ''
        host = _hostname(fact.get('source'))
        if key and host:
            group = suggestions.setdefault((field, key), {'field': field, 'value': value, 'sources': []})
            if host not in group['sources']:
                group['sources'].append(host)
    corroborated = [dict(group, source_count=len(group['sources']), verified=False)
                    for group in suggestions.values() if len(group['sources']) >= 2]

    coverage = []
    all_fields = ('name', 'address', 'services', 'phone', 'hours')
    for field in all_fields:
        if by_field.get(field):
            status = 'confirmed'
        elif any(fact.get('field') == field for fact in pending):
            status = 'suggested'
        else:
            status = 'missing'
        coverage.append({'field': field, 'status': status})

    return {
        'eligible_for_preview': not issues,
        'issues': issues,
        'pending_count': len(pending),
        'confirmed_count': len(confirmed),
        'conflicts': conflicts,
        'coverage': coverage,
        'corroborated_suggestions': corroborated,
    }
