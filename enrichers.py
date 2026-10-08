"""Optional keyed providers for research. Each one is inactive until its key is configured.

BRAVE_SEARCH_API_KEY                         web search used when the free provider fails
ANTHROPIC_API_KEY (NEXITE_LLM_MODEL)         reads a page for facts the fixed patterns miss
INSTAGRAM_ACCESS_TOKEN + INSTAGRAM_USER_ID   public business profile through the official Graph API

Nothing here raises to the caller: a provider that is missing, slow or wrong
simply contributes nothing and the research continues on the free sources.
"""
from __future__ import annotations

import json
import os
import re
from urllib import request
from urllib.parse import urlencode

TIMEOUT = 20


def _json(url, payload=None, headers=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = request.Request(url, data=data, headers={'Accept': 'application/json', **({'Content-Type': 'application/json'} if data else {}), **(headers or {})})
    with request.urlopen(req, timeout=TIMEOUT) as response:
        return json.loads(response.read(2_000_000))


def _key(name):
    return os.environ.get(name, '').strip()


def brave_search(query, limit=8, page=1):
    """Search rows shaped like the free provider's ({title, href, body}), or None without a key."""
    key = _key('BRAVE_SEARCH_API_KEY')
    if not key:
        return None
    params = urlencode({'q': query, 'country': 'BR', 'search_lang': 'pt-br', 'count': min(20, limit), 'offset': page - 1})
    try:
        data = _json('https://api.search.brave.com/res/v1/web/search?' + params, headers={'X-Subscription-Token': key})
        rows = (data.get('web') or {}).get('results') or []
        return [{'title': row.get('title', ''), 'href': row.get('url', ''), 'body': row.get('description', '')} for row in rows if isinstance(row, dict)]
    except Exception:
        return None


def _squash(text):
    return ' '.join(str(text).split()).casefold()


def llm_facts(page_text, name, city):
    """(field, value) pairs a model copied from the page; anything not literally on the page is dropped."""
    key = _key('ANTHROPIC_API_KEY')
    if not key or not str(page_text).strip():
        return []
    prompt = (
        f'O texto abaixo é de uma página pública sobre a barbearia "{name}" em {city}. '
        'Copie do texto, sem alterar nenhum caractere, os dados DESTE negócio. Ignore outros negócios citados na página. '
        'Responda somente com JSON no formato {"address": string|null, "phone": string|null, "hours": string|null, "services": [string]}. '
        'Use null ou lista vazia quando o dado não estiver no texto.\n\n<pagina>\n' + str(page_text)[:12000] + '\n</pagina>')
    try:
        data = _json('https://api.anthropic.com/v1/messages',
                     {'model': _key('NEXITE_LLM_MODEL') or 'claude-haiku-4-5', 'max_tokens': 700, 'messages': [{'role': 'user', 'content': prompt}]},
                     {'x-api-key': key, 'anthropic-version': '2023-06-01'})
        reply = ''.join(block.get('text', '') for block in data.get('content', []) if isinstance(block, dict) and block.get('type') == 'text')
        parsed = json.loads(reply[reply.find('{'):reply.rfind('}') + 1])
    except Exception:
        return []
    if not isinstance(parsed, dict):
        return []
    page = _squash(page_text)
    services = parsed.get('services') if isinstance(parsed.get('services'), list) else []
    found = [(field, parsed.get(field)) for field in ('address', 'phone', 'hours')] + [('services', item) for item in services[:12]]
    # The model may only point at text; a value it rephrased or invented is not on the page and is discarded.
    return [(field, ' '.join(value.split())) for field, value in found
            if isinstance(value, str) and 3 <= len(_squash(value)) <= 300 and _squash(value) in page]


def instagram_profile(username):
    """Public data of a business profile via Business Discovery, or None when unavailable."""
    token, account = _key('INSTAGRAM_ACCESS_TOKEN'), _key('INSTAGRAM_USER_ID')
    if not token or not re.fullmatch(r'\d{5,25}', account) or not re.fullmatch(r'[A-Za-z0-9._]{1,30}', str(username)):
        return None
    fields = f'business_discovery.username({username}){{name,biography,website,followers_count,media_count}}'
    try:
        data = _json(f'https://graph.facebook.com/v23.0/{account}?' + urlencode({'fields': fields}), headers={'Authorization': 'Bearer ' + token})
        profile = data.get('business_discovery')
        if not isinstance(profile, dict):
            return None
        followers, posts = int(profile.get('followers_count') or 0), int(profile.get('media_count') or 0)
        if followers < 0 or posts < 0:
            return None
        return {'name': str(profile.get('name') or ''), 'bio': str(profile.get('biography') or '')[:1500], 'website': str(profile.get('website') or ''),
                'followers': followers, 'posts': posts}
    except Exception:
        return None
