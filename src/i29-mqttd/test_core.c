// SPDX-License-Identifier: GPL-2.0-only
/* Unit tests of the i29-mqttd core: every message Home Assistant would get, without a broker or a bus. */
#include "core.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int fails, checks;
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("FAIL %s:%d: ", __FILE__, __LINE__); \
	printf(__VA_ARGS__); printf("\n"); } } while (0)

struct msg { char topic[200]; char *payload; bool retain; unsigned expiry; };
static struct msg out[512];
static int n_out;

static void pub(void *ctx, const char *topic, const char *payload, bool retain, unsigned expiry)
{
	(void)ctx;
	if (n_out == 512)
		return;
	snprintf(out[n_out].topic, sizeof(out[0].topic), "%s", topic);
	out[n_out].payload = strdup(payload);
	out[n_out].retain = retain;
	out[n_out].expiry = expiry;
	n_out++;
}

static void reset(void)
{
	for (int i = 0; i < n_out; i++)
		free(out[i].payload);
	n_out = 0;
}

static struct msg *find(const char *topic)
{
	for (int i = n_out - 1; i >= 0; i--)
		if (!strcmp(out[i].topic, topic))
			return &out[i];
	return NULL;
}

static int count_events(const char *type)
{
	char needle[64];
	int n = 0;

	snprintf(needle, sizeof(needle), "\"event_type\":\"%s\"", type);
	for (int i = 0; i < n_out; i++)
		if (strstr(out[i].topic, "/event") && strstr(out[i].payload, needle))
			n++;
	return n;
}

static json_object *J(const char *s)
{
	json_object *o = json_tokener_parse(s);

	if (!o) {
		printf("bad fixture JSON: %s\n", s);
		exit(2);
	}
	return o;
}

static json_object *fast_with(const char *stations, bool lan0_up, unsigned long long rx, int rf5)
{
	char buf[4096];

	snprintf(buf, sizeof(buf),
		 "{\"system\":{\"uptime_sec\":1234,\"cpu_pct\":7.5,\"cpu_freq_mhz\":600,\"mem_avail_kb\":40960,"
		 "\"overlay_avl_kb\":5504,\"mem_total_kb\":121712,\"overlay_tot_kb\":6336,\"cpus\":3},"
		 "\"health\":{\"ok\":true},"
		 "\"thermal\":{\"soc_temp_c\":61,\"rf24_temp_c\":70,\"rf5_temp_c\":%d,\"low_c\":105,\"high_c\":110},"
		 "\"ports\":[{\"name\":\"lan0\",\"up\":%s,\"speed\":1000,\"flaps\":2},"
		 "{\"name\":\"lan1\",\"up\":false,\"speed\":0,\"flaps\":0}],"
		 "\"netdev\":{\"eth1\":{\"rx_bytes\":%llu,\"tx_bytes\":1000}},"
		 "\"radios\":[{\"band\":\"2.4 GHz\",\"channel\":6},{\"band\":\"5 GHz\",\"channel\":36}],"
		 "\"ping\":{\"gw_ip\":\"192.168.1.1\",\"gw_ok\":true,\"gw_rtt_ms\":1.5},"
		 "\"stations\":[%s]}",
		 rf5, lan0_up ? "true" : "false", rx, stations);
	return J(buf);
}

#define STA_A "{\"mac\":\"AA:BB:CC:00:00:01\",\"ifname\":\"wlan2.1\",\"band\":\"5 GHz\",\"ssid\":\"Home\"," \
	"\"hostname\":\"mila-lamp\",\"ip\":\"192.168.1.50\",\"signal\":-61}"
#define STA_B "{\"mac\":\"aa:bb:cc:00:00:02\",\"ifname\":\"wlan0.1\",\"band\":\"2.4 GHz\",\"ssid\":\"Home\"," \
	"\"hostname\":\"-\",\"ip\":\"-\",\"signal\":-80}"
#define STA_B5 "{\"mac\":\"aa:bb:cc:00:00:02\",\"ifname\":\"wlan2.1\",\"band\":\"5 GHz\",\"ssid\":\"Home\"," \
	"\"hostname\":\"-\",\"ip\":\"-\",\"signal\":-70}"

static void cfg_init(struct mq_cfg *c)
{
	mq_cfg_defaults(c);
	snprintf(c->id, sizeof(c->id), "i29_020000000029");
	snprintf(c->mac, sizeof(c->mac), "02:00:00:00:00:29");
	snprintf(c->fw, sizeof(c->fw), "OpenWrt 25.12 i29");
	snprintf(c->known[0], MQ_MAC_LEN, "aa:bb:cc:00:00:01");
	c->n_known = 1;
}

static void test_mac(void)
{
	char m[MQ_MAC_LEN], mc[13];

	CHECK(mq_mac_norm("AA-BB-CC-dd-ee-0F", m) && !strcmp(m, "aa:bb:cc:dd:ee:0f"), "mac norm: %s", m);
	CHECK(mq_mac_norm("aabbccddee0f", m) && !strcmp(m, "aa:bb:cc:dd:ee:0f"), "compact mac");
	CHECK(!mq_mac_norm("aa:bb:cc:dd:ee", m), "short mac refused");
	CHECK(!mq_mac_norm("aa:bb:cc:dd:ee:0f/x", m), "junk refused");
	CHECK(!mq_mac_norm("aa:bb:cc:dd:ee:0f:11", m), "long mac refused");
	mq_mac_compact("aa:bb:cc:dd:ee:0f", mc);
	CHECK(!strcmp(mc, "aabbccddee0f"), "compact");
}

static void test_discovery(void)
{
	struct mq_cfg c;
	struct msg *m;
	json_object *o, *cmps, *v, *dev;

	cfg_init(&c);
	reset();
	mq_discovery(&c, pub, NULL);
	m = find("homeassistant/device/i29_020000000029/config");
	CHECK(m && m->retain && !m->expiry, "router discovery retained");
	o = m ? json_tokener_parse(m->payload) : NULL;
	CHECK(o != NULL, "discovery is JSON");
	if (!o)
		return;
	CHECK(json_object_object_get_ex(o, "components", &cmps), "components");
	CHECK(json_object_object_length(cmps) >= 30, "about 30 router entities, got %d", json_object_object_length(cmps));
	CHECK(json_object_object_get_ex(cmps, "led", &v), "LED switch on by default");
	CHECK(!json_object_object_get_ex(cmps, "reboot", &v), "reboot off by default");
	CHECK(json_object_object_get_ex(o, "device", &dev) && strstr(json_object_to_json_string(dev), "02:00:00:00:00:29"),
	      "device carries its MAC");
	CHECK(strstr(m->payload, "\"availability_topic\":\"i29/i29_020000000029/availability\""), "availability");
	CHECK(strstr(m->payload, "\"event_types\":[\"client_join\""), "event types");
	CHECK(strstr(m->payload, "\"state_topic\":\"i29/i29_020000000029/state\""), "state topic");
	json_object_put(o);

	c.cmd[CMD_REBOOT] = true;
	c.cmd[CMD_LED] = false;
	c.ev[EV_REBOOT] = false;
	reset();
	mq_discovery(&c, pub, NULL);
	m = find("homeassistant/device/i29_020000000029/config");
	CHECK(m && strstr(m->payload, "\"device_class\":\"restart\""), "reboot button when switched on");
	CHECK(m && !strstr(m->payload, "\"Front LED\""), "LED switch gone when switched off");
	CHECK(m && !strstr(m->payload, "\"reboot\",") && !strstr(m->payload, "\"reboot\"]"),
	      "reboot event type gone when switched off");
	for (int i = 0; i < EV_N; i++)
		c.ev[i] = false;
	reset();
	mq_discovery(&c, pub, NULL);
	m = find("homeassistant/device/i29_020000000029/config");
	CHECK(m && !strstr(m->payload, "\"platform\":\"event\""), "no event entity when every event is off");
}

static void test_clients(void)
{
	struct mq_cfg c;
	struct mq_state s;
	json_object *f;
	struct msg *m;
	time_t t = 1000000;

	cfg_init(&c);
	mq_state_init(&s);
	reset();
	/* First look: A is there. No event for what was already there before the daemon started. */
	f = fast_with(STA_A, true, 0, 80);
	mq_snapshot(&c, &s, f, NULL, t, true, pub, NULL);
	json_object_put(f);
	CHECK(count_events("client_join") == 0, "no join flood at start");
	m = find("homeassistant/device/i29_020000000029_aabbcc000001/config");
	CHECK(m && m->retain, "tracker discovery for A");
	CHECK(m && strstr(m->payload, "\"connections\":[[\"mac\",\"aa:bb:cc:00:00:01\"]]"), "merge by MAC");
	CHECK(m && !strstr(m->payload, "\"identifiers\""), "no identifiers: HA merges with the known device");
	CHECK(m && strstr(m->payload, "\"name\":\"mila-lamp\""), "hostname as name");
	CHECK(m && strstr(m->payload, "\"via_device\":\"i29_020000000029\""), "via the router");
	CHECK(m && strstr(m->payload, "client_disconnect/aabbcc000001"), "disconnect button");
	CHECK(m && !strstr(m->payload, "client_block"), "block off by default");
	m = find("i29/i29_020000000029/client/aabbcc000001");
	CHECK(m && m->retain && !strcmp(m->payload, "home"), "A home");
	m = find("i29/i29_020000000029/client/aabbcc000001/attr");
	CHECK(m && strstr(m->payload, "\"rssi\":-61") && strstr(m->payload, "\"ip\":\"192.168.1.50\""), "A attributes");
	m = find("i29/i29_020000000029/state");
	CHECK(m && !m->retain && m->expiry == 90, "state expires after 90 s");
	CHECK(m && strstr(m->payload, "\"clients\":1") && strstr(m->payload, "\"clients_5\":1"), "client count");
	CHECK(m && strstr(m->payload, "\"rf5_temp\":80") && strstr(m->payload, "\"soc_temp\":61"), "temperatures");
	CHECK(m && strstr(m->payload, "\"lan0_link\":\"ON\"") && strstr(m->payload, "\"lan1_link\":\"OFF\""), "links");
	CHECK(m && strstr(m->payload, "\"mem_avail\":40") && strstr(m->payload, "\"cpu_mhz\":600"), "system");
	CHECK(m && strstr(m->payload, "\"health\":\"OFF\""), "health: no problem");
	CHECK(m && strstr(m->payload, "\"channel_5\":36"), "channel");

	/* B (unknown) joins */
	reset();
	f = fast_with(STA_A "," STA_B, true, 0, 80);
	mq_snapshot(&c, &s, f, NULL, t + 5, false, pub, NULL);
	json_object_put(f);
	CHECK(count_events("client_join") == 1, "B joins");
	CHECK(count_events("unknown_client") == 1, "B is unknown");
	m = find("i29/i29_020000000029/event");
	CHECK(m && !m->retain && m->expiry == MQ_EVENT_EXPIRY, "events are not retained and expire");
	CHECK(find("homeassistant/device/i29_020000000029_aabbcc000002/config") != NULL, "B announced");
	m = find("homeassistant/device/i29_020000000029_aabbcc000002/config");
	CHECK(m && strstr(m->payload, "\"name\":\"aa:bb:cc:00:00:02\""), "no hostname: MAC as name");

	/* B moves from 2.4 to 5 GHz: same client, no event */
	reset();
	f = fast_with(STA_A "," STA_B5, true, 0, 80);
	mq_snapshot(&c, &s, f, NULL, t + 10, false, pub, NULL);
	json_object_put(f);
	CHECK(count_events("client_join") + count_events("client_leave") == 0, "band move is silent");

	/* B gone: still home for consider_home */
	reset();
	f = fast_with(STA_A, true, 0, 80);
	mq_snapshot(&c, &s, f, NULL, t + 20, false, pub, NULL);
	CHECK(count_events("client_leave") == 0, "short absence is not a leave");
	mq_snapshot(&c, &s, f, NULL, t + 10 + 180, false, pub, NULL);
	json_object_put(f);
	CHECK(count_events("client_leave") == 1, "leave after consider_home");
	m = find("i29/i29_020000000029/client/aabbcc000002");
	CHECK(m && !strcmp(m->payload, "not_home"), "B not_home");

	/* The clock goes back a day while B is there; B leaves: gone after consider_home, not a day later */
	reset();
	f = fast_with(STA_A "," STA_B5, true, 0, 80);
	mq_snapshot(&c, &s, f, NULL, t + 200, false, pub, NULL);
	json_object_put(f);
	f = fast_with(STA_A, true, 0, 80);
	mq_snapshot(&c, &s, f, NULL, t - 86400, false, pub, NULL);
	CHECK(count_events("client_leave") == 0, "clock back: not a leave by itself");
	mq_snapshot(&c, &s, f, NULL, t - 86400 + 180, false, pub, NULL);
	json_object_put(f);
	CHECK(count_events("client_leave") == 1, "clock back: leave after consider_home");

	/* Allowlist: only A stays; B removed from HA with empty retained payloads */
	c.trackers = TRACK_ALLOWLIST;
	snprintf(c.allow[0], MQ_MAC_LEN, "aa:bb:cc:00:00:01");
	c.n_allow = 1;
	reset();
	f = fast_with(STA_A, true, 0, 80);
	mq_snapshot(&c, &s, f, NULL, t + 300, false, pub, NULL);
	json_object_put(f);
	m = find("homeassistant/device/i29_020000000029_aabbcc000002/config");
	CHECK(m && m->retain && !m->payload[0], "B removed when not allowed");
	CHECK(!find("homeassistant/device/i29_020000000029_aabbcc000001/config"), "A untouched");

	/* Everything removed */
	reset();
	mq_remove_all(&c, &s, pub, NULL);
	m = find("homeassistant/device/i29_020000000029_aabbcc000001/config");
	CHECK(m && !m->payload[0], "A removed");
	m = find("homeassistant/device/i29_020000000029/config");
	CHECK(m && !m->payload[0] && m->retain, "router removed");

	/* Events switched off are not sent */
	c.trackers = TRACK_ALL;
	c.ev[EV_CLIENT_JOIN] = false;
	reset();
	f = fast_with(STA_A "," STA_B, true, 0, 80);
	mq_snapshot(&c, &s, f, NULL, t + 400, false, pub, NULL);
	json_object_put(f);
	CHECK(count_events("client_join") == 0 && count_events("unknown_client") == 1, "join off, unknown on");
}

static void test_ports_thermal(void)
{
	struct mq_cfg c;
	struct mq_state s;
	json_object *f;
	struct msg *m;
	time_t t = 2000000;

	cfg_init(&c);
	mq_state_init(&s);
	f = fast_with(STA_A, true, 1000, 80);
	mq_snapshot(&c, &s, f, NULL, t, true, pub, NULL);
	json_object_put(f);
	reset();
	f = fast_with(STA_A, false, 1000 + 125000 * 10, 80);	/* 1 Mbit/s over 10 s */
	mq_snapshot(&c, &s, f, NULL, t + 10, true, pub, NULL);
	json_object_put(f);
	CHECK(count_events("link_down") == 1, "LAN0 link down");
	m = find("i29/i29_020000000029/event");
	CHECK(m && strstr(m->payload, "LAN0 (PoE)"), "port label");
	m = find("i29/i29_020000000029/state");
	CHECK(m && strstr(m->payload, "\"lan0_rx\":1000000"), "download rate: %s", m ? m->payload : "");
	CHECK(m && strstr(m->payload, "\"lan0_speed\":0"), "speed 0 when down");
	reset();
	f = fast_with(STA_A, true, 2000000, 106);
	mq_snapshot(&c, &s, f, NULL, t + 20, true, pub, NULL);
	json_object_put(f);
	CHECK(count_events("link_up") == 1, "LAN0 link back");
	CHECK(count_events("thermal") == 1, "thermal limit event at 105 C");
	m = find("i29/i29_020000000029/state");
	CHECK(m && strstr(m->payload, "\"thermal_limit\":\"ON\""), "thermal binary sensor");
	reset();
	f = fast_with(STA_A, true, 2000000, 106);
	mq_snapshot(&c, &s, f, NULL, t + 25, false, pub, NULL);
	json_object_put(f);
	CHECK(count_events("thermal") == 0, "no repeat while hot");
	/* Counter reset (interface restarted): no absurd rate */
	reset();
	f = fast_with(STA_A, true, 10, 90);
	mq_snapshot(&c, &s, f, NULL, t + 35, true, pub, NULL);
	json_object_put(f);
	m = find("i29/i29_020000000029/state");
	CHECK(m && !strstr(m->payload, "\"lan0_rx\":-"), "no negative rate");
	CHECK(count_events("thermal") == 1, "thermal back to normal is an event too");
}

static void test_commands(void)
{
	struct mq_cfg c;
	struct mq_state s;
	struct mq_action a;
	const char *err;
	json_object *f, *ha = J("{\"led\":true,\"guest_wifi\":false,\"radio_24\":true,\"radio_5\":false,\"blocked\":[]}");
	time_t t = 3000000;
	const char *P = "i29/i29_020000000029/cmd/";
	char tp[128];

	cfg_init(&c);
	mq_state_init(&s);
	f = fast_with(STA_A, true, 0, 80);
	mq_snapshot(&c, &s, f, ha, t, true, pub, NULL);
	json_object_put(f);

#define CMD(name, pl, when) (snprintf(tp, sizeof(tp), "%s%s", P, name), \
	mq_command(&c, &s, ha, tp, pl, strlen(pl), when, &a, &err))
	CHECK(CMD("led", "OFF", t) == 0 && a.cmd == CMD_LED && !a.on, "LED off");
	CHECK(CMD("led", "ON", t) != 0 && !strcmp(err, "rate"), "one command per second");
	CHECK(CMD("led", "on", t + 2) != 0 && !strcmp(err, "payload"), "payload is ON/OFF");
	CHECK(CMD("led", "ONNNNNNNNNNNN", t + 2) != 0 && !strcmp(err, "payload"), "long payload");
	CHECK(CMD("reboot", "PRESS", t + 3) != 0 && !strcmp(err, "disabled"), "reboot off by default");
	CHECK(CMD("radio_24", "OFF", t + 4) != 0 && !strcmp(err, "last radio"), "never the last radio off");
	CHECK(CMD("radio_5", "ON", t + 5) == 0 && a.on, "5 GHz on");
	CHECK(CMD("config_backup", "PRESS", t + 6) == 0, "backup");
	CHECK(CMD("config_backup", "ON", t + 7) != 0, "button needs PRESS");
	CHECK(CMD("nope", "ON", t + 8) != 0 && !strcmp(err, "unknown"), "unknown command");
	CHECK(CMD("led/aabbcc000001", "ON", t + 9) != 0, "no client part on router commands");
	CHECK(CMD("client_disconnect/aabbcc000001", "PRESS", t + 10) == 0 && !strcmp(a.mac, "aa:bb:cc:00:00:01") &&
	      !strcmp(a.ifname, "wlan2.1"), "disconnect A on its interface");
	CHECK(CMD("client_disconnect/aabbcc0000ff", "PRESS", t + 11) != 0 && !strcmp(err, "client"), "unknown client");
	CHECK(CMD("client_disconnect/../../x", "PRESS", t + 12) != 0, "junk client");
	CHECK(CMD("client_block/aabbcc000001", "ON", t + 13) != 0 && !strcmp(err, "disabled"), "block off by default");
	snprintf(tp, sizeof(tp), "other/i29_020000000029/cmd/led");
	CHECK(mq_command(&c, &s, ha, tp, "ON", 2, t + 14, &a, &err) != 0, "other base topic");
	c.cmd[CMD_REBOOT] = true;
	CHECK(CMD("reboot", "PRESS", t + 20) == 0, "reboot when switched on");
	CHECK(CMD("reboot", "PRESS", t + 300) != 0 && !strcmp(err, "rate"), "one reboot per 10 min");
	CHECK(CMD("reboot", "PRESS", t + 700) == 0, "reboot again later");
	CHECK(CMD("led", "ON", t - 86400) == 0, "the clock went back a day: commands still pass");
	CHECK(CMD("reboot", "PRESS", t - 86400 + 2) != 0 && !strcmp(err, "rate"), "and a reboot is still one per 10 min");
	CHECK(CMD("reboot", "PRESS", t - 86400 + 700) == 0, "counted from the new time");
	c.cmd[CMD_CLIENT_BLOCK] = true;
	CHECK(CMD("client_block/aabbcc000001", "ON", t + 800) == 0 && a.on, "block A");
	CHECK(s.refused >= 10, "refusals counted: %lu", s.refused);
#undef CMD
	CHECK(mq_resp_topic_ok(&c, "i29/i29_020000000029/resp/led"), "answer below resp/");
	CHECK(mq_resp_topic_ok(&c, "i29/i29_020000000029/resp/ha/42"), "deeper below resp/");
	CHECK(!mq_resp_topic_ok(&c, "i29/i29_020000000029/resp/"), "resp/ alone");
	CHECK(!mq_resp_topic_ok(&c, "i29/i29_020000000029/availability"), "never on the router's own topics");
	CHECK(!mq_resp_topic_ok(&c, "i29/i29_0200000000ff/resp/led"), "nor on those of another router");
	CHECK(!mq_resp_topic_ok(&c, "homeassistant/device/i29_020000000029/config"), "nor on the discovery");
	CHECK(!mq_resp_topic_ok(&c, "i29/i29_020000000029/resp/+/x") && !mq_resp_topic_ok(&c, "i29/i29_020000000029/resp/#") &&
	      !mq_resp_topic_ok(&c, ""), "no wildcard, not empty");
	json_object_put(ha);
}

static void test_started(void)
{
	struct mq_cfg c;
	struct msg *m;

	cfg_init(&c);
	reset();
	mq_started(&c, "watchdog", pub, NULL);
	m = find("i29/i29_020000000029/event");
	CHECK(m && strstr(m->payload, "\"cause\":\"watchdog\"") && strstr(m->payload, "\"event_type\":\"reboot\""),
	      "reboot event");
	reset();
	mq_info(&c, NULL, pub, NULL);
	m = find("i29/i29_020000000029/info");
	CHECK(m && m->retain && strstr(m->payload, "\"firmware\":\"OpenWrt 25.12 i29\""), "info retained");
}

/* Wi-Fi health per device: off by default, then signal, reconnections, problem, quiet when nothing moves. */
static void snap_sta(struct mq_cfg *c, struct mq_state *s, const char *sta, time_t t, bool with_state)
{
	json_object *f = fast_with(sta, true, 0, 80);

	mq_snapshot(c, s, f, NULL, t, with_state, pub, NULL);
	json_object_put(f);
}

#define LAMP(sig, conn) "{\"mac\":\"aa:bb:cc:00:00:01\",\"ifname\":\"wlan0.1\",\"band\":\"2.4 GHz\",\"ssid\":\"Home\"," \
	"\"hostname\":\"mila-lamp\",\"ip\":\"192.168.1.50\",\"signal\":" #sig ",\"connected_sec\":" #conn "}"
#define H_TOPIC "i29/i29_020000000029/client/aabbcc000001/health"

/* The same snapshot with the links lost that i29prod tells of */
static void snap_drops(struct mq_cfg *c, struct mq_state *s, const char *sta, const char *drops, time_t t)
{
	json_object *f = fast_with(sta, true, 0, 80);

	json_object_object_add(f, "drops", json_tokener_parse(drops));
	mq_snapshot(c, s, f, NULL, t, true, pub, NULL);
	json_object_put(f);
}

#define DROP(mac, why) "{\"mac\":\"" mac "\",\"ts\":2000007,\"what\":\"drop\",\"why\":\"" why "\",\"band\":\"5 GHz\"}"

static void test_health(void)
{
	struct mq_cfg c;
	struct mq_state s;
	struct msg *m;
	time_t t = 2000000;

	/* Off by default: the components are only "platform" stubs (removal) and the health topic is cleared */
	cfg_init(&c);
	CHECK(!c.health && c.weak_rssi == -80 && c.recon_limit == 6, "health defaults");
	mq_state_init(&s);
	reset();
	snap_sta(&c, &s, LAMP(-89, 100), t, true);
	m = find("homeassistant/device/i29_020000000029_aabbcc000001/config");
	CHECK(m && strstr(m->payload, "\"wifi_signal\":{\"platform\":\"sensor\"}"), "off: stub removes the entity");
	m = find(H_TOPIC);
	CHECK(m && m->retain && !*m->payload, "off: retained health cleared");
	m = find("i29/i29_020000000029/state");
	CHECK(m && !strstr(m->payload, "wifi_problems"), "off: no problem count");
	m = find("homeassistant/device/i29_020000000029/config");
	CHECK(!m, "router discovery is not sent by a snapshot");
	reset();
	mq_discovery(&c, pub, NULL);
	m = find("homeassistant/device/i29_020000000029/config");
	CHECK(m && strstr(m->payload, "\"wifi_problems\":{\"platform\":\"sensor\"}"), "off: router stub");

	/* On */
	cfg_init(&c);
	c.health = true;
	mq_state_init(&s);
	reset();
	mq_discovery(&c, pub, NULL);
	m = find("homeassistant/device/i29_020000000029/config");
	CHECK(m && strstr(m->payload, "\"name\":\"Wi-Fi devices with a problem\""), "on: router problem count");
	reset();
	snap_sta(&c, &s, LAMP(-89, 100), t, true);
	m = find("homeassistant/device/i29_020000000029_aabbcc000001/config");
	CHECK(m && strstr(m->payload, "\"device_class\":\"signal_strength\"") &&
	      strstr(m->payload, "\"unit_of_measurement\":\"dBm\"") &&
	      strstr(m->payload, "\"state_topic\":\"" H_TOPIC "\""), "signal sensor");
	CHECK(m && strstr(m->payload, "\"unique_id\":\"i29_020000000029_aabbcc000001_wifi_problem\"") &&
	      strstr(m->payload, "\"device_class\":\"problem\""), "problem binary sensor");
	CHECK(m && strstr(m->payload, "\"device_class\":\"timestamp\""), "last seen");
	m = find(H_TOPIC);
	CHECK(m && m->retain && strstr(m->payload, "\"rssi\":-89") && strstr(m->payload, "\"band\":\"2.4 GHz\"") &&
	      strstr(m->payload, "\"reconnects_24h\":0") && strstr(m->payload, "\"problem\":\"\"") &&
	      strstr(m->payload, "\"last_seen\":\"1970-01-24T03:33:20+00:00\""), "first health: %s",
	      m ? m->payload : "none");

	/* Weak after 3 readings in a row below -80 */
	snap_sta(&c, &s, LAMP(-89, 105), t + 5, false);
	snap_sta(&c, &s, LAMP(-90, 110), t + 10, false);
	reset();
	snap_sta(&c, &s, LAMP(-89, 140), t + 40, true);
	m = find(H_TOPIC);
	CHECK(m && strstr(m->payload, "\"problem\":\"weak_signal\""), "weak signal: %s", m ? m->payload : "none");
	m = find("i29/i29_020000000029/state");
	CHECK(m && strstr(m->payload, "\"wifi_problems\":1"), "one device with a problem");

	/* Quiet: same signal, same problem */
	reset();
	snap_sta(&c, &s, LAMP(-90, 170), t + 70, true);
	CHECK(!find(H_TOPIC), "no message when nothing moved");
	/* Back to -77 (threshold + 3): clears, and the 2 dB move is published */
	reset();
	snap_sta(&c, &s, LAMP(-77, 200), t + 100, true);
	m = find(H_TOPIC);
	CHECK(m && strstr(m->payload, "\"rssi\":-77") && strstr(m->payload, "\"problem\":\"\""), "recovered");
	/* -79 (between threshold and hysteresis): stays clear */
	reset();
	snap_sta(&c, &s, LAMP(-79, 230), t + 130, true);
	m = find(H_TOPIC);
	CHECK(m && strstr(m->payload, "\"problem\":\"\""), "hysteresis keeps it clear");

	/* A reading missed but the connection went on: not a reconnection */
	snap_sta(&c, &s, "", t + 135, false);
	snap_sta(&c, &s, LAMP(-70, 245), t + 140, false);
	/* Connected time restarted between two readings: reconnection */
	snap_sta(&c, &s, LAMP(-70, 3), t + 145, false);
	/* Gone then back 20 s later with a new connection: reconnection */
	snap_sta(&c, &s, "", t + 150, false);
	reset();
	snap_sta(&c, &s, LAMP(-70, 2), t + 170, true);
	m = find(H_TOPIC);
	CHECK(m && strstr(m->payload, "\"reconnects_24h\":2"), "two reconnections: %s", m ? m->payload : "none");
	CHECK(count_events("client_join") == 0, "a short drop is not a join");
	/* Four more: 6 in 24 h is a problem */
	for (int i = 0; i < 4; i++) {
		snap_sta(&c, &s, "", t + 200 + i * 20, false);
		snap_sta(&c, &s, LAMP(-70, 1), t + 210 + i * 20, false);
	}
	reset();
	snap_sta(&c, &s, LAMP(-70, 30), t + 300, true);
	m = find(H_TOPIC);
	CHECK(m && strstr(m->payload, "\"reconnects_24h\":6") && strstr(m->payload, "\"problem\":\"reconnects\""),
	      "reconnections problem: %s", m ? m->payload : "none");
	/* A day later they are forgotten */
	reset();
	snap_sta(&c, &s, LAMP(-70, 90000), t + 300 + 24 * 3600, true);
	m = find(H_TOPIC);
	CHECK(m && strstr(m->payload, "\"reconnects_24h\":0") && strstr(m->payload, "\"problem\":\"\""), "window");

	/* Gone home for a long time: not a reconnection, no problem while away, rssi null */
	t += 300 + 24 * 3600;
	reset();
	snap_sta(&c, &s, "", t + 5, true);
	snap_sta(&c, &s, "", t + 400, true);
	m = find(H_TOPIC);
	CHECK(m && strstr(m->payload, "\"rssi\":null") && strstr(m->payload, "\"problem\":\"\""), "away: %s",
	      m ? m->payload : "none");
	reset();
	snap_sta(&c, &s, LAMP(-60, 5), t + 4000, false);
	m = find(H_TOPIC);
	CHECK(m && strstr(m->payload, "\"reconnects_24h\":0"), "coming home is not a reconnection");

	/* The last lost link, with its reason: said at once, then only when it changes */
	CHECK(m && !strstr(m->payload, "last_drop"), "no lost link known");
	reset();
	snap_drops(&c, &s, LAMP(-60, 10), "[" DROP("aa:bb:cc:00:00:99", "left") "," DROP("AA:BB:CC:00:00:01", "silent") ",7]", t + 4005);
	m = find(H_TOPIC);
	CHECK(m && strstr(m->payload, "\"last_drop\":\"1970-01-24T03:33:27+00:00\"") &&
	      strstr(m->payload, "\"last_drop_why\":\"silent\""), "lost link: %s", m ? m->payload : "none");
	CHECK(s.n_clients == 1, "a lost link does not add a client");
	reset();
	snap_drops(&c, &s, LAMP(-60, 15), "[" DROP("aa:bb:cc:00:00:01", "silent") "]", t + 4010);
	CHECK(!find(H_TOPIC), "the same one is not said again");
	snap_drops(&c, &s, LAMP(-60, 20), "{}", t + 4015);
	CHECK(!find(H_TOPIC), "nor when it is gone from i29prod");

	/* Removal clears the health topic */
	reset();
	mq_remove_all(&c, &s, pub, NULL);
	m = find(H_TOPIC);
	CHECK(m && !*m->payload, "remove clears health");

	/* A client announced by an earlier run: not in the state, removed by its address */
	reset();
	mq_remove_client(&c, "aa:bb:cc:00:00:77", pub, NULL);
	m = find("homeassistant/device/i29_020000000029_aabbcc000077/config");
	CHECK(m && !*m->payload && m->retain, "removal of a client this run never saw");
}

int main(void)
{
	test_mac();
	test_discovery();
	test_clients();
	test_ports_thermal();
	test_commands();
	test_started();
	test_health();
	reset();
	printf("%d checks, %d failed\n", checks, fails);
	return fails ? 1 : 0;
}
