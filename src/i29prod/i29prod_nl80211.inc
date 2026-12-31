/* nl80211 netlink station & bitrate parsers, included from i29prod.c */
struct i29_nla_hdr {
	uint16_t nla_len;
	uint16_t nla_type;
};

static uint32_t parse_nl80211_bitrate_100kbps(const uint8_t *buf, size_t len)
{
	size_t off = 0;
	uint32_t rate32 = 0;
	uint16_t rate16 = 0;
	bool has32 = false, has16 = false;

	while (off + sizeof(struct i29_nla_hdr) <= len) {
		struct i29_nla_hdr hdr;
		size_t step, pay_len;
		const uint8_t *pay;

		memcpy(&hdr, buf + off, sizeof(hdr));
		if (hdr.nla_len < sizeof(hdr) || off + hdr.nla_len > len)
			break;
		pay = buf + off + sizeof(hdr);
		pay_len = hdr.nla_len - sizeof(hdr);
		switch (I29_NLA_TYPE(hdr.nla_type)) {
		case 1: /* NL80211_RATE_INFO_BITRATE (u16) */
			if (pay_len >= sizeof(rate16)) {
				memcpy(&rate16, pay, sizeof(rate16));
				has16 = true;
			}
			break;
		case 5: /* NL80211_RATE_INFO_BITRATE32 (u32) */
			if (pay_len >= sizeof(rate32)) {
				memcpy(&rate32, pay, sizeof(rate32));
				has32 = true;
			}
			break;
		default:
			break;
		}
		step = I29_NLA_ALIGN(hdr.nla_len);
		if (step == 0 || off + step > len)
			break;
		off += step;
	}
	return has32 ? rate32 : (has16 ? (uint32_t)rate16 : 0u);
}

static bool parse_nl80211_sta_payload(const uint8_t *buf, size_t len,
				      struct station_info *st)
{
	size_t off = 0;
	bool has_mac = false, has_info = false;
	bool has_rx64 = false, has_tx64 = false;

	memset(st, 0, sizeof(*st));
	while (off + sizeof(struct i29_nla_hdr) <= len) {
		struct i29_nla_hdr hdr;
		size_t step, pay_len;
		const uint8_t *pay;
		uint16_t typ;

		memcpy(&hdr, buf + off, sizeof(hdr));
		if (hdr.nla_len < sizeof(hdr) || off + hdr.nla_len > len)
			break;
		pay = buf + off + sizeof(hdr);
		pay_len = hdr.nla_len - sizeof(hdr);
		typ = I29_NLA_TYPE(hdr.nla_type);

		if (typ == 6 && pay_len >= 6) { /* NL80211_ATTR_MAC */
			snprintf(st->mac, sizeof(st->mac),
				 "%02x:%02x:%02x:%02x:%02x:%02x",
				 pay[0], pay[1], pay[2], pay[3], pay[4], pay[5]);
			has_mac = true;
		} else if (typ == 21) { /* NL80211_ATTR_STA_INFO */
			size_t ioff = 0;
			has_info = true;
			while (ioff + sizeof(struct i29_nla_hdr) <= pay_len) {
				struct i29_nla_hdr ih;
				size_t ipay_len, istep;
				const uint8_t *ipay;
				uint32_t u32;
				uint64_t u64;
				int8_t s8;

				memcpy(&ih, pay + ioff, sizeof(ih));
				if (ih.nla_len < sizeof(ih) || ioff + ih.nla_len > pay_len)
					break;
				ipay = pay + ioff + sizeof(ih);
				ipay_len = ih.nla_len - sizeof(ih);
				switch (I29_NLA_TYPE(ih.nla_type)) {
				case 1: /* INACTIVE_TIME */
					if (ipay_len >= 4) {
						memcpy(&u32, ipay, 4);
						st->inactive_ms = u32;
					}
					break;
				case 2: /* RX_BYTES */
					if (!has_rx64 && ipay_len >= 4) {
						memcpy(&u32, ipay, 4);
						st->rx_bytes = (uint64_t)u32;
					}
					break;
				case 3: /* TX_BYTES */
					if (!has_tx64 && ipay_len >= 4) {
						memcpy(&u32, ipay, 4);
						st->tx_bytes = (uint64_t)u32;
					}
					break;
				case 7: /* SIGNAL */
					if (ipay_len >= 1) {
						memcpy(&s8, ipay, 1);
						st->signal = (int)s8;
						st->has_signal = true;
					}
					break;
				case 8: { /* TX_BITRATE */
					uint32_t r100 = parse_nl80211_bitrate_100kbps(ipay, ipay_len);
					if (r100 > 0) {
						st->tx_mbps = round1((double)r100 / 10.0);
						snprintf(st->tx_bitrate, sizeof(st->tx_bitrate),
							 "%.1f MBit/s", (double)r100 / 10.0);
					}
					break;
				}
				case 11: /* TX_RETRIES */
					if (ipay_len >= 4) {
						memcpy(&u32, ipay, 4);
						st->tx_retries = u32;
					}
					break;
				case 14: { /* RX_BITRATE (stock: mtlk gives its own figure) */
					uint32_t r100 = parse_nl80211_bitrate_100kbps(ipay, ipay_len);
					if (g.owrt && r100 > 0)
						st->rx_mbps = round1((double)r100 / 10.0);
					break;
				}
				case 12: /* TX_FAILED */
					if (ipay_len >= 4) {
						memcpy(&u32, ipay, 4);
						st->tx_failed = u32;
					}
					break;
				case 16: /* CONNECTED_TIME */
					if (ipay_len >= 4) {
						memcpy(&u32, ipay, 4);
						st->connected_sec = u32;
					}
					break;
				case 23: /* RX_BYTES64 */
					if (ipay_len >= 8) {
						memcpy(&u64, ipay, 8);
						st->rx_bytes = u64;
						has_rx64 = true;
					}
					break;
				case 24: /* TX_BYTES64 */
					if (ipay_len >= 8) {
						memcpy(&u64, ipay, 8);
						st->tx_bytes = u64;
						has_tx64 = true;
					}
					break;
				default:
					break;
				}
				istep = I29_NLA_ALIGN(ih.nla_len);
				if (istep == 0 || ioff + istep > pay_len)
					break;
				ioff += istep;
			}
		}

		step = I29_NLA_ALIGN(hdr.nla_len);
		if (step == 0 || off + step > len)
			break;
		off += step;
	}
	return has_mac && has_info;
}

#ifdef __linux__
static size_t nl_put_u32(uint8_t *dst, uint16_t type, uint32_t val)
{
	struct i29_nla_hdr h = { (uint16_t)(sizeof(h) + sizeof(val)), type };
	size_t aligned = I29_NLA_ALIGN(h.nla_len);
	memset(dst, 0, aligned);
	memcpy(dst, &h, sizeof(h));
	memcpy(dst + sizeof(h), &val, sizeof(val));
	return aligned;
}

static size_t nl_put_str(uint8_t *dst, uint16_t type, const char *s)
{
	size_t slen = strlen(s) + 1;
	struct i29_nla_hdr h = { (uint16_t)(sizeof(h) + slen), type };
	size_t aligned = I29_NLA_ALIGN(h.nla_len);
	memset(dst, 0, aligned);
	memcpy(dst, &h, sizeof(h));
	memcpy(dst + sizeof(h), s, slen);
	return aligned;
}

static uint16_t nl_parse_family_id(const uint8_t *buf, size_t len)
{
	size_t off = 0;
	while (off + sizeof(struct i29_nla_hdr) <= len) {
		struct i29_nla_hdr h;
		size_t step;
		memcpy(&h, buf + off, sizeof(h));
		if (h.nla_len < sizeof(h) || off + h.nla_len > len)
			break;
		if (I29_NLA_TYPE(h.nla_type) == CTRL_ATTR_FAMILY_ID &&
		    h.nla_len >= sizeof(h) + 2) {
			uint16_t id = 0;
			memcpy(&id, buf + off + sizeof(h), sizeof(id));
			return id;
		}
		step = I29_NLA_ALIGN(h.nla_len);
		if (step == 0 || off + step > len)
			break;
		off += step;
	}
	return 0;
}

static bool nl80211_init(void)
{
	struct sockaddr_nl sa;
	struct timeval tv = { 1, 0 };
	int rcvbuf = 65536;
	uint8_t req[128];
	uint8_t resp[4096];
	struct nlmsghdr *nlh;
	struct genlmsghdr *gh;
	size_t off;
	ssize_t n;

	if (g.nl_sock >= 0) {
		close(g.nl_sock);
		g.nl_sock = -1;
	}
	g.nl_ready = false;
	g.nl80211_id = 0;

	g.nl_sock = socket(AF_NETLINK, SOCK_RAW | SOCK_CLOEXEC, NETLINK_GENERIC);
	if (g.nl_sock < 0)
		return false;

	setsockopt(g.nl_sock, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
	setsockopt(g.nl_sock, SOL_SOCKET, SO_RCVBUF, &rcvbuf, sizeof(rcvbuf));
	memset(&sa, 0, sizeof(sa));
	sa.nl_family = AF_NETLINK;
	if (bind(g.nl_sock, (struct sockaddr *)&sa, sizeof(sa)) < 0) {
		close(g.nl_sock);
		g.nl_sock = -1;
		return false;
	}

	memset(req, 0, sizeof(req));
	nlh = (struct nlmsghdr *)req;
	gh = (struct genlmsghdr *)(req + NLMSG_HDRLEN);
	nlh->nlmsg_type = GENL_ID_CTRL;
	nlh->nlmsg_flags = NLM_F_REQUEST;
	nlh->nlmsg_seq = ++g.nl_seq;
	gh->cmd = CTRL_CMD_GETFAMILY;
	gh->version = 1;
	off = NLMSG_HDRLEN + GENL_HDRLEN;
	off += nl_put_str(req + off, CTRL_ATTR_FAMILY_NAME, "nl80211");
	nlh->nlmsg_len = (uint32_t)off;

	if (send(g.nl_sock, req, nlh->nlmsg_len, 0) < 0)
		return false;

	n = recv(g.nl_sock, resp, sizeof(resp), 0);
	if (n < (ssize_t)NLMSG_HDRLEN)
		return false;

	for (nlh = (struct nlmsghdr *)resp;
	     n > 0 && NLMSG_OK(nlh, (unsigned int)n);
	     nlh = NLMSG_NEXT(nlh, n)) {
		if (nlh->nlmsg_type == NLMSG_ERROR ||
		    nlh->nlmsg_seq != g.nl_seq ||
		    nlh->nlmsg_len < NLMSG_HDRLEN + GENL_HDRLEN)
			continue;
		uint16_t fid = nl_parse_family_id(
			(const uint8_t *)nlh + NLMSG_HDRLEN + GENL_HDRLEN,
			nlh->nlmsg_len - NLMSG_HDRLEN - GENL_HDRLEN);
		if (fid != 0) {
			g.nl80211_id = fid;
			g.nl_ready = true;
			return true;
		}
	}
	return false;
}

static bool collect_radio_stations_nl80211(const struct radio_info *rad,
					   const struct host_entry *arp, int n_arp,
					   const struct peer_flow *pflow, int n_pf)
{
	uint8_t req[128];
	static uint8_t resp[32768];
	struct nlmsghdr *nlh;
	struct genlmsghdr *gh;
	unsigned int ifidx;
	size_t off;
	uint32_t seq;
	bool done = false;

	if (!g.nl_ready || g.nl_sock < 0 || !g.nl80211_id)
		return false;

	ifidx = if_nametoindex(rad->dev);
	if (ifidx == 0)
		return false;

	memset(req, 0, sizeof(req));
	nlh = (struct nlmsghdr *)req;
	gh = (struct genlmsghdr *)(req + NLMSG_HDRLEN);
	seq = ++g.nl_seq;
	nlh->nlmsg_type = g.nl80211_id;
	nlh->nlmsg_flags = NLM_F_REQUEST | NLM_F_DUMP;
	nlh->nlmsg_seq = seq;
	gh->cmd = 17; /* NL80211_CMD_GET_STATION */
	gh->version = 0;
	off = NLMSG_HDRLEN + GENL_HDRLEN;
	off += nl_put_u32(req + off, 3, (uint32_t)ifidx); /* NL80211_ATTR_IFINDEX */
	nlh->nlmsg_len = (uint32_t)off;

	if (send(g.nl_sock, req, nlh->nlmsg_len, 0) < 0)
		return false;

	while (!done) {
		ssize_t n = recv(g.nl_sock, resp, sizeof(resp), 0);
		if (n <= 0)
			return false;
		for (nlh = (struct nlmsghdr *)resp;
		     n > 0 && NLMSG_OK(nlh, (unsigned int)n);
		     nlh = NLMSG_NEXT(nlh, n)) {
			if (nlh->nlmsg_seq != seq)
				continue;
			if (nlh->nlmsg_type == NLMSG_DONE) {
				/* A dump that fails says so here: not an empty list */
				if (nlh->nlmsg_len >= NLMSG_HDRLEN + sizeof(int) &&
				    *(const int *)NLMSG_DATA(nlh) < 0)
					return false;
				done = true;
				break;
			}
			if (nlh->nlmsg_type == NLMSG_ERROR) {
				const struct nlmsgerr *err = (const struct nlmsgerr *)NLMSG_DATA(nlh);
				if (nlh->nlmsg_len >= NLMSG_HDRLEN + sizeof(*err) && err->error != 0)
					return false;
				done = true;
				break;
			}
			if (nlh->nlmsg_len > NLMSG_HDRLEN + GENL_HDRLEN &&
			    g.n_stations < MAX_STATIONS) {
				struct station_info tmp;
				const uint8_t *pay = (const uint8_t *)nlh + NLMSG_HDRLEN + GENL_HDRLEN;
				size_t plen = nlh->nlmsg_len - NLMSG_HDRLEN - GENL_HDRLEN;
				if (parse_nl80211_sta_payload(pay, plen, &tmp)) {
					const char *ip_found = NULL;
					str_copy(tmp.ifname, sizeof(tmp.ifname), rad->ifname);
					str_copy(tmp.band, sizeof(tmp.band), rad->band);
					str_copy(tmp.ssid, sizeof(tmp.ssid), rad->ssid);
					for (int a = 0; a < n_arp; a++) {
						if (strcmp(arp[a].ip, tmp.mac) == 0) {
							ip_found = arp[a].name;
							break;
						}
					}
					str_copy(tmp.ip, sizeof(tmp.ip), ip_found ? ip_found : "-");
					str_copy(tmp.ipv6, sizeof(tmp.ipv6), "-");
					str_copy(tmp.hostname, sizeof(tmp.hostname), "-");
					enrich_station(&tmp, pflow, n_pf);
					g.stations[g.n_stations++] = tmp;
				}
			}
		}
	}
	return true;
}
#else
static bool nl80211_init(void) { g.nl_ready = false; return false; }
static bool collect_radio_stations_nl80211(const struct radio_info *rad,
					   const struct host_entry *arp, int n_arp,
					   const struct peer_flow *pflow, int n_pf)
{
	(void)rad; (void)arp; (void)n_arp; (void)pflow; (void)n_pf;
	return false;
}
#endif
