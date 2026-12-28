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
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: 'dark' });
    const page = await ctx.newPage();

    const shot = async (name) => {
      await page.waitForTimeout(1000); // the curves and the figures of the first refresh
      await page.screenshot({ path: path.join(OUT_DIR, `6.12-${name}.png`) });
    };
    // Opens a page, and one of its tabs; ready: something that is there once the page is filled
    const open = async (tab, sub, ready, text) => {
      await page.click(`.nav-btn[data-tab="${tab}"]`);
      if (sub) await page.click(sub);
      await page.locator(ready, { hasText: text }).first().waitFor({ state: 'visible', timeout: 5000 });
    };

    // owrt=1: the pages of the Linux 6.12 system. The pictures of Tenda's Linux 4.9 (pro-*.png) are no longer made
    await page.goto(baseUrl + '?owrt=1', { waitUntil: 'networkidle' });
    await page.waitForSelector('#app-shell:not([hidden])');
    await open('overview', '', '#page-title', 'Overview');
    await page.waitForTimeout(4000); // the traffic needs two readings
    await shot('overview-dark-en');

    await page.selectOption('#lang-select', 'fr');
    await page.click('#theme-btn');
    await page.locator('#page-title', { hasText: 'Vue d’ensemble' }).waitFor({ state: 'visible', timeout: 5000 });
    await shot('overview-light-fr');
    await page.click('#theme-btn');
    await page.selectOption('#lang-select', 'en');

    await open('clients', '', '#cli-tbody', '.lan');
    await shot('clients-dark-en');
    await open('wifi', '', '#radios-grid', 'Channel 36');
    await shot('wifi-dark-en');
    await open('system', '', '#daemon-badges', 'Direct kernel');
    await shot('system-dark-en');
    await open('homeassistant', '', '#tab-homeassistant', 'Connected');
    await shot('homeassistant-dark-en');

    console.log('Captured 6 screenshots in', OUT_DIR);
  } finally {
    await browser.close();
    srv.close();
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
