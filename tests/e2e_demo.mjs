import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'playwright');

const SITE_DIR = path.resolve(process.env.SITE_DIR || '_site');
const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.json': 'application/json; charset=utf-8'
};

function startStaticServer() {
  const srv = http.createServer((req, res) => {
    const clean = decodeURIComponent((req.url || '/').split('?')[0]);
    const rel = clean === '/' ? 'index.html' : clean.replace(/^\/+/, '');
    const target = path.resolve(SITE_DIR, rel);
    if (!target.startsWith(SITE_DIR + path.sep) && target !== SITE_DIR) {
      res.writeHead(403);
      return res.end('Forbidden');
    }
    fs.readFile(target, (err, data) => {
      if (err) {
        res.writeHead(404);
        return res.end('Not found');
      }
      res.writeHead(200, { 'Content-Type': MIME[path.extname(target)] || 'application/octet-stream' });
      res.end(data);
    });
  });
  return new Promise((resolve) => srv.listen(0, '127.0.0.1', () => resolve(srv)));
}

async function main() {
  const srv = await startStaticServer();
  const port = srv.address().port;
  const baseUrl = `http://127.0.0.1:${port}/`;
  const browser = await chromium.launch({ headless: true });

  const consoleErrs = [];
  const pageErrs = [];
  const httpErrs = [];

  try {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await ctx.newPage();

    page.on('console', (m) => { if (m.type() === 'error') consoleErrs.push(m.text()); });
    page.on('pageerror', (e) => pageErrs.push(e.message));
    page.on('response', (r) => { if (r.status() >= 400 && r.url().startsWith(baseUrl)) httpErrs.push(`${r.status()} ${r.url()}`); });

    await page.goto(baseUrl, { waitUntil: 'networkidle' });
    await page.waitForSelector('#app-shell:not([hidden])');
    await page.waitForFunction(() => (document.querySelector('#ping-badges')?.textContent || '').includes('192.168.1.1'));

    // 1. Overview: SmokePing badges, 3 SVG charts, daemon v2.0.0
    const pingTxt = await page.textContent('#ping-badges');
    assert(pingTxt.includes('GW 192.168.1.1') && pingTxt.includes('WAN 1.1.1.1'), `Missing ping badges: ${pingTxt}`);
    for (const id of ['#chart-tp', '#chart-tc', '#chart-ping']) {
      const polyCount = await page.locator(`${id} polyline`).count();
      assert(polyCount >= 2, `${id} missing spark polylines (got ${polyCount})`);
    }
    const svcTxt = await page.textContent('#svc-badges');
    assert(svcTxt.includes('v2.0.0'), `Expected v2.0.0 in #svc-badges, got: ${svcTxt}`);

    // 2. Command Palette (Cmd+K / button) + hyphenless 'wifi' filter + Escape
    await page.click('#cmdk-btn');
    await page.waitForSelector('#cmdk-dialog[open]');
    await page.fill('#cmdk-input', 'wifi');
    const cmdItems = await page.locator('#cmdk-list .cmdk-item').allTextContents();
    assert(cmdItems.some((s) => s.toLowerCase().includes('wi-fi')), `Expected Wi-Fi items, got ${JSON.stringify(cmdItems)}`);
    await page.keyboard.press('Escape');
    const cmdOpenAfterEsc = await page.locator('#cmdk-dialog').evaluate((el) => el.open);
    assert.equal(cmdOpenAfterEsc, false, '#cmdk-dialog did not close on Escape');

    // 3. Kiosk Mode toggle on & off
    await page.click('#kiosk-btn');
    assert(await page.evaluate(() => document.body.classList.contains('is-kiosk')), 'Kiosk failed to activate');
    await page.click('#kiosk-btn');
    assert(!(await page.evaluate(() => document.body.classList.contains('is-kiosk'))), 'Kiosk failed to deactivate');

    // 4. Clients view: Mini-IDS & action buttons
    await page.click('.nav-btn[data-tab="clients"]');
    await page.waitForSelector('#ids-bar');
    assert(await page.isVisible('#ids-approve-btn') && await page.isVisible('#ids-clear-btn'), 'Mini-IDS buttons missing');

    // 5. Wi-Fi view: topbar single-line, Band Steering, Wi-Fi Night Schedule, RF scan + FR translation
    await page.click('.nav-btn[data-tab="wifi"]');
    await page.waitForSelector('#steer-form');
    await page.waitForSelector('#wsched-form');
    const outBox = await page.locator('#logout-btn').boundingBox();
    const pillBox = await page.locator('#live-pill').boundingBox();
    assert(outBox && outBox.height <= 36 && pillBox && pillBox.height <= 36, `Topbar wrapped: logout=${outBox?.height} pill=${pillBox?.height}`);

    await page.click('#rf-24-btn');
    await page.waitForFunction(() => (document.querySelector('#rf-channels')?.textContent || '').includes('Ch 1'));

    // Check all 4 locales cleanly + FR RF scan live translation
    for (const [code, expectedTitle] of [['fr', 'Wi-Fi, VLAN & RF'], ['de', 'WLAN, VLAN & RF'], ['es', 'Wi-Fi, VLAN y RF']]) {
      await page.selectOption('#lang-select', code);
      const ttl = await page.textContent('#page-title');
      assert.equal(ttl.trim(), expectedTitle, `Unexpected title for ${code}: ${ttl}`);
      if (code === 'fr') {
        const rfTxt = await page.textContent('#rf-channels');
        assert(rfTxt.includes('Canal 36'), `Expected French RF channel label, got: ${rfTxt}`);
      }
    }
    await page.selectOption('#lang-select', 'en');

    // 6. System view: daemon nl80211 zero-fork & hardware caps + remote syslog fields
    await page.click('.nav-btn[data-tab="system"]');
    await page.waitForSelector('#daemon-badges');
    await page.waitForFunction(() => (document.querySelector('#daemon-badges')?.textContent || '').includes('nl80211'));
    const dTxt = await page.textContent('#daemon-badges');
    assert(dTxt.includes('nl80211 Zero-Fork') && dTxt.includes('MTLK') && dTxt.includes('PPA'), `Missing daemon caps: ${dTxt}`);
    assert(await page.isVisible('#sys-logip') && await page.isVisible('#upd-check-btn'), 'System remote syslog/update missing');

    // 7. Security view: anonymized diag, restore backup, custom TLS form
    await page.click('.nav-btn[data-tab="security"]');
    await page.waitForSelector('#tls-form');
    assert(await page.isVisible('#diag-anon-btn') && await page.isVisible('#restore-btn'), 'Security buttons missing');

    assert.deepEqual(consoleErrs, [], `Console errors: ${consoleErrs.join('; ')}`);
    assert.deepEqual(pageErrs, [], `Uncaught pageerrors: ${pageErrs.join('; ')}`);
    assert.deepEqual(httpErrs, [], `HTTP >=400 errors: ${httpErrs.join('; ')}`);

    console.log('Playwright E2E demo suite PASSED (0 console/page/HTTP errors, 4 locales, all views verified).');
  } finally {
    await browser.close();
    srv.close();
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
