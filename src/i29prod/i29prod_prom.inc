/* Prometheus metrics writer, included from i29prod.c */
static void fputs_prom_esc(FILE *f, const char *s)
{
	if (!s)
		return;
	for (; *s; s++) {
		if (*s == '\\')
			fputs("\\\\", f);
		else if (*s == '"')
			fputs("\\\"", f);
		else if (*s == '\n')
			fputs("\\n", f);
		else
			fputc(*s, f);
	}
}

static void fputs_prom_label(FILE *f, const char *name, const char *value)
{
	fputs(name, f);
	fputc('"', f);
	fputs_prom_esc(f, value);
	fputc('"', f);
}

static void write_prom_file(void)
{
	FILE *f = fopen(PROM_TMP_PATH, "w");
	int counts[MAX_RADIOS] = {0};
	uint64_t rss_b;
	time_t now = time(NULL);

	if (!f)
		return;

	fprintf(f, "# i29prod_ts %llu\n", (unsigned long long)now);

	if (g.has_temp) {
		fputs("# HELP i29_radio_temp_celsius Intel Wave Wi-Fi 6 SoC temperature in Celsius\n"
		      "# TYPE i29_radio_temp_celsius gauge\n", f);
		fprintf(f, "i29_radio_temp_celsius %d\n", g.temp_c);
	}
	if (g.has_rf24_temp || g.has_rf5_temp) {
		fputs("# HELP i29_radio_rf_temp_celsius Intel Wave RF front-end temperature in Celsius\n"
		      "# TYPE i29_radio_rf_temp_celsius gauge\n", f);
		if (g.has_rf24_temp)
			fprintf(f, "i29_radio_rf_temp_celsius{band=\"2.4g\"} %d\n", g.rf24_temp_c);
		if (g.has_rf5_temp)
			fprintf(f, "i29_radio_rf_temp_celsius{band=\"5g\"} %d\n", g.rf5_temp_c);
	}

	fprintf(f,
		"# HELP i29_radio_thermal_guard_running Thermal protection script running (1=yes, 0=no)\n"
		"# TYPE i29_radio_thermal_guard_running gauge\n"
		"i29_radio_thermal_guard_running %d\n",
		g.services.thermal ? 1 : 0);

	fprintf(f,
		"# HELP i29_ppa_lan_enabled Intel PPA LAN hardware offload enabled\n"
		"# TYPE i29_ppa_lan_enabled gauge\n"
		"i29_ppa_lan_enabled %d\n"
		"# HELP i29_ppa_wan_enabled Intel PPA WAN hardware offload enabled\n"
		"# TYPE i29_ppa_wan_enabled gauge\n"
		"i29_ppa_wan_enabled %d\n"
		"# HELP i29_ppa_lan_collisions Intel PPA LAN hash collision count\n"
		"# TYPE i29_ppa_lan_collisions gauge\n"
		"i29_ppa_lan_collisions %u\n"
		"# HELP i29_ppa_wan_collisions Intel PPA WAN hash collision count\n"
		"# TYPE i29_ppa_wan_collisions gauge\n"
		"i29_ppa_wan_collisions %u\n"
		"# HELP i29_ppa_bridge_hw_sessions Active Intel PPA bridged sessions offloaded to HW\n"
		"# TYPE i29_ppa_bridge_hw_sessions gauge\n"
		"i29_ppa_bridge_hw_sessions %u\n"
		"# HELP i29_ppa_route_hw_sessions Active Intel PPA routed sessions offloaded to HW\n"
		"# TYPE i29_ppa_route_hw_sessions gauge\n"
		"i29_ppa_route_hw_sessions %u\n"
		"# HELP i29_ppa_route_sw_sessions Active Intel PPA routed sessions in SW path\n"
		"# TYPE i29_ppa_route_sw_sessions gauge\n"
		"i29_ppa_route_sw_sessions %u\n"
		"# HELP i29_ppa_hw_ratio_percent Intel PPA hardware offload session ratio (0-100)\n"
		"# TYPE i29_ppa_hw_ratio_percent gauge\n"
		"i29_ppa_hw_ratio_percent %u\n"
		"# HELP i29_ppa_bridge_hw_ratio_percent Intel PPA bridged client hardware offload ratio (0-100)\n"
		"# TYPE i29_ppa_bridge_hw_ratio_percent gauge\n"
		"i29_ppa_bridge_hw_ratio_percent %u\n"
		"# HELP i29_ppa_mpe_ipv4_sessions Active MPEFW IPv4 sessions\n"
		"# TYPE i29_ppa_mpe_ipv4_sessions gauge\n"
		"i29_ppa_mpe_ipv4_sessions %u\n"
		"# HELP i29_ppa_mpe_ipv6_sessions Active MPEFW IPv6 sessions\n"
		"# TYPE i29_ppa_mpe_ipv6_sessions gauge\n"
		"i29_ppa_mpe_ipv6_sessions %u\n",
		g.ppa.lan_enabled ? 1 : 0,
		g.ppa.wan_enabled ? 1 : 0,
		g.ppa.lan_collisions,
		g.ppa.wan_collisions,
		g.ppa.bridge_hw,
		g.ppa.route_hw,
		g.ppa.route_sw,
		(unsigned)g.ppa.hw_ratio_pct,
		(unsigned)g.ppa.bridge_hw_pct,
		g.ppa.mpe_ipv4,
		g.ppa.mpe_ipv6);

	fprintf(f,
		"# HELP i29_ndr_arp_spoof_total Passive ARP spoofing/IP conflict anomalies detected\n"
		"# TYPE i29_ndr_arp_spoof_total counter\n"
		"i29_ndr_arp_spoof_total %u\n"
		"# HELP i29_ndr_rogue_dhcp_total Passive Rogue DHCP server responses detected\n"
		"# TYPE i29_ndr_rogue_dhcp_total counter\n"
		"i29_ndr_rogue_dhcp_total %u\n"
		"# HELP i29_ndr_dhcp_servers Distinct LAN DHCP servers observed\n"
		"# TYPE i29_ndr_dhcp_servers gauge\n"
		"i29_ndr_dhcp_servers %d\n",
		g.ndr.arp_spoof_total,
		g.ndr.rogue_dhcp_total,
		g.ndr.n_dhcp_servers);

	fputs("# HELP i29_switch_port_up Ethernet switch port link state (1=up, 0=down)\n"
	      "# TYPE i29_switch_port_up gauge\n", f);
	for (int i = 0; i < MAX_PORTS; i++) {
		fputs("i29_switch_port_up{", f);
		fputs_prom_label(f, "port=", g.ports[i].name);
		fputc(',', f);
		fputs_prom_label(f, "role=", g.ports[i].role);
		fprintf(f, "} %d\n", g.ports[i].up ? 1 : 0);
	}
	fputs("# HELP i29_switch_port_speed_mbps Ethernet switch port negotiated speed in Mbps\n"
	      "# TYPE i29_switch_port_speed_mbps gauge\n", f);
	for (int i = 0; i < MAX_PORTS; i++) {
		fputs("i29_switch_port_speed_mbps{", f);
		fputs_prom_label(f, "port=", g.ports[i].name);
		fputc(',', f);
		fputs_prom_label(f, "role=", g.ports[i].role);
		fprintf(f, "} %d\n", g.ports[i].speed);
	}
	fputs("# HELP i29_switch_port_link_down_total Cable link drops seen on the port since i29prod started\n"
	      "# TYPE i29_switch_port_link_down_total counter\n", f);
	for (int i = 0; i < MAX_PORTS; i++) {
		fputs("i29_switch_port_link_down_total{", f);
		fputs_prom_label(f, "port=", g.ports[i].name);
		fputc(',', f);
		fputs_prom_label(f, "role=", g.ports[i].role);
		fprintf(f, "} %u\n", g.port_flaps[i].downs);
	}

	for (int s = 0; s < g.n_stations; s++) {
		for (int r = 0; r < g.n_radios; r++) {
			if (strcmp(g.stations[s].ifname, g.radios[r].ifname) == 0) {
				counts[r]++;
				break;
			}
		}
	}

	if (g.n_radios > 0) {
		bool wrote_air = false;
		fputs("# HELP i29_wifi_stations_count Associated Wi-Fi stations per radio\n"
		      "# TYPE i29_wifi_stations_count gauge\n", f);
		for (int r = 0; r < g.n_radios; r++) {
			fprintf(f, "i29_wifi_stations_count{band=\"");
			fputs_prom_esc(f, g.radios[r].band);
			fputs("\",ifname=\"", f);
			fputs_prom_esc(f, g.radios[r].ifname);
			fputs("\",ssid=\"", f);
			fputs_prom_esc(f, g.radios[r].ssid);
			fprintf(f, "\"} %d\n", counts[r]);
			if (g.radios[r].has_airtime)
				wrote_air = true;
		}
		if (wrote_air) {
			fputs("# HELP i29_radio_channel_util_percent Radio channel utilization percentage\n"
			      "# TYPE i29_radio_channel_util_percent gauge\n", f);
			for (int r = 0; r < g.n_radios; r++) {
				if (!g.radios[r].has_airtime && !g.radios[r].has_load)
					continue;
				fputs("i29_radio_channel_util_percent{", f);
				fputs_prom_label(f, "band=", g.radios[r].band);
				fputc(',', f);
				fputs_prom_label(f, "ifname=", g.radios[r].ifname);
				fprintf(f, "} %d\n", g.radios[r].channel_util_pct);
			}
			fputs("# HELP i29_radio_airtime_percent Radio total airtime percentage\n"
			      "# TYPE i29_radio_airtime_percent gauge\n", f);
			for (int r = 0; r < g.n_radios; r++) {
				if (!g.radios[r].has_airtime)
					continue;
				fputs("i29_radio_airtime_percent{", f);
				fputs_prom_label(f, "band=", g.radios[r].band);
				fputc(',', f);
				fputs_prom_label(f, "ifname=", g.radios[r].ifname);
				fprintf(f, "} %d\n", g.radios[r].airtime_pct);
			}
			fputs("# HELP i29_radio_airtime_efficiency_bps Radio airtime efficiency in bytes per second\n"
			      "# TYPE i29_radio_airtime_efficiency_bps gauge\n", f);
			for (int r = 0; r < g.n_radios; r++) {
				if (!g.radios[r].has_airtime)
					continue;
				fputs("i29_radio_airtime_efficiency_bps{", f);
				fputs_prom_label(f, "band=", g.radios[r].band);
				fputc(',', f);
				fputs_prom_label(f, "ifname=", g.radios[r].ifname);
				fprintf(f, "} %llu\n", (unsigned long long)g.radios[r].airtime_eff_bps);
			}
		}
	}

	if (g.n_stations > 0) {
		bool wrote_hdr = false;
		bool wrote_sta_air = false;
		for (int s = 0; s < g.n_stations; s++) {
			if (!g.stations[s].has_signal)
				continue;
			if (!wrote_hdr) {
				fputs("# HELP i29_wifi_station_signal_dbm Station signal strength in dBm\n"
				      "# TYPE i29_wifi_station_signal_dbm gauge\n", f);
				wrote_hdr = true;
			}
			fputs("i29_wifi_station_signal_dbm{", f);
			fputs_prom_label(f, "band=", g.stations[s].band);
			fputc(',', f);
			fputs_prom_label(f, "ifname=", g.stations[s].ifname);
			fputc(',', f);
			fputs_prom_label(f, "mac=", g.stations[s].mac);
			fputc(',', f);
			fputs_prom_label(f, "ip=", g.stations[s].ip);
			fprintf(f, "} %d\n", g.stations[s].signal);
		}
		for (int s = 0; s < g.n_stations; s++) {
			if (!g.stations[s].has_airtime)
				continue;
			if (!wrote_sta_air) {
				fputs("# HELP i29_wifi_station_airtime_percent Station airtime usage percentage\n"
				      "# TYPE i29_wifi_station_airtime_percent gauge\n", f);
				wrote_sta_air = true;
			}
			fputs("i29_wifi_station_airtime_percent{", f);
			fputs_prom_label(f, "band=", g.stations[s].band);
			fputc(',', f);
			fputs_prom_label(f, "ifname=", g.stations[s].ifname);
			fputc(',', f);
			fputs_prom_label(f, "mac=", g.stations[s].mac);
			fputc(',', f);
			fputs_prom_label(f, "ip=", g.stations[s].ip);
			fprintf(f, "} %d\n", g.stations[s].airtime_pct);
		}
		if (!g.owrt)
			fputs("# HELP i29_wifi_station_rx_bytes_total Station received bytes\n"
			      "# TYPE i29_wifi_station_rx_bytes_total counter\n", f);
		for (int s = 0; !g.owrt && s < g.n_stations; s++) {
			fputs("i29_wifi_station_rx_bytes_total{", f);
			fputs_prom_label(f, "band=", g.stations[s].band);
			fputc(',', f);
			fputs_prom_label(f, "ifname=", g.stations[s].ifname);
			fputc(',', f);
			fputs_prom_label(f, "mac=", g.stations[s].mac);
			fputc(',', f);
			fputs_prom_label(f, "ip=", g.stations[s].ip);
			fprintf(f, "} %llu\n", (unsigned long long)g.stations[s].rx_bytes);
		}
		fputs("# HELP i29_wifi_station_tx_bytes_total Station transmitted bytes\n"
		      "# TYPE i29_wifi_station_tx_bytes_total counter\n", f);
		for (int s = 0; s < g.n_stations; s++) {
			fputs("i29_wifi_station_tx_bytes_total{", f);
			fputs_prom_label(f, "band=", g.stations[s].band);
			fputc(',', f);
			fputs_prom_label(f, "ifname=", g.stations[s].ifname);
			fputc(',', f);
			fputs_prom_label(f, "mac=", g.stations[s].mac);
			fputc(',', f);
			fputs_prom_label(f, "ip=", g.stations[s].ip);
			fprintf(f, "} %llu\n", (unsigned long long)g.stations[s].tx_bytes);
		}
		if (!g.owrt)
			fputs("# HELP i29_wifi_station_tx_retries_total Station TX retry count\n"
			      "# TYPE i29_wifi_station_tx_retries_total counter\n", f);
		for (int s = 0; !g.owrt && s < g.n_stations; s++) {
			fputs("i29_wifi_station_tx_retries_total{", f);
			fputs_prom_label(f, "band=", g.stations[s].band);
			fputc(',', f);
			fputs_prom_label(f, "ifname=", g.stations[s].ifname);
			fputc(',', f);
			fputs_prom_label(f, "mac=", g.stations[s].mac);
			fputc(',', f);
			fputs_prom_label(f, "ip=", g.stations[s].ip);
			fprintf(f, "} %u\n", g.stations[s].tx_retries);
		}
	}

	fputs("# HELP i29_net_rx_bytes_total Network interface RX bytes\n"
	      "# TYPE i29_net_rx_bytes_total counter\n", f);
	for (int i = 0; i < MAX_NETDEVS; i++) {
		if (!g.netdevs[i].present)
			continue;
		fputs("i29_net_rx_bytes_total{", f);
		fputs_prom_label(f, "iface=", g.netdevs[i].name);
		fprintf(f, "} %llu\n", (unsigned long long)g.netdevs[i].rx_bytes);
	}
	fputs("# HELP i29_net_tx_bytes_total Network interface TX bytes\n"
	      "# TYPE i29_net_tx_bytes_total counter\n", f);
	for (int i = 0; i < MAX_NETDEVS; i++) {
		if (!g.netdevs[i].present)
			continue;
		fputs("i29_net_tx_bytes_total{", f);
		fputs_prom_label(f, "iface=", g.netdevs[i].name);
		fprintf(f, "} %llu\n", (unsigned long long)g.netdevs[i].tx_bytes);
	}

	fprintf(f,
		"# HELP i29_cpu_usage_percent Aggregate Linux CPU utilization percentage\n"
		"# TYPE i29_cpu_usage_percent gauge\n"
		"i29_cpu_usage_percent %.1f\n"
		"# HELP i29_cpu_freq_mhz Current CPU clock frequency in MHz\n"
		"# TYPE i29_cpu_freq_mhz gauge\n"
		"i29_cpu_freq_mhz %u\n"
		"# HELP i29_memory_total_bytes Total RAM bytes\n"
		"# TYPE i29_memory_total_bytes gauge\n"
		"i29_memory_total_bytes %llu\n"
		"# HELP i29_memory_free_bytes Free RAM bytes\n"
		"# TYPE i29_memory_free_bytes gauge\n"
		"i29_memory_free_bytes %llu\n"
		"# HELP i29_memory_available_bytes Available RAM bytes\n"
		"# TYPE i29_memory_available_bytes gauge\n"
		"i29_memory_available_bytes %llu\n"
		"# HELP i29_overlay_total_bytes JFFS2 overlay total bytes\n"
		"# TYPE i29_overlay_total_bytes gauge\n"
		"i29_overlay_total_bytes %llu\n"
		"# HELP i29_overlay_used_bytes JFFS2 overlay used bytes\n"
		"# TYPE i29_overlay_used_bytes gauge\n"
		"i29_overlay_used_bytes %llu\n"
		"# HELP i29_overlay_available_bytes JFFS2 overlay available bytes\n"
		"# TYPE i29_overlay_available_bytes gauge\n"
		"i29_overlay_available_bytes %llu\n"
		"# HELP i29_uptime_seconds System uptime in seconds\n"
		"# TYPE i29_uptime_seconds counter\n"
		"i29_uptime_seconds %llu\n",
		g.cpu_pct,
		(unsigned)(g.cpu_freq_khz / 1000U),
		(unsigned long long)g.mem_total_kb * 1024ULL,
		(unsigned long long)g.mem_free_kb * 1024ULL,
		(unsigned long long)g.mem_avail_kb * 1024ULL,
		(unsigned long long)g.ov_tot_kb * 1024ULL,
		(unsigned long long)g.ov_use_kb * 1024ULL,
		(unsigned long long)g.ov_avl_kb * 1024ULL,
		(unsigned long long)g.uptime_sec);

	fprintf(f,
		"# HELP i29_cpu_load1 1-minute CPU load average\n"
		"# TYPE i29_cpu_load1 gauge\n"
		"i29_cpu_load1 %s\n"
		"# HELP i29_cpu_load5 5-minute CPU load average\n"
		"# TYPE i29_cpu_load5 gauge\n"
		"i29_cpu_load5 %s\n"
		"# HELP i29_cpu_load15 15-minute CPU load average\n"
		"# TYPE i29_cpu_load15 gauge\n"
		"i29_cpu_load15 %s\n"
		"# HELP i29_health_ok Overall i29 Pro invariant health status (1=healthy, 0=alert)\n"
		"# TYPE i29_health_ok gauge\n"
		"i29_health_ok %d\n"
		"# HELP i29_firewall_ratelimit_drops_total Dropped packets by kernel rate-limiting rules\n"
		"# TYPE i29_firewall_ratelimit_drops_total counter\n"
		"i29_firewall_ratelimit_drops_total{rule=\"ssh\"} %llu\n"
		"i29_firewall_ratelimit_drops_total{rule=\"web\"} %llu\n",
		g.load1[0] ? g.load1 : "0",
		g.load5[0] ? g.load5 : "0",
		g.load15[0] ? g.load15 : "0",
		g.health_ok ? 1 : 0,
		(unsigned long long)g.ssh_rl_drops,
		(unsigned long long)g.web_rl_drops);

	rss_b = read_self_rss_bytes();
	fprintf(f,
		"# HELP i29_daemon_rss_bytes Native C i29prod resident memory in bytes\n"
		"# TYPE i29_daemon_rss_bytes gauge\n"
		"i29_daemon_rss_bytes %llu\n"
		"# HELP i29_daemon_fast_collect_ms Last fast collection pass duration in ms\n"
		"# TYPE i29_daemon_fast_collect_ms gauge\n"
		"i29_daemon_fast_collect_ms %.2f\n"
		"# HELP i29_daemon_idle_mode Native daemon adaptive low-CPU idle state (1=idle, 0=active)\n"
		"# TYPE i29_daemon_idle_mode gauge\n"
		"i29_daemon_idle_mode %d\n"
		"# HELP i29_daemon_nl80211_zero_fork 1 when fast station polling uses direct nl80211 Netlink with 0 forks\n"
		"# TYPE i29_daemon_nl80211_zero_fork gauge\n"
		"i29_daemon_nl80211_zero_fork %d\n"
		"# HELP i29_ping_gw_rtt_ms Gateway ICMP round-trip time in ms\n"
		"# TYPE i29_ping_gw_rtt_ms gauge\n"
		"i29_ping_gw_rtt_ms %.2f\n"
		"# HELP i29_ping_gw_loss_percent Gateway ICMP packet loss percent\n"
		"# TYPE i29_ping_gw_loss_percent gauge\n"
		"i29_ping_gw_loss_percent %d\n"
		"# HELP i29_ping_wan_rtt_ms WAN (1.1.1.1) ICMP round-trip time in ms\n"
		"# TYPE i29_ping_wan_rtt_ms gauge\n"
		"i29_ping_wan_rtt_ms %.2f\n"
		"# HELP i29_ping_wan_loss_percent WAN (1.1.1.1) ICMP packet loss percent\n"
		"# TYPE i29_ping_wan_loss_percent gauge\n"
		"i29_ping_wan_loss_percent %d\n",
		(unsigned long long)rss_b, g.last_fast_ms,
		g.idle_mode ? 1 : 0,
		g.nl_ready ? 1 : 0,
		g.gw_ping.rtt_ms, g.gw_ping.loss_pct,
		g.wan_ping.rtt_ms, g.wan_ping.loss_pct);

	fclose(f);
	if (rename(PROM_TMP_PATH, PROM_PATH) == 0) {
		g.prom_writes++;
		g.last_prom_ts = mono_sec();
	}
}
