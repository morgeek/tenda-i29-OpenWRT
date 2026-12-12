'use strict';
'require view';
'require rpc';
'require poll';
'require ui';

var callGetStatus = rpc.declare({
	object: 'i29pro',
	method: 'getStatus'
});

var callSetLed = rpc.declare({
	object: 'i29pro',
	method: 'setLed',
	params: [ 'mode' ]
});

function fmtBytes(b) {
	if (b == null) return '-';
	if (b >= 1073741824) return (b / 1073741824).toFixed(2) + ' GiB';
	if (b >= 1048576) return (b / 1048576).toFixed(1) + ' MiB';
	if (b >= 1024) return (b / 1024).toFixed(0) + ' KiB';
	return b + ' B';
}

function fmtDur(sec) {
	sec = Number(sec) || 0;
	var d = Math.floor(sec / 86400);
	var h = Math.floor((sec % 86400) / 3600);
	var m = Math.floor((sec % 3600) / 60);
	var s = sec % 60;
	if (d > 0) return d + 'd ' + h + 'h ' + m + 'm';
	if (h > 0) return h + 'h ' + m + 'm';
	if (m > 0) return m + 'm ' + s + 's';
	return s + 's';
}

function badge(text, bg, fg) {
	return E('span', {
		style: 'display:inline-block;padding:2px 8px;border-radius:10px;font-size:11px;font-weight:600;margin:2px 4px 2px 0;background:' + bg + ';color:' + (fg || '#fff')
	}, text);
}

function kpiCard(title, value, sub, accent) {
	return E('div', {
		style: 'flex:1 1 200px;background:#fff;border:1px solid #e0e0e0;border-left:4px solid ' + accent + ';border-radius:4px;padding:12px 14px;box-shadow:0 1px 2px rgba(0,0,0,.04);'
	}, [
		E('div', { style: 'font-size:11px;text-transform:uppercase;color:#666;letter-spacing:.4px;' }, title),
		E('div', { style: 'font-size:22px;font-weight:700;margin:4px 0;color:#222;' }, value),
		E('div', { style: 'font-size:12px;color:#555;' }, sub)
	]);
}

function renderDashboard(data) {
	var th = data.thermal || {};
	var ppa = data.ppa || {};
	var sys = data.system || {};
	var ports = Array.isArray(data.ports) ? data.ports : [];
	var radios = Array.isArray(data.radios) ? data.radios : [];
	var stations = Array.isArray(data.stations) ? data.stations : [];
	var ssids = Array.isArray(data.ssids) ? data.ssids : [];
	var vlan = data.vlan || {};
	var leds = data.leds || {};
	var svcs = sys.services || {};

	var tempC = th.temp_c;
	var tempAccent = (tempC == null) ? '#777' : (tempC >= 100 ? '#c62828' : (tempC >= 85 ? '#ef6c00' : '#2e7d32'));
	var tempVal = (tempC != null) ? (tempC + ' °C') : 'N/A';
	var tempSub = 'Thresholds ' + (th.low_c || 105) + '–' + (th.high_c || 110) + ' °C • Guard: ' + (th.guard_running ? 'active' : 'inactive');

	var ppaOn = ppa.lan_enabled && ppa.wan_enabled;
	var ppaVal = ppaOn ? 'ACTIVE (HW)' : (ppa.lan_enabled ? 'LAN only' : 'INACTIVE');
	var ppaSub = 'LAN ' + (ppa.lan_max || 0) + ' / WAN ' + (ppa.wan_max || 0) + ' • Collisions: ' + ((ppa.lan_collisions || 0) + (ppa.wan_collisions || 0));

	var c5 = 0, c24 = 0;
	stations.forEach(function(s) {
		if (s.band === '5 GHz') c5++; else c24++;
	});
	var staVal = String(stations.length) + ' client' + (stations.length === 1 ? '' : 's');
	var staSub = '5 GHz: ' + c5 + ' • 2.4 GHz: ' + c24;

	var memPct = sys.mem_total_kb ? Math.round(((sys.mem_total_kb - sys.mem_avail_kb) * 100) / sys.mem_total_kb) : 0;
	var memVal = Math.round((sys.mem_avail_kb || 0) / 1024) + ' / ' + Math.round((sys.mem_total_kb || 0) / 1024) + ' MiB';
	var memSub = 'Used: ' + memPct + '% • Free overlay: ' + ((sys.overlay_avl_kb || 0) / 1024).toFixed(2) + ' MiB';

	var kpis = E('div', { style: 'display:flex;flex-wrap:wrap;gap:12px;margin:12px 0 18px 0;' }, [
		kpiCard('Radio Temperature', tempVal, tempSub, tempAccent),
		kpiCard('Intel PPA Offload', ppaVal, ppaSub, ppaOn ? '#1565c0' : '#ef6c00'),
		kpiCard('Wi-Fi 6 Clients', staVal, staSub, '#00838f'),
		kpiCard('Free RAM & Flash', memVal, memSub, '#4527a0')
	]);

	// Ethernet + Radio cards
	var portRows = ports.map(function(p) {
		return E('tr', { class: 'tr' }, [
			E('td', { class: 'td' }, E('strong', {}, p.name + ' (' + p.role + ')')),
			E('td', { class: 'td' }, p.up ? badge('UP', '#2e7d32') : badge('DOWN', '#757575')),
			E('td', { class: 'td' }, p.up ? (p.speed + ' Mbps ' + p.duplex) : '-')
		]);
	});

	var radioRows = radios.map(function(r) {
		return E('tr', { class: 'tr' }, [
			E('td', { class: 'td' }, E('strong', {}, r.band + ' (' + r.ifname + ')')),
			E('td', { class: 'td' }, r.ssid || '-'),
			E('td', { class: 'td' }, 'Ch ' + (r.channel || '-') + ' • ' + (r.width || '-')),
			E('td', { class: 'td' }, (r.txpower != null ? r.txpower + ' dBm' : '-'))
		]);
	});

	var infraRow = E('div', { style: 'display:flex;flex-wrap:wrap;gap:16px;margin-bottom:18px;' }, [
		E('div', { class: 'cbi-section', style: 'flex:1 1 280px;margin:0;' }, [
			E('h3', {}, 'Ethernet Ports (Hardware Switch)'),
			E('table', { class: 'table' }, [
				E('tr', { class: 'tr table-titles' }, [
					E('th', { class: 'th' }, 'Interface'),
					E('th', { class: 'th' }, 'State'),
					E('th', { class: 'th' }, 'Link')
				])
			].concat(portRows))
		]),
		E('div', { class: 'cbi-section', style: 'flex:2 1 380px;margin:0;' }, [
			E('h3', {}, 'Intel Wave Wi-Fi 6 Radios'),
			E('table', { class: 'table' }, [
				E('tr', { class: 'tr table-titles' }, [
					E('th', { class: 'th' }, 'Band'),
					E('th', { class: 'th' }, 'SSID'),
					E('th', { class: 'th' }, 'Channel / Width'),
					E('th', { class: 'th' }, 'TX Power')
				])
			].concat(radioRows))
		])
	]);

	// Stations sorted: 5 GHz first, then strongest signal
	var sortedSta = stations.slice().sort(function(a, b) {
		if (a.band !== b.band) return a.band === '5 GHz' ? -1 : 1;
		return (b.signal || -999) - (a.signal || -999);
	});

	var staRows = sortedSta.map(function(s) {
		var sig = s.signal != null ? s.signal : -99;
		var sigColor = sig >= -60 ? '#2e7d32' : (sig >= -75 ? '#ef6c00' : '#c62828');
		return E('tr', { class: 'tr' }, [
			E('td', { class: 'td' }, s.band === '5 GHz' ? badge('5G', '#1565c0') : badge('2.4G', '#00796b')),
			E('td', { class: 'td' }, s.ip || '-'),
			E('td', { class: 'td', style: 'font-family:monospace;font-size:12px;' }, s.mac),
			E('td', { class: 'td' }, badge(sig + ' dBm', sigColor)),
			E('td', { class: 'td' }, fmtBytes(s.rx_bytes) + ' / ' + fmtBytes(s.tx_bytes)),
			E('td', { class: 'td' }, String(s.tx_retries || 0) + ' / ' + String(s.tx_failed || 0)),
			E('td', { class: 'td' }, fmtDur(s.connected_sec))
		]);
	});

	var staSection = E('div', { class: 'cbi-section', style: 'margin-bottom:18px;' }, [
		E('h3', {}, 'Connected Wi-Fi 6 Stations (' + stations.length + ')'),
		stations.length ? E('table', { class: 'table' }, [
			E('tr', { class: 'tr table-titles' }, [
				E('th', { class: 'th' }, 'Band'),
				E('th', { class: 'th' }, 'IP'),
				E('th', { class: 'th' }, 'MAC'),
				E('th', { class: 'th' }, 'Signal'),
				E('th', { class: 'th' }, 'RX / TX'),
				E('th', { class: 'th' }, 'Retries / Failed'),
				E('th', { class: 'th' }, 'Uptime')
			])
		].concat(staRows)) : E('em', {}, 'No stations connected')
	]);

	// Multi-SSID & VLAN 802.1Q section
	var vlanSummary = 'qvlan trunk: ' + (vlan.enabled ? 'ACTIVE' : 'inactive') +
		' • Trunk port: ' + (vlan.trunk_port || 'eth1') +
		' • Mgmt VLAN: ' + (vlan.mgr_vlan || 1) +
		(vlan.vlanlist ? (' • Tags: ' + vlan.vlanlist) : '');

	var activeSlots = ssids.filter(function(x) { return !x.disabled; });
	var standbyCount = ssids.length - activeSlots.length;
	var ssidRows = activeSlots.map(function(x) {
		return E('tr', { class: 'tr' }, [
			E('td', { class: 'td' }, x.band === '5 GHz' ? badge('5G', '#1565c0') : badge('2.4G', '#00796b')),
			E('td', { class: 'td' }, x.section + ' (' + x.ifname + ')'),
			E('td', { class: 'td' }, E('strong', {}, x.ssid)),
			E('td', { class: 'td' }, x.encryption),
			E('td', { class: 'td' }, x.isolate ? badge('Isolated', '#ef6c00') : badge('Standard', '#455a64')),
			E('td', { class: 'td' }, String(x.vlanid || '-'))
		]);
	});

	var vlanSection = E('div', { class: 'cbi-section', style: 'margin-bottom:18px;' }, [
		E('h3', {}, 'Multi-SSID & 802.1Q VLAN'),
		E('p', { style: 'margin-bottom:8px;color:#444;' }, vlanSummary + ' • Standby slots available (IoT/Guest): ' + standbyCount),
		activeSlots.length ? E('table', { class: 'table' }, [
			E('tr', { class: 'tr table-titles' }, [
				E('th', { class: 'th' }, 'Band'),
				E('th', { class: 'th' }, 'UCI Slot'),
				E('th', { class: 'th' }, 'SSID'),
				E('th', { class: 'th' }, 'Encryption'),
				E('th', { class: 'th' }, 'AP Isolation'),
				E('th', { class: 'th' }, 'VLAN ID')
			])
		].concat(ssidRows)) : E('em', {}, 'No active SSID detected')
	]);

	// Services, Prometheus link & LEDs
	var svcBadges = [
		badge('Dropbear SSH', svcs.dropbear ? '#2e7d32' : '#c62828'),
		badge('LuCI uhttpd', svcs.uhttpd ? '#2e7d32' : '#c62828'),
		badge('rpcd', svcs.rpcd ? '#2e7d32' : '#c62828'),
		badge('Band Steer (steerd)', svcs.steerd ? '#2e7d32' : '#757575'),
		badge('Thermal Guard', svcs.thermal ? '#2e7d32' : '#c62828'),
		badge('ETH1 Watchdog', svcs.watchdog ? '#2e7d32' : '#757575'),
		badge('Tenda UI: ' + (svcs.tenda_ui ? 'ACTIVE' : 'DISABLED'), svcs.tenda_ui ? '#ef6c00' : '#37474f'),
		badge('Tenda Cloud: ' + (svcs.ucloud ? 'ACTIVE' : 'DISABLED'), svcs.ucloud ? '#c62828' : '#37474f')
	];

	var ledSection = E('div', { class: 'cbi-section' }, [
		E('h3', {}, 'System, Monitoring & Front LEDs'),
		E('p', { style: 'margin-bottom:8px;color:#444;' }, [
			'Uptime: ' + fmtDur(sys.uptime_sec) + ' • Load: ' + (sys.load || '-') +
			' • Linux CPUs: ' + (sys.cpus || 3) + ' (+1 MPEFW core) • ',
			E('a', { href: '/cgi-bin/metrics', target: '_blank', style: 'font-weight:600;' }, 'Prometheus / OpenMetrics (/cgi-bin/metrics)')
		]),
		E('div', { style: 'margin-bottom:12px;' }, svcBadges),
		E('div', { style: 'display:flex;align-items:center;gap:10px;flex-wrap:wrap;' }, [
			E('span', {}, 'Front LED: ' + (leds.green_brightness > 0 ? 'On (' + leds.green_trigger + ')' : 'Off')),
			E('button', {
				class: 'btn cbi-button cbi-button-apply',
				click: ui.createHandlerFn(this, function() {
					return callSetLed('on').then(refreshNow);
				})
			}, 'Turn Green LED On'),
			E('button', {
				class: 'btn cbi-button cbi-button-reset',
				click: ui.createHandlerFn(this, function() {
					return callSetLed('off').then(refreshNow);
				})
			}, 'Stealth Mode (LEDs Off)')
		])
	]);

	return E('div', {}, [kpis, infraRow, staSection, vlanSection, ledSection]);
}

var rootBox = null;
function refreshNow() {
	return callGetStatus().then(function(data) {
		if (rootBox) {
			var rendered = renderDashboard(data);
			rootBox.innerHTML = '';
			rootBox.appendChild(rendered);
		}
	});
}

return view.extend({
	load: function() {
		return callGetStatus();
	},
	render: function(data) {
		rootBox = E('div', { id: 'i29pro-dashboard' }, [ renderDashboard(data) ]);
		poll.add(refreshNow, 5);
		return E('div', { class: 'cbi-map' }, [
			E('h2', { name: 'content' }, _('Tenda i29 Pro — Hardware & Wi-Fi 6')),
			E('div', { class: 'cbi-map-descr' }, _('Real-time hardware telemetry (5s auto-refresh): Intel Wave radio temperature, PPA offload, Multi-SSID/VLAN and Wi-Fi 6 stations.')),
			rootBox
		]);
	},
	handleSaveApply: null,
	handleSave: null,
	handleReset: null
});
