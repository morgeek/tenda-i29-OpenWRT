(function (w) {
  'use strict';

  function init(ctx) {
    var $ = ctx.$, ce = ctx.ce, clearEl = ctx.clearEl, t = ctx.t, state = ctx.state;
    var askConfirm = ctx.askConfirm, callApi = ctx.callApi, toast = ctx.toast;
    var stopPolling = ctx.stopPolling, revealSubpanelFor = ctx.revealSubpanelFor;

    function buildAlertItems(d) {
      var hl = (d && d.health) || {}, ndr = (d && d.ndr) || {}, sys = (d && d.system) || {}, th = (d && d.thermal) || {};
      var items = [];
      var rules = [
        { pat: 'too hot', pfx: 'alt_wifi_hot', tab: 'system', args: {} },
        { pat: 'i29-thermal', pfx: 'alt_therm_ow', tab: 'system', args: { temp: th.temp_c != null ? th.temp_c : '?' } },
        { pat: 'band steering daemon', pfx: 'alt_steer_ow', tab: 'system', args: {} },
        { pat: 'settings in ram', pfx: 'alt_ram_only', tab: 'system', args: {} },
        { pat: 'settings not put back', pfx: 'alt_restore', tab: 'system', args: {}, acts: ['retry', 'keep'] },
        { pat: 'uplink:', pfx: 'alt_uplink', tab: 'diagnostics', args: { raw: '' } },
        { pat: 'limittemperature', pfx: 'alt_therm_guard', tab: 'system', args: { temp: th.temp_c != null ? th.temp_c : '?' } },
        { pat: 'temperature >=', pfx: 'alt_temp_high', tab: 'wifi', args: { temp: th.temp_c != null ? th.temp_c : '?', lim: th.low_c || 95 } },
        { pat: 'ppa offload', pfx: 'alt_ppa', tab: 'processes', args: {} },
        { pat: 'ap_watchdog', pfx: 'alt_watchdog', tab: 'system', args: {} },
        { pat: 'steerd', pfx: 'alt_steerd', tab: 'system', args: {} },
        { pat: 'available ram', pfx: 'alt_ram_low', tab: 'processes', args: { ram: sys.mem_avail_kb != null ? (sys.mem_avail_kb / 1024).toFixed(1) : '?' } },
        { pat: '/overlay space', pfx: 'alt_ov_low', tab: 'system', args: { ov: sys.overlay_avl_kb != null ? sys.overlay_avl_kb : '?' } },
        { pat: 'ucloud running', pfx: 'alt_ucloud', tab: 'system', args: {} },
        { pat: 'cron entry', pfx: 'alt_cron', tab: 'system', args: {} }
      ];
      (hl.alerts || []).forEach(function (raw) {
        var low = String(raw || '').toLowerCase(), hit = null;
        for (var i = 0; i < rules.length; i++) {
          if (low.indexOf(rules[i].pat) !== -1) { hit = rules[i]; break; }
        }
        if (hit) {
          items.push({ title: t(hit.pfx + '_t'), what: t(hit.pfx + '_w', hit.pfx === 'alt_uplink' ? { raw: raw } : hit.args), fix: t(hit.pfx + '_f'), tab: hit.tab, targetId: '', acts: hit.acts });
        } else {
          items.push({ title: t('alt_generic_t'), what: t('alt_generic_w', { raw: raw }), fix: t('alt_generic_f'), tab: 'processes', targetId: '' });
        }
      });
      var ac = ndr.arp_spoof_count || 0;
      if (ac > 0) {
        var arpDet = '';
        (ndr.events || []).forEach(function (ev) { if (!arpDet && ev.type === 'arp_spoof' && ev.detail) arpDet = ev.detail; });
        items.push({
          title: t('alt_ndr_arp_t', { n: ac }),
          what: t('alt_ndr_arp_w', { n: ac, detail: arpDet || '-' }),
          fix: t('alt_ndr_arp_f'),
          tab: 'security',
          targetId: 'ndr-card'
        });
      }
      var dc = ndr.rogue_dhcp_count || 0;
      if (dc > 0) {
        var srvs = (ndr.dhcp_servers && ndr.dhcp_servers.length) ? ndr.dhcp_servers.join(', ') : '-';
        items.push({
          title: t('alt_ndr_dhcp_t', { n: dc }),
          what: t('alt_ndr_dhcp_w', { n: dc, srvs: srvs }),
          fix: t('alt_ndr_dhcp_f'),
          tab: 'security',
          targetId: 'ndr-card'
        });
      }
      return items;
    }

    // The two answers to "your settings did not come back" (i29-cfgbackup)
    function settingsCopy(act) {
      askConfirm(t('alt_restore_' + act), t('alt_restore_f'), t('alt_restore_' + act)).then(function (yes) {
        if (!yes) return;
        callApi('setSettingsCopy', { action: act }).then(function (r) {
          if (!r.ok) { toast(r.error || t('alt_restore_err'), true); return; }
          if (!r.reboot) { toast(t('ok')); return; }
          callApi('rebootSystem').then(function () { toast(t('toast_reboot')); stopPolling(); });
        });
      });
    }

    function renderBanners(d) {
      var rb = d.rollback || {}, rbBan = $('rollback-banner');
      if (rb.armed) { rbBan.hidden = false; $('rb-sec').textContent = String(rb.remaining_sec || 0); }
      else rbBan.hidden = true;
      var hBan = $('health-banner'), hDet = $('health-alerts-detail'), hBtn = $('health-explain-btn');
      var items = buildAlertItems(d);
      if (!items.length) {
        hBan.hidden = true;
        if (hDet) clearEl(hDet);
        return;
      }
      hBan.hidden = false;
      $('health-alerts-txt').textContent = items.map(function (x) { return x.title; }).join(' • ');
      if (hBtn) {
        hBtn.textContent = t(state.alertsExpanded ? 'alt_hide_details' : 'alt_show_details');
        hBtn.setAttribute('aria-expanded', state.alertsExpanded ? 'true' : 'false');
      }
      if (hDet) {
        hDet.hidden = !state.alertsExpanded;
        clearEl(hDet);
        items.forEach(function (it) {
          var card = ce('div', 'alert-item');
          var body = ce('div', 'alert-item-body');
          body.appendChild(ce('div', 'alert-item-title', it.title));
          body.appendChild(ce('div', 'alert-item-what', it.what));
          body.appendChild(ce('div', 'alert-item-fix', t('alt_what_to_do') + ' ' + it.fix));
          var go = ce('button', 'btn btn-sm', t('alt_open_tab', { tab: t('tab_' + it.tab) }));
          go.type = 'button';
          go.addEventListener('click', function () {
            var nav = document.querySelector('.nav-btn[data-tab="' + it.tab + '"]');
            if (nav) nav.click();
            if (it.targetId) {
              setTimeout(function () {
                var tgt = $(it.targetId);
                if (tgt) {
                  revealSubpanelFor(tgt);
                  tgt.scrollIntoView({ behavior: 'smooth', block: 'center' });
                }
              }, 60);
            }
          });
          card.appendChild(body);
          (it.acts || []).forEach(function (act) {
            var b = ce('button', 'btn btn-sm', t('alt_restore_' + act));
            b.type = 'button';
            b.addEventListener('click', function () { settingsCopy(act); });
            card.appendChild(b);
          });
          if (!it.acts) card.appendChild(go);
          hDet.appendChild(card);
        });
      }
    }

    return { buildAlertItems: buildAlertItems, renderBanners: renderBanners };
  }

  w.I29_ALERTS = { init: init };
})(window);
