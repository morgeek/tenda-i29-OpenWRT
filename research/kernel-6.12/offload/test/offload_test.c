// SPDX-License-Identifier: GPL-2.0-only
/*
 * Runs the real flowtable callback of grx500-datapath.c and the real right_fdb file of grx500-dsa.c, on a PC kernel.
 * run.sh takes the functions from the driver under test; only the hardware (PAE sessions, switch table) is simulated.
 * It proves what the drivers ask of the hardware, not that the hardware forwards.
 */
#include <linux/etherdevice.h>
#include <linux/hashtable.h>
#include <linux/ipv6.h>
#include <linux/module.h>
#include <linux/netdevice.h>
#include <linux/platform_device.h>
#include <linux/rtnetlink.h>
#include <net/dsa.h>
#include <net/flow_offload.h>
#include <net/pkt_cls.h>
#include <linux/grx500-pae.h>

static int failed;
#define CHECK(cond) do { \
	bool ok_ = (cond); \
	pr_info("TEST %s %s\n", ok_ ? "ok  " : "FAIL", #cond); \
	if (!ok_) \
		failed++; \
} while (0)

/* ---- grx500-datapath.c: the fields its flowtable functions use ---- */
struct grx500_pae_flow_entry {
	struct hlist_node hnode;
	unsigned long cookie;
	u16 session_idx;
};

typedef int (*grx500_dcdp_get_subif_fn)(struct net_device *ndev, const u8 *mac, u16 *subif);
struct grx500_dcdp_port { u8 ep_id; };
struct grx500_datapath {
	struct net_device *ndev;
	struct grx500_pae_ctx *pae;
	struct mutex pae_lock;
	DECLARE_HASHTABLE(pae_flows, 8);
	u32 pae_bind_cnt, pae_replace_ok, pae_replace_err, pae_del_cnt, pae_stats_cnt, pae_hit_cnt, pae_last_stage;
	int pae_last_err;
};
static struct grx500_datapath *g_grx500_dp;
static struct net_device *wlan, *wired;

/* Simulated PAE: which sessions exist */
static struct grx500_pae_flow session[4];
static bool used[4];
static u32 hits;

int grx500_pae_session_add(struct grx500_pae_ctx *ctx, const struct grx500_pae_flow *flow, u16 *idx)
{
	for (*idx = 0; *idx < ARRAY_SIZE(used); (*idx)++)
		if (!used[*idx]) {
			used[*idx] = true;
			session[*idx] = *flow;
			return 0;
		}
	return -ENOSPC;
}

int grx500_pae_session_del(struct grx500_pae_ctx *ctx, u16 idx)
{
	if (!used[idx])
		return -ENOENT;
	used[idx] = false;
	return 0;
}

int grx500_pae_session_hit_stats(struct grx500_pae_ctx *ctx, u16 idx, bool clear, bool *hit, u32 *packets)
{
	*hit = hits;
	*packets = hits;
	hits = 0;
	return 0;
}

static int grx500_pae_port_map(struct grx500_datapath *dp, struct net_device *dev, u16 *map)
{
	if (dev != wlan && dev != wired)
		return -EOPNOTSUPP;
	*map = dev == wlan ? BIT(8) : BIT(15);
	return 0;
}

static int test_subif(struct net_device *ndev, const u8 *mac, u16 *subif)
{
	*subif = 0x123;
	return 0;
}

static bool grx500_dcdp_find_netdev(struct grx500_datapath *dp, struct net_device *ndev, struct grx500_dcdp_port **port,
				    grx500_dcdp_get_subif_fn *get_subif)
{
	if (ndev != wlan)
		return false;
	*get_subif = test_subif;
	return true;
}

int grx500_dcdp_setup_tc(enum tc_setup_type type, void *type_data);
#include "datapath_extract.h"

/* ---- As nf_flow_table does: its own functions, taken from the kernel's source ---- */
struct nf_flowtable {
	struct flow_block flow_block;
	struct rw_semaphore flow_block_lock;
};
#include "nft_extract.h"

static int bind(struct nf_flowtable *ft, struct net_device *dev, enum flow_block_command cmd)
{
	struct netlink_ext_ack extack = {};
	struct flow_block_offload bo;
	int err = nf_flow_table_offload_cmd(&bo, ft, dev, cmd, &extack);

	return err < 0 ? err : nf_flow_table_block_setup(ft, &bo, cmd);
}

static int callbacks(struct nf_flowtable *ft)
{
	return list_count_nodes(&ft->flow_block.cb_list);
}

static int rule(struct nf_flowtable *ft, struct flow_cls_offload *f, enum flow_cls_command cmd)
{
	struct flow_block_cb *cb;
	int n = 0;

	f->command = cmd;
	down_read(&ft->flow_block_lock);
	list_for_each_entry(cb, &ft->flow_block.cb_list, list)
		if (cb->cb(TC_SETUP_CLSFLOWER, f, cb->cb_priv) >= 0)
			n++;
	up_read(&ft->flow_block_lock);
	return n;
}

static int wlan_setup_tc(struct net_device *ndev, enum tc_setup_type type, void *type_data)
{
	return grx500_dcdp_setup_tc(type, type_data); /* wave600_ndo_setup_tc() */
}

static netdev_tx_t no_xmit(struct sk_buff *skb, struct net_device *ndev)
{
	dev_kfree_skb_any(skb);
	return NETDEV_TX_OK;
}
static const struct net_device_ops wlan_ops = { .ndo_start_xmit = no_xmit, .ndo_setup_tc = wlan_setup_tc };
static const struct net_device_ops wired_ops = { .ndo_start_xmit = no_xmit, .ndo_setup_tc = grx500_setup_tc };

/* A routed IPv4 TCP flow, wired to Wi-Fi, with the mangles nf_flow_table writes for the two MAC addresses */
static struct {
	struct flow_dissector_key_meta meta;
	struct flow_dissector_key_control control;
	struct flow_dissector_key_basic basic;
	struct flow_dissector_key_ipv4_addrs ip;
	struct flow_dissector_key_ports ports;
} key, mask;

static struct flow_rule *make_rule(struct flow_dissector *d, const u8 *dst, const u8 *src)
{
	struct flow_rule *r = flow_rule_alloc(5);
	u8 mac[12];
	int i;

	if (!r)
		return NULL;
	key.meta.ingress_ifindex = wired->ifindex;
	key.control.addr_type = FLOW_DISSECTOR_KEY_IPV4_ADDRS;
	key.basic.n_proto = htons(ETH_P_IP);
	key.basic.ip_proto = IPPROTO_TCP;
	key.ip.src = htonl(0xc0a80102);
	key.ip.dst = htonl(0xc0a80203);
	key.ports.src = htons(1234);
	key.ports.dst = htons(80);
	d->used_keys = BIT_ULL(FLOW_DISSECTOR_KEY_META) | BIT_ULL(FLOW_DISSECTOR_KEY_CONTROL) |
		       BIT_ULL(FLOW_DISSECTOR_KEY_BASIC) | BIT_ULL(FLOW_DISSECTOR_KEY_IPV4_ADDRS) |
		       BIT_ULL(FLOW_DISSECTOR_KEY_PORTS);
	d->offset[FLOW_DISSECTOR_KEY_META] = offsetof(typeof(key), meta);
	d->offset[FLOW_DISSECTOR_KEY_CONTROL] = offsetof(typeof(key), control);
	d->offset[FLOW_DISSECTOR_KEY_BASIC] = offsetof(typeof(key), basic);
	d->offset[FLOW_DISSECTOR_KEY_IPV4_ADDRS] = offsetof(typeof(key), ip);
	d->offset[FLOW_DISSECTOR_KEY_PORTS] = offsetof(typeof(key), ports);
	r->match.dissector = d;
	r->match.key = &key;
	r->match.mask = &mask;

	/* flow_offload_eth_dst() and _src(): 32-bit words, the mask holds the bits to keep */
	memcpy(mac, dst, 6);
	memcpy(mac + 6, src, 6);
	for (i = 0; i < 4; i++) {
		struct flow_action_entry *a = &r->action.entries[i];
		static const int off[4] = { 0, 4, 4, 8 };
		u32 val;

		memcpy(&val, mac + off[i], 4);
		a->id = FLOW_ACTION_MANGLE;
		a->mangle.htype = FLOW_ACT_MANGLE_HDR_TYPE_ETH;
		a->mangle.offset = off[i];
		a->mangle.mask = i == 1 ? ~(__force u32)htonl(0xffff0000) :
				 i == 2 ? ~(__force u32)htonl(0x0000ffff) : 0;
		a->mangle.val = val & ~a->mangle.mask;
	}
	r->action.entries[4].id = FLOW_ACTION_REDIRECT;
	r->action.entries[4].dev = wlan;
	return r;
}

static struct net_device *new_dev(const char *name, const struct net_device_ops *ops)
{
	struct net_device *dev = alloc_netdev(sizeof(void *), name, NET_NAME_USER, ether_setup);

	if (!dev)
		return NULL;
	eth_hw_addr_random(dev);
	if (ops)
		dev->netdev_ops = ops;
	return dev;
}

static const struct net_device_ops no_ops = { .ndo_start_xmit = no_xmit };

static void test_flowtable(void)
{
	static const u8 dst[] = { 2, 0, 0, 0, 0, 9 }, src[] = { 2, 0, 0, 0, 0, 8 };
	struct grx500_datapath *dp = kzalloc(sizeof(*dp), GFP_KERNEL);
	struct flow_cls_offload f = { .cookie = 42 };
	struct flow_dissector dissector = {};
	struct nf_flowtable ft;

	wlan = new_dev("twlan%d", &wlan_ops);
	wired = new_dev("teth%d", &wired_ops);
	if (!dp || !wlan || !wired || register_netdev(wlan) || register_netdev(wired)) {
		failed++;
		return;
	}
	CHECK(grx500_dcdp_setup_tc(TC_SETUP_FT, &f) == -EOPNOTSUPP); /* the datapath is not there yet */
	*(struct grx500_datapath **)netdev_priv(wired) = dp;
	dp->ndev = wired;
	dp->pae = (void *)1;
	mutex_init(&dp->pae_lock);
	hash_init(dp->pae_flows);
	g_grx500_dp = dp;
	flow_block_init(&ft.flow_block);
	init_rwsem(&ft.flow_block_lock);
	f.rule = make_rule(&dissector, dst, src);
	if (!f.rule) {
		failed++;
		return;
	}

	CHECK(bind(&ft, wlan, FLOW_BLOCK_BIND) == 0);
	CHECK(callbacks(&ft) == 1);
	CHECK(bind(&ft, wired, FLOW_BLOCK_BIND) == 0);
	CHECK(callbacks(&ft) == 1); /* shared: one rule must not make two sessions */

	CHECK(rule(&ft, &f, FLOW_CLS_REPLACE) == 1);
	CHECK(used[0] && !used[1]);
	CHECK(session[0].dst_port_map == BIT(8) && session[0].dst_subif_id == 0x123);
	CHECK(session[0].src_ip[0] == 0xc0a80102 && session[0].dst_ip[0] == 0xc0a80203);
	CHECK(session[0].src_port == 1234 && session[0].dst_port == 80);
	CHECK(session[0].use_dst_mac && ether_addr_equal(session[0].dst_mac, dst));
	CHECK(session[0].use_src_mac && ether_addr_equal(session[0].src_mac, src));

	hits = 7;
	CHECK(rule(&ft, &f, FLOW_CLS_STATS) == 1);
	CHECK(f.stats.pkts == 7); /* otherwise the flow would expire while in use */

	CHECK(bind(&ft, wlan, FLOW_BLOCK_UNBIND) == 0);
	CHECK(callbacks(&ft) == 1); /* the wired port still holds it */
	CHECK(rule(&ft, &f, FLOW_CLS_DESTROY) == 1);
	CHECK(!used[0]);
	CHECK(bind(&ft, wired, FLOW_BLOCK_UNBIND) == 0);
	CHECK(callbacks(&ft) == 0);
	CHECK(bind(&ft, wired, FLOW_BLOCK_UNBIND) == 0); /* once too often: nothing happens */
	CHECK(grx500_dcdp_setup_tc(TC_SETUP_BLOCK, &f) == -EOPNOTSUPP);
	CHECK(grx500_dcdp_setup_tc(TC_SETUP_FT, NULL) == -EOPNOTSUPP);

	kfree(f.rule);
	unregister_netdev(wlan);
	unregister_netdev(wired);
	free_netdev(wlan);
	free_netdev(wired);
	kfree(dp);
}

#ifdef TEST_RIGHT_FDB
/* ---- grx500-dsa.c, the whole file ---- */
#include <linux/grx500-gswip.h>
#include <linux/of_mdio.h>
#include <linux/phy.h>
#include <linux/phylink.h>
#undef module_platform_driver
#define module_platform_driver(x) static struct platform_driver *unused_driver __maybe_unused = &x
#define DSA_TAG_PROTO_GRX500 DSA_TAG_PROTO_NONE
#define of_mdio_find_bus(np) NULL
#define phy_write_mmd(...) 0
#define genphy_restart_aneg(...) do { } while (0)
#define dsa_register_switch(ds) 0
#define dsa_unregister_switch(ds) do { } while (0)
#define dsa_switch_shutdown(ds) do { } while (0)
#define grx500_gswip_enable_port(...) 0
#define grx500_gswip_disable_port(...) do { } while (0)
#define grx500_gswip_set_mac_link(...) do { } while (0)
#define grx500_gswip_set_mtu(...) 0
#define grx500_gswip_get_rmon_stats(...) 0
#define grx500_gswip_set_pmap(...) 0
#define grx500_gswip_set_port_learning(...) 0
#define grx500_gswip_set_stp_state(...) do { } while (0)
#define grx500_gswip_set_vlan_ctrl(...) 0
#define grx500_gswip_pce_read(...) 0

/* Simulated MAC table of GSWIP-R, found by its key as the switch does */
static struct grx500_gswip_pce_entry table[16];
static int table_err;
static struct mii_bus left, right;

static int test_pce_write(struct mii_bus *bus, bool is_right, const struct grx500_gswip_pce_entry *e)
{
	int i, slot = -1;

	if (table_err)
		return table_err;
	if (bus != &right || !is_right || e->table != GRX500_PCE_TBL_MAC_BRIDGE || !e->key_mode)
		return -EINVAL;
	for (i = 0; i < ARRAY_SIZE(table); i++) {
		if (table[i].valid && !memcmp(table[i].key, e->key, sizeof(e->key)))
			break;
		if (!table[i].valid && slot < 0)
			slot = i;
	}
	if (i == ARRAY_SIZE(table))
		i = slot;
	table[i] = *e;
	return 0;
}
#define grx500_gswip_pce_write test_pce_write
#include "grx500-dsa.c"

static int entries(void)
{
	int i, n = 0;

	for (i = 0; i < ARRAY_SIZE(table); i++)
		n += table[i].valid;
	return n;
}

static ssize_t put(struct device *dev, const char *s)
{
	return right_fdb_store(dev, NULL, s, strlen(s));
}

static struct net_device *br_dev(const char *name)
{
	struct net_device *br = new_dev(name, &no_ops);

	if (br)
		br->priv_flags |= IFF_EBRIDGE;
	return br;
}

/* A driver of the same name, without the device tree, so that the file is where the i29 has it */
static int fake_probe(struct platform_device *pdev)
{
	return 0;
}

static struct platform_driver fake_driver = {
	.probe = fake_probe,
	.driver = { .name = "grx500-dsa", .dev_groups = grx500_dsa_groups },
};

static struct dsa_switch_tree dst;
static struct dsa_port port[2];
static struct grx500_dsa *priv;
static struct platform_device *pdev;
static struct net_device *br, *br2;

static void test_right_fdb(void)
{
	char *page = (char *)get_zeroed_page(GFP_KERNEL), line[64];
	struct device *dev;
	int i;

	priv = kzalloc(sizeof(*priv), GFP_KERNEL);
	br = br_dev("br-lan");
	br2 = br_dev("br-guest");
	if (!priv || !br || !br2 || !page || register_netdev(br) || register_netdev(br2) ||
	    platform_driver_register(&fake_driver)) {
		failed++;
		return;
	}
	pdev = platform_device_register_simple("grx500-dsa", -1, NULL, 0);
	if (IS_ERR(pdev)) {
		failed++;
		return;
	}
	dev = &pdev->dev;
	dev_set_drvdata(dev, priv);
	priv->dev = dev;
	priv->ds.priv = priv;
	priv->gswip[0] = &left;
	priv->gswip[1] = &right;
	mutex_init(&priv->rfdb_lock);
	INIT_DELAYED_WORK(&priv->rfdb_expire, grx500_dsa_rfdb_expire);
	INIT_LIST_HEAD(&dst.ports);
	priv->ds.dst = &dst;
	for (i = 0; i < 2; i++) {
		port[i].ds = &priv->ds;
		port[i].type = DSA_PORT_TYPE_USER;
		port[i].index = i ? 5 : 1; /* lan1 and lan0 of the i29 */
		port[i].user = new_dev(i ? "lan1" : "lan0", &no_ops);
		if (!port[i].user || register_netdev(port[i].user)) {
			failed++;
			return;
		}
		list_add_tail(&port[i].list, &dst.ports);
	}
	rtnl_lock();
	dev_open(port[0].user, NULL);
	dev_open(port[1].user, NULL);
	netdev_master_upper_dev_link(port[1].user, br, NULL, NULL, NULL);
	rtnl_unlock();

	CHECK(right_fdb_show(dev, NULL, page) == 0);
	CHECK(put(dev, "02:11:22:33:44:55 lan0\n") == -EINVAL); /* not in a bridge */
	CHECK(put(dev, "02:11:22:33:44:55 lan1\n") == -EINVAL); /* lan0 is elsewhere */
	rtnl_lock();
	netdev_master_upper_dev_link(port[0].user, br2, NULL, NULL, NULL);
	rtnl_unlock();
	CHECK(put(dev, "02:11:22:33:44:55 lan1\n") == -EINVAL); /* two bridges */
	rtnl_lock();
	netdev_upper_dev_unlink(port[0].user, br2);
	netdev_master_upper_dev_link(port[0].user, br, NULL, NULL, NULL);
	rtnl_unlock();

	CHECK(put(dev, "02:11:22:33:44:55 lan1\n") > 0);
	CHECK(entries() == 1);
	CHECK(table[0].key[0] == 0x4455 && table[0].key[1] == 0x2233 && table[0].key[2] == 0x0211 && !table[0].key[3]);
	CHECK(table[0].val[0] == BIT(5) && table[0].val[1] == 3);
	CHECK(put(dev, "02:11:22:33:44:55 lan0\n") > 0); /* moved to the other socket */
	CHECK(entries() == 1 && table[0].val[0] == BIT(15));
	CHECK(put(dev, "02:11:22:33:44:66 lan1\n") > 0);
	CHECK(entries() == 2);
	right_fdb_show(dev, NULL, page);
	CHECK(!strcmp(page, "02:11:22:33:44:55 port 1\n02:11:22:33:44:66 port 5\n"));

	CHECK(put(dev, "nonsense\n") == -EINVAL);
	CHECK(put(dev, "02:11:22:33:44:77\n") == -EINVAL);
	CHECK(put(dev, "02:11:22:33:44:77 lan9\n") == -ENODEV);
	CHECK(put(dev, "01:00:5e:00:00:01 lan1\n") == -EINVAL);
	CHECK(put(dev, "00:00:00:00:00:00 lan1\n") == -EINVAL);
	snprintf(line, sizeof(line), "%pM lan1", br->dev_addr);
	CHECK(put(dev, line) == -EINVAL);
	snprintf(line, sizeof(line), "%pM lan1", port[0].user->dev_addr);
	CHECK(put(dev, line) == -EINVAL);
	CHECK(entries() == 2);

	grx500_dsa_phylink_mac_link_down(&priv->ds, 5, 0, 0);
	CHECK(entries() == 1 && priv->rfdb[0].port == 1); /* lan0 keeps its own */
	CHECK(put(dev, "clear\n") > 0);
	CHECK(entries() == 0 && right_fdb_show(dev, NULL, page) == 0);

	for (i = 0; i < GRX500_DSA_RFDB_MAX; i++) {
		snprintf(line, sizeof(line), "02:00:00:00:00:%02x lan1", i);
		if (put(dev, line) < 0)
			failed++;
	}
	CHECK(put(dev, "02:00:00:00:00:99 lan1") == -ENOSPC);
	CHECK(entries() == GRX500_DSA_RFDB_MAX);
	CHECK(delayed_work_pending(&priv->rfdb_expire));
	table_err = -ETIMEDOUT; /* the switch does not answer when the time is up */
	mod_delayed_work(system_wq, &priv->rfdb_expire, 0);
	msleep(200);
	CHECK(entries() == GRX500_DSA_RFDB_MAX);
	table_err = 0;
	msleep(1500);
	CHECK(entries() == 0); /* second try */

	free_page((unsigned long)page);
}

static void right_fdb_exit(void)
{
	int i;

	platform_device_unregister(pdev);
	platform_driver_unregister(&fake_driver);
	cancel_delayed_work_sync(&priv->rfdb_expire);
	rtnl_lock();
	for (i = 0; i < 2; i++)
		netdev_upper_dev_unlink(port[i].user, br);
	rtnl_unlock();
	for (i = 0; i < 2; i++) {
		unregister_netdev(port[i].user);
		free_netdev(port[i].user);
	}
	unregister_netdev(br);
	unregister_netdev(br2);
	free_netdev(br);
	free_netdev(br2);
	kfree(priv);
}
#endif

static int __init offload_test_init(void)
{
	test_flowtable();
#ifdef TEST_RIGHT_FDB
	test_right_fdb();
#endif
	pr_info("TEST RESULT: %s (%d failed)\n", failed ? "FAIL" : "PASS", failed);
	return 0;
}
module_init(offload_test_init);

/* Between the two, run.sh types the commands of docs/HW_BRIDGE_OFFLOAD_6.12.md */
static void __exit offload_test_exit(void)
{
#ifdef TEST_RIGHT_FDB
	right_fdb_exit();
#endif
}
module_exit(offload_test_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Test of the GRX500 offload hooks");
