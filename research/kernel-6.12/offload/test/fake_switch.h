/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * What grx500-dsa.c needs to run on a PC: the two sockets of the i29, and a right switch of which only the MAC table
 * exists. A test makes the interfaces, sets port[].user, includes this file, then grx500-dsa.c.
 */
#include <linux/etherdevice.h>
#include <linux/grx500-gswip.h>
#include <linux/of.h>
#include <linux/of_mdio.h>
#include <linux/phy.h>
#include <linux/phylink.h>
#include <linux/platform_device.h>
#include <net/dsa.h>

#undef module_platform_driver
#define module_platform_driver(x) static struct platform_driver *the_driver __maybe_unused = &x
#define DSA_TAG_PROTO_GRX500 DSA_TAG_PROTO_NONE
#define phy_write_mmd(...) 0
#define genphy_restart_aneg(...) do { } while (0)
#define grx500_gswip_enable_port(...) 0
#define grx500_gswip_disable_port(...) do { } while (0)
#define grx500_gswip_set_mac_link(...) do { } while (0)
#define grx500_gswip_set_mtu(...) 0
#define grx500_gswip_get_rmon_stats(...) 0
#define grx500_gswip_set_pmap(...) 0
#define grx500_gswip_set_port_learning(...) 0
#define grx500_gswip_set_stp_state(...) do { } while (0)
#define grx500_gswip_set_vlan_ctrl(...) 0
#define grx500_gswip_set_pvid(...) 0
#define grx500_gswip_pce_read(...) 0
/* datapath/0015 moved the names of the counters into the driver of the switches, which is not here */
const char grx500_gswip_rmon_names[GRX500_GSWIP_RMON_STATS][ETH_GSTRING_LEN];

/* The device tree: the driver looks its two switches up by name */
static struct mii_bus left, right;
static void bus_release(struct device *dev) { }
static struct mii_bus *test_bus(const char *name)
{
	struct mii_bus *bus = strstr(name, "right") ? &right : &left;

	if (!bus->dev.release) {
		bus->dev.release = bus_release;
		device_initialize(&bus->dev);
	}
	get_device(&bus->dev);
	return bus;
}
#undef of_parse_phandle
#define of_parse_phandle(np, name, i) ((struct device_node *)(name))
#undef of_node_put
#define of_node_put(np) do { } while (0)
#define of_mdio_find_bus(np) test_bus((const char *)(np))

/* lan0 is port 1, on the right switch. lan1 is port 5, on the left one */
static struct dsa_switch_tree dst;
static struct dsa_port port[2];
static int test_register_switch(struct dsa_switch *ds)
{
	int i;

	INIT_LIST_HEAD(&dst.ports);
	ds->dst = &dst;
	for (i = 0; i < 2; i++) {
		port[i].ds = ds;
		port[i].type = DSA_PORT_TYPE_USER;
		port[i].index = i ? 5 : 1;
		list_add_tail(&port[i].list, &dst.ports);
	}
	return 0;
}
#define dsa_register_switch(ds) test_register_switch(ds)
#define dsa_unregister_switch(ds) do { } while (0)
#define dsa_switch_shutdown(ds) do { } while (0)

/* The MAC table of GSWIP-R, found by its key as the switch does */
static struct grx500_gswip_pce_entry table[512];
static DEFINE_SPINLOCK(table_lock);
static int table_err; /* what the switch answers instead of writing */

static int test_pce_write(struct mii_bus *bus, bool is_right, const struct grx500_gswip_pce_entry *e)
{
	int i, slot = -1;

	might_sleep(); /* as the real one */
	if (READ_ONCE(table_err))
		return table_err;
	if (bus != &right || !is_right || e->table != GRX500_PCE_TBL_MAC_BRIDGE || !e->key_mode)
		return -EINVAL;
	spin_lock_bh(&table_lock);
	for (i = 0; i < ARRAY_SIZE(table); i++) {
		if (table[i].valid && !memcmp(table[i].key, e->key, sizeof(e->key)))
			break;
		if (!table[i].valid && slot < 0)
			slot = i;
	}
	if (i == ARRAY_SIZE(table))
		i = slot;
	table[i] = *e;
	spin_unlock_bh(&table_lock);
	return 0;
}
#define grx500_gswip_pce_write test_pce_write

static int entries(void)
{
	int i, n = 0;

	spin_lock_bh(&table_lock);
	for (i = 0; i < ARRAY_SIZE(table); i++)
		n += table[i].valid;
	spin_unlock_bh(&table_lock);
	return n;
}
