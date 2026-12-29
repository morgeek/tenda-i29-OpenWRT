(function (w) {
  'use strict';

  function init(ctx) {
    var $ = ctx.$, ce = ctx.ce, clearEl = ctx.clearEl, t = ctx.t;
    var cap = ctx.cap, callApi = ctx.callApi, toast = ctx.toast;
    var askConfirm = ctx.askConfirm, refreshAll = ctx.refreshAll;

    function loadConfigDiff() {
      var btn = $('cfg-diff-btn'), badges = $('cfg-diff-badges'), out = $('cfg-diff-out');
      if (!badges || !out) return;
      if (btn) btn.disabled = true;
      callApi('getConfigDiff', {}).then(function (r) {
        clearEl(badges);
        var files = (r && r.files) || [], total = 0, blocks = [];
        files.forEach(function (f) {
          total += (f.added || 0) + (f.removed || 0);
          if (f.lines && f.lines.length) {
            blocks.push('=== ' + f.file + ' (vs ' + f.baseline + ') ===\n' + f.lines.join('\n'));
          }
        });
        badges.appendChild(ce('span', 'badge ' + (total > 0 ? 'badge-ok' : ''), t('diff_count_lbl', { n: total })));
        if (r && r.has_custom_baseline) badges.appendChild(ce('span', 'badge badge-ok', t('diff_custom_badge')));
        files.forEach(function (f) {
          var name = String(f.file || '').replace('/etc/config/', '');
          badges.appendChild(ce('span', 'badge', name + ' (+' + (f.added || 0) + '/-' + (f.removed || 0) + ')'));
        });
        out.textContent = blocks.length ? blocks.join('\n\n') : t('diff_clean');
        out.hidden = false;
      }).catch(function () { toast(t('failed'), true); }).finally(function () { if (btn) btn.disabled = false; });
    }

    function loadAuditLog() {
      var tb = $('audit-tbody'); if (!tb) return;
      callApi('getAuditLog', {}).then(function (r) {
        clearEl(tb);
        var rows = (r && r.entries) || [];
        if (!rows.length) {
          var tr0 = ce('tr'), td0 = ce('td', 'muted', t('audit_none')); td0.colSpan = 3; tr0.appendChild(td0); tb.appendChild(tr0);
          return;
        }
        rows.slice(0, 25).forEach(function (e) {
          var tr = ce('tr');
          var ts = e.ts ? new Date(e.ts * 1000).toLocaleString() : '-';
          [[t('th_time'), ts, true], [t('th_action'), e.action || '-', true], [t('th_detail'), e.detail || '-', false]].forEach(function (v) {
            var td = ce('td', v[2] ? 'mono' : '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
          });
          tb.appendChild(tr);
        });
      }).catch(function () {});
    }

    function loadTotpUi() {
      var b = $('totp-state-badge'); if (!b) return;
      callApi('getTotpStatus', {}).then(function (r) {
        var en = !!(r && r.enabled), broken = !!(r && r.broken);
        b.textContent = t(broken ? 'totp_broken' : (en ? 'enabled' : 'disabled'));
        b.className = 'badge ' + (broken ? 'badge-bad' : (en ? 'badge-ok' : ''));
        b.title = broken ? t('err_totp_broken') : '';
        if ($('totp-setup-btn')) $('totp-setup-btn').hidden = en;
        if ($('totp-disable-form')) $('totp-disable-form').hidden = !en || broken;
        if (en && $('totp-enroll-box')) $('totp-enroll-box').hidden = true;
      }).catch(function () {});
    }

    function renderSecurity(d) {
      var sec = d.security, hl = d.health || {};
      if (sec) {
        var sc = $('sec-cards'); clearEl(sc);
        var tlsLabel = (sec.tls_key_type === 'ec') ? 'ECDSA P-256' : 'RSA-2048';
        var sshCnt = (sec.ssh_keys && sec.ssh_keys.length) || 0;
        [
          [t('sec_tls'), sec.https_enabled ? tlsLabel : t('off'), sec.https_enabled && sec.tls_key_type === 'ec'],
          [t('ssh_keys_title'), String(sshCnt), sshCnt > 0],
          [t('sec_ratelimit'), sec.ratelimit_active ? t('active') : t('inactive'), sec.ratelimit_active],
          [t('sec_metrics'), sec.metrics_token_active ? t('prot_val') : t('tok_locked'), sec.metrics_token_active]
        ].forEach(function (it) {
          var card = ce('article', 'card kpi');
          card.appendChild(ce('div', 'kpi-lbl', it[0]));
          card.appendChild(ce('div', 'kpi-val', it[1]));
          if (!it[2]) card.appendChild(ce('span', 'badge badge-warn', t('check')));
          sc.appendChild(card);
        });

        var kl = $('ssh-keys-list'); clearEl(kl);
        if (!sshCnt) {
          kl.appendChild(ce('div', 'muted', t('no_ssh_keys')));
        } else {
          (sec.ssh_keys || []).forEach(function (k, idx) {
            var row = ce('div', 'port-item');
            row.appendChild(ce('span', 'mono', k.type + ' (' + k.comment + ')'));
            var rm = ce('button', 'btn btn-sm btn-danger', t('remove')); rm.type = 'button';
            rm.addEventListener('click', function () {
              askConfirm(t('dlg_rm_ssh_t'), t('dlg_rm_ssh_b', { idx: idx + 1, comment: k.comment }), t('remove'))
                .then(function (yes) {
                  if (!yes) return;
                  callApi('manageSshKey', { action: 'remove', index: idx + 1 }).then(function (r) {
                    toast(r.ok ? t('toast_ssh_rm') : (r.error || t('failed')), !r.ok);
                    refreshAll(true);
                  });
                });
            });
            row.appendChild(rm);
            kl.appendChild(row);
          });
        }

        $('tok-hint').textContent = t(sec.metrics_token_active ? 'tok_prot' : 'tok_locked');
        if ($('https-redir-en') && document.activeElement !== $('https-redir-en')) {
          $('https-redir-en').checked = (sec.redirect_https !== false);
        }

        if ($('tls-cert-info')) {
          var tci = sec.tls_cert;
          if (tci && tci.ok) {
            var tlsInfo = t('tls_info_line', {
              sub: tci.subject || '-',
              iss: tci.self_signed ? t('tls_info_self') : (tci.issuer || t('tls_info_trusted')),
              days: tci.days_left != null ? tci.days_left : '?',
              date: tci.not_after || '-'
            });
            if (tci.spki_sha256) tlsInfo += '\n' + t('tls_info_spki') + tci.spki_sha256;
            $('tls-cert-info').textContent = tlsInfo;
            $('tls-cert-info').style.whiteSpace = 'pre-wrap';
          } else {
            $('tls-cert-info').textContent = sec.https_enabled ? tlsLabel : t('off');
          }
        }

        if (sec.acme && $('acme-form')) {
          var ac = sec.acme, asl = $('acme-status-line');
          if (asl) {
            clearEl(asl);
            asl.appendChild(ce('span', 'badge ' + (ac.binary_present ? 'badge-ok' : 'badge-warn'), t(ac.binary_present ? 'acme_bin_ok' : 'acme_bin_missing')));
            asl.appendChild(ce('span', 'badge ' + (ac.running ? 'badge-warn' : 'badge-muted'), t(ac.running ? 'acme_running' : 'acme_idle')));
            if (ac.status && ac.status.message) {
              asl.appendChild(ce('span', 'badge ' + (ac.status.ok === false ? 'badge-bad' : 'badge-muted'), String(ac.status.stage || '') + ': ' + String(ac.status.message)));
            }
          }
          var acEditing = $('acme-form').contains(document.activeElement);
          if (!acEditing) {
            if ($('acme-en')) $('acme-en').checked = !!ac.enabled;
            if ($('acme-staging')) $('acme-staging').checked = !!ac.staging;
            if ($('acme-domain')) $('acme-domain').value = ac.domain || '';
            if ($('acme-email')) $('acme-email').value = ac.email || '';
            if ($('acme-provider')) $('acme-provider').value = ac.provider || 'cloudflare';
            if ($('acme-zone')) $('acme-zone').value = ac.zone_id || '';
            if ($('acme-webhook')) $('acme-webhook').value = ac.webhook_url || '';
            if ($('acme-prop')) $('acme-prop').value = String(ac.propagation_sec != null ? ac.propagation_sec : 20);
          }
          if ($('acme-token-badge')) {
            $('acme-token-badge').className = 'badge ' + (ac.has_token ? 'badge-ok' : 'badge-warn');
            $('acme-token-badge').textContent = t(ac.has_token ? 'acme_tok_set' : 'acme_tok_unset');
          }
          var curProv = ($('acme-provider') && $('acme-provider').value) || 'cloudflare';
          if ($('acme-zone-wrap')) $('acme-zone-wrap').hidden = (curProv !== 'cloudflare');
          if ($('acme-webhook-wrap')) $('acme-webhook-wrap').hidden = (curProv !== 'webhook');
          if ($('acme-run-btn')) $('acme-run-btn').disabled = (!ac.binary_present || !!ac.running);
        }

        if (sec.led_schedule && document.activeElement !== $('led-sched-en') &&
            document.activeElement !== $('led-off-h') && document.activeElement !== $('led-on-h')) {
          $('led-sched-en').checked = !!sec.led_schedule.enabled;
          $('led-off-h').value = String(sec.led_schedule.off_hour != null ? sec.led_schedule.off_hour : 23);
          $('led-on-h').value = String(sec.led_schedule.on_hour != null ? sec.led_schedule.on_hour : 7);
        }
      }

      var itb = $('inv-tbody'); clearEl(itb);
      var keys = ['thermal_guard', 'temp_ok', 'ppa_lan', 'ppa_wan', 'watchdog', 'steerd', 'mem_ok', 'overlay_ok', 'ucloud_stopped', 'cron_clean'];
      var ch = hl.checks || {};
      if (d.steering && !d.steering.enable) keys = keys.filter(function (k) { return k !== 'steerd'; });   // off by choice: nothing to check
      if (!cap('ppa')) keys = keys.filter(function (k) { return k !== 'ppa_lan' && k !== 'ppa_wan' && k !== 'ucloud_stopped' && k !== 'cron_clean'; });
      keys.forEach(function (k) {
        var tr = ce('tr');
        var td1 = ce('td', '', t('inv_' + k)); td1.dataset.label = t('th_invariant');
        var td2 = ce('td'); td2.dataset.label = t('th_state');
        td2.appendChild(ce('span', 'badge ' + (ch[k] ? 'badge-ok' : 'badge-bad'), ch[k] ? t('pass') : t('fail')));
        tr.appendChild(td1); tr.appendChild(td2); itb.appendChild(tr);
      });

      var rb = d.rollback || {};
      $('guard-status').textContent = rb.armed ? t('armed_rem', { sec: rb.remaining_sec }) : t('disarmed');
      $('guard-confirm-btn').disabled = !rb.armed;
      $('guard-rb-btn').disabled = !rb.armed;
    }

    return {
      loadConfigDiff: loadConfigDiff,
      loadAuditLog: loadAuditLog,
      loadTotpUi: loadTotpUi,
      renderSecurity: renderSecurity
    };
  }

  w.I29_SECURITY = { init: init };
})(window);
