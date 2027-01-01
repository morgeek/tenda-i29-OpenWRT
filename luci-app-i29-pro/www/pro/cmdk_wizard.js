(function (w) {
  'use strict';

  function init(ctx) {
    var $ = ctx.$, ce = ctx.ce, clearEl = ctx.clearEl, t = ctx.t, state = ctx.state;
    var ALL_TABS = ctx.ALL_TABS, WIZ_KEY = ctx.WIZ_KEY, cap = ctx.cap;
    var getSavedNames = ctx.getSavedNames, fmtClientHost = ctx.fmtClientHost, renderClients = ctx.renderClients;
    var txDbmToPct = ctx.txDbmToPct, txPctToDbm = ctx.txPctToDbm;
    var callApi = ctx.callApi, toast = ctx.toast, askConfirm = ctx.askConfirm;
    var refreshAll = ctx.refreshAll, closeDrawer = ctx.closeDrawer, syncDeviceModeFields = ctx.syncDeviceModeFields, loadNetworkAndRoutes = ctx.loadNetworkAndRoutes;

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

      // The form of the mode is the one of the Network page, lent to the wizard while it is open
      var other = state.wizardSelMode !== presentMode();
      $('wiz-card-ap').classList.toggle('is-selected', state.wizardSelMode !== 'router');
      $('wiz-card-router').classList.toggle('is-selected', state.wizardSelMode === 'router');
      $('wiz-mode-now').hidden = other;
      $('wiz-mode-slot').hidden = !other;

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
          [t('wiz_sec_tok'), !!sec.metrics_token_active]
        ].forEach(function (row) {
          var item = ce('div', 'wiz-check-item');
          item.appendChild(ce('span', '', row[0]));
          item.appendChild(ce('span', 'badge ' + (row[1] ? 'badge-ok' : 'badge-warn'), row[1] ? t('wiz_sec_active') : 'OFF'));
          sl.appendChild(item);
        });
      }
    }

    function presentMode() {
      var dm = state.deviceMode || (state.lastData && state.lastData.device_mode);
      return (dm && dm.mode === 'router') ? 'router' : 'ap';
    }
    function pickMode(mode) {
      state.wizardSelMode = mode;
      if ($('dm-mode')) { $('dm-mode').value = mode; syncDeviceModeFields(); }
    }

    function openWizard(step) {
      var dlg = $('wizard-dialog'); if (!dlg) return;
      if ($('mode-cfg-form')) {
        $('wiz-mode-slot').appendChild($('mode-cfg-form'));
        $('dm-mode-field').hidden = true;
      }
      if (!state.deviceMode) loadNetworkAndRoutes();
      pickMode(presentMode());
      state.wizardStep = step || 1;
      renderWizard();
      if (!dlg.open) dlg.showModal();
    }
    if ($('wizard-dialog')) $('wizard-dialog').addEventListener('close', function () {
      if (!$('mode-cfg-form')) return;
      $('mode-form-home').appendChild($('mode-cfg-form'));
      $('dm-mode-field').hidden = false;
      // Nothing chosen: the Network page shows the present mode again
      state.dmDirty = false;
      pickMode(presentMode());
    });

    function finishWizard() {
      var dlg = $('wizard-dialog');
      try { localStorage.setItem(WIZ_KEY, '1'); } catch (e) {}
      callApi('setWizardDone', { done: true }).catch(function () {});
      if (dlg && dlg.open) dlg.close();
    }

    if ($('wizard-open-btn')) $('wizard-open-btn').addEventListener('click', function () { closeDrawer(false); openWizard(1); });
    if ($('mode-wiz-btn')) $('mode-wiz-btn').addEventListener('click', function () { openWizard(1); });
    document.querySelectorAll('.wiz-step-btn').forEach(function (b) {
      b.addEventListener('click', function () { state.wizardStep = Number(b.dataset.wizStep) || 1; renderWizard(); });
    });
    document.querySelectorAll('.wiz-card').forEach(function (c) {
      c.addEventListener('click', function () { state.dmDirty = true; pickMode(c.dataset.wizMode || 'ap'); renderWizard(); });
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
    if ($('wiz-go-wifi-btn')) $('wiz-go-wifi-btn').addEventListener('click', function () { finishWizard(); var b = document.querySelector('.nav-btn[data-tab="wifi"]'); if (b) b.click(); });
    if ($('wiz-go-sec-btn')) $('wiz-go-sec-btn').addEventListener('click', function () { finishWizard(); var b = document.querySelector('.nav-btn[data-tab="security"]'); if (b) b.click(); });
    document.querySelectorAll('.wiz-tour-card').forEach(function (c) {
      c.addEventListener('click', function () {
        var tab = c.dataset.wizTab;
        finishWizard();
        var b = tab && document.querySelector('.nav-btn[data-tab="' + tab + '"]');
        if (b) b.click();
      });
    });
    if ($('wiz-skip-btn')) $('wiz-skip-btn').addEventListener('click', function () { finishWizard(); });
    if ($('wiz-prev-btn')) $('wiz-prev-btn').addEventListener('click', function () { if (state.wizardStep > 1) { state.wizardStep--; renderWizard(); } });
    if ($('wiz-next-btn')) $('wiz-next-btn').addEventListener('click', function () {
      if (state.wizardStep < 4) { state.wizardStep++; renderWizard(); }
      else { finishWizard(); }
    });

    return { openCmdk: openCmdk, renderCmdkList: renderCmdkList, openWizard: openWizard, renderWizard: renderWizard };
  }

  w.I29_CMDK_WIZARD = { init: init };
})(window);
