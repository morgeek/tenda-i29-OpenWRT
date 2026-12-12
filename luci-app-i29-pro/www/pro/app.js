(function () {
  'use strict';

  var SID_KEY = 'i29_ubus_sid';
  var NAMES_KEY = 'i29_client_names';
  var ZERO_SID = '00000000000000000000000000000000';
  var MAX_HIST = 60;
  var ALL_TABS = ['overview', 'clients', 'processes', 'routes', 'network', 'wifi', 'firewall', 'diagnostics', 'system', 'security'];

  var OUI = {
    '00:17:f2':'Apple','28:cf:e9':'Apple','3c:22:fb':'Apple','a4:83:e7':'Apple','f0:18:98':'Apple',
    '00:1a:11':'Google','3c:5a:b4':'Google','54:60:09':'Google','f4:f5:d8':'Google',
    '00:1e:c0':'Microchip','24:0a:c4':'Espressif','30:ae:a4':'Espressif','7c:9e:bd':'Espressif','a4:cf:12':'Espressif','cc:50:e3':'Espressif',
    'b8:27:eb':'Raspberry Pi','dc:a6:32':'Raspberry Pi','e4:5f:01':'Raspberry Pi','2c:cf:67':'Raspberry Pi',
    '00:15:5d':'Microsoft','28:18:78':'Microsoft','00:1d:d8':'Microsoft',
    '00:16:3e':'Xen','00:50:56':'VMware','08:00:27':'VirtualBox',
    '00:1f:3b':'Intel','3c:97:0e':'Intel','8c:ec:4b':'Dell','00:14:22':'Dell','f8:b1:56':'Dell',
    '18:fe:34':'Espressif','48:3f:da':'Espressif','84:cc:a8':'Espressif',
    '10:c3:7b':'Asus','2c:fd:a1':'Asus','04:d4:c4':'Asus','00:11:32':'Synology',
    '14:eb:b6':'TP-Link','50:c7:bf':'TP-Link','b0:be:76':'TP-Link','c0:06:c3':'TP-Link',
    '58:d9:d5':'Tenda','c8:3a:35':'Tenda','04:95:e6':'Tenda',
    '74:83:c2':'Ubiquiti','fc:ec:da':'Ubiquiti','24:5a:4c':'Ubiquiti','f0:9f:c2':'Ubiquiti',
    '34:ce:00':'Xiaomi','64:cc:2e':'Xiaomi','78:11:dc':'Xiaomi','04:cf:8c':'Xiaomi',
    '24:f5:aa':'Samsung','34:23:ba':'Samsung','50:01:bb':'Samsung','94:35:0a':'Samsung','cc:07:ab':'Samsung',
    'b8:e9:37':'Sonos','5c:aa:fd':'Sonos','48:a6:b8':'Sonos',
    '44:65:0d':'Amazon','74:c2:46':'Amazon','f0:27:2d':'Amazon','fc:65:de':'Amazon',
    '00:04:4b':'Nvidia','48:b0:2d':'Nvidia','70:b3:d5':'IEEE',
    'a8:6b:ad':'Nintendo','e8:4e:ce':'Nintendo','00:09:bf':'Nintendo',
    '00:d9:d1':'Sony','28:0d:fc':'Sony','bc:60:a7':'Sony','f8:46:1c':'Sony'
  };

  var state = {
    sid: '',
    tab: 'overview',
    paused: false,
    timer: null,
    tick: 0,
    lastData: null,
    prevNet: null,
    hist: { eth1: [], w5g: [], w24g: [], temp: [], cpu: [] },
    band: 'all',
    search: '',
    sortCol: 'signal',
    sortDir: -1,
    logs: [],
    procs: [],
    conntrack: [],
    services: []
  };

  var $ = function (id) { return document.getElementById(id); };
  var ce = function (tag, cls, txt) {
    var el = document.createElement(tag);
    if (cls) el.className = cls;
    if (txt != null) el.textContent = String(txt);
    return el;
  };
  function clearEl(el) { while (el.firstChild) el.removeChild(el.firstChild); }

  function getSavedNames() {
    try { return JSON.parse(localStorage.getItem(NAMES_KEY) || '{}') || {}; } catch (e) { return {}; }
  }
  function saveClientName(mac, name) {
    try {
      var m = getSavedNames();
      if (name) m[mac] = name; else delete m[mac];
      localStorage.setItem(NAMES_KEY, JSON.stringify(m));
    } catch (e) {}
  }

  function lookupVendor(mac) {
    if (!mac || mac.length < 8) return '';
    var prefix = mac.slice(0, 8).toLowerCase();
    if (OUI[prefix]) return OUI[prefix];
    var b0 = parseInt(mac.slice(0, 2), 16);
    if (!isNaN(b0) && (b0 & 2) !== 0) return 'Private MAC';
    return '';
  }

  function fmtBytes(b) {
    if (b == null) return '-';
    if (b >= 1073741824) return (b / 1073741824).toFixed(2) + ' GiB';
    if (b >= 1048576) return (b / 1048576).toFixed(1) + ' MiB';
    if (b >= 1024) return Math.round(b / 1024) + ' KiB';
    return b + ' B';
  }
  function fmtDur(sec) {
    sec = Number(sec) || 0;
    var d = Math.floor(sec / 86400), h = Math.floor((sec % 86400) / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    if (d > 0) return d + 'd ' + h + 'h';
    if (h > 0) return h + 'h ' + m + 'm';
    if (m > 0) return m + 'm ' + s + 's';
    return s + 's';
  }

  // Theme toggle (Modern Web Guidance two-state override)
  function sysPrefDark() { return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches; }
  function currentTheme() {
    var m = document.querySelector('meta[name="color-scheme"]');
    var c = m ? m.content : 'light dark';
    if (c === 'dark' || c === 'light') return c;
    return sysPrefDark() ? 'dark' : 'light';
  }
  function syncThemeBtn() {
    var isDark = currentTheme() === 'dark';
    var btn = $('theme-btn');
    btn.textContent = isDark ? 'Light' : 'Dark';
    btn.setAttribute('aria-label', isDark ? 'Switch to light theme' : 'Switch to dark theme');
  }
  function toggleTheme() {
    var target = currentTheme() === 'dark' ? 'light' : 'dark';
    var sys = sysPrefDark() ? 'dark' : 'light';
    var m = document.querySelector('meta[name="color-scheme"]');
    try {
      if (target === sys) { localStorage.removeItem('color-scheme'); if (m) m.content = 'light dark'; }
      else { localStorage.setItem('color-scheme', target); if (m) m.content = target; }
    } catch (e) { if (m) m.content = target; }
    syncThemeBtn();
  }
  window.addEventListener('storage', function (e) {
    if (e.key === 'color-scheme') {
      var m = document.querySelector('meta[name="color-scheme"]');
      if (m) m.content = e.newValue || 'light dark';
      syncThemeBtn();
    }
  });

  function toast(msg, isErr) {
    if ($('confirm-dialog').open || $('rename-dialog').open) return;
    var reg = $('toast-region');
    var el = ce('div', 'toast ' + (isErr ? 'toast-bad' : 'toast-ok'));
    var span = ce('span', '', msg);
    var close = ce('button', 'btn btn-sm', '×');
    close.type = 'button';
    close.setAttribute('aria-label', 'Dismiss notification');
    close.addEventListener('click', function () { el.remove(); });
    el.appendChild(span); el.appendChild(close); reg.appendChild(el);
    setTimeout(function () { if (el.parentNode) el.remove(); }, 4500);
  }

  function askConfirm(title, body, okLabel) {
    var dlg = $('confirm-dialog');
    $('confirm-title').textContent = title;
    $('confirm-body').textContent = body;
    $('confirm-ok-btn').textContent = okLabel || 'Confirm';
    dlg.returnValue = '';
    return new Promise(function (resolve) {
      function onClose() {
        dlg.removeEventListener('close', onClose);
        var rv = dlg.returnValue; dlg.returnValue = '';
        resolve(rv === 'ok');
      }
      dlg.addEventListener('close', onClose);
      dlg.showModal();
    });
  }

  if (!('closedBy' in HTMLDialogElement.prototype)) {
    var rd = $('rename-dialog'), downOut = false;
    var isOut = function (e) {
      var r = rd.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    rd.addEventListener('pointerdown', function (e) { downOut = isOut(e); });
    rd.addEventListener('pointerup', function (e) { if (downOut && isOut(e)) rd.close('cancel'); });
  }

  function ubusRpc(sid, obj, method, params) {
    var t0 = performance.now();
    return fetch('/ubus', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'call', params: [sid, obj, method, params || {}] })
    }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).then(function (j) {
      var ms = Math.round(performance.now() - t0);
      if (j.error) throw new Error(j.error.message || 'ubus RPC error');
      var res = j.result || [];
      if (res[0] === 6) throw new Error('SESSION_EXPIRED');
      if (res[0] !== 0) throw new Error('ubus status ' + res[0]);
      return { data: res[1] || {}, ms: ms };
    });
  }

  function setLoggedIn(sid) {
    state.sid = sid;
    try { sessionStorage.setItem(SID_KEY, sid); } catch (e) {}
    $('login-view').hidden = true;
    $('app-shell').hidden = false;
    startPolling();
    refreshAll(true);
  }

  function logout(msg) {
    stopPolling();
    state.sid = '';
    try { sessionStorage.removeItem(SID_KEY); } catch (e) {}
    $('app-shell').hidden = true;
    $('login-view').hidden = false;
    var err = $('login-error');
    if (msg) { err.textContent = msg; err.hidden = false; } else { err.hidden = true; }
    $('login-pass').value = '';
    $('login-pass').focus();
  }

  function callApi(method, params) {
    return ubusRpc(state.sid, 'i29pro', method, params).then(function (res) {
      $('live-ms').textContent = res.ms + ' ms';
      $('live-pill').classList.remove('is-err');
      return res.data;
    }).catch(function (e) {
      if (e.message === 'SESSION_EXPIRED') logout('Session expired — please sign in again.');
      else $('live-pill').classList.add('is-err');
      throw e;
    });
  }

  function pushHistory(d) {
    var now = Date.now(), nd = d.netdev || {};
    var eth1 = (nd.eth1 && (nd.eth1.rx_bytes + nd.eth1.tx_bytes)) || 0;
    var w5g = (nd['wlan2.1'] && (nd['wlan2.1'].rx_bytes + nd['wlan2.1'].tx_bytes)) || 0;
    var w24g = (nd['wlan0.1'] && (nd['wlan0.1'].rx_bytes + nd['wlan0.1'].tx_bytes)) || 0;
    if (state.prevNet && now > state.prevNet.ts) {
      var dt = (now - state.prevNet.ts) / 1000;
      var mbps = function (a, b) { return Number((Math.max(0, a - b) * 8 / (dt * 1e6)).toFixed(2)); };
      state.hist.eth1.push(mbps(eth1, state.prevNet.eth1));
      state.hist.w5g.push(mbps(w5g, state.prevNet.w5g));
      state.hist.w24g.push(mbps(w24g, state.prevNet.w24g));
    } else {
      state.hist.eth1.push(0); state.hist.w5g.push(0); state.hist.w24g.push(0);
    }
    state.hist.temp.push(d.thermal && d.thermal.temp_c != null ? d.thermal.temp_c : 0);
    state.hist.cpu.push(d.system && d.system.cpu_pct != null ? d.system.cpu_pct : 0);
    state.prevNet = { ts: now, eth1: eth1, w5g: w5g, w24g: w24g };
    ['eth1', 'w5g', 'w24g', 'temp', 'cpu'].forEach(function (k) {
      if (state.hist[k].length > MAX_HIST) state.hist[k].shift();
    });
  }

  function drawSpark(svgId, legId, series, minY, unit) {
    var svg = $(svgId), leg = $(legId), W = 420, H = 110, pad = 8, maxV = minY || 1;
    series.forEach(function (s) { s.data.forEach(function (v) { if (v > maxV) maxV = v; }); });
    var ns = 'http://www.w3.org/2000/svg';
    clearEl(svg); clearEl(leg);
    for (var g = 0; g <= 2; g++) {
      var y = pad + (H - 2 * pad) * g / 2;
      var ln = document.createElementNS(ns, 'line');
      ln.setAttribute('x1', '0'); ln.setAttribute('x2', String(W));
      ln.setAttribute('y1', y.toFixed(1)); ln.setAttribute('y2', y.toFixed(1));
      ln.setAttribute('stroke', 'currentColor'); ln.setAttribute('stroke-opacity', '0.12');
      svg.appendChild(ln);
    }
    series.forEach(function (s) {
      if (s.data.length >= 2) {
        var pts = s.data.map(function (v, i) {
          var x = (i * W) / (MAX_HIST - 1);
          var y = H - pad - ((v / maxV) * (H - 2 * pad));
          return x.toFixed(1) + ',' + y.toFixed(1);
        }).join(' ');
        var pl = document.createElementNS(ns, 'polyline');
        pl.setAttribute('fill', 'none'); pl.setAttribute('stroke', s.color);
        pl.setAttribute('stroke-width', '2'); pl.setAttribute('points', pts);
        svg.appendChild(pl);
      }
      var it = ce('span', 'leg-item');
      var sw = ce('i', 'leg-sw'); sw.style.background = s.color;
      var last = s.data.length ? s.data[s.data.length - 1] : 0;
      it.appendChild(sw); it.appendChild(document.createTextNode(s.label + ': '));
      it.appendChild(ce('strong', '', last + ' ' + unit));
      leg.appendChild(it);
    });
  }

  function renderBanners(d) {
    var rb = d.rollback || {}, rbBan = $('rollback-banner');
    if (rb.armed) { rbBan.hidden = false; $('rb-sec').textContent = String(rb.remaining_sec || 0); }
    else rbBan.hidden = true;
    var hl = d.health || {}, hBan = $('health-banner');
    if (hl.ok === false && hl.alerts && hl.alerts.length) {
      hBan.hidden = false; $('health-alerts-txt').textContent = hl.alerts.join(' • ');
    } else hBan.hidden = true;
  }

  function renderOverview(d) {
    var th = d.thermal || {}, sys = d.system || {}, ppa = d.ppa || {}, stas = d.stations || [];
    $('kpi-temp').textContent = (th.temp_c != null ? th.temp_c + ' °C' : 'N/A');
    $('kpi-temp-sub').textContent = (th.guard_running ? 'Guard active' : 'Guard stopped') + ' (105°C limit)';
    $('kpi-cpu').textContent = (sys.cpu_pct != null ? sys.cpu_pct + '%' : '—');
    $('kpi-cpu-sub').textContent = 'Load ' + (sys.load || '-') + ' (' + (sys.cpus || 3) + ' CPUs)';

    var memTot = sys.mem_total_kb || 1, memAvl = sys.mem_avail_kb || 0;
    var memPct = Math.round(((memTot - memAvl) / memTot) * 100);
    $('kpi-ram').textContent = (memAvl / 1024).toFixed(1) + ' MiB';
    $('bar-ram').style.width = Math.min(100, memPct) + '%';
    $('kpi-ram-sub').textContent = (memTot / 1024).toFixed(1) + ' MiB total (' + memPct + '% used)';

    var ovAvl = sys.overlay_avl_kb || 0, ovPct = parseInt(sys.overlay_pct || '0', 10) || 0;
    $('kpi-ov').textContent = ovAvl + ' KiB';
    $('bar-ov').style.width = Math.min(100, ovPct) + '%';
    $('kpi-ov-sub').textContent = (sys.overlay_use_kb || 0) + ' / ' + (sys.overlay_tot_kb || 0) + ' KiB (' + (sys.overlay_pct || '0%') + ')';

    var c5 = 0, c2 = 0;
    stas.forEach(function (s) { if (s.band === '5 GHz') c5++; else c2++; });
    $('kpi-sta').textContent = String(stas.length);
    $('nav-client-cnt').textContent = String(stas.length);
    $('kpi-sta-sub').textContent = c5 + ' on 5 GHz • ' + c2 + ' on 2.4 GHz';

    $('kpi-ppa').textContent = (ppa.lan_enabled && ppa.wan_enabled) ? 'LAN + WAN' : 'Partial';
    $('kpi-ppa-sub').textContent = 'Entries ' + (ppa.lan_max || 0) + '/' + (ppa.wan_max || 0) + ' • Collisions ' + ((ppa.lan_collisions || 0) + (ppa.wan_collisions || 0));

    drawSpark('chart-tp', 'leg-tp', [
      { label: 'eth1', color: '#0969da', data: state.hist.eth1 },
      { label: '5 GHz', color: '#2da44e', data: state.hist.w5g },
      { label: '2.4 GHz', color: '#d29922', data: state.hist.w24g }
    ], 1, 'Mbps');
    drawSpark('chart-tc', 'leg-tc', [
      { label: 'Temp', color: '#e11d48', data: state.hist.temp },
      { label: 'CPU', color: '#8250df', data: state.hist.cpu }
    ], 100, '');

    var pl = $('ports-list'); clearEl(pl);
    (d.ports || []).forEach(function (p) {
      var row = ce('div', 'port-item');
      row.appendChild(ce('span', 'mono', p.name + ' (' + p.role + ')'));
      row.appendChild(ce('span', 'badge ' + (p.up ? 'badge-ok' : ''), p.up ? ('UP ' + p.speed + 'M ' + p.duplex) : 'DOWN'));
      pl.appendChild(row);
    });

    var leds = d.leds || {};
    $('led-state').textContent = (leds.green_brightness > 0) ? ('On (' + (leds.green_trigger || 'on') + ')') : 'Stealth Off';
    $('uptime-line').textContent = 'Uptime: ' + fmtDur(sys.uptime_sec) + ' • Load: ' + (sys.load || '-');

    var svcs = sys.services || {}, sb = $('svc-badges'); clearEl(sb);
    [
      ['dropbear', 'SSH', true], ['uhttpd', 'LuCI/SPA', true], ['rpcd', 'rpcd', true],
      ['steerd', 'steerd', true], ['thermal', 'Thermal Guard', true], ['watchdog', 'Watchdog', true],
      ['tenda_ui', 'Tenda UI off', false], ['ucloud', 'ucloud off', false]
    ].forEach(function (it) {
      var val = !!svcs[it[0]], ok = it[2] ? val : !val;
      sb.appendChild(ce('span', 'badge ' + (ok ? 'badge-ok' : 'badge-warn'), it[1] + ': ' + (val ? 'ON' : 'OFF')));
    });

    var ib = $('iperf-state');
    if (ib) { ib.textContent = d.iperf3_running ? 'Listening :5201' : 'Idle'; ib.className = 'badge ' + (d.iperf3_running ? 'badge-ok' : ''); }
    var ic = $('iperf-cmd');
    if (ic) ic.textContent = 'iperf3 -c ' + location.hostname + ' -P 4';
  }

  function renderClients(d) {
    var names = getSavedNames(), q = state.search.toLowerCase(), list = (d.stations || []).slice();
    list = list.filter(function (s) {
      if (state.band !== 'all' && s.band !== state.band) return false;
      if (!q) return true;
      var nick = names[s.mac] || '', ven = lookupVendor(s.mac);
      return [nick, s.hostname, s.ip, s.mac, s.ssid, ven].join(' ').toLowerCase().indexOf(q) !== -1;
    });
    list.sort(function (a, b) {
      var k = state.sortCol, va, vb;
      if (k === 'name') {
        va = (names[a.mac] || a.hostname || a.mac).toLowerCase();
        vb = (names[b.mac] || b.hostname || b.mac).toLowerCase();
        return va < vb ? -state.sortDir : (va > vb ? state.sortDir : 0);
      }
      if (k === 'traffic') return (((a.rx_bytes || 0) + (a.tx_bytes || 0)) - ((b.rx_bytes || 0) + (b.tx_bytes || 0))) * state.sortDir;
      if (k === 'ip' || k === 'band') return String(a[k] || '').localeCompare(String(b[k] || '')) * state.sortDir;
      return ((a[k] || 0) - (b[k] || 0)) * state.sortDir;
    });

    $('cli-count').textContent = list.length + ' / ' + (d.stations || []).length + ' clients';
    var tb = $('cli-tbody'); clearEl(tb);
    if (!list.length) {
      var tr = ce('tr'), td = ce('td', 'muted', 'No matching Wi-Fi clients.');
      td.colSpan = 8; tr.appendChild(td); tb.appendChild(tr); return;
    }

    list.forEach(function (s) {
      var tr = ce('tr');
      var nick = names[s.mac] || '', host = (s.hostname && s.hostname !== '-') ? s.hostname : '';
      var disp = nick || host || s.mac, ven = lookupVendor(s.mac);

      var tdName = ce('td'); tdName.dataset.label = 'Client';
      var nb = ce('button', 'name-btn', disp); nb.type = 'button'; nb.title = 'Rename client locally';
      nb.addEventListener('click', function () { openRename(s.mac, disp); });
      tdName.appendChild(nb);
      tdName.appendChild(ce('div', 'muted mono', s.mac + (ven ? ' • ' + ven : '') + (nick && host ? ' (' + host + ')' : '')));

      var tdBand = ce('td'); tdBand.dataset.label = 'Band / SSID';
      tdBand.appendChild(ce('span', 'badge ' + (s.band === '5 GHz' ? 'badge-ok' : ''), s.band || '-'));
      tdBand.appendChild(ce('div', 'muted', s.ssid || '-'));

      var tdIp = ce('td', 'mono', s.ip || '-'); tdIp.dataset.label = 'IP';
      var sig = s.signal != null ? s.signal : -99;
      var sigCls = sig >= -65 ? 'badge-ok' : (sig >= -78 ? 'badge-warn' : 'badge-bad');
      var tdSig = ce('td'); tdSig.dataset.label = 'Signal'; tdSig.appendChild(ce('span', 'badge ' + sigCls, sig + ' dBm'));

      var tdRate = ce('td'); tdRate.dataset.label = 'Bitrate / Retries';
      tdRate.appendChild(ce('div', 'mono', s.tx_bitrate || '-'));
      tdRate.appendChild(ce('div', 'muted', 'Retries: ' + (s.tx_retries || 0) + ' • Fail: ' + (s.tx_failed || 0)));

      var tdTraf = ce('td', 'mono', fmtBytes(s.rx_bytes) + ' / ' + fmtBytes(s.tx_bytes)); tdTraf.dataset.label = 'Traffic';
      var tdDur = ce('td', '', fmtDur(s.connected_sec)); tdDur.dataset.label = 'Connected';

      var tdAct = ce('td'); tdAct.dataset.label = 'Action';
      var aw = ce('div', 'row-gap');
      var wol = ce('button', 'btn btn-sm', 'WoL'); wol.type = 'button';
      wol.addEventListener('click', function () {
        callApi('sendWol', { mac: s.mac }).then(function (r) {
          toast(r.ok ? ('WoL sent to ' + s.mac) : ('WoL failed: ' + (r.error || 'err')), !r.ok);
        });
      });
      var kick = ce('button', 'btn btn-sm', 'Reconnect'); kick.type = 'button';
      kick.addEventListener('click', function () {
        askConfirm('Reconnect client?', 'Disassociate ' + disp + ' (' + s.mac + ') from ' + s.ifname + '?', 'Reconnect')
          .then(function (yes) {
            if (!yes) return;
            callApi('kickStation', { ifname: s.ifname, mac: s.mac }).then(function (r) {
              toast(r.ok ? ('Reconnected ' + s.mac) : ('Kick failed: ' + (r.output || 'err')), !r.ok);
              refreshAll(false);
            });
          });
      });
      aw.appendChild(wol); aw.appendChild(kick); tdAct.appendChild(aw);

      [tdName, tdBand, tdIp, tdSig, tdRate, tdTraf, tdDur, tdAct].forEach(function (c) { tr.appendChild(c); });
      tb.appendChild(tr);
    });
  }

  function openRename(mac, current) {
    var dlg = $('rename-dialog');
    $('rename-sub').textContent = 'MAC: ' + mac;
    $('rename-input').value = getSavedNames()[mac] || (current !== mac ? current : '');
    dlg.returnValue = '';
    function onClose() {
      dlg.removeEventListener('close', onClose);
      var rv = dlg.returnValue; dlg.returnValue = '';
      if (rv === 'save') {
        saveClientName(mac, $('rename-input').value.trim());
        if (state.lastData) renderClients(state.lastData);
        toast('Saved nickname locally', false);
      }
    }
    dlg.addEventListener('close', onClose);
    dlg.showModal();
  }

  function renderWifi(d) {
    var rg = $('radios-grid'); clearEl(rg);
    (d.radios || []).forEach(function (r) {
      var c = ce('article', 'card');
      c.appendChild(ce('h2', '', r.band + ' Radio (' + r.ifname + ')'));
      c.appendChild(ce('div', '', 'SSID: ' + (r.ssid || '-')));
      c.appendChild(ce('div', 'muted mono', 'Channel ' + r.channel + ' (' + r.freq + ' MHz) • Width: ' + r.width + ' • TX: ' + r.txpower + ' dBm'));
      rg.appendChild(c);
    });
    if (d.vlan) {
      var vs = $('vlan-summary'); clearEl(vs);
      vs.appendChild(ce('span', 'badge ' + (d.vlan.enabled ? 'badge-ok' : ''), 'VLAN Engine: ' + (d.vlan.enabled ? 'Enabled' : 'Disabled')));
      vs.appendChild(ce('span', 'badge', 'Trunk Port: ' + (d.vlan.trunk_port || 'eth1')));
      vs.appendChild(ce('span', 'badge', 'Mgmt VLAN: ' + (d.vlan.mgr_vlan || 1)));
      if (d.vlan.vlanlist) vs.appendChild(ce('span', 'badge', 'List: ' + d.vlan.vlanlist));
    }
    if (d.ssids) {
      var tb = $('ssid-tbody'); clearEl(tb);
      d.ssids.forEach(function (s) {
        var tr = ce('tr');
        [
          ['Section', s.section], ['Band', s.band], ['Interface', s.ifname], ['SSID', s.ssid],
          ['Status', s.disabled ? 'Disabled' : 'Active'], ['Encryption', s.encryption],
          ['Isolation', s.isolate ? 'Isolated' : 'LAN'], ['VLAN ID', String(s.vlanid || 1)]
        ].forEach(function (v) {
          var td = ce('td'); td.dataset.label = v[0];
          if (v[0] === 'Status') td.appendChild(ce('span', 'badge ' + (s.disabled ? '' : 'badge-ok'), v[1]));
          else td.textContent = v[1];
          tr.appendChild(td);
        });
        tb.appendChild(tr);
      });
    }
    if (d.wifi_tuning) {
      var wt = d.wifi_tuning, wb = $('wtune-badges'); clearEl(wb);
      wb.appendChild(ce('span', 'badge', '2.4G DTIM: ' + wt.dtim_24g));
      wb.appendChild(ce('span', 'badge', '5G DTIM: ' + wt.dtim_5g));
      wb.appendChild(ce('span', 'badge ' + ((wt.bss_24g || wt.bss_5g) ? 'badge-ok' : ''), '802.11v: ' + (wt.bss_5g ? 'ON' : 'OFF')));
      wb.appendChild(ce('span', 'badge ' + (wt.pmf_5g ? 'badge-ok' : ''), '5G PMF: ' + (wt.pmf_5g ? 'Optional' : 'Off')));
      if (document.activeElement !== $('wtune-dtim') && document.activeElement !== $('wtune-bss')) {
        $('wtune-dtim').value = (wt.dtim_5g >= 3) ? '3' : '1';
        $('wtune-bss').checked = !!(wt.bss_24g || wt.bss_5g);
      }
    }
  }

  function renderSecurity(d) {
    var sec = d.security, hl = d.health || {};
    if (sec) {
      var sc = $('sec-cards'); clearEl(sc);
      var tlsLabel = (sec.tls_key_type === 'ec') ? 'ECDSA P-256' : 'RSA-2048';
      var sshCnt = (sec.ssh_keys && sec.ssh_keys.length) || 0;
      [
        ['Kernel sysctl', sec.sysctl_hardened ? 'Hardened' : 'Default', sec.sysctl_hardened],
        ['Rate Limit (iptables)', sec.ratelimit_active ? 'Active' : 'Inactive', sec.ratelimit_active],
        ['SSH / Web Drops', sec.ssh_ratelimit_drops + ' / ' + sec.web_ratelimit_drops, true],
        ['HTTPS TLS (:443)', sec.https_enabled ? tlsLabel : 'Off', sec.https_enabled && sec.tls_key_type === 'ec'],
        ['Metrics Auth Token', sec.metrics_token_active ? 'Protected' : 'LAN Open', true],
        ['RPS Offload', sec.rps_enabled ? 'CPU1 (Core1 free)' : 'Off', sec.rps_enabled]
      ].forEach(function (it) {
        var card = ce('article', 'card kpi');
        card.appendChild(ce('div', 'kpi-lbl', it[0]));
        card.appendChild(ce('div', 'kpi-val', it[1]));
        card.appendChild(ce('span', 'badge ' + (it[2] ? 'badge-ok' : 'badge-warn'), it[2] ? 'OK' : 'Check'));
        sc.appendChild(card);
      });

      var kl = $('ssh-keys-list'); clearEl(kl);
      if (!sshCnt) {
        kl.appendChild(ce('div', 'muted', 'No authorized SSH keys configured.'));
      } else {
        (sec.ssh_keys || []).forEach(function (k, idx) {
          var row = ce('div', 'port-item');
          row.appendChild(ce('span', 'mono', k.type + ' (' + k.comment + ')'));
          var rm = ce('button', 'btn btn-sm btn-danger', 'Remove'); rm.type = 'button';
          rm.addEventListener('click', function () {
            askConfirm('Remove SSH Key?', 'Remove authorized key #' + (idx + 1) + ' (' + k.comment + ')?', 'Remove')
              .then(function (yes) {
                if (!yes) return;
                callApi('manageSshKey', { action: 'remove', index: idx + 1 }).then(function (r) {
                  toast(r.ok ? 'SSH key removed' : (r.error || 'Failed'), !r.ok);
                  refreshAll(true);
                });
              });
          });
          row.appendChild(rm);
          kl.appendChild(row);
        });
      }

      $('tok-hint').textContent = sec.metrics_token_active
        ? 'Protected: send header "Authorization: Bearer <TOKEN>" or ?token=<TOKEN>.'
        : 'LAN open (no /etc/i29pro_metrics.token set).';

      if (sec.led_schedule && document.activeElement !== $('led-sched-en') &&
          document.activeElement !== $('led-off-h') && document.activeElement !== $('led-on-h')) {
        $('led-sched-en').checked = !!sec.led_schedule.enabled;
        $('led-off-h').value = String(sec.led_schedule.off_hour != null ? sec.led_schedule.off_hour : 23);
        $('led-on-h').value = String(sec.led_schedule.on_hour != null ? sec.led_schedule.on_hour : 7);
      }
    }

    var itb = $('inv-tbody'); clearEl(itb);
    var labels = {
      thermal_guard: 'Thermal guard (limitTemperature.sh)', temp_ok: 'Radio temp < 95°C',
      ppa_lan: 'Intel PPA LAN offload', ppa_wan: 'Intel PPA WAN offload',
      watchdog: 'Link watchdog (ap_watchdog.sh)', steerd: 'Band steering (steerd)',
      mem_ok: 'Available RAM >= 15 MiB', overlay_ok: 'Overlay free >= 300 KiB',
      ucloud_stopped: 'Tenda ucloud stopped', cron_clean: 'No legacy ucloud cron'
    };
    var ch = hl.checks || {};
    Object.keys(labels).forEach(function (k) {
      var tr = ce('tr');
      var td1 = ce('td', '', labels[k]); td1.dataset.label = 'Invariant';
      var td2 = ce('td'); td2.dataset.label = 'Status';
      td2.appendChild(ce('span', 'badge ' + (ch[k] ? 'badge-ok' : 'badge-bad'), ch[k] ? 'PASS' : 'FAIL'));
      tr.appendChild(td1); tr.appendChild(td2); itb.appendChild(tr);
    });

    var rb = d.rollback || {};
    $('guard-status').textContent = rb.armed ? ('ARMED (' + rb.remaining_sec + 's remaining)') : 'Disarmed';
    $('guard-confirm-btn').disabled = !rb.armed;
    $('guard-rb-btn').disabled = !rb.armed;
  }

  // Lazy tabs: Processes & Logs
  function renderProcesses() {
    var q = $('proc-filter').value.trim().toLowerCase(), tb = $('proc-tbody'); clearEl(tb);
    var list = state.procs.filter(function (p) { return !q || p.cmd.toLowerCase().indexOf(q) !== -1 || String(p.pid) === q; });
    list.forEach(function (p) {
      var tr = ce('tr');
      [['PID', p.pid], ['State', p.state], ['RSS', p.vm_rss_kb], ['VSZ', p.vm_size_kb], ['Command', p.cmd]].forEach(function (v) {
        var td = ce('td', v[0] === 'Command' ? 'mono' : '', String(v[1])); td.dataset.label = v[0]; tr.appendChild(td);
      });
      tb.appendChild(tr);
    });
  }
  function renderLogsFiltered() {
    var q = $('log-filter').value.trim().toLowerCase();
    var out = state.logs.filter(function (l) { return !q || l.toLowerCase().indexOf(q) !== -1; });
    $('log-out').textContent = out.length ? out.join('\n') : '(no matching log lines)';
  }
  function loadProcessesTab() {
    callApi('getProcesses').then(function (r) {
      $('proc-total').textContent = String(r.total || 0);
      state.procs = r.list || []; renderProcesses();
    }).catch(function () {});
    loadLogs();
  }
  function loadLogs() {
    var method = $('log-src').value === 'dmesg' ? 'getDmesg' : 'getLogs';
    callApi(method, { lines: Number($('log-lines').value) }).then(function (r) {
      state.logs = r.lines || []; renderLogsFiltered();
    }).catch(function () {});
  }

  // Lazy tabs: Routes & Network & Firewall & System
  function renderConntrack() {
    var q = $('ct-filter').value.trim().toLowerCase(), tb = $('ct-tbody'); clearEl(tb);
    var list = state.conntrack.filter(function (c) {
      return !q || [c.proto, c.state, c.src, c.dst, c.sport, c.dport].join(' ').toLowerCase().indexOf(q) !== -1;
    });
    list.forEach(function (c) {
      var tr = ce('tr');
      [
        ['Proto', c.proto], ['State', c.state],
        ['Source', c.src + ':' + c.sport], ['Destination', c.dst + ':' + c.dport],
        ['Packets', String(c.packets)], ['Bytes', fmtBytes(c.bytes)]
      ].forEach(function (v) {
        var td = ce('td', (v[0] === 'Source' || v[0] === 'Destination') ? 'mono' : '', v[1]);
        td.dataset.label = v[0]; tr.appendChild(td);
      });
      tb.appendChild(tr);
    });
  }
  function loadNetworkAndRoutes() {
    callApi('getNetworkOverview').then(function (r) {
      // Routes
      var rtb = $('rt-tbody'); clearEl(rtb);
      (r.routes || []).forEach(function (rt) {
        var tr = ce('tr');
        [['Iface', rt.iface], ['Dest', rt.dest], ['Gateway', rt.gateway], ['Mask', rt.mask], ['Metric', String(rt.metric)]].forEach(function (v) {
          var td = ce('td', v[0] !== 'Metric' ? 'mono' : '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
        });
        rtb.appendChild(tr);
      });
      // ARP
      var atb = $('arp-tbody'); clearEl(atb);
      (r.arp || []).forEach(function (a) {
        var tr = ce('tr'), ven = lookupVendor(a.mac);
        [['IP', a.ip], ['MAC', a.mac + (ven ? ' (' + ven + ')' : '')], ['Hostname', a.hostname], ['Device', a.device]].forEach(function (v) {
          var td = ce('td', (v[0] === 'IP' || v[0] === 'MAC') ? 'mono' : '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
        });
        atb.appendChild(tr);
      });
      // Conntrack
      var ct = r.conntrack || {};
      $('ct-summary').textContent = (ct.total || 0) + ' / ' + (ct.max || 0);
      state.conntrack = ct.entries || [];
      renderConntrack();
      // Interfaces & DNS tab
      var ig = $('ifaces-grid'); clearEl(ig);
      (r.interfaces || []).forEach(function (inf) {
        var card = ce('article', 'card');
        card.appendChild(ce('h2', '', inf.name + ' (' + inf.device + ')'));
        card.appendChild(ce('div', 'mono', 'IP: ' + inf.ipaddr + ' / ' + inf.netmask + ' • Proto: ' + inf.proto));
        card.appendChild(ce('div', 'muted mono', 'GW: ' + inf.gateway + ' • DNS: ' + inf.dns));
        card.appendChild(ce('div', 'muted mono', 'Ports: ' + inf.ifname + ' • MAC: ' + inf.macaddr));
        card.appendChild(ce('div', 'muted', 'RX: ' + fmtBytes(inf.rx_bytes) + ' (' + inf.rx_packets + ' pkts) • TX: ' + fmtBytes(inf.tx_bytes) + ' (' + inf.tx_packets + ' pkts)'));
        ig.appendChild(card);
      });
      var db = $('dns-badges'), ds = r.dns_services || {}; clearEl(db);
      db.appendChild(ce('span', 'badge ' + (ds.dnsmasq_running ? 'badge-ok' : ''), 'dnsmasq: ' + (ds.dnsmasq_running ? 'ON' : 'OFF') + (ds.dnsmasq_enabled ? ' (enabled)' : ' (AP off)')));
      db.appendChild(ce('span', 'badge ' + (ds.doh_running ? 'badge-ok' : ''), 'https-dns-proxy: ' + (ds.doh_running ? 'ON' : 'OFF') + (ds.doh_enabled ? ' (enabled)' : ' (AP off)')));
      db.appendChild(ce('span', 'badge', 'Upstream DNS: ' + (ds.upstream_dns || '-')));
      if (document.activeElement !== $('dns-in')) $('dns-in').value = (ds.upstream_dns && ds.upstream_dns !== '-') ? ds.upstream_dns : '';

      var htb = $('hosts-tbody'); clearEl(htb);
      (r.static_hosts || []).forEach(function (h) {
        var tr = ce('tr');
        var td1 = ce('td', 'mono', h.ip); td1.dataset.label = 'IP';
        var td2 = ce('td', 'mono', h.names); td2.dataset.label = 'Hostnames';
        tr.appendChild(td1); tr.appendChild(td2); htb.appendChild(tr);
      });
    }).catch(function () {});
  }

  function loadFirewallTab() {
    callApi('getFirewallOverview').then(function (r) {
      var fd = $('fw-defaults'), df = r.defaults || {}; clearEl(fd);
      fd.appendChild(ce('span', 'badge', 'Input: ' + (df.input || '-')));
      fd.appendChild(ce('span', 'badge', 'Output: ' + (df.output || '-')));
      fd.appendChild(ce('span', 'badge', 'Forward: ' + (df.forward || '-')));
      fd.appendChild(ce('span', 'badge ' + (df.syn_flood ? 'badge-ok' : ''), 'SYN Flood: ' + (df.syn_flood ? 'ON' : 'OFF')));

      var ztb = $('fwz-tbody'); clearEl(ztb);
      (r.zones || []).forEach(function (z) {
        var tr = ce('tr');
        [['Zone', z.name], ['Networks', z.network], ['Input', z.input], ['Output', z.output], ['Forward', z.forward], ['Masq', z.masq ? 'Yes' : 'No']].forEach(function (v) {
          var td = ce('td', '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
        });
        ztb.appendChild(tr);
      });
      var rtb = $('fwr-tbody'); clearEl(rtb);
      (r.forwardings || []).forEach(function (f) {
        var tr = ce('tr');
        [['Rule', 'Forward: ' + f.src + ' → ' + f.dest], ['Src', f.src], ['Proto', 'all'], ['Target', 'ACCEPT']].forEach(function (v) {
          var td = ce('td', '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
        });
        rtb.appendChild(tr);
      });
      (r.rules || []).forEach(function (rl) {
        var tr = ce('tr');
        [['Rule', rl.name], ['Src', rl.src], ['Proto', rl.proto + ':' + rl.dest_port], ['Target', rl.target]].forEach(function (v) {
          var td = ce('td', '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
        });
        rtb.appendChild(tr);
      });
      $('fw-raw').textContent = (r.ratelimit_raw || '') + '\n\n' + (r.synflood_raw || '');
    }).catch(function () {});
  }

  function renderServicesTable() {
    var q = $('svc-filter').value.trim().toLowerCase(), tb = $('svc-tbody'); clearEl(tb);
    state.services.filter(function (s) { return !q || s.name.toLowerCase().indexOf(q) !== -1; }).forEach(function (s) {
      var tr = ce('tr');
      var tdN = ce('td', 'mono', s.name); tdN.dataset.label = 'Service';
      var tdE = ce('td'); tdE.dataset.label = 'Startup';
      tdE.appendChild(ce('span', 'badge ' + (s.enabled ? 'badge-ok' : ''), s.enabled ? 'Enabled' : 'Disabled'));
      var tdR = ce('td'); tdR.dataset.label = 'State';
      tdR.appendChild(ce('span', 'badge ' + (s.running ? 'badge-ok' : ''), s.running ? 'Running' : 'Stopped'));
      var tdA = ce('td'); tdA.dataset.label = 'Actions';
      var rw = ce('div', 'row-gap');
      var actBtn = function (lbl, act, cls) {
        var b = ce('button', 'btn btn-sm ' + (cls || ''), lbl); b.type = 'button';
        b.addEventListener('click', function () {
          callApi('serviceAction', { name: s.name, action: act }).then(function (r) {
            toast(r.ok ? (s.name + ': ' + act + ' OK') : (r.error || 'Failed'), !r.ok);
            loadSystemTab();
          });
        });
        return b;
      };
      rw.appendChild(actBtn('Restart', 'restart'));
      if (s.protected) {
        rw.appendChild(ce('span', 'badge badge-warn', 'Protected'));
      } else {
        rw.appendChild(actBtn(s.running ? 'Stop' : 'Start', s.running ? 'stop' : 'start'));
        rw.appendChild(actBtn(s.enabled ? 'Disable' : 'Enable', s.enabled ? 'disable' : 'enable'));
      }
      tdA.appendChild(rw);
      [tdN, tdE, tdR, tdA].forEach(function (c) { tr.appendChild(c); });
      tb.appendChild(tr);
    });
  }

  function loadSystemTab() {
    callApi('getSystemOverview').then(function (r) {
      var sm = $('sys-meta'); clearEl(sm);
      sm.appendChild(ce('span', 'badge', 'Host: ' + r.hostname));
      sm.appendChild(ce('span', 'badge', 'TZ: ' + r.timezone));
      sm.appendChild(ce('span', 'badge', 'Log buffer: ' + r.log_size_kb + ' KiB'));
      sm.appendChild(ce('span', 'badge', 'NTP: ' + r.ntp_servers));

      var sec = (state.lastData && state.lastData.security) || {}, tb = $('tune-badges'); clearEl(tb);
      [
        ['RPS CPU1 (Core1 free)', sec.rps_enabled],
        ['Weekly Reboot OFF', sec.sched_reboot_off],
        ['15m BG Scan OFF', sec.bg_scan_off],
        ['ECDSA P-256 TLS', sec.tls_key_type === 'ec'],
        ['512K sysctl', sec.sysctl_hardened]
      ].forEach(function (it) {
        tb.appendChild(ce('span', 'badge ' + (it[1] ? 'badge-ok' : 'badge-warn'), it[0] + ': ' + (it[1] ? 'ON' : 'OFF')));
      });

      $('cron-edit').value = (r.cron || []).join('\n');
      if (document.activeElement !== $('sys-host') && document.activeElement !== $('sys-tz') && document.activeElement !== $('sys-logsz')) {
        $('sys-host').value = r.hostname || 'i29';
        $('sys-tz').value = r.timezone || 'UTC';
        $('sys-logsz').value = String(r.log_size_kb || 128);
      }
      state.services = r.services || [];
      renderServicesTable();
      $('wh-hint').textContent = r.webhook_url_set ? ('Active webhook: ' + r.webhook_preview + ' (max 1 alert / 30 min)') : 'Webhook disabled.';
    }).catch(function () {});
  }

  function applyData(d) {
    state.lastData = Object.assign({}, state.lastData || {}, d);
    pushHistory(state.lastData);
    renderBanners(state.lastData);
    renderOverview(state.lastData);
    renderClients(state.lastData);
    if (d.radios || d.vlan || d.ssids) renderWifi(state.lastData);
    if (d.security || d.health || d.rollback) renderSecurity(state.lastData);
  }

  function refreshAll(full) {
    if (!state.sid) return;
    var needFull = full || state.tab === 'wifi' || state.tab === 'security' || state.tab === 'system' || (state.tick % 10 === 0);
    state.tick++;
    callApi(needFull ? 'getStatus' : 'getFastStatus').then(applyData).catch(function () {});
  }

  function startPolling() {
    stopPolling();
    state.timer = setInterval(function () {
      if (!state.paused && document.visibilityState === 'visible') refreshAll(false);
    }, 3000);
  }
  function stopPolling() { if (state.timer) { clearInterval(state.timer); state.timer = null; } }

  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'visible' && state.sid && !state.paused) refreshAll(false);
  });

  // Tab navigation + lazy tab loading
  document.querySelectorAll('.nav-btn').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var tab = btn.dataset.tab;
      state.tab = tab;
      document.querySelectorAll('.nav-btn').forEach(function (b) { b.classList.toggle('is-active', b === btn); });
      ALL_TABS.forEach(function (t) { $('tab-' + t).hidden = (t !== tab); });
      $('page-title').textContent = btn.querySelector('span').textContent.replace(/\s+\d+$/, '');
      if (tab === 'wifi' || tab === 'security') refreshAll(true);
      else if (tab === 'processes') loadProcessesTab();
      else if (tab === 'routes' || tab === 'network') loadNetworkAndRoutes();
      else if (tab === 'firewall') loadFirewallTab();
      else if (tab === 'system') { refreshAll(true); loadSystemTab(); }
    });
  });

  // Topbar & Auth
  $('poll-btn').addEventListener('click', function () {
    state.paused = !state.paused;
    $('poll-btn').textContent = state.paused ? 'Resume' : 'Pause';
    $('live-pill').classList.toggle('is-paused', state.paused);
    if (!state.paused) refreshAll(false);
  });
  $('theme-btn').addEventListener('click', toggleTheme);
  $('logout-btn').addEventListener('click', function () { logout(''); });

  $('login-form').addEventListener('submit', function (e) {
    e.preventDefault();
    var user = $('login-user').value.trim(), pass = $('login-pass').value;
    $('login-btn').disabled = true; $('login-error').hidden = true;
    ubusRpc(ZERO_SID, 'session', 'login', { username: user, password: pass }).then(function (res) {
      if (res.data && res.data.ubus_rpc_session) setLoggedIn(res.data.ubus_rpc_session);
      else throw new Error('Invalid credentials');
    }).catch(function () {
      $('login-error').textContent = 'Invalid username or password.'; $('login-error').hidden = false;
    }).finally(function () { $('login-btn').disabled = false; });
  });

  // Clients filter/sort/export
  $('cli-search').addEventListener('input', function (e) { state.search = e.target.value; if (state.lastData) renderClients(state.lastData); });
  document.querySelectorAll('[data-band]').forEach(function (b) {
    b.addEventListener('click', function () {
      state.band = b.dataset.band;
      document.querySelectorAll('[data-band]').forEach(function (x) { x.classList.toggle('is-active', x === b); });
      if (state.lastData) renderClients(state.lastData);
    });
  });
  document.querySelectorAll('.sort-btn').forEach(function (b) {
    b.addEventListener('click', function () {
      var col = b.dataset.sort;
      if (state.sortCol === col) state.sortDir *= -1;
      else { state.sortCol = col; state.sortDir = (col === 'signal' || col === 'traffic') ? -1 : 1; }
      document.querySelectorAll('.sort-btn').forEach(function (x) {
        x.setAttribute('aria-sort', x === b ? (state.sortDir === 1 ? 'ascending' : 'descending') : 'none');
      });
      if (state.lastData) renderClients(state.lastData);
    });
  });
  $('cli-export-btn').addEventListener('click', function () {
    var stas = (state.lastData && state.lastData.stations) || [], names = getSavedNames();
    var csvEsc = function (v) { return '"' + String(v == null ? '' : v).replace(/"/g, '""') + '"'; };
    var rows = [['Name', 'Hostname', 'Vendor', 'MAC', 'IP', 'Band', 'SSID', 'Signal_dBm', 'TX_Bitrate', 'RX_Bytes', 'TX_Bytes', 'Connected_Sec'].join(',')];
    stas.forEach(function (s) {
      rows.push([names[s.mac] || s.hostname || s.mac, s.hostname || '', lookupVendor(s.mac), s.mac, s.ip, s.band, s.ssid, s.signal, s.tx_bitrate, s.rx_bytes, s.tx_bytes, s.connected_sec].map(csvEsc).join(','));
    });
    var blob = new Blob([rows.join('\n') + '\n'], { type: 'text/csv;charset=utf-8' });
    var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'i29-clients.csv'; a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
    toast('Exported ' + stas.length + ' clients to CSV');
  });

  // LEDs & Night Schedule
  $('led-on-btn').addEventListener('click', function () { callApi('setLed', { mode: 'on' }).then(function () { toast('Green LED turned on'); refreshAll(false); }); });
  $('led-off-btn').addEventListener('click', function () { callApi('setLed', { mode: 'off' }).then(function () { toast('Stealth mode active (LEDs off)'); refreshAll(false); }); });
  $('led-sched-form').addEventListener('submit', function (e) {
    e.preventDefault();
    callApi('setLedSchedule', { enabled: $('led-sched-en').checked, off_hour: Number($('led-off-h').value), on_hour: Number($('led-on-h').value) }).then(function (r) {
      toast(r.led_schedule && r.led_schedule.enabled ? 'LED night schedule saved' : 'LED night schedule disabled'); refreshAll(true);
    });
  });

  // Lazy tab handlers
  $('proc-filter').addEventListener('input', renderProcesses);
  $('proc-refresh-btn').addEventListener('click', loadProcessesTab);
  $('log-src').addEventListener('change', loadLogs);
  $('log-refresh-btn').addEventListener('click', loadLogs);
  $('log-filter').addEventListener('input', renderLogsFiltered);
  $('rt-refresh-btn').addEventListener('click', loadNetworkAndRoutes);
  $('net-refresh-btn').addEventListener('click', loadNetworkAndRoutes);
  $('fw-refresh-btn').addEventListener('click', loadFirewallTab);
  $('ct-filter').addEventListener('input', renderConntrack);
  $('svc-filter').addEventListener('input', renderServicesTable);
  $('sys-refresh-btn').addEventListener('click', loadSystemTab);

  // RF Scan
  function runRfScan(band) {
    var b24 = $('rf-24-btn'), b5 = $('rf-5-btn');
    b24.disabled = true; b5.disabled = true;
    var chWrap = $('rf-channels'), tb = $('rf-tbody'); clearEl(chWrap); clearEl(tb);
    chWrap.appendChild(ce('span', 'badge', 'Scanning ' + (band === '5g' ? '5 GHz' : '2.4 GHz') + '...'));
    callApi('scanRf', { band: band }).then(function (r) {
      clearEl(chWrap);
      (r.channels || []).forEach(function (c) {
        var cls = c.count >= 4 ? 'badge-warn' : 'badge-ok';
        chWrap.appendChild(ce('span', 'badge ' + cls, 'Ch ' + c.channel + ': ' + c.count + ' APs (' + c.max_signal + ' dBm)'));
      });
      if (!(r.aps || []).length) {
        var tr = ce('tr'), td = ce('td', 'muted', 'No neighbor APs returned.'); td.colSpan = 5; tr.appendChild(td); tb.appendChild(tr);
      } else {
        r.aps.forEach(function (a) {
          var tr = ce('tr');
          [['SSID', a.ssid], ['Channel', String(a.channel)], ['Freq', String(a.freq)], ['Signal', a.signal + ' dBm'], ['BSSID', a.bssid]].forEach(function (v) {
            var td = ce('td', v[0] === 'BSSID' ? 'mono' : '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
          });
          tb.appendChild(tr);
        });
      }
      toast('RF scan complete (' + (r.aps || []).length + ' APs)');
    }).finally(function () { b24.disabled = false; b5.disabled = false; });
  }
  $('rf-24-btn').addEventListener('click', function () { runRfScan('24g'); });
  $('rf-5-btn').addEventListener('click', function () { runRfScan('5g'); });

  // Diagnostics & Copy
  function copyBox(elId, msg) {
    var txt = $(elId).textContent || '';
    if (!navigator.clipboard) { toast('Clipboard unavailable', true); return; }
    navigator.clipboard.writeText(txt).then(function () { toast(msg); });
  }
  $('iperf-btn').addEventListener('click', function () {
    callApi('startIperf3').then(function (r) { toast('iperf3 1-shot server ready on port ' + (r.port || 5201)); refreshAll(false); });
  });
  $('iperf-copy-btn').addEventListener('click', function () { copyBox('iperf-cmd', 'Copied iperf3 command'); });
  $('log-copy-btn').addEventListener('click', function () { copyBox('log-out', 'Copied log lines'); });
  $('diag-form').addEventListener('submit', function (e) {
    e.preventDefault();
    var btn = $('diag-run-btn'); btn.disabled = true; $('diag-out').textContent = 'Running...';
    callApi('runDiag', { tool: $('diag-tool').value, target: $('diag-target').value.trim(), count: Number($('diag-count').value) }).then(function (r) {
      $('diag-out').textContent = r.output || r.error || 'No output';
    }).catch(function (err) { $('diag-out').textContent = 'Error: ' + err.message; }).finally(function () { btn.disabled = false; });
  });

  // Guest SSID
  $('guest-form').addEventListener('submit', function (e) {
    e.preventDefault();
    var band = $('guest-band').value, en = $('guest-en').checked;
    var ssid = $('guest-ssid').value.trim(), key = $('guest-key').value;
    var iso = $('guest-iso').checked, vlan = Number($('guest-vlan').value) || 0;
    if (en && (!ssid || key.length < 8)) { toast('Enter valid SSID and >= 8-char WPA2 key', true); return; }
    var msg = en ? ('Configure ' + (band === '5g' ? 'radio1_1 (5 GHz)' : 'radio0_1 (2.4 GHz)') + ' as "' + ssid + '" with 60s Config Guard?')
      : ('Disable secondary slot ' + (band === '5g' ? 'radio1_1' : 'radio0_1') + ' with 60s Config Guard?');
    askConfirm('Apply Secondary SSID?', msg, 'Apply & Reload Wi-Fi').then(function (yes) {
      if (!yes) return;
      callApi('configureGuestSsid', { band: band, enabled: en, ssid: ssid, key: key, isolate: iso, vlanid: vlan }).then(function (r) {
        toast(r.ok ? 'Secondary SSID updated — confirm within 60s!' : (r.error || 'Failed'), !r.ok);
        refreshAll(true);
      });
    });
  });

  // Security, Keys, Password, Tokens, Webhook, Backup, Reboot
  function guardAction(act) { return callApi('configGuard', { action: act }).then(function () { refreshAll(true); }); }
  $('guard-arm-btn').addEventListener('click', function () {
    askConfirm('Arm 60s Config Guard?', 'Snapshots /etc/config/* in RAM. Unconfirmed changes auto-revert in 60 seconds.', 'Arm Guard')
      .then(function (yes) { if (yes) guardAction('arm').then(function () { toast('60s Config Guard armed'); }); });
  });
  $('guard-confirm-btn').addEventListener('click', function () { guardAction('confirm').then(function () { toast('Config changes confirmed'); }); });
  $('rb-confirm-btn').addEventListener('click', function () { guardAction('confirm').then(function () { toast('Config changes confirmed'); }); });
  var doRb = function () {
    askConfirm('Rollback configuration?', 'Restore RAM snapshot and reload network/firewall/uhttpd/dropbear.', 'Rollback Now')
      .then(function (yes) { if (yes) guardAction('rollback').then(function () { toast('Configuration rolled back'); }); });
  };
  $('guard-rb-btn').addEventListener('click', doRb); $('rb-now-btn').addEventListener('click', doRb);

  $('ssh-add-form').addEventListener('submit', function (e) {
    e.preventDefault();
    var k = $('ssh-key-in').value.trim(); if (!k) return;
    callApi('manageSshKey', { action: 'add', key: k }).then(function (r) {
      if (r.ok) { $('ssh-key-in').value = ''; toast('SSH public key added'); refreshAll(true); }
      else toast(r.error || 'Invalid SSH key', true);
    });
  });

  $('pw-form').addEventListener('submit', function (e) {
    e.preventDefault();
    var p1 = $('pw-new').value, p2 = $('pw-conf').value;
    if (p1.length < 6 || p1 !== p2) { toast('Passwords must match (6–64 chars)', true); return; }
    askConfirm('Change root password?', 'Updates SSH and LuCI login password immediately.', 'Update Password').then(function (yes) {
      if (!yes) return;
      callApi('setRootPassword', { password: p1 }).then(function (r) {
        $('pw-new').value = ''; $('pw-conf').value = '';
        toast(r.ok ? 'Root password updated' : (r.error || 'Failed'), !r.ok);
      });
    });
  });

  $('tok-form').addEventListener('submit', function (e) {
    e.preventDefault();
    callApi('setMetricsToken', { token: $('tok-input').value.trim() }).then(function (r) {
      if (r.ok) { $('tok-input').value = ''; toast('Prometheus token enabled'); refreshAll(true); }
      else toast(r.error || 'Invalid token', true);
    });
  });
  $('tok-clear-btn').addEventListener('click', function () {
    callApi('setMetricsToken', { token: '' }).then(function (r) { if (r.ok) { toast('Prometheus token disabled'); refreshAll(true); } });
  });

  $('wh-form').addEventListener('submit', function (e) {
    e.preventDefault();
    callApi('setWebhookUrl', { url: $('wh-input').value.trim() }).then(function (r) {
      if (r.ok) { $('wh-input').value = ''; toast('Health webhook saved'); loadSystemTab(); }
      else toast(r.error || 'Invalid URL', true);
    });
  });
  $('wh-clear-btn').addEventListener('click', function () {
    callApi('setWebhookUrl', { url: '' }).then(function (r) { if (r.ok) { toast('Health webhook cleared'); loadSystemTab(); } });
  });

  $('bk-btn').addEventListener('click', function () {
    $('bk-btn').disabled = true;
    callApi('createBackup').then(function (r) {
      if (!r.ok || !r.b64) { toast(r.error || 'Backup failed', true); return; }
      var bin = atob(r.b64), arr = new Uint8Array(bin.length);
      for (var i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
      var blob = new Blob([arr], { type: 'application/gzip' });
      var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = r.filename || 'i29-pro-backup.tar.gz'; a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
      toast('Backup downloaded (' + r.size + ' B)');
    }).finally(function () { $('bk-btn').disabled = false; });
  });

  $('reboot-btn').addEventListener('click', function () {
    askConfirm('Reboot router?', 'Wi-Fi and network connections will drop for ~60–90s while GRX350 restarts.', 'Reboot Now').then(function (yes) {
      if (!yes) return;
      callApi('rebootSystem').then(function () { toast('Router rebooting — reconnect in ~60s'); stopPolling(); });
    });
  });

  // DNS, Wi-Fi Tuning, System Settings & Crontab
  $('dns-form').addEventListener('submit', function (e) {
    e.preventDefault();
    var dns = $('dns-in').value.trim(); if (!dns) return;
    askConfirm('Update LAN DNS?', 'Set network.lan.dns to "' + dns + '" and reload network with 60s Config Guard?', 'Apply DNS').then(function (yes) {
      if (!yes) return;
      callApi('setLanDns', { dns: dns }).then(function (r) {
        toast(r.ok ? 'LAN DNS updated — confirm within 60s!' : (r.error || 'Failed'), !r.ok);
        refreshAll(true); loadNetworkAndRoutes();
      });
    });
  });

  $('wtune-form').addEventListener('submit', function (e) {
    e.preventDefault();
    var dtim = Number($('wtune-dtim').value), bss = $('wtune-bss').checked;
    askConfirm('Apply Wi-Fi Tuning?', 'Set DTIM=' + dtim + ' and 802.11v=' + (bss ? 'ON' : 'OFF') + ' on primary radios (reloads Wi-Fi under 60s Config Guard)?', 'Apply & Reload Wi-Fi')
      .then(function (yes) {
        if (!yes) return;
        callApi('setWifiTuning', { dtim_period: dtim, bss_transition: bss }).then(function (r) {
          toast(r.ok ? 'Wi-Fi tuning applied — confirm within 60s!' : (r.error || 'Failed'), !r.ok);
          refreshAll(true);
        });
      });
  });

  $('sys-form').addEventListener('submit', function (e) {
    e.preventDefault();
    callApi('setSystemSettings', {
      hostname: $('sys-host').value.trim(),
      timezone: $('sys-tz').value.trim(),
      log_size: Number($('sys-logsz').value)
    }).then(function (r) {
      toast(r.ok ? 'System settings saved' : (r.error || 'Failed'), !r.ok);
      loadSystemTab();
    });
  });

  $('cron-save-btn').addEventListener('click', function () {
    var content = $('cron-edit').value;
    askConfirm('Save Root Crontab?', 'Updates /etc/crontabs/root (i29-health-guard is always preserved) and restarts cron.', 'Save Crontab')
      .then(function (yes) {
        if (!yes) return;
        callApi('saveCrontab', { content: content }).then(function (r) {
          toast(r.ok ? 'Crontab saved & cron restarted' : (r.error || 'Failed'), !r.ok);
          loadSystemTab();
        });
      });
  });

  // Boot
  syncThemeBtn();
  try { state.sid = sessionStorage.getItem(SID_KEY) || ''; } catch (e) {}
  if (state.sid) {
    callApi('getHealth').then(function () { setLoggedIn(state.sid); }).catch(function () { logout(''); });
  }
})();
