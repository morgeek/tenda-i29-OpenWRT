/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * The Wi-Fi story of each device (F3): when it came, when it left and why, and seven days in figures. In memory only.
 *
 * Why it left is in the log of hostapd. Its ubus object gives the events too, but usteer makes it wait for the answer of every
 * subscriber, at each probe request: a busy i29prod would then hold the radio up. The log is read once, when a device is gone.
 */
#define STORY_DEVICES	64
#define STORY_EVENTS	20
#define STORY_DAYS	7
#define STORY_BACK_SEC	25	/* gone for two readings at most: it changed band, or lost the link for a moment */

enum story_what { STORY_JOIN, STORY_MOVE, STORY_DROP, STORY_GONE };
enum story_why { WHY_UNKNOWN, WHY_LEFT, WHY_SILENT, WHY_SENT_AWAY, WHY_WIFI_OFF };
static const char *const story_whats[] = { "join", "move", "drop", "gone" };
static const char *const story_whys[] = { "", "left", "silent", "sent_away", "wifi_off" };

struct story_event {
	uint32_t ts;
	uint8_t what, why;
	bool on5;
	int8_t signal;
};

struct story_day {
	uint32_t day;		/* 20270101 */
	uint32_t sec, sec5;	/* connected, and on 5 GHz */
	int32_t sum;		/* of the signals */
	uint32_t n;
	int8_t weakest;
	uint16_t joins, drops;
};

struct story {
	char mac[20], dev[16];
	time_t seen;		/* mono_sec() */
	uint32_t connected_sec;
	bool here, on5, asked;	/* asked: the log is to be read for its last event */
	int8_t signal;
	uint8_t n, head;
	struct story_event ev[STORY_EVENTS];
	struct story_day days[STORY_DAYS];	/* today first */
};

static struct story stories[STORY_DEVICES];
static int n_stories;

static struct story_event *story_last(struct story *s)
{
	return s->n ? &s->ev[(s->head + STORY_EVENTS - 1) % STORY_EVENTS] : NULL;
}

static void story_add(struct story *s, enum story_what what, time_t wall)
{
	struct story_event *e = &s->ev[s->head];

	s->head = (s->head + 1) % STORY_EVENTS;
	if (s->n < STORY_EVENTS)
		s->n++;
	*e = (struct story_event){ .ts = (uint32_t)wall, .what = what, .on5 = s->on5, .signal = s->signal };
}

static struct story *story_find(const char *mac)
{
	for (int i = 0; i < n_stories; i++)
		if (strcmp(stories[i].mac, mac) == 0)
			return &stories[i];
	return NULL;
}

/* A new device takes the place of the one that has been away the longest */
static struct story *story_new(const char *mac)
{
	struct story *s = NULL;

	if (n_stories < STORY_DEVICES) {
		s = &stories[n_stories++];
	} else {
		for (int i = 0; i < STORY_DEVICES; i++)
			if (!stories[i].here && (!s || stories[i].seen < s->seen))
				s = &stories[i];
		if (!s)
			return NULL;
	}
	memset(s, 0, sizeof(*s));
	str_copy(s->mac, sizeof(s->mac), mac);
	return s;
}

static struct story_day *story_today(struct story *s, time_t wall)
{
	struct tm tm;
	uint32_t day;

	localtime_r(&wall, &tm);
	day = (uint32_t)(tm.tm_year + 1900) * 10000U + (uint32_t)(tm.tm_mon + 1) * 100U + (uint32_t)tm.tm_mday;
	if (s->days[0].day != day) {
		/* The day after, or a clock that was set back: the days stay in the order in which they were lived */
		memmove(&s->days[1], &s->days[0], sizeof(s->days) - sizeof(s->days[0]));
		s->days[0] = (struct story_day){ .day = day };
	}
	return &s->days[0];
}

/*
 * What the log says of the last time this device went. back: it has come back since, the line before its last arrival counts.
 * "deauthenticated due to inactivity" comes 30 s after a device that said goodbye: it is no reason when there is one already.
 */
static enum story_why story_why_from_log(const char *log, const char *mac, const char *dev, bool back)
{
	enum story_why now = WHY_UNKNOWN, before = WHY_UNKNOWN;
	char off[40];

	snprintf(off, sizeof(off), " %s: AP-DISABLED", dev);
	while (*log) {
		const char *nl = strchr(log, '\n'), *p;
		char line[256];

		snprintf(line, sizeof(line), "%.*s", (int)(nl ? nl - log : (ptrdiff_t)strlen(log)), log);
		log = nl ? nl + 1 : log + strlen(log);
		if (dev[0] && strstr(line, off) && now == WHY_UNKNOWN)
			now = WHY_WIFI_OFF;
		if (!strstr(line, mac))
			continue;
		if (strstr(line, "AP-STA-CONNECTED")) {
			before = now;
			now = WHY_UNKNOWN;
		} else if ((p = strstr(line, "IEEE 802.11: disassociated")) || (p = strstr(line, "IEEE 802.11: deauthenticated"))) {
			if (strstr(p, "due to inactivity")) {
				if (now == WHY_UNKNOWN)
					now = WHY_SILENT;
			} else if (strstr(p, "due to")) {
				now = WHY_SENT_AWAY;
			} else {
				now = WHY_LEFT;
			}
		}
	}
	return back ? before : now;
}

/* A device that says goodbye, or that the i29 sends away, has not lost its link */
static bool story_is_drop(const struct story_event *e)
{
	return e->why != WHY_LEFT && e->why != WHY_SENT_AWAY;
}

static void story_read_log(time_t wall, bool dated)
{
	static char buf[CMD_BUF_SZ];
	bool any = false;

	for (int i = 0; i < n_stories; i++)
		any |= stories[i].asked;
	if (!any)
		return;
	if (exec_cmd_buf_timeout("logread -l 200 -e hostapd 2>/dev/null", buf, sizeof(buf), 1500) < 0)
		buf[0] = '\0';
	for (int i = 0; i < n_stories; i++) {
		struct story *s = &stories[i];
		struct story_event *e = story_last(s);

		if (!s->asked)
			continue;
		s->asked = false;
		if (!e)
			continue;
		e->why = story_why_from_log(buf, s->mac, s->dev, e->what == STORY_DROP);
		if (dated && story_is_drop(e))
			story_today(s, wall)->drops++;
	}
}

/* After each reading of the devices: who is there, since when, how strong */
static void story_tick(time_t wall, time_t mono)
{
	static time_t last;
	static bool primed;
	uint32_t dt = last && mono > last ? (uint32_t)(mono - last) : 0;
	bool dated = wall > 1700000000;		/* no day before the time is known */

	if (dt > 120)
		dt = 120;
	last = mono;
	for (int i = 0; i < g.n_stations; i++) {
		const struct station_info *st = &g.stations[i];
		struct story *s = story_find(st->mac);
		struct story_event *e;
		struct story_day *d;
		bool on5 = st->band[0] == '5';

		if (!s && !(s = story_new(st->mac)))
			continue;
		if (s->seen == mono && s->here)		/* on both bands for a moment */
			continue;
		e = story_last(s);
		d = dated ? story_today(s, wall) : NULL;
		s->signal = (int8_t)(st->has_signal ? st->signal : 0);
		if (!s->here && primed) {
			bool moved = s->on5 != on5;

			s->on5 = on5;
			if (e && e->what == STORY_GONE && mono - s->seen <= STORY_BACK_SEC) {
				/* It was between two places when it was not in the list */
				e->what = moved ? STORY_MOVE : STORY_DROP;
				e->on5 = on5;
				e->signal = s->signal;
				if (moved) {
					if (d && d->drops && story_is_drop(e))
						d->drops--;
					e->why = WHY_UNKNOWN;
				}
			} else {
				story_add(s, STORY_JOIN, wall);
				if (d)
					d->joins++;
			}
		} else if (s->here && s->on5 != on5) {
			s->on5 = on5;
			story_add(s, STORY_MOVE, wall);
		} else if (s->here && st->connected_sec < s->connected_sec) {
			story_add(s, STORY_DROP, wall);
			s->asked = true;
		}
		s->on5 = on5;
		s->here = true;
		s->seen = mono;
		s->connected_sec = st->connected_sec;
		for (int r = 0; r < g.n_radios; r++)
			if (strcmp(g.radios[r].ifname, st->ifname) == 0)
				str_copy(s->dev, sizeof(s->dev), g.radios[r].dev);
		if (d) {
			d->sec += dt;
			d->sec5 += on5 ? dt : 0;
			if (st->has_signal) {
				d->sum += st->signal;
				d->n++;
				if (st->signal < d->weakest)
					d->weakest = (int8_t)st->signal;
			}
		}
	}
	for (int i = 0; i < n_stories; i++) {
		struct story *s = &stories[i];

		if (!s->here || s->seen == mono)
			continue;
		s->here = false;
		s->connected_sec = 0;
		story_add(s, STORY_GONE, wall);
		s->asked = true;
	}
	primed = true;
	story_read_log(wall, dated);
}

static void story_put_event(const struct story_event *e)
{
	blobmsg_add_u32(&b, "ts", e->ts);
	blobmsg_add_string(&b, "what", story_whats[e->what]);
	blobmsg_add_string(&b, "why", story_whys[e->why]);
	blobmsg_add_string(&b, "band", e->on5 ? "5 GHz" : "2.4 GHz");
	if (e->signal)
		blobmsg_add_u32(&b, "signal", (uint32_t)(int32_t)e->signal);
}

/* In getFast: the links lost in the last ten minutes, for i29-mqttd */
static void story_put_drops(time_t wall)
{
	void *arr = blobmsg_open_array(&b, "drops");

	for (int i = 0; i < n_stories; i++) {
		const struct story_event *e = story_last(&stories[i]);
		void *t;

		if (!e || e->what < STORY_DROP || wall < (time_t)e->ts || wall - (time_t)e->ts > 600)
			continue;
		t = blobmsg_open_table(&b, NULL);
		blobmsg_add_string(&b, "mac", stories[i].mac);
		story_put_event(e);
		blobmsg_close_table(&b, t);
	}
	blobmsg_close_array(&b, arr);
}

enum { STORY_MAC, __STORY_MAX };
static const struct blobmsg_policy story_policy[__STORY_MAX] = {
	[STORY_MAC] = { .name = "mac", .type = BLOBMSG_TYPE_STRING },
};

static int handle_get_story(struct ubus_context *ctx, struct ubus_object *obj, struct ubus_request_data *req,
			    const char *method, struct blob_attr *msg)
{
	struct blob_attr *tb[__STORY_MAX] = {0};
	const struct story *s = NULL;
	char mac[20] = "";
	void *arr;

	(void)obj;
	(void)method;
	if (msg) {
		blobmsg_parse(story_policy, __STORY_MAX, tb, blobmsg_data(msg), (int)blobmsg_data_len(msg));
		if (tb[STORY_MAC])
			str_lower_mac(mac, sizeof(mac), blobmsg_get_string(tb[STORY_MAC]));
	}
	s = story_find(mac);
	blob_buf_init(&b, 0);
	blobmsg_add_string(&b, "mac", mac);
	blobmsg_add_u8(&b, "known", s != NULL);
	arr = blobmsg_open_array(&b, "events");		/* the newest first */
	for (int i = 1; s && i <= s->n; i++) {
		void *t = blobmsg_open_table(&b, NULL);

		story_put_event(&s->ev[(s->head + STORY_EVENTS - i) % STORY_EVENTS]);
		blobmsg_close_table(&b, t);
	}
	blobmsg_close_array(&b, arr);
	arr = blobmsg_open_array(&b, "days");		/* today first */
	for (int i = 0; s && i < STORY_DAYS && s->days[i].day; i++) {
		const struct story_day *d = &s->days[i];
		void *t = blobmsg_open_table(&b, NULL);

		blobmsg_add_u32(&b, "day", d->day);
		blobmsg_add_u32(&b, "sec", d->sec);
		blobmsg_add_u32(&b, "sec_5g", d->sec5);
		blobmsg_add_u32(&b, "joins", d->joins);
		blobmsg_add_u32(&b, "drops", d->drops);
		if (d->n) {
			blobmsg_add_u32(&b, "signal_avg", (uint32_t)(d->sum / (int32_t)d->n));
			blobmsg_add_u32(&b, "signal_min", (uint32_t)(int32_t)d->weakest);
		}
		blobmsg_close_table(&b, t);
	}
	blobmsg_close_array(&b, arr);
	ubus_send_reply(ctx, req, b.head);
	return 0;
}
