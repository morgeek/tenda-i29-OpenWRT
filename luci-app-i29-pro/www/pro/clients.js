(function (w) {
  'use strict';

  function init(ctx) {
    var $ = ctx.$, ce = ctx.ce, clearEl = ctx.clearEl, t = ctx.t, state = ctx.state, U = ctx.U;
    var cap = ctx.cap, askConfirm = ctx.askConfirm, callApi = ctx.callApi;
    var fmtClientHost = ctx.fmtClientHost, fmtDur = ctx.fmtDur, getSavedNames = ctx.getSavedNames;
    var openNet = ctx.openNet, lookupVendor = ctx.lookupVendor;
    var refreshAll = ctx.refreshAll, renderClientSpark = ctx.renderClientSpark;
    var saveClientName = ctx.saveClientName, staRate = ctx.staRate, staRetries = ctx.staRetries;
    var staTraffic = ctx.staTraffic, toast = ctx.toast;

    function calcRfHealth(s, nowMs) {
      var r = s.tx_retries || 0, prev = state.prevRetries[s.mac], rate = prev ? (prev.rate || 0) : 0;
      if (prev && nowMs - prev.ts >= 1000) {
        rate = Number((Math.max(0, r - prev.r) * 1000 / (nowMs - prev.ts)).toFixed(1));
        state.prevRetries[s.mac] = { ts: nowMs, r: r, rate: rate };
      } else if (!prev) {
        state.prevRetries[s.mac] = { ts: nowMs, r: r, rate: 0 };
      }
      var res = U.scoreRf(s.signal != null ? s.signal : -99, s.snr_db || 0, rate, s.tx_failed || 0);
      return { score: res.score, retryRate: rate, cls: res.cls };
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
        var sigWrap = ce('span', 'sig-cell');
        var sigLvl = sig >= -58 ? 3 : (sig >= -72 ? 2 : 1);
        var sigCol = sigLvl === 3 ? 'sig-good' : (sigLvl === 2 ? 'sig-warn' : 'sig-bad');
        var sbSvg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        sbSvg.setAttribute('class', 'sig-bars ' + sigCol);
        sbSvg.setAttribute('width', '14'); sbSvg.setAttribute('height', '12'); sbSvg.setAttribute('viewBox', '0 0 14 12');
        sbSvg.setAttribute('aria-hidden', 'true');
        [4, 8, 12].forEach(function (h, i) {
          var rc = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
          rc.setAttribute('x', String(i * 5)); rc.setAttribute('y', String(12 - h));
          rc.setAttribute('width', '3'); rc.setAttribute('height', String(h)); rc.setAttribute('rx', '1');
          if (i < sigLvl) rc.setAttribute('class', 'is-lit');
          sbSvg.appendChild(rc);
        });
        sigWrap.appendChild(sbSvg);
        sigWrap.appendChild(ce('span', 'badge ' + sigCls, sig + ' dBm'));
        tdSig.appendChild(sigWrap);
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

    // Seven days of a device, when it came and why it left (i29prod, since its last start)
    function renderStory(mac) {
      var box = $('cd-story');
      if (!box) return;
      box.dataset.mac = mac; box.hidden = true; clearEl(box);
      ctx.ubusRpc(state.sid, 'i29prod', 'getStory', { mac: mac }).then(function (a) {
        var r = a.data;
        if (box.dataset.mac !== mac || !r.known) return;
        clearEl(box);
        box.hidden = false;
        box.appendChild(ce('div', 'detail-lbl', t('story_t')));
        (r.days || []).forEach(function (d) {
          var day = String(d.day), row = ce('div', 'story-day');
          row.appendChild(ce('b', '', new Date(Number(day.slice(0, 4)), Number(day.slice(4, 6)) - 1, Number(day.slice(6))).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })));
          row.appendChild(ce('span', '', t('story_line', { dur: fmtDur(d.sec), g: d.sec ? Math.round(d.sec_5g * 100 / d.sec) : 0 }) +
            (d.signal_avg != null ? ', ' + t('story_line_sig', { avg: d.signal_avg, min: d.signal_min }) : '') + (d.drops ? ', ' + t('story_line_drops', { n: d.drops }) : '')));
          box.appendChild(row);
        });
        box.appendChild(ce('div', 'detail-lbl mt-8', t('story_ev_t')));
        (r.events || []).slice(0, 8).forEach(function (e) {
          box.appendChild(ce('div', 'muted', new Date(e.ts * 1000).toLocaleString(undefined, { weekday: 'short', hour: '2-digit', minute: '2-digit' }) + ' • ' + t('story_' + e.what) +
            (e.why ? ': ' + t('story_why_' + e.why) : '') + ' • ' + e.band + (e.signal ? ' • ' + e.signal + ' dBm' : '')));
        });
      }).catch(function () { /* an i29prod that does not know it yet */ });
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
        var nm = /^wlan([02])\.(\d)$/.exec(s.ifname || '') || [0, '0', 1];   // wlan0.1 = radio0_0 ... wlan2.4 = radio1_3
        var sec = (nm[1] === '2' ? 'radio1_' : 'radio0_') + (nm[2] - 1);
        openNet(sec, 'mac');
        var ta = $('macf-macs'), mac = s.mac.toLowerCase();
        var macs = ta.value.toLowerCase().split(/[\s,;]+/).filter(function (m) { return m && m !== mac; });
        // On a list of the devices that may connect, a blocked one is no longer listed. Turned into a list of the blocked ones,
        // it would have shut out all the others
        if ($('macf-mode').value !== 'allow') { $('macf-mode').value = 'deny'; macs.push(mac); }
        ta.value = macs.join('\n');
        $('macf-form').dataset.edited = '1';   // not saved yet: the refresh leaves it
        var wb = document.querySelector('.nav-btn[data-tab="wifi"]'); if (wb) wb.click();
        $('wsub-tab-ssids').click();
        $('macf-form').scrollIntoView({ behavior: 'smooth', block: 'center' });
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
      renderStory(s.mac);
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

    return { calcRfHealth: calcRfHealth, renderClients: renderClients, openClientDetail: openClientDetail };
  }

  w.I29_CLIENTS = { init: init };
})(window);
