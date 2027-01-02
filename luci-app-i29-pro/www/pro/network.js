(function (w) {
  'use strict';

  function init(ctx) {
    var $ = ctx.$, ce = ctx.ce, clearEl = ctx.clearEl, t = ctx.t, state = ctx.state;
    var callApi = ctx.callApi, fmtBytes = ctx.fmtBytes;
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
          syncLanFields();
        }
      }
      if (r.device_mode) hydrateDeviceModeForm(r.device_mode, false);
      var v6Form = $('ipv6-cfg-form');
      if (v6Form && r.ipv6_config && !v6Form.contains(document.activeElement)) {
        var v6 = r.ipv6_config;
        $('ipv6-mode').value = v6.mode || 'slaac';
        $('ipv6-addr').value = v6.ip6addr || '';
        $('ipv6-gw').value = v6.ip6gw || '';
        syncIpv6Fields();
      }

      var htb = $('hosts-tbody'); clearEl(htb);
      (r.static_hosts || []).forEach(function (h) {
        var tr = ce('tr');
        var td1 = ce('td', 'mono', h.ip); td1.dataset.label = t('th_ip');
        var td2 = ce('td', 'mono', h.names); td2.dataset.label = t('th_hostnames');
        tr.appendChild(td1); tr.appendChild(td2); htb.appendChild(tr);
      });
    }

    // The fields that a router and a client share hold the values of one at a time: what was typed for the other comes back with it
    var ROUTED = ['dm-wan-proto', 'dm-wan-ip', 'dm-wan-mask', 'dm-wan-gw', 'dm-wan-dns', 'dm-lan-ip', 'dm-lan-mask', 'dm-dhcp-start', 'dm-dhcp-limit', 'dm-ipv6', 'dm-wan-admin'];
    function fillRouted(kind) {
      var p = ((state.deviceMode && state.deviceMode.profiles) || {})[kind] || {};
      $('dm-wan-proto').value = (p.wan_proto === 'static' || (p.wan_proto === 'pppoe' && kind === 'router')) ? p.wan_proto : 'dhcp';
      $('dm-wan-ip').value = p.wan_ip || '';
      $('dm-wan-mask').value = p.wan_mask || '255.255.255.0';
      $('dm-wan-gw').value = p.wan_gw || '';
      $('dm-wan-dns').value = p.wan_dns || '';
      $('dm-lan-ip').value = p.lan_ip || '192.168.10.1';
      $('dm-lan-mask').value = p.lan_mask || '255.255.255.0';
      $('dm-dhcp-start').value = String(p.dhcp_start || 100);
      $('dm-dhcp-limit').value = String(p.dhcp_limit || 150);
      $('dm-ipv6').checked = p.ipv6 !== false;
      $('dm-wan-admin').checked = p.wan_admin === true;
    }
    function swapRouted(kind) {
      var typed = state.dmTyped = state.dmTyped || {}, old = state.dmKind;
      if (old === kind) return;
      if (old) typed[old] = ROUTED.map(function (id) { var e = $(id); return e.type === 'checkbox' ? e.checked : e.value; });
      if (typed[kind]) ROUTED.forEach(function (id, i) { var e = $(id); if (e.type === 'checkbox') e.checked = typed[kind][i]; else e.value = typed[kind][i]; });
      else fillRouted(kind);
      state.dmKind = kind;
    }

    function bandName(band) { return band === '24g' ? '2.4 GHz' : '5 GHz'; }

    // What the change does, in words, as the fields are filled in
    function modeNotes(mode) {
      var dm = state.deviceMode || {}, from = dm.mode || 'ap', out = [];
      var wan = $('dm-wan-port').value === 'lan0' ? 'lan0' : 'lan1';
      if (mode === 'client') {
        var v = { ssid: $('dm-cl-ssid').value || '…', band: bandName($('dm-cl-band').value) }, socks = $('dm-cl-sockets').value;
        out.push(t('dm_n_cl_join', v));
        if (dm.gateway_port && (socks === 'both' || socks === dm.gateway_port)) out.push(t('dm_n_cl_side', { port: socketText(dm.gateway_port) }));
        out.push(t('dm_n_cl_channel', v));
        if ($('dm-cl-band').value !== '24g') out.push(t('dm_n_cl_radar', v));
        out.push(t('dm_n_address', { ip: $('dm-lan-ip').value.trim() || '192.168.10.1' }));
        if (from === 'ap' && dm.vlans_on) out.push(t('dm_n_vlans'));
      } else if (mode === 'router') {
        out.push(t('dm_n_cables', { wan: socketText(wan), lan: socketText(wan === 'lan0' ? 'lan1' : 'lan0') }));
        if (dm.gateway_port && dm.gateway_port !== wan) out.push(t('dm_n_wrong_side', { port: socketText(dm.gateway_port) }));
        out.push(t('dm_n_address', { ip: $('dm-lan-ip').value.trim() || '192.168.10.1' }));
        if (from === 'ap' && dm.vlans_on) out.push(t('dm_n_vlans'));
      } else {
        out.push(t('dm_n_bridge'));
        out.push($('dm-ap-proto').value === 'dhcp' ? t('dm_n_by_box') : t('dm_n_address', { ip: $('dm-ap-ip').value.trim() || '…' }));
      }
      if (from !== mode) out.push(t('dm_n_kept'));
      out.push(t('dm_n_guard'));
      return out;
    }

    function syncLanFields() {
      if (!$('lan-proto')) return;
      var isDhcp = ($('lan-proto').value === 'dhcp');
      [['lan-ip', 'lan-ip-wrap'], ['lan-mask', 'lan-mask-wrap'], ['lan-gw', 'lan-gw-wrap']].forEach(function (pair) {
        if ($(pair[0])) $(pair[0]).disabled = isDhcp;
        if ($(pair[1])) $(pair[1]).hidden = isDhcp;
      });
    }
    function syncIpv6Fields() {
      if (!$('ipv6-mode')) return;
      var isStaticV6 = ($('ipv6-mode').value === 'static');
      [['ipv6-addr', 'ipv6-addr-wrap'], ['ipv6-gw', 'ipv6-gw-wrap']].forEach(function (pair) {
        if ($(pair[0])) $(pair[0]).disabled = !isStaticV6;
        if ($(pair[1])) $(pair[1]).hidden = !isStaticV6;
      });
    }

    function syncDeviceModeFields() {
      if (!$('dm-mode')) return;
      var mode = $('dm-mode').value, isCl = mode === 'client', caps = (state.lastData && state.lastData.caps) || {};
      var presentMode = (state.deviceMode && state.deviceMode.mode) || 'ap';
      var inWizard = !!($('wizard-dialog') && $('wizard-dialog').contains($('mode-cfg-form')));
      var alreadyAp = (mode === 'ap' && presentMode === 'ap' && !inWizard);
      if (mode !== 'ap') swapRouted(mode);
      if ($('dm-ap-here')) $('dm-ap-here').hidden = !alreadyAp;
      $('dm-ap-fields').hidden = (mode !== 'ap') || alreadyAp;
      $('dm-router-fields').hidden = mode === 'ap';
      if ($('dm-notes')) $('dm-notes').hidden = alreadyAp;
      if ($('dm-save-btn')) $('dm-save-btn').hidden = alreadyAp;
      var opt = $('dm-mode').querySelector('option[value="client"]');
      opt.hidden = opt.disabled = (caps.client_mode === false);
      $('dm-cl-fields').hidden = !isCl;
      ['dm-wan-port-lbl', 'dm-wan-vlan-lbl', 'dm-lan-vlan-lbl'].forEach(function (id) { $(id).hidden = isCl; });
      $('dm-cl-ssid').required = isCl;
      $('dm-cl-key').disabled = !isCl || $('dm-cl-sec').value === 'none';
      var cl = (state.deviceMode && state.deviceMode.profiles && state.deviceMode.profiles.client) || {};
      $('dm-cl-key').placeholder = (cl.wifi_key_set && $('dm-cl-ssid').value === cl.wifi_ssid) ? t('dm_pass_kept') : '';
      var pppoe = $('dm-wan-proto').querySelector('option[value="pppoe"]');
      pppoe.hidden = pppoe.disabled = isCl || !!(state.deviceMode && state.deviceMode.pppoe_supported === false);
      var apDhcp = $('dm-ap-proto').value === 'dhcp';
      ['dm-ap-ip', 'dm-ap-mask', 'dm-ap-gw'].forEach(function (id) { $(id).disabled = apDhcp; });
      var wanProto = $('dm-wan-proto').value;
      $('dm-wan-static').hidden = (wanProto !== 'static');
      $('dm-wan-pppoe').hidden = (wanProto !== 'pppoe');
      $('dm-wan-admin').disabled = (wanProto === 'pppoe');   // never towards a provider
      var ul = $('dm-notes'); clearEl(ul);
      modeNotes(mode).forEach(function (txt) { ul.appendChild(ce('li', '', txt)); });
    }

    function hydrateDeviceModeForm(dm, force) {
      var form = $('mode-cfg-form'), mb = $('mode-badges');
      if (mb && dm) {
        clearEl(mb);
        mb.appendChild(ce('span', 'badge badge-neutral', t(dm.mode === 'router' ? 'dm_badge_rt' : dm.mode === 'client' ? 'dm_badge_cl' : 'dm_badge_ap')));
        var isCl = dm.mode === 'client', side = isCl ? 'Wi-Fi ' + bandName(String(dm.wan_ifname).slice(5)) : socketText(dm.wan_ifname || 'lan1');
        if (dm.mode !== 'ap') mb.appendChild(ce('span', 'badge', 'Internet: ' + side + ' (' + (dm.wan_proto || 'dhcp').toUpperCase() + ')'));
        mb.appendChild(ce('span', 'badge ' + (dm.dhcp_enabled ? 'badge-neutral' : ''), t('dm_badge_dhcp', { st: dm.dhcp_enabled ? 'ON' : 'OFF' })));
        if (isCl) {
          var link = ce('span', 'badge', '…');
          mb.appendChild(link);
          callApi('getModeStatus').then(function (ms) {
            var l = (ms && ms.link) || {};
            link.className = 'badge ' + (l.connected ? 'badge-ok' : 'badge-warn');
            link.textContent = l.connected ? l.ssid + (l.signal ? ' (' + l.signal + ' dBm)' : '') : t('dm_cl_alone');
            if (l.connected && l.freq >= 5250 && l.freq <= 5730) mb.appendChild(ce('span', 'badge badge-warn', t('dm_cl_radar')));
          }).catch(function () {});
        }
      }
      if (!form || !dm) return;
      // Never overwrite the user's unsaved edits with polled values (the 3 s refresh used to
      // reset a freshly selected "router" mode back to "ap" as soon as focus left the form).
      var first = !state.deviceMode, chosen = (first && state.dmDirty) ? $('dm-mode').value : '';   // the wizard may be ahead of the first answer
      if (!force && !first && (state.dmDirty || form.contains(document.activeElement))) return;
      // Every mode at once: the one in use, and the others as they were left, or a proposal (mode_methods.lua)
      var p = dm.profiles; if (!p) return;
      state.dmDirty = !!chosen;
      state.deviceMode = dm;
      var ap = p.ap || {}, rt = p.router || {}, cl = p.client || {};
      state.dmTyped = {}; state.dmKind = '';
      $('dm-mode').value = chosen || dm.mode || 'ap';
      $('dm-ap-proto').value = (ap.lan_proto === 'dhcp') ? 'dhcp' : 'static';
      $('dm-ap-ip').value = ap.lan_ip || '';
      $('dm-ap-mask').value = ap.lan_mask || '255.255.255.0';
      $('dm-ap-gw').value = ap.lan_gw || '';
      $('dm-ap-dns').value = ap.lan_dns || '';
      $('dm-wan-port').value = (rt.wan_port === 'lan0') ? 'lan0' : 'lan1';
      $('dm-wan-vlan').value = String(rt.wan_vlan || 0);
      $('dm-lan-vlan').value = String(rt.lan_vlan || 0);
      $('dm-pppoe-user').value = rt.pppoe_user || '';
      $('dm-pppoe-pass').value = '';
      $('dm-pppoe-pass').placeholder = rt.pppoe_pass_set ? t('dm_pass_kept') : '';
      $('dm-cl-band').value = cl.wifi_band === '24g' ? '24g' : '5g';
      $('dm-cl-ssid').value = cl.wifi_ssid || '';
      $('dm-cl-sec').value = (cl.wifi_sec === 'sae' || cl.wifi_sec === 'none') ? cl.wifi_sec : 'psk2';
      $('dm-cl-key').value = '';
      $('dm-cl-sockets').value = (cl.sockets === 'lan0' || cl.sockets === 'lan1') ? cl.sockets : 'both';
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
        var st = r.gswip_storm || {};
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
      syncLanFields: syncLanFields,
      syncIpv6Fields: syncIpv6Fields,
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
