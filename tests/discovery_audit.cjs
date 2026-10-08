const {chromium}=require(process.env.VITRINE_PLAYWRIGHT||'playwright');
const {spawn}=require('node:child_process');
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..'),tmp=fs.mkdtempSync(path.join(os.tmpdir(),'vitrine-search-audit-'));
const output=path.join(root,'test-output');fs.mkdirSync(output,{recursive:true});
const reports=path.join(root,'reports');fs.mkdirSync(reports,{recursive:true});
const server=spawn(process.env.VITRINE_PYTHON||'python',['tests/fixture_server.py','--port','0'],{cwd:root,env:{...process.env,VITRINE_DB:path.join(tmp,'test.sqlite3'),NEXITE_DATABASE_URL:'',DATABASE_URL:'',VITRINE_LIVE:'0',VITRINE_OPERATOR_PASSWORD:'',VITRINE_WHATSAPP_NUMBER:'',WHATSAPP_ACCESS_TOKEN:'',MERCADOPAGO_ACCESS_TOKEN:'',BLOB_READ_WRITE_TOKEN:'',VERCEL:'',NEXITE_SERVERLESS:'',VITRINE_PUBLIC_BASE:'',GOOGLE_MAPS_API_KEY:''},windowsHide:true});
const report={fixture:true,checks:[],errors:[],viewports:[]};let browser;
(async()=>{
  const url=await new Promise((resolve,reject)=>{const timeout=setTimeout(()=>reject(new Error('Server startup timeout')),15000);server.stdout.on('data',s=>{const m=s.toString().match(/http:\/\/127\.0\.0\.1:\d+/);if(m){clearTimeout(timeout);resolve(m[0]);}});server.on('error',reject);});
  browser=await chromium.launch({headless:true,channel:process.env.VITRINE_BROWSER_CHANNEL||'chrome'});
  const context=await browser.newContext({viewport:{width:1440,height:1000}}),page=await context.newPage();
  page.on('pageerror',e=>report.errors.push(e.message));page.on('console',m=>{if(m.type()==='error')report.errors.push(m.text());});
  await page.goto(url+'/#discover');
  await page.getByRole('heading',{name:'Buscar negócios',exact:true}).waitFor();
  assert.equal(await page.locator('.search-options[open],.search-help[open],.search-history[open]').count(),0);
  report.checks.push('Advanced fields, connection details and history stay collapsed by default');
  await page.getByText('Filtro ativo: apenas comércios sem site próprio encontrado.',{exact:false}).waitFor();
  assert.equal(await page.locator('select[name="limit"] option').last().textContent(),'100');
  await page.getByText('Ampliar a pesquisa',{exact:true}).click();
  assert.equal(await page.locator('select[name="limit"]').inputValue(),'5');
  assert.equal(await page.locator('input[name="page_limit"]').inputValue(),'6');
  assert.equal(await page.locator('input[name="page_limit"]').getAttribute('max'),'16');
  assert.equal(await page.locator('input[name="search_pages"]').inputValue(),'1');
  assert.equal(await page.locator('input[name="max_queries"]').inputValue(),'60');
  await page.locator('input[name="page_limit"]').fill('8');
  await page.locator('input[name="search_pages"]').fill('2');
  await page.locator('textarea[name="neighborhoods"]').fill('Centro, Presidente Altino');
  report.checks.push('Configurable 100-business batches, neighborhoods and search depth');
  await page.getByRole('button',{name:'Iniciar busca automática'}).click();
  await page.getByRole('heading',{name:'Pesquisa concluída: 1 negócios'}).waitFor();
  assert.equal(await page.locator('.research-result').count(),1);
  const sourceSummary=page.getByText(/^Fontes encontradas \(\d+\)$/);
  await sourceSummary.click();
  assert((await page.locator('details').filter({has:sourceSummary}).locator('.research-source').count())>0);
  report.checks.push('Search job progress, source references and automatic import');
  await page.getByText('Dados encontrados e conferência',{exact:true}).click();
  await page.getByText('Preço publicado',{exact:true}).first().waitFor();
  await page.getByText('tipos de informação encontrados',{exact:false}).first().waitFor();
  await page.getByText('Não localizados:',{exact:false}).first().waitFor();
  await page.getByText('Consultas realizadas (',{exact:false}).first().click();
  await page.getByText('Consultada ·',{exact:false}).first().waitFor();
  await page.getByText('Consultas realizadas (',{exact:false}).first().click();
  report.checks.push('Bounded defaults, coverage gaps and completed-query dossier');
  assert((await page.getByText('aparece em 3 domínios',{exact:false}).count())>0);
  report.checks.push('Public-page contacts, prices, image references and cross-domain evidence displayed');
  await page.getByRole('button',{name:'Conferir no painel'}).click();
  await page.locator('.fact').nth(3).waitFor();  // the opened business is read from the server before it is shown
  assert(await page.locator('[data-action=message]').isDisabled());
  assert(await page.getByRole('button',{name:'Gerar demonstração',exact:true}).isDisabled());
  await page.getByRole('button',{name:'Conferi a fonte: confirmar informação'}).first().click();
  await page.getByText('Informação confirmada.',{exact:true}).waitFor();
  report.checks.push('Suggested facts require confirmation and do not authorize contact');
  await page.getByRole('button',{name:'Fechar',exact:true}).click();
  for(const v of [{width:1440,height:1000},{width:390,height:844}]){
    await page.setViewportSize(v);report.viewports.push(v);
    const sizes=await page.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth}));
    assert.equal(sizes.scroll,sizes.width,'Search page overflow');
    await page.screenshot({path:path.join(output,`busca-${v.width}.png`),fullPage:true,style:'#toast{visibility:hidden}'});
    report.checks.push(`${v.width}px search page: no overflow`);
  }
  // Researching an existing lead must not duplicate it.
  await page.getByRole('button',{name:'Conferir no painel'}).click();
  const newSearch=page.waitForResponse(r=>r.url().endsWith('/api/discovery/start')&&r.request().method()==='POST');
  await page.getByRole('button',{name:'Pesquisar novamente'}).click();
  const nextJob=await (await newSearch).json();
  await page.locator(`[data-job-id="${nextJob.id}"]`).waitFor();
  await page.getByRole('heading',{name:'Pesquisa concluída: 1 negócios'}).waitFor();
  const data=await (await page.request.get(url+'/api/state')).json();
  assert.equal(data.leads.length,1);assert.equal(data.leads[0].facts.filter(f=>f.verified).length,1);
  report.checks.push('Repeat research preserves confirmed facts and avoids duplicate leads');
  await page.getByRole('button',{name:'Iniciar busca automática'}).click();
  await page.getByRole('button',{name:'Cancelar busca'}).click();
  await page.getByText('Cancelada',{exact:true}).first().waitFor();
  report.checks.push('Job cancellation works');
  // A resumed cancelled job is retryable; completed records stay in its checkpoint.
  await page.getByRole('button',{name:'Retomar pesquisa'}).click();
  await page.getByRole('heading',{name:'Pesquisa concluída: 1 negócios'}).waitFor();
  const final=await (await page.request.get(url+'/api/state')).json();
  assert.equal(final.leads.length,1);
  report.checks.push('Cancelled research resumes without duplicate registration');
  for(const segment of ['Barbearia Portal','Barbearia Inconclusiva']){
    await page.locator('input[name="segment"]').fill(segment);
    const started=page.waitForResponse(r=>r.url().endsWith('/api/discovery/start')&&r.request().method()==='POST');
    await page.getByRole('button',{name:'Iniciar busca automática'}).click();
    const filteredJob=await (await started).json();
    assert(filteredJob.sources.includes('web'),'Site verification is mandatory');
    await page.locator(`[data-job-id="${filteredJob.id}"]`).waitFor();
    await page.getByRole('heading',{name:'Pesquisa concluída: 1 negócios'}).waitFor();
    const classified=await (await page.request.get(url+`/api/discovery/jobs/${filteredJob.id}`)).json();
    assert.equal(classified.results[0].site_filter.eligible,false,JSON.stringify({segment,result:classified.results[0]}));
    await page.getByRole('button',{name:'Nenhum site identificado (0)',exact:true}).waitFor();
    if(segment==='Barbearia Inconclusiva'){
      await page.getByText(/\d+ observações da pesquisa/).click();
      await page.locator('.search-progress .search-warnings li').filter({hasText:'Web: tempo de resposta excedido após duas tentativas.'}).waitFor();
      report.checks.push('Readable search failure reason displayed');
    }
    assert.equal(await page.locator('.research-result').count(),1);
    assert.equal(await page.locator('[data-action="search-import"]').count(),0);
    await page.getByRole('button',{name:'Nenhum site identificado (0)',exact:true}).click();
    assert.equal(await page.locator('.research-result').count(),0);
    const filteredState=await (await page.request.get(url+'/api/state')).json();
    assert.equal(filteredState.leads.length,1);
    const sizes=await page.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth}));
    assert.equal(sizes.width,sizes.scroll);
    report.checks.push(`${segment}: excluded from eligible filter and not automatically imported`);
  }
  assert.deepEqual(report.errors,[]);report.passed=true;
})().catch(e=>{report.passed=false;report.failure=e.stack;process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();server.kill();await new Promise(r=>server.exitCode!==null?r():server.once('exit',r));fs.writeFileSync(path.join(reports,'discovery-audit.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report,null,2));});
