// SPDX-License-Identifier: GPL-2.0-only
/*
 * i29-mqttd: MQTT 5 link from the Tenda i29 (OpenWrt 6.12 image) to Home Assistant.
 * Specification: docs/reference/MQTT_HOME_ASSISTANT_SPEC.md. One thread, one uloop: the MQTT socket, the ubus calls and the
 * timers all run in it, so the core (core.c) needs no lock.
 *
 *   i29-mqttd [-C uci_confdir] [-f fixture_dir] [-n net_dir] [-s status_file] [-v] [-T]
 *
 * -T tests a broker (saved settings, or I29_MQTT_HOST/PORT/USER/PASS_FILE) and prints one JSON line. SIGUSR1 removes
 * every entity from Home Assistant and stops; SIGUSR2 sends the discovery again.
 *
 * -f reads getFast.json and haState.json from a directory instead of ubus, and appends commands to commands.log.
 * -n replaces /sys/class/net. Both are for tests, never for the router.
 */
#include "core.h"

#include <errno.h>
#include <stdarg.h>
#include <ifaddrs.h>
#include <net/if.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <syslog.h>
#include <unistd.h>

#include <libubox/blobmsg_json.h>
#include <libubox/uloop.h>
#include <libubus.h>
#include <mosquitto.h>
#include <mqtt_protocol.h>
#include <uci.h>

#define POLL_MS 5000		/* events reach Home Assistant within 5 s */
#define UBUS_TIMEOUT_MS 3000
#define CMD_TIMEOUT_MS 20000
#define REMOVE_QUIET_MS 1000	/* removal: no other client on the broker for that long = all seen */
#define REMOVE_ACK_MS 5000
#define ANNOUNCE_MIN_S 60	/* Home Assistant says it restarted: everything is sent again at most this often */
#define EVQ_MAX 50		/* events kept while the broker is away */
#define RECENT_MAX 20
#define BACKOFF_MAX 300
#define STABLE_S 60	/* a link that lasted this long was a good one: the next try comes at once */

#define WAIT_LAN "waiting for the address of br-lan"

static struct {
	struct mq_cfg cfg;
	struct mq_state st;
	char host[128], user[64], pass[128], client_id[64];
	int port;
	bool enabled;
	const char *confdir, *fixture, *status_file, *netdir;
	bool verbose, test_mode, own_client_id;
	volatile sig_atomic_t sig_remove, sig_republish;

	struct ubus_context *ubus;
	struct mosquitto *mosq;
	struct uloop_fd mfd;
	struct uloop_timeout t_poll, t_misc, t_reconn, t_soon, t_remove, t_announce;
	bool connected, first_connect_done, removing;
	int remove_mid;
	int backoff;
	time_t connected_at;
	char status[16], reason[96];
	time_t since, last_pub, last_fast, last_slow;
	time_t last_announce;	/* CLOCK_MONOTONIC, 0: none yet */
	unsigned long sent;

	json_object *fast, *ha;

	struct { char topic[160]; char *payload; unsigned expiry; } evq[EVQ_MAX];
	int n_evq;
	struct { char topic[160]; unsigned size; time_t at; } recent[RECENT_MAX];
	int recent_head, n_recent;
} g;

static void logm(int prio, const char *fmt, ...) __attribute__((format(printf, 2, 3)));
static void logm(int prio, const char *fmt, ...)
{
	va_list ap;

	if (prio == LOG_DEBUG && !g.verbose)
		return;
	va_start(ap, fmt);
	if (g.fixture || g.verbose) {
		vfprintf(stderr, fmt, ap);
		fputc('\n', stderr);
	} else {
		vsyslog(prio, fmt, ap);
	}
	va_end(ap);
}

/* ---------- configuration ---------- */

static const char *uopt(struct uci_context *u, struct uci_package *p, const char *sec, const char *opt)
{
	struct uci_section *s = uci_lookup_section(u, p, sec);

	return s ? uci_lookup_option_string(u, s, opt) : NULL;
}

static int uint_opt(struct uci_context *u, struct uci_package *p, const char *sec, const char *opt, int def, int lo,
		    int hi)
{
	const char *v = uopt(u, p, sec, opt);
	long n = v ? strtol(v, NULL, 10) : def;

	return n < lo ? lo : n > hi ? hi : (int)n;
}

static bool bool_opt(struct uci_context *u, struct uci_package *p, const char *sec, const char *opt, bool def)
{
	const char *v = uopt(u, p, sec, opt);

	return v ? (!strcmp(v, "1") || !strcmp(v, "on") || !strcmp(v, "true") || !strcmp(v, "yes")) : def;
}

static void read_file_line(const char *path, char *out, size_t n)
{
	FILE *f = fopen(path, "r");

	out[0] = 0;
	if (!f)
		return;
	if (fgets(out, (int)n, f))
		out[strcspn(out, "\r\n")] = 0;
	fclose(f);
}

/*
 * The identity in Home Assistant comes from the address of br-lan. At boot this daemon can run before the bridge has its
 * address: false then, and the caller tries again. Never a made-up address: Home Assistant would show a second i29.
 * The carrier says that a port has joined the bridge; before that, its address is a random one of the kernel.
 */
static bool load_identity(void)
{
	char path[256], mac[32] = "02:00:00:00:00:29", carrier[8], mc[13];

	if (!g.fixture) {
		snprintf(path, sizeof(path), "%s/br-lan/carrier", g.netdir);
		read_file_line(path, carrier, sizeof(carrier));
		if (strcmp(carrier, "1"))
			return false;
		snprintf(path, sizeof(path), "%s/br-lan/address", g.netdir);
		read_file_line(path, mac, sizeof(mac));
	}
	if (!mq_mac_norm(mac, g.cfg.mac) || !strcmp(g.cfg.mac, "00:00:00:00:00:00")) {
		g.cfg.mac[0] = 0;
		return false;
	}
	mq_mac_compact(g.cfg.mac, mc);
	snprintf(g.cfg.id, sizeof(g.cfg.id), "i29_%s", mc);
	if (!g.own_client_id)
		snprintf(g.client_id, sizeof(g.client_id), "%s", g.cfg.id);
	return true;
}

/* Image version: DISTRIB_DESCRIPTION of /etc/openwrt_release */
static void load_version(void)
{
	char line[160];
	FILE *f = fopen("/etc/openwrt_release", "r");

	while (f && fgets(line, sizeof(line), f)) {
		if (!strncmp(line, "DISTRIB_DESCRIPTION=", 20)) {
			char *v = line + 20;

			v[strcspn(v, "\r\n")] = 0;
			if (*v == '\'' || *v == '"')
				v++;
			v[strcspn(v, "'\"")] = 0;
			snprintf(g.cfg.fw, sizeof(g.cfg.fw), "%s", v);
		}
	}
	if (f)
		fclose(f);
}

/* /pro/ address on br-lan: read before each discovery, since the lease can come after the start */
static void load_url(void)
{
	struct ifaddrs *ifa, *i;

	if (g.fixture || getifaddrs(&ifa))
		return;
	for (i = ifa; i; i = i->ifa_next)
		if (i->ifa_addr && i->ifa_addr->sa_family == AF_INET && !strcmp(i->ifa_name, "br-lan")) {
			char ip[INET_ADDRSTRLEN];

			inet_ntop(AF_INET, &((struct sockaddr_in *)i->ifa_addr)->sin_addr, ip, sizeof(ip));
			snprintf(g.cfg.url, sizeof(g.cfg.url), "https://%s/pro/", ip);
			break;
		}
	freeifaddrs(ifa);
}

static void load_known_macs(void)
{
	char line[64], path[512];
	FILE *f;

	snprintf(path, sizeof(path), "%s", "/etc/i29pro_known_macs");
	if (g.fixture)
		snprintf(path, sizeof(path), "%s/known_macs", g.fixture);
	f = fopen(path, "r");

	g.cfg.n_known = 0;
	while (f && fgets(line, sizeof(line), f) && g.cfg.n_known < MQ_MAX_CLIENTS) {
		line[strcspn(line, "\r\n")] = 0;
		if (mq_mac_norm(line + strspn(line, " \t"), g.cfg.known[g.cfg.n_known]))
			g.cfg.n_known++;
	}
	if (f)
		fclose(f);
}

static bool load_config(void)
{
	struct uci_context *u = uci_alloc_context();
	struct uci_package *p = NULL;
	struct uci_section *s;
	const char *v;

	mq_cfg_defaults(&g.cfg);
	load_version();
	if (!u)
		return false;
	if (g.confdir)
		uci_set_confdir(u, g.confdir);
	if (uci_load(u, "i29mqtt", &p) || !p) {
		uci_free_context(u);
		return false;
	}
	g.enabled = bool_opt(u, p, "main", "enabled", false);
	snprintf(g.host, sizeof(g.host), "%s", (v = uopt(u, p, "main", "host")) ? v : "");
	g.port = uint_opt(u, p, "main", "port", 1883, 1, 65535);
	snprintf(g.user, sizeof(g.user), "%s", (v = uopt(u, p, "main", "username")) ? v : "");
	snprintf(g.pass, sizeof(g.pass), "%s", (v = uopt(u, p, "main", "password")) ? v : "");
	v = uopt(u, p, "main", "client_id");
	g.own_client_id = v && *v;
	snprintf(g.client_id, sizeof(g.client_id), "%s", g.own_client_id ? v : "");
	load_identity();
	if ((v = uopt(u, p, "main", "base_topic")) && *v && !strpbrk(v, "/#+"))
		snprintf(g.cfg.base, sizeof(g.cfg.base), "%s", v);
	if ((v = uopt(u, p, "main", "discovery_prefix")) && *v && !strpbrk(v, "/#+"))
		snprintf(g.cfg.disc, sizeof(g.cfg.disc), "%s", v);
	if ((v = uopt(u, p, "main", "name")) && *v)
		snprintf(g.cfg.name, sizeof(g.cfg.name), "%s", v);
	g.cfg.interval_fast = uint_opt(u, p, "main", "interval_fast", 30, 10, 3600);
	g.cfg.interval_slow = uint_opt(u, p, "main", "interval_slow", 300, 60, 86400);
	g.cfg.consider_home = uint_opt(u, p, "main", "consider_home", 180, 30, 3600);
	v = uopt(u, p, "main", "trackers");
	g.cfg.trackers = !v || !strcmp(v, "all") ? TRACK_ALL : !strcmp(v, "allowlist") ? TRACK_ALLOWLIST : TRACK_OFF;
	s = uci_lookup_section(u, p, "main");
	if (s) {
		struct uci_option *o = uci_lookup_option(u, s, "allow");

		g.cfg.n_allow = 0;
		if (o && o->type == UCI_TYPE_LIST) {
			struct uci_element *e;

			uci_foreach_element(&o->v.list, e)
				if (g.cfg.n_allow < MQ_MAX_LIST && mq_mac_norm(e->name, g.cfg.allow[g.cfg.n_allow]))
					g.cfg.n_allow++;
		}
	}
	g.cfg.health = bool_opt(u, p, "health", "enabled", false);
	g.cfg.weak_rssi = uint_opt(u, p, "health", "weak_rssi", -80, -95, -50);
	g.cfg.recon_limit = uint_opt(u, p, "health", "reconnect_limit", 6, 2, MQ_RECON_RING);
	for (int i = 0; i < EV_N; i++)
		g.cfg.ev[i] = bool_opt(u, p, "events", mq_event_names[i], true);
	for (int i = 0; i < CMD_N; i++)
		g.cfg.cmd[i] = bool_opt(u, p, "commands", mq_cmd_names[i], i != CMD_CLIENT_BLOCK && i != CMD_REBOOT);
	uci_free_context(u);
	load_known_macs();
	return true;
}

/* ---------- status file, read by the /pro/ page (rpcd i29pro getMqtt) ---------- */

static void set_status(const char *st, const char *reason)
{
	if (strcmp(g.status, st))
		g.since = time(NULL);
	snprintf(g.status, sizeof(g.status), "%s", st);
	snprintf(g.reason, sizeof(g.reason), "%s", reason ? reason : "");
}

static void write_status(void)
{
	json_object *o = json_object_new_object(), *arr = json_object_new_array();
	char tmp[256];
	FILE *f;

	json_object_object_add(o, "state", json_object_new_string(g.status));
	json_object_object_add(o, "reason", json_object_new_string(g.reason));
	json_object_object_add(o, "since", json_object_new_int64(g.since));
	json_object_object_add(o, "broker", json_object_new_string(g.host));
	json_object_object_add(o, "port", json_object_new_int(g.port));
	json_object_object_add(o, "client_id", json_object_new_string(g.client_id));
	json_object_object_add(o, "device_id", json_object_new_string(g.cfg.mac[0] ? g.cfg.id : ""));
	json_object_object_add(o, "sent", json_object_new_int64((int64_t)g.sent));
	json_object_object_add(o, "refused", json_object_new_int64((int64_t)g.st.refused));
	json_object_object_add(o, "last_publish", json_object_new_int64(g.last_pub));
	json_object_object_add(o, "queued_events", json_object_new_int(g.n_evq));
	json_object_object_add(o, "version", json_object_new_string(MQ_VERSION));
	{
		int tracked = 0, merged_hint = 0;

		for (int i = 0; i < g.st.n_clients; i++)
			if (g.st.clients[i].announced) {
				tracked++;
				merged_hint += g.st.clients[i].hostname[0] && strcmp(g.st.clients[i].hostname, "-");
			}
		json_object_object_add(o, "trackers", json_object_new_int(tracked));
		if (g.cfg.health) {	/* Wi-Fi health of the devices at home, for the /pro/ page */
			json_object *h = json_object_new_array();
			time_t now = time(NULL);

			for (int i = 0; i < g.st.n_clients; i++) {
				const struct mq_client *cl = &g.st.clients[i];
				json_object *r;

				if (!cl->announced || !cl->home)
					continue;
				r = json_object_new_object();
				json_object_object_add(r, "mac", json_object_new_string(cl->mac));
				if (cl->present && cl->signal < 0)
					json_object_object_add(r, "rssi", json_object_new_int(cl->signal));
				json_object_object_add(r, "reconnects_24h",
						       json_object_new_int(mq_client_reconnects(cl, now)));
				json_object_object_add(r, "problem",
						       json_object_new_int((int)mq_client_problem(&g.cfg, cl, now)));
				json_object_array_add(h, r);
			}
			json_object_object_add(o, "health", h);
		}
		json_object_object_add(o, "named_trackers", json_object_new_int(merged_hint));
	}
	for (int i = 0; i < g.n_recent; i++) {
		int k = (g.recent_head - 1 - i + RECENT_MAX) % RECENT_MAX;
		json_object *r = json_object_new_object();

		json_object_object_add(r, "topic", json_object_new_string(g.recent[k].topic));
		json_object_object_add(r, "size", json_object_new_int((int)g.recent[k].size));
		json_object_object_add(r, "at", json_object_new_int64(g.recent[k].at));
		json_object_array_add(arr, r);
	}
	json_object_object_add(o, "recent", arr);
	snprintf(tmp, sizeof(tmp), "%s.tmp", g.status_file);
	f = fopen(tmp, "w");
	if (f) {
		fputs(json_object_to_json_string_ext(o, JSON_C_TO_STRING_PLAIN | JSON_C_TO_STRING_NOSLASHESCAPE), f);
		fclose(f);
		rename(tmp, g.status_file);
	}
	json_object_put(o);
}

/* ---------- publishing ---------- */

static void mfd_update(void);

static int g_unacked;

static void on_publish(struct mosquitto *m, void *ud, int mid, int rc, const mosquitto_property *props)
{
	(void)m; (void)ud; (void)mid; (void)rc; (void)props;
	if (g_unacked > 0)
		g_unacked--;
}

/*
 * Before leaving: let the broker acknowledge what was sent (removals, "offline"), at most 3 s. The limit is a time, not
 * a number of rounds: libmosquitto wakes itself up once per message published, so a round can take no time at all.
 */
static void flush_out(void)
{
	struct timespec t;
	time_t end;

	clock_gettime(CLOCK_MONOTONIC, &t);
	end = t.tv_sec + 3;
	while ((g_unacked > 0 || mosquitto_want_write(g.mosq)) && t.tv_sec < end) {
		if (mosquitto_loop(g.mosq, 100, 1) != MOSQ_ERR_SUCCESS)
			break;
		clock_gettime(CLOCK_MONOTONIC, &t);
	}
}

static void pub_now(const char *topic, const char *payload, bool retain, unsigned expiry)
{
	mosquitto_property *props = NULL;
	int qos = retain || expiry == MQ_EVENT_EXPIRY ? 1 : 0, rc;

	if (expiry)
		mosquitto_property_add_int32(&props, MQTT_PROP_MESSAGE_EXPIRY_INTERVAL, expiry);
	rc = mosquitto_publish_v5(g.mosq, NULL, topic, (int)strlen(payload), payload, qos, retain, props);
	mosquitto_property_free_all(&props);
	if (rc != MOSQ_ERR_SUCCESS) {
		logm(LOG_WARNING, "publish %s: %s", topic, mosquitto_strerror(rc));
		return;
	}
	g.sent++;
	if (qos)
		g_unacked++;
	g.last_pub = time(NULL);
	snprintf(g.recent[g.recent_head].topic, sizeof(g.recent[0].topic), "%s", topic);
	g.recent[g.recent_head].size = (unsigned)strlen(payload);
	g.recent[g.recent_head].at = g.last_pub;
	g.recent_head = (g.recent_head + 1) % RECENT_MAX;
	if (g.n_recent < RECENT_MAX)
		g.n_recent++;
	logm(LOG_DEBUG, "pub %s%s %s", topic, retain ? " (retained)" : "", payload);
}

static void pub_cb(void *ctx, const char *topic, const char *payload, bool retain, unsigned expiry)
{
	(void)ctx;
	if (g.connected) {
		pub_now(topic, payload, retain, expiry);
		mfd_update();
		return;
	}
	/* Broker away: keep the events (bounded, oldest dropped), drop the rest. Retained client states are sent
	 * again by mq_clients_rediscover() when the link comes back. */
	if (retain || expiry != MQ_EVENT_EXPIRY || !g.cfg.mac[0])	/* no identity yet: no topic to send it to */
		return;
	if (g.n_evq == EVQ_MAX) {
		free(g.evq[0].payload);
		memmove(&g.evq[0], &g.evq[1], sizeof(g.evq[0]) * (EVQ_MAX - 1));
		g.n_evq--;
	}
	snprintf(g.evq[g.n_evq].topic, sizeof(g.evq[0].topic), "%s", topic);
	g.evq[g.n_evq].payload = strdup(payload);
	g.evq[g.n_evq].expiry = expiry;
	if (g.evq[g.n_evq].payload)
		g.n_evq++;
}

/* ---------- data sources ---------- */

static json_object *read_json_file(const char *path)
{
	return json_object_from_file(path);
}

struct call_res { json_object *o; };

static void call_cb(struct ubus_request *req, int type, struct blob_attr *msg)
{
	struct call_res *r = req->priv;
	char *s;

	(void)type;
	if (!msg)
		return;
	s = blobmsg_format_json(msg, true);
	if (s) {
		r->o = json_tokener_parse(s);
		free(s);
	}
}

static json_object *ubus_get(const char *obj, const char *method, struct blob_attr *args, int timeout)
{
	struct call_res r = { NULL };
	uint32_t id;

	if (!g.ubus || ubus_lookup_id(g.ubus, obj, &id))
		return NULL;
	if (ubus_invoke(g.ubus, id, method, args, call_cb, &r, timeout)) {
		if (r.o)
			json_object_put(r.o);
		return NULL;
	}
	return r.o;
}

static void refresh(bool with_ha)
{
	json_object *f, *h = NULL;

	if (g.fixture) {
		char p[512];

		snprintf(p, sizeof(p), "%s/getFast.json", g.fixture);
		f = read_json_file(p);
		if (with_ha) {
			snprintf(p, sizeof(p), "%s/haState.json", g.fixture);
			h = read_json_file(p);
		}
	} else {
		/* ubusd has restarted: libubus only leaves the loop, without a word, and every value would stay as it was */
		if (g.ubus && !g.ubus->sock.registered) {
			logm(LOG_WARNING, "ubus is gone: connecting again");
			ubus_free(g.ubus);
			g.ubus = NULL;
		}
		if (!g.ubus) {
			g.ubus = ubus_connect(NULL);
			if (g.ubus)
				ubus_add_uloop(g.ubus);
		}
		f = ubus_get("i29prod", "getFast", NULL, UBUS_TIMEOUT_MS);
		if (with_ha)
			h = ubus_get("i29pro", "haState", NULL, UBUS_TIMEOUT_MS);
	}
	if (f) {
		if (g.fast)
			json_object_put(g.fast);
		g.fast = f;
	}
	if (h) {
		if (g.ha)
			json_object_put(g.ha);
		g.ha = h;
	}
}

/* ---------- commands ---------- */

static int run_action(const struct mq_action *a, char *err, size_t n)
{
	if (g.fixture) {
		char p[512];
		FILE *f;

		snprintf(p, sizeof(p), "%s/commands.log", g.fixture);
		f = fopen(p, "a");
		if (!f) {
			snprintf(err, n, "log");
			return -1;
		}
		fprintf(f, "%s %s %s %s\n", mq_cmd_names[a->cmd], a->on ? "on" : "off", a->mac[0] ? a->mac : "-",
			a->ifname[0] ? a->ifname : "-");
		fclose(f);
		return 0;
	} else {
		struct blob_buf b = { 0 };
		json_object *r, *ok, *e;
		int ret = -1;

		blob_buf_init(&b, 0);
		blobmsg_add_string(&b, "cmd", mq_cmd_names[a->cmd]);
		blobmsg_add_u8(&b, "on", a->on);
		if (a->mac[0])
			blobmsg_add_string(&b, "mac", a->mac);
		if (a->ifname[0])
			blobmsg_add_string(&b, "ifname", a->ifname);
		blobmsg_add_string(&b, "source", g.client_id);
		r = ubus_get("i29pro", "haCommand", b.head, CMD_TIMEOUT_MS);
		blob_buf_free(&b);
		if (!r) {
			snprintf(err, n, "i29pro unreachable");
			return -1;
		}
		if (json_object_object_get_ex(r, "ok", &ok) && json_object_get_boolean(ok))
			ret = 0;
		else
			snprintf(err, n, "%s", json_object_object_get_ex(r, "error", &e) ? json_object_get_string(e) :
				 "failed");
		json_object_put(r);
		return ret;
	}
}

static void reply(const struct mosquitto_message *msg, const mosquitto_property *props, bool ok, const char *err)
{
	mosquitto_property *out = NULL;
	char *rt = NULL, topic[200];
	void *corr = NULL;
	uint16_t corr_len = 0;
	json_object *o = json_object_new_object();
	const char *s;

	json_object_object_add(o, "ok", json_object_new_boolean(ok));
	if (!ok)
		json_object_object_add(o, "error", json_object_new_string(err));
	s = json_object_to_json_string_ext(o, JSON_C_TO_STRING_PLAIN);
	mosquitto_property_read_string(props, MQTT_PROP_RESPONSE_TOPIC, &rt, false);
	mosquitto_property_read_binary(props, MQTT_PROP_CORRELATION_DATA, &corr, &corr_len, false);
	if (corr)
		mosquitto_property_add_binary(&out, MQTT_PROP_CORRELATION_DATA, corr, corr_len);
	snprintf(topic, sizeof(topic), "%s/result", msg->topic);
	if (rt && !mq_resp_topic_ok(&g.cfg, rt)) {
		/* the sender must not choose freely where the router writes */
		logm(LOG_INFO, "response topic not under %s/%s/resp/: answer on %s", g.cfg.base, g.cfg.id, topic);
		free(rt);
		rt = NULL;
	}
	mosquitto_publish_v5(g.mosq, NULL, rt ? rt : topic, (int)strlen(s), s, 1, false, out);
	mosquitto_property_free_all(&out);
	free(rt);
	free(corr);
	json_object_put(o);
}

static void publish_all(bool state)
{
	refresh(true);
	load_url();
	mq_discovery(&g.cfg, pub_cb, NULL);
	if (g.fast)
		mq_info(&g.cfg, g.fast, pub_cb, NULL);
	mq_clients_rediscover(&g.cfg, &g.st, pub_cb, NULL);
	if (state && g.fast) {
		mq_snapshot(&g.cfg, &g.st, g.fast, g.ha, time(NULL), true, pub_cb, NULL);
		g.last_fast = time(NULL);
	}
}

static time_t mono(void)
{
	struct timespec t;

	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec;
}

static void t_announce_cb(struct uloop_timeout *t)
{
	(void)t;
	if (!g.connected || g.removing)	/* the next connection sends everything */
		return;
	logm(LOG_INFO, "Home Assistant restarted: discovery sent again");
	publish_all(true);
	g.last_announce = mono();
}

/* Any client of the broker can say this, as often as it likes: once a minute is enough, and the last one is never lost. */
static void ha_restarted(void)
{
	time_t wait = g.last_announce ? g.last_announce + ANNOUNCE_MIN_S - mono() : 0;

	if (!g.t_announce.pending)
		uloop_timeout_set(&g.t_announce, wait > 0 ? (int)wait * 1000 : 0);
}

static void on_message(struct mosquitto *m, void *ud, const struct mosquitto_message *msg,
		       const mosquitto_property *props)
{
	char status_topic[64], clients[96], mac[MQ_MAC_LEN], err[96];
	struct mq_action a;
	const char *why;
	size_t n;

	(void)m;
	(void)ud;
	snprintf(status_topic, sizeof(status_topic), "%s/status", g.cfg.disc);
	if (!strcmp(msg->topic, status_topic)) {
		/* a retained one is older than our connection, which has just sent everything */
		if (!g.removing && !msg->retain && msg->payloadlen == 6 && !memcmp(msg->payload, "online", 6))
			ha_restarted();
		return;
	}
	n = (size_t)snprintf(clients, sizeof(clients), "%s/%s/client/", g.cfg.base, g.cfg.id);
	if (!strncmp(msg->topic, clients, n)) {	/* subscribed by remove_start() only */
		if (g.removing && msg->retain && msg->payloadlen && mq_mac_norm(msg->topic + n, mac)) {
			mq_remove_client(&g.cfg, mac, pub_cb, NULL);
			uloop_timeout_set(&g.t_remove, REMOVE_QUIET_MS);
		}
		return;
	}
	if (msg->retain || !msg->payloadlen)	/* a retained command (old or new) never runs */
		return;
	if (mq_command(&g.cfg, &g.st, g.ha, msg->topic, msg->payload ? msg->payload : "", (size_t)msg->payloadlen,
		       time(NULL), &a, &why)) {
		logm(LOG_NOTICE, "command %s refused: %s", msg->topic, why);
		reply(msg, props, false, why);
		return;
	}
	if (run_action(&a, err, sizeof(err))) {
		logm(LOG_WARNING, "command %s failed: %s", msg->topic, err);
		reply(msg, props, false, err);
		return;
	}
	logm(LOG_NOTICE, "command %s done", msg->topic);
	reply(msg, props, true, NULL);
	if (!g.removing)
		uloop_timeout_set(&g.t_soon, 1500);	/* show the new state quickly */
}

/* ---------- MQTT link ---------- */

static void on_subscribe(struct mosquitto *m, void *ud, int mid, int n, const int *qos, const mosquitto_property *props)
{
	(void)m; (void)ud; (void)n; (void)qos; (void)props;
	if (g.removing && mid == g.remove_mid)
		uloop_timeout_set(&g.t_remove, REMOVE_QUIET_MS);
}

static void mfd_cb(struct uloop_fd *fd, unsigned int events)
{
	(void)fd;
	if (events & ULOOP_READ)
		mosquitto_loop_read(g.mosq, 10);
	if (events & ULOOP_WRITE)
		mosquitto_loop_write(g.mosq, 10);
	mfd_update();
}

static void mfd_update(void)
{
	int s = g.mosq ? mosquitto_socket(g.mosq) : -1;

	if (s < 0) {
		if (g.mfd.registered)
			uloop_fd_delete(&g.mfd);
		return;
	}
	if (g.mfd.registered && g.mfd.fd != s)
		uloop_fd_delete(&g.mfd);
	g.mfd.fd = s;
	g.mfd.cb = mfd_cb;
	uloop_fd_add(&g.mfd, ULOOP_READ | (mosquitto_want_write(g.mosq) ? ULOOP_WRITE : 0));
}

static void on_connect(struct mosquitto *m, void *ud, int rc, int flags, const mosquitto_property *props)
{
	char t[160];

	(void)ud;
	(void)flags;
	(void)props;
	if (g.test_mode) {
		set_status(rc ? "refused" : "connected", rc ? mosquitto_reason_string(rc) : NULL);
		uloop_end();
		return;
	}
	if (rc) {
		set_status("refused", mosquitto_reason_string(rc));
		logm(LOG_WARNING, "broker refused the connection: %s", mosquitto_reason_string(rc));
		return;
	}
	g.connected = true;
	g.connected_at = mono();
	g_unacked = 0;
	set_status("connected", NULL);
	logm(LOG_INFO, "connected to %s:%d as %s", g.host, g.port, g.client_id);
	snprintf(t, sizeof(t), "%s/%s/availability", g.cfg.base, g.cfg.id);
	pub_now(t, "online", true, 0);
	snprintf(t, sizeof(t), "%s/%s/cmd/#", g.cfg.base, g.cfg.id);
	/* Retain-as-published: a retained command keeps its flag, so it can be refused (below, on_message) */
	mosquitto_subscribe_v5(m, NULL, t, 1, MQTT_SUB_OPT_NO_LOCAL | MQTT_SUB_OPT_RETAIN_AS_PUBLISHED, NULL);
	snprintf(t, sizeof(t), "%s/status", g.cfg.disc);
	mosquitto_subscribe_v5(m, NULL, t, 1, 0, NULL);
	publish_all(true);
	if (!g.first_connect_done) {
		char cause[64] = "";

		read_file_line(g.fixture ? "/dev/null" : "/tmp/i29_reset_cause", cause, sizeof(cause));
		mq_started(&g.cfg, cause, pub_cb, NULL);
		g.first_connect_done = true;
	}
	for (int i = 0; i < g.n_evq; i++) {
		pub_now(g.evq[i].topic, g.evq[i].payload, false, g.evq[i].expiry);
		free(g.evq[i].payload);
	}
	g.n_evq = 0;
	write_status();
}

static void schedule_reconnect(void)
{
	g.backoff = g.backoff ? (g.backoff * 2 > BACKOFF_MAX ? BACKOFF_MAX : g.backoff * 2) : 2;
	uloop_timeout_set(&g.t_reconn, g.backoff * 1000);
}

static void on_disconnect(struct mosquitto *m, void *ud, int rc, const mosquitto_property *props)
{
	(void)m;
	(void)ud;
	(void)props;
	/* A broker that lets us in and drops us each time gets the longer waits too, not all our topics every 2 s */
	if (g.connected && mono() - g.connected_at >= STABLE_S)
		g.backoff = 0;
	g.connected = false;
	if (strcmp(g.status, "refused"))
		set_status("connecting", rc ? mosquitto_reason_string(rc) : "closed");
	logm(LOG_WARNING, "broker link lost (%s)", mosquitto_reason_string(rc));
	if (g.mfd.registered)
		uloop_fd_delete(&g.mfd);
	write_status();
	schedule_reconnect();
}

/* The MQTT client, once the identity is known: its id, its topics and its Will all carry it. */
static bool link_new(void)
{
	char t[160];

	g.mosq = mosquitto_new(g.client_id, true, NULL);
	if (!g.mosq) {
		logm(LOG_ERR, "mosquitto_new: %s", strerror(errno));
		return false;
	}
	mosquitto_int_option(g.mosq, MOSQ_OPT_PROTOCOL_VERSION, MQTT_PROTOCOL_V5);
	if (g.user[0])
		mosquitto_username_pw_set(g.mosq, g.user, g.pass[0] ? g.pass : NULL);
	snprintf(t, sizeof(t), "%s/%s/availability", g.cfg.base, g.cfg.id);
	mosquitto_will_set_v5(g.mosq, t, 7, "offline", 1, true, NULL);
	mosquitto_connect_v5_callback_set(g.mosq, on_connect);
	mosquitto_disconnect_v5_callback_set(g.mosq, on_disconnect);
	mosquitto_message_v5_callback_set(g.mosq, on_message);
	mosquitto_publish_v5_callback_set(g.mosq, on_publish);
	mosquitto_subscribe_v5_callback_set(g.mosq, on_subscribe);
	return true;
}

/* mosquitto_connect_bind_v5() waits as long as the kernel does: two minutes for a machine that is off, and uloop, ubus and
 * the page wait with it. A signal ends connect() after 3 s, and after 1 s more for each other address of the name. */
static volatile sig_atomic_t late;

static void on_late(int sig)
{
	(void)sig;
	late = 1;
}

static int connect_soon(const mosquitto_property *props)
{
	struct sigaction sa = { .sa_handler = on_late }, old;	/* no SA_RESTART: connect() returns */
	struct itimerval on = { { 1, 0 }, { 3, 0 } }, off = { { 0, 0 }, { 0, 0 } };
	int rc;

	late = 0;
	sigaction(SIGALRM, &sa, &old);
	setitimer(ITIMER_REAL, &on, NULL);
	rc = mosquitto_connect_bind_v5(g.mosq, g.host, g.port, 60, NULL, props);
	setitimer(ITIMER_REAL, &off, NULL);
	sigaction(SIGALRM, &old, NULL);
	if (rc == MOSQ_ERR_ERRNO && late)
		errno = ETIMEDOUT;	/* and not "Interrupted system call" */
	return rc;
}

static void do_connect(void)
{
	mosquitto_property *props = NULL;
	int rc;

	if (!g.mosq) {
		if (!load_identity()) {
			if (strcmp(g.reason, WAIT_LAN))
				logm(LOG_INFO, "%s", WAIT_LAN);
			set_status("connecting", WAIT_LAN);
			write_status();
			uloop_timeout_set(&g.t_reconn, 1000);
			return;
		}
		if (!link_new()) {
			schedule_reconnect();
			return;
		}
	}
	set_status(strcmp(g.status, "refused") ? "connecting" : "refused", g.reason);
	mosquitto_property_add_int32(&props, MQTT_PROP_SESSION_EXPIRY_INTERVAL, 0);
	rc = connect_soon(props);
	mosquitto_property_free_all(&props);
	if (rc != MOSQ_ERR_SUCCESS) {
		set_status("connecting", mosquitto_strerror(rc));
		logm(LOG_WARNING, "cannot reach %s:%d: %s", g.host, g.port, mosquitto_strerror(rc));
		write_status();
		schedule_reconnect();
		return;
	}
	mfd_update();
}

static void t_reconn_cb(struct uloop_timeout *t)
{
	(void)t;
	if (!g.connected)
		do_connect();
}

/*
 * "Remove from Home Assistant" in /pro/: empty retained payloads for everything announced, then stop. An earlier run of
 * the daemon may have announced clients that this one never saw. The router's login cannot read homeassistant/ (ACL of
 * the specification), but it can read its own topics: every announced client has a retained state there.
 */
static void remove_start(void)
{
	char t[160];

	if (!g.connected) {
		logm(LOG_WARNING, "not connected to the broker: nothing removed from Home Assistant");
		uloop_end();
		return;
	}
	g.removing = true;
	uloop_timeout_cancel(&g.t_poll);	/* nothing new may be announced from here on */
	uloop_timeout_cancel(&g.t_soon);
	uloop_timeout_cancel(&g.t_announce);
	snprintf(t, sizeof(t), "%s/%s/client/+", g.cfg.base, g.cfg.id);
	mosquitto_subscribe_v5(g.mosq, &g.remove_mid, t, 1, MQTT_SUB_OPT_NO_LOCAL, NULL);
	mfd_update();
	uloop_timeout_set(&g.t_remove, REMOVE_ACK_MS);
}

static void t_remove_cb(struct uloop_timeout *t)
{
	(void)t;
	if (g.connected) {
		mq_remove_all(&g.cfg, &g.st, pub_cb, NULL);
		logm(LOG_NOTICE, "removed from Home Assistant");
	} else {
		logm(LOG_WARNING, "broker link lost: not everything was removed from Home Assistant");
	}
	uloop_end();
}

static void t_misc_cb(struct uloop_timeout *t)
{
	if (g.sig_republish) {
		g.sig_republish = 0;
		if (g.connected && !g.removing)
			publish_all(true);
	}
	if (g.sig_remove) {
		g.sig_remove = 0;
		if (!g.removing)
			remove_start();
	}
	if (g.mosq && mosquitto_socket(g.mosq) >= 0) {
		int rc = mosquitto_loop_misc(g.mosq);

		if (rc == MOSQ_ERR_NO_CONN && g.connected)
			on_disconnect(g.mosq, NULL, rc, NULL);
		else if (mosquitto_want_write(g.mosq))
			mosquitto_loop_write(g.mosq, 10);
		mfd_update();
	}
	uloop_timeout_set(t, 1000);
}

static void tick(bool force_state)
{
	time_t now = time(NULL);
	bool with_state = force_state || now - g.last_fast >= g.cfg.interval_fast;

	refresh(with_state);
	if (g.fast)
		mq_snapshot(&g.cfg, &g.st, g.fast, g.ha, now, with_state, pub_cb, NULL);
	if (with_state)
		g.last_fast = now;
	if (g.fast && now - g.last_slow >= g.cfg.interval_slow) {
		mq_info(&g.cfg, g.fast, pub_cb, NULL);
		g.last_slow = now;
	}
	write_status();
}

static void t_poll_cb(struct uloop_timeout *t)
{
	tick(false);
	uloop_timeout_set(t, POLL_MS);
}

static void t_soon_cb(struct uloop_timeout *t)
{
	(void)t;
	tick(true);
}

static void on_signal(int sig)
{
	if (sig == SIGUSR1)
		g.sig_remove = 1;
	else if (sig == SIGUSR2)
		g.sig_republish = 1;
	else
		uloop_end();
}

static void t_test_cb(struct uloop_timeout *t)
{
	(void)t;
	set_status("timeout", "no answer from the broker in 5 s");
	uloop_end();
}

static void on_alarm(int sig)
{
	static const char msg[] = "{\"ok\":false,\"error\":\"no answer from the broker in 8 s\"}\n";

	(void)sig;
	(void)!write(1, msg, sizeof(msg) - 1);
	_exit(0);
}

/* -T: one connection with the saved settings, or those of the environment (the /pro/ form), then one JSON line */
static int test_broker(void)
{
	struct uloop_timeout tt = { .cb = t_test_cb };
	const char *v;
	struct timespec a, b;
	json_object *o;
	int rc;

	if ((v = getenv("I29_MQTT_HOST")) && *v)
		snprintf(g.host, sizeof(g.host), "%s", v);
	if ((v = getenv("I29_MQTT_PORT")) && *v)
		g.port = atoi(v);
	if ((v = getenv("I29_MQTT_USER")))
		snprintf(g.user, sizeof(g.user), "%s", v);
	if ((v = getenv("I29_MQTT_PASS_FILE")) && *v)
		read_file_line(v, g.pass, sizeof(g.pass));
	if (!g.client_id[0])
		snprintf(g.client_id, sizeof(g.client_id), "i29");
	snprintf(g.client_id + strlen(g.client_id), sizeof(g.client_id) - strlen(g.client_id), "-test");
	/* The TCP connect blocks: a host that drops packets must not hold the /pro/ page for minutes */
	signal(SIGALRM, on_alarm);
	alarm(8);
	mosquitto_lib_init();
	g.mosq = mosquitto_new(g.client_id, true, NULL);
	mosquitto_int_option(g.mosq, MOSQ_OPT_PROTOCOL_VERSION, MQTT_PROTOCOL_V5);
	if (g.user[0])
		mosquitto_username_pw_set(g.mosq, g.user, g.pass[0] ? g.pass : NULL);
	mosquitto_connect_v5_callback_set(g.mosq, on_connect);
	uloop_init();
	g.t_misc.cb = t_misc_cb;
	clock_gettime(CLOCK_MONOTONIC, &a);
	set_status("timeout", "cannot reach the broker");
	rc = mosquitto_connect_bind_v5(g.mosq, g.host, g.port, 10, NULL, NULL);
	if (rc == MOSQ_ERR_SUCCESS) {
		mfd_update();
		uloop_timeout_set(&tt, 5000);
		uloop_timeout_set(&g.t_misc, 1000);
		uloop_run();
	} else {
		set_status("unreachable", mosquitto_strerror(rc));
	}
	clock_gettime(CLOCK_MONOTONIC, &b);
	o = json_object_new_object();
	json_object_object_add(o, "ok", json_object_new_boolean(!strcmp(g.status, "connected")));
	if (strcmp(g.status, "connected"))
		json_object_object_add(o, "error", json_object_new_string(g.reason));
	else
		json_object_object_add(o, "ms", json_object_new_int((int)((b.tv_sec - a.tv_sec) * 1000 +
								      (b.tv_nsec - a.tv_nsec) / 1000000)));
	puts(json_object_to_json_string_ext(o, JSON_C_TO_STRING_PLAIN));
	json_object_put(o);
	if (g.connected || !strcmp(g.status, "connected"))
		mosquitto_disconnect(g.mosq);
	mosquitto_destroy(g.mosq);
	mosquitto_lib_cleanup();
	return 0;
}

int main(int argc, char **argv)
{
	char t[160];
	int opt;

	g.status_file = "/tmp/i29-mqttd.status";
	g.netdir = "/sys/class/net";
	while ((opt = getopt(argc, argv, "C:f:n:s:vT")) != -1) {
		switch (opt) {
		case 'C': g.confdir = optarg; break;
		case 'f': g.fixture = optarg; break;
		case 'n': g.netdir = optarg; break;
		case 's': g.status_file = optarg; break;
		case 'v': g.verbose = true; break;
		case 'T': g.test_mode = true; break;
		default:
			fprintf(stderr, "usage: %s [-C uci_confdir] [-f fixture_dir] [-n net_dir] [-s status_file] [-v] [-T]\n",
				argv[0]);
			return 2;
		}
	}
	openlog("i29-mqttd", LOG_PID, LOG_DAEMON);
	mq_state_init(&g.st);
	set_status("off", NULL);
	if (!load_config() && !g.test_mode) {
		logm(LOG_ERR, "no /etc/config/i29mqtt");
		write_status();
		return 1;
	}
	if (g.test_mode)
		return test_broker();
	if (!g.enabled || !g.host[0]) {
		set_status("off", g.host[0] ? "disabled" : "no broker");
		write_status();
		logm(LOG_INFO, "off (%s)", g.reason);
		return 0;
	}

	signal(SIGPIPE, SIG_IGN);
	mosquitto_lib_init();
	uloop_init();
	signal(SIGTERM, on_signal);
	signal(SIGINT, on_signal);
	signal(SIGUSR1, on_signal);
	signal(SIGUSR2, on_signal);
	g.t_poll.cb = t_poll_cb;
	g.t_misc.cb = t_misc_cb;
	g.t_reconn.cb = t_reconn_cb;
	g.t_soon.cb = t_soon_cb;
	g.t_remove.cb = t_remove_cb;
	g.t_announce.cb = t_announce_cb;
	refresh(true);
	if (g.fast)	/* prime the diffs: no flood of "client_join" for everyone already there */
		mq_snapshot(&g.cfg, &g.st, g.fast, g.ha, time(NULL), false, pub_cb, NULL);
	do_connect();
	uloop_timeout_set(&g.t_poll, POLL_MS);
	uloop_timeout_set(&g.t_misc, 1000);
	uloop_run();

	if (g.connected) {
		snprintf(t, sizeof(t), "%s/%s/availability", g.cfg.base, g.cfg.id);
		pub_now(t, "offline", true, 0);
		flush_out();
		mosquitto_disconnect_v5(g.mosq, MQTT_RC_NORMAL_DISCONNECTION, NULL);
	}
	set_status("off", "stopped");
	write_status();
	if (g.mosq)
		mosquitto_destroy(g.mosq);
	mosquitto_lib_cleanup();
	if (g.ubus)
		ubus_free(g.ubus);
	uloop_done();
	return 0;
}
