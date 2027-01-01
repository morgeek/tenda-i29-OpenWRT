(function (w) {
  'use strict';

  function init(ctx) {
    var $ = ctx.$;
    var ALL_TABS = ctx.ALL_TABS;
    var WIZ_KEY = ctx.WIZ_KEY;
    var askConfirm = ctx.askConfirm;
    var callApi = ctx.callApi;
    var cap = ctx.cap;
    var ce = ctx.ce;
    var clearEl = ctx.clearEl;
    var closeDrawer = ctx.closeDrawer;
    var exportTelemetryCsv = ctx.exportTelemetryCsv;
    var fmtClientHost = ctx.fmtClientHost;
    var getSavedNames = ctx.getSavedNames;
    var loadAuditLog = ctx.loadAuditLog;
    var loadConfigDiff = ctx.loadConfigDiff;
    var loadFleet = ctx.loadFleet;
    var loadHardwareOverview = ctx.loadHardwareOverview;
    var loadNeighbors = ctx.loadNeighbors;
    var loadNetworkAndRoutes = ctx.loadNetworkAndRoutes;
    var loadTotpUi = ctx.loadTotpUi;
    var makeQrSvg = ctx.makeQrSvg;
    var refreshAll = ctx.refreshAll;
    var renderBanners = ctx.renderBanners;
    var renderClients = ctx.renderClients;
    var renderHardwareOverview = ctx.renderHardwareOverview;
    var renderLogsFiltered = ctx.renderLogsFiltered;
    var renderNeighborsList = ctx.renderNeighborsList;
    var runHeAudit = ctx.runHeAudit;
    var state = ctx.state;
    var syncDeviceModeFields = ctx.syncDeviceModeFields;
    var t = ctx.t;
    var toast = ctx.toast;
    var txDbmToPct = ctx.txDbmToPct;
    var txPctToDbm = ctx.txPctToDbm;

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
          if (r.ok) ctx.saved('steer-form');
          toast(r.ok ? t('toast_bsteer_ok') : (r.error || t('failed')), !r.ok);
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
          if (r.ok) ctx.saved('wsched-form');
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
            ctx.saved('acme-form');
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
    if ($('alerts-btn')) {
      $('alerts-btn').addEventListener('click', function () {
        if (!window.Notification || !window.isSecureContext) {
          toast(t('toast_alerts_https'), true);
          return;
        }
        if (!state.alertsOn) {
          var onResult = function (perm) {
            state.alertsOn = (perm === 'granted');
            $('alerts-btn').classList.toggle('is-on', state.alertsOn);
            if (state.alertsOn) {
              toast(t('toast_alerts_on'));
              try { new Notification('i29 Pro', { body: t('toast_alerts_on') }); } catch (e) {}
            } else {
              toast(t(perm === 'denied' ? 'toast_alerts_denied' : 'toast_alerts_off'), true);
            }
          };
          if (Notification.permission === 'granted' || Notification.permission === 'denied') {
            onResult(Notification.permission);
            return;
          }
          try {
            var p = Notification.requestPermission(onResult);
            if (p && typeof p.then === 'function') p.then(onResult, function () { toast(t('toast_alerts_https'), true); });
          } catch (e) {
            toast(t('toast_alerts_https'), true);
          }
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
    var cwMod = window.I29_CMDK_WIZARD ? window.I29_CMDK_WIZARD.init({
      $: $, ce: ce, clearEl: clearEl, t: t, state: state,
      ALL_TABS: ALL_TABS, WIZ_KEY: WIZ_KEY, cap: cap,
      getSavedNames: getSavedNames, fmtClientHost: fmtClientHost, renderClients: renderClients,
      txDbmToPct: txDbmToPct, txPctToDbm: txPctToDbm,
      callApi: callApi, toast: toast, askConfirm: askConfirm,
      refreshAll: refreshAll, closeDrawer: closeDrawer, syncDeviceModeFields: syncDeviceModeFields,
      loadNetworkAndRoutes: loadNetworkAndRoutes
    }) : null;
    function openWizard(step) { if (cwMod) cwMod.openWizard(step); }
    function openCmdk() { if (cwMod) cwMod.openCmdk(); }

    if ($('paused-clear-btn')) {
      $('paused-clear-btn').addEventListener('click', function () {
        callApi('managePausedMacs', { action: 'clear' }).then(function (r) {
          toast(r.ok ? t('toast_pause_ok') : (r.error || t('failed')), !r.ok);
          if (r.ok) refreshAll(true);
        });
      });
    }
    if ($('fleet-poll-btn')) $('fleet-poll-btn').addEventListener('click', function () { loadFleet(true); });
    if ($('fleet-code-btn')) $('fleet-code-btn').addEventListener('click', function () {
      var box = $('fleet-code-box');
      if (!box.hidden) { box.hidden = true; $('fleet-code-out').value = ''; return; }
      callApi('manageFleetPeers', { action: 'code' }).then(function (r) {
        if (!r.ok) { toast(r.error || t('failed'), true); return; }
        $('fleet-code-out').value = r.code; box.hidden = false; $('fleet-code-out').select();
      });
    });
    if ($('fleet-code-form')) {
      $('fleet-code-form').addEventListener('submit', function (e) {
        e.preventDefault();
        callApi('manageFleetPeers', { action: 'add_code', code: $('fleet-code').value.trim() }).then(function (r) {
          toast(r.ok ? t('toast_fleet_ok') : (r.error || t('failed')), !r.ok);
          if (r.ok) { $('fleet-code').value = ''; loadFleet(true); loadAuditLog(); }
        });
      });
    }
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
        var sys = d.system || {}, png = d.ping || {}, hw = state.hwData || {};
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
        var minMhz = (hw.cpufreq && hw.cpufreq.min_mhz) || sys.cpu_min_mhz || 600;
        if (hw.cpufreq && hw.cpufreq.profile ? hw.cpufreq.profile === 'eco' : minMhz <= 200) {
          findings.push({ cls: 'diag-warn-item', ttl: t('rf_diag_cpu_ttl', { mhz: sys.cpu_freq_mhz || minMhz }), desc: t('rf_diag_cpu_desc'), tab: 'system', btn: t('rf_diag_go_sys') });
        }
        if (png.wan_ok && (png.wan_rtt_ms > 50 || png.wan_jitter_ms > 15)) {
          findings.push({ cls: 'diag-warn-item', ttl: t('rf_diag_wan_ttl', { rtt: png.wan_rtt_ms }), desc: t('rf_diag_wan_desc', { jit: png.wan_jitter_ms || 0 }), tab: 'diagnostics', btn: t('tab_diagnostics') });
        }
        if (!findings.length) {
          findings.push({ cls: 'diag-ok-item', ttl: t('rf_diag_ok_ttl'), desc: t('rf_diag_ok_desc'), tab: null, btn: null });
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


    return {
      openWizard: openWizard
    };
  }

  w.I29_SEC_TOOLS = { init: init };
})(window);
