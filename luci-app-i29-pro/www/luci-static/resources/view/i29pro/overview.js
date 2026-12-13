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

var callKickStation = rpc.declare({
	object: 'i29pro',
	method: 'kickStation',
	params: [ 'ifname', 'mac' ]
});

var callStartIperf3 = rpc.declare({
	object: 'i29pro',
	method: 'startIperf3'
});

var MAX_HIST = 60;
var history = { ts: [], eth1: [], w5g: [], w24g: [], temp: [] };
var prevSample = null;
var rootBox = null;

function txt(v) {
	return document.createTextNode(v == null ? '' : String(v));
}

function pushSample(data) {
	var now = Date.now();
	var nd = data.netdev || {};
	var cur = {
		ts: now,
		eth1: ((nd.eth1 && (nd.eth1.rx_bytes + nd.eth1.tx_bytes)) || 0),
		w5g:  ((nd['wlan2.1'] && (nd['wlan2.1'].rx_bytes + nd['wlan2.1'].tx_bytes)) || 0),
		w24g: ((nd['wlan0.1'] && (nd['wlan0.1'].rx_bytes + nd['wlan0.1'].tx_bytes)) || 0)
	};

	if (prevSample && now > prevSample.ts) {
		var dt = (now - prevSample.ts) / 1000.0;
		function mbps(a, b) {
			var d = a - b;
			if (d < 0) d = 0;
			return Number(((d * 8) / (dt * 1000000)).toFixed(2));
		}
		history.eth1.push(mbps(cur.eth1, prevSample.eth1));
		history.w5g.push(mbps(cur.w5g, prevSample.w5g));
		history.w24g.push(mbps(cur.w24g, prevSample.w24g));
	} else {
		history.eth1.push(0);
		history.w5g.push(0);
		history.w24g.push(0);
	}
	history.temp.push((data.thermal && data.thermal.temp_c != null) ? data.thermal.temp_c : 0);
	prevSample = cur;

	['eth1', 'w5g', 'w24g', 'temp'].forEach(function(k) {
		if (history[k].length > MAX_HIST) history[k].shift();
	});
}

function makeSparkSvg(seriesList, height, minY, unit) {
	var W = 420, H = height || 96, pad = 6;
	var maxVal = minY || 1;
	seriesList.forEach(function(s) {
		s.data.forEach(function(v) { if (v > maxVal) maxVal = v; });
	});
	var children = [];
	// Grid lines
	for (var g = 0; g <= 2; g++) {
		var gy = pad + ((H - 2 * pad) * g / 2);
		children.push(E('line', { x1: 0, y1: gy, x2: W, y2: gy, stroke: '#eceff1', 'stroke-width': 1 }));
	}
	seriesList.forEach(function(s) {
		var arr = s.data;
		if (arr.length < 2) return;
		var pts = arr.map(function(v, i) {
			var x = (i * W) / Math.max(1, MAX_HIST - 1);
			var y = H - pad - ((v / maxVal) * (H - 2 * pad));
			return x.toFixed(1) + ',' + y.toFixed(1);
		}).join(' ');
		children.push(E('polyline', {
			fill: 'none', stroke: s.color, 'stroke-width': 2, points: pts
		}));
	});
	var legend = seriesList.map(function(s) {
		var last = s.data.length ? s.data[s.data.length - 1] : 0;
		return E('span', { style: 'margin-right:12px;font-size:12px;color:#333;' }, [
			E('span', { style: 'display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px;background:' + s.color }),
			s.label + ': ', E('strong', {}, String(last) + ' ' + unit)
		]);
	});
	return E('div', {}, [
		E('div', { style: 'margin-bottom:6px;' }, legend),
		E('svg', { viewBox: '0 0 ' + W + ' ' + H, style: 'width:100%;height:' + H + 'px;display:block;background:#fafafa;border:1px solid #eceff1;border-radius:3px;' }, children)
	]);
}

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

	// Live Charts
	var chartsRow = E('div', { style: 'display:flex;flex-wrap:wrap;gap:16px;margin-bottom:18px;' }, [
		E('div', { class: 'cbi-section', style: 'flex:2 1 360px;margin:0;' }, [
			E('h3', {}, 'Live Throughput (5s Window)'),
			makeSparkSvg([
				{ label: 'eth1', color: '#1565c0', data: history.eth1 },
				{ label: '5 GHz', color: '#00838f', data: history.w5g },
				{ label: '2.4 GHz', color: '#ef6c00', data: history.w24g }
			], 92, 1, 'Mbps')
		]),
		E('div', { class: 'cbi-section', style: 'flex:1 1 260px;margin:0;' }, [
			E('h3', {}, 'Radio Temperature History'),
			makeSparkSvg([
				{ label: 'gPVT', color: tempAccent, data: history.temp }
			], 92, 110, '°C')
		])
	]);

	// Ethernet + Radio cards
	var portRows = ports.map(function(p) {
		return E('tr', { class: 'tr' }, [
			E('td', { class: 'td' }, E('strong', {}, [ txt((p.name || '-') + ' (' + (p.role || '-') + ')') ])),
			E('td', { class: 'td' }, p.up ? badge('UP', '#2e7d32') : badge('DOWN', '#757575')),
			E('td', { class: 'td' }, txt(p.up ? (p.speed + ' Mbps ' + p.duplex) : '-'))
		]);
	});

	var radioRows = radios.map(function(r) {
		return E('tr', { class: 'tr' }, [
			E('td', { class: 'td' }, E('strong', {}, [ txt((r.band || '-') + ' (' + (r.ifname || '-') + ')') ])),
			E('td', { class: 'td' }, txt(r.ssid || '-')),
			E('td', { class: 'td' }, txt('Ch ' + (r.channel || '-') + ' • ' + (r.width || '-'))),
			E('td', { class: 'td' }, txt(r.txpower != null ? r.txpower + ' dBm' : '-'))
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
		var hostLabel = (s.hostname && s.hostname !== '-') ? E('div', { style: 'font-size:11px;color:#555;' }, [ txt(s.hostname) ]) : '';
		return E('tr', { class: 'tr' }, [
			E('td', { class: 'td' }, s.band === '5 GHz' ? badge('5G', '#1565c0') : badge('2.4G', '#00796b')),
			E('td', { class: 'td' }, [ E('div', {}, [ txt(s.ip || '-') ]), hostLabel ]),
			E('td', { class: 'td', style: 'font-family:monospace;font-size:12px;' }, [ txt(s.mac || '-') ]),
			E('td', { class: 'td' }, badge(sig + ' dBm', sigColor)),
			E('td', { class: 'td' }, txt(fmtBytes(s.rx_bytes) + ' / ' + fmtBytes(s.tx_bytes))),
			E('td', { class: 'td' }, txt(String(s.tx_retries || 0) + ' / ' + String(s.tx_failed || 0))),
			E('td', { class: 'td' }, txt(fmtDur(s.connected_sec))),
			E('td', { class: 'td' }, E('button', {
				class: 'btn cbi-button',
				style: 'padding:2px 8px;font-size:11px;',
				click: ui.createHandlerFn(this, (function(st) {
					return function() {
						return callKickStation(st.ifname, st.mac).then(function() {
							ui.addNotification(null, E('p', {}, [ txt('Sent disassociate to ' + st.mac + ' on ' + st.ifname) ]), 'info');
							return refreshNow();
						});
					};
				})(s))
			}, 'Reconnect'))
		]);
	});

	var staSection = E('div', { class: 'cbi-section', style: 'margin-bottom:18px;' }, [
		E('h3', {}, 'Connected Wi-Fi 6 Stations (' + stations.length + ')'),
		stations.length ? E('table', { class: 'table' }, [
			E('tr', { class: 'tr table-titles' }, [
				E('th', { class: 'th' }, 'Band'),
				E('th', { class: 'th' }, 'IP / Host'),
				E('th', { class: 'th' }, 'MAC'),
				E('th', { class: 'th' }, 'Signal'),
				E('th', { class: 'th' }, 'RX / TX'),
				E('th', { class: 'th' }, 'Retries / Failed'),
				E('th', { class: 'th' }, 'Uptime'),
				E('th', { class: 'th' }, 'Action')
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
			E('td', { class: 'td' }, txt((x.section || '-') + ' (' + (x.ifname || '-') + ')')),
			E('td', { class: 'td' }, E('strong', {}, [ txt(x.ssid || '-') ])),
			E('td', { class: 'td' }, txt(x.encryption || '-')),
			E('td', { class: 'td' }, x.isolate ? badge('Isolated', '#ef6c00') : badge('Standard', '#455a64')),
			E('td', { class: 'td' }, txt(String(x.vlanid || '-')))
		]);
	});

	var vlanSection = E('div', { class: 'cbi-section', style: 'margin-bottom:18px;' }, [
		E('h3', {}, 'Multi-SSID & 802.1Q VLAN'),
		E('p', { style: 'margin-bottom:8px;color:#444;' }, [ txt(vlanSummary + ' • Standby slots available (IoT/Guest): ' + standbyCount) ]),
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

	// Services, Prometheus, iPerf3 & LEDs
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

	var iperfStatus = data.iperf3_running
		? badge('iPerf3 Server READY (:5201)', '#2e7d32')
		: E('button', {
			class: 'btn cbi-button',
			click: ui.createHandlerFn(this, function() {
				return callStartIperf3().then(function() {
					ui.addNotification(null, E('p', {}, '1-shot iPerf3 server started on port 5201. Run: iperf3 -c ' + location.hostname), 'info');
					return refreshNow();
				});
			})
		}, 'Start 1-Shot iPerf3 Server (:5201)');

	var ledSection = E('div', { class: 'cbi-section' }, [
		E('h3', {}, 'System, Diagnostics & Front LEDs'),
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
			}, 'Stealth Mode (LEDs Off)'),
			iperfStatus
		])
	]);

	return E('div', {}, [kpis, chartsRow, infraRow, staSection, vlanSection, ledSection]);
}

function refreshNow() {
	return callGetStatus().then(function(data) {
		pushSample(data);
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
		pushSample(data);
		rootBox = E('div', { id: 'i29pro-dashboard' }, [ renderDashboard(data) ]);
		poll.add(refreshNow, 5);
		return E('div', { class: 'cbi-map' }, [
			E('h2', { name: 'content' }, _('Tenda i29 Pro — Hardware & Wi-Fi 6')),
			E('div', { class: 'cbi-map-descr', style: 'display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;' }, [
				E('span', {}, _('Real-time hardware telemetry (5s auto-refresh): throughput, Intel Wave temperature, PPA offload, Multi-SSID/VLAN and Wi-Fi 6 stations.')),
				E('a', { href: '/pro/', class: 'btn cbi-button cbi-button-apply', style: 'text-decoration:none;' }, _('Open i29 Pro Fast UI → /pro/'))
			]),
			rootBox
		]);
	},
	handleSaveApply: null,
	handleSave: null,
	handleReset: null
});
