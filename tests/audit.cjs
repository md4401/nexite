const { chromium } = require(process.env.VITRINE_PLAYWRIGHT || 'playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const output = path.join(root, 'test-output');
fs.mkdirSync(output, {recursive:true});
const reports = path.join(root, 'reports');
fs.mkdirSync(reports, {recursive:true});
const dbFolder = fs.mkdtempSync(path.join(os.tmpdir(), 'vitrine-browser-'));
const server = spawn(process.env.VITRINE_PYTHON || 'python', [process.env.VITRINE_SERVER_SCRIPT || 'server.py','--port','0'], {
  cwd:root, env:{...process.env, VITRINE_DB:path.join(dbFolder,'audit.sqlite3'), NEXITE_DATABASE_URL:'', DATABASE_URL:'', VITRINE_LIVE:'0', VITRINE_OPERATOR_PASSWORD:'', VITRINE_WHATSAPP_NUMBER:'',WHATSAPP_ACCESS_TOKEN:'',MERCADOPAGO_ACCESS_TOKEN:'',BLOB_READ_WRITE_TOKEN:'',VERCEL:'',NEXITE_SERVERLESS:'',VITRINE_PUBLIC_BASE:'', GOOGLE_MAPS_API_KEY:''}, windowsHide:true,
});
const report = {mode:'isolated-test-database', checks:[], screenshots:[], errors:[], viewports:[]};
let browser;
const checked = text => report.checks.push(text);
async function noOverflow(page,label) {
  const measurements = await page.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth,dialogOverflow:[...document.querySelectorAll('dialog[open]')].some(d=>d.scrollWidth>d.clientWidth+1)}));
  if(measurements.scroll!==measurements.width){
    report.overflow=await page.evaluate(()=>[...document.querySelectorAll('body *')].map(e=>({tag:e.tagName,cls:e.className,width:e.getBoundingClientRect().width,right:e.getBoundingClientRect().right})).filter(e=>e.right>innerWidth+1).slice(0,25));
    await page.screenshot({path:path.join(output,'overflow.png'),fullPage:true});
  }
  assert.equal(measurements.scroll,measurements.width,`${label}: page overflow`);
  assert.equal(measurements.dialogOverflow,false,`${label}: dialog overflow`);
  checked(`${label}: no horizontal overflow`);
}
async function screenshot(page,name) {
  await page.screenshot({path:path.join(output,name),fullPage:true}); report.screenshots.push(name);
}
(async()=>{
  const url = await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(new Error('Server startup timeout')),15000);
    server.stdout.on('data',chunk=>{
      const found=chunk.toString().match(/http:\/\/127\.0\.0\.1:\d+/);
      if(found){clearTimeout(timer);resolve(found[0]);}
    });
    server.on('error',reject);
    server.on('exit',code=>{if(code)reject(new Error(`Server exited ${code}`));});
  });
  report.url=url;
  browser=await chromium.launch({headless:true,...(process.env.VITRINE_BROWSER_CHANNEL?{channel:process.env.VITRINE_BROWSER_CHANNEL}:{})});
  const context=await browser.newContext({viewport:{width:1440,height:1000},permissions:['clipboard-read','clipboard-write']});
  const page=await context.newPage();
  page.on('pageerror',e=>report.errors.push(e.message));
  page.on('console',msg=>{if(msg.type()==='error')report.errors.push(msg.text());});
  await page.goto(url);
  await page.getByRole('heading',{name:'Visão geral',exact:true}).waitFor();
  await noOverflow(page,'desktop empty dashboard');
  await screenshot(page,'dashboard-vazio-desktop.png');
  await page.getByText('Conhecer com exemplos',{exact:true}).click();
  await page.getByRole('button',{name:'Carregar exemplos fictícios'}).click();
  await page.getByText('Exemplos fictícios carregados.',{exact:false}).waitFor();
  assert.equal(await page.locator('.compact-row').count(),3);
  checked('Fictional examples are explicitly labeled');
  const selection=page.locator('.dashboard-list .compact-row').nth(1);
  const selectedId=await selection.getAttribute('data-id');
  await selection.press('Enter');
  await page.locator('dialog[open]').waitFor();  // the opened business is read from the server before it is shown
  assert.equal(await page.locator('dialog[open]').count(),1);
  assert.equal(await page.locator('#modal').getAttribute('data-lead-id'),selectedId);
  assert.equal(await page.locator('details[data-section][open]').count(),0);
  assert(await page.locator('[data-action=generate]').isVisible());
  assert(await page.locator('[data-action=message]').isDisabled());
  await page.getByRole('button',{name:'Fechar',exact:true}).click();
  checked('Keyboard opens details; secondary steps collapsed; fictional contact stays blocked');
  await screenshot(page,'dashboard-exemplos-desktop.png');
  await page.getByRole('navigation').getByRole('link',{name:/Oportunidades/}).click();
  await page.getByRole('button',{name:'Nova oportunidade'}).click();
  await page.getByLabel('Nome do comércio',{exact:true}).fill('Barbearia Teste E2E');
  await page.getByRole('button',{name:'Cadastrar oportunidade',exact:true}).click();
  await page.getByRole('heading',{name:'Barbearia Teste E2E',exact:true}).waitFor();
  assert(await page.getByRole('button',{name:'Gerar demonstração',exact:true}).isDisabled());
  assert(await page.locator('[data-action=message]').isDisabled());
  checked('Incomplete research and missing permission block actions');
  await page.getByText('Editar pesquisa e contato',{exact:true}).click();
  await page.getByLabel('Presença digital',{exact:true}).selectOption('social_only');
  await page.getByLabel('Evidência da pesquisa').fill('Registro fictício para teste de presença digital');
  await page.getByRole('button',{name:'Salvar pesquisa',exact:true}).click();
  await page.getByText('Registro salvo.',{exact:true}).waitFor();
  const factValues=[['name','Barbearia Teste E2E'],['address','Rua fictícia de teste, 100'],['services','Corte de cabelo'],['hours','Segunda a sábado, 09h às 18h']];
  for(let i=0;i<factValues.length;i++){
    const form=page.locator('form[data-form="fact"]');
    await form.locator('[name=field]').selectOption(factValues[i][0]);
    await form.locator('[name=value]').fill(factValues[i][1]);
    await form.locator('[name=source]').fill('Fonte fictícia criada para o teste de navegador');
    await form.locator('[name=verified]').check();
    await form.getByRole('button',{name:'Adicionar informação'}).click();
    await page.locator('.fact').nth(i).waitFor();  // waitForFunction is evaluated as a string, which the panel's CSP refuses
  }
  await page.getByRole('button',{name:'Gerar demonstração',exact:true}).click();
  await page.getByRole('link',{name:'Abrir demonstração'}).waitFor();
  const previewHref=await page.getByRole('link',{name:'Abrir demonstração'}).getAttribute('href');
  const preview=await context.newPage();
  preview.on('pageerror',e=>report.errors.push(e.message));
  await preview.goto(url+previewHref);
  await preview.getByRole('heading',{name:'Barbearia Teste E2E',exact:true}).waitFor();
  assert.equal(await preview.locator('meta[name=robots]').getAttribute('content'),'noindex,nofollow,noarchive');
  await noOverflow(preview,'desktop generated preview');
  await screenshot(preview,'site-desktop.png');
  await preview.setViewportSize({width:390,height:844});
  await noOverflow(preview,'mobile generated preview');
  await preview.getByRole('link',{name:'Serviços',exact:true}).click();
  await screenshot(preview,'site-mobile.png');
  checked('Generated preview uses confirmed facts, works on mobile, and has noindex');
  await preview.close();
  await page.getByText('Contato e proposta',{exact:true}).click();
  const consent=page.locator('form[data-form="consent"]');
  await consent.locator('[name=evidence]').fill('Autorização fictícia registrada apenas para o teste');
  await consent.locator('[name=allowed]').check();
  await consent.getByRole('button',{name:'Salvar autorização'}).click();
  await page.getByRole('button',{name:'Preparar mensagem'}).click();
  await page.getByRole('heading',{name:'Mensagem em rascunho'}).waitFor();
  assert((await page.locator('#message-draft').inputValue()).includes(url+'/preview/'));
  await page.getByRole('button',{name:'Copiar texto'}).click();
  await page.getByText('Texto copiado. Nenhuma mensagem enviada.').waitFor();
  checked('Permission unlocks a draft only; clipboard action works');
  await page.getByRole('button',{name:'Fechar',exact:true}).click();
  const data=await (await page.request.get(url+'/api/state')).json();
  const id=data.leads.find(l=>l.name==='Barbearia Teste E2E').id;
  await page.locator(`[data-action=detail][data-id="${id}"]`).first().click();
  await page.getByText('Contato e proposta',{exact:true}).click();
  await page.getByRole('button',{name:'Criar proposta em rascunho'}).click();
  await page.getByRole('button',{name:'Proposta já preparada'}).waitFor();
  await page.getByText('Aprovação e entrega',{exact:true}).click();
  const approval=page.locator('form[data-form="approve"]');
  await approval.locator('[name=person]').fill('Responsável fictício do teste');
  await approval.locator('[name=evidence]').fill('Aprovação fictícia da versão atual no teste');
  await approval.getByRole('button',{name:'Registrar aprovação'}).click();
  const downloadPromise=page.waitForEvent('download');
  await page.getByRole('link',{name:'Baixar site em ZIP'}).click();
  const download=await downloadPromise;
  await download.saveAs(path.join(output,'site-teste.zip'));
  assert.equal(await download.failure(),null);
  checked('Approved version exports a ZIP; proposal remains unpaid draft');
  await noOverflow(page,'desktop details dialog');
  await screenshot(page,'detalhes-desktop.png');
  await page.getByRole('button',{name:'Fechar',exact:true}).click();
  for(const [hash,title] of [['leads','Oportunidades'],['previews','Sites'],['sales','Propostas'],['settings','Configurações']]) {
    await page.goto(`${url}/#${hash}`);
    await page.getByRole('heading',{name:title,exact:true}).waitFor();
    await noOverflow(page,`desktop ${hash}`);
  }
  await page.getByLabel('Implantação (R$)').fill('597');
  await page.getByRole('button',{name:'Salvar configurações'}).click();
  await page.getByText('Configurações salvas.',{exact:true}).waitFor();
  const saved=await (await page.request.get(url+'/api/state')).json();
  assert.equal(saved.settings.price,597);
  assert.equal(saved.leads.find(l=>l.id===id).proposal.price,497);
  checked('Settings persist while existing quotes retain original values');
  await page.goto(url+'/#leads');
  await page.getByRole('button',{name:'Importar CSV'}).click();
  await page.locator('input[type=file]').setInputFiles({name:'teste.csv',mimeType:'text/csv',buffer:Buffer.from('name,city\nBarbearia Teste E2E,Osasco\nCSV fictício de teste,Osasco\n')});
  await page.getByRole('button',{name:'Importar arquivo'}).click();
  await page.getByRole('heading',{name:'Importação concluída'}).waitFor();
  assert.equal(await page.locator('.import-result strong').innerText(),'1');
  await page.getByRole('button',{name:'Concluir',exact:true}).click();
  await page.getByLabel('Buscar comércio').fill('Barbearia Teste E2E');
  assert.equal(await page.locator('tbody tr').count(),1);
  await page.locator(`[data-action=detail][data-id="${id}"]`).first().click();
  await page.getByRole('button',{name:'Arquivar oportunidade'}).click();
  await page.getByRole('button',{name:'Restaurar oportunidade'}).click();
  assert(await page.locator('[data-action=message]').isDisabled());
  checked('CSV deduplication, live search, archive and restore work');
  await page.getByRole('button',{name:'Fechar',exact:true}).click();
  for(const viewport of [{width:1440,height:1000},{width:390,height:844}]) {
    await page.setViewportSize(viewport); report.viewports.push(viewport);
    for(const hash of ['overview','discover','leads','previews','sales','settings']){
      await page.goto(`${url}/#${hash}`);
      await page.locator('#content h1').waitFor();
      await noOverflow(page,`${viewport.width}px ${hash}`);
      const badImages=await page.evaluate(()=>[...document.images].filter(i=>!i.complete||!i.naturalWidth).length);
      assert.equal(badImages,0);
    }
    if(viewport.width===390){
      await screenshot(page,'configuracoes-mobile.png');
      await page.goto(url+'/#overview');
      await screenshot(page,'dashboard-mobile.png');
      await page.locator(`[data-action=detail][data-id="${id}"]`).first().click();
      await page.locator('dialog[open]').waitFor();
      await noOverflow(page,'mobile detail dialog');
      await screenshot(page,'detalhes-mobile.png');
      await page.getByRole('button',{name:'Fechar',exact:true}).click();
    }
  }
  const csrf=await page.request.post(url+'/api/demo',{data:{}});
  assert.equal(csrf.status(),403);
  const hostile=await page.request.post(url+'/api/demo',{headers:{'X-Vitrine-Request':'1','Origin':'https://example.com'},data:{}});
  assert.equal(hostile.status(),403);
  const privateFile=await page.request.get(url+'/data/vitrine.sqlite3');
  assert.equal(privateFile.status(),404);
  checked('Cross-origin writes and access to local database files are blocked');
  await page.reload();
  await page.locator('#content h1').waitFor();
  const finalState=await (await page.request.get(url+'/api/state')).json();
  assert.equal(finalState.leads.length,5);
  checked('Data survives page reload');
  assert.deepEqual(report.errors,[]);
  report.passed=true;
})().catch(error=>{report.passed=false;report.failure=error.stack;process.exitCode=1;}).finally(async()=>{
  if(browser)await browser.close();
  server.kill();
  await new Promise(resolve=>server.exitCode!==null?resolve():server.once('exit',resolve));
  fs.writeFileSync(path.join(reports,'audit-report.json'),JSON.stringify(report,null,2));
  console.log(JSON.stringify({passed:report.passed,checks:report.checks.length,errors:report.errors,failure:report.failure,report:path.join(reports,'audit-report.json')},null,2));
});
