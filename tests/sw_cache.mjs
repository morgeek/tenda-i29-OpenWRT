// Service worker behaviour test (localhost = secure context, SW allowed over http).
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

const ROOT = process.env.SITE_DIR;            // contains pro/ (the /pro/ app shell)
let version = 'v1';
let up = true;
const server = http.createServer((req, res) => {
  if (!up) { req.socket.destroy(); return; }
  const u = new URL(req.url, 'http://x');
  if (u.pathname === '/pro/version.txt') { res.end(version); return; }     // non-asset path
  if (u.pathname === '/pro/app.js') { res.setHeader('Content-Type', 'text/javascript'); res.end(`window.APPV='${version}';`); return; }
  let p = path.join(ROOT, u.pathname === '/pro/' ? '/pro/index.html' : u.pathname);
  if (!fs.existsSync(p)) { res.statusCode = 404; res.end('nf'); return; }
  const ext = path.extname(p);
  res.setHeader('Content-Type', { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.json': 'application/json' }[ext] || 'application/octet-stream');
  res.end(fs.readFileSync(p));
});
await new Promise(r => server.listen(8765, r));
const assert = (c, m) => { if (!c) { console.error('FAIL:', m); process.exit(1); } };

const browser = await chromium.launch();
const page = await (await browser.newContext()).newPage();
await page.goto('http://localhost:8765/pro/');
await page.evaluate(async () => { await navigator.serviceWorker.register('sw.js'); await navigator.serviceWorker.ready; });
await page.reload();
await page.waitForFunction(() => navigator.serviceWorker.controller !== null);

// 1. Network-first: a new app.js is served on the very next load (no stale version)
const appv = () => page.evaluate(async () => (await (await fetch('app.js')).text()));
assert((await appv()).includes("'v1'"), 'initial app.js');
version = 'v2';
assert((await appv()).includes("'v2'"), 'network-first: updated app.js must be served immediately');

// 2. Non-asset GET paths are never cached
await page.evaluate(() => fetch('version.txt'));
const cachedNonAsset = await page.evaluate(async () => {
  for (const k of await caches.keys()) { if (await (await caches.open(k)).match('version.txt')) return true; }
  return false;
});
assert(!cachedNonAsset, 'non-asset path must not be cached');

// 3. Offline fallback: router unreachable -> cached app shell still served
up = false;
const off = await page.evaluate(async () => { try { return await (await fetch('app.js')).text(); } catch (e) { return 'ERR ' + e; } });
assert(off.includes("'v2'"), 'offline fallback must serve last cached app.js, got: ' + off);
const offIdx = await page.evaluate(async () => { try { return (await fetch('index.html')).status; } catch (e) { return 'ERR'; } });
assert(offIdx === 200, 'offline fallback must serve cached index.html');

console.log('Service worker test PASSED (network-first, asset-only cache, offline fallback)');
await browser.close();
server.close();
