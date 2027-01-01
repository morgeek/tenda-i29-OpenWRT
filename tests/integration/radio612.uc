// Renders a radio of /etc/config/wireless with its networks, with OpenWrt's own Wi-Fi scripts: the part of hostapd's file that
// render612.uc does not write (standards, rates, width). Prints the file.
//   ucode -L DIR -L /usr/share/ucode radio612.uc RADIO        DIR holds a stand-in for the module nl80211, see settings612_it.sh
'use strict';
import * as uci from 'uci';
import * as fs from 'fs';
import { validate } from 'wifi.validate';

let radio = ARGV[0], phy = 'test-' + radio, c = uci.cursor();
function plain(d) {
	let r = {};
	for (let k, v in d)
		if (substr(k, 0, 1) != '.')
			r[k] = v;
	return r;
}
let dev = plain(c.get_all('wireless', radio));
validate('device', dev);
let nets = {};
c.foreach('wireless', 'wifi-iface', (s) => {
	if (s.device != radio || s.disabled == '1')
		return;
	let cfg = plain(s);
	validate('iface', cfg);
	cfg.ifname = 'wlan' + length(nets);
	cfg.macaddr = '02:00:00:00:00:0' + length(nets);
	nets[s['.name']] = { name: s['.name'], config: cfg, vlans: {}, stas: {} };
});
global.ubus = {
	list: () => [ 'hostapd' ],
	call: (object, method) => (method == 'config_set') ? { pid: 1 } : {},
};
import * as hostapd from 'wifi.hostapd';
hostapd.setup({ phy, vif_phy_suffix: '', config: { ...dev, radio: -1 }, interfaces: nets });
print(fs.readfile(`/var/run/hostapd-${phy}.conf`) ?? 'nothing written\n');
fs.unlink(`/var/run/hostapd-${phy}.conf`);
fs.unlink(`/var/run/hostapd-${phy}.conf.prev`);
