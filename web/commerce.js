/* Commerce UI extension. Loaded after app.js; backend routes are supplied by the server. */
(() => {
  const originalSalesPage = salesPage;
  const originalSettingsPage = settingsPage;
  const originalDetail = detail;

  const fallbackCommerce = () => ({
    config: {enabled:false, live:false, public_base:'', offer_approved:false, daily_message_limit:20},
    providers: {}, tasks: [], orders: [], exceptions: [], simulation: null,
  });
  const commerce = () => state?.commerce || fallbackCommerce();
  const safeText = value => esc(value ?? '');
  const statusNames = {
    queued:'Na fila', pending:'Pendente', running:'Em andamento', retrying:'Nova tentativa',
    done:'Concluída', reconcile:'Conferir no provedor', succeeded:'Concluída', completed:'Concluída', failed:'Falhou', blocked:'Bloqueada',
    open:'Aberta', resolved:'Resolvida', cancelled:'Cancelada', paid:'Pago', unpaid:'Não pago',
    draft:'Rascunho', awaiting_payment:'Aguardando pagamento', published:'Publicado',
  };
  const taskNames = {
    prepare:'Qualificar e gerar site', reply:'Responder ao cliente', checkout:'Preparar checkout', preview:'Gerar prévia', message:'Preparar mensagem', followup:'Acompanhamento',
    payment:'Conferir pagamento', publish:'Publicar site', portal:'Criar portal',
  };
  const humanStatus = value => statusNames[value] || safeText(value || 'Sem estado');
  const humanTask = value => taskNames[value] || safeText(value || 'Tarefa');
  const linkTo = value => {
    if (typeof value !== 'string') return '';
    try {
      const url = new URL(value, location.origin);
      return ['http:', 'https:'].includes(url.protocol) ? url.href : '';
    } catch { return ''; }
  };
  const localModeText = config => config.live
    ? 'Modo ao vivo. Ações externas podem ocorrer quando a automação estiver ativa.'
    : 'Modo local. Nenhuma mensagem real será enviada.';

  function operationalHealthDisclosure() {
    const health = commerce().health;
    if (!health || !Array.isArray(health.items)) return '';
    const items = health.items;
    const count = Number(health.counts?.actionable) || items.length;
    const typeNames = {task:'Tarefa', research:'Pesquisa', order:'Entrega'};
    const causeNames = {erro:'Erro', configuração:'Configuração', dados:'Dados', revisão:'Revisão'};
    const ageLabel = seconds => {
      if (!Number.isFinite(seconds)) return 'idade indisponível';
      if (seconds < 60) return `há ${seconds}s`;
      if (seconds < 3600) return `há ${Math.floor(seconds / 60)} min`;
      return `há ${Math.floor(seconds / 3600)} h`;
    };
    return `<details class="commerce-disclosure">
      <summary><span><strong>Pendências operacionais</strong><small>${count ? `${count} item${count === 1 ? '' : 's'} para conferir` : 'Nenhuma pendência acionável'}</small></span><span class="commerce-chevron" aria-hidden="true">⌄</span></summary>
      <div class="commerce-content">${items.length ? `<ul class="commerce-records">${items.slice(0, 30).map(item => {
        const kind=item.type==='task'?humanTask(item.kind):({research:'Pesquisa',delivery:'Entrega'}[item.kind]||safeText(item.kind||''));
        const lead=item.type==='task'&&item.lead_id?leadById(item.lead_id):null;
        const subject=lead?`<button class="text-button" type="button" data-action="detail" data-id="${safeText(item.lead_id)}">${safeText(lead.name||'Oportunidade')}</button>`:item.type==='task'?`#${safeText(String(item.id||'').slice(0,8))}`:'';
        return `<li><span><strong>${safeText(typeNames[item.type] || 'Operação')} · ${kind}${subject?` · ${subject}`:''}</strong><small>${safeText(humanStatus(item.status))} · ${safeText(ageLabel(item.age_seconds))}${item.error ? ` · ${safeText(causeNames[item.error] || 'Erro')}` : ''}<br>${safeText(item.next_action || 'Confira o andamento.')}</small></span></li>`;
      }).join('')}</ul>${items.length > 30 ? `<p class="field-help">Exibindo 30 de ${items.length} pendências.</p>` : ''}` : '<p class="field-help">Nenhuma pendência operacional.</p>'}</div>
    </details>`;
  }

  function automationDisclosure() {
    const data = commerce();
    const config = data.config || {};
    const tasks = Array.isArray(data.tasks) ? data.tasks : [];
    const orders = Array.isArray(data.orders) ? data.orders : [];
    const exceptions = Array.isArray(data.exceptions) ? data.exceptions : [];
    const simulation = data.simulation;
    const stateLabel = config.enabled ? 'Ativa' : 'Pausada';
    const liveLabel = config.live ? 'Modo ao vivo' : 'Modo local';
    const simulationHtml = simulation ? `
      <div class="commerce-simulation" role="status">
        <strong>${simulation.ok ? 'Simulação concluída' : 'Simulação com pendências'}</strong>
        ${Array.isArray(simulation.steps) && simulation.steps.length
          ? `<ul>${simulation.steps.map(step => `<li>${safeText(typeof step === 'string' ? step : (step.label || ({intake:'Cadastro recebido',inbound:'Telefone e autorização validados',preview:'Demonstração gerada',approval:'Versão aprovada',order:'Pedido criado',payment:'Pagamento simulado conferido',publish:'Entrega simulada gerada',isolation:'Dados isolados'}[step.name] || step.name || 'Etapa')))}${step && typeof step === 'object' && step.ok === false ? ' · pendente' : ''}</li>`).join('')}</ul>`
          : '<p>Nenhuma etapa detalhada foi retornada.</p>'}
        ${simulation.at ? `<small>Executada ${date(simulation.at)}</small>` : ''}
      </div>` : '';

    return `<details class="commerce-disclosure">
      <summary><span><strong>Automação</strong><small>${stateLabel} · ${liveLabel}</small></span><span class="commerce-chevron" aria-hidden="true">⌄</span></summary>
      <div class="commerce-content">
        <div class="commerce-mode ${config.live ? 'is-live' : ''}"><strong>${safeText(liveLabel)}</strong><p>${safeText(localModeText(config))}</p></div>
        <div class="commerce-control-row"><div><strong>Rotina automática</strong><small>${config.enabled ? 'A automação está habilitada.' : 'A automação está pausada.'}</small></div>
          <button class="button" type="button" data-commerce="toggle-automation" data-enabled="${config.enabled ? 'false' : 'true'}">${config.enabled ? 'Pausar automação' : 'Ativar automação'}</button></div>
        <div class="commerce-control-row"><div><strong>Verificação de fluxo</strong><small>Simula as etapas locais sem enviar mensagens reais.</small></div>
          <button class="button" type="button" data-commerce="simulate">Simular fluxo</button></div>
        ${simulationHtml}
      </div>
    </details>
    ${operationalHealthDisclosure()}
    <details class="commerce-disclosure">
      <summary><span><strong>Tarefas</strong><small>${tasks.length} ${tasks.length === 1 ? 'registro' : 'registros'}</small></span><span class="commerce-chevron" aria-hidden="true">⌄</span></summary>
      <div class="commerce-content">${tasks.length ? `<ul class="commerce-records">${tasks.slice(0, 30).map(task => `<li><span><strong>${humanTask(task.kind)}</strong><small>${task.lead_id ? safeText(leadById(task.lead_id)?.name || 'Oportunidade') : 'Tarefa da operação'}${task.error ? ` · ${safeText(task.error)}` : ''}</small></span><span class="tag ${task.status === 'failed' || task.status === 'blocked' ? 'research' : ''}">${humanStatus(task.status)}</span>${task.status==='blocked'?`<button class="button" type="button" data-commerce="retry" data-task-id="${safeText(task.id)}">Retomar</button>`:''}</li>`).join('')}</ul>${tasks.length > 30 ? `<p class="field-help">Exibindo 30 de ${tasks.length} tarefas.</p>` : ''}` : '<p class="field-help">Nenhuma tarefa registrada.</p>'}</div>
    </details>
    <details class="commerce-disclosure">
      <summary><span><strong>Pedidos</strong><small>${orders.length} ${orders.length === 1 ? 'registro' : 'registros'}</small></span><span class="commerce-chevron" aria-hidden="true">⌄</span></summary>
      <div class="commerce-content">${orders.length ? `<ul class="commerce-records">${orders.slice(0, 30).map(order => {
        const checkout = linkTo(order.checkout_url);
        const amount = Number.isFinite(Number(order.price)) ? `${Number(order.price).toLocaleString('pt-BR', {minimumFractionDigits:2})} ${safeText(order.currency || '')}` : 'Valor não informado';
        return `<li><span><strong>${safeText(leadById(order.lead_id)?.name || 'Oportunidade')} · ${amount}</strong><small>${checkout ? `<a href="${esc(checkout)}" target="_blank" rel="noopener noreferrer">Abrir checkout ↗</a>` : 'Checkout indisponível'}</small></span><span class="tag">${humanStatus(order.status)}</span></li>`;
      }).join('')}</ul>` : '<p class="field-help">Nenhum pedido registrado.</p>'}</div>
    </details>
    <details class="commerce-disclosure"><summary><span><strong>Conversas</strong><small>Últimas mensagens do canal oficial</small></span></summary><div class="commerce-content">${(data.messages||[]).length?`<ul class="commerce-records">${data.messages.map(message=>`<li><div><strong>${safeText(leadById(message.lead_id)?.name||'Cliente')} · ${message.direction==='in'?'Cliente':'Assistente'}</strong><p>${safeText(message.data.text||'Mensagem registrada')}</p><small>${date(message.at)}${message.data.delivery_status?' · '+safeText(({accepted:'Aceita pelo provedor',sent:'Enviada',delivered:'Entregue',read:'Lida',failed:'Falha na entrega'}[message.data.delivery_status]||message.data.delivery_status)):''}</small></div></li>`).join('')}</ul>`:'<p class="field-help">Nenhuma mensagem real recebida ou enviada.</p>'}</div></details>
    <details class="commerce-disclosure">
      <summary><span><strong>Exceções</strong><small>${exceptions.length} ${exceptions.length === 1 ? 'item' : 'itens'}</small></span><span class="commerce-chevron" aria-hidden="true">⌄</span></summary>
      <div class="commerce-content">${exceptions.length ? `<ul class="commerce-records">${exceptions.slice(0, 30).map(item => `<li><span><strong>${safeText(leadById(item.lead_id)?.name || 'Operação')}</strong><small>${safeText(item.reason || 'Motivo não informado')}</small></span><span class="tag research">${humanStatus(item.status)}</span></li>`).join('')}</ul>` : '<p class="field-help">Nenhuma exceção pendente.</p>'}</div>
    </details>`;
  }

  salesPage = function commerceSalesPage() {
    return `${originalSalesPage()}<section class="commerce-stack" aria-label="Operação comercial">${automationDisclosure()}</section>`;
  };

  settingsPage = function commerceSettingsPage() {
    const base = originalSettingsPage();
    const config = commerce().config || {};
    return `${base}<details class="commerce-settings commerce-disclosure">
      <summary><span><strong>Automação e página de entrada</strong><small>Configuração do fluxo comercial</small></span><span class="commerce-chevron" aria-hidden="true">⌄</span></summary>
      <div class="commerce-content"><form data-form="automation" class="commerce-form">
        <label>Endereço público da operação<input name="public_base" type="url" maxlength="500" value="${safeText(config.public_base || '')}" placeholder="https://seu-dominio.com.br"></label>
        <p class="field-help">A página de entrada ficará disponível em <a href="/comece" target="_blank" rel="noopener noreferrer">/comece ↗</a>.</p>
        <label class="toggle-row"><span><strong>Oferta aprovada</strong><small>Confirma que os termos e valores foram revisados.</small></span><input type="checkbox" name="offer_approved" ${config.offer_approved ? 'checked' : ''}><span class="toggle"></span></label>
        <label class="checkbox-line"><input type="checkbox" name="research_enabled" ${config.research_enabled?'checked':''}> Pesquisar novos negócios automaticamente</label><div class="field-pair"><label>A cada (horas)<input type="number" name="research_interval_hours" min="6" max="168" required value="${Number(config.research_interval_hours)||24}"></label><label>Negócios por pesquisa<input type="number" name="research_limit" min="1" max="20" required value="${Number(config.research_limit)||5}"></label></div><p class="field-help">A busca agendada também depende da rotina automática ativa. Consultas incompletas não confirmam ausência de site.</p><label>Limite diário de mensagens<input name="daily_message_limit" type="number" min="1" max="100" step="1" required value="${Number.isFinite(Number(config.daily_message_limit)) ? Number(config.daily_message_limit) : 20}"></label>
        <p class="field-help">No modo local, a automação não envia mensagens reais. O modo ao vivo depende da configuração do servidor.</p>
        <button class="button primary" type="submit">Salvar automação</button><p class="form-error" role="alert"></p>
      </form></div>
    </details>`;
  };

  function layoutOptions(selected) {
    return [['classic','Clássico'],['editorial','Editorial'],['minimal','Minimalista']]
      .map(([value,label]) => `<option value="${value}" ${selected === value ? 'selected' : ''}>${label}</option>`).join('');
  }

  detail = function commerceDetail(id) {
    const result = originalDetail.apply(this, arguments);
    const lead = leadById(id);
    const body = $('#modal .modal-body');
    if (!lead || !body || lead.archived) return result;
    const layout = lead.layout || 'classic';
    body.insertAdjacentHTML('beforeend', `<details class="detail-section detail-disclosure commerce-detail commerce-disclosure">
      <summary>Site, fila e portal</summary>
      <p class="field-help">A fila respeita as validações do servidor. ${safeText(localModeText(commerce().config || {}))}</p>
      <form data-form="commerce-layout" data-lead-id="${safeText(id)}" class="commerce-layout-form">
        <label>Composição visual<select name="layout">${layoutOptions(layout)}</select></label>
        <button class="button" type="submit">Salvar composição</button><p class="form-error" role="alert"></p>
      </form>
      ${lead.intake&&!lead.contact_allowed?`<label>Pedido recebido pelo formulário: como o responsável confirmou os dados e a autorização?<textarea id="commerce-verify-evidence" minlength="12" placeholder="Ex.: ligação em 08/10 às 14h; confirmou nome, endereço e autorizou o contato"></textarea></label><button class="button" type="button" data-commerce="verify" data-lead-id="${safeText(id)}">Validar pedido manualmente</button>`:''}
      ${lead.human_handoff?'<label>Conclusão do atendimento humano<textarea id="commerce-handoff-evidence" minlength="8" placeholder="Registre a resolução antes de retomar a automação"></textarea></label>':''}<div class="commerce-detail-actions"><button class="button" type="button" data-commerce="pause-lead" data-lead-id="${safeText(id)}" data-paused="${(lead.automation_paused||lead.human_handoff)?'false':'true'}">${(lead.automation_paused||lead.human_handoff)?'Retomar automação deste comércio':'Pausar automação deste comércio'}</button>
        <button class="button primary" type="button" data-commerce="queue" data-lead-id="${safeText(id)}">Colocar na fila</button>
        <button class="button" type="button" data-commerce="portal" data-lead-id="${safeText(id)}">Abrir portal do cliente</button>
      </div>
    </details>`);
    return result;
  };

  async function performAction(button) {
    const action = button.dataset.commerce;
    const leadId = button.dataset.leadId;
    button.disabled = true;
    try {
      if (action === 'retry') {
        await api('/api/commerce/retry', {task_id:button.dataset.taskId});
        await refresh(); notify('Tarefa retomada.');
      } else if (action === 'pause-lead') {
        await api('/api/commerce/pause',{lead_id:leadId, paused:button.dataset.paused==='true',evidence:$('#commerce-handoff-evidence')?.value||''});
        await refresh(); if($('#modal').open) detail(leadId); notify('Automação individual atualizada.');
      } else if (action === 'verify') {
        await api('/api/commerce/verify',{lead_id:leadId, evidence:$('#commerce-verify-evidence')?.value||''});
        await refresh(); if($('#modal').open) detail(leadId); notify('Pedido validado. Os dados declarados foram confirmados.');
      } else if (action === 'toggle-automation') {
        await api('/api/automation/settings', {enabled:button.dataset.enabled === 'true'});
        await refresh();
        notify(button.dataset.enabled === 'true' ? 'Automação ativada.' : 'Automação pausada.');
      } else if (action === 'simulate') {
        const result = await api('/api/automation/simulate', {});
        await refresh();
        const disclosure = $('#content .commerce-disclosure');
        if (disclosure) disclosure.open = true;
        notify(result.ok ? 'Simulação concluída.' : 'Simulação concluída com pendências.', !result.ok);
      } else if (action === 'queue') {
        await api('/api/commerce/queue', {lead_id:leadId});
        await refresh();
        if ($('#modal').open) detail(leadId);
        notify('Oportunidade colocada na fila.');
      } else if (action === 'portal') {
        const result = await api('/api/commerce/portal', {lead_id:leadId});
        const url = typeof result === 'string' ? result : (result.url || result.portal_url || result.portal?.url || '');
        if (!url) throw new Error('O servidor não retornou o endereço do portal.');
        openModal('Portal do cliente', `<p class="modal-intro">Link do portal para compartilhar com o responsável.</p><label>Endereço do portal<input id="commerce-portal-url" type="text" readonly value="${safeText(new URL(url, location.origin).href)}"></label><button class="button primary" type="button" data-commerce="copy-portal">Copiar link</button>`);
      } else if (action === 'copy-portal') {
        await navigator.clipboard.writeText($('#commerce-portal-url').value);
        notify('Link copiado.');
      }
    } catch (error) {
      notify(error.message || 'Não foi possível concluir a ação.', true);
      button.disabled = false;
    }
  }

  // Capture the extension's namespaced controls before the legacy data-action listener.
  document.addEventListener('click', event => {
    const button = event.target.closest('[data-commerce]');
    if (!button || button.disabled) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    performAction(button);
  }, true);

  document.addEventListener('submit', async event => {
    const form = event.target.closest('form[data-form="automation"],form[data-form="commerce-layout"]');
    if (!form) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    const button = form.querySelector('[type="submit"]');
    const errorBox = form.querySelector('.form-error');
    if (button) button.disabled = true;
    if (errorBox) errorBox.textContent = '';
    try {
      const fields = new FormData(form);
      if (form.dataset.form === 'automation') {
        const payload = {
          public_base:fields.get('public_base') || '',
          offer_approved:fields.has('offer_approved'),
          daily_message_limit:Number(fields.get('daily_message_limit')),
          research_enabled:fields.has('research_enabled'),research_interval_hours:Number(fields.get('research_interval_hours')),research_limit:Number(fields.get('research_limit')),
        };
        await api('/api/automation/settings', payload);
        await refresh();
        notify('Configuração da automação salva.');
      } else {
        const leadId = form.dataset.leadId;
        const lead = leadById(leadId);
        await api('/api/commerce/layout', {lead_id:leadId, layout:fields.get('layout'), revision:lead.revision});
        await refresh();
        if ($('#modal').open) detail(leadId);
        notify('Composição visual salva.');
      }
    } catch (error) {
      if (errorBox) errorBox.textContent = error.message || 'Não foi possível salvar.';
      else notify(error.message || 'Não foi possível salvar.', true);
    } finally {
      if (button?.isConnected) button.disabled = false;
    }
  }, true);
})();
