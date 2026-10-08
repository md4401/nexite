"""Public search, evidence extraction and bounded background discovery jobs."""
from __future__ import annotations
import importlib.util
import ipaddress
import json
import os
import re
import secrets
import socket
import threading
import time
import unicodedata
import research_quality
import research_efficiency
import registry
import enrichers
import qualification
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from html import unescape
from html.parser import HTMLParser
from urllib import error, request, robotparser
from urllib.parse import quote, unquote, urlencode, urljoin, urlparse, urlunparse

SOURCE_NAMES = {'web': 'Web', 'instagram': 'Instagram', 'facebook': 'Facebook', 'maps': 'Google Maps'}
SOCIAL = research_quality._SOCIAL + research_quality._HUBS
DIRECTORIES = research_quality._LISTINGS + research_quality._BOOKING
USER_AGENT = 'VitrineResearch/0.2 (public-business-research; local operator)'
MAX_LEADS = 100
MAX_PENDING = 10
QUERY_INTERVAL = 1.0
RETRY_DELAY = 5.0
SERVICES = ('corte de cabelo', 'corte masculino', 'corte infantil', 'corte feminino',
            'barba', 'barboterapia', 'sobrancelha', 'pigmentação', 'coloração',
            'hidratação', 'progressiva', 'degradê', 'fade', 'platinado',
            'manicure', 'pedicure', 'banho e tosa')
RUNNING = {}
RUN_LOCK = threading.RLock()
LIVE_MAPS = {}  # Google Places content is transient and never copied into SQLite.
DISCOVERY_LEASE_SECONDS = 240
LEASE_CHECK_SECONDS = 5
# ponytail: one pilot city; add a row per city when the pilot expands.
LISTINGS = {('osasco', 'barbearias'): (
    # listing URL, its page parameter, pattern of the links to each business, what the entry is
    ('https://booksy.com/pt-br/s/barbearias/984720_osasco', 'businessesPage', r'/pt-br/\d+_[a-z0-9-]+_[a-z0-9-]+_\d+_[a-z0-9-]+', 'Perfil de agendamento'),
    ('https://www.solutudo.com.br/empresas/sp/osasco/barbearias', 'pagina', r'/empresas/sp/osasco/barbearias/[a-z0-9-]+-\d+', 'Cadastro em guia local'),
)}


def cloud_mode():
    return bool(os.environ.get('VERCEL') or os.environ.get('NEXITE_SERVERLESS') == '1')


class CloudDeadlineExceeded(Exception):
    """A bounded discovery slice ended and must be resumed by a later invocation."""


class CloudStop:
    """Event-compatible cancellation/deadline guard for one leased cloud job."""
    def __init__(self, service, job_id, owner, max_seconds):
        self.service, self.job_id, self.owner = service, job_id, owner
        self.deadline = time.monotonic() + max_seconds
        self.local = threading.Event()
        self.checked = None

    def is_set(self):
        if self.local.is_set():
            return True
        if time.monotonic() >= self.deadline:
            raise CloudDeadlineExceeded()
        # Every save re-checks the lease, so a short-lived cached answer cannot overwrite another worker.
        if self.checked is not None and time.monotonic() - self.checked < LEASE_CHECK_SECONDS:
            return False
        with self.service.connect() as db:
            row = db.execute('SELECT data FROM discovery_jobs WHERE id=?', (self.job_id,)).fetchone()
        job = json.loads(row['data']) if row else {}
        if job.get('status') != 'running' or job.get('lease_owner') != self.owner:
            self.local.set()
            return True
        self.checked = time.monotonic()
        return False

    def wait(self, timeout=None):
        if self.is_set():
            return True
        remaining = max(0, self.deadline - time.monotonic())
        if timeout is None:
            timeout = remaining
        self.local.wait(min(max(0, timeout), remaining))
        if self.local.is_set():
            return True
        if time.monotonic() >= self.deadline:
            raise CloudDeadlineExceeded()
        return False

    def set(self):
        self.local.set()


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def normalize(text):
    text = ''.join(c for c in unicodedata.normalize('NFKD', str(text)).casefold() if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', ' ', text).strip()


def domain(url):
    return (urlparse(url).hostname or '').lower().removeprefix('www.')


def on_domain(host, suffixes):
    return any(host == d or host.endswith('.' + d) for d in suffixes)


def source_type(url):
    host = domain(url)
    if on_domain(host, ('instagram.com',)):
        return 'instagram'
    if on_domain(host, ('facebook.com', 'fb.com')):
        return 'facebook'
    if on_domain(host, ('google.com', 'google.com.br', 'maps.google.com')) and ('maps' in url or '/place/' in url):
        return 'maps'
    return 'web'


def clean_url(url):
    parsed = urlparse(str(url))
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
        return ''
    # Read public pages only; some storefronts mutate carts through GET links.
    if re.search(r'(?:^|&)(?:add[-_]to[-_]cart|remove_item|delete|logout)=',unquote(parsed.query),re.I):
        return ''
    path = quote(parsed.path or '/', safe="/%:@!$&'()*+,;=~-._")
    return research_efficiency.canonical_url(urlunparse((parsed.scheme, parsed.netloc, path, '', parsed.query, '')))[:2000]


def safe_url(url):
    clean = clean_url(url)
    if not clean:
        raise ValueError('Endereço de fonte inválido.')
    parsed = urlparse(clean)
    if parsed.port not in (None, 80, 443):
        raise ValueError('Porta da fonte não permitida.')
    addresses = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == 'https' else 80))
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError('Fontes locais ou privadas não podem ser pesquisadas.')
    return clean


class SafeRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, safe_url(newurl))


def fetch_public(url, max_bytes=1500000):
    url = safe_url(url)
    opener = request.build_opener(SafeRedirect())
    with opener.open(request.Request(url, headers={'User-Agent': USER_AGENT, 'Accept': 'text/html,application/xhtml+xml'}), timeout=8) as response:
        content_type = response.headers.get_content_type()
        if content_type not in ('text/html', 'application/xhtml+xml', 'text/plain'):
            raise ValueError('A fonte não é uma página de texto.')
        raw = response.read(max_bytes + 1)
        if len(raw) > max_bytes:
            raise ValueError('Página acima do limite de pesquisa.')
        return raw.decode(response.headers.get_content_charset() or 'utf-8', errors='replace'), response.url


def robots_allows(url, cache=None):
    parsed = urlparse(safe_url(url))
    robots_url = f'{parsed.scheme}://{parsed.netloc}/robots.txt'
    if cache is not None and robots_url in cache:
        rule=cache[robots_url]
        return rule if isinstance(rule,bool) else rule.can_fetch(USER_AGENT,url)
    parser = robotparser.RobotFileParser()
    try:
        text, _ = fetch_public(robots_url, 80000)
        parser.parse(text.splitlines())
        if cache is not None:cache[robots_url]=parser
        return parser.can_fetch(USER_AGENT, url)
    except error.HTTPError as exc:
        if cache is not None:cache[robots_url]=exc.code==404
        return exc.code == 404
    except Exception:
        if cache is not None:cache[robots_url]=False
        return False


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text, self.links, self.jsonld = [], [], []
        self.hidden = 0
        self.in_json = False
        self.buffer = []
        self.meta, self.images, self.image_roles = {}, [], {}
        self.anchor, self.link_labels = None, {}

    def handle_starttag(self, tag, attrs):
        attrs = {key:value or '' for key,value in attrs}
        if tag in ('script', 'style', 'noscript'):
            self.hidden += 1
        if tag == 'script' and attrs.get('type', '').lower() == 'application/ld+json':
            self.in_json, self.buffer = True, []
        if tag == 'a' and attrs.get('href'):
            self.links.append(attrs['href'])
            self.anchor=(attrs['href'],[])
        if tag == 'meta':
            key = attrs.get('property', attrs.get('name', '')).lower()
            if key in ('description', 'og:description', 'og:title', 'og:image', 'og:image:alt'):
                self.meta[key] = attrs.get('content', '')[:1500]
        if tag in ('img', 'source'):
            alt = attrs.get('alt', '')[:150]
            role = 'logo' if re.search(r'\blogo\b', ' '.join((alt, attrs.get('class', ''), attrs.get('id', ''))), re.I) else 'photo'
            if tag == 'img' and attrs.get('src'):
                self.images.append((attrs['src'], alt))
                self.image_roles[attrs['src']] = role
            # Simple srcset only: pick its largest width/density candidate.
            candidates = []
            for item in attrs.get('srcset', '').split(',')[:8]:
                match = re.fullmatch(r'\s*(\S+)\s+(\d+(?:\.\d+)?)(w|x)\s*', item)
                if match:
                    candidates.append((float(match[2]), match[1]))
            if candidates:
                image = max(candidates)[1]
                self.images.append((image, alt))
                self.image_roles[image] = role
        if tag in ('p', 'div', 'li', 'h1', 'h2', 'h3', 'br', 'address', 'tr') and not self.hidden:
            self.text.append('\n')

    def handle_endtag(self, tag):
        if tag=='a' and self.anchor:
            self.link_labels[self.anchor[0]]=' '.join(self.anchor[1])[:200]
            self.anchor=None
        if tag == 'script' and self.in_json:
            try:
                self.jsonld.append(json.loads(''.join(self.buffer)))
            except (ValueError, TypeError):
                pass
            self.in_json = False
        if tag in ('script', 'style', 'noscript'):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if self.in_json:
            self.buffer.append(data)
        elif not self.hidden and data.strip():
            self.text.append(data.strip())
            if self.anchor:self.anchor[1].append(data.strip()[:200])


def schema_nodes(obj):
    if isinstance(obj, list):
        for child in obj:
            yield from schema_nodes(child)
    elif isinstance(obj, dict):
        yield obj
        if '@graph' in obj:
            yield from schema_nodes(obj['@graph'])


def name_tokens(name):
    return {t for t in normalize(name).split() if t not in {'barbearia', 'barbearias', 'barber', 'shop', 'pet', 'pets', 'petshop', 'de', 'do', 'da', 'em', 'osasco', 'sp', 'sao', 'paulo', 'unidade'} and len(t) > 2}


def identity_matches(name, text):
    tokens = name_tokens(name)
    words = set(normalize(text).split())
    if tokens:
        return len(tokens & words) / len(tokens) >= .66
    return normalize(name) in normalize(text)


def candidate_name(result, city):
    title = unescape(result.get('title', '')).strip()
    title = re.split(r'\s*[-–—]\s*(?:Instagram|Facebook|Google Maps|Faça|Faca|Agende|Booksy|Barbearia em)\b', title, flags=re.I)[0]
    title = re.sub(r'\s*\(@.*$', '', title)
    title = re.split(r'\s*\|\s*', title)[0]
    title = re.sub(r'\s*[-–—]\s*' + re.escape(city) + r'\s*$', '', title, flags=re.I)
    title = re.sub(r'\s+', ' ', title).strip(' -–—|')
    if len(title) < 3 or len(title) > 120:
        return ''
    norm = normalize(title)
    if re.search(r'\b(melhores|perto de mim|resultados|encontre|reels|popular|imprensa|facebook|instagram|servico de barbearia)\b', norm):
        return ''
    if norm in {normalize('Barbearias em ' + city), normalize('Barbearia em ' + city)}:
        return ''
    if norm in {'barbearia','barbearias','barber shop','barbershop','salao','salao de beleza','pet shop','loja'}:
        return ''
    return title


def result_matches(name, result, city):
    # Search snippets may concatenate neighboring businesses; compare the primary title only.
    primary = candidate_name(result, city)
    if not primary:
        return False
    located=normalize(city) in normalize(' '.join(str(result.get(k,'')) for k in ('title','snippet','url')))
    own_site=result.get('source')=='web' and not on_domain(domain(result['url']),SOCIAL+DIRECTORIES) and own_domain_candidate(name,result['url'])
    if not located and not own_site:
        return False
    tokens = name_tokens(name)
    if not tokens:
        return normalize(primary) == normalize(name)
    other=name_tokens(primary)-{'home','inicio','oficial','site'}
    return bool(other) and len(tokens & other)/len(tokens)>=.66 and len(tokens & other)/len(other)>=.66


def own_domain_candidate(name, url):
    host = normalize(domain(url)).replace(' ', '')
    tokens = name_tokens(name)
    if tokens:
        return sum(t in host for t in tokens) / len(tokens) >= .66
    return normalize(name).replace(' ', '') in host


def profile_result(result):
    parsed = urlparse(result['url'])
    parts = [p for p in parsed.path.split('/') if p]
    if result['source'] == 'instagram':
        return len(parts) == 1 and parts[0] not in ('explore', 'popular', 'accounts', 'p', 'reel', 'reels', 'stories')
    if result['source'] == 'facebook':
        return bool(parts) and parts[0] not in ('reel', 'watch', 'groups', 'events', 'login', 'share', 'sharer.php') and 'posts' not in parts and 'videos' not in parts
    return True


def search(query, limit=8, page=1):
    from ddgs import DDGS
    from ddgs.exceptions import DDGSException
    try:
        results = DDGS(timeout=15).text(query, region='br-pt', safesearch='moderate', max_results=limit, page=page,
                                      backend='google,duckduckgo,brave,mojeek,yahoo')
    except DDGSException as exc:
        if str(exc).strip().rstrip('.')=='No results found':return []
        try:
            results = enrichers.brave_search(query, limit, page)
        except Exception:
            raise exc from None
        if results is None:
            raise
    normalized = []
    seen = set()
    for item in results:
        url = clean_url(item.get('href', ''))
        if not url or url in seen:
            continue
        seen.add(url)
        normalized.append({'title': str(item.get('title', ''))[:200], 'url': url,
                           'snippet': str(item.get('body', ''))[:450], 'source': source_type(url), 'at': timestamp()})
    return normalized


def search_failure(exc):
    detail=(type(exc).__name__+' '+str(exc)).casefold()
    if re.search(r'ratelimit|rate limit|too many|\b429\b',detail):return 'limite temporário de requisições do provedor'
    if re.search(r'\b403\b|forbidden|captcha|challenge',detail):return 'acesso bloqueado pelo provedor'
    if re.search(r'timeout|timed out',detail):return 'tempo de resposta excedido'
    if re.search(r'certificate|ssl|tls',detail):return 'falha ao validar a conexão segura'
    if re.search(r'connect|network|10061',detail):return 'falha de conexão com o provedor'
    return 'provedor de busca indisponível'


def maps_places(query, limit):
    key = os.environ.get('GOOGLE_MAPS_API_KEY', '').strip()
    if not key:
        return []
    try:
        places, token = [], ''
        for _ in range(3):
            body = {'textQuery':query, 'languageCode':'pt-BR', 'regionCode':'BR', 'pageSize':min(limit,20)}
            if token:
                body['pageToken'] = token
            req = request.Request('https://places.googleapis.com/v1/places:searchText', data=json.dumps(body).encode(),
                headers={'Content-Type':'application/json','X-Goog-Api-Key':key,
                         'X-Goog-FieldMask':'places.id,places.displayName,places.formattedAddress,places.googleMapsUri,nextPageToken'})
            with request.urlopen(req, timeout=12) as response:
                payload = json.loads(response.read(500000))
            places.extend(payload.get('places', []))
            token = payload.get('nextPageToken', '')
            if len(places) >= limit or not token:
                break
        return places[:limit]
    except error.HTTPError as exc:
        raise ValueError(f'Google Maps retornou HTTP {exc.code}. Confira a chave e a ativação da Places API.') from None
    except Exception as exc:
        raise ValueError(f'Consulta ao Google Maps indisponível ({type(exc).__name__}). Confira a configuração.') from None


def maps_details(place_id):
    key = os.environ.get('GOOGLE_MAPS_API_KEY', '').strip()
    if not key:
        raise ValueError('Configure a chave da Places API no painel de pesquisa.')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,200}', str(place_id)):
        raise ValueError('Identificador do Google Maps inválido.')
    req = request.Request('https://places.googleapis.com/v1/places/'+quote(place_id)+'?languageCode=pt-BR',
        headers={'X-Goog-Api-Key':key,'X-Goog-FieldMask':'id,displayName,formattedAddress,location,nationalPhoneNumber,websiteUri,regularOpeningHours,rating,userRatingCount,googleMapsUri'})
    try:
        with request.urlopen(req, timeout=12) as response:
            return json.loads(response.read(300000))
    except error.HTTPError as exc:
        raise ValueError(f'Google Maps retornou HTTP {exc.code}. Confira chave, API e quotas.') from None
    except Exception as exc:
        raise ValueError(f'Detalhes do Google Maps indisponíveis ({type(exc).__name__}). Confira a configuração.') from None


# Research nobody reviews only lengthens the queue: the scheduled run waits while more than this many wait for the operator.
REVIEW_BACKLOG = 10


def listing_seeds(city, segment, known, limit, warnings=None):
    """Businesses listed on a booking platform for the city: active, reachable and usually without a site of their own."""
    found, names = [], set()
    for base, parameter, pattern, kind in LISTINGS.get((research_quality._city_key(city), registry.segment_key(segment)), ()) if limit > 0 else ():
        for page in range(1, 4):
            url = base + (f'?{parameter}={page}' if page > 1 else '')
            if not robots_allows(url):
                break
            links = list(dict.fromkeys(re.findall(pattern, fetch_public(url)[0])))
            if not links:
                if page == 1 and warnings is not None:
                    # A listing never has an empty first page; the site most likely changed its link format.
                    warnings.append(f'{kind}: a listagem em {domain(base)} não trouxe nenhuma entrada; o formato da página pode ter mudado.')
                break
            for path in links:
                link = clean_url(urljoin(base, path))
                slug = path.rsplit('/', 1)[-1]
                name = (slug.split('_')[1] if '_' in slug else re.sub(r'-\d+$', '', slug)).replace('-', ' ').title()
                # The same business is often on both listings; the first one (kept by the business) wins.
                if link in known or not name_tokens(name) or normalize(name) in names:
                    continue
                names.add(normalize(name))
                found.append({'name': name, '_seed_key': link, 'sources': [{'title': name, 'url': link, 'source': 'web', 'access': 'indexed',
                              'snippet': f'{kind} em {city}.', 'at': timestamp()}]})
                if len(found) >= limit:
                    return found
    return found


def site_issues(text, url):
    """Plain signs that an existing site serves the business badly."""
    parser = PageParser(); parser.feed(text)
    lowered = text.casefold()
    issues = []
    if not url.startswith('https://'):
        issues.append('sem conexão segura (HTTPS)')
    if not re.search(r'<meta[^>]+name=["\']viewport', lowered):
        issues.append('sem versão para celular')
    if re.search(r'em constru[cç][aã]o|under construction|dom[ií]nio [àa] venda|domain (?:is )?for sale', lowered):
        issues.append('em construção ou domínio à venda')
    elif len(' '.join(parser.text)) < 600:
        issues.append('quase sem conteúdo')
    return issues


def domain_labels(name):
    """Likely domain names for a business: full name, without the trade word, and the distinctive words."""
    words = normalize(name).split()
    tokens = name_tokens(name)
    core = ''.join(word for word in words if word in tokens)
    trades = ('barbearia', 'barbearias', 'barber', 'shop', 'pet', 'pets', 'petshop')
    trade = 'petshop' if {'pet', 'pets', 'petshop'} & set(words) else 'barbearia'
    options = [''.join(words), ''.join(word for word in words if word not in trades), trade + core, core]
    return [label for label in dict.fromkeys(options) if tokens and 6 <= len(label) <= 40][:4]


def no_such_host(exc):
    """True only when the name does not exist; a temporary DNS failure proves nothing."""
    return isinstance(exc, socket.gaierror) and exc.errno in (socket.EAI_NONAME, getattr(socket, 'EAI_NODATA', socket.EAI_NONAME))


def head_office(number):
    """Company number of the head office (branch 0001) for any establishment of the same company."""
    def check(digits, weights):
        rest = sum(int(digit) * weight for digit, weight in zip(digits, weights)) % 11
        return '0' if rest < 2 else str(11 - rest)
    base = number[:8] + '0001'
    first = check(base, (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2))
    return base + first + check(base + first, (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2))


def rdap_domain_count(number):
    """How many .br domains a company holds, straight from the registry (0 when it never registered one).

    A domain is usually registered by the head office, so a branch is checked under both numbers.
    """
    number, total = re.sub(r'\D', '', number), 0
    for entity in dict.fromkeys((number, head_office(number))):
        req = request.Request('https://rdap.registro.br/entity/' + entity, headers={'User-Agent': USER_AGENT, 'Accept': 'application/rdap+json'})
        try:
            with request.urlopen(req, timeout=8) as response:
                total += int(json.loads(response.read(200000)).get('nicbr_domainCount') or 0)
        except error.HTTPError as exc:
            if exc.code != 404:
                raise
    return total


def cep_lookup(cep):
    """District and city of a postcode from the public postcode service, or None when it is unknown."""
    digits=re.sub(r'\D','',str(cep))
    if len(digits)!=8:
        return None
    with request.urlopen(request.Request(f'https://viacep.com.br/ws/{digits}/json/',headers={'User-Agent':USER_AGENT}),timeout=8) as response:
        data=json.loads(response.read(20000))
    return None if data.get('erro') else {'district':str(data.get('bairro') or ''),'city':str(data.get('localidade') or ''),'uf':str(data.get('uf') or '')}


def rdap_lookup(host):
    """Registration of a .br domain: None when free, otherwise the registrant's company number (may be empty)."""
    req = request.Request('https://rdap.registro.br/domain/' + host, headers={'User-Agent': USER_AGENT, 'Accept': 'application/rdap+json'})
    try:
        with request.urlopen(req, timeout=8) as response:
            data = json.loads(response.read(200000))
    except error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    return re.sub(r'\D', '', next((public.get('identifier', '') for entity in data.get('entities', []) if 'registrant' in entity.get('roles', [])
                                   for public in entity.get('publicIds', []) if public.get('type') == 'cnpj'), ''))


def tidy_address(text):
    """One readable form: no repeated parts, plain house number, postcode last."""
    text = re.sub(r'\bn(?:[º°o.]|[uú]mero)?\s*(?=\d)', '', str(text), flags=re.I)
    parts, seen, postcode = [], set(), ''
    for part in (piece.strip(' .') for piece in text.split(',')):
        key = normalize(part)
        if not key or key in seen:
            continue
        seen.add(key)
        if re.fullmatch(r'\d{5}-?\d{3}', part):
            postcode = part
        else:
            parts.append(part)
    return ', '.join(parts + ([postcode] if postcode else []))


WEEK = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
WEEK_PT = ('Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo')


def days_label(days):
    """Structured weekdays in Portuguese, a run of three or more as a range."""
    names = [str(day).rsplit('/', 1)[-1] for day in days]
    found = sorted({WEEK.index(name.casefold()) for name in names if name.casefold() in WEEK})
    if not found:
        return ' / '.join(names)
    if len(found) >= 3 and found[-1] - found[0] == len(found) - 1:
        return f'{WEEK_PT[found[0]]} a {WEEK_PT[found[-1]].lower()}'
    labels = [WEEK_PT[index] if position == 0 else WEEK_PT[index].lower() for position, index in enumerate(found)]
    return ', '.join(labels[:-1]) + (' e ' if len(labels) > 1 else '') + labels[-1]


def suggested_facts(name, sources, city, city_checked=False):
    facts, seen = [], set()
    def add(field, value, source, confidence):
        value = str(value).strip()[:1000]
        key = (field, normalize(value), source)
        if value and key not in seen:
            seen.add(key)
            facts.append({'field': field, 'value': value, 'source': source, 'verified': False, 'confidence': confidence})
    non_maps = [s for s in sources if s['source'] != 'maps']
    if non_maps:
        add('name', name, non_maps[0]['url'], 'identidade a conferir')
    for source in non_maps:
        text = source.get('snippet', '')
        if not city_checked and normalize(city) not in normalize(text+' '+source.get('title','')+' '+source['url']):
            continue
        for phone in re.findall(r'(?:\+55\s*)?\(?\d{2}\)?[\s.-]*9?\d{4}[\s.-]*\d{4}\b', text):
            add('phone', phone, source['url'], 'trecho indexado')
        match = re.search(r'\b(?:Rua|R\.|Avenida|Av\.?|Alameda|Travessa)\s+[^.;|\n]{3,110}?[,\s]+\d{1,5}\b[^.;|\n]{0,45}', text, re.I)
        if match:
            add('address', tidy_address(match[0]), source['url'], 'trecho indexado')
        for term in SERVICES:
            if re.search(r'\b' + re.escape(term) + r'\b', text, re.I):
                add('services', term.capitalize(), source['url'], 'trecho indexado')
        for line in text.splitlines():
            if re.search(r'\b(?:segunda|terça|quarta|quinta|sexta|sábado|domingo|seg\.?\s+a\s+s[áa]b|hor[áa]rio)\b', line, re.I) and re.search(r'\d{1,2}(?::\d{2}|h)', line):
                add('hours', line.strip()[:200], source['url'], 'texto público; horário a conferir')
    return facts


def extract_page_facts(text, url, name, city):
    parser = PageParser()
    parser.feed(text)
    facts = []
    for payload in parser.jsonld:
        for node in schema_nodes(payload):
            types = node.get('@type', [])
            types = [types] if isinstance(types, str) else types
            if not isinstance(types, list) or not any(t in {'LocalBusiness','HairSalon','BarberShop','HealthAndBeautyBusiness','Store','Organization'} for t in types):
                continue
            if not identity_matches(name, str(node.get('name', ''))):
                continue
            address = node.get('address')
            if isinstance(address, dict):
                locality = str(address.get('addressLocality', ''))
                if locality and normalize(city) not in normalize(locality):
                    continue
                street = str(address.get('streetAddress', ''))
                address = tidy_address(', '.join(str(address.get(k,'')) for k in ('streetAddress','addressLocality','addressRegion','postalCode') if address.get(k))) if street else ''
            for field, value in [('address',address), ('phone',node.get('telephone')), ('hours',node.get('openingHours'))]:
                if isinstance(value, list):
                    value = ' · '.join(str(v) for v in value)
                if isinstance(value, str) and value.strip():
                    facts.append({'field':field,'value':value[:1000],'source':url,'verified':False,'confidence':'dados estruturados do site'})
    links = [clean_url(urljoin(url,link)) for link in parser.links]
    profiles = [link for link in links if link and source_type(link) in ('instagram','facebook')]
    return facts, list(dict.fromkeys(profiles))[:6]



def public_link(value, base=''):
    url = clean_url(urljoin(base, str(value)))
    if not url:
        return ''
    parsed = urlparse(url)
    host = parsed.hostname or ''
    if parsed.port not in (None,80,443) or host == 'localhost' or host.endswith(('.localhost','.local','.internal')):
        return ''
    try:
        if not ipaddress.ip_address(host).is_global:
            return ''
    except ValueError:
        pass
    return url


def extract_public_page(text, url, name, city, trusted=False):
    parser = PageParser(); parser.feed(text)
    visible = ' '.join(parser.text)
    visible = re.split(r'(?:Você também pode|Outros negócios|Estabelecimentos próximos|You may also)', visible, flags=re.I)[0][:18000]
    matching = [n for payload in parser.jsonld for n in schema_nodes(payload)
                if isinstance(n.get('@type'), (str,list)) and identity_matches(name, n.get('name',''))
                and any(t in {'LocalBusiness','HairSalon','BarberShop','Store','Organization','HealthAndBeautyBusiness'}
                        for t in ([n.get('@type')] if isinstance(n.get('@type'),str) else n.get('@type',[])))]
    localities = [n.get('address',{}).get('addressLocality','') for n in matching if isinstance(n.get('address'),dict)]
    if localities and all(loc and normalize(city) not in normalize(loc) for loc in localities):
        return [], [], [], 'Página de outra cidade; dados descartados.'
    matching=[n for n in matching if not isinstance(n.get('address'),dict) or not n['address'].get('addressLocality') or normalize(city) in normalize(n['address']['addressLocality'])]
    description = parser.meta.get('description', parser.meta.get('og:description',''))
    if not (matching or trusted or identity_matches(name, parser.meta.get('og:title','')+' '+description+' '+visible[:1800])):
        return [], [], [], 'Identidade não confirmada na página; dados descartados.'
    if not trusted and not any(loc and normalize(city) in normalize(loc) for loc in localities) and normalize(city) not in normalize(description+' '+visible):
        contact_links=[public_link(href,url) for href in parser.links
                       if re.search(r'contato|contact|sobre|about',urlparse(urljoin(url,href)).path,re.I)]
        return [], [link for link in contact_links if link and domain(link)==domain(url)], [], 'Cidade e unidade não confirmadas na página; dados descartados.'
    if source_type(url) in ('instagram','facebook') and len(visible)<1500 and re.search(r'log in|entrar no|iniciar sess[ãa]o', visible, re.I):
        return [], [], [], 'Perfil exige login; mantidas apenas as referências indexadas.'
    facts, profiles = extract_page_facts(text,url,name,city)
    structured_address = any(fact['field'] == 'address' for fact in facts)
    facts.extend(fact for fact in suggested_facts(name,[{'url':url,'source':source_type(url),'snippet':description+'\n'+visible}],city,city_checked=True)[1:]
                 if not (structured_address and fact['field'] == 'address'))
    details, links = [], []
    def add(kind, value, target=url, **extra):
        if value and len(details)<40:
            entry={'kind':kind,'value':str(value)[:500],'url':target,'source':url,'at':timestamp(),'verified':False}
            entry.update(extra)
            if not any(e['kind']==kind and e['value']==entry['value'] for e in details):
                details.append(entry)
    for href in parser.links:
        if href.lower().startswith('tel:'):
            phone = re.sub(r'[^+0-9]','',unquote(href[4:]))
            if 10<=len(phone.lstrip('+'))<=13:
                facts.append({'field':'phone','value':phone,'source':url,'verified':False,'confidence':'link de telefone público'})
        if href.lower().startswith('mailto:'):
            mail = unquote(href[7:]).split('?')[0]
            if re.fullmatch(r'[A-Za-z0-9.!#$%&*+/_=?^-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}',mail):
                add('email',mail)
        link = public_link(href,url)
        if not link: continue
        links.append(link)
        if not on_domain(domain(link),SOCIAL+DIRECTORIES) and re.search(r'^(site|website)$|\b(site oficial|nosso site|visite o site)\b',normalize(parser.link_labels.get(href,''))):
            add('website',link)
        if on_domain(domain(link),('wa.me','api.whatsapp.com','web.whatsapp.com')):
            add('whatsapp',link)
        booking_platform=on_domain(domain(link),('booksy.com','appbarber.com.br','trinks.com','fresha.com'))
        if on_domain(domain(link),('booksy.com',)):
            booking_platform=bool(re.match(r'^/[a-z]{2}-[a-z]{2}/(?!(?:s|p|account)(?:/|$))[^/]+',urlparse(link).path))
        if booking_platform or re.search(r'agend|reserva|booking',urlparse(link).path,re.I):
            add('booking',link)
    for mail in re.findall(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}',description+' '+visible):
        add('email',mail)
    for line in (description+'\n'+visible).splitlines():
        if re.search(r'R\$\s*\d+[.,]\d{2}',line):
            for price in re.finditer(r'R\$\s*\d+[.,]\d{2}',line):
                add('price',line[max(0,price.start()-65):price.end()+40].strip())
    def add_image(image, alt='', role='photo'):
        if not isinstance(image,str):return
        link=public_link(image,url)
        if link:
            alt=str(alt or '')[:150]
            add('image',link+' '+alt,image_url=link,alt=alt,role=role,source_url=url)
    if parser.meta.get('og:image'):
        add_image(parser.meta['og:image'],parser.meta.get('og:image:alt','Imagem de apresentação'))
    for image,alt in parser.images[:12]:
        add_image(image,alt,parser.image_roles.get(image,'photo'))
    def structured_images(value):
        if isinstance(value,str):
            yield value,''
        elif isinstance(value,dict):
            link=value.get('url') or value.get('contentUrl')
            if isinstance(link,str):
                yield link,value.get('caption') or value.get('name') or ''
        elif isinstance(value,list):
            for item in value[:12]:
                yield from structured_images(item)
    for node in matching:
        for field,role in (('logo','logo'),('image','photo')):
            for image,alt in structured_images(node.get(field)):
                add_image(image,alt,role)
        structured_links=node.get('sameAs',[])
        structured_links=structured_links if isinstance(structured_links,list) else [structured_links]
        for raw_link in [node.get('url','')]+structured_links[:12]:
            if not isinstance(raw_link,str) or not raw_link:continue
            link=public_link(raw_link,url)
            if not link:continue
            links.append(link)
            if not on_domain(domain(link),SOCIAL+DIRECTORIES):add('website',link)
        email=node.get('email')
        if isinstance(email,str) and re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):add('email',email)
        for item in node.get('openingHoursSpecification',[]) if isinstance(node.get('openingHoursSpecification'),list) else [node.get('openingHoursSpecification',{})]:
            if isinstance(item,dict) and item.get('opens') and item.get('closes'):
                days=item.get('dayOfWeek',[]);days=days if isinstance(days,list) else [days]
                label=days_label(days)
                facts.append({'field':'hours','value':f"{label}: {item['opens']}–{item['closes']}",'source':url,'verified':False,'confidence':'horário estruturado; conferir'})
        def stated(kind, value, target=url):
            value=' '.join(str(value or '').split())[:300]
            if value and not any(d['kind']==kind for d in details):
                details.insert(0,{'kind':kind,'value':value,'url':target,'source':url,'at':timestamp(),'verified':False})
        stated('description',node.get('description') if isinstance(node.get('description'),str) else '')
        logo=node.get('logo'); logo=public_link(logo.get('url','') if isinstance(logo,dict) else logo if isinstance(logo,str) else '',url)
        stated('logo',logo,logo or url)
        geo=node.get('geo')
        if isinstance(geo,dict) and geo.get('latitude') and geo.get('longitude'):
            stated('location',f"{geo['latitude']}, {geo['longitude']}")
        payment=node.get('paymentAccepted')
        payment=', '.join(str(item) for item in payment) if isinstance(payment,list) else payment if isinstance(payment,str) else ''
        for english,portuguese in (('credit card','cartão de crédito'),('debit card','cartão de débito'),('cash','dinheiro')):
            payment=re.sub(english,portuguese,payment,flags=re.I)
        stated('payment',payment)
        price_range=node.get('priceRange') if isinstance(node.get('priceRange'),str) else ''
        stated('price_range',re.sub(r'^BRL\s*([\d.,]+)\s*-\s*([\d.,]+)$',lambda found:f"R$ {found[1].replace('.',',')} a {found[2].replace('.',',')}",price_range.strip()))
        staff=node.get('employee')
        if isinstance(staff,list) and staff:
            stated('team',f'{len(staff)} profissionais')  # the count only; names of people are not collected
        postal=node.get('address',{}).get('postalCode') if isinstance(node.get('address'),dict) else ''
        stated('cep',postal if isinstance(postal,str) and re.fullmatch(r'\d{5}-?\d{3}',postal.strip()) else '')
        for profile in structured_links[:12]:
            link=public_link(profile,url) if isinstance(profile,str) else ''
            handle=urlparse(link).path.strip('/') if link else ''
            # A bare network address (no profile after the host) is the platform's placeholder, not the business.
            if handle and source_type(link) in ('instagram','facebook') and profile_result({'url':link,'source':source_type(link)}):
                stated(source_type(link),link,link)
        rating=node.get('aggregateRating')
        if isinstance(rating,dict):
            try:
                details.insert(0,{'kind':'rating','value':f"{float(rating['ratingValue']):.1f} em {int(rating['reviewCount'])} avaliações".replace('.',',',1),
                                  'url':url,'source':url,'at':timestamp(),'verified':False})
            except (KeyError, TypeError, ValueError):
                pass
        offers=node.get('makesOffer',[])
        for offer in offers[:12] if isinstance(offers,list) else []:
            if isinstance(offer,dict) and isinstance(offer.get('name'),str) and offer['name'].strip():
                facts.append({'field':'services','value':offer['name'].strip()[:160],'source':url,'verified':False,'confidence':'cardápio do perfil; conferir'})
                if offer.get('price') is not None:
                    add('price',f"{offer['name'].strip()[:120]}: R$ {offer['price']}")
        catalog=node.get('hasOfferCatalog',{})
        if isinstance(catalog,dict):
            items=catalog.get('itemListElement',[])
            for item in items[:25] if isinstance(items,list) else []:
                if not isinstance(item,dict): continue
                service=item.get('itemOffered',{})
                if isinstance(service,dict) and isinstance(service.get('name'),str):
                    facts.append({'field':'services','value':service['name'][:160],'source':url,'verified':False,'confidence':'catálogo estruturado; conferir'})
                if item.get('price') is not None:
                    add('price',f"{service.get('name','Serviço') if isinstance(service,dict) else 'Serviço'}: {item.get('priceCurrency','')} {item['price']}")
    return facts, list(dict.fromkeys(profiles+links)), details, ''


def fact_key(field,value):
    if field=='phone':
        digits=re.sub(r'\D','',str(value))
        return digits[2:] if len(digits) in (12,13) and digits.startswith('55') else digits
    return normalize(value)


def compare_evidence(facts):
    groups={}
    for fact in facts:
        key=(fact['field'],fact_key(fact['field'],fact['value']))
        groups.setdefault(key,{'field':fact['field'],'value':fact['value'],'sources':set()})['sources'].add(domain(fact['source']))
    # ponytail: concordance across domains is evidence, not proof of independent ownership or truth.
    agreement=[{'field':v['field'],'value':v['value'],'domains':sorted(v['sources']),'count':len(v['sources'])}
               for v in groups.values() if len(v['sources'])>1]
    conflicts=[]
    for field in ('address','phone','hours'):
        values=[v['value'] for v in groups.values() if v['field']==field]
        if len(values)>1: conflicts.append({'field':field,'values':values[:8]})
    return {'agreement':agreement,'conflicts':conflicts,'requires_review':True}


def enrich_public(candidate, city, page_limit, stop, checkpoint=None):
    roots=[s['url'] for s in candidate['sources'] if s['source']!='maps']
    roots.sort(key=lambda u:(source_type(u)!='web',on_domain(domain(u),DIRECTORIES)))
    if candidate.get('_page_queue_initialized'):
        queue=[(str(item[0]),bool(item[1])) for item in candidate.get('_page_queue',[]) if isinstance(item,(list,tuple)) and len(item)==2]
    else:
        queue=[(u,False) for u in dict.fromkeys(roots)][:page_limit]
        candidate['_page_queue_initialized']=True
    visited=set(candidate.get('_visited_pages',[])); robots_cache={}
    candidate.setdefault('details',[]); candidate.setdefault('page_notes',[]); candidate.setdefault('pages_read',0)
    while queue and len(visited)<page_limit and not stop.is_set():
        url,trusted=queue.pop(0)
        if url in visited:continue
        try:
            if not robots_allows(url,robots_cache):
                candidate['page_notes'].append({'url':url,'reason':'Leitura indisponível ou não permitida; referências indexadas preservadas.'})
                for reference in candidate['sources']:
                    if reference['url'] == url: reference['read_status'] = 'unavailable'
            else:
                text,final=fetch_public(url)
                final=public_link(final)
                if final:
                    facts,links,details,reason=extract_public_page(text,final,candidate['name'],city,trusted and urlparse(final).netloc==urlparse(url).netloc)
                    if reason:
                        candidate['page_notes'].append({'url':final,'reason':reason})
                        for reference in candidate['sources']:
                            if reference['url'] == url: reference['read_status'] = 'unavailable'
                        for link in links:
                            if link not in visited:queue.insert(0,(link,False))
                    else:
                        candidate['pages_read']+=1
                        if candidate.get('workflow_version') == 2:
                            before = {'name': candidate['name'], 'city': city, 'facts': candidate.get('facts', [])}
                            parser = PageParser(); parser.feed(text)
                            page_text = ' '.join(parser.text)[:18000]
                            fields = {f['field'] for f in facts}
                            if not {'address', 'services'} <= fields:
                                facts.extend({'field': field, 'value': value, 'source': final, 'verified': False, 'confidence': 'extração por modelo; conferir'}
                                             for field, value in enrichers.llm_facts(page_text, candidate['name'], city)
                                             if field not in fields or field == 'services')
                            structured = next((n for payload in parser.jsonld for n in schema_nodes(payload)
                                               if identity_matches(candidate['name'], n.get('name', ''))
                                               and isinstance(n.get('address'), dict)
                                               and normalize(city) in normalize(n['address'].get('addressLocality', ''))), {})
                            page_identity_facts = {
                                'name': structured.get('name') or (candidate['name'] if identity_matches(candidate['name'], page_text + ' ' + parser.meta.get('og:title', '')) else ''),
                                'city': structured.get('address', {}).get('addressLocality') or (city if normalize(city) in normalize(page_text + ' ' + parser.meta.get('description', '')) else ''),
                                'address': next((f['value'] for f in facts if f['field'] == 'address'), ''),
                            }
                            page_identity = {'name': candidate['name'], 'city': city, 'facts': facts,
                                             'sources': [{'url': final, 'source': source_type(final), 'title': parser.meta.get('og:title', ''),
                                                          'page_identity_facts': page_identity_facts, 'access': 'read'}]}
                            if research_quality.identity_match(before, page_identity, city) == 'different':
                                candidate['page_notes'].append({'url': final, 'reason': 'Endereço ou unidade divergente; dados desta página descartados.'})
                                visited.add(url)
                                candidate['_visited_pages'] = list(visited)
                                candidate['_page_queue'] = queue
                                if checkpoint: checkpoint()
                                continue
                        candidate['facts'].extend(facts);candidate['details'].extend(details)
                        linked_sites={d['value'] for d in details if d['kind']=='website'}
                        if not any(s['url']==final for s in candidate['sources']):
                            candidate['sources'].append({'url':final,'source':source_type(final),'title':'Página consultada: '+candidate['name'],'snippet':'Leitura pública; dados a conferir.','at':timestamp()})
                        if candidate.get('workflow_version') == 2:
                            for reference in candidate['sources']:
                                if clean_url(reference['url']) in (clean_url(url), clean_url(final)):
                                    reference['access'] = 'read'
                                    reference['read_status'] = 'read'
                                    reference['page_identity_facts'] = page_identity_facts
                            first_party = research_quality.source_kind(final, candidate['name']) == 'web' and own_domain_candidate(candidate['name'], final)
                            if first_party:
                                candidate['site_quality'] = {'url': final, 'issues': site_issues(text, final)}
                                supported = research_quality.identity_assessment(page_identity, city)['status'] == 'supported'
                                candidate.setdefault('website_evidence', []).append({'url': final, 'source': final,
                                    'kind': 'identity_match' if supported else 'domain_match', 'confirmed': supported, 'at': timestamp()})
                        for link in links:
                            host=domain(link)
                            if not on_domain(domain(final),DIRECTORIES) and source_type(link) in ('instagram','facebook') and profile_result({'url':link,'source':source_type(link)}):
                                if not any(s['url']==link for s in candidate['sources']):
                                    candidate['sources'].append({'url':link,'source':source_type(link),'title':'Perfil vinculado por página pública','snippet':'Identidade e unidade a conferir.','at':timestamp()})
                                    queue.append((link,False))
                            same_origin=urlparse(link).netloc==urlparse(final).netloc
                            informative=re.search(r'contato|contact|servi|agend|horario|preco|sobre|about|menu',normalize(urlparse(link).path))
                            # Follow an external site only from a named profile/hub, never arbitrary tracking/redirect URLs.
                            own_site=not on_domain(host,SOCIAL+DIRECTORIES) and (own_domain_candidate(candidate['name'],link) or link in linked_sites)
                            if candidate.get('workflow_version') == 2:
                                own_site = research_quality.source_kind(link, candidate['name']) == 'web' and own_site
                                if own_site:
                                    candidate.setdefault('website_evidence', []).append({'url': link, 'source': final,
                                        'kind': 'official_link' if link in linked_sites else 'domain_match', 'confirmed': False, 'at': timestamp()})
                            if own_site and link not in candidate['website_candidates']:
                                candidate['website_candidates'].append(link)
                            business_route=not on_domain(host,DIRECTORIES+SOCIAL) or urlparse(link).path.startswith(urlparse(final).path.rstrip('/')+'/')
                            if link not in visited and ((same_origin and informative and business_route) or own_site):
                                queue.insert(0,(link,same_origin and not on_domain(host,DIRECTORIES+SOCIAL)))
            visited.add(url)
            candidate['_visited_pages']=list(visited)
            candidate['_page_queue']=queue
            if checkpoint:checkpoint()
            if candidate.get('workflow_version') == 2 and any(e.get('confirmed') for e in candidate.get('website_evidence', [])):
                break
        except CloudDeadlineExceeded:
            candidate['_page_queue']=[(url,trusted)]+queue
            candidate['_page_queue_initialized']=True
            if checkpoint:checkpoint()
            raise
        except Exception as exc:
            for reference in candidate['sources']:
                if reference['url'] == url: reference['read_status'] = 'unavailable'
            candidate['page_notes'].append({'url':url,'reason':'Não foi possível ler esta página ('+type(exc).__name__+').'})
            if no_such_host(exc):
                candidate.setdefault('dead_hosts', []).append(domain(url))
            visited.add(url)
            candidate['_visited_pages']=list(visited)
            candidate['_page_queue']=queue
            if checkpoint:checkpoint()
    candidate['_page_queue']=queue
    unique={}
    for fact in candidate['facts']:
        key=(fact['field'],fact_key(fact['field'],fact['value']),fact['source'])
        unique.setdefault(key,fact)
    candidate['facts']=list(unique.values())[:150]
    candidate['details']=list({(d['kind'],d['value'],d['source']):d for d in candidate['details']}.values())[:40]
    candidate['page_notes']=candidate['page_notes'][:12]
    candidate['evidence']=compare_evidence(candidate['facts'])


def research_coverage(candidate):
    found={f['field'] for f in candidate['facts']}|{d['kind'] for d in candidate.get('details',[])}
    fields={'name':'Nome','address':'Endereço','phone':'Telefone','hours':'Horários','services':'Serviços',
            'email':'E-mail','whatsapp':'WhatsApp','booking':'Agendamento','price':'Preços','image':'Imagens',
            'rating':'Avaliações','description':'Apresentação','logo':'Logo','payment':'Formas de pagamento','team':'Equipe',
            'location':'Localização no mapa','district':'Bairro','instagram':'Instagram','facebook':'Facebook'}
    return {'found':[label for key,label in fields.items() if key in found],
            'missing':[label for key,label in fields.items() if key not in found],
            'domains':len({domain(s['url']) for s in candidate['sources'] if s['source']!='maps'}),
            'site_checks':candidate.get('site_checks',[])}

def extra_facts(candidate):
    """Findings beyond the five core fields, as suggestions: each has a place on the site once the operator confirms it."""
    found = [(d['kind'], d['value'], d.get('source') or d.get('url', ''), 'encontrado na página; conferir')
             for d in candidate.get('details', []) if d.get('kind') in ('email', 'whatsapp', 'booking', 'price', 'rating')]
    found += [(s['source'], s['url'], s['url'], 'perfil encontrado; conferir se é desta unidade')
              for s in candidate.get('sources', []) if s.get('source') in ('instagram', 'facebook') and profile_result(s)]
    row = candidate.get('registry') or {}
    if re.match(r'(19|20)\d\d', str(row.get('since') or '')):
        found.append(('since', str(row['since'])[:4], f"{registry.SOURCE}, CNPJ {row.get('cnpj', '')}", 'abertura do CNPJ; pode não ser o início da atividade'))
    bio = candidate.get('profile_bio') or {}
    if bio.get('text'):
        found.append(('about', bio['text'], bio['source'], 'biografia do perfil; conferir e ajustar'))
    return [{'field': field, 'value': str(value)[:1000], 'source': source, 'verified': False, 'confidence': confidence}
            for field, value, source, confidence in found if value and source]


def service_status():
    available = importlib.util.find_spec('ddgs') is not None
    return {'available':available, 'provider':'Busca pública na web', 'maps_api':bool(os.environ.get('GOOGLE_MAPS_API_KEY')),
            'sources':{'web':'busca pública' if available else 'dependência pendente',
                       'instagram':'perfis públicos indexados', 'facebook':'perfis públicos indexados',
                       'maps':'Places API configurada' if os.environ.get('GOOGLE_MAPS_API_KEY') else 'referências indexadas; Places API sem chave'}}


def website_filter(candidate, known_site=False):
    if candidate.get('workflow_version') == 2:
        verdict = candidate.get('site_verdict') or research_quality.site_assessment(candidate, candidate.get('city', ''))
        if known_site:
            verdict = {'status': 'with_site', 'reason': 'Site próprio registrado pelo operador.'}
        if not known_site and (candidate.get('_ambiguous_match') or candidate.get('identity', {}).get('status') != 'supported'):
            return {'eligible': False, 'status': 'unresolved', 'reason': 'Identidade ou unidade ainda precisa de conferência.'}
        if not known_site and verdict['status'] == 'no_site_found' and candidate.get('registry') and not candidate.get('sources'):
            return {'eligible': False, 'status': 'unresolved',
                    'reason': 'O cadastro oficial está ativo, mas não há nenhuma referência pública atual; conferir se o negócio está em funcionamento.'}
        return {'eligible': verdict['status'] == 'no_site_found', 'status': verdict['status'], 'reason': verdict['reason']}
    if known_site or candidate.get('website_candidates') or candidate.get('website_assessment')=='possible_site':
        return {'eligible':False,'status':'with_site','reason':'Site próprio encontrado ou possível site identificado.'}
    if not candidate.get('website_check_complete') or candidate.get('website_assessment') not in ('social_only','not_found'):
        return {'eligible':False,'status':'unresolved','reason':'Verificação de site incompleta; pesquisar novamente.'}
    return {'eligible':True,'status':'no_site_found','reason':'Nenhum site próprio encontrado nas consultas; conferir antes da oferta.'}


class DiscoveryService:
    def __init__(self, connect, new_lead, store_lead, event, settings=None):
        self.connect, self.new_lead, self.store_lead, self.event = connect, new_lead, store_lead, event
        self.settings = settings
        self.worker = None

    def init(self):
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS discovery_jobs (id TEXT PRIMARY KEY, data TEXT NOT NULL)')
            if not cloud_mode():
                for row in db.execute('SELECT id,data FROM discovery_jobs'):
                    job = json.loads(row['data'])
                    if job['status'] in ('queued','running'):
                        job.update(status='interrupted', phase='Servidor reiniciado; retome para continuar os resultados salvos', ended_at=timestamp())
                        self.save(db, job)

    def save(self, db, job):
        db.execute('INSERT OR REPLACE INTO discovery_jobs VALUES (?,?)', (job['id'],json.dumps(job,ensure_ascii=False)))

    def jobs(self, full=False):
        with self.connect() as db:
            sql = 'SELECT data FROM discovery_jobs ORDER BY rowid DESC' + ('' if full else ' LIMIT 12')
            jobs=[json.loads(r['data']) for r in db.execute(sql)]
            if not full:
                leads=self._leads(db)
                for job in jobs:self.filter_results(db,job,leads)
            return jobs

    @staticmethod
    def _leads(db):
        return [json.loads(row['data']) for row in db.execute('SELECT data FROM leads')]

    def prune(self, keep=30):
        """Drop finished research beyond the newest ones; the panel lists 12 and scheduling rotates 5 areas."""
        active = tuple('%"status": "' + status + '"%' for status in ('queued', 'running', 'cancelling'))
        with self.connect() as db:
            old = [row['id'] for row in db.execute('SELECT id FROM discovery_jobs ORDER BY rowid DESC')][keep:]
            return sum(db.execute('DELETE FROM discovery_jobs WHERE id=? AND data NOT LIKE ? AND data NOT LIKE ? AND data NOT LIKE ?',
                                  (job_id, *active)).rowcount for job_id in old)

    def read(self, job_id):
        with self.connect() as db:
            row = db.execute('SELECT data FROM discovery_jobs WHERE id=?',(job_id,)).fetchone()
            if not row:
                raise ValueError('Pesquisa não encontrada.')
            job=json.loads(row['data'])
            self.filter_results(db,job)
            return job

    def matching_lead(self, db, job, candidate, leads=None):
        if job.get('lead_id'):
            row=db.execute('SELECT data FROM leads WHERE id=?',(job['lead_id'],)).fetchone()
            lead = json.loads(row['data']) if row else None
            if lead and candidate.get('workflow_version') == 2 and research_quality.identity_match(candidate, lead, job.get('city', '')) != 'same':
                candidate['_ambiguous_match'] = True
                return None
            return lead
        if candidate.get('workflow_version') == 2:
            candidate.pop('_ambiguous_match', None)
            pool = self._leads(db) if leads is None else leads
            # A result already imported keeps pointing at its own record.
            imported = next((lead for lead in pool if lead['id'] == candidate.get('lead_id')), None)
            if imported:
                return imported
            same, ambiguous = [], []
            for lead in pool:
                if lead.get('demo'):
                    continue
                relation = research_quality.identity_match(candidate, lead, job.get('city', ''))
                if relation == 'same':
                    same.append(lead)
                elif relation == 'ambiguous' and normalize(lead.get('name', '')) == normalize(candidate.get('name', '')) and normalize(lead.get('city', '')) == normalize(job.get('city', '')):
                    ambiguous.append(lead)
            if len(same) == 1:
                return same[0]
            if len(same) > 1 or ambiguous:
                candidate['_ambiguous_match'] = True
            return None
        # ponytail: local database scan; add indexed identity columns if the lead list becomes large.
        for lead in (self._leads(db) if leads is None else leads):
            if not lead['demo'] and normalize(lead['name'])==normalize(candidate['name']) and normalize(lead['city'])==normalize(job.get('city','')):
                return lead

    def filter_results(self, db, job, leads=None):
        if leads is None and job['results'] and not job.get('lead_id'):
            leads=self._leads(db)
        for candidate in job['results']:
            lead=self.matching_lead(db,job,candidate,leads)
            candidate['site_filter']=website_filter(candidate, bool(lead and lead['website_state']=='exists'))
        job['eligible_count']=sum(r['site_filter']['eligible'] for r in job['results'])
        job['excluded_count']=len(job['results'])-job['eligible_count']

    def start(self, data):
        if not service_status()['available']:
            raise ValueError('Instale as dependências da busca e reinicie com o ambiente .venv.')
        city, segment = str(data.get('city','')).strip()[:100], str(data.get('segment','')).strip()[:100]
        if not city or not segment:
            raise ValueError('Informe cidade e segmento.')
        limit = int(data.get('limit',5))
        if not 1 <= limit <= MAX_LEADS:
            raise ValueError(f'Pesquise entre 1 e {MAX_LEADS} negócios por lote.')
        page_limit, search_pages, max_queries = (int(data.get(k,v)) for k,v in [('page_limit',6),('search_pages',1),('max_queries',60)])
        if not 1 <= page_limit <= 16 or not 1 <= search_pages <= 3 or not 10 <= max_queries <= 500:
            raise ValueError('Use 1–16 páginas por negócio, 1–3 páginas de busca e 10–500 consultas por lote.')
        neighborhoods = list(dict.fromkeys(n.strip()[:100] for n in re.split(r'[,\n]',str(data.get('neighborhoods',''))) if n.strip()))
        if len(neighborhoods)>8:
            raise ValueError('Informe até 8 bairros por lote.')
        sources = data.get('sources',list(SOURCE_NAMES))
        if not isinstance(sources,list) or any(not isinstance(s,str) or s not in SOURCE_NAMES for s in sources):
            raise ValueError('Escolha fontes válidas.')
        sources=list(dict.fromkeys(sources+['web']))  # Always check for an existing site before qualifying a lead.
        with RUN_LOCK:
            self.check_queue()
            job = {'id':secrets.token_hex(8),'status':'queued','progress':0,'phase':'Preparando pesquisa',
                   'city':city,'segment':segment,'neighborhood':str(data.get('neighborhood','')).strip()[:100],
                   'sources':sources,'limit':limit,'auto_import':bool(data.get('auto_import',True)) and qualification.in_pilot(segment),
                   'lead_id':str(data.get('lead_id','')),'created_at':timestamp(),'ended_at':None,
                   'results':[],'warnings':[],'queries':0,'added':0,'updated':0,'source_counts':{s:0 for s in SOURCE_NAMES}}
            job.update(page_limit=page_limit, search_pages=search_pages, max_queries=max_queries,
                       neighborhoods=neighborhoods, retries=0, pages_read=0,queued_at=job['created_at'],
                       workflow_version=2, force_refresh=bool(data.get('force_refresh', False)),
                       use_registry=bool(data.get('use_registry', False)), probe_domains=bool(data.get('probe_domains', False)),
                       scheduled=bool(data.get('scheduled', False)),
                       metrics={'queries_avoided': 0, 'reused_candidates': 0, 'stages': {}})
            if data.get('auto_import', True) and not job['auto_import']:
                job['warnings'].append('Segmento fora do piloto de barbearias: os resultados ficam na pesquisa e só viram cadastro quando você importar.')
            with self.connect() as db:
                # Listing sites the operator kept rejecting stop counting as identity evidence.
                trust = self.settings(db).get('source_trust', {}) if self.settings else {}
                job['distrusted_hosts'] = sorted(host for host, (good, bad) in trust.items() if bad >= 3 and bad > good)
                if job['lead_id']:
                    row=db.execute('SELECT data FROM leads WHERE id=?',(job['lead_id'],)).fetchone()
                    if not row:
                        raise ValueError('Oportunidade não encontrada.')
                    lead=json.loads(row['data'])
                    if lead['archived'] or lead['demo']:
                        raise ValueError('Pesquise uma oportunidade real e ativa.')
                    job['seed_name']=lead['name']
                self.save(db,job)
                self.event(db,None,f"Busca iniciada: {segment} em {city}")
            RUNNING[job['id']]=threading.Event()
            self.ensure_worker()
            return job

    def check_queue(self):
        with self.connect() as db:
            count=sum(json.loads(r['data'])['status'] in ('queued','running') for r in db.execute('SELECT data FROM discovery_jobs'))
        if count>=MAX_PENDING:
            raise ValueError(f'A fila aceita até {MAX_PENDING} pesquisas. Aguarde ou cancele uma delas.')

    def ensure_worker(self):
        if cloud_mode():
            return
        # ponytail: one FIFO worker for this local app; separate workers only if throughput requires it.
        if self.worker is None:
            self.worker=threading.Thread(target=self.drain,daemon=True)
            self.worker.start()

    @staticmethod
    def _lease_expired(job, current):
        try:
            return not job.get('lease_until') or datetime.fromisoformat(job['lease_until']) <= current
        except (TypeError, ValueError):
            return True

    def run_cloud_once(self, max_seconds=150):
        """Atomically claim one queued/expired job and run a bounded resumable slice."""
        if isinstance(max_seconds, bool) or not isinstance(max_seconds, (int, float)) or not 1 <= max_seconds <= 150:
            raise ValueError('A fatia de pesquisa deve durar de 1 a 150 segundos.')
        current = datetime.now(timezone.utc)
        owner = secrets.token_hex(16)
        claimed = None
        with self.connect() as db:
            # ponytail: text match on the stored JSON; add a status column if research volume grows.
            rows = list(db.execute("SELECT id,data FROM discovery_jobs WHERE data LIKE ? OR data LIKE ?",
                                   ('%"status": "queued"%', '%"status": "running"%')))
            candidates = []
            for row in rows:
                job = json.loads(row['data'])
                eligible = job.get('status') == 'queued' or (
                    job.get('status') == 'running' and self._lease_expired(job, current))
                if eligible:
                    candidates.append((job.get('queued_at') or job.get('created_at') or '', job, row['data']))
            for _, job, old_data in sorted(candidates, key=lambda item: (item[0], item[1].get('id', ''))):
                job.update(status='running', phase='Continuando pesquisa', ended_at=None,
                           lease_owner=owner,
                           lease_until=(current + timedelta(seconds=DISCOVERY_LEASE_SECONDS)).isoformat())
                changed = db.execute('UPDATE discovery_jobs SET data=? WHERE id=? AND data=?',
                                     (json.dumps(job, ensure_ascii=False), job['id'], old_data)).rowcount
                if changed:
                    claimed = job
                    break
        if not claimed:
            return {'ok': True, 'claimed': False}
        stop = CloudStop(self, claimed['id'], owner, float(max_seconds))
        RUNNING[claimed['id']] = stop
        try:
            self.run(claimed, stop)
            saved = self.read(claimed['id'])
            return {'ok': saved['status'] in ('completed', 'empty', 'queued'),
                    'claimed': True, 'job_id': claimed['id'], 'status': saved['status']}
        finally:
            RUNNING.pop(claimed['id'], None)

    def drain(self):
        while True:
            with RUN_LOCK:
                with self.connect() as db:
                    jobs=[json.loads(r['data']) for r in db.execute('SELECT data FROM discovery_jobs')]
                pending=sorted((j for j in jobs if j['status']=='queued'),key=lambda j:(j.get('queued_at',j['created_at']),j['id']))
                if not pending:
                    self.worker=None
                    return
                job=pending[0]
                stop=RUNNING.setdefault(job['id'],threading.Event())
            self.run(job,stop)

    def start_scheduled(self, request):
        """The scheduled run: re-check inconclusive results whose evidence expired, otherwise research new businesses.

        Returns None without researching while the operator's review queue is long, and for a week after the
        starting sources of this city and segment ran out.
        """
        with self.connect() as db:
            waiting = sum(qualification.awaiting_review(lead) for lead in self._leads(db))
        if waiting > REVIEW_BACKLOG:
            return None
        stored_jobs = self.jobs(full=True)  # newest first
        expired = datetime.now(timezone.utc) - research_efficiency.SNAPSHOT_TTL
        for stored in reversed(stored_jobs):  # oldest first
            if stored.get('workflow_version') != 2 or stored.get('status') not in ('completed', 'empty') or stored.get('lead_id'):
                continue
            for result in self.read(stored['id'])['results']:
                try:
                    seen = datetime.fromisoformat(str(result.get('researched_at') or stored['created_at']))
                except ValueError:
                    continue
                if result['site_filter']['status'] == 'unresolved' and seen.replace(tzinfo=seen.tzinfo or timezone.utc) < expired:
                    try:
                        return self.resume(stored['id'])
                    except ValueError:
                        break  # nothing to retry there after all; try the next stored research
        last = next((job for job in stored_jobs if job.get('scheduled')), None)
        if last and last.get('sources_exhausted') and all(
                str(last.get(key, '')).casefold() == str(request.get(key, '')).strip().casefold() for key in ('city', 'segment')):
            try:
                if datetime.fromisoformat(str(last.get('created_at'))) > datetime.now(timezone.utc) - timedelta(days=7):
                    return None
            except (TypeError, ValueError):
                pass
        return self.start({**request, 'scheduled': True})

    def resume(self, job_id):
        with RUN_LOCK:
            if not service_status()['available']:
                raise ValueError('Busca indisponível. Inicie pelo ambiente .venv.')
            job=self.read(job_id)
            retry_completed = job.get('workflow_version') == 2 and job.get('status') in ('completed', 'empty')
            if retry_completed:
                unresolved = [r for r in job.get('results', [])
                              if isinstance(r, dict) and (r.get('site_filter') or {}).get('status') == 'unresolved']
                if not unresolved:
                    raise ValueError('Esta pesquisa não tem resultados inconclusivos para retomar.')
                candidates = []
                for result in unresolved:
                    candidate = json.loads(json.dumps(result, ensure_ascii=False))
                    researched_at = candidate.get('researched_at') or job.get('created_at')
                    candidate['researched_at'] = researched_at
                    try:
                        evidence_at = datetime.fromisoformat(str(researched_at).replace('Z', '+00:00'))
                        if evidence_at.tzinfo is None: evidence_at = evidence_at.replace(tzinfo=timezone.utc)
                        stale = datetime.now(timezone.utc) - evidence_at.astimezone(timezone.utc) > research_efficiency.SNAPSHOT_TTL
                    except (TypeError, ValueError, OverflowError):
                        stale = True
                    failures = [c for c in candidate.get('site_checks', [])
                                if isinstance(c, dict) and c.get('status') == 'unavailable']
                    candidate['site_checks'] = ([] if stale else [c for c in candidate.get('site_checks', [])
                                                if not isinstance(c, dict) or c.get('status') != 'unavailable'])
                    if stale:
                        candidate['website_evidence'] = []
                        candidate['website_check_complete'] = False
                        for source in candidate.get('sources', []):
                            if source.get('access') == 'read':
                                source['access'] = 'indexed'
                                source.pop('page_identity_facts', None)
                    failed_purposes = {c.get('purpose') for c in failures}
                    candidate['stage'] = ('identity' if stale or 'identity' in failed_purposes or (candidate.get('identity') or {}).get('status') != 'supported' else
                                          'site' if 'site' in failed_purposes else
                                          'read' if 'read' in failed_purposes else 'site')
                    if candidate['stage'] == 'identity': candidate.pop('identity', None)
                    candidate.pop('site_verdict', None)
                    site_checks = [c for c in candidate['site_checks'] if c.get('purpose') == 'site']
                    candidate['website_check_complete'] = (len(site_checks) == 2 * job.get('search_pages', 1)
                        and all(c.get('status') == 'completed' for c in site_checks))
                    if stale or candidate['stage'] == 'read':
                        for key in ('_page_queue_initialized', '_page_queue', '_visited_pages'):
                            candidate.pop(key, None)
                    if not stale:
                        candidate['_visited_pages'] = list(dict.fromkeys(s['url'] for s in candidate.get('sources', []) if s.get('access') == 'read'))
                    if stale: candidate['researched_at'] = timestamp()
                    candidates.append(candidate)
                job['retry_candidates'] = candidates
                job['retry_mode'] = True
                job['blocked_sources'] = {}
                job.pop('active_candidate', None)
            elif job['status'] not in ('cancelled','interrupted','failed'):
                raise ValueError('Retome apenas pesquisas canceladas, interrompidas ou com falha.')
            if job_id in RUNNING and not RUNNING[job_id].is_set():
                raise ValueError('Aguarde a consulta em andamento terminar antes de retomar.')
            self.check_queue()
            job.update(status='queued',phase='Na fila para retomar os resultados salvos',ended_at=None,
                       query_ceiling=job.get('queries',0)+job.get('max_queries',200),queued_at=timestamp())
            with self.connect() as db:self.save(db,job)
            # A cancelled in-flight request finishes before the worker creates the resumed stop flag.
            if job_id not in RUNNING:RUNNING[job_id]=threading.Event()
            self.ensure_worker()
            return job

    def cancel(self, job_id):
        with RUN_LOCK:
            if job_id in RUNNING:
                RUNNING[job_id].set()
            job=self.read(job_id)
            if job['status'] in ('queued','running'):
                if job['status']=='queued':RUNNING.pop(job_id,None)
                job.update(status='cancelled',phase='Pesquisa cancelada',ended_at=timestamp())
                with self.connect() as db:
                    self.save(db,job)
            return job

    def progress(self, job, stop, **changes):
        with RUN_LOCK:
            if isinstance(stop, CloudStop):
                with self.connect() as db:
                    row = db.execute('SELECT data FROM discovery_jobs WHERE id=?', (job['id'],)).fetchone()
                    if not row:
                        return False
                    saved = json.loads(row['data'])
                    if saved.get('status') != 'running' or saved.get('lease_owner') != stop.owner:
                        return False
                    job.update(changes)
                    if job.get('status') != 'running':
                        job.pop('lease_owner', None)
                        job.pop('lease_until', None)
                    serialized = json.dumps(job, ensure_ascii=False)
                    changed = db.execute('UPDATE discovery_jobs SET data=? WHERE id=? AND data=?',
                                         (serialized, job['id'], row['data'])).rowcount
                    return changed == 1
            if stop.is_set():
                return False
            job.update(changes)
            with self.connect() as db:
                self.save(db,job)
            return True

    def query(self, query, source, job, page=1):
        modern = job.get('workflow_version') == 2
        key = research_efficiency.query_key(query, source, page)
        if modern:
            cached = research_efficiency.cached_query(job, key)
            if cached is not None:
                metrics = job.setdefault('metrics', {})
                metrics['queries_avoided'] = metrics.get('queries_avoided', 0) + 1
                return cached, None
            if source in job.get('blocked_sources', {}):
                return [], job['blocked_sources'][source]
        for attempt in range(2):
            with RUN_LOCK:
                stop=RUNNING.get(job['id']) or threading.Event()
                if stop.is_set():return [],None
                if job['queries']>=job.get('query_ceiling',job.get('max_queries',200)):
                    return [],'Orçamento de consultas atingido; resultados parciais preservados.'
                job['queries']+=1
                if attempt:job['retries']=job.get('retries',0)+1
            delay = RETRY_DELAY * (2 ** (attempt - 1)) if attempt else QUERY_INTERVAL
            try:
                if modern:
                    cooldown = research_efficiency.query_cooldown(self.connect, "web")
                    backoff = RETRY_DELAY * (2 ** (attempt - 1)) if attempt else 0
                    if max(cooldown, backoff) > 0 and stop.wait(max(cooldown, backoff)):
                        job['queries'] -= 1
                        if attempt: job['retries'] -= 1
                        return [],None
                    # Reserve after backoff; a minimum delay on a reserved slot lets workers collide.
                    delay = (research_efficiency.reserve_query_slot(self.connect, interval=QUERY_INTERVAL)
                             if QUERY_INTERVAL > 0 else 0)
                if stop.wait(delay):
                    job['queries'] -= 1
                    if attempt: job['retries'] -= 1
                    return [],None
            except CloudDeadlineExceeded:
                job['queries'] -= 1
                if attempt: job['retries'] -= 1
                raise
            started = time.monotonic()
            try:
                results=search(query,min(30,max(8,job['limit'])),page)
                if source != 'web':results=[r for r in results if r['source']==source]
                if modern:
                    research_efficiency.clear_query_failures(self.connect, "web")
                    research_efficiency.remember_query(job, key, results)
                if isinstance(stop, CloudStop):
                    self.progress(job, stop)
                return results, None
            except Exception as exc:
                if isinstance(exc, CloudDeadlineExceeded):
                    raise
                failure=search_failure(exc)
                if modern:
                    research_efficiency.record_query_failure(self.connect, "web")
                if modern and failure == 'acesso bloqueado pelo provedor':
                    message = SOURCE_NAMES[source] + ': acesso bloqueado; novas tentativas desta fonte foram suspensas neste lote.'
                    job.setdefault('blocked_sources', {})[source] = message
                    return [], message
            finally:
                if modern:
                    stage = job.setdefault('metrics', {}).setdefault('stages', {}).setdefault(job.get('stage', 'discovery'), {'queries': 0, 'seconds': 0})
                    stage['queries'] += 1
                    stage['seconds'] = round(stage['seconds'] + time.monotonic() - started, 3)
        label=SOURCE_NAMES[source]+(' (busca pública)' if source!='web' else '')
        return [], f'{label}: {failure} após duas tentativas. Resultado parcial; a ausência de site não foi confirmada por esta consulta.'

    def _v2_query(self, candidate, job, stop, purpose, query, source='web', page=1):
        if any(c.get('purpose') == purpose and c.get('query') == query and c.get('page', 1) == page for c in candidate['site_checks']):
            return
        if not self.progress(job, stop, active_candidate=candidate, stage=purpose):
            return
        rows, warning = self.query(query, source, job, page)
        if stop.is_set():
            return
        candidate['site_checks'].append({'purpose': purpose, 'query': query, 'page': page,
            'status': 'unavailable' if warning else 'completed', 'results': len(rows), 'warning': warning or '', 'at': timestamp()})
        if warning and warning not in job['warnings']:
            job['warnings'].append(warning)
        job['source_counts'][source] += len(rows)
        current = {clean_url(s['url']) for s in candidate['sources']}
        for row in rows:
            if profile_result(row) and result_matches(candidate['name'], row, job['city']) and clean_url(row['url']) not in current:
                candidate['sources'].append({**row, 'access': 'indexed'})
                current.add(clean_url(row['url']))
        candidate['facts'] = self._v2_facts(candidate, job['city'])
        self.progress(job, stop, active_candidate=candidate)

    @staticmethod
    def _v2_facts(candidate, city):
        facts = suggested_facts(candidate['name'], candidate['sources'], city)
        facts += [f for f in candidate.get('facts', []) if f.get('confidence') != 'trecho indexado']
        return list({(f['field'], fact_key(f['field'], f['value']), f['source']): f for f in facts}.values())

    def _v2_candidate(self, candidate, job, stop):
        candidate.update(workflow_version=2, city=job['city'], force_refresh=job.get('force_refresh', False))
        if candidate.get('stage') and not candidate.get('reused'):
            try:
                at = datetime.fromisoformat(candidate.get('researched_at') or job['created_at'])
                stale = datetime.now(timezone.utc) - at.astimezone(timezone.utc) > research_efficiency.SNAPSHOT_TTL
            except (TypeError, ValueError):
                stale = True
            if stale:
                for key in ('stage', 'identity', 'site_verdict', 'site_expires_at', '_page_queue_initialized', '_page_queue', '_visited_pages'):
                    candidate.pop(key, None)
                candidate.update(site_checks=[], website_evidence=[], website_check_complete=False, researched_at=timestamp())
                for source in candidate['sources']:
                    source['access'] = 'indexed'
                    source.pop('page_identity_facts', None)
        candidate.setdefault('researched_at', timestamp())
        candidate.setdefault('facts', suggested_facts(candidate['name'], candidate['sources'], job['city']))
        candidate.setdefault('website_candidates', [])
        candidate.setdefault('website_evidence', [])
        candidate.setdefault('details', [])
        candidate.setdefault('site_checks', [])
        candidate['distrusted_hosts'] = job.get('distrusted_hosts', [])
        if candidate.get('registry') and not any(f.get('confidence') == registry.CONFIDENCE for f in candidate['facts']):
            candidate['facts'] = registry.facts(candidate) + candidate['facts']
        scope = f'"{candidate["name"]}" "{job["city"]}"'
        if not candidate.get('stage'):
            candidate['stage'] = 'identity'
            with self.connect() as db:
                lead = self.matching_lead(db, job, candidate)
            if lead:
                reused = research_efficiency.reusable_candidate(lead, candidate, job['city'], research_quality.identity_match)
                if reused:
                    preserved = {k: candidate[k] for k in ('_seed_key', 'place_id') if k in candidate}
                    candidate.clear()
                    candidate.update(reused['data'], **preserved, workflow_version=2, city=job['city'], stage='done', reused=True,
                                     researched_at=reused['at'], site_expires_at=reused['expires_at'])
                    job['metrics']['reused_candidates'] += 1
                    job['metrics']['queries_avoided'] += len(candidate.get('site_checks', []))
        if candidate['stage'] == 'identity':
            candidate['identity'] = research_quality.identity_assessment(candidate, job['city'])
            if candidate['identity']['status'] != 'supported':
                self._v2_query(candidate, job, stop, 'identity', scope + ' endereço telefone contato')
            candidate['stage'] = 'site'
            if not self.progress(job, stop, active_candidate=candidate): return False
        if candidate['stage'] == 'site':
            for query in (scope + ' site oficial', scope):
                for page in range(1, job.get('search_pages', 1) + 1):
                    self._v2_query(candidate, job, stop, 'site', query, page=page)
                    if stop.is_set(): return False
            for reference in candidate['sources']:
                url = clean_url(reference['url'])
                if research_quality.source_kind(url, reference.get('title', '')) == 'web' and own_domain_candidate(candidate['name'], url):
                    if url not in candidate['website_candidates']: candidate['website_candidates'].append(url)
                    evidence = {'url': url, 'source': reference['url'], 'kind': 'domain_match', 'confirmed': False, 'at': reference.get('at', timestamp())}
                    if not any(e['url'] == url for e in candidate['website_evidence']): candidate['website_evidence'].append(evidence)
            checks = [c for c in candidate['site_checks'] if c['purpose'] == 'site']
            candidate['website_check_complete'] = len(checks) == 2 * job.get('search_pages', 1) and all(c['status'] == 'completed' for c in checks)
            if job.get('probe_domains'):
                self.probe_domains(candidate, job['city'], stop)
                if stop.is_set(): return False
            candidate['stage'] = 'read'
            if not self.progress(job, stop, active_candidate=candidate): return False
        if candidate['stage'] == 'read':
            self.instagram(candidate, job['city'])
            enrich_public(candidate, job['city'], job.get('page_limit', 6), stop,
                          checkpoint=lambda: self.progress(job, stop, active_candidate=candidate))
            if stop.is_set(): return False
            if job.get('probe_domains'):
                self.locate(candidate, job['city'])
            candidate['identity'] = research_quality.identity_assessment(candidate, job['city'])
            candidate['site_verdict'] = research_quality.site_assessment(candidate, job['city'])
            candidate['stage'] = 'enrich'
            if not self.progress(job, stop, active_candidate=candidate): return False
        if candidate['stage'] == 'enrich':
            if candidate['site_verdict']['status'] == 'no_site_found' and candidate['identity']['status'] == 'supported':
                fields = {f['field'] for f in candidate['facts']}
                targets = [('phone', 'contacts', ' telefone contato'), ('services', 'services', ' serviços'), ('hours', 'hours', ' horários')]
                for field, purpose, suffix in targets:
                    if field not in fields:
                        self._v2_query(candidate, job, stop, purpose, scope + suffix)
                        if stop.is_set(): return False
                        fields = {f['field'] for f in candidate['facts']}
                unread = [s['url'] for s in candidate['sources'] if s['source'] != 'maps' and s.get('access') != 'read' and not s.get('read_status')]
                if unread:
                    candidate.update(_page_queue=[(url, False) for url in unread], _page_queue_initialized=True)
                    enrich_public(candidate, job['city'], job.get('page_limit', 6), stop,
                                  checkpoint=lambda: self.progress(job, stop, active_candidate=candidate))
                    if stop.is_set(): return False
            candidate['stage'] = 'done'
            if not self.progress(job, stop, active_candidate=candidate): return False
        candidate['identity'] = research_quality.identity_assessment(candidate, job['city'])
        candidate['site_verdict'] = research_quality.site_assessment(candidate, job['city'])
        candidate['quality'] = research_quality.confidence_priority(candidate, job['city'])
        candidate['evidence'] = compare_evidence(candidate['facts'])
        candidate['coverage'] = research_coverage(candidate)
        candidate['website_assessment'] = {'with_site': 'possible_site', 'possible_site': 'possible_site', 'unresolved': 'unknown'}.get(candidate['site_verdict']['status'], 'social_only' if any(s['source'] in ('instagram', 'facebook') for s in candidate['sources']) else 'not_found')
        issues = (candidate.get('site_quality') or {}).get('issues') or []
        candidate['assessment_label'] = candidate['site_verdict']['reason'] + (' Site com problemas: ' + '; '.join(issues) + '.' if issues else '')
        candidate['identity_status'] = candidate['identity']['reason']
        candidate['commercial'] = research_quality.commercial_signals(candidate)
        candidate['score'] = {'high': 80, 'medium': 50, 'low': 20}[candidate['quality']['priority']]
        candidate['score_reason'] = candidate['quality']['reason'] + (' Sinais comerciais: ' + ', '.join(candidate['commercial']['reasons']) + '.' if candidate['commercial']['reasons'] else '')
        maps_query = {'api': 1, 'query': candidate['name'] + ' ' + job['city']}
        if candidate.get('place_id'): maps_query['query_place_id'] = candidate['place_id']
        candidate['maps_url'] = 'https://www.google.com/maps/search/?' + urlencode(maps_query)
        for source in candidate['sources']:
            source.setdefault('access', 'indexed')
            if source['source'] == 'maps': source.update(title='Referência no Google Maps', snippet='')
        with self.connect() as db:
            lead = self.matching_lead(db, job, candidate)
            candidate['site_filter'] = website_filter(candidate, bool(lead and lead['website_state'] == 'exists'))
        if job['auto_import'] and candidate['site_filter']['eligible']:
            self.import_candidate(job, candidate, stop, checkpoint=True)
        for key in ('_page_queue_initialized', '_page_queue', '_visited_pages'):
            candidate.pop(key, None)
        return not stop.is_set()

    def official_seeds(self, job):
        """Unresearched businesses from the company registry, topped up from the city's booking listing."""
        with self.connect() as db:
            leads = self._leads(db)
            numbers = {research_quality._registry_number(lead) for lead in leads}
            pages = {clean_url(source.get('url', '')) for lead in leads for source in lead.get('research_sources', [])}
            for row in db.execute('SELECT data FROM discovery_jobs'):
                for result in json.loads(row['data']).get('results', []):
                    numbers.add(research_quality._registry_number(result))
                    pages.update(clean_url(source.get('url', '')) for source in result.get('sources', []))
        seeds = registry.seeds(job['city'], job['segment'], job.get('neighborhood', ''), numbers - {''}, job['limit'])
        try:
            seeds += listing_seeds(job['city'], job['segment'], pages, job['limit'] - len(seeds), job['warnings'])
        except (OSError, ValueError):
            job['warnings'].append('Listagem de agendamento indisponível; a pesquisa seguiu pelas outras fontes.')
        return seeds

    @staticmethod
    def locate(candidate, city):
        """District from the postcode, and a note when the postcode belongs to another city."""
        details = candidate.setdefault('details', [])
        if any(d['kind'] == 'district' for d in details):
            return
        text = ' '.join([d['value'] for d in details if d['kind'] == 'cep'] + [f['value'] for f in candidate['facts'] if f['field'] == 'address'])
        found = re.search(r'\b\d{5}-?\d{3}\b', text)
        try:
            place = cep_lookup(found[0]) if found else None
        except Exception:
            place = None  # the postcode service is a convenience; research does not depend on it
        if not place:
            return
        if place['district']:
            details.insert(0, {'kind': 'district', 'value': f"{place['district']} ({place['city']}/{place['uf']})", 'url': '', 'source': 'https://viacep.com.br/', 'at': timestamp(), 'verified': False})
        if research_quality._city_key(place['city']) != research_quality._city_key(city):
            candidate.setdefault('page_notes', []).append({'url': '', 'reason': f"O CEP {found[0]} pertence a {place['city']}/{place['uf']}, não a {city}; conferir o endereço."})

    @staticmethod
    def instagram(candidate, city):
        """Read the public business profile through the official API when it is configured."""
        row = next((s for s in candidate['sources'] if s['source'] == 'instagram' and profile_result(s)), None)
        profile = enrichers.instagram_profile(urlparse(row['url']).path.strip('/')) if row and not candidate.get('instagram') else None
        if not profile:
            return
        candidate['instagram'] = {'followers': profile['followers'], 'posts': profile['posts']}
        candidate['profile_bio'] = {'text': profile['bio'].strip()[:600], 'source': row['url']}
        found = suggested_facts(candidate['name'], [{'url': row['url'], 'source': 'instagram', 'snippet': profile['bio']}], city, city_checked=True)[1:]
        candidate['facts'].extend({**fact, 'confidence': 'perfil oficial; conferir'} for fact in found)
        row.update(access='read', read_status='read', page_identity_facts={
            'name': profile['name'], 'city': city if normalize(city) in normalize(profile['bio']) else '',
            'address': next((fact['value'] for fact in found if fact['field'] == 'address'), '')})
        site = public_link(profile['website'])
        if site and not on_domain(domain(site), SOCIAL + DIRECTORIES):
            if site not in candidate['website_candidates']: candidate['website_candidates'].append(site)
            candidate['website_evidence'].append({'url': site, 'source': row['url'], 'kind': 'official_link', 'confirmed': False, 'at': timestamp()})

    @staticmethod
    def probe_domains(candidate, city, stop):
        """Check likely domains directly, so "no site" rests on more than two search queries."""
        checks = candidate.setdefault('domain_checks', [])
        done = {check['domain'] for check in checks}
        number = research_quality._registry_number(candidate)
        if number and 'registrant_domains' not in candidate:
            try:
                candidate['registrant_domains'] = rdap_domain_count(number)
            except Exception:
                candidate['registrant_domains'] = None  # unknown; the name-based checks below still run
        for host in (label + suffix for label in domain_labels(candidate['name']) for suffix in ('.com.br', '.com')):
            if host in done or len(checks) >= 8 or stop.is_set():
                continue
            status, url, text = 'free', 'https://' + host + '/', ''
            try:
                owner = rdap_lookup(host) if host.endswith('.br') else ''
                if owner is not None:
                    try:
                        text, final = fetch_public(url) if robots_allows(url) else ('', url)
                    except (OSError, ValueError) as exc:
                        # Failure to read a .com page is not evidence that its domain is free; a name that does not exist is.
                        status = 'registered' if host.endswith('.br') else 'free' if no_such_host(exc) else 'unavailable'
                    else:
                        # Registered or foreign TLD: it only counts if the page itself is about this business.
                        matches = bool(text) and not extract_public_page(text, final, candidate['name'], city)[3]
                        status = 'matches_business' if matches else 'other_content'
                    if number and owner[:8] == number[:8]:
                        status = 'owner_match'
            except Exception:
                status = 'unavailable'
            checks.append({'domain': host, 'status': status, 'at': timestamp()})
            if status == 'free':
                candidate.setdefault('dead_hosts', []).append(host)
            if status in ('owner_match', 'matches_business'):
                candidate['site_quality'] = {'url': url, 'issues': site_issues(text, url) if text else ['fora do ar ou sem leitura']}
                if url not in candidate['website_candidates']: candidate['website_candidates'].append(url)
                candidate['website_evidence'].append({'url': url, 'source': 'https://rdap.registro.br/domain/' + host if status == 'owner_match' else url,
                    'kind': 'registrant_match' if status == 'owner_match' else 'domain_match', 'confirmed': status == 'owner_match', 'at': timestamp()})
            if status == 'unavailable' and host.endswith('.br'):
                break  # the registry is throttling or down; do not hammer it

    def run(self, job, stop):
        try:
            modern = job.get('workflow_version') == 2
            if modern: job.setdefault('metrics', {'queries_avoided': 0, 'reused_candidates': 0, 'stages': {}})
            job['sources']=list(dict.fromkeys(job['sources']+['web']))
            if not self.progress(job,stop,status='running',phase='Buscando negócios nas fontes selecionadas',progress=5):
                return
            segment = {'barbearias':'barbearia','pet shops':'pet shop'}.get(job['segment'].casefold(),job['segment'])
            base=' '.join(v for v in (segment,job['city'],job['neighborhood']) if v)
            queries = {'web':base,'instagram':f'{base} site:instagram.com','facebook':f'{base} site:facebook.com','maps':f'{base} site:google.com/maps'}
            initial=list(job.get('seed_results', [])) if isinstance(stop, CloudStop) else []
            places=[]
            if not job.get('candidates') and not job.get('maps_checked') and 'maps' in job['sources'] and os.environ.get('GOOGLE_MAPS_API_KEY'):
                try:
                    job['queries']+=1
                    places=maps_places(base,job['limit'])
                    LIVE_MAPS[job['id']]={'at':timestamp(),'places':places}
                    # These transient names seed independent searches; Places content is not stored.
                    initial.extend({'title':p.get('displayName',{}).get('text',''),
                                    'snippet':p.get('formattedAddress',''),
                                    'url':p.get('googleMapsUri',''),'source':'maps','at':timestamp()} for p in places)
                except Exception as exc:
                    job['warnings'].append(str(exc)[:180])
                finally:
                    if modern:
                        job['maps_checked'] = True
                        self.progress(job, stop)
            if modern and job.get('retry_mode'):
                candidates=list(job.get('retry_candidates', []))
            elif job.get('candidates'):
                candidates=job['candidates']
            elif job['lead_id']:
                candidates=[{'name':job['seed_name'],'sources':[]}]
            elif modern and job.get('use_registry') and (official := self.official_seeds(job)):
                candidates=official
            elif modern and job.get('scheduled') and job.get('use_registry') and not any('Listagem de agendamento indisponível' in w for w in job['warnings']):
                # Registry and listings have nothing new; word search found almost nobody, so the scheduled run stops here.
                candidates=[]
                job['sources_exhausted']=True
                job['warnings'].append('Fontes de partida esgotadas para esta cidade e segmento. A pesquisa agendada volta a tentar em 7 dias; para continuar antes, mude a cidade ou pesquise pelo painel.')
            else:
                with ThreadPoolExecutor(max_workers=1) as pool:
                    regions=job.get('neighborhoods',[]) or ['']
                    specs=[(source,region,suffix,page,queries[source]+(' '+region if region else '')+suffix)
                           for region in regions for source in job['sources'] for page in range(1,job.get('search_pages',1)+1)
                           for suffix in (['',' contato',' agendamento site:booksy.com'] if source=='web' and not modern else [''])]
                    checks=job.setdefault('seed_checks',[]) if isinstance(stop,CloudStop) else []
                    completed={(c.get('source'),c.get('region'),c.get('suffix'),c.get('page')) for c in checks}
                    futures=[(source,region,suffix,page,query,pool.submit(self.query,query,source,job,page))
                             for source,region,suffix,page,query in specs
                             if (source,region,suffix,page) not in completed]
                    for source,region,suffix,page,query,future in futures:
                        rows,warning=future.result()
                        job['source_counts'][source]+=len(rows)
                        if warning and warning not in job['warnings']: job['warnings'].append(warning)
                        initial.extend(rows)
                        if isinstance(stop,CloudStop):
                            checks.append({'source':source,'region':region,'suffix':suffix,'page':page,
                                           'warning':warning or '', 'count':len(rows)})
                            place_urls={p.get('googleMapsUri','') for p in places}
                            job['seed_results']=[r for r in initial if r.get('url') not in place_urls]
                            self.progress(job,stop)
                # Names discovered on Maps must be corroborated outside Maps before registration.
                map_seeds=[r for r in initial if r['source']=='maps'][:job['limit']]
                for seed in map_seeds:
                    if stop.is_set(): return
                    seed_name=candidate_name(seed,job['city'])
                    if not seed_name: continue
                    rows,warning=self.query(f'"{seed_name}" {job["city"]}', 'web',job)
                    if warning: job['warnings'].append(warning)
                    initial.extend(r for r in rows if r['source']!='maps' and result_matches(seed_name,r,job['city']))
                candidates=[]
                groups={}
                for result in initial:
                    if result['source']=='maps' or not profile_result(result):
                        continue
                    if normalize(job['city']) not in normalize(result['title']+' '+result['snippet']+' '+result['url']):
                        continue
                    name=candidate_name(result,job['city'])
                    if not name: continue
                    key=(normalize(name), clean_url(result['url'])) if modern else normalize(name)
                    if key not in groups:
                        groups[key]={'name':name,'sources':[]}
                    groups[key]['sources'].append(result)
                grouped = []
                for candidate in groups.values():
                    candidate['city'] = job['city']
                    candidate['facts'] = suggested_facts(candidate['name'], candidate['sources'], job['city'])
                    same = next((g for g in grouped if research_quality.same_business(candidate, g, job['city'])), None) if modern else None
                    if same:
                        same['sources'].extend(candidate['sources'])
                        same['facts'].extend(candidate['facts'])
                    else: grouped.append(candidate)
                candidates=sorted(grouped,key=lambda c:(any(s['source'] in ('instagram','facebook') for s in c['sources']),len({s['source'] for s in c['sources']})),reverse=True)[:job['limit']]
            # Persist seeds separately; completed candidates are never reprocessed during a resume.
            job['candidates']=[{'name':c['name'],'sources':c['sources'], **({'registry':c['registry']} if c.get('registry') else {}),
                                '_seed_key': c.get('_seed_key') or (clean_url(c['sources'][0]['url']) if c['sources'] else c['name'])} for c in candidates]
            if not self.progress(job,stop):return
            if not candidates and not job.get('sources_exhausted'):
                job['warnings'].append('Nenhum negócio com identidade e cidade compatíveis foi encontrado. Tente um bairro ou outra consulta.')
            for index,seed_candidate in enumerate(candidates):
                seed_key = seed_candidate.get('_seed_key') or (clean_url(seed_candidate['sources'][0]['url']) if seed_candidate['sources'] else seed_candidate['name'])
                if not job.get('retry_mode') and any((r.get('_seed_key') == seed_key if modern else normalize(r['name'])==normalize(seed_candidate['name'])) for r in job['results']):continue
                active=job.get('active_candidate') if modern or isinstance(stop,CloudStop) else None
                if active and (active.get('_seed_key') == seed_key if modern else normalize(active.get('name',''))==normalize(seed_candidate['name'])):
                    candidate=active
                else:
                    candidate=dict(seed_candidate)
                    if modern: candidate.setdefault('site_checks', [])
                    else: candidate['site_checks']=[]
                if modern: candidate['_seed_key'] = seed_key
                if isinstance(stop,CloudStop):
                    job['active_candidate']=candidate
                    self.progress(job,stop)
                if not self.progress(job,stop,phase=f"Pesquisando {candidate['name']}",progress=15+int(75*index/max(1,len(candidates)))):
                    return
                if modern:
                    seed_identity = {**candidate, 'city': job['city'], 'facts': suggested_facts(candidate['name'], candidate['sources'], job['city'])}
                    matches = [p for p in places if research_quality.identity_match(seed_identity,
                        {'name': p.get('displayName', {}).get('text', ''), 'city': job['city'], 'address': p.get('formattedAddress', '')}, job['city']) == 'same']
                    if len(matches) == 1: candidate['place_id'] = matches[0].get('id', '')
                    if not self._v2_candidate(candidate, job, stop): return
                    if job.get('retry_mode'):
                        replaced = False
                        for result_index, result in enumerate(job['results']):
                            if result.get('_seed_key') == seed_key:
                                job['results'][result_index] = candidate
                                replaced = True
                                break
                        if not replaced: job['results'].append(candidate)
                        job['retry_candidates'] = [c for c in job.get('retry_candidates', [])
                                                   if c.get('_seed_key') != seed_key]
                    else:
                        job['results'].append(candidate)
                    job['pages_read'] = sum(r.get('pages_read', 0) for r in job['results'])
                    job.pop('active_candidate', None)
                    if not self.progress(job, stop): return
                    continue
                name=candidate['name']
                detail_queries={'instagram':f'"{name}" {job["city"]} site:instagram.com',
                                'facebook':f'"{name}" {job["city"]} site:facebook.com',
                                'maps':f'"{name}" {job["city"]} site:google.com/maps'}
                scope=f'"{name}" "{job["city"]}"'
                web_queries=[('site',scope+' site oficial'),('site',scope),
                             ('contacts',scope+' telefone endereço contato'),
                             ('services',scope+' serviços preços'),('hours',scope+' horários agendamento')]
                pages=job.get('search_pages',2)
                if not candidate.get('_details_done'):
                    with ThreadPoolExecutor(max_workers=1) as pool:
                        specs=[(source,'profile',detail_queries[source],page,source)
                               for source in job['sources'] if source!='web' for page in range(1,pages+1)]
                        specs.extend(('web',purpose,query,page,'web') for purpose,query in web_queries
                                     for page in range(1,(pages if purpose=='site' else 1)+1))
                        done={(c.get('purpose'),c.get('query'),c.get('page')) for c in candidate.get('site_checks',[])}
                        futures=[(source,purpose,query,page,kind,pool.submit(self.query,query,kind,job,page))
                                 for source,purpose,query,page,kind in specs
                                 if (purpose,query,page) not in done]
                        for source,purpose,query,page,kind,future in futures:
                            rows,warning=future.result()
                            candidate['site_checks'].append({'purpose':purpose,'query':query,'page':page,
                                                            'status':'unavailable' if warning else 'completed','results':len(rows),'warning':warning or ''})
                            job['source_counts'][source]+=len(rows)
                            if warning and warning not in job['warnings']: job['warnings'].append(warning)
                            candidate['sources'].extend(r for r in rows if profile_result(r) and result_matches(name,r,job['city']))
                            if isinstance(stop,CloudStop):
                                job['active_candidate']=candidate
                                self.progress(job,stop)
                    candidate['_details_done']=True
                    if isinstance(stop,CloudStop):self.progress(job,stop,active_candidate=candidate)
                sources={s['url']:s for s in candidate['sources']}
                # Keep possible sites ahead of social references so the source cap cannot hide a site.
                ordered=sorted(sources.values(),key=lambda s:not (s['source']=='web' and not on_domain(domain(s['url']),SOCIAL+DIRECTORIES)))
                candidate['sources']=ordered[:32]
                # Maps excerpts are deliberately discarded; only reference URLs are retained.
                for source in candidate['sources']:
                    if source['source']=='maps':
                        source['title'],source['snippet']='Referência no Google Maps',''
                candidate['facts']=suggested_facts(name,candidate['sources'],job['city'])
                # Resolve indexed contact hints with the business name/city; never merge by phone alone.
                hints={field:next((f['value'] for f in candidate['facts'] if f['field']==field),'') for field in ('phone','address')}
                for field,value in hints.items():
                    if not value or stop.is_set():continue
                    query=scope+' "'+(fact_key(field,value) if field=='phone' else value[:100]).replace('"','')+'"'
                    if any(c.get('purpose')=='crosscheck' and c.get('query')==query for c in candidate['site_checks']):continue
                    rows,warning=self.query(query,'web',job)
                    candidate['site_checks'].append({'purpose':'crosscheck','query':query,'page':1,'status':'unavailable' if warning else 'completed','results':len(rows),'warning':warning or ''})
                    job['source_counts']['web']+=len(rows)
                    if warning and warning not in job['warnings']:job['warnings'].append(warning)
                    for row in rows:
                        if row['url'] not in sources and profile_result(row) and result_matches(name,row,job['city']):
                            sources[row['url']]=row
                            if len(candidate['sources'])<40:candidate['sources'].append(row)
                    if isinstance(stop,CloudStop):self.progress(job,stop,active_candidate=candidate)
                for source in candidate['sources']:
                    if source['source']=='maps':source['title'],source['snippet']='Referência no Google Maps',''
                candidate['facts']=suggested_facts(name,candidate['sources'],job['city'])
                websites=[s for s in sources.values() if s['source']=='web' and not on_domain(domain(s['url']),SOCIAL+DIRECTORIES) and result_matches(name,s,job['city'])]
                candidate['website_candidates']=[s['url'] for s in websites[:3]]
                if not self.progress(job,stop,phase=f"Lendo páginas públicas de {name}"):return
                enrich_public(candidate,job['city'],job.get('page_limit',12),stop,
                              checkpoint=(lambda: self.progress(job,stop,active_candidate=candidate)) if isinstance(stop,CloudStop) else None)
                candidate['website_candidates']=candidate['website_candidates'][:8]
                site_checks=[c for c in candidate['site_checks'] if c['purpose']=='site']
                candidate['website_check_complete']=len(site_checks)>=2*pages and all(c['status']=='completed' for c in site_checks) and any(s['source']!='maps' for s in candidate['sources'])
                candidate['coverage']=research_coverage(candidate)
                candidate['website_assessment']='possible_site' if candidate['website_candidates'] else 'social_only' if any(s['source'] in ('instagram','facebook') for s in candidate['sources']) else 'not_found'
                candidate['assessment_label']={'possible_site':'Possível site próprio: conferir vínculo','social_only':'Perfis sociais encontrados; nenhum site identificado','not_found':'Nenhum site identificado nas consultas'}[candidate['website_assessment']]
                candidate['maps_url']='https://www.google.com/maps/search/?'+urlencode({'api':1,'query':f'{name} {job["city"]}'})
                for place in places:
                    reference={'title':place.get('displayName',{}).get('text',''),'snippet':place.get('formattedAddress',''),
                               'url':place.get('googleMapsUri',''),'source':'maps'}
                    if result_matches(name,reference,job['city']):
                        candidate['place_id']=place.get('id','')
                        candidate['maps_url']='https://www.google.com/maps/search/?'+urlencode({'api':1,'query':name,'query_place_id':candidate['place_id']})
                        break
                candidate['score']=min(95,25+15*len({s['source'] for s in candidate['sources'] if s['source']!='maps'})+10*bool(candidate['facts'])+(20 if not websites else 0))
                candidate['score_reason']='Prioridade por presença digital e quantidade de fontes; não estima capacidade de pagamento.'
                candidate['identity_status']='A identidade e a unidade precisam ser conferidas.'
                with RUN_LOCK:
                    if stop.is_set():return
                    with self.connect() as db:
                        lead=self.matching_lead(db,job,candidate)
                        candidate['site_filter']=website_filter(candidate,bool(lead and lead['website_state']=='exists'))
                    if job['auto_import'] and candidate['site_filter']['eligible']:
                        self.import_candidate(job,candidate,stop,checkpoint=True)
                    for key in ('_details_done','_page_queue_initialized','_page_queue','_visited_pages'):
                        candidate.pop(key,None)
                    job['results'].append(candidate)
                    job['pages_read']=sum(r.get('pages_read',0) for r in job['results'])
                    job.pop('active_candidate',None)
                    self.progress(job,stop)
            status='completed' if candidates else 'empty'
            if job.get('retry_mode'):
                job.pop('retry_mode', None)
                job.pop('retry_candidates', None)
            if self.progress(job,stop,status=status,progress=100,phase=f"Pesquisa concluída: {len(job['results'])} negócios",ended_at=timestamp()):
                with self.connect() as db:
                    self.event(db,None,f"Busca concluída: {len(job['results'])} negócios, {job['added']} novos cadastros")
        except CloudDeadlineExceeded:
            warning = 'Limite desta execução atingido; progresso parcial salvo para continuar na próxima execução.'
            warnings = job.get('warnings', [])
            if warning not in warnings:
                warnings = warnings + [warning]
            self.progress(job, stop, status='queued', phase='Pesquisa pausada para continuar',
                          ended_at=None, warnings=warnings)
        except Exception as exc:
            self.progress(job,stop,status='failed',phase='Não foi possível concluir a pesquisa',ended_at=timestamp(),warnings=job['warnings']+[f'Falha de pesquisa: {type(exc).__name__}. Tente novamente.'])
        finally:
            stop.set()
            with RUN_LOCK:
                RUNNING.pop(job['id'],None)
                # Places responses never survive this job or enter persisted records.
                LIVE_MAPS.pop(job['id'],None)

    def import_candidate(self, job, candidate, stop=None, checkpoint=False):
        if stop and stop.is_set(): return
        with self.connect() as db:
            lead=self.matching_lead(db,job,candidate)
            candidate['site_filter']=website_filter(candidate,bool(lead and lead['website_state']=='exists'))
            if not candidate['site_filter']['eligible']:
                raise ValueError('Fora do filtro de comércios sem site: '+candidate['site_filter']['reason'])
            if lead and lead['archived']:
                candidate['import_note']='Já existe um cadastro arquivado; nenhuma alteração feita.'
                return
            if not lead:
                try:
                    lead=self.new_lead(db,{'name':candidate['name'],'city':job['city'],'segment':job['segment'],'notes':'Encontrado por pesquisa automática. Conferir identidade, unidade e fontes.'})
                except ValueError as exc:
                    candidate['import_note']=str(exc)
                    return
                job['added']+=1
            else:
                job['updated']+=1
            lead['research_sources']=candidate['sources'][:40]
            lead['facts']=[f for f in lead['facts'] if f['verified'] or f.get('origin')!='automatic_search']
            existing={(f['field'],normalize(f['value']),f['source']) for f in lead['facts']}
            for fact in candidate['facts']+extra_facts(candidate):
                key=(fact['field'],normalize(fact['value']),fact['source'])
                if key not in existing:
                    lead['facts'].append({**fact,'id':secrets.token_hex(6),'at':timestamp(),'verified':False,'origin':'automatic_search'})
                    existing.add(key)
            # Automatic findings never overwrite a manual assessment, consent or approval.
            lead['discovery']={'job_id':job['id'],'at':timestamp(),'assessment':candidate['website_assessment'],
                               'label':candidate['assessment_label'],'website_candidates':candidate['website_candidates'],
                               'maps_url':candidate['maps_url'],'place_id':candidate.get('place_id',''),
                               'score':candidate['score'],'identity_status':candidate.get('identity_status','Identidade e unidade a conferir.')}
            if candidate.get('workflow_version') == 2:
                snapshot = research_efficiency.candidate_snapshot(candidate)
                lead['discovery'].update(workflow_version=2, identity=candidate['identity'],
                    site_verdict=candidate['site_verdict'], quality=candidate['quality'],
                    website_check_complete=candidate['website_check_complete'], research_snapshot=snapshot,
                    current_job_id=job['id'], site_expires_at=snapshot['expires_at'], researched_at=snapshot['at'], status='completed')
            for key in ('details','evidence','page_notes','pages_read','coverage','site_checks','registry','domain_checks','commercial','site_quality','instagram'):
                if key in candidate:lead['discovery'][key]=candidate[key]
            references=list(lead.get('visual_references') or [])
            known={item.get('url') for item in references if isinstance(item,dict)}
            for detail in candidate.get('details',[]):
                if len(references)>=12:break
                if not isinstance(detail,dict) or detail.get('kind')!='image' or not detail.get('image_url'):
                    continue
                image_url=public_link(detail['image_url'])
                source_url=public_link(detail.get('source_url') or detail.get('source') or '')
                if not image_url or urlparse(image_url).scheme!='https' or not source_url or image_url in known:
                    continue
                references.append({'url':image_url,'source_url':source_url,
                                   'alt':str(detail.get('alt') or '')[:150],
                                   'kind':'logo' if detail.get('role')=='logo' else 'photo'})
                known.add(image_url)
            if references:lead['visual_references']=references
            self.store_lead(db,lead)
            candidate['lead_id']=lead['id']
            self.event(db,lead['id'],f"{lead['name']}: pesquisa automática registrada; conferir sugestões")
            if checkpoint:
                # Save the completed result in the same transaction as its lead, including on server failure.
                results = list(job['results'])
                replaced = False
                if job.get('retry_mode'):
                    for result_index, result in enumerate(results):
                        if result.get('_seed_key') == candidate.get('_seed_key'):
                            results[result_index] = candidate
                            replaced = True
                            break
                if not replaced: results.append(candidate)
                if job.get('retry_mode'):
                    job['results'] = results
                    job['retry_candidates'] = [item for item in job.get('retry_candidates', [])
                                               if item.get('_seed_key') != candidate.get('_seed_key')]
                self.save(db,{**job,'results':results,'pages_read':sum(r.get('pages_read',0) for r in results)})

    def import_result(self, job_id, index):
        job=self.read(job_id)
        if job['status'] not in ('completed','empty'):
            raise ValueError('Aguarde a conclusão da pesquisa para importar.')
        index=int(index)
        if index<0 or index>=len(job['results']):
            raise ValueError('Resultado não encontrado.')
        candidate=job['results'][index]
        self.import_candidate(job,candidate)
        with self.connect() as db:
            self.save(db,job)
        return candidate
