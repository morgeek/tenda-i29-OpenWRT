(function () {
  'use strict';
  var DEMO_SID = 'demo0000000000000000000000000001';
  try { sessionStorage.setItem('i29_ubus_sid', DEMO_SID); } catch (e) {}

  var tick = 0;
  var nowSec = Math.floor(Date.now() / 1000);
  var hist = [], ethB = 12000000000, w5B = 9400000000, w2B = 1200000000;
  for (var i = 0; i < 120; i++) {
    var wave = Math.sin(i * 0.25) * 0.5 + 0.5, burst = Math.sin(i * 0.65) * 0.3 + 0.4;
    ethB += Math.round((4 + wave * 16 + burst * 8) * 30 * 1e6 / 8);
    w5B += Math.round((3 + wave * 12 + burst * 6) * 30 * 1e6 / 8);
    w2B += Math.round((0.8 + burst * 3) * 30 * 1e6 / 8);
    hist.push({
      ts: nowSec - (119 - i) * 30,
      eth1: ethB,
      w5g: w5B,
      w24g: w2B,
      temp: Math.round(74 + Math.sin(i * 0.15) * 3),
      cpu: Math.round(9 + wave * 10 + burst * 5),
      gw_ms: +(1.3 + Math.abs(Math.sin(i * 0.3)) * 1.1).toFixed(1),
      wan_ms: +(7.2 + Math.abs(Math.cos(i * 0.2)) * 2.4).toFixed(1)
    });
  }

  var stas = [
    { ifname: 'wlan2.1', band: '5 GHz', ssid: 'HomeWiFi_6', mac: 'a4:83:e7:11:22:33', hostname: 'workstation-pro.lan', ip: '192.168.1.10', ipv6: 'fd00::10', signal: -52, snr_db: 42, tx_mbps: 1201, rx_mbps: 1201, tx_bitrate: '1201.0 MBit/s', tx_retries: 4, tx_failed: 0, airtime_pct: 4, rx_bytes: 1842910000, tx_bytes: 4912340000, connected_sec: 54120 },
    { ifname: 'wlan2.1', band: '5 GHz', ssid: 'HomeWiFi_6', mac: '34:23:ba:44:55:66', hostname: 'phone-wifi6.lan', ip: '192.168.1.24', ipv6: 'fe80::3623:baff:fe44:5566', signal: -59, snr_db: 35, tx_mbps: 1201, rx_mbps: 960, tx_bitrate: '1201.0 MBit/s', tx_retries: 12, tx_failed: 0, airtime_pct: 2, rx_bytes: 412000000, tx_bytes: 1290400000, connected_sec: 18900 },
    { ifname: 'wlan2.1', band: '5 GHz', ssid: 'HomeWiFi_6', mac: '3c:97:0e:aa:bb:cc', hostname: 'studio-laptop.lan', ip: '192.168.1.15', ipv6: 'fd00::15', signal: -63, snr_db: 31, tx_mbps: 1080, rx_mbps: 960, tx_bitrate: '1080.0 MBit/s', tx_retries: 8, tx_failed: 0, airtime_pct: 1, rx_bytes: 681200000, tx_bytes: 940100000, connected_sec: 41200 },
    { ifname: 'wlan2.1', band: '5 GHz', ssid: 'HomeWiFi_6', mac: '00:d9:d1:77:88:99', hostname: 'living-tv.lan', ip: '192.168.1.31', ipv6: 'fe80::2d9:d1ff:fe77:8899', signal: -67, snr_db: 26, tx_mbps: 866.7, rx_mbps: 780, tx_bitrate: '866.7 MBit/s', tx_retries: 25, tx_failed: 0, airtime_pct: 2, rx_bytes: 291000000, tx_bytes: 6180000000, connected_sec: 120400 },
    { ifname: 'wlan0.1', band: '2.4 GHz', ssid: 'IoT_Guest', mac: 'cc:50:e3:12:34:56', hostname: 'smart-plug-01.lan', ip: '192.168.1.42', ipv6: '-', signal: -68, snr_db: 20, tx_mbps: 72.2, rx_mbps: 65, tx_bitrate: '72.2 MBit/s', tx_retries: 19, tx_failed: 0, airtime_pct: 1, rx_bytes: 4820000, tx_bytes: 6190000, connected_sec: 289400 },
    { ifname: 'wlan0.1', band: '2.4 GHz', ssid: 'IoT_Guest', mac: '7c:9e:bd:65:43:21', hostname: 'garden-cam.lan', ip: '192.168.1.48', ipv6: '-', signal: -81, snr_db: 12, tx_mbps: 39, rx_mbps: 24, tx_bitrate: '39.0 MBit/s', tx_retries: 142, tx_failed: 2, airtime_pct: 5, rx_bytes: 812000000, tx_bytes: 94000000, connected_sec: 95400 }
  ];

  var ledOn = true;
  var demoAlert = (location.search || '').indexOf('demo_alert=1') !== -1;
  var storm = { broadcast: false, multicast: false };
  var btnMode = 'led_stealth';
  var cpuProfile = 'balanced';
  var txLimit = { tx24: 20, tx5: 23, live_24_dbm: 20, live_5_dbm: 23, eu_24_max: 20, eu_5_max: 23 };
  var health = {
    ok: !demoAlert,
    alerts: demoAlert ? ['Band steering daemon stopped', 'Wi-Fi: switched off, too hot', 'Settings in RAM only (/overlay not mounted)', 'Settings not put back after the installation', 'Rescue system damaged, no update before a repair'] : [],
    checks: { thermal_guard: true, temp_ok: true, watchdog: true, steerd: !demoAlert, mem_ok: true, overlay_ok: true }
  };
  var ndrRogueCount = demoAlert ? 1 : 0;
  var ndrServers = demoAlert ? ['192.168.1.1', '192.168.1.99'] : ['192.168.1.1'];
  var ndrEvents = demoAlert ? [{ ts: nowSec - 45, type: 'rogue_dhcp', severity: 'critical', detail: 'dhcp_srv=192.168.1.99' }] : [];

  var lastStepMs = Date.now();
  function stepState() {
    var nowMs = Date.now();
    if (nowMs - lastStepMs < 1000) return;
    lastStepMs = nowMs;
    tick++;
    var dlt = [1900000, 620000, 320000, 480000, 18000, 290000];
    stas.forEach(function (s, idx) {
      s.rx_bytes += Math.round(dlt[idx] * 0.4);
      s.tx_bytes += Math.round(dlt[idx] * 0.8);
      s.connected_sec += 2;
      if (idx === 0) s.signal = -52 + (tick % 3) - 1;
      if (idx === 5) s.signal = -81 + (tick % 4) - 2;
    });
    ethB += 4200000; w5B += 3300000; w2B += 450000;
  }

  function fastSnapshot() {
    stepState();
    return {
      thermal: { temp_c: 75 + (tick % 3), raw: 925, soc_temp_c: 71 + (tick % 2), rf24_temp_c: 81 + (tick % 2), rf5_temp_c: 83, low_c: 105, high_c: 110, guard_running: true },
      ppa: { backend: 'flowtable', lan_enabled: false, wan_enabled: false, route_hw: 0, route_sw: 0, hw_ratio_pct: 0 },
      ports: [
        { name: 'eth1', role: 'gswr', up: true, speed: 1000, duplex: 'Full', flaps: 2, last_flap: nowSec - 3 * 86400, state_sec: 3 * 86400 },
        { name: 'eth0_4', role: 'gswl', up: false, speed: 0, duplex: 'Half', flaps: 0, last_flap: 0, state_sec: 438910 }
      ],
      radios: [
        { ifname: 'wlan2.1', bssid: '58:d9:d5:00:00:2e', ssid: 'HomeWiFi_6', type: 'AP', channel: 36, freq: 5180, width: '80 MHz', band: '5 GHz', txpower: txLimit.live_5_dbm, noise_dbm: -94, channel_load_pct: 5, channel_util_pct: 7, airtime_pct: 6, airtime_eff_bps: 6186598, disconnections: 2, rx_dropped: 0, probe_resp_sent: 820, probe_resp_dropped: 15 },
        { ifname: 'wlan0.1', bssid: '58:d9:d5:00:00:28', ssid: 'HomeWiFi_6', type: 'AP', channel: 1, freq: 2412, width: '20 MHz', band: '2.4 GHz', txpower: txLimit.live_24_dbm, noise_dbm: -88, channel_load_pct: 11, channel_util_pct: 14, airtime_pct: 11, airtime_eff_bps: 1468006, disconnections: 1, rx_dropped: 0, probe_resp_sent: 960, probe_resp_dropped: 18 }
      ],
      stations: stas,
      system: { cpu_pct: 10 + (tick % 6), cpus: 3, cpu_freq_mhz: cpuProfile === 'eco' ? 150 : 800, cpu_min_mhz: cpuProfile === 'performance' ? 800 : (cpuProfile === 'eco' ? 150 : 600), cpu_max_mhz: 800, cpu_governor: cpuProfile === 'performance' ? 'performance' : 'conservative', load: '0.24 0.21 0.18', uptime_sec: 438910 + tick * 2, mem_total_kb: 121712, mem_avail_kb: 39312, overlay_tot_kb: 3072, overlay_use_kb: 1692, overlay_avl_kb: 1380, overlay_pct: '55%', services: { dropbear: true, uhttpd: true, rpcd: true, steerd: true, thermal: true, watchdog: true } },
      leds: { green_brightness: ledOn ? 1 : 0, green_trigger: ledOn ? 'default-on' : 'none', red_brightness: 0 },
      netdev: {
        eth1: { rx_bytes: Math.round(ethB * 0.45), tx_bytes: Math.round(ethB * 0.55), rx_fcs_err: 0, rx_drops: 0, tx_drops: 0 },
        eth0_4: { rx_bytes: 0, tx_bytes: 0, rx_fcs_err: 0, rx_drops: 0, tx_drops: 0 },
        'wlan2.1': { rx_bytes: Math.round(w5B * 0.35), tx_bytes: Math.round(w5B * 0.65) },
        'wlan0.1': { rx_bytes: Math.round(w2B * 0.5), tx_bytes: Math.round(w2B * 0.5) }
      },
      iperf3_running: false,
      ping: { gw_ip: '192.168.1.1', gw_ok: true, gw_rtt_ms: +(1.6 + (tick % 3) * 0.2).toFixed(1), gw_jitter_ms: 0.3, gw_loss_pct: 0, wan_target: '1.1.1.1', wan_ok: true, wan_rtt_ms: +(8.4 + (tick % 4) * 0.5).toFixed(1), wan_jitter_ms: 0.6, wan_loss_pct: 0 },
      health: health,
      rollback: { armed: false, remaining_sec: 0 },
      ndr: { arp_spoof_count: 0, rogue_dhcp_count: ndrRogueCount, dhcp_servers: ndrServers.slice(), dhcp_allow: dhcpAllow.slice(), events: ndrEvents.slice() },
      live_events: liveEvents.slice()
    };
  }

  var customBaseline = false;
  var liveEvents = [
    { ts: nowSec - 18, kind: 'sta_join', severity: 'info', detail: 'a4:83:e7:11:22:33 on 5 GHz (-52 dBm)' },
    { ts: nowSec - 95, kind: 'band_move', severity: 'info', detail: '34:23:ba:44:55:66: 2.4 GHz -> 5 GHz' },
    { ts: nowSec - 240, kind: 'dhcp_srv', severity: 'info', detail: 'DHCP server 192.168.1.1' },
    { ts: nowSec - 410, kind: 'arp_new', severity: 'info', detail: '192.168.1.24 (34:23:ba:44:55:66)' },
    { ts: nowSec - 600, kind: 'link_up', severity: 'info', detail: 'eth1 cable link back, 1000 Mb/s Full' },
    { ts: nowSec - 612, kind: 'link_down', severity: 'warn', detail: 'eth1 cable link lost (drop 2)' }
  ];

  var dhcpAllow = [];
  var neighbors = [{ ifname: 'wlan2.1', bssid: '58:d9:d5:00:01:02', ssid: 'HomeWiFi_6', channel: 44, op_class: 128, phy_type: 14 }];
  var pausedMacs = [];
  var totpEnabled = false, totpSecret = 'JBSWY3DPEHPK3PXP';
  var fleetPeers = [{ id: '192.168.1.8:443', name: 'Studio AP', host: '192.168.1.8', port: 443, has_token: true, has_pin: true }, { id: '192.168.1.7:443', name: 'Attic AP', host: '192.168.1.7', port: 443, has_token: true, has_pin: false }];
  var auditRows = [{ ts: nowSec - 120, action: 'setRadioConfig', detail: 'band=24g ch=11 ht=VHT20 tx=14' }];
  var knownMacs = ['a4:83:e7:11:22:33'];
  var steering = { enable: true, en_btm: true, dot11r: false, dot11k: false, lrssi_5: -75, lrssi_2: -67, rssi_delta: 7, td_enable: true, td_rssi_5g: -75 };
  var wifiSched = { enabled: false, target: 'guest', off_hour: 0, on_hour: 7, networks: {} };
  var radioCfg = {
    '5g': { channel: '36', htmode: 'VHT80', mode: 'anacax', txpower: 16, min_txpower: 8, max_txpower: 16, country: 'FR', disabled: false },
    '24g': { channel: '1', htmode: 'VHT20', mode: 'gnax', txpower: 14, min_txpower: 8, max_txpower: 14, country: 'FR', disabled: false }
  };
  var primarySsids = {
    '5g': { section: 'radio1_0', ssid: 'HomeWiFi_6', encryption: 'psk3-mixed-aes', disabled: false, hidden: false, isolate: false, maxassoc: 48 },
    '24g': { section: 'radio0_0', ssid: 'HomeWiFi_6', encryption: 'psk2-aes', disabled: false, hidden: false, isolate: false, maxassoc: 64 }
  };
  var macFilter = {
    radio1_0: { mode: 'disabled', macs: [] },
    radio0_0: { mode: 'disabled', macs: [] },
    radio1_1: { mode: 'disabled', macs: [] },
    radio0_1: { mode: 'disabled', macs: [] }
  };
  var multiPsk = {
    radio1_0: { section: 'radio1_0', enabled: false, supported: false, encryption: 'psk3-mixed-aes', entries: [] },
    radio0_0: { section: 'radio0_0', enabled: true, supported: true, encryption: 'psk2-aes', entries: [{ id: 1, label: 'Guest_Tablet', mac: '00:00:00:00:00:00', key_len: 14 }] },
    radio1_1: { section: 'radio1_1', enabled: false, supported: true, encryption: 'psk2-aes', entries: [] },
    radio0_1: { section: 'radio0_1', enabled: false, supported: true, encryption: 'psk2-aes', entries: [] }
  };
  var lanCfg = { proto: 'static', ipaddr: '192.168.1.7', netmask: '255.255.255.0', gateway: '192.168.1.1', dns: '192.168.1.1' };
  var ipv6Cfg = { mode: 'slaac', enabled: true, ip6addr: '', ip6gw: '' };
  var vlanCfg = { enabled: true, trunk_port: 'lan0', lan0_trunkflag: true, lan0_vlanid: 1, lan1_trunkflag: false, lan1_vlanid: 10, mgr_vlan: 1, pvid: 1, vlanlist: '1 10' };
  var guestNets = { radio0_1: { ssid: 'IoT_Guest', isolate: true } }, guestIso = { nets: {}, allow_hosts: ['192.168.1.10'] };
  var addedNets = ['radio0_1', 'radio1_1', 'radio0_2', 'radio1_2', 'radio0_3', 'radio1_3', 'radio0_4', 'radio0_5', 'radio0_6'];
  addedNets.forEach(function (x) { guestIso.nets[x] = { block: x === 'radio0_1', local_only: false }; });
  var ssidVlans = { radio1_0: 1, radio0_0: 1, radio0_1: 10, radio1_1: 10 };
  var ssidDisabled = { radio1_0: false, radio0_0: false, radio0_1: false, radio1_1: true };
  var acmeCfg = {
    binary_present: true, enabled: false, staging: true, domain: 'ap.example.com', email: '',
    provider: 'cloudflare', zone_id: '', webhook_url: '', renew_days: 30, propagation_sec: 20,
    has_token: false, running: false, status: null
  };
  var tlsCert = {
    ok: true, subject: 'CN=i29-ap.lan', issuer: 'CN=i29-ap.lan',
    san: 'DNS:i29-ap.lan', not_before: '2026-12-01 00:00:00', not_after: '2028-12-01 00:00:00',
    days_left: 719, self_signed: true, spki_sha256: 'sha256//Hl4x7sEwBmAzCoj/O5o4pQXAnwjlqKpHVghJfGu+dL4='
  };
  // The two ways of use, as mode_methods.lua keeps them: the one that is left waits with its settings
  var apMode = { saved: true, lan_proto: 'static', lan_ip: '192.168.1.7', lan_mask: '255.255.255.0', lan_gw: '192.168.1.1', lan_dns: '192.168.1.1' };
  var rtMode = { saved: false, wan_port: 'lan0', wan_proto: 'dhcp', wan_ip: '', wan_mask: '255.255.255.0', wan_gw: '', wan_dns: '', wan_vlan: 0, lan_vlan: 0, pppoe_user: '', pppoe_pass_set: false, lan_ip: '192.168.10.1', lan_mask: '255.255.255.0', ipv6: true, wan_admin: false, dhcp_start: 100, dhcp_limit: 150 };
  var clMode = { saved: false, wifi_band: '5g', wifi_ssid: '', wifi_sec: 'psk2', wifi_key_set: false, sockets: 'lan1', wan_proto: 'dhcp', wan_ip: '', wan_mask: '255.255.255.0', wan_gw: '', wan_dns: '', lan_ip: '192.168.10.1', lan_mask: '255.255.255.0', ipv6: true, wan_admin: false, dhcp_start: 100, dhcp_limit: 150 };
  var modeNow = 'ap', wizardDone = true;
  function devMode() {
    var rt = modeNow !== 'ap', cl = modeNow === 'client', own = cl ? clMode : rt ? rtMode : apMode;
    return {
      mode: modeNow, wan_ifname: cl ? 'wifi-' + clMode.wifi_band : rt ? rtMode.wan_port : 'lan1', wan_proto: (cl ? clMode : rtMode).wan_proto, lan_proto: rt ? 'static' : apMode.lan_proto, lan_ip: own.lan_ip, lan_mask: own.lan_mask,
      dhcp_enabled: rt, dhcp_start: rtMode.dhcp_start, dhcp_limit: rtMode.dhcp_limit, wizard_done: wizardDone, pppoe_supported: true,
      vlans_on: false, gateway_port: rt ? undefined : 'lan0', profiles: { ap: Object.assign({}, apMode), router: Object.assign({}, rtMode), client: Object.assign({}, clMode) }
    };
  }

  var mqttCfg = {
    enabled: true, host: '192.168.1.20', port: 1883, username: 'i29', has_password: true, name: 'Tenda i29',
    interval_fast: 30, interval_slow: 300, consider_home: 180, trackers: 'all', allow: [],
    events: { client_join: true, client_leave: true, unknown_client: true, link_down: true, link_up: true, thermal: true, reboot: true, gateway_flap: false },
    commands: { led: true, guest_wifi: true, radio_24: true, radio_5: true, client_disconnect: true, client_block: false, config_backup: true, reboot: false },
    health: { enabled: true, weak_rssi: -80, reconnect_limit: 6 }
  };

  function respond(obj, method, args) {
    if (obj === 'session' && method === 'login') return { ubus_rpc_session: DEMO_SID };
    if (obj === 'i29pro' && method === 'getHealth') return health;
    if (obj === 'i29prod' && method === 'getFast') return fastSnapshot();
    if (obj === 'i29prod' && method === 'getHistory') return { count: hist.length, samples: hist.slice(-(args.limit || 120)) };
    if (obj === 'i29prod' && method === 'getStats') return { version: '2.6.0', uptime_sec: 14820 + tick * 2, rss_kb: 984, fast_ticks: 5210 + tick, med_ticks: 1302, slow_ticks: 494, prom_writes: 1302, prom_age_sec: 2, rpc_get_fast: 1180 + tick, rpc_get_history: 12, rpc_get_stats: 8, last_fast_ms: 4.8, avg_fast_ms: 5.1, last_med_ms: 142.0, hist_capacity: 2880, hist_count: 1440, hist_interval_sec: 30, idle_mode: false, fast_interval_ms: 2500, nl80211_zero_fork: true, fast_forks: 0, caps: { eip97: true, nl80211: true } };
    if (obj === 'i29prod' && method === 'getStory') {
      var midnight = new Date(); midnight.setHours(0, 0, 0, 0);
      return { mac: args.mac, known: true, events: [['join', '', -61, 1900], ['gone', 'silent', -84, 9000], ['move', '', -66, 21000], ['drop', 'silent', -79, 30000], ['join', '', -58, 70000], ['gone', 'left', -60, 99000]].map(function (e) {
        return { ts: Math.floor(Date.now() / 1000) - e[3], what: e[0], why: e[1], band: '5 GHz', signal: e[2] };
      }), days: [0, 1, 2, 3, 4, 5, 6].map(function (i) {
        var d = new Date(midnight.getTime() - i * 86400000 + 43200000);
        return { day: d.getFullYear() * 10000 + (d.getMonth() + 1) * 100 + d.getDate(), sec: i ? 61200 - i * 2900 : 24000, sec_5g: i ? 50000 - i * 5000 : 24000, joins: 2, drops: i === 2 ? 3 : 0, signal_avg: -60 - i, signal_min: -79 - i };
      }) };
    }
    if (obj === 'i29prod' && method === 'resetNdr') return { ok: true };
    if (obj === 'i29prod' && method === 'getHealth') return { ok: true, platform: 'owrt', alerts: [], checks: { thermal_guard: true, temp_ok: true, watchdog: true, steerd: true, mem_ok: true, overlay_ok: true } };
    if (obj === 'i29pro' && method === 'getFastStatus') return fastSnapshot();
    if (obj === 'i29pro' && method === 'getStatus') {
      var st = fastSnapshot();
      st.vlan = vlanCfg;
      st.ssids = [
        { section: 'radio1_0', band: '5 GHz', ifname: 'wlan2.1', ssid: primarySsids['5g'].ssid, disabled: !!ssidDisabled.radio1_0, encryption: primarySsids['5g'].encryption, isolate: false, vlanid: ssidVlans.radio1_0 },
        { section: 'radio0_0', band: '2.4 GHz', ifname: 'wlan0.1', ssid: primarySsids['24g'].ssid, disabled: !!ssidDisabled.radio0_0, encryption: primarySsids['24g'].encryption, isolate: false, vlanid: ssidVlans.radio0_0 }
      ].concat(addedNets.filter(function (x) { return guestNets[x]; }).map(function (x) {
        return { section: x, band: x[5] === '1' ? '5 GHz' : '2.4 GHz', ifname: (x[5] === '1' ? 'wlan2.' : 'wlan0.') + (Number(x[7]) + 1), ssid: guestNets[x].ssid, disabled: !!ssidDisabled[x], encryption: 'psk2+ccmp', isolate: guestNets[x].isolate, vlanid: ssidVlans[x] };
      }));
      st.wifi_tuning = { dtim_24g: 3, dtim_5g: 3, bss_24g: true, bss_5g: true, pmf_5g: true, beacon_int: 100, rts_threshold: 2347, fragm_threshold: 2346, short_preamble: true, max_inactivity: 900, wmm: true, uapsd: true };
      st.security = { sysctl_hardened: true, ratelimit_active: true, ssh_ratelimit_drops: 0, web_ratelimit_drops: 0, https_enabled: true, redirect_https: true, tls_key_type: 'ec', metrics_token_active: true, rps_enabled: true, ssh_keys: [{ type: 'ssh-ed25519', comment: 'admin@workstation' }], led_schedule: { enabled: true, off_hour: 23, on_hour: 7 }, tls_cert: tlsCert, acme: acmeCfg };
      st.known_macs = knownMacs.slice();
      st.paused_macs = pausedMacs.slice();
      st.steering = steering;
      st.wifi_schedule = wifiSched;
      st.radio_config = radioCfg;
      st.primary_ssids = primarySsids;
      st.mac_filter = macFilter;
      st.multi_psk = multiPsk;
      st.device_mode = devMode();
      return st;
    }
    if (obj === 'i29pro' && method === 'getRoamingEvents') return { events: [{ time: '22:41:10', band: '5 GHz', event: 'btm', hostname: 'phone-wifi6.lan', mac: '34:23:ba:44:55:66', ifname: 'wlan2.1', detail: 'BSS Transition accepted (-59 dBm)' }, { time: '22:18:04', band: '5 GHz', event: 'connected', hostname: 'studio-laptop.lan', mac: '3c:97:0e:aa:bb:cc', ifname: 'wlan2.1', detail: '802.11ax 80 MHz' }] };
    if (obj === 'i29pro' && method === 'getProcesses') return { total: 4, list: [{ pid: 2810, state: 'S', vm_rss_kb: 964, vm_size_kb: 1700, cmd: '/usr/sbin/i29prod' }, { pid: 2767, state: 'S', vm_rss_kb: 1392, vm_size_kb: 2352, cmd: '/usr/sbin/uhttpd -f -h /www' }, { pid: 1678, state: 'S', vm_rss_kb: 1364, vm_size_kb: 2324, cmd: '/sbin/rpcd -s /var/run/ubus/ubus.sock' }, { pid: 4191, state: 'S', vm_rss_kb: 2072, vm_size_kb: 3068, cmd: '/sbin/usteerd' }] };
    if (obj === 'i29pro' && (method === 'getLogs' || method === 'getDmesg')) return { lines: ['[demo] i29prod: started, nl80211, 0 forks in the fast loop', '[demo] hostapd: wlan2.1: AP-STA-CONNECTED a4:83:e7:11:22:33', '[demo] netifd: Network device \'lan0\' link is up'] };
    if (obj === 'i29pro' && method === 'getNetworkOverview') return { routes: [{ iface: 'br-lan', dest: '192.168.1.0', gateway: '0.0.0.0', mask: '255.255.255.0', metric: 0 }, { iface: 'br-lan', dest: '0.0.0.0', gateway: '192.168.1.1', mask: '0.0.0.0', metric: 0 }], routes6: [{ iface: 'br-lan', dest: 'fe80::/64', gateway: '-', metric: 256 }, { iface: 'br-lan', dest: 'fd00::/64', gateway: '-', metric: 256 }], arp: [{ ip: '192.168.1.1', mac: '00:11:32:99:88:77', hostname: 'gateway.lan', device: 'br-lan' }, { ip: '192.168.1.10', mac: 'a4:83:e7:11:22:33', hostname: 'workstation-pro.lan', device: 'br-lan' }], neigh6: [{ ip: 'fe80::1', mac: '00:11:32:99:88:77', hostname: 'gateway.lan', device: 'br-lan', state: 'REACHABLE', router: true }, { ip: 'fd00::10', mac: 'a4:83:e7:11:22:33', hostname: 'workstation-pro.lan', device: 'br-lan', state: 'STALE', router: false }], conntrack: { total: 12, max: 16384, entries: [{ proto: 'tcp', state: 'ESTABLISHED', src: '192.168.1.10', sport: 51204, dst: '1.1.1.1', dport: 443, packets: 420, bytes: 512000 }] }, interfaces: [{ name: 'lan', device: 'br-lan', ipaddr: lanCfg.ipaddr, netmask: lanCfg.netmask, proto: lanCfg.proto, gateway: lanCfg.gateway, dns: lanCfg.dns, ifname: 'eth1 eth0_4 wlan2.1 wlan0.1', macaddr: '58:d9:d5:00:00:01', ipv6_addrs: ['fd00::7/64', 'fe80::5ad9:d5ff:fe00:1/64'], rx_bytes: ethB * 0.45, rx_packets: 980000, tx_bytes: ethB * 0.55, tx_packets: 1120000 }], device_mode: devMode(), ipv6_config: ipv6Cfg, dns_services: { dnsmasq_running: devMode.dhcp_enabled, dnsmasq_enabled: devMode.dhcp_enabled, doh_running: false, doh_enabled: false, upstream_dns: lanCfg.dns }, static_hosts: [{ ip: lanCfg.ipaddr, names: 'i29-ap' }] };
    if (obj === 'i29pro' && method === 'getHardwareOverview') {
      return {
        gswip_storm: storm,
        button_mode: btnMode,
        tx_limit: txLimit,
        cpufreq: { profile: cpuProfile, governor: cpuProfile === 'performance' ? 'performance' : 'conservative', cur_mhz: cpuProfile === 'eco' ? 150 : 800, min_mhz: cpuProfile === 'performance' ? 800 : (cpuProfile === 'eco' ? 150 : 600), max_mhz: 800, avail_mhz: [150, 600, 800] },
        rf_thermals: { soc_c: 76, rf24_c: 82, rf5_c: 83 },
        gswip_macs: [{ mac: 'a4:83:e7:11:22:33', port: 0, port_label: 'Wi-Fi / PPA', ip: '192.168.1.10', hostname: 'workstation-pro.lan', age: 4, is_static: false }, { mac: '00:11:32:99:88:77', port: 15, port_label: 'eth1 (Uplink)', ip: '192.168.1.1', hostname: 'gateway.lan', age: 1, is_static: false }]
      };
    }
    if (obj === 'i29pro' && method === 'getFirewallOverview') return { defaults: { input: 'ACCEPT', output: 'ACCEPT', forward: 'ACCEPT', syn_flood: true }, zones: [{ name: 'lan', network: 'lan', input: 'ACCEPT', output: 'ACCEPT', forward: 'ACCEPT', masq: false }], forwardings: [], rules: [{ name: 'SSH_RateLimit', src: 'lan', proto: 'tcp', dest_port: '22', target: 'RETURN (6/min)' }], ratelimit_raw: 'Chain i29_ratelimit: 0 dropped', synflood_raw: 'SYN flood protection: active' };
    if (obj === 'i29pro' && method === 'getSystemOverview') return { hostname: 'i29-ap', timezone: 'CET-1CEST,M3.5.0,M10.5.0/3', log_size_kb: 128, log_ip: '', log_port: 514, log_proto: 'udp', ntp_enabled: true, ntp_servers: '0.openwrt.pool.ntp.org 1.openwrt.pool.ntp.org', cron: ['*/5 * * * * /usr/sbin/i29-health-guard.sh'], webhook_url_set: false, webhook_preview: '', nas_backup: { enabled: true, key_set: true, key_type: 'ssh-ed25519', key_tail: 'q7Xn0dDemo42', exporter: true, last_pull: Math.floor(Date.now() / 1000) - 3600 }, services: [{ name: 'dropbear', enabled: true, running: true, protected: true }, { name: 'uhttpd', enabled: true, running: true, protected: true }, { name: 'rpcd', enabled: true, running: true, protected: true }, { name: 'i29prod', enabled: true, running: true, protected: false }, { name: 'usteer', enabled: true, running: true, protected: false }, { name: 'i29-thermal', enabled: true, running: true, protected: true }] };
    if (obj === 'i29pro' && method === 'getRadioSurvey') return { ok: true, radio0: [{ channel: 1, freq: 2412, in_use: false, busy_pct: 22, noise_dbm: -88 }, { channel: 6, freq: 2437, in_use: true, busy_pct: 12, noise_dbm: -90 }, { channel: 11, freq: 2462, in_use: false, busy_pct: 41, noise_dbm: -84 }], radio1: [{ channel: 36, freq: 5180, in_use: true, busy_pct: 4, noise_dbm: -92 }] };
    if (obj === 'i29pro' && method === 'getAutoChannel') return { ok: true, enabled: false };
    if (obj === 'i29pro' && method === 'setAutoChannel') return { ok: true, enabled: !!args.enabled };
    if (obj === 'i29pro' && method === 'getTrafficSummary') return { ok: true, flows: 24, total_bytes: 5842000, categories: [{ name: 'HTTPS/QUIC', flows: 14, bytes: 4120000 }, { name: 'MQTT/IoT', flows: 2, bytes: 1480000 }, { name: 'DNS', flows: 6, bytes: 182000 }, { name: 'NTP', flows: 2, bytes: 60000 }], clients: [{ ip: '192.168.1.10', flows: 12, bytes: 3900000 }] };
    if (obj === 'i29pro' && method === 'getModeStatus') return { ok: true, mode: modeNow, sta_supported: true, wpa_supplicant: true, link: modeNow === 'client' ? { connected: true, ssid: clMode.wifi_ssid, freq: clMode.wifi_band === '5g' ? (window.clFreq || 5180) : 2437, signal: -54, ip: '192.168.1.57' } : undefined };
    if (obj === 'i29pro' && method === 'getDhcpLeases') return { ok: true, active: [], static: [] };
    if (obj === 'i29pro' && method === 'manageDhcpLease') return { ok: true, action: args.action || 'add' };
    if (obj === 'i29pro' && method === 'scanRf') {
      if (args.band === '24g') {
        return {
          channels: [{ channel: 1, count: 2, max_signal: -71 }, { channel: 11, count: 1, max_signal: -82 }],
          aps: [
            { ssid: 'HomeWiFi_6', channel: 1, freq: 2412, signal: -71, bssid: 'de:ad:be:ef:00:01' },
            { ssid: 'Neighbor_24G', channel: 11, freq: 2462, signal: -82, bssid: '00:11:22:33:44:66' }
          ],
          evil_twins: [{ ssid: 'HomeWiFi_6', bssid: 'de:ad:be:ef:00:01', channel: 1, freq: 2412, signal: -71 }]
        };
      }
      return { channels: [{ channel: 36, count: 1, max_signal: -48 }, { channel: 52, count: 2, max_signal: -76 }], aps: [{ ssid: 'Neighbor_5G', channel: 52, freq: 5260, signal: -76, bssid: '00:11:22:33:44:55' }], evil_twins: [] };
    }
    if (obj === 'i29pro' && method === 'runDiag') return { ok: true, output: 'PING ' + (args.target || '1.1.1.1') + ': 56 data bytes\n64 bytes: seq=0 ttl=57 time=3.21 ms\n64 bytes: seq=1 ttl=57 time=3.08 ms\n64 bytes: seq=2 ttl=57 time=3.14 ms\n--- 0% packet loss (demo) ---' };
    if (obj === 'i29pro' && method === 'setLed') { if (args.mode !== 'locate') ledOn = args.mode === 'on'; return { ok: true }; }
    if (obj === 'i29pro' && method === 'setStormControl') { storm = { broadcast: !!args.broadcast, multicast: !!args.multicast }; return { ok: true }; }
    if (obj === 'i29pro' && method === 'setButtonAction') { btnMode = args.mode || 'led_stealth'; return { ok: true }; }
    if (obj === 'i29pro' && method === 'manageKnownMacs') {
      if (args.action === 'clear') knownMacs = [];
      else if (args.action === 'add' && args.mac) knownMacs.push(String(args.mac).toLowerCase());
      else if (args.action === 'approve_all' || args.action === 'approve_current') knownMacs = stas.map(function (s) { return s.mac; });
      return { ok: true, count: knownMacs.length };
    }
    if (obj === 'i29pro' && method === 'setBandSteering') {
      steering = { enable: !!args.enable, en_btm: !!args.en_btm, dot11r: steering.dot11r, dot11k: steering.dot11k, lrssi_5: args.lrssi_5 || -75, lrssi_2: args.lrssi_2 || -67, rssi_delta: args.rssi_delta || 7, td_enable: steering.td_enable, td_rssi_5g: steering.td_rssi_5g };
      return { ok: true };
    }
    if (obj === 'i29pro' && method === 'setWifiSchedule') {
      if (/^radio[01]_\d$/.test(args.target)) {
        if (args.enabled) wifiSched.networks[args.target] = { off_hour: Number(args.off_hour), on_hour: Number(args.on_hour) };
        else delete wifiSched.networks[args.target];
      } else wifiSched = { enabled: !!args.enabled, target: args.target === 'all' ? 'all' : 'guest', off_hour: Number(args.off_hour), on_hour: Number(args.on_hour), networks: wifiSched.networks };
      return { ok: true, wifi_schedule: wifiSched };
    }
    if (obj === 'i29pro' && method === 'setSsidEnabled') {
      var ssec = String(args.section || '');
      if (['radio0_0', 'radio1_0'].concat(addedNets).indexOf(ssec) < 0) return { ok: false, error: 'Invalid SSID section' };
      ssidDisabled[ssec] = !(args.enabled === true);
      if (ssec === 'radio0_0') primarySsids['24g'].disabled = ssidDisabled[ssec];
      if (ssec === 'radio1_0') primarySsids['5g'].disabled = ssidDisabled[ssec];
      return { ok: true, section: ssec, enabled: args.enabled === true, guard_armed: true };
    }
    if (obj === 'i29pro' && method === 'configureGuestSsid') {
      var gs = (args.band === '5g' ? 'radio1_' : 'radio0_') + (args.slot || 1);
      if (addedNets.indexOf(gs) < 0) return { ok: false, error: 'Invalid network number' };
      if (args.remove) {
        delete guestNets[gs]; delete ssidVlans[gs]; delete ssidDisabled[gs]; delete macFilter[gs]; delete multiPsk[gs];
        guestIso.nets[gs] = { block: false, local_only: false };
        return { ok: true, section: gs, removed: true, guard_armed: true };
      }
      if (args.enabled) {
        if (!args.key && !guestNets[gs]) return { ok: false, error: 'Invalid WPA2 key (8-63 chars, no single quote)' };
        guestNets[gs] = { ssid: args.ssid, isolate: args.isolate !== false };
        ssidVlans[gs] = Number(args.vlanid) || 1;
      }
      ssidDisabled[gs] = !args.enabled;
      if (args.block_lan !== undefined) guestIso.nets[gs].block = !!args.enabled && args.block_lan;
      if (args.local_only !== undefined) guestIso.nets[gs].local_only = !!args.enabled && args.local_only;
      if (!multiPsk[gs]) multiPsk[gs] = { section: gs, enabled: false, supported: true, encryption: 'psk2-aes', entries: [] };
      if (args.allow_hosts !== undefined) guestIso.allow_hosts = String(args.allow_hosts).split(/[ ,]+/).filter(Boolean);
      return { ok: true, section: gs, enabled: !!args.enabled, guard_armed: true };
    }
    if (obj === 'i29pro' && method === 'setPrimarySsid') {
      var pb = args.band === '24g' ? '24g' : '5g';
      primarySsids[pb] = Object.assign({}, primarySsids[pb], { ssid: args.ssid, encryption: args.encryption, hidden: !!args.hidden, isolate: !!args.isolate, disabled: !!args.disabled, maxassoc: Number(args.maxassoc) || 64, rekey: args.rekey });
      return { ok: true, guard_armed: true };
    }
    if (obj === 'i29pro' && method === 'setRadioConfig') {
      var rb = args.band === '24g' ? '24g' : '5g';
      radioCfg[rb] = Object.assign({}, radioCfg[rb], { channel: String(args.channel || 'auto'), htmode: args.htmode, txpower: Number(args.txpower) || 14, country: args.country || 'FR' }, args.mode ? { mode: args.mode } : {});
      return { ok: true, guard_armed: true };
    }
    if (obj === 'i29pro' && method === 'setMacFilter') {
      macFilter[args.section || 'radio1_0'] = { mode: args.mode || 'disabled', macs: String(args.macs || '').split(/[\s,;]+/).filter(Boolean) };
      return { ok: true, guard_armed: true };
    }
    if (obj === 'i29pro' && method === 'manageMultiPsk') {
      var secM = args.section || 'radio0_0', slotM = multiPsk[secM];
      if (!slotM) return { ok: false, error: 'Invalid slot' };
      if (args.action === 'clear') { slotM.entries = []; slotM.enabled = false; return { ok: true, count: 0 }; }
      if (args.action === 'delete') {
        slotM.entries = slotM.entries.filter(function (x) { return x.id !== Number(args.id); }).map(function (x, idx) { return Object.assign({}, x, { id: idx + 1 }); });
        slotM.enabled = slotM.entries.length > 0;
        return { ok: true, count: slotM.entries.length, hot_reloaded: true };
      }
      if (!slotM.supported) return { ok: false, error: 'WPA2-PSK required' };
      slotM.entries.push({ id: slotM.entries.length + 1, label: args.label || 'Guest', mac: (args.mac || '00:00:00:00:00:00').toLowerCase(), key_len: String(args.key || '').length });
      slotM.enabled = true;
      return { ok: true, count: slotM.entries.length, hot_reloaded: true };
    }
    if (obj === 'i29pro' && method === 'setLanConfig') {
      lanCfg = { proto: args.proto || 'static', ipaddr: args.ipaddr || lanCfg.ipaddr, netmask: args.netmask || lanCfg.netmask, gateway: args.gateway || '', dns: args.dns || lanCfg.dns };
      return { ok: true, guard_armed: true };
    }
    if (obj === 'i29pro' && method === 'setIpv6Config') {
      ipv6Cfg = { mode: args.mode || 'slaac', enabled: args.mode !== 'disabled', ip6addr: args.ip6addr || '', ip6gw: args.ip6gw || '' };
      return { ok: true, mode: ipv6Cfg.mode, guard_armed: true };
    }
    if (obj === 'i29pro' && method === 'setHttpsRedirect') {
      return { ok: true, redirect_https: !!args.enabled, guard_armed: true };
    }
    if (obj === 'i29pro' && method === 'setQvlanConfig') {
      vlanCfg = {
        enabled: !!args.enabled,
        trunk_port: (args.lan0_trunk && args.lan1_trunk) ? 'both' : (args.lan0_trunk ? 'lan0' : 'lan1'),
        lan0_trunkflag: args.lan0_trunk !== false,
        lan0_vlanid: Number(args.lan0_vlanid) || 1,
        lan1_trunkflag: !!args.lan1_trunk,
        lan1_vlanid: Number(args.lan1_vlanid) || 1,
        mgr_vlan: Number(args.mgr_vlan) || 1,
        pvid: Number(args.pvid) || 1,
        vlanlist: String(args.vlanlist || '1').replace(/,/g, ' ').trim()
      };
      if (args.ssid_vlans) ssidVlans = Object.assign({}, ssidVlans, args.ssid_vlans);
      return { ok: true, guard_armed: true, vlan: vlanCfg };
    }
    if (obj === 'i29pro' && method === 'setAcmeConfig') {
      acmeCfg = Object.assign({}, acmeCfg, {
        enabled: !!args.enabled,
        staging: !!args.staging,
        domain: args.domain || acmeCfg.domain,
        email: args.email || '',
        provider: args.provider || 'cloudflare',
        zone_id: args.zone_id || '',
        webhook_url: args.webhook_url || '',
        propagation_sec: Number(args.propagation_sec) || 20,
        has_token: acmeCfg.has_token || !!(args.api_token && args.api_token.length)
      });
      return { ok: true, acme: acmeCfg };
    }
    if (obj === 'i29pro' && method === 'runAcmeRenew') {
      tlsCert = {
        ok: true, subject: 'CN=' + acmeCfg.domain, issuer: "CN=Let's Encrypt R10",
        san: 'DNS:' + acmeCfg.domain, not_before: '2026-12-13 00:00:00', not_after: '2027-03-13 00:00:00',
        days_left: 89, self_signed: false, spki_sha256: 'sha256//tqxuj+UoLqpUQAUYoGlXVuJNHVTCxGDcWtkFfHAexTM='
      };
      acmeCfg.status = { ok: true, stage: 'installed', action: 'issued', message: 'Certificate issued and installed', days_left: 89 };
      return { ok: true, started: true };
    }
    if (obj === 'i29pro' && method === 'setDeviceMode') {
      window.lastMode = args;
      var to = args.mode === 'router' ? rtMode : args.mode === 'client' ? clMode : apMode;
      if (to === clMode && modeNow === 'ap' && args.sockets !== 'lan1' && !args.force) return { ok: false, reason: 'gateway_side', port: 'lan0', error: 'The box is on the socket LAN0' };
      if (to === clMode && args.wifi_sec !== 'none' && !args.wifi_key && !(clMode.wifi_key_set && clMode.wifi_ssid === args.wifi_ssid)) return { ok: false, reason: 'wifi_key', error: 'Type the password of the Wi-Fi network to join' };
      if (to === rtMode && modeNow === 'ap' && args.wan_port !== 'lan0' && !args.force) return { ok: false, reason: 'gateway_side', port: 'lan0', error: 'The box is on the socket LAN0' };
      if (to !== apMode && /^192\.168\.1\./.test(args.lan_ip)) return { ok: false, reason: 'same_subnet', network: '192.168.1.7/24', error: 'The same network on both sides' };
      Object.keys(to).forEach(function (k) { if (args[k] !== undefined) to[k] = args[k]; });
      if (args.pppoe_pass) rtMode.pppoe_pass_set = true;
      if (to === clMode) clMode.wifi_key_set = args.wifi_sec !== 'none';
      to.saved = true;
      modeNow = args.mode;
      return { ok: true, mode: modeNow, guard_armed: true, remaining_sec: 300, target_ip: to === apMode && to.lan_proto === 'dhcp' ? undefined : to.lan_ip };
    }
    if (obj === 'i29pro' && method === 'getStaDetails') {
      var st = stas.find(function (x) { return x.mac === (args.mac || '').toLowerCase(); }) || stas[0];
      var is5 = st.band === '5 GHz';
      return {
        ok: true, mac: st.mac, ifname: st.ifname,
        phy_mode: is5 ? 'Wi-Fi 6 (802.11ax)' : 'Wi-Fi 4 (802.11n)',
        phy_mode_id: is5 ? 4 : 2, operating_std: is5 ? 'a n ac ax' : 'b g n',
        nss: is5 ? 2 : 1, cbw_mhz: is5 ? 80 : 20, he_supported: is5,
        he_widths: is5 ? '20MHz,80MHz,160MHz' : '', he_160_capable: is5,
        retrans_count: st.tx_retries || 4, retry_count: 18, failed_retrans: st.tx_failed || 0,
        key_mgmt: is5 ? 'WPA3-SAE' : 'WPA2-PSK', snr_chains: '0 32 0 34',
        dl_rate_mbps: st.tx_mbps || 1201, ul_rate_mbps: st.rx_mbps || 1080.9
      };
    }
    if (obj === 'i29pro' && method === 'getRadioAdvanced') {
      return {
        ok: true,
        radios: {
          '5g': { ifname: 'wlan2.1', channel: Number(radioCfg['5g'].channel) || 36, freq: 5180, bw_mhz: 80, noise_dbm: -102, bss_load_pct: 7, tx_ant: 2, rx_ant: 2, dfs_chan: false, failsafe_chan: 'UNSPECIFIED', dfs_radar_events: [], vap_agg_pkts: 1391168, vap_ack_fail: 218288, vap_retrans: 65572, vap_rx_errors: 0, vap_mcast_tx: 188226 },
          '24g': { ifname: 'wlan0.1', channel: Number(radioCfg['24g'].channel) || 1, freq: 2412, bw_mhz: 20, noise_dbm: -93, bss_load_pct: 5, tx_ant: 2, rx_ant: 2, dfs_chan: false, failsafe_chan: 'UNSPECIFIED', dfs_radar_events: [], vap_agg_pkts: 312040, vap_ack_fail: 9120, vap_retrans: 1412, vap_rx_errors: 0, vap_mcast_tx: 12040 }
        }
      };
    }
    if (obj === 'i29pro' && method === 'steerStation') {
      var target = stas.find(function (x) { return x.mac === (args.mac || '').toLowerCase(); });
      if (target && args.target_ifname) {
        target.ifname = args.target_ifname;
        target.band = args.target_ifname === 'wlan2.1' ? '5 GHz' : '2.4 GHz';
      }
      return { ok: true, output: 'OK', target_bssid: '58:d9:d5:00:00:2e', target_channel: args.target_ifname === 'wlan2.1' ? 36 : 11 };
    }
    if (obj === 'i29pro' && method === 'managePausedMacs') {
      var pm = String(args.mac || '').toLowerCase();
      if (args.action === 'clear') pausedMacs = [];
      else if (args.action === 'pause' && pm && pausedMacs.indexOf(pm) === -1) pausedMacs.push(pm);
      else if (args.action === 'resume' && pm) pausedMacs = pausedMacs.filter(function (x) { return x !== pm; });
      auditRows.unshift({ ts: Math.floor(Date.now() / 1000), action: 'managePausedMacs', detail: (args.action || '') + ' ' + (pm || 'all') });
      return { ok: true, paused_macs: pausedMacs.slice() };
    }
    if (obj === 'i29pro' && method === 'getTotpStatus') {
      return { ok: true, enabled: totpEnabled, pending: false };
    }
    if (obj === 'i29pro' && method === 'manageTotp') {
      if (args.action === 'setup') return { ok: true, secret: totpSecret, otpauth_uri: 'otpauth://totp/i29%20Pro:i29-ap?secret=' + totpSecret + '&issuer=i29%20Pro' };
      if (args.action === 'enable') { totpEnabled = true; auditRows.unshift({ ts: Math.floor(Date.now() / 1000), action: 'manageTotp', detail: 'action=enable' }); return { ok: true, enabled: true }; }
      if (args.action === 'verify') return { ok: true, enabled: totpEnabled, verified: true };
      if (args.action === 'disable') { totpEnabled = false; return { ok: true, enabled: false }; }
      return { ok: false };
    }
    if (obj === 'i29pro' && method === 'getMqtt') {
      var nowS = Math.round(Date.now() / 1000);
      return { ok: true, installed: true, platform: 'owrt', config: mqttCfg, status: mqttCfg.enabled ? {
        state: 'connected', reason: '', since: nowS - 3 * 3600 - 1260, broker: mqttCfg.host, port: mqttCfg.port, client_id: 'i29_58d9d5000001',
        device_id: 'i29_58d9d5000001', sent: 18452 + tick * 3, refused: 0, last_publish: nowS - 2, queued_events: 0, version: '1.0.0',
        trackers: 6, named_trackers: 4,
        health: mqttCfg.health && mqttCfg.health.enabled ? [
          { mac: '7c:9e:bd:65:43:21', rssi: -81, reconnects_24h: 7, problem: 3 },
          { mac: 'cc:50:e3:12:34:56', rssi: -68, reconnects_24h: 1, problem: 0 }
        ] : undefined,
        recent: [
          { topic: 'i29/i29_58d9d5000001/state', size: 612, at: nowS - 2 },
          { topic: 'i29/i29_58d9d5000001/client/3c970eaabbcc/attr', size: 171, at: nowS - 2 },
          { topic: 'i29/i29_58d9d5000001/client/3423ba445566', size: 4, at: nowS - 64 },
          { topic: 'i29/i29_58d9d5000001/event', size: 96, at: nowS - 64 },
          { topic: 'i29/i29_58d9d5000001/info', size: 189, at: nowS - 240 },
          { topic: 'homeassistant/device/i29_58d9d5000001/config', size: 11887, at: nowS - 3 * 3600 - 1260 }
        ] } : { state: 'off' } };
    }
    if (obj === 'i29pro' && method === 'setMqtt') {
      ['enabled', 'host', 'port', 'username', 'name', 'interval_fast', 'interval_slow', 'consider_home', 'trackers', 'events', 'commands', 'health'].forEach(function (k) { if (args[k] !== undefined) mqttCfg[k] = args[k]; });
      if (args.password) mqttCfg.has_password = true;
      mqttCfg.allow = String(args.allow || '').split(/\s+/).filter(Boolean);
      return { ok: true };
    }
    if (obj === 'i29pro' && method === 'testMqtt') return args.host ? { ok: true, ms: 4 } : { ok: false, error: 'Invalid broker address' };
    if (obj === 'i29pro' && method === 'mqttAction') { if (args.action === 'remove') mqttCfg.enabled = false; return { ok: true }; }
    if (obj === 'i29pro' && method === 'getAuditLog') {
      return { ok: true, entries: auditRows.slice() };
    }
    if (obj === 'i29pro' && method === 'manageFleetPeers') {
      if (args.action === 'code') return { ok: true, host: '192.168.1.6', code: 'i29-1-MTkyLjE2OC4xLjYKNDQzCmRlbW8' };
      if (args.action === 'add_code') {
        window.lastFleetCode = args.code;
        if (!/^i29-1-[\w-]{20,}$/.test(args.code || '')) return { ok: false, error: 'This is not a whole pairing code: copy it again' };
        args = { action: 'add', host: '192.168.1.10', port: 443, name: 'i29-cellar', pin: 'sha256//tqxuj+UoLqpUQAUYoGlXVuJNHVTCxGDcWtkFfHAexTM=' };
      }
      if ((args.action === 'add' || args.action === 'set_pin') && !/^sha256\/\/[A-Za-z0-9+\/]{43}=$/.test(args.pin || '')) return { ok: false, error: 'Invalid SPKI pin' };
      if (args.action === 'set_pin') {
        fleetPeers.forEach(function (x) { if (x.id === args.id) x.has_pin = true; });
      } else if (args.action === 'add' && args.host) {
        var pid = args.host + ':' + (args.port || 443);
        fleetPeers = fleetPeers.filter(function (x) { return x.id !== pid; });
        fleetPeers.push({ id: pid, name: args.name || args.host, host: args.host, port: Number(args.port) || 443, has_token: true, has_pin: true });
      } else if (args.action === 'delete') {
        fleetPeers = fleetPeers.filter(function (x) { return x.id !== args.id; });
      } else if (args.action === 'clear') fleetPeers = [];
      return { ok: true, peers: fleetPeers.slice() };
    }
    if (obj === 'i29pro' && method === 'pollFleetPeers') {
      return { ok: true, peers: fleetPeers.map(function (p) { if (!p.has_pin) return { id: p.id, name: p.name, host: p.host, port: p.port, online: false, error: 'pin_required' }; return { id: p.id, name: p.name, host: p.host, port: p.port, online: true, temp_c: 72, cpu_pct: 8, clients: 4, ch5: '44', ch24: '6' }; }) };
    }
    if (obj === 'i29pro' && method === 'setWizardDone') {
      wizardDone = (args.done !== false);
      return { ok: true, wizard_done: wizardDone };
    }
    if (obj === 'i29pro' && method === 'manageNdr') {
      if (args.action === 'trust_dhcp' && args.ip && dhcpAllow.indexOf(args.ip) === -1) dhcpAllow.push(args.ip);
      else if (args.action === 'clear_allow') dhcpAllow = [];
      if (args.action === 'reset' || args.action === 'trust_dhcp') { ndrRogueCount = 0; ndrEvents = []; }
      auditRows.unshift({ ts: Math.floor(Date.now() / 1000), action: 'manageNdr', detail: (args.action || 'reset') + ' ' + (args.ip || '') });
      return { ok: true, dhcp_allow: dhcpAllow.slice() };
    }
    if (obj === 'i29pro' && method === 'auditClientsHe') {
      var cliAudit = stas.map(function (s) {
        var is5 = s.band === '5 GHz';
        return {
          mac: s.mac, ifname: s.ifname, band: s.band, ip: s.ip, hostname: s.hostname,
          phy_mode: is5 ? 'Wi-Fi 6 (802.11ax)' : 'Wi-Fi 4 (802.11n)',
          nss: is5 ? 2 : 1, cbw_mhz: is5 ? 80 : 20, he_160_capable: is5,
          key_mgmt: is5 ? 'WPA3-SAE' : 'WPA2-PSK', dl_rate_mbps: s.tx_mbps
        };
      });
      return {
        ok: true,
        summary: { total: stas.length, wifi6: 4, wifi5: 0, wifi4: 2, he160: 4, wpa3: 4, mimo2x2: 4, total_5g: 4, he160_5g: 4, recommend_160: true },
        clients: cliAudit
      };
    }
    if (obj === 'i29pro' && method === 'manageNeighbors') {
      if (args.action === 'add' && args.bssid && args.ssid) {
        var bLow = String(args.bssid).toLowerCase();
        var ifn = args.ifname || 'wlan2.1';
        neighbors = neighbors.filter(function (n) { return !(n.ifname === ifn && n.bssid === bLow); });
        neighbors.push({ ifname: ifn, bssid: bLow, ssid: args.ssid, channel: Number(args.channel) || 36, op_class: 128, phy_type: 14 });
      } else if (args.action === 'delete') {
        var db = String(args.bssid || '').toLowerCase();
        neighbors = neighbors.filter(function (n) { return !(n.ifname === args.ifname && n.bssid === db); });
      } else if (args.action === 'sync_fleet') {
        var fleetMac = '02:00:00:00:01:24', addedN = 0;
        if (!neighbors.some(function (n) { return n.bssid === fleetMac; })) {
          neighbors.push({ ifname: 'wlan0.1', bssid: fleetMac, ssid: 'HomeWiFi_6', channel: 6, op_class: 81, phy_type: 14 });
          addedN = 1;
        }
        auditRows.unshift({ ts: Math.floor(Date.now() / 1000), action: 'manageNeighbors', detail: 'sync_fleet' });
        return { ok: true, peers_polled: fleetPeers.filter(function (p) { return p.has_pin; }).length, added: addedN, neighbors: neighbors.slice() };
      }
      if (args.action !== 'list') auditRows.unshift({ ts: Math.floor(Date.now() / 1000), action: 'manageNeighbors', detail: (args.action || '') + ' ' + (args.bssid || '') });
      return { ok: true, neighbors: neighbors.slice() };
    }
    if (obj === 'i29pro' && method === 'setTxPowerLimit') {
      var t24 = Number(args.tx24) || 0, t5 = Number(args.tx5) || 0;
      txLimit = { tx24: t24, tx5: t5, live_24_dbm: t24 || 28, live_5_dbm: t5 || 26, eu_24_max: 20, eu_5_max: 23 };
      auditRows.unshift({ ts: Math.floor(Date.now() / 1000), action: 'setTxPowerLimit', detail: '24g=' + t24 + ' 5g=' + t5 });
      return { ok: true, tx24: t24, tx5: t5, live_24_dbm: txLimit.live_24_dbm, live_5_dbm: txLimit.live_5_dbm };
    }
    if (obj === 'i29pro' && method === 'setCpuProfile') {
      cpuProfile = args.profile || 'balanced';
      var mhz = cpuProfile === 'eco' ? 150 : 800;
      auditRows.unshift({ ts: Math.floor(Date.now() / 1000), action: 'setCpuProfile', detail: 'profile=' + cpuProfile });
      return { ok: true, profile: cpuProfile, governor: cpuProfile === 'performance' ? 'performance' : 'conservative', cur_mhz: mhz, min_mhz: cpuProfile === 'performance' ? 800 : (cpuProfile === 'eco' ? 150 : 600) };
    }
    if (obj === 'i29pro' && method === 'saveConfigBaseline') {
      customBaseline = true;
      auditRows.unshift({ ts: Math.floor(Date.now() / 1000), action: 'saveConfigBaseline', detail: 'saved=7' });
      return { ok: true, saved: 7, baseline_ts: Math.floor(Date.now() / 1000) };
    }
    if (obj === 'i29pro' && method === 'getConfigDiff') {
      return {
        ok: true,
        has_custom_baseline: customBaseline,
        baseline_ts: customBaseline ? Math.floor(Date.now() / 1000) : null,
        files: [
          { file: '/etc/config/wireless', baseline: customBaseline ? '/etc/i29pro_baseline/wireless.base' : '/rom/etc/config/wireless', added: 2, removed: 1, lines: ["- option txpower '30'", "+ option txpower '16'", "+ option key '***REDACTED***'"] },
          { file: '/etc/config/dropbear', baseline: customBaseline ? '/etc/i29pro_baseline/dropbear.base' : '/rom/etc/config/dropbear', added: 1, removed: 1, lines: ["- option PasswordAuth 'on'", "+ option PasswordAuth 'off'"] }
        ]
      };
    }
    return { ok: true };
  }

  // ?owrt=1: the image as it is, as its rpcd plugin answers (getStatus.caps and the settings that it adds or refuses).
  // Without it: every control of the page is open, those that the image keeps closed too.
  var owrt = /[?&]owrt=1/.test(location.search || '');
  var OW = {
    caps: {
      router_mode: true, router_on: false, ap_on: true, wan_mac: false, wmm_switch: false, uapsd_switch: false, modes: false, frag: false, rts: false, more_networks: false, btm_switch: false, acs: false, he160: false, air_stats: false, updates: false, tx_scale: false,
      snmp: false, acme: false, fleet: false, night_channel: false, client_mode: false, radius: false, csa: false, radar: false, country: false,
      cpufreq: true, qos: true, button_reboot: true, wifi_added: true, max_clients: 64, more_clients: true,
      trials: { csa: 'off', rts: 'off', modes: 'off', networks: 'off', night_channel: 'off', radar: 'off', uapsd: 'off', beamforming: 'off', address_first: 'off', snmp: 'off', fleet: 'off', acme: 'off', client: 'off' }
    },
    ports: [{ iface: 'lan0', mode: 'auto', up: true, speed: 1000, duplex: 'full' }, { iface: 'lan1', mode: 'auto', up: false, speed: 0, duplex: '-' }],
    uplink: { enabled: false, ip1: '192.168.1.1', ip2: '', interval_s: 60, action: 'alert', fails_before_action: 3, wifi_off: false },
    webTimeout: 0,
    steer: false,
    utc: '+0000', tz: 'GMT0',
    lb: { enabled: false, max_clients: 64, kick_below_rssi: -82 },
    rates: {},
    cpu: 'default',
    snmp: { installed: true, enabled: false, running: false, description: 'i29 Pro', sys_location: '', ro_community: '' }
  };
  // &demo_trials=1: what a trial opens (a line in /etc/i29pro_trials.conf, a parameter of the driver)
  if (/[?&]demo_trials=1/.test(location.search || '')) ['modes', 'wmm_switch', 'uapsd_switch', 'rts', 'more_networks', 'radar', 'country', 'snmp', 'fleet', 'acme', 'client_mode'].forEach(function (c) { OW.caps[c] = true; });
  var ROUTER = { setDhcpPool: 1, setWanMacClone: 1, managePortForward: 1, manageDhcpLease: 1 };   // what a router has
  var REFUSED = { setDhcpPool: 1, setWanMacClone: 1, managePortForward: 1, manageDhcpLease: 1, setSnmpConfig: 1, setRadiusSsid: 1, setAcmeConfig: 1 };
  function owrtAnswer(m, a, body) {
    if (m === 'setSnmpConfig' && OW.caps.snmp) { window.lastSnmp = a; OW.snmp = { installed: true, enabled: !!a.enabled, running: !!a.enabled, description: a.description, sys_location: a.sys_location, ro_community: a.ro_community }; return a.enabled && !a.ro_community ? { ok: false, error: 'Choose a community: 8 to 32 letters, digits, - or _' } : { ok: true }; }
    if (m === 'getStatus') { OW.caps.router_on = modeNow !== 'ap'; OW.caps.ap_on = !OW.caps.router_on; OW.caps.wan_mac = modeNow === 'router'; }
    if (m === 'setWanMacClone' && modeNow === 'client') return { ok: false, error: 'Not available while the i29 is a client' };
    if (REFUSED[m] && !(modeNow !== 'ap' && ROUTER[m])) return { ok: false, error: 'Not available on this access point' };
    if (m === 'setLanPortSpeed') { OW.ports.forEach(function (x) { if (x.iface === a.iface) x.mode = a.mode; }); return { ok: true, guard_armed: true }; }
    if (m === 'setUplinkWatchdog') { OW.uplink = { enabled: !!a.enabled, ip1: a.ip1, ip2: a.ip2, interval_s: Math.max(60, a.interval_s || 60), action: a.action || 'alert', fails_before_action: a.fails_before_action || 3, wifi_off: false, state: a.enabled ? 'up' : undefined };
      if (a.enabled && a.ip1 === '192.0.2.1') { OW.uplink.state = 'down'; OW.uplink.wifi_off = a.action === 'wifi_off'; } // an address of the documentation: nobody answers
      return { ok: true }; }
    if (m === 'setWebTimeout') { OW.webTimeout = a.timeout_s; return { ok: true, timeout_s: a.timeout_s }; }
    if (m === 'setLoadBalance') { OW.lb = { enabled: !!a.enabled, max_clients: a.max_clients, kick_below_rssi: a.kick_below_rssi }; return { ok: true }; }
    if (m === 'getQosConfig') return { ok: true, nets: OW.rates };
    if (m === 'setQosConfig') { OW.rates[a.section] = { down_kbps: a.down_kbps, up_kbps: a.up_kbps, dev_down_kbps: a.dev_down_kbps, dev_up_kbps: a.dev_up_kbps, on_air: a.section !== 'radio0_1', live: a.section !== 'radio0_1' }; window.lastRates = a; return { ok: true, section: a.section }; }
    if (m === 'getExtendedStatus') return { guest_iso: Object.assign({}, guestIso), conntrack_count: 142, conntrack_max: 7680, conntrack: [], mounts: [{ dev: '/dev/ubi0_1', total_kb: 41200, used_kb: 1944, avail_kb: 39256, use_pct: '5%', mount: '/overlay' }], port_forwards: [], lan_ports: OW.ports, uplink: OW.uplink, web_timeout_s: OW.webTimeout, load_balance: OW.lb, snmp: OW.snmp };
    if (m === 'checkFirmwareImage') return { ok: true, size: 11796480, sha256: '5f1d3c0a5f1d3c0a5f1d3c0a5f1d3c0a5f1d3c0a5f1d3c0a5f1d3c0a5f1d3c0a', board: 'tenda,i29' };
    if (m === 'setCpuProfile') OW.cpu = a.profile;
    if (m === 'setWifiTuning') window.lastTuning = a;
    if (m === 'setTrial') {
      var opens = { csa: ['csa'], rts: ['rts'], modes: ['modes', 'wmm_switch'], networks: ['more_networks'], night_channel: ['night_channel'], uapsd: [], beamforming: [], address_first: [], snmp: ['snmp'], fleet: ['fleet'], acme: ['acme'] }[a.name];
      if (!opens) return { ok: false, error: 'This system has no trial of this name' };
      opens.forEach(function (c) { OW.caps[c] = !!a.on; });
      OW.caps.trials[a.name] = a.name === 'uapsd' || a.name === 'beamforming' ? 'restart' : a.on ? 'on' : 'off';
      return { ok: true, name: a.name, state: OW.caps.trials[a.name] };
    }
    if (m === 'setMaxClients') { OW.caps.max_clients = a.max_clients; return { ok: true, max_clients: a.max_clients }; }
    if (m === 'setBandSteering') { OW.steer = !!a.enable; window.lastSteer = a; }
    if (m === 'restoreBackup') return { ok: true, entries: 12, guard_armed: true, replaced: [{ radio: 'radio1', option: 'channel', from: '100', to: '36' }] };
    if (m === 'setSystemSettings') { OW.tz = a.timezone; OW.utc = a.timezone === 'GMT0' ? '+0000' : '-0330'; return { ok: true }; }
    if (m === 'getSystemOverview') body = Object.assign({}, body, { timezone: OW.tz });
    if (!body) return body;
    body = JSON.parse(JSON.stringify(body));   // the open demo keeps its own values
    // What the wave600 driver and the 6.12 kernel do not give: noise, airtime, retries, bytes received from a client
    (body.stations || []).forEach(function (s) {
      ['rx_bytes', 'tx_retries', 'tx_failed', 'snr_db', 'airtime_pct', 'airtime_eff_bps'].forEach(function (k) { delete s[k]; });
    });
    if (Array.isArray(body.radios)) body.radios.forEach(function (r) {
      Object.keys(r).forEach(function (k) { if (['ifname', 'bssid', 'ssid', 'type', 'channel', 'freq', 'width', 'band', 'txpower'].indexOf(k) < 0) delete r[k]; });
    });
    if (body.thermal) { body.thermal.low_c = 110; body.thermal.high_c = 115; delete body.thermal.rf24_temp_c; delete body.thermal.rf5_temp_c; }
    if (body.live_events) body.live_events.forEach(function (e) { e.detail = e.detail.replace('eth1', 'lan0'); });
    if (m === 'getStats') { body.version = '2.9.0'; body.caps = { eip97: false, nl80211: true }; }
    if (m === 'getRadioAdvanced') Object.keys(body.radios).forEach(function (b) {
      var r = body.radios[b]; body.radios[b] = { ifname: r.ifname, channel: r.channel, freq: r.freq, bw_mhz: r.bw_mhz, tx_ant: r.tx_ant, rx_ant: r.rx_ant, dfs_chan: false, dfs_radar_events: [] };
    });
    if (body.system && body.system.cpus) { body.system.cpus = 4; body.system.commit = '0123456789abcdef0123456789abcdef01234567'; }
    if (body.ports) body.ports.forEach(function (x) { x.name = x.name === 'eth1' ? 'lan0' : (x.name === 'eth0_4' ? 'lan1' : x.name); });
    if (m === 'getStatus') {
      body.caps = OW.caps; body.web_timeout_s = OW.webTimeout; body.utc_offset = OW.utc;
      body.steering = Object.assign({}, body.steering, { backend: 'usteer', enable: OW.steer, lrssi_2: -60, lrssi_5: -85 });
      ['5g', '24g'].forEach(function (b) { body.primary_ssids[b].maxassoc = Math.min(64, body.primary_ssids[b].maxassoc); });
    }
    if (m === 'getHardwareOverview') {
      body.rf_thermals = { soc_c: body.rf_thermals.soc_c };
      body.gswip_macs.forEach(function (x, i) { x.port_label = i ? 'lan0' : 'wlan2.1'; });
    }
    if (m === 'getHardwareOverview') Object.assign(body.cpufreq, { available: true, throttled: false }, OW.cpu === 'default' ? { profile: 'default', governor: 'userspace', min_mhz: 150 } : {});
    if (m === 'getSystemOverview') body.services = [
      { name: 'i29-thermal', enabled: true, running: true }, { name: 'i29prod', enabled: true, running: true }, { name: 'usteer', enabled: true, running: true },
      { name: 'sysctl', enabled: true, running: false, oneshot: true }, { name: 'uhttpd', enabled: true, running: true, protected: true }
    ];
    return body;
  }

  var origFetch = window.fetch.bind(window);
  window.fetch = function (url, opts) {
    if (url === '/ubus' && opts && opts.body) {
      var req = JSON.parse(opts.body), p = req.params || [], m = p[2], a = p[3] || {};
      var extra = null;
      if (m === 'getExtendedStatus') extra = { guest_iso: Object.assign({}, guestIso), conntrack_count: 142, conntrack_max: 2048, conntrack: [{ proto: 'tcp', src: '192.168.1.10', dst: '1.1.1.1', dport: '443', state: 'ESTABLISHED' }], mounts: [{ dev: '/dev/mtdblock7', total_kb: 3072, used_kb: 1944, avail_kb: 1128, use_pct: '63%', mount: '/overlay' }], dhcp_pool: { enabled: true, start: 100, limit: 150, leasetime: '12h' }, wan_mac: '', port_forwards: [] };
      else if (m === 'getQosConfig') extra = { ok: true, nets: {} };
      else if (m === 'setRadiusSsid') {
        Object.assign(primarySsids[a.band], { encryption: 'wpa2', auth_server: a.auth_server, auth_port: a.auth_port });
        extra = { ok: true, band: a.band, demo: true };
      }
      else if (m === 'setDhcpPool' || m === 'managePortForward' || m === 'setWanMacClone' || m === 'setLanPortSpeed' || m === 'setQosConfig' || m === 'factoryReset' || m === 'checkFirmwareImage' || m === 'applyFirmwareUpgrade' || m === 'setUplinkWatchdog' || m === 'setWebTimeout' || m === 'setLoadBalance' || m === 'setSnmpConfig' ) extra = { ok: true, demo: true };
      else if (m === 'getFirmwareUpgrade') extra = { ok: true, running: false, failed: false };
      else if (m === 'setSettingsCopy') {
        health.alerts = health.alerts.filter(function (x) { return x.indexOf('not put back') === -1; });
        extra = { ok: true, reboot: a.action === 'retry' };
      }
      var body = extra !== null ? extra : respond(p[1], m, a);
      if (owrt) body = owrtAnswer(m, a, body);
      return Promise.resolve(new Response(JSON.stringify({ jsonrpc: '2.0', id: req.id || 1, result: [0, body] }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' }
      }));
    }
    if (url === '/cgi-bin/fw-download') return Promise.resolve(new Response('i29 Pro demo: no system here\n', {
      status: 200,
      headers: { 'Content-Disposition': 'attachment; filename="i29-pro-0123456.bin"', 'X-Image-Sha256': '9eb9d3257adc7f9fd997dc673d92c56f2d0d0b05dd993f559cebc30d114c5640' }
    }));
    return origFetch(url, opts);
  };
})();
