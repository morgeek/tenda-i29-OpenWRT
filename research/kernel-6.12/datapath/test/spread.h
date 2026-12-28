/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Part of grx500_datapath.c: received frames shared between processors (rx_spread).
 *
 * TCP and UDP connections over IPv4 and IPv6, with and without a VLAN tag, cross the bridge of short_path.h. Each frame
 * holds the number of its connection and its place there. The hardware has to get all of them, whole and in order.
 */
#define CONNS 48
#define PORT 50000
static u32 conn_fed[CONNS];		/* frames given to the driver */
static u32 conn_next[CONNS];		/* the number that has to come next */
static u32 conn_sent, conn_late, conn_bad;	/* tx_lock */
static atomic_t conn_cpus[CONNS];	/* processors that worked on it */
static atomic_t conn_nohash;

static u32 conn_data(const u8 *f)
{
	u32 ip = get_unaligned_be16(f + 12) == ETH_P_8021Q ? 18 : 14;
	bool v6 = f[ip] >> 4 == 6;

	return ip + (v6 ? 40 : 20) + (f[ip + (v6 ? 6 : 9)] == IPPROTO_UDP ? 8 : 20);
}

/* Frame @no of a connection. Its kind follows from the number of the connection */
static u32 conn_frame(u8 *f, u32 conn, u32 no, u32 len)
{
	u8 type = conn & 3;
	u32 ip = conn & 4 ? 18 : 14, l4 = ip + (type < 2 ? 20 : 40), data, i;

	make_frame(f, type, conn & 4, 0, false);
	f[10] = conn;		/* each has a sender of its own */
	data = conn_data(f);
	len = max(len, data + 12);
	put_unaligned_be16(len - (type < 2 ? ip : l4), f + ip + (type < 2 ? 2 : 4));
	put_unaligned_be16(PORT + conn, f + l4);
	put_unaligned_be16(443, f + l4 + 2);
	put_unaligned_be32(conn, f + data);
	put_unaligned_be32(no, f + data + 4);
	put_unaligned_be32(len, f + data + 8);
	for (i = data + 12; i < len; i++)
		f[i] = content(no + conn, i);
	return len;
}

/* The bridge has a frame of a connection: which processor, and does the skb know the connection? */
static void conn_note(struct sk_buff *skb)
{
	u32 conn = get_unaligned_be16(skb->data + (skb->data[0] >> 4 == 6 ? 40 : 20)) - PORT;

	if (conn < CONNS)
		atomic_or(BIT(smp_processor_id()), &conn_cpus[conn]);
	if (!skb->l4_hash || !skb->hash)
		atomic_inc(&conn_nohash);
}

/* The hardware gets a frame. Under tx_lock */
static void conn_leaves(const u8 *f, u32 len)
{
	static u8 want[2048];
	u32 data = conn_data(f), conn, no, size = 0;

	conn = data + 12 <= len ? get_unaligned_be32(f + data) : CONNS;
	no = get_unaligned_be32(f + data + 4);
	if (conn < CONNS)
		size = conn_frame(want, conn, no, get_unaligned_be32(f + data + 8));
	for (; conn < CONNS && size < ETH_ZLEN; size++)
		want[size] = 0;		/* it had to be made longer */
	if (conn >= CONNS || size != len || memcmp(want, f, len)) {
		conn_bad++;
		return;
	}
	conn_late += no < conn_next[conn];
	conn_next[conn] = no + 1;
	conn_sent++;
}

static ssize_t spread_set(const char *mask)
{
	ssize_t ret = dev_attr_rx_spread.store(dp->dev, &dev_attr_rx_spread, mask, strlen(mask));

	return ret < 0 ? ret : 0;
}

static u32 spread_waiting(int cpu)
{
	return dp->rx_queues ? READ_ONCE(dp->rx_queues[cpu].head) - READ_ONCE(dp->rx_queues[cpu].tail) : 0;
}

/* Until no more than @left frames wait for any processor, @except not counted */
static bool spread_room_but(u32 left, int except)
{
	int cpu, i = 0;

	for (cpu = 0; cpu < nr_cpu_ids; cpu++)
		for (; cpu != except && spread_waiting(cpu) > left; i++) {
			if (i == 20000)
				return false;
			usleep_range(50, 100);
		}
	return true;
}

static bool spread_room(u32 left)
{
	return spread_room_but(left, -1);
}

static u32 spread_dropped(void)
{
	u32 sum = 0;
	int cpu;

	for (cpu = 0; dp->rx_queues && cpu < nr_cpu_ids; cpu++)
		sum += READ_ONCE(dp->rx_queues[cpu].dropped);
	return sum;
}

/* @count frames, of connections picked at random */
static u32 conn_feed(u32 count, bool wifi_only)
{
	static const u8 in[] = { 15, 5, 8 };
	static u8 f[2048];
	u32 i, conn, fed = 0;

	for (i = 0; i < count; i++) {
		conn = get_random_u32_below(CONNS);
		if (feed(f, conn_frame(f, conn, conn_fed[conn], 60 + get_random_u32_below(1455)),
			 wifi_only ? 8 : in[conn % 3], 0, 0, 0)) {
			conn_fed[conn]++;
			fed++;
		}
	}
	kick();
	return fed;
}

/* The same, and waits until the driver has taken them. They can still wait in a ring */
static u32 conn_burst(u32 count, bool wifi_only)
{
	u32 i, fed = conn_feed(count, wifi_only);

	for (i = 0; i < 4000 && ls_waiting(); i++)
		usleep_range(20, 50);
	return fed;
}

/* A number of turns would depend on the computer: in the emulator, a frame can take a millisecond */
static bool conn_wait(u32 count)
{
	unsigned long end = jiffies + 10 * HZ;

	while (READ_ONCE(conn_sent) < count && time_before(jiffies, end))
		usleep_range(50, 100);
	return READ_ONCE(conn_sent) == count;
}

/*
 * Until the hardware has got @count frames, no ring holds any and all buffers are back. A copied frame can still wait
 * in the queue of its device when the buffer it came in is back already.
 */
static bool conn_end(u32 count)
{
	conn_wait(count);
	return spread_room(0) && all_back();
}

static void conn_start(void)
{
	int i;

	for (i = 0; i < CONNS; i++) {
		conn_fed[i] = conn_next[i] = 0;
		atomic_set(&conn_cpus[i], 0);
	}
	conn_sent = conn_late = conn_bad = 0;
	atomic_set(&conn_nohash, 0);
}

static void test_spread_order(void)
{
	u32 all = GENMASK(num_online_cpus() - 1, 0), used, several, fed, cables, i, level, wifi;
	char text[20];

	for (level = 0; level <= 3; level++) {
		struct rtnl_link_stats64 before = {}, after = {};

		snprintf(text, sizeof(text), "%u", level);
		CHECK(!path_set(text));
		/* All processors, then as on the i29: all but the one that has the interrupt */
		snprintf(text, sizeof(text), "%x\n", level & 1 ? all & ~1 : all);
		CHECK(!spread_set(text));
		conn_start();
		what(FORWARD, level & 1 ? lan1 : wlan);
		grx500_get_stats64(wired, &before);
		wifi = atomic_long_read(&wlan->stats.__rx_packets);
		/* Without the short way, frames of the cables go to eth0: only Wi-Fi is left */
		for (i = 0, fed = 0; i < 40 && spread_room(GRX500_SPREAD_RING - 30); i++)
			fed += conn_burst(30, !level);
		CHECK(conn_end(fed));
		grx500_get_stats64(wired, &after);
		for (i = 0, used = several = cables = 0; i < CONNS; i++) {
			used |= atomic_read(&conn_cpus[i]);
			several += hweight32(atomic_read(&conn_cpus[i])) != 1;
			cables += level && i % 3 < 2 ? conn_fed[i] : 0;
		}
		pr_info("TEST spread, level %u: %u frames, %u sent, %u damaged, %u overtaken, processors %x, %u connections on several\n",
			level, fed, conn_sent, conn_bad, conn_late, used, several);
		CHECK(fed == 1200 && conn_sent == fed && !conn_bad && !conn_late && !several);
		CHECK(used == (level & 1 ? all & ~1 : all) && !atomic_read(&conn_nohash));
		CHECK(after.rx_packets - before.rx_packets == cables);
		CHECK(atomic_long_read(&wlan->stats.__rx_packets) - wifi == fed - cables);
	}
	CHECK(!spread_dropped());
}

/* As root does: echo TEXT > PATH */
static bool echo_to(const char *path, const char *text)
{
	struct file *f = filp_open(path, O_WRONLY, 0);
	loff_t pos = 0;
	bool ok;

	if (IS_ERR(f))
		return false;
	ok = kernel_write(f, text, strlen(text), &pos) == strlen(text);
	filp_close(f, NULL);
	return ok;
}

static bool rps_set(struct net_device *d, const char *mask)
{
	char path[80];

	snprintf(path, sizeof(path), "/sys/class/net/%s/queues/rx-0/rps_cpus", d->name);
	return echo_to(path, mask);
}

/* With RPS on the same processors: one receives a connection, another one forwards it, still in order */
static void test_spread_rps(void)
{
	static u8 f[2048];
	u32 n = num_online_cpus(), i, cpu, wrong = 0, fed = 0, before[NR_CPUS], want[NR_CPUS] = {};
	char all[20];

	snprintf(all, sizeof(all), "%lx", GENMASK(n - 1, 0));
	CHECK(rps_set(lan0, all) && rps_set(lan1, all) && rps_set(wlan, all) && !path_set("2") && !spread_set(all));
	conn_start();
	what(FORWARD, lan1);
	for (cpu = 0; cpu < n; cpu++)
		before[cpu] = dp->rx_queues[cpu].tail;
	for (i = 0; i < 40 && spread_room(GRX500_SPREAD_RING - 30); i++)
		fed += conn_burst(30, false);
	CHECK(conn_end(fed));
	for (i = 0; i < CONNS; i++) {
		struct grx500_rx_desc rx = {};

		grx500_rx_hash(dp, f, conn_frame(f, i, 0, 100), &rx);
		cpu = reciprocal_scale(rx.hash, n);
		wrong += conn_fed[i] && atomic_read(&conn_cpus[i]) != BIT(cpu);
		want[(cpu + 1) % n] += conn_fed[i];
	}
	for (cpu = 0; cpu < n; cpu++)
		wrong += dp->rx_queues[cpu].tail - before[cpu] != want[cpu];
	pr_info("TEST spread with RPS: %u frames, %u sent, %u damaged, %u overtaken, %u on another processor than foreseen\n",
		fed, conn_sent, conn_bad, conn_late, wrong);
	CHECK(conn_sent == fed && !conn_bad && !conn_late && !wrong);
	CHECK(rps_set(lan0, "0") && rps_set(lan1, "0") && rps_set(wlan, "0"));
}

/* Frames that are neither TCP nor UDP: in order for each pair of addresses, and no hash for the stack */
static void test_spread_others(void)
{
	static u8 f[2048];
	struct grx500_rx_desc rx = {};
	u32 a, b, len;

	CHECK(burst(30, 700, 15, other_mac) && all_back());
	len = fill(f, 700, other_mac, 1);
	grx500_rx_hash(dp, f, len, &rx);
	a = rx.hash;
	fill(f, 900, other_mac, 2);
	grx500_rx_hash(dp, f, 900, &rx);
	CHECK(!rx.l4 && rx.hash == a);
	len = conn_frame(f, 1, 5, 800);		/* UDP over IPv4 */
	grx500_rx_hash(dp, f, len, &rx);
	CHECK(rx.l4 && rx.hash != a);
	a = rx.hash;
	f[14 + 6] = 0x20;			/* a fragment, then the next one, without ports */
	grx500_rx_hash(dp, f, len, &rx);
	b = rx.hash;
	CHECK(!rx.l4 && b != a);
	f[14 + 6] = 0;
	f[14 + 7] = 100;
	put_unaligned_be16(1234, f + 34);
	grx500_rx_hash(dp, f, len, &rx);
	CHECK(!rx.l4 && rx.hash == b);
	grx500_rx_hash(dp, f, 14, &rx);		/* nothing but addresses and a type */
	CHECK(!rx.l4 && rx.hash == b);
}

static int off_fn(void *arg)
{
	spread_set("0");
	complete(arg);
	return 0;
}

/* One processor does not follow: its frames wait, then are lost. The others go on */
static void test_spread_full(void)
{
	DECLARE_COMPLETION_ONSTACK(off);
	u32 i, fed = 0, dropped = spread_dropped(), lost;
	int cpu = num_online_cpus() - 1;

	CHECK(!path_set("3") && !spread_set(cpu == 1 ? "3" : "e"));
	conn_start();
	what(FORWARD, lan1);
	napi_disable(&dp->rx_queues[cpu].napi);
	for (i = 0; i < 200 && spread_dropped() - dropped < 40 && spread_room_but(GRX500_SPREAD_RING - 30, cpu); i++)
		fed += conn_burst(30, false);
	lost = spread_dropped() - dropped;
	pr_info("TEST spread, processor %d stopped: %u frames, %u waiting, %u dropped\n", cpu, fed, spread_waiting(cpu), lost);
	CHECK(lost >= 40 && spread_waiting(cpu) == GRX500_SPREAD_RING);
	CHECK(conn_wait(fed - lost - GRX500_SPREAD_RING));
	/* Switched off now: the frames that wait are not forgotten, and nothing overtakes them */
	kthread_run(off_fn, &off, "off");
	msleep(100);
	CHECK(!completion_done(&off));
	/* Until then the driver takes no other frame: one could overtake those that wait */
	fed += conn_feed(10, false);
	msleep(50);
	CHECK(ls_waiting() == 10 && !completion_done(&off));
	napi_enable(&dp->rx_queues[cpu].napi);
	local_bh_disable();
	grx500_spread_kick(dp, BIT(cpu));
	local_bh_enable();
	CHECK(wait_for_completion_timeout(&off, 5 * HZ) && !dp->spread && !spread_waiting(cpu));
	fed += conn_burst(30, false);
	CHECK(conn_end(fed - lost) && conn_sent == fed - lost && !conn_bad && !conn_late);
}

/* Frames that the queue of a device had no room for */
static u32 queue_drops(struct net_device *d)
{
	struct Qdisc *q = rcu_dereference_raw(d->_tx[0].qdisc);
	u32 sum = q->qstats.drops;
	int cpu;

	for_each_possible_cpu(cpu)
		sum += q->cpu_qstats ? per_cpu_ptr(q->cpu_qstats, cpu)->drops : 0;
	return sum;
}

/* Everything at the same time: traffic, other processors, other levels of short_path */
static int spread_fn(void *arg)
{
	char text[20];

	while (!kthread_should_stop()) {
		snprintf(text, sizeof(text), "%x", get_random_u32_below(BIT(num_online_cpus())));
		spread_set(text);
		if (get_random_u32_below(2)) {
			snprintf(text, sizeof(text), "%u", 1 + get_random_u32_below(3));
			path_set(text);
		}
		usleep_range(1000, 20000);
		(*(u32 *)arg)++;
	}
	return 0;
}

static void test_spread_together(void)
{
	u32 fed = 0, changes = 0, dropped = spread_dropped(), no_buffer = atomic_read(&dp->tx_no_buffer);
	u32 no_room = queue_drops(wlan);
	unsigned long end = jiffies + 5 * HZ, last = jiffies + 40 * HZ;
	struct task_struct *a;

	conn_start();
	what(FORWARD, wlan);
	a = kthread_run(spread_fn, &changes, "spread");
	/* 5 s, and longer on a busy computer, until the settings have changed often enough */
	while ((time_before(jiffies, end) || (READ_ONCE(changes) <= 5 && time_before(jiffies, last))) &&
	       spread_room(GRX500_SPREAD_RING - 48)) {
		/* Four full rings would hold all the buffers of this small pool: none left to send with */
		if (READ_ONCE(n_free) > 200)
			fed += conn_burst(1 + get_random_u32_below(48), false);
		else
			usleep_range(50, 100);
	}
	kthread_stop(a);
	CHECK(conn_end(fed));
	no_buffer = atomic_read(&dp->tx_no_buffer) - no_buffer;
	no_room = queue_drops(wlan) - no_room;
	pr_info("TEST spread together: %u changes, %u frames, %u sent, %u damaged, %u overtaken, %u dropped, %u without a buffer, %u without room in the queue\n",
		changes, fed, conn_sent, conn_bad, conn_late, spread_dropped() - dropped, no_buffer, no_room);
	CHECK(changes > 5 && fed > 500 && conn_sent == fed && !conn_bad && !conn_late);
	CHECK(spread_dropped() == dropped && !no_buffer && !no_room);
}

static void test_spread(char *page)
{
	struct device_attribute *a = &dev_attr_rx_spread;
	char text[20];

	CHECK(a->show(dp->dev, a, page) > 0 && !strcmp(page, "cpus=0\n") && !dp->rx_queues);
	snprintf(text, sizeof(text), "%lx", BIT(num_possible_cpus()));
	CHECK(spread_set(text) == -EINVAL && spread_set("ffffffff") == -EINVAL && spread_set("x") < 0 && spread_set("") < 0);
	CHECK(spread_set("-1") < 0 && !spread_set("0") && !dp->rx_queues && !dp->spread);
	/* Sharing needs one port for each processor, even without the loans */
	dp->own_ports = false;
	CHECK(!dp->short_path && !spread_set("3") && dp->own_ports && !spread_set("0"));
	conns_on = true;
	test_spread_order();
	test_spread_rps();
	test_spread_others();
	CHECK(a->show(dp->dev, a, page) > 0 && strstr(page, "\ncpu1 frames=") && strstr(page, " waiting=0 dropped=0\n"));
	test_spread_full();
	test_spread_together();
	conns_on = false;
	CHECK(!spread_set("0") && !path_set("0"));
}

/*
 * As on the i29, one processor receives and another one forwards (RPS). Here the second one is busy with something else for a
 * while. Its queue holds net.core.netdev_max_backlog pieces: beyond, Linux drops what arrives and counts it for the interface.
 */
static struct completion busy_on;
static bool busy_off;

static int busy_fn(void *arg)
{
	local_bh_disable();
	complete(&busy_on);
	while (!READ_ONCE(busy_off))
		cpu_relax();
	local_bh_enable();
	return 0;
}

/* Frame @no of a TCP connection: with the ones before and after it, GRO makes one piece */
static u32 tcp_frame(u8 *f, u32 no, u32 payload)
{
	u32 len = make_frame(f, 0, false, payload, false), l4 = 34;

	put_unaligned_be32(no * payload, f + l4 + 4);
	f[l4 + 12] = 5 << 4;
	f[l4 + 13] = 0x10;	/* ACK */
	f[14 + 6] = 0x40;	/* never cut in pieces, as every TCP sends it */
	f[14 + 8] = 64;
	put_unaligned(ip_fast_csum(f + 14, 5), (__sum16 *)(f + 14 + 10));
	put_unaligned((__sum16)0, (__sum16 *)(f + l4 + 16));
	put_unaligned(csum_tcpudp_magic(get_unaligned((__be32 *)(f + 26)), get_unaligned((__be32 *)(f + 30)), len - l4, IPPROTO_TCP,
					csum_partial(f + l4, len - l4, 0)), (__sum16 *)(f + l4 + 16));
	return len;
}

/* Until a processor has nothing left in its queue. A frame can take a millisecond in the emulator */
static bool backlog_empty(int cpu)
{
	unsigned long end = jiffies + 20 * HZ;

	while (READ_ONCE(per_cpu(softnet_data, cpu).backlog.state) & NAPIF_STATE_SCHED && time_before(jiffies, end))
		usleep_range(100, 200);
	return !(READ_ONCE(per_cpu(softnet_data, cpu).backlog.state) & NAPIF_STATE_SCHED);
}

/* @count frames of a client of the Wi-Fi arrive meanwhile */
static bool while_busy(u32 count)
{
	static u8 f[2048];
	struct task_struct *t = kthread_create(busy_fn, NULL, "busy");
	u32 i, j, no = 0;
	bool ok = !IS_ERR(t);

	if (!ok)
		return false;
	init_completion(&busy_on);
	WRITE_ONCE(busy_off, false);
	kthread_bind(t, 1);
	wake_up_process(t);
	wait_for_completion(&busy_on);
	for (i = 0; i < count; i += 30) {
		for (j = 0; j < 30; j++)
			ok &= feed(f, tcp_frame(f, no++, 1448), 8, 0, 0, 0);
		kick();
		for (j = 0; j < 4000 && ls_waiting(); j++)
			usleep_range(20, 50);
		napi_synchronize(&dp->napi);
	}
	WRITE_ONCE(busy_off, true);
	return ok && backlog_empty(1) && all_back();
}

static void test_busy(void)
{
	static const struct {
		const char *level, *room;
		u32 lost, refused;
	} cases[] = {
		{ "0", "1000", 0, 0 },		/* GRO first: 30 frames are one piece or two in the queue */
		/*
		 * Frames that only pass stay alone, so that each can leave in its own buffer: 1001 wait. Of each later group of 30,
		 * 23 are lent and 7 copied, before Linux drops all of them.
		 */
		{ "3", "1000", 199, 6 * (1001 + 30 - GRX500_LEND_MAX) },
		{ "3", "2000", 0, 1200 - GRX500_LEND_MAX },	/* all of them wait, but more than may be lent */
	};
	struct rtnl_link_stats64 before, after;
	u32 i, lost, pieces, refused;
	bool ok;

	set_cpus_allowed_ptr(current, cpumask_of(0));
	CHECK(rps_set(wlan, "2"));
	what(COUNT, NULL);
	for (i = 0; i < ARRAY_SIZE(cases); i++) {
		CHECK(!path_set(cases[i].level) && echo_to("/proc/sys/net/core/netdev_max_backlog", cases[i].room));
		dev_get_stats(wlan, &before);
		refused = atomic_read(&dp->loans_refused);
		atomic_set(&pieces_in, 0);
		ok = while_busy(1200);
		dev_get_stats(wlan, &after);
		lost = after.rx_dropped - before.rx_dropped;
		pieces = atomic_read(&pieces_in);
		refused = atomic_read(&dp->loans_refused) - refused;
		pr_info("TEST the other processor is busy, level %s, room for %s: 1200 frames are %u pieces, %u lost, %u not lent\n",
			cases[i].level, cases[i].room, pieces + lost, lost, refused);
		CHECK(ok && lost == cases[i].lost && refused == cases[i].refused);
		CHECK(after.rx_packets - before.rx_packets == 1200 && (i ? pieces + lost == 1200 : pieces <= 120));
	}
	CHECK(echo_to("/proc/sys/net/core/netdev_max_backlog", "1000") && rps_set(wlan, "0") && !path_set("0"));
	set_cpus_allowed_ptr(current, cpu_possible_mask);
}
