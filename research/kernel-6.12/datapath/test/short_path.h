/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Part of grx500_datapath.c: the short way of received frames, and the loans of their buffers (short_path).
 *
 * This kernel has neither the bridge nor DSA: what they do to a frame is repeated here. The real ones carry the frames
 * of ../profile/. Buffers of the hardware are closed to the CPU (own()), so a loan that ends too early is seen.
 */
static struct net_device *br9, *lan1;
static struct dsa_switch sim_ds;
static struct dsa_switch_tree sim_dst;
static struct dsa_port sim_cpu_port, sim_port[2];

/* What the bridge does with a frame */
enum { FORWARD, FLOOD, KEEP, DROP, UP, TAG, SNAP, ANY, COUNT, CROSS };
static int bridge_does;
static struct net_device *bridge_to;
static struct sk_buff_head kept;	/* frames that somebody holds for a while */
static struct sk_buff_head seen;	/* and those of a listener */
static atomic_t up_good, up_bad;
static atomic_t pieces_in;		/* COUNT: what comes to the bridge, then dropped */
					/* CROSS: to lan0, or to lan1 if it comes from there */
static bool conns_on;		/* spread.h: the frames are those of connections */
static void conn_note(struct sk_buff *skb);
static void conn_leaves(const u8 *f, u32 len);

#define TYPE 0x88b5	/* of our frames */
#define OURS 0x20261222	/* skb->mark. The kernel's own frames are dropped (some have another value there) */

static bool echo;	/* our next frames are those that an access point sends back to its client */

static u8 content(u32 no, u32 i)
{
	return no * 7 + i * 13 + (i >> 8);
}

static u32 fill(u8 *f, u32 len, const u8 *dst, u32 no)
{
	u32 i;

	memcpy(f, dst, ETH_ALEN);
	memcpy(f + ETH_ALEN, echo ? "\x02\0\0\0\0\x55" : "\x02\0\0\0\0\x33", ETH_ALEN);
	put_unaligned_be16(TYPE, f + 12);
	put_unaligned_be32(no, f + 14);
	put_unaligned_be16(len, f + 18);
	for (i = 20; i < len; i++)
		f[i] = content(no, i);
	return len;
}

/* Are these the first @len bytes of a frame of ours? */
static bool good(const u8 *f, u32 len, bool all)
{
	u32 no, i, tag = get_unaligned_be16(f + 12) == ETH_P_8021Q ? 4 : 0;

	if (len < 20 + tag || get_unaligned_be16(f + 12 + tag) != TYPE || (all && get_unaligned_be16(f + 18 + tag) != len - tag))
		return false;
	no = get_unaligned_be32(f + 14 + tag);
	for (i = 20; i < len - tag; i++)
		if (f[i + tag] != content(no, i))
			return false;
	return true;
}

/* The same for an skb, whatever its shape and wherever its data starts */
static bool good_skb(struct sk_buff *skb, bool all)
{
	static u8 copy[NR_CPUS][2048];
	int off = skb_mac_offset(skb), len = skb->len - off;
	bool ok;

	local_bh_disable();
	ok = len <= 2048 && !skb_copy_bits(skb, off, copy[smp_processor_id()], len) && good(copy[smp_processor_id()], len, all);
	local_bh_enable();
	return ok;
}

/* The CPU has handed a frame to the hardware, which sends it at once (sim_writel(), under tx_lock) */
#define CUT (30 + ETH_HLEN)	/* what is left of a frame that SNAP has cut */
static u32 sent_good, sent_cut, sent_bad;
static void send_now(void)
{
	u32 pmac = tx_desc[1] >> 8 == 8 ? 0 : 8, len = (tx_desc[3] & 0xffff) - pmac;
	const u8 *f = phys_to_virt(tx_desc[2] | ((tx_desc[3] >> 23) & 7)) + pmac;

	gate(phys_to_virt(tx_desc[2] & ~2047u), 2048, false);	/* the hardware reads all of it, whatever the CPU has seen */
	if (conns_on && get_unaligned_be16(f + 12) != TYPE)
		conn_leaves(f, len);
	else if (good(f, len, true))
		sent_good++;
	else if (len == ETH_ZLEN && good(f, CUT, false) && !memchr_inv(f + CUT, 0, len - CUT))
		sent_cut++;
	else
		sent_bad++;
	sim_free(tx_desc[2] & ~2047u);
}

/* ---- DSA and the bridge ---- */
static netdev_tx_t port_xmit(struct sk_buff *skb, struct net_device *d)
{
	u8 *p;

	if (skb->mark != OURS || skb_cow_head(skb, 8)) {
		kfree_skb(skb);
		return NETDEV_TX_OK;
	}
	p = skb_push(skb, 8);
	memset(p, 0, 8);
	p[3] = 0x80;
	p[4] = d == lan0 ? 0x40 : 0;		/* the mark "redirect", as tag_grx500.c */
	put_unaligned_be16(d == lan0 ? BIT(15) : BIT(5), p + 6);
	skb->dev = wired;
	dev_queue_xmit(skb);
	return NETDEV_TX_OK;
}

static netdev_tx_t eth0_xmit(struct sk_buff *skb, struct net_device *d)
{
	if (skb->mark == OURS)
		return grx500_xmit(skb, d);
	kfree_skb(skb);
	return NETDEV_TX_OK;
}

static netdev_tx_t wlan_xmit(struct sk_buff *skb, struct net_device *d)
{
	if (skb->mark != OURS || grx500_dcdp_xmit(&dp->dcdp_ports[0], 3, skb) == -EBUSY)
		kfree_skb(skb);
	return NETDEV_TX_OK;
}

static int wlan_subif(struct net_device *d, const u8 *mac, u16 *subif)
{
	*subif = 3;
	return 0;
}

static u32 wlan_bytes;	/* what the Wi-Fi driver counts for its clients */
static int wlan_match(struct net_device *d, const u8 *src, u16 subif, u32 len)
{
	if (d != wlan)
		return 0;
	if (src[5] == 0x55)
		return -ECANCELED;
	wlan_bytes += len;
	return 1;
}

/* br_dev_queue_push_xmit() */
static void port_out(struct sk_buff *skb, struct net_device *d)
{
	skb->dev = d;
	skb_push(skb, ETH_HLEN);
	dev_queue_xmit(skb);
}

static rx_handler_result_t bridge_in(struct sk_buff **pskb)
{
	struct net_device *to = READ_ONCE(bridge_to);
	struct sk_buff *skb = *pskb, *other;
	int act = READ_ONCE(bridge_does);

	if (act == COUNT) {
		atomic_inc(&pieces_in);
		kfree_skb(skb);
		return RX_HANDLER_CONSUMED;
	}
	if (conns_on && (skb->protocol == htons(ETH_P_IP) || skb->protocol == htons(ETH_P_IPV6))) {
		conn_note(skb);
	} else if (skb->protocol != htons(TYPE)) {
		kfree_skb(skb);
		return RX_HANDLER_CONSUMED;
	}
	skb->mark = OURS;
	if (act == ANY) {
		act = get_random_u32_below(ANY);
		to = act & 1 ? wlan : skb->dev == lan0 ? lan1 : lan0;
	}
	switch (act) {
	case FLOOD:		/* deliver_clone(), then the last one */
		other = skb_clone(skb, GFP_ATOMIC);
		if (other)
			port_out(other, wlan);
		port_out(skb, skb->dev == lan0 ? lan1 : lan0);
		break;
	case KEEP:
		skb_queue_tail(&kept, skb);
		break;
	case DROP:
		kfree_skb(skb);
		break;
	case CROSS:
		port_out(skb, skb->dev == lan0 ? lan1 : lan0);
		break;
	case UP:		/* to the packet handlers of the kernel */
		return RX_HANDLER_PASS;
	case TAG:		/* the frame leaves with a VLAN tag */
		skb->dev = to;
		skb_push(skb, ETH_HLEN);
		skb = vlan_insert_tag(skb, htons(ETH_P_8021Q), 5);
		if (skb)
			dev_queue_xmit(skb);
		break;
	case SNAP:		/* cut to its headers */
		if (pskb_trim(skb, CUT - ETH_HLEN))
			kfree_skb(skb);
		else
			port_out(skb, to);
		break;
	default:
		port_out(skb, to);
	}
	return RX_HANDLER_CONSUMED;
}

/* Keeps what it sees, as tcpdump does: the buffers must not come back before it has a copy */
static int listen(struct sk_buff *skb, struct net_device *d, struct packet_type *pt, struct net_device *orig)
{
	bool ours = skb->mark == OURS || skb->protocol == htons(TYPE);

	skb = skb_share_check(skb, GFP_ATOMIC);
	if (!skb)
		return 0;
	if (ours && d != wired && skb_queue_len(&seen) < 300)
		skb_queue_tail(&seen, skb);
	else
		kfree_skb(skb);
	return 0;
}
static struct packet_type listener = { .type = htons(ETH_P_ALL), .func = listen };

static int kernel_gets(struct sk_buff *skb, struct net_device *d, struct packet_type *pt, struct net_device *orig)
{
	atomic_inc(good_skb(skb, true) ? &up_good : &up_bad);
	kfree_skb(skb);
	return 0;
}
static struct packet_type up_type = { .type = htons(TYPE), .func = kernel_gets };

/* ---- the tests ---- */
static const u8 other_mac[] = "\x02\0\0\0\0\x44";
static u32 frame_no;

static int path_set(const char *level)
{
	int ret = dev_attr_short_path.store(dp->dev, &dev_attr_short_path, level, strlen(level));

	return ret < 0 ? ret : 0;
}

/* @count frames in one go. Waits until the driver has taken them, not for the buffers */
static bool burst(u32 count, u32 len, u8 port, const u8 *dst)
{
	static u8 f[2048];
	u32 i, fed = 0;

	for (i = 0; i < count; i++)
		fed += feed(f, fill(f, len, dst, frame_no++), port, 0, 0, 0);
	kick();
	for (i = 0; i < 4000 && ls_waiting(); i++)
		usleep_range(20, 50);
	napi_synchronize(&dp->napi);
	return fed == count && !ls_waiting();
}

static bool all_back(void)
{
	int i;

	for (i = 0; i < 500 && (READ_ONCE(n_free) != FRAMES || atomic_read(&dp->lent)); i++)
		usleep_range(100, 200);
	return READ_ONCE(n_free) == FRAMES && !atomic_read(&dp->lent);
}

/*
 * The hardware has @count frames since sent_good was 0. Another CPU may still empty the queue of an interface once burst() and
 * all_back() are over, when the frames do not hold the buffers that they came in (level 1)
 */
static bool all_sent(u32 count)
{
	int i;

	for (i = 0; i < 5000 && READ_ONCE(sent_good) + READ_ONCE(sent_cut) + READ_ONCE(sent_bad) < count; i++)
		usleep_range(100, 200);
	return sent_good + sent_cut + sent_bad == count;
}

static void what(int does, struct net_device *to)
{
	WRITE_ONCE(bridge_to, to);
	WRITE_ONCE(bridge_does, does);
}

static void test_forward(void)
{
	static const u16 lens[] = { 60, 61, 100, 511, 512, 513, 700, 1000, 1499, 1500, 1513, 1514 };
	static const u8 in[] = { 15, 5, 8 };
	struct net_device *dev[] = { lan0, lan1, wlan };
	u32 level, i, o, l, lost = 0, want = 0, big = 0, heard, made, resent;
	char text[2] = {};

	for (level = 0; level <= 3; level++) {
		text[0] = '0' + level;
		CHECK(!path_set(text));
		sent_good = sent_cut = sent_bad = want = big = wlan_bytes = heard = 0;
		made = atomic_read(&dp->loans_made);
		resent = dp->loans_sent;
		/* Without the short way, frames of the cables go to eth0: only Wi-Fi is left */
		for (i = level ? 0 : 2; i < 3; i++)
			for (o = 0; o < 3; o++)
				for (l = 0; l < ARRAY_SIZE(lens) && i != o; l++) {
					what(FORWARD, dev[o]);
					lost += !burst(7, lens[l], in[i], other_mac) || !all_back();
					want += 7;
					heard += dev[i] == wlan ? 7 * lens[l] : 0;
					big += lens[l] >= GRX500_LEND_MIN ? 7 : 0;
				}
		lost += !all_sent(want);
		pr_info("TEST level %u: %u frames to carry, %u sent, %u damaged, %u lost\n", level, want, sent_good, sent_bad, lost);
		CHECK(!lost && !sent_bad && sent_good == want && wlan_bytes == heard);
		CHECK(atomic_read(&dp->loans_made) - made == (level >= 2 ? big : 0));
		CHECK(dp->loans_sent - resent == (level == 3 ? big : 0));
	}
}

/* A frame that its interface wants nobody to have: gone, its buffer is back, and it is not that of an unknown sender (0032) */
static void test_for_nobody(void)
{
	u32 level, bad = 0, unknown = atomic_read(&dp->rx_unknown_sender);
	char text[2] = {};

	what(FORWARD, lan0);
	for (level = 0; level <= 3; level++) {
		text[0] = '0' + level;
		CHECK(!path_set(text));
		sent_good = sent_cut = sent_bad = wlan_bytes = 0;
		echo = true;
		bad += !burst(50, 60, 8, other_mac) || !burst(50, 1400, 8, other_mac) || !all_back() || wlan_bytes;
		echo = false;
		bad += !burst(5, 1400, 8, other_mac) || !all_back() || !all_sent(5) || sent_good != 5;
	}
	pr_info("TEST frames for nobody: %u levels wrong\n", bad);
	CHECK(!bad && atomic_read(&dp->rx_unknown_sender) == unknown);
}

static void test_others(void)
{
	struct net_device *dev[] = { lan0, lan1, wlan };
	struct sk_buff *skb;
	u32 bad = 0, level, made, resent = dp->loans_sent, n = 0, i;
	char text[2] = {};

	CHECK(!path_set("2"));
	for (i = 0; i < 3; i++)
		n += !!(dev[i]->features & NETIF_F_SG);
	CHECK(n == 3 && wired->features & NETIF_F_SG);

	/* For the router itself, for everybody, by a port that is down, or when DSA has more to do: never lent */
	made = atomic_read(&dp->loans_made);
	what(DROP, NULL);
	bad += !burst(5, 1000, 15, br9->dev_addr) || !burst(5, 1000, 8, br9->dev_addr) || !burst(5, 1000, 5, lan1->dev_addr);
	bad += !burst(5, 1000, 15, "\xff\xff\xff\xff\xff\xff") || !burst(5, 1000, 8, "\x01\0\x5e\0\0\1");
	rtnl_lock();
	dev_close(lan1);
	rtnl_unlock();
	bad += !burst(5, 1000, 5, other_mac);
	rtnl_lock();
	CHECK(!dev_open(lan1, NULL));
	rtnl_unlock();
	sim_ds.untag_bridge_pvid = true;
	bad += !burst(5, 1000, 5, other_mac);
	sim_ds.untag_bridge_pvid = false;
	CHECK(!bad && atomic_read(&dp->loans_made) == made && all_back());

	for (level = 1; level <= 3; level++) {
		text[0] = '0' + level;
		path_set(text);
		sent_good = sent_cut = sent_bad = 0;
		what(FLOOD, NULL);
		bad += !burst(20, 1400, 15, other_mac) || !all_back() || !all_sent(40);
		CHECK(!bad && !sent_bad && sent_good == 40);
		what(TAG, lan1);	/* four more bytes in front: no room, or not where the hardware wants them */
		bad += !burst(10, 1400, 15, other_mac) || !all_back();
		what(TAG, wlan);
		bad += !burst(10, 1400, 15, other_mac) || !all_back() || !all_sent(60);
		CHECK(!bad && !sent_bad && sent_good == 60);
		what(SNAP, lan1);
		bad += !burst(20, 1400, 15, other_mac) || !all_back() || !all_sent(80);
		CHECK(!bad && !sent_bad && sent_good == 60 && sent_cut == 20);
		what(UP, NULL);
		atomic_set(&up_good, 0);
		dev_add_pack(&up_type);
		bad += !burst(20, 1400, 15, other_mac) || !all_back();
		dev_remove_pack(&up_type);
		CHECK(!bad && atomic_read(&up_good) == 20 && !atomic_read(&up_bad));
		what(FORWARD, wlan);
		sent_good = sent_cut = sent_bad = 0;
		dev_add_pack(&listener);
		bad += !burst(50, 1400, 15, other_mac) || !all_back() || !all_sent(50);
		dev_remove_pack(&listener);
		CHECK(!bad && !sent_bad && sent_good == 50);
		n = skb_queue_len(&seen);
		while ((skb = skb_dequeue(&seen))) {	/* long after the buffers have gone back */
			bad += !good_skb(skb, true);
			kfree_skb(skb);
		}
		CHECK(!bad && n == 100);
	}
	CHECK(dp->loans_sent == resent);	/* none of these may leave as it is */
}

/* Whatever the kernel may do with a frame that it holds */
static void test_operations(void)
{
	u32 op, bad = 0;

	CHECK(!path_set("3"));
	what(KEEP, NULL);
	for (op = 0; op < 9; op++) {
		struct sk_buff *skb, *copy = NULL;
		bool all = true, back = false;
		u32 off;

		if (!burst(1, 1400, 5, other_mac) || !(skb = skb_dequeue(&kept)) || atomic_read(&dp->lent) != 1) {
			bad++;
			continue;
		}
		switch (op) {
		case 0:
			break;
		case 1:
			copy = skb_copy(skb, GFP_KERNEL);
			break;
		case 2:
			copy = skb_clone(skb, GFP_KERNEL);
			back = true;	/* two users: each has the kernel's memory */
			break;
		case 3:
			bad += pskb_expand_head(skb, 200, 100, GFP_KERNEL);
			break;
		case 4:
			bad += skb_linearize(skb);
			back = true;
			break;
		case 5:
			bad += !pskb_may_pull(skb, 300);
			break;
		case 6:
			bad += pskb_trim(skb, 400);
			all = false;
			break;
		case 7:
			bad += pskb_trim(skb, 40);
			all = false;
			break;
		case 8:
			for (off = 0; off < 60; off += 20)	/* pieces of it, as fragments do */
				kfree_skb(skb_clone(skb, GFP_KERNEL));
			back = true;
			break;
		}
		if (!good_skb(skb, all) || (copy && !good_skb(copy, true)) || (back && !all_back()) || (!back && op < 6 && all_back()))
			bad++;
		kfree_skb(copy);
		kfree_skb(skb);
		bad += !all_back();
		if (bad) {
			pr_info("TEST operation %u is wrong\n", op);
			break;
		}
	}
	CHECK(!bad);
}

/* The switches must never run out of buffers, whoever keeps the frames */
static void test_limit(void)
{
	u32 made = atomic_read(&dp->loans_made), refused = atomic_read(&dp->loans_refused), i, bad = 0;
	struct sk_buff *skb;

	what(KEEP, NULL);
	for (i = 0; i < 1100; i += 20)
		bad += !burst(20, 1400, 15, other_mac);
	CHECK(!bad && atomic_read(&dp->lent) == GRX500_LEND_MAX && n_free == FRAMES - GRX500_LEND_MAX);
	CHECK(atomic_read(&dp->loans_made) - made == GRX500_LEND_MAX && atomic_read(&dp->loans_refused) - refused == 1100 - GRX500_LEND_MAX);
	/* Off: those that are out stay good, and come back */
	CHECK(!path_set("0") && !(lan0->features & NETIF_F_SG) && !(wlan->features & NETIF_F_SG));
	while ((skb = skb_dequeue(&kept))) {
		bad += !good_skb(skb, true);
		kfree_skb(skb);
	}
	CHECK(!bad && all_back());
}

/* Everything at the same time, on two processors: arrivals, releases, changes of level */
static int release_fn(void *arg)
{
	struct sk_buff *skb;
	u32 *bad = arg;

	while (!kthread_should_stop() || !skb_queue_empty(&kept)) {
		skb = skb_dequeue(&kept);
		if (!skb) {
			usleep_range(50, 100);
			continue;
		}
		*bad += !good_skb(skb, true);
		if (get_random_u32_below(2)) {
			kfree_skb(skb);
		} else {
			local_bh_disable();
			port_out(skb, get_random_u32_below(2) ? wlan : lan0);
			local_bh_enable();
		}
	}
	return 0;
}

static int change_fn(void *arg)
{
	char text[2] = {};

	while (!kthread_should_stop()) {
		text[0] = '0' + get_random_u32_below(4);
		path_set(text);
		usleep_range(2000, 9000);
	}
	return 0;
}

static void test_together(void)
{
	static const u8 in[] = { 15, 5, 8 };
	unsigned long end = jiffies + 6 * HZ;
	struct task_struct *a, *b;
	u32 wrong = 0, lost = 0, n = 0, made = atomic_read(&dp->loans_made), resent = dp->loans_sent;
	struct sk_buff *skb;

	what(ANY, NULL);
	sent_good = sent_cut = sent_bad = 0;
	dev_add_pack(&up_type);
	a = kthread_run(release_fn, &wrong, "release");
	b = kthread_run(change_fn, NULL, "change");
	while (time_before(jiffies, end)) {
		if (!(n & 15))
			dev_add_pack(&listener);
		if (READ_ONCE(n_free) > 200)
			lost += !burst(1 + get_random_u32_below(16), 60 + get_random_u32_below(1455), in[get_random_u32_below(3)], other_mac);
		if ((n++ & 15) == 4)
			dev_remove_pack(&listener);
		while ((skb = skb_dequeue(&seen))) {
			wrong += !good_skb(skb, skb->len != CUT);
			kfree_skb(skb);
		}
	}
	if (((n - 1) & 15) < 4)
		dev_remove_pack(&listener);
	kthread_stop(b);
	kthread_stop(a);
	while ((skb = skb_dequeue(&seen))) {
		wrong += !good_skb(skb, skb->len != CUT);
		kfree_skb(skb);
	}
	dev_remove_pack(&up_type);
	path_set("0");
	pr_info("TEST together: %u frames sent, %u cut, %u damaged, %u loans, %u sent as they were, %u wrong, %u lost\n",
		sent_good, sent_cut, sent_bad, atomic_read(&dp->loans_made) - made, dp->loans_sent - resent, wrong, lost);
	CHECK(all_back() && !sent_bad && !wrong && !lost && !atomic_read(&up_bad) && !twice);
	CHECK(sent_good > 100 && atomic_read(&dp->loans_made) - made > 50 && dp->loans_sent != resent);
}

#include "spread.h"
#include "shortcut.h"

/* The driver leaves: it waits for the last loan */
static struct completion stopped;
static int stop_fn(void *arg)
{
	grx500_loans_stop(dp);
	complete(&stopped);
	return 0;
}

static void test_stop(void)
{
	int i;

	init_completion(&stopped);
	CHECK(!path_set("3") && !spread_set("3") && !cut_set("2"));
	what(KEEP, NULL);
	conns_on = true;
	CHECK(burst(5, 1400, 15, other_mac));
	for (i = 0; i < 1000 && skb_queue_len(&kept) != 5; i++)
		usleep_range(20, 50);
	CHECK(atomic_read(&dp->lent) == 5 && cut_feed(0, 3, 1400, false));	/* these have the mark of the shortcut */
	for (i = 0; i < 1000 && skb_queue_len(&kept) != 8; i++)
		usleep_range(20, 50);
	CHECK(skb_queue_len(&kept) == 8 && atomic_read(&dp->lent) == 5);
	kthread_run(stop_fn, NULL, "stop");
	msleep(300);
	CHECK(!completion_done(&stopped) && dp->short_path == 0 && path_set("2") == -ENODEV);
	CHECK(!dp->spread && spread_set("1") == -ENODEV && !dp->shortcut && cut_set("1") == -ENODEV);
	for (i = 0; i < 5; i++)
		kfree_skb(skb_dequeue(&kept));
	CHECK(all_back() && !wait_for_completion_timeout(&stopped, HZ / 4));
	skb_queue_purge(&kept);
	CHECK(wait_for_completion_timeout(&stopped, HZ));
	conns_on = false;
	dp->leaving = false;
}

static int add_port(struct net_device *d)
{
	d->priv_flags |= IFF_BRIDGE_PORT;
	return netdev_master_upper_dev_link(d, br9, NULL, NULL, NULL) ?: netdev_rx_handler_register(d, bridge_in, NULL);
}

static void del_port(struct net_device *d)
{
	netdev_rx_handler_unregister(d);
	netdev_upper_dev_unlink(d, br9);
	d->priv_flags &= ~IFF_BRIDGE_PORT;
}

static void test_short_path(char *page)
{
	struct device_attribute *a = &dev_attr_short_path;
	struct net_device *plain = make_dev("wlan8", &sim_ops);
	int i;

	skb_queue_head_init(&kept);
	skb_queue_head_init(&seen);
	INIT_LIST_HEAD(&sim_dst.ports);
	sim_ds.dst = &sim_dst;
	sim_cpu_port.ds = &sim_ds;
	sim_cpu_port.dst = &sim_dst;
	for (i = 0; i < 2; i++) {
		sim_port[i].type = DSA_PORT_TYPE_USER;
		sim_port[i].ds = &sim_ds;
		sim_port[i].index = i ? 5 : 1;
		sim_port[i].user = i ? lan1 : lan0;
		list_add_tail(&sim_port[i].list, &sim_dst.ports);
	}
	br9 = make_dev("br9", &sim_ops);
	rtnl_lock();
	wired->mtu = ETH_DATA_LEN + 8;		/* dsa_conduit_setup() */
	wired->dsa_ptr = &sim_cpu_port;
	netdev_rx_handler_unregister(wlan);
	CHECK(!register_netdevice(br9) && !dev_open(br9, NULL) && !register_netdevice(plain) && !dev_open(plain, NULL));
	CHECK(!add_port(lan0) && !add_port(lan1) && !add_port(wlan));
	rtnl_unlock();
	CHECK(!grx500_dcdp_bind_netdev(&dp->dcdp_ports[0], wlan, wlan_subif, wlan_match));
	dp->netdev_nb.notifier_call = grx500_netdev_event;
	CHECK(!register_netdevice_notifier(&dp->netdev_nb));
	sending = true;

	CHECK(a->show(dp->dev, a, page) > 0 && !strcmp(page, "level=0 lent=0 loans=0 refused=0 resent=0\n"));
	CHECK(path_set("4") == -EINVAL && path_set("x") < 0 && path_set("-1") < 0 && dp->short_path == 0 && !dp->loans);
	ClearPageReserved(pool + 77);		/* memory that is not set aside is never lent */
	CHECK(path_set("2") == -EOPNOTSUPP && dp->short_path == 0 && !dp->loans && !path_set("1") && !path_set("0"));
	SetPageReserved(pool + 77);
	CHECK(!dp->own_ports && !path_set("2") && dp->own_ports && !path_set("0"));

	test_forward();
	test_for_nobody();
	test_others();
	/* A Wi-Fi interface that comes later, and one whose driver cannot take pieces */
	CHECK(!path_set("0") && !path_set("2"));
	rtnl_lock();
	grx500_set_sg(wlan, false);
	dev_close(wlan);
	dev_close(plain);
	rtnl_unlock();
	grx500_dcdp_unbind_netdev(wlan);
	CHECK(!grx500_dcdp_bind_netdev(&dp->dcdp_ports[0], wlan, wlan_subif, wlan_match));
	dp->dcdp_ports[1].active = true;
	CHECK(!grx500_dcdp_bind_netdev(&dp->dcdp_ports[1], plain, wlan_subif, wlan_match));
	CHECK(!(wlan->features & NETIF_F_SG));
	rtnl_lock();
	CHECK(!dev_open(plain, NULL) && !dev_open(wlan, NULL));
	rtnl_unlock();
	CHECK((wlan->features & NETIF_F_SG) && !((plain->features | plain->hw_features) & NETIF_F_SG));
	test_operations();
	test_limit();
	test_together();
	test_spread(page);
	test_busy();
	test_shortcut(page);
	test_stop();
	/* As when the driver leaves. The procedure of the router then starts from new counters */
	rtnl_lock();
	grx500_spread_free(dp);
	rtnl_unlock();
	CHECK(!dp->rx_queues);

	CHECK(!path_set("0") && all_back() && !twice);
	unregister_netdevice_notifier(&dp->netdev_nb);
	sending = false;
	grx500_dcdp_unbind_netdev(plain);
	grx500_dcdp_unbind_netdev(wlan);
	dp->dcdp_ports[1].active = false;
	dp->dcdp_ports[0].dev = wlan;
	synchronize_net();
	rtnl_lock();
	wired->dsa_ptr = NULL;
	wired->mtu = ETH_DATA_LEN;
	del_port(lan0);
	del_port(lan1);
	del_port(wlan);
	CHECK(!netdev_rx_handler_register(wlan, capture, NULL));
	unregister_netdevice(plain);
	unregister_netdevice(br9);
	rtnl_unlock();
	free_netdev(plain);
	free_netdev(br9);
}
