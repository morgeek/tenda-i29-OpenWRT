/* Linux 6.12 / OpenWrt 25.12 backend, included from i29prod.c */
/* Prefix of every path read here; set by the unit tests only. */
static const char *g_sysroot = "";

static ssize_t owrt_read(char *buf, size_t sz, const char *fmt, ...)
	__attribute__((format(printf, 3, 4)));

static ssize_t owrt_read(char *buf, size_t sz, const char *fmt, ...)
{
	char path[256];
	va_list ap;
	int n = snprintf(path, sizeof(path), "%s", g_sysroot);

	va_start(ap, fmt);
	vsnprintf(path + n, sizeof(path) - (size_t)n, fmt, ap);
	va_end(ap);
	return read_file_buf(path, buf, sz);
}

/* Anything that is not clearly the 6.12 image is the stock system. */
static bool detect_owrt(void)
{
	char buf[128];

	if (access("/proc/net/mtlk", F_OK) == 0 || access("/usr/bin/switch_cli", F_OK) == 0)
		return false;
	return read_file_buf("/proc/sys/kernel/osrelease", buf, sizeof(buf)) > 0 &&
	       atoi(buf) >= 5 && access("/etc/openwrt_release", F_OK) == 0;
}

static bool owrt_net_stat(const char *dev, const char *what, uint64_t *out)
{
	char buf[64];

	if (!dev[0] || owrt_read(buf, sizeof(buf), "/sys/class/net/%s/statistics/%s", dev, what) <= 0 ||
	    !isdigit((unsigned char)buf[0]))
		return false;
	*out = strtoull(buf, NULL, 10);
	return true;
}

static void owrt_collect_netdev(void)
{
	/* watch_if[3] and [4] (the main SSIDs) are found by owrt_map_wifi() */
	static const char *const fixed[3] = { "lan0", "lan1", "br-lan" };

	memset(g.netdevs, 0, sizeof(g.netdevs));
	for (int i = 0; i < MAX_NETDEVS; i++) {
		struct netdev_info *nd = &g.netdevs[i];
		const char *dev = i < 3 ? fixed[i] : g.watch_dev[i];

		str_copy(nd->name, sizeof(nd->name), g.watch_if[i]);
		if (!owrt_net_stat(dev, "rx_bytes", &nd->rx_bytes) ||
		    !owrt_net_stat(dev, "tx_bytes", &nd->tx_bytes))
			continue;
		nd->present = true;
		nd->has_errs = i < 3 &&
			       owrt_net_stat(dev, "rx_crc_errors", &nd->rx_fcs_err) &&
			       owrt_net_stat(dev, "rx_dropped", &nd->rx_drops) &&
			       owrt_net_stat(dev, "tx_dropped", &nd->tx_drops);
	}
}

/* A socket of the DSA switch. The kernel refuses to read "carrier" while the interface is
 * down (network restart): that is not a reading, and not a cable drop. */
static bool owrt_read_port(const char *dev, struct switch_port *pt)
{
	char buf[32];

	str_copy(pt->name, sizeof(pt->name), dev);
	str_copy(pt->duplex, sizeof(pt->duplex), "Half");
	if (owrt_read(buf, sizeof(buf), "/sys/class/net/%s/carrier", dev) <= 0 ||
	    (buf[0] != '0' && buf[0] != '1'))
		return false;
	pt->up = buf[0] == '1';
	if (pt->up) {
		if (owrt_read(buf, sizeof(buf), "/sys/class/net/%s/speed", dev) > 0 && atoi(buf) > 0)
			pt->speed = atoi(buf);
		if (owrt_read(buf, sizeof(buf), "/sys/class/net/%s/duplex", dev) > 0 &&
		    strncmp(buf, "full", 4) == 0)
			str_copy(pt->duplex, sizeof(pt->duplex), "Full");
	}
	return true;
}

/* OpenWrt's flow offload (PAE on the GRX350) in place of Intel PPA: conntrack marks the flows. */
static void owrt_collect_offload(void)
{
	static char buf[8192];
	char val[8] = "", path[256];
	uint32_t hw = 0, sw = 0, plain = 0, tot;
	bool sw_on = false, hw_on = false;
	FILE *f;

	if (owrt_read(buf, sizeof(buf), "/etc/config/firewall") > 0) {
		parse_uci_iface_override(buf, "flow_offloading", val, sizeof(val));
		sw_on = strcmp(val, "1") == 0;
		val[0] = '\0';
		parse_uci_iface_override(buf, "flow_offloading_hw", val, sizeof(val));
		hw_on = strcmp(val, "1") == 0;
	}
	snprintf(path, sizeof(path), "%s/proc/net/nf_conntrack", g_sysroot);
	f = fopen(path, "r");
	if (f) {
		while (fgets(buf, sizeof(buf), f)) {
			if (strstr(buf, "[HW_OFFLOAD]"))
				hw++;
			else if (strstr(buf, "[OFFLOAD]"))
				sw++;
			else
				plain++;
		}
		fclose(f);
	}
	tot = hw + sw + plain;
	memset(&g.ppa, 0, sizeof(g.ppa));
	g.hw_offload = sw_on && hw_on;
	g.ppa.lan_enabled = g.ppa.wan_enabled = g.hw_offload;
	g.ppa.mpe_accel = hw_on;
	g.ppa.route_hw = hw;
	g.ppa.route_sw = sw + plain;
	g.ppa.hw_ratio_pct = (uint8_t)(tot ? (uint64_t)hw * 100 / tot : (g.hw_offload ? 100 : 0));
}

static const struct {
	const char *section, *slot;
	int watch;	/* index in watch_if, -1 for a guest SSID */
} OWRT_SLOTS[] = {
	{ "radio0_0", "wlan0.1", 4 }, { "radio1_0", "wlan2.1", 3 },
	{ "radio0_1", "wlan0.2", -1 }, { "radio1_1", "wlan2.2", -1 },
};

/* One access point of netifd: its wireless section tells the stock name. */
static void owrt_add_slot(const char *section, const char *ifname, const char *mode)
{
	if (!section[0] || !ifname[0] || (mode[0] && strcmp(mode, "ap") != 0))
		return;
	for (size_t s = 0; s < ARRAY_SIZE(OWRT_SLOTS); s++) {
		if (strcmp(OWRT_SLOTS[s].section, section) != 0)
			continue;
		if (OWRT_SLOTS[s].watch >= 0)
			str_copy(g.watch_dev[OWRT_SLOTS[s].watch], sizeof(g.watch_dev[0]), ifname);
		for (int i = 0; i < g.n_radios; i++)
			if (strcmp(g.radios[i].dev, ifname) == 0)
				str_copy(g.radios[i].ifname, sizeof(g.radios[i].ifname), OWRT_SLOTS[s].slot);
	}
}

/* Reads "section", "ifname" and config.mode of each object of `ubus call network.wireless
 * status`, without a JSON library: strings, nesting, and what follows a key. */
static void owrt_parse_wireless_status(const char *js)
{
	enum { DEPTH = 12 };
	struct { char section[24], ifname[24], mode[12]; } at[DEPTH];
	char key[24] = "", str[64];
	bool is_val = false;
	int d = 0;

	memset(at, 0, sizeof(at));
	for (const char *p = js; *p; p++) {
		if (*p == '"') {
			size_t n = 0;

			for (p++; *p && *p != '"'; p++) {
				if (*p == '\\' && p[1])
					p++;
				if (n + 1 < sizeof(str))
					str[n++] = *p;
			}
			str[n] = '\0';
			if (!*p)
				return;
			if (!is_val) {
				str_copy(key, sizeof(key), str);
			} else if (d < DEPTH) {
				if (strcmp(key, "section") == 0)
					str_copy(at[d].section, sizeof(at[d].section), str);
				else if (strcmp(key, "ifname") == 0)
					str_copy(at[d].ifname, sizeof(at[d].ifname), str);
				else if (strcmp(key, "mode") == 0)
					str_copy(at[d].mode, sizeof(at[d].mode), str);
			}
		} else if (*p == ':') {
			is_val = true;
		} else if (*p == ',') {
			is_val = false;
		} else if (*p == '{' || *p == '[') {
			d++;
			is_val = *p == '[';
			if (d < DEPTH)
				memset(&at[d], 0, sizeof(at[d]));
		} else if (*p == '}' || *p == ']') {
			if (d > 0 && d < DEPTH) {
				owrt_add_slot(at[d].section, at[d].ifname, at[d].mode);
				/* config.mode belongs to the object around it */
				if (at[d].mode[0] && !at[d - 1].mode[0])
					str_copy(at[d - 1].mode, sizeof(at[d - 1].mode), at[d].mode);
			}
			if (d > 0)
				d--;
			is_val = true;
		}
	}
}

static void owrt_map_wifi(void)
{
	static char buf[CMD_BUF_SZ];

	g.watch_dev[3][0] = g.watch_dev[4][0] = '\0';
	if (exec_cmd_buf("ubus call network.wireless status 2>/dev/null", buf, sizeof(buf)) > 0)
		owrt_parse_wireless_status(buf);
}

/* Noise and channel load of the channel in use. The times only grow: the load is taken
 * between two readings. */
static void owrt_parse_survey(const char *buf, struct radio_info *r)
{
	static struct { char dev[24]; uint64_t act, busy; } last[MAX_RADIOS];
	const char *blk = strstr(buf, "[in use]");
	const char *end;
	char one[1024];
	uint64_t act = 0, busy = 0;
	int ns = 0, slot = -1;

	if (!blk)
		return;
	end = strstr(blk, "Survey data");
	snprintf(one, sizeof(one), "%.*s", end ? (int)(end - blk) : (int)strlen(blk), blk);
	if (parse_int_after(one, "noise:", &ns)) {
		r->noise_dbm = ns;
		r->has_noise = true;
	}
	if (!parse_u64_after(one, "channel active time:", &act) ||
	    !parse_u64_after(one, "channel busy time:", &busy) || act == 0)
		return;
	for (int i = 0; i < MAX_RADIOS && slot < 0; i++)
		if (!last[i].dev[0] || strcmp(last[i].dev, r->dev) == 0)
			slot = i;
	if (slot >= 0) {
		uint64_t a = act, b_ = busy;

		if (last[slot].dev[0] && act > last[slot].act && busy >= last[slot].busy) {
			a = act - last[slot].act;
			b_ = busy - last[slot].busy;
		}
		str_copy(last[slot].dev, sizeof(last[slot].dev), r->dev);
		last[slot].act = act;
		last[slot].busy = busy;
		act = a;
		busy = b_;
	}
	r->channel_load_pct = r->channel_util_pct = (int)(busy >= act ? 100 : busy * 100 / act);
	r->has_load = true;
}

static bool owrt_same_device(const char *hwmon, int phy)
{
	char p1[256], p2[256], r1[PATH_MAX], r2[PATH_MAX];

	snprintf(p1, sizeof(p1), "%s/sys/class/hwmon/%s/device", g_sysroot, hwmon);
	snprintf(p2, sizeof(p2), "%s/sys/class/ieee80211/phy%d/device", g_sysroot, phy);
	return realpath(p1, r1) && realpath(p2, r2) && strcmp(r1, r2) == 0;
}

/* Radios: wave600 hwmon sensors, matched to the band through the PCIe device they share.
 * Processor: thermal zone if there is one, else the grx500 sensor. */
static void owrt_collect_temp(void)
{
	char buf[64], dir[128];
	int loose[2], n_loose = 0;
	int phy24 = -1, phy5 = -1;
	struct dirent *de;
	DIR *d;

	g.has_temp = g.has_rf24_temp = g.has_rf5_temp = g.has_soc_temp = false;
	for (int i = 0; i < g.n_radios; i++) {
		if (g.radios[i].freq >= 5000)
			phy5 = g.radios[i].phy;
		else if (g.radios[i].freq > 0)
			phy24 = g.radios[i].phy;
	}
	if (owrt_read(buf, sizeof(buf), "/sys/class/thermal/thermal_zone0/temp") > 0) {
		g.soc_temp_c = (atoi(buf) + 500) / 1000;
		g.has_soc_temp = true;
	}
	snprintf(dir, sizeof(dir), "%s/sys/class/hwmon", g_sysroot);
	d = opendir(dir);
	while (d && (de = readdir(d)) != NULL) {
		char name[32];
		int c;

		if (de->d_name[0] == '.' ||
		    owrt_read(name, sizeof(name), "/sys/class/hwmon/%.32s/name", de->d_name) <= 0 ||
		    owrt_read(buf, sizeof(buf), "/sys/class/hwmon/%.32s/temp1_input", de->d_name) <= 0)
			continue;
		c = (atoi(buf) + 500) / 1000;
		if (strstr(name, "grx500")) {
			if (!g.has_soc_temp)
				g.soc_temp_c = c;
			g.has_soc_temp = true;
		} else if (strstr(name, "wave600")) {
			bool matched = false;

			if (phy24 >= 0 && owrt_same_device(de->d_name, phy24)) {
				g.rf24_temp_c = c;
				g.has_rf24_temp = true;
				matched = true;
			}
			if (phy5 >= 0 && owrt_same_device(de->d_name, phy5)) {
				g.rf5_temp_c = c;
				g.has_rf5_temp = true;
				matched = true;
			}
			if (!matched && n_loose < 2) {
				loose[n_loose++] = c;
			}
		}
	}
	if (d)
		closedir(d);
	/* temp_c drives the alerts: the hottest radio, as gPVT on stock */
	if (g.has_rf24_temp || g.has_rf5_temp) {
		g.temp_c = !g.has_rf5_temp || (g.has_rf24_temp && g.rf24_temp_c > g.rf5_temp_c) ?
			   g.rf24_temp_c : g.rf5_temp_c;
		g.has_temp = true;
	} else if (n_loose) {
		g.temp_c = n_loose == 2 && loose[1] > loose[0] ? loose[1] : loose[0];
		g.has_temp = true;
	} else if (g.has_soc_temp) {
		g.temp_c = g.soc_temp_c;
		g.has_temp = true;
	}
}

static void owrt_parse_nft_ratelimit(char *buf)
{
	char *save = NULL;

	for (char *line = strtok_r(buf, "\n", &save); line; line = strtok_r(NULL, "\n", &save)) {
		uint64_t pkts = 0;

		if (!strstr(line, " drop") || !parse_u64_after(line, "counter packets", &pkts))
			continue;
		if (strstr(line, "i29_ssh_rl"))
			g.ssh_rl_drops += pkts;
		else if (strstr(line, "i29_web_rl"))
			g.web_rl_drops += pkts;
	}
}

static bool owrt_option_is_on(const char *config)
{
	char buf[4096], val[8] = "";

	if (owrt_read(buf, sizeof(buf), "/etc/config/%s", config) > 0)
		parse_uci_iface_override(buf, "enabled", val, sizeof(val));
	return strcmp(val, "1") == 0;
}

/* The i29 is an access point: without a wan interface, flow offload does not matter. */
static bool owrt_is_router(void)
{
	static char buf[8192];
	char *wan, *next, dev[24] = "";

	if (owrt_read(buf, sizeof(buf), "/etc/config/network") <= 0)
		return false;
	wan = strstr(buf, "config interface 'wan'");
	if (!wan)
		return false;
	next = strstr(wan + 1, "\nconfig ");
	if (next)
		*next = '\0';
	parse_uci_iface_override(wan, "device", dev, sizeof(dev));
	if (!dev[0])
		parse_uci_iface_override(wan, "ifname", dev, sizeof(dev));
	return dev[0] != '\0';
}

/* /overlay not mounted: the settings are in RAM, the next start loses them. Normal in the first minutes of a new system. */
static bool owrt_settings_kept(void)
{
	char path[192], line[256];
	bool kept = false;
	long up = 0;
	FILE *f;

	snprintf(path, sizeof(path), "%s/proc/mounts", g_sysroot);
	f = fopen(path, "r");
	if (!f)
		return true;
	while (!kept && fgets(line, sizeof(line), f))
		kept = strstr(line, " /overlay ") != NULL;
	fclose(f);
	if (kept)
		return true;
	snprintf(path, sizeof(path), "%s/proc/uptime", g_sysroot);
	f = fopen(path, "r");
	if (f) {
		if (fscanf(f, "%ld", &up) != 1)
			up = 0;
		fclose(f);
	}
	return up < 300;
}

static void owrt_eval_health(void)
{
	bool router = owrt_is_router();
	bool steer = owrt_option_is_on("usteer") || owrt_option_is_on("dawn");
	int n = 0;

	g.chk_thermal_guard = g.services.thermal;
	g.chk_temp_ok = g.has_temp && g.temp_c < 95;
	g.chk_ppa_lan = !router || g.ppa.lan_enabled;
	g.chk_ppa_wan = !router || g.ppa.wan_enabled;
	g.chk_watchdog = g.services.watchdog;
	g.chk_steerd = !steer || g.services.steerd;
	g.chk_mem_ok = g.mem_avail_kb >= 15360;
	g.chk_overlay_ok = g.ov_avl_kb >= 300;
	g.chk_ucloud_stopped = true;
	g.chk_cron_clean = g.cron_clean;
	{
		const struct { bool ok; const char *msg; } c[] = {
			{ g.chk_thermal_guard, "i29-thermal stopped" },
			{ g.chk_temp_ok, "Radio temperature >= 95C or unreadable" },
			{ g.chk_ppa_lan && g.chk_ppa_wan, "Hardware flow offload disabled" },
			{ g.chk_watchdog, "procd not running" },
			{ g.chk_steerd, "Band steering daemon stopped" },
			{ g.chk_mem_ok, "Low available RAM (< 15 MiB)" },
			{ g.chk_overlay_ok, "Low /overlay space (< 300 KiB)" },
			{ g.chk_cron_clean, "Legacy ucloud cron entry present" },
		};

		for (size_t i = 0; i < ARRAY_SIZE(c) && n < MAX_ALERTS; i++)
			if (!c[i].ok)
				str_copy(g.alerts[n++], 64, c[i].msg);
	}
	if (g.owrt && !owrt_settings_kept() && n < MAX_ALERTS)
		str_copy(g.alerts[n++], 64, "Settings in RAM only (/overlay not mounted)");
	{
		char ub[64];

		if (read_file_buf(UPLINK_ALERT_PATH, ub, sizeof(ub)) > 0) {
			ub[strcspn(ub, "\r\n")] = '\0';
			if (ub[0] && n < MAX_ALERTS)
				str_copy(g.alerts[n++], 64, ub);
		}
	}
	g.n_alerts = n;
	g.health_ok = n == 0;
}
