(function (w) {
  'use strict';

  function init(ctx) {
    var $ = ctx.$;
    var AB_KEY = ctx.AB_KEY;
    var applyData = ctx.applyData;
    var askConfirm = ctx.askConfirm;
    var callApi = ctx.callApi;
    var callFast = ctx.callFast;
    var cap = ctx.cap;
    var ce = ctx.ce;
    var clearEl = ctx.clearEl;
    var computerTz = ctx.computerTz;
    var copyBox = ctx.copyBox;
    var getTxBounds = ctx.getTxBounds;
    var hydrateHistory = ctx.hydrateHistory;
    var loadExtendedParity = ctx.loadExtendedParity;
    var hydrateRadioCfgForm = ctx.hydrateRadioCfgForm;
    var loadHardwareOverview = ctx.loadHardwareOverview;
    var loadNetworkAndRoutes = ctx.loadNetworkAndRoutes;
    var loadRadioAdvanced = ctx.loadRadioAdvanced;
    var loadRoamEvents = ctx.loadRoamEvents;
    var loadSystemTab = ctx.loadSystemTab;
    var makeQrSvg = ctx.makeQrSvg;
    var radarCheckSec = ctx.radarCheckSec;
    var radioTopWidth = ctx.radioTopWidth;
    var refreshAll = ctx.refreshAll;
    var renderAbTable = ctx.renderAbTable;
    var renderNasBackup = ctx.renderNasBackup;
    var renderOverview = ctx.renderOverview;
    var renderPssidWpaWarn = ctx.renderPssidWpaWarn;
    var renderWalkTest = ctx.renderWalkTest;
    var saveAbSnap = ctx.saveAbSnap;
    var eachNet = ctx.eachNet, netNames = ctx.netNames, netSecs = ctx.netSecs, secBand = ctx.secBand, readRates = ctx.readRates;
    var saved = ctx.saved;
    var socketText = ctx.socketText;
    var state = ctx.state;
    var stopPolling = ctx.stopPolling;
    var syncDeviceModeFields = ctx.syncDeviceModeFields;
    var syncIpv6Fields = ctx.syncIpv6Fields;
    var syncLanFields = ctx.syncLanFields;
    var syncGuestProfileUi = ctx.syncGuestProfileUi;
    var syncPssidAdvUi = ctx.syncPssidAdvUi;
    var syncQvlanUi = ctx.syncQvlanUi;
    var syncRadioWidths = ctx.syncRadioWidths;
    var syncSteerProfileUi = ctx.syncSteerProfileUi;
    var syncTzPresetUi = ctx.syncTzPresetUi;
    var t = ctx.t;
    var toast = ctx.toast;
    var txPctToDbm = ctx.txPctToDbm;
    var ubusRpc = ctx.ubusRpc;
    var updateTxPowerReadout = ctx.updateTxPowerReadout;
    var wifiQrUri = ctx.wifiQrUri;

    // An empty field is a day, as hostapd does by itself
    function rekeyOf(id) { return $(id).value.trim() === '' ? 86400 : Number($(id).value); }

    // Guest SSID
    function netExists(sec) {
      return ((state.lastData && state.lastData.ssids) || []).some(function (s) { return s.section === sec; });
    }
    $('guest-form').addEventListener('submit', function (e) {
      e.preventDefault();
      var en = $('guest-en').checked;
      var ssid = $('guest-ssid').value.trim(), key = $('guest-key').value;
      var iso = $('guest-iso').checked, vlan = Number($('guest-vlan').value) || 0;
      if (en && (!ssid || (key ? key.length < 8 : !netSecs().every(netExists)))) { toast(t('toast_guest_err'), true); return; }
      var slot = netNames();
      var msg = en ? t('dlg_guest_b_on', { slot: slot, ssid: ssid }) : t('dlg_guest_b_off', { slot: slot });
      askConfirm(t('dlg_guest_t'), msg, t('dlg_apply_wifi')).then(function (yes) {
        if (!yes) return;
        var rq = { enabled: en, ssid: ssid, key: key, isolate: iso, vlanid: vlan, rekey: rekeyOf('guest-rekey') };
        if (state.guestIso) {   // not read yet: the boxes say nothing, and the i29 keeps what it has
          rq.block_lan = $('guest-block-lan').checked;
          rq.local_only = $('guest-local-only').checked;
          rq.allow_hosts = $('guest-allow-hosts').value.trim();
        }
        eachNet(function (sec) { return callApi('configureGuestSsid', Object.assign({ band: secBand(sec), slot: Number(sec.slice(-1)) }, rq)); }).then(function (r) {
          if (r.ok) { $('guest-key').value = ''; saved('guest-form'); }
          toast(r.ok ? t('toast_guest_ok') : r.reason === 'vlan_off' ? t('guest_vlan_off') : (r.error || t('failed')), !r.ok);
          refreshAll(true); loadExtendedParity();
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

    if ($('qvlan-en')) $('qvlan-en').addEventListener('change', syncQvlanUi);
    if ($('qvlan-lan0-mode')) $('qvlan-lan0-mode').addEventListener('change', syncQvlanUi);
    if ($('qvlan-lan1-mode')) $('qvlan-lan1-mode').addEventListener('change', syncQvlanUi);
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
              if (r.ok) saved('qvlan-form');
              toast(r.ok ? t('toast_qvlan_ok') : (r.error || t('failed')), !r.ok);
              refreshAll(true);
            });
          });
      });
    }

    var syncMaxSta = function () { $('maxsta-more').hidden = $('maxsta-sel').value !== '127'; };
    $('maxsta-sel').addEventListener('change', syncMaxSta);
    $('maxsta-form').addEventListener('submit', function (e) {
      e.preventDefault();
      var n = Number($('maxsta-sel').value);
      askConfirm(t('maxsta_title'), t(n > 64 ? 'dlg_maxsta_more' : 'dlg_maxsta_less', { n: n }), t('maxsta_btn')).then(function (yes) {
        if (!yes) return;
        callApi('setMaxClients', { max_clients: n }).then(function (r) {
          if (r.ok) saved('maxsta-form');
          toast(r.ok ? t('toast_maxsta', { n: r.max_clients }) : (r.error || t('failed')), !r.ok);
          refreshAll(true);
        });
      });
    });

    $('wtune-form').addEventListener('submit', function (e) {
      e.preventDefault();
      var dtim = Number($('wtune-dtim').value), bss = $('wtune-bss').checked;
      var payload = { dtim_period: dtim, bss_transition: bss };
      if ($('wtune-beacon')) payload.beacon_int = Number($('wtune-beacon').value || 100);
      if ($('wtune-rts') && cap('rts')) payload.rts_threshold = Number($('wtune-rts').value || 2347);
      if ($('wtune-frag') && cap('frag')) payload.fragm_threshold = Number($('wtune-frag').value || 2346);
      if ($('wtune-inact')) payload.max_inactivity = Number($('wtune-inact').value || 900);
      if ($('wtune-wmm') && cap('wmm_switch')) payload.wmm = $('wtune-wmm').checked;
      if ($('wtune-uapsd') && cap('uapsd_switch')) payload.uapsd = $('wtune-uapsd').checked;
      if ($('wtune-pre')) payload.short_preamble = $('wtune-pre').checked;
      askConfirm(t('dlg_wt_t'), t('dlg_wt_b', { dtim: dtim, bss: bss ? 'ON' : 'OFF' }), t('dlg_apply_wifi'))
        .then(function (yes) {
          if (!yes) return;
          callApi('setWifiTuning', payload).then(function (r) {
            if (r.ok) saved('wtune-form');
            toast(r.ok ? t('toast_wt_ok') : (r.error || t('failed')), !r.ok);
            refreshAll(true);
          });
        });
    });

    if ($('sys-tz-preset')) $('sys-tz-preset').addEventListener('change', function () { syncTzPresetUi(true); });
    $('sys-tz-btn').addEventListener('click', function () {
      var z = computerTz();
      if (!z) { toast(t('tz_no_rule'), true); return; }
      $('sys-tz').value = z;
      syncTzPresetUi(false);
      if ($('sys-tz-wrap') && !$('sys-tz-wrap').hidden) $('sys-tz').focus();
      else if ($('sys-tz-preset')) $('sys-tz-preset').focus();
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
        if (!key) { toast(t('guest_qr_need_key'), true); return; }   // never read back; without it the code would say "open network"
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
    $('rcfg-mode').addEventListener('change', syncRadioWidths);
    if ($('rcfg-txp')) $('rcfg-txp').addEventListener('input', function () { updateTxPowerReadout(); });
    document.querySelectorAll('.txp-preset').forEach(function (btn) {
      btn.addEventListener('click', function () {
        if (!$('rcfg-txp')) return;
        var pct = Number(btn.dataset.pct) || 100;
        $('rcfg-txp').value = String(pct);
        updateTxPowerReadout(pct);
      });
    });
    if ($('mpsk-form')) {
      $('mpsk-form').addEventListener('submit', function (e) {
        e.preventDefault();
        var lbl = ($('mpsk-label').value || '').trim();
        var mac = ($('mpsk-mac').value || '').trim();
        var key = $('mpsk-key').value || '';
        if (key.length < 8 || key.length > 63) { toast(t('toast_pssid_err'), true); return; }
        eachNet(function (sec) { return callApi('manageMultiPsk', { section: sec, action: 'add', label: lbl, mac: mac, key: key }); }).then(function (r) {
          toast(r.ok ? t(r.hot_reloaded ? 'toast_mpsk_hot' : 'toast_mpsk_guard') : (r.error || t('failed')), !r.ok);
          if (r.ok) { $('mpsk-label').value = ''; $('mpsk-mac').value = ''; $('mpsk-key').value = ''; refreshAll(true); }
        });
      });
    }
    if ($('mpsk-clear-btn')) {
      $('mpsk-clear-btn').addEventListener('click', function () {
        askConfirm(t('dlg_mpsk_clr_t'), t('dlg_mpsk_clr_b', { sec: netNames() }), t('mpsk_clear_btn')).then(function (yes) {
          if (!yes) return;
          eachNet(function (sec) { return callApi('manageMultiPsk', { section: sec, action: 'clear' }); }).then(function (r) {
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
        var ssid = $('pssid-ssid').value.trim();
        var enc = $('pssid-enc').value, key = $('pssid-key').value;
        if (!ssid || (key && (key.length < 8 || key.length > 63))) { toast(t('toast_pssid_err'), true); return; }
        askConfirm(t('dlg_pssid_t'), t('dlg_pssid_b', { band: netSecs().map(function (s) { return secBand(s) === '5g' ? '5 GHz' : '2.4 GHz'; }).join(' + '), ssid: ssid, enc: enc }), t('dlg_apply_wifi')).then(function (yes) {
          if (!yes) return;
          var rq = {
            ssid: ssid, encryption: enc, key: key,
            maxassoc: Number($('pssid-max').value) || Number($('pssid-max').max) || 64,
            disabled: !$('pssid-en').checked, hidden: $('pssid-hid').checked, isolate: $('pssid-iso').checked,
            ft: $('pssid-ft') ? $('pssid-ft').checked : false,
            mobility_domain: $('pssid-md') ? $('pssid-md').value.trim() : '',
            rekey: rekeyOf('pssid-rekey')
          };
          eachNet(function (sec) { return callApi('setPrimarySsid', Object.assign({ band: secBand(sec) }, rq)); }).then(function (r) {
            toast(r.ok ? t('toast_pssid_ok') : (r.error || t('failed')), !r.ok);
            if (r.ok) { $('pssid-key').value = ''; saved('primary-ssid-form'); refreshAll(true); }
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
        // Only the channel is another one: the system tells the devices, which follow (hostapd-follow-channel.patch has the same conditions)
        var was = (state.lastData && state.lastData.radio_config || {})[band] || {};
        if (cap('csa') && !radar && Number(ch) > 0 && ch !== String(was.channel) && ht === String(was.htmode).replace(/^HT/, 'VHT') && !(band === '24g' && width === 40) &&
            cty === String(was.country || 'FR').toUpperCase() && (!cap('modes') || $('rcfg-mode').value === was.mode)) {
          body = t('dlg_rcfg_follow', { band: band === '5g' ? '5 GHz' : '2.4 GHz', ch: ch });
        }
        askConfirm(t('dlg_rcfg_t'), body, t('dlg_apply_wifi')).then(function (yes) {
          if (!yes) return;
          var rq = { band: band, channel: ch, htmode: ht, country: cty };
          if (withTx) rq.txpower = txp;
          if (cap('modes')) rq.mode = $('rcfg-mode').value;
          callApi('setRadioConfig', rq).then(function (r) {
            toast(r.ok ? t('toast_rcfg_ok') : (r.error || t('failed')), !r.ok);
            if (r.ok) { saved('radio-cfg-form'); refreshAll(true); }
          });
        });
      });
    }
    if ($('wav-adv-refresh')) $('wav-adv-refresh').addEventListener('click', loadRadioAdvanced);
    if ($('macf-form')) {
      $('macf-form').addEventListener('submit', function (e) {
        e.preventDefault();
        var mode = $('macf-mode').value, macs = $('macf-macs').value.trim();
        var cnt = macs ? macs.split(/[\s,;]+/).filter(Boolean).length : 0;
        askConfirm(t('dlg_macf_t'), t('dlg_macf_b', { sec: netNames(), mode: mode, n: cnt }), t('dlg_apply_wifi')).then(function (yes) {
          if (!yes) return;
          eachNet(function (sec) { return callApi('setMacFilter', { section: sec, mode: mode, macs: macs }); }).then(function (r) {
            toast(r.ok ? t('toast_macf_ok') : (r.error || t('failed')), !r.ok);
            if (r.ok) { saved('macf-form'); refreshAll(true); }
          });
        });
      });
    }
    if ($('rates-form')) {
      $('rates-form').addEventListener('submit', function (e) {
        e.preventDefault();
        var rq = readRates();
        eachNet(function (sec) { return callApi('setQosConfig', Object.assign({ section: sec }, rq)); }).then(function (r) {
          toast(r.ok ? t('ok') : (r.error || t('failed')), !r.ok);
          if (r.ok) saved('rates-form');
          loadExtendedParity();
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
    if ($('mode-cfg-form')) {
      ['input', 'change'].forEach(function (ev) {
        $('mode-cfg-form').addEventListener(ev, function () { state.dmDirty = true; syncDeviceModeFields(); });
      });
      var val = function (id) { return $(id).value.trim(); };
      var modePayload = function (mode) {
        if (mode === 'ap') return {
          mode: 'ap', lan_proto: $('dm-ap-proto').value,
          lan_ip: val('dm-ap-ip'), lan_mask: val('dm-ap-mask') || '255.255.255.0', lan_gw: val('dm-ap-gw'), lan_dns: val('dm-ap-dns')
        };
        var routed = {
          mode: mode, wan_proto: $('dm-wan-proto').value,
          wan_ip: val('dm-wan-ip'), wan_mask: val('dm-wan-mask'), wan_gw: val('dm-wan-gw'), wan_dns: val('dm-wan-dns'),
          lan_ip: val('dm-lan-ip') || '192.168.10.1', lan_mask: val('dm-lan-mask') || '255.255.255.0',
          dhcp_start: Number($('dm-dhcp-start').value) || 100, dhcp_limit: Number($('dm-dhcp-limit').value) || 150,
          ipv6: $('dm-ipv6').checked, wan_admin: $('dm-wan-admin').checked
        };
        // The name of a Wi-Fi network and its password go as they are typed, spaces included
        return Object.assign(routed, mode === 'client' ? {
          wifi_band: $('dm-cl-band').value, wifi_ssid: $('dm-cl-ssid').value, wifi_sec: $('dm-cl-sec').value, wifi_key: $('dm-cl-key').value, sockets: $('dm-cl-sockets').value
        } : {
          wan_port: $('dm-wan-port').value, wan_vlan: Number($('dm-wan-vlan').value) || 0, lan_vlan: Number($('dm-lan-vlan').value) || 0,
          pppoe_user: val('dm-pppoe-user'), pppoe_pass: $('dm-pppoe-pass').value
        });
      };
      var MODE_NO = { no_client: 'dm_cl_no', radio_off: 'dm_cl_radio', wifi_key: 'dm_cl_nokey' };
      var sendMode = function (payload) {
        $('dm-save-btn').disabled = true;
        callApi('setDeviceMode', payload).then(function (r) {
          if (r.reason === 'gateway_side') {
            askConfirm(t('dlg_dm_t'), t(payload.mode === 'client' ? 'dm_n_cl_side' : 'dm_n_wrong_side', { port: socketText(r.port) }), t('dm_anyway')).then(function (yes) {
              if (yes) sendMode(Object.assign({}, payload, { force: true }));
            });
            return;
          }
          if (!r.ok) { toast(r.reason === 'same_subnet' ? t('dm_same_subnet', { net: r.network }) : MODE_NO[r.reason] ? t(MODE_NO[r.reason]) : (r.error || t('failed')), true); return; }
          state.dmDirty = false;
          $('dm-pppoe-pass').value = ''; $('dm-cl-key').value = '';
          // The page may not reach the i29 any more where it is: what to do next stays on the screen
          var url = r.target_ip ? location.protocol + '//' + r.target_ip + '/pro/' : '';
          refreshAll(true); loadNetworkAndRoutes();
          if (!url || r.target_ip === location.hostname) { toast(t('dm_done_here')); return; }
          if ($('wizard-dialog') && $('wizard-dialog').open) $('wizard-dialog').close();
          askConfirm(t('dm_done_t'), t('dm_done_b', { url: url }), t('dm_done_open')).then(function (yes) { if (yes) location.href = url; });
        }).then(function () { $('dm-save-btn').disabled = false; }, function () { $('dm-save-btn').disabled = false; });
      };
      $('mode-cfg-form').addEventListener('submit', function (e) {
        e.preventDefault();
        var payload = modePayload($('dm-mode').value);
        var notes = Array.prototype.map.call($('dm-notes').children, function (li) { return '• ' + li.textContent; }).join('\n');
        askConfirm(t('dlg_dm_t'), notes, t('apply_guard')).then(function (yes) { if (yes) sendMode(payload); });
      });
    }
    document.querySelectorAll('input[name="guest-prof"]').forEach(function (el) {
      el.addEventListener('change', function () { syncGuestProfileUi(true, false); });
    });
    ['guest-iso', 'guest-block-lan', 'guest-local-only'].forEach(function (id) {
      if ($(id)) $(id).addEventListener('change', function () { state.guestProf = ''; syncGuestProfileUi(false, false); });
    });
    if ($('pssid-ft')) $('pssid-ft').addEventListener('change', syncPssidAdvUi);
    document.querySelectorAll('input[name="steer-prof"]').forEach(function (el) {
      el.addEventListener('change', function () { syncSteerProfileUi(true); });
    });
    ['steer-l5', 'steer-l2', 'steer-delta'].forEach(function (id) {
      if ($(id)) $(id).addEventListener('input', function () { syncSteerProfileUi(false); });
    });
    if ($('lan-proto')) $('lan-proto').addEventListener('change', syncLanFields);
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
    if ($('ipv6-mode')) $('ipv6-mode').addEventListener('change', syncIpv6Fields);
    if ($('ipv6-cfg-form')) {
      $('ipv6-cfg-form').addEventListener('submit', function (e) {
        e.preventDefault();
        var mode = $('ipv6-mode').value;
        var addr = $('ipv6-addr').value.trim();
        var gw = $('ipv6-gw').value.trim();
        askConfirm(t('dlg_ipv6_t'), t('dlg_ipv6_b', { mode: mode }), t('apply')).then(function (yes) {
          if (!yes) return;
          callApi('setIpv6Config', { mode: mode, ip6addr: addr, ip6gw: gw }).then(function (r) {
            toast(r.ok ? t('toast_ipv6_ok') : (r.error || t('failed')), !r.ok);
            if (r.ok) { refreshAll(true); loadNetworkAndRoutes(); }
          });
        });
      });
    }

  }

  w.I29_FORMS = { init: init };
})(window);
