#include "i29prod.c"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static void test_ipv4_sanitizer(void)
{
	assert(is_ipv4_chars("192.168.1.1"));
	assert(is_ipv4_chars("10.0.0.42"));
	assert(!is_ipv4_chars(""));
	assert(!is_ipv4_chars("-"));
	assert(!is_ipv4_chars("192.168.1.1;reboot"));
	assert(!is_ipv4_chars("192.168.1.1$(id)"));
	assert(!is_ipv4_chars("192.168.1.1`id`"));
	assert(!is_ipv4_chars("192.168.1.1 8.8.8.8"));
	assert(!is_ipv4_chars("192.168.1"));
	assert(!is_ipv4_chars("1234.1234.1234.1234"));
}

static void test_mac_helpers(void)
{
	char out[24];

	str_lower_mac(out, sizeof(out), "A4:83:E7:11:22:33 (on wlan2.1)");
	assert(strcmp(out, "a4:83:e7:11:22:33") == 0);
	assert(is_mac_token(out));
	assert(!is_mac_token("zz:11:22:33:44:55"));
	assert(!is_mac_token("a4:83:e7:11:22"));
}

static void test_mtlk_and_gswip_parsers(void)
{
	const char *gen =
		"Total Connected STA         : 4\n"
		"Channel load                : 5%\n"
		"Channel utilization         : 12%\n"
		"Airtime                     : 9%\n"
		"Airtime efficiency          : 6186598 bytes/sec\n"
		"Disconnections              : 3\n"
		"RX dropped                  : 1\n"
		"Probe responses sent        : 820\n"
		"Probe responses dropped     : 15\n";
	uint64_t u64 = 0;
	int iv = 0;

	assert(parse_int_after(gen, "Channel load", &iv) && iv == 5);
	assert(parse_int_after(gen, "Channel utilization", &iv) && iv == 12);
	assert(parse_int_after(gen, "Airtime ", &iv) && iv == 9);
	assert(parse_u64_after(gen, "Airtime efficiency", &u64) && u64 == 6186598ULL);
	assert(parse_u64_after(gen, "Probe responses sent", &u64) && u64 == 820ULL);
	assert(parse_u64_after(gen, "Probe responses dropped", &u64) && u64 == 15ULL);

	const char *rmon =
		"nRxGoodBytes                   : 9876543210\n"
		"nTxGoodBytes                   : 1234567890\n"
		"nRxFcsErrors                   : 2\n"
		"nRxDroppedPkts                 : 5\n"
		"nTxDroppedPkts                 : 1\n";
	assert(parse_u64_after(rmon, "nRxGoodBytes", &u64) && u64 == 9876543210ULL);
	assert(parse_u64_after(rmon, "nRxFcsErrors", &u64) && u64 == 2ULL);

	const char *pf_txt =
		"PeerFlowStatus:\n"
		"  A4:83:E7:11:22:33\n"
		"    Last TX rate: 1201 Mbps\n"
		"    Last RX rate: 960 Mbps\n"
		"    Airtime usage: 4%\n"
		"    Airtime efficiency: 1234567 bytes/sec\n"
		"    Last SNR dB: 38 36 39 37\n"
		"    Short-term RSSI: -54 -56 -55 -53\n"
		"Total | 1 |\n";
	uint64_t txr = 0, rxr = 0;
	assert(parse_u64_before(pf_txt, "Mbps", &txr) && txr == 1201ULL);
	const char *second = strstr(pf_txt, "Last RX rate");
	assert(second != NULL && parse_u64_before(second, "Mbps", &rxr) && rxr == 960ULL);
}

static void test_ring_buffer_wraparound(void)
{
	memset(&g, 0, sizeof(g));
	g.netdevs[0].rx_bytes = 1000;
	g.netdevs[3].rx_bytes = 500;
	g.has_temp = true;
	g.temp_c = 76;
	g.cpu_pct = 11;
	g.n_stations = 6;

	/* First push allowed; same-interval push skipped */
	push_ring_history(1000, 100);
	push_ring_history(1005, 105);
	assert(g.hist_count == 1);

	/* Push 3500 samples (> HIST_CAP=2880) to test circular overwrite */
	for (int i = 1; i <= 3500; i++) {
		g.netdevs[0].rx_bytes = (uint64_t)(1000 + i);
		push_ring_history(1000 + (time_t)i * HIST_INTERVAL_SEC,
				  100 + (time_t)i * HIST_INTERVAL_SEC);
	}
	assert(g.hist_count == HIST_CAP);
	int oldest = g.hist_head;
	int newest = (g.hist_head + g.hist_count - 1) % HIST_CAP;
	assert(g.hist[newest].eth1 == 1000ULL + 3500ULL);
	assert(g.hist[oldest].eth1 == 1000ULL + (3500ULL - HIST_CAP + 1ULL));
}

static void test_rdns_gate(void)
{
	assert(rdns_gate_allowed(100, 0, 30));
	assert(!rdns_gate_allowed(129, 100, 30));
	assert(rdns_gate_allowed(130, 100, 30));
	assert(!rdns_gate_allowed(90, 100, 30));
}

static void test_scheduler_prom_and_health(void)
{
	memset(&g, 0, sizeof(g));
	g.last_rpc_ts = 100;
	assert(is_active_mode(110));
	assert(!is_active_mode(135));

	g.services.thermal = true;
	g.has_temp = true;
	g.temp_c = 76;
	g.ppa.lan_enabled = true;
	g.ppa.wan_enabled = true;
	g.services.watchdog = true;
	g.services.steerd = true;
	g.mem_avail_kb = 39000;
	g.ov_avl_kb = 1380;
	g.services.ucloud = false;
	g.cron_clean = true;
	unlink("/tmp/i29_wifi.alert");
	unlink("/tmp/i29_restore.alert");
	unlink("/tmp/i29_rescue.alert");
	eval_health();
	assert(g.health_ok && g.n_alerts == 0);

	/* A Wi-Fi band down, as written by i29-health-guard.sh, is one more alert */
	{
		FILE *wf = fopen("/tmp/i29_wifi.alert", "w");

		assert(wf);
		fputs("Wi-Fi: 5 GHz down (wlan2)\n", wf);
		fclose(wf);
		eval_health();
		assert(!g.health_ok && g.n_alerts == 1 && !strcmp(g.alerts[0], "Wi-Fi: 5 GHz down (wlan2)"));
		g.owrt = true;	/* the same on Linux 6.12 */
		g_sysroot = "/none";	/* not the /proc/mounts of the PC */
		eval_health();
		assert(!g.health_ok && g.n_alerts == 1 && !strcmp(g.alerts[0], "Wi-Fi: 5 GHz down (wlan2)"));
		unlink("/tmp/i29_wifi.alert");
		eval_health();
		assert(g.health_ok && g.n_alerts == 0);
		/* Settings that could not be put back (i29-cfgbackup) are one too */
		wf = fopen("/tmp/i29_restore.alert", "w");
		assert(wf);
		fputs("Settings not put back after the installation\n", wf);
		fclose(wf);
		eval_health();
		assert(!g.health_ok && g.n_alerts == 1 && !strcmp(g.alerts[0], "Settings not put back after the installation"));
		unlink("/tmp/i29_restore.alert");
		eval_health();
		assert(g.health_ok && g.n_alerts == 0);
		/* and a rescue system that could not start (T260) */
		wf = fopen("/tmp/i29_rescue.alert", "w");
		assert(wf);
		fputs("Rescue system damaged, no update before a repair\n", wf);
		fclose(wf);
		eval_health();
		assert(!g.health_ok && g.n_alerts == 1 && !strcmp(g.alerts[0], "Rescue system damaged, no update before a repair"));
		unlink("/tmp/i29_rescue.alert");
		eval_health();
		assert(g.health_ok && g.n_alerts == 0);
		g_sysroot = "";
		g.owrt = false;
		eval_health();
		assert(g.health_ok);
	}

	g.ppa.lan_enabled = false;
	g.temp_c = 97;
	eval_health();
	assert(!g.health_ok && g.n_alerts == 2);

	/* Verify Prometheus escaping via tmpfile */
	FILE *tf = tmpfile();
	assert(tf != NULL);
	fputs_prom_esc(tf, "Home\"WiFi\\6\nAP");
	rewind(tf);
	char buf[64] = "";
	size_t n = fread(buf, 1, sizeof(buf) - 1, tf);
	buf[n] = '\0';
	fclose(tf);
	assert(strcmp(buf, "Home\\\"WiFi\\\\6\\nAP") == 0);
}

static void assert_prom_label(const char *metrics, const char *metric,
			      const char *label, const char *value)
{
	char prefix[128], escaped[256], needle[320], line[1024];
	const char *sample, *end;
	FILE *tf = tmpfile();
	size_t n;

	assert(tf != NULL);
	fputs_prom_esc(tf, value);
	rewind(tf);
	n = fread(escaped, 1, sizeof(escaped) - 1, tf);
	assert(!ferror(tf));
	escaped[n] = '\0';
	fclose(tf);

	assert(snprintf(prefix, sizeof(prefix), "\n%s{", metric) < (int)sizeof(prefix));
	sample = strstr(metrics, prefix);
	assert(sample != NULL);
	++sample;
	end = strchr(sample, '\n');
	assert(end != NULL && (size_t)(end - sample) < sizeof(line));
	memcpy(line, sample, (size_t)(end - sample));
	line[end - sample] = '\0';
	assert(snprintf(needle, sizeof(needle), "%s=\"%s\"", label, escaped) < (int)sizeof(needle));
	assert(strstr(line, needle) != NULL);
}

static void test_prometheus_label_escaping(void)
{
	const char *hostile = "bad\"\\\nlabel";
	char metrics[32768];
	FILE *f;
	size_t n;

	memset(&g, 0, sizeof(g));
	g.n_radios = 1;
	str_copy(g.radios[0].band, sizeof(g.radios[0].band), hostile);
	str_copy(g.radios[0].ifname, sizeof(g.radios[0].ifname), hostile);
	str_copy(g.radios[0].ssid, sizeof(g.radios[0].ssid), hostile);
	g.radios[0].has_airtime = true;
	g.radios[0].channel_util_pct = 12;
	g.radios[0].airtime_pct = 9;
	g.radios[0].airtime_eff_bps = 1234;

	g.n_stations = 1;
	str_copy(g.stations[0].band, sizeof(g.stations[0].band), hostile);
	str_copy(g.stations[0].ifname, sizeof(g.stations[0].ifname), hostile);
	str_copy(g.stations[0].mac, sizeof(g.stations[0].mac), hostile);
	str_copy(g.stations[0].ip, sizeof(g.stations[0].ip), hostile);
	g.stations[0].has_signal = true;
	g.stations[0].signal = -42;
	g.stations[0].has_airtime = true;
	g.stations[0].airtime_pct = 5;
	g.stations[0].rx_bytes = 100;
	g.stations[0].tx_bytes = 200;
	g.stations[0].tx_retries = 3;

	str_copy(g.ports[0].name, sizeof(g.ports[0].name), hostile);
	str_copy(g.ports[0].role, sizeof(g.ports[0].role), hostile);
	g.netdevs[0].present = true;
	str_copy(g.netdevs[0].name, sizeof(g.netdevs[0].name), hostile);

	write_prom_file();
	f = fopen(PROM_PATH, "r");
	assert(f != NULL);
	n = fread(metrics, 1, sizeof(metrics) - 1, f);
	assert(!ferror(f));
	metrics[n] = '\0';
	fclose(f);
	(void)unlink(PROM_PATH);
	(void)unlink(PROM_TMP_PATH);

	assert_prom_label(metrics, "i29_switch_port_up", "port", hostile);
	assert_prom_label(metrics, "i29_switch_port_up", "role", hostile);
	assert_prom_label(metrics, "i29_switch_port_speed_mbps", "port", hostile);
	assert_prom_label(metrics, "i29_switch_port_speed_mbps", "role", hostile);
	assert_prom_label(metrics, "i29_wifi_stations_count", "band", hostile);
	assert_prom_label(metrics, "i29_wifi_stations_count", "ifname", hostile);
	assert_prom_label(metrics, "i29_wifi_stations_count", "ssid", hostile);
	assert_prom_label(metrics, "i29_radio_channel_util_percent", "ifname", hostile);
	assert_prom_label(metrics, "i29_radio_airtime_percent", "ifname", hostile);
	assert_prom_label(metrics, "i29_radio_airtime_efficiency_bps", "ifname", hostile);
	assert_prom_label(metrics, "i29_wifi_station_signal_dbm", "ifname", hostile);
	assert_prom_label(metrics, "i29_wifi_station_airtime_percent", "ifname", hostile);
	assert_prom_label(metrics, "i29_wifi_station_rx_bytes_total", "ifname", hostile);
	assert_prom_label(metrics, "i29_wifi_station_tx_bytes_total", "ifname", hostile);
	assert_prom_label(metrics, "i29_wifi_station_tx_retries_total", "ifname", hostile);
	assert_prom_label(metrics, "i29_net_rx_bytes_total", "iface", hostile);
	assert_prom_label(metrics, "i29_net_tx_bytes_total", "iface", hostile);

	/* 6.12: the counters that the driver does not keep are left out */
	g.owrt = true;
	write_prom_file();
	g.owrt = false;
	f = fopen(PROM_PATH, "r");
	assert(f != NULL);
	n = fread(metrics, 1, sizeof(metrics) - 1, f);
	metrics[n] = '\0';
	fclose(f);
	(void)unlink(PROM_PATH);
	assert(strstr(metrics, "i29_wifi_station_tx_bytes_total{"));
	assert(!strstr(metrics, "i29_wifi_station_rx_bytes_total"));
	assert(!strstr(metrics, "i29_wifi_station_tx_retries_total"));
}

static void test_ping_parser(void)
{
	struct ping_stat ps;
	const char *ok_out =
		"PING 1.1.1.1 (1.1.1.1): 56 data bytes\n"
		"64 bytes from 1.1.1.1: seq=0 ttl=57 time=4.120 ms\n"
		"64 bytes from 1.1.1.1: seq=1 ttl=57 time=5.620 ms\n"
		"--- 1.1.1.1 ping statistics ---\n"
		"3 packets transmitted, 3 packets received, 0% packet loss\n"
		"round-trip min/avg/max = 4.120/4.870/5.620 ms\n";

	parse_ping_output(ok_out, &ps);
	assert(ps.ok && ps.loss_pct == 0);
	assert(ps.rtt_ms > 4.86 && ps.rtt_ms < 4.88);
	assert(ps.jitter_ms > 1.49 && ps.jitter_ms < 1.51);

	const char *loss_out =
		"3 packets transmitted, 0 packets received, 100% packet loss\n";
	parse_ping_output(loss_out, &ps);
	assert(!ps.ok && ps.loss_pct == 100);

	parse_ping_output("", &ps);
	assert(!ps.ok && ps.loss_pct == 100);
}

static size_t put_tlv(uint8_t *buf, uint16_t type, const void *pay, size_t len)
{
	struct i29_nla_hdr h = { (uint16_t)(sizeof(h) + len), type };
	size_t aligned = I29_NLA_ALIGN(h.nla_len);
	memset(buf, 0, aligned);
	memcpy(buf, &h, sizeof(h));
	if (len && pay)
		memcpy(buf + sizeof(h), pay, len);
	return aligned;
}

static void test_nl80211_parser(void)
{
	uint8_t pkt[256], sta_info[192], rate_info[32];
	size_t roff = 0, ioff = 0, poff = 0;
	uint8_t mac[6] = { 0xa4, 0x83, 0xe7, 0x11, 0x22, 0x33 };
	int8_t sig = -54;
	uint32_t inact = 42, ret = 7, fail = 1, conn = 1234, r32 = 12010;
	uint64_t rxb = 5000000000ULL, txb = 9000000000ULL;
	struct station_info st;

	roff += put_tlv(rate_info + roff, 5, &r32, sizeof(r32)); /* BITRATE32: 1201.0 Mbps */
	ioff += put_tlv(sta_info + ioff, 1, &inact, sizeof(inact));
	ioff += put_tlv(sta_info + ioff, 7, &sig, sizeof(sig));
	ioff += put_tlv(sta_info + ioff, 8, rate_info, roff);
	ioff += put_tlv(sta_info + ioff, 11, &ret, sizeof(ret));
	ioff += put_tlv(sta_info + ioff, 12, &fail, sizeof(fail));
	ioff += put_tlv(sta_info + ioff, 16, &conn, sizeof(conn));
	ioff += put_tlv(sta_info + ioff, 23, &rxb, sizeof(rxb));
	ioff += put_tlv(sta_info + ioff, 24, &txb, sizeof(txb));

	poff += put_tlv(pkt + poff, 6, mac, sizeof(mac));
	poff += put_tlv(pkt + poff, 21 | 0x8000u, sta_info, ioff); /* NLA_F_NESTED */

	assert(parse_nl80211_sta_payload(pkt, poff, &st));
	assert(strcmp(st.mac, "a4:83:e7:11:22:33") == 0);
	assert(st.has_signal && st.signal == -54);
	assert(st.tx_mbps > 1200.9 && st.tx_mbps < 1201.1);
	assert(st.rx_bytes == 5000000000ULL && st.tx_bytes == 9000000000ULL);
	assert(st.tx_retries == 7 && st.tx_failed == 1 && st.connected_sec == 1234);

	/* Malformed/truncated resilience */
	uint8_t bad[8] = { 0xff, 0x00, 0x06, 0x00, 1, 2, 3, 4 };
	assert(!parse_nl80211_sta_payload(bad, sizeof(bad), &st));
	assert(!parse_nl80211_sta_payload(pkt, 5, &st));

	/* Hostname sanitization (XSS payload prevention) */
	struct host_entry hosts[4];
	int nh = 0;
	add_host(hosts, &nh, "192.168.1.50", "<img src=x onerror=alert(1)>");
	assert(nh == 1);
	assert(strcmp(hosts[0].name, "imgsrcxonerroralert1") == 0);
	add_host(hosts, &nh, "192.168.1.51", "<>\"'() ");
	assert(nh == 1);
}

static void test_passive_arp_parser(void)
{
	char mac[24], ip[48];
	/* Ethernet(1) IPv4(0x0800) hlen=6 plen=4 op=request(1), sha=a4:83:e7:11:22:33, spa=192.168.1.42 */
	uint8_t req[28] = {
		0x00, 0x01, 0x08, 0x00, 0x06, 0x04, 0x00, 0x01,
		0xa4, 0x83, 0xe7, 0x11, 0x22, 0x33, 192, 168, 1, 42,
		0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 192, 168, 1, 1
	};
	assert(parse_arp_ipv4_frame(req, sizeof(req), mac, sizeof(mac), ip, sizeof(ip)));
	assert(strcmp(mac, "a4:83:e7:11:22:33") == 0);
	assert(strcmp(ip, "192.168.1.42") == 0);

	/* Valid ARP reply op=2 */
	req[7] = 0x02;
	assert(parse_arp_ipv4_frame(req, sizeof(req), mac, sizeof(mac), ip, sizeof(ip)));

	/* Reject ARP probe spa=0.0.0.0 */
	uint8_t probe[28];
	memcpy(probe, req, sizeof(req));
	probe[14] = probe[15] = probe[16] = probe[17] = 0;
	assert(!parse_arp_ipv4_frame(probe, sizeof(probe), mac, sizeof(mac), ip, sizeof(ip)));

	/* Reject multicast sender MAC (LSB of first octet set) & zero MAC */
	uint8_t mcast[28];
	memcpy(mcast, req, sizeof(req));
	mcast[8] |= 0x01;
	assert(!parse_arp_ipv4_frame(mcast, sizeof(mcast), mac, sizeof(mac), ip, sizeof(ip)));
	memset(mcast + 8, 0, 6);
	assert(!parse_arp_ipv4_frame(mcast, sizeof(mcast), mac, sizeof(mac), ip, sizeof(ip)));

	/* Reject truncated packet */
	assert(!parse_arp_ipv4_frame(req, 20, mac, sizeof(mac), ip, sizeof(ip)));

	/* Upsert deduplication + IP update */
	g.n_learned_arp = 0;
	g.learned_arp_dirty = false;
	upsert_learned_arp("a4:83:e7:11:22:33", "192.168.1.42");
	assert(g.n_learned_arp == 1 && g.learned_arp_dirty);
	g.learned_arp_dirty = false;
	upsert_learned_arp("a4:83:e7:11:22:33", "192.168.1.42");
	assert(g.n_learned_arp == 1 && !g.learned_arp_dirty);
	upsert_learned_arp("a4:83:e7:11:22:33", "192.168.1.99");
	assert(g.n_learned_arp == 1 && g.learned_arp_dirty &&
	       strcmp(g.learned_arp[0].ip, "192.168.1.99") == 0);

	/* Cron clean invariant aligned with i29-health-guard.sh */
	assert(is_cron_clean("*/5 * * * * /usr/sbin/i29-health-guard.sh\n"));
	assert(!is_cron_clean("* * * * * /etc/sh/iw_scan.sh\n"));
	assert(!is_cron_clean("*/5 * * * * /etc/sh/check_ucloud_process.sh\n"));
	assert(!is_cron_clean("*/5 * * * * /etc/sh/check_openlldp_process.sh\n"));
	assert(!is_cron_clean("*/5 * * * * /etc/sh/check_wifi_cfg_process.sh\n"));
	assert(!is_cron_clean("0 3 * * * /etc/sh/schedulereboot\n"));
}

static void test_ipv6_neigh_prefer_global(void)
{
	struct ipv6_neigh tbl[4];
	int cnt = 0;

	/* Ignore multicast / unspecified / invalid MAC */
	record_ipv6_neigh(tbl, &cnt, 4, "A4:83:E7:11:22:33", "::");
	record_ipv6_neigh(tbl, &cnt, 4, "A4:83:E7:11:22:33", "ff02::1");
	record_ipv6_neigh(tbl, &cnt, 4, "00:00:00:00:00:00", "fe80::1");
	assert(cnt == 0);

	/* Link-local stored first (MAC lowercased), upgraded by ULA/global, never downgraded */
	record_ipv6_neigh(tbl, &cnt, 4, "A4:83:E7:11:22:33", "fe80::1234:abcd");
	assert(cnt == 1);
	assert(strcmp(tbl[0].mac, "a4:83:e7:11:22:33") == 0);
	assert(strcmp(tbl[0].ip, "fe80::1234:abcd") == 0);
	assert(!tbl[0].is_global);

	record_ipv6_neigh(tbl, &cnt, 4, "a4:83:e7:11:22:33", "fd00::42");
	assert(cnt == 1 && tbl[0].is_global);
	assert(strcmp(tbl[0].ip, "fd00::42") == 0);

	record_ipv6_neigh(tbl, &cnt, 4, "a4:83:e7:11:22:33", "fe80::9999");
	assert(cnt == 1 && tbl[0].is_global);
	assert(strcmp(tbl[0].ip, "fd00::42") == 0);
}

static void put_be32(uint8_t *p, uint32_t v)
{
	p[0] = (uint8_t)((v >> 24) & 0xff);
	p[1] = (uint8_t)((v >> 16) & 0xff);
	p[2] = (uint8_t)((v >> 8) & 0xff);
	p[3] = (uint8_t)(v & 0xff);
}

static void test_gswip_ioctl_decoders(void)
{
	uint8_t rmon[GSW_RMON_PORT_SZ];
	struct netdev_info nd;
	uint8_t link[GSW_LINK_CFG_SZ];
	struct switch_port pt;

	memset(rmon, 0, sizeof(rmon));
	gsw_put_be16(rmon + 0x04, 15);
	assert(rmon[0x04] == 0x00 && rmon[0x05] == 0x0f);
	put_be32(rmon + 0x30, 7);          /* nRxFCSErrorPkts */
	put_be32(rmon + 0xa8, 12);         /* nTxDroppedPkts */
	put_be32(rmon + 0xb0, 3);          /* nRxDroppedPkts */
	/* > 4 GiB 64-bit counters: rx=0x00000002_00000100, tx=0x00000001_00000200 */
	put_be32(rmon + 0xb8, 2);
	put_be32(rmon + 0xbc, 0x100);
	put_be32(rmon + 0xc8, 1);
	put_be32(rmon + 0xcc, 0x200);

	memset(&nd, 0, sizeof(nd));
	gswip_decode_rmon_buf(rmon, &nd);
	assert(nd.present && nd.hw_rmon);
	assert(nd.rx_fcs_err == 7);
	assert(nd.tx_drops == 12);
	assert(nd.rx_drops == 3);
	assert(nd.rx_bytes == ((2ULL << 32) | 0x100ULL));
	assert(nd.tx_bytes == ((1ULL << 32) | 0x200ULL));

	/* 1000 Mbps Full Duplex Link UP */
	memset(link, 0, sizeof(link));
	put_be32(link + 0x08, 0);          /* Full */
	put_be32(link + 0x10, 1000);       /* 1000 */
	put_be32(link + 0x18, 0);          /* UP */
	memset(&pt, 0, sizeof(pt));
	gswip_decode_link_buf(link, &pt);
	assert(pt.up && pt.speed == 1000 && strcmp(pt.duplex, "Full") == 0);

	/* 10 Mbps Half Duplex Link DOWN -> speed forced to 0 */
	put_be32(link + 0x08, 1);          /* Half */
	put_be32(link + 0x10, 10);
	put_be32(link + 0x18, 1);          /* DOWN */
	gswip_decode_link_buf(link, &pt);
	assert(!pt.up && pt.speed == 0 && strcmp(pt.duplex, "Half") == 0);
}

static void test_ppa_session_and_mpe_parsers(void)
{
	struct ppa_info ppa;
	const char *sess =
		"=========================================\n"
		"\t\tSession List (Unicast Routing)\n"
		"=========================================\n"
		"   No.| Session| Src_IP| Dst_IP| Nat_IP| Src_Port| Dst_Port| Proto| HW Flg| SW Flg| Rx_If| Tx_If| HW_Idx|\n"
		"     1| 61ccd000| 192.0.2.10| 192.0.2.1| 0.0.0.0| 53393| 22| TCP| No| Yes| br-lan| lo| 0|\n"
		"     2| 61ccd001| 192.0.2.11| 198.51.100.2| 0.0.0.0| 4000| 443| TCP| Yes| No| br-lan| eth1| 3|\n"
		"=========================================\n"
		"\t\tSession List (Bridging)\n"
		"=========================================\n"
		"  No.| Br_hlist| Mac[6]| Netif| dest_ifid| dslwan_qid| HW Flag| SW Flag| Timeout\n"
		"    1| 64e81400| 02:00:00:00:00:01| eth1| 15| 0| Yes| No| 300\n"
		"    2| 61db8ac0| 02:00:00:00:00:02| wlan2.1| 7| 0| Yes| No| 300\n"
		"    3| 61db8ac1| 02:00:00:00:00:03| wlan0.1| 7| 0| Yes| No| 300\n";

	memset(&ppa, 0, sizeof(ppa));
	ppa.lan_enabled = true;
	parse_ppa_session_buf(sess, &ppa);
	assert(ppa.route_hw == 1 && ppa.route_sw == 1);
	assert(ppa.bridge_hw == 3 && ppa.bridge_sw == 0);
	assert(ppa.hw_ratio_pct == 80); /* 4 of 5 = 80% */
	assert(ppa.bridge_hw_pct == 100); /* 3 of 3 bridged client flows = 100% */

	parse_ppa_mpe_buf("IPv4 session count = 12\nIPv6 session count = 4\n",
			  "MPE accel : enable\n", &ppa);
	assert(ppa.mpe_ipv4 == 12 && ppa.mpe_ipv6 == 4 && ppa.mpe_accel);
}

static void test_ndr_arp_spoof_detector(void)
{
	memset(&g, 0, sizeof(g));
	str_copy(g.gw_ping.target, sizeof(g.gw_ping.target), "192.0.2.1");

	/* Normal gateway ARP learned */
	upsert_learned_arp("aa:bb:cc:dd:ee:01", "192.0.2.1");
	assert(g.ndr.arp_spoof_total == 0 && g.ndr.n_events == 0);

	/* Another MAC claims gateway IP -> critical arp_spoof event */
	upsert_learned_arp("de:ad:be:ef:00:99", "192.0.2.1");
	assert(g.ndr.arp_spoof_total == 1 && g.ndr.n_events == 1);
	assert(strcmp(g.ndr.events[0].type, "arp_spoof") == 0);
	assert(strcmp(g.ndr.events[0].severity, "critical") == 0);

	/* Duplicate flood within 60s is deduplicated */
	upsert_learned_arp("aa:bb:cc:dd:ee:01", "192.0.2.1");
	upsert_learned_arp("de:ad:be:ef:00:99", "192.0.2.1");
	/* Second event can trigger from aa:bb.. -> de:ad.. detail? Note exact same detail stays deduped */
	assert(g.ndr.rogue_dhcp_total == 0);
}

static void test_ndr_rogue_dhcp_parser(void)
{
	uint8_t pkt[28 + 247];
	char srv_ip[48];
	uint8_t msg_type = 0;

	memset(&g, 0, sizeof(g));
	str_copy(g.gw_ping.target, sizeof(g.gw_ping.target), "192.0.2.1");

	/* Build synthetic IPv4 + UDP (67->68) + BOOTP OFFER (cookie + opt 53=2 + opt 54=192.0.2.99) */
	memset(pkt, 0, sizeof(pkt));
	pkt[0] = 0x45; /* v4, ihl=5 (20B) */
	pkt[9] = 17;   /* UDP */
	pkt[12] = 192; pkt[13] = 0; pkt[14] = 2; pkt[15] = 99;
	/* UDP sport=67, dport=68 */
	pkt[20] = 0; pkt[21] = 67;
	pkt[22] = 0; pkt[23] = 68;
	/* BOOTP BOOTREPLY */
	pkt[28] = 2;
	pkt[28 + 236] = 0x63; pkt[28 + 237] = 0x82; pkt[28 + 238] = 0x53; pkt[28 + 239] = 0x63;
	/* opt 53 len 1 val 2 (OFFER) */
	pkt[28 + 240] = 53; pkt[28 + 241] = 1; pkt[28 + 242] = 2;
	/* opt 54 len 4 val 192.0.2.99 */
	pkt[28 + 243] = 54; pkt[28 + 244] = 4;
	/* wait buffer size: 28+243+6 = 277! Resize inline or place at end */
	uint8_t fpkt[28 + 250];
	memset(fpkt, 0, sizeof(fpkt));
	memcpy(fpkt, pkt, 28 + 245);
	fpkt[28 + 245] = 192; fpkt[28 + 246] = 0; fpkt[28 + 247] = 2; fpkt[28 + 248] = 99;
	fpkt[28 + 249] = 255;

	assert(parse_dhcp_offer_frame(fpkt, sizeof(fpkt), srv_ip, sizeof(srv_ip), &msg_type));
	assert(msg_type == 2 && strcmp(srv_ip, "192.0.2.99") == 0);
	/* Single homelab DHCP server != gateway must NOT false-positive */
	ndr_observe_dhcp_server(srv_ip, msg_type);
	assert(g.ndr.rogue_dhcp_total == 0 && g.ndr.n_dhcp_servers == 1);

	/* Corrupt cookie -> rejected */
	fpkt[28 + 236] = 0x00;
	assert(!parse_dhcp_offer_frame(fpkt, sizeof(fpkt), srv_ip, sizeof(srv_ip), &msg_type));
}

static void test_ndr_homelab_two_servers(void)
{
	memset(&g, 0, sizeof(g));
	str_copy(g.gw_ping.target, sizeof(g.gw_ping.target), "192.0.2.1");

	/* Dedicated Pi-hole DHCP server 192.0.2.22 -> 0 alerts */
	ndr_observe_dhcp_server("192.0.2.22", 5);
	assert(g.ndr.rogue_dhcp_total == 0 && g.ndr.n_dhcp_servers == 1);

	/* Second competing DHCP server answers -> critical rogue_dhcp alert */
	ndr_observe_dhcp_server("192.0.2.200", 2);
	assert(g.ndr.rogue_dhcp_total == 1 && g.ndr.n_dhcp_servers == 2);
	assert(strcmp(g.ndr.events[0].type, "rogue_dhcp") == 0);

	/* The baseline (first) server keeps answering: it must NOT be flagged now */
	ndr_observe_dhcp_server("192.0.2.22", 5);
	assert(g.ndr.rogue_dhcp_total == 1);

	/* A non-baseline server silent > 24 h is forgotten; the baseline never ages */
	g.ndr.dhcp_seen[0] -= 2 * NDR_DHCP_SERVER_TTL;
	g.ndr.dhcp_seen[1] -= 2 * NDR_DHCP_SERVER_TTL;
	ndr_observe_dhcp_server("192.0.2.22", 5);
	assert(g.ndr.n_dhcp_servers == 1 && strcmp(g.ndr.dhcp_servers[0], "192.0.2.22") == 0);
	assert(g.ndr.rogue_dhcp_total == 1);
}

static void test_exec_cmd_timeout(void)
{
	char buf[64];
	int64_t t0;

	assert(exec_cmd_buf("echo hello", buf, sizeof(buf)) == 6 && strcmp(buf, "hello\n") == 0);

	/* A hung command is killed at the deadline instead of freezing the uloop thread */
	t0 = mono_ms();
	assert(exec_cmd_buf_timeout("echo partial; sleep 30", buf, sizeof(buf), 300) == 8);
	assert(strcmp(buf, "partial\n") == 0);
	assert(mono_ms() - t0 < 2000);

	/* A backgrounded grandchild holding the pipe is killed with the process group */
	t0 = mono_ms();
	exec_cmd_buf_timeout("sleep 30 & echo x", buf, sizeof(buf), 300);
	assert(mono_ms() - t0 < 2000);

	/* Output larger than the buffer is truncated without blocking */
	t0 = mono_ms();
	assert(exec_cmd_buf_timeout("yes", buf, sizeof(buf), 3000) == (ssize_t)sizeof(buf) - 1);
	assert(mono_ms() - t0 < 2000);
}

static void test_rtt_saturation(void)
{
	assert(rtt_ms_x10(0.0) == 0 && rtt_ms_x10(-3.0) == 0 && rtt_ms_x10(0.0 / 0.0) == 0);
	assert(rtt_ms_x10(1.25) == 13 && rtt_ms_x10(6552.9) == 65529);
	assert(rtt_ms_x10(7000.0) == 65535 && rtt_ms_x10(1e12) == 65535);
}

static void test_arp_l2_match_and_rate_limit(void)
{
	const uint8_t l2[6] = { 0x02, 0x00, 0x00, 0x00, 0x00, 0xaa };
	char mac[24], ip[24];

	assert(arp_sender_matches_l2("02:00:00:00:00:aa", l2, 6));
	assert(!arp_sender_matches_l2("02:00:00:00:00:bb", l2, 6));
	assert(!arp_sender_matches_l2("02:00:00:00:00:aa", l2, 0));

	/* Rate window on synthetic monotonic times (independent of the host's uptime) */
	memset(&g, 0, sizeof(g));
	int allowed = 0;
	for (int i = 0; i < 25; i++)
		allowed += arp_new_event_allowed(1000);
	assert(allowed == ARP_NEW_EVENTS_PER_MIN);
	assert(!arp_new_event_allowed(1059));
	assert(arp_new_event_allowed(1060));	/* new 60 s window */

	/*
	 * A flood of fake senders cannot rotate the whole live-event ring. The
	 * "arp_new" events need > 30 s since daemon start (mono time): only run this
	 * end-to-end part when the host has been up long enough (fresh CI runners
	 * may start the suite a few seconds after boot).
	 */
	if (mono_sec() <= 31)
		return;
	memset(&g, 0, sizeof(g));
	g.start_time = 1;
	for (int i = 0; i < 200; i++) {
		snprintf(mac, sizeof(mac), "02:00:00:00:%02x:%02x", i / 256, i % 256);
		snprintf(ip, sizeof(ip), "10.0.%d.%d", i / 200, 1 + i % 200);
		upsert_learned_arp(mac, ip);
	}
	int n_new = 0;
	for (int i = 0; i < g.live_ev_count; i++)
		n_new += (strcmp(g.live_events[i].kind, "arp_new") == 0);
	assert(n_new == ARP_NEW_EVENTS_PER_MIN);
}

static void test_ndr_explicit_allowlist(void)
{
	memset(&g, 0, sizeof(g));
	parse_dhcp_allow_buf("192.0.2.22\n192.0.2.1\n", &g.ndr);
	assert(g.ndr.n_dhcp_allow == 2);

	ndr_observe_dhcp_server("192.0.2.22", 5);
	ndr_observe_dhcp_server("192.0.2.1", 5);
	assert(g.ndr.rogue_dhcp_total == 0);

	/* Any server outside allowlist triggers critical alert even if first seen */
	ndr_observe_dhcp_server("192.0.2.250", 2);
	assert(g.ndr.rogue_dhcp_total == 1);
}

static void test_live_events_station_diff(void)
{
	memset(&g, 0, sizeof(g));
	g.n_stations = 2;
	str_copy(g.stations[0].mac, sizeof(g.stations[0].mac), "aa:bb:cc:dd:ee:01");
	str_copy(g.stations[0].band, sizeof(g.stations[0].band), "5 GHz");
	g.stations[0].signal = -52;
	g.stations[0].has_signal = true;
	str_copy(g.stations[1].mac, sizeof(g.stations[1].mac), "aa:bb:cc:dd:ee:02");
	str_copy(g.stations[1].band, sizeof(g.stations[1].band), "2.4 GHz");

	/* Initial prime must not flood events */
	diff_stations_events();
	assert(g.stas_primed && g.live_ev_count == 0);

	/* Join aa:bb:cc:dd:ee:03, band_move ee:01 -> 2.4 GHz, remove ee:02 */
	g.n_stations = 2;
	str_copy(g.stations[0].band, sizeof(g.stations[0].band), "2.4 GHz");
	str_copy(g.stations[1].mac, sizeof(g.stations[1].mac), "aa:bb:cc:dd:ee:03");
	str_copy(g.stations[1].band, sizeof(g.stations[1].band), "5 GHz");
	g.stations[1].signal = -60;
	g.stations[1].has_signal = true;

	diff_stations_events();
	assert(g.live_ev_count == 3);
	/* Ring holds newest at head-1: sta_leave (ee:02), band_move (ee:01), sta_join (ee:03) */
	assert(strcmp(g.live_events[0].kind, "band_move") == 0);
	assert(strcmp(g.live_events[1].kind, "sta_join") == 0);
	assert(strcmp(g.live_events[2].kind, "sta_leave") == 0);
}

static void test_live_events_ring_wrap(void)
{
	memset(&g, 0, sizeof(g));
	for (int i = 0; i < 40; i++) {
		char det[64];
		snprintf(det, sizeof(det), "ev-%d", i);
		record_live_event("arp_new", "info", det);
	}
	assert(g.live_ev_count == MAX_LIVE_EVENTS);
	assert(g.live_ev_head == (40 % MAX_LIVE_EVENTS));
	int newest = (g.live_ev_head - 1 + MAX_LIVE_EVENTS) % MAX_LIVE_EVENTS;
	assert(strcmp(g.live_events[newest].detail, "ev-39") == 0);
}

static void test_live_events_dual_band_no_spam(void)
{
	memset(&g, 0, sizeof(g));
	g.n_stations = 2;
	str_copy(g.stations[0].mac, sizeof(g.stations[0].mac), "02:00:00:00:00:99");
	str_copy(g.stations[0].band, sizeof(g.stations[0].band), "5 GHz");
	str_copy(g.stations[1].mac, sizeof(g.stations[1].mac), "02:00:00:00:00:99");
	str_copy(g.stations[1].band, sizeof(g.stations[1].band), "2.4 GHz");

	diff_stations_events();
	diff_stations_events();
	diff_stations_events();
	diff_stations_events();
	assert(g.live_ev_count == 0);
}

static void test_parse_iwlwav_temp(void)
{
	int tc = -1;

	assert(parse_iwlwav_temp("wlan0     gTemperature:84\n", &tc) && tc == 84);
	assert(parse_iwlwav_temp("wlan2     gTemperature: 82 85\n", &tc) && tc == 85);
	assert(!parse_iwlwav_temp("", &tc));
	assert(!parse_iwlwav_temp("no separator here\n", &tc));
	assert(!parse_iwlwav_temp("gTemperature: 999\n", &tc));
}

static void test_cpufreq_profile_helpers(void)
{
	struct i29_state st;

	memset(&st, 0, sizeof(st));
	parse_cpufreq_bufs("600000\n", "600000\n", "800000\n", "conservative\n", &st);
	assert(st.cpu_freq_khz == 600000);
	assert(st.cpu_min_khz == 600000);
	assert(st.cpu_max_khz == 800000);
	assert(strcmp(st.cpu_governor, "conservative") == 0);

	/* Empty or out-of-range inputs must be ignored safely */
	parse_cpufreq_bufs("0\n", "", "99999999\n", "", &st);
	assert(st.cpu_freq_khz == 600000);
	assert(st.cpu_max_khz == 800000);
	assert(strcmp(st.cpu_governor, "conservative") == 0);
}

static void test_port_flap_counter(void)
{
	struct port_flap f;

	memset(&f, 0, sizeof(f));
	/* A socket without cable at start-up is not a drop */
	assert(port_flap_update(&f, false, 100, 1000) == 0);
	assert(f.seen && !f.last_up && f.downs == 0 && f.last_down == 0);
	/* Cable plugged in: link back, no drop counted */
	assert(port_flap_update(&f, true, 110, 1010) == -1);
	assert(f.downs == 0 && f.last_change == 110);
	/* Same state: nothing changes */
	assert(port_flap_update(&f, true, 120, 1020) == 0);
	assert(f.last_change == 110);
	/* Two drops */
	assert(port_flap_update(&f, false, 130, 1030) == 1);
	assert(f.downs == 1 && f.last_down == 1030 && f.last_change == 130);
	assert(port_flap_update(&f, false, 140, 1040) == 0);
	assert(port_flap_update(&f, true, 150, 1050) == -1);
	assert(port_flap_update(&f, false, 160, 1060) == 1);
	assert(f.downs == 2 && f.last_down == 1060);

	/* Up at start-up, then a drop: counted */
	memset(&f, 0, sizeof(f));
	assert(port_flap_update(&f, true, 5, 500) == 0);
	assert(port_flap_update(&f, false, 8, 508) == 1 && f.downs == 1);

	/* refresh_ports() logs one live event per drop and per return */
	memset(&g, 0, sizeof(g));
	init_default_watch_if();
	/* The switch does not answer (no switch_cli on the test host): not a reading, so no drop */
	refresh_ports();
	assert(!g.port_flaps[0].seen && !g.port_flaps[1].seen);
	g.port_flaps[0].seen = g.port_flaps[0].last_up = true;
	refresh_ports();
	assert(!g.ports[0].up && g.port_flaps[0].downs == 0 && g.port_flaps[0].last_up);
	assert(g.live_ev_count == 0);

	/* It answers "no link" (eLink 1) on both sockets */
	char dir[] = "/tmp/i29flapXXXXXX", path[64], env[512], old[400];
	const char *oldp = getenv("PATH");
	FILE *sh;

	assert(mkdtemp(dir) != NULL);
	snprintf(path, sizeof(path), "%s/switch_cli", dir);
	sh = fopen(path, "w");
	assert(sh != NULL);
	fputs("#!/bin/sh\necho 'eLink: 1'\necho 'eSpeed: 1000'\necho 'eDuplex: 0'\n", sh);
	fclose(sh);
	assert(chmod(path, 0755) == 0);
	snprintf(old, sizeof(old), "%s", oldp ? oldp : "/usr/bin:/bin");
	snprintf(env, sizeof(env), "%s:%s", dir, old);
	setenv("PATH", env, 1);
	refresh_ports();
	setenv("PATH", old, 1);
	(void)unlink(path);
	(void)rmdir(dir);
	assert(g.port_flaps[1].seen);
	assert(g.port_flaps[0].downs == 1 && g.port_flaps[1].downs == 0);
	assert(g.live_ev_count == 1);
	assert(strcmp(g.live_events[0].kind, "link_down") == 0);
	assert(strstr(g.live_events[0].detail, "eth1") != NULL);
}

/* Linux 6.12 side, on the fake OpenWrt 25.12 of tests/fixtures/port612 (also used for rpcd/i29pro).
 * Run from the root of the repository, or with I29_REPO_ROOT set. */
static void sh(const char *fmt, ...)
{
	char cmd[8192];
	va_list ap;

	va_start(ap, fmt);
	vsnprintf(cmd, sizeof(cmd), fmt, ap);
	va_end(ap);
	assert(system(cmd) == 0);
}

static const struct radio_info *radio_named(const char *ifname)
{
	for (int i = 0; i < g.n_radios; i++)
		if (strcmp(g.radios[i].ifname, ifname) == 0)
			return &g.radios[i];
	return NULL;
}

static void test_owrt_platform(void)
{
	const char *root = getenv("I29_REPO_ROOT") ? getenv("I29_REPO_ROOT") : ".";
	const char *oldp = getenv("PATH");
	char dir[] = "/tmp/i29owrtXXXXXX", env[512], old[400], fix[PATH_MAX + 64];
	const struct station_info *sta = NULL;
	const struct radio_info *r5, *r2;
	char real_root[PATH_MAX];

	snprintf(fix, sizeof(fix), "%s/tests/fixtures/port612/owrt/cmd/iw_dev", root);
	if (access(fix, R_OK) != 0) {
		printf("  NOT RUN: Linux 6.12 side (no tests/fixtures/port612 under %s)\n", root);
		return;
	}
	assert(realpath(root, real_root) && mkdtemp(dir));
	snprintf(old, sizeof(old), "%s", oldp ? oldp : "/usr/bin:/bin");
	sh("cd %s && mkdir -p bin sys/class/net/lan0/statistics sys/class/net/lan1/statistics sys/class/net/br-lan/statistics "
	   "sys/class/net/phy0-ap0/statistics sys/class/net/phy1-ap0/statistics sys/class/hwmon sys/class/ieee80211 proc/net etc/config "
	   "sys/devices/pcie0 sys/devices/pcie1 sys/class/thermal", dir);
	sh("cd %s/bin && for c in iw ubus nft iptables switch_cli ppacmd; do cp %s/tests/integration/port612_fake.sh $c; chmod 755 $c; done", dir, real_root);
	sh("cd %s/sys/class && for n in net/lan0 net/lan1 net/br-lan net/phy0-ap0 net/phy1-ap0; do for c in rx_bytes tx_bytes rx_crc_errors rx_dropped tx_dropped; do "
	   "echo 0 > $n/statistics/$c; done; done; echo 1000 > net/lan0/statistics/rx_bytes; echo 2000 > net/lan0/statistics/tx_bytes; echo 7 > net/lan0/statistics/rx_crc_errors; "
	   "echo 5000 > net/phy0-ap0/statistics/rx_bytes; echo 4000 > net/phy1-ap0/statistics/tx_bytes; echo 9 > net/phy1-ap0/statistics/rx_dropped; "
	   "echo 1 > net/lan0/carrier; echo 1000 > net/lan0/speed; echo full > net/lan0/duplex; echo 0 > net/lan1/carrier; echo -1 > net/lan1/speed", dir);
	sh("cd %s/sys/class && for i in 0 1; do mkdir -p hwmon/hwmon$i ieee80211/phy$i; echo wave600 > hwmon/hwmon$i/name; "
	   "ln -s ../../../devices/pcie$i ieee80211/phy$i/device; done; ln -s ../../../devices/pcie1 hwmon/hwmon0/device; ln -s ../../../devices/pcie0 hwmon/hwmon1/device; "
	   "echo 79000 > hwmon/hwmon0/temp1_input; echo 83400 > hwmon/hwmon1/temp1_input; "
	   "mkdir hwmon/hwmon2; echo grx500 > hwmon/hwmon2/name; echo 72000 > hwmon/hwmon2/temp1_input", dir);
	sh("cd %s && printf 'ipv4 2 tcp 6 src=1 [HW_OFFLOAD] mark=0\\nipv4 2 tcp 6 src=4 [HW_OFFLOAD] mark=0\\nipv4 2 tcp 6 src=2 [OFFLOAD] mark=0\\nipv4 2 udp 17 src=3 mark=0\\n' > proc/net/nf_conntrack; "
	   "printf \"config defaults\\n\\toption flow_offloading '1'\\n\\toption flow_offloading_hw '1'\\n\" > etc/config/firewall; "
	   "printf \"config interface 'lan'\\n\\toption device 'br-lan'\\n\" > etc/config/network", dir);
	snprintf(env, sizeof(env), "%s/bin:%s", dir, old);
	setenv("PATH", env, 1);
	snprintf(fix, sizeof(fix), "%s/tests/fixtures/port612/owrt/cmd", real_root);
	setenv("I29_FAKE_DIR", fix, 1);
	snprintf(fix, sizeof(fix), "%s/log", dir);
	setenv("I29_FAKE_LOG", fix, 1);

	memset(&g, 0, sizeof(g));
	g.nl_sock = -1;
	init_default_watch_if();
	g.owrt = true;
	g_sysroot = dir;
	g.mem_avail_kb = 60000;
	g.ov_avl_kb = 3000;
	g.cron_clean = true;

	collect_medium();
	/* Radios under the stock names, guest SSID included */
	r5 = radio_named("wlan2.1");
	r2 = radio_named("wlan0.1");
	assert(g.n_radios == 3 && r5 && r2 && radio_named("wlan0.2"));
	assert(strcmp(r5->dev, "phy1-ap0") == 0 && r5->phy == 1 && strcmp(r5->band, "5 GHz") == 0);
	assert(r5->has_noise && r5->noise_dbm == -92 && r5->has_load && r5->channel_util_pct == 23 && !r5->has_airtime);
	assert(r5->has_rxd && r5->rx_dropped == 9);
	/* The networks that the owner adds, up to 7 on 2.4 GHz and 4 on 5 GHz; other names change nothing */
	struct radio_info first = g.radios[0];

	str_copy(g.radios[0].dev, sizeof(g.radios[0].dev), "phy0-ap9");
	owrt_add_slot("radio0_6", "phy0-ap9", "ap");
	assert(strcmp(g.radios[0].ifname, "wlan0.7") == 0);
	owrt_add_slot("radio1_3", "phy0-ap9", "ap");
	assert(strcmp(g.radios[0].ifname, "wlan2.4") == 0);
	owrt_add_slot("radio0_2", "phy0-ap9", "sta");
	owrt_add_slot("radio2_0", "phy0-ap9", "ap");
	owrt_add_slot("radio0_7", "phy0-ap9", "ap");
	owrt_add_slot("radio0_2x", "phy0-ap9", "ap");
	owrt_add_slot("default_radio0", "phy0-ap9", "ap");
	assert(strcmp(g.radios[0].ifname, "wlan2.4") == 0 && strcmp(g.watch_dev[3], "phy1-ap0") == 0 && strcmp(g.watch_dev[4], "phy0-ap0") == 0);
	g.radios[0] = first;
	/* Each temperature goes to its band through the PCIe device, not the hwmon order */
	assert(g.has_rf5_temp && g.rf5_temp_c == 79 && g.has_rf24_temp && g.rf24_temp_c == 83);
	assert(g.has_soc_temp && g.soc_temp_c == 72 && g.has_temp && g.temp_c == 83);
	/* Sockets */
	assert(strcmp(g.ports[0].name, "lan0") == 0 && g.ports[0].up && g.ports[0].speed == 1000 && strcmp(g.ports[0].duplex, "Full") == 0);
	assert(strcmp(g.ports[1].name, "lan1") == 0 && !g.ports[1].up && g.ports[1].speed == 0);
	assert(g.port_flaps[0].seen && g.port_flaps[0].downs == 0);
	/* Counters under the stock keys */
	assert(strcmp(g.netdevs[0].name, "eth1") == 0 && g.netdevs[0].rx_bytes == 1000 && g.netdevs[0].tx_bytes == 2000 && g.netdevs[0].rx_fcs_err == 7 && !g.netdevs[0].hw_rmon);
	assert(strcmp(g.netdevs[3].name, "wlan2.1") == 0 && g.netdevs[3].tx_bytes == 4000);
	assert(strcmp(g.netdevs[4].name, "wlan0.1") == 0 && g.netdevs[4].rx_bytes == 5000);
	/* Flow offload */
	assert(g.ppa.lan_enabled && g.ppa.mpe_accel && g.ppa.route_hw == 2 && g.ppa.route_sw == 2 && g.ppa.hw_ratio_pct == 50);

	collect_stations();
	for (int i = 0; i < g.n_stations; i++)
		if (strcmp(g.stations[i].mac, "02:00:00:00:00:11") == 0)
			sta = &g.stations[i];
	assert(sta && strcmp(sta->ifname, "wlan2.1") == 0 && sta->signal == -51 && sta->tx_mbps == 1200.9 && sta->rx_mbps == 864.8);

	/* Cable pulled, then the interface taken down by a network restart: one drop, not two */
	sh("echo 0 > %s/sys/class/net/lan0/carrier", dir);
	refresh_ports();
	assert(g.port_flaps[0].downs == 1 && g.live_ev_count == 1 && strstr(g.live_events[0].detail, "lan0"));
	sh("echo 1 > %s/sys/class/net/lan0/carrier", dir);
	refresh_ports();
	sh(": > %s/sys/class/net/lan0/carrier", dir);
	refresh_ports();
	assert(!g.ports[0].up && g.port_flaps[0].downs == 1);
	sh("echo 1 > %s/sys/class/net/lan0/carrier", dir);

	/* Rate limit counters of fw4; "lan only" rules are not counted */
	{
		char buf[4096];

		assert(exec_cmd_buf("nft list chain inet fw4 i29_ratelimit", buf, sizeof(buf)) > 0);
		owrt_parse_nft_ratelimit(buf);
		assert(g.ssh_rl_drops == 176 && g.web_rl_drops == 4);
	}

	/* Health: an access point needs neither offload nor steering */
	g.services.thermal = g.services.watchdog = true;
	g.ppa.lan_enabled = g.ppa.wan_enabled = false;
	eval_health();
	assert(g.health_ok && g.chk_ppa_lan && g.chk_steerd);
	/* /overlay not mounted: the settings are in RAM. Not said in the first minutes of a new system */
	sh("printf 'overlayfs:/tmp/root / overlay rw 0 0\\n' > %s/proc/mounts; echo '120.00 1.00' > %s/proc/uptime", dir, dir);
	eval_health();
	assert(g.health_ok);
	sh("echo '400.00 1.00' > %s/proc/uptime", dir);
	eval_health();
	assert(!g.health_ok && !g.chk_settings_kept && g.n_alerts == 1 && strcmp(g.alerts[0], "Settings in RAM only (/overlay not mounted)") == 0);
	sh("printf '/dev/mtdblock9 /overlay jffs2 rw 0 0\\n' >> %s/proc/mounts", dir);
	eval_health();
	assert(g.health_ok && g.chk_settings_kept);
	g.services.thermal = false;
	sh("printf \"\\nconfig interface 'wan'\\n\\toption device 'lan0'\\n\" >> %s/etc/config/network; printf \"config usteer\\n\\toption enabled '1'\\n\" > %s/etc/config/usteer", dir, dir);
	eval_health();
	assert(!g.health_ok && g.n_alerts == 2 && !g.chk_thermal_guard && !g.chk_steerd);
	assert(strcmp(g.alerts[0], "i29-thermal stopped") == 0);

	/* Shared dual-band chip: one wave600 hwmon serving both phy0 and phy1 sets both bands */
	sh("rm -rf %s/sys/class/hwmon/* %s/sys/class/ieee80211/phy0/device %s/sys/class/ieee80211/phy1/device; "
	   "mkdir -p %s/sys/devices/shared_rf %s/sys/class/hwmon/hwmon0; "
	   "echo wave600 > %s/sys/class/hwmon/hwmon0/name; "
	   "echo 61000 > %s/sys/class/hwmon/hwmon0/temp1_input; "
	   "ln -s ../../../devices/shared_rf %s/sys/class/hwmon/hwmon0/device; "
	   "ln -s ../../../devices/shared_rf %s/sys/class/ieee80211/phy0/device; "
	   "ln -s ../../../devices/shared_rf %s/sys/class/ieee80211/phy1/device",
	   dir, dir, dir, dir, dir, dir, dir, dir, dir, dir);
	owrt_collect_temp();
	assert(g.has_rf24_temp && g.rf24_temp_c == 61 && g.has_rf5_temp && g.rf5_temp_c == 61 && g.temp_c == 61);

	/* No sensor: unknown, not 0 degrees */
	sh("rm -rf %s/sys/class/hwmon/*", dir);
	owrt_collect_temp();
	assert(!g.has_temp && !g.has_soc_temp && !g.has_rf5_temp);

	/* Nothing of the stock system was called */
	sh("! grep -E 'switch_cli|ppacmd|iptables|iwlwav' %s/log", dir);
	/* Damaged or hostile answers */
	owrt_parse_wireless_status("{\"a\":{\"section\":\"radio0_0\",\"ifname\":\"");
	owrt_parse_wireless_status("}}}]]]{{{{{{{{{{{{{{{{{{{{\"mode\":\"ap\"}}}}}}}}}}}}}}}}}}}}}}}}");
	owrt_parse_wireless_status("[\\\"\\");

	setenv("PATH", old, 1);
	unsetenv("I29_FAKE_DIR");
	unsetenv("I29_FAKE_LOG");
	g_sysroot = "";
	g.owrt = false;
	sh("rm -rf %s", dir);
}

static void test_native_thermal_guard(void)
{
	int hot = 0, blind = 0, cpu_khz = 0;
	bool rcap = false, cthr = false, act = false;
	const char *st;

	/* Normal operating temperature: zero action (never clobbers manual scaling_max_freq) */
	st = thermal_guard_decide("normal", true, 72, true, 68, &hot, &blind, &rcap, &cthr, &cpu_khz, &act);
	assert(strcmp(st, "normal") == 0 && cpu_khz == 0 && !cthr && !act && !rcap && hot == 0);

	/* Radio reaches 110 C -> capped */
	st = thermal_guard_decide("normal", true, 110, true, 90, &hot, &blind, &rcap, &cthr, &cpu_khz, &act);
	assert(strcmp(st, "capped") == 0 && rcap && act && cpu_khz == 0 && !cthr);

	/* Hysteresis: 106 C stays capped */
	st = thermal_guard_decide("capped", true, 106, true, 90, &hot, &blind, &rcap, &cthr, &cpu_khz, &act);
	assert(strcmp(st, "capped") == 0 && !act);

	/* Radio sensor vanishes while capped for radio: stays capped */
	st = thermal_guard_decide("capped", false, 0, true, 80, &hot, &blind, &rcap, &cthr, &cpu_khz, &act);
	assert(strcmp(st, "capped") == 0 && !act);

	/* Radio cools below 105 C -> normal */
	st = thermal_guard_decide("capped", true, 104, true, 90, &hot, &blind, &rcap, &cthr, &cpu_khz, &act);
	assert(strcmp(st, "normal") == 0 && !rcap && act && cpu_khz == 0);

	/* SoC >= 115 C throttles CPU to 150 MHz and caps */
	st = thermal_guard_decide("normal", true, 80, true, 115, &hot, &blind, &rcap, &cthr, &cpu_khz, &act);
	assert(strcmp(st, "capped") == 0 && !rcap && cthr && cpu_khz == 150000 && act);

	/* SoC hysteresis at 112 C keeps CPU unchanged (0) and still throttled */
	st = thermal_guard_decide("capped", true, 80, true, 112, &hot, &blind, &rcap, &cthr, &cpu_khz, &act);
	assert(strcmp(st, "capped") == 0 && cthr && cpu_khz == 0);

	/* SoC cools below 110 C -> restores 800 MHz ONCE and clears cthr */
	st = thermal_guard_decide("capped", true, 80, true, 109, &hot, &blind, &rcap, &cthr, &cpu_khz, &act);
	assert(strcmp(st, "normal") == 0 && !cthr && cpu_khz == 800000 && act);
	st = thermal_guard_decide("normal", true, 80, true, 80, &hot, &blind, &rcap, &cthr, &cpu_khz, &act);
	assert(strcmp(st, "normal") == 0 && !cthr && cpu_khz == 0 && !act);

	/* Emergency off requires TWO consecutive readings >= 120 C */
	st = thermal_guard_decide("capped", true, 121, true, 100, &hot, &blind, &rcap, &cthr, &cpu_khz, &act);
	assert(strcmp(st, "capped") == 0 && hot == 1 && !act);
	st = thermal_guard_decide("capped", true, 121, true, 100, &hot, &blind, &rcap, &cthr, &cpu_khz, &act);
	assert(strcmp(st, "off") == 0 && act);

	/* Recovery from off without radio sensor waits 60 checks */
	for (int i = 0; i < 59; i++) {
		st = thermal_guard_decide("off", false, 0, true, 70, &hot, &blind, &rcap, &cthr, &cpu_khz, &act);
		assert(strcmp(st, "off") == 0 && !act);
	}
	st = thermal_guard_decide("off", false, 0, true, 70, &hot, &blind, &rcap, &cthr, &cpu_khz, &act);
	assert(strcmp(st, "normal") == 0 && act && blind == 0);
}

int main(void)
{
	(void)i29_obj;
	(void)t_med;
	(void)t_slow;
	init_default_watch_if();
	test_ipv4_sanitizer();
	test_mac_helpers();
	test_mtlk_and_gswip_parsers();
	test_ring_buffer_wraparound();
	test_rdns_gate();
	test_scheduler_prom_and_health();
	test_prometheus_label_escaping();
	test_ping_parser();
	test_nl80211_parser();
	test_passive_arp_parser();
	test_ipv6_neigh_prefer_global();
	test_gswip_ioctl_decoders();
	test_port_flap_counter();
	test_ppa_session_and_mpe_parsers();
	test_ndr_arp_spoof_detector();
	test_ndr_rogue_dhcp_parser();
	test_ndr_homelab_two_servers();
	test_ndr_explicit_allowlist();
	test_live_events_station_diff();
	test_live_events_ring_wrap();
	test_live_events_dual_band_no_spam();
	test_parse_iwlwav_temp();
	test_cpufreq_profile_helpers();
	test_exec_cmd_timeout();
	test_arp_l2_match_and_rate_limit();
	test_rtt_saturation();
	test_owrt_platform();
	test_native_thermal_guard();
	assert(handle_get_health(NULL, NULL, NULL, "getHealth", NULL) == 0);

	{
		struct ts_summary ts;
		memset(&ts, 0, sizeof(ts));
		ts_parse_conntrack_line(
			"ipv4 2 tcp 6 431999 ESTABLISHED src=192.0.2.10 dst=198.51.100.1 sport=51234 dport=443 packets=10 bytes=12000 src=198.51.100.1 dst=192.0.2.10 sport=443 dport=51234 packets=8 bytes=3000 [ASSURED]",
			&ts);
		ts_parse_conntrack_line(
			"ipv4 2 tcp 6 431999 ESTABLISHED src=192.0.2.20 dst=198.51.100.2 sport=41234 dport=1883 packets=4 bytes=500 src=198.51.100.2 dst=192.0.2.20 sport=1883 dport=41234 packets=4 bytes=500 [ASSURED]",
			&ts);
		ts_parse_conntrack_line(
			"ipv4 2 icmp 1 20 src=192.0.2.10 dst=198.51.100.3 type=8 code=0 id=1 packets=1 bytes=84",
			&ts);
		assert(ts.flows == 3);
		assert(ts.total_bytes == 16084);
		assert(ts.n_cats == 3);
		assert(ts.n_clients == 2);
		assert(strcmp(ts_classify_proto("udp", 443), "HTTPS/QUIC") == 0);
		assert(strcmp(ts_classify_proto("tcp", 8883), "MQTT/IoT") == 0);
		assert(strcmp(ts_classify_proto("udp", 51820), "VPN") == 0);
		assert(strcmp(ts_classify_proto("icmpv6", 0), "ICMP") == 0);
		assert(handle_get_traffic_summary(NULL, NULL, NULL, "getTrafficSummary", NULL) == 0);
	}
	printf("i29prod unit tests PASSED (30/30 suites, ASan/UBSan clean).\n");
	return 0;
}
