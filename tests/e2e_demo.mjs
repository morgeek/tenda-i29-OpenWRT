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

// Find and measure the cell in one step: a table is drawn again when its data comes, and a removed cell has no style
async function cellDisplay(page, selector) {
  const handle = await page.waitForFunction((sel) => {
    const td = document.querySelector(sel);
    return td && getComputedStyle(td).display;
  }, selector, { timeout: 5000 });
  return handle.jsonValue();
}

async function main() {
  const srv = await startStaticServer();
  const port = srv.address().port;
  const baseUrl = `http://127.0.0.1:${port}/`;
  const browser = await chromium.launch({ headless: true, executablePath: process.env.PW_EXEC || undefined });

  const consoleErrs = [];
  const pageErrs = [];
  const httpErrs = [];

  try {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, locale: 'en-US' });
    const page = await ctx.newPage();

    page.on('console', (m) => { if (m.type() === 'error') consoleErrs.push(m.text()); });
    page.on('pageerror', (e) => pageErrs.push(e.message));
    page.on('response', (r) => { if (r.status() >= 400 && r.url().startsWith(baseUrl)) httpErrs.push(`${r.status()} ${r.url()}`); });

    await page.goto(baseUrl, { waitUntil: 'networkidle' });
    await page.waitForSelector('#app-shell:not([hidden])');
    await page.locator('#ping-badges', { hasText: '192.168.1.1' }).waitFor({ state: 'visible', timeout: 5000 });

    // 1. Overview: i29 Pro branding, KPI tiles in rows of three, Live SVG Topology, SmokePing, v2.1.0
    const title = await page.title();
    assert(title.includes('i29 Pro') && !/OpenWrt Pro|Morgeek/.test(title), `Unexpected title: ${title}`);
    assert.equal((await page.textContent('.side-title')).trim(), 'i29 Pro');
    const kpiBoxes = await page.locator('#tab-overview .kpi-grid .kpi').evaluateAll((els) => els.map((e) => {
      const r = e.getBoundingClientRect();
      return { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width) };
    }));
    assert.equal(kpiBoxes.length, 5, 'Expected 5 KPI cards');
    assert(Math.abs(kpiBoxes[0].y - kpiBoxes[2].y) < 4 && Math.abs(kpiBoxes[3].y - kpiBoxes[4].y) < 4 && kpiBoxes[3].y > kpiBoxes[0].y && kpiBoxes[4].x > kpiBoxes[3].x, `Expected rows of three KPI cards, got ${JSON.stringify(kpiBoxes)}`);

    // RJ45 link: gigabit on LAN0, LAN1 unused and not reported as a fault
    const linkBadges = await page.locator('#kpi-link .badge').evaluateAll((els) => els.map((e) => ({ t: e.textContent, c: e.className })));
    assert.equal(linkBadges.length, 2, `Expected 2 RJ45 sockets, got ${JSON.stringify(linkBadges)}`);
    assert(linkBadges[0].t === 'LAN0/PoE: 1 Gb/s Full' && linkBadges[0].c.includes('badge-ok'), `Unexpected LAN0 link: ${JSON.stringify(linkBadges[0])}`);
    assert(linkBadges[1].t.startsWith('LAN1: ') && !/badge-(warn|bad)/.test(linkBadges[1].c), `Unexpected LAN1 link: ${JSON.stringify(linkBadges[1])}`);
    // Cable drop counter: two drops on LAN0, the last one 3 days ago (older than 24 h, so no warning)
    const flapTxt = await page.textContent('#kpi-link-flaps');
    assert(/LAN0\/PoE: 2 \(/.test(flapTxt) && !flapTxt.includes('LAN1'), `Unexpected cable drop line: ${flapTxt}`);
    assert(!(await page.getAttribute('#kpi-link-flaps', 'class')).includes('is-warn'), 'A drop older than 24 h must not warn');

    // The sockets carry the names printed on the case, not the Linux ones
    const topoLbl = await page.textContent('#topo-svg');
    assert(topoLbl.includes('LAN0/PoE 1 Gb/s') && !topoLbl.includes('eth1'), `Expected LAN0/PoE in the topology map, got: ${topoLbl}`);
    const portsTxt = await page.textContent('#ports-list');
    assert(portsTxt.includes('LAN0/PoE (eth1)') && portsTxt.includes('LAN1 (eth0_4)'), `Unexpected port names: ${portsTxt}`);
    // "Find me" calls the router once, then stays disabled while the LEDs blink
    await page.click('#led-find-btn');
    await page.locator('#led-find-btn:disabled').waitFor({ timeout: 5000 });

    const pingTxt = await page.textContent('#ping-badges');
    assert(pingTxt.includes('GW 192.168.1.1') && pingTxt.includes('WAN 1.1.1.1'), `Missing ping badges: ${pingTxt}`);
    for (const id of ['#chart-tp', '#chart-tc', '#chart-ping']) {
      const polyCount = await page.locator(`${id} polyline`).count();
      assert(polyCount >= 2, `${id} missing spark polylines (got ${polyCount})`);
    }
    const pingScale = await page.textContent('#scale-ping');
    assert(pingScale && pingScale.includes('ms'), `Expected Y-axis scale on #scale-ping, got: ${pingScale}`);
    const tpScale = await page.locator('#scale-tp span').first().textContent();
    const tpMax = parseFloat(tpScale || '');
    assert(Number.isFinite(tpMax) && tpMax > 0 && tpMax < 200, `Expected realistic throughput Y-axis max < 200 Mbps (no startup spike), got: ${tpScale}`);
    for (const ax of ['#axis-tp', '#axis-tc', '#axis-ping']) {
      const axTxt = (await page.textContent(ax)) || '';
      assert(/\d{2}:\d{2}/.test(axTxt), `Expected HH:MM timestamps in ${ax}, got: ${axTxt}`);
    }
    const evTdDisp = await cellDisplay(page, '#live-ev-tbody td');
    assert.equal(evTdDisp, 'table-cell', `Expected tabular desktop #live-ev-tbody cell, got: ${evTdDisp}`);
    const pingRect = await page.locator('#chart-ping').boundingBox();
    assert(pingRect && pingRect.width >= 750, `Expected full-width #chart-ping, got ${pingRect?.width}`);
    const svcTxt = await page.textContent('#svc-badges');
    assert(svcTxt.includes('v2.6.0'), `Expected v2.6.0 in #svc-badges, got: ${svcTxt}`);
    await page.locator('#kpi-temp-sub', { hasText: 'RF 2.4G' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.locator('#kpi-cpu-sub', { hasText: 'MHz' }).waitFor({ state: 'visible', timeout: 5000 });
    assert((await page.locator('#talkers-svg rect').count()) >= 1, 'Expected Top Talkers SVG segments');
    await page.locator('#live-ev-tbody', { hasText: 'Joined' }).waitFor({ state: 'visible', timeout: 5000 });
    const dropRow = await page.locator('#live-ev-tbody tr', { hasText: 'Cable lost' }).textContent();
    assert(dropRow.includes('LAN0/PoE cable link lost') && !dropRow.includes('eth1'), `Unexpected cable drop event: ${dropRow}`);
    assert(await page.isVisible('#export-csv-btn'), 'Expected #export-csv-btn visible');
    assert.equal(await page.locator('#live-events-card [style], #reconn-banner [style]').count(), 0, 'Expected 0 inline style attributes in live events / reconn banner');
    const topoClients = await page.locator('#topo-svg .topo-clickable').count();
    assert(topoClients >= 4, `Expected clickable topology nodes, got ${topoClients}`);
    await page.locator('#topo-svg g.topo-clickable').first().click();
    await page.waitForSelector('#client-dialog[open]');
    await page.locator('#cd-hw-box', { hasText: '802.11ax' }).waitFor({ state: 'visible', timeout: 5000 });
    assert((await page.locator('#cd-spark').count()) === 1, 'Expected #cd-spark SVG inside #client-dialog');
    await page.locator('#cd-story', { hasText: 'no answer any more' }).waitFor({ state: 'visible', timeout: 5000 });
    assert.equal(await page.locator('#cd-story .story-day').count(), 7, 'the seven days of a device');
    await page.locator('#cd-spark-leg', { hasText: 'dBm' }).waitFor({ state: 'visible', timeout: 5000 });
    assert(await page.locator('#cd-actions button:has-text("802.11v")').count() === 1, 'Expected 802.11v steer button');
    await page.keyboard.press('Escape');

    // 2. Command Palette (Cmd+K / button) + hyphenless 'wifi' filter + Escape
    await page.click('#cmdk-btn');
    await page.waitForSelector('#cmdk-dialog[open]');
    await page.fill('#cmdk-input', 'wifi');
    const cmdItems = await page.locator('#cmdk-list .cmdk-item').allTextContents();
    assert(cmdItems.some((s) => s.toLowerCase().includes('wi-fi')), `Expected Wi-Fi items, got ${JSON.stringify(cmdItems)}`);
    await page.keyboard.press('Escape');
    const cmdOpenAfterEsc = await page.locator('#cmdk-dialog').evaluate((el) => el.open);
    assert.equal(cmdOpenAfterEsc, false, '#cmdk-dialog did not close on Escape');

    // Ctrl+K opens the palette, and nothing else: an old prompt() came up over it until T262
    let dialogs = 0;
    const onDialog = (d) => { dialogs += 1; d.dismiss(); };
    page.on('dialog', onDialog);
    await page.keyboard.press('Control+k');
    await page.waitForSelector('#cmdk-dialog[open]');
    await page.keyboard.press('Escape');
    page.off('dialog', onDialog);
    assert.equal(dialogs, 0, 'Ctrl+K opened a dialog of the browser');

    // 3. Kiosk Mode toggle on & off
    // 7. Browser alerts button is present (kiosk mode removed in v6.16)
    assert.equal(await page.locator('#kiosk-btn').count(), 0, 'Kiosk button should be removed');

    // 4. Clients view: Mini-IDS, .lan hostnames & Client Detail modal
    await page.click('.nav-btn[data-tab="clients"]');
    await page.locator('#ids-bar').waitFor({ state: 'visible', timeout: 5000 });
    await page.locator('#cli-rf-alerts .banner-sub').waitFor({ state: 'visible', timeout: 5000 });
    assert(await page.isVisible('#ids-approve-btn') && await page.isVisible('#ids-clear-btn'), 'Mini-IDS buttons missing');
    const cliText = await page.textContent('#cli-tbody');
    assert(cliText.includes('.lan'), `Expected .lan hostname in #cli-tbody, got: ${cliText.slice(0, 200)}`);
    assert(cliText.includes('fd00::10'), `Expected IPv6 address in #cli-tbody, got: ${cliText.slice(0, 200)}`);
    await page.locator('#cli-tbody tr button:has-text("Details")').first().click();
    await page.waitForSelector('#client-dialog[open]');
    const cdText = await page.textContent('#cd-grid');
    assert(cdText.includes('.lan') && cdText.includes('fd00::10'), `Expected .lan and IPv6 in #cd-grid, got: ${cdText}`);
    await page.click('#cd-actions button:has-text("Pause Internet")');
    await page.locator('#paused-bar').waitFor({ state: 'visible', timeout: 5000 });
    await page.click('#paused-clear-btn');
    await page.locator('#paused-bar').waitFor({ state: 'hidden', timeout: 5000 });
    await page.click('#he-audit-btn');
    await page.locator('#he-audit-tbody', { hasText: '802.11ax' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.locator('#he-audit-rec').waitFor({ state: 'visible', timeout: 5000 });
    assert.equal(await page.locator('#he-audit-card [style]').count(), 0, 'Expected 0 inline style attributes in #he-audit-card');

    // 4b. Routes & Network views: IPv6 routes/NDP tables, interface IPv6, Operating Mode switcher, LAN & IPv6 forms
    await page.click('.nav-btn[data-tab="network"]');
    await page.click('#tab-network .v5-subnav button[data-subtab="routes"]');
    await page.click('#rt6-details > summary');
    await page.locator('#rt6-tbody', { hasText: 'fe80::/64' }).waitFor({ state: 'visible', timeout: 5000 });
    const rtTdDisp = await cellDisplay(page, '#rt-tbody td');
    assert.equal(rtTdDisp, 'table-cell', `Expected tabular desktop #rt-tbody cell, got: ${rtTdDisp}`);
    const ndpTxt = await page.textContent('#ndp-tbody');
    assert(ndpTxt.includes('fd00::10') && ndpTxt.includes('REACHABLE'), `Expected IPv6 NDP rows, got: ${ndpTxt}`);

    await page.click('.nav-btn[data-tab="network"]');
    await page.waitForSelector('#mode-cfg-form');
    await page.waitForSelector('#lan-cfg-form');
    await page.waitForSelector('#ipv6-cfg-form');
    await page.locator('#ifaces-grid', { hasText: 'fd00::7/64' }).waitFor({ state: 'visible', timeout: 5000 });
    assert.equal(await page.inputValue('#lan-ip'), '192.168.1.7');
    const ifTxt = await page.textContent('#ifaces-grid');
    assert(ifTxt.includes('fd00::7/64'), `Expected IPv6 address in #ifaces-grid, got: ${ifTxt}`);
    await page.selectOption('#ipv6-mode', 'static');
    assert.equal(await page.isDisabled('#ipv6-addr'), false, '#ipv6-addr should be enabled in static mode');
    await page.fill('#ipv6-addr', 'fd00::7/64');
    await page.click('#ipv6-cfg-save');
    await page.waitForSelector('#confirm-dialog[open]');
    await page.click('#confirm-ok-btn');
    assert.equal(await page.inputValue('#ipv6-mode'), 'static');
    assert(!(await page.isVisible('#dm-ap-fields')), 'AP fields should stay hidden when already in AP mode on Network page');
    assert(await page.isVisible('#dm-ap-here'), 'AP hint should show when already in AP mode');
    await page.selectOption('#dm-mode', 'router');
    assert(await page.isVisible('#dm-router-fields') && !(await page.isVisible('#dm-ap-fields')), 'Router mode fields missing');
    assert.equal(await page.inputValue('#dm-wan-port'), 'lan0', 'the box stays on the socket where it is');
    assert((await page.textContent('#dm-notes')).includes('The box or the modem goes on LAN0/PoE'), 'what to plug where is not said');
    await page.selectOption('#dm-wan-port', 'lan1');
    assert((await page.textContent('#dm-notes')).includes('Your box is on LAN0/PoE'), 'no warning when the box would be behind the i29');
    await page.selectOption('#dm-wan-port', 'lan0');
    await page.selectOption('#dm-mode', 'ap');
    assert.equal(await page.inputValue('#dm-ap-ip'), '192.168.1.7', 'the address of the access point is lost');
    const inlineStyledCount = await page.locator('#mode-card [style], #wizard-dialog [style]').count();
    assert.equal(inlineStyledCount, 0, `Expected 0 inline style attributes in mode/wizard UI, got ${inlineStyledCount}`);

    // 4c. Interactive Setup & Feature Tour Wizard (all 4 steps + jump to tab)
    await page.click('#wizard-open-btn');
    await page.waitForSelector('#wizard-dialog[open]');
    assert(await page.isVisible('#wiz-mode-now') && !(await page.isVisible('#mode-cfg-form')), 'the wizard asks for a change nobody chose');
    await page.click('#wiz-card-router');
    assert(await page.locator('#wiz-card-router').evaluate((el) => el.classList.contains('is-selected')), 'Router wizard card not selected');
    assert(await page.isVisible('#wizard-dialog #mode-cfg-form') && await page.isVisible('#dm-router-fields') && !(await page.isVisible('#dm-mode')), 'the wizard does not show what a router needs');
    // The change itself, there and back: nothing typed again, nothing lost
    const answerMode = async (ok) => {
      await page.waitForSelector('#confirm-dialog[open]');
      const txt = await page.textContent('#confirm-body');
      await page.click(ok ? '#confirm-ok-btn' : '#confirm-dialog button[value="cancel"]');
      return txt;
    };
    await page.fill('#dm-lan-ip', '192.168.1.1');
    await page.click('#dm-save-btn'); await answerMode(true);
    await page.locator('.toast', { hasText: '192.168.1.7/24' }).first().waitFor({ state: 'visible', timeout: 5000 });
    await page.fill('#dm-lan-ip', '192.168.20.1');
    await page.selectOption('#dm-wan-port', 'lan1');
    await page.click('#dm-save-btn');
    assert((await answerMode(true)).includes('5 minutes'), 'the time to confirm is not said');
    assert((await answerMode(false)).includes('LAN0/PoE'), 'the wrong socket is taken without a word');
    assert.equal(await page.evaluate(() => window.lastMode.force), undefined);
    await page.selectOption('#dm-wan-port', 'lan0');
    await page.click('#dm-save-btn'); await answerMode(true);
    assert((await answerMode(false)).includes('http://192.168.20.1/pro/'), 'the new address is not said');
    assert(!(await page.locator('#wizard-dialog').evaluate((el) => el.open)), 'the wizard stays over the page');
    assert(await page.isVisible('#mode-card #mode-cfg-form'), 'the form does not come back to the Network page');
    await page.click('#net-refresh-btn');
    await page.locator('#mode-badges', { hasText: 'Mode: router' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.click('#wizard-open-btn');
    await page.click('#wiz-card-ap');
    assert.equal(await page.inputValue('#dm-ap-ip'), '192.168.1.7', 'the wizard lost the address of the access point');
    await page.click('#dm-save-btn'); await answerMode(true); await answerMode(false);
    assert.equal(await page.evaluate(() => window.lastMode.lan_gw), '192.168.1.1');
    await page.click('#net-refresh-btn');
    await page.locator('#mode-badges', { hasText: 'Mode: access point' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.selectOption('#dm-mode', 'router');
    assert.equal(await page.inputValue('#dm-lan-ip'), '192.168.20.1', 'the address of the router is lost');

    // A client: a router whose Internet comes by the Wi-Fi of the box. What a socket needs is not asked, and each way keeps what was typed for it
    await page.selectOption('#dm-wan-proto', 'pppoe');
    await page.selectOption('#dm-mode', 'client');
    assert(await page.isVisible('#dm-cl-ssid') && !(await page.isVisible('#dm-wan-port')) && !(await page.isVisible('#dm-pppoe-user')) && !(await page.isVisible('#dm-ap-fields')), 'the fields of a client');
    assert.equal(await page.inputValue('#dm-wan-proto'), 'dhcp', 'a client has no PPPoE');
    assert.equal(await page.inputValue('#dm-lan-ip'), '192.168.10.1', 'the address of the router is taken for the client');
    await page.selectOption('#dm-mode', 'router');
    assert.equal(await page.inputValue('#dm-wan-proto'), 'pppoe', 'what was typed for the router is lost');
    await page.selectOption('#dm-wan-proto', 'dhcp');
    await page.selectOption('#dm-mode', 'ap');
    await page.click('#wizard-open-btn');
    await page.click('#wiz-card-client');
    assert(await page.locator('#wizard-dialog').evaluate((el) => el.offsetWidth === Math.min(700, innerWidth - 24) || el.offsetWidth === Math.floor(innerWidth * 0.95)), 'the wizard is as narrow as a question');
    assert(await page.locator('#wiz-card-client').evaluate((el) => el.classList.contains('is-selected')) && !(await page.locator('#wiz-card-router').evaluate((el) => el.classList.contains('is-selected'))), 'Client wizard card not selected');
    await page.click('#dm-save-btn');
    assert(!(await page.locator('#confirm-dialog').evaluate((el) => el.open)), 'a network without a name is accepted');
    await page.fill('#dm-cl-ssid', ' Box of the neighbour');
    await page.selectOption('#dm-cl-sockets', 'both');
    assert((await page.textContent('#dm-notes')).includes('Your box is on LAN0/PoE: with this cable'), 'no warning when the cable of the box stays');
    await page.selectOption('#dm-cl-sockets', 'lan1');
    assert((await page.textContent('#dm-notes')).includes('takes the channel of  Box of the neighbour') && !(await page.textContent('#dm-notes')).includes('with this cable'), 'what happens to the channel is not said');
    assert((await page.textContent('#dm-notes')).includes('on a radar channel (52 to 144)'), 'nothing is said of radar channels');
    await page.selectOption('#dm-cl-band', '24g');
    assert(!(await page.textContent('#dm-notes')).includes('radar'), 'radars on 2.4 GHz');
    await page.selectOption('#dm-cl-band', '5g');
    await page.click('#dm-save-btn'); await answerMode(true);
    await page.locator('.toast', { hasText: 'Type the password of the Wi-Fi network' }).first().waitFor({ state: 'visible', timeout: 5000 });
    await page.fill('#dm-cl-key', 'Pass word 1');
    await page.click('#dm-save-btn'); await answerMode(true);
    assert((await answerMode(false)).includes('http://192.168.10.1/pro/'), 'the new address is not said');
    assert.deepEqual(await page.evaluate(() => { const m = window.lastMode; return [m.mode, m.wifi_band, m.wifi_ssid, m.wifi_sec, m.wifi_key, m.sockets, m.wan_port, m.pppoe_user]; }), ['client', '5g', ' Box of the neighbour', 'psk2', 'Pass word 1', 'lan1', undefined, undefined]);
    await page.click('#net-refresh-btn');
    await page.locator('#mode-badges', { hasText: 'Box of the neighbour (-54 dBm)' }).waitFor({ state: 'visible', timeout: 5000 });
    assert((await page.textContent('#mode-badges')).includes('Internet: Wi-Fi 5 GHz (DHCP)'), 'the side of the Internet');
    assert(!(await page.textContent('#mode-badges')).includes('Radar channel'), 'a warning for channel 36');
    await page.evaluate(() => { window.clFreq = 5500; });
    await page.click('#net-refresh-btn');
    await page.locator('#mode-badges', { hasText: 'Radar channel: 5 GHz Wi-Fi of the i29 off' }).waitFor({ state: 'visible', timeout: 5000 });
    assert.equal(await page.inputValue('#dm-cl-key'), '', 'the password stays on the screen');
    assert.equal(await page.getAttribute('#dm-cl-key', 'placeholder'), 'kept: leave empty');
    await page.fill('#dm-cl-ssid', 'Another box');
    assert.equal(await page.getAttribute('#dm-cl-key', 'placeholder'), '', 'the password of one network is offered for another');
    await page.selectOption('#dm-mode', 'ap');
    assert.equal(await page.inputValue('#dm-ap-ip'), '192.168.1.7', 'a client lost the address of the access point');
    await page.click('#dm-save-btn'); await answerMode(true); await answerMode(false);
    await page.click('#net-refresh-btn');
    await page.locator('#mode-badges', { hasText: 'Mode: access point' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.selectOption('#dm-mode', 'client');
    assert.equal(await page.inputValue('#dm-cl-ssid'), ' Box of the neighbour', 'the network of the client is lost');
    await page.selectOption('#dm-mode', 'ap');
    await page.click('#wizard-open-btn');
    await page.click('#wiz-next-btn');
    await page.waitForSelector('#wiz-pane-2:not([hidden])');
    await page.click('#wiz-next-btn');
    await page.waitForSelector('#wiz-pane-3:not([hidden])');
    await page.click('#wiz-next-btn');
    await page.waitForSelector('#wiz-pane-4:not([hidden])');
    await page.click('.wiz-tour-card[data-wiz-tab="clients"]');
    assert(!(await page.locator('#wizard-dialog').evaluate((el) => el.open)), '#wizard-dialog did not close after tour jump');

    // 5. Wi-Fi view: topbar single-line, 4 accessible sub-tabs (keyboard ArrowRight), Radios/SSIDs, RF & Steering, VLAN/MAC/Access, Multi-AP Fleet + FR translation
    await page.click('.nav-btn[data-tab="wifi"]');
    await page.waitForSelector('#wsub-panel-ssids:not([hidden])');
    await page.waitForSelector('#radio-cfg-form');
    assert(!(await page.isVisible('#net-card')), 'the list first: the card of a network opens with "Edit"');
    assert.equal(await page.inputValue('#rcfg-ch'), '36');
    await page.locator('#radios-grid .badge', { hasText: 'RF A' }).first().waitFor({ state: 'visible', timeout: 5000 });
    await page.locator('#txlim-badges', { hasText: 'Live 2.4G' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.click('#btn-txlim-eu');
    await page.locator('#toast-region', { hasText: '20/23' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.click('#rcfg-tx-adv > summary');
    const txValTxt = await page.textContent('#rcfg-txp-val');
    assert(txValTxt.includes('%') && txValTxt.includes('dBm'), `Expected % (dBm) TX readout, got: ${txValTxt}`);
    await page.click('.txp-preset[data-pct="50"]');
    const txAfter50 = await page.textContent('#rcfg-txp-val');
    assert(txAfter50.includes('dBm') && !txAfter50.startsWith('100%'), `Expected 50% preset update, got: ${txAfter50}`);
    // A network switched off and on again: a success looks like one
    const iot = page.locator('#ssid-tbody tr[data-section="radio0_1"]');
    assert.match(await iot.innerText(), /Guest \/ IoT 2\.4 GHz/, 'a network has a name, not only a section');
    assert.match(await iot.innerText(), /Ch 1\b/, 'Wi-Fi networks table should show the channel in use');
    await iot.locator('[data-act="toggle"]').click();
    await page.locator('#toast-region .toast-ok', { hasText: '"IoT_Guest" disabled' }).waitFor({ state: 'visible', timeout: 5000 });
    await iot.locator('[data-act="toggle"]', { hasText: 'Enable' }).click();
    await page.locator('#toast-region .toast-ok', { hasText: '"IoT_Guest" enabled' }).waitFor({ state: 'visible', timeout: 5000 });
    // "Edit" opens the card of that network, with its present settings; saved with one more box, the others stay
    const guestForm = () => page.evaluate(() => {
      const v = (id) => document.getElementById(id);
      return [v('net-band').value, v('guest-ssid').value, v('guest-vlan').value, v('guest-block-lan').checked, v('guest-local-only').checked, v('guest-allow-hosts').value, v('guest-key').placeholder];
    });
    const netRow = (sec) => page.locator(`#ssid-tbody tr[data-section="${sec}"]`);
    const isNetOpen = (pg) => pg.locator('#net-card').evaluate((el) => el.open);
    const editNet = async (sec) => {
      if (await isNetOpen(page)) await page.click('#net-close-btn');
      await netRow(sec).locator('[data-act="edit"]').click();
    };
    const applyNet = async (btn) => {
      await page.click(btn);
      await page.waitForSelector('#confirm-dialog[open]');
      const asked = await page.textContent('#confirm-dialog');
      await page.click('#confirm-ok-btn');
      return asked;
    };
    await page.click('#net-add-btn');
    let gf = await guestForm();
    assert.deepEqual([gf[0], gf[1], gf[2], gf[6]], ['5g', '', '0', 'Min 8 chars'], 'no guest network on 5 GHz yet');
    assert.match(await page.textContent('#net-diff'), /^Guest \/ IoT 5 GHz: this network does not exist yet/);
    await editNet('radio0_1');
    assert.equal(await page.textContent('#net-title'), 'Guest / IoT 2.4 GHz \u2022 IoT_Guest');
    assert(!(await page.isVisible('#primary-ssid-form')) && !(await page.isVisible('#net-diff')), 'only what is about this network');
    assert.deepEqual(await guestForm(), ['24g', 'IoT_Guest', '10', true, false, '192.168.1.10', 'Keep existing']);
    await page.check('#guest-local-only');
    await page.click('#net-title');
    await page.waitForTimeout(3500);   // one refresh, at least, with the focus elsewhere
    assert.equal(await page.isChecked('#guest-local-only'), true, 'a refresh does not undo what has just been chosen');
    await page.click('#guest-qr-btn');
    await page.locator('#toast-region', { hasText: 'passphrase first' }).waitFor({ state: 'visible', timeout: 5000 });
    await applyNet('#guest-save-btn');
    await page.locator('#toast-region .toast-ok', { hasText: 'SSID' }).last().waitFor({ state: 'visible', timeout: 5000 });
    await page.waitForTimeout(500);
    assert.deepEqual(await guestForm(), ['24g', 'IoT_Guest', '10', true, true, '192.168.1.10', 'Keep existing'], 'saved without its key: the VLAN and the rest stay');
    // On both bands: 5 GHz has no guest network, so it takes a passphrase
    await page.selectOption('#net-band', 'both');
    await page.click('#guest-save-btn');
    await page.locator('#toast-region', { hasText: '8-char' }).waitFor({ state: 'visible', timeout: 5000 });
    assert(!(await page.locator('#confirm-dialog').evaluate((el) => el.open)), 'a new network without a passphrase was accepted');
    // The main network: what is typed stays when the other band is added, and one "Apply" changes both
    const sent = () => page.evaluate(() => window.netSent.splice(0));
    const until = async (what, f, arg) => {   // the policy of the page refuses waitForFunction
      for (let i = 0; i < 50; i += 1) { if (await page.evaluate(f, arg)) return; await page.waitForTimeout(100); }
      assert.fail(what);
    };
    await page.evaluate(() => {
      window.netSent = []; window.netRefuse = '';
      const real = window.fetch;
      window.fetch = (url, opts) => {
        const q = opts && opts.body ? JSON.parse(opts.body) : {}, m = q.params && q.params[2], a = (q.params && q.params[3]) || {};
        if (/^(setPrimarySsid|configureGuestSsid|setMacFilter|manageMultiPsk)$/.test(m)) {
          window.netSent.push([m, a.band || a.section]);
          if (window.netRefuse === (a.band || a.section)) return Promise.resolve(new Response(JSON.stringify({ jsonrpc: '2.0', id: q.id, result: [0, { ok: false, error: 'refused here' }] }), { status: 200 }));
        }
        return real(url, opts);
      };
    });
    await editNet('radio0_0');
    assert.deepEqual([await page.inputValue('#net-band'), await page.inputValue('#pssid-ssid'), await page.inputValue('#pssid-enc')], ['24g', 'HomeWiFi_6', 'psk2-aes']);
    await page.fill('#pssid-ssid', 'HomeWiFi_7');
    await page.selectOption('#net-band', 'both');
    assert.equal(await page.inputValue('#pssid-ssid'), 'HomeWiFi_7', 'choosing both bands undid what was typed');
    assert.match(await page.textContent('#net-title'), /^Main, Both Bands/);
    assert.match(await page.textContent('#net-diff'), /not set the same: Encryption, Max Clients\. This card shows 2\.4 GHz/, 'what is about to change on the other band is not said');
    assert.match(await applyNet('#primary-ssid-form button[type=submit]'), /5 GHz \+ 2\.4 GHz/);
    for (const sec of ['radio1_0', 'radio0_0']) await netRow(sec).filter({ hasText: 'HomeWiFi_7' }).filter({ hasText: 'WPA2-PSK' }).waitFor({ state: 'visible', timeout: 5000 });
    assert.deepEqual(await sent(), [['setPrimarySsid', '5g'], ['setPrimarySsid', '24g']]);
    await page.locator('#net-diff').waitFor({ state: 'hidden', timeout: 5000 });
    // Refused on the second band: said, with what has been done
    await page.evaluate(() => { window.netRefuse = '24g'; });
    await page.fill('#pssid-ssid', 'HomeWiFi_6');
    await applyNet('#primary-ssid-form button[type=submit]');
    await page.locator('#toast-region', { hasText: 'Applied on Main 5 GHz only. refused here' }).waitFor({ state: 'visible', timeout: 5000 });
    assert.equal(await page.inputValue('#pssid-ssid'), 'HomeWiFi_6', 'a refusal lost what was typed');
    await page.evaluate(() => { window.netRefuse = ''; });
    await applyNet('#primary-ssid-form button[type=submit]');
    await netRow('radio0_0').filter({ hasText: 'HomeWiFi_6' }).waitFor({ state: 'visible', timeout: 5000 });
    await sent();
    // The devices of a network and their passphrases are in the same card
    await page.click('#net-mac > summary');
    await page.selectOption('#macf-mode', 'deny');
    await page.fill('#macf-macs', '58:d9:d5:00:00:77');
    assert.match(await applyNet('#macf-form button[type=submit]'), /Main 5 GHz \+ Main 2\.4 GHz/);
    await until('the filter did not go to both bands', () => window.netSent.length === 2);
    assert.deepEqual(await sent(), [['setMacFilter', 'radio1_0'], ['setMacFilter', 'radio0_0']]);
    await page.click('#net-keys > summary');
    await page.locator('#mpsk-tbody', { hasText: '2.4 GHz: Guest_Tablet' }).waitFor({ state: 'visible', timeout: 5000 });
    assert(await page.isDisabled('#mpsk-add-btn'), 'a key for both bands, and one of them cannot take it');
    await editNet('radio0_0');
    assert.equal(await page.inputValue('#macf-macs'), '58:d9:d5:00:00:77');
    await page.click('#net-keys > summary');
    await page.fill('#mpsk-label', 'IoT_Sensor');
    await page.fill('#mpsk-key', 'SensorKey2026!');
    await page.click('#mpsk-add-btn');
    await page.locator('#mpsk-tbody', { hasText: 'IoT_Sensor' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.locator('#mpsk-tbody tr:has-text("IoT_Sensor") button').click();
    await page.locator('#mpsk-tbody tr:has-text("IoT_Sensor")').waitFor({ state: 'detached', timeout: 5000 });
    assert.deepEqual(await sent(), [['manageMultiPsk', 'radio0_0'], ['manageMultiPsk', 'radio0_0']]);
    await page.click('#net-close-btn');
    assert.equal(await isNetOpen(page), false, 'the card does not close');
    // "Block" on a device opens the card of its network at the filter. On a list of the allowed ones, it takes the device off it
    const block = async () => {
      if (await isNetOpen(page)) await page.click('#net-close-btn');
      await page.click('.nav-btn[data-tab="clients"]');
      await page.locator('#cli-tbody tr button:has-text("Details")').first().click();
      await page.waitForSelector('#client-dialog[open]');
      await page.locator('#cd-actions button', { hasText: 'Deny MAC' }).click();
      await page.waitForSelector('#macf-form', { state: 'visible', timeout: 5000 });
      return page.evaluate(() => [document.getElementById('macf-mode').value, document.getElementById('macf-macs').value.split('\n').length]);
    };
    assert.deepEqual(await block(), ['deny', 2]);
    await page.selectOption('#macf-mode', 'allow');
    await applyNet('#macf-form button[type=submit]');
    await until('the filter was not sent', () => window.netSent.length === 1);
    await page.waitForTimeout(500);
    assert.deepEqual(await block(), ['allow', 1], 'blocking one device turned the list of the allowed ones into a list of the blocked ones');
    await page.click('#net-close-btn');
    // A RADIUS server has a form of its own. That of the network shows it, and does not put the former passphrase back when something else is saved
    await page.click('#wsub-tab-rf');
    await page.click('#limits-details > summary');
    await page.selectOption('#rad-band', '24g');
    await page.fill('#rad-srv', '192.0.2.5');
    await page.fill('#rad-sec', 'radius-secret');
    await page.click('#radius-form button[type=submit]');
    await until('the secret of the RADIUS server stays in the form', () => document.querySelector('#rad-sec').value === '');
    await page.selectOption('#rad-band', '5g');
    assert.equal(await page.inputValue('#rad-srv'), '', 'a server shown for the band that has none');
    await page.click('#wsub-tab-ssids');
    await netRow('radio0_0').filter({ hasText: 'WPA-Enterprise' }).waitFor({ state: 'visible', timeout: 8000 });
    await page.click('#wsub-tab-rf');
    await page.selectOption('#rad-band', '24g');
    assert.equal(await page.inputValue('#rad-srv'), '192.0.2.5', 'the server in use is not shown');
    await page.click('#wsub-tab-ssids');
    await editNet('radio0_0');
    assert.equal(await page.inputValue('#pssid-enc'), 'wpa2', 'a RADIUS network shown with another security');
    await page.fill('#pssid-ssid', 'HomeWiFi_Work');
    await applyNet('#primary-ssid-form button[type=submit]');
    await netRow('radio0_0').filter({ hasText: 'HomeWiFi_Work' }).filter({ hasText: 'WPA-Enterprise' }).waitFor({ state: 'visible', timeout: 8000 });
    await editNet('radio1_0');
    assert.equal(await page.locator('#pssid-enc option').count(), 4, 'the RADIUS choice is offered to a network that has none');
    await editNet('radio0_0');
    await page.selectOption('#pssid-enc', 'psk2-aes');
    await page.fill('#pssid-ssid', 'HomeWiFi_6');
    await applyNet('#primary-ssid-form button[type=submit]');
    await netRow('radio0_0').filter({ hasText: 'HomeWiFi_6' }).filter({ hasText: 'WPA2-PSK' }).waitFor({ state: 'visible', timeout: 8000 });
    await page.click('#net-close-btn');
    const outBox = await page.locator('#logout-btn').boundingBox();
    const pillBox = await page.locator('#live-pill').boundingBox();
    assert(outBox && outBox.height <= 36 && pillBox && pillBox.height <= 36, `Topbar wrapped: logout=${outBox?.height} pill=${pillBox?.height}`);

    // Keyboard navigation between Wi-Fi sub-tabs -> RF & Steering
    await page.focus('#wsub-tab-ssids');
    await page.keyboard.press('ArrowRight');
    assert.equal(await page.getAttribute('#wsub-tab-rf', 'aria-selected'), 'true', 'ArrowRight should activate #wsub-tab-rf');
    await page.waitForSelector('#wsub-panel-rf:not([hidden])');
    await page.click('#wav600-adv-details > summary');
    await page.locator('#wav600-adv-grid', { hasText: '-102 dBm' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.click('#btn-rf-diag');
    await page.locator('#rf-diag-list .alert-item').first().waitFor({ state: 'visible', timeout: 5000 });
    await page.click('#rf-24-btn');
    await page.locator('#rf-channels', { hasText: 'Ch 1' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.locator('#rf-use-ch-btn', { hasText: 'Channel 6' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.click('#rf-use-ch-btn');
    await page.locator('#confirm-dialog[open]', { hasText: '2.4 GHz radio moves to channel 6' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.keyboard.press('Escape');
    await page.locator('#rf-evil-banner', { hasText: 'de:ad:be:ef:00:01' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.locator('#rf-evil-banner .banner-sub').waitFor({ state: 'visible', timeout: 5000 });

    // Check all 4 locales cleanly + FR RF scan live translation while #rf-channels is visible
    for (const [code, expectedTitle] of [['fr', 'Wi-Fi, VLAN & RF'], ['de', 'WLAN, VLAN & RF'], ['es', 'Wi-Fi, VLAN y RF']]) {
      await page.selectOption('#lang-select', code);
      const ttl = await page.textContent('#page-title');
      assert.equal(ttl.trim(), expectedTitle, `Unexpected title for ${code}: ${ttl}`);
      if (code === 'fr') {
        const rfTxt = await page.textContent('#rf-channels');
        assert(rfTxt.includes('Canal 1'), `Expected French RF channel label, got: ${rfTxt}`);
      }
    }
    await page.selectOption('#lang-select', 'en');

    // VLAN & Schedule sub-tab, reached from the card of a network
    await page.click('#wsub-tab-ssids');
    await editNet('radio1_0');
    await page.click('#net-more-btn');
    await page.waitForSelector('#wsub-panel-access:not([hidden])');
    await page.waitForSelector('#qvlan-form');
    await page.waitForSelector('#wsched-form');
    assert(await page.isVisible('#qvlan-fields'), 'QVLAN matrix should be visible while enabled');
    await page.uncheck('#qvlan-en');
    assert(!(await page.isVisible('#qvlan-fields')), 'QVLAN matrix should stay hidden while disabled');
    await page.check('#qvlan-en');
    await page.waitForSelector('#qvlan-fields:not([hidden])');
    await page.fill('#qvlan-list', '1 10 20');
    await page.fill('#qvlan-lan1-vid', '20');
    await page.click('#qvlan-save-btn');
    await page.waitForSelector('#confirm-dialog[open]');
    await page.click('#confirm-ok-btn');
    await page.locator('#vlan-summary', { hasText: '1 10 20' }).waitFor({ state: 'visible', timeout: 5000 });
    // Hours of its own for one network, beside those of the guests (F6)
    for (const [scope, off, on] of [['guest', '23', '7'], ['radio0_1', '20', '0']]) {
      await page.selectOption('#wsched-target', scope);
      await page.check('#wsched-en'); await page.fill('#wsched-off', off); await page.fill('#wsched-on', on);
      await page.click('#wsched-save-btn');
      await page.locator('#wsched-rules .badge', { hasText: `${off} h → ${on} h` }).waitFor({ state: 'visible', timeout: 5000 });
    }
    assert.equal(await page.locator('#wsched-rules .badge').count(), 2, 'one rule has taken the place of the other');
    await page.selectOption('#wsched-target', 'guest');
    assert.deepEqual([await page.inputValue('#wsched-off'), await page.inputValue('#wsched-on')], ['23', '7'], 'the hours of the guests are not those shown');
    await page.selectOption('#wsched-target', 'all');
    assert.equal(await page.isChecked('#wsched-en'), false, 'the rule of the guests is shown as the one of every network');
    await page.selectOption('#wsched-target', 'radio0_1');
    await page.uncheck('#wsched-en'); await page.click('#wsched-save-btn');
    await page.locator('#wsched-rules .badge', { hasText: '20 h' }).waitFor({ state: 'detached', timeout: 5000 });

    // Multi-AP Fleet sub-tab
    await page.click('#wsub-tab-fleet');
    await page.waitForSelector('#wsub-panel-fleet:not([hidden])');
    await page.locator('#nr-tbody', { hasText: '58:d9:d5:00:01:02' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.click('#btn-nbr-sync-fleet');
    await page.locator('#nr-tbody', { hasText: '02:00:00:00:01:24' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.fill('#nr-bssid', 'aa:bb:cc:dd:ee:01');
    await page.fill('#nr-ssid', 'HomeWiFi_6');
    await page.fill('#nr-chan', '48');
    await page.click('#nr-add-btn');
    await page.locator('#nr-tbody', { hasText: 'aa:bb:cc:dd:ee:01' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.click('#nr-sync-btn');
    await page.locator('#toast-region', { hasText: 'hostapd' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.locator('#nr-tbody tr:has-text("aa:bb:cc:dd:ee:01") button').click();
    await page.locator('#nr-tbody tr:has-text("aa:bb:cc:dd:ee:01")').waitFor({ state: 'detached', timeout: 5000 });
    await page.locator('#fleet-tbody', { hasText: 'Studio AP' }).waitFor({ state: 'visible', timeout: 5000 });
    // By the code that the other i29 shows, whole or cut; the code of this one is not left on the page
    await page.click('#fleet-code-btn');
    await page.waitForSelector('#fleet-code-box:not([hidden])');
    const ownCode = await page.inputValue('#fleet-code-out');
    assert(/^i29-1-/.test(ownCode), `The pairing code reads ${ownCode}`);
    await page.click('#fleet-code-btn');
    await page.waitForSelector('#fleet-code-box', { state: 'hidden' });
    assert.equal(await page.inputValue('#fleet-code-out'), '', 'The pairing code stays in the hidden field');
    await page.fill('#fleet-code', ownCode.slice(0, 12));
    await page.click('#fleet-code-add');
    await page.locator('#toast-region .toast-bad', { hasText: 'whole pairing code' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.fill('#fleet-code', `  ${ownCode} `);
    await page.click('#fleet-code-add');
    await page.locator('#fleet-tbody', { hasText: 'i29-cellar' }).waitFor({ state: 'visible', timeout: 5000 });
    assert.equal(await page.evaluate(() => window.lastFleetCode), ownCode);
    assert.equal(await page.inputValue('#fleet-code'), '', 'The code of the other i29 stays on the page');
    await page.click('#fleet-manual summary');
    await page.fill('#fleet-name', 'Garage AP');
    await page.fill('#fleet-host', '192.168.1.9');
    await page.fill('#fleet-tok', 'peer_demo_token_1234');
    await page.fill('#fleet-pin', 'sha256//tqxuj+UoLqpUQAUYoGlXVuJNHVTCxGDcWtkFfHAexTM=');
    await page.click('#fleet-add-btn');
    await page.locator('#fleet-tbody', { hasText: 'Garage AP' }).waitFor({ state: 'visible', timeout: 5000 });
    const garage = page.locator('#fleet-tbody tr:has-text("Garage AP")');
    const removeGarage = async (button) => {
      await garage.locator('button.btn-danger').click();
      await page.waitForSelector('#confirm-dialog[open]');
      await page.click(button);
      await page.waitForSelector('#confirm-dialog:not([open])', { state: 'attached' });
    };
    await removeGarage('#confirm-dialog button[value="cancel"]');
    assert.equal(await garage.count(), 1, 'An access point was removed although the operator said no');
    // The i29 does not answer an action that has no error handling of its own: the operator is told
    await page.evaluate(() => {
      const f = window.fetch;
      window.fetch = (u, o) => {
        if (!/manageFleetPeers.*delete/.test(String(o && o.body))) return f(u, o);
        window.fetch = f;
        return Promise.reject(new TypeError('Failed to fetch'));
      };
    });
    await removeGarage('#confirm-ok-btn');
    await page.locator('#toast-region .toast-bad', { hasText: 'No answer from the i29' }).waitFor({ state: 'visible', timeout: 5000 });
    await removeGarage('#confirm-ok-btn');
    await garage.waitFor({ state: 'detached', timeout: 5000 });
    // A peer stored before key pinning: never polled until the operator enters its fingerprint
    const attic = page.locator('#fleet-tbody tr:has-text("Attic AP")');
    await attic.locator('.badge-warn').waitFor({ state: 'visible', timeout: 5000 });
    assert(!(await attic.textContent()).includes('ONLINE'), 'A peer without a fingerprint must not be polled');
    page.once('dialog', (d) => d.accept('sha256//Hl4x7sEwBmAzCoj/O5o4pQXAnwjlqKpHVghJfGu+dL4='));
    await attic.locator('button:not(.btn-danger)').click();
    await attic.locator('.badge-ok', { hasText: 'ONLINE' }).waitFor({ state: 'visible', timeout: 5000 });
    assert.equal(await page.locator('#wifi-subtabs [style], #tx-limit-card [style], #rf-diag-card [style], #nr-card [style]').count(), 0, 'Expected 0 inline style attributes in Wi-Fi sub-tabs');

    // 5b. Processes & Logs, and the filter of the log
    await page.click('.nav-btn[data-tab="diagnostics"]');
    await page.click('#tab-diagnostics .v5-subnav button[data-subtab="processes"]');
    await page.locator('#log-out', { hasText: 'i29prod: started' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.fill('#log-filter', 'hostapd');
    const logFilteredTxt = await page.textContent('#log-out');
    assert(logFilteredTxt.includes('hostapd: wlan2.1') && !logFilteredTxt.includes('i29prod: started'), `The filter of the log keeps: ${logFilteredTxt}`);
    await page.fill('#log-filter', '');

    // 6. System view: plain-language daemon badges, hardware caps + remote syslog + CPUfreq profile + 3-sensor thermal
    await page.click('.nav-btn[data-tab="system"]');
    await page.click('#expert-btn');
    assert.equal(await page.getAttribute('#expert-btn', 'aria-pressed'), 'true', 'Expert mode toggle should activate');
    await page.waitForSelector('#daemon-badges');
    await page.locator('#daemon-badges', { hasText: 'Direct kernel' }).waitFor({ state: 'visible', timeout: 5000 });
    const dTxt = await page.textContent('#daemon-badges');
    assert(dTxt.includes('Direct kernel Wi-Fi polling') && dTxt.includes('EIP97'), `Missing daemon caps: ${dTxt}`);
    assert(await page.isVisible('#sys-logip') && await page.isVisible('#upd-check-btn'), 'System remote syslog/update missing');
    await page.click('#expert-btn');
    assert.equal(await page.getAttribute('#expert-btn', 'aria-pressed'), 'false', 'Expert mode toggle should deactivate');
    await page.locator('#cpu-prof-badges', { hasText: 'RF 2.4G' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.selectOption('#cpu-prof-sel', 'performance');
    await page.click('#cpu-prof-save');
    await page.locator('#cpu-prof-badges', { hasText: 'performance' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.selectOption('#cpu-prof-sel', 'balanced');
    await page.click('#cpu-prof-save');
    await page.locator('#cpu-prof-badges', { hasText: 'conservative' }).waitFor({ state: 'visible', timeout: 5000 });

    // 7. Security view (4 sub-tabs): Access & TOTP, HTTPS & ACME, Backup & Hardware, Monitoring & Audit + strict CSP meta
    await page.click('.nav-btn[data-tab="security"]');
    await page.waitForSelector('#ssub-panel-posture:not([hidden])');
    await page.click('#totp-setup-btn');
    await page.locator('#totp-enroll-box').waitFor({ state: 'visible', timeout: 5000 });
    assert((await page.locator('#totp-qr svg').count()) === 1, 'TOTP QR SVG missing');
    await page.fill('#totp-enable-code', '123456');
    await page.click('#totp-enable-btn');
    await page.locator('#totp-state-badge', { hasText: 'Enabled' }).waitFor({ state: 'visible', timeout: 5000 });

    await page.click('#ssub-tab-tls');
    await page.waitForSelector('#ssub-panel-tls:not([hidden])');
    await page.waitForSelector('#tls-form');
    await page.waitForSelector('#acme-form');
    await page.waitForSelector('#https-redir-form');
    const certInfoTxt = await page.textContent('#tls-cert-info');
    assert(certInfoTxt.includes('CN=i29-ap.lan') && certInfoTxt.includes('719'), `Unexpected #tls-cert-info: ${certInfoTxt}`);
    assert(certInfoTxt.includes('sha256//Hl4x7sEwBmAzCoj/O5o4pQXAnwjlqKpHVghJfGu+dL4='), 'This AP must show its own SPKI pin');
    await page.check('#acme-en');
    await page.fill('#acme-domain', 'router.example.com');
    await page.selectOption('#acme-provider', 'cloudflare');
    await page.fill('#acme-zone', '0123456789abcdef0123456789abcdef');
    await page.fill('#acme-token', 'cf_demo_token_secret');
    await page.click('#acme-save-btn');
    await page.locator('#acme-token-badge.badge-ok').waitFor({ state: 'visible', timeout: 5000 });
    await page.click('#acme-run-btn');
    await page.waitForSelector('#confirm-dialog[open]');
    await page.click('#confirm-ok-btn');
    await page.locator('#tls-cert-info', { hasText: 'router.example.com' }).waitFor({ state: 'visible', timeout: 5000 });

    await page.click('#ssub-tab-backup');
    await page.waitForSelector('#ssub-panel-backup:not([hidden])');
    assert(await page.isVisible('#diag-anon-btn') && await page.isVisible('#restore-btn'), 'Security buttons missing');
    // The web server takes 64 KiB per request: a larger backup is refused by the page, which says the limit
    await page.setInputFiles('#restore-file', { name: 'backup.tar.gz', mimeType: 'application/gzip', buffer: Buffer.alloc(48001) });
    await page.click('#restore-btn');
    await page.locator('#toast-region', { hasText: /48 K[Bo]/ }).waitFor({ state: 'visible', timeout: 5000 });
    await page.setInputFiles('#restore-file', []);

    await page.click('#ssub-tab-audit');
    await page.waitForSelector('#ssub-panel-audit:not([hidden])');
    const invTdDisp = await cellDisplay(page, '#inv-tbody td');
    assert.equal(invTdDisp, 'table-cell', `Expected tabular desktop #inv-tbody cell, got: ${invTdDisp}`);
    await page.locator('#ndr-card', { hasText: '192.168.1.1' }).waitFor({ state: 'visible', timeout: 5000 });
    assert(await page.isVisible('#ndr-reset-btn'), 'Missing #ndr-reset-btn');
    await page.locator('#ndr-badges button:has-text("Trust 192.168.1.1")').click();
    await page.locator('#ndr-allow-badges', { hasText: '192.168.1.1' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.locator('#ndr-allow-badges button:has-text("Clear Allowlist")').click();
    await page.locator('#ndr-allow-badges button:has-text("Clear Allowlist")').waitFor({ state: 'detached', timeout: 5000 });
    await page.click('#ndr-reset-btn');
    await page.click('#cfg-diff-card details.v5-expert > summary');
    await page.click('#cfg-base-btn');
    await page.locator('#cfg-diff-badges', { hasText: 'Custom Baseline' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.locator('#cfg-diff-out', { hasText: '***REDACTED***' }).waitFor({ state: 'visible', timeout: 5000 });
    assert.equal(await page.locator('#cfg-diff-card [style]').count(), 0, 'Expected 0 inline style attributes in #cfg-diff-card');
    await page.locator('#audit-tbody', { hasText: 'setRadioConfig' }).waitFor({ state: 'visible', timeout: 5000 });
    const hasCsp = await page.locator('meta[http-equiv="Content-Security-Policy"]').count();
    assert.equal(hasCsp, 1, 'Missing Content-Security-Policy meta tag');

    // 7b. Home Assistant (MQTT 5): status hero, 5 sub-tabs, 8 events and 8 controls with switches, test button, no inline style
    await page.click('.nav-btn[data-tab="homeassistant"]');
    await page.locator('#ha-hero[data-state="connected"]').waitFor({ state: 'visible', timeout: 5000 });
    assert.equal(await page.locator('#ha-subtabs [role="tab"]').count(), 5, 'Expected 5 Home Assistant sub-tabs');
    assert.equal(await page.inputValue('#ha-host'), '192.168.1.20');
    assert.equal(await page.locator('#ha-events input[role="switch"]').count(), 8, 'Expected 8 event switches');
    assert.equal(await page.locator('#ha-cmds input[role="switch"]').count(), 8, 'Expected 8 control switches');
    assert.equal(await page.isChecked('#ha-cmd-reboot'), false, 'Restart must be off by default');
    await page.click('#ha-test-btn');
    await page.locator('#ha-test-res.is-ok').waitFor({ state: 'visible', timeout: 5000 });
    await page.click('#hsub-tab-clients');
    assert((await page.locator('#ha-client-list .set-row').count()) >= 1, 'Expected the Wi-Fi devices list');
    assert.equal(await page.isChecked('#ha-health'), true, 'Expected the Wi-Fi health switch on in the demo');
    assert.equal(await page.inputValue('#ha-weak'), '-80');
    assert((await page.locator('#ha-client-list .ha-chip.is-warn').count()) >= 1, 'Expected a Wi-Fi problem chip');
    await page.click('#hsub-tab-live');
    assert((await page.locator('#ha-live .ha-live-row').count()) >= 1, 'Expected recent MQTT messages');
    assert.equal(await page.locator('#tab-homeassistant [style]').count(), 0, 'Expected 0 inline style attributes in the Home Assistant page');

    // 8. Explainable Alert Mode (?demo_alert=1): health + Mini-NDR plain-language cards, toggle, FR translation & jump-to-tab
    await page.goto(`${baseUrl}?demo_alert=1`, { waitUntil: 'networkidle' });
    await page.locator('#health-banner').waitFor({ state: 'visible', timeout: 5000 });
    await page.locator('#health-alerts-detail .alert-item').first().waitFor({ state: 'visible', timeout: 5000 });
    const alertCnt = await page.locator('#health-alerts-detail .alert-item').count();
    assert(alertCnt >= 2, `Expected >= 2 alert explanation cards, got ${alertCnt}`);
    await page.locator('#health-alerts-detail', { hasText: 'Band Steering Stopped' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.locator('#health-alerts-detail', { hasText: 'Wi-Fi Switched Off: Too Hot' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.locator('#health-alerts-detail', { hasText: 'Settings Not Kept' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.locator('#health-alerts-detail', { hasText: 'Do not install an update before this is repaired' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.locator('#health-alerts-detail', { hasText: '192.168.1.99' }).waitFor({ state: 'visible', timeout: 5000 });
    // The settings that could not be put back: two answers, and the message goes once one is given
    const back = page.locator('#health-alerts-detail .alert-item', { hasText: 'Your Settings Did Not Come Back' });
    assert.deepEqual(await back.locator('button').allTextContents(), ['Try again', 'Keep today’s settings'], 'Expected the two answers in the alert card');
    await back.locator('button', { hasText: 'Keep' }).click();
    await page.click('#confirm-ok-btn');
    await back.waitFor({ state: 'detached', timeout: 10000 });
    await page.click('#health-explain-btn');
    await page.locator('#health-alerts-detail').waitFor({ state: 'hidden', timeout: 5000 });
    await page.click('#health-explain-btn');
    await page.locator('#health-alerts-detail').waitFor({ state: 'visible', timeout: 5000 });
    await page.selectOption('#lang-select', 'fr');
    await page.locator('#health-alerts-detail', { hasText: 'Aiguillage de bande arrêté' }).waitFor({ state: 'visible', timeout: 5000 });
    await page.selectOption('#lang-select', 'en');
    await page.locator('#health-alerts-detail .alert-item button:has-text("Admin & Security")').click();
    await page.locator('#ndr-tbody .ndr-ev-exp').waitFor({ state: 'visible', timeout: 5000 });
    assert.equal(await page.locator('#health-banner [style], #ndr-card [style]').count(), 0, 'Expected 0 inline style attributes in alert banners/NDR');
    await ctx.close();

    // 9. Mobile Responsive E2E Audit (375x812 + 360x800): drawer, collapsed actions, zero horizontal overflow, stacked table data-labels & French switch
    const mCtx = await browser.newContext({ viewport: { width: 375, height: 812 }, hasTouch: true, isMobile: true });
    const mPage = await mCtx.newPage();
    mPage.on('console', (m) => { if (m.type() === 'error') consoleErrs.push(m.text()); });
    mPage.on('pageerror', (e) => pageErrs.push(e.message));
    mPage.on('response', (r) => { if (r.status() >= 400 && r.url().startsWith(baseUrl)) httpErrs.push(`${r.status()} ${r.url()}`); });

    await mPage.goto(baseUrl, { waitUntil: 'networkidle' });
    await mPage.waitForSelector('#app-shell:not([hidden])');
    await mPage.locator('#ping-badges', { hasText: '192.168.1.1' }).waitFor({ state: 'visible', timeout: 5000 });

    assert(await mPage.isVisible('#menu-btn'), 'Mobile hamburger #menu-btn should be visible at 375px');
    assert(await mPage.isVisible('#more-actions-btn'), 'Mobile actions trigger #more-actions-btn should be visible');
    const mTopBar = await mPage.locator('.topbar').boundingBox();
    assert(mTopBar && mTopBar.height <= 72, `Collapsed mobile topbar too tall: ${mTopBar?.height}px`);

    await mPage.click('#more-actions-btn');
    await mPage.waitForSelector('#top-actions.is-open');
    assert.equal(await mPage.getAttribute('#more-actions-btn', 'aria-expanded'), 'true');
    await mPage.click('#more-actions-btn');
    await mPage.locator('#top-actions.is-open').waitFor({ state: 'detached', timeout: 5000 });

    await mPage.click('#menu-btn');
    await mPage.waitForSelector('#sidebar.is-open');
    assert(await mPage.isVisible('#drawer-backdrop'), 'Drawer backdrop should be visible when drawer open');
    assert.equal(await mPage.locator('.main-col').evaluate((el) => el.inert), true, '.main-col should be inert when drawer is open');
    await mPage.keyboard.press('Escape');
    await mPage.locator('#sidebar.is-open').waitFor({ state: 'detached', timeout: 5000 });
    assert.equal(await mPage.locator('.main-col').evaluate((el) => el.inert), false, '.main-col inert should clear after Escape');

    const mobileTabs = ['overview', 'clients', 'network', 'wifi', 'diagnostics', 'system', 'homeassistant', 'security'];
    for (const tab of mobileTabs) {
      await mPage.click('#menu-btn');
      await mPage.waitForSelector('#sidebar.is-open');
      await mPage.click(`#sidebar .nav-btn[data-tab="${tab}"]`);
      await mPage.waitForSelector(`#tab-${tab}:not([hidden])`);
      await mPage.locator('#sidebar.is-open').waitFor({ state: 'detached', timeout: 5000 });
      const check = await mPage.evaluate((tId) => {
        const vw = document.documentElement.clientWidth;
        const sw = document.documentElement.scrollWidth;
        const sec = document.getElementById('tab-' + tId);
        const badTds = [];
        const overflows = [];
        if (sec) {
          sec.querySelectorAll('tbody td').forEach((td) => {
            if (td.offsetParent !== null && td.colSpan === 1 && !td.getAttribute('data-label')) {
              badTds.push(td.textContent.trim().slice(0, 24));
            }
          });
          if (sw > vw) {
            sec.querySelectorAll('*').forEach((el) => {
              const r = el.getBoundingClientRect();
              if (r.width > 0 && r.height > 0 && r.right > vw + 1) {
                overflows.push(`${el.tagName.toLowerCase()}${el.id ? '#' + el.id : ''}(right=${Math.round(r.right)})`);
              }
            });
          }
        }
        return { vw, sw, badTds, overflows: overflows.slice(0, 5) };
      }, tab);
      assert(check.sw <= check.vw, `Mobile horizontal overflow on tab ${tab}: scrollWidth=${check.sw} > clientWidth=${check.vw}, culprits=${check.overflows.join(',')}`);
      assert.equal(check.badTds.length, 0, `Missing data-label on mobile stacked table cells in tab ${tab}: ${check.badTds.join(',')}`);
      if (tab === 'wifi' || tab === 'security') {
        const subIds = await mPage.locator(`#tab-${tab} .subtab`).evaluateAll((els) => els.map((e) => e.id));
        for (const sId of subIds) {
          await mPage.click(`#${sId}`);
          const subCheck = await mPage.evaluate((tId) => {
            const vw = document.documentElement.clientWidth, sw = document.documentElement.scrollWidth;
            const sec = document.getElementById('tab-' + tId), bad = [];
            if (sec) sec.querySelectorAll('tbody td').forEach((td) => { if (td.offsetParent !== null && td.colSpan === 1 && !td.getAttribute('data-label')) bad.push(td.textContent.trim().slice(0, 24)); });
            return { vw, sw, bad };
          }, tab);
          assert(subCheck.sw <= subCheck.vw, `Mobile horizontal overflow on ${tab} subtab ${sId}: scrollWidth=${subCheck.sw} > clientWidth=${subCheck.vw}`);
          assert.equal(subCheck.bad.length, 0, `Missing data-label on mobile ${tab} subtab ${sId}: ${subCheck.bad.join(',')}`);
        }
      }
    }

    // Verify French language switch updates mobile data-label attributes on Clients table
    await mPage.click('#menu-btn');
    await mPage.waitForSelector('#sidebar.is-open');
    await mPage.click('#sidebar .nav-btn[data-tab="clients"]');
    await mPage.waitForSelector('#tab-clients:not([hidden])');
    await mPage.click('#more-actions-btn');
    await mPage.waitForSelector('#top-actions.is-open');
    await mPage.selectOption('#lang-select', 'fr');
    const frLabels = await mPage.locator('#cli-tbody td[data-label]').evaluateAll((els) => els.slice(0, 6).map((e) => e.getAttribute('data-label')));
    assert(frLabels.some((l) => l && (l.includes('Débit') || l.includes('Bande') || l.includes('Client'))), `Expected localized mobile table labels, got ${JSON.stringify(frLabels)}`);
    await mPage.selectOption('#lang-select', 'en');
    assert.equal(await mPage.locator('#sidebar [style], .topbar [style], #drawer-backdrop [style]').count(), 0, 'Expected 0 inline style attributes in mobile drawer/topbar');

    // Verify 360x800 narrow phone login screen & overview have zero horizontal overflow
    await mPage.setViewportSize({ width: 360, height: 800 });
    await mPage.click('#logout-btn');
    await mPage.waitForSelector('#login-view:not([hidden])');
    const loginOverflow = await mPage.evaluate(() => ({ sw: document.documentElement.scrollWidth, vw: document.documentElement.clientWidth }));
    assert(loginOverflow.sw <= loginOverflow.vw, `Login view overflow at 360px: ${JSON.stringify(loginOverflow)}`);
    await mCtx.close();

    // The same console on Linux 6.12 (?owrt=1): nothing may be offered that the image cannot do.
    const oCtx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const o = await oCtx.newPage();
    o.on('console', (x) => { if (x.type() === 'error') consoleErrs.push('owrt: ' + x.text()); });
    o.on('pageerror', (x) => pageErrs.push('owrt: ' + x.message));
    await o.goto(baseUrl + '?owrt=1', { waitUntil: 'networkidle' });
    await o.waitForSelector('#app-shell:not([hidden])');
    await o.locator('#kpi-link', { hasText: 'LAN0/PoE' }).waitFor({ state: 'visible', timeout: 5000 });
    assert.equal(await o.locator('a[href*="cgi-bin/luci"]').count(), 0, 'A link to LuCI, which is not in the image');
    // No page may speak of what only Tenda's 4.9 system has, nor give a number the driver does not measure.
    const TENDA_ONLY = /\bPPA\b|EIP-?97|GSWIP|MTLK|iwlwav|steerd|limitTemperature|ap_watchdog|ucloud|Tenda ?UI|\b4\.9\b|SNR|OpenWrt Pro|undefined|NaN|\bnull\b/i;
    const seen = async (where) => {
      const bad = (await o.evaluate(() => document.querySelector('#app-shell').innerText)).split('\n').filter((l) => TENDA_ONLY.test(l));
      assert.deepEqual(bad, [], `6.12: ${where} shows: ${bad.join(' | ')}`);
    };
    for (const id of await o.locator('.nav-btn[data-tab]').evaluateAll((els) => els.map((e) => e.dataset.tab))) {
      await o.click(`.nav-btn[data-tab="${id}"]`);
      await o.waitForTimeout(250);
      await seen(id);
      const subs = await o.locator('.subtab[data-subtab-group]:visible').evaluateAll((els) => els.map((e) => e.id));
      for (const sub of subs) { await o.click('#' + sub); await o.waitForTimeout(100); await seen(`${id}/${sub}`); }
      if (subs.length) await o.click('#' + subs[0]);
    }
    // Never tried on a real i29: said next to the title, and only there
    const untried = (sel) => o.evaluate((s) => getComputedStyle(document.querySelector(s), '::after').content, sel);
    assert.equal(await untried('#net-mac > summary'), '"not tried on the i29 yet"');
    assert.equal(await untried('h2[data-i18n="nr_title"]'), '"not tried on the i29 yet"');
    assert.equal(await untried('h2[data-i18n="cpu_prof_title"]'), 'none');
    const shown = async (tab, yes, no) => {
      const subParent = { firewall: 'network', routes: 'network', processes: 'diagnostics' };
      if (subParent[tab]) {
        await o.click(`.nav-btn[data-tab="${subParent[tab]}"]`);
        await o.click(`#tab-${subParent[tab]} .v5-subnav button[data-subtab="${tab}"]`);
      } else {
        await o.click(`.nav-btn[data-tab="${tab}"]`);
      }
      for (const id of yes) await o.locator(id).waitFor({ state: 'visible', timeout: 5000 });
      for (const id of no) assert(!(await o.isVisible(id)), `6.12: ${id} is offered without an effect`);
    };
    await shown('network', ['#lan-cfg-form', '#mode-card'], ['#dhcp-pool-form', '#wan-mac-form', '#pf-form']);
    await o.click('#port-spd-details > summary');
    await o.locator('#port-spd-form').waitFor({ state: 'visible', timeout: 5000 });
    await o.selectOption('#port-spd-if', 'lan1');
    await o.selectOption('#port-spd-mode', '100f');
    await o.click('#port-spd-form button[type=submit]');
    await o.locator('#port-spd-badges', { hasText: 'limited' }).waitFor({ state: 'visible', timeout: 5000 });
    assert.equal(await o.inputValue('#port-spd-mode'), '100f', '6.12: the saved port speed is not shown again');
    await o.click('.nav-btn[data-tab="wifi"]');
    // The speed limits of a network, in its card: Mb/s on the page, kb/s for the plugin, one request for each band
    const rates = () => o.evaluate(() => ['rate-down', 'rate-up', 'rate-dev-down', 'rate-dev-up'].map((i) => document.getElementById(i).value).join(' '));
    const setRates = async (v) => {
      for (const [i, id] of ['#rate-down', '#rate-up', '#rate-dev-down', '#rate-dev-up'].entries()) await o.fill(id, v[i]);
      await o.click('#rates-form button[type=submit]');
    };
    const running = (words) => o.locator('#rates-badges', { hasText: words }).waitFor({ state: 'visible', timeout: 5000 });
    await o.click('#ssid-tbody tr[data-section="radio1_0"] [data-act="edit"]');
    await o.click('#net-rates > summary');
    assert.equal(await rates(), '0 0 0 0', '6.12: a limit at the start');
    await setRates(['20', '5', '0', '2.5']);
    await running('Main 5 GHz: running');
    assert.deepEqual(await o.evaluate(() => window.lastRates), { section: 'radio1_0', down_kbps: 20000, up_kbps: 5000, dev_down_kbps: 0, dev_up_kbps: 2500 });
    await o.fill('#rate-down', '33');
    await o.selectOption('#net-band', 'both');
    assert.equal(await rates(), '33 5 0 2.5', '6.12: choosing both bands undid the limit that was typed');
    assert.match(await o.textContent('#net-diff'), /Speed limits/, '6.12: another limit on the other band is not said');
    await setRates(['0.3', '5', '0', '2.5']);   // below what the plugin takes: the browser keeps it
    assert.equal(await o.evaluate(() => window.lastRates.down_kbps), 20000, '6.12: 0.3 Mb/s was sent');
    await setRates(['20', '5', '0', '2.5']);
    await running('Main 2.4 GHz: running');
    assert(!/Speed limits/.test(await o.textContent('#net-diff')), '6.12: the same limits are said to differ');
    await o.click('#net-close-btn');
    await o.click('#ssid-tbody tr[data-section="radio0_1"] [data-act="edit"]');
    assert.equal(await rates(), '0 0 0 0', '6.12: the limits of another network are shown');
    await setRates(['0', '0', '2', '0']);
    await running('Guest / IoT 2.4 GHz: starts with the network');
    await o.click('#net-close-btn');
    await o.click('#ssid-tbody tr[data-section="radio0_0"] [data-act="edit"]');
    assert.equal(await rates(), '20 5 0 2.5');
    await o.click('#net-close-btn');
    await o.click('.nav-btn[data-tab="network"]');
    await o.click('#tab-network .v5-subnav button[data-subtab="firewall"]');
    await o.click('#tab-firewall details.v5-expert > summary');
    await shown('firewall', ['#fw-raw'], ['#pf-form']);
    await o.click('.nav-btn[data-tab="wifi"]');
    await o.click('#wsub-tab-ssids');
    await shown('wifi', ['#radio-cfg-form'], ['#rcfg-tx-adv', '#rcfg-mode']);
    for (const [sec, mark] of [['radio0_1', 'none'], ['radio1_0', '"not tried on the i29 yet"']]) {
      await o.locator(`#ssid-tbody tr[data-section="${sec}"] [data-act="edit"]`).click();
      assert.equal(await untried('#net-title'), mark, `${sec}: tried on the i29 or not`);
      await seen(`the card of ${sec}`);
      await o.click('#net-close-btn');
    }
    assert.equal(await o.getAttribute('#pssid-max', 'max'), '64', '6.12: not the number of devices that the driver takes');
    assert.equal(await o.locator('#rcfg-ch option[value=auto]').count(), 0, '6.12: automatic channel offered, it turns the band off');
    // Until W7: no radar channel, no 160 MHz, no other country, and the card says why
    assert.deepEqual(await o.locator('#rcfg-ch option').evaluateAll((e) => e.map((x) => x.value)), ['36', '40', '44', '48'], '6.12: radar channels offered');
    assert.deepEqual(await o.locator('#rcfg-ht option:not([disabled])').evaluateAll((e) => e.map((x) => x.value)), ['VHT20', 'VHT40', 'VHT80', 'auto'], '6.12: 160 MHz offered');
    assert(await o.evaluate(() => document.querySelector('#rcfg-country').readOnly), '6.12: the country can be changed');
    assert(/52 to 140/.test(await o.textContent('[data-i18n="radio_cfg_desc"]')), '6.12: the limits are not explained');
    // What the router refuses or could not write is said in the language of the page
    const answered = async (answer, words) => {
      await o.evaluate((a) => {
        window.realFetch = window.realFetch || window.fetch;
        window.fetch = (url, opts) => {
          const q = opts && opts.body ? JSON.parse(opts.body) : {};
          if (!q.params || q.params[2] !== 'setRadioConfig') return window.realFetch(url, opts);
          return Promise.resolve(new Response(JSON.stringify({ jsonrpc: '2.0', id: q.id, result: [0, a] }), { status: 200 }));
        };
      }, answer);
      await o.click('#radio-cfg-form button[type=submit]');
      await o.click('#confirm-ok-btn');
      await o.locator('#toast-region', { hasText: words }).first().waitFor({ state: 'visible', timeout: 5000 });
      await o.evaluate(() => { window.fetch = window.realFetch; });
    };
    await answered({ ok: false, refused: 'radar', error: 'raw words' }, 'Choose channel 36, 40, 44 or 48');
    await answered({ ok: false, refused: 'busy', error: 'raw words' }, 'another change is being saved');
    await answered({ ok: false, not_saved: '/etc/config/wireless', error: 'raw words' }, 'could not write /etc/config/wireless');
    // Another channel: the page says that the devices lose the Wi-Fi, or that they follow once the trial is open, and only if nothing else changes
    const asks = async (ch, ht) => {
      await o.selectOption('#rcfg-ch', ch);
      if (ht) await o.selectOption('#rcfg-ht', ht);
      await o.click('#radio-cfg-form button[type=submit]');
      const words = await o.textContent('#confirm-body');
      await o.keyboard.press('Escape');
      await o.selectOption('#rcfg-band', '24g'); await o.selectOption('#rcfg-band', '5g');   // as saved
      return /follow/.test(words);
    };
    assert(!(await asks('44')), 'the trial is closed: no promise that the devices follow');
    await o.click('.nav-btn[data-tab="system"]');
    await o.click('#trials-details > summary');
    const trial = (n) => o.locator(`#trials-list button[data-trial="${n}"]`);
    assert.equal(await o.locator('#trials-list .trial-row').count(), 13, 'the trials that this image has');
    await trial('csa').click();
    await o.locator('#trials-list button[data-trial="csa"]', { hasText: 'Close' }).waitFor({ state: 'visible', timeout: 5000 });
    await trial('uapsd').click();
    await o.locator('#trials-list .trial-row', { hasText: 'Restart the i29' }).waitFor({ state: 'visible', timeout: 5000 });
    await o.click('.nav-btn[data-tab="wifi"]');
    await o.click('#wsub-tab-ssids');
    assert(await asks('44'), 'the trial is open: the devices follow');
    assert(!(await asks('36')) && !(await asks('44', 'VHT40')), 'the same channel, or another width too: nothing to follow');
    await o.selectOption('#rcfg-band', '24g');
    await o.click('#wsub-tab-rf');
    await o.click('#wtune-details > summary');
    assert(await o.isVisible('#rf-24-btn') && !(await o.isVisible('#rf-autochannel-chk')), '6.12: the automatic channel at night is offered before its trial');
    assert(!(await o.isVisible('#wtune-rts')) && !(await o.isVisible('#wtune-frag')) && !(await o.isVisible('#wtune-wmm')) && !(await o.isVisible('#wtune-uapsd')), '6.12: ignored tuning options offered');
    // What is saved holds the fields that the page shows, and no value for a box that nobody sees
    const tuned = async (p) => {
      await p.click('#wtune-form button[type=submit]');
      await p.click('#confirm-ok-btn');
      for (let i = 0; i < 50 && !(await p.evaluate(() => !!window.lastTuning)); i++) await p.waitForTimeout(100);
      return p.evaluate(() => Object.keys(window.lastTuning || {}).sort());
    };
    const always = ['beacon_int', 'bss_transition', 'dtim_period', 'max_inactivity', 'short_preamble'];
    assert.deepEqual(await tuned(o), always, '6.12: a hidden tuning option is saved');
    await o.click('#steer-adv > summary');
    assert(!(await o.isVisible('#steer-btm')) && await o.isVisible('#steer-en'), '6.12: steering without 802.11v offered, where it does nothing');
    assert(/either band|une ou l’autre bande/.test(await o.locator('#steer-form').innerText()), '6.12: the weak threshold is still said to be for 5 GHz only');
    // Steering writes the 802.11k list: the card of the neighbours says so, only while it is on
    await o.click('#wsub-tab-fleet');
    assert(await o.isVisible('#nr-form') && !(await o.isVisible('#fleet-card')) && !(await o.isVisible('#btn-nbr-sync-fleet')), '6.12: the fleet is offered without i29-acme');
    assert.equal(await o.locator('#wsub-tab-fleet').innerText(), '802.11k Neighbors');
    assert(await o.isVisible('#nr-off') && !(await o.isVisible('#nr-steer')), '6.12: steering is off, the neighbours card says otherwise');
    const steer = async (on) => {
      await o.evaluate((v) => {
        document.querySelector('#steer-en').checked = v;
        document.querySelector('#steer-form button[type=submit]').click();
      }, on);
      await o.locator('#nr-steer').waitFor({ state: on ? 'visible' : 'hidden', timeout: 8000 });
      assert.equal(await o.isVisible('#nr-off'), !on, '6.12: 802.11k said to be off while steering uses it');
    };
    await o.evaluate(() => { document.querySelector('#steer-btm').checked = false; });
    await steer(true);
    assert.equal(await o.evaluate(() => window.lastSteer && window.lastSteer.en_btm), true, '6.12: a box that nobody sees switches 802.11v off');
    await steer(false);
    await shown('system', ['#uplink-form', '#btn-mode-form', '#cpu-prof-form'], ['#snmp-form', '#cpu-prof-na']);
    assert.equal(await o.locator('#btn-mode-sel option[value="reboot"]:not([disabled])').count(), 1, '6.12: restart by the button missing');
    await o.waitForFunction(() => document.querySelector('#cpu-prof-sel').value === 'default');
    await o.click('#svc-details > summary');
    await o.locator('#svc-tbody', { hasText: 'Runs once at start-up' }).waitFor({ state: 'visible', timeout: 5000 });
    await o.check('#up-en');
    await o.click('#uplink-form button[type=submit]');
    await o.locator('#uplink-badges', { hasText: 'Connection up' }).waitFor({ state: 'visible', timeout: 5000 });
    // F8: the action that was chosen is still there when the page has read the settings again, and a Wi-Fi held off is said
    await o.selectOption('#up-act', 'wifi_off');
    await o.fill('#up-ip1', '192.0.2.1');
    await o.click('#uplink-form button[type=submit]');
    await o.locator('#uplink-badges', { hasText: 'Wi-Fi switched off meanwhile' }).waitFor({ state: 'visible', timeout: 5000 });
    assert.equal(await o.inputValue('#up-act'), 'wifi_off', '6.12: the action of the connection watch is lost');
    await o.selectOption('#up-act', 'alert');
    await o.fill('#up-ip1', '192.168.1.1');
    await o.click('#uplink-form button[type=submit]');
    await o.locator('#uplink-badges', { hasText: 'Wi-Fi switched off meanwhile' }).waitFor({ state: 'detached', timeout: 5000 });
    assert(/0123456(?!7)/.test(await o.locator('#fw-commit').innerText()), '6.12: the page does not say which image runs');
    await o.click('#fw-check-btn');
    await o.locator('#fw-check-out', { hasText: 'The image is accepted.' }).waitFor({ state: 'visible', timeout: 5000 });
    await shown('security', ['#sec-subtabs', '#webto-form'], []);
    await o.click('.nav-btn[data-tab="system"]');
    // Before a factory reset: the Wi-Fi files that were added to the image go too
    await o.click('#ext-reset-btn');
    assert(/tools\/i29_wifi_fw\.py/.test(await o.textContent('#confirm-body')), '6.12: nothing said about the Wi-Fi files before a reset');
    await o.keyboard.press('Escape');
    // An image without the i29's Wi-Fi firmware: the page says so in the user's language, with the remedy
    await o.evaluate(() => {
      const before = window.fetch;
      window.fetch = (url, opts) => {
        const q = opts && opts.body ? JSON.parse(opts.body) : {};
        if (!q.params || q.params[2] !== 'checkFirmwareImage') return before(url, opts);
        window.fetch = before;
        const r = { ok: false, error: 'This image has no Wi-Fi firmware for the i29', reason: 'no_wifi', size: 7340032, board: 'tenda,i29-guard' };
        return Promise.resolve(new Response(JSON.stringify({ jsonrpc: '2.0', id: q.id, result: [0, r] }), { status: 200 }));
      };
      document.querySelector('#fw-check-btn').click();
    });
    await o.waitForFunction(() => /tools\/i29_wifi_fw\.py/.test(document.querySelector('#fw-check-out').textContent), null, { timeout: 5000 });
    // Opened by a line of /etc/i29pro_trials.conf: the network mode, which limits the width, WMM and the RTS threshold (T265)
    const opened = await oCtx.newPage();
    opened.on('pageerror', (x) => pageErrs.push('owrt, trials: ' + x.message));
    await opened.goto(baseUrl + '?owrt=1&demo_trials=1', { waitUntil: 'networkidle' });
    // The other i29s and Let's Encrypt (F7): both ask i29acme, each has its line
    assert.deepEqual(await opened.evaluate(() => ['fleet-card', 'btn-nbr-sync-fleet', 'acme-card'].filter((i) => document.getElementById(i).classList.contains('cap-off'))), [], '6.12: a trial of F7 stays closed');
    assert.deepEqual(await o.evaluate(() => ['fleet-card', 'btn-nbr-sync-fleet', 'acme-card'].filter((i) => !document.getElementById(i).classList.contains('cap-off'))), [], '6.12: F7 is open without its trial');
    // SNMP (F7b): nothing is proposed as a community, and a short one does not leave the page
    await opened.click('.nav-btn[data-tab="system"]');
    await opened.click('#snmp-details > summary');
    await opened.locator('#snmp-form').waitFor({ state: 'visible', timeout: 5000 });
    assert.equal(await opened.inputValue('#snmp-comm'), '', 'SNMP: a community is proposed');
    const snmpSent = () => opened.evaluate(() => window.lastSnmp || null);
    await opened.check('#snmp-en');
    await opened.locator('#snmp-fields').waitFor({ state: 'visible', timeout: 5000 });
    await opened.fill('#snmp-comm', 'public');
    await opened.click('#snmp-form button[type=submit]');
    assert.equal(await snmpSent(), null, 'SNMP: a short community was sent');
    await opened.fill('#snmp-comm', 'house-word_1');
    await opened.click('#snmp-form button[type=submit]');
    await opened.waitForFunction(() => window.lastSnmp, null, { timeout: 5000 });
    assert.deepEqual(await snmpSent(), { enabled: true, description: 'i29 Pro', sys_location: '', ro_community: 'house-word_1' }, 'SNMP: what the page sends');
    await opened.click('.nav-btn[data-tab="wifi"]');
    await opened.click('#wsub-tab-ssids');
    const widths = () => opened.locator('#rcfg-ht option:not([disabled])').evaluateAll((e) => e.map((x) => x.value));
    assert.deepEqual([(await opened.locator('#rcfg-ch option').evaluateAll((e) => e.map((x) => x.value))).includes('52'), (await widths()).includes('VHT160'), await opened.evaluate(() => document.querySelector('#rcfg-country').readOnly)],
      [true, true, false], 'the trial of the radar channels does not open them, 160 MHz and the country');
    assert.equal(await opened.inputValue('#rcfg-mode'), 'anacax', 'the mode in use is not the one shown');
    await opened.selectOption('#rcfg-mode', 'an');
    assert.deepEqual([await widths(), await opened.inputValue('#rcfg-ht')], [['VHT20', 'VHT40', 'auto'], 'VHT40'], 'Wi-Fi 4 with more than 40 MHz');
    await opened.selectOption('#rcfg-mode', 'a');
    assert.deepEqual([await widths(), await opened.inputValue('#rcfg-ht')], [['VHT20', 'auto'], 'VHT20'], '802.11a with more than 20 MHz');
    await opened.selectOption('#rcfg-band', '24g');
    assert.equal(await opened.inputValue('#rcfg-mode'), 'gnax', 'the mode of 2.4 GHz is not the one in use');
    assert.deepEqual(await opened.locator('#rcfg-mode option').evaluateAll((e) => e.map((x) => x.value)), ['bgnax', 'gnax', 'bgn', 'gn', 'bg', 'g', 'b'], 'a mode of 2.4 GHz is missing');
    await opened.selectOption('#rcfg-mode', 'bg');
    await opened.evaluate(() => {
      const before = window.fetch;
      window.fetch = (url, opts) => {
        const q = opts && opts.body ? JSON.parse(opts.body) : {};
        if (q.params && /^set(RadioConfig|PrimarySsid)$/.test(q.params[2])) window.asked = q.params[3];
        return before(url, opts);
      };
    });
    // Not waitForFunction: the page forbids eval, which it needs when the answer does not come at once
    const asked = async () => { for (let i = 0; i < 50 && !(await opened.evaluate(() => !!window.asked)); i++) await opened.waitForTimeout(100); };
    await opened.click('#radio-cfg-form button[type=submit]');
    await opened.click('#confirm-ok-btn');
    await asked();
    assert.deepEqual(await opened.evaluate(() => [window.asked.band, window.asked.mode, window.asked.htmode]), ['24g', 'bg', 'VHT20'], 'the request does not hold the mode');
    // The time between two keys of a network: 0 is never, not a missing value
    await opened.locator('#ssid-tbody tr[data-section="radio1_0"] [data-act="edit"]').click();
    await opened.click('#pssid-adv > summary');
    assert.equal(await opened.inputValue('#pssid-rekey'), '86400', 'a network without its own value: a day');
    await opened.fill('#pssid-rekey', '0');
    await opened.evaluate(() => { window.asked = null; });
    await opened.click('#primary-ssid-form button[type=submit]');
    await opened.click('#confirm-ok-btn');
    await asked();
    assert.equal(await opened.evaluate(() => window.asked.rekey), 0, 'never renew the key: not asked');
    // More than two networks on a band (T265, W31): "Add a network" goes on after the guest networks, up to 7 and 4 names
    const names = (pg) => pg.locator('#ssid-tbody tr').evaluateAll((e) => e.map((x) => x.dataset.section));
    const addNet = async (pg, ssid, band) => {
      if (await pg.locator('#net-card').evaluate((el) => el.open)) await pg.click('#net-close-btn');
      await pg.click('#net-add-btn');
      if (band) await pg.selectOption('#net-band', band);
      const title = await pg.textContent('#net-title'), before = (await names(pg)).length;
      await pg.fill('#guest-ssid', ssid);
      await pg.fill('#guest-key', 'AddedKey2026!');
      await pg.click('#guest-save-btn');
      await pg.click('#confirm-ok-btn');
      for (let i = 0; i < 50 && (await names(pg)).length < before + (band === 'both' ? 2 : 1); i++) await pg.waitForTimeout(100);
      return title;
    };
    assert.equal(await addNet(opened, 'Guests5'), 'Guest / IoT 5 GHz', 'the missing guest network comes first');
    assert.equal(await addNet(opened, 'Cameras', 'both'), 'Network 3, Both Bands');
    assert.equal(await addNet(opened, 'Sensors'), 'Network 4, 2.4 GHz');
    assert.deepEqual((await names(opened)).sort(), ['radio0_0', 'radio0_1', 'radio0_2', 'radio0_3', 'radio1_0', 'radio1_1', 'radio1_2'], 'the added networks are not in the list');
    const row = (sec) => opened.locator(`#ssid-tbody tr[data-section="${sec}"]`);
    assert.match(await row('radio1_2').innerText(), /Network 3, 5 GHz[^]*Cameras/, 'an added network has no name of its own');
    assert.deepEqual([await row('radio0_1').locator('[data-act="remove"]').count(), await row('radio0_0').locator('[data-act="remove"]').count(), await row('radio0_2').locator('[data-act="remove"]').count()], [0, 0, 1], 'only an added network can be removed');
    await opened.click('#net-close-btn');
    await row('radio0_2').locator('[data-act="edit"]').click();
    assert.equal(await opened.inputValue('#guest-ssid'), 'Cameras', 'the card shows another network');
    if (!(await opened.isVisible('#guest-block-lan'))) await opened.click('#guest-adv > summary');
    await opened.check('#guest-block-lan');
    await opened.click('#guest-save-btn');
    await opened.click('#confirm-ok-btn');
    await opened.waitForTimeout(500);
    await opened.click('#net-close-btn');
    await row('radio0_3').locator('[data-act="edit"]').click();
    assert.equal(await opened.isChecked('#guest-block-lan'), false, 'the isolation of one network is shown for another');
    await opened.click('#net-close-btn');
    await row('radio0_2').locator('[data-act="edit"]').click();
    assert.equal(await opened.isChecked('#guest-block-lan'), true, 'the isolation of an added network is not shown');
    await opened.click('#net-close-btn');
    await row('radio0_2').locator('[data-act="remove"]').click();
    assert.match(await opened.textContent('#confirm-dialog'), /"Cameras"/);
    await opened.click('#confirm-ok-btn');
    await row('radio0_2').waitFor({ state: 'detached', timeout: 5000 });
    assert.equal(await opened.locator('#net-card').evaluate((el) => el.open), false, 'the card of a network that is gone stays open');
    assert.equal(await row('radio1_2').count(), 1, 'the other band lost its network too');
    // A device of an added network: "block" opens the filter of that network, not the one of the main or the guest network
    await opened.evaluate(() => fetch('/ubus', { method: 'POST', body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'call', params: ['', 'i29pro', 'steerStation', { mac: '7c:9e:bd:65:43:21', target_ifname: 'wlan0.4' }] }) }));
    for (let i = 0; i < 20 && !/^Network 4, 2.4 GHz/.test(await opened.textContent('#net-title')); i++) {   // until the list is read again
      if (await opened.locator('#net-card').evaluate((el) => el.open)) await opened.click('#net-close-btn');
      await opened.waitForTimeout(500);
      await opened.click('.nav-btn[data-tab="clients"]');
      await opened.locator('tr', { hasText: 'garden-cam' }).getByRole('button', { name: 'Details' }).click();
      await opened.locator('#client-dialog').getByRole('button', { name: 'Deny MAC' }).click();
    }
    assert.match(await opened.textContent('#net-title'), /^Network 4, 2.4 GHz/, 'the filter of another network opens');
    for (const n of ['A', 'B', 'C', 'D']) await addNet(opened, 'Net' + n);
    assert.equal(await opened.textContent('#net-title'), 'Network 7, 2.4 GHz \u2022 NetD');
    assert.deepEqual(await opened.locator('#net-band option:not([disabled])').evaluateAll((e) => e.map((x) => x.value)), ['24g'], '5 GHz takes 4 names');
    assert.equal(await addNet(opened, 'NetE'), 'Network 4, 5 GHz', 'the last one is on 5 GHz');
    if (await opened.locator('#net-card').evaluate((el) => el.open)) await opened.click('#net-close-btn');
    assert(!(await opened.isVisible('#net-add-btn')), 'a twelfth network is offered');
    await opened.click('#wsub-tab-rf');
    await opened.click('#wtune-details > summary');
    assert(await opened.isVisible('#wtune-wmm') && await opened.isVisible('#wtune-rts') && await opened.isVisible('#wtune-uapsd'), 'WMM, U-APSD and the RTS threshold: still closed');
    assert.deepEqual(await tuned(opened), [...always, 'rts_threshold', 'uapsd', 'wmm'].sort(), 'an open tuning option is not saved');
    await opened.close();
    // 64 or 127 devices for each band: what 127 costs is read before the choice, and said again in the question
    const crowd = await oCtx.newPage();
    crowd.on('pageerror', (x) => pageErrs.push('owrt, devices: ' + x.message));
    await crowd.goto(baseUrl + '?owrt=1', { waitUntil: 'networkidle' });
    await crowd.click('.nav-btn[data-tab="wifi"]');
    await crowd.click('#wsub-tab-ssids');
    await addNet(crowd, 'Guests5');
    if (await crowd.locator('#net-card').evaluate((el) => el.open)) await crowd.click('#net-close-btn');
    assert(!(await crowd.isVisible('#net-add-btn')), 'a third network is offered before its trial');
    await crowd.click('.nav-btn[data-tab="wifi"]');
    await crowd.click('#wsub-tab-rf');
    await crowd.click('#limits-details > summary');
    assert.deepEqual([await crowd.inputValue('#maxsta-sel'), await crowd.isVisible('#maxsta-more')], ['64', false], '64 devices is not what the page starts with');
    await crowd.selectOption('#maxsta-sel', '127');
    assert.equal(await crowd.locator('#maxsta-more li:visible').count(), 4, 'what 127 devices cost is not shown');
    await crowd.click('#maxsta-form button[type=submit]');
    assert.match(await crowd.textContent('#confirm-body'), /127.*slower.*memory/s, 'the question does not say what it costs');
    await crowd.click('#confirm-ok-btn');
    await crowd.locator('.toast', { hasText: '127' }).first().waitFor({ timeout: 5000 });
    assert.equal(await crowd.getAttribute('#pssid-max', 'max'), '127', 'a network cannot have more than 64 yet');
    await crowd.click('#wsub-tab-ssids');
    await crowd.click('#wsub-tab-rf');
    assert.equal(await crowd.inputValue('#maxsta-sel'), '127', 'the choice is not the one shown');
    await crowd.close();
    // The rescue system in the flash is damaged (T260): the question before an update says it first
    const hurt = await oCtx.newPage();
    hurt.on('pageerror', (x) => pageErrs.push('owrt, alerts: ' + x.message));
    await hurt.goto(baseUrl + '?owrt=1&demo_alert=1', { waitUntil: 'networkidle' });
    await hurt.waitForSelector('#app-shell:not([hidden])');
    await hurt.click('.nav-btn[data-tab="system"]');
    await hurt.click('#fw-check-btn');
    await hurt.locator('#fw-check-out', { hasText: 'The image is accepted.' }).waitFor({ state: 'visible', timeout: 5000 });
    // The present system as a file, before the update (T260): what goes wrong stops the update, and nothing is said to be saved
    const saveAnswers = (status, body, headers) => hurt.evaluate(([status, body, headers]) => {
      const before = window.fetch;
      window.fetch = (url, opts) => {
        if (url !== '/cgi-bin/fw-download') return before(url, opts);
        window.fetch = before;
        window.saveAsked = opts.method + ' ' + opts.headers.Authorization.slice(0, 7);
        return Promise.resolve(new Response(body, { status, headers }));
      };
    }, [status, body, headers]);
    let files = 0;
    hurt.on('download', () => { files++; });
    for (const [status, body, headers, words] of [
      [409, '{"ok":false,"error":"Another download of the system is already running"}', {}, /could not be saved\. Another download[\s\S]*has not started/],
      [504, '<h1>Gateway Timeout</h1>', {}, /could not be saved\. HTTP 504\n[\s\S]*has not started/],
      [200, 'cut', { 'Content-Disposition': 'attachment; filename="i29-pro-0123456.bin"', 'X-Image-Sha256': '0'.repeat(64) }, /is not the one that the i29 sent[\s\S]*has not started/]]) {
      await saveAnswers(status, body, headers);
      await hurt.click('#fw-flash-btn');
      await hurt.locator('#fw-save-out', { hasText: words }).waitFor({ state: 'visible', timeout: 5000 });
      assert.equal(await hurt.evaluate(() => window.saveAsked), 'POST Bearer ', 'The system is not asked for with the session');
      await hurt.waitForTimeout(200);
      assert.equal(await hurt.evaluate(() => document.querySelector('#confirm-dialog').open), false, 'The update goes on although the present system was not saved');
      assert.equal(await hurt.isDisabled('#fw-flash-btn'), false, 'No new try after a system that was not saved');
    }
    assert.equal(files, 0, 'A file that is not the system of the i29 was given to the user');
    await hurt.uncheck('#fw-save-first');
    await hurt.click('#fw-flash-btn');
    await hurt.waitForSelector('#confirm-dialog[open]');
    assert(/is not saved\. Write this image/.test(await hurt.textContent('#confirm-body')), 'The question before an update does not say that the present system is not saved');
    await hurt.keyboard.press('Escape');
    await hurt.check('#fw-save-first');
    const [first] = await Promise.all([hurt.waitForEvent('download', { timeout: 5000 }), hurt.click('#fw-flash-btn')]);
    assert.equal(first.suggestedFilename(), 'i29-pro-0123456.bin', 'The present system is not saved before the update');
    await hurt.waitForSelector('#confirm-dialog[open]');
    assert(/saved in i29-pro-0123456\.bin.*Write this image/.test(await hurt.textContent('#confirm-body')), 'The question before an update does not name the file');
    assert(/^The small system that starts when an update has failed can no longer be read/.test(await hurt.textContent('#confirm-body')), 'Nothing said of the damaged rescue system before an update');
    await hurt.close();
    const [saved] = await Promise.all([o.waitForEvent('download', { timeout: 5000 }), o.click('#fw-save-btn')]);
    assert.equal(fs.readFileSync(await saved.path(), 'utf8'), 'i29 Pro demo: no system here\n', 'The file saved is not the one that was sent');
    await o.locator('#fw-save-out', { hasText: /saved in i29-pro-0123456\.bin[\s\S]*SHA-256: [0-9a-f]{64}[\s\S]*i29-flash/ }).waitFor({ state: 'visible', timeout: 5000 });
    o.on('download', () => pageErrs.push('owrt: the present system is saved twice'));
    // An upgrade that stops (A50): the banner stays as long as it runs, although the i29 answers; then the page says why
    await o.click('#fw-check-btn');
    await o.locator('#fw-check-out', { hasText: 'The image is accepted.' }).waitFor({ state: 'visible', timeout: 5000 });
    await o.evaluate(() => {
      const before = window.fetch;
      window.fwAsked = 0;
      window.fetch = (url, opts) => {
        const q = opts && opts.body && typeof opts.body === 'string' ? JSON.parse(opts.body) : {};
        if (!q.params || q.params[2] !== 'getFirmwareUpgrade') return before(url, opts);
        window.fwAsked++;
        const stopped = window.fwAsked > 2;
        if (stopped) window.fetch = before;
        const r = stopped ? { ok: true, running: false, failed: true, code: 3, sysupgrade_msg: 'Failed to write the archive' } : { ok: true, running: true, failed: false };
        return Promise.resolve(new Response(JSON.stringify({ jsonrpc: '2.0', id: q.id, result: [0, r] }), { status: 200 }));
      };
    });
    await o.click('#fw-flash-btn');
    await o.waitForSelector('#confirm-dialog[open]');
    assert(!/no longer be read/.test(await o.textContent('#confirm-body')), 'A damaged rescue system is said before an update, and it is good');
    await o.click('#confirm-ok-btn');
    for (let i = 0; i < 150 && await o.evaluate(() => window.fwAsked) < 2; i++) await o.waitForTimeout(100);   // waitForFunction needs eval, which the page forbids
    assert.equal(await o.locator('#reconn-banner').isVisible(), true, 'The banner is gone while the upgrade runs');
    assert.equal(await o.isDisabled('#fw-flash-btn'), true, 'A second upgrade can be asked for while one runs');
    await o.locator('#fw-check-out', { hasText: /has stopped[\s\S]*Failed to write the archive/ }).waitFor({ state: 'visible', timeout: 15000 });
    assert.equal(await o.locator('#reconn-banner').isVisible(), false, 'The page still waits for a restart after the upgrade has stopped');
    assert.equal(await o.isDisabled('#fw-check-btn'), false, 'No new try after an upgrade that stopped');
    await o.click('.nav-btn[data-tab="security"]');
    await o.click('#ssub-tab-posture');
    await o.selectOption('#webto-preset', 'custom');
    await o.fill('#webto-in', '2');   // the demo takes any value: the router refuses 1-59
    await o.evaluate(() => { document.querySelector('#webto-in').min = '0'; });
    await o.click('#webto-form button[type=submit]');
    await o.waitForSelector('#login-view:not([hidden])', { timeout: 15000 });
    // Sign-in: the page says why it is refused, from what the web server and the router answer
    const refused = async (answers, words) => {
      await o.evaluate((a) => {
        window.fetch = (url, opts) => {
          const q = JSON.parse(opts.body);
          const r = Object.assign({ jsonrpc: '2.0', id: q.id }, a[q.params[2]] || { result: [0, {}] });
          return Promise.resolve(new Response(JSON.stringify(r), { status: 200 }));
        };
      }, answers);
      await o.fill('#login-pass', 'some password');
      await o.click('#login-btn');
      await o.locator('#login-error', { hasText: words }).waitFor({ state: 'visible', timeout: 5000 });
    };
    const silentCode = async (p) => {
      await p.evaluate(() => { window.fetch = () => Promise.reject(new TypeError('Failed to fetch')); });
      await p.fill('#login-totp', '123456');
      await p.click('#login-btn');
      await p.locator('#login-error', { hasText: 'No answer' }).waitFor({ state: 'visible', timeout: 5000 });
    };
    const passes = { login: { result: [0, { ubus_rpc_session: 'a'.repeat(32) }] } };
    await refused({ login: { result: [6] } }, 'Invalid');
    await refused({ login: { error: { code: -32004, message: 'Too many failed logins, try again later' } } }, 'Wait one minute');
    await refused({ ...passes, getTotpStatus: { result: [0, { ok: true, enabled: true, broken: true }] } }, 'rm /etc/i29pro_totp.secret');
    // Not the password: the router answers without checking it, or does not answer
    await refused({ login: { error: { code: -32000, message: 'Object not found' } } }, 'could not check the password (Object not found)');
    await refused({ ...passes, getTotpStatus: { result: [4] } }, 'could not check the password');
    const silent = async (p, words) => {
      await p.evaluate(() => { window.fetch = () => Promise.reject(new TypeError('Failed to fetch')); });
      await p.fill('#login-pass', 'some password');
      await p.click('#login-btn');
      await p.locator('#login-error', { hasText: words }).waitFor({ state: 'visible', timeout: 5000 });
    };
    await silent(o, 'open this address instead: https://127.0.0.1/');
    // The clock of the router: said when it is not the one of this computer, whose time zone the page can write as the router wants it
    const clock = async (timezoneId, rule) => {
      const zCtx = await browser.newContext({ timezoneId, viewport: { width: 1280, height: 900 } });
      const z = await zCtx.newPage();
      z.on('pageerror', (x) => pageErrs.push('clock: ' + x.message));
      await z.goto(baseUrl + '?owrt=1', { waitUntil: 'networkidle' });
      await z.waitForSelector('#app-shell:not([hidden])');
      const hint = z.locator('#sys-form').locator('xpath=preceding-sibling::p[contains(@class, "tz-hint")]');
      await z.click('.nav-btn[data-tab="system"]');
      if (rule) {
        await hint.waitFor({ state: 'visible', timeout: 5000 });
        assert(/\d\d:\d\d.*\d\d:\d\d/.test(await hint.textContent()), `clock of ${timezoneId}: the two hours are missing`);
      } else {
        assert(!(await hint.isVisible()), 'clock: a difference is said where there is none');
      }
      await z.click('#sys-tz-btn');
      assert.equal(await z.inputValue('#sys-tz'), rule || 'UTC0', `time zone of ${timezoneId}`);
      if (timezoneId === 'America/St_Johns') {   // the demo takes this one
        await z.click('#sys-form button[type=submit]');
        await hint.waitFor({ state: 'hidden', timeout: 15000 });
        // A restored backup: the page names what was not taken from it
        await z.click('.nav-btn[data-tab="security"]');
        await z.click('#ssub-tab-backup');
        await z.setInputFiles('#restore-file', { name: 'i29.tar.gz', mimeType: 'application/gzip', buffer: Buffer.alloc(400) });
        await z.click('#restore-btn');
        await z.click('#confirm-dialog[open] #confirm-ok-btn');
        await z.locator('#toast-region', { hasText: '5 GHz 100 → 36' }).waitFor({ timeout: 5000 });
      }
      await zCtx.close();
    };
    await clock('UTC', '');
    await clock('Europe/Paris', 'CET-1CEST,M3.5.0,M10.5.0/3');
    await clock('America/St_Johns', '<-0330>3:30<-0230>,M3.2.0,M11.1.0');
    await clock('Australia/Lord_Howe', '<+1030>-10:30<+11>-11,M10.1.0,M4.1.0');
    // The same over https (no server needed: the files are given by this test)
    const sCtx = await browser.newContext({ serviceWorkers: 'block' });
    const s = await sCtx.newPage();
    await s.route('https://i29.test/**', async (route) => {
      const u = new URL(route.request().url());
      await route.fulfill({ response: await route.fetch({ url: baseUrl.replace(/\/$/, '') + u.pathname + u.search }) });
    });
    await s.goto('https://i29.test/?owrt=1');
    await s.waitForSelector('#app-shell:not([hidden])');
    await s.evaluate(() => document.querySelector('#logout-btn').click());
    await s.waitForSelector('#login-view:not([hidden])');
    await silent(s, 'No answer from the router');
    await sCtx.close();
    // 2FA on, and the router has not got the time after a power cut: said before the code is typed, and when it is refused
    const noTime = { ...passes, getTotpStatus: { result: [0, { ok: true, enabled: true, clock_unset: true }] },
      manageTotp: { result: [0, { ok: false, enabled: true, verified: false, clock_unset: true, error: 'Invalid 6-digit TOTP code' }] } };
    await refused(noTime, 'does not know the time');
    assert(await o.isVisible('#login-totp'), '2FA without the time: no field for the code');
    await o.fill('#login-totp', '123456');
    await o.click('#login-btn');
    await o.waitForFunction(() => !document.querySelector('#login-btn').disabled && /date -s/.test(document.querySelector('#login-error').textContent)
      && !document.querySelector('#login-error').hidden, null, { timeout: 5000 });
    // The code, when the connection is lost: not "invalid code"
    await silentCode(o);
    await o.evaluate(() => { document.querySelector('#login-totp-wrap').hidden = true; });
    await refused({ login: { result: [6] } }, 'Invalid');
    // No password on the router: the page asks for one before anything else
    await o.evaluate((login) => {
      window.sent = [];
      window.fetch = (url, opts) => {
        const q = JSON.parse(opts.body), m = q.params[2];
        window.sent.push(m);
        const a = { login, getTotpStatus: { result: [0, { ok: true, enabled: false, no_password: true }] }, setRootPassword: { result: [0, { ok: true }] } };
        return Promise.resolve(new Response(JSON.stringify(Object.assign({ jsonrpc: '2.0', id: q.id }, a[m] || { result: [0, {}] })), { status: 200 }));
      };
    }, passes.login);
    await o.fill('#login-pass', '');
    await o.click('#login-btn');
    await o.waitForSelector('#first-pw:not([hidden])', { timeout: 5000 });
    assert(!(await o.isVisible('#app-shell')) && !(await o.isVisible('#login-pass')), 'no password: the console opened');
    await o.fill('#fpw-new', 'a-long-password'); await o.fill('#fpw-conf', 'another-password');
    await o.click('#fpw-btn');
    await o.locator('#login-error', { hasText: 'match' }).waitFor({ state: 'visible', timeout: 5000 });
    assert.deepEqual(await o.evaluate(() => window.sent), ['login', 'getTotpStatus'], 'no password: something else was asked first');
    await o.fill('#fpw-conf', 'a-long-password');
    await o.press('#fpw-conf', 'Enter');
    await o.waitForSelector('#app-shell:not([hidden])', { timeout: 5000 });
    assert.equal(await o.evaluate(() => window.sent[2]), 'setRootPassword');
    assert(!(await o.isVisible('#login-view')), 'the login page stayed');
    await oCtx.close();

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
