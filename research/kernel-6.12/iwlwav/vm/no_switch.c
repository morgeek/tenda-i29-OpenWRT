// SPDX-License-Identifier: GPL-2.0-only
/* The virtual machine has no GRX500 switch: wave600_wifi then uses its rings in the memory of the host, as its own fallback does. */
#include <linux/module.h>
#include <linux/grx500-dcdp.h>

int grx500_dcdp_register_radio(u32 ep_id, struct net_device *dev, u32 umt_dst_phys, u32 rx_ring_entries, struct grx500_dcdp_port **out_port)
{
	return -ENODEV;
}
EXPORT_SYMBOL_GPL(grx500_dcdp_register_radio);
void grx500_dcdp_unregister_radio(struct grx500_dcdp_port *port) { }
EXPORT_SYMBOL_GPL(grx500_dcdp_unregister_radio);
int grx500_dcdp_reset_port(struct grx500_dcdp_port *port) { return 0; }
EXPORT_SYMBOL_GPL(grx500_dcdp_reset_port);
int grx500_dcdp_bind_netdev(struct grx500_dcdp_port *port, struct net_device *ndev, grx500_dcdp_get_subif_fn get_subif, grx500_dcdp_rx_match_fn rx_match)
{
	return -ENODEV;
}
EXPORT_SYMBOL_GPL(grx500_dcdp_bind_netdev);
void grx500_dcdp_unbind_netdev(struct net_device *ndev) { }
EXPORT_SYMBOL_GPL(grx500_dcdp_unbind_netdev);
int grx500_dcdp_setup_tc(enum tc_setup_type type, void *type_data) { return -EOPNOTSUPP; }
EXPORT_SYMBOL_GPL(grx500_dcdp_setup_tc);
int grx500_dcdp_xmit(struct grx500_dcdp_port *port, u16 subif_id, struct sk_buff *skb) { return -ENODEV; }
EXPORT_SYMBOL_GPL(grx500_dcdp_xmit);
int grx500_dcdp_xmit_copy(struct grx500_dcdp_port *port, u16 subif_id, const struct sk_buff *skb, const u8 *dest) { return -ENODEV; }
EXPORT_SYMBOL_GPL(grx500_dcdp_xmit_copy);
void grx500_dcdp_quiesce_tx(struct grx500_dcdp_port *port) { }
EXPORT_SYMBOL_GPL(grx500_dcdp_quiesce_tx);
u32 grx500_dcdp_frames_out(struct grx500_dcdp_port *port) { return 0; }
EXPORT_SYMBOL_GPL(grx500_dcdp_frames_out);
u32 grx500_dcdp_frames_free(void) { return 0; }
EXPORT_SYMBOL_GPL(grx500_dcdp_frames_free);
int grx500_dcdp_frames_back(struct grx500_dcdp_port *port, const u32 *held, u32 n, u32 all, bool late, u32 *out_lost) { return -ENODEV; }
EXPORT_SYMBOL_GPL(grx500_dcdp_frames_back);

MODULE_DESCRIPTION("wave600_wifi without the GRX500 switch");
MODULE_LICENSE("GPL");
