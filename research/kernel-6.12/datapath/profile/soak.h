/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Part of fwd.c, word "soak=SECONDS": long traffic, to look for what stopped the network of the i29 on 2026-12-23.
 *
 * The output queues hold 32 frames, as on the i29, and empty at the speed of what is behind them. Meanwhile the ports stop
 * for up to 300 ms, lan0 loses its link, the Wi-Fi interface goes and comes back, its client takes nothing for a while, and
 * the switches of the driver change, shortcut too if the line says "cut=". Both sides send, in frames of any length.
 * What the hardware gets has to be without fault: each descriptor, each frame, each buffer given back once.
 */
#define SOAK_LIMIT 32
enum { LAN0, LAN1, WIFI, OUTS };
static struct {
	u32 frame[SOAK_LIMIT];
	u32 in, out, dropped, at_rest;
	unsigned long until;		/* takes nothing before */
} soak_q[OUTS];
static u32 soak_seq[OUTS][FLOWS];
static u32 soak_in, soak_in_at_rest, soak_desc, soak_content, soak_late, soak_owner;
static u32 soak_links, soak_stops, soak_reloads, soak_slow, soak_levels, soak_rests;
static u32 soak_cut;			/* the value of shortcut */
static unsigned long link_until, wifi_until, level_until;

/* A buffer changes hands: it has to be where it is said to come from */
static void soak_move(u32 frame, u32 from, u8 to)
{
	u32 i = (frame - dp->pool_phys[0]) / 2048;

	if (i >= FRAMES || !(from & BIT(owner[i]))) {
		if (!soak_owner++)
			pr_info("fwd: soak: BAD buffer %08x: %u becomes %u\n", frame, i < FRAMES ? owner[i] : 99, to);
		return;
	}
	owner[i] = to;
}

/* A frame of ours, whole, by a port that it did not come in by, not before an older one of its connection */
static void soak_look(const u8 *eth, u32 len, u32 out)
{
	bool down = ether_addr_equal(eth + ETH_ALEN, server), far = ether_addr_equal(eth + (down ? 0 : ETH_ALEN), second), six;
	u32 l2 = get_unaligned_be16(eth + 12) == ETH_P_8021Q ? 18 : 14, l3, tcp, flow, no;
	const struct ipv6hdr *ip6 = (void *)(eth + l2);
	const struct iphdr *ip = (void *)(eth + l2);
	const struct tcphdr *th;
	__wsum sum;

	six = get_unaligned_be16(eth + l2 - 2) == ETH_P_IPV6;
	l3 = six ? 40 : 20;
	if ((six ? ip6->nexthdr : ip->protocol) != IPPROTO_TCP)
		return;		/* the kernel's own */
	th = (void *)(eth + l2 + l3);
	tcp = six ? ntohs(ip6->payload_len) : ntohs(ip->tot_len) - 20;
	flow = ntohs(down ? th->dest : th->source) - FLOW_PORT;
	if (len != l2 + l3 + tcp || flow >= FLOWS || out == (down ? LAN0 : far ? WIFI : LAN1)) {
		soak_content++;
		return;
	}
	sum = csum_partial(th, tcp, 0);
	if (six ? csum_ipv6_magic(&ip6->saddr, &ip6->daddr, tcp, IPPROTO_TCP, sum) :
		  ip_fast_csum(ip, 5) || csum_tcpudp_magic(ip->saddr, ip->daddr, tcp, IPPROTO_TCP, sum)) {
		soak_content++;
		return;
	}
	if (tcp == 32)
		return;		/* an ACK */
	no = ntohl(th->seq);
	if ((s32)(no - soak_seq[out][flow]) < 0)
		soak_late++;
	else
		soak_seq[out][flow] = no + tcp - 32;
}

/* The processor hands a frame to the hardware */
static void soak_send(void)
{
	u32 ep = tx_desc[1] >> 8, out = ep == 15 ? LAN0 : ep == 5 ? LAN1 : WIFI, len = tx_desc[3] & 0xffff;
	u32 at = tx_desc[2] + ((tx_desc[3] >> 23) & 7), frame = at & ~2047u, pmac = ep == 8 ? 0 : 8;
	const u8 want[8] = { [3] = 0x80, [4] = ep == 15 ? 0x40 : 0, [6] = ep == 15 ? 0x80 : 0, [7] = ep == 5 ? 0x20 : 0 };

	if ((ep != 5 && ep != 8 && ep != 15) || tx_desc[1] != ep << 8 || tx_desc[0] != (ep == 8 ? 3 : 0) || tx_desc[2] & 7 ||
	    tx_desc[3] != (BIT(29) | BIT(28) | (at & 7) << 23 | len) || frame - (u32)dp->pool_phys[0] >= FRAMES * 2048 ||
	    at < frame + CBM_DMA_DATA_OFFSET || at + len > frame + 2048 || len < ETH_ZLEN + pmac || len > VLAN_ETH_FRAME_LEN + pmac ||
	    (pmac && memcmp(phys_to_virt(at), want, 8))) {
		if (!soak_desc++)
			pr_info("fwd: soak: BAD descriptor %08x %08x %08x %08x\n", tx_desc[0], tx_desc[1], tx_desc[2], tx_desc[3]);
		return;
	}
	soak_look(phys_to_virt(at + pmac), len - pmac, out);
	soak_move(frame, BIT(1), 2);
	if (soak_q[out].in - soak_q[out].out == SOAK_LIMIT) {
		soak_q[out].dropped++;
		hw_free(frame);
	} else {
		soak_q[out].frame[soak_q[out].in++ % SOAK_LIMIT] = frame;
	}
}

/* What is behind the queues takes frames */
static void soak_leave(u32 most)
{
	unsigned long flags;
	u32 q, n;

	local_irq_save(flags);
	for (q = 0; q < OUTS; q++) {
		n = q == WIFI ? most / 3 : most;
		while (n-- && time_after_eq(jiffies, soak_q[q].until) && soak_q[q].in != soak_q[q].out)
			hw_free(soak_q[q].frame[soak_q[q].out++ % SOAK_LIMIT]);
	}
	local_irq_restore(flags);
}

/* Frames from all sides, one connection in two goes up, one in two is that of the Wi-Fi client */
static void soak_burst(void)
{
	u32 n = 1 + get_random_u32_below(64), flow, r;
	bool data;

	local_bh_disable();
	feeding = true;
	while (n-- && free_in - free_out > 200) {
		r = get_random_u32();
		flow = r % FLOWS;
		data = r >> 30;
		upload = flow & 2;
		if (data != upload && time_before(jiffies, link_until))
			continue;		/* nothing comes in by lan0 */
		hw_receive(flow, data);
		soak_in++;
	}
	feeding = false;
	local_irq_disable();
	grx500_irq(0, dp);
	local_irq_enable();
	local_bh_enable();
}

static void soak_level(u32 level, u32 cut)
{
	rtnl_lock();
	grx500_set_short_path(dp, level);
	if (soak_cut)
		grx500_set_shortcut(dp, cut);
	rtnl_unlock();
}

static void soak_event(u32 level)
{
	u32 r = get_random_u32_below(1000);

	switch (get_random_u32_below(12)) {
	case 0:			/* the external switch drops the cable: 15 times in one evening on the i29 */
		if (time_after(jiffies, link_until + 2 * HZ)) {
			link_until = jiffies + msecs_to_jiffies(1200 + r);
			soak_links++;
		}
		break;
	case 1:			/* what "wifi reload" does */
		soak_reloads++;
		rtnl_lock();
		dev_close(wlan9);
		rtnl_unlock();
		grx500_dcdp_unbind_netdev(wlan9);
		soak_burst();		/* its client still sends */
		msleep(r / 10);
		WARN_ON(grx500_dcdp_bind_netdev(&dp->dcdp_ports[0], wlan9, wlan_subif, wlan_match));
		rtnl_lock();
		WARN_ON(dev_open(wlan9, NULL));
		rtnl_unlock();
		break;
	case 2:
	case 3:			/* its driver has no room */
		soak_slow++;
		netif_stop_queue(wlan9);
		wifi_until = jiffies + msecs_to_jiffies(r);
		break;
	case 4:
		if (level_until)
			break;
		soak_levels++;
		soak_level(r & 3, r % 5 % 3);
		level_until = jiffies + msecs_to_jiffies(r / 5) + 1;
		break;
	case 5:
		tx_short_sync = r & 1;
		rx_prefetch = r & 2;
		copy_prepare = (r >> 2) % 3;
		grx500_rx_csum_mode = r & 4 ? 2 : 0;
		set_gro("eth0", r & 8);
		break;
	default:		/* pause frames, or a port in trouble */
		soak_stops++;
		soak_q[r % OUTS].until = jiffies + msecs_to_jiffies(r % 300) + 1;
	}
	if (level_until && time_after(jiffies, level_until)) {
		soak_level(level, soak_cut);
		level_until = 0;
	}
	if (netif_queue_stopped(wlan9) && time_after(jiffies, wifi_until))
		netif_wake_queue(wlan9);
}

/* Frames that wait in front of an interface. Those that were copied hold no buffer of the hardware */
static u32 soak_waiting(struct net_device *d)
{
	u32 n;

	rcu_read_lock();
	n = qdisc_qlen_sum(rcu_dereference(netdev_get_tx_queue(d, 0)->qdisc));
	rcu_read_unlock();
	return n;
}

/* Ways of the shortcut that still wait for a frame */
static u32 soak_marks(void)
{
	u32 i, n = 0;

	for (i = 0; dp->ways && i < GRX500_WAYS; i++)
		n += !grx500_way_quiet(&dp->ways[i]);
	return n;
}

/* All frames leave. Is every buffer back, and has each port carried something since the last time? */
static bool soak_rest(u32 level)
{
	u32 i, q;
	bool ok;

	soak_rests++;
	link_until = jiffies;
	level_until = 0;
	soak_level(level, soak_cut);
	for (q = 0; q < OUTS; q++)
		soak_q[q].until = jiffies;
	for (i = 0; i < 2000 && (atomic_read(&dp->lent) || free_in - free_out != FRAMES || rx_in != rx_out || soak_waiting(eth0) ||
				 soak_waiting(wlan9)); i++) {
		netif_wake_queue(wlan9);
		soak_leave(SOAK_LIMIT);
		msleep(4);
	}
	ok = i < 2000 && !buffers_lost() && !soak_marks();
	if (!ok)
		pr_info("fwd: soak: BAD, %u buffers are missing, %d lent, %u ways wait, %u and %u frames wait\n", buffers_lost(),
			atomic_read(&dp->lent), soak_marks(), soak_waiting(eth0), soak_waiting(wlan9));
	for (q = 0; q < OUTS && soak_in - soak_in_at_rest > 5000; q++) {
		if (soak_q[q].out == soak_q[q].at_rest) {
			pr_info("fwd: soak: BAD, nothing has left by output %u\n", q);
			ok = false;
		}
		soak_q[q].at_rest = soak_q[q].out;
	}
	soak_in_at_rest = soak_in;
	return ok;
}

static bool soak(u32 seconds, u32 level, u32 cut)
{
	unsigned long begin = jiffies, event = jiffies, rest = jiffies + 10 * HZ, told = jiffies;
	bool ok = true;
	u32 n = 0, i;

	link_until = begin;
	soak_cut = cut;
	for (i = 0; i < OUTS; i++)
		soak_q[i].until = begin;
	memset(owner, 0, sizeof(owner));
	soaking = slow = true;
	client_ep = 5;
	while (ok && time_before(jiffies, begin + seconds * HZ)) {
		soak_burst();
		soak_leave(1 + get_random_u32_below(64));
		if (time_after(jiffies, event)) {
			soak_event(level);
			event = jiffies + msecs_to_jiffies(get_random_u32_below(100));
		}
		if (time_after(jiffies, rest)) {
			ok = soak_rest(level);
			v6 = get_random_u32_below(2);
			tag_in = get_random_u32_below(4) ? 0 : 5;
			memset(soak_seq, 0, sizeof(soak_seq));
			memset(seq, 0, sizeof(seq));
			rest = jiffies + 10 * HZ;
		}
		ok &= !soak_desc && !soak_content && !soak_owner && !soak_late;
		if (!(++n & 63))
			msleep(1);
		cond_resched();
		if (time_after(jiffies, told + 60 * HZ) || !ok || time_after_eq(jiffies, begin + seconds * HZ)) {
			told = jiffies;
			pr_info("fwd: soak: %u s, %u frames in, %u + %u + %u out, %u + %u + %u refused by a full queue, %u loans, %u copied for want of room, %u sent as they were, %u by the shortcut\n",
				jiffies_to_msecs(jiffies - begin) / 1000, soak_in, soak_q[0].out, soak_q[1].out, soak_q[2].out,
				soak_q[0].dropped, soak_q[1].dropped, soak_q[2].dropped, atomic_read(&dp->loans_made),
				atomic_read(&dp->loans_refused), dp->loans_sent, dp->cut_short);
		}
	}
	ok &= soak_rest(level);
	pr_info("fwd: soak: %u links lost, %u stops, %u Wi-Fi reloads, %u slow, %u levels, %u rests; bad: %u descriptors, %u frames, %u late, %u buffers\n",
		soak_links, soak_stops, soak_reloads, soak_slow, soak_levels, soak_rests, soak_desc, soak_content, soak_late, soak_owner);
	pr_info("fwd: soak: %s\n", ok ? "all good" : "FAILED");
	soaking = false;
	return ok;
}
