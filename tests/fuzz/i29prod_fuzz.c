#include "../../src/i29prod/i29prod.c"
#include <stddef.h>
#include <stdint.h>

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
	char out[512];
	char mac_out[18];
	char ip_out[16];
	uint8_t msg_type = 0;
	struct host_entry hosts[MAX_HOSTS];
	struct ipv6_neigh neigh[MAX_HOSTS];
	struct station_info station;

	(void)hosts;
	(void)neigh;
	(void)station;
	if (size == 0)
		return 0;
	parse_arp_ipv4_frame(data, size, mac_out, sizeof(mac_out), ip_out, sizeof(ip_out));
	parse_dhcp_offer_frame(data, size, ip_out, sizeof(ip_out), &msg_type);
	parse_nl80211_sta_payload(data, size, &station);
	return 0;
}
