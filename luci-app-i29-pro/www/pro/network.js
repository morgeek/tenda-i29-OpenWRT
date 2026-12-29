(function (w) {
  'use strict';

  function init(ctx) {
    var $ = ctx.$, ce = ctx.ce, clearEl = ctx.clearEl, t = ctx.t, state = ctx.state;
    var cap = ctx.cap, callApi = ctx.callApi, fmtBytes = ctx.fmtBytes;
    var socketText = ctx.socketText, lookupVendor = ctx.lookupVendor, fmtClientHost = ctx.fmtClientHost;

    function renderConntrack() {
      var q = $('ct-filter').value.trim().toLowerCase(), tb = $('ct-tbody'); clearEl(tb);
      var list = state.conntrack.filter(function (c) {
        return !q || [c.proto, c.state, c.src, c.dst, c.sport, c.dport].join(' ').toLowerCase().indexOf(q) !== -1;
      });
      list.forEach(function (c) {
        var tr = ce('tr');
        [
          [t('th_proto'), c.proto, false], [t('th_state'), c.state, false],
          [t('th_src'), c.src + ':' + c.sport, true], [t('th_dest'), c.dst + ':' + c.dport, true],
          [t('th_pkts'), String(c.packets), false], [t('th_bytes'), fmtBytes(c.bytes), false]
        ].forEach(function (v) {
          var td = ce('td', v[2] ? 'mono' : '', v[1]);
          td.dataset.label = v[0]; tr.appendChild(td);
        });
        tb.appendChild(tr);
      });
    }

    function renderNetworkData(r) {
      state.networkData = r;
      var rtb = $('rt-tbody'); clearEl(rtb);
      (r.routes || []).forEach(function (rt) {
        var tr = ce('tr');
        [[t('th_iface'), socketText(rt.iface), true], [t('th_dest'), rt.dest, true], [t('th_gw'), rt.gateway, true], [t('th_mask'), rt.mask, true], [t('th_metric'), String(rt.metric), false]].forEach(function (v) {
          var td = ce('td', v[2] ? 'mono' : '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
        });
        rtb.appendChild(tr);
      });
      var atb = $('arp-tbody'); clearEl(atb);
      (r.arp || []).forEach(function (a) {
        var tr = ce('tr'), ven = lookupVendor(a.mac);
        [[t('th_ip'), a.ip, true], [t('th_mac_ven'), a.mac + (ven ? ' (' + ven + ')' : ''), true], [t('th_hostname'), fmtClientHost(a.hostname) || '-', false], [t('th_device'), socketText(a.device), false]].forEach(function (v) {
          var td = ce('td', v[2] ? 'mono' : '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
        });
        atb.appendChild(tr);
      });
      var rt6tb = $('rt6-tbody');
      if (rt6tb) {
        clearEl(rt6tb);
        var r6 = r.routes6 || [];
        if (!r6.length) {
          var tr6e = ce('tr'), td6e = ce('td', 'muted', t('rt6_none')); td6e.colSpan = 4; tr6e.appendChild(td6e); rt6tb.appendChild(tr6e);
        } else {
          r6.forEach(function (rt) {
            var tr = ce('tr');
            [[t('th_iface'), socketText(rt.iface), true], [t('th_dest'), rt.dest, true], [t('th_gw'), rt.gateway, true], [t('th_metric'), String(rt.metric), false]].forEach(function (v) {
              var td = ce('td', v[2] ? 'mono' : '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
            });
            rt6tb.appendChild(tr);
          });
        }
      }
      var ndptb = $('ndp-tbody');
      if (ndptb) {
        clearEl(ndptb);
        var n6 = r.neigh6 || [];
        if (!n6.length) {
          var trne = ce('tr'), tdne = ce('td', 'muted', t('ndp_none')); tdne.colSpan = 4; trne.appendChild(tdne); ndptb.appendChild(trne);
        } else {
          n6.forEach(function (n) {
            var tr = ce('tr'), ven = lookupVendor(n.mac);
            var stTxt = n.state + (n.router ? ' (router)' : '');
            [[t('th_ipv6'), n.ip, true], [t('th_mac_ven'), n.mac + (ven ? ' (' + ven + ')' : ''), true], [t('th_hostname'), fmtClientHost(n.hostname) || '-', false], [t('th_state'), stTxt, false]].forEach(function (v) {
              var td = ce('td', v[2] ? 'mono' : '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
            });
            ndptb.appendChild(tr);
          });
        }
      }
      var ct = r.conntrack || {};
      $('ct-summary').textContent = (ct.total || 0) + ' / ' + (ct.max || 0);
      state.conntrack = ct.entries || [];
      renderConntrack();
      var ig = $('ifaces-grid'); clearEl(ig);
      (r.interfaces || []).forEach(function (inf) {
        var card = ce('article', 'card');
        card.appendChild(ce('h2', '', inf.name + ' (' + socketText(inf.device) + ')'));
        card.appendChild(ce('div', 'mono', 'IP: ' + inf.ipaddr + ' / ' + inf.netmask + ' • Proto: ' + inf.proto));
        if (inf.ipv6_addrs && inf.ipv6_addrs.length) {
          card.appendChild(ce('div', 'muted mono', 'IPv6: ' + inf.ipv6_addrs.join(', ')));
        }
        card.appendChild(ce('div', 'muted mono', 'GW: ' + inf.gateway + ' • DNS: ' + inf.dns));
        card.appendChild(ce('div', 'muted mono', t('lbl_ports') + ' ' + socketText(inf.ifname) + ' • MAC: ' + inf.macaddr));
        card.appendChild(ce('div', 'muted', 'RX: ' + fmtBytes(inf.rx_bytes) + ' (' + inf.rx_packets + ' pkts) • TX: ' + fmtBytes(inf.tx_bytes) + ' (' + inf.tx_packets + ' pkts)'));
        ig.appendChild(card);
      });
      var db = $('dns-badges'), ds = r.dns_services || {}; clearEl(db);
      db.appendChild(ce('span', 'badge ' + (ds.dnsmasq_running ? 'badge-neutral' : ''), 'dnsmasq: ' + (ds.dnsmasq_running ? 'ON' : 'OFF') + ' ' + t(ds.dnsmasq_enabled ? 'enabled_paren' : 'ap_off_paren')));
      db.appendChild(ce('span', 'badge ' + (ds.doh_running ? 'badge-neutral' : ''), 'https-dns-proxy: ' + (ds.doh_running ? 'ON' : 'OFF') + ' ' + t(ds.doh_enabled ? 'enabled_paren' : 'ap_off_paren')));
      db.appendChild(ce('span', 'badge', t('upstream_dns') + ' ' + (ds.upstream_dns || '-')));
      if (document.activeElement !== $('dns-in')) $('dns-in').value = (ds.upstream_dns && ds.upstream_dns !== '-') ? ds.upstream_dns : '';

      var lanForm = $('lan-cfg-form');
      if (lanForm && !lanForm.contains(document.activeElement)) {
        var lan = (r.interfaces || []).filter(function (x) { return x.name === 'lan'; })[0];
        if (lan) {
          $('lan-proto').value = (lan.proto === 'dhcp') ? 'dhcp' : 'static';
          $('lan-ip').value = (lan.ipaddr && lan.ipaddr !== '-') ? lan.ipaddr : '';
          $('lan-mask').value = (lan.netmask && lan.netmask !== '-') ? lan.netmask : '255.255.255.0';
          $('lan-gw').value = (lan.gateway && lan.gateway !== '-') ? lan.gateway : '';
          $('lan-dns').value = (lan.dns && lan.dns !== '-') ? lan.dns : '';
          var isDhcp = ($('lan-proto').value === 'dhcp');
          $('lan-ip').disabled = isDhcp; $('lan-mask').disabled = isDhcp; $('lan-gw').disabled = isDhcp;
        }
      }
      // Router mode needs dnsmasq, an optional package (flash space): offer it only when it is installed.
      var noDnsmasq = (ds.dnsmasq_available === false);
      var rtOpt = $('dm-mode') && $('dm-mode').querySelector('option[value="router"]');
      if (rtOpt) { rtOpt.disabled = noDnsmasq; rtOpt.hidden = noDnsmasq; }
      if ($('wiz-card-router')) $('wiz-card-router').hidden = noDnsmasq;
      if (r.device_mode) hydrateDeviceModeForm(r.device_mode, false);
      var v6Form = $('ipv6-cfg-form');
      if (v6Form && r.ipv6_config && !v6Form.contains(document.activeElement)) {
        var v6 = r.ipv6_config;
        $('ipv6-mode').value = v6.mode || 'slaac';
        $('ipv6-addr').value = v6.ip6addr || '';
        $('ipv6-gw').value = v6.ip6gw || '';
        $('ipv6-ra').checked = (v6.accept_ra !== false);
        var isStaticV6 = ($('ipv6-mode').value === 'static');
        $('ipv6-addr').disabled = !isStaticV6;
        $('ipv6-gw').disabled = !isStaticV6;
        $('ipv6-ra').disabled = ($('ipv6-mode').value === 'disabled');
      }

      var htb = $('hosts-tbody'); clearEl(htb);
      (r.static_hosts || []).forEach(function (h) {
        var tr = ce('tr');
        var td1 = ce('td', 'mono', h.ip); td1.dataset.label = t('th_ip');
        var td2 = ce('td', 'mono', h.names); td2.dataset.label = t('th_hostnames');
        tr.appendChild(td1); tr.appendChild(td2); htb.appendChild(tr);
      });
    }

    function syncDeviceModeFields() {
      var mode = ($('dm-mode') && $('dm-mode').value) || 'ap';
      var isRt = (mode === 'router');
      if ($('dm-ap-fields')) $('dm-ap-fields').hidden = isRt;
      if ($('dm-router-fields')) $('dm-router-fields').hidden = !isRt;
      if ($('dm-router-warn')) $('dm-router-warn').hidden = !isRt;
      var apDhcp = ($('dm-ap-proto') && $('dm-ap-proto').value === 'dhcp');
      ['dm-ap-ip', 'dm-ap-mask', 'dm-ap-gw'].forEach(function (id) { if ($(id)) $(id).disabled = apDhcp; });
      var wanProtoVal = ($('dm-wan-proto') && $('dm-wan-proto').value) || 'dhcp';
      if ($('dm-wan-static')) $('dm-wan-static').hidden = (wanProtoVal !== 'static');
      if ($('dm-wan-pppoe')) $('dm-wan-pppoe').hidden = (wanProtoVal !== 'pppoe');
      if ($('dm-topo-preview')) {
        if (!isRt) {
          $('dm-topo-preview').textContent = t('dm_topo_ap');
        } else {
          var wv = Number($('dm-wan-vlan') && $('dm-wan-vlan').value) || 0;
          var lv = Number($('dm-lan-vlan') && $('dm-lan-vlan').value) || 0;
          var wanIf = socketText((wv > 0) ? ('eth1.' + wv) : 'eth1');
          var lanIf = (wv > 0 && lv > 0) ? socketText('Wi-Fi + eth1.' + lv) : 'Wi-Fi (br-lan)';
          $('dm-topo-preview').textContent = t('dm_topo_rt', { wan: wanIf, lan: lanIf });
        }
      }
    }

    function hydrateDeviceModeForm(dm, force) {
      var form = $('mode-cfg-form'), mb = $('mode-badges');
      if (mb && dm) {
        clearEl(mb);
        mb.appendChild(ce('span', 'badge badge-neutral', dm.mode === 'router' ? t('dm_badge_rt') : t('dm_badge_ap')));
        mb.appendChild(ce('span', 'badge', 'WAN: ' + (dm.mode === 'router' ? (socketText(dm.wan_ifname || 'eth1') + ' (' + (dm.wan_proto || 'dhcp').toUpperCase() + ')') : 'Bridge (LAN0/PoE)')));
        mb.appendChild(ce('span', 'badge ' + (dm.dhcp_enabled ? 'badge-neutral' : ''), t('dm_badge_dhcp', { st: dm.dhcp_enabled ? 'ON' : 'OFF' })));
        if (state.modeStatus && state.modeStatus.ok) {
          mb.appendChild(ce('span', 'badge ' + (state.modeStatus.sta_supported ? 'badge-ok' : ''), 'STA: ' + (state.modeStatus.sta_supported ? 'OK' : '—')));
        } else if (!state.modeStatusFetched) {
          state.modeStatusFetched = true;
          callApi('getModeStatus').then(function (ms) {
            if (ms && ms.ok) {
              state.modeStatus = ms;
              hydrateDeviceModeForm(dm, false);
            }
          }).catch(function () {});
        }
      }
      if (!form || !dm) return;
      // Never overwrite the user's unsaved edits with polled values (the 3 s refresh used to
      // reset a freshly selected "router" mode back to "ap" as soon as focus left the form).
      if (!force && (state.dmDirty || form.contains(document.activeElement))) return;
      state.dmDirty = false;
      $('dm-mode').value = (dm.mode === 'router') ? 'router' : 'ap';
      $('dm-ap-proto').value = (dm.lan_proto === 'dhcp') ? 'dhcp' : 'static';
      $('dm-ap-ip').value = dm.lan_ip || '';
      $('dm-ap-mask').value = dm.lan_mask || '255.255.255.0';
      $('dm-ap-gw').value = dm.lan_gw || '';
      $('dm-ap-dns').value = dm.lan_dns || '';
      $('dm-wan-proto').value = (dm.wan_proto === 'static' || dm.wan_proto === 'pppoe') ? dm.wan_proto : 'dhcp';
      $('dm-wan-vlan').value = String(dm.wan_vlan || 0);
      $('dm-lan-vlan').value = String(dm.lan_vlan || 0);
      $('dm-wan-ip').value = dm.wan_ip || '';
      $('dm-wan-mask').value = dm.wan_mask || '255.255.255.0';
      $('dm-wan-gw').value = dm.wan_gw || '';
      $('dm-wan-dns').value = dm.wan_dns || '';
      $('dm-lan-ip').value = (dm.mode === 'router' && dm.lan_ip) ? dm.lan_ip : '192.168.10.1';
      $('dm-lan-mask').value = dm.lan_mask || '255.255.255.0';
      $('dm-dhcp-start').value = String(dm.dhcp_start || 100);
      $('dm-dhcp-limit').value = String(dm.dhcp_limit || 150);
      syncDeviceModeFields();
    }

    function loadNetworkAndRoutes() {
      callApi('getNetworkOverview').then(renderNetworkData).catch(function () {});
      loadHardwareOverview();
    }

    function renderHardwareOverview(r) {
      state.hwData = r;
      var hb = $('hw-gswip-badges');
      if (hb) {
        clearEl(hb);
        var st = r.gswip_storm || {}, q = r.gswip_qos || {}, eip = r.crypto_eip97 || {};
        if (cap('ppa')) hb.appendChild(ce('span', 'badge ' + (eip.loaded ? 'badge-neutral' : ''), 'EIP-97 IPSec: ' + (eip.loaded ? 'Ready' : 'Off') + ' (IRQ: ' + (eip.irq_total || 0) + ')'));
        if (cap('ppa')) hb.appendChild(ce('span', 'badge', 'GSWIP QoS Mode: ' + (q.class_mode || 0) + ' / Class: ' + (q.traffic_class || 0)));
        hb.appendChild(ce('span', 'badge ' + (st.broadcast ? 'badge-neutral' : ''), t('storm_bc') + ': ' + t(st.broadcast ? 'enabled' : 'disabled')));
        hb.appendChild(ce('span', 'badge ' + (st.multicast ? 'badge-neutral' : ''), t('storm_mc') + ': ' + t(st.multicast ? 'enabled' : 'disabled')));
      }
      if ($('storm-bc') && document.activeElement !== $('storm-bc')) $('storm-bc').checked = !!(r.gswip_storm && r.gswip_storm.broadcast);
      if ($('storm-mc') && document.activeElement !== $('storm-mc')) $('storm-mc').checked = !!(r.gswip_storm && r.gswip_storm.multicast);

      var gtb = $('gswip-mac-tbody');
      if (gtb) {
        clearEl(gtb);
        (r.gswip_macs || []).forEach(function (m) {
          var tr = ce('tr');
          [
            ['MAC', m.mac, true],
            [t('th_port'), socketText(m.port_label) || ('Port ' + m.port), false],
            [t('th_ip'), m.ip || '-', true],
            [t('th_hostname'), fmtClientHost(m.hostname) || '-', true],
            [t('th_age'), String(m.age || 0) + 's', false],
            [t('th_state'), m.is_static ? t('static_lbl') : t('dyn_lbl'), false]
          ].forEach(function (v) {
            var td = ce('td', v[2] ? 'mono' : '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
          });
          gtb.appendChild(tr);
        });
      }
      if ($('btn-mode-sel') && document.activeElement !== $('btn-mode-sel')) {
        $('btn-mode-sel').value = r.button_mode || 'led_stealth';
      }
      var am = r.ap_modules || {};
      if ($('apmod-summary')) {
        $('apmod-summary').textContent = t('apmod_status', { n: am.loaded_count || 0, kb: am.reclaimable_kb || 0 });
      }
      if ($('apmod-reclaim-btn')) {
        $('apmod-reclaim-btn').disabled = !(am.loaded_count > 0);
      }

      var tl = r.tx_limit || {};
      var txb = $('txlim-badges');
      if (txb) {
        clearEl(txb);
        if (tl.live_24_dbm != null) {
          txb.appendChild(ce('span', 'badge ' + (tl.live_24_dbm <= (tl.eu_24_max || 20) ? 'badge-ok' : 'badge-warn'),
            t('txlim_live_24', { dbm: tl.live_24_dbm })));
        }
        if (tl.live_5_dbm != null) {
          txb.appendChild(ce('span', 'badge ' + (tl.live_5_dbm <= (tl.eu_5_max || 23) ? 'badge-ok' : 'badge-warn'),
            t('txlim_live_5', { dbm: tl.live_5_dbm })));
        }
      }
      if ($('txlim-form') && $('txlim-form').dataset.dirty !== '1' && !$('txlim-form').contains(document.activeElement)) {
        if ($('txlim-24') && tl.tx24 != null) $('txlim-24').value = String(tl.tx24 || 0);
        if ($('txlim-5') && tl.tx5 != null) $('txlim-5').value = String(tl.tx5 || 0);
      }

      var cf = r.cpufreq || {}, rft = r.rf_thermals || {}, cpb = $('cpu-prof-badges');
      if (cpb) {
        clearEl(cpb);
        if (cf.throttled) cpb.appendChild(ce('span', 'badge badge-warn', t('cpu_throttled', { mhz: cf.max_mhz })));
        if (cf.cur_mhz) {
          cpb.appendChild(ce('span', 'badge badge-ok',
            t('cpu_clk_badge', { mhz: cf.cur_mhz, gov: cf.governor || '-' })));
        }
        var thFallback = (state.lastData && state.lastData.thermal) || {};
        var socC = rft.soc_c != null ? rft.soc_c : (thFallback.soc_temp_c != null ? thFallback.soc_temp_c : thFallback.temp_c);
        var rf24C = rft.rf24_c != null ? rft.rf24_c : thFallback.rf24_temp_c;
        var rf5C = rft.rf5_c != null ? rft.rf5_c : thFallback.rf5_temp_c;
        if (socC != null) cpb.appendChild(ce('span', 'badge ' + (socC < 90 ? 'badge-ok' : 'badge-warn'), t('th_soc_badge', { c: socC })));
        if (rf24C != null) cpb.appendChild(ce('span', 'badge ' + (rf24C < 95 ? 'badge-ok' : 'badge-warn'), t('th_rf24_badge', { c: rf24C })));
        if (rf5C != null) cpb.appendChild(ce('span', 'badge ' + (rf5C < 95 ? 'badge-ok' : 'badge-warn'), t('th_rf5_badge', { c: rf5C })));
      }
      if ($('cpu-prof-sel') && (!$('cpu-prof-form') || ($('cpu-prof-form').dataset.dirty !== '1' && !$('cpu-prof-form').contains(document.activeElement))) && cf.profile) {
        var defOpt = $('cpu-prof-sel').querySelector('option[value="default"]');
        if (defOpt) defOpt.hidden = cf.profile !== 'default';
        $('cpu-prof-sel').value = cf.profile;
      }
      if ($('cpu-prof-na') && cf.available != null) {
        $('cpu-prof-na').hidden = cf.available;
        $('cpu-prof-form').hidden = !cf.available;
      }
    }

    function loadHardwareOverview() {
      callApi('getHardwareOverview').then(renderHardwareOverview).catch(function () {});
    }

    function renderFirewallData(r) {
      state.firewallData = r;
      var fd = $('fw-defaults'), df = r.defaults || {}; clearEl(fd);
      fd.appendChild(ce('span', 'badge', t('th_input') + ': ' + (df.input || '-')));
      fd.appendChild(ce('span', 'badge', t('th_output') + ': ' + (df.output || '-')));
      fd.appendChild(ce('span', 'badge', t('th_forward') + ': ' + (df.forward || '-')));
      fd.appendChild(ce('span', 'badge ' + (df.syn_flood ? 'badge-neutral' : ''), 'SYN Flood: ' + (df.syn_flood ? 'ON' : 'OFF')));

      var ztb = $('fwz-tbody'); clearEl(ztb);
      (r.zones || []).forEach(function (z) {
        var tr = ce('tr');
        [[t('th_zone'), z.name], [t('th_networks'), z.network], [t('th_input'), z.input], [t('th_output'), z.output], [t('th_forward'), z.forward], [t('th_masq'), z.masq ? t('yes') : t('no')]].forEach(function (v) {
          var td = ce('td', '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
        });
        ztb.appendChild(tr);
      });
      var rtb = $('fwr-tbody'); clearEl(rtb);
      (r.forwardings || []).forEach(function (f) {
        var tr = ce('tr');
        [[t('th_rule_fwd'), 'Forward: ' + f.src + ' → ' + f.dest], [t('th_src_zone'), f.src], [t('th_proto_port'), 'all'], [t('th_target'), 'ACCEPT']].forEach(function (v) {
          var td = ce('td', '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
        });
        rtb.appendChild(tr);
      });
      (r.rules || []).forEach(function (rl) {
        var tr = ce('tr');
        [[t('th_rule_fwd'), rl.name], [t('th_src_zone'), rl.src], [t('th_proto_port'), rl.proto + ':' + rl.dest_port], [t('th_target'), rl.target]].forEach(function (v) {
          var td = ce('td', '', v[1]); td.dataset.label = v[0]; tr.appendChild(td);
        });
        rtb.appendChild(tr);
      });
      $('fw-raw').textContent = (r.ratelimit_raw || '') + '\n\n' + (r.synflood_raw || '');
    }

    function loadFirewallTab() {
      callApi('getFirewallOverview').then(renderFirewallData).catch(function () {});
    }

    return {
      renderConntrack: renderConntrack,
      renderNetworkData: renderNetworkData,
      syncDeviceModeFields: syncDeviceModeFields,
      hydrateDeviceModeForm: hydrateDeviceModeForm,
      loadNetworkAndRoutes: loadNetworkAndRoutes,
      renderHardwareOverview: renderHardwareOverview,
      loadHardwareOverview: loadHardwareOverview,
      renderFirewallData: renderFirewallData,
      loadFirewallTab: loadFirewallTab
    };
  }

  w.I29_NETWORK = { init: init };
})(window);
