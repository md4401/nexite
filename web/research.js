let searchJob = null, searchTimer = null, completedRefresh = '';
const sourceLabels = {web:'Internet',instagram:'Instagram',facebook:'Facebook',maps:'Google Maps'};
const jobLabels = {queued:'Na fila',running:'Pesquisando',completed:'Concluída',empty:'Sem resultados',failed:'Falhou',cancelled:'Cancelada',interrupted:'Interrompida'};

function safeResearchURL(value) {
  try { const url=new URL(value);return ['http:','https:'].includes(url.protocol)&&!url.username&&!url.password?url.href:''; }
  catch { return ''; }
}
function extendedFindings(info) {
  const labels={email:'E-mail',whatsapp:'Link do WhatsApp',booking:'Agendamento',price:'Preço publicado',image:'Referência de imagem',website:'Site vinculado'};
  const fields={address:'Endereço',phone:'Telefone',hours:'Horários',services:'Serviços',name:'Nome'};
  const evidence=info.evidence||{}, details=info.details||[], notes=info.page_notes||[], coverage=info.coverage;
  if(!details.length&&!notes.length&&!evidence.agreement?.length&&!evidence.conflicts?.length&&!coverage)return '';
  return `<details class="result-sources"><summary>Dados encontrados e conferência</summary><p class="field-help">${info.pages_read||0} páginas lidas. Concordâncias entre domínios ajudam a conferir, mas não confirmam os dados. Imagens são referências para revisão de uso.</p>${coverage?`<p class="field-help"><strong>${coverage.found.length}/10 tipos de informação encontrados · ${coverage.domains} domínios</strong><br>Encontrados: ${esc(coverage.found.join(', ')||'nenhum')}.<br>Não localizados: ${esc(coverage.missing.join(', ')||'nenhum')}.</p><details><summary>Consultas realizadas (${coverage.site_checks.length})</summary>${coverage.site_checks.map(check=>`<p class="field-help"><strong>${check.status==='completed'?'Consultada':'Indisponível'}</strong> · ${esc(check.query)} · página ${check.page} · ${check.results} retornos${check.warning?`<br>${esc(check.warning)}`:""}</p>`).join('')}</details>`:''}${(evidence.agreement||[]).map(e=>`<p class="field-help"><strong>${esc(fields[e.field]||e.field)}:</strong> ${esc(e.value)} · aparece em ${e.count} domínios</p>`).join('')}${(evidence.conflicts||[]).map(e=>`<p class="field-help"><strong>Possível divergência de ${esc(fields[e.field]||e.field)}:</strong> ${e.values.map(esc).join(' / ')}</p>`).join('')}${details.map(d=>`<a class="research-source" href="${esc(safeResearchURL(d.source))}" target="_blank" rel="noopener noreferrer"><span>${esc(labels[d.kind]||d.kind)}</span><strong>${esc(d.value)}</strong><small>Ver fonte · dado a conferir</small></a>`).join('')}${notes.map(n=>`<p class="field-help">${esc(n.reason)} <a href="${esc(safeResearchURL(n.url))}" target="_blank" rel="noopener noreferrer">Ver referência ↗</a></p>`).join('')}</details>`;
}

function discoveryPage() {
  const cfg=state.settings, available=state.search?.available, history=state.search_jobs||[];
  if(!searchJob&&history.length)setTimeout(()=>selectSearchJob(history[0].id),0);
  if(searchJob&&['queued','running'].includes(searchJob.status))startSearchPolling();
  return `${heading('','Buscar negócios','Escolha onde procurar. A pesquisa reúne informações para você conferir.')}
  <section class="panel research-form"><div class="panel-title"><h2>Onde vamos procurar?</h2><span class="tag">${available?'Busca disponível':'Busca indisponível'}</span></div>
    <form data-search-form>
      <div class="field-pair"><label>Cidade<input name="city" required maxlength="100" value="${esc(cfg.city)}"></label><label>Segmento<input name="segment" required maxlength="100" value="${esc(cfg.segment)}"></label></div>
      <div class="field-pair"><label>Bairro (opcional)<input name="neighborhood" maxlength="100" placeholder="Ex.: Centro"></label><label>Negócios por lote<select name="limit" aria-label="Negócios por lote">${[3,6,12,25,50,100].map(n=>`<option ${n===6?'selected':''}>${n}</option>`).join('')}</select></label></div>
      <p class="search-filter">${icon('check')} Filtro ativo: apenas comércios sem site próprio encontrado.</p>
      <details class="search-options"><summary>Ampliar a pesquisa</summary>
        <label>Bairros adicionais<textarea name="neighborhoods" maxlength="800" placeholder="Até 8 bairros, separados por vírgula"></textarea></label>
        <div class="field-pair"><label>Páginas por negócio<input name="page_limit" type="number" min="1" max="16" value="12" required></label><label>Páginas de resultados<input name="search_pages" type="number" min="1" max="3" value="2" required></label></div>
        <label>Orçamento de consultas<input name="max_queries" type="number" min="10" max="500" value="500" required></label>
        <fieldset class="source-options"><legend>Fontes da pesquisa</legend>${Object.entries(sourceLabels).map(([value,label])=>`<label><input type="checkbox" name="sources" value="${value}" checked ${value==='web'?'disabled':''}><span>${label}<small>${value==='web'?'Obrigatória para verificar site próprio':value==='maps'?(state.search?.maps_api?'Places API e referências públicas':'Referências públicas indexadas'):'Perfis públicos indexados'}</small></span></label>`).join('')}</fieldset>
        <label class="checkbox-line"><input type="checkbox" name="auto_import" checked> Adicionar os resultados ao painel automaticamente</label>
        <p class="field-help">Mais páginas aumentam o tempo de pesquisa. Informações encontradas entram como sugestões pendentes.</p>
      </details>
      <button class="button primary" type="submit" ${!available?'disabled':''}>${icon('search')} Iniciar busca automática</button><p class="field-help search-duration">A pesquisa pode levar alguns minutos. Você pode acompanhar e cancelar abaixo.</p><p class="form-error" role="alert"></p>
    </form>
  </section>
  <section id="search-job-area">${searchJob?renderSearchJob(searchJob):''}</section>
  <details class="panel quiet-details search-help"><summary>Sobre a busca e conexão com Google Maps</summary><div class="disclosure-body"><p>A busca pesquisa sites, contatos, serviços, preços, horários e agendamento na internet. Instagram, Facebook e referências do Maps são pesquisados por conteúdo público indexado, sem acesso a contas privadas.</p><p>Negócios com possível site ou checagem incompleta ficam fora da lista de oportunidades. Confira a identidade e os dados antes de usar.</p><h3>Google Maps direto</h3>${state.search?.maps_api?`<p>Chave configurada para consulta direta à Places API.</p><button class="text-button" data-action="search-disconnect-maps">Remover chave desta sessão</button>`:`<p>A busca pública funciona sem chave. A consulta direta à Places API requer uma chave do Google.</p><form data-maps-form><label>Chave da Places API<input name="key" type="password" required minlength="20" maxlength="200" autocomplete="off"></label><button class="button" type="submit">Conectar Google Maps</button><p class="field-help">A chave fica na memória do servidor até reiniciar.</p><p class="form-error" role="alert"></p></form>`}</div></details>
  ${history.length?`<details class="panel quiet-details search-history"><summary>Histórico de pesquisas (${history.length})</summary>${history.map(j=>`<button data-action="search-select" data-id="${j.id}" class="history-row"><div><strong>${esc(j.segment)} · ${esc(j.city)}${j.neighborhood?' · '+esc(j.neighborhood):''}</strong><small>${date(j.created_at)} · ${j.eligible_count||0} sem site identificado · ${j.result_count} pesquisados</small></div><span class="tag ${j.status==='completed'?'ready':''}">${jobLabels[j.status]||esc(j.status)}</span>${icon('arrow')}</button>`).join('')}</details>`:''}`;
}

function renderSearchJob(job) {
  const running = ['queued','running'].includes(job.status);
  const eligible=job.results.map((result,index)=>({result,index})).filter(({result})=>result.site_filter?.eligible);
  const excluded=job.results.filter(result=>!result.site_filter?.eligible);
  return `<section class="panel search-progress" data-job-id="${job.id}"><div class="panel-title"><div><h2>${esc(job.phase)}</h2><p>${esc(job.segment)} · ${esc(job.city)} · ${job.queries} consultas · ${job.pages_read||0} páginas lidas · ${job.retries||0} novas tentativas</p></div><div class="button-row"><span class="tag ${job.status==='completed'?'ready':''}">${jobLabels[job.status]||esc(job.status)}</span>${running?`<button class="text-button" data-action="search-cancel" data-id="${job.id}">Cancelar busca</button>`:['failed','cancelled','interrupted'].includes(job.status)?`<button class="text-button" data-action="search-resume" data-id="${job.id}">Retomar pesquisa</button>`:''}</div></div><div class="progress-track" role="progressbar" aria-label="Progresso da pesquisa" aria-valuenow="${job.progress}" aria-valuemin="0" aria-valuemax="100"><span style="width:${job.progress}%"></span></div><div class="search-counts"><span><b>${eligible.length}</b> sem site identificado</span><span><b>${job.results.length}</b> negócios pesquisados</span><span><b>${job.added}</b> novos cadastros</span><span><b>${job.updated}</b> cadastros atualizados</span><span>${running?'Consultando fontes públicas…':'Sugestões prontas para conferência'}</span></div>${job.warnings.length?`<details class="search-warnings"><summary>${job.warnings.length} observações da pesquisa</summary><p class="field-help">Internet, Instagram, Facebook e referências do Maps usam a mesma busca pública. Uma falha nessa busca pode afetar várias fontes. Resultados parciais são preservados; consultas indisponíveis não comprovam ausência de site.</p><ul>${job.warnings.map(w=>`<li>${esc(w.replace(/DDGSException/g,'provedor de busca indisponível'))}</li>`).join('')}</ul></details>`:''}</section>
  <div class="research-results">${eligible.map(({result,index})=>`<article class="panel research-result"><div class="result-heading"><span class="avatar">${esc(result.name.slice(0,2).toUpperCase())}</span><div><h3>${esc(result.name)}</h3><p>${esc(job.city)} · ${esc(job.segment)}</p></div></div><p class="assessment">${icon('previews')}${esc(result.assessment_label)}</p><div class="result-source-tags">${[...new Set(result.sources.map(s=>s.source))].map(s=>`<span class="tag">${sourceLabels[s]}</span>`).join('')}<a href="${esc(result.maps_url)}" target="_blank" rel="noopener noreferrer">Ver no Google Maps ↗</a></div><p class="field-help">${result.facts.length} sugestões de informações. Confira a identidade e a unidade do negócio.</p>${extendedFindings(result)}<details class="result-sources"><summary>Ver fontes encontradas (${result.sources.length})</summary>${result.sources.map(s=>`<a class="research-source" href="${esc(s.url)}" target="_blank" rel="noopener noreferrer"><span>${sourceLabels[s.source]}</span><strong>${esc(s.title)}</strong><small>${esc(s.snippet || s.url)}</small></a>`).join('')}</details><div class="result-actions">${result.lead_id?`<button class="button" data-action="detail" data-id="${result.lead_id}">Conferir no painel ${icon('arrow')}</button>`:`<button class="button" data-action="search-import" data-id="${job.id}" data-index="${index}" ${running?'disabled':''}>Adicionar oportunidade</button>`}<span class="tag research">Dados a conferir</span></div></article>`).join('')}</div>${!running&&!eligible.length?'<div class="panel empty"><h2>Nenhum comércio sem site identificado neste lote.</h2><p>Possíveis sites e verificações incompletas não entram na lista. Tente outra região ou pesquise novamente.</p></div>':''}${excluded.length?`<details class="panel search-warnings"><summary>Fora do filtro (${excluded.length})</summary><ul>${excluded.map(result=>`<li><strong>${esc(result.name)}</strong> · ${esc(result.site_filter?.reason||'Verificação incompleta; pesquisar novamente.')}${extendedFindings(result)}</li>`).join('')}</ul></details>`:''}`;
}

function researchFindings(lead) {
  const info=lead.discovery;
  if (!info) return `<button class="button full" data-action="search-lead" data-id="${lead.id}" ${lead.demo?'disabled':''}>${icon('search')} Pesquisar negócio automaticamente</button>`;
  return `<div class="lead-research"><strong>Pesquisa automática · ${date(info.at)}</strong><p>${esc(info.label)}</p><p class="field-help">Identidade e unidade a conferir. Sugestões não alteram suas informações confirmadas.</p><div class="button-row"><a href="${esc(info.maps_url)}" target="_blank" rel="noopener noreferrer">Abrir Google Maps ↗</a><button class="text-button" data-action="search-lead" data-id="${lead.id}">Pesquisar novamente</button></div>${extendedFindings(info)}${info.place_id&&state.search?.maps_api?`<button class="button" data-action="search-place" data-id="${lead.id}">Consultar detalhes no Google Maps</button>`:''}<details><summary>Fontes encontradas (${(lead.research_sources||[]).length})</summary>${(lead.research_sources||[]).map(s=>`<a class="research-source" href="${esc(s.url)}" target="_blank" rel="noopener noreferrer"><span>${sourceLabels[s.source]}</span><strong>${esc(s.title)}</strong><small>${esc(s.snippet||s.url)}</small></a>`).join('')}</details></div>`;
}

function startSearchPolling() {
  if (searchTimer) return;
  searchTimer=setInterval(async()=>{
    if(current!=='discover'||!searchJob||!['running','queued'].includes(searchJob.status)){clearInterval(searchTimer);searchTimer=null;return;}
    try {await selectSearchJob(searchJob.id,false);} catch(error){notify(error.message,true);clearInterval(searchTimer);searchTimer=null;}
  },2000);
}
async function selectSearchJob(id, updateHistory=true) {
  const job=await api(`/api/discovery/jobs/${id}`);
  searchJob=job;
  const area=$('#search-job-area');
  if(area) area.innerHTML=renderSearchJob(job);
  if(['running','queued'].includes(job.status)) startSearchPolling();
  else if(completedRefresh!==job.id+job.status){
    completedRefresh=job.id+job.status;
    state=await api('/api/state');
    if(current==='discover')render();
  }
}

async function handleSearchAction(button) {
  const action=button.dataset.action;
  if(action==='search-new'){location.hash='discover';return;}
  button.disabled=true;
  try{
    if(action==='search-disconnect-maps'){await api('/api/discovery/maps-key',{key:''});await refresh();notify('Chave do Maps removida desta sessão.');}
    if(action==='search-resume'){searchJob=await api('/api/discovery/resume',{job_id:button.dataset.id});await refresh();startSearchPolling();notify('Retomada adicionada à fila.');}
    if(action==='search-place'){
      const place=await api('/api/discovery/place',{place_id:leadById(button.dataset.id).discovery.place_id});
      const rows=[['Endereço',place.formattedAddress],['Telefone',place.nationalPhoneNumber],['Horários',(place.regularOpeningHours?.weekdayDescriptions||[]).join(' · ')],['Avaliação',place.rating?`${place.rating} (${place.userRatingCount||0} avaliações)`:null]];
      const site=safeResearchURL(place.websiteUri),maps=safeResearchURL(place.googleMapsUri);
      openModal(esc(place.displayName?.text||'Google Maps'),`<p class="field-help">Consulta atual ao Google Maps. Confira a unidade. Estes dados não são copiados para o cadastro. Esta consulta pode ser cobrada pela Google.</p>${rows.filter(r=>r[1]).map(([label,value])=>`<p><strong>${label}</strong><br>${esc(value)}</p>`).join('')}${site?`<p><a href="${esc(site)}" target="_blank" rel="noopener noreferrer">Site informado ↗</a></p>`:''}${maps?`<p><a href="${esc(maps)}" target="_blank" rel="noopener noreferrer">Google Maps ↗</a></p>`:''}`);
    }
    if(action==='search-select')await selectSearchJob(button.dataset.id);
    if(action==='search-cancel'){
      await api('/api/discovery/cancel',{job_id:button.dataset.id});
      await selectSearchJob(button.dataset.id);notify('Pesquisa cancelada. Os resultados já cadastrados foram mantidos.');
    }
    if(action==='search-import'){
      await api('/api/discovery/import',{job_id:button.dataset.id,index:Number(button.dataset.index)});
      await refresh();await selectSearchJob(button.dataset.id);notify('Oportunidade adicionada com informações pendentes.');
    }
    if(action==='search-lead'){
      const lead=leadById(button.dataset.id);
      searchJob=await api('/api/discovery/start',{city:lead.city,segment:lead.segment,lead_id:lead.id,limit:1,sources:Object.keys(sourceLabels),auto_import:true});
      $('#modal').close();location.hash='discover';await refresh();startSearchPolling();notify('Pesquisa do negócio iniciada.');
    }
  }catch(error){notify(error.message,true);}finally{button.disabled=false;}
}
document.addEventListener('submit',async event=>{
  const form=event.target.closest('[data-search-form]');if(!form)return;
  event.preventDefault();const button=$('[type=submit]',form),err=$('.form-error',form);button.disabled=true;err.textContent='';
  try{
    const fd=new FormData(form);
    searchJob=await api('/api/discovery/start',{...Object.fromEntries(fd),sources:fd.getAll('sources'),auto_import:fd.has('auto_import'),limit:Number(fd.get('limit'))});
    await refresh();startSearchPolling();notify('Pesquisa adicionada à fila. Acompanhe os resultados abaixo.');
  }catch(error){err.textContent=error.message;}finally{button.disabled=false;}
});

 document.addEventListener('submit',async event=>{
   const form=event.target.closest('[data-maps-form]');if(!form)return;
   event.preventDefault();const button=$('[type=submit]',form),err=$('.form-error',form);button.disabled=true;err.textContent='';
   try{const fd=new FormData(form);await api('/api/discovery/maps-key',{key:fd.get('key')});form.reset();await refresh();notify('Chave configurada. A conexão será verificada na próxima pesquisa.');}
   catch(error){err.textContent=error.message;}finally{button.disabled=false;}
 });
