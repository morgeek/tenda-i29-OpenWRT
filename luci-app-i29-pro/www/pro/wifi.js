(function (w) {
  'use strict';

  function init(ctx) {
    var $ = ctx.$, ce = ctx.ce, clearEl = ctx.clearEl, t = ctx.t, state = ctx.state;
    var cap = ctx.cap, callApi = ctx.callApi, toast = ctx.toast, refreshAll = ctx.refreshAll;
    var txDbmToPct = ctx.txDbmToPct, socketText = ctx.socketText, renderAbTable = ctx.renderAbTable;
    var fmtClientHost = ctx.fmtClientHost, normalizePssidEnc = ctx.normalizePssidEnc;
    var findSsidWpaMismatch = ctx.findSsidWpaMismatch, updateTxPowerReadout = ctx.updateTxPowerReadout;
    var syncCsaBtn = ctx.syncCsaBtn, askConfirm = ctx.askConfirm;
    var editing = ctx.editing, saved = ctx.saved;

    // The same name for a network everywhere on the page; the name of its section is for the logs
    var NET_KEY = { radio1_0: 'net_r10', radio0_0: 'net_r00', radio1_1: 'net_r11', radio0_1: 'net_r01' };
    function netName(sec) { return NET_KEY[sec] ? t(NET_KEY[sec]) : sec; }

    // The network card: the main or the guest network, on one band or on both. Its forms write to the networks of netSecs().
    // "from" is the band whose settings are shown, also when both are chosen.
    var net = state.net = { guest: false, band: '5g', from: '5g' };
    var BAND_LBL = { '5g': '5 GHz', '24g': '2.4 GHz' };
    function secOf(band) { return (band === '5g' ? 'radio1' : 'radio0') + (net.guest ? '_1' : '_0'); }
    function secBand(sec) { return sec.indexOf('radio1_') === 0 ? '5g' : '24g'; }
    function netSecs() { return (net.band === 'both' ? ['5g', '24g'] : [net.band]).map(secOf); }
    function netNames() { return netSecs().map(netName).join(' + '); }
    function ssidOf(d, sec) { return ((d && d.ssids) || []).filter(function (s) { return s.section === sec; })[0] || null; }

    // The router changes one network for each request. One after the other: its guard keeps the settings from before the
    // first, and its reload waits for the last. It stops at a refusal, and says what has been done.
    function eachNet(call) {
      var done = [];
      function next(secs) {
        return call(secs[0]).then(function (r) {
          if (r.ok) done.push(netName(secs[0]));
          return r.ok && secs.length > 1 ? next(secs.slice(1)) : r;
        }).catch(function (e) {
          if (!done.length) throw e;
          return { ok: false, error: e.name === 'TypeError' || e.name === 'AbortError' ? t('err_no_answer') : String(e.message || e) };
        });
      }
      return next(netSecs()).then(function (r) {
        return r.ok || !done.length ? r : Object.assign({}, r, { error: t('net_partly', { done: done.join(', '), err: r.error || t('failed') }) });
      });
    }

    // What differs between the bands, in the words of the forms: "both" is about to give it the value on the screen
    function netDiff(d) {
      var gi = state.guestIso, m = [secOf('5g'), secOf('24g')], out = [], v;
      function cmp(label, x, y) { if (String(x) !== String(y)) out.push(label === 'SSID' ? label : t(label)); }
      if (net.guest) {
        v = m.map(function (s) { return ssidOf(d, s); });
        cmp('SSID', v[0].ssid, v[1].ssid);
        cmp('th_vlan_id', v[0].vlanid || 0, v[1].vlanid || 0);
        if (gi) { cmp('guest_block_lan', !!gi.block_5g, !!gi.block_24g); cmp('guest_local_only', !!gi.local_5g, !!gi.local_24g); }
      } else {
        v = [d.primary_ssids['5g'], d.primary_ssids['24g']];
        cmp('SSID', v[0].ssid, v[1].ssid);
        cmp('th_encryption', normalizePssidEnc(v[0].encryption), normalizePssidEnc(v[1].encryption));
        cmp('max_clients_lbl', v[0].maxassoc, v[1].maxassoc);
        cmp('hidden_ssid', !!v[0].hidden, !!v[1].hidden);
        cmp('ft_enable_lbl', !!v[0].ieee80211r, !!v[1].ieee80211r);
        cmp('ft_md_lbl', v[0].mobility_domain || '', v[1].mobility_domain || '');
      }
      cmp('enabled', !!v[0].disabled, !!v[1].disabled);
      cmp('client_iso', !!v[0].isolate, !!v[1].isolate);
      v = m.map(function (s) { var f = (d.mac_filter && d.mac_filter[s]) || {}; return (f.mode || 'disabled') + (f.macs || []).slice().sort().join(); });
      cmp('macf_title', v[0], v[1]);
      return out;
    }

    function renderNetCard(d) {
      if (!d || !d.ssids || !d.primary_ssids) return;
      var secs = netSecs(), both = secs.length > 1, now = ssidOf(d, secOf(net.from));
      var missing = net.guest ? secs.filter(function (s) { return !ssidOf(d, s); }) : [];
      $('net-title').textContent = (both ? t(net.guest ? 'net_guest_both' : 'net_main_both') : netName(secs[0])) + (now ? ' • ' + now.ssid : '');
      $('net-title').toggleAttribute('data-untried', !net.guest);
      var ph = missing.length ? 'min_8_chars' : 'keep_existing';   // a new network needs a passphrase, the others keep theirs
      $('guest-key').dataset.i18nPlaceholder = ph; $('guest-key').placeholder = t(ph);
      $('net-both-note').hidden = !both;
      var diff = both && !missing.length && (net.guest || (d.primary_ssids['5g'] && d.primary_ssids['24g'])) ? netDiff(d) : [];
      $('net-diff').hidden = !missing.length && !diff.length;
      $('net-diff').textContent = missing.length ? t('net_new', { net: missing.map(netName).join(' + ') })
        : diff.length ? t('net_diff', { list: diff.join(', '), band: BAND_LBL[net.from] }) : '';
      $('net-add-btn').hidden = !!(ssidOf(d, 'radio0_1') && ssidOf(d, 'radio1_1'));
    }

    // keep: what someone is typing stays on the screen, only the bands it is for have changed
    function showNet(keep) {
      var d = state.lastData;
      $('net-band').value = net.band;
      $('net-main').hidden = net.guest; $('net-guest').hidden = !net.guest;
      $('guest-qr-box').hidden = true;
      hydratePrimarySsidForm(d, !keep); hydrateGuestForm(d, !keep); hydrateMacFilterForm(d, !keep);
      renderMultiPsk(d); renderNetCard(d);
    }
    function openNet(sec, part) {
      net.guest = /_1$/.test(sec); net.band = net.from = secBand(sec);
      $('net-card').hidden = false;
      $('net-mac').open = part === 'mac'; $('net-keys').open = false;
      showNet(false);
      if (part) return;
      $('net-card').scrollIntoView({ block: 'start' });
      $('net-title').focus({ preventScroll: true });   // not a field: a phone would open its keyboard over the card
    }
    $('net-band').addEventListener('change', function () {
      net.band = this.value;
      if (net.band !== 'both') net.from = net.band;
      showNet(net.band === 'both');
    });
    $('net-close-btn').addEventListener('click', function () {
      $('net-card').hidden = true;
      showNet(false);   // what was typed and not applied is forgotten
    });
    $('net-add-btn').addEventListener('click', function () { openNet(ssidOf(state.lastData, 'radio0_1') ? 'radio1_1' : 'radio0_1'); });
    $('net-more-btn').addEventListener('click', function () { $('wsub-tab-access').click(); $('wsub-tab-access').focus(); });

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
        if ($('qvlan-form') && !editing('qvlan-form')) {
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
        var enabledCount = d.ssids.filter(function (x) { return !x.disabled; }).length;
        d.ssids.forEach(function (s) {
          var tr = ce('tr'); tr.dataset.section = s.section;
          var tdN = ce('td'); tdN.dataset.label = t('th_net');
          var nm = ce('div');
          nm.appendChild(ce('strong', '', netName(s.section)));
          nm.appendChild(ce('div', 'muted mono', s.ifname === '-' ? s.section : s.section + ' • ' + s.ifname));
          tdN.appendChild(nm); tr.appendChild(tdN);
          [
            ['SSID', s.ssid, false],
            [t('th_state'), t(s.disabled ? 'disabled' : 'active'), true],
            [t('th_encryption'), pssidEncLabel(s.encryption), false],
            [t('th_isolation'), s.isolate ? t('isolated') : 'LAN', false],
            [t('th_vlan_id'), String(s.vlanid || 1), false]
          ].forEach(function (v) {
            var td = ce('td'); td.dataset.label = v[0];
            if (v[2]) td.appendChild(ce('span', 'badge ' + (s.disabled ? '' : 'badge-ok'), v[1]));
            else td.textContent = v[1];
            tr.appendChild(td);
          });
          var tdAct = ce('td'); tdAct.dataset.label = t('th_action');
          if (NET_KEY[s.section]) {
            var acts = ce('div', 'row-gap');
            var ed = ce('button', 'btn btn-sm btn-primary', t('btn_edit'));
            ed.type = 'button'; ed.dataset.act = 'edit';
            ed.addEventListener('click', function () { openNet(s.section); });
            var btn = ce('button', 'btn btn-sm', t(s.disabled ? 'btn_enable' : 'btn_disable'));
            btn.type = 'button'; btn.dataset.act = 'toggle';
            btn.addEventListener('click', function () {
              var nextEn = !!s.disabled;
              var ssidName = s.ssid || s.section;
              function doToggle() {
                btn.disabled = true;
                callApi('setSsidEnabled', { section: s.section, enabled: nextEn }).then(function (r) {
                  if (r && r.ok) {
                    toast(t(nextEn ? 'toast_ssid_on' : 'toast_ssid_off', { ssid: ssidName }), false);
                    refreshAll(true);
                  } else {
                    btn.disabled = false;
                    toast((r && r.error) || t('failed'), true);
                  }
                }).catch(function (e) {
                  btn.disabled = false;
                  toast(e && (e.name === 'TypeError' || e.name === 'AbortError') ? t('err_no_answer') : String(e && e.message || e), true);
                });
              }
              var isPrimary = (s.section === 'radio0_0' || s.section === 'radio1_0');
              if (!nextEn && (isPrimary || enabledCount <= 1) && askConfirm) {
                askConfirm(t('dlg_ssid_off_t'), t('dlg_ssid_off_b', { ssid: ssidName }), t('btn_disable')).then(function (yes) {
                  if (yes) doToggle();
                });
              } else {
                doToggle();
              }
            });
            acts.appendChild(ed); acts.appendChild(btn); tdAct.appendChild(acts);
          } else {
            tdAct.textContent = '—';
          }
          tr.appendChild(tdAct);
          tb.appendChild(tr);
        });
      }
      if (d.caps && d.caps.more_clients && !editing('maxsta-form')) {
        $('maxsta-sel').value = d.caps.max_clients > 64 ? '127' : '64';
        $('maxsta-more').hidden = $('maxsta-sel').value !== '127';
      }
      if (d.wifi_tuning) {
        var wt = d.wifi_tuning, wb = $('wtune-badges'); clearEl(wb);
        wb.appendChild(ce('span', 'badge', '2.4G DTIM: ' + wt.dtim_24g));
        wb.appendChild(ce('span', 'badge', '5G DTIM: ' + wt.dtim_5g));
        wb.appendChild(ce('span', 'badge ' + ((wt.bss_24g || wt.bss_5g) ? 'badge-neutral' : ''), '802.11v: ' + (wt.bss_5g ? 'ON' : 'OFF')));
        wb.appendChild(ce('span', 'badge ' + (wt.pmf_5g ? 'badge-neutral' : ''), '5G PMF: ' + (wt.pmf_5g ? 'Optional' : 'Off')));
        if (!editing('wtune-form')) {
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
        if ($('steer-en') && !editing('steer-form')) $('steer-en').checked = !!st.enable;
        if ($('steer-btm') && !editing('steer-form')) $('steer-btm').checked = !!st.en_btm;
        if ($('steer-l5') && !editing('steer-form')) $('steer-l5').value = String(st.lrssi_5 != null ? st.lrssi_5 : -75);
        if ($('steer-l2') && !editing('steer-form')) $('steer-l2').value = String(st.lrssi_2 != null ? st.lrssi_2 : -67);
        if ($('steer-delta') && !editing('steer-form')) $('steer-delta').value = String(st.rssi_delta != null ? st.rssi_delta : 7);
      }
      if (d.wifi_schedule && $('wsched-en') && !editing('wsched-form')) {
        var ws = d.wifi_schedule;
        $('wsched-en').checked = !!ws.enabled;
        $('wsched-target').value = (ws.target === 'all') ? 'all' : 'guest';
        $('wsched-off').value = String(ws.off_hour != null ? ws.off_hour : 0);
        $('wsched-on').value = String(ws.on_hour != null ? ws.on_hour : 7);
      }
      hydratePrimarySsidForm(d, false);
      hydrateGuestForm(d, false);
      hydrateRadioCfgForm(d, false);
      hydrateMacFilterForm(d, false);
      renderMultiPsk(d);
      renderNetCard(d);
      renderAbTable();
    }

    function renderMultiPsk(d) {
      var stWrap = $('mpsk-status'), tb = $('mpsk-tbody'), addBtn = $('mpsk-add-btn');
      if (!tb) return;
      var map = (d && d.multi_psk) || {}, secs = netSecs(), entries = [];
      var slots = secs.map(function (sec) { return map[sec] || { enabled: false, supported: false, encryption: '-', entries: [] }; });
      function onBand(i) { return secs.length > 1 ? BAND_LBL[secBand(secs[i])] + ': ' : ''; }
      if (stWrap) {
        clearEl(stWrap);
        slots.forEach(function (slot, i) {
          stWrap.appendChild(ce('span', 'badge ' + (slot.supported ? 'badge-ok' : 'badge-warn'), onBand(i) + t(slot.supported ? 'mpsk_supported' : 'mpsk_need_wpa2') + ' (' + (slot.encryption || '-') + ')'));
          stWrap.appendChild(ce('span', 'badge ' + (slot.enabled ? 'badge-ok' : ''), onBand(i) + (slot.enabled ? t('mpsk_hot_ready') : t('disabled'))));
        });
      }
      if (addBtn) addBtn.disabled = slots.some(function (slot) { return !slot.supported; });
      clearEl(tb);
      slots.forEach(function (slot, i) {
        (slot.entries || []).forEach(function (e) { entries.push(Object.assign({}, e, { sec: secs[i], label: onBand(i) + (e.label || '-') })); });
      });
      if (!entries.length) {
        var tre = ce('tr'), tde = ce('td', 'muted', t('mpsk_none')); tde.colSpan = 4; tre.appendChild(tde); tb.appendChild(tre);
        return;
      }
      entries.forEach(function (e) {
        var tr = ce('tr');
        var tdL = ce('td', '', e.label); tdL.dataset.label = t('mpsk_label');
        var isAny = !e.mac || e.mac === '00:00:00:00:00:00';
        var tdM = ce('td', 'mono', isAny ? t('mpsk_any_mac') : e.mac); tdM.dataset.label = t('mpsk_mac_col');
        var tdK = ce('td', 'mono', t('mpsk_chars', { n: e.key_len || 8 })); tdK.dataset.label = t('mpsk_len_col');
        var tdA = ce('td'); tdA.dataset.label = t('th_action');
        var rev = ce('button', 'btn btn-sm btn-danger', t('mpsk_revoke')); rev.type = 'button';
        rev.addEventListener('click', function () {
          callApi('manageMultiPsk', { section: e.sec, action: 'delete', id: e.id }).then(function (r) {
            toast(r.ok ? t(r.hot_reloaded ? 'toast_mpsk_hot' : 'toast_mpsk_guard') : (r.error || t('failed')), !r.ok);
            if (r.ok) refreshAll(true);
          });
        });
        tdA.appendChild(rev);
        tr.appendChild(tdL); tr.appendChild(tdM); tr.appendChild(tdK); tr.appendChild(tdA);
        tb.appendChild(tr);
      });
    }

    function pssidEncLabel(enc) {
      var n = normalizePssidEnc(enc);
      if (n === 'psk2-aes') return 'WPA2-PSK (AES)';
      if (n === 'psk3-mixed-aes') return 'WPA2/WPA3-SAE Mixed';
      if (n === 'psk3-aes') return 'WPA3-SAE Only';
      if (n === 'none') return t('enc_open');
      return String(enc || '');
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
      var band = net.from;
      (net.band === 'both' ? ['5g', '24g'] : [band]).forEach(function (b) {   // applied to both, they are the same
        if (net.guest || !eff[b]) return;
        eff[b].ssid = $('pssid-ssid').value.trim();
        eff[b].encryption = $('pssid-enc').value;
        eff[b].disabled = !$('pssid-en').checked;
      });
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
      if (!force && editing('primary-ssid-form')) { renderPssidWpaWarn(d); return; }
      saved('primary-ssid-form');
      var cfg = d.primary_ssids[net.from]; if (!cfg) { renderPssidWpaWarn(d); return; }
      $('pssid-ssid').value = cfg.ssid || '';
      var enc = normalizePssidEnc(cfg.encryption || 'psk2-aes');
      if ($('pssid-enc').querySelector('option[value="' + enc + '"]')) $('pssid-enc').value = enc;
      $('pssid-max').value = String(cfg.maxassoc || (state.lastData.caps && state.lastData.caps.max_clients) || 64);
      $('pssid-en').checked = !cfg.disabled;
      $('pssid-hid').checked = !!cfg.hidden;
      $('pssid-iso').checked = !!cfg.isolate;
      if ($('pssid-ft')) $('pssid-ft').checked = !!cfg.ieee80211r;
      if ($('pssid-md')) $('pssid-md').value = cfg.mobility_domain || '';
      $('pssid-rekey').value = String(cfg.rekey != null ? cfg.rekey : 86400);
      if (force) $('pssid-key').value = '';
      renderPssidWpaWarn(d);
    }

    // The guest network of a band as it is: saved as shown, it changes nothing. Its passphrase is never read back: left empty, it stays.
    function hydrateGuestForm(d, force) {
      if (!$('guest-form') || !d || !d.ssids || (!force && editing('guest-form'))) return;
      saved('guest-form');
      var is5 = net.from === '5g', cur = ssidOf(d, is5 ? 'radio1_1' : 'radio0_1'), gi = state.guestIso;
      $('guest-ssid').value = cur ? cur.ssid : '';
      $('guest-key').value = '';
      $('guest-vlan').value = String((cur && d.vlan && d.vlan.enabled && cur.vlanid) || 0);
      $('guest-rekey').value = String(cur && cur.rekey != null ? cur.rekey : 86400);
      $('guest-en').checked = !cur || !cur.disabled;
      $('guest-iso').checked = !cur || !!cur.isolate;
      if (!gi) return;
      $('guest-block-lan').checked = !!(is5 ? gi.block_5g : gi.block_24g);
      $('guest-local-only').checked = !!(is5 ? gi.local_5g : gi.local_24g);
      $('guest-allow-hosts').value = Array.isArray(gi.allow_hosts) ? gi.allow_hosts.join(',') : '';
    }

    // Same rules as O.radio_plan in the rpcd plugin: widest channel in MHz, and seconds of radar check before the band is back.
    function radioTopWidth(ch) { return ch === 140 ? 20 : (ch >= 132 ? 40 : (cap('radar') ? 160 : 80)); }
    function radarCheckSec(ch, width) {
      var span = width / 5, base = ch >= 100 ? 100 : 36;
      var first = base + Math.floor((ch - base) / span) * span, last = first + span - 4;
      return (first <= 128 && last >= 120) ? 600 : (last >= 52 ? 60 : 0);
    }
    // The network modes of the plugin (O.P.mode_std): name, what the devices call it, widest channel in MHz
    var MODES = {
      '24g': [['bgnax', '802.11b/g/n/ax', 40], ['gnax', '802.11g/n/ax', 40], ['bgn', '802.11b/g/n', 40], ['gn', '802.11g/n', 40], ['bg', '802.11b/g', 20], ['g', '802.11g', 20], ['b', '802.11b', 20]],
      '5g': [['anacax', '802.11a/n/ac/ax', 160], ['anac', '802.11a/n/ac', 160], ['an', '802.11a/n', 40], ['a', '802.11a', 20]]
    };
    function syncRadioWidths() {
      if (cap('acs') || !$('rcfg-ht')) return;   // stock system: its own driver decides
      var ch = Number($('rcfg-ch').value), band = $('rcfg-band').value, sel = $('rcfg-ht');
      var mode = MODES[band].filter(function (m) { return m[0] === $('rcfg-mode').value; })[0];
      var top = Math.min(band === '5g' ? radioTopWidth(ch) : 40, mode ? mode[2] : 160);
      Array.prototype.forEach.call(sel.options, function (o) {
        var w = Number(o.value.replace(/\D/g, ''));
        o.hidden = o.disabled = w > top;
      });
      if (sel.selectedOptions[0] && sel.selectedOptions[0].disabled) sel.value = 'VHT' + top;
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
      clearEl($('rcfg-mode'));
      MODES[band].forEach(function (m) {
        var o = document.createElement('option');
        o.value = m[0]; o.textContent = m[1];
        $('rcfg-mode').appendChild(o);
      });
    }

    function hydrateRadioCfgForm(d, force) {
      var form = $('radio-cfg-form');
      if (!form || !d || !d.radio_config) return;
      if (!force && editing('radio-cfg-form')) return;
      saved('radio-cfg-form');
      var band = $('rcfg-band').value || '5g';
      var cfg = d.radio_config[band]; if (!cfg) return;
      populateRadioSelects(band);
      if ($('rcfg-ch').querySelector('option[value="' + cfg.channel + '"]')) $('rcfg-ch').value = String(cfg.channel);
      var ht = (cfg.htmode || 'VHT80').replace(/^HT/, 'VHT');
      if ($('rcfg-ht').querySelector('option[value="' + ht + '"]')) $('rcfg-ht').value = ht;
      $('rcfg-mode').value = cfg.mode || MODES[band][0][0];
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
      if (!force && editing('macf-form')) return;
      saved('macf-form');
      var sec = secOf(net.from);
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

    return {
      renderWifi: renderWifi,
      renderMultiPsk: renderMultiPsk,
      renderPssidWpaWarn: renderPssidWpaWarn,
      hydratePrimarySsidForm: hydratePrimarySsidForm,
      radioTopWidth: radioTopWidth,
      radarCheckSec: radarCheckSec,
      syncRadioWidths: syncRadioWidths,
      hydrateRadioCfgForm: hydrateRadioCfgForm,
      hydrateMacFilterForm: hydrateMacFilterForm,
      hydrateGuestForm: hydrateGuestForm,
      netName: netName,
      netNames: netNames,
      netSecs: netSecs,
      secBand: secBand,
      eachNet: eachNet,
      openNet: openNet,
      renderRoamEvents: renderRoamEvents
    };
  }

  w.I29_WIFI = { init: init };
})(window);
