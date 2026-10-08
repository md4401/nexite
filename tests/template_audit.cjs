const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');
const {spawnSync} = require('node:child_process');
const {chromium} = require(process.env.VITRINE_PLAYWRIGHT || 'playwright');

const root = path.resolve(__dirname, '..');
const output = path.join(root, 'test-output');
const reports = path.join(root, 'reports');
fs.mkdirSync(output, {recursive: true});
fs.mkdirSync(reports, {recursive: true});
const temporary = fs.mkdtempSync(path.join(os.tmpdir(), 'vitrine-template-audit-'));
const report = {mode: 'isolated-site-factory', passed: false, checks: [], screenshots: [], errors: [], viewports: []};
const checked = (text) => report.checks.push(text);
const segments = ['Barbearias', 'Pet shops', 'Clínica odontológica', 'Restaurantes'];
const layouts = ['classic', 'editorial', 'minimal'];
const viewports = [
  {width: 1440, height: 1000},
  {width: 768, height: 1024},
  {width: 390, height: 844},
  {width: 320, height: 800},
];

const pngDataUrl = async (page, width, height, colors, label) => page.evaluate(({width, height, colors, label}) => {
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext('2d');
  context.fillStyle = colors[0]; context.fillRect(0, 0, width, height);
  context.fillStyle = colors[1]; context.fillRect(width * .08, height * .12, width * .84, height * .76);
  context.fillStyle = colors[0];
  context.beginPath(); context.arc(width * .5, height * .42, Math.min(width, height) * .2, 0, Math.PI * 2); context.fill();
  context.fillStyle = colors[2];
  context.font = `bold ${Math.max(18, Math.round(Math.min(width, height) * .07))}px sans-serif`;
  context.textAlign = 'center'; context.textBaseline = 'middle'; context.fillText(label, width * .5, height * .78, width * .8);
  return canvas.toDataURL('image/png');
}, {width, height, colors, label});

function visualKit() {
  const metadata = [
    {id: 'audit-logo', kind: 'logo', width: 960, height: 640, alt: 'Marca sintética de auditoria'},
    {id: 'audit-cover', kind: 'photo', width: 1000, height: 600, alt: 'Capa sintética de auditoria'},
    {id: 'audit-gallery', kind: 'photo', width: 900, height: 650, alt: 'Foto sintética da galeria'},
  ];
  const assets = metadata.map((asset, index) => {
    const hash = String(index + 1).repeat(64).slice(0, 64);
    return {...asset, mime: 'image/webp', hash, storage_key: `${hash}.webp`,
      identity_confirmed: true, identity_evidence: 'Fixture sintética local',
      permission_confirmed: true, permission_evidence: 'Fixture sintética local', source_url: ''};
  });
  return {assets, selection: {logo: 'audit-logo', cover: 'audit-cover', gallery: ['audit-gallery']},
    palette: {background: '#F7F5F0', text: '#202821', accent: '#165C3B', panel: '#EAE5DA', confirmed: true}};
}

function stressName(segment) {
  const prefix = {Barbearias: 'Barbearia', 'Pet shops': 'PetShop', 'Clínica odontológica': 'Clinica', Restaurantes: 'Restaurante'}[segment];
  const name = (prefix + 'Supercalifragilistica'.repeat(8)).slice(0, 101);
  assert.equal(name.length, 101);
  return name;
}

function stressService() {
  const service = ('AtendimentoSupercalifragilisticamenteEspecializado').repeat(4).slice(0, 137);
  assert.equal(service.length, 137);
  return service;
}

function makeLead(segment, layout) {
  const name = stressName(segment);
  const service = stressService();
  const about = ('Apresentação sintética longa para conferir a quebra de texto e o espaço da seção sobre. ').repeat(5).trim();
  assert(about.length > 240);
  return {name, segment, layout, demo: false, visual: visualKit(), facts: [
    {field: 'name', value: name, verified: true},
    {field: 'address', value: 'Rua Sintética, 100, Osasco', verified: true},
    {field: 'services', value: service, verified: true},
    {field: 'phone', value: '+55 (11) 99999-1234', verified: true},
    {field: 'about', value: about, verified: true},
  ]};
}

function makeFallbackLead(segment, layout) {
  const name = stressName(segment);
  return {name, segment, layout, demo: false, facts: [
    {field: 'name', value: name, verified: true},
    {field: 'address', value: 'Rua Sintética, 100, Osasco', verified: true},
    {field: 'services', value: stressService(), verified: true},
    {field: 'phone', value: '+55 (11) 99999-1234', verified: true},
    {field: 'about', value: 'Texto curto de apresentação.', verified: true},
  ]};
}

const pythonRender = String.raw`
import json, pathlib, sys
from site_factory import render_site
root = pathlib.Path(sys.argv[1])
specs = json.load(sys.stdin)
for spec in specs:
    page = render_site(spec['lead'], asset_urls={
        'audit-logo': '/assets/audit-logo.png',
        'audit-cover': '/assets/audit-cover.png',
        'audit-gallery': '/assets/audit-gallery.png',
    })
    (root / spec['file']).write_text(page, encoding='utf-8')
`;

function generatePages() {
  fs.mkdirSync(path.join(temporary, 'assets'), {recursive: true});
  const specs = [];
  for (let segmentIndex = 0; segmentIndex < segments.length; segmentIndex++) {
    for (let layoutIndex = 0; layoutIndex < layouts.length; layoutIndex++) {
      const slug = `${segmentIndex}-${layouts[layoutIndex]}`;
      specs.push({file: `${slug}.html`, lead: makeLead(segments[segmentIndex], layouts[layoutIndex])});
    }
  }
  for (let segmentIndex = 0; segmentIndex < segments.length; segmentIndex++) {
    for (const layout of layouts) {
      specs.push({file: `fallback-${segmentIndex}-${layout}.html`, lead: makeFallbackLead(segments[segmentIndex], layout)});
    }
  }
  const result = spawnSync(process.env.VITRINE_PYTHON || 'python', ['-c', pythonRender, temporary], {
    cwd: root, input: JSON.stringify(specs), encoding: 'utf8', windowsHide: true,
  });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(`render_site failed: ${result.stderr || result.stdout}`);
}

function startStaticServer() {
  const mime = {'.html': 'text/html; charset=utf-8', '.png': 'image/png'};
  const server = http.createServer((request, response) => {
    let pathname;
    try { pathname = decodeURIComponent(new URL(request.url, 'http://127.0.0.1').pathname); }
    catch { response.writeHead(400).end(); return; }
    const file = path.resolve(temporary, `.${pathname}`);
    if (!file.startsWith(temporary + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) {
      response.writeHead(404).end(); return;
    }
    response.writeHead(200, {'Content-Type': mime[path.extname(file)] || 'application/octet-stream', 'Cache-Control': 'no-store'});
    fs.createReadStream(file).pipe(response);
  });
  return new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => {
      server.removeListener('error', reject);
      resolve({server, url: `http://127.0.0.1:${server.address().port}`});
    });
  });
}

async function assertNoOverflow(page, label) {
  const size = await page.evaluate(() => ({width: innerWidth, scrollWidth: document.documentElement.scrollWidth,
    bodyWidth: document.body.scrollWidth}));
  assert(size.scrollWidth <= size.width + 1, `${label}: document overflows (${size.scrollWidth}px > ${size.width}px)`);
  assert(size.bodyWidth <= size.width + 1, `${label}: body overflows (${size.bodyWidth}px > ${size.width}px)`);
  checked(`${label}: no horizontal overflow`);
}

async function checkFocusAndActions(page, label) {
  const skip = page.locator('a[href="#conteudo"]').first();
  assert.equal(await skip.count(), 1, `${label}: skip link #conteudo is missing`);
  await page.keyboard.press('Tab');
  assert.equal(await page.evaluate(() => document.activeElement?.getAttribute('href')), '#conteudo', `${label}: skip link is not first in keyboard order`);
  const skipStyle = await skip.evaluate((element) => {
    const rect = element.getBoundingClientRect();
    const style = getComputedStyle(element);
    return {visible: rect.width > 0 && rect.height > 0 && rect.top < innerHeight && rect.bottom > 0,
      display: style.display, visibility: style.visibility, outlineStyle: style.outlineStyle,
      outlineWidth: style.outlineWidth, boxShadow: style.boxShadow};
  });
  assert(skipStyle.visible && skipStyle.display !== 'none' && skipStyle.visibility !== 'hidden', `${label}: skip link is not visible on focus`);
  assert((skipStyle.outlineStyle !== 'none' && parseFloat(skipStyle.outlineWidth) > 0) || skipStyle.boxShadow !== 'none', `${label}: keyboard focus has no visible indicator`);
  await page.keyboard.press('Enter');
  // The address changes a moment after the key press; without waiting, a slower machine reads the old one.
  await page.waitForURL(url => url.hash === '#conteudo', {timeout: 5000}).catch(() => {});
  assert.equal(new URL(page.url()).hash, '#conteudo', `${label}: skip link did not target main content`);
  const cta = page.locator('.hero-cta').first();
  assert(await cta.isVisible(), `${label}: primary contact action is not visible`);
  assert.equal(await cta.getAttribute('href'), 'tel:+5511999991234', `${label}: primary contact action has the wrong destination`);
  assert((await cta.innerText()).trim().length > 0, `${label}: primary contact action has no accessible name`);
  checked(`${label}: skip link, keyboard focus, and primary contact action`);
}

async function checkAnchors(page, label, {gallery = true, about = true} = {}) {
  const anchors = await page.locator('header nav a[href^="#"]').evaluateAll((links) => links.map(link => link.getAttribute('href')));
  assert(anchors.includes('#servicos'), `${label}: services anchor missing`);
  assert(anchors.includes('#visite'), `${label}: contact anchor missing`);
  assert.equal(anchors.includes('#fotos'), gallery, `${label}: unexpected gallery navigation state`);
  assert.equal(anchors.includes('#sobre'), about, `${label}: unexpected about navigation state`);
  const order = await page.evaluate(() => {
    const services = document.querySelector('#servicos');
    const about = document.querySelector('#sobre');
    return !about || Boolean(services.compareDocumentPosition(about) & Node.DOCUMENT_POSITION_FOLLOWING);
  });
  assert(order, `${label}: services section must precede about`);
  for (const href of anchors) {
    const link = page.locator(`header nav a[href="${href}"]`).first();
    assert(await link.isVisible(), `${label}: ${href} link is hidden`);
    await link.click();
    const visible = await page.evaluate((href) => {
      const section = document.querySelector(href);
      const heading = section?.querySelector('h2');
      if (!heading) return false;
      const rect = heading.getBoundingClientRect();
      const header = document.querySelector('.top');
      const head = header?.getBoundingClientRect();
      const fixedHeader = header && ['fixed', 'sticky'].includes(getComputedStyle(header).position);
      return rect.width > 0 && rect.height > 0 && rect.top >= -1 && rect.bottom <= innerHeight + 1
        && (!fixedHeader || !head || head.bottom <= 0 || rect.top >= head.bottom - 1);
    }, href);
    assert(visible, `${label}: ${href} did not bring its heading into view without header overlap`);
  }
  checked(`${label}: section anchors, visible headings, and service/about order`);
}

async function main() {
  let browser;
  let server;
  let baseUrl;
  try {
    generatePages();
    browser = await chromium.launch({headless: true, ...(process.env.VITRINE_BROWSER_CHANNEL ? {channel: process.env.VITRINE_BROWSER_CHANNEL} : {})});
    const fixturePage = await browser.newPage();
    await fixturePage.goto('data:text/html,<canvas></canvas>');
    const fixtures = [
      ['audit-logo.png', 960, 640, ['#205C42', '#F7F5F0', '#202821'], 'LOGO'],
      ['audit-cover.png', 1000, 600, ['#6C4FA1', '#F7F5F0', '#202821'], 'CAPA'],
      ['audit-gallery.png', 900, 650, ['#B56B32', '#F7F5F0', '#202821'], 'GALERIA'],
    ];
    for (const [filename, width, height, colors, label] of fixtures) {
      const dataUrl = await pngDataUrl(fixturePage, width, height, colors, label);
      fs.writeFileSync(path.join(temporary, 'assets', filename), Buffer.from(dataUrl.split(',')[1], 'base64'));
    }
    await fixturePage.close();
    const started = await startStaticServer();
    server = started.server;
    baseUrl = started.url;
    const context = await browser.newContext({viewport: {width: 1440, height: 1000}});
    const page = await context.newPage();
    page.on('pageerror', error => report.errors.push(error.message));
    page.on('console', message => { if (message.type() === 'error') report.errors.push(message.text()); });
    page.on('request', request => { if (!request.url().startsWith(baseUrl)) report.errors.push(`Unexpected external request: ${request.url()}`); });
    page.on('requestfailed', request => report.errors.push(`Request failed: ${request.url()} (${request.failure()?.errorText || 'unknown'})`));
    page.on('response', response => { if (response.status() >= 400) report.errors.push(`HTTP ${response.status()}: ${response.url()}`); });

    for (let segmentIndex = 0; segmentIndex < segments.length; segmentIndex++) {
      for (const layout of layouts) {
        const label = `${segments[segmentIndex]} / ${layout}`;
        const file = `${segmentIndex}-${layout}.html`;
        for (const viewport of viewports) {
          await page.setViewportSize(viewport);
          await page.goto(`${baseUrl}/${file}`);
          await page.addStyleTag({content: 'html{scroll-behavior:auto!important}'});
          const pageLabel = `${label} @ ${viewport.width}x${viewport.height}`;
          report.viewports.push({segment: segments[segmentIndex], layout, ...viewport});
          await assertNoOverflow(page, pageLabel);
          await page.locator('img').evaluateAll(images => images.forEach(image => { image.loading = 'eager'; }));
          try {
            await page.waitForFunction(() => [...document.images].every(image => image.complete && image.naturalWidth > 0), null, {timeout: 6000});
          } catch (error) {
            report.errors.push(`Image states for ${pageLabel}: ${JSON.stringify(await page.locator('img').evaluateAll(images => images.map(image => ({src: image.currentSrc, complete: image.complete, naturalWidth: image.naturalWidth}))))}`);
            throw error;
          }
          const imageCheck = await page.evaluate(() => ({count: document.images.length, gallery: document.querySelectorAll('.gallery img').length,
            cover: document.querySelector('.hero-visual img')?.naturalWidth, logo: document.querySelector('.brand img')?.naturalWidth,
            palette: getComputedStyle(document.documentElement).getPropertyValue('--paper').trim()}));
          assert.equal(imageCheck.count, 3, `${pageLabel}: expected logo, cover, and gallery images`);
          assert.equal(imageCheck.gallery, 1, `${pageLabel}: gallery image missing`);
          assert.equal(imageCheck.cover, 1000, `${pageLabel}: cover was not decoded at its source dimensions`);
          assert(imageCheck.logo > 0, `${pageLabel}: logo did not decode`);
          assert.equal(imageCheck.palette.toUpperCase(), '#F7F5F0', `${pageLabel}: confirmed custom palette was not applied`);
          checked(`${pageLabel}: synthetic visual kit decoded and palette applied`);
          await checkFocusAndActions(page, pageLabel);
          await checkAnchors(page, pageLabel);
          if (viewport.width === 390 && viewport.height === 844) {
            const screenshot = `template-${segmentIndex}-${layout}.png`;
            await page.screenshot({path: path.join(output, screenshot), fullPage: true});
            report.screenshots.push(screenshot);
          }
        }
      }
    }
    for (let segmentIndex = 0; segmentIndex < segments.length; segmentIndex++) {
      for (const layout of layouts) {
        for (const viewport of viewports) {
          await page.setViewportSize(viewport);
          await page.goto(`${baseUrl}/fallback-${segmentIndex}-${layout}.html`);
          await page.addStyleTag({content: 'html{scroll-behavior:auto!important}'});
          const label = `No visual kit / ${segments[segmentIndex]} / ${layout} @ ${viewport.width}x${viewport.height}`;
          report.viewports.push({segment: segments[segmentIndex], layout, case: 'fallback-no-kit', ...viewport});
          await assertNoOverflow(page, label);
          const fallback = await page.evaluate(() => ({images: document.images.length,
            noCover: Boolean(document.querySelector('.hero.no-cover')),
            heroImage: Boolean(document.querySelector('.hero-visual img')),
            intro: document.querySelector('.intro')?.textContent.trim() || '', gallery: Boolean(document.querySelector('#fotos')),
            about: Boolean(document.querySelector('#sobre')),
            paper: getComputedStyle(document.documentElement).getPropertyValue('--paper').trim()}));
          assert.equal(fallback.images, 0, `${label}: fallback unexpectedly shows images`);
          assert(fallback.noCover && !fallback.heroImage, `${label}: fallback should have a no-cover hero without a broken image`);
          assert(fallback.intro.includes('Texto curto de '), `${label}: short bio should remain as the intro`);
          assert.equal(fallback.gallery, false, `${label}: fallback has an empty gallery section`);
          assert.equal(fallback.about, false, `${label}: short bio should not create an about section`);
          assert.notEqual(fallback.paper.toUpperCase(), '#F7F5F0', `${label}: custom palette leaked into no-kit fallback`);
          checked(`${label}: no-kit visual fallback`);
          await checkFocusAndActions(page, label);
          await checkAnchors(page, label, {gallery: false, about: false});
          if (viewport.width === 390 && viewport.height === 844) {
            const screenshot = `template-fallback-${segmentIndex}-${layout}.png`;
            await page.screenshot({path: path.join(output, screenshot), fullPage: true});
            report.screenshots.push(screenshot);
          }
        }
      }
    }
    assert.deepEqual(report.errors, [], `Browser reported errors: ${report.errors.join('; ')}`);
    checked('No browser console errors, page errors, or external requests');
    report.passed = true;
  } finally {
    if (browser) await browser.close().catch(() => {});
    if (server) await new Promise(resolve => server.close(() => resolve()));
    fs.writeFileSync(path.join(reports, 'template-audit.json'), JSON.stringify(report, null, 2) + '\n');
    fs.rmSync(temporary, {recursive: true, force: true});
  }
}

main().catch(error => {
  report.failure = error.stack || String(error);
  report.passed = false;
  fs.writeFileSync(path.join(reports, 'template-audit.json'), JSON.stringify(report, null, 2) + '\n');
  process.stderr.write(`${report.failure}\n`);
  process.exitCode = 1;
});
