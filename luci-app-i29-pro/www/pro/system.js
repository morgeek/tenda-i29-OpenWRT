(function (w) {
  'use strict';

  function init(ctx) {
    var $ = ctx.$, ce = ctx.ce, clearEl = ctx.clearEl, t = ctx.t, state = ctx.state;
    var callApi = ctx.callApi, ubusRpc = ctx.ubusRpc, toast = ctx.toast, refreshAll = ctx.refreshAll;
    var fmtBytes = ctx.fmtBytes, fmtDur = ctx.fmtDur;
    var loadHardwareOverview = ctx.loadHardwareOverview, renderOverview = ctx.renderOverview;

    // What the image keeps closed until its trial on a real i29: a line of /etc/i29pro_trials.conf
    var TRIALS = ['csa', 'networks', 'modes', 'rts', 'night_channel', 'radar', 'uapsd', 'beamforming', 'address_first', 'snmp', 'fleet', 'acme', 'client'];
    function renderTrials() {
      var card = $('trials-card'), box = $('trials-list'), has = (state.lastData && state.lastData.caps && state.lastData.caps.trials) || {};
      var mine = TRIALS.filter(function (n) { return has[n]; }), key = JSON.stringify([mine.map(function (n) { return has[n]; }), t('trials_title')]);
      card.hidden = !mine.length;
      if (box.dataset.key === key) return;   // somebody may be on one of its buttons
      box.dataset.key = key;
      clearEl(box);
      mine.forEach(function (n) {
        var on = has[n] === 'on', row = ce('div', 'trial-row'), text = ce('div', 'trial-text'), b = ce('button', 'btn btn-sm' + (on ? '' : ' btn-primary'), t(on ? 'trials_close' : 'trials_open'));
        var name = ce('strong', '', t('trial_' + n));
        name.id = 'trial-' + n;
        text.appendChild(name);
        text.appendChild(ce('span', 'badge ' + (on ? 'badge-ok' : has[n] === 'restart' ? 'badge-warn' : ''), t(has[n] === 'restart' ? 'trials_restart' : on ? 'trials_on' : 'trials_off')));
        text.appendChild(ce('div', 'muted', t('trial_' + n + '_d')));
        b.type = 'button'; b.dataset.trial = n; b.setAttribute('aria-describedby', name.id);
        b.disabled = has[n] === 'restart';
        b.addEventListener('click', function () {
          b.disabled = true;
          callApi('setTrial', { name: n, on: !on }).then(function (r) {
            toast(r.ok ? t('trials_ok', { name: t('trial_' + n), st: t(r.state === 'restart' ? 'trials_restart' : r.state === 'on' ? 'trials_on' : 'trials_off') }) : (r.error || t('failed')), !r.ok);
            b.disabled = false;
            if (r.ok) refreshAll(true);
          }).catch(function () { b.disabled = false; });
        });
        row.appendChild(text); row.appendChild(b);
        box.appendChild(row);
      });
    }

    function renderProcesses() {
      var q = $('proc-filter').value.trim().toLowerCase(), tb = $('proc-tbody'); clearEl(tb);
      var list = state.procs.filter(function (p) { return !q || p.cmd.toLowerCase().indexOf(q) !== -1 || String(p.pid) === q; });
      list.forEach(function (p) {
        var tr = ce('tr');
        [[t('th_pid'), p.pid, false], [t('th_state'), p.state, false], [t('th_rss'), p.vm_rss_kb, false], [t('th_vsz'), p.vm_size_kb, false], [t('th_cmd'), p.cmd, true]].forEach(function (v) {
          var td = ce('td', v[2] ? 'mono' : '', String(v[1])); td.dataset.label = v[0]; tr.appendChild(td);
        });
        tb.appendChild(tr);
      });
    }

    function renderLogsFiltered() {
      var q = $('log-filter').value.trim().toLowerCase();
      var out = state.logs.filter(function (l) {
        return !q || l.toLowerCase().indexOf(q) !== -1;
      });
      $('log-out').textContent = out.length ? out.join('\n') : t('no_log_lines');
    }

    function loadProcessesTab() {
      callApi('getProcesses').then(function (r) {
        $('proc-total').textContent = String(r.total || 0);
        state.procs = r.list || []; renderProcesses();
      }).catch(function () {});
      loadLogs();
    }

    function loadLogs() {
      var method = $('log-src').value === 'dmesg' ? 'getDmesg' : 'getLogs';
      callApi(method, { lines: Number($('log-lines').value) }).then(function (r) {
        state.logs = r.lines || []; renderLogsFiltered();
      }).catch(function () {});
    }

    function renderServicesTable() {
      var q = $('svc-filter').value.trim().toLowerCase(), tb = $('svc-tbody'); clearEl(tb);
      state.services.filter(function (s) { return !q || s.name.toLowerCase().indexOf(q) !== -1; }).forEach(function (s) {
        var tr = ce('tr');
        var tdN = ce('td', 'mono', s.name); tdN.dataset.label = t('th_service');
        var tdE = ce('td'); tdE.dataset.label = t('th_startup');
        tdE.appendChild(ce('span', 'badge ' + (s.enabled ? 'badge-neutral' : ''), t(s.enabled ? 'enabled' : 'disabled')));
        var tdR = ce('td'); tdR.dataset.label = t('th_state');
        tdR.appendChild(ce('span', 'badge ' + (s.running ? 'badge-ok' : ''), t(s.running ? 'running_state' : (s.oneshot ? 'oneshot_state' : 'stopped_state'))));
        var tdA = ce('td'); tdA.dataset.label = t('th_actions');
        var rw = ce('div', 'row-gap');
        var actBtn = function (lbl, act, cls) {
          var b = ce('button', 'btn btn-sm ' + (cls || ''), lbl); b.type = 'button';
          b.addEventListener('click', function () {
            callApi('serviceAction', { name: s.name, action: act }).then(function (r) {
              toast(r.ok ? (s.name + ': ' + act + ' OK') : (r.error || t('failed')), !r.ok);
              loadSystemTab();
            });
          });
          return b;
        };
        rw.appendChild(actBtn(t('btn_restart'), 'restart'));
        if (s.protected) {
          rw.appendChild(ce('span', 'badge badge-warn', t('protected')));
        } else {
          rw.appendChild(actBtn(t(s.running ? 'btn_stop' : 'btn_start'), s.running ? 'stop' : 'start'));
          rw.appendChild(actBtn(t(s.enabled ? 'btn_disable' : 'btn_enable'), s.enabled ? 'disable' : 'enable'));
        }
        tdA.appendChild(rw);
        [tdN, tdE, tdR, tdA].forEach(function (c) { tr.appendChild(c); });
        tb.appendChild(tr);
      });
    }

    // The time zone of this computer as the router writes it (POSIX, "CET-1CEST,M3.5.0,M10.5.0/3"). Null when no rule
    // of this form gives the changes of this year and of the next three.
    function computerTz() {
      var year = new Date().getFullYear(), HALF = 1800000;
      var offset = function (at) { return -new Date(at).getTimezoneOffset(); };
      var pad = function (n) { return (n < 10 ? '0' : '') + n; };
      var hm = function (min) { var a = Math.abs(min), m = a % 60; return (min < 0 ? '-' : '') + Math.floor(a / 60) + (m ? ':' + pad(m) : ''); };
      var name = function (at) {
        var p = new Intl.DateTimeFormat('en-GB', { timeZoneName: 'short' }).formatToParts(new Date(at)).filter(function (x) { return x.type === 'timeZoneName'; })[0];
        var o = offset(at), a = Math.abs(o);
        if (p && /^[A-Z]{3,5}$/.test(p.value)) return p.value;
        return '<' + (o < 0 ? '-' : '+') + pad(Math.floor(a / 60)) + (a % 60 ? pad(a % 60) : '') + '>';
      };
      // [{ at, from, to }]: the changes of one year, to the half hour
      var changes = function (y) {
        var out = [], end = Date.UTC(y + 1, 0, 1), prev = offset(Date.UTC(y, 0, 1));
        for (var at = Date.UTC(y, 0, 1); at < end; at += HALF) {
          var now = offset(at);
          if (now !== prev) { out.push({ at: at, from: prev, to: now }); prev = now; }
        }
        return out;
      };
      // Month, day of the week, minute of the day (by the clock before the change) and the weeks of the month it may be: 5 is the last
      var rule = function (c) {
        var d = new Date(c.at + c.from * 60000), day = d.getUTCDate(), w = Math.ceil(day / 7);
        var last = day + 7 > new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0)).getUTCDate();
        return { key: [d.getUTCMonth() + 1, d.getUTCDay(), d.getUTCHours() * 60 + d.getUTCMinutes()].join(), weeks: last ? (w < 5 ? [5, w] : [5]) : [w] };
      };
      var now = Date.now(), years = [0, 1, 2, 3].map(function (i) { return changes(year + i); });
      if (years.every(function (c) { return !c.length; })) return name(now) + hm(-offset(now));
      if (!years.every(function (c) { return c.length === 2 && c[0].from === c[1].to && c[0].to === c[1].from; })) return null;
      var up = years.map(function (c) { return c[0].to > c[0].from ? c[0] : c[1]; }), down = years.map(function (c) { return c[0].to > c[0].from ? c[1] : c[0]; });
      var text = function (list) {
        var r = list.map(rule), weeks = r[0].weeks.filter(function (w) { return r.every(function (x) { return x.weeks.indexOf(w) >= 0; }); });
        if (!weeks.length || r.some(function (x) { return x.key !== r[0].key; })) return null;
        var k = r[0].key.split(',');
        return ',M' + k[0] + '.' + weeks[0] + '.' + k[1] + (Number(k[2]) === 120 ? '' : '/' + hm(Number(k[2])));
      };
      var a = text(up), b = text(down), std = up[0].from, dst = up[0].to;
      if (!a || !b) return null;
      return name(down[0].at + 86400000) + hm(-std) + name(up[0].at + 86400000) + (dst === std + 60 ? '' : hm(-dst)) + a + b;
    }

    // The schedules and the logs follow the clock of the router: say it when its time zone is not the one of this computer
    function renderClockHint(z) {
      var m = /^([+-])(\d\d)(\d\d)$/.exec(z || ''), now = new Date();
      var router = m ? (m[1] === '-' ? -1 : 1) * (Number(m[2]) * 60 + Number(m[3])) : null;
      var differs = router !== null && router !== -now.getTimezoneOffset();
      var hhmm = function (d) { return d.toISOString().slice(11, 16); };
      document.querySelectorAll('.tz-hint').forEach(function (el) {
        el.hidden = !differs;
        if (differs) el.querySelector('span').textContent = t('tz_differs', { r: hhmm(new Date(now.getTime() + router * 60000)), c: hhmm(new Date(now.getTime() - now.getTimezoneOffset() * 60000)) });
      });
    }

    var TZ_PRESETS = [
      'CET-1CEST,M3.5.0,M10.5.0/3',
      'GMT0BST,M3.5.0/1,M10.5.0',
      'EET-2EEST,M3.5.0/3,M10.5.0/4',
      'UTC0',
      'EST5EDT,M3.2.0,M11.1.0',
      'PST8PDT,M3.2.0,M11.1.0',
      'JST-9'
    ];
    function syncTzPresetUi(fromSelect) {
      var sel = $('sys-tz-preset'), wrap = $('sys-tz-wrap'), inp = $('sys-tz');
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
        var val = (inp.value || '').trim();
        var hit = TZ_PRESETS.indexOf(val) !== -1;
        sel.value = hit ? val : 'custom';
        wrap.hidden = hit;
      }
    }

    function renderSystemData(r) {
      state.systemData = r;
      var sm = $('sys-meta'); clearEl(sm);
      sm.appendChild(ce('span', 'badge', t('lbl_host') + ' ' + r.hostname));
      sm.appendChild(ce('span', 'badge', 'TZ: ' + r.timezone));
      sm.appendChild(ce('span', 'badge', t('lbl_log') + ' ' + r.log_size_kb + ' KiB'));
      sm.appendChild(ce('span', 'badge', 'NTP: ' + r.ntp_servers));

      var sec = (state.lastData && state.lastData.security) || {}, tb = $('tune-badges'); clearEl(tb);
      [
        ['tune_rps', sec.rps_enabled],
        ['tune_ecdsa', sec.tls_key_type === 'ec'],
        ['tune_sysctl', sec.sysctl_hardened]
      ].forEach(function (it) {
        tb.appendChild(ce('span', 'badge ' + (it[1] ? 'badge-ok' : 'badge-warn'), t(it[0]) + ': ' + (it[1] ? 'ON' : 'OFF')));
      });

      if (document.activeElement !== $('cron-edit')) $('cron-edit').value = (r.cron || []).join('\n');
      if (document.activeElement !== $('sys-host') && document.activeElement !== $('sys-tz') && document.activeElement !== $('sys-tz-preset') && document.activeElement !== $('sys-logsz')) {
        $('sys-host').value = r.hostname || 'i29';
        $('sys-tz').value = r.timezone || 'UTC';
        $('sys-logsz').value = String(r.log_size_kb || 128);
        syncTzPresetUi(false);
      }
      if ($('sys-logip') && document.activeElement !== $('sys-logip')) $('sys-logip').value = r.log_ip || '';
      if ($('sys-logport') && document.activeElement !== $('sys-logport')) $('sys-logport').value = String(r.log_port || 514);
      if ($('sys-logproto') && document.activeElement !== $('sys-logproto')) $('sys-logproto').value = r.log_proto || 'udp';
      if ($('sys-ntp-en') && document.activeElement !== $('sys-ntp-en')) $('sys-ntp-en').checked = r.ntp_enabled !== false;
      if ($('sys-ntp-srv') && document.activeElement !== $('sys-ntp-srv')) $('sys-ntp-srv').value = (r.ntp_servers && r.ntp_servers !== '-') ? r.ntp_servers : '';
      state.services = r.services || [];
      renderServicesTable();
      $('wh-hint').textContent = r.webhook_url_set ? t('wh_active', { preview: r.webhook_preview }) : t('wh_off');
      renderNasBackup(r.nas_backup);
    }

    // The Backup sub-panel sits in the Security tab: its webhook and NAS lines come from getSystemOverview.
    function loadBackupCards() {
      callApi('getSystemOverview').then(function (r) {
        if (!r) return;
        $('wh-hint').textContent = r.webhook_url_set ? t('wh_active', { preview: r.webhook_preview }) : t('wh_off');
        renderNasBackup(r.nas_backup);
      }).catch(function () {});
    }

    function renderNasBackup(nb) {
      var h = $('nas-hint'); if (!h || !nb) return;
      if (!nb.exporter) { h.textContent = t('nas_no_tool'); return; }
      if (!nb.enabled) { h.textContent = t('nas_st_off'); return; }
      var last = nb.last_pull > 0 ? new Date(nb.last_pull * 1000).toLocaleString() : t('nas_never');
      h.textContent = t('nas_st_on', { key: nb.key_type + ' ...' + nb.key_tail, last: last });
    }

    function renderDaemonStats() {
      var db = $('daemon-badges'), dm = $('daemon-meta');
      if (!db || !dm) return;
      clearEl(db);
      var s = state.daemonStats;
      if (!s) {
        db.appendChild(ce('span', 'badge badge-warn', t('daemon_unavail')));
        dm.textContent = '-';
        return;
      }
      var intervalSec = ((s.fast_interval_ms || 2500) / 1000).toFixed(1);
      db.appendChild(ce('span', 'badge badge-neutral', 'v' + (s.version || '?') + ' • ' + (s.rss_kb || 0) + ' KiB'));
      db.appendChild(ce('span', 'badge ' + (s.idle_mode ? '' : 'badge-neutral'), t(s.idle_mode ? 'daemon_mode_idle' : 'daemon_mode_active', { s: intervalSec })));
      db.appendChild(ce('span', 'badge', t('daemon_ring', { n: s.hist_count || 0, cap: s.hist_capacity || 2880 })));
      db.appendChild(ce('span', 'badge', t('daemon_lat', { avg: s.avg_fast_ms != null ? s.avg_fast_ms : '-', last: s.last_fast_ms != null ? Number(s.last_fast_ms).toFixed(1) : '-' })));
      db.appendChild(ce('span', 'badge', t('daemon_prom', { w: s.prom_writes || 0, age: s.prom_age_sec != null ? s.prom_age_sec : 0 })));
      if (s.nl80211_zero_fork != null) {
        db.appendChild(ce('span', 'badge ' + (s.nl80211_zero_fork ? 'badge-neutral' : 'badge-warn'),
          s.nl80211_zero_fork ? t('daemon_nl_on') : t('daemon_nl_fb', { n: s.fast_forks || 2 })));
      }
      if (s.caps) {
        ['eip97'].forEach(function (k) {
          if (s.caps[k]) db.appendChild(ce('span', 'badge badge-neutral', k.toUpperCase()));
        });
      }
      dm.textContent = t('daemon_meta_line', {
        up: fmtDur(s.uptime_sec || 0),
        ft: s.fast_ticks || 0,
        mt: s.med_ticks || 0,
        st: s.slow_ticks || 0,
        rf: s.rpc_get_fast || 0,
        rh: s.rpc_get_history || 0,
        rs: s.rpc_get_stats || 0
      });
    }

    function loadDaemonStats() {
      if (!state.sid) return;
      ubusRpc(state.sid, 'i29prod', 'getStats').then(function (res) {
        state.daemonStats = res && res.data ? res.data : null;
        renderDaemonStats();
        if (state.lastData) renderOverview(state.lastData);
      }).catch(function () {
        state.daemonStats = null;
        renderDaemonStats();
      });
    }

    function loadPacketData() {
      var tb = $('pkt-data-body');
      if (!tb) return;
      callApi('getPacketData').then(function (r) {
        if (!r || !r.ok || !Array.isArray(r.interfaces)) return;
        clearEl(tb);
        r.interfaces.forEach(function (row) {
          var tr = document.createElement('tr');
          [row.iface, String(row.rx_packets || 0), String(row.tx_packets || 0), fmtBytes(row.rx_bytes || 0), fmtBytes(row.tx_bytes || 0),
            String((row.rx_errors || 0) + (row.tx_errors || 0)), String((row.rx_dropped || 0) + (row.tx_dropped || 0))].forEach(function (val) {
            tr.appendChild(ce('td', 'mono', val));
          });
          tb.appendChild(tr);
        });
      }).catch(function () {});
    }

    function loadSystemTab() {
      callApi('getSystemOverview').then(renderSystemData).catch(function () {});
      loadHardwareOverview();
      loadDaemonStats();
      loadPacketData();
    }

    return {
      renderProcesses: renderProcesses,
      renderLogsFiltered: renderLogsFiltered,
      loadProcessesTab: loadProcessesTab,
      loadLogs: loadLogs,
      renderServicesTable: renderServicesTable,
      computerTz: computerTz,
      renderClockHint: renderClockHint,
      renderSystemData: renderSystemData,
      syncTzPresetUi: syncTzPresetUi,
      renderTrials: renderTrials,
      loadBackupCards: loadBackupCards,
      renderNasBackup: renderNasBackup,
      renderDaemonStats: renderDaemonStats,
      loadDaemonStats: loadDaemonStats,
      loadPacketData: loadPacketData,
      loadSystemTab: loadSystemTab
    };
  }

  w.I29_SYSTEM = { init: init };
})(window);
