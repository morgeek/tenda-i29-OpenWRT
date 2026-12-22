// SPDX-License-Identifier: GPL-2.0-only
/*
 * Runs the whole real grx500-datapath.c on a PC kernel, with simulated registers.
 * It proves what the driver does with frames, buffers and counters. It says nothing of the speed on the router, nor of
 * what the real switch answers. Built as grx500_datapath.ko, so that the paths of the bench procedure exist here too.
 */
#include <linux/delay.h>
#include <linux/dma-mapping.h>
#include <linux/etherdevice.h>
#include <linux/io.h>
#include <linux/iopoll.h>
#include <linux/kthread.h>
#include <linux/module.h>
#include <linux/of_reserved_mem.h>
#include <linux/platform_device.h>
#include <linux/prandom.h>
#include <linux/prefetch.h>
#include <linux/random.h>
#include <linux/rtnetlink.h>
#include <net/checksum.h>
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
static void sim_prefetch(const void *p);
static struct reserved_mem sim_rmem[2];
static int sim_rmem_next;

/* A PC does not shift the IP header to a multiple of 4 as MIPS does, and the driver refuses such frames */
static struct sk_buff *sim_alloc_skb(struct napi_struct *napi, u32 len)
{
	struct sk_buff *skb = napi_alloc_skb(napi, len + 2);

	if (skb)
		skb_reserve(skb, 2);
	return skb;
}

/* What the driver says of the checksum, before the stack verifies it on its own */
static int handed;
static gro_result_t sim_gro_receive(struct napi_struct *napi, struct sk_buff *skb)
{
	handed = skb->ip_summed;
	return napi_gro_receive(napi, skb);
}

#undef __raw_readl
#undef __raw_writel
#undef dma_sync_single_for_device
#undef prefetch
#undef module_platform_driver
#define __raw_readl sim_readl
#define __raw_writel sim_writel
#define dma_sync_single_for_device(dev, addr, size, dir) sim_sync(addr, size)
#define prefetch(p) sim_prefetch(p)
#define napi_alloc_skb(napi, len) sim_alloc_skb(napi, len)
#define napi_gro_receive(napi, skb) sim_gro_receive(napi, skb)
#define of_parse_phandle(np, name, i) (sim_rmem_next = (i), (struct device_node *)NULL + 1)
#define of_node_put(np) do { } while (0)
#define of_reserved_mem_lookup(np) (&sim_rmem[sim_rmem_next])
#define module_platform_driver(drv) static struct platform_driver *real_driver = &(drv)
#include "driver.c"
#undef __raw_readl
#undef __raw_writel

#define POOL_ORDER	10
#define POOL_SIZE	(PAGE_SIZE << POOL_ORDER)
#define FRAMES		(POOL_SIZE / 2048)

static struct grx500_datapath *dp;
static struct net_device *wired, *wlan;
static struct page *pool;
static u32 free_frames[FRAMES], n_free;
static DEFINE_SPINLOCK(sim_lock);

/* One received frame at a time waits at the load spreader */
static u32 ls_desc[4];
static bool ls_pending;
static struct sk_buff *got;
static u32 tx_desc[4], tx_count, returns;
static size_t sync_size;
static phys_addr_t sync_addr;
static const u8 *pf_start, *pf_end;
static u32 pf_count, pf_outside;
static u32 qtht[5], qtht_q28[5];

/* ---- simulated hardware ---- */
static bool in_block(const volatile void __iomem *addr, int id, u32 *off)
{
	const void *base = (const void *)dp->base[id];

	if ((const void *)addr < base || (const void *)addr >= base + grx500_layout[id].size)
		return false;
	*off = (const void *)addr - base;
	return true;
}

static u32 sim_readl(const volatile void __iomem *addr)
{
	const u32 ls = GRX500_RX_LS_PORT * GRX500_LS_PORT_STRIDE;
	unsigned long flags;
	u32 off, val;

	if (in_block(addr, GRX500_TMU, &off))
		return ~0u;	/* every table command is done at once */
	if (in_block(addr, GRX500_LS, &off)) {
		if (off == ls + GRX500_LS_PORT_STATUS)
			return READ_ONCE(ls_pending) ? BIT(7) : 0;
		if (off >= ls && off < ls + 16) {
			val = ls_desc[(off - ls) / 4];
			if (off == ls + 12)
				WRITE_ONCE(ls_pending, false);	/* reading DW3 takes the frame */
			return val;
		}
	}
	if (in_block(addr, GRX500_EQM, &off) && off == GRX500_EQM_CPU_NEW_SPTR) {
		spin_lock_irqsave(&sim_lock, flags);
		val = n_free ? free_frames[--n_free] : 0xfffff800;
		spin_unlock_irqrestore(&sim_lock, flags);
		return val;
	}
	return *(const volatile u32 *)addr;
}

static void sim_free(u32 frame)
{
	unsigned long flags;

	spin_lock_irqsave(&sim_lock, flags);
	if (n_free < FRAMES)
		free_frames[n_free++] = frame;
	spin_unlock_irqrestore(&sim_lock, flags);
}

static void sim_writel(u32 val, volatile void __iomem *addr)
{
	u32 off;

	*(volatile u32 *)addr = val;
	if (in_block(addr, GRX500_DQM, &off) && off == GRX500_DQM_CPU_PTR_RTN) {
		returns++;
		sim_free(val);
	}
	if (in_block(addr, GRX500_EQM, &off) && off >= GRX500_EQM_CPU_DESC && off < GRX500_EQM_CPU_DESC + 16) {
		tx_desc[(off - GRX500_EQM_CPU_DESC) / 4] = val;
		if (off == GRX500_EQM_CPU_DESC + 12)
			tx_count++;
	}
	if (in_block(addr, GRX500_TMU, &off)) {
		if (off >= GRX500_TMU_QTHT && off < GRX500_TMU_QTHT + 20)
			qtht[(off - GRX500_TMU_QTHT) / 4] = val;
		if (off == GRX500_TMU_QMTC && val == (GRX500_TMU_QMTC_QTW | 28))
			memcpy(qtht_q28, qtht, sizeof(qtht));
	}
}

static void sim_sync(phys_addr_t addr, size_t size)
{
	sync_addr = addr;
	sync_size = size;
}

static void sim_prefetch(const void *p)
{
	pf_count++;
	if ((const u8 *)p < pf_start || (const u8 *)p >= pf_end)
		pf_outside++;
}

/* ---- the other modules of the port ---- */
static u32 qmap_calls, qmap_bypass, bm_mask;
int grx500_gswip_prepare_pmac(struct mii_bus *b, bool r) { return 0; }
int grx500_gswip_prepare_pce(struct mii_bus *b, bool r) { return 0; }
int grx500_gswip_enable_port(struct mii_bus *b, bool r, u8 p) { return 0; }
int grx500_gswip_disable_port(struct mii_bus *b, bool r, u8 p) { return 0; }
int grx500_gswip_get_rmon_stats(struct mii_bus *b, bool r, u8 p, u64 s[GRX500_GSWIP_RMON_STATS])
{
	return -ENODEV;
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

/* Hands an Ethernet frame to the driver as the hardware does. @port: 5, 15 (cables) or 8 (Wi-Fi) */
static bool receive(const u8 *eth, u32 len, u8 port, u8 pmac0, u8 pmac1, u32 dw1)
{
	phys_addr_t frame;
	unsigned int i;
	u32 obs, left;
	u8 *p;

	if (grx500_cbm_cpu_alloc_standard(dp, 0, &frame, &obs))
		return false;
	left = n_free;
	p = phys_to_virt(frame + 130);
	memset(p, 0, 8);
	p[0] = pmac0;
	p[1] = pmac1;
	p[2] = port << 4;
	memcpy(p + 8, eth, len);
	pf_start = p;
	pf_end = p + 8 + len;
	ls_desc[0] = 0;
	ls_desc[1] = dw1;
	ls_desc[2] = (frame + 130) & ~7u;
	ls_desc[3] = BIT(29) | BIT(28) | (((frame + 130) & 7) << 23) | (len + 8);
	kfree_skb(got);
	got = NULL;
	handed = -1;
	WRITE_ONCE(ls_pending, true);
	local_bh_disable();
	napi_schedule(&dp->napi);
	local_bh_enable();
	for (i = 0; i < 2000 && (READ_ONCE(ls_pending) || READ_ONCE(n_free) != left + 1); i++)
		usleep_range(20, 50);
	napi_synchronize(&dp->napi);
	return n_free == left + 1;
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
			f[12] = 0x88;
			f[13] = 0xb5;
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
	CHECK(dp->rx_csum.good == 8 && dp->rx_csum.bad == 8);
	CHECK(!dp->rx_csum.missed && !dp->rx_csum.false_alarm && !dp->rx_csum.other && !dp->rx_csum.unverified);

	/* A switch that is wrong must be seen */
	len = make_frame(f, 0, false, 100, true);
	receive(f, len, 8, 0x4e, 0x28, 0);
	CHECK(dp->rx_csum.missed == 1);
	len = make_frame(f, 0, false, 100, false);
	receive(f, len, 8, 0x4e, 0x28, BIT(19));
	CHECK(dp->rx_csum.false_alarm == 1);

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
	CHECK(dp->rx_csum.unverified == 3);
	f[20] = 0x20;				/* first fragment */
	receive(f, len, 8, 0x4e, 0x28, 0);
	CHECK(handed == CHECKSUM_NONE && dp->rx_csum.other == 1);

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
	CHECK(handed == CHECKSUM_NONE && !dp->rx_csum.good);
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

	dp->wan_dqm.tmu_queue = 28;
	dp->wan_dqm.port = 19;
	CHECK(grx500_cbm_prepare_switches(dp) == 0 && !qmap_calls && !bm_mask);
	CHECK(grx500_tmu_setup_flat_path(dp, 19, 28) == 0 && qtht_q28[4] == 0x4);
	dp->has_gswr_wan_eqm = true;
	CHECK(grx500_cbm_prepare_switches(dp) == 0 && qmap_calls == 32 && qmap_bypass == 16 && bm_mask == BIT(31));
	CHECK(grx500_tmu_setup_flat_path(dp, 19, 28) == 0 && qtht_q28[4] == 0x00800080);
	dp->has_gswr_wan_eqm = false;
}

/* ---- set-up ---- */
static struct task_struct *traffic;
static int traffic_fn(void *arg)
{
	u8 *f = kzalloc(2048, GFP_KERNEL);

	while (f && !kthread_should_stop()) {
		u32 len = make_frame(f, 0, false, 900, false);

		receive(f, len, 8, 0x4e, 0x28, 0);
		msleep(5);
	}
	kfree(f);
	return 0;
}

static struct net_device *make_dev(const char *name, const struct net_device_ops *ops)
{
	struct net_device *d = alloc_etherdev(sizeof(void *));

	strscpy(d->name, name, IFNAMSIZ);
	d->netdev_ops = ops;
	eth_hw_addr_random(d);
	*(struct grx500_datapath **)netdev_priv(d) = dp;
	return d;
}

static int sim_open(struct net_device *d) { return 0; }
static netdev_tx_t sim_xmit(struct sk_buff *skb, struct net_device *d) { kfree_skb(skb); return NETDEV_TX_OK; }
static const struct net_device_ops sim_ops = { .ndo_open = sim_open, .ndo_start_xmit = sim_xmit };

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
	u64_stats_init(&dp->rx_syncp);
	u64_stats_init(&dp->tx_syncp);
	timer_setup(&dp->tx_wake_timer, grx500_tx_wake_timer_cb, 0);
	for (i = 0; i < GRX500_RESOURCE_COUNT; i++)
		dp->base[i] = (void __iomem *)vzalloc(grx500_layout[i].size);
	for_each_possible_cpu(i)
		u64_stats_init(&per_cpu_ptr(&grx500_cost, i)->syncp);
	pool = alloc_pages(GFP_KERNEL | GFP_DMA32, POOL_ORDER);
	if (!pool || !page || !f || devm_device_add_group(&pdev->dev, &grx500_bench_group))
		return -ENOMEM;
	dp->pool_phys[0] = page_to_phys(pool);
	dp->pool_size[0] = POOL_SIZE;
	for (i = 0; i < FRAMES; i++)
		sim_free(dp->pool_phys[0] + i * 2048);
	wired = make_dev("eth9", &sim_ops);
	wlan = make_dev("wlan9", &sim_ops);
	dp->ndev = wired;
	netif_napi_add(wired, &dp->napi, grx500_poll);
	rtnl_lock();
	CHECK(!register_netdevice(wired) && !register_netdevice(wlan));
	CHECK(!dev_open(wired, NULL) && !dev_open(wlan, NULL));
	CHECK(!netdev_rx_handler_register(wired, capture, NULL) && !netdev_rx_handler_register(wlan, capture, NULL));
	rtnl_unlock();
	napi_enable(&dp->napi);
	dp->dcdp_ports[0].active = true;
	dp->dcdp_ports[0].ep_id = 8;
	dp->dcdp_ports[0].dev = wlan;
	dp->started = true;
	g_grx500_dp = dp;

#define TIMED(call) do { \
	ktime_t t_ = ktime_get(); \
	call; \
	pr_info("TEST time %lld ms, started at %lld ms: %s\n", ktime_ms_delta(ktime_get(), t_), ktime_to_ms(t_), #call); \
} while (0)
	TIMED(test_cost(f, page));
	TIMED(test_copy(f));
	TIMED(test_csum(f));
	TIMED(test_tx());
	TIMED(test_pools_and_detour());
	CHECK(n_free == FRAMES);
	kfree(f);
	free_page((unsigned long)page);
	traffic = kthread_run(traffic_fn, NULL, "traffic");
	pr_info("TEST RESULT: %s\n", failed ? "FAIL" : "PASS");
	return 0;
}

static void sim_remove(struct platform_device *pdev)
{
	int i;

	kthread_stop(traffic);
	napi_disable(&dp->napi);
	kfree_skb(got);
	rtnl_lock();
	netdev_rx_handler_unregister(wired);
	netdev_rx_handler_unregister(wlan);
	unregister_netdevice(wired);
	unregister_netdevice(wlan);
	rtnl_unlock();
	netif_napi_del(&dp->napi);
	free_netdev(wired);
	free_netdev(wlan);
	timer_shutdown_sync(&dp->tx_wake_timer);
	__free_pages(pool, POOL_ORDER);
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
