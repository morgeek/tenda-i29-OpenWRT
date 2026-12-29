(function (w) {
  'use strict';

  function init(ctx) {
    var $ = ctx.$, ce = ctx.ce, clearEl = ctx.clearEl, t = ctx.t, state = ctx.state;
    var callApi = ctx.callApi, toast = ctx.toast, askConfirm = ctx.askConfirm, getSavedNames = ctx.getSavedNames, fmtDur = ctx.fmtDur;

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

    return { loadHa: loadHa, startHaPoll: startHaPoll, stopHaPoll: stopHaPoll, haRenderClients: haRenderClients, state: ha };
  }

  w.I29_HA = { init: init };
})(window);
