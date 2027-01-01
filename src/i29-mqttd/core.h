/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * i29-mqttd core: turns snapshots of the i29 (i29prod getFast, i29pro haState) into MQTT messages for Home Assistant,
 * and MQTT commands into actions. No I/O here: everything goes through the publish callback, so the unit tests can
 * check every payload without a broker or a bus. Specification: docs/reference/MQTT_HOME_ASSISTANT_SPEC.md.
 */
#ifndef I29_MQTTD_CORE_H
#define I29_MQTTD_CORE_H

#include <stdbool.h>
#include <stddef.h>
#include <time.h>
#include <json-c/json.h>

#define MQ_VERSION "1.0.0"
#define MQ_MAX_CLIENTS 128
#define MQ_MAX_LIST 64
#define MQ_MAC_LEN 18
#define MQ_EVENT_EXPIRY 300	/* seconds; events are the only messages with this expiry */
#define MQ_RECON_RING 16	/* reconnections remembered per client (24 h window) */

enum mq_event {
	EV_CLIENT_JOIN, EV_CLIENT_LEAVE, EV_UNKNOWN_CLIENT, EV_LINK_DOWN, EV_LINK_UP, EV_THERMAL, EV_REBOOT,
	EV_GATEWAY_FLAP, EV_N
};
enum mq_cmd {
	CMD_LED, CMD_GUEST_WIFI, CMD_RADIO_24, CMD_RADIO_5, CMD_CLIENT_DISCONNECT, CMD_CLIENT_BLOCK, CMD_CONFIG_BACKUP,
	CMD_REBOOT, CMD_N
};
enum mq_trackers { TRACK_OFF, TRACK_ALL, TRACK_ALLOWLIST };

extern const char *const mq_event_names[EV_N];
extern const char *const mq_cmd_names[CMD_N];

struct mq_cfg {
	char base[32];		/* "i29" */
	char disc[32];		/* "homeassistant" */
	char id[32];		/* "i29_<lan mac without colons>" */
	char mac[MQ_MAC_LEN];	/* LAN MAC, lower case with colons */
	char name[64];		/* device name in Home Assistant */
	char fw[48];		/* image version */
	char url[96];		/* configuration_url, "" for none */
	int interval_fast, interval_slow, consider_home;
	enum mq_trackers trackers;
	char allow[MQ_MAX_LIST][MQ_MAC_LEN];
	int n_allow;
	char known[MQ_MAX_CLIENTS][MQ_MAC_LEN];	/* /etc/i29pro_known_macs, for unknown_client */
	int n_known;
	bool ev[EV_N];
	bool cmd[CMD_N];
	/* Wi-Fi health per device (section "health", off by default) */
	bool health;
	int weak_rssi;		/* dBm: below it for 3 readings in a row = weak signal */
	int recon_limit;	/* reconnections in 24 h that make a problem (<= MQ_RECON_RING) */
};

struct mq_client {
	char mac[MQ_MAC_LEN];
	char ifname[16], ssid[33], band[12], hostname[64], ip[46];
	int signal;
	time_t first_seen, last_seen;
	bool home;		/* state last published */
	bool announced;		/* discovery published */
	bool present;		/* in the latest snapshot */
	bool prev_present;	/* in the one before */
	/* Wi-Fi health */
	unsigned conn_sec;		/* "connected time" of the last snapshot, 0 when unknown */
	unsigned char weak_run;		/* readings in a row below weak_rssi */
	bool weak;
	unsigned char n_recon, recon_head;
	time_t recon[MQ_RECON_RING];	/* times of the last reconnections */
	int h_rssi, h_recon;		/* last health message: rssi, reconnections, problem, time */
	unsigned char h_problem;
	time_t h_at;
	/* The last lost link that i29prod told of (F3): when, and why ("silent", "left"...; "" = not known) */
	time_t drop_at;
	char drop_why[12];
	bool drop_new;
};

struct mq_port {
	bool known, up;
	unsigned flaps;
	unsigned long long rx, tx;
	time_t at;
	double rx_bps, tx_bps;
};

struct mq_state {
	bool primed;		/* a first snapshot was seen: diffs make sense */
	struct mq_client clients[MQ_MAX_CLIENTS];
	int n_clients;
	struct mq_port port[2];	/* LAN0, LAN1 */
	int n_problems;		/* Wi-Fi health: clients at home with a problem */
	bool thermal_limit;
	bool gw_ok, gw_known;
	time_t last_cmd, last_reboot_cmd;
	unsigned long sent, refused;
};

/* topic, payload ("" deletes a retained message), retain, message expiry in seconds (0 = none) */
typedef void (*mq_pub_fn)(void *ctx, const char *topic, const char *payload, bool retain, unsigned expiry);

/* An action asked by Home Assistant, after every check. */
struct mq_action {
	enum mq_cmd cmd;
	bool on;		/* switches */
	char mac[MQ_MAC_LEN];	/* client commands */
	char ifname[16];
};

void mq_cfg_defaults(struct mq_cfg *c);
void mq_state_init(struct mq_state *s);
bool mq_mac_norm(const char *in, char out[MQ_MAC_LEN]);
void mq_mac_compact(const char *mac, char out[13]);

/* Router device discovery: all entities of the router in one retained payload. */
void mq_discovery(const struct mq_cfg *c, mq_pub_fn pub, void *ctx);
/* Empty retained payloads: Home Assistant deletes the entities. */
void mq_remove_all(const struct mq_cfg *c, const struct mq_state *s, mq_pub_fn pub, void *ctx);
/* The same for one client, whether this process announced it or not. */
void mq_remove_client(const struct mq_cfg *c, const char *mac, mq_pub_fn pub, void *ctx);
/* Slow facts (retained). */
void mq_info(const struct mq_cfg *c, json_object *fast, mq_pub_fn pub, void *ctx);
/* Feed a getFast snapshot (and haState, may be NULL); publishes events and client changes, and the state when
 * with_state is true. */
void mq_snapshot(const struct mq_cfg *c, struct mq_state *s, json_object *fast, json_object *ha, time_t now,
		 bool with_state, mq_pub_fn pub, void *ctx);
/* Publish the "reboot" event once, at start. */
void mq_started(const struct mq_cfg *c, const char *cause, mq_pub_fn pub, void *ctx);
/* Republish the discovery of every known client (after Home Assistant restarts). */
void mq_clients_rediscover(const struct mq_cfg *c, struct mq_state *s, mq_pub_fn pub, void *ctx);

/* Wi-Fi health of a client: reconnections in the last 24 h, and problem bits (1 weak signal, 2 reconnections). */
int mq_client_reconnects(const struct mq_client *cl, time_t now);
unsigned mq_client_problem(const struct mq_cfg *c, const struct mq_client *cl, time_t now);

/*
 * A message arrived on <base>/<id>/cmd/...: check it. Returns 0 and fills *a when it must run, or a negative
 * value with *err set to a short reason ("disabled", "rate", "payload", "unknown", "last radio", "client").
 */
int mq_command(const struct mq_cfg *c, struct mq_state *s, json_object *ha, const char *topic, const char *payload,
	       size_t len, time_t now, struct mq_action *a, const char **err);

/* The response topic that came with a command (MQTT 5): is it one that the router answers on, <base>/<id>/resp/...? */
bool mq_resp_topic_ok(const struct mq_cfg *c, const char *topic);

#endif
