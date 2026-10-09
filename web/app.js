const $ = (s, root = document) => root.querySelector(s);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = value => Number(value).toLocaleString('pt-BR', {style:'currency',currency:'BRL'});
const date = value => value ? new Intl.DateTimeFormat('pt-BR', {dateStyle:'short',timeStyle:'short',timeZone:'America/Sao_Paulo'}).format(new Date(value)) : 'Não registrada';
const icons = {
  overview:'<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  leads:'<circle cx="10" cy="8" r="4"/><path d="M3 21v-2a7 7 0 0 1 14 0v2M18 8h5m-2.5-2.5v5"/>',
  previews:'<rect x="3" y="4" width="18" height="15" rx="2"/><path d="M3 9h18M7 6.5h.01M10 6.5h.01M8 22h8"/>',
  sales:'<path d="M3 7h18v13H3zM7 7V4h10v3M3 12h18M10 12v3h4v-3"/>',
  settings:'<path d="M4 7h16M4 17h16"/><circle cx="9" cy="7" r="3"/><circle cx="15" cy="17" r="3"/>',
  arrow:'<path d="M5 12h14m-5-5 5 5-5 5"/>', plus:'<path d="M12 5v14M5 12h14"/>',
  check:'<path d="m5 12 4 4L19 6"/>', clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  upload:'<path d="M12 16V3m-5 5 5-5 5 5M3 15v6h18v-6"/>', link:'<path d="m9 15 6-6M8 16l-2 2a4 4 0 0 1-6-6l5-5a4 4 0 0 1 6 0m2 1 2-2a4 4 0 0 1 6 6l-5 5a4 4 0 0 1-6 0"/>',
  close:'<path d="m6 6 12 12M6 18 18 6"/>', search:'<circle cx="10" cy="10" r="6"/><path d="m15 15 5 5"/>',
  shield:'<path d="m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6zM8 12l3 3 5-6"/>',
};
const icon = name => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[name] || icons.arrow}</svg>`;
icons.discover=icons.search; icons.review=icons.check;
icons.calls='<path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2"/>';
const labels = {overview:'Visão geral',discover:'Buscar negócios',leads:'Oportunidades',previews:'Sites',sales:'Propostas',calls:'Ligações',review:'Conferência',settings:'Configurações'};
const archiveReasons = {has_site:'Já tem site',closed:'Fechou ou não existe',not_interested:'Sem interesse',duplicate:'Duplicado',out_of_pilot:'Fora do piloto'};
const callResults = {no_answer:'Não atendeu',call_back:'Pediu retorno',interested:'Interessado',not_interested:'Sem interesse',wrong_number:'Número errado'};
const selected = new Set(), reviewLoaded = new Set();
let district = '';
const stages = {research:'Em pesquisa',ready:'Pronta para prévia',preview:'Prévia gerada',proposal:'Proposta em rascunho',archived:'Arquivada'};
const fieldNames = {name:'Nome',address:'Endereço',services:'Serviço',hours:'Horário',phone:'Telefone',price:'Preço',about:'Sobre o negócio',since:'Ano de abertura',rating:'Avaliação',whatsapp:'WhatsApp',email:'E-mail',booking:'Agendamento',instagram:'Instagram',facebook:'Facebook'};
let state, current = 'overview', filter = 'all', query = '', toastTimer, stale = false;

async function api(path, data) {
  const response = await fetch(path, data ? {method:'POST',headers:{'Content-Type':'application/json','X-Vitrine-Request':'1'},body:JSON.stringify(data)} : {});
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'Não foi possível concluir.');
  return result;
}
function notify(text, error = false) {
  const toast = $('#toast'); toast.textContent = text; toast.className = error ? 'show error' : 'show';
  clearTimeout(toastTimer); toastTimer = setTimeout(() => toast.className = '', 5500);
}
async function loadLead(id) {
  const full = await api(`/api/leads/${id}`);
  state.leads = state.leads.map(l => l.id === id ? full : l);
}
// A confirmation changes one business: its saved copy replaces the old one and the full reload waits for the next page.
function applyLead(saved) { state.leads = state.leads.map(l => l.id === saved.id ? {...saved, preview_opens: saved.preview_opens || l.preview_opens} : l); stale = true; render(); }
function opened(l) { return l.preview_opens ? `demonstração aberta ${l.preview_opens.count}× · última ${date(l.preview_opens.last)}` : ''; }
function reviewQueue(except) { return state.leads.filter(l => l.awaiting_review && l.id !== except); }
async function refresh() {
  state = await api('/api/state' + (location.hash.startsWith('#discover') ? '?research=1' : '')); stale = false;
  // The list is a summary; the business open in the dialog is read in full.
  const open = $('#modal');
  if (open?.open && state.leads.some(l => l.id === open.dataset.leadId)) await loadLead(open.dataset.leadId);
  render();
}
function active() { return state.leads.filter(l => !l.archived); }
function tag(lead) { return `<span class="tag ${lead.stage}">${esc(stages[lead.stage])}</span>${lead.demo ? '<span class="tag demo">Fictício</span>' : ''}${lead.intake && !lead.contact_allowed ? '<span class="tag">Pedido pelo formulário</span>' : ''}${lead.intake?.resent_at ? '<span class="tag research">Pediu novo link</span>' : ''}${lead.intake?.via==='preview' ? '<span class="tag">Pediu pela demonstração</span>' : ''}${lead.intake?.referred_by ? '<span class="tag">Indicação</span>' : ''}`; }
function contactTag(lead) {return lead.contact_allowed ? '<span class="contact yes">Autorizado</span>' : `<span class="contact">${lead.demo ? 'Exemplo fictício' : 'Sem autorização'}</span>`;}
function heading(eyebrow, title, text, actions = '') {
  return `<div class="page-heading"><div><div class="eyebrow">${eyebrow}</div><h1>${title}</h1><p>${text}</p></div><div class="heading-actions">${actions}</div></div>`;
}
function newButton() {return `<button class="button primary" data-action="new">${icon('plus')} Nova oportunidade</button>`;}
function render() {
  if (!state) return;
  current = location.hash.slice(1) in labels ? location.hash.slice(1) : 'overview';
  $('#navigation').innerHTML = Object.entries(labels).filter(([key])=>key!=='settings'&&key!=='review').map(([key,label]) => `<a href="#${key}" class="top-nav-link ${current === key ? 'active' : ''}" ${current === key ? 'aria-current="page"' : ''}>${icon(key)}<span>${label}</span>${key === 'leads' ? `<b>${active().length}</b>` : ''}</a>`).join('');
  document.body.dataset.page = current;
  $('.operator-avatar').setAttribute('aria-current',current==='settings'?'page':'false');
  $('#content').innerHTML = ({overview:overview,discover:discoveryPage,leads:leadsPage,previews:previewsPage,sales:salesPage,calls:callsPage,review:reviewPage,settings:settingsPage}[current])();
}
// What can be worked on now comes first: form requests, then the review queue, then the rest of the pilot segment.
function priority(l) { return (l.intake && !l.contact_allowed ? 8 : 0) + (l.preview_opens ? 4 : 0) + (l.awaiting_review ? 2 : 0) + (l.in_pilot ? 1 : 0); }
function today() { return new Date().toLocaleDateString('sv'); }
function phoneOf(l) { return l.phone || l.facts.find(f=>f.field==='phone')?.value || ''; }
function addressOf(l) { return l.facts.find(f=>f.field==='address')?.value || ''; }
// Asks why a business is leaving the list; an empty answer archives without a reason and Cancel gives up.
function askReason() {
  const keys = Object.keys(archiveReasons);
  const answer = prompt('Motivo (digite o número ou deixe em branco):\n' + keys.map((key,i)=>`${i+1} · ${archiveReasons[key]}`).join('\n'));
  return answer === null ? null : keys[Number(answer.trim())-1] || '';
}
// Who to call: real businesses of the pilot with a phone, not yet authorized, whose last call did not close the matter.
function callList() {
  const closed = ['not_interested','wrong_number'], day = today();
  const turn = l => !l.follow_up ? 1 : l.follow_up <= day ? 0 : 2;
  return active().filter(l=>!l.demo&&l.in_pilot&&phoneOf(l)&&!l.contact_allowed&&!closed.includes(l.calls?.at(-1)?.result))
    .sort((a,b)=>turn(a)-turn(b)||priority(b)-priority(a)||(b.discovery?.commercial?.score||0)-(a.discovery?.commercial?.score||0));
}
function callsPage() {
  const list = callList(), day = today(), due = list.filter(l=>l.follow_up&&l.follow_up<=day).length;
  const digits = l => phoneOf(l).replace(/\D/g,''), dial = l => 'tel:+' + (digits(l).startsWith('55') ? digits(l) : '55' + digits(l));
  return `${heading('','Ligações',`${list.length} para ligar${due?` · ${due===1?'1 retorno':`${due} retornos`} para hoje`:''}`)}
  <details class="panel quiet-details"><summary>Roteiro sugerido</summary><div class="disclosure-body"><p>“Oi, aqui é [seu nome], da Nexite. A gente faz sites simples para barbearias de Osasco e preparou uma demonstração para a [nome da barbearia]. Posso te mandar o link para você ver? Olhar não tem custo.”</p><p class="field-help">Ligação é contato feito por você. Registre o resultado; quem disser que não tem interesse sai desta lista. Mensagens automáticas continuam valendo só para quem autorizou.</p></div></details>
  <section class="panel">${list.length?list.map(l=>{const last=l.calls?.at(-1);return `<div class="call-row"><div><button class="text-button" data-action="detail" data-id="${l.id}"><strong>${esc(l.name)}</strong></button><small> ${esc(l.district||l.city)}${l.preview_opens?` · ${esc(opened(l))}`:''}</small><p class="field-help">${last?`Última ligação: ${esc(callResults[last.result])} em ${date(last.at)}${last.note?` — ${esc(last.note)}`:''}`:'Ainda sem ligação.'}${l.follow_up?` <strong>Retorno em ${esc(l.follow_up.split('-').reverse().join('/'))}.</strong>`:''}</p></div><a class="button primary" href="${esc(dial(l))}">Ligar ${esc(phoneOf(l))}</a><form data-form="call" data-id="${l.id}"><select name="result" required aria-label="Resultado da ligação"><option value="">Resultado…</option>${Object.entries(callResults).map(([key,label])=>`<option value="${key}">${label}</option>`).join('')}</select><input name="follow_up" type="date" min="${day}" aria-label="Data de retorno"><input name="note" maxlength="300" placeholder="Anotação (opcional)" aria-label="Anotação"><button class="button" type="submit">Registrar</button><p class="form-error" role="alert"></p></form></div>`;}).join(''):'<div class="empty"><h2>Ninguém para ligar agora.</h2><p>Entram aqui as barbearias com telefone que ainda não autorizaram contato.</p></div>'}</section>`;
}
// One business at a time, with the single decision the research cannot make for you.
function reviewPage() {
  const queue = reviewQueue(), l = queue[0];
  if (!l) return `${heading('','Conferência','Fila vazia.')}<section class="panel empty"><h2>Nada aguardando conferência.</h2><p>A pesquisa agendada volta a rodar sozinha e novos negócios aparecem aqui.</p><a class="button primary" href="#leads">Ver oportunidades</a></section>`;
  if (!reviewLoaded.has(l.id)) { reviewLoaded.add(l.id); loadLead(l.id).then(()=>{ if (current==='review') render(); }).catch(()=>{}); }
  const sources = (l.research_sources||[]).map(s=>[safeResearchURL(s.url),s.title||s.url]).filter(([url])=>url).slice(0,6);
  const search = `https://www.google.com/search?q=${encodeURIComponent(`${l.name} ${l.city} site oficial`)}`;
  return `${heading('','Conferência',`${queue.length} na fila · confira se o negócio tem site próprio`)}
  <section class="panel review-card"><div><h2>${esc(l.name)}</h2><p class="field-help">${esc(l.segment)} · ${esc(l.district||l.city)}</p></div>
  ${addressOf(l)?`<p><strong>Endereço</strong><br>${esc(addressOf(l))}</p>`:''}${phoneOf(l)?`<p><strong>Telefone</strong><br>${esc(phoneOf(l))}</p>`:''}
  <p><strong>Onde a pesquisa encontrou</strong><br>${sources.length?sources.map(([url,title])=>`<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(String(title).slice(0,70))} ↗</a>`).join('<br>'):'Nenhuma página guardada.'}</p>
  <a class="text-button" href="${esc(search)}" target="_blank" rel="noopener noreferrer">Pesquisar o nome na web ↗</a>
  <div class="button-row"><button class="button primary" data-action="site-check" data-state="not_found" data-id="${l.id}">Não tem site</button><button class="button" data-action="site-check" data-state="exists" data-id="${l.id}">Tem site</button></div>
  <div class="button-row"><button class="text-button" data-action="detail" data-id="${l.id}">Abrir cadastro completo</button><button class="text-button" data-action="archive" data-id="${l.id}">Arquivar</button></div></section>`;
}
function salesFunnel() {
  const real = state.leads.filter(l=>!l.demo), count = test => real.filter(test).length;
  const paid = (state.commerce?.orders||[]).filter(order=>['paid','published'].includes(order.status)).length;
  const steps = [['pesquisados',count(l=>l.discovery)],['conferidos',count(l=>l.website_state!=='unknown')],['contatados',count(l=>l.calls?.length)],['abriram a demonstração',count(l=>l.preview_opens)],['pediram o site',count(l=>l.intake)],['aprovaram',count(l=>l.approval)],['pagaram',paid]];
  const left = Object.entries(archiveReasons).map(([key,label])=>[label,count(l=>l.archived&&l.archive_reason===key)]).filter(([,n])=>n);
  return `<section class="panel"><div class="panel-title"><h2>Funil comercial</h2></div><div class="disclosure-body"><p>${steps.map(([label,n])=>`<strong>${n}</strong> ${label}`).join(' → ')}</p>${left.length?`<p class="field-help">Arquivados por motivo: ${left.map(([label,n])=>`${n} ${label.toLowerCase()}`).join(' · ')}.</p>`:''}</div></section>`;
}
function overview() {
  const leads=[...active()].sort((a,b)=>priority(b)-priority(a));
  const next=leads.find(l=>!l.demo&&l.stage==='research')||leads.find(l=>!l.demo)||leads[0];
  const pending=next?.facts.filter(f=>!f.verified).length||0;
  const action=next?.preview_current?'Revisar demonstração':next?.ready?'Preparar demonstração':'Revisar informações';
  return `${heading('','Visão geral',`${esc(state.settings.segment)} · ${esc(state.settings.city)}`,`<a class="button primary" href="#discover">${icon('search')} Buscar negócios</a>`)}
  <div class="summary-strip" aria-label="Resumo da operação">
    <a href="#leads"><strong>${leads.length}</strong><span>Oportunidades</span></a>
    <button data-action="stage" data-stage="research"><strong>${leads.filter(l=>l.stage==='research').length}</strong><span>Em pesquisa</span></button>
    <a href="#previews"><strong>${leads.filter(l=>l.preview_current).length}</strong><span>Sites com prévia</span></a>
  </div>
  <div class="dashboard-grid">
    <section class="panel dashboard-list"><div class="panel-title"><h2>Suas oportunidades</h2><a href="#leads">Ver todas ${icon('arrow')}</a></div>
      ${leads.length?compactRows(leads.slice(0,5)):`<div class="empty-compact"><h3>Comece encontrando um negócio.</h3><p>Pesquise na sua região ou cadastre um comércio que você já conhece.</p><button class="button" data-action="new">Cadastro manual</button></div>`}
    </section>
    <section class="panel next-step"><span class="section-label">PRÓXIMO PASSO</span>
      ${next?`<h2>${action}</h2><p>Confira os dados de <strong>${esc(next.name)}</strong>${next.demo?' — exemplo fictício':''} para avançar.</p><span class="tag ${next.stage}">${esc(stages[next.stage])}</span>${pending?`<p class="field-help">${pending} informações aguardando conferência.</p>`:''}${reviewQueue().length?`<p class="field-help"><a href="#review">${reviewQueue().length} na fila de conferência de presença digital</a>.</p>`:''}${callList().filter(l=>l.follow_up&&l.follow_up<=today()).length?`<p class="field-help"><a href="#calls">${(n=>n===1?'1 retorno de ligação':`${n} retornos de ligação`)(callList().filter(l=>l.follow_up&&l.follow_up<=today()).length)} para hoje</a>.</p>`:''}<button class="button" data-action="detail" data-id="${next.id}">Abrir oportunidade ${icon('arrow')}</button>`:`<h2>Encontre seu primeiro comércio</h2><p>A busca reúne negócios e informações para você conferir.</p><a class="text-button" href="#discover">Iniciar pesquisa →</a><details class="example-help"><summary>Conhecer com exemplos</summary><p class="field-help">Cadastros fictícios para explorar o fluxo.</p><button class="button" data-action="demo">Carregar exemplos fictícios</button></details>`}
    </section>
  </div>`;
}
function compactRows(leads) {
  return `<div class="compact-rows">${leads.map(l=>`<button class="compact-row" data-action="detail" data-id="${l.id}"><span class="avatar">${esc(l.name.slice(0,2).toUpperCase())}</span><span class="row-business"><strong>${esc(l.name)}</strong><small>${esc(l.segment)} · ${esc(l.city)}</small></span><span class="row-tags">${tag(l)}</span>${icon('arrow')}</button>`).join('')}</div>`;
}
function leadsPage() {
  let leads = state.leads.filter(l=>filter==='archived'?l.archived:!l.archived && (filter==='all'||l.stage===filter));
  const districts = [...new Set(leads.map(l=>l.district).filter(Boolean))].sort();
  if (district && !districts.includes(district)) district = '';
  if (district) leads = leads.filter(l=>l.district===district);
  const stops = district ? leads.map(addressOf).filter(Boolean).slice(0,9) : [];
  leads = leads.filter(l=>`${l.name} ${l.city} ${l.segment}`.toLowerCase().includes(query.toLowerCase()));
  // Form requests first, then the strongest public signals: that is who to look at next.
  const rank = l => (l.intake && !l.contact_allowed ? 1000 : 0) + (l.in_pilot ? 200 : 0) + (l.discovery?.commercial?.score || 0);
  leads = [...leads].sort((a,b)=>rank(b)-rank(a));
  return `${heading('','Oportunidades','Pesquise, confira os dados e acompanhe cada comércio.',`${reviewQueue().length?`<a class="button" href="#review">Conferir fila (${reviewQueue().length})</a>`:''}<button class="button" data-action="import">${icon('upload')} Importar CSV</button><button class="button primary" data-action="search-new">${icon('search')} Buscar negócios</button>${newButton()}`)}

  <section class="panel"><div class="list-tools"><div class="filter-tabs">${[['all','Todas'],['research','Pesquisa'],['ready','Prontas'],['preview','Prévias'],['proposal','Propostas'],['archived','Arquivadas']].map(([v,t])=>`<button data-action="filter" data-stage="${v}" class="${filter===v?'selected':''}">${t}</button>`).join('')}</div>${districts.length?`<select id="district" aria-label="Filtrar por bairro"><option value="">Todos os bairros</option>${districts.map(name=>`<option ${name===district?'selected':''}>${esc(name)}</option>`).join('')}</select>`:''}${stops.length>1?`<a class="text-button" target="_blank" rel="noopener noreferrer" href="https://www.google.com/maps/dir/${stops.map(encodeURIComponent).join('/')}">Rota no Google Maps (${stops.length}) ↗</a>`:''}<button class="text-button" data-action="bulk-archive" id="bulk-archive" ${selected.size?'':'disabled'}>Arquivar selecionadas (${selected.size})</button><label class="search-box">${icon('search')}<input id="search" placeholder="Buscar comércio" aria-label="Buscar comércio" value="${esc(query)}"></label></div>
  ${leads.length ? `<div class="table-wrap"><table><thead><tr><th>Comércio</th><th>Etapa</th><th>Contato</th><th>Fontes</th><th><span class="sr-only">Abrir</span></th></tr></thead><tbody>${leads.map(l=>`<tr><td><button class="business-cell" data-action="detail" data-id="${l.id}"><span class="avatar">${esc(l.name.slice(0,2).toUpperCase())}</span><span><strong>${esc(l.name)}</strong><small>${esc(l.city)} · ${esc(l.segment)}</small></span></button></td><td><div class="tag-group">${tag(l)}</div></td><td>${contactTag(l)}</td><td>${l.facts.filter(f=>f.verified).length} confirmadas${l.blockers?.length&&!l.archived?`<small> · ${l.blockers.length===1?'1 pendência':l.blockers.length+' pendências'} para a prévia</small>`:''}${l.discovery?.commercial?.score?`<small> · sinais ${l.discovery.commercial.score}</small>`:''}${l.preview_opens?`<small> · <strong>${esc(opened(l))}</strong></small>`:''}</td><td>${l.archived?'':`<input type="checkbox" data-select="${l.id}" ${selected.has(l.id)?'checked':''} aria-label="Selecionar ${esc(l.name)}">`}<button class="icon-button" aria-label="Abrir ${esc(l.name)}" data-action="detail" data-id="${l.id}">${icon('arrow')}</button></td></tr>`).join('')}</tbody></table></div>` : `<div class="empty"><span class="empty-orbit">${icon('leads')}</span><h2>${query || filter!=='all'?'Nenhuma oportunidade nesse filtro.':'Uma boa venda começa com um bom cadastro.'}</h2><p>${query || filter!=='all'?'Tente outra busca ou abra todas as oportunidades.':'Registre seu primeiro comércio ou importe um arquivo CSV.'}</p><div class="button-row">${newButton()}<button class="button" data-action="demo">Explorar exemplos fictícios</button></div></div>`}</section>`;
}
function previewsPage() {
  const leads = active().filter(l=>l.ready || l.preview);
  return `${heading('','Sites','A apresentação usa somente dados que você confirmou com uma fonte.')}
  <div class="notice blue">${icon('previews')}${state.settings.auto_preview?'Geração automática ativa: uma prévia é criada quando a pesquisa fica completa.':'Geração automática desativada. Você pode gerar cada prévia nos detalhes da oportunidade.'}<a href="#settings">Ajustar</a></div>
  ${leads.length ? `<div class="preview-grid">${leads.map(l=>`<article class="preview-card"><div class="preview-art"><div class="mini-site"><div class="mini-nav">${esc(l.name.split(' · ')[0])}<span>↗</span></div><div class="mini-body"><div><span>${esc(l.segment.toUpperCase())} · ${esc(l.city.toUpperCase())}</span><strong>${esc(l.name.split(' · ')[0])}</strong><i></i><i></i><b>Conheça nossos serviços ↗</b></div><div class="mini-shape">${esc(l.name[0])}</div></div></div><span class="preview-art-tag">${l.preview_current?'Prévia disponível':'Pesquisa pronta'}</span></div><div class="preview-info"><div class="tag-group">${tag(l)}</div><h2>${esc(l.name)}</h2><p>${l.preview_current?`Válida até ${date(l.preview.expires_at)}`:l.preview?'Os dados mudaram. Gere uma nova versão.':'Informações essenciais confirmadas.'}</p><div class="button-row">${l.preview_current?`<a class="button" target="_blank" rel="noopener" href="/preview/${l.preview.token}">Abrir prévia ↗</a>`:`<button class="button" data-action="generate" data-id="${l.id}" ${!l.ready?'disabled':''}>Gerar prévia</button>`}<button class="text-button" data-action="detail" data-id="${l.id}">Detalhes</button></div></div></article>`).join('')}</div>` : `<section class="panel empty"><span class="empty-orbit">${icon('previews')}</span><h2>O site começa pelas informações certas.</h2><p>Confirme nome, endereço e ao menos um serviço. Registre também a pesquisa de presença digital.</p><a class="button primary" href="#leads">Ver oportunidades ${icon('arrow')}</a></section>`}`;
}
function salesPage() {
  const leads = active().filter(l=>l.proposal);
  return `${heading('','Propostas','Acompanhe propostas, pedidos e a rotina automática.')}
  ${salesFunnel()}<div class="offer-summary"><div><span>Implantação sugerida</span><strong>${money(state.settings.price)}</strong></div><div><span>Manutenção sugerida</span><strong>${money(state.settings.monthly)}<small>/mês</small></strong></div><p>Valores iniciais de exemplo.<br>Defina sua oferta nas configurações.</p><a class="button" href="#settings">Editar oferta</a></div>
  <div class="notice">${icon('shield')}Mensagens e cobranças reais exigem operação ao vivo, credenciais e autorização do cliente. Propostas em rascunho não geram cobrança.</div>
  <section class="panel">${leads.length?`<div class="table-wrap"><table><thead><tr><th>Comércio</th><th>Implantação</th><th>Mensalidade</th><th>Situação</th><th>Ação</th></tr></thead><tbody>${leads.map(l=>`<tr><td><strong>${esc(l.name)}</strong><small class="table-small">${date(l.proposal.created_at)}${l.proposal.valid_until?` · ${l.proposal.valid_until<today()?'vencida em':'válida até'} ${esc(l.proposal.valid_until.split('-').reverse().join('/'))}`:''}</small></td><td>${money(l.proposal.price)}</td><td>${money(l.proposal.monthly)}</td><td><span class="tag proposal">Rascunho · sem cobrança</span></td><td><button class="text-button" data-action="detail" data-id="${l.id}">Abrir detalhes ↗</button></td></tr>`).join('')}</tbody></table></div>`:`<div class="empty"><span class="empty-orbit">${icon('sales')}</span><h2>Sua primeira proposta vai aparecer aqui.</h2><p>Prepare uma prévia, registre a autorização de contato e crie uma proposta nos detalhes do comércio.</p><a class="button primary" href="#leads">Ver oportunidades ${icon('arrow')}</a></div>`}</section>`;
}
function settingsPage() {
  const c = state.settings;
  return `${heading('','Configurações','Defina o público, a oferta e quando as prévias devem ser produzidas.')}
  <div class="settings-grid"><section class="panel settings-form"><div class="panel-title"><div><h2>Regras do piloto</h2><p>Alterações valem para os próximos cadastros e propostas.</p></div></div><form data-form="settings"><div class="field-pair"><label>Cidade<input name="city" required maxlength="100" value="${esc(c.city)}"></label><label>Segmento<input name="segment" required maxlength="100" value="${esc(c.segment)}"></label></div><div class="field-pair"><label>Implantação (R$)<input name="price" type="number" min="0.01" max="100000" step="0.01" required value="${c.price}"></label><label>Manutenção mensal (R$)<input name="monthly" type="number" min="0" max="100000" step="0.01" required value="${c.monthly}"></label></div><p class="field-help">Valores de exemplo. Ajuste antes de preparar ofertas reais.</p><label>Validade da demonstração (dias)<input name="preview_days" type="number" min="1" max="30" required value="${c.preview_days}"></label><label class="toggle-row"><span><strong>Gerar prévias automaticamente</strong><small>Ao completar as fontes e a pesquisa de um comércio.</small></span><input type="checkbox" name="auto_preview" ${c.auto_preview?'checked':''}><span class="toggle"></span></label><button class="button primary" type="submit">Salvar configurações</button><p class="form-error" role="alert"></p></form></section>
  <section class="panel integrations"><div class="panel-title"><div><h2>Integrações</h2><p>Disponibilidade real de cada etapa.</p></div></div>${[['Banco de oportunidades',state.integrations?.database==='postgres'?'Banco online conectado':'Dados salvos neste computador',true],['Produção de prévias','Geração com fontes verificadas',true],['Busca de comércios',state.search?.available?'Web, Instagram, Facebook e referências do Maps':'Instale as dependências da pesquisa',state.search?.available],['WhatsApp oficial',state.commerce?.providers.whatsapp?'Credenciais presentes; operação real ainda requer validação':'Configure as credenciais do canal oficial',false],['Pagamento',state.commerce?.providers.mercadopago?'Credencial presente; validar conta, assinatura e teste real':'Configure a conta e a assinatura do provedor',false],['Publicação',state.integrations?.hosting?'Aplicação online; domínio próprio de cada cliente ainda pendente':'Hospedagem online ainda não configurada',state.integrations?.hosting]].map(([t,d,on])=>`<div class="integration"><span class="integration-symbol ${on?'on':''}">${icon(on?'check':'link')}</span><div><strong>${t}</strong><small>${d}</small></div><span class="tag ${on?'ready':''}">${on?'Ativo':'Pendente'}</span></div>`).join('')}<div class="integration-note">${state.integrations?.hosting?'O painel online exige senha. As vendas reais dependem da configuração e validação dos provedores.':'Você está usando o ambiente local. Consulte o endereço online configurado para acessar a produção.'}</div></section></div>`;
}
function openModal(title, body, wide = false, subtitle = '') {
  const dialog = $('#modal');
  dialog.className = wide ? 'wide' : '';
  dialog.innerHTML = `<div class="modal-header"><div><div class="eyebrow">${subtitle || 'NEXITE'}</div><h2 id="modal-title">${title}</h2></div><button class="icon-button" data-action="close" aria-label="Fechar">${icon('close')}</button></div><div class="modal-body">${body}</div>`;
  if (!dialog.open) dialog.showModal();
}
function leadById(id) {return state.leads.find(l=>l.id===id);}
function visualKit(l, id, expanded) {
  const visual=l.visual||{}, assets=Array.isArray(visual.assets)?visual.assets:[], selection=visual.selection||{};
  const storage=state.visual_storage||{}, enabled=storage.available===true;
  const canUpload=enabled&&assets.length<12;
  const palette=visual.palette||{}, refs=Array.isArray(l.visual_references)?l.visual_references:[];
  const options=(kind,selected)=>`<option value="">Nenhum</option>${assets.filter(asset=>asset.kind===kind).map(asset=>`<option value="${esc(asset.id)}" ${selected===asset.id?'selected':''}>${esc(asset.alt||asset.kind||'Imagem')} · ${Number(asset.width)||'?'}×${Number(asset.height)||'?'}</option>`).join('')}`;
  const refsHtml=refs.length?`<div class="visual-references"><strong>Referências externas</strong>${refs.map(ref=>{let href='';try{const url=new URL(ref.url||ref.source_url);if(['http:','https:'].includes(url.protocol))href=url.href;}catch{}return href?`<a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(ref.alt||ref.kind||'Abrir referência')} ↗</a>`:''}).join('')}</div>`:'';
  const assetHtml=assets.length?`<p class="field-help">${assets.length}/12 imagens · ${assets.length===12?'Remova um candidato não selecionado para liberar espaço.':''}</p><div class="visual-assets">${assets.map(asset=>{const selected=selection.logo===asset.id||selection.cover===asset.id||(selection.gallery||[]).includes(asset.id);return `<article class="visual-asset"><img src="/api/visual/${encodeURIComponent(id)}/${encodeURIComponent(asset.id)}" alt="${esc(asset.alt||'Imagem enviada pelo operador')}" loading="lazy"><div><strong>${esc(asset.alt||'Imagem')}</strong><small>${esc(asset.kind||'imagem')} · ${Number(asset.width)||'?'}×${Number(asset.height)||'?'}</small><button class="text-button visual-remove" type="button" data-action="visual-remove" data-id="${esc(id)}" data-asset="${esc(asset.id)}" ${selected?'disabled':''}>${selected?'Remova da seleção para excluir':'Remover candidato'}</button></div></article>`}).join('')}</div>`:'<p class="field-help">Nenhuma imagem própria enviada.</p>';
  const suggestion=visual.palette_suggestion||assets.find(asset=>asset.palette_suggestion)?.palette_suggestion||{};
  const colors={background:'#0a0a0a',text:'#ffffff',accent:'#00ff41',panel:'#0c2012',...(palette.colors||palette)};
  return `<details class="detail-section detail-disclosure visual-kit" data-section="visual" ${expanded?'open':''}><summary>Identidade visual</summary>
    <p class="field-help">Envie apenas imagens próprias ou com autorização. Referências externas ficam como links e não são carregadas como imagens.</p>
    <div class="visual-storage-note">Armazenamento: ${esc(storage.provider||'indisponível')}${enabled?' disponível':' indisponível'}</div>
    ${assetHtml}${refsHtml}
    <form data-form="visual" data-id="${esc(id)}">
      <div class="field-pair"><label>Logo<select name="logo">${options('logo',selection.logo)}</select></label><label>Capa<select name="cover">${options('photo',selection.cover)}</select></label></div>
      <p class="field-help">Selecione até 6 fotos contando a capa. A capa precisa ter pelo menos 800 × 450 px. O kit processado pode ocupar até 3,5 MB.</p>
      ${assets.some(asset=>asset.kind==='photo')?`<fieldset class="visual-gallery"><legend>Galeria</legend>${assets.filter(asset=>asset.kind==='photo').map(asset=>`<label><input type="checkbox" name="gallery" value="${esc(asset.id)}" ${(selection.gallery||[]).includes(asset.id)?'checked':''}> ${esc(asset.alt||'Foto')}</label>`).join('')}</fieldset>`:''}
      <p class="field-help">Salvar uma seleção visual altera a versão aprovada atual.</p>
      <h4>Paleta</h4><div class="visual-colors">${[['background','Fundo'],['text','Texto'],['accent','Destaque'],['panel','Painel']].map(([name,label])=>`<label>${label}<input type="color" name="${name}" value="${/^#[0-9a-f]{6}$/i.test(colors[name])?colors[name]:'#000000'}"></label>`).join('')}</div>
      ${suggestion.background||suggestion.accent?`<button class="text-button" type="button" data-action="visual-use-palette" data-id="${esc(id)}">Aplicar sugestão de cores</button>`:''}
      <label class="checkbox-line"><input type="checkbox" name="confirmed" ${palette.confirmed?'checked':''}> Conferi e aprovei esta paleta</label>
      <button class="button" type="submit">Salvar identidade visual</button><p class="form-error" role="alert"></p>
    </form>
    <form data-form="visual-upload" data-id="${esc(id)}" class="visual-upload-form">
      <h4>Adicionar imagem</h4><label>Arquivo<input type="file" name="file" accept="image/jpeg,image/png,image/webp" required ${enabled?'':'disabled'}></label>
      <div class="field-pair"><label>Uso<select name="kind" ${canUpload?'':'disabled'}><option value="logo">Logo</option><option value="photo">Foto</option></select></label><label>Texto alternativo<input name="alt" required maxlength="240" placeholder="Descreva a imagem" ${canUpload?'':'disabled'}></label></div>
      <label>Origem da imagem (opcional)<input name="source_url" type="url" maxlength="2000" placeholder="https://..." ${canUpload?'':'disabled'}></label>
      <label class="checkbox-line"><input type="checkbox" name="identity_confirmed" required ${canUpload?'':'disabled'}> Confirmei a identidade do comércio</label><label>Evidência de identidade<textarea name="identity_evidence" required minlength="8" maxlength="1000" placeholder="Como confirmou que a imagem pertence a este comércio?" ${canUpload?'':'disabled'}></textarea></label>
      <label class="checkbox-line"><input type="checkbox" name="permission_confirmed" required ${canUpload?'':'disabled'}> Tenho permissão para usar esta imagem</label><label>Evidência de permissão<textarea name="permission_evidence" required minlength="8" maxlength="1000" placeholder="Quem autorizou e quando?" ${canUpload?'':'disabled'}></textarea></label>
      ${!enabled?'<p class="field-help">Envio indisponível: configure o armazenamento de imagens antes de adicionar arquivos.</p>':assets.length>=12?'<p class="field-help">Limite de 12 imagens. Remova um candidato que não esteja selecionado para liberar espaço.</p>':'<p class="field-help">JPEG, PNG ou WebP · até 3 MB por arquivo · kit processado de até 3,5 MB. Envio não altera a aprovação.</p>'}
      <button class="button" type="submit" ${canUpload?'':'disabled'}>Enviar imagem</button><p class="form-error" role="alert"></p>
    </form>
  </details>`;
}
async function fileBase64(file) {
  const bytes=new Uint8Array(await file.arrayBuffer()); let binary='';
  for(let i=0;i<bytes.length;i+=0x8000)binary+=String.fromCharCode(...bytes.subarray(i,i+0x8000));
  return btoa(binary);
}
function detail(id) {
  const l = leadById(id);
  const dialog=$('#modal');
  const expanded=new Set(dialog.dataset.leadId===id?[...dialog.querySelectorAll('details[data-section][open]')].map(d=>d.dataset.section):[]);
  dialog.dataset.leadId=id;
  const facts = l.facts.map(f=>`<div class="fact"><div><span class="fact-label">${fieldNames[f.field]} <span class="tag ${f.verified?'ready':''}">${f.verified?'Confirmado':'Pendente'}</span></span><strong>${esc(f.value)}</strong><small>${esc(f.source)} · ${date(f.at)}${f.confirmed_by?` · confirmado por ${esc(f.confirmed_by)}`:''}</small>${!f.verified?`<button class="text-button" data-action="confirm-fact" data-id="${id}" data-fact="${f.id}">Conferi a fonte: confirmar informação</button>`:''}</div><button class="icon-button" data-action="remove-fact" data-id="${id}" data-fact="${f.id}" aria-label="Remover fonte ${esc(f.value)}">${icon('close')}</button></div>`).join('');
  const searchURL = `https://www.google.com/search?q=${encodeURIComponent(`${l.name} ${l.city} site oficial endereço serviços`)}`;
  openModal(esc(l.name), `<div class="detail-meta"><div class="tag-group">${tag(l)}</div><span>${esc(l.segment)} · ${esc(l.city)}</span>${l.archived?'':`<button class="text-button" data-action="rename" data-id="${id}">Corrigir nome</button>`}${reviewQueue(id).length?`<button class="text-button" data-action="detail" data-id="${reviewQueue(id)[0].id}">Próximo da fila (${reviewQueue(id).length}) →</button>`:''}</div>${l.archived?`<div class="notice">Oportunidade arquivada. Restaure para editar, produzir ou preparar contato.</div><button class="button" data-action="archive" data-id="${id}">Restaurar oportunidade</button>`:`<div class="detail-grid"><div><section class="detail-section"><div class="detail-section-title"><h3>Pesquisa do comércio</h3><a href="${searchURL}" target="_blank" rel="noopener noreferrer">Pesquisar na web ↗</a></div>${researchFindings(l)}<details class="detail-disclosure" data-section="edit" ${expanded.has('edit')?'open':''}><summary>Editar pesquisa e contato</summary><form data-form="edit" data-id="${id}"><label>Presença digital<select name="website_state" aria-label="Presença digital">${[['unknown','Ainda não verificada'],['not_found','Nenhum site encontrado nas fontes consultadas'],['social_only','Somente redes sociais / plataformas'],['exists','Site próprio encontrado']].map(([v,t])=>`<option value="${v}" ${l.website_state===v?'selected':''}>${t}</option>`).join('')}</select></label><label>Evidência da pesquisa<textarea name="research_evidence" placeholder="Fontes consultadas, links e resultado da verificação">${esc(l.research_evidence||'')}</textarea></label><label>Telefone de contato<input name="phone" value="${esc(l.phone)}" maxlength="30" placeholder="Não implica autorização para contato"></label><label>Notas internas<textarea name="notes">${esc(l.notes)}</textarea></label><button class="button" type="submit">Salvar pesquisa</button><p class="form-error" role="alert"></p></form></details></section><section class="detail-section"><h3>Informações e fontes</h3>${(n=>n?`<button class="button" data-action="confirm-menu" data-id="${id}">Conferi o perfil: confirmar ${n===1?'1 serviço':n+' serviços'} do cardápio</button>`:'')(l.facts.filter(f=>f.field==='services'&&!f.verified&&f.confidence==='cardápio do perfil; conferir').length)}${l.qualification?.corroborated_suggestions?.length?`<button class="button" data-action="confirm-corroborated" data-id="${id}">Conferi: confirmar ${l.qualification.corroborated_suggestions.length===1?'1 sugestão':l.qualification.corroborated_suggestions.length+' sugestões'} com duas fontes</button>`:''}${facts||'<p class="muted">Nenhuma fonte registrada. Confirme nome, endereço e serviço para gerar a prévia.</p>'}<form data-form="fact" data-id="${id}" class="fact-form"><div class="field-pair"><label>Informação<select name="field" aria-label="Informação">${Object.entries(fieldNames).map(([v,t])=>`<option value="${v}">${t}</option>`).join('')}</select></label><label>Valor<input name="value" required maxlength="1000" placeholder="Dado encontrado"></label></div><label>Fonte<input name="source" required minlength="8" maxlength="2000" placeholder="Link ou registro da confirmação do responsável"></label><label class="checkbox-line"><input name="verified" type="checkbox"> Conferi a fonte e confirmei essa informação</label><button class="button" type="submit">Adicionar informação</button><p class="form-error" role="alert"></p></form></section></div><div class="detail-right"><section class="detail-section"><h3>Demonstração do site</h3>${l.blockers.length?`<ul class="blockers">${l.blockers.map(b=>`<li>${esc(b)}</li>`).join('')}</ul>`:'<p class="success-line">✓ Informações essenciais confirmadas.</p>'}${l.preview_current?`<a class="button full" href="/preview/${l.preview.token}" target="_blank" rel="noopener">Abrir demonstração ↗</a><p class="field-help">Válida até ${date(l.preview.expires_at)}. Link privado e sem indexação.${l.preview_opens?` <strong>${esc(opened(l))}.</strong>`:' Ainda não foi aberta por ninguém de fora.'}</p>${l.demo?'':`<a class="text-button" href="/api/flyer/${id}" target="_blank" rel="noopener">Folheto com QR para imprimir ↗</a>`}`:l.preview?'<p class="field-help">A versão anterior expirou ou os dados mudaram.</p>':''}<button class="button ${l.preview_current?'':'primary'} full" data-action="generate" data-id="${id}" ${!l.ready?'disabled':''}>${l.preview_current?'Gerar nova versão':'Gerar demonstração'}</button></section>${visualKit(l,id,expanded.has('visual'))}<details class="detail-section detail-disclosure" data-section="contact" ${expanded.has('contact')?'open':''}><summary>Contato e proposta</summary><h3>Autorização de contato</h3>${contactTag(l)}<p class="field-help">Telefone público não é autorização. Registre a permissão e sua evidência.</p>${l.demo?'<p class="field-help">Contato bloqueado para exemplos fictícios.</p>':`<form data-form="consent" data-id="${id}"><label>Evidência<textarea name="evidence" placeholder="Quando, onde e como o responsável autorizou o contato">${esc(l.consent.evidence)}</textarea></label><label class="checkbox-line"><input name="allowed" type="checkbox" ${l.consent.allowed?'checked':''}> Há autorização para receber a oferta</label><button class="button" type="submit">Salvar autorização</button><p class="field-help">Último registro: ${date(l.consent.at)}</p><p class="form-error" role="alert"></p></form>`}<button class="button full" data-action="message" data-id="${id}" ${!l.contact_allowed||!l.preview_current?'disabled':''}>Preparar mensagem</button><button class="button full" data-action="proposal" data-id="${id}" ${!l.contact_allowed||!l.preview_current||l.proposal?'disabled':''}>${l.proposal?'Proposta já preparada':'Criar proposta em rascunho'}</button><p class="field-help">Nenhuma mensagem ou cobrança será enviada.</p></details><details class="detail-section detail-disclosure" data-section="delivery" ${expanded.has('delivery')?'open':''}><summary>Aprovação e entrega</summary>${l.approval&&l.preview_current?`<p class="success-line">✓ Aprovada por ${esc(l.approval.person)}</p><a class="button full" href="/api/export/${id}" download="site-${id}.zip">Baixar site em ZIP ${icon('arrow')}</a>`:`<form data-form="approve" data-id="${id}"><label>Responsável<input name="person" required placeholder="Quem aprovou a prévia"></label><label>Evidência<textarea name="evidence" required minlength="12" placeholder="Registro da aprovação da versão atual"></textarea></label><button class="button full" type="submit" ${!l.preview_current?'disabled':''}>Registrar aprovação</button><p class="form-error" role="alert"></p></form>`}<p class="field-help">Este ZIP é uma demonstração. A entrega final depende de aprovação e pagamento confirmado no fluxo comercial.</p></details><button class="text-button archive-button" data-action="archive" data-id="${id}">Arquivar oportunidade</button></div></div>`}`, true, 'DETALHES DA OPORTUNIDADE');
}
function newModal() {
  const c = state.settings;
  openModal('Nova oportunidade',`<p class="modal-intro">Comece com o nome e a localização. As fontes serão registradas na próxima etapa.</p><form data-form="new"><label>Nome do comércio<input name="name" required minlength="2" maxlength="160" placeholder="Nome da barbearia" autofocus></label><div class="field-pair"><label>Cidade<input name="city" required maxlength="100" value="${esc(c.city)}"></label><label>Segmento<input name="segment" required maxlength="100" value="${esc(c.segment)}"></label></div><label>Telefone (opcional)<input name="phone" maxlength="30" placeholder="Telefone divulgado pelo comércio"></label><label>Notas<textarea name="notes" placeholder="Onde você encontrou o negócio?"></textarea></label><p class="field-help">O cadastro não autoriza o envio de mensagens.</p><button class="button primary" type="submit">Cadastrar oportunidade</button><p class="form-error" role="alert"></p></form>`);
}
function importModal() {
  openModal('Importar oportunidades',`<p class="modal-intro">Até 200 registros por lote. Duplicados por nome e cidade serão identificados. Importe apenas dados que você pode usar.</p><form data-form="import"><label>Arquivo CSV<input type="file" name="file" accept=".csv,text/csv" required></label><p class="field-help">Coluna obrigatória: <code>name</code>. Opcionais: <code>city, segment, phone, notes</code>. Use vírgulas como separador.</p><pre>name,city,segment,phone,notes
Nome do comércio,Osasco,Barbearias,,Fonte da oportunidade</pre><button class="button primary" type="submit">Importar arquivo</button><p class="form-error" role="alert"></p></form>`);
}
document.addEventListener('click', async event => {
  const button = event.target.closest('[data-action]');
  if (!button || button.disabled) return;
  const {action,id,stage,page} = button.dataset;
  try {
    if (action.startsWith('search-')) {await handleSearchAction(button); return;}
    if (action==='close') return $('#modal').close();
    if (action==='new') return newModal();
    if (action==='import') return importModal();
    if (action==='detail') {await loadLead(id); return detail(id);}
    if (action==='visual-use-palette') {
      const lead=leadById(id);
      const suggestion=lead?.visual?.palette_suggestion||lead?.visual?.assets?.find(item=>item.id===button.dataset.asset)?.palette_suggestion;
      if (!suggestion) return;
      const colors=suggestion.colors||suggestion;
      const form=$('#modal form[data-form="visual"]');
      for (const name of ['background','text','accent','panel']) {
        if (/^#[0-9a-f]{6}$/i.test(colors[name]||'')) form.elements[name].value=colors[name];
      }
      form.elements.confirmed.checked=false;
      notify('Sugestão aplicada. Confira as cores e confirme a paleta ao salvar.');
      return;
    }
    if (action==='navigate') {location.hash=page; return;}
    if (action==='stage') {filter=stage; location.hash='leads'; if(current==='leads') render(); return;}
    if (action==='filter') {filter=stage; render(); return;}
    button.disabled = true;
    if (action==='copy') {await navigator.clipboard.writeText($('#message-draft').value); notify('Texto copiado. Nenhuma mensagem enviada.'); button.disabled=false; return;}
    if (action==='demo') {await api('/api/demo',{}); await refresh(); notify('Exemplos fictícios carregados. Nenhum contato será feito.'); return;}
    if (action==='bulk-archive') {
      const reason=askReason(); if(reason===null){button.disabled=false;return;}
      const done=await api('/api/bulk/archive',{ids:[...selected],reason}); selected.clear(); await refresh();
      notify(`${done.archived} oportunidades arquivadas.`); return;
    }
    const l = leadById(id);
    const payload = {revision:l.revision};
    let saved;
    if (action==='generate') saved = await api(`/api/leads/${id}/preview`,payload);
    if (action==='confirm-fact') saved = await api(`/api/leads/${id}/confirm-fact`,{...payload,fact_id:button.dataset.fact});
    if (action==='confirm-corroborated') saved = await api(`/api/leads/${id}/confirm-corroborated`,payload);
    if (action==='visual-remove') {
      await api(`/api/leads/${id}/visual-remove`,{...payload,asset_id:button.dataset.asset});
      await refresh(); detail(id); notify('Imagem removida dos candidatos. Arquivos associados a pedidos existentes foram preservados.'); return;
    }
    if (action==='site-check') saved = await api(`/api/leads/${id}/edit`,{...payload,website_state:button.dataset.state,research_evidence:`Conferência do operador em ${new Date().toLocaleDateString('pt-BR')}`});
    if (action==='rename') {const name=prompt('Nome correto do comércio',l.name); if(!name||name===l.name){button.disabled=false;return;} saved = await api(`/api/leads/${id}/rename`,{...payload,name});}
    if (action==='confirm-menu') saved = await api(`/api/leads/${id}/confirm-menu`,payload);
    if (action==='remove-fact') saved = await api(`/api/leads/${id}/remove-fact`,{...payload,fact_id:button.dataset.fact});
    if (action==='archive') {const reason=l.archived?'':askReason(); if(reason===null){button.disabled=false;return;} saved = await api(`/api/leads/${id}/archive`,{...payload,reason});}
    if (action==='proposal') saved = await api(`/api/leads/${id}/proposal`,payload);
    if (action==='message') {
      const result = await api(`/api/leads/${id}/message`,payload);
      const link = `${state.commerce?.config.public_base || location.origin}/preview/${l.preview.token}`;
      openModal('Mensagem em rascunho',`<p class="modal-intro">Texto preparado para revisão. WhatsApp não conectado; nenhum envio foi realizado.</p><label>Mensagem<textarea id="message-draft" class="message-draft" readonly>${esc(result.message.replace('[link da demonstração]',link))}</textarea></label><button class="button primary" data-action="copy">Copiar texto</button>`); return;
    }
    if (saved?.id && ['confirm-fact','confirm-corroborated','confirm-menu','remove-fact','site-check','rename'].includes(action)) applyLead(saved); else await refresh();
    if ($('#modal').open) detail(id);
    notify({generate:'Demonstração gerada.', 'confirm-fact':'Informação confirmada.', rename:'Nome corrigido. Confirme o nome com uma fonte.', 'confirm-menu':'Serviços do perfil confirmados.', 'site-check':'Conferência registrada. Ela mede o acerto da pesquisa.', 'confirm-corroborated':'Sugestões com duas fontes confirmadas.', 'remove-fact':'Fonte removida. A versão anterior precisa ser atualizada.',archive:'Situação da oportunidade atualizada.',proposal:'Proposta preparada. Nenhuma cobrança realizada.'}[action]||'Salvo.');
  } catch(error) {notify(error.message,true); button.disabled=false;}
});
document.addEventListener('submit',async event=>{
  const form = event.target.closest('[data-form]'); if(!form)return;
  event.preventDefault(); const kind=form.dataset.form, id=form.dataset.id;
  const button=$('[type="submit"]',form), errorBox=$('.form-error',form); errorBox.textContent=''; button.disabled=true;
  try {
    const fd=new FormData(form), payload=Object.fromEntries(fd);
    let result;
    if(kind==='settings') {payload.auto_preview=fd.has('auto_preview'); await api('/api/settings',payload); await refresh(); notify('Configurações salvas.');}
    else if(kind==='visual-upload') {
      const file=fd.get('file');
      if (!(file instanceof File) || !file.size) throw new Error('Escolha uma imagem para enviar.');
      if (file.size>3*1024*1024) throw new Error('A imagem deve ter até 3 MB.');
      if (!['image/jpeg','image/png','image/webp'].includes(file.type)) throw new Error('Use uma imagem JPEG, PNG ou WebP.');
      const upload={revision:leadById(id).revision,file:await fileBase64(file),kind:fd.get('kind'),alt:fd.get('alt'),
        identity_confirmed:fd.has('identity_confirmed'),identity_evidence:fd.get('identity_evidence'),
        permission_confirmed:fd.has('permission_confirmed'),permission_evidence:fd.get('permission_evidence')};
      if (fd.get('source_url')) upload.source_url=fd.get('source_url');
      await api(`/api/leads/${id}/visual-upload`,upload); await refresh(); detail(id); notify('Imagem adicionada. A aprovação atual foi preservada.');
    }
    else if(kind==='visual') {
      const previousVersion=leadById(id).content_version;
      const selection={logo:fd.get('logo')||'',cover:fd.get('cover')||'',gallery:fd.getAll('gallery')};
      const palette={background:fd.get('background'),text:fd.get('text'),accent:fd.get('accent'),panel:fd.get('panel'),confirmed:fd.has('confirmed')};
      await api(`/api/leads/${id}/visual`,{revision:leadById(id).revision,selection,palette});
      await refresh(); detail(id);
      notify(leadById(id).content_version!==previousVersion?'Identidade visual salva. A aprovação anterior precisa ser refeita.':'Identidade visual salva.');
    }
    else if(kind==='import') {
      const file=fd.get('file'); if(file.size>1000000)throw new Error('Arquivo acima do limite de 1 MB.');
      result=await api('/api/import',{csv:await file.text()}); await refresh();
      openModal('Importação concluída',`<div class="import-result"><strong>${result.added}</strong><p>oportunidades cadastradas</p></div>${result.rejected.length?`<h3>Linhas não importadas</h3><ul class="blockers">${result.rejected.map(r=>`<li>Linha ${r.line}: ${esc(r.reason)}</li>`).join('')}</ul>`:'<p class="success-line">✓ Todas as linhas foram processadas.</p>'}<button class="button primary" data-action="close">Concluir</button>`);
    } else if(kind==='new') {result=await api('/api/leads',payload); await refresh(); await loadLead(result.id); detail(result.id); notify('Oportunidade cadastrada.');}
    else {payload.revision=leadById(id).revision; if(kind==='fact')payload.verified=fd.has('verified'); if(kind==='consent')payload.allowed=fd.has('allowed'); const saved=await api(`/api/leads/${id}/${kind}`,payload); if(saved?.id&&(kind==='fact'||kind==='edit'||kind==='call'))applyLead(saved); else await refresh(); if(kind!=='call')detail(id); notify('Registro salvo.');}
  } catch(error) {errorBox.textContent=error.message;}
  finally {button.disabled=false;}
});
document.addEventListener('change', event=>{
  if (event.target.id==='district') {district=event.target.value; render();}
  if (event.target.dataset.select) {
    event.target.checked ? selected.add(event.target.dataset.select) : selected.delete(event.target.dataset.select);
    const bar=$('#bulk-archive'); bar.disabled=!selected.size; bar.textContent=`Arquivar selecionadas (${selected.size})`;
  }
});
document.addEventListener('input', event=>{
  if(event.target.id==='search') {const position=event.target.selectionStart; query=event.target.value; render(); $('#search').focus(); $('#search').setSelectionRange(position,position);}
});
window.addEventListener('hashchange',()=>{render(); if(stale || (location.hash.startsWith('#discover') && !state.search_jobs)) refresh().catch(error=>notify(error.message,true));});
window.addEventListener('DOMContentLoaded',()=>{refresh().catch(error=>{$('#content').innerHTML=`<section class="panel empty"><h1>Não foi possível carregar a operação.</h1><p>${esc(error.message)}</p><p>Confira se o servidor local está em execução e recarregue a página.</p></section>`;});});
