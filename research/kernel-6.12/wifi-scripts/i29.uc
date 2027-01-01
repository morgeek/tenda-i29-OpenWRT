'use strict';

// Tenda i29, Linux 6.12: what netifd's Wi-Fi handler does before it starts a radio. Added to wifi-scripts by
// research/kernel-6.12/port/apply.sh, for both Wi-Fi drivers.
//
// 1. Addresses. Neither driver knows an address for its radios: OpenWrt would then give the second network of every radio,
//    on every i29, the address 02:00:00:00:00:00. Same numbering as Tenda's system (its /lib/wifi/mac80211.sh), from the
//    address of the Ethernet port: +2 and up for 2.4 GHz (8), +11 and up for 5 GHz (5).
// 2. MaxLinear's driver ("mtlk") keeps the first interface of a radio for itself: it sends no beacon and drops the frames.
//    Tenda's system has one too (wlan0, wlan2, SSID "dump_ssid"). Here it is added on the fly, so that the settings, LuCI and
//    /pro/ only show real networks, and the first one really is on the air.
// 3. Beacon protection off unless asked for, with the port's driver (wave600_wifi, plan A) only. OpenWrt turns it on with
//    management frame protection (WPA3), but that driver neither announces it nor installs the beacon key: WPA3 phones then
//    reject or drop the network (seen on the i29, docs/reference/HW_FINDINGS_2026-12-20.md section 21). beacon_prot set in
//    /etc/config/wireless still wins. Not with MaxLinear's driver: there, on the simulated chip, the same change made a
//    WPA2 network of the other radio refuse its client (2026-12-21, cause not found); it keeps OpenWrt's default.
// 4. No RTS threshold in the settings ("rts" of the radio): OpenWrt only ever gives one to the driver, which keeps it until the
//    i29 restarts. A driver that has one is told to drop it.

import { log } from 'wifi.common';
import * as fs from 'fs';

const NONE = "00:00:00:00:00:00";

function read(path) {
	return trim(fs.readfile(path) ?? '');
}

function usable(mac) {
	return mac && mac != NONE && match(mac, /^[0-9a-fA-F]{2}(:[0-9a-fA-F]{2}){5}$/);
}

function ethernet_address() {
	let board = json(fs.readfile('/etc/board.json') ?? '{}');
	return filter([
		board.system?.label_macaddr,
		board.network?.lan?.macaddr,
		read('/sys/class/net/lan1/address'),
		read('/sys/class/net/eth0/address'),
	], usable)[0];
}

function add(mac, n) {
	let b = map(split(mac, ':'), (v) => hex(v));
	for (let i = 5; i > 2; i--) {
		n += b[i];
		b[i] = n % 256;
		n = int(n / 256);
	}
	return join(':', map(b, (v) => sprintf('%02x', v)));
}

function has_rts_threshold(phy) {
	let p = fs.popen(`iw phy ${phy} info`), text = p?.read('all') ?? '';
	p?.close();
	return index(text, 'RTS threshold:') >= 0;
}

export function prepare(data) {
	let config = data.config;
	let sys = `/sys/class/ieee80211/${data.phy}`;

	if (fs.basename(fs.readlink(sys + '/device/driver') ?? '') == 'wave600_wifi')
		for (let k, v in data.interfaces)
			if (v.config.beacon_prot == null)
				v.config.beacon_prot = false;

	if (config.rts == null && has_rts_threshold(data.phy))
		config.rts = 'off';

	if (read(sys + '/macaddress') == NONE && !config.macaddr_base) {
		let mac = ethernet_address();
		if (mac) {
			let high = config.band == '5g';
			config.macaddr_base = add(mac, high ? 11 : 2);
			config.num_global_macaddr = high ? 5 : 8;
		} else {
			log('No Ethernet address to number the Wi-Fi networks from');
		}
	}

	if (fs.basename(fs.readlink(sys + '/device/driver') ?? '') == 'mtlk' &&
	    length(filter(values(data.interfaces), (v) => v.config.mode == 'ap'))) {
		data.interfaces = {
			i29_base: {
				config: { mode: 'ap', ssid: 'i29-' + config.band, encryption: 'none', hidden: true, isolate: true },
				vlans: {}, stas: {},
			},
			...data.interfaces
		};
		// The firmware adds the BSS Load element itself
		for (let k, v in data.interfaces)
			v.config.bss_load_update_period = 0;
	}
};
