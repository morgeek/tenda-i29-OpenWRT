// Renders one access point of /etc/config/wireless with OpenWrt's own Wi-Fi scripts, as netifd would, without a radio:
//   ucode render612.uc SECTION OUTPUT.conf        prints REFUSED and why when their schema says no
'use strict';
import * as uci from 'uci';
import { validate } from 'wifi.validate';
import { flush_config, dump_config, append } from 'wifi.common';
import * as ap from 'wifi.ap';

let section = ARGV[0], out = ARGV[1];
let c = uci.cursor();
let iface = c.get_all('wireless', section);
let dev = iface && c.get_all('wireless', iface.device);
if (!dev) {
	print(`REFUSED: no section ${section}, or no radio for it\n`);
	exit(1);
}
function plain(d) {
	let r = {};
	for (let k, v in d)
		if (substr(k, 0, 1) != '.')
			r[k] = v;
	return r;
}
iface = plain(iface);
dev = plain(dev);
try {
	validate('device', dev);
	validate('iface', iface);
} catch (e) {
	print(`REFUSED: ${e.message}\n`);
	exit(1);
}
iface.ifname = 'wlantest';
flush_config();
append('driver', 'none');
append('hw_mode', dev.band == '5g' ? 'a' : 'g');
append('channel', dev.channel == 'auto' ? 0 : dev.channel);
iface.default_macaddr = false;
let stas = {};
c.foreach('wireless', 'wifi-station', (s) => {
	if (!(section in (type(s.iface) == 'array' ? s.iface : [ s.iface ])))
		return;
	let cfg = plain(s);
	validate('station', cfg);
	stas[s['.name']] = { config: cfg };
});
ap.generate(null, { config: dev, ap_start_disabled: false }, iface, {}, stas, {});
dump_config(out);
print(`OK htmode=${dev.htmode} network=${iface.network}\n`);
