/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Part of grx500_datapath.c: the shortcut between two cables (shortcut).
 *
 * What the real bridge makes of it is in ../profile/shortcut.h. Here two processors work at the same time, the buffers of the
 * hardware are closed to the CPU (own()), somebody keeps frames, the table is full, no buffer is left, the driver leaves.
 * The connections are those of spread.h, each between two addresses of its own. One in three comes by lan0, by lan1, by the
 * Wi-Fi. Half of them have a VLAN tag. The bridge sends all of them to the other cable.
 */
#define CUT_WAYS 16	/* of these connections, those that may take the shortcut */

static ssize_t cut_set(const char *mode)
{
	ssize_t ret = dev_attr_shortcut.store(dp->dev, &dev_attr_shortcut, mode, strlen(mode));

	return ret < 0 ? ret : 0;
}

/* Of the frames given to the driver, those that may take it */
static u32 cut_may(void)
{
	u32 i, sum = 0;

	for (i = 0; i < CONNS; i++)
		sum += i % 3 < 2 && !(i & 4) ? conn_fed[i] : 0;
	return sum;
}

static u32 cut_open(void)
{
	u32 i, n = 0;

	for (i = 0; dp->ways && i < GRX500_WAYS; i++)
		n += READ_ONCE(dp->ways[i].open) && dp->ways[i].changes == atomic_read(&dp->changes);
	return n;
}

/* Traffic until all of them are open, 3 s at the most. Returns the frames given to the driver */
static u32 cut_learn(void)
{
	unsigned long end = jiffies + 3 * HZ;
	u32 fed = 0;

	while (cut_open() < CUT_WAYS && time_before(jiffies, end) && spread_room(GRX500_SPREAD_RING - 30))
		fed += conn_burst(30, false);
	return fed;
}

/* @count frames of a connection, of @len bytes. @starved: the hardware has no buffer left when the driver gets them */
static bool cut_feed(u32 conn, u32 count, u32 len, bool starved)
{
	static u8 f[2048];
	u32 i, fed = 0;

	for (i = 0; i < count; i++)
		if (feed(f, conn_frame(f, conn, conn_fed[conn], len), conn % 3 ? 5 : 15, 0, 0, 0)) {
			conn_fed[conn]++;
			fed++;
		}
	WRITE_ONCE(no_buffers, starved);
	kick();
	for (i = 0; i < 4000 && ls_waiting(); i++)
		usleep_range(20, 50);
	napi_synchronize(&dp->napi);
	WRITE_ONCE(no_buffers, false);
	return fed == count;
}

static u64 cut_packets(struct net_device *d)
{
	struct rtnl_link_stats64 s = {};

	dev_fetch_sw_netstats(&s, d->tstats);
	return s.rx_packets;
}

/* Alone and with the frames shared between the processors, at each level of short_path */
static void test_cut_order(void)
{
	u32 all = GENMASK(num_online_cpus() - 1, 0), round, i, fed, may, cut, cables;
	char text[20];

	for (round = 0; round < 8; round++) {
		struct rtnl_link_stats64 before = {}, after = {};
		u32 mode = hweight32(round) & 1 ? GRX500_CUT_COPY : GRX500_CUT_RESEND;
		u64 ports = cut_packets(lan0) + cut_packets(lan1);

		snprintf(text, sizeof(text), "%u", round & 3);
		CHECK(!path_set(text));
		snprintf(text, sizeof(text), "%x", round & 4 ? all : 0);
		CHECK(!spread_set(text) && rps_set(lan0, text) && rps_set(lan1, text));
		snprintf(text, sizeof(text), "%u\n", mode);
		CHECK(!cut_set(text));
		conn_start();
		what(CROSS, NULL);
		grx500_get_stats64(wired, &before);
		fed = cut_learn();
		CHECK(cut_open() == CUT_WAYS);
		may = cut_may();
		cut = dp->cut_short;
		for (i = 0; i < 40 && spread_room(GRX500_SPREAD_RING - 30); i++)
			fed += conn_burst(30, false);
		CHECK(conn_end(fed));
		may = cut_may() - may;
		cut = dp->cut_short - cut;
		grx500_get_stats64(wired, &after);
		for (i = 0, cables = 0; i < CONNS; i++)
			cables += i % 3 < 2 ? conn_fed[i] : 0;
		pr_info("TEST shortcut %u, level %u, shared %u: %u frames, %u sent, %u damaged, %u overtaken, %u of %u by the shortcut\n",
			mode, round & 3, round >> 2, fed, conn_sent, conn_bad, conn_late, cut, may);
		CHECK(conn_sent == fed && !conn_bad && !conn_late);
		CHECK(cut <= may && cut * 10 >= may * 9);	/* a busy computer may answer late */
		CHECK(after.rx_packets - before.rx_packets == cables && after.tx_packets - before.tx_packets == fed);
		CHECK(cut_packets(lan0) + cut_packets(lan1) - ports == cables);
	}
	CHECK(!spread_set("0") && rps_set(lan0, "0") && rps_set(lan1, "0") && !path_set("0"));
}

/* Somebody holds frames of a way. None may overtake them, however long it lasts */
static void test_cut_kept(void)
{
	u32 i, cut = dp->cut_short, no_buffer, sent;
	unsigned long start;
	struct sk_buff *skb;
	bool ok = true;

	CHECK(!cut_set("2"));
	conn_start();
	what(KEEP, NULL);
	for (i = 0; i < 10; i++) {
		ok &= cut_feed(0, 2, 700, false);
		msleep(20);
	}
	CHECK(ok && skb_queue_len(&kept) == 20 && dp->cut_short == cut && !cut_open());
	what(CROSS, NULL);
	local_bh_disable();
	while ((skb = skb_dequeue(&kept)))
		port_out(skb, lan1);
	local_bh_enable();
	/* All of them have left: the next one may */
	CHECK(cut_feed(0, 5, 700, false) && conn_end(25) && !conn_bad && !conn_late && dp->cut_short == cut + 5);

	/* They end elsewhere: the way is not tried again before two seconds have passed */
	CHECK(!cut_set("1"));
	what(KEEP, NULL);
	CHECK(cut_feed(0, 5, 700, false) && skb_queue_len(&kept) == 5);
	what(CROSS, NULL);
	skb_queue_purge(&kept);
	cut = dp->cut_short;
	for (i = 0; i < 15; i++) {
		ok &= cut_feed(0, 1, 700, false);
		msleep(100);
	}
	CHECK(ok && conn_end(40) && dp->cut_short == cut);
	for (; i < 60 && dp->cut_short == cut; i++) {
		ok &= cut_feed(0, 1, 700, false);
		msleep(100);
	}
	CHECK(ok && dp->cut_short != cut && conn_end(25 + i) && !conn_bad && !conn_late);

	/* A frame shorter than Ethernet wants leaves with zeros behind it, never with what the buffer held before */
	CHECK(cut_feed(1, 1, 0, false) && conn_end(26 + i) && !conn_bad);
	for (i = 0; i < 60 && cut_open() < 2; i++)
		ok &= cut_feed(0, 1, 700, false) && cut_feed(1, 1, 0, false) && !msleep_interruptible(20);
	cut = dp->cut_short;
	i = conn_sent;
	CHECK(ok && cut_feed(1, 7, 0, false) && conn_end(i + 7) && !conn_bad && dp->cut_short == cut + 7);

	/* No buffer for the copy: the frame is lost, and counted. The one that it came in is not */
	no_buffer = atomic_read(&dp->tx_no_buffer);
	ok = cut_feed(0, 9, 700, true);
	i = conn_sent;
	CHECK(ok && all_back() && dp->cut_short == cut + 7 && atomic_read(&dp->tx_no_buffer) == no_buffer + 9);
	CHECK(cut_feed(0, 5, 700, false) && conn_end(i + 5) && !conn_bad && !conn_late);

	/* The bridge sends them back by the cable that they came from (hairpin mode): that is not between two cables */
	what(FORWARD, lan0);
	grx500_bridge_event(NULL, 0, NULL);
	cut = dp->cut_short;
	sent = conn_sent;
	for (i = 0; i < 10; i++)
		ok &= cut_feed(0, 5, 700, false) && !msleep_interruptible(20);
	CHECK(ok && conn_end(sent + 50) && !conn_bad && !conn_late && dp->cut_short == cut);
	what(CROSS, NULL);

	/* A frame that came before the mark may still be on its way: it has a tenth of a second, even when all marked ones have left */
	grx500_bridge_event(NULL, 0, NULL);
	start = jiffies;
	for (i = 0; i < 100 && dp->cut_short == cut; i++)
		ok &= cut_feed(0, 1, 700, false) && !msleep_interruptible(5);
	CHECK(ok && dp->cut_short != cut && time_after_eq(jiffies, start + HZ / 10));
	CHECK(conn_end(sent + 50 + i) && !conn_bad && !conn_late);
}

/* More addresses than the table can hold */
static void test_cut_table(void)
{
	u8 eth[2 * ETH_ALEN] = { 2, 0, 0, 0, 0, 1, 2, 0x77 };	/* none of the connections */
	u32 i, got = 0, fed = 0, cut = dp->cut_short;
	struct grx500_way *way;

	CHECK(!cut_set("1") && conn_end(conn_sent));
	conn_start();
	msleep(2100);		/* the others are old after two seconds */
	local_bh_disable();
	for (i = 0; i < 4000; i++) {
		put_unaligned_be32(i, eth + 8);
		way = grx500_way_find(dp, 15, eth);
		if (way) {
			way->used = jiffies;
			got++;
		}
	}
	local_bh_enable();
	CHECK(got == GRX500_WAYS);
	for (i = 0; i < 10; i++)
		fed += conn_burst(30, false);
	CHECK(conn_end(fed));
	pr_info("TEST shortcut, table full: %u frames, %u sent, %u damaged, %u overtaken, %u by the shortcut\n",
		fed, conn_sent, conn_bad, conn_late, dp->cut_short - cut);
	CHECK(conn_sent == fed && !conn_bad && !conn_late && dp->cut_short == cut);
	msleep(2100);
	fed += cut_learn();
	CHECK(conn_end(fed) && conn_sent == fed && !conn_bad && !conn_late && cut_open() == CUT_WAYS);
}

/*
 * Everything at the same time: traffic, changes of the bridge, of the switches of the driver. This kernel has no DSA to carry the
 * frames of the cables when both shortcut and short_path are at 0: one time short_path stays at 0, the other time it never is.
 */
static bool cut_low;
static int cut_fn(void *arg)
{
	char text[20];

	while (!kthread_should_stop()) {
		switch (get_random_u32_below(4)) {
		case 0:
			snprintf(text, sizeof(text), "%u", cut_low ? 1 + get_random_u32_below(2) : get_random_u32_below(3));
			cut_set(text);
			break;
		case 1:
			snprintf(text, sizeof(text), "%x", get_random_u32_below(BIT(num_online_cpus())));
			spread_set(text);
			break;
		case 2:
			snprintf(text, sizeof(text), "%u", cut_low ? 0 : 1 + get_random_u32_below(3));
			path_set(text);
			break;
		case 3:
			grx500_bridge_event(NULL, 0, NULL);
		}
		(*(u32 *)arg)++;
		msleep(get_random_u32_below(400));
	}
	return 0;
}

static void test_cut_together(bool low)
{
	u32 fed = 0, changes = 0, cut, no_buffer = atomic_read(&dp->tx_no_buffer);
	unsigned long end = jiffies + 6 * HZ, last = jiffies + 60 * HZ;
	struct task_struct *a;

	cut_low = low;
	conn_start();
	what(CROSS, NULL);
	CHECK(rps_set(lan0, "2") && !cut_set("2") && !path_set(low ? "0" : "1"));
	cut = dp->cut_short;
	a = kthread_run(cut_fn, &changes, "cut");
	/* 6 s, and longer on a busy computer, until enough has happened */
	while ((time_before(jiffies, end) || ((READ_ONCE(changes) <= 10 || dp->cut_short - cut < 200) && time_before(jiffies, last))) &&
	       spread_room(GRX500_SPREAD_RING - 48)) {
		/* RPS holds 1000 frames for a processor, and drops the rest */
		if (READ_ONCE(n_free) > 200 && fed - READ_ONCE(conn_sent) < 500)
			fed += conn_burst(1 + get_random_u32_below(48), false);
		else
			usleep_range(50, 100);
	}
	kthread_stop(a);
	CHECK(conn_end(fed));
	pr_info("TEST shortcut together: %u changes, %u frames, %u sent, %u damaged, %u overtaken, %u by the shortcut, %u without a buffer\n",
		changes, fed, conn_sent, conn_bad, conn_late, dp->cut_short - cut, atomic_read(&dp->tx_no_buffer) - no_buffer);
	CHECK(changes > 10 && conn_sent == fed && !conn_bad && !conn_late && dp->cut_short - cut >= 200);
	CHECK(atomic_read(&dp->tx_no_buffer) == no_buffer && !twice);
	CHECK(rps_set(lan0, "0") && !spread_set("0"));
}

static void test_shortcut(char *page)
{
	struct device_attribute *a = &dev_attr_shortcut;

	CHECK(a->show(dp->dev, a, page) > 0 && !strncmp(page, "mode=0 ways=0 open=0 frames=0 asked=0 changes=", 46) && !dp->ways);
	CHECK(cut_set("3") == -EINVAL && cut_set("x") < 0 && cut_set("-1") < 0 && cut_set("") < 0 && !dp->ways && !dp->shortcut);
	conns_on = true;
	test_cut_order();
	CHECK(a->show(dp->dev, a, page) > 0 && !strncmp(page, "mode=1 ways=", 12) && !strstr(page, " frames=0 ") && !strstr(page, " asked=0 "));
	test_cut_kept();
	test_cut_table();
	test_cut_together(true);
	test_cut_together(false);
	conns_on = false;
	CHECK(!cut_set("0") && !path_set("0"));
}
