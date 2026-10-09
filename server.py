"""Nexite: local-first site sales workspace."""
from __future__ import annotations
import argparse
import base64
import csv
import html
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import zipfile
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import discovery
import commerce
import qualification
import site_factory
import providers
import operations
import research_schedule
import database
import asset_storage
import brand_assets
import registry
import research_quality
from envconfig import load_env, save_env_value

ROOT = Path(__file__).resolve().parent
load_env(ROOT / '.env')
DB_PATH = Path(os.environ.get('VITRINE_DB', ROOT / 'data' / 'vitrine.sqlite3'))
LOCK = threading.RLock()
# Why a business left the list feeds the measure of how often the research was wrong; how a call ended decides who to call again.
ARCHIVE_REASONS = {'has_site': 'Já tem site', 'closed': 'Fechou ou não existe', 'not_interested': 'Sem interesse',
                   'duplicate': 'Duplicado', 'out_of_pilot': 'Fora do piloto'}
CALL_RESULTS = {'no_answer': 'Não atendeu', 'call_back': 'Pediu retorno', 'interested': 'Interessado',
                'not_interested': 'Sem interesse', 'wrong_number': 'Número errado'}
FIELDS = {'name': 'Nome', 'address': 'Endereço', 'hours': 'Horário', 'services': 'Serviço', 'phone': 'Telefone',
          'price': 'Preço', 'about': 'Sobre o negócio', 'since': 'Ano de abertura', 'rating': 'Avaliação',
          'whatsapp': 'WhatsApp', 'email': 'E-mail', 'booking': 'Agendamento', 'instagram': 'Instagram', 'facebook': 'Facebook'}
DEFAULTS = {'city': 'Osasco', 'segment': 'Barbearias', 'auto_preview': False, 'price': 497, 'monthly': 79, 'preview_days': 7}
CSRF_SECRET = (os.environ.get('VITRINE_SESSION_SECRET') or secrets.token_hex(32)).encode()
RATE_LIMITER = operations.RateLimiter()
AUTH_FAILURES = operations.RateLimiter()
AUTH_OK = {}  # (address, credential digest) -> instant until which the shared count of wrong passwords is not read again


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connect():
    with database.open_database(DB_PATH) as conn:
        yield conn


def init_db():
    with connect() as db:
        db.executescript('''CREATE TABLE IF NOT EXISTS leads (id TEXT PRIMARY KEY, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, lead_id TEXT, title TEXT);''')
        db.execute('INSERT OR IGNORE INTO settings VALUES (1, ?)', (json.dumps(DEFAULTS),))
    COMMERCE.init()


def event(db, lead_id, title):
    db.execute('INSERT INTO events (at, lead_id, title) VALUES (?, ?, ?)', (now(), lead_id, title))


def settings(db):
    return json.loads(db.execute('SELECT data FROM settings WHERE id=1').fetchone()['data'])


def rate_source(db, source, good):
    """Remember whether the operator accepted or rejected what a site suggested."""
    host = qualification._hostname(source)
    if host:
        cfg = settings(db)
        cfg.setdefault('source_trust', {}).setdefault(host, [0, 0])[0 if good else 1] += 1
        db.execute('UPDATE settings SET data=? WHERE id=1', (json.dumps(cfg),))


def store_lead(db, lead):
    lead['revision'] = lead.get('revision', 0) + 1
    db.execute('INSERT OR REPLACE INTO leads VALUES (?, ?)', (lead['id'], json.dumps(lead, ensure_ascii=False)))


def get_lead(db, lead_id):
    row = db.execute('SELECT data FROM leads WHERE id=?', (lead_id,)).fetchone()
    if not row:
        raise ValueError('Oportunidade não encontrada.')
    return json.loads(row['data'])


def verified(lead):
    return [f for f in lead['facts'] if f['verified']]


def blockers(lead):
    facts = verified(lead)
    result = []
    for field in ('name', 'address', 'hours', 'phone'):
        distinct = {f['value'].strip().casefold() for f in facts if f['field'] == field}
        if len(distinct) > 1:
            result.append(f'Resolver fontes conflitantes: {FIELDS[field].lower()}')
    if not any(f['field'] == 'name' and f['value'].casefold() == lead['name'].casefold() for f in facts):
        result.append('Confirmar o nome com uma fonte')
    if not any(f['field'] == 'address' for f in facts):
        result.append('Confirmar o endereço')
    if not any(f['field'] == 'services' for f in facts):
        result.append('Confirmar ao menos um serviço')
    # The staged research already checked for a site; a second manual entry is only needed without it.
    if lead['website_state'] == 'unknown' and not qualification.automatic_site_check(lead):
        result.append('Verificar a presença digital')
    if lead['website_state'] == 'exists':
        result.append('Site existente: fora do piloto de negócios sem site')
    return result


def preview_current(lead):
    p = lead.get('preview')
    return bool(p and p['content_version'] == lead['content_version'] and p['expires_at'] > now())


def enriched(lead):
    result = dict(lead)
    result['blockers'] = blockers(lead)
    result['ready'] = not result['blockers']
    result['preview_current'] = preview_current(lead)
    result['contact_allowed'] = bool(lead['consent']['allowed'] and not lead['archived'] and not lead['demo'])
    result['qualification'] = qualification.evaluate(lead)
    result['awaiting_review'] = qualification.awaiting_review(lead)
    result['in_pilot'] = qualification.in_pilot(lead.get('segment'))
    if lead['archived']:
        result['stage'] = 'archived'
    elif lead.get('proposal'):
        result['stage'] = 'proposal'
    elif result['preview_current']:
        result['stage'] = 'preview'
    elif result['ready']:
        result['stage'] = 'ready'
    else:
        result['stage'] = 'research'
    return result


def listed(lead):
    # The panel never reads these keys; the snapshot alone duplicates the whole research result.
    result = enriched(lead)
    if isinstance(result.get('discovery'), dict):
        result['discovery'] = {k: v for k, v in result['discovery'].items() if k not in ('research_snapshot', 'site_checks')}
    return result


def summary(lead):
    """What the panel's lists show; the opened business is read in full from /api/leads/<id>."""
    # ponytail: the facts stay in the list (about 1 KB per business); page the list if it nears 2,000 businesses.
    result = {key: value for key, value in lead.items() if key not in ('research_sources', 'qualification')}
    if isinstance(result.get('discovery'), dict):
        district = next((str(detail.get('value', '')).split(' (')[0] for detail in result['discovery'].get('details') or []
                         if isinstance(detail, dict) and detail.get('kind') == 'district'), '')
        result['discovery'] = {'commercial': {'score': (result['discovery'].get('commercial') or {}).get('score', 0)}}
        if district:
            result['district'] = district
    return result


def public_path(path):
    return path.startswith(('/cliente/', '/preview/', '/site/', '/webhooks/', '/public/')) or path in ('/comece', '/checkout/return')


def operators():
    """Name and password of each person allowed in the panel: the main pair plus VITRINE_OPERATORS ("ana:senha, bia:senha")."""
    password = os.environ.get('VITRINE_OPERATOR_PASSWORD', '')
    if not password:
        return {}
    people = {os.environ.get('VITRINE_OPERATOR_USERNAME', '').strip() or 'admin': password}
    for pair in re.split(r'[,\n]', os.environ.get('VITRINE_OPERATORS', '')):
        name, _, secret = pair.strip().partition(':')
        if name.strip() and len(secret) >= 16:  # same minimum as the main password; a shorter one is not accepted
            people.setdefault(name.strip(), secret)
    return people


def shared_limits():
    return bool(os.environ.get('NEXITE_DATABASE_URL') or os.environ.get('DATABASE_URL'))


def shared_auth_failures(client, record=False):
    """Wrong passwords from one address in this minute, counted in the database so every instance sees them."""
    instant = time.time()
    key = hashlib.sha256(f'auth:{client}:{int(instant // 60)}'.encode()).hexdigest()
    with connect() as db:
        if record:
            db.execute('DELETE FROM cloud_rate_limits WHERE expires_at<?', (instant,))
            return db.execute('INSERT INTO cloud_rate_limits(id,hits,expires_at) VALUES(?,1,?) ON CONFLICT(id) DO UPDATE SET hits=cloud_rate_limits.hits+1 RETURNING hits', (key, instant + 120)).fetchone()[0]
        row = db.execute('SELECT hits FROM cloud_rate_limits WHERE id=?', (key,)).fetchone()
    return row[0] if row else 0


def lead_keys(db):
    return {(old['name'].casefold(), old['city'].casefold())
            for old in (json.loads(row['data']) for row in db.execute('SELECT data FROM leads'))}


def new_lead(db, values, demo=False, known=None):
    name = str(values.get('name', '')).strip()[:160]
    if len(name) < 2:
        raise ValueError('Informe o nome do comércio.')
    cfg = settings(db)
    city = str(values.get('city') or cfg['city']).strip()[:100]
    known = lead_keys(db) if known is None else known
    if (name.casefold(), city.casefold()) in known:
        raise ValueError('Esse nome já está cadastrado nessa cidade. Confira se é a mesma unidade.')
    phone = str(values.get('phone', '')).strip()[:30]
    lead = {'id': secrets.token_hex(8), 'name': name, 'city': city,
            'segment': str(values.get('segment') or cfg['segment']).strip()[:100],
            'phone': phone, 'website_state': 'unknown', 'notes': str(values.get('notes', ''))[:4000],
            'facts': [], 'consent': {'allowed': False, 'at': None, 'evidence': ''},
            'preview': None, 'approval': None, 'proposal': None, 'demo': demo, 'archived': False,
            'created_at': now(), 'content_version': 1, 'revision': 0}
    store_lead(db, lead)
    known.add((name.casefold(), city.casefold()))
    event(db, lead['id'], f"{name}: oportunidade cadastrada" + (' (exemplo fictício)' if demo else ''))
    return lead


def make_preview(db, lead):
    issues = blockers(lead)
    if issues:
        raise ValueError('Antes de gerar: ' + '; '.join(issues) + '.')
    asset_storage.files(media_root(), lead['id'], asset_storage.active(lead))
    cfg = settings(db)
    lead['preview'] = {'token': secrets.token_urlsafe(24), 'created_at': now(),
                       'expires_at': (datetime.now(timezone.utc) + timedelta(days=cfg['preview_days'])).isoformat(),
                       'content_version': lead['content_version']}
    lead['approval'] = None
    lead['proposal'] = None
    event(db, lead['id'], f"{lead['name']}: demonstração gerada")


DISCOVERY = discovery.DiscoveryService(connect, new_lead, store_lead, event, settings)


def media_root():
    return DB_PATH.parent / 'assets'


COMMERCE = commerce.CommerceService(connect, get_lead, new_lead, store_lead, event, settings, make_preview, preview_current, media_root=media_root)

# Keep exported previews as demonstrations; paid publication uses final=True separately.
def render_preview(lead, standalone=False):
    assets = asset_storage.active(lead)
    asset_storage.files(media_root(), lead['id'], assets)
    prefix = '/public/preview-assets/' + lead['preview']['token'] if assets and not standalone else None
    claim = '' if standalone or lead.get('intake') or not lead.get('preview') else '/public/quero/' + lead['preview']['token']
    return site_factory.render_site(lead, asset_urls=asset_storage.urls(assets, prefix), claim_url=claim)


OPENED = ': demonstração aberta pelo link'


def preview_lead(db, token):
    """The business a preview link belongs to, or None."""
    if not re.fullmatch(r'[A-Za-z0-9_-]{16,80}', token):
        return None
    for row in db.execute('SELECT data FROM leads'):
        lead = json.loads(row['data'])
        if lead.get('preview') and secrets.compare_digest(lead['preview']['token'], token):
            return lead
    return None


def preview_opens(db, lead_id=None):
    """How often each preview was opened by someone other than the operator: the clearest sign of interest there is."""
    rows = db.execute('SELECT lead_id, COUNT(*) AS opens, MAX(at) AS last FROM events WHERE title LIKE ?' +
                      (' AND lead_id=?' if lead_id else '') + ' GROUP BY lead_id', ('%' + OPENED,) + ((lead_id,) if lead_id else ()))
    return {row['lead_id']: {'count': row['opens'], 'last': row['last']} for row in rows}


def csrf_token():
    value = str(int(time.time())) + '.' + secrets.token_hex(8)
    return value + '.' + hmac.new(CSRF_SECRET, value.encode(), hashlib.sha256).hexdigest()


def csrf_valid(token):
    try:
        stamp, nonce, signature = str(token).split('.')
        value = stamp + '.' + nonce
        return abs(time.time() - int(stamp)) < 3600 and hmac.compare_digest(signature, hmac.new(CSRF_SECRET, value.encode(), hashlib.sha256).hexdigest())
    except (ValueError, TypeError):
        return False


def start_background_operations():
    def work():
        while not COMMERCE.stop.is_set():
            # A daily local snapshot is separate from off-site infrastructure backups.
            try:
                folder = DB_PATH.parent / 'backups'
                folder.mkdir(parents=True, exist_ok=True)
                target = folder / ('vitrine-' + now()[:10] + '.sqlite3')
                if not target.exists():
                    operations.backup_database(DB_PATH, target)
                    with connect() as db:
                        event(db, None, 'Backup diário local concluído')
            except Exception:
                with connect() as db:
                    COMMERCE.exception(db, None, 'Falha no backup diário local; verificar armazenamento.')
            try:
                with connect() as db:
                    cfg = COMMERCE.config(db) | settings(db)
                scheduled = research_schedule.plan(cfg, DISCOVERY.jobs(full=True))
                if scheduled['due']:
                    with connect() as db:
                        cfg = COMMERCE.config(db)
                        cfg['next_research_at'] = scheduled['next_at']
                        cfg.pop('live', None)
                        db.execute('UPDATE commerce_config SET data=? WHERE id=1', (json.dumps(cfg),))
                    DISCOVERY.start_scheduled(scheduled['request'])
            except Exception:
                with connect() as db:
                    COMMERCE.exception(db, None, 'Pesquisa agendada não iniciada; conferir fila e configuração.')
            COMMERCE.stop.wait(60)
    threading.Thread(target=work, name='operations-worker', daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    server_version = 'Vitrine/0.1'

    def log_message(self, fmt, *args):
        pass

    def reply(self, status, body, content_type='application/json; charset=utf-8', headers=None):
        raw = json.dumps(body, ensure_ascii=False).encode() if isinstance(body, (dict, list)) else body.encode() if isinstance(body, str) else body
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        # Preserve the same-origin Origin on native forms while hiding private links externally.
        self.send_header('Referrer-Policy', 'same-origin')
        self.send_header('X-Frame-Options', 'DENY')
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-src https://www.google.com; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(raw)

    def host_ok(self):
        allowed = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
        base = os.environ.get('VITRINE_PUBLIC_BASE', '')
        if base:
            allowed.add(urlparse(base).netloc)
        if os.environ.get('VERCEL_URL'):
            allowed.add(os.environ['VERCEL_URL'])
        return self.headers.get('Host', '') in allowed

    def operator_name(self):
        """Who is acting, for the record kept with each confirmation."""
        try:
            value = getattr(self, 'headers', None).get('Authorization', '')
            return base64.b64decode(value.removeprefix('Basic '), validate=True).decode().split(':', 1)[0][:60] or 'operador'
        except (AttributeError, ValueError, UnicodeError):
            return 'operador'

    def operator_ok(self, path):
        if public_path(path):
            return True
        people = operators()
        if not people:
            return True  # Listener remains loopback unless production preconditions pass.
        try:
            value = self.headers.get('Authorization', '')
            decoded = base64.b64decode(value.removeprefix('Basic '), validate=True).decode()
            user, supplied = decoded.split(':', 1)
            # Every pair is compared, so the time taken does not tell which name exists.
            matches = [secrets.compare_digest(user.encode(), name.encode()) & secrets.compare_digest(supplied.encode(), secret.encode())
                       for name, secret in people.items()]
            return value.startswith('Basic ') and any(matches)
        except (ValueError, UnicodeError):
            return False

    def client_ip(self):
        forwarded = self.headers.get('X-Forwarded-For', '') if os.environ.get('VERCEL') else ''
        return forwarded.split(',')[0].strip() or self.client_address[0]

    def operator_denied(self, path):
        """Return 0 for an allowed request, otherwise the HTTP status of the refusal."""
        supplied = bool(self.headers.get('Authorization'))
        client = self.client_ip()
        if supplied and not AUTH_FAILURES.allow(client, limit=20, window=60, record=False):
            return 429
        shared = supplied and shared_limits() and not public_path(path)
        if self.operator_ok(path):
            if shared:
                # A right password must not pass on an instance that never saw the wrong ones. The shared count
                # is read once a minute per person and address, not on every request.
                proof = (client, hashlib.sha256(self.headers['Authorization'].encode()).hexdigest())
                if AUTH_OK.get(proof, 0) < time.time():
                    if shared_auth_failures(client) >= 20:
                        return 429
                    if len(AUTH_OK) > 1000:
                        AUTH_OK.clear()
                    AUTH_OK[proof] = time.time() + 60
            return 0
        if supplied:
            AUTH_FAILURES.allow(client, limit=20, window=60)
            if shared and shared_auth_failures(client, record=True) > 20:
                return 429
        return 401

    def do_HEAD(self):
        return self.do_GET()

    def do_GET(self):
        if not self.host_ok():
            return self.reply(403, {'error': 'Acesso disponível apenas pelo endereço local.'})
        path = urlparse(self.path).path
        # A visitor who is not the operator gets the public page; the panel answers at /painel and asks for the password.
        if path == '/' and operators() and not self.headers.get('Authorization'):
            return self.reply(200, commerce.landing_page(), 'text/html; charset=utf-8')
        denied = self.operator_denied(path)
        if denied == 429:
            return self.reply(429, {'error': 'Muitas tentativas. Aguarde um minuto.'})
        if denied:
            return self.reply(401, {'error': 'Entre com o usuário e a senha da operação.'}, headers={'WWW-Authenticate': 'Basic realm="Nexite", charset="UTF-8"'})
        if path == '/comece':
            return self.reply(200, commerce.intake_page(csrf_token(), parse_qs(urlparse(self.path).query).get('ref', [''])[0]), 'text/html; charset=utf-8')
        media = re.fullmatch(r'/(api/visual|public/preview-assets)/([A-Za-z0-9_-]{16,80})/([a-f0-9]{24})', path)
        published_media = re.fullmatch(r'/site/([A-Za-z0-9_-]{16,80})/assets/([a-f0-9]{24})', path)
        if media or published_media:
            try:
                with connect() as db:
                    if published_media:
                        order = COMMERCE.published_order(db, published_media[1])
                        if not order:
                            raise ValueError('Site indisponível.')
                        lead_id, assets, asset_id = order['lead_id'], order.get('asset_manifest', []), published_media[2]
                    elif media[1] == 'api/visual':
                        lead = get_lead(db, media[2])
                        if lead['archived']:
                            raise ValueError('Oportunidade arquivada.')
                        lead_id, assets, asset_id = lead['id'], brand_assets.normalize_visual(lead.get('visual'))['assets'], media[3]
                    else:
                        lead = next((json.loads(row[0]) for row in db.execute('SELECT data FROM leads')
                                     if secrets.compare_digest(str((json.loads(row[0]).get('preview') or {}).get('token', '')), media[2])), None)
                        if not lead or lead['archived'] or not preview_current(lead):
                            raise ValueError('Demonstração indisponível.')
                        lead_id, assets, asset_id = lead['id'], asset_storage.active(lead), media[3]
                    asset = next((item for item in assets if item['id'] == asset_id), None)
                    if not asset:
                        raise ValueError('Imagem indisponível.')
                    content = asset_storage.read(media_root(), lead_id, asset)
                return self.reply(200, content, 'image/webp')
            except ValueError as exc:
                return self.reply(404, {'error': str(exc)})
        if path.startswith('/cliente/'):
            try:
                return self.reply(200, commerce.portal_page(COMMERCE, path.removeprefix('/cliente/')), 'text/html; charset=utf-8')
            except ValueError as exc:
                return self.reply(404, commerce.page('Link indisponível', html.escape(str(exc))), 'text/html; charset=utf-8')
        if path.startswith('/public/download/'):
            try:
                with connect() as db:
                    portal, lead = COMMERCE.customer(db, path.removeprefix('/public/download/'))
                    row = db.execute("SELECT data FROM commerce_orders WHERE lead_id=? AND status='published' ORDER BY rowid DESC LIMIT 1", (lead['id'],)).fetchone()
                    if not portal['verified_at'] or not row:
                        raise ValueError('Entrega ainda não disponível.')
                    order = json.loads(row[0])
                    buf = io.BytesIO()
                    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
                        z.writestr('index.html', order.get('site_zip_html') or order['site_html'])
                        asset_storage.add_zip(z, media_root(), lead['id'], order.get('asset_manifest', []))
                        z.writestr('LEIA-ME.txt', 'Site aprovado e implantação com pagamento confirmado. Arquivo estático; domínio e hospedagem devem seguir o contrato da Nexite.\n')
                return self.reply(200, buf.getvalue(), 'application/zip', {'Content-Disposition': 'attachment; filename="meu-site.zip"'})
            except ValueError as exc:
                return self.reply(404, {'error': str(exc)})
        if path.startswith('/site/'):
            result = COMMERCE.published(path.removeprefix('/site/'))
            return self.reply(200, result, 'text/html; charset=utf-8') if result else self.reply(404, {'error': 'Site indisponível.'})
        if path.startswith('/public/quero/'):
            token = path.removeprefix('/public/quero/')
            with connect() as db:
                lead = preview_lead(db, token)
            if not lead or lead['archived'] or lead['demo'] or not preview_current(lead):
                return self.reply(404, commerce.page('Demonstração indisponível', '<p>Este link expirou ou foi atualizado.</p>'), 'text/html; charset=utf-8')
            if lead.get('intake'):
                return self.reply(200, commerce.page('Pedido recebido', '<p>Já recebemos este pedido. A equipe entra em contato pelo telefone informado.</p>'), 'text/html; charset=utf-8')
            return self.reply(200, commerce.claim_page(lead['name'], token, csrf_token()), 'text/html; charset=utf-8')
        match = re.fullmatch(r'/api/flyer/([a-f0-9]+)', path)
        if match:
            try:
                import segno  # only this page needs it
                with connect() as db:
                    lead = get_lead(db, match[1])
                    base = COMMERCE.config(db)['public_base'] or 'http://' + self.headers.get('Host', '')
                if lead['archived'] or lead['demo'] or not preview_current(lead):
                    raise ValueError('Gere a demonstração de um negócio real antes de imprimir o folheto.')
                link = base + '/preview/' + lead['preview']['token']
                code = segno.make(link, error='m').svg_inline(scale=7, border=2)
                until = datetime.fromisoformat(lead['preview']['expires_at']).strftime('%d/%m/%Y')
                return self.reply(200, '<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>Folheto · ' + html.escape(lead['name']) + '</title><style>body{margin:0;font:18px/1.5 system-ui;color:#000;background:#fff}main{max-width:560px;margin:0 auto;padding:40px 28px;text-align:center}h1{font-size:30px;line-height:1.15;margin:12px 0}small{display:block;color:#444;margin-top:24px;word-break:break-all}svg{width:260px;height:260px;margin:18px auto;display:block}.tip{font-size:14px;color:#444}@media print{.tip{display:none}}</style><main><p>Fizemos uma demonstração de site para</p><h1>' + html.escape(lead['name']) + '</h1><p>Aponte a câmera do celular para o código e veja como ficaria.</p>' + code + '<p>Ver não custa nada. Se gostar, toque em <strong>Quero este site</strong>.</p><small>Demonstração disponível até ' + until + ' · ' + html.escape(link) + '</small><small>Nexite · sites para barbearias de Osasco</small><p class="tip">Para imprimir, use o menu do navegador (Imprimir). Esta linha não sai no papel.</p></main></html>', 'text/html; charset=utf-8')
            except ValueError as exc:
                return self.reply(400, {'error': str(exc)})
        if path == '/checkout/return':
            return self.reply(200, commerce.page('Confira seu pedido no link privado', '<p>O retorno do checkout não confirma o pagamento. A confirmação depende da consulta ao provedor. Reabra seu link privado para acompanhar o pedido.</p>'), 'text/html; charset=utf-8')
        if path == '/webhooks/whatsapp':
            query = parse_qs(urlparse(self.path).query)
            supplied = query.get('hub.verify_token', [''])[0]
            expected = os.environ.get('WHATSAPP_VERIFY_TOKEN', '')
            if expected and query.get('hub.mode') == ['subscribe'] and secrets.compare_digest(supplied, expected):
                return self.reply(200, query.get('hub.challenge', [''])[0][:300], 'text/plain')
            return self.reply(403, {'error': 'Verificação inválida.'})
        if path == '/api/state':
            with connect() as db:
                leads = [listed(json.loads(r['data'])) for r in db.execute('SELECT data FROM leads ORDER BY rowid DESC')]
                opens = preview_opens(db)
                for lead in leads:
                    if lead['id'] in opens:
                        lead['preview_opens'] = opens[lead['id']]
                events = [dict(r) for r in db.execute('SELECT * FROM events ORDER BY id DESC LIMIT 12')]
                cfg = settings(db)
                storage = 'postgres' if isinstance(db, database.PostgresConnection) else 'sqlite'
                # The health summary needs research that is waiting or running, which is usually none; the stored
                # research itself is only read for the page that shows it.
                active = [json.loads(r['data']) for r in db.execute('SELECT data FROM discovery_jobs WHERE data LIKE ? OR data LIKE ?',
                                                                   ('%"status": "queued"%', '%"status": "running"%'))]
            search_status = discovery.service_status()
            # Stored research is the heaviest read; only the page that shows it asks for it.
            wanted = parse_qs(urlparse(self.path).query).get('research') == ['1']
            recent = DISCOVERY.jobs() if wanted else []
            jobs = [{k:v for k,v in job.items() if k not in ('results','candidates','_query_cache','seed_results','active_candidate')} | {'result_count':len(job['results'])} for job in recent]
            found = [result for job in recent for result in job['results']]
            real = [lead for lead in leads if not lead['demo']]
            checked = [lead for lead in real if lead.get('discovery') and lead['website_state'] != 'unknown']
            refused = sum('não permitida' in note.get('reason', '') or 'Não foi possível ler' in note.get('reason', '')
                          for result in found for note in result.get('page_notes', []))
            funnel = {'queries': sum(job.get('queries', 0) for job in recent), 'pages': sum(job.get('pages_read', 0) for job in recent),
                      'refused': refused, 'researched': len(found), 'identity': sum((r.get('identity') or {}).get('status') == 'supported' for r in found),
                      'eligible': sum(r['site_filter']['eligible'] for r in found), 'imported': sum(bool(r.get('lead_id')) for r in found),
                      'confirmed': sum(any(f['verified'] for f in lead['facts']) for lead in real), 'preview': sum(lead['preview_current'] for lead in real),
                      # The operator's own check of digital presence is the measure of how often "no site" was wrong.
                      'reviewed': len(checked), 'had_site': sum(lead['website_state'] == 'exists' for lead in checked),
                      # Why the scheduled research may be standing still: a long review queue, or no starting source left.
                      'review_waiting': sum(lead['awaiting_review'] for lead in real), 'review_limit': discovery.REVIEW_BACKLOG,
                      'sources_exhausted': next((bool(job.get('sources_exhausted')) for job in recent if job.get('scheduled')), False),
                      # Registry businesses still to research; when it reaches zero the batches fall back to listings and word search.
                      'registry_month': registry.month(cfg['city'], cfg['segment']),
                      'registry_left': len(registry.seeds(cfg['city'], cfg['segment'], skip={n for n in (
                          research_quality._registry_number(item) for item in real + found) if n}, limit=10**6))}
            commercial = COMMERCE.state()
            commercial['health'] = operations.operational_health(commercial['tasks'], recent or active, commercial['orders'])
            return self.reply(200, {'leads': [summary(lead) for lead in leads], 'settings': cfg, 'events': events, 'search':search_status, **({'search_jobs': jobs, 'research_funnel': funnel} if wanted else {}), 'commerce': commercial,
                'visual_storage': asset_storage.status(),
                'integrations': {'discovery': search_status['available'], 'whatsapp': False, 'payment': False,
                                 'database': storage, 'hosting': discovery.cloud_mode() and not operations.verify_production_config('0.0.0.0')}})
        if re.fullmatch(r'/api/leads/[a-f0-9]+', path):
            try:
                with connect() as db:
                    lead = listed(get_lead(db, path.removeprefix('/api/leads/')))
                    lead.update({'preview_opens': opens} if (opens := preview_opens(db, lead['id']).get(lead['id'])) else {})
                    return self.reply(200, lead)
            except ValueError as exc:
                return self.reply(404, {'error': str(exc)})
        if path.startswith('/api/discovery/jobs/'):
            try:
                return self.reply(200, DISCOVERY.read(path.removeprefix('/api/discovery/jobs/')))
            except ValueError as exc:
                return self.reply(404, {'error':str(exc)})
        if path.startswith('/preview/'):
            token = path.removeprefix('/preview/')
            with connect() as db:
                lead = preview_lead(db, token)
                if lead:
                    if lead['archived'] or not preview_current(lead):
                        return self.reply(410, '<h1>Esta demonstração expirou ou foi atualizada.</h1>', 'text/html; charset=utf-8')
                    try:
                        page = render_preview(lead)
                    except ValueError as exc:
                        return self.reply(409, {'error': str(exc)})
                    # One record per business every ten minutes, and none for the operator or for link-preview robots.
                    robot = re.search(r'bot|crawl|spider|preview|whatsapp|facebookexternalhit|telegram|slack|curl|python', self.headers.get('User-Agent', ''), re.I)
                    recent = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
                    if self.command == 'GET' and not lead['demo'] and not self.headers.get('Authorization') and not robot and not db.execute(
                            'SELECT 1 FROM events WHERE lead_id=? AND title LIKE ? AND at>? LIMIT 1', (lead['id'], '%' + OPENED, recent)).fetchone():
                        event(db, lead['id'], lead['name'] + OPENED)
                    return self.reply(200, page, 'text/html; charset=utf-8')
            return self.reply(404, {'error': 'Demonstração não encontrada.'})
        if path.startswith('/api/export/'):
            try:
                with connect() as db:
                    lead = get_lead(db, path.removeprefix('/api/export/'))
                    if lead['archived'] or blockers(lead) or not preview_current(lead) or not lead.get('approval') or lead['approval']['content_version'] != lead['content_version']:
                        raise ValueError('Registre a aprovação da versão atual antes de exportar.')
                    buf = io.BytesIO()
                    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
                        z.writestr('index.html', render_preview(lead, True))
                        asset_storage.add_zip(z, media_root(), lead['id'], asset_storage.active(lead))
                        z.writestr('LEIA-ME.txt', 'Demonstração aprovada. Publicação e pagamento não executados por este aplicativo.\n')
                    return self.reply(200, buf.getvalue(), 'application/zip')
            except ValueError as e:
                return self.reply(400, {'error': str(e)})
        assets = {'/': ('index.html', 'text/html; charset=utf-8'), '/painel': ('index.html', 'text/html; charset=utf-8'), '/app.js': ('app.js', 'text/javascript; charset=utf-8'), '/commerce.js': ('commerce.js', 'text/javascript; charset=utf-8'), '/research.js': ('research.js', 'text/javascript; charset=utf-8'), '/styles.css': ('styles.css', 'text/css; charset=utf-8'), '/favicon.svg': ('favicon.svg', 'image/svg+xml')}
        if path in assets:
            file, mime = assets[path]
            return self.reply(200, (ROOT / 'web' / file).read_bytes(), mime)
        return self.reply(404, {'error': 'Página não encontrada.'})

    def do_POST(self):
        if not self.host_ok():
            return self.deny_post(403, 'Endereço local inválido.')
        path = urlparse(self.path).path
        denied = self.operator_denied(path)
        if denied:
            return self.deny_post(denied, 'Autenticação necessária.' if denied == 401 else 'Muitas tentativas. Aguarde um minuto.')
        if path.startswith('/webhooks/'):
            return self.handle_webhook(path)
        origin = self.headers.get('Origin')
        allowed = {f'http://127.0.0.1:{self.server.server_port}', f'http://localhost:{self.server.server_port}'}
        if os.environ.get('VITRINE_PUBLIC_BASE'):
            allowed.add(os.environ['VITRINE_PUBLIC_BASE'].rstrip('/'))
        if os.environ.get('VERCEL_URL'):
            allowed.add('https://' + os.environ['VERCEL_URL'])
        if origin and origin not in allowed:
            return self.deny_post(403, 'Origem não autorizada.')
        if path.startswith('/public/'):
            return self.handle_public(path)
        if self.headers.get('X-Vitrine-Request') != '1':
            return self.deny_post(403, 'Identificação da requisição ausente.')
        try:
            size = int(self.headers.get('Content-Length', 0))
            limit = 4_300_000 if re.fullmatch(r'/api/leads/[a-f0-9]+/visual-upload', path) else 1_000_000
            if not 0 < size <= limit:
                raise ValueError('Requisição acima do limite permitido.')
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError('Formato de dados inválido.')
            path = urlparse(self.path).path
            if path.startswith('/api/commerce/') or path.startswith('/api/automation/'):
                return self.reply(200, self.commercial_action(path, data))
            if path == '/api/discovery/start':
                return self.reply(200, DISCOVERY.start(data))
            if path == '/api/discovery/run':
                # Online there is no background thread: the open panel advances its own search one bounded slice at a time.
                return self.reply(200, DISCOVERY.run_cloud_once(max_seconds=120) if discovery.cloud_mode() else {'ok': True, 'claimed': False})
            if path == '/api/discovery/resume':
                return self.reply(200, DISCOVERY.resume(str(data.get('job_id',''))))
            if path == '/api/discovery/place':
                return self.reply(200, discovery.maps_details(str(data.get('place_id',''))))
            if path == '/api/discovery/maps-key':
                if os.environ.get('VERCEL') or os.environ.get('NEXITE_SERVERLESS') == '1':
                    raise ValueError('Configure GOOGLE_MAPS_API_KEY nas variáveis privadas da Vercel e publique novamente.')
                key = str(data.get('key','')).strip()
                if key and not re.fullmatch(r'[A-Za-z0-9_-]{20,200}',key):
                    raise ValueError('Confira o formato da chave do Google Maps.')
                save_env_value(ROOT / '.env', 'GOOGLE_MAPS_API_KEY', key)
                if key:
                    os.environ['GOOGLE_MAPS_API_KEY'] = key
                else:
                    os.environ.pop('GOOGLE_MAPS_API_KEY',None)
                return self.reply(200, {'configured':bool(key)})
            if path == '/api/discovery/cancel':
                return self.reply(200, DISCOVERY.cancel(str(data.get('job_id',''))))
            if path == '/api/discovery/import':
                return self.reply(200, DISCOVERY.import_result(str(data.get('job_id','')),data.get('index',-1)))
            with LOCK, connect() as db:
                result = self.mutate(db, path, data)
            return self.reply(200, result or {'ok': True})
        except (ValueError, KeyError, TypeError, OverflowError) as e:
            return self.reply(400, {'error': str(e) or 'Confira os dados informados.'})
        except Exception:
            return self.reply(500, {'error': 'Não foi possível salvar. Confira o terminal do servidor.'})

    def deny_post(self, status, message):
        # Drain a bounded request before closing, otherwise Windows can reset the
        # socket and discard the rejection response while the client sends its body.
        try:
            size = int(self.headers.get('Content-Length', 0))
            if 0 < size <= 1000000:
                self.connection.settimeout(2)
                self.rfile.read(size)
        except (ValueError, OSError):
            pass
        self.close_connection = True
        return self.reply(status, {'error': message})

    def handle_public(self, path):
        try:
            if not self.public_client_allowed():
                return self.reply(429, {'error': 'Aguarde antes de tentar novamente.'})
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size <= 12000 or not self.headers.get('Content-Type', '').startswith('application/x-www-form-urlencoded'):
                raise ValueError('Formulário inválido.')
            values = parse_qs(self.rfile.read(size).decode('utf-8'), max_num_fields=20)
            data = {k: v[-1] for k, v in values.items()}
            if path.startswith('/public/claim/'):
                if not csrf_valid(data.get('csrf')):
                    raise ValueError('Formulário expirado. Reabra a página e tente novamente.')
                with connect() as db:
                    lead = preview_lead(db, path.removeprefix('/public/claim/'))
                if not lead or not preview_current(lead):
                    raise ValueError('Demonstração indisponível.')
                data['consent'] = data.get('consent') == 'on'
                return self.reply(303, '', 'text/plain', {'Location': COMMERCE.claim(lead['id'], data)['path']})
            if path == '/public/intake':
                if not csrf_valid(data.get('csrf')):
                    raise ValueError('Formulário expirado. Reabra a página e tente novamente.')
                data['consent'], data['no_site'] = data.get('consent') == 'on', data.get('no_site') == 'on'
                result = COMMERCE.intake(data)
                return self.reply(303, '', 'text/plain', {'Location': result['path']})
            if path.startswith('/public/approve/'):
                data['version'] = int(data.get('version', 0))
                data['approved'] = data.get('approved') == 'on'
                token = path.removeprefix('/public/approve/')
                COMMERCE.approve(token, data)
                return self.reply(303, '', 'text/plain', {'Location': '/cliente/' + token})
            if path.startswith('/public/correction/'):
                token = path.removeprefix('/public/correction/')
                result = COMMERCE.correct(token, data)
                if result['review_required']:
                    return self.reply(200, commerce.page('Solicitação recebida', '<p>A equipe vai conferir sua correção. O pedido atual permanece disponível no seu link privado.</p><a href="/cliente/' + html.escape(token) + '">Voltar ao pedido</a>'), 'text/html; charset=utf-8')
                return self.reply(303, '', 'text/plain', {'Location': '/cliente/' + token})
            raise ValueError('Formulário não encontrado.')
        except (ValueError, TypeError, UnicodeError) as exc:
            return self.reply(400, commerce.page('Confira sua solicitação', html.escape(str(exc)) + '<p><a href="/comece">Voltar ao formulário</a></p>'), 'text/html; charset=utf-8')

    def public_client_allowed(self):
        if not (os.environ.get('NEXITE_DATABASE_URL') or os.environ.get('DATABASE_URL')):
            return RATE_LIMITER.allow(self.client_address[0], limit=10, window=60)
        client = self.client_ip()
        instant = time.time()
        key = hashlib.sha256((client + ':' + str(int(instant // 60))).encode()).hexdigest()
        with connect() as db:
            db.execute('DELETE FROM cloud_rate_limits WHERE expires_at<?', (instant,))
            hits = db.execute('INSERT INTO cloud_rate_limits(id,hits,expires_at) VALUES(?,1,?) ON CONFLICT(id) DO UPDATE SET hits=cloud_rate_limits.hits+1 RETURNING hits', (key, instant + 120)).fetchone()[0]
        return hits <= 10

    def handle_webhook(self, path):
        try:
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size <= 1000000:
                raise ValueError('Requisição inválida.')
            raw = self.rfile.read(size)
            if path == '/webhooks/whatsapp':
                if not providers.verify_meta_signature(raw, self.headers.get('X-Hub-Signature-256', ''), os.environ.get('META_APP_SECRET', '')):
                    return self.reply(403, {'error': 'Assinatura inválida.'})
                data = json.loads(raw)
                for entry in data.get('entry', []):
                    for change in entry.get('changes', []):
                        value = change.get('value', {})
                        if str(value.get('metadata', {}).get('phone_number_id')) != os.environ.get('WHATSAPP_PHONE_NUMBER_ID'):
                            continue
                        for message in value.get('messages', []):
                            COMMERCE.inbound(message)
                        for status in value.get('statuses', []):
                            COMMERCE.message_status(status)
                return self.reply(200, {'ok': True})
            if path == '/webhooks/mercadopago':
                query = parse_qs(urlparse(self.path).query)
                payment_id = query.get('data.id', [''])[0]
                if not providers.verify_mp_signature(payment_id, self.headers.get('X-Request-Id', ''), self.headers.get('X-Signature', ''), os.environ.get('MERCADOPAGO_WEBHOOK_SECRET', '')):
                    return self.reply(403, {'error': 'Assinatura inválida.'})
                return self.reply(200, COMMERCE.payment(payment_id))
            return self.reply(404, {'error': 'Webhook não encontrado.'})
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            return self.reply(400, {'error': 'Evento inválido ou incompatível com o pedido.'})
        except Exception:
            return self.reply(503, {'error': 'Integração temporariamente indisponível; repetir o evento.'})

    def commercial_action(self, path, data):
        if path == '/api/automation/settings':
            return COMMERCE.update_config(data)
        if path == '/api/automation/simulate':
            import simulation
            result = simulation.run()
            with connect() as db:
                db.execute('INSERT OR REPLACE INTO commerce_simulations VALUES(1,?)', (json.dumps(result),))
            return result
        if path == '/api/commerce/queue':
            return COMMERCE.queue(str(data.get('lead_id', '')))
        if path == '/api/commerce/retry':
            return COMMERCE.retry(str(data.get('task_id', '')))
        if path == '/api/commerce/portal':
            return COMMERCE.portal(str(data.get('lead_id', '')))
        if path == '/api/commerce/verify':
            evidence = str(data.get('evidence') or '').strip()
            return COMMERCE.verify_manually(str(data.get('lead_id', '')), evidence and f'{evidence} (registrado por {self.operator_name()})')
        if path == '/api/commerce/pause':
            with LOCK, connect() as db:
                lead = get_lead(db, str(data.get('lead_id', '')))
                if not isinstance(data.get('paused'), bool):
                    raise ValueError('Informe se a automação deve ficar pausada.')
                lead['automation_paused'] = data['paused']
                if not data['paused'] and lead.get('human_handoff'):
                    if len(str(data.get('evidence', '')).strip()) < 8:
                        raise ValueError('Registre como o atendimento humano foi concluído.')
                    lead['human_handoff'] = False
                store_lead(db, lead)
                event(db, lead['id'], 'Automação individual ' + ('pausada' if data['paused'] else 'retomada'))
            return listed(lead)
        if path == '/api/commerce/layout':
            if data.get('layout') not in ('classic', 'editorial', 'minimal'):
                raise ValueError('Layout inválido.')
            with LOCK, connect() as db:
                lead = get_lead(db, str(data.get('lead_id', '')))
                if data.get('revision') != lead['revision'] or lead.get('archived'):
                    raise ValueError('Reabra a oportunidade antes de alterar o layout.')
                if lead.get('layout', 'classic') != data['layout']:
                    lead['layout'] = data['layout']
                    lead['content_version'] += 1
                    lead['approval'] = None
                    lead['proposal'] = None
                    store_lead(db, lead)
                    event(db, lead['id'], 'Layout alterado; demonstração e aprovação anteriores invalidadas')
            return listed(lead)
        raise ValueError('Ação comercial não encontrada.')

    def mutate(self, db, path, data):
        if path == '/api/leads':
            return enriched(new_lead(db, data))
        if path == '/api/settings':
            cfg = settings(db)
            for field in ('city', 'segment'):
                value = str(data.get(field, cfg[field])).strip()[:100]
                if not value:
                    raise ValueError('Cidade e segmento são obrigatórios.')
                cfg[field] = value
            for field in ('price', 'monthly'):
                cfg[field] = float(commerce.amount(data.get(field, cfg[field]), allow_zero=field == 'monthly'))
            cfg['auto_preview'] = bool(data.get('auto_preview', False))
            cfg['preview_days'] = int(data.get('preview_days', cfg['preview_days']))
            if not 1 <= cfg['preview_days'] <= 30:
                raise ValueError('Validade da prévia deve ser de 1 a 30 dias.')
            db.execute('UPDATE settings SET data=? WHERE id=1', (json.dumps(cfg),))
            event(db, None, 'Configurações do piloto atualizadas')
            return cfg
        if path == '/api/import':
            reader = csv.DictReader(io.StringIO(str(data.get('csv', '')).lstrip('\ufeff')))
            if not reader.fieldnames or 'name' not in reader.fieldnames:
                raise ValueError('O CSV precisa da coluna name. Opcionais: city, segment, phone, notes.')
            rows = list(reader)
            if len(rows) > 200:
                raise ValueError('Importe até 200 oportunidades por lote.')
            added, rejected, known = 0, [], lead_keys(db)
            for i, row in enumerate(rows, start=2):
                try:
                    new_lead(db, row, known=known)
                    added += 1
                except ValueError as e:
                    rejected.append({'line': i, 'reason': str(e)})
            return {'added': added, 'rejected': rejected}
        if path == '/api/demo':
            examples = ['Barbearia Horizonte · exemplo', 'Estúdio Navalha · exemplo', 'Barbearia Estação · exemplo']
            for i, name in enumerate(examples):
                try:
                    lead = new_lead(db, {'name': name, 'notes': 'Dados fictícios para explorar o painel.'}, True)
                except ValueError:
                    continue
                if i:
                    lead['website_state'] = 'social_only'
                    lead['facts'] = [{'id': secrets.token_hex(6), 'field': f, 'value': v, 'source': 'Material fictício do exemplo', 'verified': True, 'at': now()} for f, v in [('name', name), ('address', 'Rua Exemplo, 100 — endereço fictício'), ('services', 'Corte de cabelo'), ('services', 'Barba')]]
                    if i == 2:
                        make_preview(db, lead)
                    store_lead(db, lead)
            return {'ok': True}
        if path == '/api/bulk/archive':
            ids = data.get('ids')
            if not isinstance(ids, list) or not 0 < len(ids) <= 200 or not all(isinstance(i, str) and re.fullmatch(r'[a-f0-9]+', i) for i in ids):
                raise ValueError('Selecione de 1 a 200 oportunidades.')
            reason = data.get('reason') if data.get('reason') in ARCHIVE_REASONS else ''
            done = 0
            for lead_id in dict.fromkeys(ids):
                lead = get_lead(db, lead_id)
                if not lead['archived']:
                    lead['archived'] = True
                    lead['consent']['allowed'] = False
                    lead['archive_reason'] = reason
                    store_lead(db, lead)
                    done += 1
            event(db, None, f'{done} oportunidades arquivadas em conjunto' + (f' ({ARCHIVE_REASONS[reason].lower()})' if reason else ''))
            return {'archived': done}
        match = re.fullmatch(r'/api/leads/([a-f0-9]+)/([a-z-]+)', path)
        if not match:
            raise ValueError('Ação não encontrada.')
        lead = get_lead(db, match[1])
        action = match[2]
        if data.get('revision') != lead['revision']:
            raise ValueError('Essa oportunidade foi atualizada. Reabra os detalhes antes de salvar.')
        if lead['archived'] and action != 'archive':
            raise ValueError('Restaure a oportunidade para fazer alterações.')
        if action == 'visual-upload':
            asset_storage.upload(media_root(), lead, data)
            event(db, lead['id'], f"{lead['name']}: imagem adicionada ao kit; seleção pendente")
        elif action == 'visual-remove':
            kit = brand_assets.normalize_visual(lead.get('visual'))
            asset_id = data.get('asset_id')
            if asset_id in {item['id'] for item in asset_storage.active(lead)}:
                raise ValueError('Retire a imagem da seleção e salve antes de removê-la.')
            if not any(item['id'] == asset_id for item in kit['assets']):
                raise ValueError('Imagem não encontrada.')
            kit['assets'] = [item for item in kit['assets'] if item['id'] != asset_id]
            # Retain immutable files: an earlier paid order may still reference them.
            lead['visual'] = kit
            event(db, lead['id'], f"{lead['name']}: candidato visual removido")
        elif action == 'visual':
            before = brand_assets.normalize_visual(lead.get('visual'))
            kit = brand_assets.normalize_visual(before | {key: data[key] for key in ('selection', 'palette') if key in data})
            changed = asset_storage.signature(before) != asset_storage.signature(kit)
            if changed and db.execute('SELECT id FROM commerce_orders WHERE lead_id=? LIMIT 1', (lead['id'],)).fetchone():
                raise ValueError('Já existe um pedido. Solicite revisão antes de alterar o visual contratado.')
            candidate = lead | {'visual': kit}
            asset_storage.files(media_root(), lead['id'], asset_storage.active(candidate))
            lead['visual'] = kit
            if changed:
                lead['content_version'] += 1
                lead['approval'] = None
                lead['proposal'] = None
            event(db, lead['id'], f"{lead['name']}: kit visual salvo" + ('; nova aprovação necessária' if changed else ''))
        elif action == 'edit':
            lead['phone'] = str(data.get('phone', lead['phone']))[:30]
            lead['notes'] = str(data.get('notes', lead['notes']))[:4000]
            state = data.get('website_state', lead['website_state'])
            if state not in ('unknown', 'not_found', 'social_only', 'exists'):
                raise ValueError('Presença digital inválida.')
            if state != 'unknown' and len(str(data.get('research_evidence', '')).strip()) < 8:
                raise ValueError('Registre como e onde verificou a presença digital.')
            if state != lead['website_state']:
                lead['content_version'] += 1
                lead['approval'] = None
                lead['proposal'] = None
            lead['website_state'] = state
            lead['research_evidence'] = str(data.get('research_evidence', ''))[:2000]
            lead['research_by'] = self.operator_name()
            event(db, lead['id'], f"{lead['name']}: pesquisa atualizada")
        elif action == 'fact':
            field, value, source = data.get('field'), str(data.get('value', '')).strip()[:1000], str(data.get('source', '')).strip()[:2000]
            if field not in FIELDS or not value or len(source) < 8:
                raise ValueError('Informe o campo, o valor e uma fonte com pelo menos 8 caracteres.')
            if field == 'name' and value.casefold() != lead['name'].casefold():
                raise ValueError('A fonte deve confirmar o nome cadastrado. Confira se é a mesma empresa.')
            if field in site_factory.LINK_FIELDS:
                site_factory.fact_link(field, value)
            lead['facts'].append({'id': secrets.token_hex(6), 'field': field, 'value': value, 'source': source, 'verified': bool(data.get('verified')), 'at': now()})
            lead['content_version'] += 1
            lead['approval'] = None
            lead['proposal'] = None
            event(db, lead['id'], f"{lead['name']}: fonte registrada ({FIELDS[field]})")
        elif action == 'remove-fact':
            facts = [f for f in lead['facts'] if f['id'] != data.get('fact_id')]
            if len(facts) == len(lead['facts']):
                raise ValueError('Fonte não encontrada.')
            for fact in lead['facts']:
                if fact['id'] == data.get('fact_id') and not fact['verified'] and fact.get('origin') == 'automatic_search':
                    rate_source(db, fact['source'], False)
            lead['facts'] = facts
            lead['content_version'] += 1
            lead['approval'] = None
            lead['proposal'] = None
            event(db, lead['id'], f"{lead['name']}: fonte removida")
        elif action == 'confirm-fact':
            fact = next((f for f in lead['facts'] if f['id'] == data.get('fact_id')),None)
            if not fact:
                raise ValueError('Informação não encontrada.')
            if fact['field'] == 'name' and fact['value'].casefold() != lead['name'].casefold():
                raise ValueError('Confira se a fonte corresponde ao nome desse comércio.')
            if fact['field'] in site_factory.LINK_FIELDS:
                site_factory.fact_link(fact['field'], fact['value'])
            fact['verified'] = True
            fact['confirmed_at'] = now()
            fact['confirmed_by'] = self.operator_name()
            rate_source(db, fact['source'], True)
            lead['content_version'] += 1
            lead['approval'] = None
            lead['proposal'] = None
            event(db,lead['id'],f"{lead['name']}: sugestão confirmada ({FIELDS[fact['field']]})")
        elif action == 'rename':
            name = ' '.join(str(data.get('name', '')).split())[:160]
            if len(name) < 2:
                raise ValueError('Informe o nome do comércio.')
            if (name.casefold(), lead['city'].casefold()) in lead_keys(db) - {(lead['name'].casefold(), lead['city'].casefold())}:
                raise ValueError('Esse nome já está cadastrado nessa cidade.')
            # The sources confirmed the previous spelling; the new one has to be checked again.
            for fact in lead['facts']:
                if fact['field'] == 'name' and fact['value'].casefold() == lead['name'].casefold():
                    fact.update(value=name, verified=False)
            event(db, lead['id'], f"{lead['name']}: nome corrigido para {name}")
            lead['name'] = name
            lead['content_version'] += 1
            lead['approval'] = None
            lead['proposal'] = None
        elif action == 'confirm-menu':
            # The service menu of a profile the business keeps itself: one check of that page covers the list.
            menu = [fact for fact in lead['facts'] if fact['field'] == 'services' and not fact['verified']
                    and fact.get('confidence') == 'cardápio do perfil; conferir']
            if not menu:
                raise ValueError('Não há serviços de perfil próprio aguardando confirmação.')
            for fact in menu:
                fact.update(verified=True, confirmed_at=now(), confirmed_by=self.operator_name())
            rate_source(db, menu[0]['source'], True)
            lead['content_version'] += 1
            lead['approval'] = None
            lead['proposal'] = None
            event(db, lead['id'], f"{lead['name']}: {len(menu)} serviços do perfil confirmados pelo operador")
        elif action == 'confirm-corroborated':
            groups = {}
            for group in qualification.evaluate(lead)['corroborated_suggestions']:
                groups.setdefault(group['field'], []).append(qualification._match_key(group['field'], group['value']))
            settled = {fact['field'] for fact in lead['facts'] if fact['verified']} & set(qualification.SINGLE_FIELDS)
            # Two competing values for a single-valued field stay for individual review.
            keys = {(field, key) for field, found in groups.items() for key in found
                    if field not in qualification.SINGLE_FIELDS or (len(found) == 1 and field not in settled)}
            # One wording per agreed value, the structured or official one first: the site shows it verbatim.
            official = ('cadastro oficial (CNPJ)', 'dados estruturados do site')
            changed = 0
            for fact in sorted(lead['facts'], key=lambda item: item.get('confidence') not in official):
                key = (fact['field'], qualification._match_key(fact['field'], fact['value']))
                if (not fact['verified'] and key in keys
                        and (fact['field'] != 'name' or fact['value'].casefold() == lead['name'].casefold())):
                    keys.discard(key)
                    fact.update(verified=True, confirmed_at=now(), confirmed_by=self.operator_name())
                    rate_source(db, fact['source'], True)
                    changed += 1
            if not changed:
                raise ValueError('Nenhuma sugestão tem duas fontes independentes em acordo.')
            lead['content_version'] += 1
            lead['approval'] = None
            lead['proposal'] = None
            event(db, lead['id'], f"{lead['name']}: {changed} sugestões com duas fontes confirmadas pelo operador")
        elif action == 'consent':
            allowed = bool(data.get('allowed'))
            evidence = str(data.get('evidence', '')).strip()[:2000]
            if allowed and (lead['demo'] or len(evidence) < 12):
                raise ValueError('Registre a evidência da autorização. Exemplos fictícios não podem receber contato.')
            lead['consent'] = {'allowed': allowed, 'at': now(), 'evidence': evidence}
            event(db, lead['id'], f"{lead['name']}: " + ('autorização registrada' if allowed else 'contato bloqueado / autorização revogada'))
        elif action == 'preview':
            make_preview(db, lead)
        elif action == 'approve':
            person = str(data.get('person', '')).strip()[:160]
            evidence = str(data.get('evidence', '')).strip()[:2000]
            if blockers(lead) or not preview_current(lead) or len(person) < 2 or len(evidence) < 12:
                raise ValueError('É necessário ter prévia atual e registrar responsável e evidência da aprovação.')
            lead['approval'] = {'person': person, 'evidence': evidence, 'at': now(), 'content_version': lead['content_version']}
            event(db, lead['id'], f"{lead['name']}: aprovação registrada")
        elif action in ('message', 'proposal'):
            if blockers(lead) or not enriched(lead)['contact_allowed'] or not preview_current(lead):
                raise ValueError('Prévia atual e autorização de contato são obrigatórias. Nenhuma mensagem foi enviada.')
            if action == 'message':
                cfg = settings(db)
                return {'message': f"Olá! Sou o assistente da Nexite. Conforme sua autorização, a demonstração de site para {lead['name']} está pronta. Confira os dados e o visual: [link da demonstração]. A proposta é de R$ {cfg['price']:.2f} pela implantação e R$ {cfg['monthly']:.2f}/mês de manutenção. Se não quiser receber mensagens, avise por aqui.", 'sent': False}
            cfg = settings(db)
            if lead.get('proposal'):
                return listed(lead)
            lead['proposal'] = {'id': secrets.token_hex(6), 'price': cfg['price'], 'monthly': cfg['monthly'], 'created_at': now(), 'status': 'draft',
                                'valid_until': (datetime.now(timezone.utc) + timedelta(days=7)).date().isoformat(), 'content_version': lead['content_version']}
            event(db, lead['id'], f"{lead['name']}: proposta em rascunho (sem cobrança)")
        elif action == 'call':
            if data.get('result') not in CALL_RESULTS:
                raise ValueError('Escolha o resultado da ligação.')
            back = str(data.get('follow_up') or '')[:10]
            if back and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', back):
                raise ValueError('Data de retorno inválida.')
            lead['calls'] = (lead.get('calls') or [])[-19:] + [{'at': now(), 'by': self.operator_name(), 'result': data['result'],
                                                                 'note': ' '.join(str(data.get('note', '')).split())[:300]}]
            lead['follow_up'] = back or None
            event(db, lead['id'], f"{lead['name']}: ligação registrada ({CALL_RESULTS[data['result']].lower()})")
        elif action == 'archive':
            lead['archived'] = not lead['archived']
            lead['archive_reason'] = data.get('reason') if lead['archived'] and data.get('reason') in ARCHIVE_REASONS else ''
            if lead['archived']:
                lead['consent']['allowed'] = False
            event(db, lead['id'], f"{lead['name']}: " + ('arquivada' if lead['archived'] else 'restaurada'))
        else:
            raise ValueError('Ação inválida.')
        if action in ('fact', 'remove-fact', 'confirm-fact', 'confirm-corroborated', 'confirm-menu', 'rename', 'edit') and settings(db)['auto_preview'] and not blockers(lead) and not preview_current(lead):
            make_preview(db, lead)
        store_lead(db, lead)
        return listed(lead)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8788)
    parser.add_argument('--host', default='127.0.0.1')
    args = parser.parse_args()
    issues = operations.verify_production_config(args.host)
    if issues:
        parser.error('; '.join(issues))
    init_db()
    DISCOVERY.init()
    COMMERCE.start_worker()
    start_background_operations()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f'Nexite disponível em http://127.0.0.1:{server.server_port}', flush=True)
    print('Pesquisa: ' + ('disponível' if discovery.service_status()['available'] else 'instale requirements.txt') + '. Automação persistente; operação real requer habilitação explícita e credenciais.', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        COMMERCE.stop.set()
        server.server_close()


if __name__ == '__main__':
    main()
