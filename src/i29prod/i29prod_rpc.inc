/* Ubus RPC handlers, included from i29prod.c */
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
	blobmsg_add_u8(&b, "watchdog", g.chk_watchdog);
	blobmsg_add_u8(&b, "steerd", g.chk_steerd);
	blobmsg_add_u8(&b, "mem_ok", g.chk_mem_ok);
	blobmsg_add_u8(&b, "overlay_ok", g.chk_overlay_ok);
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
	if (g.has_temp)
		blobmsg_add_u32(&b, "temp_c", (uint32_t)g.temp_c);
	if (g.has_soc_temp)
		blobmsg_add_u32(&b, "soc_temp_c", (uint32_t)g.soc_temp_c);
	if (g.has_rf24_temp)
		blobmsg_add_u32(&b, "rf24_temp_c", (uint32_t)g.rf24_temp_c);
	if (g.has_rf5_temp)
		blobmsg_add_u32(&b, "rf5_temp_c", (uint32_t)g.rf5_temp_c);
	/* i29-thermal acts on the processor (115 C) when the radios give no
	 * temperature, as on the i29. */
	bool soc_only = !g.has_rf24_temp && !g.has_rf5_temp;
	blobmsg_add_u32(&b, "low_c", soc_only ? 110 : 105);
	blobmsg_add_u32(&b, "high_c", soc_only ? 115 : 110);
	blobmsg_add_u8(&b, "guard_running", g.services.thermal);
	blobmsg_close_table(&b, tbl);

	/* The flows of the router mode; the same names as the plugin */
	tbl = blobmsg_open_table(&b, "ppa");
	blobmsg_add_u8(&b, "lan_enabled", g.offload.on);
	blobmsg_add_u8(&b, "wan_enabled", g.offload.on);
	blobmsg_add_u32(&b, "route_hw", g.offload.hw);
	blobmsg_add_u32(&b, "route_sw", g.offload.sw);
	blobmsg_add_u32(&b, "hw_ratio_pct", (uint32_t)g.offload.hw_ratio_pct);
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
		if (r->has_rxd)
			blobmsg_add_u64(&b, "rx_dropped", r->rx_dropped);
		if (r->has_load) {
			blobmsg_add_u32(&b, "channel_load_pct", (uint32_t)r->channel_load_pct);
			blobmsg_add_u32(&b, "channel_util_pct", (uint32_t)r->channel_util_pct);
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
		if (s->tx_mbps > 0.0)
			blobmsg_add_double(&b, "tx_mbps", s->tx_mbps);
		if (s->rx_mbps > 0.0)
			blobmsg_add_double(&b, "rx_mbps", s->rx_mbps);
		if (s->tx_bitrate[0])
			blobmsg_add_string(&b, "tx_bitrate", s->tx_bitrate);
		/* Not what a client sends (269 bytes for 17,861 packets), nor its retries and failures (always 0) */
		blobmsg_add_u64(&b, "tx_bytes", s->tx_bytes);
		blobmsg_add_u32(&b, "inactive_ms", s->inactive_ms);
		blobmsg_add_u32(&b, "connected_sec", s->connected_sec);
		blobmsg_close_table(&b, sub);
	}
	blobmsg_close_array(&b, arr);
	story_put_drops(time(NULL));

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
		if (g.netdevs[i].has_errs) {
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
	blobmsg_add_u32(&b, "fast_forks",
			g.nl_ready ? 0u : (uint32_t)(g.n_radios > 0 ? g.n_radios : 2));
	blobmsg_add_string(&b, "platform", "owrt");
	tbl = blobmsg_open_table(&b, "caps");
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
	blobmsg_add_string(&b, "platform", "owrt");
	append_health_fields();
	ubus_send_reply(ctx, req, b.head);
	return 0;
}

static const struct ubus_method i29_methods[] = {
	UBUS_METHOD_NOARG("getFast", handle_get_fast),
	UBUS_METHOD("getHistory", handle_get_history, hist_policy),
	UBUS_METHOD_NOARG("getStats", handle_get_stats),
	UBUS_METHOD_NOARG("getHealth", handle_get_health),
	UBUS_METHOD("getStory", handle_get_story, story_policy),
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
