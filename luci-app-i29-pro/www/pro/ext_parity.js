(function (w) {
  'use strict';

  function init(ctx) {
    var $ = ctx.$, ce = ctx.ce, clearEl = ctx.clearEl, t = ctx.t, state = ctx.state;
    var callApi = ctx.callApi, toast = ctx.toast, askConfirm = ctx.askConfirm;
    var hydrateGuestForm = ctx.hydrateGuestForm, editing = ctx.editing, saved = ctx.saved, socketText = ctx.socketText, fmtLinkSpeed = ctx.fmtLinkSpeed, refreshAll = ctx.refreshAll;

    function syncPortMode() {
      var p = (state.lanPorts || []).filter(function (x) { return x.iface === $('port-spd-if').value; })[0];
      if (p) $('port-spd-mode').value = p.mode;
    }
    if ($('port-spd-if')) $('port-spd-if').addEventListener('change', syncPortMode);

    function syncUplinkFields() {
      if ($('uplink-fields') && $('up-en')) $('uplink-fields').hidden = !$('up-en').checked;
    }
    function syncSnmpFields() {
      if ($('snmp-fields') && $('snmp-en')) $('snmp-fields').hidden = !$('snmp-en').checked;
    }
    var WEBTO_PRESETS = ['0', '300', '900', '1800', '3600', '14400'];
    function syncWebtoPresetUi(fromSelect) {
      var sel = $('webto-preset'), wrap = $('webto-custom-wrap'), inp = $('webto-in');
      if (!sel || !wrap || !inp) return;
      if (fromSelect) {
        if (sel.value !== 'custom') {
          inp.value = sel.value;
          wrap.hidden = true;
        } else {
          wrap.hidden = false;
          inp.focus();
        }
      } else {
        var val = String(Number(inp.value) || 0);
        var hit = WEBTO_PRESETS.indexOf(val) !== -1;
        sel.value = hit ? val : 'custom';
        wrap.hidden = hit;
      }
    }
    if ($('up-en')) $('up-en').addEventListener('change', syncUplinkFields);
    if ($('snmp-en')) $('snmp-en').addEventListener('change', syncSnmpFields);
    if ($('webto-preset')) $('webto-preset').addEventListener('change', function () { syncWebtoPresetUi(true); });

    // The RADIUS server that the band has now. Its secret is never read back
    function syncRadius() {
      var p = ((state.lastData && state.lastData.primary_ssids) || {})[$('rad-band').value] || {};
      $('rad-srv').value = p.auth_server || '';
      $('rad-port').value = String(p.auth_port || 1812);
    }
    if ($('rad-band')) $('rad-band').addEventListener('change', syncRadius);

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
          hydrateGuestForm(state.lastData, false);
        }
        if (r.uplink && $('uplink-form')) {
          if (!editing('uplink-form')) {
            $('up-ip1').value = r.uplink.ip1 || '';
            $('up-ip2').value = r.uplink.ip2 || '';
            $('up-int').value = String(r.uplink.interval_s || 60);
            if ($('up-act')) $('up-act').value = r.uplink.action || 'alert';
            if ($('up-fails')) $('up-fails').value = String(r.uplink.fails_before_action || 3);
            $('up-en').checked = !!r.uplink.enabled;
            syncUplinkFields();
          }
          var ub = $('uplink-badges'); clearEl(ub);
          if (r.uplink.enabled && r.uplink.state) {
            ub.appendChild(ce('span', 'badge ' + (r.uplink.state === 'up' ? 'badge-ok' : 'badge-bad'), t(r.uplink.state === 'up' ? 'ext_up_ok' : 'ext_up_ko')));
          } else {
            ub.appendChild(ce('span', 'badge', t(r.uplink.enabled ? 'ext_up_wait' : 'disabled')));
          }
          if (r.uplink.wifi_off) ub.appendChild(ce('span', 'badge badge-bad', t('ext_up_off')));
        }
        if (r.web_timeout_s != null && !editing('webto-form')) {
          $('webto-in').value = String(r.web_timeout_s);
          syncWebtoPresetUi(false);
          if (state.lastData && state.lastData.caps) state.idleSec = Number(r.web_timeout_s) || 0;
        }
        if ($('radius-form') && !editing('radius-form')) syncRadius();
        if (r.load_balance && !editing('lb-form')) {
          $('lb-en').checked = !!r.load_balance.enabled;
          $('lb-max').value = String(r.load_balance.max_clients || 32);
          $('lb-rssi').value = String(r.load_balance.kick_below_rssi || -82);
        }
        if (r.snmp && !editing('snmp-form')) {
          $('snmp-en').checked = !!r.snmp.enabled;
          if (r.snmp.description != null) $('snmp-name').value = r.snmp.description;
          if (r.snmp.sys_location != null) $('snmp-loc').value = r.snmp.sys_location;
          if (r.snmp.ro_community != null) $('snmp-comm').value = r.snmp.ro_community;
          syncSnmpFields();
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
        if (!q || !q.nets) return;
        state.rates = q.nets;
        ctx.hydrateRatesForm(false);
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
          if (r.ok) { saved('port-spd-form'); if (document.activeElement) document.activeElement.blur(); }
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
      ['fw-upload-btn', 'fw-check-btn', 'fw-flash-btn', 'fw-file-in', 'fw-save-btn', 'fw-save-first'].forEach(function (id) {
        if ($(id)) $(id).disabled = !!busy;
      });
    }
    // The system that runs, as a file on this computer: the way back from the next update (T260). Gives the name of the file, or null
    function saveSystem(updating) {
      var out = $('fw-save-out'), name = 'i29-pro.bin', sha = '';
      out.hidden = false;
      out.textContent = t('fw_save_wait');
      setFwBusy(true);
      return fetch('/cgi-bin/fw-download', { method: 'POST', headers: { 'Authorization': 'Bearer ' + (state.sid || '') } }).then(function (resp) {
        if (!resp.ok) return resp.json().catch(function () { return {}; }).then(function (r) { throw new Error(r.error || 'HTTP ' + resp.status); });
        sha = resp.headers.get('X-Image-Sha256') || '';
        name = (/filename="([\w.-]+)"/.exec(resp.headers.get('Content-Disposition') || '') || [0, name])[1];
        return resp.blob();
      }).then(function (file) {
        if (!window.crypto || !crypto.subtle) return file;   // plain HTTP: the browser still refuses a file that was cut
        return file.arrayBuffer().then(function (b) { return crypto.subtle.digest('SHA-256', b); }).then(function (d) {
          var got = Array.from(new Uint8Array(d)).map(function (x) { return ('0' + x.toString(16)).slice(-2); }).join('');
          if (got !== sha) throw new Error(t('fw_save_differs'));
          return file;
        });
      }).then(function (file) {
        var a = document.createElement('a'), url = URL.createObjectURL(file);
        a.href = url; a.download = name;
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(function () { URL.revokeObjectURL(url); }, 60000);
        out.textContent = [t('fw_save_ok', { name: name }), t('fw_res_size', { mb: (file.size / 1048576).toFixed(1) }), 'SHA-256: ' + sha, t('fw_save_back')].join('\n');
        state.fwSaved = name;
        return name;
      }).catch(function (e) {
        out.textContent = t('fw_save_fail') + ' ' + ((e && e.message) || '') + (updating ? '\n' + t('fw_save_skip') : '');
        toast(t('fw_save_fail'), true);
        return null;
      }).then(function (saved) { setFwBusy(false); return saved; });
    }
    if ($('fw-save-btn')) $('fw-save-btn').addEventListener('click', function () { saveSystem(false); });
    // The i29 goes on answering for a moment, then restarts. If it still answers and nothing runs any more, sysupgrade has stopped
    function watchUpgrade() {
      if (!state.fwFlashing) return;
      callApi('getFirmwareUpgrade', undefined, 5000).then(function (r) {
        if (r.running) return;
        state.fwFlashing = false;
        setFwBusy(false);
        if (!r.failed) return;
        state.failCount = 0; state.failSince = 0;
        if ($('reconn-banner')) $('reconn-banner').hidden = true;
        if ($('fw-check-out')) $('fw-check-out').textContent = t('fw_res_stopped') + (r.sysupgrade_msg ? '\nsysupgrade: ' + r.sysupgrade_msg : '');
        toast(t('fw_res_stopped'), true);
      }).catch(function () {}).then(function () {
        if (state.fwFlashing) setTimeout(watchUpgrade, 3000);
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
        if ($('fw-save-first').checked && !state.fwSaved) saveSystem(true).then(function (name) { if (name) askFlash(); });
        else askFlash();
      });
      var askFlash = function () {
        var alerts = (state.lastData && state.lastData.health && state.lastData.health.alerts) || [];
        var hurt = alerts.some(function (a) { return /rescue system/i.test(a); });
        askConfirm(t('ext_fw_flash'), (hurt ? t('alt_rescue_w') + ' ' : '') + t(state.fwSaved ? 'fw_flash_saved' : 'fw_flash_unsaved', { name: state.fwSaved }) + ' ' + t('fw_flash_ask', { sha: state.fwSha.slice(0, 12) }), t('ext_fw_flash')).then(function (yes) {
          if (!yes) return;
          setFwBusy(true);
          callApi('applyFirmwareUpgrade', { path: '/tmp/i29_fw_upload.bin', keep_config: $('fw-keep-cfg').checked, confirm: 'FLASH_FIRMWARE', sha256: state.fwSha }).then(function (r) {
            state.fwSha = null;
            if (!r || !r.ok) {
              setFwBusy(false);
              toast(fwError(r || {}), true);
              return;
            }
            state.fwSaved = null;   // another system runs after this
            toast(t('ok'), false);
            // Show live reconnect banner immediately while sysupgrade flashes and reboots.
            state.fwFlashing = true;
            state.failCount = 2;
            state.failSince = Date.now();
            if ($('reconn-banner')) $('reconn-banner').hidden = false;
            if ($('reconn-sec')) $('reconn-sec').textContent = '0';
            setTimeout(watchUpgrade, 3000);
          }).catch(function () { setFwBusy(false); toast(t('failed'), true); });
        });
      };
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
          if (r.ok) { saved('uplink-form'); if (document.activeElement) document.activeElement.blur(); }
          if (r.ok) loadExtendedParity();
        });
      });
    }
    if ($('webto-form')) {
      $('webto-form').addEventListener('submit', function (e) {
        e.preventDefault();
        callApi('setWebTimeout', { timeout_s: Number($('webto-in').value || 0) }).then(function (r) {
          if (r.ok) saved('webto-form');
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
          if (r.ok) { $('rad-sec').value = ''; saved('radius-form'); refreshAll(true); }
        });
      });
    }
    if ($('lb-form')) {
      $('lb-form').addEventListener('submit', function (e) {
        e.preventDefault();
        callApi('setLoadBalance', { enabled: $('lb-en').checked, max_clients: Number($('lb-max').value || 32), kick_below_rssi: Number($('lb-rssi').value || -82) }).then(function (r) {
          toast(r.ok ? t('ok') : (r.error || t('failed')), !r.ok);
          if (r.ok) { saved('lb-form'); if (document.activeElement) document.activeElement.blur(); }
          if (r.ok) loadExtendedParity();
        });
      });
    }
    if ($('snmp-form')) {
      $('snmp-form').addEventListener('submit', function (e) {
        e.preventDefault();
        callApi('setSnmpConfig', { enabled: $('snmp-en').checked, description: $('snmp-name').value.trim(), sys_location: $('snmp-loc').value.trim(), ro_community: $('snmp-comm').value.trim() }).then(function (r) {
          if (r.ok) saved('snmp-form');
          toast(r.ok ? t('ok') : (r.error || t('failed')), !r.ok);
        });
      });
    }


    return {
      syncPortMode: syncPortMode,
      loadExtendedParity: loadExtendedParity
    };
  }

  w.I29_EXT_PARITY = { init: init };
})(window);
