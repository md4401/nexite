let searchJob = null, searchTimer = null, searchStatusJobId = '', searchStatusFilter = 'all';
const sourceLabels = {web:'Internet',instagram:'Instagram',facebook:'Facebook',maps:'Google Maps'};
const jobLabels = {queued:'Na fila',running:'Pesquisando',completed:'Concluída',empty:'Sem resultados',failed:'Falhou',cancelled:'Cancelada',interrupted:'Interrompida'};
const siteVerdictLabels = {with_site:'Site próprio identificado',possible_site:'Possível site próprio',no_site_found:'Nenhum site identificado',unresolved:'Inconclusivo'};
const stageLabels = {discovery:'Descoberta',identity:'Identidade',site:'Verificação de site',read:'Leitura das fontes',enrichment:'Complemento',enrich:'Complemento',complete:'Concluída',done:'Concluída',supported:'Identidade compatível',ambiguous:'Unidade ambígua',insufficient:'Evidência insuficiente'};
const confidenceLabels = {high:'Alta',medium:'Média',low:'Baixa',alta:'Alta',media:'Média',média:'Média',baixa:'Baixa'};

function siteVerdict(result) {
  const status=result.workflow_version===2&&result.site_filter?.status?result.site_filter.status:result.site_verdict?.status;
  if(siteVerdictLabels[status])return {status,label:siteVerdictLabels[status],reason:result.site_filter?.reason||result.site_verdict?.reason||''};
  const legacy=result.site_filter?.status||result.website_assessment;
  if(legacy==='possible_site'||legacy==='possible')return {status:'possible_site',label:siteVerdictLabels.possible_site,reason:result.site_filter?.reason||result.assessment_label||''};
  if(legacy==='no_site_found'||(legacy==='not_found'||legacy==='social_only')&&result.website_check_complete)return {status:'no_site_found',label:siteVerdictLabels.no_site_found,reason:result.site_filter?.reason||result.assessment_label||''};
  if(legacy==='unresolved')return {status:'unresolved',label:siteVerdictLabels.unresolved,reason:result.site_filter?.reason||result.assessment_label||''};
  if(legacy==='with_site')return {status:'with_site',label:'Site próprio identificado ou possível (pesquisa antiga)',reason:result.site_filter?.reason||''};
  if(result.website_candidates?.length)return {status:'possible_site',label:siteVerdictLabels.possible_site,reason:result.assessment_label||''};
  return {status:'unresolved',label:siteVerdictLabels.unresolved,reason:result.assessment_label||'A pesquisa antiga não registrou uma classificação detalhada.'};
}
function confidenceLabel(value) { return confidenceLabels[String(value||'').trim().toLowerCase()]||''; }
function stageLabel(value) { const key=String(value||'').trim();return stageLabels[key.toLowerCase()]||key.replace(/[_-]+/g,' '); }
function candidateNextAction(result, verdict) {
  return result.quality?.next_action||result.site_verdict?.reason||result.identity?.reason||verdict.reason||
    (verdict.status==='no_site_found'?'Confira identidade e dados antes de preparar uma proposta.':'Revise a identidade e a evidência de site antes de avançar.');
}
function sourceAccessLabel(source) {
  const access=({read:'Página lida',indexed:'Referência indexada',unavailable:'Indisponível'})[source.access]||'';
  return source.read_status==='unavailable'&&source.access!=='read'?`${access||'Referência'} · leitura indisponível`:access;
}
function renderSource(source) {
  const href=safeResearchURL(source.url), access=sourceAccessLabel(source), at=source.at?date(source.at):'';
  const meta=[access,at].filter(Boolean).join(' · ')||'Registro anterior sem estado de acesso';
  return `<a class="research-source" ${href?`href="${esc(href)}" target="_blank" rel="noopener noreferrer"`:''}><span>${esc(sourceLabels[source.source]||source.source||'Fonte')} · ${esc(meta)}</span><strong>${esc(source.title||source.url||'Fonte sem título')}</strong><small>${esc(source.snippet||source.url||'')}</small></a>`;
}
function renderCandidateEvidence(result) {
  const verdict=result.site_verdict||{}, evidence=Array.isArray(verdict.evidence)?verdict.evidence:verdict.evidence?[verdict.evidence]:[];
  if(!evidence.length&&!result.identity?.reason)return '';
  return `<details><summary>Ver evidências de identidade e site</summary>${result.identity?.reason?`<p class="field-help"><strong>Identidade:</strong> ${esc(result.identity.reason)}</p>`:''}${evidence.map(item=>{
    if(typeof item==='string')return `<p class="field-help">${esc(item)}</p>`;
    const href=safeResearchURL(item?.url), text=item?.reason||item?.title||item?.value||item?.source||'';
    return `<p class="field-help">${esc(text)}${href?` · <a href="${esc(href)}" target="_blank" rel="noopener noreferrer">Abrir evidência ↗</a>`:''}</p>`;
  }).join('')}</details>`;
}
function renderResearchMetrics(metrics) {
  if(!metrics||typeof metrics!=='object')return '';
  const stages=metrics.stages&&typeof metrics.stages==='object'?Object.entries(metrics.stages):[];
  const summary=[Number.isFinite(metrics.queries_avoided)?`${metrics.queries_avoided} consultas evitadas`:null,
    Number.isFinite(metrics.reused_candidates)?`${metrics.reused_candidates} candidatos reaproveitados`:null].filter(Boolean);
  if(!summary.length&&!stages.length)return '';
  const details=stages.map(([name,value])=>{
    if(!value||typeof value!=='object')return `<li><strong>${esc(stageLabel(name))}:</strong> ${esc(value)}</li>`;
    const fields=[['queries','consultas'],['pages_read','páginas'],['candidates','candidatos'],['reused','reaproveitados'],['unavailable','indisponíveis']]
      .filter(([key])=>Number.isFinite(value[key])).map(([key,label])=>`${value[key]} ${label}`);
    if(value.status)fields.push(String(value.status));
    if(Number.isFinite(value.seconds))fields.push(`${value.seconds.toFixed(1)} s em consultas`);
    return `<li><strong>${esc(stageLabel(name))}:</strong> ${esc(fields.join(' · ')||'registrada')}</li>`;
  }).join('');
  return `<details class="result-sources"><summary>Detalhes da pesquisa</summary>${summary.length?`<p class="field-help">${esc(summary.join(' · '))}</p>`:''}${details?`<ul>${details}</ul>`:''}</details>`;
}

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

function researchFunnel(f) {
  if(!f||!f.researched)return '';
  const tick=state.commerce?.config?.last_tick_at, hours=tick?(Date.now()-new Date(tick))/36e5:null;
  const worker=state.integrations?.hosting?`<p class="${hours===null||hours>8?'notice':'field-help'}">${hours===null?'O ciclo automático ainda não registrou nenhuma execução.':`Último ciclo automático: ${date(tick)}.${hours>8?' Mais de 8 horas sem execução: confira os agendamentos; buscas com o painel fechado ficam paradas.':''}`}</p>`:'';
  const effort=Number.isInteger(f.queries)?`<p class="field-help">Nas últimas pesquisas: ${f.queries} consultas, ${f.pages} páginas lidas, ${f.refused} leituras recusadas ou falhas.</p>`:'';
  const steps=[['pesquisados',f.researched],['identidade conferida',f.identity],['sem site',f.eligible],['importados',f.imported],['com dado confirmado',f.confirmed],['com prévia',f.preview]];
  const left=Number.isInteger(f.registry_left)?`<p class="field-help">${f.registry_left===0?'O cadastro oficial desta cidade e segmento se esgotou; os próximos lotes usam listagens e busca por palavras.':`Restam ${f.registry_left} negócios do cadastro oficial para pesquisar.`}${(m=>{if(!m)return '';const [y,mo]=m.split('-').map(Number),now=new Date(),age=(now.getFullYear()-y)*12+now.getMonth()+1-mo;return ` Extrato da base de ${esc(m)}${age>2?' — com mais de dois meses; rode o workflow de extrato para atualizar':''}.`;})(f.registry_month)}</p>`:'';
  const review=f.review_waiting>f.review_limit?`<p class="notice">Pesquisa agendada em pausa: ${f.review_waiting} cadastros aguardam a sua conferência de presença digital (o limite é ${f.review_limit}). Confira ou arquive em <a href="#leads">Oportunidades → Conferir fila</a>.</p>`:'';
  const exhausted=f.sources_exhausted?'<p class="notice">Fontes de partida esgotadas para esta cidade e segmento. A pesquisa agendada volta a tentar em 7 dias; para continuar antes, mude a cidade nas configurações.</p>':'';
  return `<section class="panel"><div class="panel-title"><h2>Funil das últimas pesquisas</h2></div><div class="disclosure-body"><p>${steps.map(([label,n])=>`<strong>${n}</strong> ${label}`).join(' → ')}</p>${f.reviewed?`<p class="field-help">Presença digital conferida por você em ${f.reviewed} cadastros pesquisados; ${f.had_site} já tinham site (erro da pesquisa).</p>`:''}${f.researched>=10&&!f.imported?'<p class="notice">Nenhum negócio importado nas últimas pesquisas. Confira as fontes e a regra de identidade.</p>':''}${effort}${left}${review}${exhausted}${worker}</div></section>`;
}

function discoveryPage() {
  const cfg=state.settings, available=state.search?.available, history=state.search_jobs||[];
  if(!searchJob&&history.length)setTimeout(()=>selectSearchJob(history[0].id),0);
  if(searchJob&&['queued','running'].includes(searchJob.status))startSearchPolling();
  return `${heading('','Buscar negócios','Escolha onde procurar. A pesquisa reúne informações para você conferir.')}
  <section class="panel research-form"><div class="panel-title"><h2>Onde vamos procurar?</h2><span class="tag">${available?'Busca disponível':'Busca indisponível'}</span></div>
    <form data-search-form>
      <div class="field-pair"><label>Cidade<input name="city" required maxlength="100" value="${esc(cfg.city)}"></label><label>Segmento<input name="segment" required maxlength="100" value="${esc(cfg.segment)}"></label></div>
      <div class="field-pair"><label>Bairro (opcional)<input name="neighborhood" maxlength="100" placeholder="Ex.: Centro"></label><label>Negócios por lote<select name="limit" aria-label="Negócios por lote">${[3,5,6,12,25,50,100].map(n=>`<option ${n===5?'selected':''}>${n}</option>`).join('')}</select></label></div>
      <p class="search-filter">${icon('check')} Filtro ativo: apenas comércios sem site próprio encontrado.</p>
      <details class="search-options"><summary>Ampliar a pesquisa</summary>
        <label>Bairros adicionais<textarea name="neighborhoods" maxlength="800" placeholder="Até 8 bairros, separados por vírgula"></textarea></label>
        <div class="field-pair"><label>Páginas por negócio<input name="page_limit" type="number" min="1" max="16" value="6" required></label><label>Páginas de resultados<input name="search_pages" type="number" min="1" max="3" value="1" required></label></div>
        <label>Orçamento de consultas<input name="max_queries" type="number" min="10" max="500" value="60" required></label>
        <label class="checkbox-line"><input type="checkbox" name="force_refresh"> Ignorar evidências reaproveitáveis e consultar as fontes novamente</label>
        <fieldset class="source-options"><legend>Fontes da pesquisa</legend>${Object.entries(sourceLabels).map(([value,label])=>`<label><input type="checkbox" name="sources" value="${value}" checked ${value==='web'?'disabled':''}><span>${label}<small>${value==='web'?'Obrigatória para verificar site próprio':value==='maps'?(state.search?.maps_api?'Places API e referências públicas':'Referências públicas indexadas'):'Perfis públicos indexados'}</small></span></label>`).join('')}</fieldset>
        <label class="checkbox-line"><input type="checkbox" name="use_registry" checked> Começar pelo cadastro oficial (CNPJ) e pelos perfis de agendamento</label>
        <label class="checkbox-line"><input type="checkbox" name="probe_domains" checked> Conferir diretamente os endereços de site prováveis</label>
        <label class="checkbox-line"><input type="checkbox" name="auto_import" checked> Adicionar os resultados ao painel automaticamente</label>
        <p class="field-help">Mais páginas aumentam o tempo de pesquisa. Informações encontradas entram como sugestões pendentes.</p>
      </details>
      <button class="button primary" type="submit" ${!available?'disabled':''}>${icon('search')} Iniciar busca automática</button><p class="field-help search-duration">A pesquisa pode levar alguns minutos. Você pode acompanhar e cancelar abaixo.</p><p class="form-error" role="alert"></p>
    </form>
  </section>
  ${researchFunnel(state.research_funnel)}
  <section id="search-job-area">${searchJob?renderSearchJob(searchJob):''}</section>
  <details class="panel quiet-details search-help"><summary>Sobre a busca e conexão com Google Maps</summary><div class="disclosure-body"><p>A busca pesquisa sites, contatos, serviços, preços, horários e agendamento na internet. Instagram, Facebook e referências do Maps são pesquisados por conteúdo público indexado, sem acesso a contas privadas.</p><p>Negócios com possível site ou checagem incompleta ficam fora da lista de oportunidades. Confira a identidade e os dados antes de usar.</p><h3>Google Maps direto</h3>${state.search?.maps_api?`<p>Chave configurada para consulta direta à Places API.</p><button class="text-button" data-action="search-disconnect-maps">Remover chave configurada</button>`:`<p>A busca pública funciona sem chave. A consulta direta à Places API requer uma chave do Google.</p><form data-maps-form><label>Chave da Places API<input name="key" type="password" required minlength="20" maxlength="200" autocomplete="off"></label><button class="button" type="submit">Conectar Google Maps</button><p class="field-help">No ambiente local, a chave é salva no arquivo privado .env. Na hospedagem, configure a variável privada GOOGLE_MAPS_API_KEY.</p><p class="form-error" role="alert"></p></form>`}</div></details>
  ${history.length?`<details class="panel quiet-details search-history"><summary>Histórico de pesquisas (${history.length})</summary>${history.map(j=>`<button data-action="search-select" data-id="${j.id}" class="history-row"><div><strong>${esc(j.segment)} · ${esc(j.city)}${j.neighborhood?' · '+esc(j.neighborhood):''}</strong><small>${date(j.created_at)} · ${j.eligible_count||0} sem site identificado · ${j.result_count} pesquisados</small></div><span class="tag ${j.status==='completed'?'ready':''}">${jobLabels[j.status]||esc(j.status)}</span>${icon('arrow')}</button>`).join('')}</details>`:''}`;
}

function renderCandidateResult(result,index,job,running) {
  const verdict=siteVerdict(result), quality=result.quality||{}, identity=result.identity||{};
  const sources=Array.isArray(result.sources)?result.sources:[], facts=Array.isArray(result.facts)?result.facts:[];
  const eligible=result.site_filter?.eligible===true, identityConfidence=confidenceLabel(quality.identity_confidence||identity.confidence), siteConfidence=confidenceLabel(quality.site_confidence);
  const priority=({high:'Alta',medium:'Média',low:'Baixa'})[String(quality.priority||'').toLowerCase()];
  const sourceTags=[...new Set(sources.map(source=>source.source).filter(Boolean))];
  const mapsUrl=safeResearchURL(result.maps_url);
  return `<article class="panel research-result"><div class="result-heading"><span class="avatar">${esc(String(result.name||'?').slice(0,2).toUpperCase())}</span><div><h3>${esc(result.name||'Negócio sem nome')}</h3><p>${esc(job.city)} · ${esc(job.segment)}${result.neighborhood?` · ${esc(result.neighborhood)}`:''}</p></div></div>
    <p class="assessment">${icon('previews')}<span class="tag research">${esc(verdict.label)}</span>${result.stage?` <span class="tag">${esc(stageLabel(result.stage))}</span>`:''}${priority?` <span class="tag">Prioridade ${priority}</span>`:''}</p>
    ${identity.status?`<p class="field-help"><strong>Identidade:</strong> ${esc(stageLabel(identity.status))}</p>`:''}
    ${verdict.reason?`<p class="field-help">${esc(verdict.reason)}</p>`:''}${identity.reason?`<p class="field-help">${esc(identity.reason)}</p>`:''}${result.commercial?.reasons?.length?`<p class="field-help"><strong>Sinais comerciais:</strong> ${esc(result.commercial.reasons.join(', '))}</p>`:''}
    <p class="field-help"><strong>Próxima ação:</strong> ${esc(candidateNextAction(result,verdict))}</p>
    ${identityConfidence||siteConfidence?`<p class="field-help">Confiança ${identityConfidence?`da identidade: ${identityConfidence}`:''}${identityConfidence&&siteConfidence?' · ':''}${siteConfidence?`da verificação de site: ${siteConfidence}`:''}</p>`:''}
    <div class="result-source-tags">${sourceTags.map(source=>`<span class="tag">${esc(sourceLabels[source]||source)}</span>`).join('')}${mapsUrl?`<a href="${esc(mapsUrl)}" target="_blank" rel="noopener noreferrer">Ver no Google Maps ↗</a>`:''}</div>
    <p class="field-help">${facts.length} sugestões de informações. Confira a identidade e a unidade antes de usar.</p>${(missing=>eligible&&missing.length?`<p class="field-help"><strong>Falta para a prévia:</strong> nenhuma fonte trouxe ${missing.join(' nem ')}. Peça ao responsável ou cadastre manualmente.</p>`:'')([['services','serviços'],['address','endereço']].filter(([field])=>!facts.some(f=>f.field===field)).map(([,label])=>label))}${/barb/i.test(job.segment)?'':'<p class="field-help">Segmento fora do piloto: a pesquisa funciona, mas prévia, formulário e venda só atendem barbearias.</p>'}${renderCandidateEvidence(result)}${extendedFindings(result)}
    ${sources.length?`<details class="result-sources"><summary>Fontes encontradas (${sources.length})</summary>${sources.map(renderSource).join('')}</details>`:''}
    <div class="result-actions">${result.lead_id?`<button class="button" data-action="detail" data-id="${esc(result.lead_id)}">Conferir no painel ${icon('arrow')}</button>`:eligible?`<button class="button" data-action="search-import" data-id="${esc(job.id)}" data-index="${index}" ${running?'disabled':''}>Adicionar oportunidade</button>`:`<span class="field-help">Não elegível para importação automática.</span>`}<span class="tag research">${esc(verdict.label)}</span></div></article>`;
}

// One row per business: what the research collected and what is still missing for a site.
const collectedFields=[['address','Endereço'],['phone','Telefone'],['hours','Horário'],['services','Serviços']];
function collectedRow(result) {
  const facts=Array.isArray(result.facts)?result.facts:[], details=Array.isArray(result.details)?result.details:[], sources=Array.isArray(result.sources)?result.sources:[];
  // The registry phone may be the accountant's: a number the business published itself comes first.
  const own=f=>f.confidence==='cadastro oficial (CNPJ)'?1:0;
  const values=field=>[...new Set([...facts].sort((a,b)=>own(a)-own(b)).filter(f=>f.field===field).map(f=>String(f.value).trim()).filter(Boolean))];
  const kinds=kind=>details.filter(d=>d.kind===kind);
  const cells=collectedFields.map(([field])=>{
    const found=values(field);
    if(!found.length)return null;
    if(field==='services')return `${found.length}: ${found.slice(0,4).join(', ')}${found.length>4?'…':''}`;
    const first=field==='phone'?found[0].replace(/^\+?55(?=\d{10,11}$)/,'').replace(/^(\d{2})(\d{4,5})(\d{4})$/,'($1) $2-$3'):found[0];
    return (first.length>90?first.slice(0,90)+'…':first)+(found.length>1?` (+${found.length-1} ${found.length===2?'variação':'variações'})`:'');
  });
  const extras=[];
  const registry=result.registry||{};
  if(registry.cnpj)extras.push(`CNPJ ${registry.cnpj.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/,'$1.$2.$3/$4-$5')}${registry.since?` desde ${registry.since.slice(0,4)}`:''}`);
  const rating=kinds('rating')[0]; if(rating)extras.push(`Nota ${rating.value}`);
  if(kinds('price').length)extras.push(`${kinds('price').length} preços`);
  if(kinds('image').length)extras.push(`${kinds('image').length} imagens`);
  if(kinds('email').length)extras.push('e-mail');
  if(kinds('whatsapp').length)extras.push('link de WhatsApp');
  if(kinds('booking').length)extras.push('agendamento online');
  const one=(kind,label)=>{const found=kinds(kind)[0]; if(found)extras.push(label(found.value));};
  one('district',value=>`bairro ${value}`); one('team',value=>value); one('payment',value=>`pagamento: ${value.slice(0,40)}`);
  one('price_range',value=>`faixa de preço ${value}`); one('description',()=> 'apresentação'); one('logo',()=> 'logo'); one('location',()=> 'ponto no mapa');
  one('instagram',value=>`Instagram @${value.replace(/\/+$/,'').split('/').pop()}`); one('facebook',()=> 'página no Facebook');
  const networks=[...new Set(sources.map(s=>s.source).filter(s=>s==='instagram'||s==='facebook'))].map(s=>sourceLabels[s]||s);
  if(networks.length)extras.push(networks.join(' e '));
  const missing=collectedFields.filter((_,index)=>!cells[index]).map(([,label])=>label.toLowerCase());
  if(!kinds('image').length)missing.push('fotos');
  if(!kinds('logo').length)missing.push('logo');
  if(!kinds('instagram').length&&!kinds('facebook').length&&!sources.some(s=>s.source==='instagram'||s.source==='facebook'))missing.push('redes sociais');
  return {cells,extras,missing};
}
function renderCollectedTable(results) {
  if(!results.length)return '';
  const rows=results.map(result=>{
    const {cells,extras,missing}=collectedRow(result);
    return `<tr><td><strong>${esc(result.name||'Negócio sem nome')}</strong><small>${esc(siteVerdict(result).label)}${result.lead_id?' · importado':''}</small></td>${cells.map(cell=>`<td>${cell?esc(cell):'<span class="muted">falta</span>'}</td>`).join('')}<td>${extras.length?esc(extras.join(' · ')):'<span class="muted">nada além do básico</span>'}</td><td>${missing.length?esc(missing.join(', ')):'nada essencial'}</td></tr>`;
  }).join('');
  return `<details class="panel quiet-details" open><summary>Informações coletadas e informações que faltam (${results.length})</summary><div class="button-row"><button class="text-button" data-action="search-copy-table">Copiar tabela para planilha</button></div><div class="table-wrap"><table><thead><tr><th>Negócio</th>${collectedFields.map(([,label])=>`<th>${label}</th>`).join('')}<th>Também coletado</th><th>Falta</th></tr></thead><tbody>${rows}</tbody></table></div><p class="field-help">Tudo aqui é sugestão da pesquisa até você confirmar no cadastro. "Falta" lista o que nenhuma fonte trouxe.</p></details>`;
}

function renderSearchJob(job) {
  const running=['queued','running'].includes(job.status), results=Array.isArray(job.results)?job.results:[], warnings=Array.isArray(job.warnings)?job.warnings:[];
  const canRetry=job.workflow_version===2&&['completed','empty'].includes(job.status)&&results.some(result=>siteVerdict(result).status==='unresolved');
  if(searchStatusJobId!==job.id){searchStatusJobId=job.id;searchStatusFilter='all';}
  const counts=Object.fromEntries(Object.keys(siteVerdictLabels).map(status=>[status,results.filter(result=>siteVerdict(result).status===status).length]));
  const visible=results.map((result,index)=>({result,index})).filter(({result})=>searchStatusFilter==='all'||siteVerdict(result).status===searchStatusFilter);
  const filters=[['all','Todos',results.length],...Object.entries(siteVerdictLabels).map(([status,label])=>[status,label,counts[status]])];
  return `<section class="panel search-progress" data-job-id="${esc(job.id)}"><div class="panel-title"><div><h2>${esc(job.phase||'Pesquisa')}</h2><p>${esc(job.segment||'')} · ${esc(job.city||'')} · ${job.queries||0} consultas · ${job.pages_read||0} páginas lidas · ${job.retries||0} novas tentativas</p></div><div class="button-row"><span class="tag ${job.status==='completed'?'ready':''}">${jobLabels[job.status]||esc(job.status)}</span>${running?`<button class="text-button" data-action="search-cancel" data-id="${esc(job.id)}">Cancelar busca</button>`:['failed','cancelled','interrupted'].includes(job.status)||canRetry?`<button class="text-button" data-action="search-resume" data-id="${esc(job.id)}">${canRetry?'Retomar inconclusivos':'Retomar pesquisa'}</button>`:''}</div></div><div class="progress-track" role="progressbar" aria-label="Progresso da pesquisa" aria-valuenow="${Number(job.progress)||0}" aria-valuemin="0" aria-valuemax="100"><span style="width:${Number(job.progress)||0}%"></span></div><div class="search-counts"><span><b>${counts.no_site_found}</b> nenhum site identificado</span><span><b>${counts.with_site}</b> site identificado</span><span><b>${counts.possible_site}</b> site possível</span><span><b>${counts.unresolved}</b> inconclusivos</span><span><b>${results.length}</b> pesquisados</span><span><b>${job.added||0}</b> novos cadastros</span><span><b>${job.updated||0}</b> atualizados</span><span>${running?'Consultando fontes públicas…':'Sugestões prontas para conferência'}</span></div>${running?'':renderCollectedTable(results)}${results.length?`<div class="filter-tabs" role="group" aria-label="Filtrar resultados por situação de site">${filters.map(([status,label,count])=>`<button type="button" data-action="search-filter-status" data-status="${status}" aria-pressed="${searchStatusFilter===status}">${esc(label)} (${count})</button>`).join('')}</div>`:''}${renderResearchMetrics(job.metrics)}${warnings.length?`<details class="search-warnings"><summary>${warnings.length} observações da pesquisa</summary><p class="field-help">Uma falha de fonte não comprova ausência de site. Resultados parciais são preservados para revisão ou retomada.</p><ul>${warnings.map(w=>`<li>${esc(String(w).replace(/DDGSException/g,'provedor de busca indisponível'))}</li>`).join('')}</ul></details>`:''}</section>
  ${visible.length?`<div class="research-results">${visible.map(({result,index})=>renderCandidateResult(result,index,job,running)).join('')}</div>`:results.length?'<div class="panel empty"><p>Nenhum resultado nessa situação.</p></div>':!running?'<div class="panel empty"><h2>Nenhum negócio encontrado neste lote.</h2><p>Uma pesquisa sem resultados não comprova que não existam negócios ou sites.</p></div>':''}`;
}

function researchFindings(lead) {
  const info=lead.discovery;
  if (!info) return `<button class="button full" data-action="search-lead" data-id="${lead.id}" ${lead.demo?'disabled':''}>${icon('search')} Pesquisar negócio automaticamente</button>`;
  return `<div class="lead-research"><strong>Pesquisa automática · ${date(info.at)}</strong><p>${esc(info.label)}</p>${info.commercial?.reasons?.length?`<p class="field-help"><strong>Sinais comerciais:</strong> ${esc(info.commercial.reasons.join(', '))}</p>`:''}<p class="field-help">Identidade e unidade a conferir. Sugestões não alteram suas informações confirmadas.</p>${lead.website_state==='unknown'&&!lead.archived?`<div class="button-row"><button class="text-button" data-action="site-check" data-state="not_found" data-id="${lead.id}">Conferi: não tem site</button><button class="text-button" data-action="site-check" data-state="exists" data-id="${lead.id}">Conferi: tem site</button></div>`:''}<div class="button-row"><a href="${esc(info.maps_url)}" target="_blank" rel="noopener noreferrer">Abrir Google Maps ↗</a><button class="text-button" data-action="search-lead" data-id="${lead.id}">Pesquisar novamente</button></div>${extendedFindings(info)}${info.place_id&&state.search?.maps_api?`<button class="button" data-action="search-place" data-id="${lead.id}">Consultar detalhes no Google Maps</button>`:''}<details><summary>Fontes encontradas (${(lead.research_sources||[]).length})</summary>${(lead.research_sources||[]).map(s=>`<a class="research-source" href="${esc(s.url)}" target="_blank" rel="noopener noreferrer"><span>${sourceLabels[s.source]}</span><strong>${esc(s.title)}</strong><small>${esc(s.snippet||s.url)}</small></a>`).join('')}</details></div>`;
}

let searchDriving=false;
async function driveSearch() {
  // Online, a search only moves when something runs a slice; without this it waited for the next scheduled worker.
  if(searchDriving)return;
  searchDriving=true;
  try{while(searchJob&&['running','queued'].includes(searchJob.status)){if(!(await api('/api/discovery/run',{})).claimed)break;}}
  catch(error){}finally{searchDriving=false;}
}
function startSearchPolling() {
  driveSearch();
  if (searchTimer) return;
  searchTimer=setInterval(async()=>{
    if(current!=='discover'||!searchJob||!['running','queued'].includes(searchJob.status)){clearInterval(searchTimer);searchTimer=null;return;}
    try {await selectSearchJob(searchJob.id,false);} catch(error){notify(error.message,true);clearInterval(searchTimer);searchTimer=null;}
  },2000);
}
async function selectSearchJob(id, updateHistory=true) {
  const job=await api(`/api/discovery/jobs/${id}`);
  // Only a search seen running and now finished changed anything; opening an old one reloads nothing.
  const finished=searchJob&&searchJob.id===id&&['running','queued'].includes(searchJob.status);
  searchJob=job;
  const area=$('#search-job-area');
  if(area) area.innerHTML=renderSearchJob(job);
  if(['running','queued'].includes(job.status)) startSearchPolling();
  else if(finished){
    state=await api('/api/state?research=1');
    if(current==='discover')render();
  }
}

async function handleSearchAction(button) {
  const action=button.dataset.action;
  if(action==='search-new'){location.hash='discover';return;}
  if(action==='search-copy-table'){
    const clean=value=>String(value??'').replace(/[\t\n\r]+/g,' ');
    const lines=[['Negócio','Situação do site',...collectedFields.map(([,label])=>label),'Também coletado','Falta'],
      ...((searchJob&&searchJob.results)||[]).map(result=>{const row=collectedRow(result);return [result.name,siteVerdict(result).label,...row.cells.map(cell=>cell||''),row.extras.join(' · '),row.missing.join(', ')];})];
    await navigator.clipboard.writeText(lines.map(line=>line.map(clean).join('\t')).join('\n'));
    notify('Tabela copiada. Cole em uma planilha.');return;
  }
  if(action==='search-filter-status'){
    const allowed=['all',...Object.keys(siteVerdictLabels)];
    searchStatusFilter=allowed.includes(button.dataset.status)?button.dataset.status:'all';
    const area=$('#search-job-area');if(area&&searchJob)area.innerHTML=renderSearchJob(searchJob);
    return;
  }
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
      searchJob=await api('/api/discovery/start',{city:lead.city,segment:lead.segment,lead_id:lead.id,limit:1,sources:Object.keys(sourceLabels),auto_import:true,probe_domains:true});
      $('#modal').close();location.hash='discover';await refresh();startSearchPolling();notify('Pesquisa do negócio iniciada.');
    }
  }catch(error){notify(error.message,true);}finally{button.disabled=false;}
}
document.addEventListener('submit',async event=>{
  const form=event.target.closest('[data-search-form]');if(!form)return;
  event.preventDefault();const button=$('[type=submit]',form),err=$('.form-error',form);button.disabled=true;err.textContent='';
  try{
    const fd=new FormData(form);
    searchJob=await api('/api/discovery/start',{...Object.fromEntries(fd),sources:fd.getAll('sources'),auto_import:fd.has('auto_import'),use_registry:fd.has('use_registry'),probe_domains:fd.has('probe_domains'),force_refresh:fd.has('force_refresh'),limit:Number(fd.get('limit'))});
    await refresh();startSearchPolling();notify('Pesquisa adicionada à fila. Acompanhe os resultados abaixo.');
  }catch(error){err.textContent=error.message;}finally{button.disabled=false;}
});

 document.addEventListener('submit',async event=>{
   const form=event.target.closest('[data-maps-form]');if(!form)return;
   event.preventDefault();const button=$('[type=submit]',form),err=$('.form-error',form);button.disabled=true;err.textContent='';
   try{const fd=new FormData(form);await api('/api/discovery/maps-key',{key:fd.get('key')});form.reset();await refresh();notify('Chave configurada. A conexão será verificada na próxima pesquisa.');}
   catch(error){err.textContent=error.message;}finally{button.disabled=false;}
 });
