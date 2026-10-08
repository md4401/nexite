const {chromium}=require(process.env.VITRINE_PLAYWRIGHT||'playwright');
const {spawn,execFileSync}=require('node:child_process');
const fs=require('node:fs');
const path=require('node:path');
const os=require('node:os');
const assert=require('node:assert/strict');

const root=path.resolve(__dirname,'..');
const output=path.join(root,'test-output');
fs.mkdirSync(output,{recursive:true});
const reports=path.join(root,'reports');
fs.mkdirSync(reports,{recursive:true});
const temporary=fs.mkdtempSync(path.join(os.tmpdir(),'vitrine-visual-audit-'));
const dbPath=path.join(temporary,'visual-audit.sqlite3');
const report={mode:'isolated-visual-fixture',checks:[],screenshots:[],errors:[],viewports:[]};
let browser;
const server=spawn(process.env.VITRINE_PYTHON||'python',[process.env.VITRINE_SERVER_SCRIPT||'server.py','--port','0'],{
  cwd:root,windowsHide:true,
  env:{...process.env,VITRINE_DB:dbPath,NEXITE_DATABASE_URL:'',DATABASE_URL:'',VITRINE_LIVE:'0',
    VITRINE_OPERATOR_PASSWORD:'',VITRINE_PUBLIC_BASE:'',GOOGLE_MAPS_API_KEY:'',
    BLOB_READ_WRITE_TOKEN:'',VERCEL:'',NEXITE_SERVERLESS:''},
});
const checked=text=>report.checks.push(text);

async function noOverflow(page,label){
  const size=await page.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth,
    dialog:[...document.querySelectorAll('dialog[open]')].some(d=>d.scrollWidth>d.clientWidth+1)}));
  assert.equal(size.scroll,size.width,`${label}: page overflow`);
  assert.equal(size.dialog,false,`${label}: dialog overflow`);
  checked(`${label}: no overflow`);
}
async function screenshot(page,name){
  await page.screenshot({path:path.join(output,name),fullPage:true});
  report.screenshots.push(name);
}

(async()=>{
  const url=await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(new Error('Server startup timeout')),15000);
    server.stdout.on('data',chunk=>{const match=chunk.toString().match(/http:\/\/127\.0\.0\.1:\d+/);if(match){clearTimeout(timer);resolve(match[0]);}});
    server.stderr.on('data',chunk=>report.errors.push(chunk.toString().trim()));
    server.on('error',reject);server.on('exit',code=>{if(code)reject(new Error(`Server exited ${code}`));});
  });
  browser=await chromium.launch({headless:true,...(process.env.VITRINE_BROWSER_CHANNEL?{channel:process.env.VITRINE_BROWSER_CHANNEL}:{})});
  const context=await browser.newContext({viewport:{width:1440,height:1000}});
  const page=await context.newPage();
  page.on('pageerror',error=>report.errors.push(error.message));
  page.on('console',message=>{if(message.type()==='error')report.errors.push(message.text());});
  page.on('request',request=>{if(!request.url().startsWith(url))report.errors.push(`Unexpected external request: ${request.url()}`);});
  const post=async(route,data)=>{
    const response=await page.request.post(`${url}${route}`,{headers:{'Content-Type':'application/json','X-Vitrine-Request':'1'},data});
    const body=await response.json();assert.equal(response.status(),200,`${route}: ${body.error||response.status()}`);return body;
  };

  let lead=await post('/api/leads',{name:'Comércio Visual Fixture',city:'Osasco',segment:'Barbearias'});
  const id=lead.id;
  lead=await post(`/api/leads/${id}/edit`,{revision:lead.revision,website_state:'social_only',research_evidence:'Conferência fictícia para auditoria visual local'});
  for(const [field,value] of [['name','Comércio Visual Fixture'],['address','Rua de Teste, 100, Osasco'],['services','Corte e barba'],['phone','5511999991234']]){
    lead=await post(`/api/leads/${id}/fact`,{revision:lead.revision,field,value,source:'Fonte sintética exclusiva para auditoria visual',verified:true});
  }
  lead=await post(`/api/leads/${id}/preview`,{revision:lead.revision});
  lead=await post(`/api/leads/${id}/approve`,{revision:lead.revision,person:'Responsável de teste',evidence:'Aprovação sintética da versão visual de auditoria'});
  await page.goto(`${url}/#leads`);
  await page.locator(`[data-action="detail"][data-id="${id}"]`).first().click();
  const dialog=page.locator('#modal');
  const visual=dialog.locator('details[data-section="visual"]');
  await visual.locator('summary').click();
  assert(await visual.getByRole('button',{name:'Enviar imagem'}).isEnabled());
  const upload=visual.locator('form[data-form="visual-upload"]');
  const fixtures=[
    {kind:'logo',width:1400,height:900,alt:'Logo sintético ampliado'},
    {kind:'photo',width:1000,height:600,alt:'Capa sintética 1000 por 600'},
    {kind:'photo',width:1200,height:800,alt:'Foto sintética da galeria um'},
    {kind:'photo',width:900,height:700,alt:'Foto sintética da galeria dois'},
  ];
  async function syntheticPng({width,height,alt},index){
    const bytes=await page.evaluate(({width,height,alt,index})=>new Promise(resolve=>{
      const canvas=document.createElement('canvas');canvas.width=width;canvas.height=height;
      const context=canvas.getContext('2d');
      context.fillStyle=['#2f8f55','#6753a1','#b56b32','#336d93'][index];context.fillRect(0,0,width,height);
      context.fillStyle='#f7f5f0';context.fillRect(width*.08,height*.12,width*.84,height*.76);
      context.fillStyle=['#2f8f55','#6753a1','#b56b32','#336d93'][index];
      context.beginPath();context.arc(width*.5,height*.42,Math.min(width,height)*.2,0,Math.PI*2);context.fill();
      context.font=`bold ${Math.max(22,Math.round(Math.min(width,height)*.07))}px sans-serif`;
      context.textAlign='center';context.textBaseline='middle';context.fillText(alt,width*.5,height*.78);
      canvas.toBlob(blob=>blob.arrayBuffer().then(buffer=>resolve(Array.from(new Uint8Array(buffer)))),'image/png');
    }),{...fixtures[index],index});
    return Buffer.from(bytes);
  }
  for(let index=0;index<fixtures.length;index++){
    const fixture=fixtures[index];
    await upload.locator('[name=file]').setInputFiles({name:`visual-${index}.png`,mimeType:'image/png',buffer:await syntheticPng(fixture,index)});
    await upload.locator('[name=kind]').selectOption(fixture.kind);
    await upload.locator('[name=alt]').fill(fixture.alt);
    await upload.locator('[name=identity_confirmed]').check();
    await upload.locator('[name=identity_evidence]').fill('Identidade sintética confirmada no teste visual');
    await upload.locator('[name=permission_confirmed]').check();
    await upload.locator('[name=permission_evidence]').fill('Permissão sintética registrada no teste visual');
    const uploadResponse=page.waitForResponse(response=>response.url().endsWith(`/api/leads/${id}/visual-upload`));
    await upload.getByRole('button',{name:'Enviar imagem'}).click();
    assert.equal((await uploadResponse).status(),200);
    await page.getByText('Imagem adicionada. A aprovação atual foi preservada.',{exact:true}).waitFor();
  }
  let state=await(await page.request.get(`${url}/api/state`)).json();
  let saved=state.leads.find(item=>item.id===id);
  assert.equal(saved.visual.assets.length,4);
  assert(saved.approval,'Uploading an asset must preserve the approval');
  const logo=saved.visual.assets.find(asset=>asset.kind==='logo');
  const photos=saved.visual.assets.filter(asset=>asset.kind==='photo');
  assert.equal(photos.find(asset=>asset.alt==='Capa sintética 1000 por 600').width,1000);
  for(const asset of saved.visual.assets)await visual.locator(`img[src="/api/visual/${id}/${asset.id}"]`).evaluate(img=>img.decode());
  checked('Large synthetic logo, 1000×600 cover, and two gallery photos upload and decode; upload preserves approval');

  const saveVisual=visual.locator('form[data-form="visual"]');
  if(saved.visual.palette_suggestion){
    await visual.getByRole('button',{name:'Aplicar sugestão de cores'}).click();
    assert.equal(await saveVisual.locator('[name=confirmed]').isChecked(),false,'Applying suggested colors must not confirm them');
    assert.equal(await saveVisual.locator('[name=accent]').inputValue(),saved.visual.palette_suggestion.accent);
    checked('Palette suggestion is applied for review and stays unconfirmed');
  }
  await saveVisual.locator('[name=logo]').selectOption(logo.id);
  await saveVisual.locator('[name=cover]').selectOption(photos[0].id);
  await saveVisual.locator(`[name=gallery][value="${photos[1].id}"]`).check();
  await saveVisual.locator(`[name=gallery][value="${photos[2].id}"]`).check();
  await saveVisual.locator('[name=background]').fill('#102030');
  await saveVisual.locator('[name=text]').fill('#f0f0f0');
  await saveVisual.locator('[name=accent]').fill('#39b86b');
  await saveVisual.locator('[name=panel]').fill('#203040');
  await saveVisual.locator('[name=confirmed]').check();
  await saveVisual.getByRole('button',{name:'Salvar identidade visual'}).click();
  await page.getByText('Identidade visual salva. A aprovação anterior precisa ser refeita.',{exact:true}).waitFor();
  state=await(await page.request.get(`${url}/api/state`)).json();saved=state.leads.find(item=>item.id===id);
  assert.equal(saved.approval,null,'Changing visual selection must invalidate approval');
  assert.equal(saved.visual.selection.logo,logo.id);
  assert.equal(saved.visual.selection.cover,photos[0].id);
  assert.equal(saved.visual.selection.gallery.length,2);
  assert.equal(saved.visual.palette.confirmed,true);
  checked('Visual selection and confirmed palette save; selection invalidates the prior approval');

  const previewPage=await context.newPage();
  previewPage.on('pageerror',error=>report.errors.push(error.message));
  previewPage.on('console',message=>{if(message.type()==='error')report.errors.push(message.text());});
  previewPage.on('request',request=>{if(!request.url().startsWith(url))report.errors.push(`Unexpected external preview request: ${request.url()}`);});
  const layouts=['classic','editorial','minimal'];
  let finalPreview;
  for(const layout of layouts){
    state=await(await page.request.get(`${url}/api/state`)).json();saved=state.leads.find(item=>item.id===id);
    await post('/api/commerce/layout',{lead_id:id,revision:saved.revision,layout});
    state=await(await page.request.get(`${url}/api/state`)).json();saved=state.leads.find(item=>item.id===id);
    finalPreview=await post(`/api/leads/${id}/preview`,{revision:saved.revision});
    const previewToken=finalPreview.preview.token;
    await previewPage.setViewportSize({width:1440,height:1000});
    await previewPage.goto(`${url}/preview/${previewToken}`);
    assert(await previewPage.locator(`body.layout-${layout}`).count(),`${layout} layout should render`);
    const images=previewPage.locator('.brand img,.hero-visual img,.gallery img');
    await previewPage.waitForFunction(()=>[...document.images].every(image=>image.complete&&image.naturalWidth>0));
    assert.equal(await previewPage.locator('.brand img').count(),1,'Logo should render');
    assert.equal(await previewPage.locator('.hero-visual img').count(),1,'Selected cover should render');
    assert.equal(await previewPage.locator('.gallery img').count(),2,'Both additional gallery photos should render');
    assert.equal(await previewPage.locator('.brand img').evaluate(image=>getComputedStyle(image).objectFit),'contain','Large logo should not be cropped');
    assert.equal(await previewPage.locator('.hero-visual img').evaluate(image=>image.naturalWidth),1000,'Cover keeps its source dimensions');
    const cta=previewPage.locator('.hero-cta');
    assert.equal(await cta.getAttribute('href'),'tel:5511999991234','Confirmed phone should produce the call CTA');
    assert(await cta.isVisible());
    const fit=await previewPage.evaluate(()=>{
      const title=document.querySelector('h1'), call=document.querySelector('.hero-cta');
      const withinViewport=element=>{const r=element.getBoundingClientRect();return r.left>=-1&&r.right<=innerWidth+1&&r.width>0&&r.height>0};
      return {title:withinViewport(title),call:withinViewport(call),logo:withinViewport(document.querySelector('.brand img')),
        cover:withinViewport(document.querySelector('.hero-visual img')),gallery:[...document.querySelectorAll('.gallery img')].every(withinViewport)};
    });
    assert.deepEqual(fit,{title:true,call:true,logo:true,cover:true,gallery:true},`${layout}: focal content should stay in frame`);
    await noOverflow(previewPage,`1440px ${layout} preview`);
    await screenshot(previewPage,`visual-${layout}-desktop.png`);
    await previewPage.setViewportSize({width:390,height:844});report.viewports.push({layout,width:390,height:844});
    await noOverflow(previewPage,`390px ${layout} preview`);
    await screenshot(previewPage,`visual-${layout}-mobile.png`);
    checked(`${layout} preview renders logo, cover, gallery, confirmed-phone CTA, and keeps focal content in frame`);
  }
  await previewPage.close();

  state=await(await page.request.get(`${url}/api/state`)).json();saved=state.leads.find(item=>item.id===id);
  saved=await post(`/api/leads/${id}/approve`,{revision:saved.revision,person:'Responsável de teste',evidence:'Aprovação sintética da versão visual atual'});
  const exportResponse=await page.request.get(`${url}/api/export/${id}`);
  assert.equal(exportResponse.status(),200);
  const zipPath=path.join(output,'visual-site-fixture.zip');fs.writeFileSync(zipPath,await exportResponse.body());
  const names=execFileSync(process.env.VITRINE_PYTHON||'python',['-c',
    'import sys,zipfile; print("\\n".join(zipfile.ZipFile(sys.argv[1]).namelist()))',zipPath],{encoding:'utf8'});
  assert(names.split(/\r?\n/).some(name=>/\.(?:png|jpe?g|webp)$/i.test(name)),'Approved ZIP should include the uploaded visual asset');
  checked('Approved site ZIP contains the uploaded image asset');
  await noOverflow(page,'1440px visual identity dialog');
  await screenshot(page,'visual-identity-desktop.png');
  await page.setViewportSize({width:390,height:844});report.viewports.push({width:390,height:844});
  await noOverflow(page,'390px visual identity dialog');
  await screenshot(page,'visual-identity-mobile.png');
  assert.deepEqual(report.errors,[]);
  report.passed=true;
})().catch(error=>{report.passed=false;report.failure=error.stack||String(error);process.exitCode=1;})
  .finally(async()=>{
    if(browser)await browser.close();server.kill();
    await new Promise(resolve=>server.exitCode!==null?resolve():server.once('exit',resolve));
    fs.writeFileSync(path.join(reports,'visual-audit.json'),JSON.stringify(report,null,2));
    fs.rmSync(temporary,{recursive:true,force:true});
    console.log(JSON.stringify({passed:report.passed,checks:report.checks.length,errors:report.errors,failure:report.failure},null,2));
  });
