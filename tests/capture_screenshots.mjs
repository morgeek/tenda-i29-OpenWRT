import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'playwright');

const SITE_DIR = path.resolve(process.env.SITE_DIR || '_site');
const OUT_DIR = path.resolve(process.env.OUT_DIR || 'docs/screenshots');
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
      if (err) { res.writeHead(404); return res.end('Not found'); }
      res.writeHead(200, { 'Content-Type': MIME[path.extname(target)] || 'application/octet-stream' });
      res.end(data);
    });
  });
  return new Promise((resolve) => srv.listen(0, '127.0.0.1', () => resolve(srv)));
}

async function main() {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const srv = await startStaticServer();
  const baseUrl = `http://127.0.0.1:${srv.address().port}/`;
  const browser = await chromium.launch({ headless: true, executablePath: process.env.PW_EXEC || undefined });

  try {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const page = await ctx.newPage();

    // 1. Overview Dark EN
    await page.goto(baseUrl, { waitUntil: 'networkidle' });
    await page.waitForSelector('#app-shell:not([hidden])');
    await page.locator('#topo-svg .topo-clickable').first().waitFor({ state: 'visible', timeout: 5000 });
    await page.locator('#live-ev-tbody', { hasText: 'Joined' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.screenshot({ path: path.join(OUT_DIR, 'pro-overview-dark-en.png') });

    // 2. Overview Light FR
    await page.selectOption('#lang-select', 'fr');
    await page.click('#theme-btn');
    await page.locator('#page-title', { hasText: 'Vue d’ensemble' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.screenshot({ path: path.join(OUT_DIR, 'pro-overview-light-fr.png') });

    // Reset to Dark EN for remaining screenshots
    await page.click('#theme-btn');
    await page.selectOption('#lang-select', 'en');
    await page.locator('#page-title', { hasText: 'Overview' }).waitFor({ state: 'visible', timeout: 5000 });

    // 3. Clients Dark EN (with HE audit populated)
    await page.click('.nav-btn[data-tab="clients"]');
    await page.locator('#cli-tbody', { hasText: '.lan' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.click('#he-audit-btn');
    await page.locator('#he-audit-tbody', { hasText: '802.11ax' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.screenshot({ path: path.join(OUT_DIR, 'pro-clients-dark-en.png') });

    // 4. Wi-Fi & RF Dark EN (with Guided Troubleshooter populated)
    await page.click('.nav-btn[data-tab="wifi"]');
    await page.locator('#radios-grid .badge', { hasText: 'RF A' }).first().waitFor({ state: 'visible', timeout: 5000 });
    await page.click('#wsub-tab-rf');
    await page.click('#btn-rf-diag');
    await page.locator('#rf-diag-list .alert-item').first().waitFor({ state: 'visible', timeout: 5000 });
    await page.screenshot({ path: path.join(OUT_DIR, 'pro-wifi-dark-en.png') });

    // 5. System Dark EN (3-sensor thermal & CPUfreq + daemon stats)
    await page.click('.nav-btn[data-tab="system"]');
    await page.locator('#cpu-prof-badges', { hasText: 'RF 2.4G' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.locator('#daemon-badges', { hasText: 'Direct kernel' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.screenshot({ path: path.join(OUT_DIR, 'pro-system-dark-en.png') });

    // 6. Security Dark EN
    await page.click('.nav-btn[data-tab="security"]');
    await page.click('#ssub-tab-audit');
    await page.locator('#ndr-card', { hasText: '192.168.1.1' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.screenshot({ path: path.join(OUT_DIR, 'pro-security-dark-en.png') });

    console.log('Captured 6 updated screenshots in', OUT_DIR);
  } finally {
    await browser.close();
    srv.close();
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
