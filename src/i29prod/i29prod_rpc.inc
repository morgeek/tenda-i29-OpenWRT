/* Ubus RPC handlers & traffic summary, included from i29prod.c */
/* ---------- Ubus RPC Handlers ---------- */

static void append_health_fields(void)
{
	void *arr;
	void *sub;

	blobmsg_add_u8(&b, "ok", g.health_ok);
	arr = blobmsg_open_array(&b, "alerts");
	for (int i = 0; i < g.n_alerts; i++)
		blobmsg_add_string(&b, NULL, g.alerts[i]);
	blobmsg_close_array(&b, arr);
	sub = blobmsg_open_table(&b, "checks");
	blobmsg_add_u8(&b, "thermal_guard", g.chk_thermal_guard);
	blobmsg_add_u8(&b, "temp_ok", g.chk_temp_ok);
	if (!g.owrt) {	/* Tenda's system only: always true here, and the plugin does not have them */
		blobmsg_add_u8(&b, "ppa_lan", g.chk_ppa_lan);
		blobmsg_add_u8(&b, "ppa_wan", g.chk_ppa_wan);
		blobmsg_add_u8(&b, "ucloud_stopped", g.chk_ucloud_stopped);
	}
	blobmsg_add_u8(&b, "watchdog", g.chk_watchdog);
	blobmsg_add_u8(&b, "steerd", g.chk_steerd);
	blobmsg_add_u8(&b, "mem_ok", g.chk_mem_ok);
	blobmsg_add_u8(&b, "overlay_ok", g.chk_overlay_ok);
	blobmsg_add_u8(&b, "cron_clean", g.chk_cron_clean);
	if (g.owrt)
		blobmsg_add_u8(&b, "settings_kept", g.chk_settings_kept);
	blobmsg_close_table(&b, sub);
}

static int handle_get_fast(struct ubus_context *ctx, struct ubus_object *obj,
			   struct ubus_request_data *req, const char *method,
			   struct blob_attr *msg)
{
	void *tbl;
	void *arr;
	void *sub;

	(void)obj;
	(void)method;
	(void)msg;

	g.rpc_get_fast++;
	note_rpc_activity();
	blob_buf_init(&b, 0);

	/* thermal */
	tbl = blobmsg_open_table(&b, "thermal");
	if (g.has_temp) {
		blobmsg_add_u32(&b, "temp_c", (uint32_t)g.temp_c);
		if (!g.owrt)
			blobmsg_add_u32(&b, "raw", (uint32_t)g.temp_raw);
	}
	if (g.has_soc_temp)
		blobmsg_add_u32(&b, "soc_temp_c", (uint32_t)g.soc_temp_c);
	if (g.has_rf24_temp)
		blobmsg_add_u32(&b, "rf24_temp_c", (uint32_t)g.rf24_temp_c);
	if (g.has_rf5_temp)
		blobmsg_add_u32(&b, "rf5_temp_c", (uint32_t)g.rf5_temp_c);
	/* i29-thermal acts on the processor (115 C) when the radios give no
	 * temperature, as on the i29. */
	bool soc_only = g.owrt && !g.has_rf24_temp && !g.has_rf5_temp;
	blobmsg_add_u32(&b, "low_c", soc_only ? 110 : 105);
	blobmsg_add_u32(&b, "high_c", soc_only ? 115 : 110);
	blobmsg_add_u8(&b, "guard_running", g.services.thermal);
	blobmsg_close_table(&b, tbl);

	/* ppa */
	tbl = blobmsg_open_table(&b, "ppa");
	blobmsg_add_u8(&b, "lan_enabled", g.ppa.lan_enabled);
	blobmsg_add_u8(&b, "wan_enabled", g.ppa.wan_enabled);
	blobmsg_add_u32(&b, "lan_max", g.ppa.lan_max);
	blobmsg_add_u32(&b, "lan_collisions", g.ppa.lan_collisions);
	blobmsg_add_u32(&b, "wan_max", g.ppa.wan_max);
	blobmsg_add_u32(&b, "wan_collisions", g.ppa.wan_collisions);
	blobmsg_add_u32(&b, "bridge_hw", g.ppa.bridge_hw);
	blobmsg_add_u32(&b, "bridge_sw", g.ppa.bridge_sw);
	blobmsg_add_u32(&b, "route_hw", g.ppa.route_hw);
	blobmsg_add_u32(&b, "route_sw", g.ppa.route_sw);
	blobmsg_add_u32(&b, "mpe_ipv4", g.ppa.mpe_ipv4);
	blobmsg_add_u32(&b, "mpe_ipv6", g.ppa.mpe_ipv6);
	blobmsg_add_u8(&b, "mpe_accel", g.ppa.mpe_accel);
	blobmsg_add_u32(&b, "hw_ratio_pct", (uint32_t)g.ppa.hw_ratio_pct);
	blobmsg_add_u32(&b, "bridge_hw_pct", (uint32_t)g.ppa.bridge_hw_pct);
	if (g.owrt)
		blobmsg_add_string(&b, "backend", "flowtable");
	blobmsg_close_table(&b, tbl);

	/* ports */
	arr = blobmsg_open_array(&b, "ports");
	for (int i = 0; i < MAX_PORTS; i++) {
		sub = blobmsg_open_table(&b, NULL);
		blobmsg_add_string(&b, "name", g.ports[i].name);
		blobmsg_add_string(&b, "role", g.ports[i].role);
		blobmsg_add_u8(&b, "up", g.ports[i].up);
		blobmsg_add_u32(&b, "speed", (uint32_t)g.ports[i].speed);
		blobmsg_add_string(&b, "duplex", g.ports[i].duplex);
		blobmsg_add_u32(&b, "flaps", g.port_flaps[i].downs);
		blobmsg_add_u64(&b, "last_flap", (uint64_t)g.port_flaps[i].last_down);
		if (g.port_flaps[i].seen)
			blobmsg_add_u32(&b, "state_sec",
					(uint32_t)(mono_sec() - g.port_flaps[i].last_change));
		blobmsg_close_table(&b, sub);
	}
	blobmsg_close_array(&b, arr);

	/* radios */
	arr = blobmsg_open_array(&b, "radios");
	for (int i = 0; i < g.n_radios; i++) {
		const struct radio_info *r = &g.radios[i];
		sub = blobmsg_open_table(&b, NULL);
		blobmsg_add_string(&b, "ifname", r->ifname);
		if (r->bssid[0])
			blobmsg_add_string(&b, "bssid", r->bssid);
		blobmsg_add_string(&b, "ssid", r->ssid[0] ? r->ssid : "-");
		blobmsg_add_string(&b, "type", r->type);
		blobmsg_add_u32(&b, "channel", (uint32_t)r->channel);
		blobmsg_add_u32(&b, "freq", (uint32_t)r->freq);
		if (r->width[0])
			blobmsg_add_string(&b, "width", r->width);
		blobmsg_add_string(&b, "band", r->band);
		if (r->has_txpower)
			blobmsg_add_double(&b, "txpower", r->txpower);
		if (r->has_noise)
			blobmsg_add_u32(&b, "noise_dbm", (uint32_t)r->noise_dbm);
		if (r->has_disconn)
			blobmsg_add_u64(&b, "disconnections", r->disconnections);
		if (r->has_rxd)
			blobmsg_add_u64(&b, "rx_dropped", r->rx_dropped);
		if (r->has_airtime) {
			blobmsg_add_u32(&b, "channel_load_pct", (uint32_t)r->channel_load_pct);
			blobmsg_add_u32(&b, "channel_util_pct", (uint32_t)r->channel_util_pct);
			blobmsg_add_u32(&b, "airtime_pct", (uint32_t)r->airtime_pct);
			blobmsg_add_u64(&b, "airtime_eff_bps", r->airtime_eff_bps);
		} else if (r->has_load) {
			blobmsg_add_u32(&b, "channel_load_pct", (uint32_t)r->channel_load_pct);
			blobmsg_add_u32(&b, "channel_util_pct", (uint32_t)r->channel_util_pct);
		}
		if (r->has_probes) {
			blobmsg_add_u64(&b, "probe_resp_sent", r->probe_resp_sent);
			blobmsg_add_u64(&b, "probe_resp_dropped", r->probe_resp_dropped);
		}
		blobmsg_close_table(&b, sub);
	}
	blobmsg_close_array(&b, arr);

	/* stations */
	arr = blobmsg_open_array(&b, "stations");
	for (int i = 0; i < g.n_stations; i++) {
		const struct station_info *s = &g.stations[i];
		sub = blobmsg_open_table(&b, NULL);
		blobmsg_add_string(&b, "ifname", s->ifname);
		blobmsg_add_string(&b, "band", s->band);
		blobmsg_add_string(&b, "ssid", s->ssid[0] ? s->ssid : "-");
		blobmsg_add_string(&b, "mac", s->mac);
		blobmsg_add_string(&b, "ip", s->ip);
		blobmsg_add_string(&b, "ipv6", s->ipv6[0] ? s->ipv6 : "-");
		blobmsg_add_string(&b, "hostname", s->hostname);
		if (s->has_signal)
			blobmsg_add_u32(&b, "signal", (uint32_t)s->signal);
		if (s->has_snr)
			blobmsg_add_u32(&b, "snr_db", (uint32_t)s->snr_db);
		if (s->tx_mbps > 0.0)
			blobmsg_add_double(&b, "tx_mbps", s->tx_mbps);
		if (s->rx_mbps > 0.0)
			blobmsg_add_double(&b, "rx_mbps", s->rx_mbps);
		if (s->has_airtime) {
			blobmsg_add_u32(&b, "airtime_pct", (uint32_t)s->airtime_pct);
			blobmsg_add_u64(&b, "airtime_eff_bps", s->airtime_eff_bps);
		}
		if (s->tx_bitrate[0])
			blobmsg_add_string(&b, "tx_bitrate", s->tx_bitrate);
		/* 6.12: the driver gives 269 bytes for 17,861 packets, and 0
		 * for the retries and failures of every client. */
		if (!g.owrt)
			blobmsg_add_u64(&b, "rx_bytes", s->rx_bytes);
		blobmsg_add_u64(&b, "tx_bytes", s->tx_bytes);
		if (!g.owrt) {
			blobmsg_add_u32(&b, "tx_retries", s->tx_retries);
			blobmsg_add_u32(&b, "tx_failed", s->tx_failed);
		}
		blobmsg_add_u32(&b, "inactive_ms", s->inactive_ms);
		blobmsg_add_u32(&b, "connected_sec", s->connected_sec);
		blobmsg_close_table(&b, sub);
	}
	blobmsg_close_array(&b, arr);

	/* leds */
	tbl = blobmsg_open_table(&b, "leds");
	blobmsg_add_u32(&b, "green_brightness", (uint32_t)g.green_brightness);
	blobmsg_add_u32(&b, "red_brightness", (uint32_t)g.red_brightness);
	blobmsg_add_string(&b, "green_trigger", g.green_trigger);
	blobmsg_close_table(&b, tbl);

	/* netdev */
	tbl = blobmsg_open_table(&b, "netdev");
	for (int i = 0; i < MAX_NETDEVS; i++) {
		if (!g.netdevs[i].present)
			continue;
		sub = blobmsg_open_table(&b, g.netdevs[i].name);
		blobmsg_add_u64(&b, "rx_bytes", g.netdevs[i].rx_bytes);
		blobmsg_add_u64(&b, "tx_bytes", g.netdevs[i].tx_bytes);
		if (g.netdevs[i].hw_rmon) {
			blobmsg_add_u8(&b, "hw_rmon", true);
		}
		if (g.netdevs[i].hw_rmon || g.netdevs[i].has_errs) {
			blobmsg_add_u64(&b, "rx_fcs_err", g.netdevs[i].rx_fcs_err);
			blobmsg_add_u64(&b, "rx_drops", g.netdevs[i].rx_drops);
			blobmsg_add_u64(&b, "tx_drops", g.netdevs[i].tx_drops);
		}
		blobmsg_close_table(&b, sub);
	}
	blobmsg_close_table(&b, tbl);

	blobmsg_add_u8(&b, "iperf3_running", g.services.iperf3);

	/* health */
	tbl = blobmsg_open_table(&b, "health");
	append_health_fields();
	blobmsg_close_table(&b, tbl);

	/* rollback */
	tbl = blobmsg_open_table(&b, "rollback");
	blobmsg_add_u8(&b, "armed", g.rollback_armed);
	blobmsg_add_u32(&b, "remaining_sec", g.rollback_remaining);
	blobmsg_close_table(&b, tbl);

	/* ndr (Passive C Mini-NDR) */
	tbl = blobmsg_open_table(&b, "ndr");
	blobmsg_add_u32(&b, "arp_spoof_count", g.ndr.arp_spoof_total);
	blobmsg_add_u32(&b, "rogue_dhcp_count", g.ndr.rogue_dhcp_total);
	arr = blobmsg_open_array(&b, "dhcp_servers");
	for (int i = 0; i < g.ndr.n_dhcp_servers; i++)
		blobmsg_add_string(&b, NULL, g.ndr.dhcp_servers[i]);
	blobmsg_close_array(&b, arr);
	arr = blobmsg_open_array(&b, "dhcp_allow");
	for (int i = 0; i < g.ndr.n_dhcp_allow; i++)
		blobmsg_add_string(&b, NULL, g.ndr.dhcp_allow[i]);
	blobmsg_close_array(&b, arr);
	arr = blobmsg_open_array(&b, "events");
	for (int i = 0; i < g.ndr.n_events; i++) {
		int p = (g.ndr.head - 1 - i + MAX_NDR_EVENTS) % MAX_NDR_EVENTS;
		sub = blobmsg_open_table(&b, NULL);
		blobmsg_add_u64(&b, "ts", (uint64_t)g.ndr.events[p].wall_ts);
		blobmsg_add_string(&b, "type", g.ndr.events[p].type);
		blobmsg_add_string(&b, "severity", g.ndr.events[p].severity);
		blobmsg_add_string(&b, "detail", g.ndr.events[p].detail);
		blobmsg_close_table(&b, sub);
	}
	blobmsg_close_array(&b, arr);
	blobmsg_close_table(&b, tbl);

	/* live_events (zero-fork C network event ring, max 25 newest-first) */
	arr = blobmsg_open_array(&b, "live_events");
	{
		int n_emit = g.live_ev_count < 25 ? g.live_ev_count : 25;
		for (int i = 0; i < n_emit; i++) {
			int p = (g.live_ev_head - 1 - i + MAX_LIVE_EVENTS) % MAX_LIVE_EVENTS;
			sub = blobmsg_open_table(&b, NULL);
			blobmsg_add_u64(&b, "ts", (uint64_t)g.live_events[p].ts);
			blobmsg_add_string(&b, "kind", g.live_events[p].kind);
			blobmsg_add_string(&b, "severity", g.live_events[p].severity);
			blobmsg_add_string(&b, "detail", g.live_events[p].detail);
			blobmsg_close_table(&b, sub);
		}
	}
	blobmsg_close_array(&b, arr);

	/* system */
	tbl = blobmsg_open_table(&b, "system");
	blobmsg_add_u64(&b, "uptime_sec", g.uptime_sec);
	blobmsg_add_string(&b, "load", g.load_str[0] ? g.load_str : "0 0 0");
	blobmsg_add_u32(&b, "cpus", (uint32_t)g.cpus);
	blobmsg_add_double(&b, "cpu_pct", g.cpu_pct);
	if (g.cpu_freq_khz > 0)
		blobmsg_add_u32(&b, "cpu_freq_mhz", g.cpu_freq_khz / 1000U);
	if (g.cpu_min_khz > 0)
		blobmsg_add_u32(&b, "cpu_min_mhz", g.cpu_min_khz / 1000U);
	if (g.cpu_max_khz > 0)
		blobmsg_add_u32(&b, "cpu_max_mhz", g.cpu_max_khz / 1000U);
	if (g.cpu_governor[0])
		blobmsg_add_string(&b, "cpu_governor", g.cpu_governor);
	blobmsg_add_u64(&b, "mem_total_kb", g.mem_total_kb);
	blobmsg_add_u64(&b, "mem_free_kb", g.mem_free_kb);
	blobmsg_add_u64(&b, "mem_avail_kb", g.mem_avail_kb);
	blobmsg_add_u64(&b, "overlay_tot_kb", g.ov_tot_kb);
	blobmsg_add_u64(&b, "overlay_use_kb", g.ov_use_kb);
	blobmsg_add_u64(&b, "overlay_avl_kb", g.ov_avl_kb);
	blobmsg_add_string(&b, "overlay_pct", g.ov_pct[0] ? g.ov_pct : "0%");

	sub = blobmsg_open_table(&b, "services");
	blobmsg_add_u8(&b, "dropbear", g.services.dropbear);
	blobmsg_add_u8(&b, "uhttpd", g.services.uhttpd);
	blobmsg_add_u8(&b, "rpcd", g.services.rpcd);
	blobmsg_add_u8(&b, "steerd", g.services.steerd);
	blobmsg_add_u8(&b, "thermal", g.services.thermal);
	blobmsg_add_u8(&b, "watchdog", g.services.watchdog);
	blobmsg_add_u8(&b, "tenda_ui", g.services.tenda_ui);
	blobmsg_add_u8(&b, "ucloud", g.services.ucloud);
	blobmsg_add_u8(&b, "iperf3", g.services.iperf3);
	blobmsg_close_table(&b, sub);
	blobmsg_close_table(&b, tbl);

	/* ping (Mini-SmokePing) */
	tbl = blobmsg_open_table(&b, "ping");
	blobmsg_add_string(&b, "gw_ip", g.gw_ping.target[0] ? g.gw_ping.target : "");
	blobmsg_add_u8(&b, "gw_ok", g.gw_ping.ok);
	blobmsg_add_double(&b, "gw_rtt_ms", g.gw_ping.rtt_ms);
	blobmsg_add_double(&b, "gw_jitter_ms", g.gw_ping.jitter_ms);
	blobmsg_add_u32(&b, "gw_loss_pct", (uint32_t)g.gw_ping.loss_pct);
	blobmsg_add_string(&b, "wan_target", g.wan_ping.target[0] ? g.wan_ping.target : "1.1.1.1");
	blobmsg_add_u8(&b, "wan_ok", g.wan_ping.ok);
	blobmsg_add_double(&b, "wan_rtt_ms", g.wan_ping.rtt_ms);
	blobmsg_add_double(&b, "wan_jitter_ms", g.wan_ping.jitter_ms);
	blobmsg_add_u32(&b, "wan_loss_pct", (uint32_t)g.wan_ping.loss_pct);
	blobmsg_close_table(&b, tbl);

	ubus_send_reply(ctx, req, b.head);
	return 0;
}

enum {
	HIST_LIMIT,
	__HIST_MAX
};

static const struct blobmsg_policy hist_policy[__HIST_MAX] = {
	[HIST_LIMIT] = { .name = "limit", .type = BLOBMSG_TYPE_INT32 },
};

static int handle_get_history(struct ubus_context *ctx, struct ubus_object *obj,
			      struct ubus_request_data *req, const char *method,
			      struct blob_attr *msg)
{
	struct blob_attr *tb[__HIST_MAX] = {0};
	int req_lim = 120;
	int limit;
	int start;
	void *arr;

	(void)obj;
	(void)method;

	g.rpc_get_history++;
	note_rpc_activity();
	if (msg) {
		blobmsg_parse(hist_policy, __HIST_MAX, tb,
			      blobmsg_data(msg), (int)blobmsg_data_len(msg));
		if (tb[HIST_LIMIT]) {
			int v = (int)blobmsg_get_u32(tb[HIST_LIMIT]);
			if (v > 0)
				req_lim = v;
		}
	}
	if (req_lim > HIST_CAP)
		req_lim = HIST_CAP;
	limit = (req_lim < g.hist_count) ? req_lim : g.hist_count;

	blob_buf_init(&b, 0);
	blobmsg_add_u32(&b, "capacity", HIST_CAP);
	blobmsg_add_u32(&b, "interval_sec", HIST_INTERVAL_SEC);
	blobmsg_add_u32(&b, "count", (uint32_t)g.hist_count);

	arr = blobmsg_open_array(&b, "samples");
	start = g.hist_count - limit;
	for (int i = start; i < g.hist_count; i++) {
		int idx = (g.hist_head + i) % HIST_CAP;
		const struct hist_sample *s = &g.hist[idx];
		void *sub = blobmsg_open_table(&b, NULL);

		blobmsg_add_u32(&b, "ts", s->ts);
		blobmsg_add_u64(&b, "eth1", s->eth1);
		blobmsg_add_u64(&b, "w5g", s->w5g);
		blobmsg_add_u64(&b, "w24g", s->w24g);
		blobmsg_add_u32(&b, "temp", (uint32_t)(int)s->temp);
		blobmsg_add_double(&b, "cpu", s->cpu);
		blobmsg_add_u32(&b, "sta", s->sta);
		blobmsg_add_double(&b, "gw_ms", (double)s->gw_ms_x10 / 10.0);
		blobmsg_add_double(&b, "wan_ms", (double)s->wan_ms_x10 / 10.0);
		blobmsg_close_table(&b, sub);
	}
	blobmsg_close_array(&b, arr);

	ubus_send_reply(ctx, req, b.head);
	return 0;
}

static int handle_get_stats(struct ubus_context *ctx, struct ubus_object *obj,
			    struct ubus_request_data *req, const char *method,
			    struct blob_attr *msg)
{
	time_t mono = mono_sec();
	uint64_t rss_b = read_self_rss_bytes();
	void *tbl;

	(void)obj;
	(void)method;
	(void)msg;

	g.rpc_get_stats++;
	blob_buf_init(&b, 0);
	blobmsg_add_string(&b, "version", I29PROD_VERSION);
	blobmsg_add_u64(&b, "uptime_sec",
			(mono >= g.start_time) ? (uint64_t)(mono - g.start_time) : 0);
	blobmsg_add_u64(&b, "rss_kb", rss_b / 1024ULL);
	blobmsg_add_u64(&b, "fast_ticks", g.fast_ticks);
	blobmsg_add_u64(&b, "med_ticks", g.med_ticks);
	blobmsg_add_u64(&b, "slow_ticks", g.slow_ticks);
	blobmsg_add_u64(&b, "prom_writes", g.prom_writes);
	blobmsg_add_u32(&b, "prom_age_sec",
			(g.last_prom_ts && mono >= g.last_prom_ts) ?
			(uint32_t)(mono - g.last_prom_ts) : 0);
	blobmsg_add_u64(&b, "rpc_get_fast", g.rpc_get_fast);
	blobmsg_add_u64(&b, "rpc_get_history", g.rpc_get_history);
	blobmsg_add_u64(&b, "rpc_get_stats", g.rpc_get_stats);
	blobmsg_add_double(&b, "last_fast_ms", g.last_fast_ms);
	blobmsg_add_double(&b, "avg_fast_ms", round2(g.avg_fast_ms));
	blobmsg_add_double(&b, "last_med_ms", round2(g.last_med_ms));
	blobmsg_add_u32(&b, "hist_capacity", HIST_CAP);
	blobmsg_add_u32(&b, "hist_count", (uint32_t)g.hist_count);
	blobmsg_add_u32(&b, "hist_interval_sec", HIST_INTERVAL_SEC);
	blobmsg_add_u8(&b, "idle_mode", g.idle_mode);
	blobmsg_add_u32(&b, "fast_interval_ms",
			(uint32_t)(g.cur_fast_ms ? g.cur_fast_ms : FAST_TICK_MS));
	blobmsg_add_u8(&b, "nl80211_zero_fork", g.nl_ready);
	blobmsg_add_u8(&b, "gswip_direct_ioctl", g.gswip_ioctl_ok);
	blobmsg_add_u32(&b, "fast_forks",
			g.nl_ready ? 0u : (uint32_t)(g.n_radios > 0 ? g.n_radios : 2));
	blobmsg_add_string(&b, "platform", g.owrt ? "owrt" : "stock");
	tbl = blobmsg_open_table(&b, "caps");
	blobmsg_add_u8(&b, "mtlk", g.cap_mtlk);
	blobmsg_add_u8(&b, "ppa", g.cap_ppa);
	blobmsg_add_u8(&b, "gswip", g.cap_gswip);
	blobmsg_add_u8(&b, "gswip_ioctl", g.gswip_ioctl_ok);
	blobmsg_add_u8(&b, "eip97", g.cap_eip97);
	blobmsg_add_u8(&b, "nl80211", g.nl_ready);
	blobmsg_close_table(&b, tbl);

	ubus_send_reply(ctx, req, b.head);
	return 0;
}

static int handle_reset_ndr(struct ubus_context *ctx, struct ubus_object *obj,
			    struct ubus_request_data *req, const char *method,
			    struct blob_attr *msg)
{
	(void)obj;
	(void)method;
	(void)msg;

	g.ndr.arp_spoof_total = 0;
	g.ndr.rogue_dhcp_total = 0;
	g.ndr.n_dhcp_servers = 0;
	g.ndr.n_events = 0;
	g.ndr.head = 0;
	load_dhcp_allowlist();
	blob_buf_init(&b, 0);
	blobmsg_add_u8(&b, "ok", true);
	ubus_send_reply(ctx, req, b.head);
	return 0;
}

static int handle_get_health(struct ubus_context *ctx, struct ubus_object *obj,
			     struct ubus_request_data *req, const char *method,
			     struct blob_attr *msg)
{
	(void)obj;
	(void)method;
	(void)msg;

	eval_health();
	blob_buf_init(&b, 0);
	blobmsg_add_string(&b, "platform", g.owrt ? "owrt" : "stock");
	append_health_fields();
	ubus_send_reply(ctx, req, b.head);
	return 0;
}

#define TS_MAX_CATS 9
#define TS_MAX_CLIENTS 64
#define TS_TOP_CLIENTS 10
#define TS_IP_MAX 46

struct ts_cat {
	const char *name;
	uint32_t flows;
	uint64_t bytes;
};

struct ts_client {
	char ip[TS_IP_MAX];
	uint32_t flows;
	uint64_t bytes;
};

struct ts_summary {
	uint32_t flows;
	uint64_t total_bytes;
	struct ts_cat cats[TS_MAX_CATS];
	int n_cats;
	struct ts_client clients[TS_MAX_CLIENTS];
	int n_clients;
};

static const char *ts_classify_proto(const char *proto, uint16_t dport)
{
	if (strcmp(proto, "icmp") == 0 || strcmp(proto, "icmpv6") == 0)
		return "ICMP";
	if (dport == 443)
		return "HTTPS/QUIC";
	if (dport == 80 || dport == 8080)
		return "HTTP";
	if (dport == 53 || dport == 853)
		return "DNS";
	if (dport == 1883 || dport == 8883)
		return "MQTT/IoT";
	if (dport == 22)
		return "SSH";
	if (dport == 123)
		return "NTP";
	if (dport == 500 || dport == 4500 || dport == 51820)
		return "VPN";
	return "Other";
}

static void ts_parse_conntrack_line(const char *line, struct ts_summary *s)
{
	char l3[16], proto[16], src[TS_IP_MAX];
	unsigned int l3n = 0;
	unsigned long dport_ul = 0;
	const char *p;
	uint64_t bsum = 0;
	int i;

	if (sscanf(line, "%15s %u %15s", l3, &l3n, proto) != 3)
		return;
	src[0] = '\0';
	p = strstr(line, "src=");
	if (p) {
		size_t k = 0;
		p += 4;
		while (p[k] && k + 1 < sizeof(src) &&
		       ((p[k] >= '0' && p[k] <= '9') ||
			(p[k] >= 'a' && p[k] <= 'f') ||
			(p[k] >= 'A' && p[k] <= 'F') ||
			p[k] == '.' || p[k] == ':')) {
			src[k] = p[k];
			k++;
		}
		src[k] = '\0';
	}
	p = strstr(line, "dport=");
	if (p)
		dport_ul = strtoul(p + 6, NULL, 10);
	p = line;
	while ((p = strstr(p, "bytes=")) != NULL) {
		p += 6;
		bsum += (uint64_t)strtoull(p, NULL, 10);
	}

	s->flows++;
	s->total_bytes += bsum;

	const char *cat = ts_classify_proto(proto, (uint16_t)dport_ul);
	for (i = 0; i < s->n_cats; i++) {
		if (strcmp(s->cats[i].name, cat) == 0) {
			s->cats[i].flows++;
			s->cats[i].bytes += bsum;
			goto add_client;
		}
	}
	if (s->n_cats < TS_MAX_CATS) {
		s->cats[s->n_cats].name = cat;
		s->cats[s->n_cats].flows = 1;
		s->cats[s->n_cats].bytes = bsum;
		s->n_cats++;
	}

add_client:
	if (src[0] == '\0')
		return;
	for (i = 0; i < s->n_clients; i++) {
		if (strcmp(s->clients[i].ip, src) == 0) {
			s->clients[i].flows++;
			s->clients[i].bytes += bsum;
			return;
		}
	}
	if (s->n_clients < TS_MAX_CLIENTS) {
		snprintf(s->clients[s->n_clients].ip,
			 sizeof(s->clients[s->n_clients].ip), "%s", src);
		s->clients[s->n_clients].flows = 1;
		s->clients[s->n_clients].bytes = bsum;
		s->n_clients++;
	}
}

static int ts_cmp_cat_desc(const void *a, const void *b)
{
	const struct ts_cat *ca = (const struct ts_cat *)a;
	const struct ts_cat *cb = (const struct ts_cat *)b;
	if (cb->bytes > ca->bytes) return 1;
	if (cb->bytes < ca->bytes) return -1;
	return (cb->flows > ca->flows) - (cb->flows < ca->flows);
}

static int ts_cmp_cli_desc(const void *a, const void *b)
{
	const struct ts_client *ca = (const struct ts_client *)a;
	const struct ts_client *cb = (const struct ts_client *)b;
	if (cb->bytes > ca->bytes) return 1;
	if (cb->bytes < ca->bytes) return -1;
	return (cb->flows > ca->flows) - (cb->flows < ca->flows);
}

static void ts_read_file(const char *path, struct ts_summary *s)
{
	FILE *f;
	char line[512];

	memset(s, 0, sizeof(*s));
	f = fopen(path, "r");
	if (!f)
		return;
	while (fgets(line, sizeof(line), f))
		ts_parse_conntrack_line(line, s);
	fclose(f);
	if (s->n_cats > 1)
		qsort(s->cats, (size_t)s->n_cats, sizeof(s->cats[0]), ts_cmp_cat_desc);
	if (s->n_clients > 1)
		qsort(s->clients, (size_t)s->n_clients, sizeof(s->clients[0]), ts_cmp_cli_desc);
}

static int handle_get_traffic_summary(struct ubus_context *ctx,
				      struct ubus_object *obj,
				      struct ubus_request_data *req,
				      const char *method,
				      struct blob_attr *msg)
{
	struct ts_summary s;
	void *arr, *sub;
	int i, lim;
	(void)obj;
	(void)method;
	(void)msg;

	ts_read_file("/proc/net/nf_conntrack", &s);
	blob_buf_init(&b, 0);
	blobmsg_add_u8(&b, "ok", true);
	blobmsg_add_u32(&b, "flows", s.flows);
	blobmsg_add_u64(&b, "total_bytes", s.total_bytes);

	arr = blobmsg_open_array(&b, "categories");
	for (i = 0; i < s.n_cats; i++) {
		sub = blobmsg_open_table(&b, NULL);
		blobmsg_add_string(&b, "name", s.cats[i].name);
		blobmsg_add_u32(&b, "flows", s.cats[i].flows);
		blobmsg_add_u64(&b, "bytes", s.cats[i].bytes);
		blobmsg_close_table(&b, sub);
	}
	blobmsg_close_array(&b, arr);

	arr = blobmsg_open_array(&b, "clients");
	lim = s.n_clients < TS_TOP_CLIENTS ? s.n_clients : TS_TOP_CLIENTS;
	for (i = 0; i < lim; i++) {
		sub = blobmsg_open_table(&b, NULL);
		blobmsg_add_string(&b, "ip", s.clients[i].ip);
		blobmsg_add_u32(&b, "flows", s.clients[i].flows);
		blobmsg_add_u64(&b, "bytes", s.clients[i].bytes);
		blobmsg_close_table(&b, sub);
	}
	blobmsg_close_array(&b, arr);

	ubus_send_reply(ctx, req, b.head);
	return 0;
}

static const struct ubus_method i29_methods[] = {
	UBUS_METHOD_NOARG("getFast", handle_get_fast),
	UBUS_METHOD("getHistory", handle_get_history, hist_policy),
	UBUS_METHOD_NOARG("getStats", handle_get_stats),
	UBUS_METHOD_NOARG("getHealth", handle_get_health),
	UBUS_METHOD_NOARG("getTrafficSummary", handle_get_traffic_summary),
	UBUS_METHOD_NOARG("resetNdr", handle_reset_ndr),
};

static struct ubus_object_type i29_obj_type =
	UBUS_OBJECT_TYPE("i29prod", i29_methods);

static struct ubus_object i29_obj = {
	.name = "i29prod",
	.type = &i29_obj_type,
	.methods = i29_methods,
	.n_methods = ARRAY_SIZE(i29_methods),
};
