// SPDX-License-Identifier: GPL-2.0-only
/*
 * Runs the whole real grx500-datapath.c on a PC kernel, with simulated registers.
 * It proves what the driver does with frames, buffers and counters. It says nothing of the speed on the router, nor of
 * what the real switch answers. Built as grx500_datapath.ko, so that the paths of the bench procedure exist here too.
 */
#include <linux/delay.h>
#include <linux/dma-mapping.h>
#include <linux/etherdevice.h>
#include <linux/fs.h>
#include <linux/if_vlan.h>
#include <linux/io.h>
#include <linux/iopoll.h>
#include <linux/kasan.h>
#include <linux/kthread.h>
#include <linux/module.h>
#include <linux/of_reserved_mem.h>
#include <linux/platform_device.h>
#include <linux/prandom.h>
#include <linux/prefetch.h>
#include <linux/random.h>
#include <linux/rtnetlink.h>
#include <net/checksum.h>
#include <net/dsa.h>
#include <net/ip.h>
#include <net/ip6_checksum.h>

static int failed;
#define CHECK(cond) do { \
	bool ok_ = (cond); \
	pr_info("TEST %s %s\n", ok_ ? "ok  " : "FAIL", #cond); \
	if (!ok_) \
		failed++; \
} while (0)

static u32 sim_readl(const volatile void __iomem *addr);
static void sim_writel(u32 val, volatile void __iomem *addr);
static void sim_sync(phys_addr_t addr, size_t size);
static void sim_sync_cpu(phys_addr_t addr, size_t size);
static void sim_prefetch(const void *p);
static void sim_prepare(unsigned long line);
static struct reserved_mem sim_rmem[2];
static int sim_rmem_next;

/* A PC does not shift the IP header to a multiple of 4 as MIPS does, and the driver refuses such frames */
static bool no_memory;
static struct sk_buff *sim_alloc_skb(struct napi_struct *napi, u32 len)
{
	struct sk_buff *skb = no_memory ? NULL : napi_alloc_skb(napi, len + 2);

	if (skb)
		skb_reserve(skb, 2);
	return skb;
}

/* What the driver says of the checksum, before the stack verifies it on its own */
static int handed;
static gro_result_t sim_gro_receive(struct napi_struct *napi, struct sk_buff *skb)
{
	WRITE_ONCE(handed, skb->ip_summed);
	return napi_gro_receive(napi, skb);
}

#undef __raw_readl
#undef __raw_writel
#undef dma_sync_single_for_device
#undef dma_sync_single_for_cpu
#undef prefetch
#undef module_platform_driver
#define __raw_readl sim_readl
#define __raw_writel sim_writel
#define dma_sync_single_for_device(dev, addr, size, dir) sim_sync(addr, size)
#define dma_sync_single_for_cpu(dev, addr, size, dir) sim_sync_cpu(addr, size)
#define prefetch(p) sim_prefetch(p)
#define grx500_prepare_line(line) sim_prepare(line)
#define napi_alloc_skb(napi, len) sim_alloc_skb(napi, len)
#define napi_gro_receive(napi, skb) sim_gro_receive(napi, skb)
#define of_parse_phandle(np, name, i) (sim_rmem_next = (i), (struct device_node *)NULL + 1)
#define of_node_put(np) do { } while (0)
#define of_reserved_mem_lookup(np) (&sim_rmem[sim_rmem_next])
#undef NET_IP_ALIGN
#define NET_IP_ALIGN 2			/* as on MIPS */
#define dsa_ptr ml_priv			/* this kernel is without DSA */
#define offload_fwd_mark no_fcs
#define module_platform_driver(drv) static struct platform_driver *real_driver = &(drv)
#include "driver.c"
#undef __raw_readl
#undef __raw_writel

#define POOL_ORDER	10
#define POOL_SIZE	(PAGE_SIZE << POOL_ORDER)
#define FRAMES		(POOL_SIZE / 2048)

static struct grx500_datapath *dp;
static struct net_device *wired, *wlan, *lan0;
static struct page *pool;
static u32 free_frames[FRAMES], n_free, twice;
static bool hw_owns[FRAMES];
static DEFINE_SPINLOCK(sim_lock);

/* The received frames that wait at the load spreader */
#define RING 64
static u32 ls_ring[RING][4], ls_head, ls_tail;
static struct sk_buff *got;
static u32 tx_desc[4], tx_count;
static atomic_t wrong_port;
static size_t sync_size;
static phys_addr_t sync_addr;
static const u8 *pf_start, *pf_end;
static u32 pf_count, pf_outside;

/* The queue manager: its tables, and what becomes of a frame that the CPU sends */
#define QUEUES 48
static u32 qtht[QUEUES][5], qoct[QUEUES][3], qdct[QUEUES][4], epdt[72][4];
static u32 q_buf[QUEUES][2048], q_len[QUEUES];
static u32 green_at_risk;	/* green frames sent where the queue drops some at random */
static u32 port15[2];		/* sent by lan0: without the mark "redirect", with it */
static bool no_buffers;		/* the hardware has none left */
static bool model;
static bool sending;		/* short_path.h: frames leave at once, after a look at what they hold */
static void send_now(void);

/* ---- simulated hardware ---- */
static bool in_block(const volatile void __iomem *addr, int id, u32 *off)
{
	const void *base = (const void *)dp->base[id];

	if ((const void *)addr < base || (const void *)addr >= base + grx500_layout[id].size)
		return false;
	*off = (const void *)addr - base;
	return true;
}

static u32 ls_waiting(void)
{
	return smp_load_acquire(&ls_head) - smp_load_acquire(&ls_tail);
}

/* Closes memory to the CPU, or opens it again: KASAN reports whoever reads or writes what is closed */
static void gate(const void *p, size_t size, bool closed)
{
#ifdef CONFIG_KASAN
	__memset(kasan_mem_to_shadow(p), closed ? 0xff : 0, size >> KASAN_SHADOW_SCALE_SHIFT);
#endif
}

/* A buffer of the hardware holds garbage and is closed */
static void own(u32 frame, bool hw)
{
	u32 i = (frame - (u32)page_to_phys(pool)) / 2048;
	void *p = phys_to_virt(frame & ~2047u);

	twice += hw_owns[i] == hw;	/* given back twice, or taken twice */
	if (hw)
		__memset(p, 0xa5, 2048);
	gate(p, 2048, hw);
	hw_owns[i] = hw;
}

static u32 sim_readl(const volatile void __iomem *addr)
{
	const u32 ls = GRX500_RX_LS_PORT * GRX500_LS_PORT_STRIDE;
	unsigned long flags;
	u32 off, val;

	/* Every table command is done at once */
	if (in_block(addr, GRX500_TMU, &off) &&
	    (off == GRX500_TMU_QMTC || off == GRX500_TMU_EPMTC || off == GRX500_TMU_PPTC || off == GRX500_TMU_SBITC ||
	     off == GRX500_TMU_SBOTC || off == GRX500_TMU_TBSTC || off == GRX500_TMU_CFGCMD))
		return ~0u;
	if (in_block(addr, GRX500_LS, &off)) {
		if (off == ls + GRX500_LS_PORT_STATUS)
			return min(ls_waiting(), 15u) << 7;
		if (off >= ls && off < ls + 16) {
			val = ls_ring[ls_tail % RING][(off - ls) / 4];
			if (off == ls + 12)
				smp_store_release(&ls_tail, ls_tail + 1);	/* reading DW3 takes the frame */
			return val;
		}
	}
	if (in_block(addr, GRX500_EQM, &off) && off == GRX500_EQM_CPU_NEW_SPTR) {
		spin_lock_irqsave(&sim_lock, flags);
		val = n_free && !READ_ONCE(no_buffers) ? free_frames[--n_free] : 0xfffff800;
		if (val != 0xfffff800)
			own(val, false);
		spin_unlock_irqrestore(&sim_lock, flags);
		return val;
	}
	return *(const volatile u32 *)addr;
}

static void sim_free(u32 frame)
{
	unsigned long flags;

	spin_lock_irqsave(&sim_lock, flags);
	own(frame, true);
	if (n_free < FRAMES)
		free_frames[n_free++] = frame;
	spin_unlock_irqrestore(&sim_lock, flags);
}

static void bump(int block, u32 off)
{
	(*(u32 *)(dp->base[block] + off))++;
}

/* What waits in this queue, and in all of them together */
static void queue_count(u32 q)
{
	u32 i, all = 0;

	qoct[q][1] = q_len[q];
	for (i = 0; i < QUEUES; i++)
		all += q_len[i];
	*(u32 *)(dp->base[GRX500_TMU] + GRX500_TMU_GOCCR) = all;
}

/*
 * A frame without a colour is dropped when its queue already holds QTTH0 x 8 buffers, a green one when it holds MATH0 x 8
 * (our reading of the vendor's header). From MITH0 x 8 on, the real one also drops some green frames, at random.
 */
static void queue_frame(u32 ep, u32 frame, u32 colour)
{
	u32 q = ep == 8 ? 36 : ep == 15 ? 28 : 15 + ep;

	/* The mark of the tag driver, for the counters of the switch. The address of a buffer leaves room for it */
	if (ep == 15)
		frame |= !!(((u8 *)phys_to_virt(tx_desc[2] | ((tx_desc[3] >> 23) & 7)))[4] & 0x40);
	green_at_risk += colour && q_len[q] >= (qtht[q][1] & 0xfff) * 8;
	if (q_len[q] >= (qtht[q][colour ? 2 : 4] & 0xfff) * 8) {
		qdct[q][colour]++;
		sim_free(frame & ~2047u);
		return;
	}
	q_buf[q][q_len[q]++] = frame;
	queue_count(q);
	bump(GRX500_QEQCNT, q * 4);
}

static void queue_drain(u32 q)
{
	while (q_len[q]) {
		u32 frame = q_buf[q][--q_len[q]];

		if (q == 28)
			port15[frame & 1]++;
		sim_free(frame & ~2047u);
		bump(GRX500_QDQCNT, q * 4);
	}
	queue_count(q);
}

static void table(u32 val, u32 write, u32 read, u32 *row, u32 reg, u32 words)
{
	u32 *regs = (u32 *)(dp->base[GRX500_TMU] + reg);

	if (val & write)
		memcpy(row, regs, words * 4);
	if (val & read)
		memcpy(regs, row, words * 4);
}

static void sim_writel(u32 val, volatile void __iomem *addr)
{
	u32 off, n = val & 0xff;

	*(volatile u32 *)addr = val;
	if (in_block(addr, GRX500_DQM, &off) && off % GRX500_CBM_CPU_PORT_STRIDE == GRX500_DQM_CPU_PTR_RTN % GRX500_CBM_CPU_PORT_STRIDE) {
		/* Port 0, as before the patches, until several processors may do it at once: then each its own */
		u32 cpu = READ_ONCE(dp->own_ports) ? raw_smp_processor_id() : 0;

		if (off != GRX500_DQM_CPU_PTR_RTN + cpu * GRX500_CBM_CPU_PORT_STRIDE)
			atomic_inc(&wrong_port);
		sim_free(val);
	}
	if (in_block(addr, GRX500_EQM, &off) && off >= GRX500_EQM_CPU_DESC && off < GRX500_EQM_CPU_DESC + 16) {
		tx_desc[(off - GRX500_EQM_CPU_DESC) / 4] = val;
		if (off == GRX500_EQM_CPU_DESC + 12) {
			tx_count++;
			bump(GRX500_EQM, GRX500_EQM_CPU_EQPC);
			if (sending)
				send_now();
			else if (model)
				queue_frame((tx_desc[1] >> 8) & 0xf, tx_desc[2] & ~2047u, (tx_desc[1] >> 12) & 3);
		}
	}
	if (in_block(addr, GRX500_TMU, &off) && off == GRX500_TMU_QMTC && n < QUEUES) {
		table(val, GRX500_TMU_QMTC_QTW, 0, qtht[n], GRX500_TMU_QTHT, 5);
		table(val, GRX500_TMU_QMTC_QOW, GRX500_TMU_QMTC_QOR, qoct[n], GRX500_TMU_QOCT, 3);
		table(val, GRX500_TMU_QMTC_QDW, GRX500_TMU_QMTC_QDR, qdct[n], GRX500_TMU_QDCT, 4);
	}
	if (in_block(addr, GRX500_TMU, &off) && off == GRX500_TMU_EPMTC && n < 72)
		table(val, GRX500_TMU_EPMTC_EDW, GRX500_TMU_EPMTC_EDR, epdt[n], GRX500_TMU_EPDT, 4);
}

static void sim_sync(phys_addr_t addr, size_t size)
{
	WRITE_ONCE(sync_addr, addr);
	WRITE_ONCE(sync_size, size);
}

/* The processor may read these lines of a received frame, which feed() has closed */
static void sim_sync_cpu(phys_addr_t addr, size_t size)
{
	phys_addr_t from = round_down(addr, 32);

	gate(phys_to_virt(from), round_up(addr + size, 32) - from, false);
}

static void sim_prefetch(const void *p)
{
	pf_count++;
	if ((const u8 *)p < pf_start || (const u8 *)p >= pf_end)
		pf_outside++;
}

/* As the processor does it: the line is in the cache, and what it held is lost */
static u32 prepared;
static void sim_prepare(unsigned long line)
{
	prepared++;
	memset((void *)line, 0xee, L1_CACHE_BYTES);
}

/* ---- the other modules of the port ---- */
static u32 qmap_calls, qmap_bypass, bm_mask;
int grx500_gswip_prepare_pmac(struct mii_bus *b, bool r) { return 0; }
int grx500_gswip_prepare_pce(struct mii_bus *b, bool r) { return 0; }
int grx500_gswip_enable_port(struct mii_bus *b, bool r, u8 p) { return 0; }
int grx500_gswip_disable_port(struct mii_bus *b, bool r, u8 p) { return 0; }
const char grx500_gswip_rmon_names[GRX500_GSWIP_RMON_STATS][ETH_GSTRING_LEN] = {
	[2] = "gswip_tx_unicast", [4] = "gswip_tx_drop", [5] = "gswip_rx_tail_drop", [17] = "gswip_rx_pause",
	[18] = "gswip_tx_redirect", [19] = "gswip_tx_redirect_drop",
};
static struct mii_bus *sim_switch;	/* its counters can be read */
int grx500_gswip_get_rmon_stats(struct mii_bus *b, bool r, u8 p, u64 s[GRX500_GSWIP_RMON_STATS])
{
	static const u64 cable[GRX500_GSWIP_RMON_STATS] = { [1] = 20, [3] = 4000, [5] = 7, [11] = 600000, [17] = 9 };
	static const u64 inner[GRX500_GSWIP_RMON_STATS] = { [0] = 1, [2] = 3, [4] = U32_MAX, [10] = 1 };

	if (!b || b != sim_switch)
		return -ENODEV;
	memset(s, 0, sizeof(cable));
	if (p == (r ? 15 : 2))
		memcpy(s, r ? cable : inner, sizeof(cable));
	if (r && p == 15) {
		s[2] = port15[0];	/* the counters of the port pass over the mark: test_gswip.py */
		s[18] = port15[1];
	}
	return 0;
}
int grx500_gswip_show_state(struct mii_bus *b, bool r, char *buf, int len)	/* the real one: test_gswip.py */
{
	return b ? sysfs_emit_at(buf, len, "%s\n", r ? "right" : "left") : 0;
}
void grx500_kernel_phys_range(phys_addr_t *start, phys_addr_t *end) { *start = *end = 0x20000000; }
int grx500_gswip_configure_wlan_port(struct mii_bus *b, u8 p, u8 c) { return 0; }
int grx500_gswip_set_queue_port(struct mii_bus *b, bool r, u8 port, u8 tc, u8 queue, u8 redirect_port, bool bypass)
{
	qmap_calls++;
	/* Bypassed frames leave by queue 31 to port 15, the others go back to the CPU's port 0 by queue 30 */
	if (r && port == 15 && queue == (bypass ? 31 : 30) && redirect_port == (bypass ? 15 : 0))
		qmap_bypass += bypass;
	else
		failed++;
	return 0;
}
int grx500_gswip_set_pmac_bm(struct mii_bus *b, bool r, u8 ch, u16 rx, u32 tx) { bm_mask = tx; return 0; }
int grx500_gswip_get_rmon_redirect(struct mii_bus *b, u32 cnt[4]) { return 0; }
#include "stubs.h"

/* ---- frames ---- */
static rx_handler_result_t capture(struct sk_buff **pskb)
{
	kfree_skb(got);
	got = skb_copy(*pskb, GFP_ATOMIC);
	kfree_skb(*pskb);
	return RX_HANDLER_CONSUMED;
}

/* An Ethernet frame waits for the driver, as the hardware leaves it. @port: 5, 15 (cables) or 8 (Wi-Fi) */
static bool feed(const u8 *eth, u32 len, u8 port, u8 pmac0, u8 pmac1, u32 dw1)
{
	u32 obs, *desc = ls_ring[ls_head % RING];
	phys_addr_t frame;
	u8 *p;

	if (ls_waiting() == RING || grx500_cbm_cpu_alloc_standard(dp, 0, &frame, &obs))
		return false;
	p = phys_to_virt(frame + 130);
	memset(p, 0, 8);
	p[0] = pmac0;
	p[1] = pmac1;
	p[2] = port << 4;
	memcpy(p + 8, eth, len);
	gate(phys_to_virt(frame), 2048, true);
	pf_start = p;
	pf_end = p + 8 + len;
	desc[0] = 0;
	desc[1] = dw1;
	desc[2] = (frame + 130) & ~7u;
	desc[3] = BIT(29) | BIT(28) | (((frame + 130) & 7) << 23) | (len + 8);
	smp_store_release(&ls_head, ls_head + 1);
	return true;
}

static void kick(void)
{
	local_bh_disable();
	napi_schedule(&dp->napi);
	local_bh_enable();
}

/* The same, and waits until the driver has given the buffer back */
static bool receive(const u8 *eth, u32 len, u8 port, u8 pmac0, u8 pmac1, u32 dw1)
{
	unsigned int i;
	u32 before = n_free;

	kfree_skb(got);
	got = NULL;
	handed = -1;
	if (!feed(eth, len, port, pmac0, pmac1, dw1))
		return false;
	kick();
	for (i = 0; i < 2000 && (ls_waiting() || READ_ONCE(n_free) != before); i++)
		usleep_range(20, 50);
	napi_synchronize(&dp->napi);
	return n_free == before;
}

static u32 make_frame(u8 *f, u8 type, bool vlan, u32 payload, bool corrupt)
{
	u32 ip = vlan ? 18 : 14, l4 = ip + (type < 2 ? 20 : 40), hl = type & 1 ? 8 : 20, i;
	u16 l4len = hl + payload, *sum = (u16 *)(f + l4 + (type & 1 ? 6 : 16));
	u8 proto = type & 1 ? IPPROTO_UDP : IPPROTO_TCP;

	memset(f, 0, l4 + hl);
	memcpy(f, "\x02\0\0\0\0\x01\x02\0\0\0\0\x02", 12);
	if (vlan)
		memcpy(f + 12, "\x81\0\0\x05", 4);
	put_unaligned_be16(type < 2 ? ETH_P_IP : ETH_P_IPV6, f + ip - 2);
	for (i = 0; i < payload; i++)
		f[l4 + hl + i] = get_random_u8();
	if (type < 2) {
		f[ip] = 0x45;
		put_unaligned_be16(20 + l4len, f + ip + 2);
		f[ip + 9] = proto;
		memcpy(f + ip + 12, "\x0a\0\0\x01\x0a\0\0\x02", 8);
		put_unaligned(csum_tcpudp_magic(get_unaligned((__be32 *)(f + ip + 12)), get_unaligned((__be32 *)(f + ip + 16)),
						l4len, proto, csum_partial(f + l4, l4len, 0)), sum);
	} else {
		struct in6_addr a[2];

		f[ip] = 0x60;
		put_unaligned_be16(l4len, f + ip + 4);
		f[ip + 6] = proto;
		f[ip + 8] = 0xfd;
		f[ip + 24] = 0xfd;
		f[ip + 39] = 1;
		memcpy(a, f + ip + 8, sizeof(a));
		put_unaligned(csum_ipv6_magic(&a[0], &a[1], l4len, proto, csum_partial(f + l4, l4len, 0)), sum);
	}
	if (corrupt)
		f[l4 + hl + payload / 2] ^= 0x40;
	return l4 + l4len;
}

/* The counters of rx_csum, over all processors */
static struct grx500_rx_csum_stats csum_sum(void)
{
	struct grx500_rx_csum_stats sum = {};
	u32 *to = (u32 *)&sum, i;
	int cpu;

	for_each_possible_cpu(cpu)
		for (i = 0; i < sizeof(sum) / 4; i++)
			to[i] += ((u32 *)per_cpu_ptr(&grx500_rx_csum_stats, cpu))[i];
	return sum;
}

static void csum_mode(const char *m)
{
	struct device_attribute *a = &dev_attr_rx_csum;

	CHECK(a->store(dp->dev, a, m, strlen(m)) > 0);
}

/* ---- tests ---- */
static void test_copy(u8 *f)
{
	u32 len, bad = 0, lost = 0, p, free = n_free, short_pf = 0;

	for (p = 0; p < 2; p++) {
		rx_prefetch = p;
		pf_count = pf_outside = 0;
		for (len = 60; len <= 1600; len += len < 400 ? 1 : 37) {
			get_random_bytes(f, len);
			/* Not a VLAN tag, which the kernel would take off: on eth0 the type is read behind the PMAC header */
			f[4] = f[12] = 0x88;
			f[5] = f[13] = 0xb5;
			if (!receive(f, len, len & 1 ? 8 : 5, 0, 0, 0))
				lost++;
			/* The Wi-Fi interface gets the bare frame, the conduit gets it behind the 8 bytes of the PMAC header */
			if (!got || got->len + ETH_HLEN != len + (len & 1 ? 0 : 8) ||
			    memcmp(skb_mac_header(got) + (len & 1 ? 0 : 8), f, len))
				bad++;
		}
		if (p)
			short_pf = pf_count;
		else
			CHECK(pf_count == 0);
	}
	rx_prefetch = false;
	CHECK(!bad);
	CHECK(!lost);
	CHECK(short_pf > 1000);
	CHECK(!pf_outside);
	CHECK(n_free == free);
}

/* The lines from end to end in @len bytes at @data */
static u32 whole_lines(const void *data, u32 len)
{
	unsigned long from = ALIGN((unsigned long)data, L1_CACHE_BYTES), to = round_down((unsigned long)data + len, L1_CACHE_BYTES);

	return to > from ? (to - from) / L1_CACHE_BYTES : 0;
}

/* copy_prepare: a frame is the same, nothing next to it changes, and each line that it fills is prepared once */
static void test_prepare(u8 *f)
{
	u32 level, len, at, n, free = n_free, bad = 0, beside = 0, count = 0, lost = 0;
	u8 *room = kmalloc(2048, GFP_KERNEL | __GFP_NOFAIL);

	for (level = 0; level < 3; level++) {
		copy_prepare = level;
		/* The function alone: each length, from each place in a line */
		for (at = 0; at < L1_CACHE_BYTES; at += level ? 1 : 7) {
			for (len = 0; len <= 260; len++) {
				memset(room, 0x5a, 512);
				prepared = 0;
				grx500_copy_prepare(room + 64 + at, len, 1);
				count += prepared != (level ? whole_lines(room + 64 + at, len) : 0);
				beside += memchr_inv(room, 0x5a, 64 + at) || memchr_inv(room + 64 + at + len, 0x5a, 512 - 64 - at - len);
			}
		}
		/* Sent frames: what own() put in the buffer in front of and behind the frame stays */
		for (n = 0; n < 160; n++) {
			bool wifi = n & 1;
			struct sk_buff *skb;
			u32 want, had = tx_count;
			u8 *buf = phys_to_virt(free_frames[n_free - 1]), *d;

			/* The headers of the PMAC and of Ethernet, or the second alone */
			len = (wifi ? 14 : 22) + (n < 100 ? n : n * 9);
			want = max(len, wifi ? 60u : 68u);
			skb = alloc_skb(len + 64, GFP_KERNEL | __GFP_NOFAIL);
			d = skb_put(skb, len);
			get_random_bytes(d, len);
			put_unaligned_be32(0x80, d);
			d[6] = 0x80;	/* PMAC port map: 15 */
			d[7] = 0;
			skb_get(skb);
			prepared = 0;
			if (wifi) {
				grx500_dcdp_xmit(&dp->dcdp_ports[0], 0x123, skb);
			} else {
				local_bh_disable();
				grx500_xmit(skb, wired);
				local_bh_enable();
			}
			d = phys_to_virt(tx_desc[2] | ((tx_desc[3] >> 23) & 7));
			bad += tx_count != had + 1 || (tx_desc[3] & 0xffff) != want || memcmp(d, skb->data, len) || memchr_inv(d + len, 0, want - len);
			beside += d < buf || d + want > buf + 2048 || memchr_inv(buf, 0xa5, d - buf) ||
				  memchr_inv(d + want, 0xa5, buf + 2048 - d - want);
			count += prepared != (level ? whole_lines(d, want) : 0);
			sim_free(tx_desc[2] & ~2047u);
			kfree_skb(skb);
		}
		/* Received frames */
		for (len = 60; len <= 1600; len += len < 200 ? 1 : 37) {
			get_random_bytes(f, len);
			f[4] = f[12] = 0x88;
			f[5] = f[13] = 0xb5;
			prepared = 0;
			lost += !receive(f, len, len & 1 ? 8 : 5, 0, 0, 0);
			bad += !got || got->len + ETH_HLEN != len + (len & 1 ? 0 : 8) || memcmp(skb_mac_header(got) + (len & 1 ? 0 : 8), f, len);
			count += level < 2 ? !!prepared : prepared + 1 < len / L1_CACHE_BYTES || prepared > (len + 8) / L1_CACHE_BYTES;
		}
	}
	copy_prepare = 0;
	kfree(room);
	CHECK(!bad);
	CHECK(!beside);
	CHECK(!count);
	CHECK(!lost && n_free == free);
}

static void test_csum(u8 *f)
{
	static u8 *buf[120];
	struct rnd_state rnd;
	u32 type, vlan, len, wrong = 0, n = 0;

	csum_mode("1");
	for (type = 0; type < 4; type++)
		for (vlan = 0; vlan < 2; vlan++) {
			u8 b0 = 0x40 | (vlan ? 18 : 14), b1 = ((type < 2 ? 5 : 10) << 3) | type;

			len = make_frame(f, type, vlan, 700 + type, false);
			receive(f, len, 8, b0, b1, 0);
			n += handed == CHECKSUM_NONE;
			len = make_frame(f, type, vlan, 701, true);
			receive(f, len, 15, b0, b1, BIT(19));
		}
	CHECK(n == 8);
	CHECK(csum_sum().good == 8 && csum_sum().bad == 8);
	CHECK(!csum_sum().missed && !csum_sum().false_alarm && !csum_sum().other && !csum_sum().unverified);

	/* A switch that is wrong must be seen */
	len = make_frame(f, 0, false, 100, true);
	receive(f, len, 8, 0x4e, 0x28, 0);
	CHECK(csum_sum().missed == 1);
	len = make_frame(f, 0, false, 100, false);
	receive(f, len, 8, 0x4e, 0x28, BIT(19));
	CHECK(csum_sum().false_alarm == 1);

	csum_mode("2");
	receive(f, len, 8, 0x4e, 0x28, 0);
	CHECK(handed == CHECKSUM_UNNECESSARY);
	receive(f, len, 5, 0x4e, 0x28, 0);
	CHECK(handed == CHECKSUM_UNNECESSARY);
	receive(f, len, 8, 0x4e, 0x28, BIT(19));
	CHECK(handed == CHECKSUM_NONE);
	receive(f, len, 8, 0x0e, 0x28, 0);	/* no verdict */
	CHECK(handed == CHECKSUM_NONE);
	receive(f, len, 8, 0x52, 0x28, 0);	/* another IP offset */
	CHECK(handed == CHECKSUM_NONE);
	receive(f, len, 8, 0x4e, 0x29, 0);	/* says UDP */
	CHECK(handed == CHECKSUM_NONE);
	CHECK(csum_sum().unverified == 3);
	f[20] = 0x20;				/* first fragment */
	receive(f, len, 8, 0x4e, 0x28, 0);
	CHECK(handed == CHECKSUM_NONE && csum_sum().other == 1);

	/* Any bytes, in buffers of each length: KASAN watches their end */
	for (n = 1; n < ARRAY_SIZE(buf); n++)
		buf[n] = kmalloc(n, GFP_KERNEL | __GFP_NOFAIL);
	prandom_seed_state(&rnd, get_random_u64());
	for (n = 0; n < 200000; n++) {
		u32 l = 1 + prandom_u32_state(&rnd) % (ARRAY_SIZE(buf) - 1);
		struct grx500_l4 l4;
		u8 *b = buf[l];

		prandom_bytes_state(&rnd, b, l);
		if (l > 20) {
			u32 ip = n & 1 ? 14 : 18;

			if (ip == 18)
				put_unaligned_be16(ETH_P_8021Q, b + 12);
			put_unaligned_be16(n & 2 ? ETH_P_IP : ETH_P_IPV6, b + ip - 2);
			if (l > ip + 10) {
				b[ip] = n & 2 ? 0x45 + (n >> 4) % 3 : 0x60;
				b[ip + (n & 2 ? 9 : 6)] = n & 4 ? IPPROTO_TCP : IPPROTO_UDP;
				b[ip + (n & 2 ? 2 : 4)] = 0;
				if (n & 2)
					b[ip + 6] = b[ip + 7] = 0;
			}
		}
		if (grx500_find_l4(b, l, &l4)) {
			if (l4.offset + l4.len > l)
				failed++;
			grx500_sw_csum_ok(b, &l4);
			wrong++;
		}
	}
	for (n = 1; n < ARRAY_SIZE(buf); n++)
		kfree(buf[n]);
	CHECK(wrong > 1000);	/* enough of them went as far as the checksum */
	csum_mode("0");
	receive(f, len, 8, 0x4e, 0x28, 0);
	CHECK(handed == CHECKSUM_NONE && !csum_sum().good);
	CHECK(dev_attr_rx_csum.store(dp->dev, &dev_attr_rx_csum, "3", 1) == -EINVAL);
}

static void test_tx(void)
{
	struct grx500_dcdp_port *port = &dp->dcdp_ports[0];
	u32 s, len, bad = 0, small = 0;

	for (s = 0; s < 2; s++) {
		tx_short_sync = s;
		for (len = 22; len <= 1500; len += 41) {
			struct sk_buff *skb = alloc_skb(len + 64, GFP_KERNEL);
			u32 want, n = tx_count;
			bool wifi = len & 1;
			u8 *d;

			skb_reserve(skb, 32);
			d = skb_put(skb, len);
			get_random_bytes(d, len);
			put_unaligned_be32(0x80, d);	/* what tag_grx500.c puts in front */
			d[6] = 0x80;	/* PMAC port map: 15 */
			d[7] = 0;
			skb_get(skb);
			if (wifi) {
				grx500_dcdp_xmit(port, 0x123, skb);
				want = max(len, 60u);
			} else {
				local_bh_disable();
				grx500_xmit(skb, wired);
				local_bh_enable();
				want = max(len, 68u);
			}
			d = phys_to_virt(tx_desc[2] | ((tx_desc[3] >> 23) & 7));
			if (tx_count != n + 1 || (tx_desc[3] & 0xffff) != want || memcmp(d, skb->data, len) ||
			    (tx_desc[1] >> 8) != (wifi ? 8 : 15) || memchr_inv(d + len, 0, want - len))
				bad++;
			/* All that was written is written back, from the start of the buffer */
			if (sync_addr != (tx_desc[2] & ~2047u) || sync_addr + sync_size < virt_to_phys(d) + want ||
			    sync_size > 2048 || (!s && sync_size != 2048))
				bad++;
			small += sync_size < 2048;
			sim_free(tx_desc[2] & ~2047u);
			kfree_skb(skb);
		}
	}
	tx_short_sync = false;
	CHECK(!bad);
	CHECK(small == 37);

	/* IPv6 sends from eth0 itself when it comes up. It must not leave by the port that its address looks like */
	for (s = 0; s < 3; s++) {
		static const u8 *to[] = { "\x33\x33\0\0\0\x16", "\x33\x33\xff\x80\0\1", "\xff\xff\xff\xff\xff\xff" };
		struct sk_buff *skb = alloc_skb(200, GFP_KERNEL | __GFP_NOFAIL);
		u32 n = tx_count, dropped = dp->tx_dropped;

		skb_put_zero(skb, 100);
		memcpy(skb->data, to[s], ETH_ALEN);
		memcpy(skb->data + ETH_ALEN, "\x58\xd9\xd5\0\0\1", ETH_ALEN);
		local_bh_disable();
		grx500_xmit(skb, wired);
		local_bh_enable();
		bad += tx_count != n || dp->tx_dropped != dropped + 1;
	}
	CHECK(!bad);
}

static void test_cost(u8 *f, char *page)
{
	struct device_attribute *a = &dev_attr_cpu_cost;
	u64 n[GRX500_COST_STAGES] = {};
	int cpu, i;

	a->show(dp->dev, a, page);
	CHECK(!strstr(page, "frames="));	/* nothing is counted until asked */
	CHECK(a->store(dp->dev, a, "1", 1) == 1);
	for (i = 0; i < 50; i++) {
		get_random_bytes(f, 500);
		receive(f, 500, i & 1 ? 8 : 15, 0, 0, 0);
	}
	for_each_possible_cpu(cpu)
		for (i = 0; i < GRX500_COST_STAGES; i++)
			n[i] += per_cpu_ptr(&grx500_cost, cpu)->frames[i];
	CHECK(n[GRX500_COST_POLL] == 50 && n[GRX500_COST_RX_COPY] == 50);
	CHECK(n[GRX500_COST_RX_STACK] == 50 && n[GRX500_COST_RX_RETURN] == 50);
	CHECK(!n[GRX500_COST_TX_COPY] && !n[GRX500_COST_TX_SYNC]);
	a->show(dp->dev, a, page);
	CHECK(strstr(page, "on=1") && strstr(page, "rx_copy frames="));
	CHECK(a->store(dp->dev, a, "0", 1) == 1);
	CHECK(a->store(dp->dev, a, "x", 1) < 0);
}

static void send_wifi(u32 n)
{
	while (n--) {
		struct sk_buff *skb = alloc_skb(1500, GFP_KERNEL | __GFP_NOFAIL);

		skb_put_zero(skb, 1500);
		if (grx500_dcdp_xmit(&dp->dcdp_ports[0], 1, skb) == -EBUSY)
			kfree_skb(skb);
	}
}

static bool queue_line(char *page, const char *line)
{
	struct device_attribute *a = &dev_attr_queues;

	return a->show(dp->dev, a, page) > 0 && strstr(page, line);
}

static ssize_t queue_set(const char *text)
{
	struct device_attribute *a = &dev_attr_queues;

	return a->store(dp->dev, a, text, strlen(text));
}

static void test_queues(u8 *f, char *page)
{
	static const u32 vendor[] = { BIT(31) | 0x00011320, 0x00120012, 0x00240024, 0x0fff0fff, 4 };
	static const u32 set_1024[] = { BIT(31) | 0x00011320, 0x00400040, 0x00800080, 0x0fff0fff, 0x80 };
	u32 free = n_free, sent = tx_count, i;

	model = true;
	CHECK(!grx500_tmu_setup_flat_path(dp, 4, 36) && !memcmp(qtht[36], vendor, sizeof(vendor)));
	CHECK(!grx500_tmu_setup_flat_path(dp, 10, 20) && !memcmp(qtht[20], vendor, sizeof(vendor)));
	send_wifi(40);
	epdt[4][1] = 7;
	CHECK(queue_line(page, "queue=36 to=ep8 limit=32 waiting=32 in=32 out=0 dropped=8,0,0,0 port_dropped=0,7,0,0\n"));
	queue_drain(36);
	CHECK(queue_line(page, "queue=36 to=ep8 limit=32 waiting=0 in=32 out=32 dropped=8,0,0,0 "));
	CHECK(queue_line(page, "queue=35 to=ep0 limit=32 ") && queue_line(page, "queue=20 to=ep5 limit=32 "));
	CHECK(queue_line(page, "queue=28 to=ep15 limit=32 "));
	CHECK(queue_set("36 1024\n") > 0 && !memcmp(qtht[36], set_1024, sizeof(set_1024)));
	CHECK(!memcmp(qtht[20], vendor, sizeof(vendor)));		/* no other queue */
	CHECK(!grx500_tmu_setup_flat_path(dp, 4, 36) && !memcmp(qtht[36], set_1024, sizeof(set_1024)));
	send_wifi(40);
	CHECK(queue_line(page, "queue=36 to=ep8 limit=1024 waiting=40 in=72 out=32 dropped=8,0,0,0 "));
	queue_drain(36);
	CHECK(queue_set("36 256") > 0 && qtht[36][4] == 32 && qtht[36][2] == 0x00240024 && qtht[36][1] == 0x00120012);
	CHECK(queue_set("36 32") > 0 && !memcmp(qtht[36], vendor, sizeof(vendor)));
	CHECK(queue_set("36 512") > 0 && queue_set("20 64") > 0 && qtht[20][4] == 8);
	dp->dcdp_ports[0].active = false;				/* Wi-Fi down when everything is put back */
	CHECK(queue_set("default") > 0 && !memcmp(qtht[20], vendor, sizeof(vendor)));
	dp->dcdp_ports[0].active = true;
	CHECK(!grx500_tmu_setup_flat_path(dp, 4, 36) && !memcmp(qtht[36], vendor, sizeof(vendor)));
	CHECK(queue_set("36") < 0 && queue_set("36 0") < 0 && queue_set("36 100") < 0 && queue_set("36 2056") < 0);
	CHECK(queue_set("37 64") < 0 && queue_set("-1 64") < 0 && queue_set("4294967295 64") < 0 && queue_set("") < 0);
	for (i = 0; i < 4; i++)						/* one frame of each colour received */
		receive(f, 100, 8, 0, 0, i << 12);
	CHECK(dp->rx_colours[1] == 1 && dp->rx_colours[2] == 1 && dp->rx_colours[3] == 1);
	i = n_free;
	n_free = 0;							/* the pool is empty */
	send_wifi(1);
	n_free = i;
	snprintf(page + 3000, 90, "cpu sent=%u no_buffer=1 received=%u,1,1,1\n", tx_count, dp->rx_colours[0]);
	CHECK(queue_line(page, page + 3000));
	CHECK(tx_count == sent + 80 && n_free == free);
	model = false;
}

static int send_copies(struct sk_buff *skb, u32 most, u32 *n)
{
	static const u8 to[] = { 2, 0, 0, 0, 7, 1 };
	int r = 0;

	for (*n = 0; *n < most; ++*n) {
		r = grx500_dcdp_xmit_copy(&dp->dcdp_ports[0], 0x205, skb, to);
		if (r)
			break;
	}
	return r;
}

/* As the tag driver hands them over: with the mark "redirect" */
static void send_lan0(u32 n)
{
	local_bh_disable();
	while (n--) {
		struct sk_buff *skb = alloc_skb(200, GFP_ATOMIC);

		if (!skb)
			break;
		put_unaligned_be64(0x8040008000, skb_put_zero(skb, 100));
		dev_sw_netstats_tx_add(lan0, 1, 92);
		grx500_xmit(skb, wired);
	}
	local_bh_enable();
}

/* The copies of a group frame: one for each client, all at once */
static void test_group(char *page)
{
	struct sk_buff *skb = alloc_skb(1600, GFP_KERNEL | __GFP_NOFAIL);
	u32 *all = (u32 *)(dp->base[GRX500_TMU] + GRX500_TMU_GOCCR);
	u32 free = n_free, sent = tx_count, n, len, bad = 0, lost, busy = atomic_read(&dp->tx_no_buffer);
	struct grx500_dcdp_port *port = &dp->dcdp_ports[0];
	u8 *d;

	/* A copy holds the frame with the address of its client, in green, and the frame itself does not change */
	for (len = 42; len <= 1500; len += 162) {
		skb_trim(skb, 0);
		d = skb_put(skb, len);
		get_random_bytes(d, len);
		eth_broadcast_addr(d);
		bad += send_copies(skb, 1, &n) || n != 1;
		d = phys_to_virt(tx_desc[2] | ((tx_desc[3] >> 23) & 7));
		bad += tx_desc[0] != 0x205 || tx_desc[1] != 0x1800 || (tx_desc[3] & 0xffff) != max(len, 60u) ||
		       memcmp(d, "\2\0\0\0\7\1", 6) || memcmp(d + 6, skb->data + 6, len - 6) || memchr_inv(d + len, 0, max(len, 60u) - len) ||
		       !is_broadcast_ether_addr(skb->data) || skb->len != len || skb_shared(skb);
		sim_free(tx_desc[2] & ~2047u);
	}
	CHECK(!bad && tx_count == sent + 10 && n_free == free);

	/* The queue takes 32 frames of data. Then there is room for 112 copies, and none is dropped without a word */
	model = true;
	CHECK(!grx500_tmu_setup_flat_path(dp, 4, 36));
	lost = qdct[36][0];
	send_wifi(40);
	CHECK(q_len[36] == 32 && qdct[36][0] == lost + 8);
	CHECK(send_copies(skb, 1000, &n) == -ENOSPC && n == 112 && q_len[36] == 144 && !qdct[36][1] && !green_at_risk);
	queue_drain(36);
	CHECK(!send_copies(skb, 128, &n) && n == 128 && !green_at_risk);	/* one frame for 64 clients on each band */
	queue_drain(36);
	/* Much waits elsewhere: this queue has as much room as before */
	*all = 2000;
	CHECK(!send_copies(skb, 1, &n) && q_len[36] == 1);
	/* The limit of the file "queues" counts */
	CHECK(queue_set("36 1024") > 0 && send_copies(skb, 1000, &n) == -ENOSPC && n == 511 && !green_at_risk);
	queue_drain(36);
	CHECK(queue_set("36 32") > 0 && send_copies(skb, 1000, &n) == -ENOSPC && n == 144 && !green_at_risk);
	queue_drain(36);
	CHECK(queue_set("default") > 0);

	/* What cannot leave is refused, and the frame stays the caller's */
	sent = tx_count;
	n = n_free;
	n_free = 0;
	CHECK(send_copies(skb, 1, &len) == -EBUSY && atomic_read(&dp->tx_no_buffer) == busy + 1);
	n_free = n;
	port->active = false;
	CHECK(send_copies(skb, 1, &n) == -EINVAL);
	port->active = true;
	dp->started = false;
	CHECK(send_copies(skb, 1, &n) == -ENETDOWN);
	dp->started = true;
	skb_put_zero(skb, 1537 - skb->len);
	CHECK(send_copies(skb, 1, &n) == -EMSGSIZE);
	CHECK(tx_count == sent && !skb_shared(skb) && n_free == free);
	atomic_dec(&dp->tx_no_buffer);
	model = false;
	kfree_skb(skb);
}

static bool losses(char *page, const char *text)
{
	struct device_attribute *a = &dev_attr_losses;

	return a->show(dp->dev, a, page) > 0 && !strcmp(page, text);
}

static bool nobody(struct net_device *d, const u8 *src, u16 subif, u32 len)
{
	return false;
}

/* Each frame lost is counted, once and in the right place */
static void test_losses(u8 *f, char *page)
{
	static const char lost[] = "driver rx_bad_descriptor=1 rx_no_memory=2 rx_unknown_sender=3 tx_no_buffer=1\n"
				   "gswipl_p2 in=0 out=5 tx_drop=4294967295\n";
	struct grx500_dcdp_port *port = &dp->dcdp_ports[0];
	u32 sent = tx_count, free = n_free, i, bad = 0;

	CHECK(losses(page, "driver rx_bad_descriptor=0 rx_no_memory=0 rx_unknown_sender=0 tx_no_buffer=1\n"));
	get_random_bytes(f, 100);
	no_memory = true;
	CHECK(receive(f, 100, 5, 0, 0, 0) && receive(f, 100, 8, 0, 0, 0) && !got);
	no_memory = false;
	CHECK(DEV_STATS_READ(wired, rx_dropped) == 1 && DEV_STATS_READ(wlan, rx_dropped) == 1);
	CHECK(receive(f, 10, 5, 0, 0, 0) && !got);	/* shorter than a frame can be */
	/* Two SSIDs, and a sender that neither of them knows */
	CHECK(!grx500_dcdp_bind_netdev(port, wlan, NULL, nobody) && !grx500_dcdp_bind_netdev(port, lan0, NULL, nobody));
	CHECK(receive(f, 100, 8, 0, 0, 0) && receive(f, 100, 9, 0, 0, 0) && receive(f, 100, 8, 0, 0, 0) && !got);
	grx500_dcdp_unbind_netdev(lan0);
	grx500_dcdp_unbind_netdev(wlan);
	port->dev = wlan;
	CHECK(receive(f, 100, 8, 0, 0, 0) && got);
	CHECK(losses(page, "driver rx_bad_descriptor=1 rx_no_memory=2 rx_unknown_sender=3 tx_no_buffer=1\n"));

	dp->gswip[0] = dp->gswip[1] = sim_switch = (struct mii_bus *)dp;
	/* 12 frames of the CPU enter the queue of lan0, then leave. The switch counts those it sends by itself apart */
	model = true;
	send_lan0(12);
	snprintf(page + 2048, 512, "%sgswipr_p15 in=604020 out=0 rx_tail_drop=7 rx_pause=9\n", lost);
	CHECK(losses(page, page + 2048));
	queue_drain(28);
	snprintf(page + 2048, 512, "%sgswipr_p15 in=604020 out=12 rx_tail_drop=7 rx_pause=9\n", lost);
	CHECK(losses(page, page + 2048));
	port15[0] = 3000000000u;
	snprintf(page + 2048, 512, "%sgswipr_p15 in=604020 out=3000000012 rx_tail_drop=7 rx_pause=9\n", lost);
	CHECK(losses(page, page + 2048));
	/* With the detour, those come back with the mark, and are counted when they leave */
	dp->has_gswr_wan_eqm = true;
	snprintf(page + 2048, 512, "%sgswipr_p15 in=604020 out=12 tx_unicast=3000000000 rx_tail_drop=7 rx_pause=9\n", lost);
	CHECK(losses(page, page + 2048));
	dp->has_gswr_wan_eqm = false;
	port15[0] = port15[1] = 0;
	model = false;
	sent += 12;
	CHECK(dev_attr_switches.show(dp->dev, &dev_attr_switches, page) == 11 && !strcmp(page, "left\nright\n"));
	dp->gswip[0] = dp->gswip[1] = NULL;
	CHECK(!dev_attr_switches.show(dp->dev, &dev_attr_switches, page));

	/* A frame that cannot be sent is gone, except when it could be tried again */
	for (i = 0; i < 5; i++) {
		static const int want[] = { -EINVAL, -EINVAL, -EINVAL, -ENETDOWN, -EBUSY };
		struct sk_buff *skb = skb_get(alloc_skb(200, GFP_KERNEL | __GFP_NOFAIL));

		skb_put_zero(skb, 100);
		g_grx500_dp = i == 0 ? NULL : dp;
		port->active = i != 1;
		dp->started = i != 3;
		n_free = i == 4 ? 0 : free;
		bad += grx500_dcdp_xmit(i == 2 ? NULL : port, 1, skb) != want[i];
		bad += refcount_read(&skb->users) != (i == 4 ? 2 : 1);
		while (refcount_read(&skb->users) > 1)
			kfree_skb(skb);
		kfree_skb(skb);
	}
	g_grx500_dp = dp;
	n_free = free;
	CHECK(!bad);
	CHECK(tx_count == sent);
}

static long receive_here(void *f)
{
	return receive(f, 100, 8, 0, 0, 0) && !atomic_read(&wrong_port);
}

/* With everything off, the processor that has the interrupt changes nothing */
static void test_return_port(u8 *f)
{
	int cpu;

	make_frame(f, 1, false, 58, false);
	for_each_online_cpu(cpu)
		CHECK(work_on_cpu(cpu, receive_here, f) == 1);
	CHECK(!dp->own_ports);
}

static int pools(resource_size_t jumbo)
{
	sim_rmem[0].base = 0x21000000;
	sim_rmem[0].size = 0x1200000;
	sim_rmem[1].base = 0x23000000;
	sim_rmem[1].size = jumbo;
	return grx500_find_pools(to_platform_device(dp->dev), dp);
}

static void test_pools_and_detour(void)
{
	phys_addr_t phys = dp->pool_phys[0], base;
	u32 last;

	CHECK(pools(0x800000) == 0);
	CHECK(pools(0x100000) == 0 && dp->pool_size[1] == 0x100000);
	CHECK(grx500_cbm_prepare_fsqm(dp, GRX500_JUMBO_POOL) == 0);
	last = 0x100000 / 0x2000 - 2;
	CHECK(readl(dp->base[GRX500_FSQM1] + GRX500_FSQM_OFSC) == last + 1);
	CHECK(readl(dp->base[GRX500_FSQM1] + GRX500_FSQM_RAM + last * 4) == 0x7fff);
	CHECK(grx500_cbm_frame_base(dp, 0x230fffff, &base) == GRX500_JUMBO_POOL);
	CHECK(grx500_cbm_frame_base(dp, 0x23100000, &base) < 0);
	CHECK(pools(0x40000) == 0);
	CHECK(pools(0x3e000) == -EINVAL);
	CHECK(pools(0x101000) == -EINVAL);
	CHECK(pools(0x802000) == -EINVAL);
	dp->pool_phys[0] = phys;
	dp->pool_size[0] = POOL_SIZE;

	CHECK(grx500_cbm_prepare_switches(dp) == 0 && !qmap_calls && !bm_mask);
	CHECK(grx500_tmu_setup_flat_path(dp, 19, 28) == 0 && qtht[28][4] == 0x4);
	dp->has_gswr_wan_eqm = true;
	CHECK(grx500_cbm_prepare_switches(dp) == 0 && qmap_calls == 32 && qmap_bypass == 16 && bm_mask == BIT(31));
	CHECK(grx500_tmu_setup_flat_path(dp, 19, 28) == 0 && qtht[28][4] == 0x00800080);
	dp->has_gswr_wan_eqm = false;
}

/* ---- set-up ---- */
static bool stuck;
module_param(stuck, bool, 0644);
MODULE_PARM_DESC(stuck, "frames enter the queue of lan0 and none leaves, as on 2026-12-23");

static struct task_struct *traffic;
static int traffic_fn(void *arg)
{
	u8 *f = kzalloc(2048, GFP_KERNEL);

	while (f && !kthread_should_stop()) {
		u32 len = make_frame(f, 0, false, 900, false);

		receive(f, len, 8, 0x4e, 0x28, 0);
		send_wifi(48);		/* a burst larger than the default limit of a queue */
		queue_drain(36);
		local_bh_disable();
		send_lan0(2);
		if (!stuck)
			queue_drain(28);
		local_bh_enable();
		msleep(100);		/* this machine is slow: leave it time for the rest */
	}
	queue_drain(28);
	kfree(f);
	return 0;
}

static struct net_device *make_dev(const char *name, const struct net_device_ops *ops)
{
	struct net_device *d = alloc_etherdev(sizeof(void *));

	strscpy(d->name, name, IFNAMSIZ);
	d->netdev_ops = ops;
	/* Several processors at once can fill the usual 1000. fq_codel, on the i29, has a limit of 10240 and 4 MB */
	d->tx_queue_len = 10240;
	eth_hw_addr_random(d);
	*(struct grx500_datapath **)netdev_priv(d) = dp;
	return d;
}

static int sim_open(struct net_device *d) { return 0; }
static netdev_tx_t sim_xmit(struct sk_buff *skb, struct net_device *d) { kfree_skb(skb); return NETDEV_TX_OK; }
static const struct net_device_ops sim_ops = { .ndo_open = sim_open, .ndo_start_xmit = sim_xmit };

#include "short_path.h"
static const struct net_device_ops eth0_ops = { .ndo_open = sim_open, .ndo_start_xmit = eth0_xmit };
static const struct net_device_ops port_ops = { .ndo_open = sim_open, .ndo_start_xmit = port_xmit };
static const struct net_device_ops wlan_ops = { .ndo_open = sim_open, .ndo_start_xmit = wlan_xmit };

static bool tests = true;	/* off in the machines that only type commands: run.sh */
module_param(tests, bool, 0444);

static int sim_probe(struct platform_device *pdev)
{
	char *page = (char *)get_zeroed_page(GFP_KERNEL);
	u8 *f = kzalloc(2048, GFP_KERNEL);
	int i;

	dp = kzalloc(sizeof(*dp), GFP_KERNEL);
	dp->dev = &pdev->dev;
	platform_set_drvdata(pdev, dp);
	spin_lock_init(&dp->tx_lock);
	spin_lock_init(&dp->tmu_lock);
	mutex_init(&dp->dcdp_lock);
	u64_stats_init(&dp->tx_syncp);
	timer_setup(&dp->tx_wake_timer, grx500_tx_wake_timer_cb, 0);
	for (i = 0; i < GRX500_RESOURCE_COUNT; i++)
		dp->base[i] = (void __iomem *)vzalloc(grx500_layout[i].size);
	for_each_possible_cpu(i)
		u64_stats_init(&per_cpu_ptr(&grx500_cost, i)->syncp);
	pool = alloc_pages(GFP_KERNEL | GFP_DMA32, POOL_ORDER);
	if (!pool || !page || !f || devm_device_add_group(&pdev->dev, &grx500_bench_group) ||
	    device_create_file(&pdev->dev, &dev_attr_status))
		return -ENOMEM;
	dp->pool_phys[0] = page_to_phys(pool);
	dp->pool_size[0] = POOL_SIZE;
	split_page(pool, POOL_ORDER);			/* as memory set aside at boot: one page at a time, */
	for (i = 0; i < 1 << POOL_ORDER; i++)
		SetPageReserved(pool + i);		/* which the kernel never takes back */
	for (i = 0; i < FRAMES; i++)
		sim_free(dp->pool_phys[0] + i * 2048);
	wired = make_dev("eth0", &eth0_ops);
	wlan = make_dev("wlan9", &wlan_ops);
	wlan->hw_features |= NETIF_F_SG;		/* as wave600_vif_create() */
	lan0 = make_dev("lan0", &port_ops);
	lan1 = make_dev("lan1", &port_ops);
	wired->pcpu_stat_type = lan0->pcpu_stat_type = lan1->pcpu_stat_type = NETDEV_PCPU_STAT_TSTATS;
	lan0->priv_flags |= IFF_NO_QUEUE;		/* as dsa_user_create() */
	lan1->priv_flags |= IFF_NO_QUEUE;
	lan0->lltx = lan1->lltx = true;
	dp->ndev = wired;
	netif_napi_add(wired, &dp->napi, grx500_poll);
	rtnl_lock();
	CHECK(!register_netdevice(wired) && !register_netdevice(wlan) && !register_netdevice(lan0) && !register_netdevice(lan1));
	CHECK(!dev_open(wired, NULL) && !dev_open(wlan, NULL) && !dev_open(lan0, NULL) && !dev_open(lan1, NULL));
	CHECK(!netdev_rx_handler_register(wired, capture, NULL) && !netdev_rx_handler_register(wlan, capture, NULL));
	rtnl_unlock();
	napi_enable(&dp->napi);
	dp->dcdp_ports[0].active = true;
	dp->dcdp_ports[0].ep_id = 8;
	dp->dcdp_ports[0].tmu_queue = 36;
	dp->dcdp_ports[0].tmu_port = 4;
	dp->cpu_dqm_queue = 35;
	dp->cpu_dqm_port = 2;
	dp->wan_dqm.tmu_queue = 28;
	dp->wan_dqm.port = 19;
	for (i = 0; i < GRX500_LAN_DQM_ROUTES; i++) {
		dp->lan_dqm[i].port = 6 + i;
		dp->lan_dqm[i].tmu_queue = 16 + i;
	}
	for (i = 0; i < GRX500_LAN_EQM_ROUTES; i++)
		dp->lan_eqm[i].port = 5 + i;
	dp->gswr_eqm.port = 7;
	dp->dcdp_ports[0].dev = wlan;
	dp->started = true;
	g_grx500_dp = dp;

#define TIMED(call) do { \
	ktime_t t_ = ktime_get(); \
	call; \
	pr_info("TEST time %lld ms, started at %lld ms: %s\n", ktime_ms_delta(ktime_get(), t_), ktime_to_ms(t_), #call); \
} while (0)
	CHECK(!grx500_tmu_setup_flat_path(dp, 4, 36) && !grx500_tmu_setup_flat_path(dp, 10, 20));	/* as at the start */
	if (tests) {
		TIMED(test_cost(f, page));
		TIMED(test_copy(f));
		TIMED(test_csum(f));
		TIMED(test_tx());
		TIMED(test_prepare(f));
		TIMED(test_queues(f, page));
		TIMED(test_losses(f, page));
		TIMED(test_group(page));
		TIMED(test_return_port(f));
		TIMED(test_pools_and_detour());
		TIMED(test_short_path(page));
	}
	CHECK(n_free == FRAMES && !atomic_read(&wrong_port));
	kfree(f);
	free_page((unsigned long)page);
	for (i = 0; i < QUEUES; i++)
		qdct[i][0] = 0;
	model = true;
	dp->gswip[0] = dp->gswip[1] = sim_switch = (struct mii_bus *)dp;
	traffic = kthread_run(traffic_fn, NULL, "traffic");
	pr_info("TEST RESULT: %s\n", failed ? "FAIL" : "PASS");
	return 0;
}

static void sim_remove(struct platform_device *pdev)
{
	int i;

	device_remove_file(&pdev->dev, &dev_attr_status);
	kthread_stop(traffic);
	pr_info("TEST buffers after the traffic: %s\n", n_free == FRAMES ? "all back" : "LOST");
	napi_disable(&dp->napi);
	kfree_skb(got);
	rtnl_lock();
	netdev_rx_handler_unregister(wired);
	netdev_rx_handler_unregister(wlan);
	unregister_netdevice(wired);
	unregister_netdevice(wlan);
	unregister_netdevice(lan0);
	unregister_netdevice(lan1);
	rtnl_unlock();
	grx500_spread_free(dp);
	netif_napi_del(&dp->napi);
	free_netdev(wired);
	free_netdev(wlan);
	free_netdev(lan0);
	free_netdev(lan1);
	timer_shutdown_sync(&dp->tx_wake_timer);
	for (i = 0; i < FRAMES; i++)
		own(page_to_phys(pool) + i * 2048, false);
	for (i = 0; i < 1 << POOL_ORDER; i++) {
		if (page_count(pool + i) != 1)
			pr_info("TEST WARNING: page %d has %d users\n", i, page_count(pool + i));
		ClearPageReserved(pool + i);
		__free_page(pool + i);
	}
	kvfree(dp->loans);
	kvfree(dp->ways);
	for (i = 0; i < GRX500_RESOURCE_COUNT; i++)
		vfree((void *)dp->base[i]);
	kfree(dp);
}

static struct platform_device *pdev;
static int __init test_init(void)
{
	int ret;

	real_driver->probe = sim_probe;
	real_driver->remove = sim_remove;
	pdev = platform_device_register_simple("grx500-datapath", -1, NULL, 0);
	ret = platform_driver_register(real_driver);
	return ret;
}

static void __exit test_exit(void)
{
	platform_driver_unregister(real_driver);
	platform_device_unregister(pdev);
}
module_init(test_init);
module_exit(test_exit);
