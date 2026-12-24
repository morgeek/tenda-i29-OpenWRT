/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Part of fwd.c, word "events": the shortcut between two cables (../0022) must never do what the bridge would not do.
 *
 * The real bridge and the real DSA carry the frames. After each event the frames have to fare as without the shortcut, from the
 * first one on, or within about a second where nothing tells the driver. Then the shortcut has to come back.
 */
static u32 n_left[16];		/* frames that left, for each endpoint */
static u32 ev_bad;
static struct {
	u32 in, cut, left[16];
} ev;				/* the last burst */

#define EV(what, cond) do { \
	bool ok_ = (cond); \
	pr_info("fwd: events: %s %s\n", ok_ ? "ok " : "BAD", what); \
	if (!ok_) { \
		ev_bad++; \
		pr_info("fwd: events: in %u, short %u, to lan1 %u, to lan0 %u, to the Wi-Fi %u, bad %u: %s\n", \
			ev.in, ev.cut, ev.left[5], ev.left[15], ev.left[8], n_bad, #cond); \
	} \
} while (0)

/* As root does: echo TEXT > PATH */
static bool ev_echo(const char *path, const char *text)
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

/* 32 data frames, and 16 ACKs unless "flood" */
static void ev_burst(void)
{
	u32 before[16], in = n_rx, cut = dp->cut_short, i;

	memcpy(before, n_left, sizeof(before));
	burst(32, 4);
	msleep(4);
	ev.in = n_rx - in;
	ev.cut = dp->cut_short - cut;
	for (i = 0; i < 16; i++)
		ev.left[i] = n_left[i] - before[i];
}

static void ev_bursts(u32 ms)
{
	unsigned long end = jiffies + msecs_to_jiffies(ms);

	while (time_before(jiffies, end)) {
		ev_burst();
		msleep(8);
	}
}

/* One frame of the client: the bridge sees where it is */
static void ev_hello(void)
{
	local_bh_disable();
	feeding = true;
	hw_receive(0, false);
	feeding = false;
	local_irq_disable();
	grx500_irq(0, dp);
	local_irq_enable();
	local_bh_enable();
	msleep(4);
}

/* Frames were refused: the next ones have no predecessor */
static void ev_again(void)
{
	memcpy(left_seq, seq, sizeof(seq));
}

static bool ev_usual(void)
{
	return !ev.cut && ev.left[5] == 32 && ev.left[15] == 16 && !ev.left[8];
}

static bool ev_short(void)
{
	return ev.cut == 48 && ev.left[5] == 32 && ev.left[15] == 16 && !ev.left[8];
}

/*
 * The shortcut is there again: after a tenth of a second, or two seconds after a frame of the way has ended elsewhere.
 * Until then every frame takes the usual way.
 */
static void ev_back(const char *what)
{
	unsigned long start = jiffies;
	bool usual = true;

	ev_burst();
	while (!ev_short() && time_before(jiffies, start + 3 * HZ)) {
		usual &= ev.left[5] == 32 && ev.left[15] == 16 && !ev.left[8];
		msleep(8);
		ev_burst();
	}
	EV(what, ev_short() && usual);
	pr_info("fwd: events:     %u ms later\n", jiffies_to_msecs(jiffies - start));
}

static struct net_device *ev_port(const char *name)
{
	struct net_device *d = dev_get_by_name(&init_net, name);

	dev_put(d);	/* nobody takes them away here */
	return d;
}

static bool ev_isolate(const char *on)
{
	return ev_echo("/sys/class/net/lan0/brport/isolated", on) && ev_echo("/sys/class/net/lan1/brport/isolated", on);
}

static bool ev_known(const u8 *who, struct net_device *where)
{
	struct net_device *d;

	rtnl_lock();
	d = br_fdb_find_port(ev_port("br0"), who, 0);
	rtnl_unlock();
	return d == where;
}

/* As "tc qdisc replace dev lan1 root pfifo" and "tc qdisc del dev lan1 root". Nobody tells the driver */
static struct Qdisc *ev_queue(struct net_device *d, struct Qdisc *q)
{
	struct netdev_queue *tx = netdev_get_tx_queue(d, 0);

	rtnl_lock();
	q = q ?: qdisc_create_dflt(tx, &pfifo_qdisc_ops, TC_H_ROOT, NULL);
	dev_deactivate(d);
	q = dev_graft_qdisc(tx, q);
	dev_activate(d);
	rtnl_unlock();
	return q;		/* the one that was there */
}

static u32 ev_queued(struct Qdisc *q)
{
	return u64_stats_read(&q->bstats.packets);
}

/* What the driver says of its open way from lan0 to lan1 */
static bool ev_clear(void)
{
	bool clear = false;
	u32 i;

	local_bh_disable();
	for (i = 0; i < GRX500_WAYS; i++)
		if (dp->ways[i].open && dp->ways[i].from == 15)
			clear = grx500_way_clear(dp, &dp->ways[i]);
	local_bh_enable();
	return clear;
}

/* Programs that this kernel cannot load: their pointer alone, while no frame comes */
#define EV_SEES(p) do { \
	bool before_ = ev_clear(); \
	rcu_assign_pointer(p, (void *)1); \
	EV("the driver sees " #p, before_ && !ev_clear()); \
	RCU_INIT_POINTER(p, NULL); \
} while (0)

static bool events(u32 cut)
{
	struct net_device *lan0 = ev_port("lan0"), *lan1 = ev_port("lan1");
	struct nf_hook_ops ingress = { .hook = peek, .pf = NFPROTO_NETDEV, .hooknum = NF_NETDEV_INGRESS, .dev = lan0 };
	struct rtnl_link_stats64 a[3], b[3];
	struct Qdisc *none, *queue;
	u32 i, seen, asked;

	ev_hello();		/* the bridge sends the first frames everywhere, as long as it does not know the client */
	ev_burst();
	n_bad = 0;
	ev_back("the ways are learned");
	dev_get_stats(eth0, &a[0]); dev_get_stats(lan0, &a[1]); dev_get_stats(lan1, &a[2]);
	asked = dp->asked;
	for (i = 0; i < 100 || (dp->asked == asked && i < 1000); i++)	/* those that ask are counted once too */
		ev_burst();
	dev_get_stats(eth0, &b[0]); dev_get_stats(lan0, &b[1]); dev_get_stats(lan1, &b[2]);
	EV("the bridge is asked now and then", dp->asked != asked);
	EV("each interface counts every frame",
	   b[0].rx_packets - a[0].rx_packets == 48 * i && b[1].rx_packets - a[1].rx_packets == 32 * i &&
	   b[2].rx_packets - a[2].rx_packets == 16 * i && b[0].tx_packets - a[0].tx_packets == 48 * i &&
	   b[1].tx_packets - a[1].tx_packets == 16 * i && b[2].tx_packets - a[2].tx_packets == 32 * i);
	for (seen = 0; ev_bad && seen < 3; seen++)
		pr_info("fwd: events: %u bursts: in %llu, out %llu\n", i, b[seen].rx_packets - a[seen].rx_packets,
			b[seen].tx_packets - a[seen].tx_packets);
	EV("and every byte",
	   b[1].rx_bytes - a[1].rx_bytes == b[2].tx_bytes - a[2].tx_bytes && b[2].rx_bytes - a[2].rx_bytes == b[1].tx_bytes - a[1].tx_bytes &&
	   b[0].rx_bytes - a[0].rx_bytes == b[0].tx_bytes - a[0].tx_bytes);

	seen = n_seen;
	dev_add_pack(&tap_type);
	ev_burst();
	EV("tcpdump starts, and sees every frame", ev_usual() && n_seen - seen >= 96);
	dev_remove_pack(&tap_type);
	ev_back("tcpdump ends");

	WARN_ON(nf_register_net_hook(&init_net, &peek_ops));
	seen = n_seen;
	ev_burst();
	EV("a filter of the bridge sees every frame", ev_usual() && n_seen - seen == 48);
	nf_unregister_net_hook(&init_net, &peek_ops);
	ev_back("the filter ends");
	WARN_ON(nf_register_net_hook(&init_net, &ingress));
	seen = n_seen;
	ev_burst();
	EV("a filter of lan0 sees every frame", ev_usual() && n_seen - seen >= 32);
	nf_unregister_net_hook(&init_net, &ingress);
	ev_back("that filter ends");
	EV_SEES(lan0->xdp_prog);
	EV_SEES(lan1->xdp_prog);
	EV_SEES(eth0->xdp_prog);
	EV_SEES(eth0->nf_hooks_ingress);
	EV_SEES(init_net.nf.hooks_bridge[NF_BR_PRE_ROUTING]);
	EV_SEES(init_net.nf.hooks_bridge[NF_BR_POST_ROUTING]);

	none = ev_queue(lan1, NULL);
	queue = rtnl_dereference(netdev_get_tx_queue(lan1, 0)->qdisc_sleeping);
	ev_burst();
	EV("a queue in front of lan1 gets every frame", ev.cut == 16 && queue != none && ev_queued(queue) == 32);
	ev_queue(lan1, none);
	rtnl_lock();
	qdisc_put(queue);
	rtnl_unlock();
	ev_back("the queue goes away");

	client_ep = 8;
	ev_hello();
	ev_burst();
	EV("the client goes to the Wi-Fi", !ev.cut && ev.left[8] == 32 && !ev.left[5] && ev.left[15] == 16);
	ev_bursts(300);
	ev_burst();
	EV("no shortcut towards the Wi-Fi", !ev.cut && ev.left[8] == 32 && !ev.left[5] && ev.left[15] == 16);
	client_ep = 5;
	ev_hello();
	ev_burst();
	EV("the client is back at the cable", ev.left[5] == 32 && !ev.left[8] && ev.left[15] == 16);
	ev_back("and its way is learned again");

	/* The same, but the driver is not told: the question to the bridge has to find out */
	client_ep = 8;
	i = atomic_read(&dp->changes);
	ev_hello();
	atomic_set(&dp->changes, i);
	seen = n_bad;
	ev_bursts(1200);
	pr_info("fwd: events: %u frames went to the old place\n", n_bad - seen);
	ev_again();
	n_bad = seen;
	ev_burst();
	EV("the client goes to the Wi-Fi, and nobody says so", !ev.cut && ev.left[8] == 32 && !ev.left[5] && ev.left[15] == 16);
	client_ep = 5;
	ev_hello();
	ev_back("it comes back");

	/* From now on the bridge leaves a VLAN tag on what goes to lan1. It learns both ends again, in that VLAN */
	EV("the bridge filters VLANs", ev_echo("/sys/class/net/br0/bridge/vlan_filtering", "1"));
	filtered = true;
	seen = n_bad;
	ev_hello();
	ev_burst();
	ev_again();
	n_bad = seen;
	ev_bursts(300);
	ev_burst();
	EV("frames for lan1 have a tag, the others take the shortcut", ev.cut == 16 && ev.left[5] == 32 && ev.left[15] == 16 && n_bad == seen);
	filtered = false;
	EV("the bridge no longer filters", ev_echo("/sys/class/net/br0/bridge/vlan_filtering", "0"));
	ev_back("nor puts tags");
	/* Again. Nobody tells the driver, and the bridge has nothing to learn: a frame that asks leaves by the same port, but with a tag */
	i = atomic_read(&dp->changes);
	EV("the bridge filters VLANs, and nobody says so", ev_echo("/sys/class/net/br0/bridge/vlan_filtering", "1"));
	atomic_set(&dp->changes, i);
	filtered = true;
	ev_bursts(1200);
	pr_info("fwd: events: %u frames left without their tag\n", n_bad - seen);
	ev_again();
	n_bad = seen;
	ev_burst();
	EV("frames for lan1 have their tag", ev.cut == 16 && ev.left[5] == 32 && ev.left[15] == 16 && n_bad == seen);
	filtered = false;
	EV("it filters no more", ev_echo("/sys/class/net/br0/bridge/vlan_filtering", "0"));
	ev_back("and puts no more tags");

	flood = true;		/* the client says nothing any more */
	EV("the bridge forgets its table", ev_echo("/sys/class/net/br0/bridge/flush", "1"));
	ev_burst();
	EV("then sends to everybody", !ev.cut && ev.left[5] == 32 && ev.left[8] == 32);
	flood = false;
	ev_again();
	ev_hello();
	ev_back("the client speaks again");

	/* The bridge drops an address after 3 s of silence. By the shortcut, it only sees the frames that ask */
	EV("a short memory", ev_echo("/sys/class/net/br0/bridge/ageing_time", "300"));
	ev_bursts(300);
	for (i = 0, seen = 0; i < 70; i++) {
		ev_bursts(100);
		seen += ev_short();
	}
	EV("the bridge still knows both ends", seen >= 65 && ev_known(client, lan1) && ev_known(server, lan0));
	EV("a long memory", ev_echo("/sys/class/net/br0/bridge/ageing_time", "30000"));
	ev_back("the ways are learned again");		/* that was a change too */

	WRITE_ONCE(lan1->mtu, 1000);
	ev_burst();
	EV("frames too long for the port are dropped", !ev.left[5] && ev.left[15] == 16);
	WRITE_ONCE(lan1->mtu, 1500);
	ev_again();
	ev_back("the port takes them again");

	EV("two ports that may not speak", ev_isolate("1"));
	ev_burst();
	EV("no frame passes any more", !ev.cut && !ev.left[5] && !ev.left[15]);
	EV("they may again", ev_isolate("0"));
	ev_again();
	ev_back("and do");

	rtnl_lock();
	dev_close(lan1);
	rtnl_unlock();
	flood = true;
	ev_burst();
	EV("lan1 is off", !ev.cut && !ev.left[5]);
	rtnl_lock();
	WARN_ON(dev_open(lan1, NULL));
	rtnl_unlock();
	for (i = 0; i < 400 && !netif_carrier_ok(lan1); i++)
		msleep(20);
	flood = false;
	ev_again();
	ev_hello();
	ev_back("lan1 is on again");

	rtnl_lock();
	grx500_set_shortcut(dp, 0);
	rtnl_unlock();
	ev_burst();
	EV("switched off", ev_usual());
	for (i = 0; i < GRX500_WAYS && grx500_way_quiet(&dp->ways[i]); i++)
		;
	EV("no mark is left", i == GRX500_WAYS);
	EV("every frame was right", !n_bad);
	pr_info("fwd: events: %s, mode %u\n", ev_bad ? "FAILED" : "all good", cut);
	return !ev_bad;
}
