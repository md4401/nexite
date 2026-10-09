"""Durable commercial workflow. No external action without explicit live gates."""
from __future__ import annotations
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlparse, quote
import qualification
import site_factory
import providers
import sales_assistant
import asset_storage


def now():
    return datetime.now(timezone.utc).isoformat()


def phone(value):
    digits = re.sub(r'\D', '', str(value))
    if len(digits) in (10, 11):
        digits = '55' + digits
    if not re.fullmatch(r'55[1-9][0-9]{9,10}', digits):
        raise ValueError('Informe um telefone brasileiro com DDD.')
    return digits


def amount(value, allow_zero=False):
    try:
        value = Decimal(str(value))
        if not value.is_finite() or value < 0 or (value == 0 and not allow_zero) or value > 100000:
            raise ValueError()
        if value != value.quantize(Decimal('.01')):
            raise ValueError()
        return format(value, '.2f')
    except (InvalidOperation, ValueError):
        raise ValueError('Preço inválido: use um valor positivo com até duas casas decimais.') from None


def public_base(value):
    value = str(value or '').strip().rstrip('/')
    parsed = urlparse(value)
    if value and (parsed.scheme != 'https' or not parsed.netloc or parsed.username or parsed.password
                  or parsed.path or parsed.query or parsed.fragment):
        raise ValueError('Use uma origem HTTPS pública, sem caminho, credenciais ou parâmetros.')
    if value and parsed.hostname in ('localhost', '127.0.0.1', '::1'):
        raise ValueError('O endereço público deve ser acessível aos clientes.')
    return value


CONFIG = {'enabled': False, 'offer_approved': False, 'public_base': '', 'daily_message_limit': 20,
          'research_enabled': False, 'research_interval_hours': 24, 'research_limit': 5, 'next_research_at': None}
ROLES = ('Proprietário(a)', 'Gerente', 'Funcionário(a)', 'Outro')
CONSENT_TEXT = 'Autorizo a Nexite a conversar comigo pelo WhatsApp sobre esta proposta de site. Posso cancelar a qualquer momento.'


class CommerceService:
    def __init__(self, connect, get_lead, new_lead, store_lead, event, settings, make_preview, preview_current, provider_api=None, env=None, media_root=None):
        self.connect, self.get_lead, self.new_lead, self.store_lead = connect, get_lead, new_lead, store_lead
        self.event, self.settings = event, settings
        self.make_preview, self.preview_current = make_preview, preview_current
        self.providers = provider_api or providers
        self.env = os.environ if env is None else env
        self.media_root = media_root or (lambda: Path(self.env.get('VITRINE_DB', 'data/vitrine.sqlite3')).parent / 'assets')
        self.stop = threading.Event()
        self.worker = None

    def init(self):
        with self.connect() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS commerce_config(id INTEGER PRIMARY KEY, data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS commerce_tasks(id TEXT PRIMARY KEY, task_key TEXT UNIQUE NOT NULL,
              lead_id TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL, attempts INTEGER DEFAULT 0,
              due_at TEXT NOT NULL, error TEXT DEFAULT '', created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS commerce_portals(token_hash TEXT PRIMARY KEY, lead_id TEXT NOT NULL,
              expires_at TEXT NOT NULL, phone TEXT NOT NULL, verified_at TEXT);
            CREATE TABLE IF NOT EXISTS commerce_orders(id TEXT PRIMARY KEY, lead_id TEXT NOT NULL,
              version INTEGER NOT NULL, status TEXT NOT NULL, data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS commerce_messages(id TEXT PRIMARY KEY, lead_id TEXT NOT NULL,
              direction TEXT NOT NULL, at TEXT NOT NULL, data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS commerce_webhooks(id TEXT PRIMARY KEY, at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS commerce_exceptions(id TEXT PRIMARY KEY, lead_id TEXT,
              reason TEXT NOT NULL, status TEXT NOT NULL, at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS commerce_simulations(id INTEGER PRIMARY KEY, data TEXT NOT NULL);
            ''')
            db.execute('INSERT OR IGNORE INTO commerce_config VALUES(1,?)', (json.dumps(CONFIG),))
            # An interrupted external call may have succeeded remotely: never blindly resend it.
            db.execute("UPDATE commerce_tasks SET status='reconcile',error='Execução interrompida; conferir o provedor antes de repetir.' WHERE status='running' AND kind IN ('reply','checkout')")
            db.execute("UPDATE commerce_tasks SET status='queued' WHERE status='running'")

    def config(self, db):
        cfg = CONFIG | json.loads(db.execute('SELECT data FROM commerce_config WHERE id=1').fetchone()[0])
        cfg['live'] = self.env.get('VITRINE_LIVE') == '1'
        cfg['public_base'] = self.env.get('VITRINE_PUBLIC_BASE') or cfg['public_base']
        return cfg

    def state(self):
        with self.connect() as db:
            cfg = self.config(db)
            tasks = [dict(r) for r in db.execute('SELECT * FROM commerce_tasks ORDER BY created_at DESC LIMIT 60')]
            orders = [json.loads(r[0]) for r in db.execute('SELECT data FROM commerce_orders ORDER BY rowid DESC LIMIT 40')]
            for order in orders:
                order.pop('site_html', None)
                order.pop('site_zip_html', None)
            exceptions = [dict(r) for r in db.execute("SELECT * FROM commerce_exceptions WHERE status='open' ORDER BY at DESC LIMIT 40")]
            messages = [{**dict(r), 'data': json.loads(r['data'])} for r in db.execute('SELECT * FROM commerce_messages ORDER BY at DESC LIMIT 50')]
            row = db.execute('SELECT data FROM commerce_simulations WHERE id=1').fetchone()
        return {'config': cfg, 'providers': self.providers.config_status(), 'tasks': tasks, 'orders': orders, 'messages': messages,
                'exceptions': exceptions, 'simulation': json.loads(row[0]) if row else None}

    def update_config(self, data):
        with self.connect() as db:
            cfg = self.config(db)
            for key in ('enabled', 'offer_approved', 'research_enabled'):
                if key in data:
                    if not isinstance(data[key], bool):
                        raise ValueError('Configuração deve ser verdadeiro ou falso.')
                    cfg[key] = data[key]
            if 'public_base' in data:
                cfg['public_base'] = public_base(data['public_base'])
            if 'daily_message_limit' in data:
                value = int(data['daily_message_limit'])
                if not 1 <= value <= 100:
                    raise ValueError('Limite diário: de 1 a 100 mensagens.')
                cfg['daily_message_limit'] = value
            for key, minimum, maximum in (('research_interval_hours', 6, 168), ('research_limit', 1, 20)):
                if key in data:
                    value = int(data[key])
                    if not minimum <= value <= maximum:
                        raise ValueError('Intervalo de pesquisa: 6 a 168 horas; lote: 1 a 20 negócios.')
                    cfg[key] = value
            cfg.pop('live', None)
            db.execute('UPDATE commerce_config SET data=? WHERE id=1', (json.dumps(cfg),))
            self.event(db, None, 'Automação ' + ('ativada' if cfg['enabled'] else 'pausada'))
        return self.state()

    def exception(self, db, lead_id, reason):
        old = db.execute("SELECT id FROM commerce_exceptions WHERE lead_id IS ? AND reason=? AND status='open'", (lead_id, reason)).fetchone()
        if not old:
            db.execute('INSERT INTO commerce_exceptions VALUES(?,?,?,?,?)', (secrets.token_hex(8), lead_id, reason[:1000], 'open', now()))

    def enqueue(self, db, lead, kind='prepare', suffix=''):
        if kind == 'prepare' and not suffix and lead.get('preview') and not self.preview_current(lead):
            suffix = 'renew-' + lead['preview']['token']
        key = f"{lead['id']}:{kind}:{lead['content_version']}:{suffix}"
        task_id = secrets.token_hex(8)
        db.execute('INSERT OR IGNORE INTO commerce_tasks(id,task_key,lead_id,kind,status,due_at,created_at) VALUES(?,?,?,?,?,?,?)',
                   (task_id, key, lead['id'], kind, 'queued', now(), now()))
        return dict(db.execute('SELECT * FROM commerce_tasks WHERE task_key=?', (key,)).fetchone())

    def queue(self, lead_id):
        with self.connect() as db:
            return self.enqueue(db, self.get_lead(db, lead_id))

    def portal(self, lead_id):
        with self.connect() as db:
            lead = self.get_lead(db, lead_id)
            if lead.get('demo') or lead.get('archived'):
                raise ValueError('Use uma oportunidade real e ativa.')
            normalized = phone(lead.get('phone'))
            if (lead.get('intake') or {}).pop('resent_at', None):
                self.store_lead(db, lead)  # the new link answers the repeated form
            token = secrets.token_urlsafe(32)
            db.execute('INSERT INTO commerce_portals VALUES(?,?,?,?,NULL)',
                       (hashlib.sha256(token.encode()).hexdigest(), lead_id,
                        (datetime.now(timezone.utc) + timedelta(days=7)).isoformat(), normalized))
            base = self.config(db)['public_base']
            self.event(db, lead_id, 'Link privado do cliente criado; telefone ainda precisa ser validado pelo WhatsApp')
        return {'path': '/cliente/' + token, 'url': base + '/cliente/' + token, 'expires_days': 7}

    def customer(self, db, token):
        if not re.fullmatch(r'[A-Za-z0-9_-]{32,80}', token):
            raise ValueError('Link inválido ou expirado.')
        row = db.execute('SELECT * FROM commerce_portals WHERE token_hash=? AND expires_at>?',
                         (hashlib.sha256(token.encode()).hexdigest(), now())).fetchone()
        if not row:
            raise ValueError('Link inválido ou expirado.')
        lead = self.get_lead(db, row['lead_id'])
        if lead.get('archived') or lead.get('demo'):
            raise ValueError('Link indisponível.')
        return dict(row), lead

    def claim(self, lead_id, data):
        """The owner saw the preview and asks for the site: the researched business becomes a request, like the form."""
        if data.get('company_url'):
            raise ValueError('Não foi possível receber o formulário.')
        if data.get('consent') is not True:
            raise ValueError('Confirme a autorização de contato.')
        person = str(data.get('person', '')).strip()[:160]
        if len(person) < 2:
            raise ValueError('Informe seu nome.')
        normalized = phone(data.get('phone'))
        role = data.get('role') if data.get('role') in ROLES else ''
        with self.connect() as db:
            lead = self.get_lead(db, lead_id)
            if lead.get('demo') or lead.get('archived'):
                raise ValueError('Demonstração indisponível.')
            if lead.get('intake'):
                raise ValueError('Já recebemos este pedido. A equipe entra em contato pelo telefone informado.')
            # Declared by whoever opened the link: a suggestion until the phone is validated, as with the form.
            lead['intake'] = {'person': person, 'role': role, 'at': now(), 'consent_text': CONSENT_TEXT, 'via': 'preview'}
            lead['phone'] = normalized
            if not any(f['field'] == 'phone' and re.sub(r'\D', '', str(f['value']))[-10:] == normalized[-10:] for f in lead['facts']):
                lead['facts'].append({'id': secrets.token_hex(6), 'field': 'phone', 'value': normalized,
                                      'source': 'Declaração do responsável na demonstração', 'origin': 'customer_intake',
                                      'verified': False, 'at': now()})
            self.store_lead(db, lead)
            self.event(db, lead_id, f"{lead['name']}: pedido feito pela demonstração por {person}")
        return self.portal(lead_id)

    def intake(self, data):
        if data.get('company_url'):
            raise ValueError('Não foi possível receber o formulário.')
        if data.get('consent') is not True or data.get('no_site') is not True:
            raise ValueError('Confirme a ausência de site próprio e a autorização de contato.')
        person = str(data.get('person', '')).strip()[:160]
        address = str(data.get('address', '')).strip()[:500]
        services = [s.strip()[:160] for s in str(data.get('services', '')).splitlines() if s.strip()][:12]
        if len(person) < 2 or len(address) < 8 or not services:
            raise ValueError('Informe responsável, endereço e ao menos um serviço.')
        normalized = phone(data.get('phone'))
        hours = ' '.join(str(data.get('hours', '')).split())[:300]
        role = data.get('role') if data.get('role') in ROLES else ''
        wanted = ' '.join(str(data.get('name', '')).split()).casefold()
        with self.connect() as db:
            # The same request sent again: no second registration, and no link handed to whoever typed a name and a phone.
            again = next((old for old in (json.loads(row[0]) for row in db.execute('SELECT data FROM leads'))
                          if old.get('intake') and not old.get('archived') and old['name'].casefold() == wanted and old.get('phone') == normalized), None)
        if again:
            with self.connect() as db:
                again['intake']['resent_at'] = now()
                self.store_lead(db, again)
                self.event(db, again['id'], 'Formulário reenviado pelo mesmo telefone; o cliente pode precisar de um novo link')
            raise ValueError('Já recebemos este pedido. Use o link privado que você recebeu; se não o encontra mais, a equipe envia um novo para o telefone informado.')
        with self.connect() as db:
            # A customer's referral link names who sent this business; an unknown code is ignored.
            ref = str(data.get('ref') or '')
            referrer = next((old for old in (json.loads(row[0]) for row in db.execute('SELECT data FROM leads'))
                             if old.get('intake') and hmac.compare_digest(referral_code(old['id']), ref)), None) if ref else None
            lead = self.new_lead(db, {'name': data.get('name'), 'city': 'Osasco', 'segment': 'Barbearias', 'phone': normalized,
                                      'notes': f"Pedido pelo formulário por {person}" + (f" ({role})." if role else '.')
                                               + (f" Indicado por {referrer['name']}." if referrer else '')})
            # Customer declarations are recorded as suggestions until phone ownership is validated.
            lead['intake'] = {'person': person, 'role': role, 'at': now(), 'consent_text': CONSENT_TEXT}
            if referrer:
                lead['intake']['referred_by'] = {'id': referrer['id'], 'name': referrer['name']}
            lead['website_state'] = 'not_found'
            lead['research_evidence'] = 'Declaração do responsável no formulário; identidade pendente de validação por WhatsApp.'
            lead['facts'] = [{'id': secrets.token_hex(6), 'field': field, 'value': value,
                              'source': 'Declaração do responsável no formulário público', 'origin': 'customer_intake',
                              'verified': False, 'at': now()} for field, value in
                             [('name', lead['name']), ('address', address), ('phone', normalized)] + [('services', s) for s in services] + ([('hours', hours)] if hours else [])]
            self.store_lead(db, lead)
        return self.portal(lead['id'])

    def verify_manually(self, lead_id, evidence):
        """The operator confirms a form request by another channel while the official WhatsApp is not connected."""
        evidence = str(evidence or '').strip()[:2000]
        if len(evidence) < 12:
            raise ValueError('Registre como e quando o responsável confirmou os dados e a autorização.')
        with self.connect() as db:
            lead = self.get_lead(db, lead_id)
            if lead.get('archived') or lead.get('demo') or not lead.get('intake'):
                raise ValueError('Disponível apenas para pedidos recebidos pelo formulário.')
            if not db.execute('UPDATE commerce_portals SET verified_at=? WHERE lead_id=? AND verified_at IS NULL', (now(), lead_id)).rowcount:
                raise ValueError('Este pedido já foi validado.')
            lead['consent'] = {'allowed': True, 'at': now(), 'evidence': CONSENT_TEXT + ' Confirmado pelo operador: ' + evidence, 'source': 'operator_manual'}
            for fact in lead['facts']:
                if fact.get('origin') == 'customer_intake':
                    fact.update(verified=True, confirmed_at=now(), source='Declaração do responsável confirmada pelo operador')
            lead['content_version'] += 1
            self.store_lead(db, lead)
            self.enqueue(db, lead)
            self.event(db, lead_id, 'Pedido do formulário validado manualmente pelo operador')
        return {'ok': True}

    def approve(self, token, data):
        with self.connect() as db:
            portal, lead = self.customer(db, token)
            if not portal['verified_at'] or not lead['consent'].get('allowed'):
                raise ValueError('Valide seu telefone iniciando a conversa pelo WhatsApp antes de aprovar.')
            if qualification.evaluate(lead)['issues'] or not self.preview_current(lead):
                raise ValueError('A demonstração atual precisa estar pronta antes da aprovação.')
            if data.get('version') != lead['content_version'] or data.get('approved') is not True:
                raise ValueError('Reabra a página e aprove a versão atual.')
            person = str(data.get('person', '')).strip()[:160]
            if len(person) < 2:
                raise ValueError('Informe o nome do responsável.')
            offer = self.settings(db)
            if str(data.get('price')) != amount(offer['price']) or str(data.get('monthly')) != format(Decimal(str(offer['monthly'])), '.2f'):
                raise ValueError('A oferta mudou. Reabra a página para conferir os valores atuais antes de aprovar.')
            lead['approval'] = {'person': person, 'evidence': 'Aprovado no portal privado após validação do telefone', 'at': now(), 'content_version': lead['content_version'],
                                'offer': {'price': amount(offer['price']), 'monthly': format(Decimal(str(offer['monthly'])), '.2f')}}
            self.store_lead(db, lead)
            task = self.enqueue(db, lead, 'checkout')
            self.event(db, lead['id'], 'Cliente aprovou a versão atual no portal')
        return {'ok': True, 'task': task['id']}

    def correct(self, token, data):
        with self.connect() as db:
            portal, lead = self.customer(db, token)
            if not portal['verified_at']:
                raise ValueError('Valide seu telefone antes de corrigir os dados.')
            if int(data.get('version', 0)) != lead['content_version']:
                raise ValueError('Os dados mudaram. Reabra seu link antes de salvar.')
            address = str(data.get('address', '')).strip()[:500]
            services = [s.strip()[:160] for s in str(data.get('services', '')).splitlines() if s.strip()][:12]
            hours = str(data.get('hours', '')).strip()[:300]
            if len(address) < 8 or not services:
                raise ValueError('Informe endereço e ao menos um serviço.')
            if db.execute("SELECT 1 FROM commerce_orders WHERE lead_id=? AND status NOT IN ('cancelled','refunded')", (lead['id'],)).fetchone():
                self.exception(db, lead['id'], 'Correção solicitada após criação do pedido: endereço=' + address + '; serviços=' + ', '.join(services) + '; horário=' + hours)
                return {'ok': True, 'review_required': True}
            if lead.get('customer_corrections', 0) >= 2:
                self.exception(db, lead['id'], 'Cliente solicitou mais correções de dados; conferir pedido no portal.')
                return {'ok': True, 'review_required': True}
            lead['facts'] = [f for f in lead['facts'] if f['field'] not in ('address', 'services', 'hours')]
            values = [('address', address)] + [('services', s) for s in services] + ([('hours', hours)] if hours else [])
            lead['facts'].extend({'id': secrets.token_hex(6), 'field': field, 'value': value, 'source': 'Correção declarada pelo responsável no portal após validação do telefone',
                                  'origin': 'customer_portal', 'verified': True, 'at': now()} for field, value in values)
            lead['content_version'] += 1
            lead['customer_corrections'] = lead.get('customer_corrections', 0) + 1
            lead['approval'], lead['proposal'] = None, None
            self.store_lead(db, lead)
            self.enqueue(db, lead)
            self.event(db, lead['id'], 'Cliente corrigiu os dados; versão anterior invalidada')
        return {'ok': True, 'review_required': False}

    def new_order(self, db, lead):
        approval = lead.get('approval') or {}
        if qualification.evaluate(lead)['issues'] or not self.preview_current(lead) or approval.get('content_version') != lead['content_version']:
            raise ValueError('Pedido exige demonstração atual aprovada e dados qualificados.')
        old = db.execute("SELECT data FROM commerce_orders WHERE lead_id=? AND version=? AND status NOT IN ('cancelled','refunded')", (lead['id'], lead['content_version'])).fetchone()
        if old:
            return json.loads(old[0])
        cfg = self.config(db)
        offer = approval.get('offer') or self.settings(db)
        if not cfg['offer_approved']:
            raise ValueError('O responsável pela Nexite precisa aprovar a oferta nas configurações.')
        order = {'id': secrets.token_hex(12), 'lead_id': lead['id'], 'version': lead['content_version'],
                 'status': 'draft', 'price': amount(offer['price']), 'monthly': format(Decimal(str(offer['monthly'])), '.2f'),
                 'currency': 'BRL', 'description': f"Site institucional — {lead['name']}", 'at': now(),
                 'scope': 'Site institucional estático. Implantação única. Mensalidade informativa; cobrança recorrente ainda não ativada.',
                 'approval': dict(approval), 'checkout_url': None, 'payment_id': None}
        self.save_order(db, order)
        return order

    def save_order(self, db, order):
        db.execute('INSERT OR REPLACE INTO commerce_orders VALUES(?,?,?,?,?)',
                   (order['id'], order['lead_id'], order['version'], order['status'], json.dumps(order, ensure_ascii=False)))

    def live_gate(self, db, lead, channel):
        cfg = self.config(db)
        if not cfg['enabled'] or not cfg['live'] or not cfg['offer_approved']:
            raise ValueError('Operação real desativada: requer automação, VITRINE_LIVE e oferta aprovada.')
        public_base(cfg['public_base'])
        if not cfg['public_base']:
            raise ValueError('Configure um endereço HTTPS público antes de operar com clientes.')
        if lead.get('archived') or lead.get('demo') or not lead['consent'].get('allowed'):
            raise ValueError('Contato sem autorização ativa.')
        if lead.get('human_handoff') or lead.get('automation_paused'):
            raise ValueError('Automação individual suspensa para atendimento.')
        verified = db.execute('SELECT 1 FROM commerce_portals WHERE lead_id=? AND phone=? AND verified_at IS NOT NULL',
                              (lead['id'], phone(lead.get('phone')))).fetchone()
        if not verified:
            raise ValueError('Telefone do cliente ainda não validado pelo WhatsApp.')
        if channel == 'whatsapp':
            last = lead.get('last_inbound_at')
            if not last or datetime.fromisoformat(last) < datetime.now(timezone.utc) - timedelta(hours=24):
                raise ValueError('Janela de atendimento encerrada; iniciar contato exige template aprovado.')
            count = db.execute("SELECT COUNT(*) FROM commerce_messages WHERE direction='out' AND at>=?", (now()[:10],)).fetchone()[0]
            if count >= cfg['daily_message_limit']:
                raise ValueError('Limite diário de mensagens atingido.')
            individual_count = db.execute("SELECT COUNT(*) FROM commerce_messages WHERE direction='out' AND lead_id=? AND at>=?", (lead['id'], now()[:10])).fetchone()[0]
            if individual_count >= 5:
                raise ValueError('Limite de cinco respostas diárias para este cliente atingido.')
        return cfg

    def inbound(self, message):
        """Called only after webhook signature validation. Deduplicate by provider message ID."""
        message_id = str(message.get('id', ''))[:250]
        sender = phone(message.get('from', ''))
        text = str((message.get('text') or {}).get('body', ''))[:4000]
        if not message_id or message.get('type') != 'text':
            return {'ignored': True}
        received_at = now()
        if message.get('timestamp') is not None:
            try:
                stamp = int(message['timestamp'])
                if stamp > time.time() + 300 or stamp < time.time() - 86400:
                    return {'ignored': True, 'reason': 'Mensagem fora da janela atual.'}
                received_at = datetime.fromtimestamp(stamp, timezone.utc).isoformat()
            except (ValueError, TypeError, OverflowError):
                return {'ignored': True}
        with self.connect() as db:
            if db.execute('SELECT 1 FROM commerce_messages WHERE id=?', (message_id,)).fetchone():
                return {'duplicate': True}
            match = re.fullmatch(r'(?:NEXITE|VITRINE)\s+([A-Za-z0-9_-]{32,80})', text.strip(), re.I)
            if match:
                portal, lead = self.customer(db, match[1])
                if portal['phone'] != sender:
                    raise ValueError('O telefone não corresponde ao cadastro.')
                if not lead['consent'].get('allowed') and lead['consent'].get('at') and received_at < lead['consent']['at']:
                    return {'ignored': True}
                db.execute('UPDATE commerce_portals SET verified_at=? WHERE token_hash=?', (now(), portal['token_hash']))
                lead['consent'] = {'allowed': True, 'at': now(), 'evidence': CONSENT_TEXT + ' Confirmado por mensagem iniciada pelo cliente.', 'source': 'verified_whatsapp_inbound'}
                if lead.get('intake'):
                    for fact in lead['facts']:
                        if fact.get('origin') == 'customer_intake':
                            fact.update(verified=True, confirmed_at=now(), source='Declaração do responsável validada pelo telefone cadastrado')
                    lead['content_version'] += 1
                self.enqueue(db, lead)
            else:
                rows = db.execute('SELECT DISTINCT lead_id FROM commerce_portals WHERE phone=? AND verified_at IS NOT NULL', (sender,)).fetchall()
                if len(rows) != 1:
                    return {'ignored': True}
                lead = self.get_lead(db, rows[0]['lead_id'])
                if lead.get('archived'):
                    return {'ignored': True}
            lead['last_inbound_at'] = max(received_at, lead.get('last_inbound_at') or received_at)
            if sales_assistant.classify(text) == 'stop' or text.strip().casefold() in ('não quero', 'nao quero'):
                lead['consent'] = {'allowed': False, 'at': now(), 'evidence': 'Pedido de cancelamento recebido pelo WhatsApp'}
                db.execute("UPDATE commerce_tasks SET status='cancelled' WHERE lead_id=? AND status IN ('queued','blocked') AND kind='reply'", (lead['id'],))
            elif lead['consent'].get('allowed'):
                self.enqueue(db, lead, 'reply', message_id)
            db.execute('INSERT INTO commerce_messages VALUES(?,?,?,?,?)', (message_id, lead['id'], 'in', now(), json.dumps({'text': 'Telefone validado pelo cliente.' if match else text})))
            self.store_lead(db, lead)
        return {'ok': True}

    def sales_reply(self, db, lead, text=''):
        cfg, offer = self.config(db), self.settings(db)
        row = db.execute("SELECT data FROM commerce_orders WHERE lead_id=? AND version=? ORDER BY rowid DESC LIMIT 1", (lead['id'], lead['content_version'])).fetchone()
        order = json.loads(row[0]) if row else {}
        offer = order or (lead.get('approval') or {}).get('offer') or offer
        preview = cfg['public_base'] + '/preview/' + lead['preview']['token'] if self.preview_current(lead) else ''
        context = {'name': lead['name'], 'price': offer['price'], 'monthly': offer['monthly'],
                   'preview_url': preview, 'checkout_url': order.get('checkout_url'),
                   'site_url': cfg['public_base'] + '/site/' + order['site_token'] if order.get('status') == 'published' else '',
                   'status': order.get('status', '')}
        reply = sales_assistant.answer(text, context)
        if reply['intent'] == 'unknown':
            if context['site_url']:
                reply['text'] += ' Seu site: ' + context['site_url']
            elif context['checkout_url']:
                reply['text'] += ' Checkout seguro da implantação: ' + context['checkout_url']
            elif preview:
                reply['text'] += ' Demonstração: ' + preview + '. Aprove pelo seu link privado original.'
        reply['text'] += ' Para atendimento humano, responda HUMANO. Para cancelar mensagens, responda PARAR.'
        return reply

    def message_status(self, status):
        message_id, value = str(status.get('id', '')), str(status.get('status', ''))
        ranks = {'sent': 1, 'delivered': 2, 'read': 3, 'failed': 4}
        if value not in ranks:
            return {'ignored': True}
        with self.connect() as db:
            row = db.execute("SELECT * FROM commerce_messages WHERE id=? AND direction='out'", (message_id,)).fetchone()
            if not row:
                return {'ignored': True}
            data = json.loads(row['data'])
            if ranks.get(data.get('delivery_status'), 0) >= ranks[value]:
                return {'duplicate': True}
            data.update(delivery_status=value, status_at=now())
            db.execute('UPDATE commerce_messages SET data=? WHERE id=?', (json.dumps(data), message_id))
            if value == 'failed':
                self.exception(db, row['lead_id'], 'O provedor informou falha na entrega de uma mensagem; conferir o canal antes de reenviar.')
        return {'ok': True}

    def run_once(self):
        with self.connect() as db:
            if not self.config(db)['enabled']:
                return False
            row = db.execute("SELECT * FROM commerce_tasks WHERE status='queued' AND due_at<=? ORDER BY created_at LIMIT 1", (now(),)).fetchone()
            if not row:
                return False
            lease_until = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
            changed = db.execute("UPDATE commerce_tasks SET status='running',attempts=attempts+1,due_at=? WHERE id=? AND status='queued'", (lease_until, row['id'])).rowcount
            if not changed:
                return False
            task = dict(row)
        try:
            with self.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                lead = self.get_lead(db, task['lead_id'])
                if lead.get('archived') or lead.get('demo'):
                    raise ValueError('Oportunidade arquivada ou fictícia; operação comercial bloqueada.')
                if lead.get('automation_paused'):
                    raise ValueError('Automação desta oportunidade está pausada.')
                if not task['task_key'].startswith(f"{lead['id']}:{task['kind']}:{lead['content_version']}:"):
                    db.execute("UPDATE commerce_tasks SET status='cancelled',error='Conteúdo alterado; enfileire a versão atual.' WHERE id=?", (task['id'],))
                    if task['kind'] == 'publish':
                        self.exception(db, lead['id'], 'Conteúdo mudou após o pagamento; conferir aprovação e entrega antes de publicar.')
                    return True
                if task['kind'] == 'prepare':
                    result = qualification.evaluate(lead)
                    if result['issues']:
                        raise ValueError('; '.join(result['issues']))
                    if not self.preview_current(lead):
                        self.make_preview(db, lead)
                        self.store_lead(db, lead)
                    # A validated customer can get a response within their active session.
                    if lead.get('last_inbound_at') and lead['consent'].get('allowed'):
                        self.enqueue(db, lead, 'reply', 'preview-ready')
                elif task['kind'] == 'checkout':
                    order = self.new_order(db, lead)
                    # Persist the immutable offer even while live integrations are disabled.
                    db.commit()
                    db.execute('BEGIN IMMEDIATE')
                    lead = self.get_lead(db, task['lead_id'])
                    if lead['content_version'] != order['version'] or (lead.get('approval') or {}).get('content_version') != order['version']:
                        raise ValueError('Conteúdo alterado antes da cobrança. Requer nova aprovação.')
                    if order['status'] == 'draft':
                        cfg = self.live_gate(db, lead, 'payment')
                        checkout = self.providers.create_checkout(order, cfg['public_base'])
                        order.update(checkout_url=checkout['init_point'], preference_id=checkout['id'], status='awaiting_payment')
                        self.save_order(db, order)
                        self.enqueue(db, lead, 'reply', 'checkout-' + order['id'])
                elif task['kind'] == 'reply':
                    self.live_gate(db, lead, 'whatsapp')
                    incoming = db.execute("SELECT data FROM commerce_messages WHERE lead_id=? AND direction='in' ORDER BY at DESC LIMIT 1", (lead['id'],)).fetchone()
                    text = json.loads(incoming[0])['text'].casefold() if incoming else ''
                    if lead.get('human_handoff'):
                        raise ValueError('Atendimento humano em andamento.')
                    reply = self.sales_reply(db, lead, text)
                    response = self.providers.send_whatsapp(phone(lead['phone']), reply['text'])
                    db.execute('INSERT INTO commerce_messages VALUES(?,?,?,?,?)',
                               (response['message_id'], lead['id'], 'out', now(), json.dumps({'kind': 'sales_reply', 'intent': reply['intent'], 'text': reply['text'], 'delivery_status': 'accepted'})))
                    if reply['handoff']:
                        self.exception(db, lead['id'], 'Cliente precisa de atendimento humano: ' + reply['intent'])
                        lead['human_handoff'] = True
                        self.store_lead(db, lead)
                elif task['kind'] == 'publish':
                    row_order = db.execute("SELECT data FROM commerce_orders WHERE lead_id=? AND version=? AND status='paid'", (lead['id'], lead['content_version'])).fetchone()
                    if not row_order:
                        raise ValueError('Publicação exige pagamento confirmado da versão atual.')
                    order = json.loads(row_order[0])
                    if not order.get('site_html'):
                        assets = asset_storage.active(lead)
                        asset_storage.files(self.media_root(), lead['id'], assets)
                        token = secrets.token_urlsafe(24)
                        order.update(site_html=site_factory.render_site(lead, final=True, asset_urls=asset_storage.urls(assets, '/site/' + token + '/assets')),
                                     site_zip_html=site_factory.render_site(lead, final=True, asset_urls=asset_storage.urls(assets)),
                                     asset_manifest=assets, site_token=token, status='published', published_at=now())
                        self.save_order(db, order)
                        self.event(db, lead['id'], 'Site entregue pelo servidor; domínio e disponibilidade dependem da infraestrutura pública')
                        self.enqueue(db, lead, 'reply', 'delivery-' + order['id'])
                else:
                    raise ValueError('Tipo de tarefa inválido.')
                db.execute("UPDATE commerce_tasks SET status='done',error='' WHERE id=?", (task['id'],))
                db.execute("UPDATE commerce_exceptions SET status='resolved' WHERE lead_id IS ? AND reason=?", (lead['id'], task.get('error', '')))
            return True
        except Exception as exc:
            # Provider errors expose safe messages only; uncertain network failures are reconciled manually.
            reason = str(exc)[:1000] if isinstance(exc, ValueError) else 'Falha de integração; conferir execução antes de tentar novamente.'
            status = 'blocked' if isinstance(exc, ValueError) else 'reconcile'
            with self.connect() as db:
                db.execute('UPDATE commerce_tasks SET status=?,error=? WHERE id=?', (status, reason, task['id']))
                self.exception(db, task['lead_id'], reason)
            return True

    def retry(self, task_id):
        with self.connect() as db:
            row = db.execute('SELECT * FROM commerce_tasks WHERE id=?', (task_id,)).fetchone()
            if not row or row['status'] != 'blocked':
                raise ValueError('Apenas tarefas bloqueadas podem ser retomadas; execuções incertas exigem conciliação.')
            db.execute("UPDATE commerce_tasks SET status='queued',due_at=? WHERE id=?", (now(), task_id))
        return {'ok': True}

    def payment(self, payment_id):
        payment = self.providers.get_payment(payment_id)
        order_id = str(payment.get('external_reference') or '').removeprefix('order-')
        with self.connect() as db:
            cfg = self.config(db)
            if not cfg['live']:
                raise ValueError('Recebimento real desativado.')
            row = db.execute('SELECT data FROM commerce_orders WHERE id=?', (order_id,)).fetchone()
            if not row:
                raise ValueError('Pedido não encontrado para esse pagamento.')
            order = json.loads(row[0])
            collector = self.env.get('VITRINE_MP_COLLECTOR_ID', '')
            if not collector or str(payment.get('collector_id')) != collector:
                raise ValueError('Recebedor do pagamento não corresponde à conta configurada.')
            if payment.get('currency_id') != order['currency'] or amount(payment.get('transaction_amount')) != order['price']:
                raise ValueError('Valor ou moeda divergente do pedido.')
            key = f"mp:{payment['id']}:{payment.get('status')}:{payment.get('date_last_updated', '')}"
            if db.execute('SELECT 1 FROM commerce_webhooks WHERE id=?', (key,)).fetchone():
                return {'duplicate': True}
            if order.get('payment_id') and str(order['payment_id']) != str(payment['id']):
                raise ValueError('Pedido já associado a outro pagamento; conferir possível duplicidade.')
            status = payment.get('status')
            if status == 'approved':
                if order['status'] not in ('paid', 'published'):
                    order.update(status='paid', payment_id=str(payment['id']), paid_at=now())
                    self.save_order(db, order)
                    self.enqueue(db, self.get_lead(db, order['lead_id']), 'publish', order['id'])
                    self.event(db, order['lead_id'], 'Pagamento confirmado pela consulta ao provedor')
            elif status in ('refunded', 'charged_back', 'cancelled'):
                order.update(status='refunded' if status != 'cancelled' else 'cancelled', payment_id=str(payment['id']))
                self.save_order(db, order)
                self.exception(db, order['lead_id'], 'Pagamento cancelado ou estornado; revisar atendimento e entrega.')
            db.execute('INSERT INTO commerce_webhooks VALUES(?,?)', (key, now()))
        return {'ok': True}

    def published(self, token):
        with self.connect() as db:
            order = self.published_order(db, token)
            return order.get('site_html') if order else None

    def published_order(self, db, token):
        if not re.fullmatch(r'[A-Za-z0-9_-]{16,80}', token):
            return None
        for row in db.execute("SELECT data FROM commerce_orders WHERE status='published'"):
            order = json.loads(row[0])
            if secrets.compare_digest(str(order.get('site_token', '')), token):
                lead = self.get_lead(db, order['lead_id'])
                return None if lead.get('archived') else order
        return None

    def start_worker(self):
        if self.worker and self.worker.is_alive():
            return
        def work():
            last_scan = 0
            while not self.stop.is_set():
                try:
                    if time.monotonic() - last_scan >= 30:
                        self.scan()
                        last_scan = time.monotonic()
                    if self.run_once():
                        continue
                except Exception:
                    pass
                self.stop.wait(3)
        self.worker = threading.Thread(target=work, name='commerce-worker', daemon=True)
        self.worker.start()

    def scan(self):
        """Advance eligible leads without overriding facts, consent or customer decisions."""
        with self.connect() as db:
            if not self.config(db)['enabled']:
                return
            for row in db.execute('SELECT data FROM leads LIMIT 1000').fetchall():
                lead = json.loads(row[0])
                if lead.get('automation_paused'):
                    continue
                if qualification.evaluate(lead)['issues']:
                    continue
                if not self.preview_current(lead):
                    task = self.enqueue(db, lead)
                    if task['status'] == 'blocked':
                        db.execute("UPDATE commerce_tasks SET status='queued' WHERE id=?", (task['id'],))
                approval = lead.get('approval') or {}
                if self.preview_current(lead) and approval.get('content_version') == lead['content_version']:
                    self.enqueue(db, lead, 'checkout')


def pretty_phone(value):
    digits = re.sub(r'\D', '', str(value))
    digits = digits[2:] if digits.startswith('55') and len(digits) in (12, 13) else digits
    return f'({digits[:2]}) {digits[2:-4]}-{digits[-4:]}' if len(digits) in (10, 11) else str(value)


def page(title, content):
    return '<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><link rel="icon" href="data:,"><title>' + html.escape(title) + '</title><style>:root{color-scheme:dark}body{margin:0;background:#000;color:#fff;font:16px/1.6 system-ui}main{max-width:680px;margin:40px auto;padding:24px}h1{line-height:1.15}label{display:block;margin:16px 0}input,textarea,select,button{font:inherit;box-sizing:border-box;padding:12px;border:1px solid #1f5a30;border-radius:8px;width:100%;background:#000;color:#fff}input[type=checkbox]{width:auto;accent-color:#00ff41}button,.button{background:#00ff41;color:#000;font-weight:600;padding:12px 20px;display:inline-block;border-radius:8px}a{color:#00ff41}small{display:block;color:#ffffffa8}.notice{background:#0a0a0a;border:1px solid #16321e;padding:20px;border-radius:12px}iframe{width:100%;height:520px;border:1px solid #1f5a30}</style><main><small>NEXITE · Sites para barbearias de Osasco</small><h1>' + html.escape(title) + '</h1>' + content + '</main></html>'


def intake_page(csrf, ref=''):
    ref = ref if re.fullmatch('[a-f0-9]{12}', ref or '') else ''  # only a well-formed code reaches the form
    return page('Veja uma proposta de site para sua barbearia', f'''<p>Cadastre os dados da sua barbearia. A demonstração usa as informações que você confirmar. O envio não gera cobrança.</p><form method="post" action="/public/intake"><input type="hidden" name="csrf" value="{html.escape(csrf)}"><input type="hidden" name="ref" value="{ref}"><div hidden><label>Seu site<input name="company_url" tabindex="-1" autocomplete="off"></label></div><label>Nome da barbearia<input name="name" required maxlength="160"></label><label>Seu nome<input name="person" required maxlength="160"></label><label>WhatsApp com DDD<input name="phone" type="tel" required maxlength="30"></label><label>Endereço em Osasco<input name="address" required maxlength="500"></label><label>Serviços (um por linha)<textarea name="services" required rows="4" maxlength="2000"></textarea></label><label>Horário de funcionamento (opcional)<input name="hours" maxlength="300" placeholder="Ex.: terça a sábado, 9h às 19h"></label><label>Sua função na barbearia<select name="role"><option value="">Prefiro não informar</option>{''.join(f'<option>{html.escape(role)}</option>' for role in ROLES)}</select></label><label><input type="checkbox" name="no_site" required> Minha barbearia fica em Osasco e ainda não tem site próprio.</label><label><input type="checkbox" name="consent" required> {html.escape(CONSENT_TEXT)}</label><p><small>Os dados serão usados para preparar a demonstração e atender esta solicitação. Pedidos de correção ou exclusão podem ser feitos pelo canal de atendimento da Nexite. A identidade e os dados precisam ser confirmados antes da publicação.</small></p><button>Solicitar minha demonstração</button></form>''')


def referral_code(lead_id):
    """What a customer passes on to another business; it names the customer without exposing any internal number."""
    return hmac.new(os.environ.get('VITRINE_SESSION_SECRET', '').encode(), ('referral:' + lead_id).encode(), 'sha256').hexdigest()[:12]


def landing_page():
    return page('Um site simples para a sua barbearia', '''<p>A Nexite monta a página da sua barbearia com serviços, endereço, horário e contato. Você vê uma demonstração antes de decidir qualquer coisa.</p><p><a class="button" href="/comece">Quero ver uma demonstração</a></p><h2>Como funciona</h2><ol><li>Você preenche um formulário curto com os dados da barbearia.</li><li>Confirmamos esses dados com você pelo telefone informado.</li><li>Você recebe um link privado com a demonstração do site.</li><li>Só publicamos depois da sua aprovação.</li></ol><h2>Perguntas frequentes</h2><details><summary>Ver a demonstração custa alguma coisa?</summary><p>Não. O envio do formulário e a demonstração não geram cobrança.</p></details><details><summary>Preciso ter domínio ou hospedagem?</summary><p>Não para ver a demonstração. Domínio e hospedagem são combinados na contratação.</p></details><details><summary>Posso corrigir os dados depois?</summary><p>Sim. Pelo seu link privado você pede correções, e nada é publicado sem a sua aprovação.</p></details><details><summary>Minha barbearia já tem site. Posso participar?</summary><p>Por enquanto atendemos barbearias de Osasco que ainda não têm site próprio.</p></details><p><a class="button" href="/comece">Quero ver uma demonstração</a></p><p><small><a href="/painel">Acesso da equipe</a></small></p>''')


def claim_page(name, token, csrf):
    return page('Quero o site da ' + name, f'''<p>Deixe seu contato e a Nexite confirma os dados com você antes de publicar. O envio não gera cobrança.</p><form method="post" action="/public/claim/{html.escape(token)}"><input type="hidden" name="csrf" value="{html.escape(csrf)}"><div hidden><label>Seu site<input name="company_url" tabindex="-1" autocomplete="off"></label></div><label>Seu nome<input name="person" required maxlength="160"></label><label>WhatsApp com DDD<input name="phone" type="tel" required maxlength="30"></label><label>Sua função no negócio<select name="role"><option value="">Prefiro não informar</option>{''.join(f'<option>{html.escape(role)}</option>' for role in ROLES)}</select></label><label><input type="checkbox" name="consent" required> {html.escape(CONSENT_TEXT)}</label><button>Quero este site</button></form><p><a href="/preview/{html.escape(token)}">Voltar à demonstração</a></p>''')


def portal_page(service, token):
    with service.connect() as db:
        portal, lead = service.customer(db, token)
        cfg = service.config(db)
        offer = service.settings(db)
        issues = qualification.evaluate(lead)['issues']
        order_row = db.execute('SELECT data FROM commerce_orders WHERE lead_id=? ORDER BY rowid DESC LIMIT 1', (lead['id'],)).fetchone()
        order = json.loads(order_row[0]) if order_row else None
    esc = html.escape
    body = '<p>Este é seu link privado. Não o compartilhe com terceiros.</p>'
    if not portal['verified_at']:
        business_phone = re.sub(r'\D', '', os.environ.get('VITRINE_WHATSAPP_NUMBER', ''))
        if business_phone:
            link = 'https://wa.me/' + business_phone + '?text=' + quote('NEXITE ' + token)
            body += '<div class="notice"><p>Confirme seu telefone enviando a mensagem preparada para a Nexite.</p><a href="' + esc(link) + '">Confirmar pelo WhatsApp ↗</a></div>'
        else:
            body += '<div class="notice">Seu cadastro foi recebido. A Nexite vai confirmar seus dados pelo telefone informado antes de gerar a demonstração. Nenhuma mensagem automática foi enviada.</div>'
    body += '<h2>Seus dados</h2><ul>' + ''.join('<li>' + esc(pretty_phone(f['value']) if f['field'] == 'phone' else f['value']) + (' · aguardando confirmação' if not f.get('verified') else '') + '</li>' for f in lead['facts']) + '</ul>'
    if issues:
        body += '<p>Estamos aguardando a conferência dos dados antes de gerar a demonstração.</p>'
    elif service.preview_current(lead):
        body += '<p><a target="_blank" rel="noopener" href="/preview/' + esc(lead['preview']['token']) + '">Abrir minha demonstração ↗</a></p>'
        body += f'<p>Implantação: R$ {offer["price"]:.2f}. Manutenção proposta: R$ {offer["monthly"]:.2f}/mês. Cobrança recorrente ainda não ativada.</p>'
        until = str((lead.get('proposal') or {}).get('valid_until') or '')
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', until):
            body += '<p>Proposta válida até ' + '/'.join(reversed(until.split('-'))) + '.</p>'
        if portal['verified_at'] and not order:
            body += f'<form method="post" action="/public/approve/{esc(token)}"><input type="hidden" name="version" value="{lead["content_version"]}"><input type="hidden" name="price" value="{amount(offer["price"])}"><input type="hidden" name="monthly" value="{Decimal(str(offer["monthly"])):.2f}"><label>Seu nome<input name="person" required maxlength="160"></label><label><input type="checkbox" name="approved" required> Conferi e aprovo os dados e o visual desta versão. Entendo que a implantação tem o valor informado acima e a cobrança será apresentada separadamente.</label><button>Aprovar esta versão</button></form>'
    if order:
        labels = {'draft': 'Pedido preparado; aguardando habilitação do pagamento', 'awaiting_payment': 'Aguardando pagamento', 'paid': 'Pagamento confirmado; preparando entrega', 'published': 'Site entregue', 'refunded': 'Pagamento estornado', 'cancelled': 'Pedido cancelado'}
        body += '<h2>Seu pedido</h2><p>' + esc(labels.get(order['status'], order['status'])) + '</p><p>Implantação contratada: R$ ' + esc(order['price']) + '</p>'
        if order.get('checkout_url') and order['status'] == 'awaiting_payment':
            body += '<p><a href="' + esc(order['checkout_url'], quote=True) + '">Abrir pagamento seguro ↗</a></p>'
        if order['status'] == 'published':
            body += '<p><a href="/site/' + esc(order['site_token']) + '">Abrir meu site ↗</a> · <a href="/public/download/' + esc(token) + '">Baixar meu site em ZIP</a></p>'
    if portal['verified_at']:
        fields = {field: '\n'.join(f['value'] for f in lead['facts'] if f['field'] == field and f.get('verified')) for field in ('address', 'services', 'hours')}
        body += f'<details><summary>Corrigir meus dados</summary><p>Alterações antes do pedido geram uma nova versão para aprovação. Após criar o pedido, a equipe confere a solicitação.</p><form method="post" action="/public/correction/{esc(token)}"><input type="hidden" name="version" value="{lead["content_version"]}"><label>Endereço<input name="address" required maxlength="500" value="{esc(fields["address"], quote=True)}"></label><label>Serviços (um por linha)<textarea name="services" required maxlength="2000">{esc(fields["services"])}</textarea></label><label>Horário informado por você<input name="hours" maxlength="300" value="{esc(fields["hours"], quote=True)}"></label><button>Enviar correção</button></form></details>'
    if portal['verified_at']:
        body += ('<details><summary>Indicar outra barbearia</summary><p>Envie este link para quem você quer indicar. O pedido chega para a Nexite com o seu nome.</p><p><code>'
                 + esc(cfg.get('public_base', '') + '/comece?ref=' + referral_code(lead['id'])) + '</code></p></details>')
    return page(lead['name'], body)
