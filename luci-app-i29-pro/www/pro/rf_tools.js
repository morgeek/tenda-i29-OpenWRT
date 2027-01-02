(function (w) {
  'use strict';

  function init(ctx) {
    var $ = ctx.$, ce = ctx.ce, clearEl = ctx.clearEl, t = ctx.t, state = ctx.state;
    var csaPossible = ctx.csaPossible, askConfirm = ctx.askConfirm;
    var callApi = ctx.callApi, toast = ctx.toast, refreshAll = ctx.refreshAll;
    var loadRadioAdvanced = ctx.loadRadioAdvanced, fmtBytes = ctx.fmtBytes;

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
        var sc = 0;
        if (band === '24g') {
          (r.channels || []).forEach(function (c) {
            var d = Math.abs((c.channel || 0) - ch);
            if (c.channel > 0 && d < 4) {
              var w = (d === 0) ? 1.0 : (d <= 2 ? 0.75 : 0.35);
              sc += w * ((c.count || 0) * 100 + Math.max(0, (c.max_signal || -100) + 100));
            }
          });
        } else {
          var info = chMap[ch];
          if (info) sc += (info.count || 0) * 100 + Math.max(0, (info.max_signal || -100) + 100);
        }
        var sv = survMap[ch];
        if (sv && sv.busy_pct !== undefined) sc += Number(sv.busy_pct) * 3;
        if (sc < bestScore) { bestScore = sc; bestCh = ch; }
      });
      chWrap.appendChild(ce('span', 'badge badge-ok', t('rf_rec_ch', { ch: bestCh })));
      var bestSv = survMap[bestCh], nbTotal = (r.channels || []).reduce(function (a, c) { return a + (c.count || 0); }, 0);
      var recBw = (band === '5g')
        ? ((bestSv && Number(bestSv.busy_pct) <= 15 && nbTotal <= 2) ? 'HE80 / HE160' : 'HE80')
        : ((nbTotal === 0 && survBand && survBand.length >= 3 && bestSv && bestSv.busy_pct !== undefined && Number(bestSv.busy_pct) <= 10) ? 'HE40' : 'HE20');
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
      if (curRadio && Number(curRadio.channel) !== bestCh) {
        var bOpt = ce('button', 'btn btn-sm btn-primary', t('rf_use_ch', { ch: bestCh }));
        bOpt.id = 'rf-use-ch-btn'; bOpt.type = 'button';
        bOpt.addEventListener('click', function () {
          // The form of the radio does it, with its present width, and asks first
          $('rcfg-band').value = band;
          $('rcfg-band').dispatchEvent(new Event('change'));
          $('rcfg-ch').value = String(bestCh);
          $('radio-cfg-form').dispatchEvent(new Event('submit', { cancelable: true }));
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
        var tot = r.total_bytes || 0;
        var cats = r.categories || [];
        if (cats.length) {
          var listEl = ce('div', 'traffic-bars');
          var catCls = function (nm) {
            if (nm === 'HTTPS/QUIC') return 'tf-https';
            if (nm === 'MQTT/IoT') return 'tf-iot';
            if (nm === 'DNS') return 'tf-dns';
            if (nm === 'VPN') return 'tf-vpn';
            if (nm === 'HTTP') return 'tf-http';
            return 'tf-other';
          };
          cats.forEach(function (c) {
            var b = c.bytes || 0;
            var pct = tot > 0 ? Math.max(2, Math.round((b * 100) / tot)) : 0;
            var row = ce('div', 'traffic-row');
            row.appendChild(ce('span', 'traffic-name', c.name));
            var trk = ce('div', 'traffic-track');
            var fill = ce('i', 'traffic-fill ' + catCls(c.name));
            fill.style.width = pct + '%';
            trk.appendChild(fill);
            row.appendChild(trk);
            row.appendChild(ce('span', 'traffic-meta', fmtBytes(b) + ' · ' + (c.flows || 0)));
            listEl.appendChild(row);
          });
          box.appendChild(listEl);
        }
      }).catch(function () {});
    }

    function loadAutoChannel() {
      if (!$('rf-autochannel-chk')) return;
      callApi('getAutoChannel').then(function (r) {
        if (r && r.ok) $('rf-autochannel-chk').checked = !!r.enabled;
      }).catch(function () {});
    }

    if ($('traffic-refresh-btn')) $('traffic-refresh-btn').addEventListener('click', loadTrafficSummary);
    if ($('rf-autochannel-chk')) {
      $('rf-autochannel-chk').addEventListener('change', function () {
        var chk = $('rf-autochannel-chk'), en = chk.checked;
        chk.disabled = true;
        callApi('setAutoChannel', { enabled: en }).then(function (r) {
          toast((r && r.ok) ? t('toast_sys_ok') : (r && r.error || t('failed')), !(r && r.ok));
        }).catch(function () { chk.checked = !en; toast(t('failed'), true); }).finally(function () { chk.disabled = false; });
      });
    }
    if ($('rf-24-btn')) $('rf-24-btn').addEventListener('click', function () { runRfScan('24g'); });
    if ($('rf-5-btn')) $('rf-5-btn').addEventListener('click', function () { runRfScan('5g'); });

    return {
      renderRfScanResult: renderRfScanResult,
      runRfScan: runRfScan,
      loadTrafficSummary: loadTrafficSummary,
      loadAutoChannel: loadAutoChannel
    };
  }

  w.I29_RF_TOOLS = { init: init };
})(window);
