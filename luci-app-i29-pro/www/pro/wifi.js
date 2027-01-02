(function (w) {
  'use strict';

  function init(ctx) {
    var $ = ctx.$, ce = ctx.ce, clearEl = ctx.clearEl, t = ctx.t, state = ctx.state;
    var cap = ctx.cap, callApi = ctx.callApi, toast = ctx.toast, refreshAll = ctx.refreshAll;
    var txDbmToPct = ctx.txDbmToPct, socketText = ctx.socketText, renderAbTable = ctx.renderAbTable;
    var fmtClientHost = ctx.fmtClientHost, normalizePssidEnc = ctx.normalizePssidEnc;
    var findSsidWpaMismatch = ctx.findSsidWpaMismatch, updateTxPowerReadout = ctx.updateTxPowerReadout;
    var askConfirm = ctx.askConfirm;
    var editing = ctx.editing, saved = ctx.saved;

    // The same name for a network everywhere on the page; the name of its section is for the logs
    var NET_KEY = { radio1_0: 'net_r10', radio0_0: 'net_r00', radio1_1: 'net_r11', radio0_1: 'net_r01' };
    var BAND_LBL = { '5g': '5 GHz', '24g': '2.4 GHz' };
    function netName(sec) {
      return NET_KEY[sec] ? t(NET_KEY[sec]) : /^radio[01]_\d$/.test(sec) ? t('net_added', { n: Number(sec.slice(-1)) + 1, band: BAND_LBL[secBand(sec)] }) : sec;
    }

    // The network card: one network, on one band or on both. slot: 0 the main one, 1 the guest one, then those that were added, with
    // the form of the guest one. Its forms write to the networks of netSecs(). "from" is the band whose settings are shown, also
    // when both are chosen.
    var net = state.net = { slot: 0, guest: false, band: '5g', from: '5g' };
    var SLOTS = { '24g': 7, '5g': 4 };   // as many as on Tenda's page, O.NETS of the plugin
    function secOf(band) { return (band === '5g' ? 'radio1_' : 'radio0_') + net.slot; }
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
        if (gi) { gi = m.map(function (s) { return gi.nets[s]; }); cmp('guest_block_lan', gi[0].block, gi[1].block); cmp('guest_local_only', gi[0].local_only, gi[1].local_only); }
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
      v = m.map(function (s) { return state.rates ? ratesOf(s).join() : ''; });
      cmp('rates_title', v[0], v[1]);
      return out;
    }

    function renderNetCard(d) {
      if (!d || !d.ssids || !d.primary_ssids) return;
      var secs = netSecs(), both = secs.length > 1, now = ssidOf(d, secOf(net.from));
      var missing = net.guest ? secs.filter(function (s) { return !ssidOf(d, s); }) : [];
      $('net-title').textContent = (both ? t(['net_main_both', 'net_guest_both'][net.slot] || 'net_added_both', { n: net.slot + 1 }) : netName(secs[0])) + (now ? ' • ' + now.ssid : '');
      $('net-title').toggleAttribute('data-untried', !net.guest);
      var ph = missing.length ? 'min_8_chars' : 'keep_existing';   // a new network needs a passphrase, the others keep theirs
      $('guest-key').dataset.i18nPlaceholder = ph; $('guest-key').placeholder = t(ph);
      $('net-both-note').hidden = !both;
      var diff = both && !missing.length && (net.guest || (d.primary_ssids['5g'] && d.primary_ssids['24g'])) ? netDiff(d) : [];
      $('net-diff').hidden = !missing.length && !diff.length;
      $('net-diff').textContent = missing.length ? t('net_new', { net: missing.map(netName).join(' + ') })
        : diff.length ? t('net_diff', { list: diff.join(', '), band: BAND_LBL[net.from] }) : '';
      $('net-add-btn').hidden = !freeNet(d);
    }

    // What "Add a network" opens: the guest network of each band first, then the others, once their trial has passed. The card
    // can put it on the other band too.
    function freeNet(d) {
      var all = ['radio0_1', 'radio1_1'], k;
      if (cap('more_networks')) {
        for (k = 2; k < SLOTS['24g']; k++) all.push('radio0_' + k);
        for (k = 2; k < SLOTS['5g']; k++) all.push('radio1_' + k);
      }
      return all.filter(function (s) { return !ssidOf(d, s); })[0];
    }

    // keep: what someone is typing stays on the screen, only the bands it is for have changed
    function showNet(keep) {
      var d = state.lastData;
      $('net-band').value = net.band;
      Array.prototype.forEach.call($('net-band').options, function (o) { o.hidden = o.disabled = o.value !== '24g' && net.slot >= SLOTS['5g']; });
      $('net-main').hidden = net.guest; $('net-guest').hidden = !net.guest;
      $('guest-qr-box').hidden = true;
      hydratePrimarySsidForm(d, !keep); hydrateGuestForm(d, !keep); hydrateMacFilterForm(d, !keep); hydrateRatesForm(!keep);
      renderMultiPsk(d); renderNetCard(d);
    }
    function closeNet() {
      var dlg = $('net-card');
      if (dlg && dlg.open) dlg.close();
    }
    function openNet(sec, part) {
      net.slot = Number(sec.slice(-1)); net.guest = net.slot > 0; net.band = net.from = secBand(sec);
      var dlg = $('net-card');
      $('net-mac').open = part === 'mac'; $('net-keys').open = false;
      showNet(false);
      if (dlg && !dlg.open) dlg.showModal();
      if (part === 'mac') {
        $('net-mac').scrollIntoView({ block: 'start' });
        return;
      }
      if (dlg) dlg.scrollTop = 0;
      $('net-title').focus({ preventScroll: true });   // not a field: a phone would open its keyboard over the dialog
    }
    $('net-card').addEventListener('close', function () {
      showNet(false);   // what was typed and not applied is forgotten (Escape / backdrop / Close)
    });
    $('net-band').addEventListener('change', function () {
      net.band = this.value;
      if (net.band !== 'both') net.from = net.band;
      showNet(net.band === 'both');
    });
    $('net-close-btn').addEventListener('click', closeNet);
    $('net-add-btn').addEventListener('click', function () { openNet(freeNet(state.lastData)); });
    $('net-more-btn').addEventListener('click', function () {
      closeNet();
      $('wsub-tab-access').click();
      $('wsub-tab-access').focus();
    });

    function removeNet(s, btn) {
      askConfirm(t('dlg_net_del_t'), t('dlg_net_del_b', { ssid: s.ssid }), t('net_del')).then(function (yes) {
        if (!yes) return;
        btn.disabled = true;
        callApi('configureGuestSsid', { band: secBand(s.section), slot: Number(s.section.slice(-1)), remove: true }).then(function (r) {
          btn.disabled = false;
          toast(r.ok ? t('toast_net_del', { ssid: s.ssid }) : (r.error || t('failed')), !r.ok);
          if (r.ok && netSecs().indexOf(s.section) >= 0) closeNet();
          refreshAll(true);
        }).catch(function (e) {
          btn.disabled = false;
          toast(e && (e.name === 'TypeError' || e.name === 'AbortError') ? t('err_no_answer') : String(e && e.message || e), true);
        });
      });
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
        if ($('qvlan-form') && !editing('qvlan-form')) {
          if ($('qvlan-en')) $('qvlan-en').checked = !!d.vlan.enabled;
          if ($('qvlan-list')) $('qvlan-list').value = d.vlan.vlanlist || '1';
          if ($('qvlan-mgr')) $('qvlan-mgr').value = String(d.vlan.mgr_vlan || 1);
          if ($('qvlan-pvid')) $('qvlan-pvid').value = String(d.vlan.pvid || 1);
          if ($('qvlan-lan0-mode')) $('qvlan-lan0-mode').value = (d.vlan.lan0_trunkflag !== false) ? 'trunk' : 'access';
          if ($('qvlan-lan0-vid')) $('qvlan-lan0-vid').value = String(d.vlan.lan0_vlanid || 1);
          if ($('qvlan-lan1-mode')) $('qvlan-lan1-mode').value = d.vlan.lan1_trunkflag ? 'trunk' : 'access';
          if ($('qvlan-lan1-vid')) $('qvlan-lan1-vid').value = String(d.vlan.lan1_vlanid || 1);
          syncQvlanUi();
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
        var radioByBand = {};
        (d.radios || []).forEach(function (r) { if (r && r.band) radioByBand[r.band] = r; });
        var staByIf = {}, staBySsid = {};
        (d.stations || []).forEach(function (st) {
          if (st.ifname && st.ifname !== '-') staByIf[st.ifname] = (staByIf[st.ifname] || 0) + 1;
          var key = (st.band || '') + '|' + (st.ssid || '');
          staBySsid[key] = (staBySsid[key] || 0) + 1;
        });
        d.ssids.forEach(function (s) {
          var tr = ce('tr'); tr.dataset.section = s.section;
          var tdN = ce('td'); tdN.dataset.label = t('th_net');
          var nm = ce('div');
          nm.appendChild(ce('strong', '', netName(s.section)));
          nm.appendChild(ce('div', 'muted mono', s.ifname === '-' ? s.section : s.section + ' • ' + s.ifname));
          tdN.appendChild(nm); tr.appendChild(tdN);
          var sBand = s.band || BAND_LBL[secBand(s.section)] || '';
          var rad = radioByBand[sBand];
          var chTxt = (s.disabled || !rad || rad.channel == null)
            ? '—'
            : ('Ch ' + rad.channel + (rad.width ? ' · ' + rad.width : ''));
          var cliCnt = s.disabled
            ? '—'
            : String((s.ifname && s.ifname !== '-' && staByIf[s.ifname] != null) ? staByIf[s.ifname] : (staBySsid[sBand + '|' + s.ssid] || 0));
          [
            ['SSID', s.ssid, false, false],
            [t('th_channel'), chTxt, false, true],
            [t('kpi_sta'), cliCnt, false, true],
            [t('th_state'), t(s.disabled ? 'disabled' : 'active'), true, false],
            [t('th_encryption'), pssidEncLabel(s.encryption), false, false],
            [t('th_isolation'), s.isolate ? t('isolated') : 'LAN', false, false],
            [t('th_vlan_id'), String(s.vlanid || 1), false, true]
          ].forEach(function (v) {
            var td = ce('td', v[3] ? 'mono' : ''); td.dataset.label = v[0];
            if (v[2]) td.appendChild(ce('span', 'badge ' + (s.disabled ? '' : 'badge-ok'), v[1]));
            else td.textContent = v[1];
            tr.appendChild(td);
          });
          var tdAct = ce('td'); tdAct.dataset.label = t('th_action');
          if (/^radio[01]_\d$/.test(s.section)) {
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
            if (!NET_KEY[s.section]) {
              var del = ce('button', 'btn btn-sm btn-danger', t('net_del'));
              del.type = 'button'; del.dataset.act = 'remove';
              del.addEventListener('click', function () { removeNet(s, del); });
              acts.appendChild(del);
            }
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
          sb2.appendChild(ce('span', 'badge ' + (st.enable ? 'badge-neutral' : ''), (st.backend || 'usteer') + ': ' + (st.enable ? 'ON' : 'OFF')));
          // Real state read from hostapd, not the setting of the steering; '-' when the router cannot tell.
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
        if ($('steer-en') && !editing('steer-form') && document.activeElement !== $('steer-en')) $('steer-en').checked = !!st.enable;
        if ($('steer-btm') && !editing('steer-form')) $('steer-btm').checked = !!st.en_btm;
        if ($('steer-l5') && !editing('steer-form')) $('steer-l5').value = String(st.lrssi_5 != null ? st.lrssi_5 : -75);
        if ($('steer-l2') && !editing('steer-form')) $('steer-l2').value = String(st.lrssi_2 != null ? st.lrssi_2 : -67);
        if ($('steer-delta') && !editing('steer-form')) $('steer-delta').value = String(st.rssi_delta != null ? st.rssi_delta : 7);
        if (!editing('steer-form')) syncSteerProfileUi(false);
        else updateSteerProfDesc();
      }
      renderSchedule(d);
      hydratePrimarySsidForm(d, false);
      hydrateGuestForm(d, false);
      hydrateRadioCfgForm(d, false);
      hydrateMacFilterForm(d, false);
      renderMultiPsk(d);
      renderNetCard(d);
      renderAbTable();
    }

    // The night schedule: a rule for the guests or for all, and one for each network that has hours of its own (F6)
    function schedRule(ws, scope) {
      var none = { enabled: false, off_hour: ws.off_hour, on_hour: ws.on_hour };
      if (/^radio/.test(scope)) return ws.networks && ws.networks[scope] ? Object.assign({ enabled: true }, ws.networks[scope]) : none;
      return (ws.target === 'all') === (scope === 'all') ? ws : none;
    }
    function showSchedRule() {
      var ws = state.lastData && state.lastData.wifi_schedule;
      if (!ws) return;
      var r = schedRule(ws, $('wsched-target').value);
      $('wsched-en').checked = !!r.enabled;
      $('wsched-off').value = String(r.off_hour != null ? r.off_hour : 0);
      $('wsched-on').value = String(r.on_hour != null ? r.on_hour : 7);
    }
    function renderSchedule(d) {
      var ws = d.wifi_schedule, sel = $('wsched-target'), list = $('wsched-rules');
      if (!ws || !sel) return;
      function label(sec) { return netName(sec) + (ssidOf(d, sec) ? ': ' + ssidOf(d, sec).ssid : ''); }
      clearEl(list);
      (ws.enabled ? [[t(ws.target === 'all' ? 'wsched_all' : 'wsched_guest'), ws]] : []).concat(Object.keys(ws.networks || {}).sort().map(function (sec) { return [label(sec), ws.networks[sec]]; })).forEach(function (r) {
        list.appendChild(ce('span', 'badge badge-neutral', r[0] + ' • ' + r[1].off_hour + ' h → ' + r[1].on_hour + ' h'));
      });
      list.hidden = !list.children.length;
      if (editing('wsched-form')) return;
      var was = sel.value;
      while (sel.options.length > 2) sel.remove(2);
      if (ws.networks) (d.ssids || []).forEach(function (s) {
        if (!/^radio[01]_\d$/.test(s.section)) return;
        var o = ce('option', '', label(s.section)); o.value = s.section; sel.appendChild(o);
      });
      sel.value = /^radio/.test(was) && ssidOf(d, was) ? was : (ws.target === 'all' ? 'all' : 'guest');
      showSchedRule();
    }
    if ($('wsched-target')) $('wsched-target').addEventListener('change', showSchedRule);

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
      return /^wpa/.test(n) ? t('ext_rad_title') : String(enc || '');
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
      // A RADIUS server is set by its own form: this one shows it, and saves it as it was
      var kept = $('pssid-enc').querySelector('option[data-kept]');
      if (kept) kept.remove();
      if (!Array.from($('pssid-enc').options).some(function (o) { return o.value === enc; })) {
        kept = ce('option', '', pssidEncLabel(enc)); kept.value = enc; kept.setAttribute('data-kept', '');
        $('pssid-enc').appendChild(kept);
      }
      $('pssid-enc').value = enc;
      $('pssid-max').value = String(cfg.maxassoc || (state.lastData.caps && state.lastData.caps.max_clients) || 64);
      $('pssid-en').checked = !cfg.disabled;
      $('pssid-hid').checked = !!cfg.hidden;
      $('pssid-iso').checked = !!cfg.isolate;
      if ($('pssid-ft')) $('pssid-ft').checked = !!cfg.ieee80211r;
      if ($('pssid-md')) $('pssid-md').value = cfg.mobility_domain || '';
      $('pssid-rekey').value = String(cfg.rekey != null ? cfg.rekey : 86400);
      if (force) $('pssid-key').value = '';
      syncPssidAdvUi();
      renderPssidWpaWarn(d);
    }

    var GUEST_PROFS = {
      standard: { iso: false, block: false, local: false },
      guest: { iso: true, block: true, local: false },
      iot: { iso: true, block: true, local: false },
      local: { iso: false, block: false, local: true }
    };
    var GUEST_DESC = { standard: 'guest_prof_std_d', guest: 'guest_prof_guest_d', iot: 'guest_prof_iot_d', local: 'guest_prof_local_d', custom: 'guest_prof_custom_d' };
    var STEER_PROFS = { gentle: [-80, -62, 10], balanced: [-75, -67, 7], prefer5g: [-72, -72, 5] };
    var STEER_DESC = { gentle: 'steer_prof_gentle_d', balanced: 'steer_prof_bal_d', prefer5g: 'steer_prof_5g_d', custom: 'steer_prof_custom_d' };

    function inferGuestProfile() {
      var iso = !!($('guest-iso') && $('guest-iso').checked);
      var blk = !!($('guest-block-lan') && $('guest-block-lan').checked);
      var loc = !!($('guest-local-only') && $('guest-local-only').checked);
      var hosts = $('guest-allow-hosts') ? $('guest-allow-hosts').value.trim() : '';
      if (!iso && !blk && !loc) return 'standard';
      if (iso && blk && !loc) return (hosts || state.guestProf === 'iot') ? 'iot' : 'guest';
      if (!iso && !blk && loc) return 'local';
      return 'custom';
    }
    function syncGuestProfileUi(fromPreset, autoOpen) {
      if (!$('guest-form')) return;
      var p = state.guestProf || 'guest';
      if (fromPreset) {
        var sel = document.querySelector('input[name="guest-prof"]:checked');
        p = sel ? sel.value : 'guest';
        state.guestProf = p;
        if (GUEST_PROFS[p]) {
          $('guest-iso').checked = GUEST_PROFS[p].iso;
          $('guest-block-lan').checked = GUEST_PROFS[p].block;
          $('guest-local-only').checked = GUEST_PROFS[p].local;
        } else if (p === 'custom' && $('guest-adv')) {
          $('guest-adv').open = true;
        }
      } else {
        p = inferGuestProfile();
        state.guestProf = p;
        var radio = document.querySelector('input[name="guest-prof"][value="' + p + '"]');
        if (radio) radio.checked = true;
      }
      if ($('guest-allow-wrap')) $('guest-allow-wrap').hidden = !($('guest-block-lan').checked || p === 'iot');
      if ($('guest-prof-desc')) $('guest-prof-desc').textContent = t(GUEST_DESC[p] || 'guest_prof_custom_d');
      if (autoOpen && $('guest-adv')) {
        $('guest-adv').open = (Number($('guest-vlan').value) > 0 || p === 'custom');
      }
    }
    function syncPssidAdvUi() {
      if ($('pssid-md-wrap') && $('pssid-ft')) $('pssid-md-wrap').hidden = !$('pssid-ft').checked;
    }
    function updateSteerProfDesc() {
      var sel = document.querySelector('input[name="steer-prof"]:checked');
      var p = sel ? sel.value : 'balanced';
      if ($('steer-prof-desc')) $('steer-prof-desc').textContent = t(STEER_DESC[p] || 'steer_prof_custom_d');
    }
    function syncSteerProfileUi(fromPreset) {
      if (!$('steer-form')) return;
      var p = 'balanced';
      if (fromPreset) {
        var sel = document.querySelector('input[name="steer-prof"]:checked');
        p = sel ? sel.value : 'balanced';
        if (STEER_PROFS[p]) {
          $('steer-l5').value = String(STEER_PROFS[p][0]);
          $('steer-l2').value = String(STEER_PROFS[p][1]);
          $('steer-delta').value = String(STEER_PROFS[p][2]);
        } else if (p === 'custom' && $('steer-adv')) {
          $('steer-adv').open = true;
        }
      } else {
        var l5 = Number($('steer-l5').value), l2 = Number($('steer-l2').value), dl = Number($('steer-delta').value);
        p = 'custom';
        Object.keys(STEER_PROFS).forEach(function (k) {
          var arr = STEER_PROFS[k];
          if (l5 === arr[0] && l2 === arr[1] && dl === arr[2]) p = k;
        });
        var radio = document.querySelector('input[name="steer-prof"][value="' + p + '"]');
        if (radio) radio.checked = true;
      }
      if ($('steer-prof-desc')) $('steer-prof-desc').textContent = t(STEER_DESC[p] || 'steer_prof_custom_d');
    }
    function syncQvlanUi() {
      if (!$('qvlan-en')) return;
      if ($('qvlan-fields')) $('qvlan-fields').hidden = !$('qvlan-en').checked;
      var l0Trunk = !$('qvlan-lan0-mode') || $('qvlan-lan0-mode').value === 'trunk';
      var l1Trunk = !$('qvlan-lan1-mode') || $('qvlan-lan1-mode').value === 'trunk';
      if ($('qvlan-lan0-vid')) $('qvlan-lan0-vid').disabled = l0Trunk;
      if ($('qvlan-lan0-vid-wrap')) $('qvlan-lan0-vid-wrap').hidden = l0Trunk;
      if ($('qvlan-lan1-vid')) $('qvlan-lan1-vid').disabled = l1Trunk;
      if ($('qvlan-lan1-vid-wrap')) $('qvlan-lan1-vid-wrap').hidden = l1Trunk;
    }

    // The guest network of a band as it is: saved as shown, it changes nothing. Its passphrase is never read back: left empty, it stays.
    function hydrateGuestForm(d, force) {
      if (!$('guest-form') || !d || !d.ssids) return;
      if (!force && editing('guest-form')) { syncGuestProfileUi(false, false); return; }
      saved('guest-form');
      state.guestProf = '';
      var sec = net.guest ? secOf(net.from) : net.from === '5g' ? 'radio1_1' : 'radio0_1', cur = ssidOf(d, sec), gi = state.guestIso;
      $('guest-ssid').value = cur ? cur.ssid : '';
      $('guest-key').value = '';
      $('guest-vlan').value = String((cur && d.vlan && d.vlan.enabled && cur.vlanid) || 0);
      $('guest-rekey').value = String(cur && cur.rekey != null ? cur.rekey : 86400);
      $('guest-en').checked = !cur || !cur.disabled;
      $('guest-iso').checked = !cur || !!cur.isolate;
      if (gi) {
        $('guest-block-lan').checked = gi.nets[sec].block;
        $('guest-local-only').checked = gi.nets[sec].local_only;
        $('guest-allow-hosts').value = Array.isArray(gi.allow_hosts) ? gi.allow_hosts.join(',') : '';
      }
      syncGuestProfileUi(false, !!force);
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
      if (cap('acs') || !$('rcfg-ht')) return;   // a driver that chooses its channel itself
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
      $('rcfg-country').value = String(cfg.country || 'FR').toUpperCase();
      $('rcfg-country').readOnly = !cap('country');
    }

    // Speed limits, in Mb/s on the page and kb/s in the plugin
    var RATES = [['rate-down', 'down_kbps'], ['rate-up', 'up_kbps'], ['rate-dev-down', 'dev_down_kbps'], ['rate-dev-up', 'dev_up_kbps']];
    function ratesOf(sec) { var n = state.rates[sec] || {}; return RATES.map(function (r) { return n[r[1]] || 0; }); }
    function readRates() {
      return RATES.reduce(function (o, r) { o[r[1]] = Math.round(Number($(r[0]).value) * 1000); return o; }, {});
    }
    function hydrateRatesForm(force) {
      if (!$('rates-form') || !state.rates) return;   // not read yet: the fields are empty, and the browser refuses to send them
      var box = $('rates-badges');
      clearEl(box);
      netSecs().forEach(function (sec) {
        var n = state.rates[sec];
        if (!n || !ratesOf(sec).some(Boolean)) return;
        box.appendChild(ce('span', 'badge ' + (n.live ? 'badge-ok' : n.on_air ? 'badge-bad' : ''), t(n.live ? 'rates_live' : n.on_air ? 'rates_dead' : 'rates_wait', { net: netName(sec) })));
      });
      if (state.lastData) renderNetCard(state.lastData);
      if (!force && editing('rates-form')) return;
      saved('rates-form');
      ratesOf(secOf(net.from)).forEach(function (v, i) { $(RATES[i][0]).value = String(v / 1000); });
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
      hydrateRatesForm: hydrateRatesForm,
      readRates: readRates,
      hydrateGuestForm: hydrateGuestForm,
      syncGuestProfileUi: syncGuestProfileUi,
      syncPssidAdvUi: syncPssidAdvUi,
      syncSteerProfileUi: syncSteerProfileUi,
      syncQvlanUi: syncQvlanUi,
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
