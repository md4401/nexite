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
const temporary = fs.mkdtempSync(path.join(os.tmpdir(), 'vitrine-commerce-audit-'));
const dbPath = path.join(temporary, 'commerce-audit.sqlite3');
const report = {mode:'isolated-commerce-fixture', checks:[], screenshots:[], errors:[], viewports:[]};
let browser;
const child = spawn(process.env.VITRINE_PYTHON || 'python', [process.env.VITRINE_SERVER_SCRIPT || 'server.py', '--port', '0'], {
  cwd:root,
  env:{
    ...process.env,
    VITRINE_DB:dbPath,
    NEXITE_DATABASE_URL:'',
    DATABASE_URL:'',
    BLOB_READ_WRITE_TOKEN:'',
    VERCEL:'',
    NEXITE_SERVERLESS:'',
    VITRINE_LIVE:'0',
    VITRINE_PUBLIC_BASE:'',
    VITRINE_WHATSAPP_NUMBER:'',
    VITRINE_MP_COLLECTOR_ID:'',
    WHATSAPP_ACCESS_TOKEN:'',
    WHATSAPP_API_VERSION:'',
    WHATSAPP_PHONE_NUMBER_ID:'',
    WHATSAPP_VERIFY_TOKEN:'',
    META_APP_SECRET:'',
    MERCADOPAGO_ACCESS_TOKEN:'',
    MERCADOPAGO_WEBHOOK_SECRET:'',
    GOOGLE_MAPS_API_KEY:'',
    VITRINE_OPERATOR_PASSWORD:'',
    VITRINE_SESSION_SECRET:'commerce-audit-only-session-secret',
  },
  windowsHide:true,
});
const checked = label => report.checks.push(label);

async function noOverflow(page, label) {
  const size = await page.evaluate(() => ({width:innerWidth, scroll:document.documentElement.scrollWidth,
    openDialog:[...document.querySelectorAll('dialog[open]')].some(dialog => dialog.scrollWidth > dialog.clientWidth + 1)}));
  assert.equal(size.scroll, size.width, `${label}: horizontal overflow`);
  assert.equal(size.openDialog, false, `${label}: modal overflow`);
  checked(`${label}: no horizontal overflow`);
}

async function screenshot(page, name) {
  await page.screenshot({path:path.join(output, name), fullPage:true});
  report.screenshots.push(name);
}

(async () => {
  const url = await new Promise((resolve, reject) => {
    const timeout = setTimeout(() => reject(new Error('Server startup timeout')), 15000);
    child.stdout.on('data', chunk => {
      const match = chunk.toString().match(/http:\/\/127\.0\.0\.1:\d+/);
      if (match) { clearTimeout(timeout); resolve(match[0].replace('127.0.0.1', 'localhost')); }
    });
    child.stderr.on('data', chunk => report.errors.push(chunk.toString().trim()));
    child.on('error', reject);
    child.on('exit', code => { if (code) reject(new Error(`Server exited ${code}`)); });
  });
  report.server = 'loopback fixture with temporary SQLite database';
  browser = await chromium.launch({headless:true, ...(process.env.VITRINE_BROWSER_CHANNEL ? {channel:process.env.VITRINE_BROWSER_CHANNEL} : {})});
  const context = await browser.newContext({viewport:{width:1440,height:1000}});
  const page = await context.newPage();
  let intakeHeadersPromise = Promise.resolve({});
  page.on('request', request => {
    if (request.url().endsWith('/public/intake')) intakeHeadersPromise = request.allHeaders();
  });
  page.on('pageerror', error => report.errors.push(error.message));
  page.on('console', message => { if (message.type() === 'error') report.errors.push(message.text()); });
  page.on('request', request => {
    if (!request.url().startsWith(url)) report.errors.push(`Unexpected external request: ${request.url()}`);
  });

  await page.goto(`${url}/#sales`);
  assert.equal(await page.locator('.header-brand').innerText(), 'Nexite');
  assert.match(await page.title(), /^Nexite/);
  await page.getByRole('heading', {name:'Propostas', exact:true}).waitFor();
  const automation = page.locator('.commerce-stack details').first();
  assert.equal(await automation.getAttribute('open'), null);
  await automation.locator('summary').click();
  await page.getByText('Modo local. Nenhuma mensagem real será enviada.', {exact:true}).waitFor();
  await automation.getByRole('button', {name:'Simular fluxo', exact:true}).click();
  await page.getByText('Simulação concluída.', {exact:true}).waitFor();
  const state = await (await page.request.get(`${url}/api/state`)).json();
  assert.equal(state.commerce.simulation.mode, 'simulation');
  assert.equal(state.commerce.simulation.ok, true);
  assert.equal(state.commerce.simulation.steps.length, 8);
  assert.deepEqual(state.commerce.simulation.steps.map(step => step.name), ['intake','inbound','preview','approval','order','payment','publish','isolation']);
  const reportDetails = page.locator('.commerce-stack details').first();
  if (!(await reportDetails.evaluate(details => details.open))) await reportDetails.locator('summary').click();
  const renderedSteps = (await page.locator('.commerce-simulation li').allTextContents()).map(text => text.trim());
  report.simulationSteps = renderedSteps;
  assert.equal(renderedSteps.length, 8);
  checked('Propostas shows the collapsed automation disclosure and renders the successful 8-step simulation report');
  await noOverflow(page, '1440px proposals and simulation report');
  await screenshot(page, 'commerce-desktop.png');

  await page.goto(`${url}/#settings`);
  await page.getByRole('heading', {name:'Configurações', exact:true}).waitFor();
  const configDisclosure = page.locator('details.commerce-settings');
  assert.equal(await configDisclosure.getAttribute('open'), null);
  await configDisclosure.locator('summary').click();
  const configForm = page.locator('form[data-form="automation"]');
  await configForm.locator('[name="public_base"]').fill('');
  const dailyLimit = configForm.locator('[name="daily_message_limit"]');
  await dailyLimit.fill('101');
  assert.equal(await dailyLimit.evaluate(input => input.checkValidity()), false);
  assert(await dailyLimit.evaluate(input => input.validationMessage.length > 0));
  await dailyLimit.fill('20');
  await configForm.getByRole('button', {name:'Salvar automação', exact:true}).click();
  await page.getByText('Configuração da automação salva.', {exact:true}).waitFor();
  const saved = await (await page.request.get(`${url}/api/state`)).json();
  assert.equal(saved.commerce.config.daily_message_limit, 20);
  assert.equal(saved.commerce.config.enabled, false);
  assert.equal(saved.commerce.config.offer_approved, false);
  assert.equal(saved.commerce.config.live, false);
  checked('Automation settings validate the message limit and save without enabling automation or approving the offer');

  await page.setViewportSize({width:390,height:844});
  report.viewports.push({width:390,height:844});
  await page.goto(`${url}/#sales`);
  await page.getByRole('heading', {name:'Propostas', exact:true}).waitFor();
  const mobileAutomation = page.locator('.commerce-stack details').first();
  await mobileAutomation.locator('summary').click();
  await page.getByText('Modo local. Nenhuma mensagem real será enviada.', {exact:true}).waitFor();
  await noOverflow(page, '390px proposals and simulation report');
  await screenshot(page, 'commerce-mobile.png');

  await page.goto(`${url}/comece`);
  await page.locator('form[action="/public/intake"]').waitFor();
  const intakeForm = page.locator('form[action="/public/intake"]');
  await intakeForm.locator('[name="name"]').fill('Barbearia Fixture Segura');
  await intakeForm.locator('[name="person"]').fill('Responsável de teste');
  await intakeForm.locator('[name="phone"]').fill('11987654321');
  await intakeForm.locator('[name="address"]').fill('Rua de Teste, 100, Osasco, SP');
  await intakeForm.locator('[name="services"]').fill('Corte\nBarba');
  await intakeForm.locator('[name="no_site"]').check();
  await intakeForm.locator('[name="consent"]').check();
  await intakeForm.getByRole('button', {name:'Solicitar minha demonstração'}).click();
  await page.getByRole('heading', {name:'Barbearia Fixture Segura', exact:true}).waitFor({timeout:8000}).catch(async error => {
    report.intakeDebug = {url:page.url(), text:(await page.locator('body').innerText()).slice(0,1200)};
    throw error;
  });
  report.intakeOrigin = (await intakeHeadersPromise).origin || null;
  assert.equal(report.intakeOrigin, url, 'Native intake form should submit with its same-origin Origin header');
  await page.getByText('aguardando confirmação', {exact:false}).first().waitFor();
  await page.getByText('A Nexite vai confirmar seus dados pelo telefone informado antes de gerar a demonstração.', {exact:false}).waitFor();
  assert.equal(await page.locator('a[href^="https://wa.me/"]').count(),0);
  checked('Public intake creates a private portal with unverified facts and assisted verification when WhatsApp is not configured');

  const created = await page.request.post(`${url}/api/leads`, {
    headers:{'X-Vitrine-Request':'1','Content-Type':'application/json'},
    data:{name:'Barbearia Layout Fixture',city:'Osasco',segment:'Barbearias',phone:''},
  });
  assert.equal(created.status(), 200);
  const lead = await created.json();
  await page.goto(`${url}/#leads`);
  await page.getByRole('heading', {name:'Oportunidades', exact:true}).waitFor();
  await page.locator(`[data-action="detail"][data-id="${lead.id}"]`).first().click();
  const dialog = page.locator('#modal');
  const detailDisclosure = dialog.locator('details.commerce-detail');
  await detailDisclosure.locator('summary').click();
  await detailDisclosure.locator('[name="layout"]').selectOption('editorial');
  await detailDisclosure.getByRole('button', {name:'Salvar composição', exact:true}).click();
  await page.getByText('Composição visual salva.', {exact:true}).waitFor();
  await dialog.locator('details.commerce-detail summary').click();
  const queued = page.waitForResponse(response => response.url().endsWith('/api/commerce/queue') && response.request().method() === 'POST');
  await dialog.locator('[data-commerce="queue"]').click();
  assert.equal((await queued).status(), 200);
  await page.getByText('Oportunidade colocada na fila.', {exact:true}).waitFor();
  const afterQueue = await (await page.request.get(`${url}/api/state`)).json();
  assert(afterQueue.commerce.tasks.some(task => task.lead_id === lead.id && task.status === 'queued'));
  checked('Detail modal saves the selected layout and queues the opportunity');
  await noOverflow(page, '390px detail modal and commerce controls');

  assert.deepEqual(report.errors, []);
  report.passed = true;
})().catch(error => {
  report.passed = false;
  report.failure = error.stack || String(error);
  process.exitCode = 1;
}).finally(async () => {
  if (browser) await browser.close();
  child.kill();
  await new Promise(resolve => child.exitCode !== null ? resolve() : child.once('exit', resolve));
  fs.writeFileSync(path.join(reports, 'commerce-audit.json'), JSON.stringify(report, null, 2));
  fs.rmSync(temporary, {recursive:true, force:true});
  console.log(JSON.stringify({passed:report.passed, checks:report.checks.length, errors:report.errors, failure:report.failure, report:path.join(reports, 'commerce-audit.json')}, null, 2));
});
