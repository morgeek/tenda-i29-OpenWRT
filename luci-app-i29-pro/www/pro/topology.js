(function (w) {
  'use strict';

  function render(d, ctx) {
    var $ = ctx.$;
    var ce = ctx.ce;
    var clearEl = ctx.clearEl;
    var t = ctx.t;
    var state = ctx.state;
    var cap = ctx.cap;
    var socketText = ctx.socketText;
    var fmtLinkSpeed = ctx.fmtLinkSpeed;
    var fmtClientHost = ctx.fmtClientHost;
    var getSavedNames = ctx.getSavedNames;
    var calcRfHealth = ctx.calcRfHealth;
    var openClientDetail = ctx.openClientDetail;

    var svg = $('topo-svg');
    if (!svg) return;
    var card = $('topo-card');
    if (card) {
      card.classList.add('topo-card-live');
      if (state.topoPaused) card.classList.add('is-paused'); else card.classList.remove('is-paused');
    }
    var mBtn = $('topo-motion-btn');
    if (mBtn && !mBtn._topoBound) {
      mBtn._topoBound = true;
      mBtn.addEventListener('click', function () {
        state.topoPaused = !state.topoPaused;
        var c = $('topo-card');
        if (c) c.classList.toggle('is-paused', !!state.topoPaused);
        mBtn.textContent = t(state.topoPaused ? 'resume' : 'pause');
      });
    }
    clearEl(svg);
    var leg = $('topo-legend');
    if (leg) {
      clearEl(leg);
      leg.appendChild(ce('span', 'badge badge-ok', t('topo_leg_good')));
      leg.appendChild(ce('span', 'badge badge-warn', t('topo_leg_warn')));
      leg.appendChild(ce('span', 'badge badge-bad', t('topo_leg_bad')));
    }
    var ns = 'http://www.w3.org/2000/svg';
    function mk(tag, attrs, txt) {
      var el = document.createElementNS(ns, tag);
      if (attrs) Object.keys(attrs).forEach(function (k) { el.setAttribute(k, String(attrs[k])); });
      if (txt != null) el.textContent = String(txt);
      return el;
    }
    function trunc(s, n) { s = String(s || ''); return s.length > n ? (s.slice(0, n - 1) + '…') : s; }
    function goTab(tabName) {
      var nb = document.querySelector('.nav-btn[data-tab="' + tabName + '"]');
      if (nb) nb.click();
    }

    var pg = d.ping || {}, sys = d.system || {}, ppa = d.ppa || {}, th = d.thermal || {};
    var ports = d.ports || [], p0 = ports[0] || {}, names = getSavedNames(), stas = d.stations || [];
    var knownSet = {}; (d.known_macs || []).forEach(function (m) { knownSet[m.toLowerCase()] = true; });
    var hasKnown = !!(d.known_macs && d.known_macs.length);
    var ethNow = (state.hist && state.hist.eth1 && state.hist.eth1.length) ? state.hist.eth1[state.hist.eth1.length - 1] : 0;
    var flowDur = ethNow >= 100 ? '1.1s' : (ethNow >= 10 ? '2.0s' : '3.8s');
    svg.style.setProperty('--flow-dur', flowDur);

    var r5 = null, r2 = null;
    (d.radios || []).forEach(function (r) { if (r.band === '5 GHz') r5 = r; else if (r.band === '2.4 GHz') r2 = r; });
    var st5 = stas.filter(function (s) { return s.band === '5 GHz'; }).sort(function (a, b) { return ((b.rx_bytes || 0) + (b.tx_bytes || 0)) - ((a.rx_bytes || 0) + (a.tx_bytes || 0)); });
    var st2 = stas.filter(function (s) { return s.band !== '5 GHz'; }).sort(function (a, b) { return ((b.rx_bytes || 0) + (b.tx_bytes || 0)) - ((a.rx_bytes || 0) + (a.tx_bytes || 0)); });
    var hwPct = (ppa.bridge_hw_pct != null) ? ppa.bridge_hw_pct : ppa.hw_ratio_pct;
    var hwRatio = !cap('ppa') ? ethNow + ' Mbps' : ((hwPct != null) ? ('PPA ' + hwPct + '% HW') : 'PPA HW');
    var modeTxt = (state.modeStatus && state.modeStatus.mode === 'router') ? 'ROUTER' : 'AP';

    // Animated Trunk edge: Gateway -> i29 Pro
    var trunkOk = p0.up !== false;
    svg.appendChild(mk('path', { d: 'M162,148 L288,148', class: 'topo-edge ' + (trunkOk ? 'topo-edge-ok' : '') }));
    if (trunkOk) svg.appendChild(mk('path', { d: 'M162,148 L288,148', class: 'topo-flow topo-flow-ok' }));
    svg.appendChild(mk('text', { x: 225, y: 136, 'text-anchor': 'middle', class: 'topo-edge-lbl' }, socketText(p0.name || 'eth1') + ' ' + (p0.up ? fmtLinkSpeed(p0.speed) : '—')));
    svg.appendChild(mk('text', { x: 225, y: 164, 'text-anchor': 'middle', class: 'topo-edge-lbl' }, hwRatio));

    // Animated Radio edges: i29 Pro -> 5 GHz & 2.4 GHz
    svg.appendChild(mk('path', { d: 'M468,128 C504,128 504,74 540,74', class: 'topo-edge topo-edge-primary' }));
    svg.appendChild(mk('path', { d: 'M468,168 C504,168 504,222 540,222', class: 'topo-edge topo-edge-ok' }));
    if (st5.length > 0) svg.appendChild(mk('path', { d: 'M468,128 C504,128 504,74 540,74', class: 'topo-flow topo-flow-primary' }));
    if (st2.length > 0) svg.appendChild(mk('path', { d: 'M468,168 C504,168 504,222 540,222', class: 'topo-flow topo-flow-ok' }));

    // Gateway / WAN Hub
    var gwG = mk('g', { class: 'topo-hub', tabindex: '0', role: 'button', 'aria-label': 'Gateway / WAN' });
    gwG.appendChild(mk('rect', { x: 16, y: 98, width: 146, height: 100, rx: 14, class: 'topo-node-box' }));
    gwG.appendChild(mk('circle', { cx: 89, cy: 124, r: 12, class: 'topo-glyph-ok' }));
    gwG.appendChild(mk('ellipse', { cx: 89, cy: 124, rx: 5.5, ry: 12, class: 'topo-glyph-ok' }));
    gwG.appendChild(mk('line', { x1: 77, y1: 124, x2: 101, y2: 124, class: 'topo-glyph-ok' }));
    gwG.appendChild(mk('text', { x: 89, y: 152, 'text-anchor': 'middle', class: 'topo-lbl' }, 'Gateway / WAN'));
    gwG.appendChild(mk('text', { x: 89, y: 169, 'text-anchor': 'middle', class: 'topo-sub' }, pg.gw_ip || '192.168.1.1'));
    gwG.appendChild(mk('text', { x: 89, y: 185, 'text-anchor': 'middle', class: 'topo-sub' }, (pg.gw_rtt_ms != null ? pg.gw_rtt_ms : '-') + 'ms • ' + (pg.wan_rtt_ms != null ? pg.wan_rtt_ms : '-') + 'ms'));
    gwG.addEventListener('click', function () { goTab('network'); });
    gwG.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); goTab('network'); } });
    svg.appendChild(gwG);

    // Center i29 Pro AP Disc Hub
    var apG = mk('g', { class: 'topo-hub', tabindex: '0', role: 'button', 'aria-label': t('topo_ap_name') });
    apG.appendChild(mk('rect', { x: 288, y: 74, width: 180, height: 148, rx: 16, class: 'topo-node-box topo-node-ap' }));
    apG.appendChild(mk('circle', { cx: 378, cy: 112, r: 22, class: 'topo-ap-halo' }));
    apG.appendChild(mk('circle', { cx: 378, cy: 112, r: 19, class: 'topo-ap-disc' }));
    apG.appendChild(mk('circle', { cx: 378, cy: 112, r: 4.5, class: 'topo-ap-core' }));
    apG.appendChild(mk('rect', { x: 416, y: 84, width: 42, height: 16, rx: 8, class: 'topo-badge-bg' }));
    apG.appendChild(mk('text', { x: 437, y: 95, 'text-anchor': 'middle', class: 'topo-badge-txt' }, modeTxt));
    apG.appendChild(mk('text', { x: 378, y: 150, 'text-anchor': 'middle', class: 'topo-lbl' }, t('topo_ap_name')));
    apG.appendChild(mk('text', { x: 378, y: 168, 'text-anchor': 'middle', class: 'topo-sub' }, 'GRX350 AX3000 • CPU ' + (sys.cpu_pct != null ? sys.cpu_pct : '-') + '%'));
    var topoWifiC = (th.rf24_temp_c != null && th.rf5_temp_c != null)
      ? Math.max(th.rf24_temp_c, th.rf5_temp_c)
      : (th.rf5_temp_c != null ? th.rf5_temp_c : th.rf24_temp_c);
    var topoTempLbl = (th.soc_temp_c != null && topoWifiC != null)
      ? ('Wi-Fi ' + topoWifiC + '°C • CPU ' + th.soc_temp_c + '°C')
      : ((th.temp_c != null ? th.temp_c : '-') + '°C');
    apG.appendChild(mk('text', { x: 378, y: 185, 'text-anchor': 'middle', class: 'topo-sub' }, topoTempLbl));
    var hwFlows = (ppa.bridge_hw != null) ? ((ppa.bridge_hw || 0) + (ppa.route_hw || 0)) : null;
    apG.appendChild(mk('text', { x: 378, y: 202, 'text-anchor': 'middle', class: 'topo-sub' }, (sys.mem_avail_kb ? (sys.mem_avail_kb / 1024).toFixed(1) + 'M RAM' : '') + (hwFlows != null ? (' • ' + hwFlows + ' HW') : '')));
    apG.addEventListener('click', function () { goTab('system'); });
    apG.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); goTab('system'); } });
    svg.appendChild(apG);

    // Radio Hub nodes
    [[r5, '5 GHz', st5.length, 32, 'topo-glyph'], [r2, '2.4 GHz', st2.length, 180, 'topo-glyph-ok']].forEach(function (pair) {
      var r = pair[0], title = pair[1], cnt = pair[2], y = pair[3], gCls = pair[4];
      var rg = mk('g', { class: 'topo-hub', tabindex: '0', role: 'button', 'aria-label': title });
      rg.appendChild(mk('rect', { x: 540, y: y, width: 148, height: 84, rx: 12, class: 'topo-node-box' }));
      rg.appendChild(mk('path', { d: 'M556,' + (y + 26) + ' a8,8 0 0,1 14,0', class: gCls }));
      rg.appendChild(mk('path', { d: 'M559,' + (y + 30) + ' a4,4 0 0,1 8,0', class: gCls }));
      rg.appendChild(mk('text', { x: 619, y: y + 27, 'text-anchor': 'middle', class: 'topo-lbl' }, title));
      rg.appendChild(mk('text', { x: 619, y: y + 48, 'text-anchor': 'middle', class: 'topo-sub' }, r ? ('Ch ' + r.channel + ' • ' + r.width) : '-'));
      rg.appendChild(mk('text', { x: 619, y: y + 66, 'text-anchor': 'middle', class: 'topo-sub' }, cnt + ' STAs' + (cap('air_stats') ? ' • ' + (r && r.noise_dbm != null ? (r.noise_dbm + ' dBm') : '-') : '')));
      rg.addEventListener('click', function () { goTab('wifi'); });
      rg.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); goTab('wifi'); } });
      svg.appendChild(rg);
    });

    function drawSignalBars(g, x, y, sig) {
      var lvl = sig >= -58 ? 3 : (sig >= -72 ? 2 : 1);
      var col = lvl === 3 ? '#22c55e' : (lvl === 2 ? '#f5b441' : '#f9636b');
      [5, 9, 13].forEach(function (h, i) {
        g.appendChild(mk('rect', { x: x + i * 4.5, y: y + (13 - h), width: 3, height: h, rx: 1, fill: i < lvl ? col : 'var(--border-strong)' }));
      });
    }

    function drawBandClients(list, radioY, baseY) {
      var top = list.slice(0, 3);
      top.forEach(function (s, idx) {
        var py = baseY + idx * 34;
        svg.appendChild(mk('path', { d: 'M688,' + radioY + ' C706,' + radioY + ' 704,' + (py + 14) + ' 722,' + (py + 14), class: 'topo-edge' }));
        var rf = s._rf || calcRfHealth(s, Date.now());
        var pillCls = rf.score >= 80 ? 'topo-pill-good' : (rf.score >= 55 ? 'topo-pill-warn' : 'topo-pill-bad');
        var host = fmtClientHost(s.hostname);
        var disp = names[s.mac] || host || s.mac;
        var g = mk('g', { class: 'topo-node topo-clickable', tabindex: '0', role: 'button', 'aria-label': disp + ' (' + (s.signal || -99) + ' dBm, RF ' + rf.score + ')' });
        g.appendChild(mk('rect', { x: 722, y: py, width: 184, height: 28, rx: 8, class: pillCls }));
        drawSignalBars(g, 730, py + 7.5, s.signal != null ? s.signal : -99);
        g.appendChild(mk('text', { x: 749, y: py + 18, class: 'topo-sub' }, trunc(disp, 13) + ' ' + (s.signal != null ? s.signal : -99) + ' dBm'));
        var unk = hasKnown && !knownSet[s.mac.toLowerCase()];
        g.addEventListener('click', function () { openClientDetail(s, unk); });
        g.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); openClientDetail(s, unk); } });
        svg.appendChild(g);
      });
      if (list.length > 3) {
        var my = baseY + 106;
        var mg = mk('g', { class: 'topo-clickable', tabindex: '0', role: 'button', 'aria-label': t('topo_more', { n: list.length - 3 }) });
        mg.appendChild(mk('text', { x: 728, y: my + 8, class: 'topo-edge-lbl' }, t('topo_more', { n: list.length - 3 })));
        mg.addEventListener('click', function () { goTab('clients'); });
        svg.appendChild(mg);
      }
    }
    drawBandClients(st5, 74, 14);
    drawBandClients(st2, 222, 162);
  }

  w.I29_TOPO = { render: render };
})(window);
