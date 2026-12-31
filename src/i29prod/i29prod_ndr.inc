/* NDR / ARP / DHCP sniffers & live events, included from i29prod.c */
static void flush_learned_arp_cache(void)
{
	FILE *f;
	time_t wall = time(NULL);

	f = fopen("/tmp/i29_arp_learn.cache.tmp", "w");
	if (!f)
		return;
	for (int i = 0; i < g.n_learned_arp; i++) {
		fprintf(f, "%s|%s|%llu\n",
			g.learned_arp[i].mac,
			g.learned_arp[i].ip,
			(unsigned long long)wall);
	}
	fclose(f);
	if (rename("/tmp/i29_arp_learn.cache.tmp", "/tmp/i29_arp_learn.cache") != 0)
		unlink("/tmp/i29_arp_learn.cache.tmp");
	g.learned_arp_dirty = false;
	g.last_arp_flush = mono_sec();
}

static bool parse_arp_ipv4_frame(const uint8_t *pkt, size_t len,
				 char *mac_out, size_t mac_sz,
				 char *ip_out, size_t ip_sz)
{
	uint16_t htype, ptype, op;
	const uint8_t *sha, *spa;
	bool zero_mac = true;

	if (!pkt || len < 28 || mac_sz < 18 || ip_sz < 16)
		return false;
	htype = (uint16_t)(((uint16_t)pkt[0] << 8) | pkt[1]);
	ptype = (uint16_t)(((uint16_t)pkt[2] << 8) | pkt[3]);
	if (htype != 1 || ptype != 0x0800 || pkt[4] != 6 || pkt[5] != 4)
		return false;
	op = (uint16_t)(((uint16_t)pkt[6] << 8) | pkt[7]);
	if (op != 1 && op != 2)
		return false;

	sha = pkt + 8;
	spa = pkt + 14;
	if ((sha[0] & 0x01) != 0)
		return false;
	for (int i = 0; i < 6; i++) {
		if (sha[i] != 0) {
			zero_mac = false;
			break;
		}
	}
	if (zero_mac)
		return false;
	/* Reject ARP probe 0.0.0.0, loopback 127.x, multicast/broadcast 224.0.0.0+ */
	if ((spa[0] == 0 && spa[1] == 0 && spa[2] == 0 && spa[3] == 0) ||
	    spa[0] == 127 || spa[0] >= 224)
		return false;

	snprintf(mac_out, mac_sz, "%02x:%02x:%02x:%02x:%02x:%02x",
		 sha[0], sha[1], sha[2], sha[3], sha[4], sha[5]);
	snprintf(ip_out, ip_sz, "%u.%u.%u.%u",
		 spa[0], spa[1], spa[2], spa[3]);
	return true;
}

static bool ndr_record_event(const char *type, const char *severity,
			     const char *detail)
{
	time_t mnow = mono_sec();
	time_t wnow = time(NULL);
	int idx;

	if (!type || !severity || !detail)
		return false;
	for (int i = 0; i < g.ndr.n_events; i++) {
		int p = (g.ndr.head - 1 - i + MAX_NDR_EVENTS) % MAX_NDR_EVENTS;
		if (strcmp(g.ndr.events[p].type, type) == 0 &&
		    strcmp(g.ndr.events[p].detail, detail) == 0 &&
		    (mnow - g.ndr.events[p].mono_ts) < 60) {
			return false;
		}
	}
	idx = g.ndr.head;
	g.ndr.events[idx].wall_ts = wnow;
	g.ndr.events[idx].mono_ts = mnow;
	str_copy(g.ndr.events[idx].type, sizeof(g.ndr.events[idx].type), type);
	str_copy(g.ndr.events[idx].severity, sizeof(g.ndr.events[idx].severity), severity);
	str_copy(g.ndr.events[idx].detail, sizeof(g.ndr.events[idx].detail), detail);
	g.ndr.head = (idx + 1) % MAX_NDR_EVENTS;
	if (g.ndr.n_events < MAX_NDR_EVENTS)
		g.ndr.n_events++;
	return true;
}

static bool parse_dhcp_offer_frame(const uint8_t *ip_pkt, size_t len,
				   char *srv_ip_out, size_t srv_sz,
				   uint8_t *msg_type_out)
{
	uint8_t ihl, proto, msg_type = 0;
	uint16_t sport, dport;
	const uint8_t *udp, *bootp, *opts;
	size_t opt_len, pos = 0;
	bool has_srv_opt = false;

	if (!ip_pkt || len < 28 + 240 || !srv_ip_out || srv_sz < 16 || !msg_type_out)
		return false;
	if ((ip_pkt[0] >> 4) != 4)
		return false;
	ihl = (uint8_t)((ip_pkt[0] & 0x0f) * 4);
	proto = ip_pkt[9];
	if (ihl < 20 || proto != 17 || len < (size_t)ihl + 8 + 240)
		return false;

	udp = ip_pkt + ihl;
	sport = (uint16_t)(((uint16_t)udp[0] << 8) | udp[1]);
	dport = (uint16_t)(((uint16_t)udp[2] << 8) | udp[3]);
	if (sport != 67 || dport != 68)
		return false;

	bootp = udp + 8;
	if (bootp[0] != 2) /* BOOTREPLY */
		return false;
	if (bootp[236] != 0x63 || bootp[237] != 0x82 ||
	    bootp[238] != 0x53 || bootp[239] != 0x63)
		return false;

	opts = bootp + 240;
	opt_len = len - (size_t)(opts - ip_pkt);
	while (pos < opt_len) {
		uint8_t code = opts[pos];
		if (code == 0) {
			pos++;
			continue;
		}
		if (code == 255)
			break;
		if (pos + 1 >= opt_len)
			break;
		uint8_t olen = opts[pos + 1];
		if (pos + 2 + olen > opt_len)
			break;
		if (code == 53 && olen == 1) {
			msg_type = opts[pos + 2];
		} else if (code == 54 && olen == 4) {
			snprintf(srv_ip_out, srv_sz, "%u.%u.%u.%u",
				 opts[pos + 2], opts[pos + 3],
				 opts[pos + 4], opts[pos + 5]);
			has_srv_opt = true;
		}
		pos += 2 + olen;
	}
	if (msg_type != 2 && msg_type != 5) /* OFFER or ACK */
		return false;
	if (!has_srv_opt) {
		snprintf(srv_ip_out, srv_sz, "%u.%u.%u.%u",
			 ip_pkt[12], ip_pkt[13], ip_pkt[14], ip_pkt[15]);
	}
	*msg_type_out = msg_type;
	return is_ipv4_chars(srv_ip_out);
}

/* RTT in tenths of ms for the ring buffer, saturating (double->uint16 is UB when out of range). */
static uint16_t rtt_ms_x10(double ms)
{
	if (!(ms > 0.0))
		return 0;
	if (ms >= 6553.0)
		return 65535;
	return (uint16_t)(ms * 10.0 + 0.5);
}

static void parse_dhcp_allow_buf(const char *buf, struct ndr_state *ndr)
{
	const char *p = buf;

	ndr->n_dhcp_allow = 0;
	if (!buf)
		return;
	while (*p && ndr->n_dhcp_allow < MAX_DHCP_SERVERS) {
		const char *nl = strchr(p, '\n');
		const char *eol = nl ? nl : (p + strlen(p));
		char ip[48];
		size_t len = 0;

		while (p < eol && isspace((unsigned char)*p))
			p++;
		while (eol > p && isspace((unsigned char)*(eol - 1)))
			eol--;
		len = (size_t)(eol - p);
		if (len > 0 && len < sizeof(ip)) {
			memcpy(ip, p, len);
			ip[len] = '\0';
			if (is_ipv4_chars(ip)) {
				bool dup = false;
				for (int i = 0; i < ndr->n_dhcp_allow; i++) {
					if (strcmp(ndr->dhcp_allow[i], ip) == 0) {
						dup = true;
						break;
					}
				}
				if (!dup)
					str_copy(ndr->dhcp_allow[ndr->n_dhcp_allow++],
						 sizeof(ndr->dhcp_allow[0]), ip);
			}
		}
		if (!nl)
			break;
		p = nl + 1;
	}
}

static void record_live_event(const char *kind, const char *severity,
			      const char *detail)
{
	struct live_event *ev = &g.live_events[g.live_ev_head];

	ev->ts = time(NULL);
	str_copy(ev->kind, sizeof(ev->kind), kind ? kind : "info");
	str_copy(ev->severity, sizeof(ev->severity),
		 severity ? severity : "info");
	str_copy(ev->detail, sizeof(ev->detail), detail ? detail : "");
	g.live_ev_head = (g.live_ev_head + 1) % MAX_LIVE_EVENTS;
	if (g.live_ev_count < MAX_LIVE_EVENTS)
		g.live_ev_count++;
}

static void diff_stations_events(void)
{
	char detail[128];

	if (!g.stas_primed) {
		g.n_prev_stas = g.n_stations < MAX_STATIONS ? g.n_stations : MAX_STATIONS;
		for (int i = 0; i < g.n_prev_stas; i++) {
			str_copy(g.prev_stas[i].mac, sizeof(g.prev_stas[i].mac),
				 g.stations[i].mac);
			str_copy(g.prev_stas[i].band, sizeof(g.prev_stas[i].band),
				 g.stations[i].band);
		}
		g.stas_primed = true;
		return;
	}

	for (int i = 0; i < g.n_stations; i++) {
		int any_prev = -1;
		bool same_band_prev = false;
		bool seen_mac_earlier = false;
		bool dup_in_cur = false;

		for (int k = 0; k < g.n_stations; k++) {
			if (k != i &&
			    strcmp(g.stations[i].mac, g.stations[k].mac) == 0) {
				dup_in_cur = true;
				if (k < i)
					seen_mac_earlier = true;
			}
		}
		for (int j = 0; j < g.n_prev_stas; j++) {
			if (strcmp(g.stations[i].mac, g.prev_stas[j].mac) == 0) {
				if (any_prev < 0)
					any_prev = j;
				if (strcmp(g.stations[i].band,
					   g.prev_stas[j].band) == 0)
					same_band_prev = true;
			}
		}
		if (any_prev < 0) {
			if (!seen_mac_earlier) {
				if (g.stations[i].has_signal) {
					snprintf(detail, sizeof(detail),
						 "%.20s on %.12s (%d dBm)",
						 g.stations[i].mac,
						 g.stations[i].band,
						 g.stations[i].signal);
				} else {
					snprintf(detail, sizeof(detail),
						 "%.20s on %.12s",
						 g.stations[i].mac,
						 g.stations[i].band);
				}
				record_live_event("sta_join", "info", detail);
			}
		} else if (!same_band_prev && !dup_in_cur) {
			snprintf(detail, sizeof(detail),
				 "%.20s: %.12s -> %.12s",
				 g.stations[i].mac, g.prev_stas[any_prev].band,
				 g.stations[i].band);
			record_live_event("band_move", "info", detail);
		}
	}

	for (int j = 0; j < g.n_prev_stas; j++) {
		bool dup_prev = false;
		bool still_here = false;

		for (int k = 0; k < j; k++) {
			if (strcmp(g.prev_stas[k].mac,
				   g.prev_stas[j].mac) == 0) {
				dup_prev = true;
				break;
			}
		}
		if (dup_prev)
			continue;
		for (int i = 0; i < g.n_stations; i++) {
			if (strcmp(g.prev_stas[j].mac, g.stations[i].mac) == 0) {
				still_here = true;
				break;
			}
		}
		if (!still_here) {
			snprintf(detail, sizeof(detail), "%.20s left %.12s",
				 g.prev_stas[j].mac, g.prev_stas[j].band);
			record_live_event("sta_leave", "info", detail);
		}
	}

	g.n_prev_stas = g.n_stations < MAX_STATIONS ? g.n_stations : MAX_STATIONS;
	for (int i = 0; i < g.n_prev_stas; i++) {
		str_copy(g.prev_stas[i].mac, sizeof(g.prev_stas[i].mac),
			 g.stations[i].mac);
		str_copy(g.prev_stas[i].band, sizeof(g.prev_stas[i].band),
			 g.stations[i].band);
	}
}

static void load_dhcp_allowlist(void)
{
	char abuf[512];

	ssize_t n = read_file_buf("/etc/i29pro_dhcp_allow", abuf, sizeof(abuf));

	if (n >= 0) {
		/* Buffer full: the last line may be a truncated IP (e.g. 10.0.0.1 of 10.0.0.12). */
		if ((size_t)n >= sizeof(abuf) - 1) {
			char *cut = strrchr(abuf, '\n');

			if (cut)
				cut[1] = '\0';
			else
				abuf[0] = '\0';
		}
		parse_dhcp_allow_buf(abuf, &g.ndr);
	}
	else
		g.ndr.n_dhcp_allow = 0;
}

static void ndr_observe_dhcp_server(const char *srv_ip, uint8_t msg_type)
{
	bool seen = false;
	bool in_allow = false;
	bool is_rogue = false;

	time_t now = mono_sec();
	int idx = -1;

	if (!srv_ip || !is_ipv4_chars(srv_ip))
		return;
	/*
	 * Age out non-baseline servers (index >= 1) not heard from for 24 h, so a
	 * one-off forged OFFER/ACK cannot keep the table "poisoned" forever. The
	 * baseline (first server heard) is never aged: a quiet legitimate server
	 * must not be replaced by a rogue one.
	 */
	for (int i = 1; i < g.ndr.n_dhcp_servers;) {
		if (now - g.ndr.dhcp_seen[i] > NDR_DHCP_SERVER_TTL) {
			for (int j = i; j + 1 < g.ndr.n_dhcp_servers; j++) {
				memcpy(g.ndr.dhcp_servers[j], g.ndr.dhcp_servers[j + 1],
				       sizeof(g.ndr.dhcp_servers[0]));
				g.ndr.dhcp_seen[j] = g.ndr.dhcp_seen[j + 1];
			}
			g.ndr.n_dhcp_servers--;
		} else {
			i++;
		}
	}
	for (int i = 0; i < g.ndr.n_dhcp_servers; i++) {
		if (strcmp(g.ndr.dhcp_servers[i], srv_ip) == 0) {
			seen = true;
			idx = i;
			break;
		}
	}
	if (!seen && g.ndr.n_dhcp_servers < MAX_DHCP_SERVERS) {
		char srv_det[128];

		idx = g.ndr.n_dhcp_servers++;
		str_copy(g.ndr.dhcp_servers[idx], sizeof(g.ndr.dhcp_servers[0]), srv_ip);
		snprintf(srv_det, sizeof(srv_det), "DHCP server %.45s", srv_ip);
		record_live_event("dhcp_srv", "info", srv_det);
	}
	if (idx >= 0)
		g.ndr.dhcp_seen[idx] = now;
	if (g.ndr.n_dhcp_allow > 0) {
		for (int i = 0; i < g.ndr.n_dhcp_allow; i++) {
			if (strcmp(g.ndr.dhcp_allow[i], srv_ip) == 0) {
				in_allow = true;
				break;
			}
		}
		is_rogue = !in_allow;
	} else {
		/*
		 * Zero-config homelab safe: the first DHCP server heard is the baseline;
		 * only frames from any other server are rogue (the legitimate server is no
		 * longer flagged "critical" as soon as a second one shows up).
		 */
		is_rogue = (idx != 0);
	}
	if (is_rogue) {
		char detail[128];

		snprintf(detail, sizeof(detail), "DHCP %s from %.45s",
			 msg_type == 2 ? "OFFER" : "ACK", srv_ip);
		if (ndr_record_event("rogue_dhcp", "critical", detail))
			g.ndr.rogue_dhcp_total++;
	}
}

/* At most ARP_NEW_EVENTS_PER_MIN "arp_new" live events per 60 s window (`now` = mono s). */
static bool arp_new_event_allowed(time_t now)
{
	if (now - g.arp_new_win >= 60) {
		g.arp_new_win = now;
		g.arp_new_cnt = 0;
	}
	if (g.arp_new_cnt >= ARP_NEW_EVENTS_PER_MIN)
		return false;
	g.arp_new_cnt++;
	return true;
}

static void upsert_learned_arp(const char *mac, const char *ip)
{
	time_t now = mono_sec();
	int oldest = 0;

	if (!mac || !ip || !is_mac_token(mac) || !is_ipv4_chars(ip))
		return;
	for (int i = 0; i < g.n_learned_arp; i++) {
		if (strcmp(g.learned_arp[i].ip, ip) == 0 &&
		    strcmp(g.learned_arp[i].mac, mac) != 0 &&
		    (now - g.learned_arp[i].last_seen) <= 300) {
			char detail[128];
			bool is_gw = (g.gw_ping.target[0] &&
				      strcmp(ip, g.gw_ping.target) == 0);

			snprintf(detail, sizeof(detail), "%.45s: %.20s -> %.20s",
				 ip, g.learned_arp[i].mac, mac);
			if (ndr_record_event("arp_spoof",
					     is_gw ? "critical" : "warn",
					     detail))
				g.ndr.arp_spoof_total++;
		}
	}
	for (int i = 0; i < g.n_learned_arp; i++) {
		if (strcmp(g.learned_arp[i].mac, mac) == 0) {
			if (strcmp(g.learned_arp[i].ip, ip) != 0) {
				str_copy(g.learned_arp[i].ip,
					 sizeof(g.learned_arp[i].ip), ip);
				g.learned_arp_dirty = true;
			}
			g.learned_arp[i].last_seen = now;
			return;
		}
		if (g.learned_arp[i].last_seen < g.learned_arp[oldest].last_seen)
			oldest = i;
	}
	int slot = (g.n_learned_arp < MAX_HOSTS) ? g.n_learned_arp++ : oldest;
	str_copy(g.learned_arp[slot].mac, sizeof(g.learned_arp[slot].mac), mac);
	str_copy(g.learned_arp[slot].ip, sizeof(g.learned_arp[slot].ip), ip);
	g.learned_arp[slot].last_seen = now;
	g.learned_arp_dirty = true;
	/* Rate-limited: a flood of fake senders must not rotate real events out of the ring */
	if (g.start_time > 0 && (now - g.start_time) > 30 && arp_new_event_allowed(now)) {
		char arp_det[128];

		snprintf(arp_det, sizeof(arp_det), "%.45s (%.20s)", ip, mac);
		record_live_event("arp_new", "info", arp_det);
	}
}

/*
 * An ARP sender hardware address that differs from the Ethernet source of the
 * frame carrying it is forged (or proxied): never learn it as a host binding.
 */
static bool arp_sender_matches_l2(const char *arp_mac, const uint8_t *l2, size_t l2_len)
{
	char l2s[24];

	if (!arp_mac || !l2 || l2_len != 6)
		return false;
	snprintf(l2s, sizeof(l2s), "%02x:%02x:%02x:%02x:%02x:%02x",
		 l2[0], l2[1], l2[2], l2[3], l2[4], l2[5]);
	return strcmp(arp_mac, l2s) == 0;
}

static int find_arp_mac_idx(const struct host_entry *arp, int n_arp, const char *mac)
{
	for (int i = 0; i < n_arp; i++) {
		if (strcmp(arp[i].ip, mac) == 0)
			return i;
	}
	return -1;
}

#if defined(__linux__) && !defined(I29PROD_UNIT_TEST)
static struct uloop_fd arp_ufd;
static unsigned int g_sniff_ifidx;	/* br-lan ifindex the sniffers are bound to */
static bool g_sniff_rebind;		/* set on hard recv errors (ENETDOWN, ENXIO...) */

static void on_arp_readable(struct uloop_fd *u, unsigned int events)
{
	uint8_t pkt[64];
	char mac[24], ip[48];

	(void)events;
	for (int i = 0; i < 32; i++) {
		struct sockaddr_ll from;
		socklen_t flen = sizeof(from);
		ssize_t n = recvfrom(u->fd, pkt, sizeof(pkt), 0,
				     (struct sockaddr *)&from, &flen);
		if (n <= 0) {
			if (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR)
				g_sniff_rebind = true;	/* e.g. ENETDOWN after br-lan re-creation */
			break;
		}
		if (parse_arp_ipv4_frame(pkt, (size_t)n, mac, sizeof(mac),
					 ip, sizeof(ip)) &&
		    arp_sender_matches_l2(mac, from.sll_addr, from.sll_halen))
			upsert_learned_arp(mac, ip);
	}
}

static int arp_listener_init(unsigned int ifidx)
{
	struct sockaddr_ll sll;
	int fd;

	fd = socket(AF_PACKET, SOCK_DGRAM | SOCK_NONBLOCK | SOCK_CLOEXEC,
		    htons(ETH_P_ARP));
	if (fd < 0)
		return -1;
	memset(&sll, 0, sizeof(sll));
	sll.sll_family = AF_PACKET;
	sll.sll_protocol = htons(ETH_P_ARP);
	sll.sll_ifindex = (int)ifidx;
	if (bind(fd, (struct sockaddr *)&sll, sizeof(sll)) < 0) {
		close(fd);
		return -1;
	}
	arp_ufd.fd = fd;
	arp_ufd.cb = on_arp_readable;
	uloop_fd_add(&arp_ufd, ULOOP_READ);
	return 0;
}

static struct uloop_fd dhcp_ufd;

static void on_dhcp_readable(struct uloop_fd *u, unsigned int events)
{
	uint8_t pkt[576];
	char srv_ip[48];
	uint8_t msg_type = 0;

	(void)events;
	for (int i = 0; i < 16; i++) {
		ssize_t n = recv(u->fd, pkt, sizeof(pkt), 0);
		if (n <= 0) {
			if (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR)
				g_sniff_rebind = true;
			break;
		}
		if (parse_dhcp_offer_frame(pkt, (size_t)n, srv_ip,
					   sizeof(srv_ip), &msg_type))
			ndr_observe_dhcp_server(srv_ip, msg_type);
	}
}

static int dhcp_listener_init(unsigned int ifidx)
{
	struct sockaddr_ll sll;
	/* Match IPv4 UDP sport=67 -> dport=68 cleanly with variable IHL */
	static struct sock_filter bpf_code[] = {
		BPF_STMT(BPF_LD | BPF_B | BPF_ABS, 9),
		BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, 17, 0, 5),
		BPF_STMT(BPF_LDX | BPF_B | BPF_MSH, 0),
		BPF_STMT(BPF_LD | BPF_H | BPF_IND, 0),
		BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, 67, 0, 2),
		BPF_STMT(BPF_LD | BPF_H | BPF_IND, 2),
		BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, 68, 1, 0),
		BPF_STMT(BPF_RET | BPF_K, 0),
		BPF_STMT(BPF_RET | BPF_K, 576),
	};
	struct sock_fprog bpf = {
		.len = ARRAY_SIZE(bpf_code),
		.filter = bpf_code,
	};
	int fd;

	/*
	 * Protocol 0: the socket receives nothing until bind() sets ETH_P_IP, so the
	 * BPF filter is in place before the first packet. Without the filter this
	 * callback would see every IPv4 packet on br-lan: refuse to run unfiltered.
	 */
	fd = socket(AF_PACKET, SOCK_DGRAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
	if (fd < 0)
		return -1;
	if (setsockopt(fd, SOL_SOCKET, SO_ATTACH_FILTER, &bpf, sizeof(bpf)) != 0) {
		close(fd);
		return -1;
	}
	memset(&sll, 0, sizeof(sll));
	sll.sll_family = AF_PACKET;
	sll.sll_protocol = htons(ETH_P_IP);
	sll.sll_ifindex = (int)ifidx;
	if (bind(fd, (struct sockaddr *)&sll, sizeof(sll)) < 0) {
		close(fd);
		return -1;
	}
	dhcp_ufd.fd = fd;
	dhcp_ufd.cb = on_dhcp_readable;
	uloop_fd_add(&dhcp_ufd, ULOOP_READ);
	return 0;
}

static void sniffer_close(struct uloop_fd *u)
{
	if (u->fd > 0) {
		uloop_fd_delete(u);
		close(u->fd);
	}
	u->fd = -1;
}

/*
 * (Re)bind the passive ARP/DHCP sniffers to the current br-lan. Called at start
 * and from the slow timer: br-lan may not exist yet at boot, and a
 * `network restart` re-creates it with a new ifindex, which leaves sockets bound
 * to the old one silently deaf.
 */
static void sniffers_maintain(void)
{
	unsigned int ifidx = if_nametoindex("br-lan");

	if (ifidx == g_sniff_ifidx && !g_sniff_rebind &&
	    (ifidx == 0 || (arp_ufd.fd > 0 && dhcp_ufd.fd > 0)))
		return;
	sniffer_close(&arp_ufd);
	sniffer_close(&dhcp_ufd);
	g_sniff_rebind = false;
	g_sniff_ifidx = ifidx;
	if (!ifidx)
		return;
	if (arp_listener_init(ifidx) != 0)
		arp_ufd.fd = -1;
	if (dhcp_listener_init(ifidx) != 0)
		dhcp_ufd.fd = -1;
}
#endif
