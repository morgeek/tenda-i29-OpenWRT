(function (w) {
  'use strict';

  function init(ctx) {
    var $ = ctx.$, ce = ctx.ce, clearEl = ctx.clearEl, t = ctx.t, state = ctx.state;
    var cap = ctx.cap, socketText = ctx.socketText, fmtLinkSpeed = ctx.fmtLinkSpeed;
    var fmtDur = ctx.fmtDur, fmtRate = ctx.fmtRate, fmtBytes = ctx.fmtBytes;
    var fmtClientHost = ctx.fmtClientHost, getSavedNames = ctx.getSavedNames;
    var drawSpark = ctx.drawSpark, renderClients = ctx.renderClients;
    var renderTopologySvg = ctx.renderTopologySvg, toast = ctx.toast;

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
      if (sys.commit) { $('fw-commit').textContent = t('fw_commit', { c: sys.commit.slice(0, 7) }); $('fw-commit').hidden = false; }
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

    return {
      renderLink: renderLink,
      renderOverview: renderOverview,
      renderTalkers: renderTalkers,
      renderLiveEvents: renderLiveEvents,
      exportTelemetryCsv: exportTelemetryCsv
    };
  }

  w.I29_OVERVIEW = { init: init };
})(window);
