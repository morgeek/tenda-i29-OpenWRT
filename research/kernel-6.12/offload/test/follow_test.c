// SPDX-License-Identifier: GPL-2.0-only
/*
 * right_auto of grx500-dsa.c in front of the real software bridge of a PC kernel. The whole driver file is under test, its
 * start and end included. Simulated: the MAC table of the right switch, and the devices that send. A frame whose
 * destination is in the table leaves by the written port without the CPU; any other goes to the bridge, as on the i29.
 *
 * Commands written to /sys/module/follow_test/parameters/run (follow.sh types them). Devices are numbers from 0:
 *   at <first> <last> <interface>	plugged in there, without a word
 *   hello <first> <last>		each sends a broadcast
 *   send <from> <first> <last> <n>	n frames to each. "result" then tells how they arrived
 *   flow <a> <b> <seconds> [n]	both ways without end, by a thread of its own; 0 seconds: until "stop". With n: that many
 *					frames to b for each one back, and each counts as 64 KiB: with KASAN a PC cannot send
 *					as many as the i29
 *   stop				ends the flows. "result" tells how all their frames arrived, and "through" the longest
 *					time, in ms, in which a flow with n had to go through the bridge
 *   link <interface> <0|1>		as phylink does
 *   fault <0|1>			the switch no longer answers
 *   stale <device>			the driver's list has it on the other socket, as after a race. Then all is written again
 *   hook <interface|bridge|egress|off>	a netfilter hook, as nftables registers its chains
 */
#include <linux/etherdevice.h>
#include <linux/kthread.h>
#include <linux/module.h>
#include <linux/netdevice.h>
#include <linux/netfilter_bridge.h>
#include <linux/netfilter_netdev.h>
#include <linux/rtnetlink.h>
#include <net/cfg80211.h>
#include "fake_switch.h"
#include "grx500-dsa.c"

#define ETH_P_TEST 0x88b5
#define DEVICES 256
#define FLOWS 4

static struct pc {
	u8 addr[ETH_ALEN] __aligned(2);
	struct net_device *at;
} pc[DEVICES];
static const char * const names[] = { "lan0", "lan1", "phy0-ap0", "phy0-ap1" };
static struct net_device *dev[4];
static struct wireless_dev wdev;
static struct platform_device *pdev;

static atomic_t sent, hw, sw; /* arrived at their device without the CPU, or through the bridge */
static atomic_t astray;	/* copies on a socket where the device is not */
static int breach;	/* the switch sent a frame where the bridge may not. table_lock */
static int late;	/* a change took place with addresses still in the table. rtnl */
static int through;	/* ms */
static char result[160] = "none";

static void arrive(struct net_device *to, const u8 *dst, bool by_hw)
{
	const struct pc *p = &pc[dst[5]];

	if (!ether_addr_equal(dst, p->addr))
		return;
	atomic_inc(READ_ONCE(p->at) != to ? &astray : by_hw ? &hw : &sw);
}

static netdev_tx_t test_xmit(struct sk_buff *skb, struct net_device *to)
{
	arrive(to, eth_hdr(skb)->h_dest, false);
	DEV_STATS_INC(to, tx_packets); /* as DSA counts what the CPU sends */
	DEV_STATS_ADD(to, tx_bytes, skb->data[ETH_HLEN] << 10);
	dev_kfree_skb_any(skb);
	return NETDEV_TX_OK;
}

static const struct net_device_ops test_ops = { .ndo_start_xmit = test_xmit };

/* GSWIP-R: the socket written for this address, or NULL for the CPU */
static struct net_device *lookup(struct net_device *from, const u8 *dst)
{
	u16 key[3] = { dst[5] | dst[4] << 8, dst[3] | dst[2] << 8, dst[1] | dst[0] << 8 };
	struct net_device *to = NULL;
	int i;

	spin_lock_bh(&table_lock);
	for (i = 0; i < ARRAY_SIZE(table); i++) {
		if (!table[i].valid || memcmp(table[i].key, key, sizeof(key)))
			continue;
		to = table[i].val[0] == BIT(5) ? dev[1] : table[i].val[0] == BIT(15) ? dev[0] : NULL;
		/* The driver empties the table before it lets a change through, so this holds at any time */
		rcu_read_lock();
		if (!to || table[i].val[1] != 3 || !netif_running(to) || !netdev_master_upper_dev_get_rcu(to) ||
		    netdev_master_upper_dev_get_rcu(to) != netdev_master_upper_dev_get_rcu(from))
			breach++;
		rcu_read_unlock();
		break;
	}
	spin_unlock_bh(&table_lock);
	return to;
}

/* A frame that counts as @kib. Returns true if the switch has forwarded it */
static bool inject_big(const struct pc *p, const u8 *dst, int kib)
{
	struct net_device *from = READ_ONCE(p->at), *to;
	struct sk_buff *skb;

	if (!from || !netif_running(from) || !netif_carrier_ok(from))
		return false;
	atomic_inc(&sent);
	to = lookup(from, dst);
	if (to) {
		if (to != from) /* a switch does not send a frame back */
			arrive(to, dst, true);
		return true;
	}
	skb = netdev_alloc_skb(from, ETH_ZLEN + ETH_HLEN);
	if (!skb)
		return false;
	skb_put_zero(skb, ETH_ZLEN);
	ether_addr_copy(skb->data, dst);
	ether_addr_copy(skb->data + ETH_ALEN, p->addr);
	*(__be16 *)(skb->data + 2 * ETH_ALEN) = htons(ETH_P_TEST);
	skb->data[ETH_HLEN] = kib;
	skb->protocol = eth_type_trans(skb, from);
	netif_rx(skb);
	return false;
}

static void inject(const struct pc *p, const u8 *dst)
{
	inject_big(p, dst, 0);
}

/* ---- Flows ---- */
static struct flow {
	struct task_struct *task;
	int a, b, n;
	unsigned long end;
} flow[FLOWS];

static int flow_fn(void *data)
{
	struct flow *f = data;
	unsigned long last = jiffies;
	int i, longest = 0;

	while (!kthread_should_stop()) {
		if (!f->end || time_before(jiffies, f->end)) {
			for (i = 0; i < max(f->n, 1); i++)
				if (inject_big(&pc[f->a], pc[f->b].addr, f->n ? 64 : 0))
					last = jiffies;
			longest = max_t(int, longest, jiffies_to_msecs(jiffies - last));
			inject(&pc[f->b], pc[f->a].addr);
		}
		usleep_range(2000, 3000);
	}
	if (f->n)
		through = max(through, longest);
	return 0;
}

static void stop_flows(void)
{
	int i;

	for (i = 0; i < FLOWS; i++) {
		if (flow[i].task)
			kthread_stop(flow[i].task);
		flow[i].task = NULL;
	}
	msleep(100);
}

static void tell(void)
{
	snprintf(result, sizeof(result), "sent=%d hw=%d sw=%d astray=%d entries=%d breach=%d late=%d through=%d",
		 atomic_read(&sent), atomic_read(&hw), atomic_read(&sw), atomic_read(&astray), entries(), breach, late, through);
}

static void clear(void)
{
	atomic_set(&sent, 0);
	atomic_set(&hw, 0);
	atomic_set(&sw, 0);
	atomic_set(&astray, 0);
	through = 0;
}

/* ---- Rules that stop or change frames ---- */
static unsigned int accept(void *p, struct sk_buff *skb, const struct nf_hook_state *state)
{
	return NF_ACCEPT;
}
static struct nf_hook_ops hook;

static int set_hook(const char *where)
{
	if (hook.hook)
		nf_unregister_net_hook(&init_net, &hook);
	memset(&hook, 0, sizeof(hook));
	if (!strcmp(where, "off"))
		return 0;
	hook.hook = accept;
	if (!strcmp(where, "bridge")) {
		hook.pf = NFPROTO_BRIDGE;
		hook.hooknum = NF_BR_FORWARD;
	} else {
		hook.pf = NFPROTO_NETDEV;
		hook.hooknum = strcmp(where, "egress") ? NF_NETDEV_INGRESS : NF_NETDEV_EGRESS;
		hook.dev = strcmp(where, "egress") ? __dev_get_by_name(&init_net, where) : dev[1];
	}
	return nf_register_net_hook(&init_net, &hook);
}

static int run(const char *text, const struct kernel_param *kp)
{
	struct grx500_dsa *priv = platform_get_drvdata(pdev);
	char cmd[16] = "", name[IFNAMSIZ] = "";
	int a = 0, b = 0, c = 0, n = 0, loud = 0, i, j, ret = 0;
	struct net_device *d = NULL;

	if (sscanf(text, "%15s", cmd) != 1)
		return -EINVAL;
	text = skip_spaces(text) + strlen(cmd);
	if (!strcmp(cmd, "at") && sscanf(text, "%d %d %15s", &a, &b, name) == 3 && a >= 0 && b < DEVICES) {
		for (i = 0; i < ARRAY_SIZE(dev); i++)
			if (!strcmp(names[i], name))
				d = dev[i];
		for (i = a; i <= b; i++)
			WRITE_ONCE(pc[i].at, d);
	} else if (!strcmp(cmd, "hello") && sscanf(text, "%d %d", &a, &b) == 2 && a >= 0 && b < DEVICES) {
		for (i = a; i <= b; i++)
			inject(&pc[i], (const u8[]){ 255, 255, 255, 255, 255, 255 });
		msleep(50);
	} else if (!strcmp(cmd, "send") && sscanf(text, "%d %d %d %d", &c, &a, &b, &n) == 4 && a >= 0 && b < DEVICES) {
		clear();
		for (j = 0; j < n; j++)
			for (i = a; i <= b; i++) {
				inject(&pc[c], pc[i].addr);
				if (!(i % 64))
					msleep(20); /* the queue of the bridge is not what we test */
			}
		msleep(100);
		tell();
	} else if (!strcmp(cmd, "flow") && sscanf(text, "%d %d %d %d", &a, &b, &n, &loud) >= 3) {
		for (i = 0; i < FLOWS && flow[i].task; i++)
			;
		if (i == FLOWS)
			return -ENOSPC;
		if (!i)
			clear();
		flow[i].a = a;
		flow[i].b = b;
		flow[i].n = loud;
		flow[i].end = n ? jiffies + n * HZ : 0;
		flow[i].task = kthread_run(flow_fn, &flow[i], "flow%d", i);
	} else if (!strcmp(cmd, "stop")) {
		stop_flows();
		tell();
	} else if (!strcmp(cmd, "link") && sscanf(text, "%15s %d", name, &n) == 2) {
		i = !strcmp(name, "lan1");
		if (n) {
			netif_carrier_on(dev[i]);
		} else {
			netif_carrier_off(dev[i]);
			grx500_dsa_phylink_mac_link_down(&priv->ds, port[i].index, 0, 0);
			rtnl_lock(); /* nobody fills it again meanwhile */
			late += !!entries();
			rtnl_unlock();
		}
	} else if (!strcmp(cmd, "fault") && sscanf(text, "%d", &n) == 1) {
		WRITE_ONCE(table_err, n ? -ETIMEDOUT : 0);
	} else if (!strcmp(cmd, "stale") && sscanf(text, "%d", &a) == 1 && a >= 0 && a < DEVICES) {
		spin_lock_bh(&priv->auto_lock);
		for (i = 0; i < GRX500_DSA_AUTO_MAX; i++)
			if (priv->auto_list[i].port && ether_addr_equal(priv->auto_list[i].addr, pc[a].addr))
				priv->auto_list[i].port ^= 1 ^ 5;
		spin_unlock_bh(&priv->auto_lock);
		grx500_dsa_auto_hold(priv);
	} else if (!strcmp(cmd, "hook") && sscanf(text, "%15s", name) == 1) {
		rtnl_lock();
		ret = set_hook(name);
		rtnl_unlock();
	} else if (!strcmp(cmd, "count")) {
		tell();
	} else {
		return -EINVAL;
	}
	return ret;
}
static const struct kernel_param_ops run_ops = { .set = run };
module_param_cb(run, &run_ops, NULL, 0200);
module_param_string(result, result, sizeof(result), 0444);

/* Called after the driver's own: is the table already empty when something is about to change? */
static int watch(struct notifier_block *nb, unsigned long event, void *ptr)
{
	struct net_device *d = netdev_notifier_info_to_dev(ptr);
	int i;

	for (i = 0; i < ARRAY_SIZE(dev); i++)
		if (d == dev[i] && !table_err &&
		    (event == NETDEV_PRE_UP || event == NETDEV_GOING_DOWN || event == NETDEV_PRECHANGEUPPER) && entries())
			late++;
	return NOTIFY_DONE;
}
static struct notifier_block watch_nb = { .notifier_call = watch };

static int __init follow_test_init(void)
{
	int i;

	for (i = 0; i < DEVICES; i++)
		ether_addr_copy(pc[i].addr, (const u8[]){ 2, 0, 0, 0, 1, i });
	for (i = 0; i < ARRAY_SIZE(dev); i++) {
		dev[i] = alloc_netdev(0, names[i], NET_NAME_USER, ether_setup);
		if (!dev[i])
			return -ENOMEM; /* the test is over, and the machine with it */
		dev[i]->netdev_ops = &test_ops;
		if (i < 2)
			dev[i]->priv_flags |= IFF_NO_QUEUE; /* as DSA sets it */
		else
			dev[i]->ieee80211_ptr = &wdev;
		eth_hw_addr_random(dev[i]);
		if (register_netdev(dev[i]))
			return -EIO;
	}
	port[0].user = dev[0];
	port[1].user = dev[1];
	if (platform_driver_register(&grx500_dsa_driver))
		return -EIO;
	pdev = platform_device_register_simple("grx500-dsa", -1, NULL, 0);
	if (IS_ERR(pdev) || !platform_get_drvdata(pdev))
		return -EIO;
	return register_netdevice_notifier(&watch_nb);
}
module_init(follow_test_init);

static void __exit follow_test_exit(void)
{
	int i;

	/* The driver leaves while frames still flow */
	platform_device_unregister(pdev);
	platform_driver_unregister(&grx500_dsa_driver);
	pr_info("TEST driver removed: %d addresses left, breach=%d late=%d\n", entries(), breach, late);
	stop_flows();
	rtnl_lock();
	set_hook("off");
	rtnl_unlock();
	unregister_netdevice_notifier(&watch_nb);
	for (i = 0; i < ARRAY_SIZE(dev); i++) {
		unregister_netdev(dev[i]);
		free_netdev(dev[i]);
	}
}
module_exit(follow_test_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Test of right_auto with a real bridge");
