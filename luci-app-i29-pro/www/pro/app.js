(function () {
  'use strict';

  var I18N = window.I29_I18N;
  var t = function (k, v) { return I18N ? I18N.t(k, v) : k; };

  var SID_KEY = 'i29_ubus_sid';
  var NAMES_KEY = 'i29_client_names';
  var AB_KEY = 'i29_ab_snaps';
  var WIZ_KEY = 'i29_wizard_done';
  var ZERO_SID = '00000000000000000000000000000000';
  var SIGN_IN_MS = 20000;   // no answer after that: say so
  var MAX_HIST = 90;
  var ALL_TABS = ['overview', 'clients', 'processes', 'routes', 'network', 'wifi', 'firewall', 'diagnostics', 'system', 'security', 'homeassistant'];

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
    useC: true,
    histRange: 120,
    lastData: null,
    hwData: null,
    networkData: null,
    firewallData: null,
    systemData: null,
    daemonStats: null,
    prevNet: null,
    prevRetries: {},
    prevStaBytes: {},
    cliHist: {},
    hist: { ts: [], eth1: [], w5g: [], w24g: [], temp: [], cpu: [], gw_ms: [], wan_ms: [] },
    charts: {},
    lastRfScan: null,
    hoverIdx: {},
    band: 'all',
    weakOnly: false,
    search: '',
    sortCol: 'signal',
    sortDir: -1,
    logs: [],
    procs: [],
    conntrack: [],
    services: [],
    roamEvents: [],
    wtMac: '',
    wtHist: [],
    wtTimer: null,
    kiosk: false,
    alertsOn: false,
    alertsExpanded: true,
    alertSeen: {},
    failCount: 0,
    failSince: 0,
    wizardAutoChecked: false,
    wizardStep: 1,
    wizardSelMode: 'ap'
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
    if (!isNaN(b0) && (b0 & 2) !== 0) return t('private_mac');
    return '';
  }
  function fmtClientHost(h) {
    var s = String(h || '').trim();
    if (!s || s === '-') return '';
    return (s.indexOf('.') === -1) ? (s + '.lan') : s;
  }
  function txDbmToPct(dbm, mn, mx) {
    mn = Number(mn); mx = Number(mx); dbm = Number(dbm);
    if (!(mx > mn)) return 100;
    return Math.max(10, Math.min(100, Math.round(10 + ((dbm - mn) * 90) / (mx - mn))));
  }
  function txPctToDbm(pct, mn, mx) {
    mn = Number(mn); mx = Number(mx);
    pct = Math.max(10, Math.min(100, Number(pct) || 100));
    if (!(mx > mn)) return Math.round(mx || mn || 14);
    return Math.max(mn, Math.min(mx, Math.round(mn + ((pct - 10) * (mx - mn)) / 90)));
  }
  function getTxBounds() {
    var form = $('radio-cfg-form'), band = ($('rcfg-band') && $('rcfg-band').value) || '5g';
    var mn = Number((form && form.dataset.txMin) || 8);
    var mx = Number((form && form.dataset.txMax) || (band === '5g' ? 16 : 14));
    return { mn: mn, mx: mx };
  }
  function updateTxPowerReadout(presetPct) {
    var txEl = $('rcfg-txp'), valEl = $('rcfg-txp-val');
    if (!txEl || !valEl) return;
    var b = getTxBounds(), pct = Math.max(10, Math.min(100, Math.round(Number(txEl.value) || 100)));
    var dbm = txPctToDbm(pct, b.mn, b.mx);
    var shownPct = (presetPct != null) ? presetPct : txDbmToPct(dbm, b.mn, b.mx);
    valEl.textContent = shownPct + '% (' + dbm + ' dBm)';
    document.querySelectorAll('.txp-preset').forEach(function (btn) {
      var bp = Number(btn.dataset.pct);
      btn.classList.toggle('active', bp === pct || bp === shownPct);
    });
  }

  function fmtBytes(b) {
    if (b == null) return '-';
    if (b >= 1073741824) return (b / 1073741824).toFixed(2) + ' GiB';
    if (b >= 1048576) return (b / 1048576).toFixed(1) + ' MiB';
    if (b >= 1024) return Math.round(b / 1024) + ' KiB';
    return b + ' B';
  }
  function fmtRate(mbps) {
    if (!mbps || mbps <= 0) return '0';
    if (mbps >= 0.05) return mbps.toFixed(1) + ' Mbps';
    return Math.round(mbps * 1000) + ' kbps';
  }
  // The 6.12 driver does not count what a client sends, nor retries: those fields are then absent, never zero.
  function staTraffic(s) { return (s.rx_bytes != null ? fmtBytes(s.rx_bytes) + ' / ' : '') + fmtBytes(s.tx_bytes); }
  function staRate(s) { var r = s._rate || { rx: 0, tx: 0 }; return (s.rx_bytes != null ? fmtRate(r.rx) + ' / ' : '') + fmtRate(r.tx); }
  function staRetries(s) { return s.tx_retries == null ? '' : t('retries_fail', { r: s.tx_retries, f: s.tx_failed || 0 }); }
  function calcStaRates(stations, nowMs) {
    (stations || []).forEach(function (s) {
      var rx = s.rx_bytes || 0, tx = s.tx_bytes || 0;
      var prev = state.prevStaBytes[s.mac];
      var rxM = prev ? (prev.rxMbps || 0) : 0, txM = prev ? (prev.txMbps || 0) : 0;
      if (prev && nowMs - prev.ts >= 1000) {
        var dt = (nowMs - prev.ts) / 1000;
        rxM = Number((Math.max(0, rx - prev.rx) * 8 / (dt * 1e6)).toFixed(2));
        txM = Number((Math.max(0, tx - prev.tx) * 8 / (dt * 1e6)).toFixed(2));
        state.prevStaBytes[s.mac] = { ts: nowMs, rx: rx, tx: tx, rxMbps: rxM, txMbps: txM };
      } else if (!prev) {
        state.prevStaBytes[s.mac] = { ts: nowMs, rx: rx, tx: tx, rxMbps: 0, txMbps: 0 };
      }
      s._rate = { rx: rxM, tx: txM, total: Number((rxM + txM).toFixed(2)) };
    });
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
    var lbl = isDark ? t('theme_aria_light') : t('theme_aria_dark');
    btn.innerHTML = isDark
      ? '<svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" fill="currentColor"><path d="M8 1a.75.75 0 01.75.75v1.5a.75.75 0 01-1.5 0v-1.5A.75.75 0 018 1zm0 10.5a3.5 3.5 0 100-7 3.5 3.5 0 000 7zm6.25-4.25a.75.75 0 010 1.5h-1.5a.75.75 0 010-1.5h1.5zm-11 0a.75.75 0 010 1.5h-1.5a.75.75 0 010-1.5h1.5zm9.18-4.43a.75.75 0 011.06 1.06l-1.06 1.06a.75.75 0 11-1.06-1.06l1.06-1.06zm-7.8 7.8a.75.75 0 011.06 1.06l-1.06 1.06a.75.75 0 11-1.06-1.06l1.06-1.06zm8.86 1.06a.75.75 0 11-1.06 1.06l-1.06-1.06a.75.75 0 111.06-1.06l1.06 1.06zm-7.8-7.8a.75.75 0 11-1.06 1.06L3.57 3.88a.75.75 0 111.06-1.06l1.06 1.06zM8 12.75a.75.75 0 01.75.75v1.5a.75.75 0 01-1.5 0v-1.5a.75.75 0 01.75-.75z"/></svg>'
      : '<svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" fill="currentColor"><path d="M6.2 1.6a6.8 6.8 0 108.2 8.2.6.6 0 00-.7-.7A5.4 5.4 0 016.9 2.3a.6.6 0 00-.7-.7z"/></svg>';
    btn.title = lbl;
    btn.setAttribute('aria-label', lbl);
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

  // Multilingual synchronization
  // What this image can do (getStatus.caps on Linux 6.12; nothing on the stock system, which offers everything).
  // data-cap="x" is hidden when caps.x is false, data-cap-only="x" unless caps.x is true: no control without an effect.
  function cap(name) {
    var c = state.lastData && state.lastData.caps;
    return !c || c[name] !== false;
  }
  function applyCaps() {
    var c = (state.lastData && state.lastData.caps) || null;
    var show = function (el, on) {
      el.classList.toggle('cap-off', !on);
      if (el.tagName === 'OPTION') el.hidden = el.disabled = !on;   // CSS does not hide an <option> everywhere
    };
    if (c) document.querySelectorAll('[data-cap]').forEach(function (el) { show(el, c[el.getAttribute('data-cap')] !== false); });
    document.querySelectorAll('[data-cap-only]').forEach(function (el) { show(el, !!(c && c[el.getAttribute('data-cap-only')])); });
    if (!c) return;
    if (I18N && I18N.setVariant && !state.variant) {   // the texts of the 6.12 image, from the first answer on
      state.variant = '_ow'; I18N.setVariant('_ow'); I18N.applyDom(document);
      $('page-title').textContent = t('tab_' + state.tab);
      $('poll-btn').textContent = state.paused ? t('resume') : t('pause');
    }
    // Controls never tried on a real i29: take data-untried off the title in index.html once a trial has succeeded.
    document.documentElement.style.setProperty('--untried', JSON.stringify(t('untried')));
    if (c.max_clients) ['pssid-max', 'lb-max'].forEach(function (id) { if ($(id)) $(id).max = String(c.max_clients); });
    syncCsaBtn();
  }
  function showLoginLuci(on) {
    document.querySelectorAll('#login-view [data-cap="luci"]').forEach(function (el) { el.classList.toggle('cap-off', !on); });
  }
  function csaPossible(band) { return cap(band === '5g' ? 'csa_5' : 'csa_24'); }
  function syncCsaBtn() {
    if ($('rcfg-csa-btn') && $('rcfg-band')) $('rcfg-csa-btn').hidden = !csaPossible($('rcfg-band').value);
  }

  function syncLang(code) {
    var lang = I18N ? I18N.setLang(code || I18N.getLang()) : 'en';
    if ($('lang-select')) $('lang-select').value = lang;
    if ($('login-lang')) $('login-lang').value = lang;
    if (I18N) I18N.applyDom(document);
    applyCaps();
    $('page-title').textContent = t('tab_' + state.tab);
    $('poll-btn').textContent = state.paused ? t('resume') : t('pause');
    syncThemeBtn();
    if (state.lastData) {
      renderBanners(state.lastData);
      renderOverview(state.lastData);
      renderClients(state.lastData);
      renderWifi(state.lastData);
      renderSecurity(state.lastData);
      renderNdrCard(state.lastData);
    }
    if (state.procs.length) renderProcesses();
    if (state.logs.length) renderLogsFiltered();
    if (state.networkData) renderNetworkData(state.networkData);
    if (state.firewallData) renderFirewallData(state.firewallData);
    if (state.systemData) renderSystemData(state.systemData);
    if (state.roamEvents.length || state.tab === 'clients') renderRoamEvents();
    if (state.hwData) renderHardwareOverview(state.hwData);
    renderDaemonStats();
    renderRfScanResult();
    renderAbTable();
    syncAllTableLabels();
  }

  function syncTableLabels(table) {
    if (!table || !table.tBodies || !table.tBodies.length) return;
    var labels = [];
    table.querySelectorAll('thead th').forEach(function (th) {
      labels.push((th.textContent || '').replace(/[▲▼]/g, '').trim());
    });
    if (!labels.length) return;
    Array.prototype.forEach.call(table.tBodies[0].rows, function (tr) {
      var cells = tr.children;
      for (var i = 0; i < cells.length; i++) {
        var td = cells[i];
        if (td.tagName !== 'TD') continue;
        if ((td.colSpan || 1) > 1) {
          td.classList.add('td-empty');
          td.removeAttribute('data-label');
        } else {
          td.classList.remove('td-empty');
          if (labels[i]) td.setAttribute('data-label', labels[i]);
        }
      }
    });
  }

  function syncAllTableLabels() {
    document.querySelectorAll('#app-shell table').forEach(syncTableLabels);
  }

  function bindTableLabelObservers() {
    document.querySelectorAll('#app-shell table').forEach(function (tbl) {
      syncTableLabels(tbl);
      if (typeof MutationObserver === 'function' && tbl.tBodies && tbl.tBodies[0]) {
        new MutationObserver(function () { syncTableLabels(tbl); }).observe(tbl.tBodies[0], { childList: true });
      }
    });
  }

  window.addEventListener('storage', function (e) {
    if (e.key === 'color-scheme') {
      var m = document.querySelector('meta[name="color-scheme"]');
      if (m) m.content = e.newValue || 'light dark';
      syncThemeBtn();
    } else if (I18N && e.key === I18N.STORAGE_KEY && e.newValue) {
      syncLang(e.newValue);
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
    setTimeout(function () { if (el.parentNode) el.remove(); }, Math.max(4500, String(msg).length * 60)); // time to read it
  }

  function askConfirm(title, body, okLabel) {
    var dlg = $('confirm-dialog');
    $('confirm-title').textContent = title;
    $('confirm-body').textContent = body;
    $('confirm-ok-btn').textContent = okLabel || t('confirm');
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
    ['rename-dialog', 'walktest-dialog', 'cmdk-dialog', 'client-dialog'].forEach(function (id) {
      var dlg = $(id); if (!dlg) return;
      var downOut = false;
      var isOut = function (e) {
        var r = dlg.getBoundingClientRect();
        return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
      };
      dlg.addEventListener('pointerdown', function (e) { downOut = isOut(e); });
      dlg.addEventListener('pointerup', function (e) { if (downOut && isOut(e)) dlg.close('cancel'); });
    });
  }

  function ubusRpc(sid, obj, method, params, timeoutMs) {
    var t0 = performance.now();
    var ctl = (timeoutMs && window.AbortController) ? new AbortController() : null;
    var tmr = ctl ? setTimeout(function () { ctl.abort(); }, timeoutMs) : null;
    return fetch('/ubus', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'call', params: [sid, obj, method, params || {}] }),
      signal: ctl ? ctl.signal : undefined
    }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();   // the timeout also covers a body that stalls after the headers
    }).finally(function () { if (tmr) clearTimeout(tmr); }).then(function (j) {
      var ms = Math.round(performance.now() - t0);
      if (j.error) {
        var err = new Error(j.error.message || 'ubus RPC error');
        err.code = j.error.code;
        throw err;
      }
      var res = j.result || [];
      if (res[0] === 6) throw new Error('SESSION_EXPIRED');
      if (res[0] !== 0) throw new Error('ubus status ' + res[0]);
      return { data: res[1] || {}, ms: ms };
    });
  }

  // Why a sign-in failed. The password is blamed only when the router refused it.
  function signInError(e) {
    if (e.message === 'TOTP_BROKEN') return t('err_totp_broken');
    if (e.code === -32004) return t('err_login_wait');   // the web server refuses this address for a minute (uhttpd patch 100)
    if (e.message === 'BAD_LOGIN') return t('err_login');
    if (e.message === 'SESSION_EXPIRED') return t('err_session');
    if (e.name === 'TypeError' || e.name === 'AbortError') {   // no answer; over http, the redirection to https ends here too
      return location.protocol === 'http:' ? t('err_login_http', { url: 'https://' + location.hostname + location.pathname }) : t('err_login_net');
    }
    return t('err_login_srv', { raw: e.message });
  }

  function setLoggedIn(sid) {
    state.sid = sid;
    try { sessionStorage.setItem(SID_KEY, sid); } catch (e) {}
    $('login-view').hidden = true;
    $('app-shell').hidden = false;
    startPolling();
    ubusRpc(sid, 'i29prod', 'getHistory', { limit: MAX_HIST + 1 }).then(function (res) {
      if (res && res.data) hydrateHistory(res.data);
    }).catch(function () {});
    loadDaemonStats();
    refreshAll(true);
  }

  // A router without a root password (new, or after a factory reset): the login card asks for one, with this session, and the
  // console opens only once it is set. '' puts the login card back.
  function firstPassword(sid) {
    var on = !!sid;
    state.firstSid = sid;
    $('first-pw').hidden = !on;
    ['login-user', 'login-pass'].forEach(function (id) { $(id).closest('.field').hidden = on; });
    $('login-btn').hidden = on;
    $('fpw-new').value = ''; $('fpw-conf').value = '';
    if (on) { $('login-totp-wrap').hidden = true; $('login-error').hidden = true; $('fpw-new').focus(); }
  }

  function saveFirstPassword() {
    var sid = state.firstSid, p1 = $('fpw-new').value, err = $('login-error');
    err.hidden = true;
    if (p1.length < 12 || p1.length > 64 || p1 !== $('fpw-conf').value) { err.textContent = t('toast_pw_match'); err.hidden = false; return; }
    $('fpw-btn').disabled = true;
    ubusRpc(sid, 'i29pro', 'setRootPassword', { password: p1 }).then(function (res) {
      if (!res.data || !res.data.ok) throw new Error((res.data && res.data.error) || t('failed'));
      firstPassword('');
      setLoggedIn(sid);
      toast(t('toast_pw_ok'));
    }).catch(function (e) {
      if (e.message === 'SESSION_EXPIRED') { logout(t('err_session')); return; }
      err.textContent = (e.name === 'TypeError' || e.name === 'AbortError') ? signInError(e) : e.message; err.hidden = false;
    }).finally(function () { $('fpw-btn').disabled = false; });
  }

  function logout(msg) {
    stopPolling();
    if (typeof closeDrawer === 'function') closeDrawer(false);
    if (typeof setMoreActions === 'function') setMoreActions(false);
    // Invalidate the rpcd session server-side (fire and forget): a leaked sid must not outlive logout.
    [state.sid, state.pendingSid, state.firstSid].forEach(function (s) {
      if (s && s !== ZERO_SID) ubusRpc(s, 'session', 'destroy', {}).catch(function () {});
    });
    state.sid = '';
    state.pendingSid = '';
    try { sessionStorage.removeItem(SID_KEY); } catch (e) {}
    $('app-shell').hidden = true;
    $('login-view').hidden = false;
    if ($('login-totp-wrap')) $('login-totp-wrap').hidden = true;
    if ($('login-totp')) $('login-totp').value = '';
    firstPassword('');
    var err = $('login-error');
    if (msg) { err.textContent = msg; err.hidden = false; } else { err.hidden = true; }
    $('login-pass').value = '';
    $('login-pass').focus();
  }

  function callApi(method, params, timeoutMs) {
    return ubusRpc(state.sid, 'i29pro', method, params, timeoutMs).then(function (res) {
      // Backend refuses admin methods for sessions that did not pass 2FA (e.g. 2FA was
      // enabled from another browser): force a fresh login with the TOTP code.
      if (res.data && res.data.error === 'TOTP_REQUIRED') throw new Error('TOTP_REQUIRED');
      if (res.data && res.data.error === 'PASSWORD_REQUIRED') throw new Error('PASSWORD_REQUIRED');
      // Refusals of the plugin that have their own words here
      if (res.data && res.data.refused) res.data.error = t('refused_' + res.data.refused);
      if (res.data && res.data.not_saved) res.data.error = t('err_not_saved', { file: res.data.not_saved });
      $('live-ms').textContent = res.ms + ' ms';
      $('live-pill').classList.remove('is-err');
      return res.data;
    }).catch(function (e) {
      if (e.message === 'SESSION_EXPIRED') logout(t('err_session'));
      else if (e.message === 'TOTP_REQUIRED') logout(t('err_totp_required'));
      else if (e.message === 'PASSWORD_REQUIRED') logout(t('err_no_password'));
      else $('live-pill').classList.add('is-err');
      throw e;
    });
  }

  function callHealth() {
    if (!state.useC) return callApi('getHealth');
    return ubusRpc(state.sid, 'i29prod', 'getHealth').catch(function (e) {
      if (e.message === 'SESSION_EXPIRED') {
        logout(t('err_session'));
        throw e;
      }
      return callApi('getHealth');
    });
  }

  function callFast(timeoutMs) {
    if (!state.useC) return callApi('getFastStatus', undefined, timeoutMs);
    return ubusRpc(state.sid, 'i29prod', 'getFast', undefined, timeoutMs).then(function (res) {
      $('live-ms').textContent = 'C \u2022 ' + res.ms + ' ms';
      $('live-pill').classList.remove('is-err');
      return res.data;
    }).catch(function (e) {
      if (e.message === 'SESSION_EXPIRED') {
        logout(t('err_session'));
        throw e;
      }
      state.useC = false;
      return callApi('getFastStatus', undefined, timeoutMs);
    });
  }

  function hydrateHistory(histList, force) {
    if (histList && histList.samples) histList = histList.samples;
    if (!histList || histList.length < 2 || (!force && state.hist.temp.length >= 2)) return;
    if (force) state.hist = { ts: [], eth1: [], w5g: [], w24g: [], temp: [], cpu: [], gw_ms: [], wan_ms: [] };
    var slice = histList;
    if (slice.length > (MAX_HIST + 1)) {
      var ds = [], step = (slice.length - 1) / MAX_HIST;
      for (var k = 0; k <= MAX_HIST; k++) ds.push(slice[Math.min(slice.length - 1, Math.round(k * step))]);
      slice = ds;
    }
    for (var i = 1; i < slice.length; i++) {
      var h1 = slice[i - 1], h2 = slice[i];
      var dt = Math.max(1, (h2.ts || 0) - (h1.ts || 0));
      var mbps = function (a, b) { return Number((Math.max(0, (b || 0) - (a || 0)) * 8 / (dt * 1e6)).toFixed(2)); };
      state.hist.ts.push((h2.ts || 0) * 1000);
      state.hist.eth1.push(mbps(h1.eth1, h2.eth1));
      state.hist.w5g.push(mbps(h1.w5g, h2.w5g));
      state.hist.w24g.push(mbps(h1.w24g, h2.w24g));
      state.hist.temp.push(h2.temp || 0);
      state.hist.cpu.push(h2.cpu || 0);
      state.hist.gw_ms.push(h2.gw_ms || 0);
      state.hist.wan_ms.push(h2.wan_ms || 0);
    }
    var last = slice[slice.length - 1];
    if (last && last.ts) {
      state.prevNet = { ts: last.ts * 1000, eth1: last.eth1 || 0, w5g: last.w5g || 0, w24g: last.w24g || 0 };
    }
  }

  function pushHistory(d) {
    var now = Date.now(), nd = d.netdev || {};
    var eth1 = (nd.eth1 && (nd.eth1.rx_bytes + nd.eth1.tx_bytes)) || 0;
    var w5g = (nd['wlan2.1'] && (nd['wlan2.1'].rx_bytes + nd['wlan2.1'].tx_bytes)) || 0;
    var w24g = (nd['wlan0.1'] && (nd['wlan0.1'].rx_bytes + nd['wlan0.1'].tx_bytes)) || 0;
    if (state.prevNet && now > state.prevNet.ts) {
      var dt = (now - state.prevNet.ts) / 1000;
      if (dt < 1) {
        state.prevNet = { ts: now, eth1: eth1, w5g: w5g, w24g: w24g };
        return;
      }
      var mbps = function (a, b) { return Number((Math.max(0, a - b) * 8 / (dt * 1e6)).toFixed(2)); };
      state.hist.eth1.push(mbps(eth1, state.prevNet.eth1));
      state.hist.w5g.push(mbps(w5g, state.prevNet.w5g));
      state.hist.w24g.push(mbps(w24g, state.prevNet.w24g));
    } else if (state.prevNet) {
      state.prevNet = { ts: now, eth1: eth1, w5g: w5g, w24g: w24g };
      return;
    } else {
      state.hist.eth1.push(0); state.hist.w5g.push(0); state.hist.w24g.push(0);
    }
    state.hist.ts.push(now);
    state.hist.temp.push(d.thermal && d.thermal.temp_c != null ? d.thermal.temp_c : 0);
    state.hist.cpu.push(d.system && d.system.cpu_pct != null ? d.system.cpu_pct : 0);
    state.hist.gw_ms.push(d.ping && d.ping.gw_ok ? (d.ping.gw_rtt_ms || 0) : 0);
    state.hist.wan_ms.push(d.ping && d.ping.wan_ok ? (d.ping.wan_rtt_ms || 0) : 0);
    state.prevNet = { ts: now, eth1: eth1, w5g: w5g, w24g: w24g };
    ['ts', 'eth1', 'w5g', 'w24g', 'temp', 'cpu', 'gw_ms', 'wan_ms'].forEach(function (k) {
      if (state.hist[k].length > MAX_HIST) state.hist[k].shift();
    });
  }

  function updateSparkHover(svgId, tipId, idx) {
    var svg = $(svgId), tip = $(tipId), ch = state.charts[svgId];
    if (!svg || !tip || !ch) return;
    var hg = svg.querySelector('.spark-hover');
    if (hg) clearEl(hg);
    var len = ch.series.reduce(function (m, s) { return Math.max(m, s.data.length); }, 0);
    if (idx == null || idx < 0 || idx >= len || len < 2) {
      tip.hidden = true;
      return;
    }
    var ns = 'http://www.w3.org/2000/svg';
    var x = (idx * ch.W) / (ch.denom || 1);
    if (hg) {
      var ln = document.createElementNS(ns, 'line');
      ln.setAttribute('x1', x.toFixed(1)); ln.setAttribute('x2', x.toFixed(1));
      ln.setAttribute('y1', String(ch.pad)); ln.setAttribute('y2', String(ch.H - ch.pad));
      ln.setAttribute('stroke', 'currentColor'); ln.setAttribute('stroke-opacity', '0.35');
      ln.setAttribute('stroke-dasharray', '3 3');
      ln.setAttribute('vector-effect', 'non-scaling-stroke');
      hg.appendChild(ln);
    }
    clearEl(tip);
    var ts = ch.ts[idx];
    if (ts) tip.appendChild(ce('div', 'muted', new Date(ts).toLocaleTimeString()));
    ch.series.forEach(function (s) {
      if (idx >= s.data.length) return;
      var v = s.data[idx];
      if (hg) {
        var y = ch.H - ch.pad - ((v / ch.maxV) * (ch.H - 2 * ch.pad));
        var pt = document.createElementNS(ns, 'circle');
        pt.setAttribute('cx', x.toFixed(1)); pt.setAttribute('cy', y.toFixed(1));
        pt.setAttribute('r', '3.5'); pt.setAttribute('fill', s.color);
        hg.appendChild(pt);
      }
      tip.appendChild(ce('div', '', s.label + ': ' + v + (ch.unit ? ' ' + ch.unit : '')));
    });
    if (x > ch.W * 0.55) { tip.style.left = '8px'; tip.style.right = 'auto'; }
    else { tip.style.left = 'auto'; tip.style.right = '8px'; }
    tip.hidden = false;
  }

  function bindSparkHover(svgId, tipId) {
    var svg = $(svgId); if (!svg) return;
    svg.addEventListener('pointermove', function (e) {
      var ch = state.charts[svgId]; if (!ch) return;
      var len = ch.series.reduce(function (m, s) { return Math.max(m, s.data.length); }, 0);
      if (len < 2) return;
      var rect = svg.getBoundingClientRect();
      if (!rect.width) return;
      var idx = Math.round(((e.clientX - rect.left) / rect.width) * (ch.denom || 1));
      idx = Math.max(0, Math.min(len - 1, idx));
      state.hoverIdx[svgId] = idx;
      updateSparkHover(svgId, tipId, idx);
    });
    svg.addEventListener('pointerleave', function () {
      state.hoverIdx[svgId] = null;
      updateSparkHover(svgId, tipId, null);
    });
  }

  function drawSpark(svgId, legId, series, minY, unit, tipId) {
    var svg = $(svgId), leg = $(legId);
    if (!svg || !leg) return;
    var vb = (svg.viewBox && svg.viewBox.baseVal && svg.viewBox.baseVal.width) ? svg.viewBox.baseVal : null;
    var W = (vb && vb.width) || 420, H = (vb && vb.height) || 120, pad = 8, maxV = minY || 1;
    var maxLen = 0;
    series.forEach(function (s) {
      if (s.data.length > maxLen) maxLen = s.data.length;
      s.data.forEach(function (v) { if (v > maxV) maxV = v; });
    });
    var denom = Math.max(1, maxLen - 1);
    var ns = 'http://www.w3.org/2000/svg';
    clearEl(svg); clearEl(leg);
    for (var g = 0; g <= 2; g++) {
      var y = pad + (H - 2 * pad) * g / 2;
      var ln = document.createElementNS(ns, 'line');
      ln.setAttribute('x1', '0'); ln.setAttribute('x2', String(W));
      ln.setAttribute('y1', y.toFixed(1)); ln.setAttribute('y2', y.toFixed(1));
      ln.setAttribute('stroke', 'currentColor'); ln.setAttribute('stroke-opacity', '0.11');
      if (g < 2) ln.setAttribute('stroke-dasharray', '3 3');
      ln.setAttribute('vector-effect', 'non-scaling-stroke');
      svg.appendChild(ln);
    }
    var scaleEl = $(svgId.replace('chart-', 'scale-'));
    if (scaleEl) {
      clearEl(scaleEl);
      var maxLbl = (maxV >= 10 ? Math.round(maxV) : Number(maxV.toFixed(1))) + (unit ? ' ' + unit : '');
      scaleEl.appendChild(ce('span', '', maxLbl));
      scaleEl.appendChild(ce('span', '', '0'));
    }
    var axisEl = $(svgId.replace('chart-', 'axis-'));
    if (axisEl) {
      clearEl(axisEl);
      var tsArr = state.hist.ts || [];
      var pad2 = function (n) { return (n < 10 ? '0' : '') + n; };
      var fmtHm = function (ms) {
        if (!ms) return '';
        var d = new Date(ms);
        return pad2(d.getHours()) + ':' + pad2(d.getMinutes());
      };
      if (tsArr.length >= 2) {
        axisEl.appendChild(ce('span', '', fmtHm(tsArr[0])));
        axisEl.appendChild(ce('span', '', fmtHm(tsArr[Math.floor((tsArr.length - 1) / 2)])));
        axisEl.appendChild(ce('span', '', fmtHm(tsArr[tsArr.length - 1])));
      }
    }
    series.forEach(function (s, sIdx) {
      if (s.data.length >= 2) {
        var coords = s.data.map(function (v, i) {
          var x = (i * W) / denom;
          var y = H - pad - ((v / maxV) * (H - 2 * pad));
          return [x.toFixed(1), y.toFixed(1)];
        });
        var pts = coords.map(function (p) { return p[0] + ',' + p[1]; }).join(' ');
        if (sIdx === 0) {
          var gradId = svgId + '-grad';
          var defs = document.createElementNS(ns, 'defs');
          var lg = document.createElementNS(ns, 'linearGradient');
          lg.setAttribute('id', gradId); lg.setAttribute('x1', '0'); lg.setAttribute('y1', '0');
          lg.setAttribute('x2', '0'); lg.setAttribute('y2', '1');
          var st0 = document.createElementNS(ns, 'stop');
          st0.setAttribute('offset', '0%'); st0.setAttribute('stop-color', s.color); st0.setAttribute('stop-opacity', '0.22');
          var st1 = document.createElementNS(ns, 'stop');
          st1.setAttribute('offset', '100%'); st1.setAttribute('stop-color', s.color); st1.setAttribute('stop-opacity', '0.01');
          lg.appendChild(st0); lg.appendChild(st1); defs.appendChild(lg); svg.appendChild(defs);
          var area = document.createElementNS(ns, 'polygon');
          area.setAttribute('fill', 'url(#' + gradId + ')');
          area.setAttribute('points', coords[0][0] + ',' + (H - pad) + ' ' + pts + ' ' + coords[coords.length - 1][0] + ',' + (H - pad));
          svg.appendChild(area);
        }
        var pl = document.createElementNS(ns, 'polyline');
        pl.setAttribute('fill', 'none'); pl.setAttribute('stroke', s.color);
        pl.setAttribute('stroke-width', '1.85'); pl.setAttribute('points', pts);
        pl.setAttribute('stroke-linecap', 'round'); pl.setAttribute('stroke-linejoin', 'round');
        pl.setAttribute('vector-effect', 'non-scaling-stroke');
        svg.appendChild(pl);
      }
      var it = ce('span', 'leg-item');
      var sw = ce('i', 'leg-sw'); sw.style.background = s.color;
      var last = s.data.length ? s.data[s.data.length - 1] : 0;
      it.appendChild(sw); it.appendChild(document.createTextNode(s.label + ': '));
      it.appendChild(ce('strong', '', last + (unit ? ' ' + unit : '')));
      leg.appendChild(it);
    });
    var hg = document.createElementNS(ns, 'g');
    hg.setAttribute('class', 'spark-hover');
    svg.appendChild(hg);
    state.charts[svgId] = { series: series, maxV: maxV, unit: unit, ts: state.hist.ts.slice(), W: W, H: H, pad: pad, denom: denom };
    if (tipId && state.hoverIdx[svgId] != null) updateSparkHover(svgId, tipId, state.hoverIdx[svgId]);
  }

  function buildAlertItems(d) {
    var hl = (d && d.health) || {}, ndr = (d && d.ndr) || {}, sys = (d && d.system) || {}, th = (d && d.thermal) || {};
    var items = [];
    var rules = [
      { pat: 'too hot', pfx: 'alt_wifi_hot', tab: 'system', args: {} },
      { pat: 'i29-thermal', pfx: 'alt_therm_ow', tab: 'system', args: { temp: th.temp_c != null ? th.temp_c : '?' } },
      { pat: 'band steering daemon', pfx: 'alt_steer_ow', tab: 'system', args: {} },
      { pat: 'settings in ram', pfx: 'alt_ram_only', tab: 'system', args: {} },
      { pat: 'settings not put back', pfx: 'alt_restore', tab: 'system', args: {}, acts: ['retry', 'keep'] },
      { pat: 'uplink:', pfx: 'alt_uplink', tab: 'diagnostics', args: { raw: '' } },
      { pat: 'limittemperature', pfx: 'alt_therm_guard', tab: 'system', args: { temp: th.temp_c != null ? th.temp_c : '?' } },
      { pat: 'temperature >=', pfx: 'alt_temp_high', tab: 'wifi', args: { temp: th.temp_c != null ? th.temp_c : '?', lim: th.low_c || 95 } },
      { pat: 'ppa offload', pfx: 'alt_ppa', tab: 'processes', args: {} },
      { pat: 'ap_watchdog', pfx: 'alt_watchdog', tab: 'system', args: {} },
      { pat: 'steerd', pfx: 'alt_steerd', tab: 'system', args: {} },
      { pat: 'available ram', pfx: 'alt_ram_low', tab: 'processes', args: { ram: sys.mem_avail_kb != null ? (sys.mem_avail_kb / 1024).toFixed(1) : '?' } },
      { pat: '/overlay space', pfx: 'alt_ov_low', tab: 'system', args: { ov: sys.overlay_avl_kb != null ? sys.overlay_avl_kb : '?' } },
      { pat: 'ucloud running', pfx: 'alt_ucloud', tab: 'system', args: {} },
      { pat: 'cron entry', pfx: 'alt_cron', tab: 'system', args: {} }
    ];
    (hl.alerts || []).forEach(function (raw) {
      var low = String(raw || '').toLowerCase(), hit = null;
      for (var i = 0; i < rules.length; i++) {
        if (low.indexOf(rules[i].pat) !== -1) { hit = rules[i]; break; }
      }
      if (hit) {
        items.push({ title: t(hit.pfx + '_t'), what: t(hit.pfx + '_w', hit.pfx === 'alt_uplink' ? { raw: raw } : hit.args), fix: t(hit.pfx + '_f'), tab: hit.tab, targetId: '', acts: hit.acts });
      } else {
        items.push({ title: t('alt_generic_t'), what: t('alt_generic_w', { raw: raw }), fix: t('alt_generic_f'), tab: 'processes', targetId: '' });
      }
    });
    var ac = ndr.arp_spoof_count || 0;
    if (ac > 0) {
      var arpDet = '';
      (ndr.events || []).forEach(function (ev) { if (!arpDet && ev.type === 'arp_spoof' && ev.detail) arpDet = ev.detail; });
      items.push({
        title: t('alt_ndr_arp_t', { n: ac }),
        what: t('alt_ndr_arp_w', { n: ac, detail: arpDet || '-' }),
        fix: t('alt_ndr_arp_f'),
        tab: 'security',
        targetId: 'ndr-card'
      });
    }
    var dc = ndr.rogue_dhcp_count || 0;
    if (dc > 0) {
      var srvs = (ndr.dhcp_servers && ndr.dhcp_servers.length) ? ndr.dhcp_servers.join(', ') : '-';
      items.push({
        title: t('alt_ndr_dhcp_t', { n: dc }),
        what: t('alt_ndr_dhcp_w', { n: dc, srvs: srvs }),
        fix: t('alt_ndr_dhcp_f'),
        tab: 'security',
        targetId: 'ndr-card'
      });
    }
    return items;
  }

  // The two answers to "your settings did not come back" (i29-cfgbackup)
  function settingsCopy(act) {
    askConfirm(t('alt_restore_' + act), t('alt_restore_f'), t('alt_restore_' + act)).then(function (yes) {
      if (!yes) return;
      callApi('setSettingsCopy', { action: act }).then(function (r) {
        if (!r.ok) { toast(r.error || t('alt_restore_err'), true); return; }
        if (!r.reboot) { toast(t('ok')); return; }
        callApi('rebootSystem').then(function () { toast(t('toast_reboot')); stopPolling(); });
      });
    });
  }

  function renderBanners(d) {
    var rb = d.rollback || {}, rbBan = $('rollback-banner');
    if (rb.armed) { rbBan.hidden = false; $('rb-sec').textContent = String(rb.remaining_sec || 0); }
    else rbBan.hidden = true;
    var hBan = $('health-banner'), hDet = $('health-alerts-detail'), hBtn = $('health-explain-btn');
    var items = buildAlertItems(d);
    if (!items.length) {
      hBan.hidden = true;
      if (hDet) clearEl(hDet);
      return;
    }
    hBan.hidden = false;
    $('health-alerts-txt').textContent = items.map(function (x) { return x.title; }).join(' • ');
    if (hBtn) {
      hBtn.textContent = t(state.alertsExpanded ? 'alt_hide_details' : 'alt_show_details');
      hBtn.setAttribute('aria-expanded', state.alertsExpanded ? 'true' : 'false');
    }
    if (hDet) {
      hDet.hidden = !state.alertsExpanded;
      clearEl(hDet);
      items.forEach(function (it) {
        var card = ce('div', 'alert-item');
        var body = ce('div', 'alert-item-body');
        body.appendChild(ce('div', 'alert-item-title', it.title));
        body.appendChild(ce('div', 'alert-item-what', it.what));
        body.appendChild(ce('div', 'alert-item-fix', t('alt_what_to_do') + ' ' + it.fix));
        var go = ce('button', 'btn btn-sm', t('alt_open_tab', { tab: t('tab_' + it.tab) }));
        go.type = 'button';
        go.addEventListener('click', function () {
          var nav = document.querySelector('.nav-btn[data-tab="' + it.tab + '"]');
          if (nav) nav.click();
          if (it.targetId) {
            setTimeout(function () {
              var tgt = $(it.targetId);
              if (tgt) {
                revealSubpanelFor(tgt);
                tgt.scrollIntoView({ behavior: 'smooth', block: 'center' });
              }
            }, 60);
          }
        });
        card.appendChild(body);
        (it.acts || []).forEach(function (act) {
          var b = ce('button', 'btn btn-sm', t('alt_restore_' + act));
          b.type = 'button';
          b.addEventListener('click', function () { settingsCopy(act); });
          card.appendChild(b);
        });
        if (!it.acts) card.appendChild(go);
        hDet.appendChild(card);
      });
    }
  }

  // Socket names printed on the case: eth1 = LAN0/PoE, eth0_4 = LAN1.
  var PORT_SOCKETS = { eth1: 'LAN0/PoE', eth0_4: 'LAN1', lan0: 'LAN0/PoE', lan1: 'LAN1' };   // stock names, then Linux 6.12's

  // Replaces the Linux names by the socket names, in any text: 'eth1.20' reads 'LAN0/PoE VLAN 20'.
  function socketText(txt) {
    return String(txt == null ? '' : txt).replace(/\b(eth1|eth0_4|lan0|lan1)(?:\.(\d+))?(?![\w.])/g, function (m, name, vid) {
      return PORT_SOCKETS[name] + (vid ? ' VLAN ' + vid : '');
    });
  }

  function fmtLinkSpeed(mb) {
    return mb >= 1000 ? (mb / 1000) + ' Gb/s' : (mb || 0) + ' Mb/s';
  }

  // Cable state of each RJ45 socket. An unused socket is not a fault as long as the other one has a link.
  function renderLink(ports) {
    var box = $('kpi-link'), sub = $('kpi-link-sub');
    if (!box || !sub) return;
    var list = (ports || []).filter(function (p) { return p && p.name; });
    clearEl(box);
    if (!list.length) { box.textContent = '—'; sub.textContent = '—'; return; }
    var anyUp = list.some(function (p) { return p.up; });
    var slow = list.some(function (p) { return p.up && p.speed < 1000; });
    var nowSec = Date.now() / 1000;
    // A drop in the last 24 h turns a working socket orange: the cable or the far port may be failing.
    var recentDrop = function (p) { return (p.flaps || 0) > 0 && p.last_flap > 0 && (nowSec - p.last_flap) < 86400; };
    var flapTxt = [];
    list.forEach(function (p) {
      var cls = p.up ? ((p.speed < 1000 || recentDrop(p)) ? 'badge-warn' : 'badge-ok') : (anyUp ? '' : 'badge-bad');
      var txt = p.up ? fmtLinkSpeed(p.speed) + ' ' + p.duplex : t('link_none');
      var badge = ce('span', 'badge ' + cls, socketText(p.name) + ': ' + txt);
      if (p.flaps != null) badge.title = t('link_flaps_tip', { n: p.flaps });
      box.appendChild(badge);
      if (p.flaps > 0) {
        var when = p.last_flap ? new Date(p.last_flap * 1000).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '-';
        flapTxt.push(t('link_flaps', { sock: socketText(p.name), n: p.flaps, when: when }));
      }
    });
    sub.textContent = t(!anyUp ? 'link_sub_down' : (slow ? 'link_sub_slow' : 'link_sub_ok'));
    var fl = $('kpi-link-flaps');
    if (fl) {
      var counted = list.some(function (p) { return p.flaps != null; });
      fl.textContent = flapTxt.length ? flapTxt.join(' · ') : (counted ? t('link_flaps_none') : '');
      fl.className = 'kpi-sub' + (list.some(recentDrop) ? ' is-warn' : '');
    }
  }

  function renderOverview(d) {
    var th = d.thermal || {}, sys = d.system || {}, ppa = d.ppa || {}, stas = d.stations || [];
    var wifiC = (th.rf24_temp_c != null && th.rf5_temp_c != null)
      ? Math.max(th.rf24_temp_c, th.rf5_temp_c)
      : (th.rf5_temp_c != null ? th.rf5_temp_c : th.rf24_temp_c);
    var sameChipRf = (th.rf24_temp_c != null && th.rf5_temp_c != null && th.rf24_temp_c === th.rf5_temp_c);
    if (th.soc_temp_c != null && wifiC != null) {
      $('kpi-temp').textContent = wifiC + '° / ' + th.soc_temp_c + '°C';
    } else {
      $('kpi-temp').textContent = (th.temp_c != null ? th.temp_c + ' °C' : 'N/A');
    }
    var guardStr = t(th.guard_running ? 'guard_active' : 'guard_stopped', { limit: th.low_c || 105, high: th.high_c || 110 });
    var parts = [];
    if (th.rf24_temp_c != null || th.rf5_temp_c != null) {
      if (sameChipRf && th.soc_temp_c != null) {
        parts.push(t('kpi_wifi_cpu_sub', { wifi: wifiC, cpu: th.soc_temp_c }));
      } else {
        parts.push(t('kpi_rf_sub', {
          t24: th.rf24_temp_c != null ? th.rf24_temp_c : '-',
          t5: th.rf5_temp_c != null ? th.rf5_temp_c : '-'
        }));
        if (th.soc_temp_c != null) parts.push(t('kpi_cpu_temp_sub', { cpu: th.soc_temp_c }));
      }
    } else if (th.soc_temp_c != null) {
      parts.push(t('kpi_cpu_temp_sub', { cpu: th.soc_temp_c }));
    }
    $('kpi-temp-sub').textContent = parts.length ? (parts.join(' · ') + ' · ' + guardStr) : guardStr;
    $('kpi-cpu').textContent = (sys.cpu_pct != null ? sys.cpu_pct + '%' : '—');
    var cpuPrefix = sys.cpu_freq_mhz ? (sys.cpu_freq_mhz + ' MHz ' + (sys.cpu_governor || '') + ' · ') : '';
    $('kpi-cpu-sub').textContent = cpuPrefix + t('load_cpus', { load: sys.load || '-', cpus: sys.cpus || 3 });
    $('kpi-cpu-sub').title = cap('ppa') ? t('load_tip') : '';

    var memTot = sys.mem_total_kb || 1, memAvl = sys.mem_avail_kb || 0;
    var memPct = Math.round(((memTot - memAvl) / memTot) * 100);
    $('kpi-ram').textContent = (memAvl / 1024).toFixed(1) + ' MiB';
    $('bar-ram').style.width = Math.min(100, memPct) + '%';
    $('kpi-ram-sub').textContent = t('ram_total', { tot: (memTot / 1024).toFixed(1), pct: memPct });

    var ovAvl = sys.overlay_avl_kb || 0, ovPct = parseInt(sys.overlay_pct || '0', 10) || 0;
    $('kpi-ov').textContent = ovAvl + ' KiB';
    $('bar-ov').style.width = Math.min(100, ovPct) + '%';
    $('kpi-ov-sub').textContent = (sys.overlay_use_kb || 0) + ' / ' + (sys.overlay_tot_kb || 0) + ' KiB (' + (sys.overlay_pct || '0%') + ')';

    var c5 = 0, c2 = 0;
    stas.forEach(function (s) { if (s.band === '5 GHz') c5++; else c2++; });
    $('kpi-sta').textContent = String(stas.length);
    $('nav-client-cnt').textContent = String(stas.length);
    $('kpi-sta-sub').textContent = t('sta_bands', { c5: c5, c2: c2 });

    var hwPct = (ppa.bridge_hw_pct != null) ? ppa.bridge_hw_pct : ppa.hw_ratio_pct;
    var ppaRatio = (hwPct != null) ? (' • ' + hwPct + '% HW') : '';
    $('kpi-ppa').textContent = ((ppa.lan_enabled && ppa.wan_enabled) ? t('ppa_full') : t('ppa_partial')) + ppaRatio;
    var hwFlows = (ppa.bridge_hw != null) ? ((ppa.bridge_hw || 0) + (ppa.route_hw || 0)) : null;
    $('kpi-ppa-sub').textContent = hwFlows != null
      ? t('ppa_live', { hw: hwFlows, mpe: (ppa.mpe_ipv4 || 0) + (ppa.mpe_ipv6 || 0), max: ppa.lan_max || 0, col: (ppa.lan_collisions || 0) + (ppa.wan_collisions || 0) })
      : t('ppa_entries', { lan: ppa.lan_max || 0, wan: ppa.wan_max || 0, col: (ppa.lan_collisions || 0) + (ppa.wan_collisions || 0) });

    renderLink(d.ports);

    var ethLabel = (d.netdev && d.netdev.eth1 && d.netdev.eth1.hw_rmon) ? 'LAN0/PoE (HW)' : 'LAN0/PoE';
    drawSpark('chart-tp', 'leg-tp', [
      { label: ethLabel, color: '#006fff', data: state.hist.eth1 },
      { label: '5 GHz', color: '#10b981', data: state.hist.w5g },
      { label: '2.4 GHz', color: '#f59e0b', data: state.hist.w24g }
    ], 1, 'Mbps', 'tip-tp');
    drawSpark('chart-tc', 'leg-tc', [
      { label: t('lbl_temp'), color: '#f43f5e', data: state.hist.temp },
      { label: t('lbl_cpu'), color: '#6366f1', data: state.hist.cpu }
    ], 100, '', 'tip-tc');
    if ($('chart-ping')) {
      drawSpark('chart-ping', 'leg-ping', [
        { label: t('lbl_gw_rtt'), color: '#10b981', data: state.hist.gw_ms },
        { label: t('lbl_wan_rtt'), color: '#006fff', data: state.hist.wan_ms }
      ], 10, 'ms', 'tip-ping');
    }

    var pl = $('ports-list'); clearEl(pl);
    (d.ports || []).forEach(function (p) {
      var row = ce('div', 'port-item');
      row.appendChild(ce('span', 'mono', socketText(p.name) + ' (' + p.name + ')'));
      var rw = ce('div', 'row-gap');
      rw.appendChild(ce('span', 'badge ' + (p.up ? 'badge-ok' : ''), p.up ? ('UP ' + fmtLinkSpeed(p.speed) + ' ' + p.duplex) : 'DOWN'));
      var ndp = d.netdev && d.netdev[p.name];
      if (ndp && ndp.hw_rmon) {
        var fcs = ndp.rx_fcs_err || 0, rxd = ndp.rx_drops || 0, txd = ndp.tx_drops || 0;
        var rCls = fcs > 0 ? 'badge-bad' : ((rxd > 0 || txd > 0) ? 'badge-warn' : 'badge-ok');
        rw.appendChild(ce('span', 'badge ' + rCls, t('rmon_lbl', { fcs: fcs, rxd: rxd, txd: txd })));
      }
      row.appendChild(rw);
      pl.appendChild(row);
    });

    var leds = d.leds || {};
    var whiteTrig = leds.green_trigger || 'none';
    $('led-state').textContent = (leds.green_brightness > 0 || whiteTrig !== 'none')
      ? t(whiteTrig === 'timer' ? 'led_white_blink' : 'led_white_on')
      : t(leds.red_brightness > 0 ? 'led_blue_on' : 'led_off_state');
    var lr = d.last_reset || {};
    var lrTxt = lr.reason === 'watchdog' ? ' · reset: watchdog' : (lr.reason === 'normal' ? ' · reset: normal' : '');
    if (lr.boot_mode && lr.boot_mode !== 'main') lrTxt += ' (' + lr.boot_mode + (lr.boot_why ? '/' + lr.boot_why : '') + ')';
    $('uptime-line').textContent = t('uptime_line', { up: fmtDur(sys.uptime_sec), load: sys.load || '-' }) + lrTxt;

    var svcs = sys.services || {}, sb = $('svc-badges'); clearEl(sb);
    [
      ['dropbear', 'svc_dropbear', true], ['uhttpd', 'svc_uhttpd', true], ['rpcd', 'svc_rpcd', true],
      ['steerd', 'svc_steerd', true], ['thermal', 'svc_thermal', true], ['watchdog', 'svc_watchdog', true],
      ['tenda_ui', 'svc_tenda_ui', false], ['ucloud', 'svc_ucloud', false]
    ].filter(function (it) {
      if (it[0] === 'steerd' && !cap('ppa') && d.steering && !d.steering.enable) return false;   // off by choice, not a fault
      return cap('ppa') || (it[0] !== 'tenda_ui' && it[0] !== 'ucloud');
    }).forEach(function (it) {
      var val = !!svcs[it[0]], ok = it[2] ? val : !val;
      sb.appendChild(ce('span', 'badge ' + (ok ? 'badge-ok' : 'badge-warn'), t(it[1]) + ': ' + (val ? 'ON' : 'OFF')));
    });
    var ds = state.daemonStats;
    var dsUp = !!ds || state.useC;
    var dsTxt = t('svc_i29prod') + ': ' + (ds ? ('ON v' + (ds.version || '?') + ' • ' + (ds.rss_kb || 0) + ' KiB') : (state.useC ? 'ON' : 'OFF'));
    sb.appendChild(ce('span', 'badge ' + (dsUp ? 'badge-ok' : 'badge-warn'), dsTxt));
    var dmOv = d.device_mode;
    if (dmOv) {
      sb.appendChild(ce('span', 'badge badge-ok', dmOv.mode === 'router' ? t('dm_badge_rt') : t('dm_badge_ap')));
    }

    var tt = $('top-talkers');
    if (tt) {
      clearEl(tt);
      var names = getSavedNames();
      var top = stas.slice().sort(function (a, b) {
        var ra = a._rate ? a._rate.total : 0, rb = b._rate ? b._rate.total : 0;
        if (rb !== ra) return rb - ra;
        return ((b.rx_bytes || 0) + (b.tx_bytes || 0)) - ((a.rx_bytes || 0) + (a.tx_bytes || 0));
      }).slice(0, 3);
      if (!top.length) {
        tt.appendChild(ce('span', 'muted', t('no_active_traffic')));
      } else {
        top.forEach(function (s) {
          var host = fmtClientHost(s.hostname);
          var disp = names[s.mac] || host || s.mac;
          var totM = s._rate ? s._rate.total : 0;
          var lbl = disp + ' • ' + (totM > 0 ? fmtRate(totM) : fmtBytes((s.rx_bytes || 0) + (s.tx_bytes || 0))) + ' (' + (s.band === '5 GHz' ? '5G' : '2.4G') + ')';
          var b = ce('button', 'badge ' + (totM >= 0.5 ? 'badge-ok' : ''), lbl);
          b.type = 'button';
          b.addEventListener('click', function () {
            state.search = disp;
            if ($('cli-search')) $('cli-search').value = disp;
            if (state.lastData) renderClients(state.lastData);
            var nb = document.querySelector('.nav-btn[data-tab="clients"]');
            if (nb) nb.click();
          });
          tt.appendChild(b);
        });
      }
    }

    var pb = $('ping-badges');
    if (pb) {
      clearEl(pb);
      var pg = d.ping || {};
      var addPing = function (lbl, ok, rtt, jit, loss) {
        var cls = (!ok || loss >= 100) ? 'badge-bad' : ((loss > 0 || rtt >= 80) ? 'badge-warn' : 'badge-ok');
        var txt = lbl + ': ' + (ok ? (rtt + ' ms (jit ' + jit + ' ms, ' + loss + '%)') : (loss + '% loss'));
        pb.appendChild(ce('span', 'badge ' + cls, txt));
      };
      if (pg.gw_ip || pg.gw_ok != null) addPing('GW ' + (pg.gw_ip || ''), pg.gw_ok, pg.gw_rtt_ms || 0, pg.gw_jitter_ms || 0, pg.gw_loss_pct != null ? pg.gw_loss_pct : 100);
      if (pg.wan_target || pg.wan_ok != null) addPing('WAN ' + (pg.wan_target || '1.1.1.1'), pg.wan_ok, pg.wan_rtt_ms || 0, pg.wan_jitter_ms || 0, pg.wan_loss_pct != null ? pg.wan_loss_pct : 100);
      if (!pb.children.length) pb.appendChild(ce('span', 'muted', '-'));
    }

    // iperf3 is an optional package (flash space): hide its card when the router reports it absent.
    var ibCard = $('iperf-btn') && $('iperf-btn').closest('article');
    if (ibCard) ibCard.hidden = (d.iperf3_available === false);
    var ib = $('iperf-state');
    if (ib) { ib.textContent = d.iperf3_running ? t('listening_5201') : t('idle'); ib.className = 'badge ' + (d.iperf3_running ? 'badge-ok' : ''); }
    var ic = $('iperf-cmd');
    if (ic) ic.textContent = 'iperf3 -c ' + (location.hostname || '192.168.1.1') + ' -P 4';
    renderTopologySvg(d);
    renderTalkers(d);
    renderLiveEvents(d);
  }

  function renderTalkers(d) {
    var svg = $('talkers-svg'), leg = $('talkers-leg');
    if (!svg || !leg || !d) return;
    clearEl(svg); clearEl(leg);
    var stas = (d.stations || []).slice(), names = getSavedNames();
    if (!stas.length) {
      leg.appendChild(ce('span', 'muted', t('no_active_traffic')));
      return;
    }
    var sumRate = 0, sumAir = 0;
    stas.forEach(function (s) {
      sumRate += (s._rate && s._rate.total) ? s._rate.total : 0;
      sumAir += s.airtime_pct || 0;
    });
    var mode = sumRate >= 0.05 ? 'rate' : (sumAir > 0 ? 'air' : 'bytes');
    var metric = function (s) {
      if (mode === 'rate') return (s._rate && s._rate.total) ? s._rate.total : 0;
      if (mode === 'air') return s.airtime_pct || 0;
      return (s.rx_bytes || 0) + (s.tx_bytes || 0);
    };
    var ranked = stas.sort(function (a, b) { return metric(b) - metric(a); }).slice(0, 5);
    var tot = 0;
    ranked.forEach(function (s) { tot += metric(s); });
    if (!(tot > 0)) tot = 1;
    var COLS = ['#006fff', '#10b981', '#6366f1', '#f59e0b', '#f43f5e'];
    var ns = 'http://www.w3.org/2000/svg', W = 420, H = 22, x = 0;
    ranked.forEach(function (s, idx) {
      var val = metric(s), w = (val / tot) * W;
      if (idx === ranked.length - 1) w = Math.max(0, W - x);
      if (w > 0.5) {
        var r = document.createElementNS(ns, 'rect');
        r.setAttribute('x', x.toFixed(1)); r.setAttribute('y', '0');
        r.setAttribute('width', w.toFixed(1)); r.setAttribute('height', String(H));
        r.setAttribute('fill', COLS[idx % COLS.length]);
        svg.appendChild(r);
        x += w;
      }
      var disp = names[s.mac] || fmtClientHost(s.hostname) || s.mac;
      var pct = Math.round((val * 100) / tot);
      var stat = mode === 'rate' ? fmtRate(val) : (mode === 'air' ? (val + '% air') : fmtBytes(val));
      var it = ce('span', 'leg-item');
      var sw = ce('i', 'leg-sw'); sw.style.background = COLS[idx % COLS.length];
      it.appendChild(sw);
      it.appendChild(document.createTextNode(disp + ': '));
      it.appendChild(ce('strong', '', pct + '% (' + stat + ')'));
      leg.appendChild(it);
    });
  }

  function renderLiveEvents(d) {
    var tb = $('live-ev-tbody'); if (!tb || !d) return;
    clearEl(tb);
    var evs = d.live_events || [];
    if (!evs.length) {
      var tr0 = ce('tr'), td0 = ce('td', 'muted', t('live_ev_none')); td0.colSpan = 3; tr0.appendChild(td0); tb.appendChild(tr0);
      return;
    }
    var names = getSavedNames(), staMap = {};
    (d.stations || []).forEach(function (s) { staMap[String(s.mac || '').toLowerCase()] = fmtClientHost(s.hostname); });
    var kindMap = { sta_join: 'ev_sta_join', sta_leave: 'ev_sta_leave', band_move: 'ev_band_move', dhcp_srv: 'ev_dhcp_srv', arp_new: 'ev_arp_new', gw_flap: 'ev_gw_flap', link_down: 'ev_link_down', link_up: 'ev_link_up' };
    evs.slice(0, 15).forEach(function (ev) {
      var tr = ce('tr');
      var dt = ev.ts ? new Date(ev.ts * 1000).toLocaleTimeString() : '-';
      var tdT = ce('td', 'mono', dt); tdT.dataset.label = t('th_time');
      var tdK = ce('td'); tdK.dataset.label = t('th_event');
      var cls = ev.severity === 'critical' ? 'badge-bad' : (ev.severity === 'warn' ? 'badge-warn' : 'badge-neutral');
      tdK.appendChild(ce('span', 'badge ' + cls, kindMap[ev.kind] ? t(kindMap[ev.kind]) : (ev.kind || 'info')));
      var det = socketText(ev.detail || '-');
      det = det.replace(/([0-9a-f]{2}(?::[0-9a-f]{2}){5})/gi, function (m) {
        var low = m.toLowerCase(), nick = names[low] || staMap[low];
        return nick ? (nick + ' (' + low + ')') : m;
      });
      var tdD = ce('td', 'mono', det); tdD.dataset.label = t('th_detail');
      tr.appendChild(tdT); tr.appendChild(tdK); tr.appendChild(tdD);
      tb.appendChild(tr);
    });
  }

  function exportTelemetryCsv() {
    var h = state.hist || {};
    var rows = ['timestamp,eth1_mbps,wifi5g_mbps,wifi24g_mbps,temp_c,cpu_pct,gw_ms,wan_ms'];
    var n = (h.ts || []).length;
    for (var i = 0; i < n; i++) {
      // state.hist.ts already holds milliseconds (hydrateHistory stores ts*1000, pushHistory Date.now())
      var iso = h.ts[i] ? new Date(h.ts[i]).toISOString() : '';
      rows.push([iso, h.eth1[i] || 0, h.w5g[i] || 0, h.w24g[i] || 0, h.temp[i] || 0, h.cpu[i] || 0, h.gw_ms[i] || 0, h.wan_ms[i] || 0].join(','));
    }
    var blob = new Blob([rows.join('\n') + '\n'], { type: 'text/csv;charset=utf-8' });
    var url = URL.createObjectURL(blob), a = document.createElement('a');
    a.href = url; a.download = 'i29pro-telemetry-' + new Date().toISOString().slice(0, 10) + '.csv';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    toast(t('toast_csv_ok', { n: n }));
  }

  function renderTopologySvg(d) {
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

    // Gateway / WAN Hub (clickable -> network tab, uses .topo-hub so client pills stay first .topo-clickable)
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

    // Center i29 Pro AP Disc Hub (UniFi-inspired)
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

    // Radio Hub nodes (clickable -> wifi tab)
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

  function calcRfHealth(s, nowMs) {
    var r = s.tx_retries || 0, prev = state.prevRetries[s.mac], rate = prev ? (prev.rate || 0) : 0;
    if (prev && nowMs - prev.ts >= 1000) {
      rate = Number((Math.max(0, r - prev.r) * 1000 / (nowMs - prev.ts)).toFixed(1));
      state.prevRetries[s.mac] = { ts: nowMs, r: r, rate: rate };
    } else if (!prev) {
      state.prevRetries[s.mac] = { ts: nowMs, r: r, rate: 0 };
    }
    var score = 100, sig = s.signal != null ? s.signal : -99, snr = s.snr_db || 0;
    if (sig < -78) score -= 35; else if (sig < -72) score -= 20; else if (sig < -65) score -= 8;
    if (snr > 0 && snr < 15) score -= 25; else if (snr > 0 && snr < 22) score -= 10;
    if (rate > 15) score -= 25; else if (rate > 5) score -= 12;
    if ((s.tx_failed || 0) > 0) score -= 10;
    score = Math.max(0, Math.min(100, score));
    var cls = score >= 80 ? 'badge-ok' : (score >= 55 ? 'badge-warn' : 'badge-bad');
    return { score: score, retryRate: rate, cls: cls };
  }

  function renderClients(d) {
    var names = getSavedNames(), q = state.search.toLowerCase(), list = (d.stations || []).slice();
    var nowMs = Date.now(), weakList = [];
    (d.stations || []).forEach(function (s) {
      var rf = calcRfHealth(s, nowMs);
      s._rf = rf;
      if (rf.score < 55) weakList.push({ s: s, rf: rf });
    });
    var adv = $('cli-rf-alerts');
    if (adv) {
      clearEl(adv);
      if (weakList.length) {
        adv.hidden = false;
        var summary = weakList.slice(0, 3).map(function (w) {
          var nm = names[w.s.mac] || fmtClientHost(w.s.hostname) || w.s.mac;
          return t('rf_adv_item', {
            name: nm,
            score: w.rf.score,
            sig: w.s.signal != null ? w.s.signal : -99,
            snr: w.s.snr_db || 0,
            rate: w.rf.retryRate
          });
        }).join(' • ');
        var stack = ce('div', 'banner-stack');
        stack.appendChild(ce('span', '', t('rf_adv_title', { n: weakList.length }) + ' ' + summary));
        stack.appendChild(ce('div', 'banner-sub', t('rf_adv_explain')));
        adv.appendChild(stack);
        var ab = ce('button', 'btn btn-sm', t(state.weakOnly ? 'rf_adv_clear_btn' : 'rf_adv_filter_btn'));
        ab.type = 'button';
        ab.addEventListener('click', function () {
          state.weakOnly = !state.weakOnly;
          if (state.weakOnly) {
            state.sortCol = 'rf_score'; state.sortDir = 1;
            document.querySelectorAll('.sort-btn').forEach(function (x) {
              x.setAttribute('aria-sort', x.dataset.sort === 'rf_score' ? 'ascending' : 'none');
            });
          }
          if (state.lastData) renderClients(state.lastData);
        });
        adv.appendChild(ab);
      } else {
        adv.hidden = true;
      }
    }
    if ($('cli-weak-btn')) $('cli-weak-btn').classList.toggle('is-active', state.weakOnly);
    list = list.filter(function (s) {
      if (state.band !== 'all' && s.band !== state.band) return false;
      if (state.weakOnly && (!s._rf || s._rf.score >= 55)) return false;
      if (!q) return true;
      var nick = names[s.mac] || '', ven = lookupVendor(s.mac), hostFmt = fmtClientHost(s.hostname);
      return [nick, s.hostname, hostFmt, s.ip, s.ipv6, s.mac, s.ssid, ven].join(' ').toLowerCase().indexOf(q) !== -1;
    });
    list.sort(function (a, b) {
      var k = state.sortCol, va, vb;
      if (k === 'rf_score') return (((a._rf ? a._rf.score : 0) - (b._rf ? b._rf.score : 0)) * state.sortDir);
      if (k === 'live_mbps') return (((a._rate ? a._rate.total : 0) - (b._rate ? b._rate.total : 0)) * state.sortDir);
      if (k === 'name') {
        va = (names[a.mac] || fmtClientHost(a.hostname) || a.mac).toLowerCase();
        vb = (names[b.mac] || fmtClientHost(b.hostname) || b.mac).toLowerCase();
        return va < vb ? -state.sortDir : (va > vb ? state.sortDir : 0);
      }
      if (k === 'traffic') return (((a.rx_bytes || 0) + (a.tx_bytes || 0)) - ((b.rx_bytes || 0) + (b.tx_bytes || 0))) * state.sortDir;
      if (k === 'ip' || k === 'band') return String(a[k] || '').localeCompare(String(b[k] || '')) * state.sortDir;
      return ((a[k] || 0) - (b[k] || 0)) * state.sortDir;
    });

    var knownList = d.known_macs || [], knownSet = {};
    knownList.forEach(function (m) { knownSet[String(m).toLowerCase()] = true; });
    var pausedList = d.paused_macs || [], pausedSet = {};
    pausedList.forEach(function (m) { pausedSet[String(m).toLowerCase()] = true; });
    if ($('paused-bar')) {
      $('paused-bar').hidden = (pausedList.length === 0);
      if ($('paused-status')) $('paused-status').textContent = t('paused_bar_txt', { n: pausedList.length });
    }
    if ($('ids-status')) {
      $('ids-status').textContent = knownList.length ? t('ids_on_cnt', { n: knownList.length }) : t('ids_off_lbl');
    }

    $('cli-count').textContent = t('clients_shown', { shown: list.length, total: (d.stations || []).length });
    var tb = $('cli-tbody'); clearEl(tb);
    if (!list.length) {
      var tr = ce('tr'), td = ce('td', 'muted', t('no_clients'));
      td.colSpan = 8; tr.appendChild(td); tb.appendChild(tr); return;
    }

    list.forEach(function (s) {
      var tr = ce('tr');
      var nick = names[s.mac] || '', hostFmt = fmtClientHost(s.hostname);
      var disp = nick || hostFmt || s.mac, ven = lookupVendor(s.mac);
      var isUnknown = knownList.length > 0 && !knownSet[String(s.mac || '').toLowerCase()];

      var tdName = ce('td'); tdName.dataset.label = t('th_client');
      var nb = ce('button', 'name-btn', disp); nb.type = 'button'; nb.title = t('rename_title_tip');
      nb.addEventListener('click', function () { openRename(s.mac, disp); });
      tdName.appendChild(nb);
      if (isUnknown) tdName.appendChild(ce('span', 'badge badge-warn', t('ids_unknown_badge')));
      if (pausedSet[String(s.mac || '').toLowerCase()]) tdName.appendChild(ce('span', 'badge badge-bad', t('paused_badge')));
      var subParts = [];
      if (nick && hostFmt) subParts.push(hostFmt);
      subParts.push(s.mac + (ven ? ' • ' + ven : ''));
      tdName.appendChild(ce('div', 'muted mono', subParts.join(' • ')));

      var tdBand = ce('td'); tdBand.dataset.label = t('th_band_ssid');
      tdBand.appendChild(ce('span', 'badge badge-neutral', s.band || '-'));
      tdBand.appendChild(ce('div', 'muted', s.ssid || '-'));

      var tdIp = ce('td'); tdIp.dataset.label = t('th_ip');
      tdIp.appendChild(ce('div', 'mono', s.ip || '-'));
      if (s.ipv6 && s.ipv6 !== '-') tdIp.appendChild(ce('div', 'muted mono', s.ipv6));
      var sig = s.signal != null ? s.signal : -99;
      var sigCls = sig >= -65 ? 'badge-ok' : (sig >= -78 ? 'badge-warn' : 'badge-bad');
      var tdSig = ce('td'); tdSig.dataset.label = t('th_signal');
      tdSig.appendChild(ce('span', 'badge ' + sigCls, sig + ' dBm'));
      var rf = s._rf || calcRfHealth(s, nowMs);
      tdSig.appendChild(ce('span', 'badge ' + rf.cls, t('rf_score_lbl', { s: rf.score })));
      if (s.snr_db > 0) tdSig.appendChild(ce('div', 'muted', 'SNR: ' + s.snr_db + ' dB'));

      var tdRate = ce('td'); tdRate.dataset.label = t('th_rate_ret');
      var rateTxt = (s.tx_mbps > 0 && s.rx_mbps > 0) ? (s.tx_mbps + ' / ' + s.rx_mbps + ' Mbps') : (s.tx_bitrate || '-');
      tdRate.appendChild(ce('div', 'mono', rateTxt));
      var retTxt = [staRetries(s), s.airtime_pct > 0 ? t('airtime_short', { p: s.airtime_pct }) : ''].filter(Boolean).join(' • ');
      if (retTxt) tdRate.appendChild(ce('div', 'muted', retTxt));

      var tdTraf = ce('td'); tdTraf.dataset.label = t('th_traffic');
      tdTraf.appendChild(ce('div', 'mono', staTraffic(s)));
      var rt = s._rate || { rx: 0, tx: 0, total: 0 };
      if (rt.total > 0) tdTraf.appendChild(ce('span', 'badge badge-neutral', staRate(s)));
      else tdTraf.appendChild(ce('div', 'muted mono', staRate(s)));
      var tdDur = ce('td', '', fmtDur(s.connected_sec)); tdDur.dataset.label = t('th_connected');

      var tdAct = ce('td'); tdAct.dataset.label = t('th_action');
      var aw = ce('div', 'row-gap');
      var det = ce('button', 'btn btn-sm', t('cd_details_btn')); det.type = 'button';
      det.addEventListener('click', function () { openClientDetail(s, isUnknown); });
      var wol = ce('button', 'btn btn-sm', t('btn_wol')); wol.type = 'button';
      wol.addEventListener('click', function () {
        callApi('sendWol', { mac: s.mac }).then(function (r) {
          toast(r.ok ? t('toast_wol_ok', { mac: s.mac }) : t('toast_wol_err', { err: r.error || 'err' }), !r.ok);
        });
      });
      var kick = ce('button', 'btn btn-sm', t('btn_reconnect')); kick.type = 'button';
      kick.addEventListener('click', function () {
        askConfirm(t('dlg_kick_t'), t('dlg_kick_b', { disp: disp, mac: s.mac, ifname: s.ifname }), t('btn_reconnect'))
          .then(function (yes) {
            if (!yes) return;
            callApi('kickStation', { ifname: s.ifname, mac: s.mac }).then(function (r) {
              toast(r.ok ? t('toast_kick_ok', { mac: s.mac }) : t('toast_kick_err', { err: r.output || 'err' }), !r.ok);
              refreshAll(false);
            });
          });
      });
      aw.appendChild(det); aw.appendChild(wol); aw.appendChild(kick);
      if (isUnknown) {
        var apBtn = ce('button', 'btn btn-sm btn-primary', t('ids_approve_one')); apBtn.type = 'button';
        apBtn.addEventListener('click', function () {
          callApi('manageKnownMacs', { action: 'add', mac: s.mac }).then(function (r) {
            toast(r.ok ? t('toast_ids_ok') : (r.error || t('failed')), !r.ok);
            refreshAll(true);
          });
        });
        aw.appendChild(apBtn);
      }
      tdAct.appendChild(aw);

      [tdName, tdBand, tdIp, tdSig, tdRate, tdTraf, tdDur, tdAct].forEach(function (c) { tr.appendChild(c); });
      tb.appendChild(tr);
    });
  }

  function openClientDetail(s, isUnknown) {
    var dlg = $('client-dialog'); if (!dlg || !s) return;
    dlg.dataset.mac = s.mac;
    var names = getSavedNames(), ven = lookupVendor(s.mac);
    var hostFmt = fmtClientHost(s.hostname);
    var disp = names[s.mac] || hostFmt || s.mac;
    var rf = s._rf || calcRfHealth(s, Date.now()), rt = s._rate || { rx: 0, tx: 0 };
    var knownList = (state.lastData && state.lastData.known_macs) || [];
    $('cd-title').textContent = disp;
    $('cd-sub').textContent = s.mac + (ven ? ' • ' + ven : '') + (hostFmt && hostFmt !== disp ? ' (' + hostFmt + ')' : '');
    var grid = $('cd-grid'); clearEl(grid);
    var rows = [
      [t('th_hostname'), hostFmt || '-'],
      [t('th_band_ssid'), (s.band || '-') + ' • ' + (s.ssid || '-') + ' (' + (s.ifname || '-') + ')'],
      [t('th_ip'), s.ip || '-'],
      [t('th_ipv6'), (s.ipv6 && s.ipv6 !== '-') ? s.ipv6 : '-'],
      [t('cd_noise_lbl'), (s.signal != null ? s.signal : -99) + ' dBm • RF ' + rf.score + '/100' + (s.snr_db > 0 ? ' • SNR ' + s.snr_db + ' dB' : '')],
      [t('cd_phy_lbl'), (s.tx_mbps > 0 && s.rx_mbps > 0) ? (s.tx_mbps + ' / ' + s.rx_mbps + ' Mbps') : (s.tx_bitrate || '-')],
      s.tx_retries == null ? null : [t('cd_retries_lbl'), s.tx_retries + ' / ' + (s.tx_failed || 0) + (s.airtime_pct > 0 ? ' (' + s.airtime_pct + '% air)' : '')],
      [t('cd_traffic_lbl'), staTraffic(s) + ' (' + staRate(s) + ')'],
      [t('th_connected'), fmtDur(s.connected_sec)],
      [t('cd_ids_lbl'), knownList.length ? t(isUnknown ? 'cd_ids_unknown' : 'cd_ids_known') : 'OFF']
    ];
    rows.filter(Boolean).forEach(function (rw) {
      var box = ce('div');
      box.appendChild(ce('div', 'detail-lbl', rw[0]));
      box.appendChild(ce('div', 'mono', rw[1]));
      grid.appendChild(box);
    });
    var acts = $('cd-actions'); clearEl(acts);
    var bRen = ce('button', 'btn btn-sm', t('cd_rename_btn')); bRen.type = 'button';
    bRen.addEventListener('click', function () { dlg.close(); openRename(s.mac, disp); });
    var bWt = ce('button', 'btn btn-sm btn-primary', t('walk_test_btn')); bWt.type = 'button';
    bWt.addEventListener('click', function () {
      dlg.close(); state.wtMac = s.mac;
      if ($('wt-open-btn')) $('wt-open-btn').click();
    });
    var bBlk = ce('button', 'btn btn-sm', t('cd_block_btn')); bBlk.type = 'button';
    bBlk.addEventListener('click', function () {
      dlg.close();
      var sec = s.ifname === 'wlan2.2' ? 'radio1_1' : (s.ifname === 'wlan0.2' ? 'radio0_1' : (s.ifname && s.ifname.indexOf('wlan2') === 0 ? 'radio1_0' : 'radio0_0'));
      if ($('macf-sec')) $('macf-sec').value = sec;
      hydrateMacFilterForm(state.lastData, true);
      if ($('macf-mode')) $('macf-mode').value = 'deny';
      var ta = $('macf-macs');
      if (ta && ta.value.toLowerCase().indexOf(s.mac.toLowerCase()) === -1) {
        ta.value = (ta.value.trim() ? ta.value.trim() + '\n' : '') + s.mac.toLowerCase();
      }
      var wb = document.querySelector('.nav-btn[data-tab="wifi"]'); if (wb) wb.click();
      if ($('macf-form')) $('macf-form').scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
    var bKick = ce('button', 'btn btn-sm btn-danger', t('btn_reconnect')); bKick.type = 'button';
    bKick.addEventListener('click', function () {
      dlg.close();
      askConfirm(t('dlg_kick_t'), t('dlg_kick_b', { disp: disp, mac: s.mac, ifname: s.ifname }), t('btn_reconnect')).then(function (yes) {
        if (!yes) return;
        callApi('kickStation', { ifname: s.ifname, mac: s.mac }).then(function (r) {
          toast(r.ok ? t('toast_kick_ok', { mac: s.mac }) : t('toast_kick_err', { err: r.output || 'err' }), !r.ok);
          refreshAll(false);
        });
      });
    });
    acts.appendChild(bRen); acts.appendChild(bWt);
    var hwBox = $('cd-hw-box');
    if (hwBox) {
      hwBox.dataset.mac = s.mac;
      clearEl(hwBox);
      hwBox.appendChild(ce('div', 'muted', t('cd_hw_loading')));
      callApi('getStaDetails', { ifname: s.ifname, mac: s.mac }).then(function (det) {
        if (!hwBox || hwBox.dataset.mac !== s.mac) return;
        clearEl(hwBox);
        if (!det || !det.ok) {
          hwBox.appendChild(ce('div', 'muted', t('cd_hw_unavail')));
          return;
        }
        var g = ce('div', 'detail-grid');
        [
          [t('cd_hw_phy'), det.phy_mode || '-'],
          [t('cd_hw_nss'), (det.nss || 1) + 'x' + (det.nss || 1) + ' • ' + (det.cbw_mhz || 20) + ' MHz'],
          [cap('he160') ? t('cd_hw_160') : '', t(det.he_160_capable ? 'yes' : 'no') + (det.he_widths ? ' (' + det.he_widths + ')' : '')],
          [t('cd_hw_auth'), det.key_mgmt || '-'],
          [t('cd_hw_rates'), (det.dl_rate_mbps || 0) + ' / ' + (det.ul_rate_mbps || 0) + ' Mbps'],
          [t('cd_hw_retrans'), (det.retrans_count || 0) + ' / ' + (det.failed_retrans || 0)]
        ].filter(function (rw) { return rw[0]; }).forEach(function (rw) {
          var box = ce('div');
          box.appendChild(ce('div', 'detail-lbl', rw[0]));
          box.appendChild(ce('div', 'mono', rw[1]));
          g.appendChild(box);
        });
        hwBox.appendChild(g);
      }).catch(function () {
        if (!hwBox || hwBox.dataset.mac !== s.mac) return;
        clearEl(hwBox);
        hwBox.appendChild(ce('div', 'muted', t('cd_hw_unavail')));
      });
    }
    if (s.ifname === 'wlan2.1' || s.ifname === 'wlan0.1') {
      var targetIf = (s.ifname === 'wlan2.1') ? 'wlan0.1' : 'wlan2.1';
      var targetBand = (targetIf === 'wlan2.1') ? '5 GHz' : '2.4 GHz';
      var bSteer = ce('button', 'btn btn-sm', t(targetIf === 'wlan2.1' ? 'cd_steer_5' : 'cd_steer_24'));
      bSteer.type = 'button';
      bSteer.addEventListener('click', function () {
        dlg.close();
        askConfirm(t('dlg_steer_t'), t('dlg_steer_b', { disp: disp, mac: s.mac, band: targetBand, ifname: targetIf }), t('apply')).then(function (yes) {
          if (!yes) return;
          callApi('steerStation', { ifname: s.ifname, mac: s.mac, target_ifname: targetIf, disassoc_imminent: true }).then(function (r) {
            toast(r.ok ? t('toast_steer_ok', { ch: r.target_channel || '?', bssid: r.target_bssid || '' }) : t('toast_steer_err', { err: r.error || r.output || 'err' }), !r.ok);
            if (r.ok) refreshAll(true);
          });
        });
      });
      acts.appendChild(bSteer);
    }
    if (isUnknown) {
      var bApr = ce('button', 'btn btn-sm btn-primary', t('ids_approve_one')); bApr.type = 'button';
      bApr.addEventListener('click', function () {
        dlg.close();
        callApi('manageKnownMacs', { action: 'add', mac: s.mac }).then(function (r) {
          toast(r.ok ? t('toast_ids_ok') : (r.error || t('failed')), !r.ok);
          refreshAll(true);
        });
      });
      acts.appendChild(bApr);
    }
    var pausedList = (state.lastData && state.lastData.paused_macs) || [];
    var isPaused = pausedList.indexOf(String(s.mac || '').toLowerCase()) !== -1;
    var bPause = ce('button', 'btn btn-sm ' + (isPaused ? 'btn-primary' : ''), t(isPaused ? 'cd_resume_btn' : 'cd_pause_btn'));
    bPause.type = 'button';
    bPause.addEventListener('click', function () {
      dlg.close();
      callApi('managePausedMacs', { action: isPaused ? 'resume' : 'pause', mac: s.mac }).then(function (r) {
        toast(r.ok ? t('toast_pause_ok') : (r.error || t('failed')), !r.ok);
        if (r.ok) refreshAll(true);
      });
    });
    acts.appendChild(bPause);
    acts.appendChild(bBlk); acts.appendChild(bKick);
    renderClientSpark(s.mac);
    dlg.showModal();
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
        toast(t('toast_nick_saved'), false);
      }
    }
    dlg.addEventListener('close', onClose);
    dlg.showModal();
  }

  function calcRadioGrade(r) {
    var pen = 0;
    if (r.noise_dbm != null) { if (r.noise_dbm > -75) pen += 25; else if (r.noise_dbm > -86) pen += 10; }
    if (r.channel_util_pct != null) { if (r.channel_util_pct > 60) pen += 30; else if (r.channel_util_pct > 35) pen += 15; else if (r.channel_util_pct > 20) pen += 5; }
    if (r.disconnections > 300) pen += 15; else if (r.disconnections > 100) pen += 5;
    var ptot = (r.probe_resp_sent || 0) + (r.probe_resp_dropped || 0);
    if (ptot > 50) {
      var dr = (r.probe_resp_dropped || 0) / ptot;
      if (dr > 0.15) pen += 15; else if (dr > 0.05) pen += 5;
    }
    var sc = Math.max(0, 100 - pen);
    if (sc >= 90) return { grade: 'A+', cls: 'badge-ok', score: sc };
    if (sc >= 80) return { grade: 'A', cls: 'badge-ok', score: sc };
    if (sc >= 65) return { grade: 'B', cls: 'badge-warn', score: sc };
    if (sc >= 50) return { grade: 'C', cls: 'badge-warn', score: sc };
    return { grade: 'D', cls: 'badge-bad', score: sc };
  }

  function renderWifi(d) {
    var rg = $('radios-grid'); clearEl(rg);
    (d.radios || []).forEach(function (r) {
      var c = ce('article', 'card');
      var gr = calcRadioGrade(r);
      var rh = ce('div', 'rf-grade-row');
      rh.appendChild(ce('h2', '', t('radio_title', { band: r.band, ifname: r.dev || r.ifname })));
      // No grade without a measurement: noise, channel load and probe counters can all be missing (6.12)
      if (r.noise_dbm != null || r.channel_util_pct != null) rh.appendChild(ce('span', 'badge ' + gr.cls, t('rf_grade_lbl', { g: gr.grade, s: gr.score })));
      c.appendChild(rh);
      c.appendChild(ce('div', '', 'SSID: ' + (r.ssid || '-')));
      var rcfg = d.radio_config && d.radio_config[r.band === '5 GHz' ? '5g' : '24g'];
      var txDisp = !cap('tx_scale') ? (r.txpower != null ? r.txpower + ' dBm' : '-') : rcfg
        ? (txDbmToPct(rcfg.txpower, rcfg.min_txpower, rcfg.max_txpower) + '% (' + rcfg.txpower + ' dBm)')
        : (r.txpower + ' dBm');
      c.appendChild(ce('div', 'muted mono', t('th_channel') + ' ' + r.channel + ' (' + r.freq + ' MHz) • ' + r.width + ' • TX: ' + txDisp));
      var extra = [];
      if (r.noise_dbm != null) extra.push(t('noise_lbl') + ': ' + r.noise_dbm + ' dBm');
      if (r.channel_util_pct != null) extra.push(t('util_lbl') + ': ' + r.channel_util_pct + '%');
      if (r.airtime_pct != null) extra.push(t('air_lbl') + ': ' + r.airtime_pct + '%');
      if (r.airtime_eff_bps > 0) extra.push(t('eff_lbl') + ': ' + (r.airtime_eff_bps / 1048576).toFixed(2) + ' MB/s');
      if (r.channel_load_pct > 0 && r.channel_load_pct !== r.channel_util_pct) extra.push('Load: ' + r.channel_load_pct + '%');
      if (r.disconnections != null) extra.push(t('disconn_lbl') + ': ' + r.disconnections);
      if (r.rx_dropped != null) extra.push(t('rxdrop_lbl') + ': ' + r.rx_dropped);
      if (r.probe_resp_dropped > 0 || r.probe_resp_sent > 0) {
        var ptot = (r.probe_resp_sent || 0) + (r.probe_resp_dropped || 0);
        var ppct = ptot > 0 ? (((r.probe_resp_dropped || 0) / ptot) * 100).toFixed(1) : '0.0';
        extra.push(t('pdrop_lbl') + ': ' + (r.probe_resp_dropped || 0) + ' (' + ppct + '%)');
      }
      if (extra.length) c.appendChild(ce('div', 'muted mono', extra.join(' • ')));
      rg.appendChild(c);
    });
    if (d.vlan) {
      var vs = $('vlan-summary'); clearEl(vs);
      vs.appendChild(ce('span', 'badge ' + (d.vlan.enabled ? 'badge-ok' : ''), t('vlan_engine') + ' ' + t(d.vlan.enabled ? 'enabled' : 'disabled')));
      vs.appendChild(ce('span', 'badge', t('trunk_port') + ' ' + socketText(d.vlan.trunk_port || 'eth1').replace(/^lan/, 'LAN')));
      vs.appendChild(ce('span', 'badge', t('mgmt_vlan') + ' ' + (d.vlan.mgr_vlan || 1)));
      if (d.vlan.vlanlist) vs.appendChild(ce('span', 'badge', t('list_lbl') + ' ' + d.vlan.vlanlist));
      if ($('qvlan-form') && !$('qvlan-form').contains(document.activeElement)) {
        if ($('qvlan-en')) $('qvlan-en').checked = !!d.vlan.enabled;
        if ($('qvlan-list')) $('qvlan-list').value = d.vlan.vlanlist || '1';
        if ($('qvlan-mgr')) $('qvlan-mgr').value = String(d.vlan.mgr_vlan || 1);
        if ($('qvlan-pvid')) $('qvlan-pvid').value = String(d.vlan.pvid || 1);
        if ($('qvlan-lan0-mode')) $('qvlan-lan0-mode').value = (d.vlan.lan0_trunkflag !== false) ? 'trunk' : 'access';
        if ($('qvlan-lan0-vid')) {
          $('qvlan-lan0-vid').value = String(d.vlan.lan0_vlanid || 1);
          $('qvlan-lan0-vid').disabled = (d.vlan.lan0_trunkflag !== false);
        }
        if ($('qvlan-lan1-mode')) $('qvlan-lan1-mode').value = d.vlan.lan1_trunkflag ? 'trunk' : 'access';
        if ($('qvlan-lan1-vid')) {
          $('qvlan-lan1-vid').value = String(d.vlan.lan1_vlanid || 1);
          $('qvlan-lan1-vid').disabled = !!d.vlan.lan1_trunkflag;
        }
        var smap = {};
        (d.ssids || []).forEach(function (s) { smap[s.section] = s.vlanid || 1; });
        if ($('qvlan-r10')) $('qvlan-r10').value = String(smap.radio1_0 || 1);
        if ($('qvlan-r00')) $('qvlan-r00').value = String(smap.radio0_0 || 1);
        if ($('qvlan-r11')) $('qvlan-r11').value = String(smap.radio1_1 || 1);
        if ($('qvlan-r01')) $('qvlan-r01').value = String(smap.radio0_1 || 1);
      }
    }
    if (d.ssids) {
      var tb = $('ssid-tbody'); clearEl(tb);
      d.ssids.forEach(function (s) {
        var tr = ce('tr');
        [
          [t('th_section'), s.section, false],
          [t('th_band'), s.band, false],
          [t('th_interface'), s.ifname, false],
          ['SSID', s.ssid, false],
          [t('th_state'), t(s.disabled ? 'disabled' : 'active'), true],
          [t('th_encryption'), s.encryption, false],
          [t('th_isolation'), s.isolate ? t('isolated') : 'LAN', false],
          [t('th_vlan_id'), String(s.vlanid || 1), false]
        ].forEach(function (v) {
          var td = ce('td'); td.dataset.label = v[0];
          if (v[2]) td.appendChild(ce('span', 'badge ' + (s.disabled ? '' : 'badge-neutral'), v[1]));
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
      wb.appendChild(ce('span', 'badge ' + ((wt.bss_24g || wt.bss_5g) ? 'badge-neutral' : ''), '802.11v: ' + (wt.bss_5g ? 'ON' : 'OFF')));
      wb.appendChild(ce('span', 'badge ' + (wt.pmf_5g ? 'badge-neutral' : ''), '5G PMF: ' + (wt.pmf_5g ? 'Optional' : 'Off')));
      if (document.activeElement !== $('wtune-dtim') && document.activeElement !== $('wtune-bss') &&
          document.activeElement !== $('wtune-beacon') && document.activeElement !== $('wtune-rts') &&
          document.activeElement !== $('wtune-frag') && document.activeElement !== $('wtune-inact') &&
          document.activeElement !== $('wtune-wmm') && document.activeElement !== $('wtune-uapsd') &&
          document.activeElement !== $('wtune-pre')) {
        $('wtune-dtim').value = String(Math.max(1, Math.min(3, wt.dtim_5g || 1)));
        $('wtune-bss').checked = !!(wt.bss_24g || wt.bss_5g);
        if ($('wtune-beacon')) $('wtune-beacon').value = String(wt.beacon_int || 100);
        if ($('wtune-rts')) $('wtune-rts').value = String(wt.rts_threshold || 2347);
        if ($('wtune-frag')) $('wtune-frag').value = String(wt.fragm_threshold || 2346);
        if ($('wtune-inact')) $('wtune-inact').value = String(wt.max_inactivity || 900);
        if ($('wtune-wmm')) $('wtune-wmm').checked = wt.wmm !== false;
        if ($('wtune-uapsd')) $('wtune-uapsd').checked = wt.uapsd !== false;
        if ($('wtune-pre')) $('wtune-pre').checked = wt.short_preamble !== false;
      }
    }
    if (d.steering) {
      var st = d.steering, sb2 = $('steer-badges');
      if (sb2) {
        clearEl(sb2);
        sb2.appendChild(ce('span', 'badge ' + (st.enable ? 'badge-neutral' : ''), (st.backend || 'steerd') + ': ' + (st.enable ? 'ON' : 'OFF')));
        // Real state read from hostapd, not the steerd setting; '-' when the router cannot tell.
        // usteer switches 802.11k on by itself, and writes hostapd's list of neighbours every second.
        var usteerOn = st.backend === 'usteer' && !!st.enable;
        if ($('nr-off')) $('nr-off').hidden = usteerOn || st.dot11k !== false;
        if ($('nr-steer')) $('nr-steer').hidden = !usteerOn;
        [['802.11r', st.dot11r], ['802.11k', st.dot11k]].forEach(function (x) {
          sb2.appendChild(ce('span', 'badge ' + (x[1] ? 'badge-neutral' : ''), x[0] + ': ' + (x[1] == null ? '-' : (x[1] ? 'ON' : 'OFF'))));
        });
        sb2.appendChild(ce('span', 'badge', st.backend === 'usteer' ? '2.4 → 5 GHz: ≥ ' + st.lrssi_2 + ' dBm • 2.4 ↔ 5 GHz: < ' + st.lrssi_5 + ' dBm'
          : '5G: ' + st.lrssi_5 + ' dBm • 2.4G: ' + st.lrssi_2 + ' dBm'));
      }
      if ($('steer-en') && document.activeElement !== $('steer-en')) $('steer-en').checked = !!st.enable;
      if ($('steer-btm') && document.activeElement !== $('steer-btm')) $('steer-btm').checked = !!st.en_btm;
      if ($('steer-l5') && document.activeElement !== $('steer-l5')) $('steer-l5').value = String(st.lrssi_5 != null ? st.lrssi_5 : -75);
      if ($('steer-l2') && document.activeElement !== $('steer-l2')) $('steer-l2').value = String(st.lrssi_2 != null ? st.lrssi_2 : -67);
      if ($('steer-delta') && document.activeElement !== $('steer-delta')) $('steer-delta').value = String(st.rssi_delta != null ? st.rssi_delta : 7);
    }
    if (d.wifi_schedule && $('wsched-en')) {
      var ws = d.wifi_schedule;
      if (document.activeElement !== $('wsched-en')) $('wsched-en').checked = !!ws.enabled;
      if (document.activeElement !== $('wsched-target')) $('wsched-target').value = (ws.target === 'all') ? 'all' : 'guest';
      if (document.activeElement !== $('wsched-off')) $('wsched-off').value = String(ws.off_hour != null ? ws.off_hour : 0);
      if (document.activeElement !== $('wsched-on')) $('wsched-on').value = String(ws.on_hour != null ? ws.on_hour : 7);
    }
    hydratePrimarySsidForm(d, false);
    hydrateRadioCfgForm(d, false);
    hydrateMacFilterForm(d, false);
    renderMultiPsk(d);
    renderAbTable();
  }

  function renderMultiPsk(d) {
    var secEl = $('mpsk-sec'), stWrap = $('mpsk-status'), tb = $('mpsk-tbody'), addBtn = $('mpsk-add-btn');
    if (!secEl || !tb) return;
    var sec = secEl.value || 'radio0_0';
    var map = (d && d.multi_psk) || {};
    var slot = map[sec] || { section: sec, enabled: false, supported: false, encryption: '-', entries: [] };
    if (stWrap) {
      clearEl(stWrap);
      stWrap.appendChild(ce('span', 'badge ' + (slot.supported ? 'badge-ok' : 'badge-warn'), t(slot.supported ? 'mpsk_supported' : 'mpsk_need_wpa2') + ' (' + (slot.encryption || '-') + ')'));
      stWrap.appendChild(ce('span', 'badge ' + (slot.enabled ? 'badge-ok' : ''), slot.enabled ? t('mpsk_hot_ready') : t('disabled')));
    }
    if (addBtn) addBtn.disabled = !slot.supported;
    clearEl(tb);
    var entries = slot.entries || [];
    if (!entries.length) {
      var tre = ce('tr'), tde = ce('td', 'muted', t('mpsk_none')); tde.colSpan = 4; tre.appendChild(tde); tb.appendChild(tre);
      return;
    }
    entries.forEach(function (e) {
      var tr = ce('tr');
      var tdL = ce('td', '', e.label || '-'); tdL.dataset.label = t('mpsk_label');
      var isAny = !e.mac || e.mac === '00:00:00:00:00:00';
      var tdM = ce('td', 'mono', isAny ? t('mpsk_any_mac') : e.mac); tdM.dataset.label = t('mpsk_mac_col');
      var tdK = ce('td', 'mono', t('mpsk_chars', { n: e.key_len || 8 })); tdK.dataset.label = t('mpsk_len_col');
      var tdA = ce('td'); tdA.dataset.label = t('th_action');
      var rev = ce('button', 'btn btn-sm btn-danger', t('mpsk_revoke')); rev.type = 'button';
      rev.addEventListener('click', function () {
        callApi('manageMultiPsk', { section: sec, action: 'delete', id: e.id }).then(function (r) {
          toast(r.ok ? t(r.hot_reloaded ? 'toast_mpsk_hot' : 'toast_mpsk_guard') : (r.error || t('failed')), !r.ok);
          if (r.ok) refreshAll(true);
        });
      });
      tdA.appendChild(rev);
      tr.appendChild(tdL); tr.appendChild(tdM); tr.appendChild(tdK); tr.appendChild(tdA);
      tb.appendChild(tr);
    });
  }

  function normalizePssidEnc(enc) {
    var v = String(enc || 'psk2-aes').toLowerCase().trim();
    if (v === 'psk2' || v === 'psk2+ccmp' || v === 'psk2-aes') return 'psk2-aes';
    if (v === 'sae-mixed' || v === 'psk3-mixed-aes') return 'psk3-mixed-aes';
    if (v === 'sae' || v === 'psk3-aes') return 'psk3-aes';
    if (v === 'none' || v === 'open') return 'none';
    return v;
  }

  function pssidEncLabel(enc) {
    var n = normalizePssidEnc(enc);
    if (n === 'psk2-aes') return 'WPA2-PSK (AES)';
    if (n === 'psk3-mixed-aes') return 'WPA2/WPA3-SAE Mixed';
    if (n === 'psk3-aes') return 'WPA3-SAE Only';
    if (n === 'none') return t('enc_open');
    return String(enc || '');
  }

  function findSsidWpaMismatch(primarySsids) {
    if (!primarySsids) return null;
    var a = primarySsids['24g'], b = primarySsids['5g'];
    if (!a || !b || a.disabled || b.disabled) return null;
    var s24 = String(a.ssid || '').trim(), s5 = String(b.ssid || '').trim();
    if (!s24 || s24 !== s5) return null;
    var e24 = normalizePssidEnc(a.encryption), e5 = normalizePssidEnc(b.encryption);
    if (e24 === e5) return null;
    return { ssid: s24, e24: e24, e5: e5 };
  }

  function renderPssidWpaWarn(d) {
    var box = $('pssid-wpa-warn'), txt = $('pssid-wpa-warn-txt'), btn = $('pssid-wpa-match-btn');
    if (!box || !txt) return;
    var base = (d && d.primary_ssids) || null;
    if (!base) { box.hidden = true; return; }
    var eff = {
      '24g': base['24g'] ? Object.assign({}, base['24g']) : null,
      '5g': base['5g'] ? Object.assign({}, base['5g']) : null
    };
    var band = $('pssid-band') ? ($('pssid-band').value || '5g') : '5g';
    if ($('pssid-ssid') && $('pssid-enc') && $('pssid-en') && eff[band]) {
      eff[band].ssid = $('pssid-ssid').value.trim();
      eff[band].encryption = $('pssid-enc').value;
      eff[band].disabled = !$('pssid-en').checked;
    }
    var m = findSsidWpaMismatch(eff);
    if (!m) { box.hidden = true; return; }
    var other = band === '5g' ? '24g' : '5g';
    var otherEnc = other === '5g' ? m.e5 : m.e24;
    var otherLbl = other === '5g' ? '5 GHz' : '2.4 GHz';
    txt.textContent = t('pssid_wpa_mismatch', { ssid: m.ssid, e24: pssidEncLabel(m.e24), e5: pssidEncLabel(m.e5) });
    if (btn) {
      btn.dataset.targetEnc = otherEnc;
      btn.textContent = t('pssid_wpa_match_btn', { band: otherLbl, enc: pssidEncLabel(otherEnc) });
      btn.hidden = !$('pssid-enc') || !$('pssid-enc').querySelector('option[value="' + otherEnc + '"]');
    }
    box.hidden = false;
  }

  function hydratePrimarySsidForm(d, force) {
    var form = $('primary-ssid-form');
    if (!form || !d || !d.primary_ssids) return;
    if (!force && form.contains(document.activeElement)) { renderPssidWpaWarn(d); return; }
    var band = $('pssid-band').value || '5g';
    var cfg = d.primary_ssids[band]; if (!cfg) { renderPssidWpaWarn(d); return; }
    $('pssid-ssid').value = cfg.ssid || '';
    var enc = normalizePssidEnc(cfg.encryption || 'psk2-aes');
    if ($('pssid-enc').querySelector('option[value="' + enc + '"]')) $('pssid-enc').value = enc;
    $('pssid-max').value = String(cfg.maxassoc || (state.lastData.caps && state.lastData.caps.max_clients) || 64);
    $('pssid-en').checked = !cfg.disabled;
    $('pssid-hid').checked = !!cfg.hidden;
    $('pssid-iso').checked = !!cfg.isolate;
    if ($('pssid-ft')) $('pssid-ft').checked = !!cfg.ieee80211r;
    if ($('pssid-md')) $('pssid-md').value = cfg.mobility_domain || '';
    if (force) $('pssid-key').value = '';
    renderPssidWpaWarn(d);
  }

  // Same rules as O.radio_plan in the rpcd plugin: widest channel in MHz, and seconds of radar check before the band is back.
  function radioTopWidth(ch) { return ch === 140 ? 20 : (ch >= 132 ? 40 : (cap('radar') ? 160 : 80)); }
  function radarCheckSec(ch, width) {
    var span = width / 5, base = ch >= 100 ? 100 : 36;
    var first = base + Math.floor((ch - base) / span) * span, last = first + span - 4;
    return (first <= 128 && last >= 120) ? 600 : (last >= 52 ? 60 : 0);
  }
  function syncRadioWidths() {
    if (cap('acs') || !$('rcfg-ht')) return;   // stock system: its own driver decides
    var ch = Number($('rcfg-ch').value), is5 = $('rcfg-band').value === '5g', sel = $('rcfg-ht');
    Array.prototype.forEach.call(sel.options, function (o) {
      var w = Number(o.value.replace(/\D/g, ''));
      o.hidden = o.disabled = is5 && w > radioTopWidth(ch);
    });
    if (sel.selectedOptions[0] && sel.selectedOptions[0].disabled) sel.value = 'VHT' + radioTopWidth(ch);
  }
  function populateRadioSelects(band) {
    var chSel = $('rcfg-ch'), htSel = $('rcfg-ht');
    if (!chSel || !htSel) return;
    clearEl(chSel); clearEl(htSel);
    var chList = (band === '5g')
      ? ['auto', '36', '40', '44', '48', '52', '56', '60', '64', '100', '104', '108', '112', '116', '120', '124', '128', '132', '136', '140']
      : ['auto', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13'];
    chList.forEach(function (c) {
      if (c === 'auto' && !cap('acs')) return;
      if (band === '5g' && Number(c) >= 52 && !cap('radar')) return;   // refused by the plugin (O.radio_refused)
      var o = document.createElement('option');
      o.value = c;
      o.textContent = (c === 'auto') ? 'Auto (ACS)' : ('Ch ' + c);
      chSel.appendChild(o);
    });
    var htList = (band === '5g')
      ? [['VHT20', '20 MHz'], ['VHT40', '40 MHz'], ['VHT80', '80 MHz'], ['VHT160', '160 MHz'], ['auto', 'Auto']]
      : [['VHT20', '20 MHz'], ['VHT40', '40 MHz'], ['auto', 'Auto']];
    htList.forEach(function (it) {
      var o = document.createElement('option');
      o.value = it[0]; o.textContent = it[1];
      htSel.appendChild(o);
    });
  }

  function hydrateRadioCfgForm(d, force) {
    var form = $('radio-cfg-form');
    if (!form || !d || !d.radio_config) return;
    if (!force && form.contains(document.activeElement)) return;
    var band = $('rcfg-band').value || '5g';
    var cfg = d.radio_config[band]; if (!cfg) return;
    populateRadioSelects(band);
    if ($('rcfg-ch').querySelector('option[value="' + cfg.channel + '"]')) $('rcfg-ch').value = String(cfg.channel);
    var ht = (cfg.htmode || 'VHT80').replace(/^HT/, 'VHT');
    if ($('rcfg-ht').querySelector('option[value="' + ht + '"]')) $('rcfg-ht').value = ht;
    syncRadioWidths();
    var mn = Number(cfg.min_txpower || 8), mx = Number(cfg.max_txpower || (band === '5g' ? 16 : 14));
    var txDbm = (cfg.txpower != null) ? Number(cfg.txpower) : mx;
    form.dataset.txMin = String(mn);
    form.dataset.txMax = String(mx);
    var txEl = $('rcfg-txp');
    txEl.min = '10'; txEl.max = '100';
    txEl.value = String(txDbmToPct(txDbm, mn, mx));
    updateTxPowerReadout();
    syncCsaBtn();
    $('rcfg-country').value = String(cfg.country || 'FR').toUpperCase();
    $('rcfg-country').readOnly = !cap('country');
  }

  function hydrateMacFilterForm(d, force) {
    var form = $('macf-form');
    if (!form || !d || !d.mac_filter) return;
    if (!force && form.contains(document.activeElement)) return;
    var sec = $('macf-sec').value || 'radio1_0';
    var cfg = d.mac_filter[sec] || { mode: 'disabled', macs: [] };
    $('macf-mode').value = cfg.mode || 'disabled';
    $('macf-macs').value = (cfg.macs || []).join('\n');
  }

  function renderRoamEvents() {
    var tb = $('roam-tbody'); if (!tb) return;
    clearEl(tb);
    if (!state.roamEvents.length) {
      var tr = ce('tr'), td = ce('td', 'muted', t('no_roam_events'));
      td.colSpan = 5; tr.appendChild(td); tb.appendChild(tr); return;
    }
    var evMap = { connected: ['ev_connected', 'badge-neutral'], disconnected: ['ev_disconnected', ''], rssi_disassoc: ['ev_rssi_disassoc', 'badge-warn'], btm: ['ev_btm', 'badge-neutral'] };
    state.roamEvents.forEach(function (ev) {
      var tr = ce('tr');
      var info = evMap[ev.event] || ['ev_connected', ''];
      var hostFmt = fmtClientHost(ev.hostname);
      var host = hostFmt ? (hostFmt + ' (' + ev.mac + ')') : ev.mac;
      var tdT = ce('td', 'mono', ev.time || '-'); tdT.dataset.label = t('th_time');
      var tdB = ce('td'); tdB.dataset.label = t('th_band');
      tdB.appendChild(ce('span', 'badge badge-neutral', ev.band || '-'));
      var tdE = ce('td'); tdE.dataset.label = t('th_event');
      tdE.appendChild(ce('span', 'badge ' + info[1], t(info[0])));
      var tdC = ce('td', 'mono', host); tdC.dataset.label = t('th_client');
      var tdD = ce('td', 'mono', ev.detail || ev.ifname || '-'); tdD.dataset.label = t('th_detail');
      [tdT, tdB, tdE, tdC, tdD].forEach(function (c) { tr.appendChild(c); });
      tb.appendChild(tr);
    });
  }
  function renderNdrCard(d) {
    var nb = $('ndr-badges'), nab = $('ndr-allow-badges'), ntb = $('ndr-tbody');
    if (!nb || !ntb || !d) return;
    var ndr = d.ndr || {}, allow = ndr.dhcp_allow || [];
    clearEl(nb); clearEl(ntb);
    if (nab) clearEl(nab);
    var ac = ndr.arp_spoof_count || 0, dc = ndr.rogue_dhcp_count || 0;
    nb.appendChild(ce('span', 'badge ' + (ac > 0 ? 'badge-bad' : 'badge-ok'), t('ndr_arp_lbl') + ': ' + ac));
    nb.appendChild(ce('span', 'badge ' + (dc > 0 ? 'badge-bad' : 'badge-ok'), t('ndr_dhcp_lbl') + ': ' + dc));
    var srvs = ndr.dhcp_servers || [];
    if (!srvs.length) {
      nb.appendChild(ce('span', 'badge', t('ndr_srvs_lbl') + ': -'));
    } else {
      srvs.forEach(function (ip) {
        var trusted = allow.indexOf(ip) !== -1;
        nb.appendChild(ce('span', 'badge ' + (trusted ? 'badge-ok' : (dc > 0 ? 'badge-warn' : '')), t('ndr_srvs_lbl') + ': ' + ip + (trusted ? ' ✓' : '')));
        if (!trusted) {
          var bt = ce('button', 'btn btn-sm', t('ndr_trust_btn', { ip: ip })); bt.type = 'button';
          bt.addEventListener('click', function () {
            callApi('manageNdr', { action: 'trust_dhcp', ip: ip }).then(function (r) {
              toast(r.ok ? t('toast_ndr_trust', { ip: ip }) : (r.error || t('failed')), !r.ok);
              if (r.ok) { refreshAll(true); loadAuditLog(); }
            });
          });
          nb.appendChild(bt);
        }
      });
    }
    if (nab && allow.length) {
      nab.appendChild(ce('span', 'badge badge-neutral', t('ndr_allow_lbl') + ': ' + allow.join(', ')));
      var bc = ce('button', 'btn btn-sm', t('ndr_clear_allow')); bc.type = 'button';
      bc.addEventListener('click', function () {
        callApi('manageNdr', { action: 'clear_allow' }).then(function (r) {
          toast(r.ok ? t('toast_ndr_reset') : (r.error || t('failed')), !r.ok);
          if (r.ok) { refreshAll(true); loadAuditLog(); }
        });
      });
      nab.appendChild(bc);
    }
    var evs = ndr.events || [];
    if (!evs.length) {
      var tr0 = ce('tr'), td0 = ce('td', 'muted', t('ndr_none')); td0.colSpan = 3; tr0.appendChild(td0); ntb.appendChild(tr0);
    } else {
      evs.forEach(function (ev) {
        var tr = ce('tr');
        var dt = ev.ts ? new Date(ev.ts * 1000).toLocaleTimeString() : '-';
        var tdT = ce('td', 'mono', dt); tdT.dataset.label = t('th_time');
        var tdE = ce('td'); tdE.dataset.label = t('th_event');
        tdE.appendChild(ce('span', 'badge ' + (ev.severity === 'critical' ? 'badge-bad' : 'badge-warn'), ev.type || 'alert'));
        var tdD = ce('td', 'mono'); tdD.dataset.label = t('th_detail');
        tdD.appendChild(ce('div', '', ev.detail || '-'));
        var expKey = ev.type === 'arp_spoof' ? 'ndr_exp_arp' : (ev.type === 'rogue_dhcp' ? 'ndr_exp_dhcp' : 'ndr_exp_other');
        tdD.appendChild(ce('div', 'ndr-ev-exp', t(expKey)));
        tr.appendChild(tdT); tr.appendChild(tdE); tr.appendChild(tdD);
        ntb.appendChild(tr);
      });
    }
  }

  function recordClientHistory(stations) {
    var now = Date.now(), active = {};
    (stations || []).forEach(function (s) {
      if (!s || !s.mac) return;
      var mac = String(s.mac).toLowerCase();
      active[mac] = true;
      if (!state.cliHist[mac]) state.cliHist[mac] = [];
      var arr = state.cliHist[mac];
      var sig = (s.signal != null) ? s.signal : -99;
      var mbps = (s._rate && s._rate.total != null) ? Number(s._rate.total.toFixed(2)) : 0;
      arr.push({ ts: now, sig: sig, mbps: mbps });
      if (arr.length > 30) arr.shift();
    });
    Object.keys(state.cliHist).forEach(function (m) {
      var arr = state.cliHist[m];
      if (!active[m] && (!arr.length || (now - arr[arr.length - 1].ts > 300000))) delete state.cliHist[m];
    });
  }

  function renderClientSpark(mac) {
    var svg = $('cd-spark'), leg = $('cd-spark-leg');
    if (!svg || !leg) return;
    clearEl(svg); clearEl(leg);
    var hist = state.cliHist[String(mac || '').toLowerCase()] || [];
    var W = 420, H = 90, pad = 6, ns = 'http://www.w3.org/2000/svg';
    for (var g = 0; g <= 2; g++) {
      var y = pad + (H - 2 * pad) * g / 2;
      var ln = document.createElementNS(ns, 'line');
      ln.setAttribute('x1', '0'); ln.setAttribute('x2', String(W));
      ln.setAttribute('y1', y.toFixed(1)); ln.setAttribute('y2', y.toFixed(1));
      ln.setAttribute('stroke', 'currentColor'); ln.setAttribute('stroke-opacity', '0.11');
      if (g < 2) ln.setAttribute('stroke-dasharray', '3 3');
      ln.setAttribute('vector-effect', 'non-scaling-stroke');
      svg.appendChild(ln);
    }
    var last = hist.length ? hist[hist.length - 1] : null;
    if (hist.length >= 2) {
      var maxRate = 1;
      hist.forEach(function (p) { if (p.mbps > maxRate) maxRate = p.mbps; });
      var denom = hist.length - 1;
      var sigPts = hist.map(function (p, i) {
        var x = (i * W) / denom;
        var pct = Math.max(0, Math.min(1, (p.sig + 95) / 65));
        var y = H - pad - pct * (H - 2 * pad);
        return x.toFixed(1) + ',' + y.toFixed(1);
      }).join(' ');
      var ratePts = hist.map(function (p, i) {
        var x = (i * W) / denom;
        var y = H - pad - ((p.mbps / maxRate) * (H - 2 * pad));
        return x.toFixed(1) + ',' + y.toFixed(1);
      }).join(' ');
      var plSig = document.createElementNS(ns, 'polyline');
      plSig.setAttribute('fill', 'none'); plSig.setAttribute('stroke', '#10b981');
      plSig.setAttribute('stroke-width', '1.85'); plSig.setAttribute('points', sigPts);
      plSig.setAttribute('stroke-linecap', 'round'); plSig.setAttribute('stroke-linejoin', 'round');
      var plRate = document.createElementNS(ns, 'polyline');
      plRate.setAttribute('fill', 'none'); plRate.setAttribute('stroke', '#006fff');
      plRate.setAttribute('stroke-width', '1.85'); plRate.setAttribute('points', ratePts);
      plRate.setAttribute('stroke-linecap', 'round'); plRate.setAttribute('stroke-linejoin', 'round');
      svg.appendChild(plSig); svg.appendChild(plRate);
    }
    var it1 = ce('span', 'leg-item'); it1.appendChild(ce('i', 'leg-sw leg-sw-sig'));
    it1.appendChild(document.createTextNode(t('cd_spark_sig') + ': '));
    it1.appendChild(ce('strong', '', last ? (last.sig + ' dBm') : '—'));
    var it2 = ce('span', 'leg-item'); it2.appendChild(ce('i', 'leg-sw leg-sw-rate'));
    it2.appendChild(document.createTextNode(t('cd_spark_rate') + ': '));
    it2.appendChild(ce('strong', '', last ? (last.mbps.toFixed(1) + ' Mbps (' + hist.length + ')') : t('cd_spark_wait')));
    leg.appendChild(it1); leg.appendChild(it2);
  }

  function runHeAudit() {
    var btn = $('he-audit-btn'), sum = $('he-audit-summary'), rec = $('he-audit-rec'), tb = $('he-audit-tbody');
    if (!sum || !tb) return;
    if (btn) btn.disabled = true;
    clearEl(sum); clearEl(tb);
    sum.appendChild(ce('span', 'badge', t('he_auditing')));
    callApi('auditClientsHe', {}).then(function (r) {
      clearEl(sum); clearEl(tb);
      var sm = (r && r.summary) || {}, clis = (r && r.clients) || [], names = getSavedNames();
      var staMap = {}; ((state.lastData && state.lastData.stations) || []).forEach(function (s) { staMap[String(s.mac || '').toLowerCase()] = s; });
      sum.appendChild(ce('span', 'badge', t('he_sum_tot', { n: sm.total || 0 })));
      sum.appendChild(ce('span', 'badge badge-neutral', t('he_sum_he', { n: sm.wifi6 || 0 })));
      if (cap('he160')) sum.appendChild(ce('span', 'badge ' + ((sm.he160 || 0) > 0 ? 'badge-neutral' : ''), t('he_sum_160', { n: sm.he160 || 0 })));
      sum.appendChild(ce('span', 'badge', t('he_sum_wpa3', { n: sm.wpa3 || 0 })));
      if (rec) {
        if (cap('he160') && (sm.total || 0) > 0) {
          rec.className = 'banner ' + (sm.recommend_160 ? 'banner-ok' : 'banner-warn') + ' mb-10';
          rec.textContent = t(sm.recommend_160 ? 'he_rec_160' : 'he_rec_80', { h5: sm.he160_5g || 0, t5: sm.total_5g || 0 });
          rec.hidden = false;
        } else rec.hidden = true;
      }
      if (!clis.length) {
        var tr0 = ce('tr'), td0 = ce('td', 'muted', t('no_clients')); td0.colSpan = 6; tr0.appendChild(td0); tb.appendChild(tr0);
        return;
      }
      clis.forEach(function (c) {
        var tr = ce('tr'), s = staMap[String(c.mac || '').toLowerCase()] || {};
        var disp = names[c.mac] || fmtClientHost(c.hostname) || fmtClientHost(s.hostname) || c.mac;
        var tdN = ce('td'); tdN.dataset.label = t('th_client');
        tdN.appendChild(ce('div', '', disp));
        tdN.appendChild(ce('div', 'muted mono', c.mac));
        var tdB = ce('td', '', c.band || s.band || '-'); tdB.dataset.label = t('th_band');
        var tdP = ce('td', 'mono', c.phy_mode || '-'); tdP.dataset.label = t('cd_hw_phy');
        var tdC = ce('td', 'mono', (c.nss || 1) + 'x' + (c.nss || 1) + ' • ' + (c.cbw_mhz || 20) + ' MHz'); tdC.dataset.label = 'NSS / CBW';
        var td160 = ce('td'); td160.dataset.label = t('cd_hw_160');
        td160.appendChild(ce('span', 'badge ' + (c.he_160_capable ? 'badge-neutral' : ''), t(c.he_160_capable ? 'yes' : 'no')));
        var tdAuth = ce('td', 'mono', (c.key_mgmt || '-') + (c.dl_rate_mbps ? ' • ' + c.dl_rate_mbps + ' Mbps' : '')); tdAuth.dataset.label = t('cd_hw_auth');
        tr.appendChild(tdN); tr.appendChild(tdB); tr.appendChild(tdP); tr.appendChild(tdC); if (cap('he160')) tr.appendChild(td160); tr.appendChild(tdAuth);
        tb.appendChild(tr);
      });
    }).catch(function () {
      clearEl(sum);
      sum.appendChild(ce('span', 'badge badge-bad', t('failed')));
    }).finally(function () { if (btn) btn.disabled = false; });
  }

  function renderNeighborsList(list) {
    var tb = $('nr-tbody'); if (!tb) return;
    clearEl(tb);
    if (!list || !list.length) {
      var tr0 = ce('tr'), td0 = ce('td', 'muted', t('nr_none')); td0.colSpan = 5; tr0.appendChild(td0); tb.appendChild(tr0);
      return;
    }
    list.forEach(function (n) {
      var tr = ce('tr');
      var tdIf = ce('td', 'mono', n.ifname || '-'); tdIf.dataset.label = 'VAP';
      var tdBs = ce('td', 'mono', n.bssid || '-'); tdBs.dataset.label = 'BSSID';
      var tdSs = ce('td', '', n.ssid || '-'); tdSs.dataset.label = 'SSID';
      var tdCh = ce('td', 'mono', String(n.channel || '-')); tdCh.dataset.label = t('th_channel');
      var tdAc = ce('td'); tdAc.dataset.label = t('th_action');
      var bDel = ce('button', 'btn btn-sm btn-danger', t('remove')); bDel.type = 'button';
      bDel.addEventListener('click', function () {
        callApi('manageNeighbors', { action: 'delete', bssid: n.bssid, ifname: n.ifname }).then(function (r) {
          toast(r.ok ? t('toast_nr_ok') : (r.error || t('failed')), !r.ok);
          renderNeighborsList((r && r.neighbors) || []);
          loadAuditLog();
        });
      });
      tdAc.appendChild(bDel);
      tr.appendChild(tdIf); tr.appendChild(tdBs); tr.appendChild(tdSs); tr.appendChild(tdCh); tr.appendChild(tdAc);
      tb.appendChild(tr);
    });
  }

  function loadNeighbors() {
    if (!$('nr-tbody')) return;
    callApi('manageNeighbors', { action: 'list' }).then(function (r) {
      renderNeighborsList((r && r.neighbors) || []);
    }).catch(function () {});
  }

  function loadConfigDiff() {
    var btn = $('cfg-diff-btn'), badges = $('cfg-diff-badges'), out = $('cfg-diff-out');
    if (!badges || !out) return;
    if (btn) btn.disabled = true;
    callApi('getConfigDiff', {}).then(function (r) {
      clearEl(badges);
      var files = (r && r.files) || [], total = 0, blocks = [];
      files.forEach(function (f) {
        total += (f.added || 0) + (f.removed || 0);
        if (f.lines && f.lines.length) {
          blocks.push('=== ' + f.file + ' (vs ' + f.baseline + ') ===\n' + f.lines.join('\n'));
        }
      });
      badges.appendChild(ce('span', 'badge ' + (total > 0 ? 'badge-ok' : ''), t('diff_count_lbl', { n: total })));
      if (r && r.has_custom_baseline) badges.appendChild(ce('span', 'badge badge-ok', t('diff_custom_badge')));
      files.forEach(function (f) {
        var name = String(f.file || '').replace('/etc/config/', '');
        badges.appendChild(ce('span', 'badge', name + ' (+' + (f.added || 0) + '/-' + (f.removed || 0) + ')'));
      });
      out.textContent = blocks.length ? blocks.join('\n\n') : t('diff_clean');
      out.hidden = false;
    }).catch(function () { toast(t('failed'), true); }).finally(function () { if (btn) btn.disabled = false; });
  }

  function loadAuditLog() {
    var tb = $('audit-tbody'); if (!tb) return;
    callApi('getAuditLog', {}).then(function (r) {
      clearEl(tb);
      var rows = (r && r.entries) || [];
      if (!rows.length) {
        var tr0 = ce('tr'), td0 = ce('td', 'muted', t('audit_none')); td0.colSpan = 3; tr0.appendChild(td0); tb.appendChild(tr0);
        return;
      }
      rows.slice(0, 25).forEach(function (e) {
        var tr = ce('tr');
        var ts = e.ts ? new Date(e.ts * 1000).toLocaleString() : '-';
        [[t('th_time'), ts, true], [t('th_action'), e.action || '-', true], [t('th_detail'), e.detail || '-', false]].forEach(function (v) {
          var td = ce('td', v[2] ? 'mono' : '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
        });
        tb.appendChild(tr);
      });
    }).catch(function () {});
  }

  function loadTotpUi() {
    var b = $('totp-state-badge'); if (!b) return;
    callApi('getTotpStatus', {}).then(function (r) {
      var en = !!(r && r.enabled), broken = !!(r && r.broken);
      b.textContent = t(broken ? 'totp_broken' : (en ? 'enabled' : 'disabled'));
      b.className = 'badge ' + (broken ? 'badge-bad' : (en ? 'badge-ok' : ''));
      b.title = broken ? t('err_totp_broken') : '';
      if ($('totp-setup-btn')) $('totp-setup-btn').hidden = en;
      if ($('totp-disable-form')) $('totp-disable-form').hidden = !en || broken;
      if (en && $('totp-enroll-box')) $('totp-enroll-box').hidden = true;
    }).catch(function () {});
  }

  function loadFleet(doPoll) {
    var tb = $('fleet-tbody'); if (!tb) return;
    Promise.all([
      callApi('manageFleetPeers', { action: 'list' }).catch(function () { return { peers: [] }; }),
      doPoll ? callApi('pollFleetPeers', {}).catch(function () { return { peers: [] }; }) : Promise.resolve({ peers: [] })
    ]).then(function (arr) {
      clearEl(tb);
      var d = state.lastData || {}, th = d.thermal || {}, sys = d.system || {}, stas = d.stations || [];
      var ch5 = '-', ch2 = '-';
      (d.radios || []).forEach(function (r) { if (r.band === '5 GHz') ch5 = String(r.channel || '-'); else ch2 = String(r.channel || '-'); });
      var trL = ce('tr');
      [
        [t('fleet_ap'), t('fleet_local'), false],
        [t('th_state'), 'ONLINE', false],
        [t('kpi_temp'), (th.temp_c != null ? th.temp_c + '°C' : '-'), true],
        [t('kpi_cpu'), (sys.cpu_pct != null ? sys.cpu_pct + '%' : '-'), true],
        ['5G / 2.4G', 'Ch ' + ch5 + ' / ' + ch2, true],
        [t('kpi_sta'), String(stas.length), true],
        [t('th_action'), '—', false]
      ].forEach(function (v, idx) {
        var td = ce('td', v[2] ? 'mono' : '', idx === 1 ? '' : v[1]); td.dataset.label = v[0];
        if (idx === 1) td.appendChild(ce('span', 'badge badge-ok', 'ONLINE'));
        trL.appendChild(td);
      });
      tb.appendChild(trL);

      var list = (arr[0] && arr[0].peers) || [], pmap = {};
      ((arr[1] && arr[1].peers) || []).forEach(function (p) { pmap[p.id] = p; });
      if (!list.length) {
        var trE = ce('tr'), tdE = ce('td', 'muted', t('fleet_none')); tdE.colSpan = 7; trE.appendChild(tdE); tb.appendChild(trE);
        return;
      }
      list.forEach(function (p) {
        var st = pmap[p.id] || {}, tr = ce('tr'), online = !!st.online;
        var tdAp = ce('td', '', p.name + ' (' + p.host + ':' + p.port + ')'); tdAp.dataset.label = t('fleet_ap');
        var tdSt = ce('td'); tdSt.dataset.label = t('th_state');
        var stateLabel = !p.has_pin ? t('fleet_pin_required') : (st.error === 'fingerprint_mismatch' ? t('fleet_pin_mismatch') : (doPoll ? (online ? 'ONLINE' : 'OFFLINE') : 'CONFIGURED'));
        tdSt.appendChild(ce('span', 'badge ' + (online ? 'badge-ok' : 'badge-warn'), stateLabel));
        var tdTm = ce('td', 'mono', st.temp_c != null ? (st.temp_c + '°C') : '-'); tdTm.dataset.label = t('kpi_temp');
        var tdCp = ce('td', 'mono', st.cpu_pct != null ? (st.cpu_pct + '%') : '-'); tdCp.dataset.label = t('kpi_cpu');
        var tdCh = ce('td', 'mono', online ? ('Ch ' + (st.ch5 || '-') + ' / ' + (st.ch24 || '-')) : '-'); tdCh.dataset.label = '5G / 2.4G';
        var tdCl = ce('td', 'mono', st.clients != null ? String(st.clients) : '-'); tdCl.dataset.label = t('kpi_sta');
        var tdAc = ce('td'); tdAc.dataset.label = t('th_action');
        var bPin = ce('button', 'btn btn-sm', t(p.has_pin ? 'fleet_pin_update' : 'fleet_pin_add')); bPin.type = 'button';
        bPin.addEventListener('click', function () {
          var pin = window.prompt(t('fleet_pin_prompt'));
          if (pin == null || !pin.trim()) return;
          callApi('manageFleetPeers', { action: 'set_pin', id: p.id, pin: pin.trim() }).then(function (r) {
            toast(r.ok ? t('toast_fleet_ok') : (r.error || t('failed')), !r.ok);
            if (r.ok) { loadFleet(true); loadAuditLog(); }
          });
        });
        var bDel = ce('button', 'btn btn-sm btn-danger', t('remove')); bDel.type = 'button';
        bDel.addEventListener('click', function () {
          callApi('manageFleetPeers', { action: 'delete', id: p.id }).then(function (r) {
            toast(r.ok ? t('toast_fleet_ok') : (r.error || t('failed')), !r.ok);
            if (r.ok) { loadFleet(true); loadAuditLog(); }
          });
        });
        tdAc.appendChild(bPin);
        tdAc.appendChild(bDel);
        tr.appendChild(tdAp); tr.appendChild(tdSt); tr.appendChild(tdTm); tr.appendChild(tdCp); tr.appendChild(tdCh); tr.appendChild(tdCl); tr.appendChild(tdAc);
        tb.appendChild(tr);
      });
    });
  }

  function loadRadioAdvanced() {
    var grid = $('wav600-adv-grid');
    if (!grid) return;
    callApi('getRadioAdvanced', {}).then(function (res) {
      if (!res || !res.ok || !res.radios) return;
      clearEl(grid);
      [['5g', '5 GHz'], ['24g', '2.4 GHz']].forEach(function (pair) {
        var r = res.radios[pair[0]];
        if (!r) return;
        var card = ce('div', 'wav-sub-card');
        card.appendChild(ce('div', 'badge ' + (r.dfs_chan ? 'badge-warn' : 'badge-neutral'), pair[1] + ' • Ch ' + (r.channel || 0) + ' (' + (r.bw_mhz || 20) + ' MHz)'));
        var dg = ce('div', 'detail-grid mt-8');
        [
          [t('wav_noise'), r.noise_dbm != null ? r.noise_dbm + ' dBm' : null],
          [t('wav_bss_load'), r.bss_load_pct != null ? r.bss_load_pct + '%' : null],
          [t('wav_antennas'), (r.tx_ant || 2) + 'T' + (r.rx_ant || 2) + 'R'],
          [t('wav_agg_pkts'), r.vap_agg_pkts != null ? String(r.vap_agg_pkts) : null],
          [t('wav_ack_fail'), r.vap_ack_fail != null ? String(r.vap_ack_fail) : null],
          [t('wav_failsafe'), r.failsafe_chan || null],
          [t('wav_dfs'), (r.dfs_radar_events && r.dfs_radar_events.length) ? r.dfs_radar_events.join('; ') : '0']
        ].filter(function (rw) { return rw[1] != null; }).forEach(function (rw) {
          var box = ce('div');
          box.appendChild(ce('div', 'detail-lbl', rw[0]));
          box.appendChild(ce('div', 'mono', rw[1]));
          dg.appendChild(box);
        });
        card.appendChild(dg);
        if (r.noise_dbm == null) card.appendChild(ce('p', 'muted', t('wav_no_survey')));
        grid.appendChild(card);
      });
    }).catch(function () {});
  }

  function loadRoamEvents() {
    callApi('getRoamingEvents').then(function (r) {
      state.roamEvents = r.events || [];
      renderRoamEvents();
    }).catch(function () {});
  }

  function getAbSnaps() {
    try { return JSON.parse(localStorage.getItem(AB_KEY) || '{}') || {}; } catch (e) { return {}; }
  }
  function makeAbSnapshot() {
    var d = state.lastData; if (!d) return null;
    var r5 = null, r2 = null;
    (d.radios || []).forEach(function (r) { if (r.band === '5 GHz') r5 = r; else r2 = r; });
    var stas = d.stations || [], c5 = 0, c2 = 0, sigSum = 0, sigCnt = 0, snrSum = 0, snrCnt = 0, retSum = null;
    stas.forEach(function (s) {
      if (s.band === '5 GHz') c5++; else c2++;
      if (s.signal != null && s.signal > -128) { sigSum += s.signal; sigCnt++; }
      if (s.snr_db != null && s.snr_db > 0) { snrSum += s.snr_db; snrCnt++; }
      if (s.tx_retries != null) retSum = (retSum || 0) + s.tx_retries;
    });
    var fmtR = function (r) { return r ? ('Ch ' + r.channel + ' / ' + r.width + (r.noise_dbm != null ? ' (' + r.noise_dbm + ' dBm)' : '')) : '-'; };
    return {
      ts: new Date().toLocaleTimeString(),
      r5: fmtR(r5),
      r2: fmtR(r2),
      c5: c5, c2: c2,
      avgRssi: sigCnt ? Number((sigSum / sigCnt).toFixed(1)) : null,
      avgSnr: snrCnt ? Number((snrSum / snrCnt).toFixed(1)) : null,
      retries: retSum,
      temp: d.thermal && d.thermal.temp_c != null ? d.thermal.temp_c : null
    };
  }
  function saveAbSnap(slot) {
    var s = makeAbSnapshot(); if (!s) return;
    var m = getAbSnaps(); m[slot] = s;
    try { localStorage.setItem(AB_KEY, JSON.stringify(m)); } catch (e) {}
    renderAbTable();
    toast(t('toast_ab_saved', { slot: slot }));
  }
  function renderAbTable() {
    var tb = $('ab-tbody'); if (!tb) return;
    clearEl(tb);
    var m = getAbSnaps(), a = m.A || {}, b = m.B || {};
    var diffNum = function (va, vb, unit) {
      if (va == null || vb == null) return '-';
      var d = Number((vb - va).toFixed(1));
      return (d > 0 ? '+' : '') + d + (unit ? ' ' + unit : '');
    };
    [
      [t('ab_time'), a.ts || '-', b.ts || '-', '-'],
      [t('ab_r5g'), a.r5 || '-', b.r5 || '-', '-'],
      [t('ab_r24g'), a.r2 || '-', b.r2 || '-', '-'],
      [t('ab_clients'), (a.c5 != null ? (a.c5 + ' / ' + a.c2) : '-'), (b.c5 != null ? (b.c5 + ' / ' + b.c2) : '-'), '-'],
      [t('ab_avg_rssi'), a.avgRssi != null ? (a.avgRssi + ' dBm') : '-', b.avgRssi != null ? (b.avgRssi + ' dBm') : '-', diffNum(a.avgRssi, b.avgRssi, 'dB')],
      !cap('air_stats') ? null : [t('ab_avg_snr'), a.avgSnr != null ? (a.avgSnr + ' dB') : '-', b.avgSnr != null ? (b.avgSnr + ' dB') : '-', diffNum(a.avgSnr, b.avgSnr, 'dB')],
      !cap('air_stats') ? null : [t('ab_retries'), a.retries != null ? String(a.retries) : '-', b.retries != null ? String(b.retries) : '-', diffNum(a.retries, b.retries, '')],
      [t('ab_temp'), a.temp != null ? (a.temp + ' °C') : '-', b.temp != null ? (b.temp + ' °C') : '-', diffNum(a.temp, b.temp, '°C')]
    ].filter(Boolean).forEach(function (row) {
      var tr = ce('tr');
      [[t('ab_metric'), row[0]], [t('ab_snap_a'), row[1]], [t('ab_snap_b'), row[2]], [t('ab_delta'), row[3]]].forEach(function (cell, idx) {
        var td = ce('td', idx > 0 ? 'mono' : '', cell[1]); td.dataset.label = cell[0]; tr.appendChild(td);
      });
      tb.appendChild(tr);
    });
  }

  function renderSecurity(d) {
    var sec = d.security, hl = d.health || {};
    if (sec) {
      var sc = $('sec-cards'); clearEl(sc);
      var tlsLabel = (sec.tls_key_type === 'ec') ? 'ECDSA P-256' : 'RSA-2048';
      var sshCnt = (sec.ssh_keys && sec.ssh_keys.length) || 0;
      [
        [t('sec_sysctl'), sec.sysctl_hardened ? t('hardened') : t('default_val'), sec.sysctl_hardened],
        [t('sec_ratelimit'), sec.ratelimit_active ? t('active') : t('inactive'), sec.ratelimit_active],
        [t('sec_drops'), sec.ssh_ratelimit_drops + ' / ' + sec.web_ratelimit_drops, true],
        [t('sec_tls'), sec.https_enabled ? tlsLabel : t('off'), sec.https_enabled && sec.tls_key_type === 'ec'],
        [t('sec_metrics'), sec.metrics_token_active ? t('prot_val') : t('tok_locked'), sec.metrics_token_active],
        [t('sec_rps'), sec.rps_enabled ? t('rps_cpu1') : t('off'), sec.rps_enabled]
      ].forEach(function (it) {
        var card = ce('article', 'card kpi');
        card.appendChild(ce('div', 'kpi-lbl', it[0]));
        card.appendChild(ce('div', 'kpi-val', it[1]));
        card.appendChild(ce('span', 'badge ' + (it[2] ? 'badge-ok' : 'badge-warn'), it[2] ? t('ok') : t('check')));
        sc.appendChild(card);
      });

      var kl = $('ssh-keys-list'); clearEl(kl);
      if (!sshCnt) {
        kl.appendChild(ce('div', 'muted', t('no_ssh_keys')));
      } else {
        (sec.ssh_keys || []).forEach(function (k, idx) {
          var row = ce('div', 'port-item');
          row.appendChild(ce('span', 'mono', k.type + ' (' + k.comment + ')'));
          var rm = ce('button', 'btn btn-sm btn-danger', t('remove')); rm.type = 'button';
          rm.addEventListener('click', function () {
            askConfirm(t('dlg_rm_ssh_t'), t('dlg_rm_ssh_b', { idx: idx + 1, comment: k.comment }), t('remove'))
              .then(function (yes) {
                if (!yes) return;
                callApi('manageSshKey', { action: 'remove', index: idx + 1 }).then(function (r) {
                  toast(r.ok ? t('toast_ssh_rm') : (r.error || t('failed')), !r.ok);
                  refreshAll(true);
                });
              });
          });
          row.appendChild(rm);
          kl.appendChild(row);
        });
      }

      $('tok-hint').textContent = t(sec.metrics_token_active ? 'tok_prot' : 'tok_locked');
      if ($('https-redir-en') && document.activeElement !== $('https-redir-en')) {
        $('https-redir-en').checked = (sec.redirect_https !== false);
      }

      if ($('tls-cert-info')) {
        var tci = sec.tls_cert;
        if (tci && tci.ok) {
          var tlsInfo = t('tls_info_line', {
            sub: tci.subject || '-',
            iss: tci.self_signed ? t('tls_info_self') : (tci.issuer || t('tls_info_trusted')),
            days: tci.days_left != null ? tci.days_left : '?',
            date: tci.not_after || '-'
          });
          if (tci.spki_sha256) tlsInfo += '\n' + t('tls_info_spki') + tci.spki_sha256;
          $('tls-cert-info').textContent = tlsInfo;
          $('tls-cert-info').style.whiteSpace = 'pre-wrap';
        } else {
          $('tls-cert-info').textContent = sec.https_enabled ? tlsLabel : t('off');
        }
      }

      if (sec.acme && $('acme-form')) {
        var ac = sec.acme, asl = $('acme-status-line');
        if (asl) {
          clearEl(asl);
          asl.appendChild(ce('span', 'badge ' + (ac.binary_present ? 'badge-ok' : 'badge-warn'), t(ac.binary_present ? 'acme_bin_ok' : 'acme_bin_missing')));
          asl.appendChild(ce('span', 'badge ' + (ac.running ? 'badge-warn' : 'badge-muted'), t(ac.running ? 'acme_running' : 'acme_idle')));
          if (ac.status && ac.status.message) {
            asl.appendChild(ce('span', 'badge ' + (ac.status.ok === false ? 'badge-bad' : 'badge-muted'), String(ac.status.stage || '') + ': ' + String(ac.status.message)));
          }
        }
        var acEditing = $('acme-form').contains(document.activeElement);
        if (!acEditing) {
          if ($('acme-en')) $('acme-en').checked = !!ac.enabled;
          if ($('acme-staging')) $('acme-staging').checked = !!ac.staging;
          if ($('acme-domain')) $('acme-domain').value = ac.domain || '';
          if ($('acme-email')) $('acme-email').value = ac.email || '';
          if ($('acme-provider')) $('acme-provider').value = ac.provider || 'cloudflare';
          if ($('acme-zone')) $('acme-zone').value = ac.zone_id || '';
          if ($('acme-webhook')) $('acme-webhook').value = ac.webhook_url || '';
          if ($('acme-prop')) $('acme-prop').value = String(ac.propagation_sec != null ? ac.propagation_sec : 20);
        }
        if ($('acme-token-badge')) {
          $('acme-token-badge').className = 'badge ' + (ac.has_token ? 'badge-ok' : 'badge-warn');
          $('acme-token-badge').textContent = t(ac.has_token ? 'acme_tok_set' : 'acme_tok_unset');
        }
        var curProv = ($('acme-provider') && $('acme-provider').value) || 'cloudflare';
        if ($('acme-zone-wrap')) $('acme-zone-wrap').hidden = (curProv !== 'cloudflare');
        if ($('acme-webhook-wrap')) $('acme-webhook-wrap').hidden = (curProv !== 'webhook');
        if ($('acme-run-btn')) $('acme-run-btn').disabled = (!ac.binary_present || !!ac.running);
      }

      if (sec.led_schedule && document.activeElement !== $('led-sched-en') &&
          document.activeElement !== $('led-off-h') && document.activeElement !== $('led-on-h')) {
        $('led-sched-en').checked = !!sec.led_schedule.enabled;
        $('led-off-h').value = String(sec.led_schedule.off_hour != null ? sec.led_schedule.off_hour : 23);
        $('led-on-h').value = String(sec.led_schedule.on_hour != null ? sec.led_schedule.on_hour : 7);
      }
    }

    var itb = $('inv-tbody'); clearEl(itb);
    var keys = ['thermal_guard', 'temp_ok', 'ppa_lan', 'ppa_wan', 'watchdog', 'steerd', 'mem_ok', 'overlay_ok', 'ucloud_stopped', 'cron_clean'];
    var ch = hl.checks || {};
    if (d.steering && !d.steering.enable) keys = keys.filter(function (k) { return k !== 'steerd'; });   // off by choice: nothing to check
    if (!cap('ppa')) keys = keys.filter(function (k) { return k !== 'ppa_lan' && k !== 'ppa_wan' && k !== 'ucloud_stopped' && k !== 'cron_clean'; });
    keys.forEach(function (k) {
      var tr = ce('tr');
      var td1 = ce('td', '', t('inv_' + k)); td1.dataset.label = t('th_invariant');
      var td2 = ce('td'); td2.dataset.label = t('th_state');
      td2.appendChild(ce('span', 'badge ' + (ch[k] ? 'badge-ok' : 'badge-bad'), ch[k] ? t('pass') : t('fail')));
      tr.appendChild(td1); tr.appendChild(td2); itb.appendChild(tr);
    });

    var rb = d.rollback || {};
    $('guard-status').textContent = rb.armed ? t('armed_rem', { sec: rb.remaining_sec }) : t('disarmed');
    $('guard-confirm-btn').disabled = !rb.armed;
    $('guard-rb-btn').disabled = !rb.armed;
  }

  // Lazy tabs: Processes & Logs
  function renderProcesses() {
    var q = $('proc-filter').value.trim().toLowerCase(), tb = $('proc-tbody'); clearEl(tb);
    var list = state.procs.filter(function (p) { return !q || p.cmd.toLowerCase().indexOf(q) !== -1 || String(p.pid) === q; });
    list.forEach(function (p) {
      var tr = ce('tr');
      [[t('th_pid'), p.pid, false], [t('th_state'), p.state, false], [t('th_rss'), p.vm_rss_kb, false], [t('th_vsz'), p.vm_size_kb, false], [t('th_cmd'), p.cmd, true]].forEach(function (v) {
        var td = ce('td', v[2] ? 'mono' : '', String(v[1])); td.dataset.label = v[0]; tr.appendChild(td);
      });
      tb.appendChild(tr);
    });
  }
  function renderLogsFiltered() {
    var q = $('log-filter').value.trim().toLowerCase();
    var hideDbg = !!($('log-hide-dbg') && $('log-hide-dbg').checked);
    var out = state.logs.filter(function (l) {
      if (hideDbg && l.indexOf('td_multiap_steer: DBG') !== -1) return false;
      return !q || l.toLowerCase().indexOf(q) !== -1;
    });
    $('log-out').textContent = out.length ? out.join('\n') : t('no_log_lines');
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
        [t('th_proto'), c.proto, false], [t('th_state'), c.state, false],
        [t('th_src'), c.src + ':' + c.sport, true], [t('th_dest'), c.dst + ':' + c.dport, true],
        [t('th_pkts'), String(c.packets), false], [t('th_bytes'), fmtBytes(c.bytes), false]
      ].forEach(function (v) {
        var td = ce('td', v[2] ? 'mono' : '', v[1]);
        td.dataset.label = v[0]; tr.appendChild(td);
      });
      tb.appendChild(tr);
    });
  }
  function renderNetworkData(r) {
    state.networkData = r;
    var rtb = $('rt-tbody'); clearEl(rtb);
    (r.routes || []).forEach(function (rt) {
      var tr = ce('tr');
      [[t('th_iface'), socketText(rt.iface), true], [t('th_dest'), rt.dest, true], [t('th_gw'), rt.gateway, true], [t('th_mask'), rt.mask, true], [t('th_metric'), String(rt.metric), false]].forEach(function (v) {
        var td = ce('td', v[2] ? 'mono' : '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
      });
      rtb.appendChild(tr);
    });
    var atb = $('arp-tbody'); clearEl(atb);
    (r.arp || []).forEach(function (a) {
      var tr = ce('tr'), ven = lookupVendor(a.mac);
      [[t('th_ip'), a.ip, true], [t('th_mac_ven'), a.mac + (ven ? ' (' + ven + ')' : ''), true], [t('th_hostname'), fmtClientHost(a.hostname) || '-', false], [t('th_device'), socketText(a.device), false]].forEach(function (v) {
        var td = ce('td', v[2] ? 'mono' : '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
      });
      atb.appendChild(tr);
    });
    var rt6tb = $('rt6-tbody');
    if (rt6tb) {
      clearEl(rt6tb);
      var r6 = r.routes6 || [];
      if (!r6.length) {
        var tr6e = ce('tr'), td6e = ce('td', 'muted', t('rt6_none')); td6e.colSpan = 4; tr6e.appendChild(td6e); rt6tb.appendChild(tr6e);
      } else {
        r6.forEach(function (rt) {
          var tr = ce('tr');
          [[t('th_iface'), socketText(rt.iface), true], [t('th_dest'), rt.dest, true], [t('th_gw'), rt.gateway, true], [t('th_metric'), String(rt.metric), false]].forEach(function (v) {
            var td = ce('td', v[2] ? 'mono' : '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
          });
          rt6tb.appendChild(tr);
        });
      }
    }
    var ndptb = $('ndp-tbody');
    if (ndptb) {
      clearEl(ndptb);
      var n6 = r.neigh6 || [];
      if (!n6.length) {
        var trne = ce('tr'), tdne = ce('td', 'muted', t('ndp_none')); tdne.colSpan = 4; trne.appendChild(tdne); ndptb.appendChild(trne);
      } else {
        n6.forEach(function (n) {
          var tr = ce('tr'), ven = lookupVendor(n.mac);
          var stTxt = n.state + (n.router ? ' (router)' : '');
          [[t('th_ipv6'), n.ip, true], [t('th_mac_ven'), n.mac + (ven ? ' (' + ven + ')' : ''), true], [t('th_hostname'), fmtClientHost(n.hostname) || '-', false], [t('th_state'), stTxt, false]].forEach(function (v) {
            var td = ce('td', v[2] ? 'mono' : '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
          });
          ndptb.appendChild(tr);
        });
      }
    }
    var ct = r.conntrack || {};
    $('ct-summary').textContent = (ct.total || 0) + ' / ' + (ct.max || 0);
    state.conntrack = ct.entries || [];
    renderConntrack();
    var ig = $('ifaces-grid'); clearEl(ig);
    (r.interfaces || []).forEach(function (inf) {
      var card = ce('article', 'card');
      card.appendChild(ce('h2', '', inf.name + ' (' + socketText(inf.device) + ')'));
      card.appendChild(ce('div', 'mono', 'IP: ' + inf.ipaddr + ' / ' + inf.netmask + ' • Proto: ' + inf.proto));
      if (inf.ipv6_addrs && inf.ipv6_addrs.length) {
        card.appendChild(ce('div', 'muted mono', 'IPv6: ' + inf.ipv6_addrs.join(', ')));
      }
      card.appendChild(ce('div', 'muted mono', 'GW: ' + inf.gateway + ' • DNS: ' + inf.dns));
      card.appendChild(ce('div', 'muted mono', t('lbl_ports') + ' ' + socketText(inf.ifname) + ' • MAC: ' + inf.macaddr));
      card.appendChild(ce('div', 'muted', 'RX: ' + fmtBytes(inf.rx_bytes) + ' (' + inf.rx_packets + ' pkts) • TX: ' + fmtBytes(inf.tx_bytes) + ' (' + inf.tx_packets + ' pkts)'));
      ig.appendChild(card);
    });
    var db = $('dns-badges'), ds = r.dns_services || {}; clearEl(db);
    db.appendChild(ce('span', 'badge ' + (ds.dnsmasq_running ? 'badge-neutral' : ''), 'dnsmasq: ' + (ds.dnsmasq_running ? 'ON' : 'OFF') + ' ' + t(ds.dnsmasq_enabled ? 'enabled_paren' : 'ap_off_paren')));
    db.appendChild(ce('span', 'badge ' + (ds.doh_running ? 'badge-neutral' : ''), 'https-dns-proxy: ' + (ds.doh_running ? 'ON' : 'OFF') + ' ' + t(ds.doh_enabled ? 'enabled_paren' : 'ap_off_paren')));
    db.appendChild(ce('span', 'badge', t('upstream_dns') + ' ' + (ds.upstream_dns || '-')));
    if (document.activeElement !== $('dns-in')) $('dns-in').value = (ds.upstream_dns && ds.upstream_dns !== '-') ? ds.upstream_dns : '';

    var lanForm = $('lan-cfg-form');
    if (lanForm && !lanForm.contains(document.activeElement)) {
      var lan = (r.interfaces || []).filter(function (x) { return x.name === 'lan'; })[0];
      if (lan) {
        $('lan-proto').value = (lan.proto === 'dhcp') ? 'dhcp' : 'static';
        $('lan-ip').value = (lan.ipaddr && lan.ipaddr !== '-') ? lan.ipaddr : '';
        $('lan-mask').value = (lan.netmask && lan.netmask !== '-') ? lan.netmask : '255.255.255.0';
        $('lan-gw').value = (lan.gateway && lan.gateway !== '-') ? lan.gateway : '';
        $('lan-dns').value = (lan.dns && lan.dns !== '-') ? lan.dns : '';
        var isDhcp = ($('lan-proto').value === 'dhcp');
        $('lan-ip').disabled = isDhcp; $('lan-mask').disabled = isDhcp; $('lan-gw').disabled = isDhcp;
      }
    }
    // Router mode needs dnsmasq, an optional package (flash space): offer it only when it is installed.
    var noDnsmasq = (ds.dnsmasq_available === false);
    var rtOpt = $('dm-mode') && $('dm-mode').querySelector('option[value="router"]');
    if (rtOpt) { rtOpt.disabled = noDnsmasq; rtOpt.hidden = noDnsmasq; }
    if ($('wiz-card-router')) $('wiz-card-router').hidden = noDnsmasq;
    if (r.device_mode) hydrateDeviceModeForm(r.device_mode, false);
    var v6Form = $('ipv6-cfg-form');
    if (v6Form && r.ipv6_config && !v6Form.contains(document.activeElement)) {
      var v6 = r.ipv6_config;
      $('ipv6-mode').value = v6.mode || 'slaac';
      $('ipv6-addr').value = v6.ip6addr || '';
      $('ipv6-gw').value = v6.ip6gw || '';
      $('ipv6-ra').checked = (v6.accept_ra !== false);
      var isStaticV6 = ($('ipv6-mode').value === 'static');
      $('ipv6-addr').disabled = !isStaticV6;
      $('ipv6-gw').disabled = !isStaticV6;
      $('ipv6-ra').disabled = ($('ipv6-mode').value === 'disabled');
    }

    var htb = $('hosts-tbody'); clearEl(htb);
    (r.static_hosts || []).forEach(function (h) {
      var tr = ce('tr');
      var td1 = ce('td', 'mono', h.ip); td1.dataset.label = t('th_ip');
      var td2 = ce('td', 'mono', h.names); td2.dataset.label = t('th_hostnames');
      tr.appendChild(td1); tr.appendChild(td2); htb.appendChild(tr);
    });
  }
  function syncDeviceModeFields() {
    var mode = ($('dm-mode') && $('dm-mode').value) || 'ap';
    var isRt = (mode === 'router');
    if ($('dm-ap-fields')) $('dm-ap-fields').hidden = isRt;
    if ($('dm-router-fields')) $('dm-router-fields').hidden = !isRt;
    if ($('dm-router-warn')) $('dm-router-warn').hidden = !isRt;
    var apDhcp = ($('dm-ap-proto') && $('dm-ap-proto').value === 'dhcp');
    ['dm-ap-ip', 'dm-ap-mask', 'dm-ap-gw'].forEach(function (id) { if ($(id)) $(id).disabled = apDhcp; });
    var wanProtoVal = ($('dm-wan-proto') && $('dm-wan-proto').value) || 'dhcp';
    if ($('dm-wan-static')) $('dm-wan-static').hidden = (wanProtoVal !== 'static');
    if ($('dm-wan-pppoe')) $('dm-wan-pppoe').hidden = (wanProtoVal !== 'pppoe');
    if ($('dm-topo-preview')) {
      if (!isRt) {
        $('dm-topo-preview').textContent = t('dm_topo_ap');
      } else {
        var wv = Number($('dm-wan-vlan') && $('dm-wan-vlan').value) || 0;
        var lv = Number($('dm-lan-vlan') && $('dm-lan-vlan').value) || 0;
        var wanIf = socketText((wv > 0) ? ('eth1.' + wv) : 'eth1');
        var lanIf = (wv > 0 && lv > 0) ? socketText('Wi-Fi + eth1.' + lv) : 'Wi-Fi (br-lan)';
        $('dm-topo-preview').textContent = t('dm_topo_rt', { wan: wanIf, lan: lanIf });
      }
    }
  }

  function hydrateDeviceModeForm(dm, force) {
    var form = $('mode-cfg-form'), mb = $('mode-badges');
    if (mb && dm) {
      clearEl(mb);
      mb.appendChild(ce('span', 'badge badge-neutral', dm.mode === 'router' ? t('dm_badge_rt') : t('dm_badge_ap')));
      mb.appendChild(ce('span', 'badge', 'WAN: ' + (dm.mode === 'router' ? (socketText(dm.wan_ifname || 'eth1') + ' (' + (dm.wan_proto || 'dhcp').toUpperCase() + ')') : 'Bridge (LAN0/PoE)')));
      mb.appendChild(ce('span', 'badge ' + (dm.dhcp_enabled ? 'badge-neutral' : ''), t('dm_badge_dhcp', { st: dm.dhcp_enabled ? 'ON' : 'OFF' })));
      if (state.modeStatus && state.modeStatus.ok) {
        mb.appendChild(ce('span', 'badge ' + (state.modeStatus.sta_supported ? 'badge-ok' : ''), 'STA: ' + (state.modeStatus.sta_supported ? 'OK' : '—')));
      } else if (!state.modeStatusFetched) {
        state.modeStatusFetched = true;
        callApi('getModeStatus').then(function (ms) {
          if (ms && ms.ok) {
            state.modeStatus = ms;
            hydrateDeviceModeForm(dm, false);
          }
        }).catch(function () {});
      }
    }
    if (!form || !dm) return;
    // Never overwrite the user's unsaved edits with polled values (the 3 s refresh used to
    // reset a freshly selected "router" mode back to "ap" as soon as focus left the form).
    if (!force && (state.dmDirty || form.contains(document.activeElement))) return;
    state.dmDirty = false;
    $('dm-mode').value = (dm.mode === 'router') ? 'router' : 'ap';
    $('dm-ap-proto').value = (dm.lan_proto === 'dhcp') ? 'dhcp' : 'static';
    $('dm-ap-ip').value = dm.lan_ip || '';
    $('dm-ap-mask').value = dm.lan_mask || '255.255.255.0';
    $('dm-ap-gw').value = dm.lan_gw || '';
    $('dm-ap-dns').value = dm.lan_dns || '';
    $('dm-wan-proto').value = (dm.wan_proto === 'static' || dm.wan_proto === 'pppoe') ? dm.wan_proto : 'dhcp';
    $('dm-wan-vlan').value = String(dm.wan_vlan || 0);
    $('dm-lan-vlan').value = String(dm.lan_vlan || 0);
    $('dm-wan-ip').value = dm.wan_ip || '';
    $('dm-wan-mask').value = dm.wan_mask || '255.255.255.0';
    $('dm-wan-gw').value = dm.wan_gw || '';
    $('dm-wan-dns').value = dm.wan_dns || '';
    $('dm-lan-ip').value = (dm.mode === 'router' && dm.lan_ip) ? dm.lan_ip : '192.168.10.1';
    $('dm-lan-mask').value = dm.lan_mask || '255.255.255.0';
    $('dm-dhcp-start').value = String(dm.dhcp_start || 100);
    $('dm-dhcp-limit').value = String(dm.dhcp_limit || 150);
    syncDeviceModeFields();
  }

  function loadNetworkAndRoutes() {
    callApi('getNetworkOverview').then(renderNetworkData).catch(function () {});
    loadHardwareOverview();
  }

  function renderHardwareOverview(r) {
    state.hwData = r;
    var hb = $('hw-gswip-badges');
    if (hb) {
      clearEl(hb);
      var st = r.gswip_storm || {}, q = r.gswip_qos || {}, eip = r.crypto_eip97 || {};
      if (cap('ppa')) hb.appendChild(ce('span', 'badge ' + (eip.loaded ? 'badge-neutral' : ''), 'EIP-97 IPSec: ' + (eip.loaded ? 'Ready' : 'Off') + ' (IRQ: ' + (eip.irq_total || 0) + ')'));
      if (cap('ppa')) hb.appendChild(ce('span', 'badge', 'GSWIP QoS Mode: ' + (q.class_mode || 0) + ' / Class: ' + (q.traffic_class || 0)));
      hb.appendChild(ce('span', 'badge ' + (st.broadcast ? 'badge-neutral' : ''), t('storm_bc') + ': ' + t(st.broadcast ? 'enabled' : 'disabled')));
      hb.appendChild(ce('span', 'badge ' + (st.multicast ? 'badge-neutral' : ''), t('storm_mc') + ': ' + t(st.multicast ? 'enabled' : 'disabled')));
    }
    if ($('storm-bc') && document.activeElement !== $('storm-bc')) $('storm-bc').checked = !!(r.gswip_storm && r.gswip_storm.broadcast);
    if ($('storm-mc') && document.activeElement !== $('storm-mc')) $('storm-mc').checked = !!(r.gswip_storm && r.gswip_storm.multicast);

    var gtb = $('gswip-mac-tbody');
    if (gtb) {
      clearEl(gtb);
      (r.gswip_macs || []).forEach(function (m) {
        var tr = ce('tr');
        [
          ['MAC', m.mac, true],
          [t('th_port'), socketText(m.port_label) || ('Port ' + m.port), false],
          [t('th_ip'), m.ip || '-', true],
          [t('th_hostname'), fmtClientHost(m.hostname) || '-', true],
          [t('th_age'), String(m.age || 0) + 's', false],
          [t('th_state'), m.is_static ? t('static_lbl') : t('dyn_lbl'), false]
        ].forEach(function (v) {
          var td = ce('td', v[2] ? 'mono' : '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
        });
        gtb.appendChild(tr);
      });
    }
    if ($('btn-mode-sel') && document.activeElement !== $('btn-mode-sel')) {
      $('btn-mode-sel').value = r.button_mode || 'led_stealth';
    }
    var am = r.ap_modules || {};
    if ($('apmod-summary')) {
      $('apmod-summary').textContent = t('apmod_status', { n: am.loaded_count || 0, kb: am.reclaimable_kb || 0 });
    }
    if ($('apmod-reclaim-btn')) {
      $('apmod-reclaim-btn').disabled = !(am.loaded_count > 0);
    }

    var tl = r.tx_limit || {};
    var txb = $('txlim-badges');
    if (txb) {
      clearEl(txb);
      if (tl.live_24_dbm != null) {
        txb.appendChild(ce('span', 'badge ' + (tl.live_24_dbm <= (tl.eu_24_max || 20) ? 'badge-ok' : 'badge-warn'),
          t('txlim_live_24', { dbm: tl.live_24_dbm })));
      }
      if (tl.live_5_dbm != null) {
        txb.appendChild(ce('span', 'badge ' + (tl.live_5_dbm <= (tl.eu_5_max || 23) ? 'badge-ok' : 'badge-warn'),
          t('txlim_live_5', { dbm: tl.live_5_dbm })));
      }
    }
    if ($('txlim-form') && $('txlim-form').dataset.dirty !== '1' && !$('txlim-form').contains(document.activeElement)) {
      if ($('txlim-24') && tl.tx24 != null) $('txlim-24').value = String(tl.tx24 || 0);
      if ($('txlim-5') && tl.tx5 != null) $('txlim-5').value = String(tl.tx5 || 0);
    }

    var cf = r.cpufreq || {}, rft = r.rf_thermals || {}, cpb = $('cpu-prof-badges');
    if (cpb) {
      clearEl(cpb);
      if (cf.throttled) cpb.appendChild(ce('span', 'badge badge-warn', t('cpu_throttled', { mhz: cf.max_mhz })));
      if (cf.cur_mhz) {
        cpb.appendChild(ce('span', 'badge badge-ok',
          t('cpu_clk_badge', { mhz: cf.cur_mhz, gov: cf.governor || '-' })));
      }
      var thFallback = (state.lastData && state.lastData.thermal) || {};
      var socC = rft.soc_c != null ? rft.soc_c : (thFallback.soc_temp_c != null ? thFallback.soc_temp_c : thFallback.temp_c);
      var rf24C = rft.rf24_c != null ? rft.rf24_c : thFallback.rf24_temp_c;
      var rf5C = rft.rf5_c != null ? rft.rf5_c : thFallback.rf5_temp_c;
      if (socC != null) cpb.appendChild(ce('span', 'badge ' + (socC < 90 ? 'badge-ok' : 'badge-warn'), t('th_soc_badge', { c: socC })));
      if (rf24C != null) cpb.appendChild(ce('span', 'badge ' + (rf24C < 95 ? 'badge-ok' : 'badge-warn'), t('th_rf24_badge', { c: rf24C })));
      if (rf5C != null) cpb.appendChild(ce('span', 'badge ' + (rf5C < 95 ? 'badge-ok' : 'badge-warn'), t('th_rf5_badge', { c: rf5C })));
    }
    if ($('cpu-prof-sel') && (!$('cpu-prof-form') || ($('cpu-prof-form').dataset.dirty !== '1' && !$('cpu-prof-form').contains(document.activeElement))) && cf.profile) {
      var defOpt = $('cpu-prof-sel').querySelector('option[value="default"]');
      if (defOpt) defOpt.hidden = cf.profile !== 'default';
      $('cpu-prof-sel').value = cf.profile;
    }
    if ($('cpu-prof-na') && cf.available != null) {
      $('cpu-prof-na').hidden = cf.available;
      $('cpu-prof-form').hidden = !cf.available;
    }
  }
  function loadHardwareOverview() {
    callApi('getHardwareOverview').then(renderHardwareOverview).catch(function () {});
  }

  function renderFirewallData(r) {
    state.firewallData = r;
    var fd = $('fw-defaults'), df = r.defaults || {}; clearEl(fd);
    fd.appendChild(ce('span', 'badge', t('th_input') + ': ' + (df.input || '-')));
    fd.appendChild(ce('span', 'badge', t('th_output') + ': ' + (df.output || '-')));
    fd.appendChild(ce('span', 'badge', t('th_forward') + ': ' + (df.forward || '-')));
    fd.appendChild(ce('span', 'badge ' + (df.syn_flood ? 'badge-neutral' : ''), 'SYN Flood: ' + (df.syn_flood ? 'ON' : 'OFF')));

    var ztb = $('fwz-tbody'); clearEl(ztb);
    (r.zones || []).forEach(function (z) {
      var tr = ce('tr');
      [[t('th_zone'), z.name], [t('th_networks'), z.network], [t('th_input'), z.input], [t('th_output'), z.output], [t('th_forward'), z.forward], [t('th_masq'), z.masq ? t('yes') : t('no')]].forEach(function (v) {
        var td = ce('td', '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
      });
      ztb.appendChild(tr);
    });
    var rtb = $('fwr-tbody'); clearEl(rtb);
    (r.forwardings || []).forEach(function (f) {
      var tr = ce('tr');
      [[t('th_rule_fwd'), 'Forward: ' + f.src + ' → ' + f.dest], [t('th_src_zone'), f.src], [t('th_proto_port'), 'all'], [t('th_target'), 'ACCEPT']].forEach(function (v) {
        var td = ce('td', '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
      });
      rtb.appendChild(tr);
    });
    (r.rules || []).forEach(function (rl) {
      var tr = ce('tr');
      [[t('th_rule_fwd'), rl.name], [t('th_src_zone'), rl.src], [t('th_proto_port'), rl.proto + ':' + rl.dest_port], [t('th_target'), rl.target]].forEach(function (v) {
        var td = ce('td', '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
      });
      rtb.appendChild(tr);
    });
    $('fw-raw').textContent = (r.ratelimit_raw || '') + '\n\n' + (r.synflood_raw || '');
  }
  function loadFirewallTab() {
    callApi('getFirewallOverview').then(renderFirewallData).catch(function () {});
  }

  function renderServicesTable() {
    var q = $('svc-filter').value.trim().toLowerCase(), tb = $('svc-tbody'); clearEl(tb);
    state.services.filter(function (s) { return !q || s.name.toLowerCase().indexOf(q) !== -1; }).forEach(function (s) {
      var tr = ce('tr');
      var tdN = ce('td', 'mono', s.name); tdN.dataset.label = t('th_service');
      var tdE = ce('td'); tdE.dataset.label = t('th_startup');
      tdE.appendChild(ce('span', 'badge ' + (s.enabled ? 'badge-neutral' : ''), t(s.enabled ? 'enabled' : 'disabled')));
      var tdR = ce('td'); tdR.dataset.label = t('th_state');
      tdR.appendChild(ce('span', 'badge ' + (s.running ? 'badge-ok' : ''), t(s.running ? 'running_state' : (s.oneshot ? 'oneshot_state' : 'stopped_state'))));
      var tdA = ce('td'); tdA.dataset.label = t('th_actions');
      var rw = ce('div', 'row-gap');
      var actBtn = function (lbl, act, cls) {
        var b = ce('button', 'btn btn-sm ' + (cls || ''), lbl); b.type = 'button';
        b.addEventListener('click', function () {
          callApi('serviceAction', { name: s.name, action: act }).then(function (r) {
            toast(r.ok ? (s.name + ': ' + act + ' OK') : (r.error || t('failed')), !r.ok);
            loadSystemTab();
          });
        });
        return b;
      };
      rw.appendChild(actBtn(t('btn_restart'), 'restart'));
      if (s.protected) {
        rw.appendChild(ce('span', 'badge badge-warn', t('protected')));
      } else {
        rw.appendChild(actBtn(t(s.running ? 'btn_stop' : 'btn_start'), s.running ? 'stop' : 'start'));
        rw.appendChild(actBtn(t(s.enabled ? 'btn_disable' : 'btn_enable'), s.enabled ? 'disable' : 'enable'));
      }
      tdA.appendChild(rw);
      [tdN, tdE, tdR, tdA].forEach(function (c) { tr.appendChild(c); });
      tb.appendChild(tr);
    });
  }

  // The time zone of this computer as the router writes it (POSIX, "CET-1CEST,M3.5.0,M10.5.0/3"). Null when no rule
  // of this form gives the changes of this year and of the next three.
  function computerTz() {
    var year = new Date().getFullYear(), HALF = 1800000;
    var offset = function (at) { return -new Date(at).getTimezoneOffset(); };
    var pad = function (n) { return (n < 10 ? '0' : '') + n; };
    var hm = function (min) { var a = Math.abs(min), m = a % 60; return (min < 0 ? '-' : '') + Math.floor(a / 60) + (m ? ':' + pad(m) : ''); };
    var name = function (at) {
      var p = new Intl.DateTimeFormat('en-GB', { timeZoneName: 'short' }).formatToParts(new Date(at)).filter(function (x) { return x.type === 'timeZoneName'; })[0];
      var o = offset(at), a = Math.abs(o);
      if (p && /^[A-Z]{3,5}$/.test(p.value)) return p.value;
      return '<' + (o < 0 ? '-' : '+') + pad(Math.floor(a / 60)) + (a % 60 ? pad(a % 60) : '') + '>';
    };
    // [{ at, from, to }]: the changes of one year, to the half hour
    var changes = function (y) {
      var out = [], end = Date.UTC(y + 1, 0, 1), prev = offset(Date.UTC(y, 0, 1));
      for (var at = Date.UTC(y, 0, 1); at < end; at += HALF) {
        var now = offset(at);
        if (now !== prev) { out.push({ at: at, from: prev, to: now }); prev = now; }
      }
      return out;
    };
    // Month, day of the week, minute of the day (by the clock before the change) and the weeks of the month it may be: 5 is the last
    var rule = function (c) {
      var d = new Date(c.at + c.from * 60000), day = d.getUTCDate(), w = Math.ceil(day / 7);
      var last = day + 7 > new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0)).getUTCDate();
      return { key: [d.getUTCMonth() + 1, d.getUTCDay(), d.getUTCHours() * 60 + d.getUTCMinutes()].join(), weeks: last ? (w < 5 ? [5, w] : [5]) : [w] };
    };
    var now = Date.now(), years = [0, 1, 2, 3].map(function (i) { return changes(year + i); });
    if (years.every(function (c) { return !c.length; })) return name(now) + hm(-offset(now));
    if (!years.every(function (c) { return c.length === 2 && c[0].from === c[1].to && c[0].to === c[1].from; })) return null;
    var up = years.map(function (c) { return c[0].to > c[0].from ? c[0] : c[1]; }), down = years.map(function (c) { return c[0].to > c[0].from ? c[1] : c[0]; });
    var text = function (list) {
      var r = list.map(rule), weeks = r[0].weeks.filter(function (w) { return r.every(function (x) { return x.weeks.indexOf(w) >= 0; }); });
      if (!weeks.length || r.some(function (x) { return x.key !== r[0].key; })) return null;
      var k = r[0].key.split(',');
      return ',M' + k[0] + '.' + weeks[0] + '.' + k[1] + (Number(k[2]) === 120 ? '' : '/' + hm(Number(k[2])));
    };
    var a = text(up), b = text(down), std = up[0].from, dst = up[0].to;
    if (!a || !b) return null;
    return name(down[0].at + 86400000) + hm(-std) + name(up[0].at + 86400000) + (dst === std + 60 ? '' : hm(-dst)) + a + b;
  }

  // The schedules and the logs follow the clock of the router: say it when its time zone is not the one of this computer
  function renderClockHint(z) {
    var m = /^([+-])(\d\d)(\d\d)$/.exec(z || ''), now = new Date();
    var router = m ? (m[1] === '-' ? -1 : 1) * (Number(m[2]) * 60 + Number(m[3])) : null;
    var differs = router !== null && router !== -now.getTimezoneOffset();
    var hhmm = function (d) { return d.toISOString().slice(11, 16); };
    document.querySelectorAll('.tz-hint').forEach(function (el) {
      el.hidden = !differs;
      if (differs) el.querySelector('span').textContent = t('tz_differs', { r: hhmm(new Date(now.getTime() + router * 60000)), c: hhmm(new Date(now.getTime() - now.getTimezoneOffset() * 60000)) });
    });
  }

  function renderSystemData(r) {
    state.systemData = r;
    var sm = $('sys-meta'); clearEl(sm);
    sm.appendChild(ce('span', 'badge', t('lbl_host') + ' ' + r.hostname));
    sm.appendChild(ce('span', 'badge', 'TZ: ' + r.timezone));
    sm.appendChild(ce('span', 'badge', t('lbl_log') + ' ' + r.log_size_kb + ' KiB'));
    sm.appendChild(ce('span', 'badge', 'NTP: ' + r.ntp_servers));

    var sec = (state.lastData && state.lastData.security) || {}, tb = $('tune-badges'); clearEl(tb);
    [
      ['tune_rps', sec.rps_enabled],
      ['tune_reboot', sec.sched_reboot_off],
      ['tune_scan', sec.bg_scan_off],
      ['tune_ecdsa', sec.tls_key_type === 'ec'],
      ['tune_sysctl', sec.sysctl_hardened]
    ].filter(function (it) { return cap('ppa') || (it[0] !== 'tune_reboot' && it[0] !== 'tune_scan'); }).forEach(function (it) {
      tb.appendChild(ce('span', 'badge ' + (it[1] ? 'badge-ok' : 'badge-warn'), t(it[0]) + ': ' + (it[1] ? 'ON' : 'OFF')));
    });

    if (document.activeElement !== $('cron-edit')) $('cron-edit').value = (r.cron || []).join('\n');
    if (document.activeElement !== $('sys-host') && document.activeElement !== $('sys-tz') && document.activeElement !== $('sys-logsz')) {
      $('sys-host').value = r.hostname || 'i29';
      $('sys-tz').value = r.timezone || 'UTC';
      $('sys-logsz').value = String(r.log_size_kb || 128);
    }
    if ($('sys-logip') && document.activeElement !== $('sys-logip')) $('sys-logip').value = r.log_ip || '';
    if ($('sys-logport') && document.activeElement !== $('sys-logport')) $('sys-logport').value = String(r.log_port || 514);
    if ($('sys-logproto') && document.activeElement !== $('sys-logproto')) $('sys-logproto').value = r.log_proto || 'udp';
    if ($('sys-ntp-en') && document.activeElement !== $('sys-ntp-en')) $('sys-ntp-en').checked = r.ntp_enabled !== false;
    if ($('sys-ntp-srv') && document.activeElement !== $('sys-ntp-srv')) $('sys-ntp-srv').value = (r.ntp_servers && r.ntp_servers !== '-') ? r.ntp_servers : '';
    state.services = r.services || [];
    renderServicesTable();
    $('wh-hint').textContent = r.webhook_url_set ? t('wh_active', { preview: r.webhook_preview }) : t('wh_off');
    renderNasBackup(r.nas_backup);
  }
  // The Backup sub-panel sits in the Security tab: its webhook and NAS lines come from getSystemOverview.
  function loadBackupCards() {
    callApi('getSystemOverview').then(function (r) {
      if (!r) return;
      $('wh-hint').textContent = r.webhook_url_set ? t('wh_active', { preview: r.webhook_preview }) : t('wh_off');
      renderNasBackup(r.nas_backup);
    }).catch(function () {});
  }
  function renderNasBackup(nb) {
    var h = $('nas-hint'); if (!h || !nb) return;
    if (!nb.exporter) { h.textContent = t('nas_no_tool'); return; }
    if (!nb.enabled) { h.textContent = t('nas_st_off'); return; }
    var last = nb.last_pull > 0 ? new Date(nb.last_pull * 1000).toLocaleString() : t('nas_never');
    h.textContent = t('nas_st_on', { key: nb.key_type + ' ...' + nb.key_tail, last: last });
  }
  function renderDaemonStats() {
    var db = $('daemon-badges'), dm = $('daemon-meta');
    if (!db || !dm) return;
    clearEl(db);
    var s = state.daemonStats;
    if (!s) {
      db.appendChild(ce('span', 'badge badge-warn', t('daemon_unavail')));
      dm.textContent = '-';
      return;
    }
    var intervalSec = ((s.fast_interval_ms || 2500) / 1000).toFixed(1);
    db.appendChild(ce('span', 'badge badge-neutral', 'v' + (s.version || '?') + ' • ' + (s.rss_kb || 0) + ' KiB'));
    db.appendChild(ce('span', 'badge ' + (s.idle_mode ? '' : 'badge-neutral'), t(s.idle_mode ? 'daemon_mode_idle' : 'daemon_mode_active', { s: intervalSec })));
    db.appendChild(ce('span', 'badge', t('daemon_ring', { n: s.hist_count || 0, cap: s.hist_capacity || 2880 })));
    db.appendChild(ce('span', 'badge', t('daemon_lat', { avg: s.avg_fast_ms != null ? s.avg_fast_ms : '-', last: s.last_fast_ms != null ? Number(s.last_fast_ms).toFixed(1) : '-' })));
    db.appendChild(ce('span', 'badge', t('daemon_prom', { w: s.prom_writes || 0, age: s.prom_age_sec != null ? s.prom_age_sec : 0 })));
    if (s.nl80211_zero_fork != null) {
      db.appendChild(ce('span', 'badge ' + (s.nl80211_zero_fork ? 'badge-neutral' : 'badge-warn'),
        s.nl80211_zero_fork ? t('daemon_nl_on') : t('daemon_nl_fb', { n: s.fast_forks || 2 })));
    }
    if (s.gswip_direct_ioctl || (s.caps && s.caps.gswip_ioctl)) {
      db.appendChild(ce('span', 'badge badge-neutral', t('daemon_gswip_ioctl')));
    }
    if (s.caps) {
      ['mtlk', 'ppa', 'gswip', 'eip97'].forEach(function (k) {
        if (s.caps[k]) db.appendChild(ce('span', 'badge badge-neutral', k.toUpperCase()));
      });
    }
    dm.textContent = t('daemon_meta_line', {
      up: fmtDur(s.uptime_sec || 0),
      ft: s.fast_ticks || 0,
      mt: s.med_ticks || 0,
      st: s.slow_ticks || 0,
      rf: s.rpc_get_fast || 0,
      rh: s.rpc_get_history || 0,
      rs: s.rpc_get_stats || 0
    });
  }
  function loadDaemonStats() {
    if (!state.sid) return;
    ubusRpc(state.sid, 'i29prod', 'getStats').then(function (res) {
      state.daemonStats = res && res.data ? res.data : null;
      renderDaemonStats();
      if (state.lastData) renderOverview(state.lastData);
    }).catch(function () {
      state.daemonStats = null;
      renderDaemonStats();
    });
  }
  function loadPacketData() {
    var tb = $('pkt-data-body');
    if (!tb) return;
    callApi('getPacketData').then(function (r) {
      if (!r || !r.ok || !Array.isArray(r.interfaces)) return;
      clearEl(tb);
      r.interfaces.forEach(function (row) {
        var tr = document.createElement('tr');
        [row.iface, String(row.rx_packets || 0), String(row.tx_packets || 0), fmtBytes(row.rx_bytes || 0), fmtBytes(row.tx_bytes || 0),
          String((row.rx_errors || 0) + (row.tx_errors || 0)), String((row.rx_dropped || 0) + (row.tx_dropped || 0))].forEach(function (val) {
          tr.appendChild(ce('td', 'mono', val));
        });
        tb.appendChild(tr);
      });
    }).catch(function () {});
  }
  function loadSystemTab() {
    callApi('getSystemOverview').then(renderSystemData).catch(function () {});
    loadHardwareOverview();
    loadDaemonStats();
    loadPacketData();
  }

  function renderWalkTest(d) {
    var sel = $('wt-client-sel'), rEl = $('wt-rssi'), stEl = $('wt-stats'), svg = $('wt-spark');
    if (!sel || !rEl || !stEl || !svg || !d) return;
    var stas = d.stations || [], names = getSavedNames();
    clearEl(sel);
    if (!stas.length) {
      rEl.textContent = '-- dBm'; rEl.className = 'wt-rssi';
      $('wt-bar').style.width = '0%';
      stEl.textContent = t('wt_no_client');
      clearEl(svg);
      return;
    }
    var hasSel = stas.some(function (s) { return s.mac === state.wtMac; });
    if (!hasSel) { state.wtMac = stas[0].mac; state.wtHist = []; }
    stas.forEach(function (s) {
      var o = document.createElement('option');
      o.value = s.mac;
      var host = fmtClientHost(s.hostname);
      o.textContent = (names[s.mac] || host || s.mac) + ' (' + (s.signal != null ? s.signal : -99) + ' dBm)';
      if (s.mac === state.wtMac) o.selected = true;
      sel.appendChild(o);
    });
    var cur = stas.filter(function (s) { return s.mac === state.wtMac; })[0] || stas[0];
    var sig = cur.signal != null ? cur.signal : -99;
    state.wtHist.push(sig);
    if (state.wtHist.length > 60) state.wtHist.shift();
    var minV = sig, maxV = sig, sumV = 0;
    state.wtHist.forEach(function (v) { if (v < minV) minV = v; if (v > maxV) maxV = v; sumV += v; });
    var avgV = Math.round(sumV / state.wtHist.length);
    rEl.textContent = sig + ' dBm';
    rEl.className = 'wt-rssi ' + (sig >= -65 ? 'is-ok' : (sig >= -78 ? 'is-warn' : 'is-bad'));
    $('wt-bar').style.width = Math.max(0, Math.min(100, Math.round((sig + 95) * 2))) + '%';
    var rf = cur._rf || calcRfHealth(cur, Date.now());
    var scEl = $('wt-score'); scEl.className = 'badge ' + rf.cls; scEl.textContent = t('rf_score_lbl', { s: rf.score });
    $('wt-snr').textContent = cur.snr_db > 0 ? 'SNR: ' + cur.snr_db + ' dB' : '';
    $('wt-phy').textContent = (cur.tx_mbps > 0 ? cur.tx_mbps + ' Mbps' : (cur.tx_bitrate || '-'));
    $('wt-band').textContent = (cur.band || '-') + (cur.ip ? ' • ' + cur.ip : '');
    stEl.textContent = t('wt_stats_fmt', { min: minV, avg: avgV, max: maxV, n: state.wtHist.length });
    var ns = 'http://www.w3.org/2000/svg', W = 360, H = 80, pad = 6;
    clearEl(svg);
    if (state.wtHist.length >= 2) {
      var pts = state.wtHist.map(function (v, idx) {
        var x = state.wtHist.length > 1 ? (idx * W / (state.wtHist.length - 1)) : W;
        var pct = Math.max(0, Math.min(1, (v + 95) / 65));
        var y = H - pad - pct * (H - 2 * pad);
        return x.toFixed(1) + ',' + y.toFixed(1);
      }).join(' ');
      var pl = document.createElementNS(ns, 'polyline');
      pl.setAttribute('fill', 'none'); pl.setAttribute('stroke', '#2da44e');
      pl.setAttribute('stroke-width', '2.5'); pl.setAttribute('points', pts);
      svg.appendChild(pl);
    }
  }

  // ISO/IEC 18004 Byte-mode EC-L QR Code SVG Generator (Versions 1-10)
  function makeQrSvg(text) {
    var utf8 = unescape(encodeURIComponent(text));
    var bytes = [];
    for (var i = 0; i < utf8.length; i++) bytes.push(utf8.charCodeAt(i) & 255);
    var SPEC = [
      [1, 26, 1, 19, 0, 0, 7], [2, 44, 1, 34, 0, 0, 10], [3, 70, 1, 55, 0, 0, 15],
      [4, 100, 1, 80, 0, 0, 20], [5, 134, 1, 108, 0, 0, 26], [6, 172, 2, 68, 0, 0, 18],
      [7, 196, 2, 78, 0, 0, 20], [8, 242, 2, 97, 0, 0, 24], [9, 292, 2, 116, 0, 0, 30],
      [10, 346, 2, 68, 2, 69, 18]
    ];
    var ALIGN = [[], [6, 18], [6, 22], [6, 26], [6, 30], [6, 34], [6, 22, 38], [6, 24, 42], [6, 26, 46], [6, 28, 50]];
    var VERBITS = { 7: 0x07c94, 8: 0x085bc, 9: 0x09a99, 10: 0x0a4d3 };
    var sp = null;
    for (var si = 0; si < SPEC.length; si++) {
      var c = SPEC[si], dc = c[2] * c[3] + c[4] * c[5], ov = c[0] >= 10 ? 3 : 2;
      if (bytes.length <= dc - ov) { sp = c; break; }
    }
    if (!sp) return null;
    var ver = sp[0], sz = ver * 4 + 17, dataCap = sp[2] * sp[3] + sp[4] * sp[5], ecLen = sp[6];
    var bits = [], pushBits = function (val, len) { for (var b = len - 1; b >= 0; b--) bits.push((val >> b) & 1); };
    pushBits(4, 4); pushBits(bytes.length, ver >= 10 ? 16 : 8);
    bytes.forEach(function (b) { pushBits(b, 8); });
    for (var t0 = 0; t0 < 4 && bits.length < dataCap * 8; t0++) bits.push(0);
    while (bits.length % 8) bits.push(0);
    var cws = [];
    for (var ci = 0; ci < bits.length; ci += 8) {
      var v = 0; for (var bi = 0; bi < 8; bi++) v = (v << 1) | bits[ci + bi];
      cws.push(v);
    }
    for (var pi = 0; cws.length < dataCap; pi++) cws.push(pi % 2 === 0 ? 0xec : 0x11);
    var EXP = new Array(512), LOG = new Array(256), x = 1;
    for (var g = 0; g < 255; g++) { EXP[g] = EXP[g + 255] = x; LOG[x] = g; x = (x << 1) ^ (x & 128 ? 0x11d : 0); }
    var gfMul = function (a, b) { return (a && b) ? EXP[LOG[a] + LOG[b]] : 0; };
    var gen = [1];
    for (var gi = 0; gi < ecLen; gi++) {
      var ng = new Array(gen.length + 1);
      for (var k0 = 0; k0 < ng.length; k0++) ng[k0] = 0;
      for (var k1 = 0; k1 < gen.length; k1++) { ng[k1] ^= gen[k1]; ng[k1 + 1] ^= gfMul(gen[k1], EXP[gi]); }
      gen = ng;
    }
    var rsRem = function (blk) {
      var rem = blk.slice(); for (var rz = 0; rz < ecLen; rz++) rem.push(0);
      for (var ri = 0; ri < blk.length; ri++) {
        var f = rem[ri]; if (!f) continue;
        for (var rj = 0; rj < gen.length; rj++) rem[ri + rj] ^= gfMul(gen[rj], f);
      }
      return rem.slice(blk.length);
    };
    var dBlks = [], eBlks = [], off = 0;
    for (var b1 = 0; b1 < sp[2]; b1++) { var bk1 = cws.slice(off, off + sp[3]); off += sp[3]; dBlks.push(bk1); eBlks.push(rsRem(bk1)); }
    for (var b2 = 0; b2 < sp[4]; b2++) { var bk2 = cws.slice(off, off + sp[5]); off += sp[5]; dBlks.push(bk2); eBlks.push(rsRem(bk2)); }
    var fin = [];
    for (var dIdx = 0; dIdx < Math.max(sp[3], sp[5]); dIdx++) dBlks.forEach(function (bk) { if (dIdx < bk.length) fin.push(bk[dIdx]); });
    for (var eIdx = 0; eIdx < ecLen; eIdx++) eBlks.forEach(function (eb) { fin.push(eb[eIdx]); });
    var m = [], func = [];
    for (var r0 = 0; r0 < sz; r0++) { m.push(new Array(sz)); func.push(new Array(sz)); }
    var setMod = function (r, c, val, isF) { if (r >= 0 && r < sz && c >= 0 && c < sz) { m[r][c] = val ? 1 : 0; if (isF) func[r][c] = 1; } };
    var drawFinder = function (r0, c0) {
      for (var dr = -1; dr <= 7; dr++) for (var dc = -1; dc <= 7; dc++) {
        var on = dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6 && (dr === 0 || dr === 6 || dc === 0 || dc === 6 || (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4));
        setMod(r0 + dr, c0 + dc, on, true);
      }
    };
    drawFinder(0, 0); drawFinder(0, sz - 7); drawFinder(sz - 7, 0);
    var ac = ALIGN[ver - 1];
    for (var ar = 0; ar < ac.length; ar++) for (var aci = 0; aci < ac.length; aci++) {
      var cr = ac[ar], cc = ac[aci];
      if ((cr <= 8 && cc <= 8) || (cr <= 8 && cc >= sz - 9) || (cr >= sz - 9 && cc <= 8)) continue;
      for (var dr2 = -2; dr2 <= 2; dr2++) for (var dc2 = -2; dc2 <= 2; dc2++) {
        setMod(cr + dr2, cc + dc2, Math.max(Math.abs(dr2), Math.abs(dc2)) !== 1, true);
      }
    }
    for (var ti = 8; ti < sz - 8; ti++) { setMod(6, ti, ti % 2 === 0, true); setMod(ti, 6, ti % 2 === 0, true); }
    setMod(sz - 8, 8, 1, true);
    for (var fi = 0; fi < 15; fi++) func[fi < 6 ? fi : (fi < 8 ? fi + 1 : sz - 15 + fi)][8] = func[8][fi < 8 ? sz - 1 - fi : (fi < 9 ? 7 : 14 - fi)] = 1;
    if (VERBITS[ver]) {
      var vb = VERBITS[ver];
      for (var vi = 0; vi < 18; vi++) {
        var von = (vb >> vi) & 1, vr = Math.floor(vi / 3), vc = sz - 11 + (vi % 3);
        setMod(vr, vc, von, true); setMod(vc, vr, von, true);
      }
    }
    var bitIdx = 0, totalBits = fin.length * 8, up = true;
    for (var col = sz - 1; col >= 1; col -= 2) {
      if (col === 6) col--;
      for (var step = 0; step < sz; step++) {
        var row = up ? (sz - 1 - step) : step;
        for (var dx = 0; dx < 2; dx++) {
          var cc2 = col - dx;
          if (!func[row][cc2]) {
            var db = (bitIdx < totalBits) ? ((fin[bitIdx >> 3] >> (7 - (bitIdx & 7))) & 1) : 0;
            bitIdx++;
            setMod(row, cc2, db ^ ((row + cc2) % 2 === 0 ? 1 : 0), false);
          }
        }
      }
      up = !up;
    }
    var FMT = 0x77c4; // EC_L + mask 0
    for (var f0 = 0; f0 < 15; f0++) {
      var fBit = (FMT >> f0) & 1;
      setMod(f0 < 6 ? f0 : (f0 < 8 ? f0 + 1 : sz - 15 + f0), 8, fBit, true);
      setMod(8, f0 < 8 ? sz - 1 - f0 : (f0 < 9 ? 7 : 14 - f0), fBit, true);
    }
    var qz = 4, full = sz + qz * 2, dStr = '', ns = 'http://www.w3.org/2000/svg';
    for (var ry = 0; ry < sz; ry++) for (var rx = 0; rx < sz; rx++) {
      if (m[ry][rx]) dStr += 'M' + (rx + qz) + ',' + (ry + qz) + 'h1v1h-1z';
    }
    var svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 ' + full + ' ' + full);
    svg.setAttribute('role', 'img');
    var bg = document.createElementNS(ns, 'rect');
    bg.setAttribute('width', String(full)); bg.setAttribute('height', String(full)); bg.setAttribute('fill', '#fff');
    var pathEl = document.createElementNS(ns, 'path');
    pathEl.setAttribute('d', dStr); pathEl.setAttribute('fill', '#000');
    svg.appendChild(bg); svg.appendChild(pathEl);
    return svg;
  }
  function wifiQrUri(ssid, key) {
    var esc = function (s) { return String(s || '').replace(/([\\;,:"])/g, '\\$1'); };
    if (!key) return 'WIFI:T:nopass;S:' + esc(ssid) + ';;';
    return 'WIFI:T:WPA;S:' + esc(ssid) + ';P:' + esc(key) + ';;';
  }

  function applyData(d) {
    if (d.history) hydrateHistory(d.history);
    if (d.radios && state.lastData && state.lastData.radios) {
      var byIf = {};
      state.lastData.radios.forEach(function (r) { byIf[r.ifname] = r; });
      d.radios = d.radios.map(function (r) { return Object.assign({}, byIf[r.ifname] || {}, r); });
    }
    if (d.netdev && state.lastData && state.lastData.netdev) {
      var prevNd = state.lastData.netdev, mergedNd = {};
      Object.keys(prevNd).forEach(function (k) { mergedNd[k] = prevNd[k]; });
      Object.keys(d.netdev).forEach(function (k) { mergedNd[k] = Object.assign({}, prevNd[k] || {}, d.netdev[k]); });
      d.netdev = mergedNd;
    }
    state.lastData = Object.assign({}, state.lastData || {}, d);
    if (d.caps) applyCaps();
    if (d.utc_offset) renderClockHint(d.utc_offset);
    if (d.security) { try { localStorage.setItem('i29_luci', cap('luci') ? '1' : '0'); } catch (e) {} }
    if (d.web_timeout_s != null) state.idleSec = Number(d.web_timeout_s) || 0;
    calcStaRates(state.lastData.stations || [], Date.now());
    recordClientHistory(state.lastData.stations || []);
    pushHistory(state.lastData);
    renderBanners(state.lastData);
    renderOverview(state.lastData);
    renderClients(state.lastData);
    if (d.radios || d.vlan || d.ssids) renderWifi(state.lastData);
    if (d.security || d.health || d.rollback) renderSecurity(state.lastData);
    if (d.ndr) renderNdrCard(state.lastData);
    if ($('client-dialog') && $('client-dialog').open && $('client-dialog').dataset.mac) renderClientSpark($('client-dialog').dataset.mac);
    if ($('walktest-dialog') && $('walktest-dialog').open) renderWalkTest(state.lastData);
    if (d.device_mode && !state.wizardAutoChecked) {
      state.wizardAutoChecked = true;
      var localDone = false;
      try { localDone = (localStorage.getItem(WIZ_KEY) === '1'); } catch (e) {}
      if (d.device_mode.wizard_done === false && !localDone) openWizard(1);
    }
    checkBrowserAlerts(state.lastData);
  }

  function checkBrowserAlerts(d) {
    if (!state.alertsOn || !window.Notification || Notification.permission !== 'granted' || !d) return;
    var items = buildAlertItems(d), msg = '';
    if (items.length) msg = items.map(function (x) { return x.title + ' — ' + x.what; }).join(' | ');
    else if (d.thermal && d.thermal.temp_c >= 90) msg = t('alt_temp_high_w', { temp: d.thermal.temp_c, lim: (d.thermal.low_c || 95) });
    if (msg && !state.alertSeen[msg]) {
      state.alertSeen[msg] = true;
      try { new Notification('i29 Pro', { body: msg }); } catch (e) {}
    }
  }

  function onPollOk(d) {
    if (state.failCount >= 2) toast(t('toast_reconn_ok'));
    state.failCount = 0; state.failSince = 0;
    if ($('reconn-banner')) $('reconn-banner').hidden = true;
    applyData(d);
  }
  function onPollErr() {
    state.failCount++;
    if (!state.failSince) state.failSince = Date.now();
    if (state.failCount >= 2 && $('reconn-banner')) {
      $('reconn-banner').hidden = false;
      if ($('reconn-sec')) $('reconn-sec').textContent = String(Math.max(1, Math.round((Date.now() - state.failSince) / 1000)));
    }
  }
  var POLL_FAST_TIMEOUT_MS = 8000, POLL_FULL_TIMEOUT_MS = 15000;
  function refreshAll(full) {
    if (!state.sid) return;
    // Periodic ticks never stack: while the router is slow (scan, heavy getStatus) a new
    // request every 3 s used to pile up and let stale responses overwrite fresh data.
    if (!full && state.pollBusy) return;
    var needFull = full || (state.tick % 10 === 0);
    if (full || (state.tick % 20 === 0)) state.useC = true;
    state.tick++;
    var req = needFull ? callApi('getStatus', undefined, POLL_FULL_TIMEOUT_MS) : callFast(POLL_FAST_TIMEOUT_MS);
    state.pollBusy = true;
    var done = function () { state.pollBusy = false; };
    // done runs even if onPollErr itself throws: a stuck pollBusy would stop polling for good.
    req.then(onPollOk).catch(onPollErr).then(done, done);
    if (full && state.useC) callFast(POLL_FAST_TIMEOUT_MS).then(onPollOk).catch(function () {});
  }

  function startPolling() {
    stopPolling();
    state.timer = setInterval(function () {
      if (!state.paused && document.visibilityState === 'visible') refreshAll(false);
    }, 3000);
  }
  function stopPolling() { if (state.timer) { clearInterval(state.timer); state.timer = null; } state.pollBusy = false; }

  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'visible' && state.sid && !state.paused) refreshAll(false);
  });
  // A password-only session waiting for its 2FA code is never stored, so it cannot be reused
  // after this page goes away: destroy it now instead of leaving it alive until rpcd times it out.
  window.addEventListener('pagehide', function () {
    var ps = state.pendingSid;
    if (!ps || ps === ZERO_SID) return;
    state.pendingSid = '';
    try {
      fetch('/ubus', {
        method: 'POST', keepalive: true,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'call', params: [ps, 'session', 'destroy', {}] })
      }).catch(function () {});
    } catch (e) {}
  });

  // Mobile drawer & topbar secondary actions
  var sidebarEl = $('sidebar');
  var drawerBackdrop = $('drawer-backdrop');
  var menuBtn = $('menu-btn');
  var drawerCloseBtn = $('drawer-close-btn');
  var mainColEl = document.querySelector('.main-col');
  var topActionsEl = $('top-actions');
  var moreActionsBtn = $('more-actions-btn');
  var mobileNavMql = window.matchMedia ? window.matchMedia('(max-width: 860px)') : null;

  function isMobileNav() { return !!(mobileNavMql && mobileNavMql.matches); }

  function setMoreActions(open) {
    if (!topActionsEl || !moreActionsBtn) return;
    var on = !!open && isMobileNav();
    topActionsEl.classList.toggle('is-open', on);
    moreActionsBtn.setAttribute('aria-expanded', on ? 'true' : 'false');
  }

  function openDrawer() {
    if (!sidebarEl || !isMobileNav()) return;
    setMoreActions(false);
    sidebarEl.setAttribute('role', 'dialog');
    sidebarEl.setAttribute('aria-modal', 'true');
    sidebarEl.classList.add('is-open');
    if (drawerBackdrop) drawerBackdrop.hidden = false;
    if (mainColEl) mainColEl.inert = true;
    if (menuBtn) menuBtn.setAttribute('aria-expanded', 'true');
    if (drawerCloseBtn) {
      try { drawerCloseBtn.focus({ preventScroll: true }); } catch (e) { drawerCloseBtn.focus(); }
    }
  }

  function closeDrawer(restoreFocus) {
    if (!sidebarEl) return;
    var wasOpen = sidebarEl.classList.contains('is-open');
    sidebarEl.classList.remove('is-open');
    sidebarEl.removeAttribute('aria-modal');
    if (!isMobileNav()) sidebarEl.removeAttribute('role');
    if (drawerBackdrop) drawerBackdrop.hidden = true;
    if (mainColEl) mainColEl.inert = false;
    if (menuBtn) menuBtn.setAttribute('aria-expanded', 'false');
    if (restoreFocus && wasOpen && menuBtn && isMobileNav()) {
      try { menuBtn.focus({ preventScroll: true }); } catch (e) { menuBtn.focus(); }
    }
  }

  function syncDrawerMode() {
    if (!sidebarEl) return;
    if (isMobileNav()) {
      if (!sidebarEl.classList.contains('is-open')) sidebarEl.setAttribute('role', 'dialog');
    } else {
      closeDrawer(false);
      setMoreActions(false);
      sidebarEl.removeAttribute('role');
    }
  }

  if (menuBtn) menuBtn.addEventListener('click', function () {
    if (sidebarEl && sidebarEl.classList.contains('is-open')) closeDrawer(true);
    else openDrawer();
  });
  if (drawerCloseBtn) drawerCloseBtn.addEventListener('click', function () { closeDrawer(true); });
  if (drawerBackdrop) drawerBackdrop.addEventListener('click', function () { closeDrawer(true); });
  if (moreActionsBtn) moreActionsBtn.addEventListener('click', function () {
    setMoreActions(!(topActionsEl && topActionsEl.classList.contains('is-open')));
  });
  if (topActionsEl) topActionsEl.addEventListener('click', function (e) {
    if (isMobileNav() && e.target && e.target.closest && e.target.closest('button')) setMoreActions(false);
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && sidebarEl && sidebarEl.classList.contains('is-open')) {
      e.preventDefault();
      closeDrawer(true);
    }
  });
  if (mobileNavMql) {
    if (mobileNavMql.addEventListener) mobileNavMql.addEventListener('change', syncDrawerMode);
    else if (mobileNavMql.addListener) mobileNavMql.addListener(syncDrawerMode);
  }
  syncDrawerMode();

  function selectSubtab(btn, focusTab) {
    if (!btn || !btn.closest) return;
    var list = btn.closest('[role="tablist"]');
    if (!list) return;
    var tabs = Array.prototype.slice.call(list.querySelectorAll('[role="tab"]'));
    tabs.forEach(function (tBtn) {
      var on = (tBtn === btn);
      tBtn.setAttribute('aria-selected', on ? 'true' : 'false');
      tBtn.setAttribute('tabindex', on ? '0' : '-1');
      var pid = tBtn.getAttribute('aria-controls');
      var pnl = pid ? $(pid) : null;
      if (pnl) pnl.hidden = !on;
    });
    if (focusTab) btn.focus();
  }

  function revealSubpanelFor(el) {
    if (!el || !el.closest) return;
    var pnl = el.closest('.subpanel');
    if (pnl && pnl.id) {
      var sb = document.querySelector('.subtab[aria-controls="' + pnl.id + '"]');
      if (sb) selectSubtab(sb, false);
    }
  }

  document.querySelectorAll('.subtabs').forEach(function (list) {
    var tabs = Array.prototype.slice.call(list.querySelectorAll('[role="tab"]'));
    tabs.forEach(function (btn, idx) {
      btn.addEventListener('click', function () { selectSubtab(btn, false); });
      btn.addEventListener('keydown', function (e) {
        var next = -1;
        if (e.key === 'ArrowRight') next = (idx + 1) % tabs.length;
        else if (e.key === 'ArrowLeft') next = (idx - 1 + tabs.length) % tabs.length;
        else if (e.key === 'Home') next = 0;
        else if (e.key === 'End') next = tabs.length - 1;
        if (next >= 0) {
          e.preventDefault();
          selectSubtab(tabs[next], true);
        }
      });
    });
  });

  // ---------------------------------------------------------------------------------------------
  // Home Assistant (MQTT 5, i29-mqttd). docs/reference/MQTT_HOME_ASSISTANT_SPEC.md
  // ---------------------------------------------------------------------------------------------
  var HA_EVENTS = [
    { k: 'client_join', ico: 'green', p: 'M6 10a4 4 0 118 0v1H6v-1zm4-8a3 3 0 110 6 3 3 0 010-6z' },
    { k: 'client_leave', ico: 'gray', p: 'M6 10a4 4 0 118 0v1H6v-1zm4-8a3 3 0 110 6 3 3 0 010-6z' },
    { k: 'unknown_client', ico: 'orange', p: 'M10 2l8 14H2L10 2zm-1 5v4h2V7H9zm0 5v2h2v-2H9z' },
    { k: 'link_down', ico: 'red', p: 'M3 6h14v8H3V6zm3 2v4h2V8H6zm6 0v4h2V8h-2z' },
    { k: 'link_up', ico: 'green', p: 'M3 6h14v8H3V6zm3 2v4h2V8H6zm6 0v4h2V8h-2z' },
    { k: 'thermal', ico: 'red', p: 'M9 2h2v9.3a3 3 0 11-2 0V2z' },
    { k: 'reboot', ico: 'blue', p: 'M10 3a7 7 0 11-6.3 4H2l3-3 3 3H5.8A5 5 0 1010 5V3z' },
    { k: 'gateway_flap', ico: 'purple', p: 'M2 10h4l2-5 4 10 2-5h4' }
  ];
  var HA_CMDS = [
    { k: 'led', ico: 'green', p: 'M10 2a5 5 0 013 9v2H7v-2a5 5 0 013-9zM7 15h6v2H7v-2z' },
    { k: 'guest_wifi', ico: 'blue', p: 'M10 14a1.5 1.5 0 110 3 1.5 1.5 0 010-3zM5.5 11a6.4 6.4 0 019 0l-1.2 1.2a4.7 4.7 0 00-6.6 0L5.5 11zM2.6 8a10.5 10.5 0 0114.8 0l-1.2 1.2a8.8 8.8 0 00-12.4 0L2.6 8z' },
    { k: 'radio_24', ico: 'blue', p: 'M10 14a1.5 1.5 0 110 3 1.5 1.5 0 010-3zM5.5 11a6.4 6.4 0 019 0l-1.2 1.2a4.7 4.7 0 00-6.6 0L5.5 11z' },
    { k: 'radio_5', ico: 'blue', p: 'M10 14a1.5 1.5 0 110 3 1.5 1.5 0 010-3zM2.6 8a10.5 10.5 0 0114.8 0l-1.2 1.2a8.8 8.8 0 00-12.4 0L2.6 8z' },
    { k: 'client_disconnect', ico: 'orange', p: 'M3 3l14 14-1.4 1.4L1.6 4.4 3 3zm7 11a1.5 1.5 0 110 3 1.5 1.5 0 010-3z' },
    { k: 'client_block', ico: 'red', p: 'M10 2a8 8 0 110 16 8 8 0 010-16zM4.5 6l9.5 9.5A6 6 0 004.5 6z', warn: true },
    { k: 'config_backup', ico: 'purple', p: 'M4 3h9l3 3v11H4V3zm2 2v4h7V5H6z' },
    { k: 'reboot', ico: 'red', p: 'M10 3a7 7 0 11-6.3 4H2l3-3 3 3H5.8A5 5 0 1010 5V3z', warn: true }
  ];
  var ha = { cfg: null, status: null, installed: false, dirty: false, timer: null, built: false };

  function haIcon(color, path) {
    var box = ce('span', 'set-ico ico-' + color);
    var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 20 20');
    svg.setAttribute('aria-hidden', 'true');
    var pa = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    pa.setAttribute('d', path);
    svg.appendChild(pa);
    box.appendChild(svg);
    return box;
  }

  function haSwitch(id, label) {
    var lab = ce('label', 'sw');
    lab.htmlFor = id;
    var inp = ce('input');
    inp.type = 'checkbox'; inp.id = id; inp.setAttribute('role', 'switch');
    var tr = ce('span', 'sw-track'); tr.setAttribute('aria-hidden', 'true'); tr.appendChild(ce('span', 'sw-thumb'));
    lab.appendChild(inp); lab.appendChild(tr); lab.appendChild(ce('span', 'sr-only', label));
    return lab;
  }

  function haBuildRows() {
    if (ha.built) return;
    ha.built = true;
    [['ha-events', HA_EVENTS, 'ha-ev-', 'ha_ev_'], ['ha-cmds', HA_CMDS, 'ha-cmd-', 'ha_cmd_']].forEach(function (g) {
      var box = $(g[0]);
      g[1].forEach(function (it) {
        var row = ce('div', 'set-row');
        var main = ce('div', 'set-main');
        main.appendChild(haIcon(it.ico, it.p));
        var lbl = ce('span', 'set-lbl');
        lbl.appendChild(ce('span', '', t(g[3] + it.k)));
        lbl.appendChild(ce('small', 'muted', t(g[3] + it.k + '_sub')));
        if (it.warn) lbl.appendChild(ce('small', 'set-warn', t('ha_cmd_warn')));
        main.appendChild(lbl);
        row.appendChild(main);
        row.appendChild(haSwitch(g[2] + it.k, t(g[3] + it.k)));
        box.appendChild(row);
      });
    });
  }

  function haAgo(ts) {
    if (!ts) return '—';
    var s = Math.max(0, Math.round(Date.now() / 1000 - ts));
    return s < 5 ? t('ha_now') : t('ha_ago', { d: fmtDur(s) });
  }

  function haRenderStatus() {
    var st = ha.status || { state: 'off' };
    var hero = $('ha-hero');
    var s = st.state || 'off';
    hero.setAttribute('data-state', s);
    var label = { connected: 'ha_st_connected', connecting: 'ha_st_connecting', refused: 'ha_st_refused', off: 'ha_st_off', timeout: 'ha_st_connecting' }[s] || 'ha_st_off';
    var txt = t(label);
    if ((s === 'refused' || s === 'connecting') && st.reason) txt += ' · ' + st.reason;
    $('ha-state-txt').textContent = txt;
    var c = ha.cfg || {};
    $('ha-broker-line').textContent = c.host ? ('mqtt://' + c.host + ':' + (c.port || 1883) + (st.device_id ? '  ·  ' + st.device_id : '')) : t('ha_no_broker');
    $('ha-k-since').textContent = s === 'connected' && st.since ? fmtDur(Math.max(0, Math.round(Date.now() / 1000 - st.since))) : '—';
    $('ha-k-sent').textContent = st.sent != null ? Number(st.sent).toLocaleString() : '—';
    $('ha-k-trackers').textContent = st.trackers != null ? String(st.trackers) : '—';
    $('ha-k-last').textContent = haAgo(st.last_publish);
    var live = $('ha-live');
    clearEl(live);
    var rec = st.recent || [];
    if (!rec.length) live.appendChild(ce('div', 'set-row muted', t('ha_live_none')));
    rec.forEach(function (r) {
      var row = ce('div', 'set-row ha-live-row');
      row.appendChild(ce('span', 'mono', r.topic));
      row.appendChild(ce('span', 'muted', (r.size >= 1024 ? (r.size / 1024).toFixed(1) + ' KiB' : r.size + ' B') + ' · ' + haAgo(r.at)));
      live.appendChild(row);
    });
  }

  function haRenderClients() {
    var box = $('ha-client-list');
    if (!box || !ha.cfg) return;
    clearEl(box);
    var mode = (document.querySelector('input[name="ha-trackers"]:checked') || {}).value || 'all';
    var stas = (state.lastData && state.lastData.stations) || [];
    var allow = {};
    (ha.cfg.allow || []).forEach(function (m) { allow[m] = true; });
    ha.allowDraft = ha.allowDraft || Object.assign({}, allow);
    if (!stas.length) { box.appendChild(ce('div', 'set-row muted', t('ha_no_clients'))); return; }
    var names = getSavedNames();
    var health = {};
    ((ha.status && ha.status.health) || []).forEach(function (h) { health[String(h.mac || '').toLowerCase()] = h; });
    stas.forEach(function (s) {
      var mac = String(s.mac || '').toLowerCase();
      var row = ce('label', 'set-row ha-client');
      var main = ce('div', 'set-main');
      var lbl = ce('span', 'set-lbl');
      var nm = names[mac] || (s.hostname && s.hostname !== '-' ? s.hostname : mac);
      lbl.appendChild(ce('span', '', nm));
      lbl.appendChild(ce('small', 'muted mono', mac + ' · ' + (s.band || '') + (s.signal ? ' · ' + s.signal + ' dBm' : '')));
      main.appendChild(lbl);
      row.appendChild(main);
      var hl = health[mac];
      if (hl && hl.problem) {
        var why = [];
        if (hl.problem & 1) why.push(t('ha_chip_weak'));
        if (hl.problem & 2) why.push(t('ha_chip_recon', { n: hl.reconnects_24h }));
        row.appendChild(ce('span', 'ha-chip is-warn', why.join(' · ')));
      }
      var named = s.hostname && s.hostname !== '-';
      row.appendChild(ce('span', 'ha-chip' + (named ? ' is-merged' : ''), named ? t('ha_chip_named') : t('ha_chip_mac')));
      if (mode === 'allowlist') {
        var cb = ce('input');
        cb.type = 'checkbox';
        cb.checked = !!ha.allowDraft[mac];
        cb.setAttribute('aria-label', t('ha_track_this', { n: nm }));
        cb.addEventListener('change', function () { if (cb.checked) ha.allowDraft[mac] = true; else delete ha.allowDraft[mac]; haDirty(true); });
        row.appendChild(cb);
      }
      box.appendChild(row);
    });
  }

  function haDirty(on) { ha.dirty = on; $('ha-dirty').hidden = !on; }

  function haFill() {
    var c = ha.cfg || {};
    $('ha-enabled').checked = !!c.enabled;
    $('ha-host').value = c.host || '';
    $('ha-port').value = c.port || 1883;
    $('ha-user').value = c.username || '';
    $('ha-pass').value = '';
    $('ha-pass').placeholder = c.has_password ? t('ha_pass_ph') : t('ha_pass_none');
    $('ha-name').value = c.name || 'Tenda i29';
    $('ha-int-fast').value = c.interval_fast || 30;
    $('ha-int-slow').value = c.interval_slow || 300;
    $('ha-away').value = c.consider_home || 180;
    var hc = c.health || {};
    $('ha-health').checked = !!hc.enabled;
    $('ha-weak').value = hc.weak_rssi || -80;
    $('ha-recon').value = hc.reconnect_limit || 6;
    var r = document.querySelector('input[name="ha-trackers"][value="' + (c.trackers || 'all') + '"]');
    if (r) r.checked = true;
    HA_EVENTS.forEach(function (it) { $('ha-ev-' + it.k).checked = !c.events || c.events[it.k] !== false; });
    HA_CMDS.forEach(function (it) { $('ha-cmd-' + it.k).checked = !!(c.commands && c.commands[it.k]); });
    ha.allowDraft = null;
    var off = !ha.installed;
    $('ha-not-installed').hidden = !off;
    $('ha-form').querySelectorAll('input, button').forEach(function (el) { el.disabled = off; });
    $('ha-enabled').disabled = off;
    haDirty(false);
  }

  function loadHa(full) {
    haBuildRows();
    return callApi('getMqtt').then(function (d) {
      ha.installed = !!d.installed;
      ha.status = d.status || {};
      if (full || !ha.dirty) { ha.cfg = d.config || {}; haFill(); }
      haRenderStatus();
      haRenderClients();
    }).catch(function (e) { toast(t('ha_err_load', { err: e.message }), true); });
  }

  function haCollect() {
    var ev = {}, cmd = {};
    HA_EVENTS.forEach(function (it) { ev[it.k] = $('ha-ev-' + it.k).checked; });
    HA_CMDS.forEach(function (it) { cmd[it.k] = $('ha-cmd-' + it.k).checked; });
    var p = {
      enabled: $('ha-enabled').checked,
      host: $('ha-host').value.trim(),
      port: Number($('ha-port').value) || 1883,
      username: $('ha-user').value.trim(),
      name: $('ha-name').value.trim() || 'Tenda i29',
      interval_fast: Number($('ha-int-fast').value) || 30,
      interval_slow: Number($('ha-int-slow').value) || 300,
      consider_home: Number($('ha-away').value) || 180,
      trackers: (document.querySelector('input[name="ha-trackers"]:checked') || {}).value || 'all',
      allow: Object.keys(ha.allowDraft || {}).concat(ha.allowDraft ? [] : ((ha.cfg && ha.cfg.allow) || [])).join(' '),
      events: ev,
      commands: cmd,
      health: {
        enabled: $('ha-health').checked,
        weak_rssi: Number($('ha-weak').value) || -80,
        reconnect_limit: Number($('ha-recon').value) || 6
      }
    };
    if ($('ha-pass').value) p.password = $('ha-pass').value;
    return p;
  }

  function haSave() {
    var p = haCollect();
    if (p.enabled && !p.host) { toast(t('ha_err_host'), true); $('ha-host').focus(); return Promise.resolve(); }
    $('ha-save-btn').disabled = true;
    return callApi('setMqtt', p).then(function (r) {
      if (!r || !r.ok) throw new Error((r && r.error) || 'error');
      toast(t('ha_saved'));
      haDirty(false);
      setTimeout(function () { loadHa(true); }, 1500);
    }).catch(function (e) { toast(t('ha_err_save', { err: e.message }), true); })
      .finally(function () { $('ha-save-btn').disabled = !ha.installed; });
  }

  function startHaPoll() {
    stopHaPoll();
    ha.timer = setInterval(function () { if (state.tab === 'homeassistant' && !document.hidden) loadHa(false); }, 5000);
  }
  function stopHaPoll() { if (ha.timer) { clearInterval(ha.timer); ha.timer = null; } }

  if ($('ha-form')) {
    $('ha-form').addEventListener('submit', function (e) { e.preventDefault(); haSave(); });
    $('ha-form').addEventListener('input', function (e) { if (e.target && e.target.type !== 'radio') haDirty(true); });
    $('ha-form').addEventListener('change', function (e) {
      haDirty(true);
      if (e.target && e.target.name === 'ha-trackers') haRenderClients();
    });
    $('ha-enabled').addEventListener('change', function () {
      // The master switch acts at once, like on a phone
      if (!$('ha-enabled').checked || $('ha-host').value.trim()) haSave();
      else { $('ha-enabled').checked = false; toast(t('ha_err_host'), true); $('ha-host').focus(); }
    });
    $('ha-test-btn').addEventListener('click', function () {
      var res = $('ha-test-res');
      res.className = 'ha-test-res muted';
      res.textContent = t('ha_testing');
      $('ha-test-btn').disabled = true;
      callApi('testMqtt', { host: $('ha-host').value.trim(), port: Number($('ha-port').value) || 1883, username: $('ha-user').value.trim(), password: $('ha-pass').value }, 15000).then(function (r) {
        if (r && r.ok) { res.className = 'ha-test-res is-ok'; res.textContent = t('ha_test_ok', { ms: r.ms != null ? r.ms : '?' }); }
        else { res.className = 'ha-test-res is-bad'; res.textContent = t('ha_test_bad', { err: (r && r.error) || '?' }); }
      }).catch(function (e) { res.className = 'ha-test-res is-bad'; res.textContent = e.message; })
        .finally(function () { $('ha-test-btn').disabled = !ha.installed; });
    });
    $('ha-republish-btn').addEventListener('click', function () {
      callApi('mqttAction', { action: 'republish' }).then(function (r) {
        if (r && r.ok) toast(t('ha_republished')); else toast(t('ha_err_save', { err: (r && r.error) || '?' }), true);
      }).catch(function (e) { toast(e.message, true); });
    });
    $('ha-remove-btn').addEventListener('click', function () {
      askConfirm(t('ha_remove'), t('ha_remove_confirm'), t('ha_remove_btn')).then(function (ok) {
        if (!ok) return;
        return callApi('mqttAction', { action: 'remove' }).then(function (r) {
          if (r && r.ok) { toast(t('ha_removed')); setTimeout(function () { loadHa(true); }, 2500); }
          else toast(t('ha_err_save', { err: (r && r.error) || '?' }), true);
        });
      }).catch(function (e) { toast(e.message, true); });
    });
  }

  // Tab navigation + UI v5 sub-tabs + #tab/subtab deep URLs + Cmd+K quick jump
  var SUB_PARENT = { firewall: 'network', routes: 'network', processes: 'diagnostics', homeassistant: 'system' };
  var SUB_GROUP = { network: ['network', 'firewall', 'routes'], diagnostics: ['diagnostics', 'processes'], system: ['system', 'homeassistant'] };
  function activateTab(tab) {
    if (!tab || ALL_TABS.indexOf(tab) < 0) return;
    state.tab = tab;
    closeDrawer(false);
    setMoreActions(false);
    var navKey = SUB_PARENT[tab] || tab;
    document.querySelectorAll('.nav-btn').forEach(function (b) { b.classList.toggle('is-active', b.dataset.tab === navKey); });
    ALL_TABS.forEach(function (tId) { $('tab-' + tId).hidden = (tId !== tab); });
    $('page-title').textContent = t('tab_' + tab);
    var sec = $('tab-' + tab), grp = SUB_GROUP[navKey];
    if (sec && grp) {
      var bar = sec.querySelector('.v5-subnav');
      if (!bar) { bar = ce('div', 'v5-subnav'); sec.insertBefore(bar, sec.firstChild); }
      bar.innerHTML = '';
      grp.forEach(function (sId) {
        var sb = ce('button', 'btn btn-sm' + (sId === tab ? ' btn-primary' : ''), t('tab_' + sId));
        sb.type = 'button';
        sb.dataset.subtab = sId;
        sb.addEventListener('click', function () { activateTab(sId); });
        bar.appendChild(sb);
      });
    }
    try { location.hash = '#' + (SUB_PARENT[tab] ? navKey + '/' + tab : tab); } catch (e) {}
    if (isMobileNav()) {
      try { window.scrollTo({ top: 0, behavior: 'auto' }); } catch (e) { window.scrollTo(0, 0); }
    }
    if (tab === 'wifi') { refreshAll(true); loadRadioAdvanced(); loadAutoChannel(); loadHardwareOverview(); loadFleet(true); loadNeighbors(); }
    else if (tab === 'security') { refreshAll(true); loadHardwareOverview(); loadTotpUi(); loadAuditLog(); loadBackupCards(); if (state.lastData) renderNdrCard(state.lastData); }
    else if (tab === 'clients') { loadRoamEvents(); loadTrafficSummary(); }
    else if (tab === 'processes') loadProcessesTab();
    else if (tab === 'routes' || tab === 'network') { loadNetworkAndRoutes(); if (tab === 'network') loadExtendedParity(); }
    else if (tab === 'firewall') { loadFirewallTab(); loadExtendedParity(); }
    else if (tab === 'system') { refreshAll(true); loadSystemTab(); loadExtendedParity(); }
    if (tab === 'homeassistant') { loadHa(true); startHaPoll(); } else stopHaPoll();
  }
  document.querySelectorAll('.nav-btn').forEach(function (btn) {
    btn.addEventListener('click', function () { activateTab(btn.dataset.tab); });
  });
  function syncFromHash() {
    var h = (location.hash || '').replace(/^#/, '');
    if (!h) return;
    var parts = h.split('/');
    var target = parts[1] || parts[0];
    if (ALL_TABS.indexOf(target) >= 0 && target !== state.tab) activateTab(target);
  }
  window.addEventListener('hashchange', syncFromHash);
  syncFromHash();
  document.addEventListener('keydown', function (e) {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      var choice = prompt('Jump to (' + ALL_TABS.join(', ') + '):', state.tab);
      if (choice) {
        var q = choice.trim().toLowerCase();
        var hit = ALL_TABS.find(function (id) { return id === q || id.indexOf(q) === 0; });
        if (hit) activateTab(hit);
      }
    }
  });

  // Topbar, Language & Auth
  if ($('lang-select')) $('lang-select').addEventListener('change', function (e) { syncLang(e.target.value); });
  if ($('login-lang')) $('login-lang').addEventListener('change', function (e) { syncLang(e.target.value); });

  $('poll-btn').addEventListener('click', function () {
    state.paused = !state.paused;
    $('poll-btn').textContent = state.paused ? t('resume') : t('pause');
    $('live-pill').classList.toggle('is-paused', state.paused);
    if (!state.paused) refreshAll(false);
  });
  $('theme-btn').addEventListener('click', toggleTheme);
  $('logout-btn').addEventListener('click', function () { logout(''); });

  $('fpw-btn').addEventListener('click', saveFirstPassword);
  $('login-form').addEventListener('submit', function (e) {
    e.preventDefault();
    if (state.firstSid) { saveFirstPassword(); return; }   // Enter in one of the two fields
    if (state.pendingSid && $('login-totp-wrap') && !$('login-totp-wrap').hidden) {
      var code = ($('login-totp').value || '').trim();
      $('login-btn').disabled = true; $('login-error').hidden = true;
      ubusRpc(state.pendingSid, 'i29pro', 'manageTotp', { action: 'verify', code: code }, SIGN_IN_MS).then(function (tr) {
        if (tr.data && tr.data.verified) {
          var ps = state.pendingSid; state.pendingSid = '';
          $('login-totp-wrap').hidden = true; $('login-totp').value = '';
          if (state.pendingNoPw) firstPassword(ps); else setLoggedIn(ps);
        } else {
          $('login-error').textContent = t(tr.data && tr.data.clock_unset ? 'err_totp_clock' : 'err_totp'); $('login-error').hidden = false;
        }
      }).catch(function (e) {
        if (e.message === 'SESSION_EXPIRED') { logout(t('err_session')); return; }   // too long before the code: password again
        $('login-error').textContent = signInError(e); $('login-error').hidden = false;
      }).finally(function () { $('login-btn').disabled = false; });
      return;
    }
    var user = $('login-user').value.trim(), pass = $('login-pass').value;
    $('login-btn').disabled = true; $('login-error').hidden = true;
    ubusRpc(ZERO_SID, 'session', 'login', { username: user, password: pass }, SIGN_IN_MS).catch(function (e) {
      throw e.message === 'SESSION_EXPIRED' ? new Error('BAD_LOGIN') : e;   // "permission denied", to a login
    }).then(function (res) {
      var sid = res.data && res.data.ubus_rpc_session;
      if (!sid) throw new Error('BAD_LOGIN');
      return ubusRpc(sid, 'i29pro', 'getTotpStatus', {}, SIGN_IN_MS).then(function (tr) {
        if (tr.data && tr.data.broken) throw new Error('TOTP_BROKEN');
        if (tr.data && tr.data.enabled && $('login-totp-wrap')) {
          state.pendingSid = sid;
          state.pendingNoPw = !!tr.data.no_password;
          $('login-totp-wrap').hidden = false;
          $('login-totp').value = '';
          $('login-totp').focus();
          // The router has not got the time yet (power cut): say it before the right code is refused
          if (tr.data.clock_unset) { $('login-error').textContent = t('err_totp_clock'); $('login-error').hidden = false; }
        } else if (tr.data && tr.data.no_password) {
          firstPassword(sid);
        } else {
          setLoggedIn(sid);
        }
      }).catch(function (e) {
        // Fail closed: if the 2FA state cannot be read, do not open the console.
        ubusRpc(sid, 'session', 'destroy', {}).catch(function () {});
        throw e;
      });
    }).catch(function (err) {
      $('login-error').textContent = signInError(err); $('login-error').hidden = false;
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
  if ($('cli-weak-btn')) {
    $('cli-weak-btn').addEventListener('click', function () {
      state.weakOnly = !state.weakOnly;
      if (state.lastData) renderClients(state.lastData);
    });
  }
  if ($('daemon-refresh-btn')) $('daemon-refresh-btn').addEventListener('click', loadDaemonStats);
  document.querySelectorAll('.sort-btn').forEach(function (b) {
    b.addEventListener('click', function () {
      var col = b.dataset.sort;
      if (state.sortCol === col) state.sortDir *= -1;
      else { state.sortCol = col; state.sortDir = (col === 'signal' || col === 'traffic' || col === 'live_mbps') ? -1 : 1; }
      document.querySelectorAll('.sort-btn').forEach(function (x) {
        x.setAttribute('aria-sort', x === b ? (state.sortDir === 1 ? 'ascending' : 'descending') : 'none');
      });
      if (state.lastData) renderClients(state.lastData);
    });
  });
  $('cli-export-btn').addEventListener('click', function () {
    var stas = (state.lastData && state.lastData.stations) || [], names = getSavedNames();
    // Neutralise spreadsheet formulas (CSV injection): a hostname/alias/SSID starting with
    // = + - @ TAB CR would otherwise be evaluated by Excel/LibreOffice when opened.
    var csvEsc = function (v) {
      var s = String(v == null ? '' : v);
      if (/^[=+\-@\t\r]/.test(s) && !/^[+-]?\d+(\.\d+)?$/.test(s)) s = "'" + s;  // keep -55 dBm numeric
      return '"' + s.replace(/"/g, '""') + '"';
    };
    var rows = [['Name', 'Hostname', 'Vendor', 'MAC', 'IP', 'Band', 'SSID', 'Signal_dBm', 'RF_Score', 'TX_Bitrate', 'RX_Bytes', 'TX_Bytes', 'Live_RX_Mbps', 'Live_TX_Mbps', 'Connected_Sec'].join(',')];
    stas.forEach(function (s) {
      var hostFmt = fmtClientHost(s.hostname);
      rows.push([names[s.mac] || hostFmt || s.mac, hostFmt || '', lookupVendor(s.mac), s.mac, s.ip, s.band, s.ssid, s.signal, s._rf ? s._rf.score : '', s.tx_bitrate, s.rx_bytes, s.tx_bytes, s._rate ? s._rate.rx : 0, s._rate ? s._rate.tx : 0, s.connected_sec].map(csvEsc).join(','));
    });
    var blob = new Blob([rows.join('\n') + '\n'], { type: 'text/csv;charset=utf-8' });
    var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'i29-clients.csv'; a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
    toast(t('toast_csv', { n: stas.length }));
  });

  // LEDs & Night Schedule
  $('led-on-btn').addEventListener('click', function () { callApi('setLed', { mode: 'on' }).then(function () { toast(t('toast_led_on')); refreshAll(false); }); });
  $('led-off-btn').addEventListener('click', function () { callApi('setLed', { mode: 'off' }).then(function () { toast(t('toast_led_off')); refreshAll(false); }); });
  $('led-find-btn').addEventListener('click', function () {
    var btn = this;
    callApi('setLed', { mode: 'locate' }).then(function () {
      toast(t('toast_led_find'));
      btn.disabled = true;
      setTimeout(function () { btn.disabled = false; refreshAll(false); }, 62000);
    });
  });
  $('led-sched-form').addEventListener('submit', function (e) {
    e.preventDefault();
    callApi('setLedSchedule', { enabled: $('led-sched-en').checked, off_hour: Number($('led-off-h').value), on_hour: Number($('led-on-h').value) }).then(function (r) {
      toast(t(r.led_schedule && r.led_schedule.enabled ? 'toast_led_sched_on' : 'toast_led_sched_off')); refreshAll(true);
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
  function renderRfScanResult() {
    var scan = state.lastRfScan; if (!scan) return;
    var band = scan.band, r = scan.res;
    var chWrap = $('rf-channels'), tb = $('rf-tbody');
    if (!chWrap || !tb) return;
    clearEl(chWrap); clearEl(tb);
    var chMap = {};
    (r.channels || []).forEach(function (c) { chMap[c.channel] = c; });
    var survBand = state.lastSurvey && state.lastSurvey[band === '5g' ? 'radio1' : 'radio0'];
    var survMap = {};
    (survBand || []).forEach(function (s) { if (s.channel) survMap[Number(s.channel)] = s; });
    var cands = (band === '5g') ? [36, 40, 44, 48] : [1, 6, 11];
    var bestCh = cands[0], bestScore = 1e9;
    cands.forEach(function (ch) {
      var info = chMap[ch], sv = survMap[ch];
      var sc = (info ? (info.count * 100 + (info.max_signal + 100)) : 0) + (sv && sv.busy_pct !== undefined ? Number(sv.busy_pct) * 3 : 0);
      if (sc < bestScore) { bestScore = sc; bestCh = ch; }
    });
    chWrap.appendChild(ce('span', 'badge badge-ok', t('rf_rec_ch', { ch: bestCh })));
    var bestSv = survMap[bestCh], nbTotal = (r.channels || []).reduce(function (a, c) { return a + (c.count || 0); }, 0);
    var recBw = (band === '5g') ? ((bestSv && Number(bestSv.busy_pct) <= 15 && nbTotal <= 2) ? 'HE80 / HE160' : 'HE80') : (nbTotal > 0 ? 'HE20' : 'HE40');
    chWrap.appendChild(ce('span', 'badge', t('rf_rec_bw', { bw: recBw })));
    var survBox = $('rf-survey-bars');
    if (survBox) {
      clearEl(survBox);
      if (survBand && survBand.length) {
        survBand.forEach(function (s) {
          var busy = Math.max(0, Math.min(100, Number(s.busy_pct) || 0));
          var row = ce('div', 'survey-row');
          var lbl = ce('span', 'mono', 'Ch ' + (s.channel || s.freq || '?') + (s.in_use ? '*' : ''));
          var track = ce('div', 'survey-track');
          var fill = ce('div', 'survey-fill' + (busy >= 60 ? ' is-high' : (busy >= 30 ? ' is-busy' : '')));
          fill.style.width = busy + '%';
          track.appendChild(fill);
          var meta = ce('span', 'survey-meta', busy + '%' + (s.noise_dbm !== undefined ? (' · ' + s.noise_dbm + ' dBm') : ''));
          row.appendChild(lbl); row.appendChild(track); row.appendChild(meta);
          survBox.appendChild(row);
        });
        survBox.hidden = false;
      } else {
        survBox.hidden = true;
      }
    }
    if (survBand && survBand.length) {
      var curSurv = survBand.filter(function (s) { return s.in_use; })[0] || survBand[0];
      if (curSurv && curSurv.noise_dbm !== undefined) {
        chWrap.appendChild(ce('span', 'badge', 'Noise: ' + curSurv.noise_dbm + ' dBm' + (curSurv.busy_pct !== undefined ? (' · ' + curSurv.busy_pct + '%') : '')));
      }
    }
    var curBandLbl = band === '5g' ? '5 GHz' : '2.4 GHz';
    var curRadio = (state.lastData && state.lastData.radios || []).filter(function (x) { return x.band === curBandLbl; })[0];
    if (curRadio && Number(curRadio.channel) !== bestCh && csaPossible(band)) {
      var bOpt = ce('button', 'btn btn-sm btn-primary', t('rf_csa_opt_btn', { ch: bestCh }));
      bOpt.id = 'rf-csa-opt-btn'; bOpt.type = 'button';
      bOpt.addEventListener('click', function () {
        askConfirm(t('dlg_csa_t'), t('dlg_csa_b', { band: curBandLbl, ch: bestCh }), t('csa_btn')).then(function (yes) {
          if (!yes) return;
          callApi('csaSwitchChannel', { band: band, channel: bestCh, persist: true }).then(function (cr) {
            toast(cr.ok ? t('toast_csa_ok', { freq: cr.freq || '', bw: cr.bw_mhz || '' }) : (cr.error || cr.output || t('failed')), !cr.ok);
            if (cr.ok) { loadRadioAdvanced(); refreshAll(true); }
          });
        });
      });
      chWrap.appendChild(bOpt);
    }
    var eb = $('rf-evil-banner');
    if (eb) {
      var twins = r.evil_twins || [];
      clearEl(eb);
      if (twins.length) {
        var st = ce('div', 'banner-stack');
        st.appendChild(ce('strong', '', t('rf_evil_warn', { list: twins.map(function (x) { return (x.ssid || '?') + ' [' + (x.bssid || '-') + ' @ ' + (x.signal || '-') + ' dBm]'; }).join(', ') })));
        st.appendChild(ce('div', 'banner-sub', t('rf_evil_explain')));
        eb.appendChild(st);
        eb.hidden = false;
      } else eb.hidden = true;
    }
    (r.channels || []).forEach(function (c) {
      var cls = c.count >= 4 ? 'badge-warn' : 'badge-ok';
      chWrap.appendChild(ce('span', 'badge ' + cls, t('rf_ch_badge', { ch: c.channel, n: c.count, sig: c.max_signal })));
    });
    if (!(r.aps || []).length) {
      var tr = ce('tr'), td = ce('td', 'muted', t('no_aps')); td.colSpan = 5; tr.appendChild(td); tb.appendChild(tr);
    } else {
      r.aps.forEach(function (a) {
        var tr = ce('tr');
        [['SSID', a.ssid, false], [t('th_channel'), String(a.channel), false], [t('th_freq'), String(a.freq), false], [t('th_signal'), a.signal + ' dBm', false], ['BSSID', a.bssid, true]].forEach(function (v) {
          var td = ce('td', v[2] ? 'mono' : '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
        });
        tb.appendChild(tr);
      });
    }
  }
  function runRfScan(band) {
    var b24 = $('rf-24-btn'), b5 = $('rf-5-btn');
    b24.disabled = true; b5.disabled = true;
    var chWrap = $('rf-channels'), tb = $('rf-tbody'); clearEl(chWrap); clearEl(tb);
    chWrap.appendChild(ce('span', 'badge', t('scanning_band', { band: band === '5g' ? '5 GHz' : '2.4 GHz' })));
    Promise.all([
      callApi('scanRf', { band: band }),
      callApi('getRadioSurvey').catch(function () { return null; })
    ]).then(function (pair) {
      var r = pair[0];
      if (pair[1] && pair[1].ok) state.lastSurvey = pair[1];
      state.lastRfScan = { band: band, res: r };
      renderRfScanResult();
      toast(t('toast_rf_done', { n: (r.aps || []).length }));
    }).finally(function () { b24.disabled = false; b5.disabled = false; });
  }
  function loadTrafficSummary() {
    var box = $('traffic-badges');
    if (!box) return;
    callApi('getTrafficSummary').then(function (r) {
      clearEl(box);
      if (!r || !r.ok || !r.flows) {
        box.appendChild(ce('span', 'badge', t('traffic_none')));
        return;
      }
      box.appendChild(ce('span', 'badge badge-ok', t('traffic_flows', { n: r.flows }) + ' · ' + fmtBytes(r.total_bytes || 0)));
      (r.categories || []).forEach(function (c) {
        box.appendChild(ce('span', 'badge', c.name + ': ' + fmtBytes(c.bytes || 0) + ' (' + (c.flows || 0) + ')'));
      });
    }).catch(function () {});
  }
  if ($('traffic-refresh-btn')) $('traffic-refresh-btn').addEventListener('click', loadTrafficSummary);

  function loadAutoChannel() {
    if (!$('rf-autochannel-chk')) return;
    callApi('getAutoChannel').then(function (r) {
      if (r && r.ok) $('rf-autochannel-chk').checked = !!r.enabled;
    }).catch(function () {});
  }
  if ($('rf-autochannel-chk')) {
    $('rf-autochannel-chk').addEventListener('change', function () {
      var chk = $('rf-autochannel-chk'), en = chk.checked;
      chk.disabled = true;
      callApi('setAutoChannel', { enabled: en }).then(function (r) {
        toast((r && r.ok) ? t('toast_sys_ok') : (r && r.error || t('failed')), !(r && r.ok));
      }).catch(function () { chk.checked = !en; toast(t('failed'), true); }).finally(function () { chk.disabled = false; });
    });
  }
  $('rf-24-btn').addEventListener('click', function () { runRfScan('24g'); });
  $('rf-5-btn').addEventListener('click', function () { runRfScan('5g'); });

  // Diagnostics & Copy
  function copyBox(elId, msg) {
    var txt = $(elId).textContent || '';
    if (!navigator.clipboard) { toast(t('toast_clip_err'), true); return; }
    navigator.clipboard.writeText(txt).then(function () { toast(msg); });
  }
  $('iperf-btn').addEventListener('click', function () {
    callApi('startIperf3').then(function (r) { toast(t('toast_iperf', { port: r.port || 5201 })); refreshAll(false); });
  });
  $('iperf-copy-btn').addEventListener('click', function () { copyBox('iperf-cmd', t('toast_copy_iperf')); });
  $('log-copy-btn').addEventListener('click', function () { copyBox('log-out', t('toast_copy_logs')); });
  $('diag-form').addEventListener('submit', function (e) {
    e.preventDefault();
    var btn = $('diag-run-btn'); btn.disabled = true; $('diag-out').textContent = t('running');
    callApi('runDiag', { tool: $('diag-tool').value, target: $('diag-target').value.trim(), count: Number($('diag-count').value) }).then(function (r) {
      $('diag-out').textContent = r.output || r.error || t('no_output');
    }).catch(function (err) { $('diag-out').textContent = t('lbl_err') + ' ' + err.message; }).finally(function () { btn.disabled = false; });
  });

  // Guest SSID
  function syncGuestIsoForm() {
    var gi = state.guestIso;
    if (!gi) return;
    var gb = ($('guest-band') && $('guest-band').value) || '24g';
    if ($('guest-block-lan')) $('guest-block-lan').checked = !!(gb === '5g' ? gi.block_5g : gi.block_24g);
    if ($('guest-local-only')) $('guest-local-only').checked = !!(gb === '5g' ? gi.local_5g : gi.local_24g);
    if ($('guest-allow-hosts')) $('guest-allow-hosts').value = Array.isArray(gi.allow_hosts) ? gi.allow_hosts.join(',') : '';
  }
  if ($('guest-band')) $('guest-band').addEventListener('change', syncGuestIsoForm);
  $('guest-form').addEventListener('submit', function (e) {
    e.preventDefault();
    var band = $('guest-band').value, en = $('guest-en').checked;
    var ssid = $('guest-ssid').value.trim(), key = $('guest-key').value;
    var iso = $('guest-iso').checked, vlan = Number($('guest-vlan').value) || 0;
    if (en && (!ssid || key.length < 8)) { toast(t('toast_guest_err'), true); return; }
    var slot = band === '5g' ? 'radio1_1 (5 GHz)' : 'radio0_1 (2.4 GHz)';
    var msg = en ? t('dlg_guest_b_on', { slot: slot, ssid: ssid }) : t('dlg_guest_b_off', { slot: band === '5g' ? 'radio1_1' : 'radio0_1' });
    askConfirm(t('dlg_guest_t'), msg, t('dlg_apply_wifi')).then(function (yes) {
      if (!yes) return;
      callApi('configureGuestSsid', {
        band: band, enabled: en, ssid: ssid, key: key, isolate: iso, vlanid: vlan,
        block_lan: $('guest-block-lan') ? $('guest-block-lan').checked : false,
        local_only: $('guest-local-only') ? $('guest-local-only').checked : false,
        allow_hosts: $('guest-allow-hosts') ? $('guest-allow-hosts').value.trim() : ''
      }).then(function (r) {
        toast(r.ok ? t('toast_guest_ok') : r.reason === 'vlan_off' ? t('guest_vlan_off') : (r.error || t('failed')), !r.ok);
        refreshAll(true);
      });
    });
  });

  // Security, Keys, Password, Tokens, Webhook, Backup, Reboot
  function guardAction(act) { return callApi('configGuard', { action: act }).then(function () { refreshAll(true); }); }
  $('guard-arm-btn').addEventListener('click', function () {
    askConfirm(t('dlg_guard_t'), t('dlg_guard_b'), t('dlg_guard_ok'))
      .then(function (yes) { if (yes) guardAction('arm').then(function () { toast(t('toast_guard_armed')); }); });
  });
  $('guard-confirm-btn').addEventListener('click', function () { guardAction('confirm').then(function () { toast(t('toast_guard_conf')); }); });
  $('rb-confirm-btn').addEventListener('click', function () { guardAction('confirm').then(function () { toast(t('toast_guard_conf')); }); });
  var doRb = function () {
    askConfirm(t('dlg_rb_t'), t('dlg_rb_b'), t('rb_now'))
      .then(function (yes) { if (yes) guardAction('rollback').then(function () { toast(t('toast_rb_done')); }); });
  };
  $('guard-rb-btn').addEventListener('click', doRb); $('rb-now-btn').addEventListener('click', doRb);

  $('ssh-add-form').addEventListener('submit', function (e) {
    e.preventDefault();
    var k = $('ssh-key-in').value.trim(); if (!k) return;
    callApi('manageSshKey', { action: 'add', key: k }).then(function (r) {
      if (r.ok) { $('ssh-key-in').value = ''; toast(t('toast_ssh_add')); refreshAll(true); }
      else toast(r.error || t('toast_ssh_err'), true);
    });
  });

  $('pw-form').addEventListener('submit', function (e) {
    e.preventDefault();
    var p1 = $('pw-new').value, p2 = $('pw-conf').value;
    if (p1.length < 12 || p1 !== p2) { toast(t('toast_pw_match'), true); return; }
    askConfirm(t('dlg_pw_t'), t('dlg_pw_b'), t('pw_update')).then(function (yes) {
      if (!yes) return;
      callApi('setRootPassword', { password: p1 }).then(function (r) {
        $('pw-new').value = ''; $('pw-conf').value = '';
        toast(r.ok ? t('toast_pw_ok') : (r.error || t('failed')), !r.ok);
      });
    });
  });

  $('tok-form').addEventListener('submit', function (e) {
    e.preventDefault();
    callApi('setMetricsToken', { token: $('tok-input').value.trim() }).then(function (r) {
      if (r.ok) { $('tok-input').value = ''; toast(t('toast_tok_on')); refreshAll(true); }
      else toast(r.error || t('toast_tok_err'), true);
    });
  });
  $('tok-clear-btn').addEventListener('click', function () {
    callApi('setMetricsToken', { token: '' }).then(function (r) { if (r.ok) { toast(t('toast_tok_off')); refreshAll(true); } });
  });

  $('wh-form').addEventListener('submit', function (e) {
    e.preventDefault();
    callApi('setWebhookUrl', { url: $('wh-input').value.trim() }).then(function (r) {
      if (r.ok) { $('wh-input').value = ''; toast(t('toast_wh_on')); loadSystemTab(); }
      else toast(r.error || t('toast_wh_err'), true);
    });
  });
  $('wh-clear-btn').addEventListener('click', function () {
    callApi('setWebhookUrl', { url: '' }).then(function (r) { if (r.ok) { toast(t('toast_wh_off')); loadSystemTab(); } });
  });

  $('nas-form').addEventListener('submit', function (e) {
    e.preventDefault();
    callApi('setNasBackup', { enabled: true, key: $('nas-key-in').value.trim() }).then(function (r) {
      if (r.ok) { $('nas-key-in').value = ''; renderNasBackup(r); toast(t('toast_nas_on')); }
      else toast(r.error || t('failed'), true);
    });
  });
  $('nas-off-btn').addEventListener('click', function () {
    callApi('setNasBackup', { enabled: false }).then(function (r) {
      if (r.ok) { renderNasBackup(r); toast(t('toast_nas_off')); }
      else toast(r.error || t('failed'), true);
    });
  });

  $('bk-btn').addEventListener('click', function () {
    $('bk-btn').disabled = true;
    callApi('createBackup').then(function (r) {
      if (!r.ok || !r.b64) { toast(r.error || t('toast_bk_err'), true); return; }
      var bin = atob(r.b64), arr = new Uint8Array(bin.length);
      for (var i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
      var blob = new Blob([arr], { type: 'application/gzip' });
      var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = r.filename || 'i29-pro-backup.tar.gz'; a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
      toast(t('toast_bk_ok', { size: r.size }));
    }).finally(function () { $('bk-btn').disabled = false; });
  });

  $('reboot-btn').addEventListener('click', function () {
    askConfirm(t('dlg_reboot_t'), t('dlg_reboot_b'), t('dlg_reboot_ok')).then(function (yes) {
      if (!yes) return;
      callApi('rebootSystem').then(function () { toast(t('toast_reboot')); stopPolling(); });
    });
  });

  // DNS, Wi-Fi Tuning, System Settings & Crontab
  $('dns-form').addEventListener('submit', function (e) {
    e.preventDefault();
    var dns = $('dns-in').value.trim(); if (!dns) return;
    askConfirm(t('dlg_dns_t'), t('dlg_dns_b', { dns: dns }), t('dlg_dns_ok')).then(function (yes) {
      if (!yes) return;
      callApi('setLanDns', { dns: dns }).then(function (r) {
        toast(r.ok ? t('toast_dns_ok') : (r.error || t('failed')), !r.ok);
        refreshAll(true); loadNetworkAndRoutes();
      });
    });
  });

  if ($('qvlan-lan0-mode')) {
    $('qvlan-lan0-mode').addEventListener('change', function () {
      if ($('qvlan-lan0-vid')) $('qvlan-lan0-vid').disabled = ($('qvlan-lan0-mode').value === 'trunk');
    });
  }
  if ($('qvlan-lan1-mode')) {
    $('qvlan-lan1-mode').addEventListener('change', function () {
      if ($('qvlan-lan1-vid')) $('qvlan-lan1-vid').disabled = ($('qvlan-lan1-mode').value === 'trunk');
    });
  }
  if ($('qvlan-form')) {
    $('qvlan-form').addEventListener('submit', function (e) {
      e.preventDefault();
      var en = !!($('qvlan-en') && $('qvlan-en').checked);
      var list = ($('qvlan-list') && $('qvlan-list').value.trim()) || '1';
      var mgr = Number(($('qvlan-mgr') && $('qvlan-mgr').value) || 1);
      askConfirm(t('dlg_qvlan_t'), t('dlg_qvlan_b', { state: en ? 'ON' : 'OFF', list: list, mgr: mgr }), t('qvlan_apply_btn'))
        .then(function (yes) {
          if (!yes) return;
          callApi('setQvlanConfig', {
            enabled: en,
            vlanlist: list,
            mgr_vlan: mgr,
            pvid: Number(($('qvlan-pvid') && $('qvlan-pvid').value) || 1),
            lan0_trunk: !$('qvlan-lan0-mode') || $('qvlan-lan0-mode').value === 'trunk',
            lan0_vlanid: Number(($('qvlan-lan0-vid') && $('qvlan-lan0-vid').value) || 1),
            lan1_trunk: !!($('qvlan-lan1-mode') && $('qvlan-lan1-mode').value === 'trunk'),
            lan1_vlanid: Number(($('qvlan-lan1-vid') && $('qvlan-lan1-vid').value) || 1),
            ssid_vlans: {
              radio1_0: Number(($('qvlan-r10') && $('qvlan-r10').value) || 1),
              radio0_0: Number(($('qvlan-r00') && $('qvlan-r00').value) || 1),
              radio1_1: Number(($('qvlan-r11') && $('qvlan-r11').value) || 1),
              radio0_1: Number(($('qvlan-r01') && $('qvlan-r01').value) || 1)
            }
          }).then(function (r) {
            toast(r.ok ? t('toast_qvlan_ok') : (r.error || t('failed')), !r.ok);
            refreshAll(true);
          });
        });
    });
  }

  $('wtune-form').addEventListener('submit', function (e) {
    e.preventDefault();
    var dtim = Number($('wtune-dtim').value), bss = $('wtune-bss').checked;
    var payload = { dtim_period: dtim, bss_transition: bss };
    if ($('wtune-beacon')) payload.beacon_int = Number($('wtune-beacon').value || 100);
    if ($('wtune-rts') && cap('rts')) payload.rts_threshold = Number($('wtune-rts').value || 2347);
    if ($('wtune-frag') && cap('frag')) payload.fragm_threshold = Number($('wtune-frag').value || 2346);
    if ($('wtune-inact')) payload.max_inactivity = Number($('wtune-inact').value || 900);
    if ($('wtune-wmm') && cap('wmm_switch')) payload.wmm = $('wtune-wmm').checked;
    if ($('wtune-uapsd')) payload.uapsd = $('wtune-uapsd').checked;
    if ($('wtune-pre')) payload.short_preamble = $('wtune-pre').checked;
    askConfirm(t('dlg_wt_t'), t('dlg_wt_b', { dtim: dtim, bss: bss ? 'ON' : 'OFF' }), t('dlg_apply_wifi'))
      .then(function (yes) {
        if (!yes) return;
        callApi('setWifiTuning', payload).then(function (r) {
          if (r.ok && payload.rts_threshold !== undefined) {
            var rtsVal = String(payload.rts_threshold);
            callApi('setRtsThreshold', { radio: 'radio0', rts: rtsVal }).catch(function () {});
            callApi('setRtsThreshold', { radio: 'radio1', rts: rtsVal }).catch(function () {});
          }
          toast(r.ok ? t('toast_wt_ok') : (r.error || t('failed')), !r.ok);
          refreshAll(true);
        });
      });
  });

  $('sys-tz-btn').addEventListener('click', function () {
    var z = computerTz();
    if (!z) { toast(t('tz_no_rule'), true); return; }
    $('sys-tz').value = z;
    $('sys-tz').focus();   // the status that comes every few seconds leaves the form alone
    toast(t('tz_filled'));
  });

  $('sys-form').addEventListener('submit', function (e) {
    e.preventDefault();
    var sysPayload = {
      hostname: $('sys-host').value.trim(),
      timezone: $('sys-tz').value.trim(),
      log_size: Number($('sys-logsz').value),
      log_ip: $('sys-logip') ? $('sys-logip').value.trim() : '',
      log_port: $('sys-logport') ? Number($('sys-logport').value || 514) : 514,
      log_proto: $('sys-logproto') ? $('sys-logproto').value : 'udp'
    };
    if ($('sys-ntp-en')) sysPayload.ntp_enabled = $('sys-ntp-en').checked;
    if ($('sys-ntp-srv') && $('sys-ntp-srv').value.trim()) sysPayload.ntp_servers = $('sys-ntp-srv').value.trim();
    callApi('setSystemSettings', sysPayload).then(function (r) {
      toast(r.ok ? t('toast_sys_ok') : (r.error || t('failed')), !r.ok);
      loadSystemTab();
      refreshAll(true);   // the clock of the router may have changed
    });
  });

  if ($('sys-time-now-btn') && $('sys-manual-time')) {
    $('sys-time-now-btn').addEventListener('click', function () {
      var d = new Date(), p = function (n) { return String(n).padStart(2, '0'); };
      $('sys-manual-time').value = d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + ' ' +
        p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds());
    });
  }
  if ($('sys-time-form') && $('sys-manual-time')) {
    $('sys-time-form').addEventListener('submit', function (e) {
      e.preventDefault();
      var dt = $('sys-manual-time').value.trim();
      if (!dt) return;
      callApi('setSystemTime', { datetime: dt }).then(function (r) {
        toast(r.ok ? t('ok') : (r.error || t('failed')), !r.ok);
        if (r.ok) refreshAll(true);
      });
    });
  }

  $('cron-save-btn').addEventListener('click', function () {
    var content = $('cron-edit').value;
    askConfirm(t('dlg_cron_t'), t('dlg_cron_b'), t('save_cron'))
      .then(function (yes) {
        if (!yes) return;
        callApi('saveCrontab', { content: content }).then(function (r) {
          toast(r.ok ? t('toast_cron_ok') : (r.error || t('failed')), !r.ok);
          loadSystemTab();
        });
      });
  });

  document.querySelectorAll('[data-hrange]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var lim = Number(btn.dataset.hrange) || 120;
      state.histRange = lim;
      document.querySelectorAll('[data-hrange]').forEach(function (b) { b.classList.toggle('is-active', b === btn); });
      ubusRpc(state.sid, 'i29prod', 'getHistory', { limit: lim }).then(function (res) {
        if (res && res.data) { hydrateHistory(res.data, true); if (state.lastData) renderOverview(state.lastData); }
      }).catch(function () {});
    });
  });

  if ($('storm-form')) {
    $('storm-form').addEventListener('submit', function (e) {
      e.preventDefault();
      callApi('setStormControl', { broadcast: $('storm-bc').checked, multicast: $('storm-mc').checked }).then(function (r) {
        toast(r.ok ? t('toast_storm_ok') : t('failed'), !r.ok);
        loadHardwareOverview();
      });
    });
  }
  if ($('btn-mode-form')) {
    $('btn-mode-form').addEventListener('submit', function (e) {
      e.preventDefault();
      callApi('setButtonAction', { mode: $('btn-mode-sel').value }).then(function (r) {
        toast(r.ok ? t('toast_btn_ok') : (r.error || t('failed')), !r.ok);
        loadHardwareOverview();
      });
    });
  }
  if ($('apmod-reclaim-btn')) {
    $('apmod-reclaim-btn').addEventListener('click', function () {
      $('apmod-reclaim-btn').disabled = true;
      callApi('reclaimApModules', { persist: !!($('apmod-persist') && $('apmod-persist').checked) }).then(function (r) {
        toast(r.ok ? t('toast_apmod_ok', { mem: Math.round((r.mem_avail_kb || 0) / 1024) }) : t('failed'), !r.ok);
        loadHardwareOverview(); refreshAll(false);
      }).catch(function () { $('apmod-reclaim-btn').disabled = false; });
    });
  }

  if ($('roam-refresh-btn')) $('roam-refresh-btn').addEventListener('click', loadRoamEvents);
  if ($('ab-save-a')) $('ab-save-a').addEventListener('click', function () { saveAbSnap('A'); });
  if ($('ab-save-b')) $('ab-save-b').addEventListener('click', function () { saveAbSnap('B'); });
  if ($('ab-clear')) $('ab-clear').addEventListener('click', function () {
    try { localStorage.removeItem(AB_KEY); } catch (e) {}
    renderAbTable();
    toast(t('toast_ab_cleared'));
  });

  if ($('wt-open-btn')) {
    $('wt-open-btn').addEventListener('click', function () {
      var dlg = $('walktest-dialog'); if (!dlg) return;
      state.wtHist = [];
      if (state.lastData) renderWalkTest(state.lastData);
      dlg.showModal();
      if (state.wtTimer) clearInterval(state.wtTimer);
      state.wtTimer = setInterval(function () {
        if (!dlg.open) { clearInterval(state.wtTimer); state.wtTimer = null; return; }
        callFast().then(applyData).catch(function () {});
      }, 1000);
    });
  }
  if ($('walktest-dialog')) {
    $('walktest-dialog').addEventListener('close', function () {
      if (state.wtTimer) { clearInterval(state.wtTimer); state.wtTimer = null; }
    });
  }
  if ($('wt-client-sel')) {
    $('wt-client-sel').addEventListener('change', function (e) {
      state.wtMac = e.target.value; state.wtHist = [];
      if (state.lastData) renderWalkTest(state.lastData);
    });
  }
  if ($('wt-reset-btn')) {
    $('wt-reset-btn').addEventListener('click', function () {
      state.wtHist = [];
      if (state.lastData) renderWalkTest(state.lastData);
    });
  }

  if ($('guest-qr-btn')) {
    $('guest-qr-btn').addEventListener('click', function () {
      var ssid = $('guest-ssid').value.trim(), key = $('guest-key').value;
      if (!ssid) { toast(t('guest_qr_need_ssid'), true); return; }
      var uri = wifiQrUri(ssid, key), svg = makeQrSvg(uri);
      if (!svg) return;
      clearEl($('guest-qr-svg'));
      $('guest-qr-svg').appendChild(svg);
      $('guest-qr-ssid').textContent = 'SSID: ' + ssid;
      $('guest-qr-txt').textContent = uri;
      $('guest-qr-box').hidden = false;
    });
  }
  if ($('guest-qr-copy')) {
    $('guest-qr-copy').addEventListener('click', function () { copyBox('guest-qr-txt', t('toast_qr_copied')); });
  }
  if ($('guest-qr-hide')) {
    $('guest-qr-hide').addEventListener('click', function () { $('guest-qr-box').hidden = true; });
  }

  if ($('pssid-band')) $('pssid-band').addEventListener('change', function () { hydratePrimarySsidForm(state.lastData, true); });
  ['pssid-ssid', 'pssid-enc', 'pssid-en'].forEach(function (id) {
    var el = $(id);
    if (el) el.addEventListener(id === 'pssid-ssid' ? 'input' : 'change', function () { renderPssidWpaWarn(state.lastData); });
  });
  if ($('pssid-wpa-match-btn')) {
    $('pssid-wpa-match-btn').addEventListener('click', function () {
      var target = this.dataset.targetEnc;
      if (target && $('pssid-enc') && $('pssid-enc').querySelector('option[value="' + target + '"]')) {
        $('pssid-enc').value = target;
        renderPssidWpaWarn(state.lastData);
      }
    });
  }
  if ($('rcfg-band')) $('rcfg-band').addEventListener('change', function () { hydrateRadioCfgForm(state.lastData, true); });
  if ($('rcfg-ch')) $('rcfg-ch').addEventListener('change', syncRadioWidths);
  if ($('rcfg-txp')) $('rcfg-txp').addEventListener('input', function () { updateTxPowerReadout(); });
  document.querySelectorAll('.txp-preset').forEach(function (btn) {
    btn.addEventListener('click', function () {
      if (!$('rcfg-txp')) return;
      var pct = Number(btn.dataset.pct) || 100;
      $('rcfg-txp').value = String(pct);
      updateTxPowerReadout(pct);
    });
  });
  if ($('macf-sec')) $('macf-sec').addEventListener('change', function () { hydrateMacFilterForm(state.lastData, true); });
  if ($('mpsk-sec')) $('mpsk-sec').addEventListener('change', function () { renderMultiPsk(state.lastData); });
  if ($('mpsk-form')) {
    $('mpsk-form').addEventListener('submit', function (e) {
      e.preventDefault();
      var sec = $('mpsk-sec').value;
      var lbl = ($('mpsk-label').value || '').trim();
      var mac = ($('mpsk-mac').value || '').trim();
      var key = $('mpsk-key').value || '';
      if (key.length < 8 || key.length > 63) { toast(t('toast_pssid_err'), true); return; }
      callApi('manageMultiPsk', { section: sec, action: 'add', label: lbl, mac: mac, key: key }).then(function (r) {
        toast(r.ok ? t(r.hot_reloaded ? 'toast_mpsk_hot' : 'toast_mpsk_guard') : (r.error || t('failed')), !r.ok);
        if (r.ok) { $('mpsk-label').value = ''; $('mpsk-mac').value = ''; $('mpsk-key').value = ''; refreshAll(true); }
      });
    });
  }
  if ($('mpsk-clear-btn')) {
    $('mpsk-clear-btn').addEventListener('click', function () {
      var sec = $('mpsk-sec').value;
      askConfirm(t('dlg_mpsk_clr_t'), t('dlg_mpsk_clr_b', { sec: sec }), t('mpsk_clear_btn')).then(function (yes) {
        if (!yes) return;
        callApi('manageMultiPsk', { section: sec, action: 'clear' }).then(function (r) {
          toast(r.ok ? t('toast_mpsk_clr') : (r.error || t('failed')), !r.ok);
          if (r.ok) refreshAll(true);
        });
      });
    });
  }
  if ($('pssid-eye') && $('pssid-key')) {
    $('pssid-eye').addEventListener('click', function () {
      var show = ($('pssid-key').type === 'password');
      $('pssid-key').type = show ? 'text' : 'password';
      $('pssid-eye').setAttribute('aria-pressed', show ? 'true' : 'false');
      $('pssid-eye').textContent = t(show ? 'hide_pw' : 'show_pw');
    });
  }
  if ($('primary-ssid-form')) {
    $('primary-ssid-form').addEventListener('submit', function (e) {
      e.preventDefault();
      var band = $('pssid-band').value, ssid = $('pssid-ssid').value.trim();
      var enc = $('pssid-enc').value, key = $('pssid-key').value;
      if (!ssid || (key && (key.length < 8 || key.length > 63))) { toast(t('toast_pssid_err'), true); return; }
      askConfirm(t('dlg_pssid_t'), t('dlg_pssid_b', { band: band === '5g' ? '5 GHz' : '2.4 GHz', ssid: ssid, enc: enc }), t('dlg_apply_wifi')).then(function (yes) {
        if (!yes) return;
        callApi('setPrimarySsid', {
          band: band, ssid: ssid, encryption: enc, key: key,
          maxassoc: Number($('pssid-max').value) || Number($('pssid-max').max) || 64,
          disabled: !$('pssid-en').checked, hidden: $('pssid-hid').checked, isolate: $('pssid-iso').checked,
          ft: $('pssid-ft') ? $('pssid-ft').checked : false,
          mobility_domain: $('pssid-md') ? $('pssid-md').value.trim() : ''
        }).then(function (r) {
          toast(r.ok ? t('toast_pssid_ok') : (r.error || t('failed')), !r.ok);
          if (r.ok) { $('pssid-key').value = ''; refreshAll(true); }
        });
      });
    });
  }
  if ($('radio-cfg-form')) {
    $('radio-cfg-form').addEventListener('submit', function (e) {
      e.preventDefault();
      var band = $('rcfg-band').value, ch = $('rcfg-ch').value, ht = $('rcfg-ht').value;
      var pct = Math.max(10, Math.min(100, Math.round(Number($('rcfg-txp').value) || 100)));
      var b = getTxBounds(), txp = txPctToDbm(pct, b.mn, b.mx);
      var withTx = cap('tx_scale');   // 6.12: the power has one control, the limit card, and a channel change leaves it alone
      var txLbl = withTx ? pct + '% (' + txp + ' dBm)' : t('unchanged_lbl');
      var cty = ($('rcfg-country').value || 'FR').trim().toUpperCase();
      var body = t('dlg_rcfg_b', { band: band === '5g' ? '5 GHz' : '2.4 GHz', ch: ch, ht: ht, txp: txLbl, country: cty });
      var width = ht === 'auto' ? Math.min(80, radioTopWidth(Number(ch))) : Number(ht.replace(/\D/g, ''));
      var radar = (!cap('acs') && band === '5g') ? radarCheckSec(Number(ch), width) : 0;
      if (radar) body += ' ' + t('dlg_rcfg_radar', { min: radar / 60 });
      askConfirm(t('dlg_rcfg_t'), body, t('dlg_apply_wifi')).then(function (yes) {
        if (!yes) return;
        var rq = { band: band, channel: ch, htmode: ht, country: cty };
        if (withTx) rq.txpower = txp;
        callApi('setRadioConfig', rq).then(function (r) {
          toast(r.ok ? t('toast_rcfg_ok') : (r.error || t('failed')), !r.ok);
          if (r.ok) refreshAll(true);
        });
      });
    });
  }
  if ($('wav-adv-refresh')) $('wav-adv-refresh').addEventListener('click', loadRadioAdvanced);
  if ($('rcfg-csa-btn')) {
    $('rcfg-csa-btn').addEventListener('click', function () {
      var band = $('rcfg-band').value, rawCh = $('rcfg-ch').value, ch = Number(rawCh);
      if (!rawCh || rawCh === 'auto' || !(ch > 0)) { toast(t('toast_csa_need_ch'), true); return; }
      var bLbl = band === '5g' ? '5 GHz' : '2.4 GHz';
      askConfirm(t('dlg_csa_t'), t('dlg_csa_b', { band: bLbl, ch: ch }), t('csa_btn')).then(function (yes) {
        if (!yes) return;
        callApi('csaSwitchChannel', { band: band, channel: ch, persist: true }).then(function (r) {
          toast(r.ok ? t('toast_csa_ok', { freq: r.freq || '', bw: r.bw_mhz || '' }) : (r.error || r.output || t('failed')), !r.ok);
          if (r.ok) { loadRadioAdvanced(); refreshAll(true); }
        });
      });
    });
  }
  if ($('macf-form')) {
    $('macf-form').addEventListener('submit', function (e) {
      e.preventDefault();
      var sec = $('macf-sec').value, mode = $('macf-mode').value, macs = $('macf-macs').value.trim();
      var cnt = macs ? macs.split(/[\s,;]+/).filter(Boolean).length : 0;
      askConfirm(t('dlg_macf_t'), t('dlg_macf_b', { sec: sec, mode: mode, n: cnt }), t('dlg_apply_wifi')).then(function (yes) {
        if (!yes) return;
        callApi('setMacFilter', { section: sec, mode: mode, macs: macs }).then(function (r) {
          toast(r.ok ? t('toast_macf_ok') : (r.error || t('failed')), !r.ok);
          if (r.ok) refreshAll(true);
        });
      });
    });
  }
  function loadDhcpLeases() {
    var box = $('dhcp-leases-list');
    if (!box) return;
    callApi('getDhcpLeases').then(function (r) {
      if (!r || !r.ok) return;
      clearEl(box);
      (r.static || []).forEach(function (l) {
        var b = ce('span', 'badge badge-neutral mono', (l.name ? l.name + ' ' : '') + l.ip + ' (' + l.mac + ') ');
        var del = ce('button', 'btn btn-xs', '×');
        del.type = 'button';
        del.addEventListener('click', function () {
          callApi('manageDhcpLease', { action: 'delete', section: l.section }).then(function (res) {
            toast(res.ok ? t('toast_lease_ok') : (res.error || t('failed')), !res.ok);
            if (res.ok) loadDhcpLeases();
          });
        });
        b.appendChild(del);
        box.appendChild(b);
      });
    }).catch(function () {});
  }
  if ($('dhcp-leases-refresh')) $('dhcp-leases-refresh').addEventListener('click', loadDhcpLeases);
  if ($('dhcp-lease-form')) {
    $('dhcp-lease-form').addEventListener('submit', function (e) {
      e.preventDefault();
      callApi('manageDhcpLease', {
        action: 'add',
        name: $('lease-name').value.trim(),
        mac: $('lease-mac').value.trim(),
        ip: $('lease-ip').value.trim()
      }).then(function (r) {
        toast(r.ok ? t('toast_lease_ok') : (r.error || t('failed')), !r.ok);
        if (r.ok) { $('lease-name').value = ''; $('lease-mac').value = ''; $('lease-ip').value = ''; loadDhcpLeases(); }
      });
    });
  }
  if ($('dm-mode')) $('dm-mode').addEventListener('change', syncDeviceModeFields);
  if ($('dm-ap-proto')) $('dm-ap-proto').addEventListener('change', syncDeviceModeFields);
  if ($('dm-wan-proto')) $('dm-wan-proto').addEventListener('change', syncDeviceModeFields);
  if ($('dm-wan-vlan')) $('dm-wan-vlan').addEventListener('input', syncDeviceModeFields);
  if ($('dm-lan-vlan')) $('dm-lan-vlan').addEventListener('input', syncDeviceModeFields);
  if ($('mode-cfg-form')) {
    ['input', 'change'].forEach(function (ev) {
      $('mode-cfg-form').addEventListener(ev, function () { state.dmDirty = true; });
    });
    $('mode-cfg-form').addEventListener('submit', function (e) {
      e.preventDefault();
      var mode = $('dm-mode').value;
      var payload = (mode === 'router')
        ? {
          mode: 'router',
          wan_proto: $('dm-wan-proto').value,
          wan_vlan: Number($('dm-wan-vlan').value) || 0,
          lan_vlan: Number($('dm-lan-vlan').value) || 0,
          wan_ip: $('dm-wan-ip').value.trim(),
          wan_mask: $('dm-wan-mask').value.trim(),
          wan_gw: $('dm-wan-gw').value.trim(),
          wan_dns: $('dm-wan-dns').value.trim(),
          pppoe_user: $('dm-pppoe-user') ? $('dm-pppoe-user').value.trim() : '',
          pppoe_pass: $('dm-pppoe-pass') ? $('dm-pppoe-pass').value : '',
          lan_ip: $('dm-lan-ip').value.trim() || '192.168.10.1',
          lan_mask: $('dm-lan-mask').value.trim() || '255.255.255.0',
          dhcp_start: Number($('dm-dhcp-start').value) || 100,
          dhcp_limit: Number($('dm-dhcp-limit').value) || 150
        }
        : {
          mode: 'ap',
          lan_proto: $('dm-ap-proto').value,
          lan_ip: $('dm-ap-ip').value.trim(),
          lan_mask: $('dm-ap-mask').value.trim() || '255.255.255.0',
          lan_gw: $('dm-ap-gw').value.trim(),
          lan_dns: $('dm-ap-dns').value.trim()
        };
      var msg = (mode === 'router')
        ? t('dlg_dm_rt_b', { ip: payload.lan_ip })
        : t('dlg_dm_ap_b', { ip: payload.lan_proto === 'dhcp' ? 'DHCP' : payload.lan_ip });
      askConfirm(t('dlg_dm_t'), msg, t('apply_guard')).then(function (yes) {
        if (!yes) return;
        callApi('setDeviceMode', payload).then(function (r) {
          toast(r.ok ? t('toast_dm_ok') : (r.error || t('failed')), !r.ok);
          if (r.ok) { state.dmDirty = false; refreshAll(true); loadNetworkAndRoutes(); }
        });
      });
    });
  }
  if ($('lan-proto')) {
    $('lan-proto').addEventListener('change', function () {
      var isDhcp = ($('lan-proto').value === 'dhcp');
      $('lan-ip').disabled = isDhcp; $('lan-mask').disabled = isDhcp; $('lan-gw').disabled = isDhcp;
    });
  }
  if ($('lan-cfg-form')) {
    $('lan-cfg-form').addEventListener('submit', function (e) {
      e.preventDefault();
      var proto = $('lan-proto').value, ip = $('lan-ip').value.trim();
      askConfirm(t('dlg_lancfg_t'), t('dlg_lancfg_b', { proto: proto, ip: proto === 'dhcp' ? 'DHCP' : ip }), t('apply')).then(function (yes) {
        if (!yes) return;
        callApi('setLanConfig', {
          proto: proto, ipaddr: ip, netmask: $('lan-mask').value.trim(),
          gateway: $('lan-gw').value.trim(), dns: $('lan-dns').value.trim()
        }).then(function (r) {
          toast(r.ok ? t('toast_lancfg_ok') : (r.error || t('failed')), !r.ok);
          if (r.ok) { refreshAll(true); loadNetworkAndRoutes(); }
        });
      });
    });
  }
  if ($('ipv6-mode')) {
    $('ipv6-mode').addEventListener('change', function () {
      var m = $('ipv6-mode').value;
      var isSt = (m === 'static');
      $('ipv6-addr').disabled = !isSt;
      $('ipv6-gw').disabled = !isSt;
      $('ipv6-ra').disabled = (m === 'disabled');
    });
  }
  if ($('ipv6-cfg-form')) {
    $('ipv6-cfg-form').addEventListener('submit', function (e) {
      e.preventDefault();
      var mode = $('ipv6-mode').value;
      var addr = $('ipv6-addr').value.trim();
      var gw = $('ipv6-gw').value.trim();
      var ra = $('ipv6-ra').checked;
      askConfirm(t('dlg_ipv6_t'), t('dlg_ipv6_b', { mode: mode }), t('apply')).then(function (yes) {
        if (!yes) return;
        callApi('setIpv6Config', { mode: mode, ip6addr: addr, ip6gw: gw, accept_ra: ra }).then(function (r) {
          toast(r.ok ? t('toast_ipv6_ok') : (r.error || t('failed')), !r.ok);
          if (r.ok) { refreshAll(true); loadNetworkAndRoutes(); }
        });
      });
    });
  }

  // Mini-IDS, Band Steering, Diagnostics Export, Restore Backup, TLS Upload, Updates, Kiosk, Alerts & Cmd+K
  if ($('ids-approve-btn')) {
    $('ids-approve-btn').addEventListener('click', function () {
      callApi('manageKnownMacs', { action: 'approve_all' }).then(function (r) {
        toast(r.ok ? t('toast_ids_ok') : (r.error || t('failed')), !r.ok);
        refreshAll(true);
      });
    });
  }
  if ($('ids-clear-btn')) {
    $('ids-clear-btn').addEventListener('click', function () {
      callApi('manageKnownMacs', { action: 'clear' }).then(function (r) {
        toast(r.ok ? t('toast_ids_ok') : (r.error || t('failed')), !r.ok);
        refreshAll(true);
      });
    });
  }
  if ($('steer-form')) {
    $('steer-form').addEventListener('submit', function (e) {
      e.preventDefault();
      callApi('setBandSteering', {
        enable: $('steer-en').checked,
        en_btm: $('steer-btm').checked || !cap('btm_switch'),
        lrssi_5: Number($('steer-l5').value),
        lrssi_2: Number($('steer-l2').value),
        rssi_delta: Number($('steer-delta').value)
      }).then(function (r) {
        toast(r.ok ? t('toast_steer_ok') : (r.error || t('failed')), !r.ok);
        refreshAll(true);
      });
    });
  }
  if ($('wsched-form')) {
    $('wsched-form').addEventListener('submit', function (e) {
      e.preventDefault();
      var en = $('wsched-en').checked, target = $('wsched-target').value;
      var offH = Number($('wsched-off').value), onH = Number($('wsched-on').value);
      callApi('setWifiSchedule', { enabled: en, target: target, off_hour: offH, on_hour: onH }).then(function (r) {
        toast(r.ok ? t(en ? 'toast_wsched_on' : 'toast_wsched_off', { off: offH, on: onH }) : (r.error || t('failed')), !r.ok);
        refreshAll(true);
      });
    });
  }
  if ($('upd-check-btn')) {
    $('upd-check-btn').addEventListener('click', function () {
      var st = $('upd-status'); st.textContent = t('upd_checking');
      fetch('https://api.github.com/repos/morgeek/tenda-i29-OpenWRT/releases/latest').then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      }).then(function (j) {
        st.textContent = t('upd_latest', { tag: j.tag_name || '-' });
      }).catch(function () { st.textContent = t('upd_err'); });
    });
  }
  if ($('diag-anon-btn')) {
    $('diag-anon-btn').addEventListener('click', function () {
      var d = state.lastData || {}, ds = state.daemonStats || {};
      var maskMac = function (m) { return String(m || '').slice(0, 8) + ':xx:xx:xx'; };
      var report = {
        ts: new Date().toISOString(),
        daemon: ds,
        health: d.health,
        thermal: d.thermal,
        ppa: d.ppa,
        system: d.system,
        ports: d.ports,
        ping: d.ping,
        radios: (d.radios || []).map(function (r) { return Object.assign({}, r, { ssid: '<REDACTED>' }); }),
        stations_summary: (d.stations || []).map(function (s) { return { band: s.band, oui: maskMac(s.mac), signal: s.signal, snr_db: s.snr_db, tx_mbps: s.tx_mbps, retries: s.tx_retries }; })
      };
      var blob = new Blob([JSON.stringify(report, null, 2) + '\n'], { type: 'text/plain;charset=utf-8' });
      var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'i29-pro-diag-anonymized.txt'; a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
      toast(t('toast_diag_anon'));
    });
  }
  if ($('restore-btn')) {
    $('restore-btn').addEventListener('click', function () {
      var inp = $('restore-file'), file = inp && inp.files && inp.files[0];
      // The web server takes 64 KiB per request: 48,000 bytes once written in base64 (today's backups: about 9 KiB)
      if (!file || file.size > 48000) { toast(t('restore_pick_err'), true); return; }
      askConfirm(t('dlg_restore_t'), t('dlg_restore_b'), t('restore_btn')).then(function (yes) {
        if (!yes) return;
        var fr = new FileReader();
        fr.onload = function () {
          var bytes = new Uint8Array(fr.result), bin = '';
          for (var i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
          callApi('restoreBackup', { b64: btoa(bin) }).then(function (r) {
            var kept = (Array.isArray(r.replaced) ? r.replaced : []).map(function (x) {
              return (x.radio === 'radio1' ? '5 GHz' : '2.4 GHz') + ' ' + (x.from || '-') + ' → ' + x.to;
            }).join(', ');
            toast(r.ok ? t('toast_restore_ok', { n: r.entries || 0 }) + (kept ? ' ' + t('toast_restore_fit', { what: kept }) : '') : (r.error || t('failed')), !r.ok);
            refreshAll(true);
          });
        };
        fr.readAsArrayBuffer(file);
      });
    });
  }
  if ($('tls-form')) {
    $('tls-form').addEventListener('submit', function (e) {
      e.preventDefault();
      var cert = $('tls-cert').value.trim(), key = $('tls-key').value.trim();
      askConfirm(t('dlg_tls_t'), t('dlg_tls_b'), t('tls_upload_btn')).then(function (yes) {
        if (!yes) return;
        callApi('uploadTlsCert', { cert: cert, key: key }).then(function (r) {
          toast(r.ok ? t('toast_tls_ok') : (r.error || t('failed')), !r.ok);
          if (r.ok) { $('tls-cert').value = ''; $('tls-key').value = ''; refreshAll(true); }
        });
      });
    });
  }
  if ($('https-redir-form')) {
    $('https-redir-form').addEventListener('submit', function (e) {
      e.preventDefault();
      var en = $('https-redir-en').checked;
      askConfirm(t('dlg_redir_t'), t('dlg_redir_b', { state: en ? 'ON' : 'OFF' }), t('apply_guard')).then(function (yes) {
        if (!yes) return;
        callApi('setHttpsRedirect', { enabled: en }).then(function (r) {
          toast(r.ok ? t('toast_redir_ok') : (r.error || t('failed')), !r.ok);
          if (r.ok) refreshAll(true);
        });
      });
    });
  }
  if ($('acme-provider')) {
    $('acme-provider').addEventListener('change', function () {
      var p = $('acme-provider').value;
      if ($('acme-zone-wrap')) $('acme-zone-wrap').hidden = (p !== 'cloudflare');
      if ($('acme-webhook-wrap')) $('acme-webhook-wrap').hidden = (p !== 'webhook');
    });
  }
  if ($('acme-form')) {
    $('acme-form').addEventListener('submit', function (e) {
      e.preventDefault();
      var payload = {
        enabled: !!($('acme-en') && $('acme-en').checked),
        staging: !!($('acme-staging') && $('acme-staging').checked),
        domain: $('acme-domain') ? $('acme-domain').value.trim() : '',
        email: $('acme-email') ? $('acme-email').value.trim() : '',
        provider: $('acme-provider') ? $('acme-provider').value : 'cloudflare',
        api_token: $('acme-token') ? $('acme-token').value.trim() : '',
        zone_id: $('acme-zone') ? $('acme-zone').value.trim() : '',
        webhook_url: $('acme-webhook') ? $('acme-webhook').value.trim() : '',
        propagation_sec: Number(($('acme-prop') && $('acme-prop').value) || 20)
      };
      callApi('setAcmeConfig', payload).then(function (r) {
        toast(r.ok ? t('toast_acme_saved') : (r.error || t('failed')), !r.ok);
        if (r.ok) {
          if ($('acme-token')) $('acme-token').value = '';
          refreshAll(true);
        }
      });
    });
  }
  if ($('acme-run-btn')) {
    $('acme-run-btn').addEventListener('click', function () {
      var dom = ($('acme-domain') && $('acme-domain').value.trim()) || '-';
      askConfirm(t('dlg_acme_run_t'), t('dlg_acme_run_b', { domain: dom }), t('acme_run_btn')).then(function (yes) {
        if (!yes) return;
        callApi('runAcmeRenew', { force: true }).then(function (r) {
          toast(r.ok ? t('toast_acme_started') : (r.error || t('failed')), !r.ok);
          if (r.ok) refreshAll(true);
        });
      });
    });
  }
  function setKiosk(on) {
    state.kiosk = !!on;
    document.body.classList.toggle('is-kiosk', state.kiosk);
    if ($('kiosk-btn')) $('kiosk-btn').classList.toggle('is-active', state.kiosk);
  }
  if ($('kiosk-btn')) $('kiosk-btn').addEventListener('click', function () { setKiosk(!state.kiosk); });
  if ($('alerts-btn')) {
    $('alerts-btn').addEventListener('click', function () {
      if (!window.Notification) return;
      if (!state.alertsOn) {
        Notification.requestPermission().then(function (perm) {
          state.alertsOn = (perm === 'granted');
          $('alerts-btn').classList.toggle('is-on', state.alertsOn);
          toast(t(state.alertsOn ? 'toast_alerts_on' : 'toast_alerts_off'), !state.alertsOn);
        });
      } else {
        state.alertsOn = false;
        $('alerts-btn').classList.remove('is-on');
        toast(t('toast_alerts_off'));
      }
    });
  }
  if ($('health-explain-btn')) {
    $('health-explain-btn').addEventListener('click', function () {
      state.alertsExpanded = !state.alertsExpanded;
      if (state.lastData) renderBanners(state.lastData);
    });
  }
  function renderCmdkList() {
    var box = $('cmdk-list'), q = ($('cmdk-input') && $('cmdk-input').value || '').toLowerCase();
    if (!box) return;
    clearEl(box);
    var items = [];
    ALL_TABS.forEach(function (tb) {
      items.push({ lbl: t('tab_' + tb), sub: 'Tab', fn: function () { var b = document.querySelector('.nav-btn[data-tab="' + tb + '"]'); if (b) b.click(); } });
    });
    items.push({ lbl: t('wiz_open_btn'), sub: 'Wizard', fn: function () { openWizard(1); } });
    items.push({ lbl: t('walk_test_btn'), sub: 'RF', fn: function () { if ($('wt-open-btn')) $('wt-open-btn').click(); } });
    items.push({ lbl: t('led_on_btn'), sub: 'LED', fn: function () { if ($('led-on-btn')) $('led-on-btn').click(); } });
    items.push({ lbl: t('led_off_btn'), sub: 'LED', fn: function () { if ($('led-off-btn')) $('led-off-btn').click(); } });
    items.push({ lbl: t('led_find_btn'), sub: 'LED', fn: function () { if ($('led-find-btn')) $('led-find-btn').click(); } });
    items.push({ lbl: t('kiosk_btn'), sub: 'View', fn: function () { setKiosk(!state.kiosk); } });
    items.push({ lbl: t('diag_anon_btn'), sub: 'Diag', fn: function () { if ($('diag-anon-btn')) $('diag-anon-btn').click(); } });
    ((state.lastData && state.lastData.stations) || []).forEach(function (s) {
      var nm = (getSavedNames()[s.mac]) || fmtClientHost(s.hostname) || s.mac;
      items.push({ lbl: nm + ' (' + (s.ip || s.mac) + ')', sub: s.band || 'STA', fn: function () {
        state.search = s.mac; if ($('cli-search')) $('cli-search').value = s.mac;
        if (state.lastData) renderClients(state.lastData);
        var b = document.querySelector('.nav-btn[data-tab="clients"]'); if (b) b.click();
      } });
    });
    var norm = function (s) { return s.toLowerCase().replace(/[-\s]/g, ''); };
    var qNorm = norm(q);
    items.filter(function (it) { return !qNorm || norm(it.lbl + ' ' + it.sub).indexOf(qNorm) !== -1; }).slice(0, 12).forEach(function (it) {
      var btn = ce('button', 'btn btn-sm cmdk-item'); btn.type = 'button';
      btn.appendChild(ce('span', '', it.lbl));
      btn.appendChild(ce('span', 'badge', it.sub));
      btn.addEventListener('click', function () { $('cmdk-dialog').close(); it.fn(); });
      box.appendChild(btn);
    });
  }
  function openCmdk() {
    var dlg = $('cmdk-dialog'); if (!dlg || !state.sid) return;
    if ($('cmdk-input')) $('cmdk-input').value = '';
    renderCmdkList();
    dlg.showModal();
    if ($('cmdk-input')) $('cmdk-input').focus();
  }
  if ($('cmdk-btn')) $('cmdk-btn').addEventListener('click', openCmdk);
  if ($('cmdk-input')) {
    $('cmdk-input').addEventListener('input', renderCmdkList);
    $('cmdk-input').addEventListener('keydown', function (e) {
      if (e.key === 'Enter') {
        var first = $('cmdk-list') && $('cmdk-list').querySelector('.cmdk-item');
        if (first) { e.preventDefault(); first.click(); }
      }
    });
  }
  document.addEventListener('keydown', function (e) {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); openCmdk(); }
    else if (e.key === 'Escape' && $('cmdk-dialog') && $('cmdk-dialog').open) { $('cmdk-dialog').close(); }
  });

  // Setup Wizard & Tour
  function renderWizard() {
    var step = Math.max(1, Math.min(4, state.wizardStep || 1));
    state.wizardStep = step;
    if ($('wiz-step-badge')) $('wiz-step-badge').textContent = step + ' / 4';
    for (var i = 1; i <= 4; i++) {
      var pane = $('wiz-pane-' + i);
      if (pane) pane.hidden = (i !== step);
    }
    document.querySelectorAll('.wiz-step-btn').forEach(function (b) {
      b.classList.toggle('is-active', Number(b.dataset.wizStep) === step);
    });
    if ($('wiz-prev-btn')) $('wiz-prev-btn').disabled = (step === 1);
    if ($('wiz-next-btn')) $('wiz-next-btn').textContent = t(step === 4 ? 'wiz_finish' : 'wiz_next');

    if ($('wiz-card-ap')) $('wiz-card-ap').classList.toggle('is-selected', state.wizardSelMode !== 'router');
    if ($('wiz-card-router')) $('wiz-card-router').classList.toggle('is-selected', state.wizardSelMode === 'router');

    var d = state.lastData || {};
    var ws = $('wiz-wifi-summary');
    if (ws) {
      clearEl(ws);
      var r5 = d.radio_config && d.radio_config['5g'];
      var p5 = d.primary_ssids && d.primary_ssids['5g'];
      if (p5) ws.appendChild(ce('span', 'badge badge-ok', '5G: ' + (p5.ssid || '-')));
      if (r5) {
        var pct5 = txDbmToPct(r5.txpower, r5.min_txpower, r5.max_txpower);
        ws.appendChild(ce('span', 'badge', t('ch_short') + ' ' + r5.channel + ' (' + r5.htmode + ')'));
        ws.appendChild(ce('span', 'badge badge-ok', 'TX: ' + (cap('tx_scale') ? pct5 + '% (' + r5.txpower + ' dBm)' : r5.txpower + ' dBm')));
      }
      if (!ws.children.length) ws.appendChild(ce('span', 'muted', '-'));
    }

    var sl = $('wiz-sec-list');
    if (sl) {
      clearEl(sl);
      var sec = d.security || {};
      [
        [t('wiz_sec_https'), !!(sec.https_enabled && sec.redirect_https)],
        [t('wiz_sec_guard'), true],
        [cap('ppa') ? t('wiz_sec_cron') : '', sec.cron_clean !== false],
        [t('wiz_sec_tok'), !!sec.metrics_token_active]
      ].filter(function (row) { return row[0]; }).forEach(function (row) {
        var item = ce('div', 'wiz-check-item');
        item.appendChild(ce('span', '', row[0]));
        item.appendChild(ce('span', 'badge ' + (row[1] ? 'badge-ok' : 'badge-warn'), row[1] ? t('wiz_sec_active') : 'OFF'));
        sl.appendChild(item);
      });
    }
  }

  function openWizard(step) {
    var dlg = $('wizard-dialog'); if (!dlg) return;
    var dm = state.lastData && state.lastData.device_mode;
    state.wizardSelMode = (dm && dm.mode === 'router') ? 'router' : 'ap';
    if ($('wiz-apply-mode')) $('wiz-apply-mode').checked = false;
    state.wizardStep = step || 1;
    renderWizard();
    if (!dlg.open) dlg.showModal();
  }

  function finishWizard(applyModeIfChecked) {
    var dlg = $('wizard-dialog');
    try { localStorage.setItem(WIZ_KEY, '1'); } catch (e) {}
    callApi('setWizardDone', { done: true }).catch(function () {});
    if (dlg && dlg.open) dlg.close();
    var dm = state.lastData && state.lastData.device_mode;
    var curMode = (dm && dm.mode === 'router') ? 'router' : 'ap';
    if (applyModeIfChecked && $('wiz-apply-mode') && $('wiz-apply-mode').checked && state.wizardSelMode !== curMode) {
      var nb = document.querySelector('.nav-btn[data-tab="network"]');
      if (nb) nb.click();
      if ($('dm-mode')) {
        $('dm-mode').value = state.wizardSelMode;
        syncDeviceModeFields();
      }
      toast(t('wiz_open_mode_tab'));
    }
  }

  if ($('wizard-open-btn')) $('wizard-open-btn').addEventListener('click', function () { closeDrawer(false); openWizard(1); });
  if ($('mode-wiz-btn')) $('mode-wiz-btn').addEventListener('click', function () { openWizard(1); });
  document.querySelectorAll('.wiz-step-btn').forEach(function (b) {
    b.addEventListener('click', function () { state.wizardStep = Number(b.dataset.wizStep) || 1; renderWizard(); });
  });
  document.querySelectorAll('.wiz-card').forEach(function (c) {
    c.addEventListener('click', function () { state.wizardSelMode = c.dataset.wizMode || 'ap'; renderWizard(); });
  });
  document.querySelectorAll('.wiz-tx-btn').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var d = state.lastData || {}, r5 = (d.radio_config && d.radio_config['5g']) || { channel: '36', htmode: 'VHT80', min_txpower: 8, max_txpower: 16, country: 'FR' };
      var pct = Number(btn.dataset.pct) || 100;
      var txp = txPctToDbm(pct, r5.min_txpower || 8, r5.max_txpower || 16);
      askConfirm(t('dlg_rcfg_t'), t('dlg_rcfg_b', { band: '5 GHz', ch: r5.channel || '36', ht: r5.htmode || 'VHT80', txp: pct + '% (' + txp + ' dBm)', country: r5.country || 'FR' }), t('dlg_apply_wifi')).then(function (yes) {
        if (!yes) return;
        callApi('setRadioConfig', { band: '5g', channel: String(r5.channel || '36'), htmode: r5.htmode || 'VHT80', txpower: txp, country: r5.country || 'FR' }).then(function (r) {
          toast(r.ok ? t('toast_rcfg_ok') : (r.error || t('failed')), !r.ok);
          if (r.ok) refreshAll(true);
        });
      });
    });
  });
  if ($('wiz-go-net-btn')) $('wiz-go-net-btn').addEventListener('click', function () { finishWizard(false); var b = document.querySelector('.nav-btn[data-tab="network"]'); if (b) b.click(); });
  if ($('wiz-go-wifi-btn')) $('wiz-go-wifi-btn').addEventListener('click', function () { finishWizard(false); var b = document.querySelector('.nav-btn[data-tab="wifi"]'); if (b) b.click(); });
  if ($('wiz-go-sec-btn')) $('wiz-go-sec-btn').addEventListener('click', function () { finishWizard(false); var b = document.querySelector('.nav-btn[data-tab="security"]'); if (b) b.click(); });
  document.querySelectorAll('.wiz-tour-card').forEach(function (c) {
    c.addEventListener('click', function () {
      var tab = c.dataset.wizTab;
      finishWizard(false);
      var b = tab && document.querySelector('.nav-btn[data-tab="' + tab + '"]');
      if (b) b.click();
    });
  });
  if ($('wiz-skip-btn')) $('wiz-skip-btn').addEventListener('click', function () { finishWizard(false); });
  if ($('wiz-prev-btn')) $('wiz-prev-btn').addEventListener('click', function () { if (state.wizardStep > 1) { state.wizardStep--; renderWizard(); } });
  if ($('wiz-next-btn')) $('wiz-next-btn').addEventListener('click', function () {
    if (state.wizardStep < 4) { state.wizardStep++; renderWizard(); }
    else { finishWizard(true); }
  });

  if ($('paused-clear-btn')) {
    $('paused-clear-btn').addEventListener('click', function () {
      callApi('managePausedMacs', { action: 'clear' }).then(function (r) {
        toast(r.ok ? t('toast_pause_ok') : (r.error || t('failed')), !r.ok);
        if (r.ok) refreshAll(true);
      });
    });
  }
  if ($('fleet-poll-btn')) $('fleet-poll-btn').addEventListener('click', function () { loadFleet(true); });
  if ($('fleet-form')) {
    $('fleet-form').addEventListener('submit', function (e) {
      e.preventDefault();
      callApi('manageFleetPeers', {
        action: 'add',
        name: $('fleet-name').value.trim(),
        host: $('fleet-host').value.trim(),
        port: Number($('fleet-port').value) || 443,
        token: $('fleet-tok').value.trim(),
        pin: $('fleet-pin').value.trim()
      }).then(function (r) {
        toast(r.ok ? t('toast_fleet_ok') : (r.error || t('failed')), !r.ok);
        if (r.ok) { $('fleet-tok').value = ''; $('fleet-pin').value = ''; loadFleet(true); loadAuditLog(); }
      });
    });
  }
  if ($('totp-setup-btn')) {
    $('totp-setup-btn').addEventListener('click', function () {
      callApi('manageTotp', { action: 'setup' }).then(function (r) {
        if (!r || !r.ok) { toast(r && r.clock_unset ? t('totp_clock_setup') : ((r && r.error) || t('failed')), true); return; }
        var qr = $('totp-qr'); if (qr) { clearEl(qr); qr.appendChild(makeQrSvg(r.otpauth_uri)); }
        if ($('totp-secret')) $('totp-secret').textContent = r.secret || '-';
        if ($('totp-enroll-box')) $('totp-enroll-box').hidden = false;
      });
    });
  }
  if ($('totp-enable-form')) {
    $('totp-enable-form').addEventListener('submit', function (e) {
      e.preventDefault();
      callApi('manageTotp', { action: 'enable', code: $('totp-enable-code').value.trim() }).then(function (r) {
        toast(r.ok ? t('toast_totp_on') : r.clock_unset ? t('totp_clock_setup') : (r.error || t('failed')), !r.ok);
        if (r.ok) { $('totp-enable-code').value = ''; loadTotpUi(); loadAuditLog(); }
      });
    });
  }
  if ($('totp-disable-form')) {
    $('totp-disable-form').addEventListener('submit', function (e) {
      e.preventDefault();
      callApi('manageTotp', { action: 'disable', code: $('totp-disable-code').value.trim() }).then(function (r) {
        toast(r.ok ? t('toast_totp_off') : r.clock_unset ? t('err_totp_clock') : (r.error || t('failed')), !r.ok);
        if (r.ok) { $('totp-disable-code').value = ''; loadTotpUi(); loadAuditLog(); }
      });
    });
  }
  if ($('audit-refresh-btn')) $('audit-refresh-btn').addEventListener('click', loadAuditLog);
  if ($('he-audit-btn')) $('he-audit-btn').addEventListener('click', runHeAudit);
  if ($('btn-nbr-sync-fleet')) {
    $('btn-nbr-sync-fleet').addEventListener('click', function () {
      callApi('manageNeighbors', { action: 'sync_fleet' }).then(function (r) {
        toast(r.ok ? t('toast_nr_fleet', { n: r.added || 0, p: r.peers_polled || 0 }) : (r.error || t('failed')), !r.ok);
        if (r.neighbors) renderNeighborsList(r.neighbors); else loadNeighbors();
        loadAuditLog();
      });
    });
  }
  if ($('btn-txlim-eu')) {
    $('btn-txlim-eu').addEventListener('click', function () {
      if ($('txlim-form')) delete $('txlim-form').dataset.dirty;
      if ($('txlim-24')) $('txlim-24').value = '20';
      if ($('txlim-5')) $('txlim-5').value = '23';
      callApi('setTxPowerLimit', { tx24: 20, tx5: 23, apply_now: true }).then(function (r) {
        toast(r.ok ? t('toast_txlim_ok', { tx24: r.tx24, tx5: r.tx5 }) : (r.error || t('failed')), !r.ok);
        if (r.ok) { loadHardwareOverview(); refreshAll(true); loadAuditLog(); }
      });
    });
  }
  if ($('txlim-form')) {
    ['txlim-24', 'txlim-5'].forEach(function (id) {
      if ($(id)) $(id).addEventListener('input', function () { $('txlim-form').dataset.dirty = '1'; });
    });
    $('txlim-form').addEventListener('submit', function (e) {
      e.preventDefault();
      delete $('txlim-form').dataset.dirty;
      var tx24 = Number($('txlim-24').value), tx5 = Number($('txlim-5').value);
      callApi('setTxPowerLimit', { tx24: tx24, tx5: tx5, apply_now: true }).then(function (r) {
        toast(r.ok ? t('toast_txlim_ok', { tx24: r.tx24, tx5: r.tx5 }) : (r.error || t('failed')), !r.ok);
        if (r.ok) { loadHardwareOverview(); refreshAll(true); loadAuditLog(); }
      });
    });
  }
  if ($('cpu-prof-sel')) {
    $('cpu-prof-sel').addEventListener('change', function () {
      if ($('cpu-prof-form')) $('cpu-prof-form').dataset.dirty = '1';
    });
  }
  if ($('cpu-prof-form')) {
    $('cpu-prof-form').addEventListener('submit', function (e) {
      e.preventDefault();
      delete $('cpu-prof-form').dataset.dirty;
      var prof = $('cpu-prof-sel').value;
      if (prof === 'default') { toast(t('cpu_prof_pick'), true); return; }
      callApi('setCpuProfile', { profile: prof }).then(function (r) {
        toast(r.ok ? t('toast_cpu_prof', { prof: r.profile, mhz: r.cur_mhz || r.min_mhz || '-' }) : (r.error || t('failed')), !r.ok);
        if (r.ok) {
          state.hwData = state.hwData || {};
          state.hwData.cpufreq = Object.assign({}, state.hwData.cpufreq || {}, {
            profile: r.profile || prof,
            governor: r.governor || state.hwData.cpufreq && state.hwData.cpufreq.governor,
            cur_mhz: r.cur_mhz || 0,
            min_mhz: r.min_mhz || 0
          });
          renderHardwareOverview(state.hwData);
          loadHardwareOverview();
          refreshAll(true);
          loadAuditLog();
        }
      });
    });
  }
  if ($('btn-rf-diag')) {
    $('btn-rf-diag').addEventListener('click', function () {
      var listEl = $('rf-diag-list'); if (!listEl) return;
      var d = state.lastData || {}, radios = d.radios || [], stas = d.stations || [];
      var ppa = d.ppa || {}, sys = d.system || {}, png = d.ping || {}, hw = state.hwData || {};
      var findings = [];
      radios.forEach(function (r) {
        if (r.band === '2.4 GHz' && r.noise_dbm != null && r.noise_dbm > -75) {
          findings.push({ cls: 'diag-warn-item', ttl: t('rf_diag_noise_ttl', { dbm: r.noise_dbm }), desc: t('rf_diag_noise_desc', { ifn: r.ifname }), tab: 'wifi', btn: t('rf_diag_go_wifi') });
        }
        var util = r.channel_util_pct != null ? r.channel_util_pct : (r.channel_load_pct || 0);
        if (util > 60) {
          findings.push({ cls: 'diag-warn-item', ttl: t('rf_diag_util_ttl', { util: util, band: r.band || r.ifname }), desc: t('rf_diag_util_desc'), tab: 'wifi', btn: t('rf_diag_go_wifi') });
        }
        var maxEu = (r.band === '5 GHz') ? 23 : 20;
        if (r.txpower != null && r.txpower > maxEu) {
          findings.push({ cls: 'diag-warn-item', ttl: t('rf_diag_tx_high_ttl', { dbm: Math.round(r.txpower), band: r.band || r.ifname }), desc: t('rf_diag_tx_high_desc'), tab: 'wifi', btn: t('rf_diag_go_wifi') });
        }
      });
      var weak = stas.filter(function (s) { return s.signal != null && s.signal < -75; });
      if (weak.length) {
        var names = getSavedNames();
        var wList = weak.slice(0, 3).map(function (s) { return (names[s.mac] || fmtClientHost(s.hostname) || s.mac) + ' (' + s.signal + ' dBm)'; }).join(', ');
        findings.push({ cls: 'diag-warn-item', ttl: t('rf_diag_weak_ttl', { n: weak.length }), desc: t('rf_diag_weak_desc', { list: wList }), tab: 'clients', btn: t('rf_diag_go_cli') });
      }
      var hwPct = ppa.bridge_hw_pct != null ? ppa.bridge_hw_pct : (ppa.hw_ratio_pct != null ? ppa.hw_ratio_pct : 100);
      if (cap('ppa') && hwPct < 90) {
        findings.push({ cls: 'diag-bad-item', ttl: t('rf_diag_ppa_ttl', { hw: hwPct }), desc: t('rf_diag_ppa_desc'), tab: 'network', btn: t('tab_network') });
      }
      var minMhz = (hw.cpufreq && hw.cpufreq.min_mhz) || sys.cpu_min_mhz || 600;
      if (hw.cpufreq && hw.cpufreq.profile ? hw.cpufreq.profile === 'eco' : minMhz <= 200) {
        findings.push({ cls: 'diag-warn-item', ttl: t('rf_diag_cpu_ttl', { mhz: sys.cpu_freq_mhz || minMhz }), desc: t('rf_diag_cpu_desc'), tab: 'system', btn: t('rf_diag_go_sys') });
      }
      if (png.wan_ok && (png.wan_rtt_ms > 50 || png.wan_jitter_ms > 15)) {
        findings.push({ cls: 'diag-warn-item', ttl: t('rf_diag_wan_ttl', { rtt: png.wan_rtt_ms }), desc: t('rf_diag_wan_desc', { jit: png.wan_jitter_ms || 0 }), tab: 'diagnostics', btn: t('tab_diagnostics') });
      }
      if (!findings.length) {
        findings.push({ cls: 'diag-ok-item', ttl: t('rf_diag_ok_ttl'), desc: cap('ppa') ? t('rf_diag_ok_desc', { hw: hwPct }) : t('rf_diag_ok_ow'), tab: null, btn: null });
      }
      clearEl(listEl);
      findings.forEach(function (f) {
        var card = ce('div', 'alert-item ' + f.cls);
        var body = ce('div', 'alert-item-body');
        body.appendChild(ce('strong', '', f.ttl));
        body.appendChild(ce('p', 'alert-item-msg', f.desc));
        card.appendChild(body);
        if (f.tab && f.btn) {
          var go = ce('button', 'btn btn-sm', f.btn); go.type = 'button';
          go.addEventListener('click', function () {
            var nav = document.querySelector('.nav-btn[data-tab="' + f.tab + '"]');
            if (nav) nav.click();
          });
          card.appendChild(go);
        }
        listEl.appendChild(card);
      });
      listEl.hidden = false;
    });
  }
  if ($('nr-sync-btn')) {
    $('nr-sync-btn').addEventListener('click', function () {
      callApi('manageNeighbors', { action: 'sync' }).then(function (r) {
        toast(r.ok ? t('toast_nr_sync', { n: (r.neighbors || []).length }) : (r.error || t('failed')), !r.ok);
        if (r.neighbors) renderNeighborsList(r.neighbors); else loadNeighbors();
        loadAuditLog();
      });
    });
  }
  if ($('nr-form')) {
    $('nr-form').addEventListener('submit', function (e) {
      e.preventDefault();
      callApi('manageNeighbors', {
        action: 'add',
        ifname: $('nr-ifname').value,
        bssid: $('nr-bssid').value.trim(),
        ssid: $('nr-ssid').value.trim(),
        channel: Number($('nr-chan').value) || 36
      }).then(function (r) {
        toast(r.ok ? t('toast_nr_ok') : (r.error || t('failed')), !r.ok);
        if (r.ok) { $('nr-bssid').value = ''; $('nr-ssid').value = ''; renderNeighborsList(r.neighbors || []); loadAuditLog(); }
      });
    });
  }
  if ($('ndr-reset-btn')) {
    $('ndr-reset-btn').addEventListener('click', function () {
      callApi('manageNdr', { action: 'reset' }).then(function (r) {
        toast(r.ok ? t('toast_ndr_reset') : (r.error || t('failed')), !r.ok);
        if (r.ok) { refreshAll(true); loadAuditLog(); }
      });
    });
  }
  if ($('cfg-diff-btn')) $('cfg-diff-btn').addEventListener('click', loadConfigDiff);
  if ($('cfg-base-btn')) {
    $('cfg-base-btn').addEventListener('click', function () {
      callApi('saveConfigBaseline', {}).then(function (r) {
        toast(r.ok ? t('toast_base_ok', { n: r.saved || 0 }) : (r.error || t('failed')), !r.ok);
        if (r.ok) { loadConfigDiff(); loadAuditLog(); }
      });
    });
  }
  if ($('export-csv-btn')) $('export-csv-btn').addEventListener('click', exportTelemetryCsv);
  if ($('log-hide-dbg')) $('log-hide-dbg').addEventListener('change', renderLogsFiltered);

  function syncPortMode() {
    var p = (state.lanPorts || []).filter(function (x) { return x.iface === $('port-spd-if').value; })[0];
    if (p) $('port-spd-mode').value = p.mode;
  }
  if ($('port-spd-if')) $('port-spd-if').addEventListener('change', syncPortMode);

  function loadExtendedParity() {
    callApi('getExtendedStatus').then(function (r) {
      if (!r) return;
      if (r.dhcp_pool && $('dhcp-start') && document.activeElement !== $('dhcp-start') && document.activeElement !== $('dhcp-limit') && document.activeElement !== $('dhcp-lease')) {
        $('dhcp-en').checked = r.dhcp_pool.enabled !== false;
        $('dhcp-start').value = String(r.dhcp_pool.start || 100);
        $('dhcp-limit').value = String(r.dhcp_pool.limit || 150);
        $('dhcp-lease').value = r.dhcp_pool.leasetime || '12h';
      }
      if ($('wan-mac-in') && document.activeElement !== $('wan-mac-in')) $('wan-mac-in').value = r.wan_mac || '';
      var pfl = $('pf-list');
      if (pfl) {
        clearEl(pfl);
        (r.port_forwards || []).forEach(function (pf) {
          var b = ce('span', 'badge', pf.name + ' ' + pf.proto + ' :' + pf.src_dport + ' -> ' + pf.dest_ip + ':' + pf.dest_port + ' ');
          var del = ce('button', 'btn btn-xs btn-danger', '×');
          del.type = 'button';
          del.addEventListener('click', function () {
            callApi('managePortForward', { action: 'delete', section: pf.section }).then(function (res) {
              toast(res.ok ? t('ok') : (res.error || t('failed')), !res.ok);
              loadExtendedParity();
            });
          });
          b.appendChild(del);
          pfl.appendChild(b);
        });
      }
      var editing = function (id) { return $(id) && $(id).contains(document.activeElement); };
      if (r.lan_ports && $('port-spd-if')) {
        state.lanPorts = r.lan_ports;
        var psel = $('port-spd-if'), pcur = psel.value, psb = $('port-spd-badges');
        clearEl(psel); clearEl(psb);
        r.lan_ports.forEach(function (p) {
          var o = document.createElement('option');
          o.value = p.iface; o.textContent = socketText(p.iface); psel.appendChild(o);
          psb.appendChild(ce('span', 'badge ' + (p.up ? 'badge-ok' : ''), socketText(p.iface) + ': ' + (p.up ? fmtLinkSpeed(p.speed) + ' ' + p.duplex : t('link_none')) + (p.mode !== 'auto' ? ' • ' + t('ext_port_limited') : '')));
        });
        if (r.lan_ports.some(function (p) { return p.iface === pcur; })) psel.value = pcur;
        if (!editing('port-spd-form')) syncPortMode();
      }
      if (r.tx_frames && $('port-spd-badges')) {
        var tf = r.tx_frames;
        $('port-spd-badges').appendChild(ce('span', 'badge ' + (tf.lost > 0 ? 'badge-warn' : 'badge-ok'),
          'TX ' + tf.held + '/' + tf.param + ' • free ' + tf.free + (tf.lost > 0 ? ' • lost ' + tf.lost : '')));
      }
      if (r.guest_iso) {
        state.guestIso = r.guest_iso;
        if ($('guest-form') && !editing('guest-form')) syncGuestIsoForm();
      }
      if (r.uplink && $('uplink-form')) {
        if (!editing('uplink-form')) {
          $('up-ip1').value = r.uplink.ip1 || '';
          $('up-ip2').value = r.uplink.ip2 || '';
          $('up-int').value = String(r.uplink.interval_s || 60);
          if ($('up-act')) $('up-act').value = r.uplink.action || 'alert';
          if ($('up-fails')) $('up-fails').value = String(r.uplink.fails_before_action || 3);
          $('up-en').checked = !!r.uplink.enabled;
        }
        var ub = $('uplink-badges'); clearEl(ub);
        if (r.uplink.enabled && r.uplink.state) {
          ub.appendChild(ce('span', 'badge ' + (r.uplink.state === 'up' ? 'badge-ok' : 'badge-bad'), t(r.uplink.state === 'up' ? 'ext_up_ok' : 'ext_up_ko')));
        } else {
          ub.appendChild(ce('span', 'badge', t(r.uplink.enabled ? 'ext_up_wait' : 'disabled')));
        }
      }
      if (r.web_timeout_s != null && !editing('webto-form')) {
        $('webto-in').value = String(r.web_timeout_s);
        if (state.lastData && state.lastData.caps) state.idleSec = Number(r.web_timeout_s) || 0;
      }
      if (r.load_balance && !editing('lb-form')) {
        $('lb-en').checked = !!r.load_balance.enabled;
        $('lb-max').value = String(r.load_balance.max_clients || 32);
        $('lb-rssi').value = String(r.load_balance.kick_below_rssi || -82);
      }
      if (r.snmp && !editing('snmp-form')) {
        $('snmp-en').checked = !!r.snmp.enabled;
        if (r.snmp.sys_name) $('snmp-name').value = r.snmp.sys_name;
        if (r.snmp.sys_location) $('snmp-loc').value = r.snmp.sys_location;
        if (r.snmp.ro_community) $('snmp-comm').value = r.snmp.ro_community;
      }
      if (r.sta_bridge && !editing('sta-form')) {
        $('sta-en').checked = !!r.sta_bridge.enabled;
        $('sta-ssid').value = r.sta_bridge.ssid || '';
      }
      var ctb = $('ext-ct-badges');
      if (ctb) {
        clearEl(ctb);
        ctb.appendChild(ce('span', 'badge', 'conntrack: ' + (r.conntrack_count || 0) + '/' + (r.conntrack_max || 0)));
      }
      var mo = $('ext-mounts-out');
      if (mo) {
        mo.textContent = (r.mounts || []).map(function (m) {
          return m.mount + '  ' + m.used_kb + '/' + m.total_kb + ' KiB (' + m.use_pct + ')  ' + m.dev;
        }).join('\n');
      }
    }).catch(function () {});
    callApi('getQosConfig').then(function (q) {
      if (!q || !$('qos-en')) return;
      if (!$('qos-form').contains(document.activeElement)) {
        $('qos-en').checked = !!q.enabled;
        $('qos-if').value = q.iface || 'wlan0.1';
        $('qos-down').value = String(q.down_kbps || 0);
      }
      if (q.live != null && $('qos-badges')) {   // what the kernel runs, not what was saved
        clearEl($('qos-badges'));
        $('qos-badges').appendChild(ce('span', 'badge ' + (q.live ? 'badge-ok' : (q.enabled ? 'badge-bad' : '')),
          q.live ? t('ext_qos_live', { band: q.iface === 'wlan2.1' ? '5 GHz' : '2.4 GHz', rate: q.live }) : t(q.enabled ? 'ext_qos_dead' : 'disabled')));
      }
      if ($('qos-ppa-note')) $('qos-ppa-note').hidden = !q.ppa_active;
    }).catch(function () {});
  }
  if ($('dhcp-pool-form')) {
    $('dhcp-pool-form').addEventListener('submit', function (e) {
      e.preventDefault();
      callApi('setDhcpPool', { enabled: $('dhcp-en').checked, start: Number($('dhcp-start').value), limit: Number($('dhcp-limit').value), leasetime: $('dhcp-lease').value.trim() }).then(function (r) {
        toast(r.ok ? t('ok') : (r.error || t('failed')), !r.ok);
      });
    });
  }
  if ($('wan-mac-form')) {
    $('wan-mac-form').addEventListener('submit', function (e) {
      e.preventDefault();
      callApi('setWanMacClone', { mac: $('wan-mac-in').value.trim() }).then(function (r) {
        toast(r.ok ? t('ok') : (r.error || t('failed')), !r.ok);
      });
    });
  }
  if ($('port-spd-form')) {
    $('port-spd-form').addEventListener('submit', function (e) {
      e.preventDefault();
      callApi('setLanPortSpeed', { iface: $('port-spd-if').value, mode: $('port-spd-mode').value }).then(function (r) {
        toast(r.ok ? t('ok') : (r.error || t('failed')), !r.ok);
        if (r.ok && document.activeElement) document.activeElement.blur();
        if (r.ok) loadExtendedParity();
      });
    });
  }
  if ($('qos-form')) {
    $('qos-form').addEventListener('submit', function (e) {
      e.preventDefault();
      callApi('setQosConfig', { enabled: $('qos-en').checked, iface: $('qos-if').value, down_kbps: Number($('qos-down').value || 0), up_kbps: 0 }).then(function (r) {
        toast(r.ok ? t('ok') : (r.error || t('failed')), !r.ok);
        if (r.ok && document.activeElement) document.activeElement.blur();
        if (r.ok) loadExtendedParity();
      });
    });
  }
  if ($('pf-form')) {
    $('pf-form').addEventListener('submit', function (e) {
      e.preventDefault();
      callApi('managePortForward', { action: 'add', name: $('pf-name').value.trim() || 'pf', proto: $('pf-proto').value, src_dport: Number($('pf-ext').value), dest_ip: $('pf-ip').value.trim(), dest_port: Number($('pf-int').value || $('pf-ext').value) }).then(function (r) {
        toast(r.ok ? t('ok') : (r.error || t('failed')), !r.ok);
        if (r.ok) loadExtendedParity();
      });
    });
  }
  function fwError(r) { return r.reason === 'no_wifi' ? t('fw_no_wifi') : (r.error || t('failed')); }
  function fwResultText(r) {
    var l = [t(r.ok ? 'fw_res_ok' : 'fw_res_bad') + (r.error ? ' ' + fwError(r) : '')];
    if (r.size) l.push(t('fw_res_size', { mb: (r.size / 1048576).toFixed(1) }));
    if (r.board) l.push(t('fw_res_board', { b: r.board }));
    if (r.sha256) l.push('SHA-256: ' + r.sha256);
    if (r.sysupgrade_msg) l.push('sysupgrade: ' + r.sysupgrade_msg);
    return l.join('\n');
  }
  function setFwBusy(busy) {
    ['fw-upload-btn', 'fw-check-btn', 'fw-flash-btn', 'fw-file-in'].forEach(function (id) {
      if ($(id)) $(id).disabled = !!busy;
    });
  }
  if ($('fw-upload-btn') && $('fw-file-in')) {
    $('fw-upload-btn').addEventListener('click', function () {
      var f = $('fw-file-in').files && $('fw-file-in').files[0];
      if (!f) { toast(t('fw_pick'), true); return; }
      setFwBusy(true);
      state.fwSha = null;
      fetch('/cgi-bin/fw-upload', {
        method: 'POST',
        headers: { 'Authorization': 'Bearer ' + (state.sid || ''), 'Content-Type': 'application/octet-stream' },
        body: f
      }).then(function (resp) { return resp.json(); }).then(function (r) {
        if ($('fw-check-out')) $('fw-check-out').textContent = fwResultText(r);
        toast(r.ok ? t('ok') : (r.error || t('failed')), !r.ok);
        setFwBusy(false);
        if (r.ok && $('fw-check-btn')) $('fw-check-btn').click();
      }).catch(function () { setFwBusy(false); toast(t('failed'), true); });
    });
  }
  if ($('fw-check-btn')) {
    $('fw-check-btn').addEventListener('click', function () {
      state.fwSha = null;
      setFwBusy(true);
      callApi('checkFirmwareImage', { path: '/tmp/i29_fw_upload.bin' }).then(function (r) {
        setFwBusy(false);
        state.fwSha = (r && r.ok && r.sha256) ? r.sha256 : null;   // the image flashed must be the one checked
        if ($('fw-check-out')) $('fw-check-out').textContent = fwResultText(r);
        toast(r.ok ? t('ok') : fwError(r), !r.ok);
      }).catch(function () { setFwBusy(false); toast(t('failed'), true); });
    });
  }
  if ($('fw-flash-btn')) {
    $('fw-flash-btn').addEventListener('click', function () {
      if (!state.fwSha) { toast(t('fw_check_first'), true); return; }
      askConfirm(t('ext_fw_flash'), t('fw_flash_ask', { sha: state.fwSha.slice(0, 12) }), t('ext_fw_flash')).then(function (yes) {
        if (!yes) return;
        setFwBusy(true);
        callApi('applyFirmwareUpgrade', { path: '/tmp/i29_fw_upload.bin', keep_config: $('fw-keep-cfg').checked, confirm: 'FLASH_FIRMWARE', sha256: state.fwSha }).then(function (r) {
          state.fwSha = null;
          if (!r || !r.ok) {
            setFwBusy(false);
            toast(fwError(r || {}), true);
            return;
          }
          toast(t('ok'), false);
          // Show live reconnect banner immediately while sysupgrade flashes and reboots.
          state.failCount = 2;
          state.failSince = Date.now();
          if ($('reconn-banner')) $('reconn-banner').hidden = false;
          if ($('reconn-sec')) $('reconn-sec').textContent = '0';
        }).catch(function () { setFwBusy(false); toast(t('failed'), true); });
      });
    });
  }
  if ($('ext-reset-btn')) {
    $('ext-reset-btn').addEventListener('click', function () {
      var added = state.lastData && state.lastData.caps && state.lastData.caps.wifi_added;
      askConfirm(t('ext_reset_btn'), t('fw_reset_ask') + (added ? ' ' + t('fw_reset_wifi') : ''), t('ext_reset_btn')).then(function (yes) {
        if (!yes) return;
        callApi('factoryReset', { confirm: 'RESET_FACTORY' }).then(function (r) {
          toast(r.ok ? t(r.copy_kept ? 'fw_reset_copy_kept' : 'ok') : (r.error || t('failed')), !r.ok || !!r.copy_kept);
        });
      });
    });
  }
  if ($('uplink-form')) {
    $('uplink-form').addEventListener('submit', function (e) {
      e.preventDefault();
      callApi('setUplinkWatchdog', {
        enabled: $('up-en').checked,
        ip1: $('up-ip1').value.trim(),
        ip2: $('up-ip2').value.trim(),
        interval_s: Number($('up-int').value || 60),
        action: $('up-act') ? $('up-act').value : 'alert',
        fails_before_action: $('up-fails') ? Number($('up-fails').value || 3) : 3
      }).then(function (r) {
        toast(r.ok ? t('ok') : (r.error || t('failed')), !r.ok);
        if (r.ok && document.activeElement) document.activeElement.blur();
        if (r.ok) loadExtendedParity();
      });
    });
  }
  if ($('webto-form')) {
    $('webto-form').addEventListener('submit', function (e) {
      e.preventDefault();
      callApi('setWebTimeout', { timeout_s: Number($('webto-in').value || 0) }).then(function (r) {
        toast(r.ok ? t('ok') : (r.error || t('failed')), !r.ok);
        if (r.ok && state.lastData && state.lastData.caps) state.idleSec = Number(r.timeout_s) || 0;
      });
    });
  }
  if ($('radius-form')) {
    $('radius-form').addEventListener('submit', function (e) {
      e.preventDefault();
      callApi('setRadiusSsid', { band: $('rad-band').value, auth_server: $('rad-srv').value.trim(), auth_port: Number($('rad-port').value || 1812), auth_secret: $('rad-sec').value }).then(function (r) {
        toast(r.ok ? t('ok') : (r.error || t('failed')), !r.ok);
        if (r.ok) $('rad-sec').value = '';
      });
    });
  }
  if ($('lb-form')) {
    $('lb-form').addEventListener('submit', function (e) {
      e.preventDefault();
      callApi('setLoadBalance', { enabled: $('lb-en').checked, max_clients: Number($('lb-max').value || 32), kick_below_rssi: Number($('lb-rssi').value || -82) }).then(function (r) {
        toast(r.ok ? t('ok') : (r.error || t('failed')), !r.ok);
        if (r.ok && document.activeElement) document.activeElement.blur();
        if (r.ok) loadExtendedParity();
      });
    });
  }
  if ($('snmp-form')) {
    $('snmp-form').addEventListener('submit', function (e) {
      e.preventDefault();
      callApi('setSnmpConfig', { enabled: $('snmp-en').checked, sys_name: $('snmp-name').value.trim(), sys_location: $('snmp-loc').value.trim(), ro_community: $('snmp-comm').value.trim() }).then(function (r) {
        toast(r.ok ? t('ok') : (r.error || t('failed')), !r.ok);
      });
    });
  }
  if ($('sta-form')) {
    $('sta-form').addEventListener('submit', function (e) {
      e.preventDefault();
      callApi('setStaBridge', { enabled: $('sta-en').checked, band: $('sta-band').value, ssid: $('sta-ssid').value.trim(), key: $('sta-key').value }).then(function (r) {
        toast(r.ok ? t('ok') : (r.error || t('failed')), !r.ok);
        if (r.ok) $('sta-key').value = '';
      });
    });
  }

  // Automatic sign-out (Security, 0 = never). A wall display in kiosk mode stays on.
  state.lastInput = Date.now();
  ['pointerdown', 'keydown', 'wheel', 'touchstart'].forEach(function (ev) {
    document.addEventListener(ev, function () { state.lastInput = Date.now(); }, { passive: true, capture: true });
  });
  setInterval(function () {
    if (!state.sid || !state.idleSec || state.kiosk) return;
    if (Date.now() - state.lastInput >= state.idleSec * 1000) logout(t('idle_out'));
  }, 5000);
  // The login page cannot ask the router whether LuCI is installed: it goes by the last sign-in from this browser.
  try { showLoginLuci(localStorage.getItem('i29_luci') === '1'); } catch (e) { showLoginLuci(false); }

  // Boot
  if (location.search.indexOf('kiosk=1') !== -1) setKiosk(true);
  if (location.protocol === 'https:' && 'serviceWorker' in navigator) {
    navigator.serviceWorker.register('sw.js').catch(function () {});
  }
  bindSparkHover('chart-tp', 'tip-tp');
  bindSparkHover('chart-tc', 'tip-tc');
  bindSparkHover('chart-ping', 'tip-ping');
  bindTableLabelObservers();
  syncLang(I18N ? I18N.getLang() : 'en');
  try { state.sid = sessionStorage.getItem(SID_KEY) || ''; } catch (e) {}
  if (state.sid) {
    callHealth().then(function () { setLoggedIn(state.sid); }).catch(function () { logout(''); });
  }
})();
