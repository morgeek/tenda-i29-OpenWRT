// SPDX-License-Identifier: GPL-2.0-only
/*
 * What it costs the processor to carry TCP frames between two sockets, or a socket and Wi-Fi, function by function.
 *
 * The code measured is the real one, compiled for MIPS: grx500-datapath.c, tag_grx500.c, DSA, GRO and the bridge.
 * Only the registers and the frames are simulated. That part is put between two marks, which i29cache.c does not count.
 * A download: data frames come in by lan0 (cable to the home router) and leave by lan1, one ACK comes back for two of them.
 * wlan9 takes the place of a Wi-Fi interface: its driver does nothing but call grx500_dcdp_xmit().
 */
#include <linux/delay.h>
#include <linux/dma-mapping.h>
#include <linux/etherdevice.h>
#include <linux/fs.h>
#include <linux/if_bridge.h>
#include <linux/if_vlan.h>
#include <linux/io.h>
#include <linux/iopoll.h>
#include <linux/mii.h>
#include <linux/module.h>
#include <linux/netfilter_bridge.h>
#include <linux/of_reserved_mem.h>
#include <linux/phylink.h>
#include <linux/platform_device.h>
#include <linux/prefetch.h>
#include <linux/random.h>
#include <linux/rtnetlink.h>
#include <net/checksum.h>
#include <net/dsa.h>
#include <net/ip.h>
#include <net/ip6_checksum.h>
#include <net/pkt_sched.h>
#include <net/tcp.h>

#define MARK(n)		asm volatile(".set push\n.set noreorder\nsll $0, $0, " #n "\n.set pop" : : : "memory")
#define COUNT_STOP()	MARK(27)
#define COUNT_START()	MARK(28)
#define DEVICE_ON()	MARK(29)
#define DEVICE_OFF()	MARK(30)
#define SYNC_ON()	MARK(25)
#define SYNC_OFF()	MARK(26)
#define OTHER_CORE()	do { MARK(22); first_core = false; } while (0)
#define FIRST_CORE()	do { MARK(23); first_core = true; } while (0)

/* The driver gives a part of a buffer back to the hardware: tell the plugin which lines left the caches */
static void sim_sync(struct device *dev, dma_addr_t addr, size_t size, enum dma_data_direction dir)
{
	const u8 *p = phys_to_virt(addr & ~31), *end = phys_to_virt(addr) + size;

	dma_sync_single_for_device(dev, addr, size, dir);
	SYNC_ON();
	for (; p < end; p += 32)
		READ_ONCE(*p);
	SYNC_OFF();
}

/*
 * PrepareForStore, for copy_prepare: the line comes into the cache without its content. QEMU would do nothing. Here the
 * content is lost, as on the i29, so that a line which the copy does not fill shows; the write after the mark tells the
 * plugin which line it is. That is two instructions counted in place of one.
 */
static void sim_spoil(u32 *p)
{
	SYNC_ON();
	for (int i = 0; i < 8; i++)
		WRITE_ONCE(p[i], 0xdeadbeef);
	SYNC_OFF();
}

/* As on the i29. The processor of QEMU says 16, and the plugin counts lines of 32 */
#define grx500_line_size() 32
#define grx500_prepare_line(line) do { \
	sim_spoil((u32 *)(line)); \
	asm volatile(".set push\n.set noreorder\nsll $0, $0, 21\nsw $0, 0(%0)\n.set pop" : : "r" (line) : "memory"); \
} while (0)

static u32 sim_readl(const volatile void __iomem *addr);
static void sim_writel(u32 val, volatile void __iomem *addr);

#undef __raw_readl
#undef __raw_writel
#define __raw_readl sim_readl
#define __raw_writel sim_writel
#define dma_sync_single_for_device sim_sync
#undef module_platform_driver
#define module_platform_driver(drv) static struct platform_driver *real_driver __maybe_unused = &(drv)
#include "driver.c"
#undef __raw_readl
#undef __raw_writel
#undef dma_sync_single_for_device

#define FRAMES	2048		/* 4 MB: far more than the caches, and used in turn, as the hardware does */
#define RXQ	512
#define FLOWS	32

static struct grx500_datapath *dp;
static struct net_device *eth0, *wlan9;
static struct page *pool;
static u32 free_ring[FRAMES], free_in, free_out;
static u32 rxq[RXQ][4], rx_in, rx_out;
static u32 tx_desc[4];
static u32 n_first[2];		/* registers read and written by the core that the hardware interrupts */
static bool first_core = true;
static int (*real_poll)(struct napi_struct *napi, int budget);
static u32 n_rx, n_data, n_ack, n_bad, n_read, n_write, n_seen;
static u32 client_ep = 5;	/* where the client is: 5 lan1, 8 Wi-Fi */
static bool upload, flood;	/* the client sends the data; the bridge does not know where it is */
static bool v6;
static u32 tag_in;		/* the VLAN of the frames that arrive, 0: they have no tag */
static bool filtered;		/* the bridge filters VLANs. It then leaves the tag to the left switch, as grx500-dsa.c asks */
static bool slow;		/* half of the connections go to a second client, on wlan9, which takes nothing for a while */
static bool stray;		/* frames of a port that has no interface come too */
static u32 n_stray;
static bool feeding;	/* the frames of a burst are being made: the driver must not run */
static bool soaking;	/* soak.h */
static u8 owner[FRAMES];	/* who holds a buffer then: 0 the list of the free ones, 1 the processor, 2 an output queue */
static void soak_move(u32 frame, u32 from, u8 to);
static void soak_send(void);
static u32 n_left[];	/* shortcut.h */

/* ---- simulated hardware ---- */
static u32 block(const volatile void __iomem *addr, int id)
{
	return (const void *)addr - (const void *)dp->base[id];
}

static void hw_free(u32 frame)
{
	if (soaking)
		soak_move(frame & ~2047u, BIT(1) | BIT(2), 0);
	free_ring[free_in++ % FRAMES] = frame & ~2047u;
}

static u32 hw_alloc(void)
{
	u32 frame = free_ring[free_out++ % FRAMES];

	if (soaking)
		soak_move(frame, BIT(0), 1);
	return frame;
}

static u32 hw_read(const volatile void __iomem *addr)
{
	const u32 ls = GRX500_RX_LS_PORT * GRX500_LS_PORT_STRIDE;
	u32 off = block(addr, GRX500_LS);

	if (off == ls + GRX500_LS_PORT_STATUS)
		return rx_in != rx_out ? BIT(7) : 0;
	if (off >= ls && off < ls + 16) {
		u32 val = rxq[rx_out % RXQ][(off - ls) / 4];

		if (off == ls + 12)
			rx_out++;	/* reading DW3 takes the frame */
		return val;
	}
	if (block(addr, GRX500_EQM) == GRX500_EQM_CPU_NEW_SPTR)
		return free_in != free_out ? hw_alloc() : 0xfffff800;
	if (block(addr, GRX500_CBM) == GRX500_RX_CBM_LINE * GRX500_CBM_IRQ_STRIDE)
		return rx_in != rx_out ? GRX500_RX_CBM_IRQ : 0;
	return *(const volatile u32 *)addr;
}

#define FLOW_PORT 50000
static const u8 client[] = "\x02\0\0\0\0\x51", second[] = "\x02\0\0\0\0\x52", server[] = "\x02\0\0\0\0\x01";
static u32 left_seq[FLOWS];

/* What is in front of IP. Returns its length */
static u32 front(u8 *p, bool down, const u8 *who, u32 vlan)
{
	u32 len = 2 * ETH_ALEN;

	memcpy(p, down ? who : server, ETH_ALEN);
	memcpy(p + ETH_ALEN, down ? server : who, ETH_ALEN);
	if (vlan) {
		put_unaligned_be32(ETH_P_8021Q << 16 | vlan, p + len);
		len += VLAN_HLEN;
	}
	put_unaligned_be16(v6 ? ETH_P_IPV6 : ETH_P_IP, p + len);
	return len + 2;
}

/* A frame leaves: is it complete, after those that came before it, and by the right port? */
static void hw_send(void)
{
	u32 len = tx_desc[3] & 0xffff, ep = tx_desc[1] >> 8, pmac = ep == 8 ? 0 : 8, tcp, l2, flow;
	const u8 *eth = phys_to_virt(tx_desc[2] | ((tx_desc[3] >> 23) & 7)) + pmac;
	bool down = !ether_addr_equal(eth, server), far = ether_addr_equal(eth + (down ? 0 : ETH_ALEN), second);
	const struct ipv6hdr *ip6;
	const struct tcphdr *th;
	const struct iphdr *ip;
	u8 want[VLAN_ETH_HLEN];
	bool data, ok;
	__wsum sum;

	if (soaking) {
		soak_send();
		return;
	}
	l2 = front(want, down, far ? second : client, filtered && ep == 5 ? 1 : tag_in);
	ip = (void *)(eth + l2);
	ip6 = (void *)(eth + l2);
	th = v6 ? (void *)(ip6 + 1) : (void *)(ip + 1);
	if ((v6 ? ip6->nexthdr : ip->protocol) == IPPROTO_TCP) {
		tcp = v6 ? ntohs(ip6->payload_len) : ntohs(ip->tot_len) - sizeof(*ip);
		data = tcp > 40;
		sum = csum_partial(th, tcp, 0);
		ok = v6 ? !csum_ipv6_magic(&ip6->saddr, &ip6->daddr, tcp, IPPROTO_TCP, sum) :
			  !ip_fast_csum(ip, 5) && !csum_tcpudp_magic(ip->saddr, ip->daddr, tcp, IPPROTO_TCP, sum);
		ok &= !memcmp(eth, want, l2) && data == (down != upload) && len == l2 + (v6 ? 40 : 20) + tcp + pmac;
		ok &= ep == (!down ? 15 : far ? 8 : client_ep) || (flood && down && (ep == 5 || ep == 8));
		flow = ntohs(down ? th->dest : th->source) - FLOW_PORT;
		ok &= flow < FLOWS;
		if (ok && data && !flood) {	/* a frame must not overtake another one of its connection */
			ok = ntohl(th->seq) == left_seq[flow];
			left_seq[flow] = ntohl(th->seq) + tcp - 32;
		}
		n_bad += !ok;
		n_data += data;
		n_ack += !data;
		n_left[ep & 15]++;
	}
	hw_free(tx_desc[2]);
}

static void hw_write(u32 val, volatile void __iomem *addr)
{
	u32 off = block(addr, GRX500_EQM);

	if (off >= GRX500_EQM_CPU_DESC && off < GRX500_EQM_CPU_DESC + 16) {
		tx_desc[(off - GRX500_EQM_CPU_DESC) / 4] = val;
		if (off == GRX500_EQM_CPU_DESC + 12)
			hw_send();
	} else if (block(addr, GRX500_DQM) == GRX500_DQM_CPU_PTR_RTN + raw_smp_processor_id() * GRX500_CBM_CPU_PORT_STRIDE) {
		if (soaking)
			soak_move(val, BIT(1), 1);
		hw_free(val);
	} else {
		*(volatile u32 *)addr = val;
	}
}

/* On the i29 each of these is one instruction and an uncached access, which is far slower than its count says */
static noinline u32 sim_readl(const volatile void __iomem *addr)
{
	u32 val;

	DEVICE_ON();
	WARN_ON_ONCE(feeding);
	n_read++;
	n_first[0] += first_core;
	val = hw_read(addr);
	DEVICE_OFF();
	return val;
}

static noinline void sim_writel(u32 val, volatile void __iomem *addr)
{
	DEVICE_ON();
	n_write++;
	n_first[1] += first_core;
	hw_write(val, addr);
	DEVICE_OFF();
}

/* ---- the other modules of the port ---- */
const char grx500_gswip_rmon_names[GRX500_GSWIP_RMON_STATS][ETH_GSTRING_LEN];
#include "stubs.h"

/* ---- frames ---- */
static u32 seq[FLOWS], ident[FLOWS];

static void hw_receive(u32 flow, bool data)
{
	u32 frame = hw_alloc(), most = v6 ? 1428 : 1448, mss = soaking ? 1 + get_random_u32_below(most) : most;
	u32 tcp = 32 + (data ? mss : 0), l2, len, *d;
	bool down = data != upload, far = slow && flow & 1;	/* towards the client, the second one */
	u8 *p = phys_to_virt(frame + 130), *eth = p + 8;
	struct ipv6hdr *ip6;
	struct tcphdr *th;
	struct iphdr *ip;
	__be32 *opt;
	__wsum sum;

	memset(p, 0, 8);
	l2 = front(eth, down, far ? second : client, tag_in);
	p[0] = 0x40 | l2;	/* what the switch says of the checksum, see grx500_rx_csum(): where IP starts, its length, TCP, good */
	p[1] = (v6 ? 10 : 5) << 3 | (v6 ? 2 : 0);
	p[2] = (down ? 15 : far ? 8 : client_ep) << 4;
	ip = (void *)(eth + l2);
	ip6 = (void *)(eth + l2);
	th = v6 ? (void *)(ip6 + 1) : (void *)(ip + 1);
	memset(ip, 0, (v6 ? 40 : 20) + 32);
	if (v6) {
		ip6->version = 6;
		ip6->payload_len = htons(tcp);
		ip6->nexthdr = IPPROTO_TCP;
		ip6->hop_limit = 60;
		ip6->saddr.s6_addr32[0] = ip6->daddr.s6_addr32[0] = htonl(0xfd000000);
		ip6->saddr.s6_addr32[3] = htonl(down ? 8 : 0x32);
		ip6->daddr.s6_addr32[3] = htonl(down ? 0x32 : 8);
	} else {
		ip->version = 4;
		ip->ihl = 5;
		ip->tot_len = htons(20 + tcp);
		ip->id = htons(ident[flow]);
		ip->frag_off = htons(IP_DF);
		ip->ttl = 60;
		ip->protocol = IPPROTO_TCP;
		ip->saddr = htonl(down ? 0x08080808 : 0xc0a80132);
		ip->daddr = htonl(down ? 0xc0a80132 : 0x08080808);
		ip->check = ip_fast_csum(ip, 5);
	}
	th->source = htons(down ? 443 : FLOW_PORT + flow);
	th->dest = htons(down ? FLOW_PORT + flow : 443);
	th->seq = htonl(data ? seq[flow] : 77);
	th->ack_seq = htonl(data ? 77 : seq[flow]);
	th->doff = 8;
	th->ack = 1;
	th->window = htons(2000);
	opt = (void *)(th + 1);
	opt[0] = htonl(0x0101080a);
	opt[1] = htonl(1000);
	opt[2] = htonl(2000);
	if (data) {
		memset(opt + 3, 0x5a + flow, mss);
		seq[flow] += mss;
		ident[flow]++;
	}
	sum = csum_partial(th, tcp, 0);
	th->check = v6 ? csum_ipv6_magic(&ip6->saddr, &ip6->daddr, tcp, IPPROTO_TCP, sum) :
			 csum_tcpudp_magic(ip->saddr, ip->daddr, tcp, IPPROTO_TCP, sum);
	len = l2 + (v6 ? 40 : 20) + tcp;
	d = rxq[rx_in++ % RXQ];
	d[0] = 0;
	d[1] = BIT(12);
	d[2] = (frame + 130) & ~7u;
	d[3] = BIT(29) | BIT(28) | (((frame + 130) & 7) << 23) | (len + 8);
	n_rx++;
}

/* The same frame, from a port that has no interface */
static void hw_receive_stray(void)
{
	u32 *d = rxq[rx_in % RXQ];

	hw_receive(0, false);
	((u8 *)phys_to_virt(d[2] | ((d[3] >> 23) & 7)))[2] = 3 << 4;
	n_rx--;
	n_stray++;
}

static noinline void burst(u32 frames, u32 flows)
{
	u32 i;

	local_bh_disable();	/* or a timer tick lets the poll run between two frames, on the same buffers */
	DEVICE_ON();
	feeding = true;
	for (i = 0; i < frames; i++) {
		hw_receive(i % flows, true);
		/* Of two frames in a row, one is of each client: an ACK for both */
		if ((i & 1) && !flood)
			hw_receive(slow ? (i >> 1) % flows : i % flows, false);
	}
	if (stray)
		hw_receive_stray();
	feeding = false;
	DEVICE_OFF();
	local_irq_disable();
	if (real_poll)
		FIRST_CORE();
	grx500_irq(0, dp);
	if (real_poll)
		OTHER_CORE();
	local_irq_enable();
	local_bh_enable();	/* the frames are received, bridged and sent here */
	for (i = 0; rx_in != rx_out && !WARN_ON_ONCE(i > 100); i++) {	/* a longer burst takes the kernel several rounds */
		local_bh_disable();
		local_bh_enable();
	}
}

static void set_gro(const char *name, bool on)
{
	struct net_device *d = dev_get_by_name(&init_net, name);

	if (!d)
		return;
	rtnl_lock();
	d->wanted_features = on ? d->wanted_features | NETIF_F_GRO : d->wanted_features & ~NETIF_F_GRO;
	netdev_update_features(d);
	rtnl_unlock();
	dev_put(d);
}

/* What tcpdump does to a frame: it takes a clone, then reads it, here while the original goes on */
static int tap(struct sk_buff *skb, struct net_device *dev, struct packet_type *pt, struct net_device *orig)
{
	n_seen += !!csum_fold(skb_checksum(skb, 0, skb->len, 0));
	kfree_skb(skb);
	return 0;
}
static struct packet_type tap_type = { .type = htons(ETH_P_ALL), .func = tap };

/* What a filter does: it reads the frame itself, and lets it go on */
static unsigned int peek(void *priv, struct sk_buff *skb, const struct nf_hook_state *state)
{
	n_seen += !!csum_fold(skb_checksum(skb, 0, skb->len, 0));
	return NF_ACCEPT;
}
static const struct nf_hook_ops peek_ops = { .hook = peek, .pf = NFPROTO_BRIDGE, .hooknum = NF_BR_FORWARD };

/* Every buffer is back in the hardware's list, once. */
static u32 buffers_lost(void)
{
	static u8 seen[FRAMES];
	u32 i, lost = 0;

	memset(seen, 0, sizeof(seen));
	for (i = free_out; i != free_in; i++)
		seen[(free_ring[i % FRAMES] - dp->pool_phys[0]) / 2048 % FRAMES]++;
	for (i = 0; i < FRAMES; i++)
		lost += seen[i] != 1;
	return lost;
}

/* The core that the hardware interrupts */
static int first_core_poll(struct napi_struct *napi, int budget)
{
	int done;

	FIRST_CORE();
	done = real_poll(napi, budget);
	OTHER_CORE();
	return done;
}

static int wlan_subif(struct net_device *d, const u8 *mac, u16 *subif);
static bool wlan_match(struct net_device *d, const u8 *src, u16 subif, u32 len);
#include "soak.h"
#include "shortcut.h"

/*
 * echo "BURSTS FRAMES FLOWS [words]" > /sys/module/fwd/parameters/run
 * Words: nogro (ethtool -K ... gro off on eth0, lan0 and lan1), csum (rx_csum=2), prefetch, short (the switches of T95),
 * prepare=N (copy_prepare), path=N (short_path), cut=N (shortcut), wifi (the client is on wlan9, not on lan1), up (the client sends),
 * spread (rx_spread): grx500_poll() runs on one core, all the rest on the other. This kernel has one processor, so both work
 * in turn: what each of them has to do is counted, not the time that they gain, nor the interrupt from one to the other.
 * noqueue is read by run.sh: eth0 without fq_codel.
 * v6 (IPv6), vlan (each frame has a VLAN tag).
 * To test rather than to measure: flood (the bridge sends each frame to lan1 and wlan9), tap (tcpdump), peek (a filter),
 * slow (half of the connections go to a second client, on wlan9, whose frames all wait until the end),
 * stray (a frame of a port without an interface in each burst), filter (the bridge filters VLANs: run.sh turns that on).
 * soak=SECONDS and events do something else: see soak.h and shortcut.h.
 */
static int run_set(const char *val, const struct kernel_param *kp)
{
	static char name[100];
	u32 bursts, frames, flows, i, path = 0, cut = 0, prepare = 0, cut_before;

	if (strlen(val) >= sizeof(name))
		return -EINVAL;

	if (sscanf(val, "%u %u %u", &bursts, &frames, &flows) != 3 || !frames || frames > 256 || !flows || flows > FLOWS)
		return -EINVAL;
	set_gro("eth0", !strstr(val, "nogro"));
	set_gro("lan0", !strstr(val, "nogro"));
	set_gro("lan1", !strstr(val, "nogro"));
	set_gro("wlan9", !strstr(val, "nogro"));
	grx500_rx_csum_mode = strstr(val, "csum") ? 2 : 0;
	rx_prefetch = strstr(val, "prefetch");
	tx_short_sync = strstr(val, "short");
	if (strstr(val, "prepare="))
		sscanf(strstr(val, "prepare="), "prepare=%u", &prepare);
	copy_prepare = prepare;
	if (strstr(val, "path="))
		sscanf(strstr(val, "path="), "path=%u", &path);
	if (strstr(val, "cut="))
		sscanf(strstr(val, "cut="), "cut=%u", &cut);
	client_ep = strstr(val, "wifi") ? 8 : 5;
	upload = strstr(val, "up");
	flood = strstr(val, "flood");
	v6 = strstr(val, "v6");
	tag_in = strstr(val, "vlan") ? 5 : 0;
	filtered = strstr(val, "filter");
	slow = strstr(val, "slow");
	stray = strstr(val, "stray");
	if (strstr(val, "tap"))
		dev_add_pack(&tap_type);
	if (strstr(val, "peek") && nf_register_net_hook(&init_net, &peek_ops))
		return -EINVAL;
	rtnl_lock();
	i = grx500_set_short_path(dp, path) ?: grx500_set_shortcut(dp, cut) ?: grx500_set_spread(dp, strstr(val, "spread") ? 1 : 0);
	rtnl_unlock();
	if (i)
		return -EINVAL;
	if (strstr(val, "soak="))
		return sscanf(strstr(val, "soak="), "soak=%u", &i) == 1 && soak(i, path, cut) ? 0 : -EIO;
	if (strstr(val, "events"))
		return events(cut) ? 0 : -EIO;
	if (strstr(val, "spread")) {
		real_poll = dp->napi.poll;
		dp->napi.poll = first_core_poll;
		OTHER_CORE();
	}
	for (i = 0; cut && i < 20; i++) {	/* the driver learns the ways. The client is new to the bridge */
		burst(frames, flows);
		msleep(20);
	}
	COUNT_START();		/* the caches fill up, and the plugin wakes up */
	msleep(20);		/* it sees the accesses of code translated after that */
	asm volatile(".set push\n.set noreorder\nsll $0, $0, 24\nlbu %0, 0(%1)\nlbu %0, 0(%2)\n.set pop" : "=&r" (i) :
		     "r" (phys_to_virt(dp->pool_phys[0])), "r" (phys_to_virt(dp->pool_phys[0]) + FRAMES * 2048 - 1));
	for (i = 0; i < 40; i++) {
		burst(frames, flows);
		if (!(i & 7))
			msleep(20);
	}
	msleep(20);		/* ksoftirqd may still hold some of them */
	COUNT_STOP();
	n_rx = n_data = n_ack = n_bad = n_read = n_write = n_first[0] = n_first[1] = 0;
	cut_before = dp->cut_short;
	if (slow)
		netif_stop_queue(wlan9);
	COUNT_START();
	for (i = 0; i < bursts; i++) {
		burst(frames, flows);
		cond_resched();
	}
	msleep(20);
	COUNT_STOP();
	if (slow) {
		/* Its data waits, nothing else does */
		pr_info("fwd: slow client: %u frames wait, %d of them in buffers of the hardware, %d copied for want of room\n",
			n_rx - n_data - n_ack, atomic_read(&dp->lent), atomic_read(&dp->loans_refused));
		n_bad += n_rx - n_data - n_ack != bursts * frames / (upload ? 4 : 2);
		netif_wake_queue(wlan9);
		for (i = 0; i < 300 && n_rx != n_data + n_ack; i++)
			msleep(10);
	}
	pr_info("fwd: %s\n", strim(strcpy(name, val)));
	pr_info("fwd: frames=%u flows=%u in=%u data=%u ack=%u bad=%u reads=%u writes=%u left=%u\n", frames, flows, n_rx,
		n_data, n_ack, n_bad, n_read, n_write, rx_in - rx_out);
	pr_info("fwd: first core reads=%u writes=%u\n", n_first[0], n_first[1]);
	pr_info("fwd: %u of the %u frames took the shortcut, the bridge was asked %u times\n", dp->cut_short - cut_before, n_rx, dp->asked);
	pr_info("fwd: buffers lost=%u, lent %u times, %d still lent, %u sent as they were, %u seen by others\n", buffers_lost(),
		atomic_read(&dp->loans_made), atomic_read(&dp->lent), dp->loans_sent, n_seen);
	if (stray) {
		struct rtnl_link_stats64 st;

		dev_get_stats(eth0, &st);
		pr_info("fwd: %u frames of a port without an interface, %llu counted\n", n_stray, st.rx_nohandler);
	}
	return 0;
}
static const struct kernel_param_ops run_ops = { .set = run_set };
module_param_cb(run, &run_ops, NULL, 0200);

/* ---- a switch with two sockets, as DSA wants it ---- */
static enum dsa_tag_protocol sw_proto(struct dsa_switch *ds, int port, enum dsa_tag_protocol mp)
{
	return DSA_TAG_PROTO_GRX500;
}

static int sw_setup(struct dsa_switch *ds)
{
	return 0;
}

static int sw_phy_read(struct dsa_switch *ds, int port, int reg)
{
	static const u16 regs[32] = {
		[MII_BMCR] = BMCR_ANENABLE | BMCR_FULLDPLX | BMCR_SPEED1000, [MII_BMSR] = 0x796d,
		[MII_PHYSID1] = 0x1234, [MII_PHYSID2] = 0x5670, [MII_ADVERTISE] = 0x01e1, [MII_LPA] = 0xcde1,
		[MII_EXPANSION] = 0x000f, [MII_CTRL1000] = 0x0300, [MII_STAT1000] = 0x7800, [MII_ESTATUS] = 0x3000,
	};

	/* soak.h: the link of lan0 is down for a moment */
	if (soaking && port == 1 && reg == MII_BMSR && time_before(jiffies, link_until))
		return regs[reg] & ~(BMSR_LSTATUS | BMSR_ANEGCOMPLETE);
	return reg < 32 ? regs[reg] : 0;
}

static int sw_phy_write(struct dsa_switch *ds, int port, int reg, u16 val)
{
	return 0;
}

static void sw_caps(struct dsa_switch *ds, int port, struct phylink_config *config)
{
	bitmap_fill(config->supported_interfaces, PHY_INTERFACE_MODE_MAX);
	__clear_bit(PHY_INTERFACE_MODE_NA, config->supported_interfaces);
	config->mac_capabilities = ~0;
}

static struct phylink_pcs *sw_pcs(struct dsa_switch *ds, int port, phy_interface_t interface)
{
	return NULL;
}

/* As grx500-dsa.c: port 1, behind the right switch, stays out of what the left switch forwards on its own */
static int sw_join(struct dsa_switch *ds, int port, struct dsa_bridge bridge, bool *tx_fwd_offload,
		   struct netlink_ext_ack *extack)
{
	if (port <= 1)
		return -EOPNOTSUPP;
	*tx_fwd_offload = true;
	return 0;
}

static void sw_leave(struct dsa_switch *ds, int port, struct dsa_bridge bridge)
{
}

/* grx500-dsa.c has none of these, so that DSA refuses "isolated" and the like. shortcut.h wants to see what they do */
static int sw_flags(struct dsa_switch *ds, int port, struct switchdev_brport_flags flags, struct netlink_ext_ack *extack)
{
	return 0;
}

static const struct dsa_switch_ops sw_ops = {
	.get_tag_protocol = sw_proto,
	.port_pre_bridge_flags = sw_flags,
	.port_bridge_flags = sw_flags,
	.setup = sw_setup,
	.phy_read = sw_phy_read,
	.phy_write = sw_phy_write,
	.phylink_get_caps = sw_caps,
	.phylink_mac_select_pcs = sw_pcs,
	.port_bridge_join = sw_join,
	.port_bridge_leave = sw_leave,
};

static int sim_open(struct net_device *d)
{
	return 0;
}

static bool noqueue;
module_param(noqueue, bool, 0400);
MODULE_PARM_DESC(noqueue, "eth0 sends without a queueing discipline, as the ports already do");

/* ---- a Wi-Fi interface, with DirectConnect ---- */
static int wlan_subif(struct net_device *d, const u8 *mac, u16 *subif)
{
	*subif = 3;
	return 0;
}

static bool wlan_match(struct net_device *d, const u8 *src, u16 subif, u32 len)
{
	return ether_addr_equal(src, slow ? second : client);
}

static netdev_tx_t wlan_xmit(struct sk_buff *skb, struct net_device *d)
{
	if (grx500_dcdp_xmit(&dp->dcdp_ports[0], 3, skb) == -EBUSY)
		dev_kfree_skb_any(skb);
	return NETDEV_TX_OK;
}

static const struct net_device_ops wlan_ops = { .ndo_open = sim_open, .ndo_start_xmit = wlan_xmit };

static int wlan_create(struct device *dev)
{
	wlan9 = alloc_etherdev(0);
	if (!wlan9)
		return -ENOMEM;
	strscpy(wlan9->name, "wlan9", IFNAMSIZ);
	wlan9->netdev_ops = &wlan_ops;
	wlan9->hw_features |= NETIF_F_SG;	/* as wave600_vif_create() */
	wlan9->tx_queue_len = 10240;		/* "slow": run.sh gives it a queue that drops nothing by itself */
	eth_hw_addr_set(wlan9, "\x02\0\0\0\0\x99");
	SET_NETDEV_DEV(wlan9, dev);
	dp->dcdp_ports[0].ep_id = GRX500_DCDP_EP_WLAN0;
	dp->dcdp_ports[0].active = true;
	return register_netdev(wlan9) ?: grx500_dcdp_bind_netdev(&dp->dcdp_ports[0], wlan9, wlan_subif, wlan_match);
}

static const struct net_device_ops eth0_ops = {
	.ndo_open = sim_open,
	.ndo_start_xmit = grx500_xmit,
	.ndo_get_stats64 = grx500_get_stats64,
	.ndo_set_mac_address = eth_mac_addr,
};

static struct dsa_chip_data chip;

static int fwd_probe(struct platform_device *pdev)
{
	struct dsa_switch *ds;
	int i, ret;

	dp = kzalloc(sizeof(*dp), GFP_KERNEL);
	pool = alloc_pages(GFP_KERNEL, 10);
	eth0 = alloc_etherdev(sizeof(void *));
	ds = devm_kzalloc(&pdev->dev, sizeof(*ds), GFP_KERNEL);
	if (!dp || !pool || !eth0 || !ds)
		return -ENOMEM;
	dma_set_mask_and_coherent(&pdev->dev, DMA_BIT_MASK(32));
	dp->dev = &pdev->dev;
	spin_lock_init(&dp->tx_lock);
	u64_stats_init(&dp->tx_syncp);
	mutex_init(&dp->dcdp_lock);
	timer_setup(&dp->tx_wake_timer, grx500_tx_wake_timer_cb, 0);
	for (i = 0; i < GRX500_RESOURCE_COUNT; i++)
		dp->base[i] = (void __iomem *)vzalloc(grx500_layout[i].size);
	dp->pool_phys[0] = page_to_phys(pool);
	dp->pool_size[0] = PAGE_SIZE << 10;
	split_page(pool, 10);	/* as the reserved memory of the i29: each page has its own count, which never reaches 0 */
	for (i = 0; i < 1 << 10; i++)
		SetPageReserved(pool + i);
	for (i = 0; i < FRAMES; i++)
		hw_free(dp->pool_phys[0] + i * 2048);

	strscpy(eth0->name, "eth0", IFNAMSIZ);
	eth0->netdev_ops = &eth0_ops;
	eth0->pcpu_stat_type = NETDEV_PCPU_STAT_TSTATS;
	eth0->max_mtu = 1536;
	eth0->features &= ~(NETIF_F_SG | NETIF_F_HW_CSUM | NETIF_F_TSO);
	eth_hw_addr_set(eth0, "\x02\0\0\0\0\x29");
	SET_NETDEV_DEV(eth0, &pdev->dev);
	*(struct grx500_datapath **)netdev_priv(eth0) = dp;
	dp->ndev = eth0;
	netif_napi_add(eth0, &dp->napi, grx500_poll);
	napi_enable(&dp->napi);
	dp->started = true;
	g_grx500_dp = dp;
	if (noqueue)
		eth0->priv_flags |= IFF_NO_QUEUE;
	ret = register_netdev(eth0) ?: wlan_create(&pdev->dev);
	if (ret)
		return ret;

	chip.netdev[0] = &eth0->dev;
	chip.port_names[0] = "cpu";
	chip.port_names[1] = "lan0";
	chip.port_names[5] = "lan1";
	pdev->dev.platform_data = &chip;
	ds->dev = &pdev->dev;
	ds->num_ports = 6;
	ds->ops = &sw_ops;
	ret = dsa_register_switch(ds);
	pr_info("fwd: switch registered: %d\n", ret);
	/* as grx500_datapath_probe() */
	dp->netdev_nb.notifier_call = grx500_netdev_event;
	dp->fdb_nb.notifier_call = dp->bridge_nb.notifier_call = grx500_bridge_event;
	return ret ?: register_netdevice_notifier(&dp->netdev_nb) ?: register_switchdev_notifier(&dp->fdb_nb) ?:
	       register_switchdev_blocking_notifier(&dp->bridge_nb);
}

/* The PHY code wants a device that has a driver */
static struct platform_driver fwd_driver = { .probe = fwd_probe, .driver.name = "fwd" };

static int __init fwd_init(void)
{
	platform_device_register_simple("fwd", -1, NULL, 0);
	return platform_driver_register(&fwd_driver);
}
module_init(fwd_init);
MODULE_DESCRIPTION("Forwarding between two simulated sockets of the i29, to be measured");
MODULE_LICENSE("GPL");
