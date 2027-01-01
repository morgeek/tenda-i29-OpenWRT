// SPDX-License-Identifier: GPL-2.0-only
/* i29-mqttd core. See core.h. */
#include "core.h"

#include <ctype.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>

const char *const mq_event_names[EV_N] = {
	"client_join", "client_leave", "unknown_client", "link_down", "link_up", "thermal", "reboot", "gateway_flap"
};
const char *const mq_cmd_names[CMD_N] = {
	"led", "guest_wifi", "radio_24", "radio_5", "client_disconnect", "client_block", "config_backup", "reboot"
};

static const char *const port_label[2] = { "LAN0 (PoE)", "LAN1" };
static const char *const port_key[2] = { "lan0", "lan1" };

#define STATE_EXPIRY 90
#define FORGET_SEC (24 * 3600)
#define REBOOT_MIN_GAP 600
#define RECON_WINDOW (24 * 3600)
#define RECON_GAP_MAX 600	/* back within 10 minutes = a reconnection, not a return home */
#define WEAK_RUN 3		/* readings in a row below the threshold before "weak" */
#define WEAK_HYST 3		/* dB above the threshold to clear "weak" */

/* ---------- small helpers ---------- */

static json_object *jget(json_object *o, const char *k)
{
	json_object *v = NULL;

	if (!o || !json_object_is_type(o, json_type_object) || !json_object_object_get_ex(o, k, &v))
		return NULL;
	return v;
}

static const char *jstr(json_object *o, const char *k, const char *def)
{
	json_object *v = jget(o, k);

	return v && json_object_is_type(v, json_type_string) ? json_object_get_string(v) : def;
}

static bool jhas_num(json_object *o, const char *k)
{
	json_object *v = jget(o, k);

	return v && (json_object_is_type(v, json_type_int) || json_object_is_type(v, json_type_double));
}

static double jnum(json_object *o, const char *k, double def)
{
	return jhas_num(o, k) ? json_object_get_double(jget(o, k)) : def;
}

static bool jbool(json_object *o, const char *k, bool def)
{
	json_object *v = jget(o, k);

	if (!v)
		return def;
	if (json_object_is_type(v, json_type_boolean) || json_object_is_type(v, json_type_int))
		return json_object_get_boolean(v);
	return def;
}

static void cpy(char *dst, size_t n, const char *src)
{
	snprintf(dst, n, "%s", src ? src : "");
}

static void emit(mq_pub_fn pub, void *ctx, const char *topic, json_object *o, bool retain, unsigned expiry)
{
	pub(ctx, topic, json_object_to_json_string_ext(o, JSON_C_TO_STRING_PLAIN | JSON_C_TO_STRING_NOSLASHESCAPE),
	    retain, expiry);
	json_object_put(o);
}

static void add_s(json_object *o, const char *k, const char *v)
{
	json_object_object_add(o, k, json_object_new_string(v));
}

bool mq_mac_norm(const char *in, char out[MQ_MAC_LEN])
{
	int n = 0;

	if (!in)
		return false;
	for (const char *p = in; *p; p++) {
		if (isxdigit((unsigned char)*p)) {
			if (n == 12)
				return false;
			out[n / 2 * 3 + n % 2] = (char)tolower((unsigned char)*p);
			n++;
		} else if (*p != ':' && *p != '-') {
			return false;
		}
	}
	if (n != 12)
		return false;
	for (int i = 2; i < 17; i += 3)
		out[i] = ':';
	out[17] = 0;
	return true;
}

void mq_mac_compact(const char *mac, char out[13])
{
	int n = 0;

	for (const char *p = mac; *p && n < 12; p++)
		if (*p != ':')
			out[n++] = *p;
	out[n] = 0;
}

static bool in_list(const char (*list)[MQ_MAC_LEN], int n, const char *mac)
{
	for (int i = 0; i < n; i++)
		if (!strcmp(list[i], mac))
			return true;
	return false;
}

static bool tracked(const struct mq_cfg *c, const char *mac)
{
	return c->trackers == TRACK_ALL || (c->trackers == TRACK_ALLOWLIST && in_list(c->allow, c->n_allow, mac));
}

void mq_cfg_defaults(struct mq_cfg *c)
{
	memset(c, 0, sizeof(*c));
	cpy(c->base, sizeof(c->base), "i29");
	cpy(c->disc, sizeof(c->disc), "homeassistant");
	cpy(c->id, sizeof(c->id), "i29_000000000000");
	cpy(c->name, sizeof(c->name), "Tenda i29");
	cpy(c->fw, sizeof(c->fw), "unknown");
	c->interval_fast = 30;
	c->interval_slow = 300;
	c->consider_home = 180;
	c->trackers = TRACK_ALL;
	for (int i = 0; i < EV_N; i++)
		c->ev[i] = true;
	for (int i = 0; i < CMD_N; i++)
		c->cmd[i] = true;
	c->cmd[CMD_CLIENT_BLOCK] = false;
	c->cmd[CMD_REBOOT] = false;
	c->health = false;
	c->weak_rssi = -80;
	c->recon_limit = 6;
}

void mq_state_init(struct mq_state *s)
{
	memset(s, 0, sizeof(*s));
}

/* ---------- discovery ---------- */

static void topic(char *out, size_t n, const struct mq_cfg *c, const char *leaf)
{
	snprintf(out, n, "%s/%s/%s", c->base, c->id, leaf);
}

static json_object *device_obj(const struct mq_cfg *c)
{
	json_object *d = json_object_new_object(), *cn = json_object_new_array(), *pair = json_object_new_array();

	json_object_object_add(d, "identifiers", json_object_new_string(c->id));
	add_s(d, "name", c->name);
	add_s(d, "manufacturer", "Tenda");
	add_s(d, "model", "i29 V1.0");
	add_s(d, "hw_version", "GRX350 + WAVE600");
	add_s(d, "sw_version", c->fw);
	if (c->url[0])
		add_s(d, "configuration_url", c->url);
	json_object_array_add(pair, json_object_new_string("mac"));
	json_object_array_add(pair, json_object_new_string(c->mac));
	json_object_array_add(cn, pair);
	json_object_object_add(d, "connections", cn);
	return d;
}

static json_object *origin_obj(void)
{
	json_object *o = json_object_new_object();

	add_s(o, "name", "i29-mqttd");
	add_s(o, "sw_version", MQ_VERSION);
	add_s(o, "support_url", "https://github.com/morgeek/tenda-i29-OpenWRT/blob/dev/docs/guides/HOME_ASSISTANT.md");
	return o;
}

static json_object *stub(const char *platform)
{
	json_object *o = json_object_new_object();

	add_s(o, "platform", platform);
	return o;
}

/* One component reading a key of the state JSON. */
static json_object *comp(const struct mq_cfg *c, const char *platform, const char *key, const char *name,
			 const char *dev_class, const char *unit, const char *state_class, bool diag,
			 const char *icon)
{
	json_object *o = json_object_new_object();
	char buf[160];

	add_s(o, "platform", platform);
	snprintf(buf, sizeof(buf), "%s_%s", c->id, key);
	add_s(o, "unique_id", buf);
	snprintf(buf, sizeof(buf), "%s_%s", c->id, key);
	add_s(o, "object_id", buf);
	add_s(o, "name", name);
	topic(buf, sizeof(buf), c, "state");
	add_s(o, "state_topic", buf);
	/* A key missing from the state (a sensor the 6.12 stack does not have) gives "unknown", not an error */
	snprintf(buf, sizeof(buf), "{{ value_json.%s if '%s' in value_json else none }}", key, key);
	add_s(o, "value_template", buf);
	if (dev_class)
		add_s(o, "device_class", dev_class);
	if (unit)
		add_s(o, "unit_of_measurement", unit);
	if (state_class)
		add_s(o, "state_class", state_class);
	if (diag)
		add_s(o, "entity_category", "diagnostic");
	if (icon)
		add_s(o, "icon", icon);
	return o;
}

static void add_cmd_comp(const struct mq_cfg *c, json_object *cmps, enum mq_cmd k, const char *platform,
			 const char *name, const char *dev_class, const char *icon)
{
	json_object *o;
	char buf[160];

	if (!c->cmd[k])
		return;
	o = json_object_new_object();
	add_s(o, "platform", platform);
	snprintf(buf, sizeof(buf), "%s_cmd_%s", c->id, mq_cmd_names[k]);
	add_s(o, "unique_id", buf);
	add_s(o, "object_id", buf);
	add_s(o, "name", name);
	snprintf(buf, sizeof(buf), "%s/%s/cmd/%s", c->base, c->id, mq_cmd_names[k]);
	add_s(o, "command_topic", buf);
	if (!strcmp(platform, "switch")) {
		topic(buf, sizeof(buf), c, "state");
		add_s(o, "state_topic", buf);
		snprintf(buf, sizeof(buf), "{{ value_json.%s if '%s' in value_json else none }}", mq_cmd_names[k],
			 mq_cmd_names[k]);
		add_s(o, "value_template", buf);
		add_s(o, "payload_on", "ON");
		add_s(o, "payload_off", "OFF");
		json_object_object_add(o, "optimistic", json_object_new_boolean(false));
		add_s(o, "entity_category", "config");
	} else {
		add_s(o, "payload_press", "PRESS");
	}
	if (dev_class)
		add_s(o, "device_class", dev_class);
	if (icon)
		add_s(o, "icon", icon);
	json_object_object_add(cmps, mq_cmd_names[k], o);
}

void mq_discovery(const struct mq_cfg *c, mq_pub_fn pub, void *ctx)
{
	json_object *root = json_object_new_object(), *cmps = json_object_new_object(), *ev, *types;
	char buf[160], key[32], name[64];

	json_object_object_add(root, "device", device_obj(c));
	json_object_object_add(root, "origin", origin_obj());
	topic(buf, sizeof(buf), c, "availability");
	add_s(root, "availability_topic", buf);
	json_object_object_add(root, "qos", json_object_new_int(1));

#define C(k, ...) json_object_object_add(cmps, k, comp(c, __VA_ARGS__))
	C("uptime", "sensor", "uptime", "Uptime", "duration", "s", NULL, true, NULL);
	C("cpu", "sensor", "cpu", "CPU load", NULL, "%", "measurement", true, "mdi:cpu-32-bit");
	C("cpu_mhz", "sensor", "cpu_mhz", "CPU frequency", "frequency", "MHz", "measurement", true, NULL);
	C("mem_avail", "sensor", "mem_avail", "Free memory", "data_size", "MiB", "measurement", true, "mdi:memory");
	C("overlay_free", "sensor", "overlay_free", "Free flash (/overlay)", "data_size", "KiB", "measurement", true,
	  "mdi:chip");
	C("soc_temp", "sensor", "soc_temp", "Processor temperature", "temperature", "°C", "measurement", false, NULL);
	C("rf24_temp", "sensor", "rf24_temp", "Wi-Fi 2.4 GHz temperature", "temperature", "°C", "measurement",
	  false, NULL);
	C("rf5_temp", "sensor", "rf5_temp", "Wi-Fi 5 GHz temperature", "temperature", "°C", "measurement", false,
	  NULL);
	C("clients", "sensor", "clients", "Wi-Fi clients", NULL, NULL, "measurement", false, "mdi:devices");
	C("clients_24", "sensor", "clients_24", "Wi-Fi clients 2.4 GHz", NULL, NULL, "measurement", false,
	  "mdi:wifi");
	C("clients_5", "sensor", "clients_5", "Wi-Fi clients 5 GHz", NULL, NULL, "measurement", false, "mdi:wifi");
	C("channel_24", "sensor", "channel_24", "Channel 2.4 GHz", NULL, NULL, NULL, true, "mdi:radio-tower");
	C("channel_5", "sensor", "channel_5", "Channel 5 GHz", NULL, NULL, NULL, true, "mdi:radio-tower");
	C("gw_rtt", "sensor", "gw_rtt", "Gateway latency", "duration", "ms", "measurement", true, "mdi:timer-outline");
	C("health", "binary_sensor", "health", "Health problem", "problem", NULL, NULL, false, NULL);
	C("thermal_limit", "binary_sensor", "thermal_limit", "Thermal power limit", "heat", NULL, NULL, false, NULL);
	if (c->health)
		C("wifi_problems", "sensor", "wifi_problems", "Wi-Fi devices with a problem", NULL, NULL, "measurement",
		  false, "mdi:wifi-alert");
	else	/* only "platform": Home Assistant removes the entity if it was there */
		json_object_object_add(cmps, "wifi_problems", stub("sensor"));
	for (int p = 0; p < 2; p++) {
		snprintf(key, sizeof(key), "%s_link", port_key[p]);
		snprintf(name, sizeof(name), "%s link", port_label[p]);
		C(key, "binary_sensor", key, name, "connectivity", NULL, NULL, false, "mdi:ethernet");
		snprintf(key, sizeof(key), "%s_speed", port_key[p]);
		snprintf(name, sizeof(name), "%s speed", port_label[p]);
		C(key, "sensor", key, name, "data_rate", "Mbit/s", NULL, true, "mdi:speedometer");
		snprintf(key, sizeof(key), "%s_rx", port_key[p]);
		snprintf(name, sizeof(name), "%s download", port_label[p]);
		C(key, "sensor", key, name, "data_rate", "bit/s", "measurement", false, "mdi:download-network");
		snprintf(key, sizeof(key), "%s_tx", port_key[p]);
		snprintf(name, sizeof(name), "%s upload", port_label[p]);
		C(key, "sensor", key, name, "data_rate", "bit/s", "measurement", false, "mdi:upload-network");
		snprintf(key, sizeof(key), "%s_drops", port_key[p]);
		snprintf(name, sizeof(name), "%s cable drops", port_label[p]);
		C(key, "sensor", key, name, NULL, NULL, "total_increasing", true, "mdi:ethernet-off");
	}
#undef C

	/* Events: the types switched on in /pro/ only */
	types = json_object_new_array();
	for (int i = 0; i < EV_N; i++)
		if (c->ev[i])
			json_object_array_add(types, json_object_new_string(mq_event_names[i]));
	if (json_object_array_length(types)) {
		ev = json_object_new_object();
		add_s(ev, "platform", "event");
		snprintf(buf, sizeof(buf), "%s_event", c->id);
		add_s(ev, "unique_id", buf);
		add_s(ev, "object_id", buf);
		add_s(ev, "name", "Event");
		topic(buf, sizeof(buf), c, "event");
		add_s(ev, "state_topic", buf);
		json_object_object_add(ev, "event_types", types);
		add_s(ev, "icon", "mdi:router-wireless");
		json_object_object_add(cmps, "event", ev);
	} else {
		json_object_put(types);
	}

	add_cmd_comp(c, cmps, CMD_LED, "switch", "Front LED", NULL, "mdi:led-on");
	add_cmd_comp(c, cmps, CMD_GUEST_WIFI, "switch", "Guest Wi-Fi", NULL, "mdi:wifi-star");
	add_cmd_comp(c, cmps, CMD_RADIO_24, "switch", "Wi-Fi 2.4 GHz", NULL, "mdi:wifi");
	add_cmd_comp(c, cmps, CMD_RADIO_5, "switch", "Wi-Fi 5 GHz", NULL, "mdi:wifi");
	add_cmd_comp(c, cmps, CMD_CONFIG_BACKUP, "button", "Back up settings", NULL, "mdi:content-save");
	add_cmd_comp(c, cmps, CMD_REBOOT, "button", "Restart", "restart", NULL);

	json_object_object_add(root, "components", cmps);
	snprintf(buf, sizeof(buf), "%s/device/%s/config", c->disc, c->id);
	emit(pub, ctx, buf, root, true, 0);
}

/* ---------- clients ---------- */

static void client_disc_topic(char *out, size_t n, const struct mq_cfg *c, const char *mac)
{
	char mc[13];

	mq_mac_compact(mac, mc);
	snprintf(out, n, "%s/device/%s_%s/config", c->disc, c->id, mc);
}

static void client_topic(char *out, size_t n, const struct mq_cfg *c, const char *mac, const char *leaf)
{
	char mc[13];

	mq_mac_compact(mac, mc);
	snprintf(out, n, "%s/%s/client/%s%s%s", c->base, c->id, mc, leaf ? "/" : "", leaf ? leaf : "");
}

/* ---------- Wi-Fi health per device (section "health" of the configuration) ---------- */

static const struct {
	const char *key, *platform, *name, *dev_class, *unit, *state_class, *tmpl, *icon;
	bool diag;
} health_comps[] = {
	{ "wifi_signal", "sensor", "Wi-Fi signal", "signal_strength", "dBm", "measurement",
	  "{{ value_json.rssi }}", NULL, false },
	{ "wifi_band", "sensor", "Wi-Fi band", NULL, NULL, NULL, "{{ value_json.band }}", "mdi:wifi-settings", true },
	{ "wifi_reconnects", "sensor", "Wi-Fi reconnections (24 h)", NULL, NULL, "measurement",
	  "{{ value_json.reconnects_24h }}", "mdi:wifi-refresh", true },
	{ "wifi_last_seen", "sensor", "Wi-Fi last seen", "timestamp", NULL, NULL, "{{ value_json.last_seen }}", NULL,
	  true },
	{ "wifi_problem", "binary_sensor", "Wi-Fi problem", "problem", NULL, NULL,
	  "{{ 'ON' if value_json.problem else 'OFF' }}", NULL, false },
};

static void client_topic(char *out, size_t n, const struct mq_cfg *c, const char *mac, const char *leaf);

static void client_health_comps(const struct mq_cfg *c, const struct mq_client *cl, json_object *cmps,
				mq_pub_fn pub, void *ctx)
{
	char buf[192], mc[13];

	mq_mac_compact(cl->mac, mc);
	for (size_t i = 0; i < sizeof(health_comps) / sizeof(health_comps[0]); i++) {
		json_object *o;

		if (!c->health) {	/* only "platform": Home Assistant removes the entity if it was there */
			json_object_object_add(cmps, health_comps[i].key, stub(health_comps[i].platform));
			continue;
		}
		o = json_object_new_object();
		add_s(o, "platform", health_comps[i].platform);
		snprintf(buf, sizeof(buf), "%s_%s_%s", c->id, mc, health_comps[i].key);
		add_s(o, "unique_id", buf);
		add_s(o, "name", health_comps[i].name);
		client_topic(buf, sizeof(buf), c, cl->mac, "health");
		add_s(o, "state_topic", buf);
		add_s(o, "value_template", health_comps[i].tmpl);
		if (!strcmp(health_comps[i].key, "wifi_problem"))
			add_s(o, "json_attributes_topic", buf);
		if (health_comps[i].dev_class)
			add_s(o, "device_class", health_comps[i].dev_class);
		if (health_comps[i].unit)
			add_s(o, "unit_of_measurement", health_comps[i].unit);
		if (health_comps[i].state_class)
			add_s(o, "state_class", health_comps[i].state_class);
		if (health_comps[i].icon)
			add_s(o, "icon", health_comps[i].icon);
		if (health_comps[i].diag)
			add_s(o, "entity_category", "diagnostic");
		json_object_object_add(cmps, health_comps[i].key, o);
	}
	if (!c->health) {	/* no stale retained health message left behind */
		client_topic(buf, sizeof(buf), c, cl->mac, "health");
		pub(ctx, buf, "", true, 0);
	}
}

static int recon_24h(const struct mq_client *cl, time_t now)
{
	int n = 0;

	for (int i = 0; i < cl->n_recon; i++)
		if (now - cl->recon[i] < RECON_WINDOW)
			n++;
	return n;
}

static void recon_add(struct mq_client *cl, time_t now)
{
	cl->recon[cl->recon_head] = now;
	cl->recon_head = (unsigned char)((cl->recon_head + 1) % MQ_RECON_RING);
	if (cl->n_recon < MQ_RECON_RING)
		cl->n_recon++;
}

/* 0 none, 1 weak signal, 2 too many reconnections, 3 both */
static unsigned char health_problem(const struct mq_cfg *c, const struct mq_client *cl, time_t now)
{
	if (!cl->home)
		return 0;
	return (unsigned char)((cl->present && cl->weak ? 1 : 0) | (recon_24h(cl, now) >= c->recon_limit ? 2 : 0));
}

/* Update the health of a client seen in this snapshot. */
static void health_seen(const struct mq_cfg *c, struct mq_client *cl, bool was_present, time_t prev_seen,
			unsigned conn_sec, bool has_signal, time_t now)
{
	/*
	 * Reconnection: gone from a snapshot and back soon (unless its "connected time" went on through the gap:
	 * then only a reading was missed), or its "connected time" restarted between two snapshots.
	 */
	if (!was_present && prev_seen && now - prev_seen <= RECON_GAP_MAX &&
	    !(conn_sec && cl->conn_sec && conn_sec + 5 >= cl->conn_sec + (now - prev_seen)))
		recon_add(cl, now);
	else if (was_present && conn_sec && cl->conn_sec && conn_sec + 2 < cl->conn_sec)
		recon_add(cl, now);
	cl->conn_sec = conn_sec;
	if (!has_signal)
		return;
	if (cl->signal < c->weak_rssi) {
		if (cl->weak_run < 255)
			cl->weak_run++;
		if (cl->weak_run >= WEAK_RUN)
			cl->weak = true;
	} else {
		cl->weak_run = 0;
		if (cl->signal >= c->weak_rssi + WEAK_HYST)
			cl->weak = false;
	}
}

int mq_client_reconnects(const struct mq_client *cl, time_t now)
{
	return recon_24h(cl, now);
}

unsigned mq_client_problem(const struct mq_cfg *c, const struct mq_client *cl, time_t now)
{
	return c->health ? health_problem(c, cl, now) : 0;
}

static void client_health(const struct mq_cfg *c, struct mq_client *cl, time_t now, bool force, mq_pub_fn pub,
			  void *ctx)
{
	json_object *o;
	unsigned char prob = health_problem(c, cl, now);
	int rc = recon_24h(cl, now), rssi = cl->present && cl->signal < 0 ? cl->signal : 0;
	char buf[192], ts[32];
	struct tm tm;

	/* Quiet unless something moved: 2 dB of signal, a reconnection, a problem, or the slow period */
	if (!force && !cl->drop_new && cl->h_at && rc == cl->h_recon && prob == cl->h_problem &&
	    (rssi ? cl->h_rssi && abs(rssi - cl->h_rssi) < 2 : !cl->h_rssi) &&
	    now - cl->h_at < c->interval_slow)
		return;
	cl->h_rssi = rssi;
	cl->h_recon = rc;
	cl->h_problem = prob;
	cl->h_at = now;
	cl->drop_new = false;

	o = json_object_new_object();
	if (rssi)
		json_object_object_add(o, "rssi", json_object_new_int(rssi));
	else
		json_object_object_add(o, "rssi", NULL);
	add_s(o, "band", cl->band);
	json_object_object_add(o, "reconnects_24h", json_object_new_int(rc));
	gmtime_r(&cl->last_seen, &tm);
	strftime(ts, sizeof(ts), "%Y-%m-%dT%H:%M:%S+00:00", &tm);
	add_s(o, "last_seen", ts);
	add_s(o, "problem", prob == 3 ? "weak_signal,reconnects" : prob == 2 ? "reconnects" : prob == 1 ? "weak_signal" : "");
	json_object_object_add(o, "weak_rssi", json_object_new_int(c->weak_rssi));
	if (cl->drop_at) {
		gmtime_r(&cl->drop_at, &tm);
		strftime(ts, sizeof(ts), "%Y-%m-%dT%H:%M:%S+00:00", &tm);
		add_s(o, "last_drop", ts);
		add_s(o, "last_drop_why", cl->drop_why);
	}
	client_topic(buf, sizeof(buf), c, cl->mac, "health");
	emit(pub, ctx, buf, o, true, 0);
}

static void client_discovery(const struct mq_cfg *c, const struct mq_client *cl, mq_pub_fn pub, void *ctx)
{
	json_object *root = json_object_new_object(), *cmps = json_object_new_object(), *d = json_object_new_object();
	json_object *cn = json_object_new_array(), *pair = json_object_new_array(), *o;
	char buf[192], mc[13];
	bool named = cl->hostname[0] && strcmp(cl->hostname, "-");

	mq_mac_compact(cl->mac, mc);
	/*
	 * Only "connections": Home Assistant attaches the entities to a device it already knows with this MAC
	 * (ESPHome, Shelly, bulbs...) and creates one only when none matches. No "identifiers", or it would make a
	 * second device beside the known one.
	 */
	json_object_array_add(pair, json_object_new_string("mac"));
	json_object_array_add(pair, json_object_new_string(cl->mac));
	json_object_array_add(cn, pair);
	json_object_object_add(d, "connections", cn);
	add_s(d, "name", named ? cl->hostname : cl->mac);
	add_s(d, "via_device", c->id);
	json_object_object_add(root, "device", d);
	json_object_object_add(root, "origin", origin_obj());
	topic(buf, sizeof(buf), c, "availability");
	add_s(root, "availability_topic", buf);
	json_object_object_add(root, "qos", json_object_new_int(1));

	o = json_object_new_object();
	add_s(o, "platform", "device_tracker");
	snprintf(buf, sizeof(buf), "%s_%s_tracker", c->id, mc);
	add_s(o, "unique_id", buf);
	add_s(o, "name", "Wi-Fi presence");
	client_topic(buf, sizeof(buf), c, cl->mac, NULL);
	add_s(o, "state_topic", buf);
	add_s(o, "payload_home", "home");
	add_s(o, "payload_not_home", "not_home");
	add_s(o, "source_type", "router");
	client_topic(buf, sizeof(buf), c, cl->mac, "attr");
	add_s(o, "json_attributes_topic", buf);
	json_object_object_add(cmps, "tracker", o);

	if (c->cmd[CMD_CLIENT_DISCONNECT]) {
		o = json_object_new_object();
		add_s(o, "platform", "button");
		snprintf(buf, sizeof(buf), "%s_%s_disconnect", c->id, mc);
		add_s(o, "unique_id", buf);
		add_s(o, "name", "Disconnect from Wi-Fi");
		snprintf(buf, sizeof(buf), "%s/%s/cmd/client_disconnect/%s", c->base, c->id, mc);
		add_s(o, "command_topic", buf);
		add_s(o, "payload_press", "PRESS");
		add_s(o, "icon", "mdi:wifi-cancel");
		add_s(o, "entity_category", "config");
		json_object_object_add(cmps, "disconnect", o);
	}
	if (c->cmd[CMD_CLIENT_BLOCK]) {
		o = json_object_new_object();
		add_s(o, "platform", "switch");
		snprintf(buf, sizeof(buf), "%s_%s_block", c->id, mc);
		add_s(o, "unique_id", buf);
		add_s(o, "name", "Block network access");
		snprintf(buf, sizeof(buf), "%s/%s/cmd/client_block/%s", c->base, c->id, mc);
		add_s(o, "command_topic", buf);
		client_topic(buf, sizeof(buf), c, cl->mac, "blocked");
		add_s(o, "state_topic", buf);
		add_s(o, "payload_on", "ON");
		add_s(o, "payload_off", "OFF");
		json_object_object_add(o, "optimistic", json_object_new_boolean(false));
		add_s(o, "icon", "mdi:lan-disconnect");
		add_s(o, "entity_category", "config");
		json_object_object_add(cmps, "block", o);
	}
	client_health_comps(c, cl, cmps, pub, ctx);
	json_object_object_add(root, "components", cmps);
	client_disc_topic(buf, sizeof(buf), c, cl->mac);
	emit(pub, ctx, buf, root, true, 0);
}

static void client_remove(const struct mq_cfg *c, const struct mq_client *cl, mq_pub_fn pub, void *ctx)
{
	char buf[192];

	client_disc_topic(buf, sizeof(buf), c, cl->mac);
	pub(ctx, buf, "", true, 0);
	client_topic(buf, sizeof(buf), c, cl->mac, NULL);
	pub(ctx, buf, "", true, 0);
	client_topic(buf, sizeof(buf), c, cl->mac, "attr");
	pub(ctx, buf, "", true, 0);
	client_topic(buf, sizeof(buf), c, cl->mac, "blocked");
	pub(ctx, buf, "", true, 0);
	client_topic(buf, sizeof(buf), c, cl->mac, "health");
	pub(ctx, buf, "", true, 0);
}

static void client_state(const struct mq_cfg *c, const struct mq_client *cl, mq_pub_fn pub, void *ctx)
{
	char buf[192];

	client_topic(buf, sizeof(buf), c, cl->mac, NULL);
	pub(ctx, buf, cl->home ? "home" : "not_home", true, 0);
}

static void client_attr(const struct mq_cfg *c, const struct mq_client *cl, time_t now, mq_pub_fn pub, void *ctx)
{
	json_object *o = json_object_new_object();
	char buf[192];

	add_s(o, "mac", cl->mac);
	if (cl->ip[0] && strcmp(cl->ip, "-"))
		add_s(o, "ip", cl->ip);
	if (cl->hostname[0] && strcmp(cl->hostname, "-"))
		add_s(o, "host_name", cl->hostname);
	add_s(o, "ssid", cl->ssid);
	add_s(o, "band", cl->band);
	if (cl->present) {
		json_object_object_add(o, "rssi", json_object_new_int(cl->signal));
		json_object_object_add(o, "connected_sec", json_object_new_int64((int64_t)(now - cl->first_seen)));
	}
	add_s(o, "router", c->name);
	client_topic(buf, sizeof(buf), c, cl->mac, "attr");
	emit(pub, ctx, buf, o, true, 0);
}

static void client_blocked(const struct mq_cfg *c, const struct mq_client *cl, bool blocked, mq_pub_fn pub,
			   void *ctx)
{
	char buf[192];

	client_topic(buf, sizeof(buf), c, cl->mac, "blocked");
	pub(ctx, buf, blocked ? "ON" : "OFF", true, 0);
}

static void event(const struct mq_cfg *c, enum mq_event e, json_object *o, mq_pub_fn pub, void *ctx)
{
	char buf[128];

	if (!c->ev[e]) {
		json_object_put(o);
		return;
	}
	add_s(o, "event_type", mq_event_names[e]);
	topic(buf, sizeof(buf), c, "event");
	emit(pub, ctx, buf, o, false, MQ_EVENT_EXPIRY);
}

static void client_event(const struct mq_cfg *c, enum mq_event e, const struct mq_client *cl, mq_pub_fn pub,
			 void *ctx)
{
	json_object *o = json_object_new_object();

	add_s(o, "mac", cl->mac);
	if (cl->hostname[0] && strcmp(cl->hostname, "-"))
		add_s(o, "host_name", cl->hostname);
	add_s(o, "ssid", cl->ssid);
	add_s(o, "band", cl->band);
	event(c, e, o, pub, ctx);
}

static struct mq_client *client_find(struct mq_state *s, const char *mac)
{
	for (int i = 0; i < s->n_clients; i++)
		if (!strcmp(s->clients[i].mac, mac))
			return &s->clients[i];
	return NULL;
}

static struct mq_client *client_add(struct mq_state *s, const char *mac, time_t now)
{
	struct mq_client *cl;

	if (s->n_clients == MQ_MAX_CLIENTS) {
		/* Full: reuse the client away for the longest time */
		int old = -1;

		for (int i = 0; i < s->n_clients; i++)
			if (!s->clients[i].present &&
			    (old < 0 || s->clients[i].last_seen < s->clients[old].last_seen))
				old = i;
		if (old < 0)
			return NULL;
		cl = &s->clients[old];
	} else {
		cl = &s->clients[s->n_clients++];
	}
	memset(cl, 0, sizeof(*cl));
	cpy(cl->mac, sizeof(cl->mac), mac);
	cl->first_seen = now;
	return cl;
}

static bool blocked_in(json_object *ha, const char *mac)
{
	json_object *arr = jget(ha, "blocked");
	char m[MQ_MAC_LEN];

	if (!arr || !json_object_is_type(arr, json_type_array))
		return false;
	for (size_t i = 0; i < json_object_array_length(arr); i++)
		if (mq_mac_norm(json_object_get_string(json_object_array_get_idx(arr, i)), m) && !strcmp(m, mac))
			return true;
	return false;
}

/* The links lost that i29prod tells of (F3). An older i29prod has no "drops". */
static void health_drops(struct mq_state *s, json_object *fast)
{
	json_object *arr = jget(fast, "drops");
	char mac[MQ_MAC_LEN];

	if (!arr || !json_object_is_type(arr, json_type_array))
		return;
	for (size_t i = 0; i < json_object_array_length(arr); i++) {
		json_object *e = json_object_array_get_idx(arr, i);
		const char *why = jstr(e, "why", "");
		time_t at = (time_t)jnum(e, "ts", 0);
		struct mq_client *cl;

		if (at <= 0 || !mq_mac_norm(jstr(e, "mac", ""), mac) || !(cl = client_find(s, mac)) ||
		    (at == cl->drop_at && !strcmp(why, cl->drop_why)))
			continue;
		cl->drop_at = at;
		cpy(cl->drop_why, sizeof(cl->drop_why), why);
		cl->drop_new = true;
	}
}

static void do_clients(const struct mq_cfg *c, struct mq_state *s, json_object *fast, json_object *ha, time_t now,
		       bool with_state, mq_pub_fn pub, void *ctx)
{
	json_object *st = jget(fast, "stations");
	int nst = st && json_object_is_type(st, json_type_array) ? (int)json_object_array_length(st) : 0;
	char mac[MQ_MAC_LEN];

	for (int i = 0; i < s->n_clients; i++) {
		s->clients[i].prev_present = s->clients[i].present;
		s->clients[i].present = false;
	}
	for (int i = 0; i < nst; i++) {
		json_object *e = json_object_array_get_idx(st, i);
		struct mq_client *cl;
		bool was_present;
		time_t prev_seen;

		if (!mq_mac_norm(jstr(e, "mac", ""), mac))
			continue;
		cl = client_find(s, mac);
		if (!cl && !(cl = client_add(s, mac, now)))
			continue;
		if (cl->last_seen == now && cl->present)
			continue;	/* same MAC twice in one snapshot (two radios): keep the first */
		was_present = s->primed && cl->prev_present;
		prev_seen = cl->last_seen;
		if (!cl->home && cl->last_seen && now - cl->last_seen >= c->consider_home)
			cl->first_seen = now;	/* back after an absence */
		cl->present = true;
		cl->last_seen = now;
		cpy(cl->ifname, sizeof(cl->ifname), jstr(e, "ifname", ""));
		cpy(cl->ssid, sizeof(cl->ssid), jstr(e, "ssid", ""));
		cpy(cl->band, sizeof(cl->band), jstr(e, "band", ""));
		cpy(cl->hostname, sizeof(cl->hostname), jstr(e, "hostname", ""));
		cpy(cl->ip, sizeof(cl->ip), jstr(e, "ip", ""));
		cl->signal = (int)jnum(e, "signal", 0);
		if (c->health)
			health_seen(c, cl, was_present, prev_seen, (unsigned)jnum(e, "connected_sec", 0),
				    jhas_num(e, "signal"), now);
	}
	if (c->health)
		health_drops(s, fast);

	for (int i = 0; i < s->n_clients; i++) {
		struct mq_client *cl = &s->clients[i];
		bool is_tracked = tracked(c, cl->mac);
		bool home, changed;

		if (cl->last_seen > now)	/* the clock went back: count from here, or a device that left stays home for hours */
			cl->last_seen = now;
		home = cl->present || (cl->last_seen && now - cl->last_seen < c->consider_home);
		changed = home != cl->home;
		cl->home = home;
		if (changed && s->primed) {
			if (home) {
				client_event(c, EV_CLIENT_JOIN, cl, pub, ctx);
				if (!in_list(c->known, c->n_known, cl->mac))
					client_event(c, EV_UNKNOWN_CLIENT, cl, pub, ctx);
			} else {
				client_event(c, EV_CLIENT_LEAVE, cl, pub, ctx);
			}
		}
		if (is_tracked && !cl->announced) {
			client_discovery(c, cl, pub, ctx);
			cl->announced = true;
			changed = true;
			if (c->cmd[CMD_CLIENT_BLOCK])
				client_blocked(c, cl, blocked_in(ha, cl->mac), pub, ctx);
		} else if (!is_tracked && cl->announced) {
			client_remove(c, cl, pub, ctx);
			cl->announced = false;
		}
		if (cl->announced) {
			if (changed)
				client_state(c, cl, pub, ctx);
			if (with_state && (cl->present || changed))
				client_attr(c, cl, now, pub, ctx);
			if (with_state && c->cmd[CMD_CLIENT_BLOCK] && ha)
				client_blocked(c, cl, blocked_in(ha, cl->mac), pub, ctx);
			if (c->health && (with_state || changed))
				client_health(c, cl, now, changed, pub, ctx);
		}
		if (c->health && cl->home && health_problem(c, cl, now))
			s->n_problems++;
	}

	/* Forget clients away for a day that are not announced in Home Assistant */
	for (int i = 0; i < s->n_clients;) {
		struct mq_client *cl = &s->clients[i];

		if (!cl->present && !cl->announced && now - cl->last_seen > FORGET_SEC)
			*cl = s->clients[--s->n_clients];
		else
			i++;
	}
}

void mq_clients_rediscover(const struct mq_cfg *c, struct mq_state *s, mq_pub_fn pub, void *ctx)
{
	for (int i = 0; i < s->n_clients; i++)
		if (s->clients[i].announced) {
			client_discovery(c, &s->clients[i], pub, ctx);
			client_state(c, &s->clients[i], pub, ctx);
			if (c->health)
				s->clients[i].h_at = 0;	/* health again at the next state */
		}
}

void mq_remove_client(const struct mq_cfg *c, const char *mac, mq_pub_fn pub, void *ctx)
{
	struct mq_client cl = { .n_recon = 0 };

	cpy(cl.mac, sizeof(cl.mac), mac);
	client_remove(c, &cl, pub, ctx);
}

void mq_remove_all(const struct mq_cfg *c, const struct mq_state *s, mq_pub_fn pub, void *ctx)
{
	char buf[160];

	for (int i = 0; i < s->n_clients; i++)
		if (s->clients[i].announced)
			client_remove(c, &s->clients[i], pub, ctx);
	snprintf(buf, sizeof(buf), "%s/device/%s/config", c->disc, c->id);
	pub(ctx, buf, "", true, 0);
	topic(buf, sizeof(buf), c, "info");
	pub(ctx, buf, "", true, 0);
}

/* ---------- ports, thermal, gateway, state ---------- */

static int port_index(const char *name)
{
	if (!strcmp(name, "lan0") || !strcmp(name, "eth1"))
		return 0;
	if (!strcmp(name, "lan1") || !strcmp(name, "eth0_4"))
		return 1;
	return -1;
}

static json_object *port_counters(json_object *fast, int p)
{
	static const char *const keys[2][2] = { { "eth1", "lan0" }, { "eth0_4", "lan1" } };
	json_object *nd = jget(fast, "netdev");

	for (int k = 0; k < 2; k++)
		if (jget(nd, keys[p][k]))
			return jget(nd, keys[p][k]);
	return NULL;
}

static void do_ports(const struct mq_cfg *c, struct mq_state *s, json_object *fast, time_t now, json_object *state,
		     mq_pub_fn pub, void *ctx)
{
	json_object *ports = jget(fast, "ports");
	int n = ports && json_object_is_type(ports, json_type_array) ? (int)json_object_array_length(ports) : 0;
	char key[32];

	for (int i = 0; i < n; i++) {
		json_object *e = json_object_array_get_idx(ports, i), *cnt;
		int p = port_index(jstr(e, "name", ""));
		struct mq_port *pt;
		bool up;

		if (p < 0)
			continue;
		pt = &s->port[p];
		up = jbool(e, "up", false);
		if (pt->known && up != pt->up) {
			json_object *o = json_object_new_object();

			add_s(o, "port", port_label[p]);
			if (up)
				json_object_object_add(o, "speed_mbps", json_object_new_int((int)jnum(e, "speed", 0)));
			json_object_object_add(o, "drops", json_object_new_int((int)jnum(e, "flaps", 0)));
			event(c, up ? EV_LINK_UP : EV_LINK_DOWN, o, pub, ctx);
		}
		pt->known = true;
		pt->up = up;
		pt->flaps = (unsigned)jnum(e, "flaps", 0);

		cnt = port_counters(fast, p);
		if (cnt && jhas_num(cnt, "rx_bytes")) {
			unsigned long long rx = (unsigned long long)json_object_get_int64(jget(cnt, "rx_bytes"));
			unsigned long long tx = (unsigned long long)json_object_get_int64(jget(cnt, "tx_bytes"));

			if (pt->at && now > pt->at && rx >= pt->rx && tx >= pt->tx) {
				pt->rx_bps = (double)(rx - pt->rx) * 8.0 / (double)(now - pt->at);
				pt->tx_bps = (double)(tx - pt->tx) * 8.0 / (double)(now - pt->at);
			}
			pt->rx = rx;
			pt->tx = tx;
			pt->at = now;
		}
		if (state) {
			snprintf(key, sizeof(key), "%s_link", port_key[p]);
			add_s(state, key, up ? "ON" : "OFF");
			snprintf(key, sizeof(key), "%s_speed", port_key[p]);
			json_object_object_add(state, key, json_object_new_int(up ? (int)jnum(e, "speed", 0) : 0));
			snprintf(key, sizeof(key), "%s_drops", port_key[p]);
			json_object_object_add(state, key, json_object_new_int((int)pt->flaps));
			snprintf(key, sizeof(key), "%s_rx", port_key[p]);
			json_object_object_add(state, key, json_object_new_int64((int64_t)pt->rx_bps));
			snprintf(key, sizeof(key), "%s_tx", port_key[p]);
			json_object_object_add(state, key, json_object_new_int64((int64_t)pt->tx_bps));
		}
	}
}

static void do_thermal(const struct mq_cfg *c, struct mq_state *s, json_object *fast, json_object *state,
		       mq_pub_fn pub, void *ctx)
{
	json_object *th = jget(fast, "thermal");
	static const char *const keys[3][2] = { { "soc_temp_c", "soc_temp" }, { "rf24_temp_c", "rf24_temp" },
						{ "rf5_temp_c", "rf5_temp" } };
	double low = jnum(th, "low_c", 105), hottest = -1000;
	bool limit;

	for (int i = 0; i < 3; i++)
		if (jhas_num(th, keys[i][0])) {
			double t = jnum(th, keys[i][0], 0);

			if (state)
				json_object_object_add(state, keys[i][1], json_object_new_int((int)t));
			if (i > 0 && t > hottest)
				hottest = t;
		}
	/* The stock kernel gives one radio temperature only */
	if (hottest < -999 && jhas_num(th, "temp_c"))
		hottest = jnum(th, "temp_c", 0);
	limit = hottest >= low;
	if (limit != s->thermal_limit && s->primed) {
		json_object *o = json_object_new_object();

		json_object_object_add(o, "active", json_object_new_boolean(limit));
		json_object_object_add(o, "temp_c", json_object_new_int((int)hottest));
		json_object_object_add(o, "limit_c", json_object_new_int((int)low));
		event(c, EV_THERMAL, o, pub, ctx);
	}
	s->thermal_limit = limit;
	if (state)
		add_s(state, "thermal_limit", limit ? "ON" : "OFF");
}

static void do_gateway(const struct mq_cfg *c, struct mq_state *s, json_object *fast, json_object *state,
		       mq_pub_fn pub, void *ctx)
{
	json_object *pg = jget(fast, "ping");
	bool ok;

	if (!pg || !jget(pg, "gw_ok") || !jstr(pg, "gw_ip", "")[0])
		return;
	ok = jbool(pg, "gw_ok", false);
	if (s->gw_known && ok != s->gw_ok) {
		json_object *o = json_object_new_object();

		json_object_object_add(o, "reachable", json_object_new_boolean(ok));
		add_s(o, "gateway", jstr(pg, "gw_ip", ""));
		if (ok)
			json_object_object_add(o, "rtt_ms", json_object_new_double(jnum(pg, "gw_rtt_ms", 0)));
		event(c, EV_GATEWAY_FLAP, o, pub, ctx);
	}
	s->gw_known = true;
	s->gw_ok = ok;
	if (state && ok) {
		char r[16];

		snprintf(r, sizeof(r), "%.1f", jnum(pg, "gw_rtt_ms", 0));
		json_object_object_add(state, "gw_rtt", json_object_new_double_s(jnum(pg, "gw_rtt_ms", 0), r));
	}
}

static void do_wifi(json_object *fast, json_object *state)
{
	json_object *st = jget(fast, "stations"), *rad = jget(fast, "radios");
	int n24 = 0, n5 = 0, n = st && json_object_is_type(st, json_type_array) ? (int)json_object_array_length(st) : 0;

	for (int i = 0; i < n; i++) {
		const char *band = jstr(json_object_array_get_idx(st, i), "band", "");

		if (!strncmp(band, "2.4", 3))
			n24++;
		else if (band[0] == '5')
			n5++;
	}
	json_object_object_add(state, "clients", json_object_new_int(n));
	json_object_object_add(state, "clients_24", json_object_new_int(n24));
	json_object_object_add(state, "clients_5", json_object_new_int(n5));
	n = rad && json_object_is_type(rad, json_type_array) ? (int)json_object_array_length(rad) : 0;
	for (int i = 0; i < n; i++) {
		json_object *r = json_object_array_get_idx(rad, i);
		const char *band = jstr(r, "band", "");
		const char *k = !strncmp(band, "2.4", 3) ? "channel_24" : band[0] == '5' ? "channel_5" : NULL;

		if (k && jhas_num(r, "channel") && !jget(state, k))
			json_object_object_add(state, k, json_object_new_int((int)jnum(r, "channel", 0)));
	}
}

void mq_snapshot(const struct mq_cfg *c, struct mq_state *s, json_object *fast, json_object *ha, time_t now,
		 bool with_state, mq_pub_fn pub, void *ctx)
{
	json_object *state = with_state ? json_object_new_object() : NULL;
	json_object *sys = jget(fast, "system"), *health = jget(fast, "health");

	s->n_problems = 0;
	do_clients(c, s, fast, ha, now, with_state, pub, ctx);
	do_ports(c, s, fast, now, state, pub, ctx);
	do_thermal(c, s, fast, state, pub, ctx);
	do_gateway(c, s, fast, state, pub, ctx);
	s->primed = true;
	if (!state)
		return;

	if (sys) {
		json_object_object_add(state, "uptime", json_object_new_int64((int64_t)jnum(sys, "uptime_sec", 0)));
		json_object_object_add(state, "cpu", json_object_new_int((int)(jnum(sys, "cpu_pct", 0) + 0.5)));
		if (jnum(sys, "cpu_freq_mhz", 0) > 0)
			json_object_object_add(state, "cpu_mhz", json_object_new_int((int)jnum(sys, "cpu_freq_mhz", 0)));
		json_object_object_add(state, "mem_avail", json_object_new_int((int)(jnum(sys, "mem_avail_kb", 0) / 1024)));
		if (jhas_num(sys, "overlay_avl_kb"))
			json_object_object_add(state, "overlay_free",
					       json_object_new_int64((int64_t)jnum(sys, "overlay_avl_kb", 0)));
	}
	if (health)
		add_s(state, "health", jbool(health, "ok", true) ? "OFF" : "ON");
	do_wifi(fast, state);
	if (c->health)
		json_object_object_add(state, "wifi_problems", json_object_new_int(s->n_problems));
	if (ha) {
		static const enum mq_cmd sw[] = { CMD_LED, CMD_GUEST_WIFI, CMD_RADIO_24, CMD_RADIO_5 };

		for (size_t i = 0; i < sizeof(sw) / sizeof(sw[0]); i++)
			if (jget(ha, mq_cmd_names[sw[i]]))
				add_s(state, mq_cmd_names[sw[i]], jbool(ha, mq_cmd_names[sw[i]], false) ? "ON" : "OFF");
	}
	{
		char buf[128];

		topic(buf, sizeof(buf), c, "state");
		emit(pub, ctx, buf, state, false, STATE_EXPIRY);
	}
}

void mq_info(const struct mq_cfg *c, json_object *fast, mq_pub_fn pub, void *ctx)
{
	json_object *o = json_object_new_object(), *sys = jget(fast, "system");
	char buf[128];

	add_s(o, "model", "Tenda i29 V1.0");
	add_s(o, "firmware", c->fw);
	add_s(o, "mac", c->mac);
	add_s(o, "daemon", MQ_VERSION);
	if (sys) {
		json_object_object_add(o, "mem_total_kb", json_object_new_int64((int64_t)jnum(sys, "mem_total_kb", 0)));
		json_object_object_add(o, "overlay_total_kb",
				       json_object_new_int64((int64_t)jnum(sys, "overlay_tot_kb", 0)));
		json_object_object_add(o, "cpus", json_object_new_int((int)jnum(sys, "cpus", 0)));
		if (jnum(sys, "cpu_max_mhz", 0) > 0)
			json_object_object_add(o, "cpu_max_mhz", json_object_new_int((int)jnum(sys, "cpu_max_mhz", 0)));
	}
	topic(buf, sizeof(buf), c, "info");
	emit(pub, ctx, buf, o, true, 0);
}

void mq_started(const struct mq_cfg *c, const char *cause, mq_pub_fn pub, void *ctx)
{
	json_object *o = json_object_new_object();

	add_s(o, "cause", cause && cause[0] ? cause : "unknown");
	event(c, EV_REBOOT, o, pub, ctx);
}

/* ---------- commands ---------- */

bool mq_resp_topic_ok(const struct mq_cfg *c, const char *topic)
{
	char prefix[96];
	size_t n = (size_t)snprintf(prefix, sizeof(prefix), "%s/%s/resp/", c->base, c->id);

	return n < sizeof(prefix) && !strncmp(topic, prefix, n) && topic[n] && !strpbrk(topic + n, "+#");
}

int mq_command(const struct mq_cfg *c, struct mq_state *s, json_object *ha, const char *topic_in,
	       const char *payload, size_t len, time_t now, struct mq_action *a, const char **err)
{
	char prefix[96], name[32] = "", arg[16] = "", pl[8];
	const char *rest;
	int k = -1;
	size_t n;

	memset(a, 0, sizeof(*a));
	snprintf(prefix, sizeof(prefix), "%s/%s/cmd/", c->base, c->id);
	if (strncmp(topic_in, prefix, strlen(prefix))) {
		*err = "unknown";
		return -1;
	}
	rest = topic_in + strlen(prefix);
	n = strcspn(rest, "/");
	if (n == 0 || n >= sizeof(name)) {
		*err = "unknown";
		return -1;
	}
	memcpy(name, rest, n);
	if (rest[n] == '/') {
		if (strlen(rest + n + 1) != 12) {
			*err = "client";
			return -1;
		}
		cpy(arg, sizeof(arg), rest + n + 1);
	}
	for (int i = 0; i < CMD_N; i++)
		if (!strcmp(name, mq_cmd_names[i]))
			k = i;
	if (k < 0) {
		*err = "unknown";
		return -1;
	}
	a->cmd = (enum mq_cmd)k;
	if (!c->cmd[k]) {
		*err = "disabled";
		s->refused++;
		return -2;
	}

	if (len >= sizeof(pl)) {
		*err = "payload";
		s->refused++;
		return -3;
	}
	memcpy(pl, payload, len);
	pl[len] = 0;
	switch (a->cmd) {
	case CMD_LED: case CMD_GUEST_WIFI: case CMD_RADIO_24: case CMD_RADIO_5: case CMD_CLIENT_BLOCK:
		if (!strcmp(pl, "ON"))
			a->on = true;
		else if (strcmp(pl, "OFF")) {
			*err = "payload";
			s->refused++;
			return -3;
		}
		break;
	default:
		if (strcmp(pl, "PRESS")) {
			*err = "payload";
			s->refused++;
			return -3;
		}
	}

	if (a->cmd == CMD_CLIENT_DISCONNECT || a->cmd == CMD_CLIENT_BLOCK) {
		struct mq_client *cl;

		if (!arg[0] || !mq_mac_norm(arg, a->mac) || !(cl = client_find(s, a->mac)) || !cl->announced) {
			*err = "client";
			s->refused++;
			return -4;
		}
		if (a->cmd == CMD_CLIENT_DISCONNECT) {
			if (!cl->present) {
				*err = "client";
				s->refused++;
				return -4;
			}
			cpy(a->ifname, sizeof(a->ifname), cl->ifname);
		}
	} else if (arg[0]) {
		*err = "unknown";
		s->refused++;
		return -1;
	}

	/* Never leave the i29 without any radio */
	if ((a->cmd == CMD_RADIO_24 || a->cmd == CMD_RADIO_5) && !a->on) {
		const char *other = a->cmd == CMD_RADIO_24 ? "radio_5" : "radio_24";

		if (!ha || !jbool(ha, other, false)) {
			*err = "last radio";
			s->refused++;
			return -5;
		}
	}

	/* A time in the future: the clock went back since. It would refuse every command until it is there again */
	if (s->last_cmd > now)
		s->last_cmd = 0;
	if (s->last_reboot_cmd > now)
		s->last_reboot_cmd = now;
	if (s->last_cmd && now - s->last_cmd < 1) {
		*err = "rate";
		s->refused++;
		return -6;
	}
	if (a->cmd == CMD_REBOOT && s->last_reboot_cmd && now - s->last_reboot_cmd < REBOOT_MIN_GAP) {
		*err = "rate";
		s->refused++;
		return -6;
	}
	s->last_cmd = now;
	if (a->cmd == CMD_REBOOT)
		s->last_reboot_cmd = now;
	*err = NULL;
	return 0;
}
