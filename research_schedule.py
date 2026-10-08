"""Pure schedule decisions for bounded recurring discovery."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import unicodedata


# Prefeitura de Osasco, bairros listados em https://osasco.sp.gov.br/conselhos-tutelares-e-cmdca/
OSASCO_NEIGHBORHOODS = ('Centro', 'Presidente Altino', 'Bela Vista', 'Vila Yara', 'Quitaúna')


def _date(value, label):
    try:
        parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except (TypeError, ValueError):
        raise ValueError(f'{label} precisa ser uma data ISO válida.') from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _is_osasco(city):
    normalized = ''.join(char for char in unicodedata.normalize('NFKD', str(city or '').casefold())
                         if not unicodedata.combining(char)).strip()
    return normalized == 'osasco' or normalized.startswith(('osasco ', 'osasco,', 'osasco/', 'osasco-', 'osasco–'))


def _next_neighborhood(search_jobs):
    last_seen = {}
    for index, job in enumerate(search_jobs):
        if not isinstance(job, dict) or not _is_osasco(job.get('city')):
            continue
        neighborhood = str(job.get('neighborhood') or '').strip().casefold()
        neighborhood = next((name for name in OSASCO_NEIGHBORHOODS if name.casefold() == neighborhood), None)
        if not neighborhood:
            continue
        try:
            created = _date(job.get('created_at') or job.get('queued_at'), 'created_at')
        except ValueError:
            created = datetime.min.replace(tzinfo=timezone.utc)
        rank = (created, -index)
        if neighborhood not in last_seen or rank > last_seen[neighborhood]:
            last_seen[neighborhood] = rank

    return min(OSASCO_NEIGHBORHOODS,
               key=lambda name: (name in last_seen, last_seen.get(name, (datetime.min.replace(tzinfo=timezone.utc), 0))))


def plan(config, search_jobs, now=None):
    if not isinstance(config, dict):
        raise ValueError('Configuração inválida.')
    for key in ('enabled', 'research_enabled'):
        if key in config and not isinstance(config[key], bool):
            raise ValueError(f'{key} deve ser verdadeiro ou falso.')
    interval = config.get('research_interval_hours', 24)
    limit = config.get('research_limit', 5)
    if isinstance(interval, bool) or not isinstance(interval, int) or not 6 <= interval <= 168:
        raise ValueError('Intervalo da pesquisa deve ficar entre 6 e 168 horas.')
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
        raise ValueError('Limite da pesquisa deve ficar entre 1 e 20 negócios.')
    if not isinstance(search_jobs, (list, tuple)):
        raise ValueError('Lista de pesquisas inválida.')

    current = datetime.now(timezone.utc) if now is None else _date(now, 'now')
    current = current.astimezone(timezone.utc)
    next_value = config.get('next_research_at')
    scheduled = _date(next_value, 'next_research_at') if next_value else None
    next_at = scheduled.isoformat() if scheduled else None

    if not config.get('enabled', False):
        return {'due': False, 'reason': 'Automação global pausada.', 'request': None, 'next_at': next_at}
    if not config.get('research_enabled', False):
        return {'due': False, 'reason': 'Pesquisa programada desativada.', 'request': None, 'next_at': next_at}
    if any(isinstance(job, dict) and job.get('status') in ('queued', 'running', 'cancelling') for job in search_jobs):
        return {'due': False, 'reason': 'Já existe uma pesquisa em andamento.', 'request': None, 'next_at': next_at}
    if scheduled and scheduled > current:
        return {'due': False, 'reason': 'A próxima pesquisa ainda não venceu.', 'request': None, 'next_at': next_at}

    city = str(config.get('city') or '').strip()
    segment = str(config.get('segment') or '').strip()
    if not city or not segment:
        raise ValueError('Cidade e segmento são obrigatórios para pesquisar.')
    request = {
        'city': city,
        'segment': segment,
        'limit': limit,
        'page_limit': 6,
        'search_pages': 1,
        'max_queries': 60,
        'sources': ['maps', 'web', 'instagram', 'facebook'],
        'auto_import': True,
        'use_registry': True,
        'probe_domains': True,
    }
    if _is_osasco(city):
        request['neighborhood'] = _next_neighborhood(search_jobs)
    return {
        'due': True,
        'reason': 'Pesquisa programada disponível.',
        'request': request,
        'next_at': (current + timedelta(hours=interval)).isoformat(),
    }
