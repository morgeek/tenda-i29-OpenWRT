#define _POSIX_C_SOURCE 200809L
#define _XOPEN_SOURCE 700	/* realpath() in musl 1.1 */
#define _DEFAULT_SOURCE

#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>	/* strcasecmp: musl does not expose it through <string.h> here */
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#ifdef __linux__
#include <net/if.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <linux/genetlink.h>
#include <linux/netlink.h>
#endif

#if defined(__linux__) && !defined(I29PROD_UNIT_TEST)
#include <arpa/inet.h>
#include <linux/filter.h>
#include <linux/if_ether.h>
#include <linux/if_packet.h>
#include <linux/rtnetlink.h>
#include <linux/neighbour.h>
#include <sys/ioctl.h>
#endif
#include <libubox/blobmsg.h>
#include <libubox/uloop.h>
#include <libubus.h>

#ifndef ARRAY_SIZE
#define ARRAY_SIZE(x) (sizeof(x) / sizeof((x)[0]))
#endif

#define I29PROD_VERSION       "2.8.0"
#define FAST_TICK_MS          2500
#define FAST_IDLE_MS          10000
#define MED_TICK_MS           10000
#define MED_IDLE_MS           20000
#define SLOW_TICK_MS          30000
#define IDLE_AFTER_SEC        30
#define HIST_CAP              2880
#define HIST_INTERVAL_SEC     30
#define MAX_RADIOS            8
#define MAX_STATIONS          128
#define MAX_PORTS             2
#define MAX_NETDEVS           5
#define MAX_HOSTS             256
#define MAX_ALERTS            12
#define CMD_BUF_SZ            32768
#define FILE_BUF_SZ           32768
#define PROM_TMP_PATH         "/tmp/i29prod.prom.tmp"
#define PROM_PATH             "/tmp/i29prod.prom"
/* Written by i29-health-guard.sh while a Wi-Fi band is down: one line, the alert text */
#define WIFI_ALERT_PATH       "/tmp/i29_wifi.alert"
/* Written by i29-health-guard.sh --led while the targets of the uplink watchdog do not answer (Linux 6.12) */
#define UPLINK_ALERT_PATH     "/tmp/i29_uplink.alert"
/* Written by i29-cfgbackup while the settings could not be put back after an installation (Linux 6.12) */
#define RESTORE_ALERT_PATH    "/tmp/i29_restore.alert"

struct radio_info {
	char ifname[24];		/* name shown by /pro/: the stock one on both systems */
	char dev[24];			/* interface of the system; same as ifname on stock */
	int phy;			/* N of phyN, -1 if unknown */
	bool has_load;			/* channel load alone, without the stock airtime figures */
	char bssid[20];
	char ssid[68];
	char type[16];
	char width[24];
	char band[16];
	int channel;
	int freq;
	double txpower;
	bool has_txpower;
	int noise_dbm;
	bool has_noise;
	uint64_t disconnections;
	bool has_disconn;
	uint64_t rx_dropped;
	bool has_rxd;
	int channel_load_pct;
	int channel_util_pct;
	int airtime_pct;
	uint64_t airtime_eff_bps;
	bool has_airtime;
	uint64_t probe_resp_sent;
	uint64_t probe_resp_dropped;
	bool has_probes;
};

struct peer_flow {
	char mac[20];
	double tx_mbps;
	double rx_mbps;
	int rssi;
	bool has_rssi;
	int snr_db;
	bool has_snr;
	int airtime_pct;
	bool has_airtime;
	uint64_t airtime_eff_bps;
};

struct station_info {
	char ifname[24];
	char band[16];
	char ssid[68];
	char mac[20];
	char ip[48];
	char ipv6[64];
	char hostname[64];
	int signal;
	bool has_signal;
	int snr_db;
	bool has_snr;
	double tx_mbps;
	double rx_mbps;
	int airtime_pct;
	bool has_airtime;
	uint64_t airtime_eff_bps;
	char tx_bitrate[64];
	uint64_t rx_bytes;
	uint64_t tx_bytes;
	uint32_t tx_retries;
	uint32_t tx_failed;
	uint32_t inactive_ms;
	uint32_t connected_sec;
};

struct switch_port {
	char name[16];
	char role[16];
	bool up;
	int speed;
	char duplex[8];
};

/* Cable drops per RJ45 socket, counted since i29prod started. Kept apart from
 * struct switch_port because parse_switch_port() clears that one on each read. */
struct port_flap {
	bool seen;              /* at least one reading done */
	bool last_up;
	uint32_t downs;         /* up -> down transitions */
	time_t last_down;       /* wall clock of the last drop, 0 = never */
	time_t last_change;     /* monotonic time of the last up/down change */
};

struct netdev_info {
	char name[16];
	bool present;
	uint64_t rx_bytes;
	uint64_t tx_bytes;
	bool hw_rmon;
	bool has_errs;			/* error counters without hw_rmon (Linux 6.12) */
	uint64_t rx_fcs_err;
	uint64_t rx_drops;
	uint64_t tx_drops;
};

struct ppa_info {
	bool lan_enabled;
	bool wan_enabled;
	uint32_t lan_max;
	uint32_t lan_collisions;
	uint32_t wan_max;
	uint32_t wan_collisions;
	uint32_t bridge_hw;
	uint32_t bridge_sw;
	uint32_t route_hw;
	uint32_t route_sw;
	uint32_t mpe_ipv4;
	uint32_t mpe_ipv6;
	bool mpe_accel;
	uint8_t hw_ratio_pct;
	uint8_t bridge_hw_pct;
};

struct services_info {
	bool dropbear;
	bool uhttpd;
	bool rpcd;
	bool steerd;
	bool thermal;
	bool watchdog;
	bool tenda_ui;
	bool ucloud;
	bool iperf3;
};

struct host_entry {
	char ip[48];
	char name[64];
};

struct rdns_entry {
	char ip[48];
	time_t ts;
	char host[64];
};

struct learned_arp_entry {
	char mac[24];
	char ip[48];
	time_t last_seen;
};

struct ping_stat {
	bool ok;
	char target[32];
	double rtt_ms;
	double jitter_ms;
	int loss_pct;
};

#define MAX_NDR_EVENTS        16
#define MAX_DHCP_SERVERS      8
#define NDR_DHCP_SERVER_TTL   (24 * 3600)	/* forget non-baseline servers silent for 24 h */
#define ARP_NEW_EVENTS_PER_MIN 20
#define MAX_LIVE_EVENTS       32

struct live_event {
	time_t ts;
	char kind[16];
	char severity[12];
	char detail[128];
};

struct prev_sta_snap {
	char mac[20];
	char band[12];
};

struct ndr_event {
	time_t wall_ts;
	time_t mono_ts;
	char type[20];
	char severity[12];
	char detail[128];
};

struct ndr_state {
	uint32_t arp_spoof_total;
	uint32_t rogue_dhcp_total;
	char dhcp_servers[MAX_DHCP_SERVERS][48];
	time_t dhcp_seen[MAX_DHCP_SERVERS];	/* mono_sec() of last frame per server */
	int n_dhcp_servers;
	char dhcp_allow[MAX_DHCP_SERVERS][48];
	int n_dhcp_allow;
	struct ndr_event events[MAX_NDR_EVENTS];
	int n_events;
	int head;
};

struct hist_sample {
	uint32_t ts;
	uint64_t eth1;
	uint64_t w5g;
	uint64_t w24g;
	int16_t temp;
	double cpu;
	uint16_t sta;
	uint16_t gw_ms_x10;
	uint16_t wan_ms_x10;
};

struct i29_state {
	time_t start_time;
	time_t last_prom_ts;
	time_t last_rdns_trigger;

	/* Passive C Mini-NDR */
	struct ndr_state ndr;

	/* Thermal */
	bool has_temp;
	int temp_c;
	int temp_raw;
	bool has_rf24_temp;
	int rf24_temp_c;
	bool has_rf5_temp;
	int rf5_temp_c;
	bool has_soc_temp;		/* Linux 6.12 only */
	int soc_temp_c;

	/* CPUfreq */
	uint32_t cpu_freq_khz;
	uint32_t cpu_min_khz;
	uint32_t cpu_max_khz;
	char cpu_governor[24];

	/* Medium cache (10s) */
	struct ppa_info ppa;
	struct switch_port ports[MAX_PORTS];
	struct port_flap port_flaps[MAX_PORTS];
	struct radio_info radios[MAX_RADIOS];
	int n_radios;

	/* Slow cache (30s) */
	bool cron_clean;
	uint64_t ssh_rl_drops;
	uint64_t web_rl_drops;
	struct ping_stat gw_ping;
	struct ping_stat wan_ping;

	/* Fast state (2.5s) */
	struct services_info services;
	struct station_info stations[MAX_STATIONS];
	int n_stations;
	struct netdev_info netdevs[MAX_NETDEVS];

	/* LEDs & Rollback */
	int green_brightness;
	int red_brightness;
	char green_trigger[32];
	bool rollback_armed;
	uint32_t rollback_remaining;

	/* System */
	uint64_t uptime_sec;
	char load_str[64];
	char load1[16];
	char load5[16];
	char load15[16];
	int cpus;
	double cpu_pct;
	uint64_t prev_cpu_total;
	uint64_t prev_cpu_idle;
	bool has_prev_cpu;
	uint64_t mem_total_kb;
	uint64_t mem_free_kb;
	uint64_t mem_avail_kb;
	uint64_t ov_tot_kb;
	uint64_t ov_use_kb;
	uint64_t ov_avl_kb;
	char ov_pct[12];

	/* Health */
	bool health_ok;
	bool chk_thermal_guard;
	bool chk_temp_ok;
	bool chk_ppa_lan;
	bool chk_ppa_wan;
	bool chk_watchdog;
	bool chk_steerd;
	bool chk_mem_ok;
	bool chk_overlay_ok;
	bool chk_ucloud_stopped;
	bool chk_cron_clean;
	char alerts[MAX_ALERTS][64];
	int n_alerts;

	/* Ring buffer (6h @ 30s) */
	struct hist_sample hist[HIST_CAP];
	int hist_head;
	int hist_count;
	time_t last_hist_ts;

	/* Stats */
	uint64_t fast_ticks;
	uint64_t med_ticks;
	uint64_t slow_ticks;
	uint64_t prom_writes;
	uint64_t rpc_get_fast;
	uint64_t rpc_get_history;
	uint64_t rpc_get_stats;
	double last_fast_ms;
	double avg_fast_ms;
	double last_med_ms;

	/* Adaptive idle scheduler */
	time_t last_rpc_ts;
	time_t last_fast_ts;
	bool idle_mode;
	int cur_fast_ms;

	/* Hardware auto-detection & zero-fork nl80211 */
	bool owrt;			/* OpenWrt 25.12 on Linux 6.12, not the stock 4.9 system */
	bool hw_offload;		/* fw4 flow offload to the hardware is on (6.12) */
	bool cap_mtlk;
	bool cap_ppa;
	bool cap_gswip;
	bool cap_eip97;
	bool nl_ready;
	bool gswip_ioctl_ok;
	int gswip_fd[2];
	int nl_sock;
	uint16_t nl80211_id;
	uint32_t nl_seq;
	char watch_if[MAX_NETDEVS][24];		/* names shown by /pro/ */
	char watch_dev[MAX_NETDEVS][24];	/* the interfaces of Linux 6.12 behind them */

	/* Passive L2 ARP cache */
	struct learned_arp_entry learned_arp[MAX_HOSTS];
	int n_learned_arp;
	bool learned_arp_dirty;
	time_t last_arp_flush;
	time_t arp_new_win;	/* rate window for "arp_new" live events */
	int arp_new_cnt;

	/* Live network event feed (pack 2) */
	struct live_event live_events[MAX_LIVE_EVENTS];
	int live_ev_head;
	int live_ev_count;
	struct prev_sta_snap prev_stas[MAX_STATIONS];
	int n_prev_stas;
	bool stas_primed;
	uint8_t gw_state_prev; /* 0=unknown, 1=down, 2=up */

	/* Native C thermal guard & cfgbackup watch (T245, image 18) */
	bool th_native;
	char th_state[12];
	int th_hot_cnt;
	int th_blind_cnt;
	bool th_radio_capped;
	bool th_cpu_throttled;
	time_t cfg_last_save;
	pid_t bg_child_pid;
};

static struct i29_state g;
static struct ubus_context *g_ctx;
static struct uloop_timeout t_fast;
static struct uloop_timeout t_med;
static struct uloop_timeout t_slow;
static struct uloop_timeout t_reconn;
static struct blob_buf b;

static void init_default_watch_if(void)
{
	static const char *const DEF_IF[MAX_NETDEVS] = {
		"eth1", "eth0_4", "br-lan", "wlan2.1", "wlan0.1"
	};
	for (int i = 0; i < MAX_NETDEVS; i++)
		snprintf(g.watch_if[i], sizeof(g.watch_if[i]), "%s", DEF_IF[i]);
}

static double now_ms(void)
{
	struct timespec ts;

	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (double)ts.tv_sec * 1000.0 + (double)ts.tv_nsec / 1000000.0;
}

static time_t mono_sec(void)
{
	struct timespec ts;

	clock_gettime(CLOCK_MONOTONIC, &ts);
	return ts.tv_sec;
}

static double round1(double x)
{
	if (x <= 0.0)
		return 0.0;
	return (double)((long long)(x * 10.0 + 0.5)) / 10.0;
}

static double round2(double x)
{
	if (x <= 0.0)
		return 0.0;
	return (double)((long long)(x * 100.0 + 0.5)) / 100.0;
}

static void str_copy(char *dst, size_t dst_sz, const char *src)
{
	if (!dst || dst_sz == 0)
		return;
	if (!src) {
		dst[0] = '\0';
		return;
	}
	snprintf(dst, dst_sz, "%s", src);
}

static void str_trim_right(char *s)
{
	size_t n = strlen(s);

	while (n > 0 && (s[n - 1] == '\n' || s[n - 1] == '\r' ||
			 s[n - 1] == ' ' || s[n - 1] == '\t'))
		s[--n] = '\0';
}

static void str_lower_mac(char *dst, size_t dst_sz, const char *src)
{
	size_t i = 0;

	while (i < 17 && src[i] && i + 1 < dst_sz) {
		dst[i] = (char)tolower((unsigned char)src[i]);
		i++;
	}
	dst[i] = '\0';
}

static bool is_mac_token(const char *s)
{
	int i;

	if (!s || strlen(s) < 17)
		return false;
	for (i = 0; i < 17; i++) {
		if ((i % 3) == 2) {
			if (s[i] != ':')
				return false;
		} else if (!isxdigit((unsigned char)s[i])) {
			return false;
		}
	}
	return s[17] == '\0' || isspace((unsigned char)s[17]);
}

static ssize_t read_file_buf(const char *path, char *buf, size_t sz)
{
	FILE *f;
	size_t n;

	if (!buf || sz == 0)
		return -1;
	buf[0] = '\0';
	f = fopen(path, "rb");
	if (!f)
		return -1;
	n = fread(buf, 1, sz - 1, f);
	fclose(f);
	buf[n] = '\0';
	return (ssize_t)n;
}

static int64_t mono_ms(void)
{
	struct timespec ts;

	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

/*
 * Run `cmd` via /bin/sh and capture stdout, with a hard deadline. i29prod is a
 * single uloop thread: a hung command (mtlk `iw ... iwlwav` calls are known to
 * stall) used to freeze ubus, the timers and the sniffers with popen(). On
 * timeout the whole process group is SIGKILLed and the partial output returned.
 */
static ssize_t exec_cmd_buf_timeout(const char *cmd, char *buf, size_t sz, int timeout_ms)
{
	int pfd[2];
	pid_t pid;
	size_t tot = 0;
	int64_t deadline;
	bool kill_it = false;

	if (!cmd || !buf || sz == 0)
		return -1;
	buf[0] = '\0';
	if (pipe(pfd) != 0)
		return -1;
	fcntl(pfd[0], F_SETFD, FD_CLOEXEC);
	fcntl(pfd[1], F_SETFD, FD_CLOEXEC);
	pid = fork();
	if (pid < 0) {
		close(pfd[0]);
		close(pfd[1]);
		return -1;
	}
	if (pid == 0) {
		int devnull = open("/dev/null", O_RDWR);

		setpgid(0, 0);
		dup2(pfd[1], STDOUT_FILENO);
		if (devnull >= 0)
			dup2(devnull, STDIN_FILENO);
		signal(SIGPIPE, SIG_DFL);
		execl("/bin/sh", "sh", "-c", cmd, (char *)NULL);
		_exit(127);
	}
	setpgid(pid, pid);	/* also from the parent: no race with kill(-pid) */
	close(pfd[1]);
	deadline = mono_ms() + timeout_ms;
	for (;;) {
		struct pollfd p = { .fd = pfd[0], .events = POLLIN };
		int64_t left = deadline - mono_ms();
		ssize_t r;
		int pr;

		if (left <= 0) {
			kill_it = true;
			break;
		}
		pr = poll(&p, 1, (int)left);
		if (pr < 0) {
			if (errno == EINTR)
				continue;
			kill_it = true;
			break;
		}
		if (pr == 0) {
			kill_it = true;
			break;
		}
		if (tot + 1 >= sz) {
			kill_it = true;	/* output cap reached: same truncation as before */
			break;
		}
		r = read(pfd[0], buf + tot, sz - 1 - tot);
		if (r < 0) {
			if (errno == EINTR || errno == EAGAIN)
				continue;
			kill_it = true;
			break;
		}
		if (r == 0)
			break;	/* EOF */
		tot += (size_t)r;
	}
	close(pfd[0]);
	buf[tot] = '\0';
	/* Kill the whole group (sh and e.g. a hung iw) BEFORE reaping, never after:
	 * once the leader is reaped its pgid could be reused. */
	if (kill_it)
		kill(-pid, SIGKILL);
	/* Reap without blocking past the deadline: a child that closed stdout but
	 * keeps running is killed with its process group. */
	for (;;) {
		pid_t w = waitpid(pid, NULL, kill_it ? 0 : WNOHANG);

		if (w == pid || (w < 0 && errno == ECHILD))
			break;
		if (w < 0 && errno == EINTR)
			continue;
		if (!kill_it && mono_ms() < deadline) {
			struct timespec nap = { 0, 10 * 1000000 };

			nanosleep(&nap, NULL);
			continue;
		}
		kill(-pid, SIGKILL);
		kill_it = true;
	}
	return (ssize_t)tot;
}

#define EXEC_CMD_TIMEOUT_MS 4000

static ssize_t exec_cmd_buf(const char *cmd, char *buf, size_t sz)
{
	return exec_cmd_buf_timeout(cmd, buf, sz, EXEC_CMD_TIMEOUT_MS);
}

static const char *skip_ws(const char *p)
{
	while (*p == ' ' || *p == '\t')
		p++;
	return p;
}

static bool parse_u64_after(const char *hay, const char *key, uint64_t *out)
{
	const char *p = strstr(hay, key);
	char *end = NULL;
	unsigned long long v;

	if (!p)
		return false;
	p += strlen(key);
	while (*p && (*p == ' ' || *p == '\t' || *p == ':'))
		p++;
	if (!isdigit((unsigned char)*p))
		return false;
	v = strtoull(p, &end, 10);
	if (end == p)
		return false;
	*out = (uint64_t)v;
	return true;
}

static bool parse_u64_before(const char *hay, const char *key, uint64_t *out)
{
	const char *p = strstr(hay, key);
	const char *s;

	if (!p)
		return false;
	s = p;
	while (s > hay && (s[-1] == ' ' || s[-1] == '\t'))
		s--;
	while (s > hay && isdigit((unsigned char)s[-1]))
		s--;
	if (!isdigit((unsigned char)*s))
		return false;
	*out = (uint64_t)strtoull(s, NULL, 10);
	return true;
}

static bool parse_int_after(const char *hay, const char *key, int *out)
{
	const char *p = strstr(hay, key);
	char *end = NULL;
	long v;

	if (!p)
		return false;
	p += strlen(key);
	while (*p && (*p == ' ' || *p == '\t' || *p == ':'))
		p++;
	if (!isdigit((unsigned char)*p) && *p != '-')
		return false;
	v = strtol(p, &end, 10);
	if (end == p)
		return false;
	*out = (int)v;
	return true;
}

/* ---------- Collectors ---------- */

/* Linux 6.12 side, defined together below: "What differs on Linux 6.12" */
static bool detect_owrt(void);
static void owrt_collect_netdev(void);
static bool owrt_net_stat(const char *dev, const char *what, uint64_t *out);
static bool owrt_read_port(const char *dev, struct switch_port *pt);
static void owrt_collect_offload(void);
static void owrt_map_wifi(void);
static void owrt_collect_temp(void);
static void owrt_parse_survey(const char *buf, struct radio_info *r);
static void owrt_parse_nft_ratelimit(char *buf);
static void owrt_eval_health(void);
static void parse_uci_iface_override(const char *raw, const char *opt,
				     char *dst, size_t dst_sz);

static void collect_procs(void)
{
	DIR *d;
	struct dirent *de;
	char path[320];
	char cmd[512];
	struct services_info sv;

	memset(&sv, 0, sizeof(sv));
	d = opendir("/proc");
	if (!d) {
		g.services = sv;
		return;
	}
	while ((de = readdir(d)) != NULL) {
		const char *s = de->d_name;
		size_t i = 0;
		ssize_t n;
		int fd;

		if (!isdigit((unsigned char)s[0]))
			continue;
		while (s[i] && isdigit((unsigned char)s[i]))
			i++;
		if (s[i] != '\0' || i > 16)
			continue;

		snprintf(path, sizeof(path), "/proc/%s/cmdline", s);
		fd = open(path, O_RDONLY);
		if (fd < 0)
			continue;
		n = read(fd, cmd, sizeof(cmd) - 1);
		close(fd);
		if (n <= 0)
			continue;
		cmd[n] = '\0';
		for (ssize_t k = 0; k < n; k++) {
			if (cmd[k] == '\0')
				cmd[k] = ' ';
		}
		if (strstr(cmd, "/usr/sbin/dropbear"))
			sv.dropbear = true;
		if (strstr(cmd, "/usr/sbin/uhttpd"))
			sv.uhttpd = true;
		if (strstr(cmd, "/sbin/rpcd"))
			sv.rpcd = true;
		if (strstr(cmd, "steerd"))
			sv.steerd = true;
		if (strstr(cmd, "limitTemperature.sh"))
			sv.thermal = true;
		if (strstr(cmd, "ap_watchdog.sh"))
			sv.watchdog = true;
		if (strncmp(cmd, "/usr/sbin/httpd", 15) == 0 &&
		    (cmd[15] == ' ' || cmd[15] == '\0'))
			sv.tenda_ui = true;
		if (strstr(cmd, "/bin/ucloud"))
			sv.ucloud = true;
		if (strstr(cmd, "iperf3 -s"))
			sv.iperf3 = true;
		if (g.owrt) {
			/* i29-thermal replaces limitTemperature.sh, usteer or DAWN steerd, and
			 * procd restarts hostapd, which is what ap_watchdog.sh did. */
			if (strstr(cmd, "i29-thermal"))
				sv.thermal = true;
			if (strstr(cmd, "usteer") || strstr(cmd, "dawn"))
				sv.steerd = true;
			if (strncmp(cmd, "/sbin/procd", 11) == 0)
				sv.watchdog = true;
		}
	}
	closedir(d);
	if (g.th_native)
		sv.thermal = true;
	g.services = sv;
}

static void parse_cpufreq_bufs(const char *cur_b, const char *min_b,
			       const char *max_b, const char *gov_b,
			       struct i29_state *st);

static void collect_sys_metrics(void)
{
	static char buf[8192];
	char *line;
	char *save = NULL;

	/* /proc/meminfo */
	if (read_file_buf("/proc/meminfo", buf, sizeof(buf)) > 0) {
		uint64_t v;
		if (parse_u64_after(buf, "MemTotal:", &v))
			g.mem_total_kb = v;
		if (parse_u64_after(buf, "MemFree:", &v))
			g.mem_free_kb = v;
		if (parse_u64_after(buf, "MemAvailable:", &v))
			g.mem_avail_kb = v;
	}

	/* /proc/uptime */
	if (read_file_buf("/proc/uptime", buf, sizeof(buf)) > 0)
		g.uptime_sec = strtoull(buf, NULL, 10);

	/* /proc/loadavg */
	if (read_file_buf("/proc/loadavg", buf, sizeof(buf)) > 0) {
		char l1[16] = "0", l5[16] = "0", l15[16] = "0";
		if (sscanf(buf, "%15s %15s %15s", l1, l5, l15) >= 3) {
			str_copy(g.load1, sizeof(g.load1), l1);
			str_copy(g.load5, sizeof(g.load5), l5);
			str_copy(g.load15, sizeof(g.load15), l15);
			snprintf(g.load_str, sizeof(g.load_str), "%s %s %s",
				 l1, l5, l15);
		}
	}

	/* /proc/cpuinfo (count once) */
	if (g.cpus == 0 && read_file_buf("/proc/cpuinfo", buf, sizeof(buf)) > 0) {
		int cnt = 0;
		for (line = strtok_r(buf, "\n", &save); line;
		     line = strtok_r(NULL, "\n", &save)) {
			if (strncmp(line, "processor", 9) == 0 &&
			    strchr(line, ':'))
				cnt++;
		}
		g.cpus = cnt > 0 ? cnt : 1;
	}

	/* /proc/stat CPU % */
	if (read_file_buf("/proc/stat", buf, sizeof(buf)) > 0) {
		unsigned long long c[8] = {0};
		char *nl = strchr(buf, '\n');
		int n;

		if (nl)
			*nl = '\0';
		n = sscanf(buf, "cpu %llu %llu %llu %llu %llu %llu %llu %llu",
			   &c[0], &c[1], &c[2], &c[3],
			   &c[4], &c[5], &c[6], &c[7]);
		if (n >= 4) {
			uint64_t tot = 0;
			uint64_t idle = (uint64_t)(c[3] + c[4]);

			for (int i = 0; i < n && i < 8; i++)
				tot += (uint64_t)c[i];
			if (g.has_prev_cpu && tot > g.prev_cpu_total) {
				uint64_t dtot = tot - g.prev_cpu_total;
				uint64_t didle = (idle >= g.prev_cpu_idle)
						 ? (idle - g.prev_cpu_idle)
						 : 0;
				double raw_pct = ((double)(dtot - didle) * 100.0) /
						 (double)dtot;
				if (raw_pct < 0.0)
					raw_pct = 0.0;
				g.cpu_pct = round1(raw_pct);
			}
			g.prev_cpu_total = tot;
			g.prev_cpu_idle = idle;
			g.has_prev_cpu = true;
		}
	}

	/* statvfs("/overlay") */
	{
		struct statvfs sv;
		if (statvfs("/overlay", &sv) == 0) {
			uint64_t fr = sv.f_frsize ? sv.f_frsize : sv.f_bsize;
			if (fr == 0)
				fr = 4096;
			g.ov_tot_kb = (uint64_t)sv.f_blocks * fr / 1024ULL;
			g.ov_avl_kb = (uint64_t)sv.f_bavail * fr / 1024ULL;
			g.ov_use_kb = (g.ov_tot_kb > g.ov_avl_kb)
				      ? (g.ov_tot_kb - g.ov_avl_kb)
				      : 0;
			if (g.ov_tot_kb > 0) {
				unsigned pct = (unsigned)((g.ov_use_kb * 100ULL +
							   g.ov_tot_kb / 2ULL) /
							  g.ov_tot_kb);
				snprintf(g.ov_pct, sizeof(g.ov_pct), "%u%%", pct);
			} else {
				str_copy(g.ov_pct, sizeof(g.ov_pct), "0%");
			}
		}
	}

	/* Zero-fork CPUfreq sysfs reads */
	{
		char fbuf[64], minb[64], maxb[64], govb[64];

		read_file_buf("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq", fbuf, sizeof(fbuf));
		read_file_buf("/sys/devices/system/cpu/cpu0/cpufreq/scaling_min_freq", minb, sizeof(minb));
		read_file_buf("/sys/devices/system/cpu/cpu0/cpufreq/scaling_max_freq", maxb, sizeof(maxb));
		read_file_buf("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor", govb, sizeof(govb));
		parse_cpufreq_bufs(fbuf, minb, maxb, govb, &g);
	}
}

static void collect_leds_and_rollback(void)
{
	char buf[256];
	char *lb;
	char *rb;

	if (read_file_buf("/sys/class/leds/green_led/brightness",
			  buf, sizeof(buf)) > 0)
		g.green_brightness = atoi(buf);
	if (read_file_buf("/sys/class/leds/red_led/brightness",
			  buf, sizeof(buf)) > 0)
		g.red_brightness = atoi(buf);

	str_copy(g.green_trigger, sizeof(g.green_trigger), "none");
	if (read_file_buf("/sys/class/leds/green_led/trigger",
			  buf, sizeof(buf)) > 0) {
		lb = strchr(buf, '[');
		rb = lb ? strchr(lb + 1, ']') : NULL;
		if (lb && rb && rb > lb + 1) {
			size_t len = (size_t)(rb - lb - 1);
			if (len >= sizeof(g.green_trigger))
				len = sizeof(g.green_trigger) - 1;
			memcpy(g.green_trigger, lb + 1, len);
			g.green_trigger[len] = '\0';
		}
	}

	if (read_file_buf("/tmp/i29_rollback.exp", buf, sizeof(buf)) > 0) {
		time_t exp = (time_t)strtoull(buf, NULL, 10);
		time_t now = time(NULL);
		g.rollback_armed = true;
		g.rollback_remaining = (exp > now) ? (uint32_t)(exp - now) : 0;
	} else {
		g.rollback_armed = false;
		g.rollback_remaining = 0;
	}
}

static int find_netdev_idx(const char *ifn)
{
	for (int i = 0; i < MAX_NETDEVS; i++) {
		if (g.watch_if[i][0] && strcmp(g.watch_if[i], ifn) == 0)
			return i;
	}
	return -1;
}

#define GSW_IOCTL_PORT_LINK_CFG_GET 0xc02c520fUL
#define GSW_IOCTL_RMON_PORT_GET     0xc0d04101UL
#define GSW_LINK_CFG_SZ             44
#define GSW_RMON_PORT_SZ            208

static uint32_t gsw_be32(const uint8_t *p)
{
	return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
	       ((uint32_t)p[2] << 8) | (uint32_t)p[3];
}

static uint64_t gsw_be64(const uint8_t *p)
{
	return ((uint64_t)gsw_be32(p) << 32) | (uint64_t)gsw_be32(p + 4);
}

static void gsw_put_be16(uint8_t *p, uint16_t v)
{
	p[0] = (uint8_t)((v >> 8) & 0xff);
	p[1] = (uint8_t)(v & 0xff);
}

static void gswip_decode_rmon_buf(const uint8_t buf[GSW_RMON_PORT_SZ],
				  struct netdev_info *nd)
{
	nd->present = true;
	nd->hw_rmon = true;
	nd->rx_fcs_err = gsw_be32(buf + 0x30);
	nd->tx_drops = gsw_be32(buf + 0xa8);
	nd->rx_drops = gsw_be32(buf + 0xb0);
	nd->rx_bytes = gsw_be64(buf + 0xb8);
	nd->tx_bytes = gsw_be64(buf + 0xc8);
}

static void gswip_decode_link_buf(const uint8_t buf[GSW_LINK_CFG_SZ],
				  struct switch_port *pt)
{
	uint32_t duplex = gsw_be32(buf + 0x08);
	uint32_t speed = gsw_be32(buf + 0x10);
	uint32_t elink = gsw_be32(buf + 0x18);

	pt->up = (elink == 0);
	pt->speed = pt->up ? (int)speed : 0;
	str_copy(pt->duplex, sizeof(pt->duplex), (duplex == 0) ? "Full" : "Half");
}

#if defined(__linux__) && !defined(I29PROD_UNIT_TEST)
static int gswip_open_fd(int dev)
{
	char path[32];
	int fd;

	if (dev < 0 || dev > 1)
		return -1;
	if (g.gswip_fd[dev] >= 0)
		return g.gswip_fd[dev];
	snprintf(path, sizeof(path), "/dev/switch_api/%d", dev);
	fd = open(path, O_RDWR | O_CLOEXEC);
	if (fd < 0)
		fd = open(path, O_RDONLY | O_CLOEXEC);
	if (fd >= 0)
		g.gswip_fd[dev] = fd;
	return fd;
}
#endif

static void read_gswip_rmon(int dev, int port_id, struct netdev_info *nd,
			    char *buf, size_t buf_sz)
{
	char cmd[80];
	uint64_t rxb = 0, txb = 0, fcs = 0, rxd = 0, txd = 0;

	if (!g.cap_gswip)
		return;
#if defined(__linux__) && !defined(I29PROD_UNIT_TEST)
	{
		int fd = gswip_open_fd(dev);
		if (fd >= 0) {
			uint8_t raw[GSW_RMON_PORT_SZ];
			memset(raw, 0, sizeof(raw));
			gsw_put_be16(raw + 0x04, (uint16_t)port_id);
			if (ioctl(fd, GSW_IOCTL_RMON_PORT_GET, raw) == 0) {
				gswip_decode_rmon_buf(raw, nd);
				g.gswip_ioctl_ok = true;
				return;
			}
		}
	}
#endif
	snprintf(cmd, sizeof(cmd),
		 "switch_cli dev=%d GSW_RMON_PORT_GET nPortId=%d 2>/dev/null",
		 dev, port_id);
	if (exec_cmd_buf(cmd, buf, buf_sz) > 0 &&
	    parse_u64_after(buf, "nRxGoodBytes", &rxb) &&
	    parse_u64_after(buf, "nTxGoodBytes", &txb)) {
		parse_u64_after(buf, "nRxFCSErrorPkts", &fcs);
		parse_u64_after(buf, "nRxDroppedPkts", &rxd);
		parse_u64_after(buf, "nTxDroppedPkts", &txd);
		nd->present = true;
		nd->hw_rmon = true;
		nd->rx_bytes = rxb;
		nd->tx_bytes = txb;
		nd->rx_fcs_err = fcs;
		nd->rx_drops = rxd;
		nd->tx_drops = txd;
	}
}

static void collect_netdev_and_rmon(bool refresh_rmon)
{
	static char buf[16384];
	struct netdev_info saved[2];
	char *line;
	char *save = NULL;

	if (g.owrt) {
		owrt_collect_netdev();
		return;
	}
	if (!refresh_rmon) {
		for (int i = 0; i < 2; i++)
			saved[i] = g.netdevs[i];
	}

	memset(g.netdevs, 0, sizeof(g.netdevs));
	for (int i = 0; i < MAX_NETDEVS; i++)
		str_copy(g.netdevs[i].name, sizeof(g.netdevs[i].name),
			 g.watch_if[i]);

	if (!refresh_rmon) {
		for (int i = 0; i < 2; i++) {
			if (saved[i].hw_rmon)
				g.netdevs[i] = saved[i];
		}
	}

	if (read_file_buf("/proc/net/dev", buf, sizeof(buf)) > 0) {
		for (line = strtok_r(buf, "\n", &save); line;
		     line = strtok_r(NULL, "\n", &save)) {
			char *colon = strchr(line, ':');
			char ifn[24];
			int idx;
			uint64_t vals[9] = {0};
			const char *p;
			int cnt = 0;
			size_t len;

			if (!colon)
				continue;
			p = skip_ws(line);
			len = (size_t)(colon - p);
			if (len == 0 || len >= sizeof(ifn))
				continue;
			memcpy(ifn, p, len);
			ifn[len] = '\0';
			str_trim_right(ifn);

			idx = find_netdev_idx(ifn);
			if (idx < 0)
				continue;

			p = colon + 1;
			while (*p && cnt < 9) {
				while (*p && !isdigit((unsigned char)*p))
					p++;
				if (!*p)
					break;
				vals[cnt++] = strtoull(p, (char **)&p, 10);
			}
			if (cnt >= 9 && !(idx < 2 && g.netdevs[idx].hw_rmon)) {
				g.netdevs[idx].present = true;
				g.netdevs[idx].rx_bytes = vals[0];
				g.netdevs[idx].tx_bytes = vals[8];
			}
		}
	}

	if (refresh_rmon) {
		read_gswip_rmon(1, 15, &g.netdevs[0], buf, sizeof(buf));
		if (g.ports[1].up)
			read_gswip_rmon(0, 5, &g.netdevs[1], buf, sizeof(buf));
	}
}

/* ---------- What differs on Linux 6.12 (OpenWrt 25.12) ----------
 *
 * Same rules and same names as the platform layer of rpcd/i29pro: /pro/ keeps the stock
 * names (eth1 for the LAN0 socket, wlan0.1, wlan2.1...), whatever the interfaces are called.
 * Everything is read from sysfs, procfs and nl80211; what 6.12 does not count is left out
 * of the answer rather than shown as 0.
 */

/* Prefix of every path read here; set by the unit tests only. */
static const char *g_sysroot = "";

static ssize_t owrt_read(char *buf, size_t sz, const char *fmt, ...)
	__attribute__((format(printf, 3, 4)));

static ssize_t owrt_read(char *buf, size_t sz, const char *fmt, ...)
{
	char path[256];
	va_list ap;
	int n = snprintf(path, sizeof(path), "%s", g_sysroot);

	va_start(ap, fmt);
	vsnprintf(path + n, sizeof(path) - (size_t)n, fmt, ap);
	va_end(ap);
	return read_file_buf(path, buf, sz);
}

/* Anything that is not clearly the 6.12 image is the stock system. */
static bool detect_owrt(void)
{
	char buf[128];

	if (access("/proc/net/mtlk", F_OK) == 0 || access("/usr/bin/switch_cli", F_OK) == 0)
		return false;
	return read_file_buf("/proc/sys/kernel/osrelease", buf, sizeof(buf)) > 0 &&
	       atoi(buf) >= 5 && access("/etc/openwrt_release", F_OK) == 0;
}

static bool owrt_net_stat(const char *dev, const char *what, uint64_t *out)
{
	char buf[64];

	if (!dev[0] || owrt_read(buf, sizeof(buf), "/sys/class/net/%s/statistics/%s", dev, what) <= 0 ||
	    !isdigit((unsigned char)buf[0]))
		return false;
	*out = strtoull(buf, NULL, 10);
	return true;
}

static void owrt_collect_netdev(void)
{
	/* watch_if[3] and [4] (the main SSIDs) are found by owrt_map_wifi() */
	static const char *const fixed[3] = { "lan0", "lan1", "br-lan" };

	memset(g.netdevs, 0, sizeof(g.netdevs));
	for (int i = 0; i < MAX_NETDEVS; i++) {
		struct netdev_info *nd = &g.netdevs[i];
		const char *dev = i < 3 ? fixed[i] : g.watch_dev[i];

		str_copy(nd->name, sizeof(nd->name), g.watch_if[i]);
		if (!owrt_net_stat(dev, "rx_bytes", &nd->rx_bytes) ||
		    !owrt_net_stat(dev, "tx_bytes", &nd->tx_bytes))
			continue;
		nd->present = true;
		nd->has_errs = i < 3 &&
			       owrt_net_stat(dev, "rx_crc_errors", &nd->rx_fcs_err) &&
			       owrt_net_stat(dev, "rx_dropped", &nd->rx_drops) &&
			       owrt_net_stat(dev, "tx_dropped", &nd->tx_drops);
	}
}

/* A socket of the DSA switch. The kernel refuses to read "carrier" while the interface is
 * down (network restart): that is not a reading, and not a cable drop. */
static bool owrt_read_port(const char *dev, struct switch_port *pt)
{
	char buf[32];

	str_copy(pt->name, sizeof(pt->name), dev);
	str_copy(pt->duplex, sizeof(pt->duplex), "Half");
	if (owrt_read(buf, sizeof(buf), "/sys/class/net/%s/carrier", dev) <= 0 ||
	    (buf[0] != '0' && buf[0] != '1'))
		return false;
	pt->up = buf[0] == '1';
	if (pt->up) {
		if (owrt_read(buf, sizeof(buf), "/sys/class/net/%s/speed", dev) > 0 && atoi(buf) > 0)
			pt->speed = atoi(buf);
		if (owrt_read(buf, sizeof(buf), "/sys/class/net/%s/duplex", dev) > 0 &&
		    strncmp(buf, "full", 4) == 0)
			str_copy(pt->duplex, sizeof(pt->duplex), "Full");
	}
	return true;
}

/* OpenWrt's flow offload (PAE on the GRX350) in place of Intel PPA: conntrack marks the flows. */
static void owrt_collect_offload(void)
{
	static char buf[8192];
	char val[8] = "", path[256];
	uint32_t hw = 0, sw = 0, plain = 0, tot;
	bool sw_on = false, hw_on = false;
	FILE *f;

	if (owrt_read(buf, sizeof(buf), "/etc/config/firewall") > 0) {
		parse_uci_iface_override(buf, "flow_offloading", val, sizeof(val));
		sw_on = strcmp(val, "1") == 0;
		val[0] = '\0';
		parse_uci_iface_override(buf, "flow_offloading_hw", val, sizeof(val));
		hw_on = strcmp(val, "1") == 0;
	}
	snprintf(path, sizeof(path), "%s/proc/net/nf_conntrack", g_sysroot);
	f = fopen(path, "r");
	if (f) {
		while (fgets(buf, sizeof(buf), f)) {
			if (strstr(buf, "[HW_OFFLOAD]"))
				hw++;
			else if (strstr(buf, "[OFFLOAD]"))
				sw++;
			else
				plain++;
		}
		fclose(f);
	}
	tot = hw + sw + plain;
	memset(&g.ppa, 0, sizeof(g.ppa));
	g.hw_offload = sw_on && hw_on;
	g.ppa.lan_enabled = g.ppa.wan_enabled = g.hw_offload;
	g.ppa.mpe_accel = hw_on;
	g.ppa.route_hw = hw;
	g.ppa.route_sw = sw + plain;
	g.ppa.hw_ratio_pct = (uint8_t)(tot ? (uint64_t)hw * 100 / tot : (g.hw_offload ? 100 : 0));
}

static const struct {
	const char *section, *slot;
	int watch;	/* index in watch_if, -1 for a guest SSID */
} OWRT_SLOTS[] = {
	{ "radio0_0", "wlan0.1", 4 }, { "radio1_0", "wlan2.1", 3 },
	{ "radio0_1", "wlan0.2", -1 }, { "radio1_1", "wlan2.2", -1 },
};

/* One access point of netifd: its wireless section tells the stock name. */
static void owrt_add_slot(const char *section, const char *ifname, const char *mode)
{
	if (!section[0] || !ifname[0] || (mode[0] && strcmp(mode, "ap") != 0))
		return;
	for (size_t s = 0; s < ARRAY_SIZE(OWRT_SLOTS); s++) {
		if (strcmp(OWRT_SLOTS[s].section, section) != 0)
			continue;
		if (OWRT_SLOTS[s].watch >= 0)
			str_copy(g.watch_dev[OWRT_SLOTS[s].watch], sizeof(g.watch_dev[0]), ifname);
		for (int i = 0; i < g.n_radios; i++)
			if (strcmp(g.radios[i].dev, ifname) == 0)
				str_copy(g.radios[i].ifname, sizeof(g.radios[i].ifname), OWRT_SLOTS[s].slot);
	}
}

/* Reads "section", "ifname" and config.mode of each object of `ubus call network.wireless
 * status`, without a JSON library: strings, nesting, and what follows a key. */
static void owrt_parse_wireless_status(const char *js)
{
	enum { DEPTH = 12 };
	struct { char section[24], ifname[24], mode[12]; } at[DEPTH];
	char key[24] = "", str[64];
	bool is_val = false;
	int d = 0;

	memset(at, 0, sizeof(at));
	for (const char *p = js; *p; p++) {
		if (*p == '"') {
			size_t n = 0;

			for (p++; *p && *p != '"'; p++) {
				if (*p == '\\' && p[1])
					p++;
				if (n + 1 < sizeof(str))
					str[n++] = *p;
			}
			str[n] = '\0';
			if (!*p)
				return;
			if (!is_val) {
				str_copy(key, sizeof(key), str);
			} else if (d < DEPTH) {
				if (strcmp(key, "section") == 0)
					str_copy(at[d].section, sizeof(at[d].section), str);
				else if (strcmp(key, "ifname") == 0)
					str_copy(at[d].ifname, sizeof(at[d].ifname), str);
				else if (strcmp(key, "mode") == 0)
					str_copy(at[d].mode, sizeof(at[d].mode), str);
			}
		} else if (*p == ':') {
			is_val = true;
		} else if (*p == ',') {
			is_val = false;
		} else if (*p == '{' || *p == '[') {
			d++;
			is_val = *p == '[';
			if (d < DEPTH)
				memset(&at[d], 0, sizeof(at[d]));
		} else if (*p == '}' || *p == ']') {
			if (d > 0 && d < DEPTH) {
				owrt_add_slot(at[d].section, at[d].ifname, at[d].mode);
				/* config.mode belongs to the object around it */
				if (at[d].mode[0] && !at[d - 1].mode[0])
					str_copy(at[d - 1].mode, sizeof(at[d - 1].mode), at[d].mode);
			}
			if (d > 0)
				d--;
			is_val = true;
		}
	}
}

static void owrt_map_wifi(void)
{
	static char buf[CMD_BUF_SZ];

	g.watch_dev[3][0] = g.watch_dev[4][0] = '\0';
	if (exec_cmd_buf("ubus call network.wireless status 2>/dev/null", buf, sizeof(buf)) > 0)
		owrt_parse_wireless_status(buf);
}

/* Noise and channel load of the channel in use. The times only grow: the load is taken
 * between two readings. */
static void owrt_parse_survey(const char *buf, struct radio_info *r)
{
	static struct { char dev[24]; uint64_t act, busy; } last[MAX_RADIOS];
	const char *blk = strstr(buf, "[in use]");
	const char *end;
	char one[1024];
	uint64_t act = 0, busy = 0;
	int ns = 0, slot = -1;

	if (!blk)
		return;
	end = strstr(blk, "Survey data");
	snprintf(one, sizeof(one), "%.*s", end ? (int)(end - blk) : (int)strlen(blk), blk);
	if (parse_int_after(one, "noise:", &ns)) {
		r->noise_dbm = ns;
		r->has_noise = true;
	}
	if (!parse_u64_after(one, "channel active time:", &act) ||
	    !parse_u64_after(one, "channel busy time:", &busy) || act == 0)
		return;
	for (int i = 0; i < MAX_RADIOS && slot < 0; i++)
		if (!last[i].dev[0] || strcmp(last[i].dev, r->dev) == 0)
			slot = i;
	if (slot >= 0) {
		uint64_t a = act, b_ = busy;

		if (last[slot].dev[0] && act > last[slot].act && busy >= last[slot].busy) {
			a = act - last[slot].act;
			b_ = busy - last[slot].busy;
		}
		str_copy(last[slot].dev, sizeof(last[slot].dev), r->dev);
		last[slot].act = act;
		last[slot].busy = busy;
		act = a;
		busy = b_;
	}
	r->channel_load_pct = r->channel_util_pct = (int)(busy >= act ? 100 : busy * 100 / act);
	r->has_load = true;
}

static bool owrt_same_device(const char *hwmon, int phy)
{
	char p1[256], p2[256], r1[PATH_MAX], r2[PATH_MAX];

	snprintf(p1, sizeof(p1), "%s/sys/class/hwmon/%s/device", g_sysroot, hwmon);
	snprintf(p2, sizeof(p2), "%s/sys/class/ieee80211/phy%d/device", g_sysroot, phy);
	return realpath(p1, r1) && realpath(p2, r2) && strcmp(r1, r2) == 0;
}

/* Radios: wave600 hwmon sensors, matched to the band through the PCIe device they share.
 * Processor: thermal zone if there is one, else the grx500 sensor. */
static void owrt_collect_temp(void)
{
	char buf[64], dir[128];
	int loose[2], n_loose = 0;
	int phy24 = -1, phy5 = -1;
	struct dirent *de;
	DIR *d;

	g.has_temp = g.has_rf24_temp = g.has_rf5_temp = g.has_soc_temp = false;
	for (int i = 0; i < g.n_radios; i++) {
		if (g.radios[i].freq >= 5000)
			phy5 = g.radios[i].phy;
		else if (g.radios[i].freq > 0)
			phy24 = g.radios[i].phy;
	}
	if (owrt_read(buf, sizeof(buf), "/sys/class/thermal/thermal_zone0/temp") > 0) {
		g.soc_temp_c = (atoi(buf) + 500) / 1000;
		g.has_soc_temp = true;
	}
	snprintf(dir, sizeof(dir), "%s/sys/class/hwmon", g_sysroot);
	d = opendir(dir);
	while (d && (de = readdir(d)) != NULL) {
		char name[32];
		int c;

		if (de->d_name[0] == '.' ||
		    owrt_read(name, sizeof(name), "/sys/class/hwmon/%.32s/name", de->d_name) <= 0 ||
		    owrt_read(buf, sizeof(buf), "/sys/class/hwmon/%.32s/temp1_input", de->d_name) <= 0)
			continue;
		c = (atoi(buf) + 500) / 1000;
		if (strstr(name, "grx500")) {
			if (!g.has_soc_temp)
				g.soc_temp_c = c;
			g.has_soc_temp = true;
		} else if (strstr(name, "wave600")) {
			bool matched = false;

			if (phy24 >= 0 && owrt_same_device(de->d_name, phy24)) {
				g.rf24_temp_c = c;
				g.has_rf24_temp = true;
				matched = true;
			}
			if (phy5 >= 0 && owrt_same_device(de->d_name, phy5)) {
				g.rf5_temp_c = c;
				g.has_rf5_temp = true;
				matched = true;
			}
			if (!matched && n_loose < 2) {
				loose[n_loose++] = c;
			}
		}
	}
	if (d)
		closedir(d);
	/* temp_c drives the alerts: the hottest radio, as gPVT on stock */
	if (g.has_rf24_temp || g.has_rf5_temp) {
		g.temp_c = !g.has_rf5_temp || (g.has_rf24_temp && g.rf24_temp_c > g.rf5_temp_c) ?
			   g.rf24_temp_c : g.rf5_temp_c;
		g.has_temp = true;
	} else if (n_loose) {
		g.temp_c = n_loose == 2 && loose[1] > loose[0] ? loose[1] : loose[0];
		g.has_temp = true;
	} else if (g.has_soc_temp) {
		g.temp_c = g.soc_temp_c;
		g.has_temp = true;
	}
}

static void owrt_parse_nft_ratelimit(char *buf)
{
	char *save = NULL;

	for (char *line = strtok_r(buf, "\n", &save); line; line = strtok_r(NULL, "\n", &save)) {
		uint64_t pkts = 0;

		if (!strstr(line, " drop") || !parse_u64_after(line, "counter packets", &pkts))
			continue;
		if (strstr(line, "i29_ssh_rl"))
			g.ssh_rl_drops += pkts;
		else if (strstr(line, "i29_web_rl"))
			g.web_rl_drops += pkts;
	}
}

static bool owrt_option_is_on(const char *config)
{
	char buf[4096], val[8] = "";

	if (owrt_read(buf, sizeof(buf), "/etc/config/%s", config) > 0)
		parse_uci_iface_override(buf, "enabled", val, sizeof(val));
	return strcmp(val, "1") == 0;
}

/* The i29 is an access point: without a wan interface, flow offload does not matter. */
static bool owrt_is_router(void)
{
	static char buf[8192];
	char *wan, *next, dev[24] = "";

	if (owrt_read(buf, sizeof(buf), "/etc/config/network") <= 0)
		return false;
	wan = strstr(buf, "config interface 'wan'");
	if (!wan)
		return false;
	next = strstr(wan + 1, "\nconfig ");
	if (next)
		*next = '\0';
	parse_uci_iface_override(wan, "device", dev, sizeof(dev));
	if (!dev[0])
		parse_uci_iface_override(wan, "ifname", dev, sizeof(dev));
	return dev[0] != '\0';
}

/* /overlay not mounted: the settings are in RAM, the next start loses them. Normal in the first minutes of a new system. */
static bool owrt_settings_kept(void)
{
	char path[192], line[256];
	bool kept = false;
	long up = 0;
	FILE *f;

	snprintf(path, sizeof(path), "%s/proc/mounts", g_sysroot);
	f = fopen(path, "r");
	if (!f)
		return true;
	while (!kept && fgets(line, sizeof(line), f))
		kept = strstr(line, " /overlay ") != NULL;
	fclose(f);
	if (kept)
		return true;
	snprintf(path, sizeof(path), "%s/proc/uptime", g_sysroot);
	f = fopen(path, "r");
	if (f) {
		if (fscanf(f, "%ld", &up) != 1)
			up = 0;
		fclose(f);
	}
	return up < 300;
}

static void owrt_eval_health(void)
{
	bool router = owrt_is_router();
	bool steer = owrt_option_is_on("usteer") || owrt_option_is_on("dawn");
	int n = 0;

	g.chk_thermal_guard = g.services.thermal;
	g.chk_temp_ok = g.has_temp && g.temp_c < 95;
	g.chk_ppa_lan = !router || g.ppa.lan_enabled;
	g.chk_ppa_wan = !router || g.ppa.wan_enabled;
	g.chk_watchdog = g.services.watchdog;
	g.chk_steerd = !steer || g.services.steerd;
	g.chk_mem_ok = g.mem_avail_kb >= 15360;
	g.chk_overlay_ok = g.ov_avl_kb >= 300;
	g.chk_ucloud_stopped = true;
	g.chk_cron_clean = g.cron_clean;
	{
		const struct { bool ok; const char *msg; } c[] = {
			{ g.chk_thermal_guard, "i29-thermal stopped" },
			{ g.chk_temp_ok, "Radio temperature >= 95C or unreadable" },
			{ g.chk_ppa_lan && g.chk_ppa_wan, "Hardware flow offload disabled" },
			{ g.chk_watchdog, "procd not running" },
			{ g.chk_steerd, "Band steering daemon stopped" },
			{ g.chk_mem_ok, "Low available RAM (< 15 MiB)" },
			{ g.chk_overlay_ok, "Low /overlay space (< 300 KiB)" },
			{ g.chk_cron_clean, "Legacy ucloud cron entry present" },
		};

		for (size_t i = 0; i < ARRAY_SIZE(c) && n < MAX_ALERTS; i++)
			if (!c[i].ok)
				str_copy(g.alerts[n++], 64, c[i].msg);
	}
	if (g.owrt && !owrt_settings_kept() && n < MAX_ALERTS)
		str_copy(g.alerts[n++], 64, "Settings in RAM only (/overlay not mounted)");
	{
		char ub[64];

		if (read_file_buf(UPLINK_ALERT_PATH, ub, sizeof(ub)) > 0) {
			ub[strcspn(ub, "\r\n")] = '\0';
			if (ub[0] && n < MAX_ALERTS)
				str_copy(g.alerts[n++], 64, ub);
		}
	}
	g.n_alerts = n;
	g.health_ok = n == 0;
}

static bool parse_iwlwav_temp(const char *buf, int *out_c)
{
	const char *p;
	bool found = false;
	int best = -999;

	if (!buf || !*buf || !out_c)
		return false;
	p = strstr(buf, "gTemperature:");
	if (!p)
		p = strchr(buf, ':');
	else
		p += 13;
	if (!p)
		return false;
	if (*p == ':')
		p++;
	while (*p) {
		char *end = NULL;
		long v;

		while (*p && !isdigit((unsigned char)*p) &&
		       !(*p == '-' && isdigit((unsigned char)p[1])))
			p++;
		if (!*p)
			break;
		v = strtol(p, &end, 10);
		if (end == p)
			break;
		if (v >= -40 && v <= 150) {
			if (!found || (int)v > best)
				best = (int)v;
			found = true;
		}
		p = end;
	}
	if (found)
		*out_c = best;
	return found;
}

static void parse_cpufreq_bufs(const char *cur_b, const char *min_b,
			       const char *max_b, const char *gov_b,
			       struct i29_state *st)
{
	unsigned long v;

	if (!st)
		return;
	if (cur_b && cur_b[0]) {
		v = strtoul(cur_b, NULL, 10);
		if (v > 0 && v < 10000000UL)
			st->cpu_freq_khz = (uint32_t)v;
	}
	if (min_b && min_b[0]) {
		v = strtoul(min_b, NULL, 10);
		if (v > 0 && v < 10000000UL)
			st->cpu_min_khz = (uint32_t)v;
	}
	if (max_b && max_b[0]) {
		v = strtoul(max_b, NULL, 10);
		if (v > 0 && v < 10000000UL)
			st->cpu_max_khz = (uint32_t)v;
	}
	if (gov_b && gov_b[0]) {
		str_copy(st->cpu_governor, sizeof(st->cpu_governor), gov_b);
		str_trim_right(st->cpu_governor);
	}
}

static void collect_temp(void)
{
	char buf[512];
	char *p;
	int raw = 0, tc = 0;

	g.has_temp = false;
	g.has_rf24_temp = false;
	g.has_rf5_temp = false;

	if (!g.cap_mtlk || g.owrt)	/* 6.12: owrt_collect_temp() */
		return;

	if (exec_cmd_buf("iw wlan0 iwlwav gPVT 2>/dev/null", buf, sizeof(buf)) > 0) {
		p = strstr(buf, "gPVT:");
		if (p && sscanf(p, "gPVT:%d %d", &raw, &tc) == 2) {
			g.has_temp = true;
			g.temp_raw = raw;
			g.temp_c = tc;
		}
	}
	if (exec_cmd_buf("iw wlan0 iwlwav gTemperature 2>/dev/null", buf, sizeof(buf)) > 0 &&
	    parse_iwlwav_temp(buf, &tc)) {
		g.has_rf24_temp = true;
		g.rf24_temp_c = tc;
	}
	if (exec_cmd_buf("iw wlan2 iwlwav gTemperature 2>/dev/null", buf, sizeof(buf)) > 0 &&
	    parse_iwlwav_temp(buf, &tc)) {
		g.has_rf5_temp = true;
		g.rf5_temp_c = tc;
	}
}

static int read_mtlk_peer_flow(const char *ifname, struct peer_flow *pf, int cap)
{
	static char buf[CMD_BUF_SZ];
	char path[96];
	char *line;
	char *save = NULL;
	int count = 0;
	struct peer_flow *cur = NULL;

	if (!g.cap_mtlk)
		return 0;
	snprintf(path, sizeof(path), "/proc/net/mtlk/%s/PeerFlowStatus", ifname);
	if (read_file_buf(path, buf, sizeof(buf)) <= 0)
		return 0;

	for (line = strtok_r(buf, "\r\n", &save); line;
	     line = strtok_r(NULL, "\r\n", &save)) {
		const char *p = skip_ws(line);

		if (is_mac_token(p) && strstr(p, "STA MAC")) {
			if (count >= cap) {
				cur = NULL;
				continue;
			}
			cur = &pf[count++];
			memset(cur, 0, sizeof(*cur));
			str_lower_mac(cur->mac, sizeof(cur->mac), p);
		} else if (cur) {
			double dval = 0.0;
			int ival = 0;

			if (strstr(p, ": Last data transmit rate") &&
			    sscanf(p, "%lf", &dval) == 1 && dval > 0.0) {
				cur->tx_mbps = round1(dval / 100.0);
			} else if (strstr(p, ": Last data receive rate") &&
				   sscanf(p, "%lf", &dval) == 1 && dval > 0.0) {
				cur->rx_mbps = round1(dval / 100.0);
			} else if (strstr(p, ": Short-term RSSI average per antenna") &&
				   sscanf(p, "%d", &ival) == 1 && ival > -128) {
				if (!cur->has_rssi || ival > cur->rssi) {
					cur->rssi = ival;
					cur->has_rssi = true;
				}
			} else if (strstr(p, ": Signal to Noise ratio per antenna") &&
				   sscanf(p, "%d", &ival) == 1 && ival > 0) {
				if (!cur->has_snr || ival > cur->snr_db) {
					cur->snr_db = ival;
					cur->has_snr = true;
				}
			} else if (strstr(p, ": Air Time Used by RX/TX to/from STA") &&
				   sscanf(p, "%d", &ival) == 1) {
				cur->airtime_pct = ival;
				cur->has_airtime = true;
			} else if (strstr(p, ": Efficiency of used air time")) {
				unsigned long long ueff = 0;
				if (sscanf(p, "%llu", &ueff) == 1)
					cur->airtime_eff_bps = (uint64_t)ueff;
			}
		}
	}
	return count;
}

static void enrich_station(struct station_info *st, const struct peer_flow *pf,
			   int n_pf)
{
	for (int i = 0; i < n_pf; i++) {
		if (strcmp(st->mac, pf[i].mac) != 0)
			continue;
		if (pf[i].tx_mbps > 0.0) {
			st->tx_mbps = pf[i].tx_mbps;
			snprintf(st->tx_bitrate, sizeof(st->tx_bitrate),
				 "%.1f MBit/s", pf[i].tx_mbps);
		}
		if (pf[i].rx_mbps > 0.0)
			st->rx_mbps = pf[i].rx_mbps;
		if (pf[i].has_snr && pf[i].snr_db > 0) {
			st->snr_db = pf[i].snr_db;
			st->has_snr = true;
		}
		if (pf[i].has_airtime) {
			st->airtime_pct = pf[i].airtime_pct;
			st->has_airtime = true;
			st->airtime_eff_bps = pf[i].airtime_eff_bps;
		}
		if ((!st->has_signal || st->signal <= -128) &&
		    pf[i].has_rssi && pf[i].rssi > -128) {
			st->signal = pf[i].rssi;
			st->has_signal = true;
		}
		break;
	}
}

static const char *lookup_host(const struct host_entry *hosts, int n_hosts,
			       const char *ip)
{
	for (int i = 0; i < n_hosts; i++) {
		if (strcmp(hosts[i].ip, ip) == 0)
			return hosts[i].name;
	}
	return NULL;
}

static void sanitize_hostname(char *dst, size_t dst_sz, const char *src)
{
	size_t w = 0;

	if (!dst || dst_sz == 0)
		return;
	dst[0] = '\0';
	if (!src)
		return;
	for (size_t r = 0; src[r] && w + 1 < dst_sz && w < 63; r++) {
		unsigned char c = (unsigned char)src[r];
		if (isalnum(c) || c == '.' || c == '-' || c == '_')
			dst[w++] = (char)c;
	}
	dst[w] = '\0';
}

static void add_host(struct host_entry *hosts, int *n_hosts,
		     const char *ip, const char *name)
{
	char clean[64];

	if (!ip || !name || !name[0] || strcmp(name, "*") == 0 ||
	    strcmp(name, "-") == 0)
		return;
	sanitize_hostname(clean, sizeof(clean), name);
	if (!clean[0])
		return;
	if (*n_hosts >= MAX_HOSTS || lookup_host(hosts, *n_hosts, ip))
		return;
	str_copy(hosts[*n_hosts].ip, sizeof(hosts[*n_hosts].ip), ip);
	str_copy(hosts[*n_hosts].name, sizeof(hosts[*n_hosts].name), clean);
	(*n_hosts)++;
}

static bool is_ipv4_chars(const char *s)
{
	int dots = 0;
	size_t i = 0;

	if (!s)
		return false;
	for (; s[i]; i++) {
		if (s[i] == '.')
			dots++;
		else if (!isdigit((unsigned char)s[i]))
			return false;
	}
	return dots == 3 && i >= 7 && i <= 15;
}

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

static bool rdns_gate_allowed(time_t now, time_t last_trigger, time_t interval)
{
	return last_trigger == 0 ||
	       (now >= last_trigger && (now - last_trigger) >= interval);
}

static void trigger_rdns_if_needed(const struct host_entry *hosts, int n_hosts,
				   const struct rdns_entry *rc, int n_rc)
{
	char ip_args[512] = "";
	size_t used = 0;
	int missing = 0;
	time_t now = mono_sec();

	if (!rdns_gate_allowed(now, g.last_rdns_trigger, 30))
		return;

	for (int i = 0; i < g.n_stations && missing < 24; i++) {
		const char *ip = g.stations[i].ip;
		const struct rdns_entry *ent = NULL;
		int ttl;

		if (!is_ipv4_chars(ip))
			continue;
		if (lookup_host(hosts, n_hosts, ip))
			continue;
		for (int j = 0; j < n_rc; j++) {
			if (strcmp(rc[j].ip, ip) == 0) {
				ent = &rc[j];
				break;
			}
		}
		ttl = (ent && strcmp(ent->host, "-") != 0) ? 600 : 120;
		if (!ent || (now - ent->ts) > ttl) {
			if (used + strlen(ip) + 2 < sizeof(ip_args)) {
				used += (size_t)snprintf(ip_args + used,
							 sizeof(ip_args) - used,
							 "%s%s",
							 missing ? " " : "",
							 ip);
				missing++;
			}
		}
	}

	if (missing > 0) {
		char cmd[1024];
		FILE *f;
		time_t wall_now = time(NULL);

		g.last_rdns_trigger = now;
		f = fopen("/tmp/i29_rdns.ts", "w");
		if (f) {
			fprintf(f, "%llu", (unsigned long long)wall_now);
			fclose(f);
		}
		if (access("/usr/libexec/i29-rdns.sh", X_OK) == 0) {
			snprintf(cmd, sizeof(cmd),
				 "/usr/libexec/i29-rdns.sh %s >/dev/null 2>&1 </dev/null &",
				 ip_args);
		} else {
			snprintf(cmd, sizeof(cmd),
				 "PATH=/usr/sbin:/usr/bin:/sbin:/bin sh -c '"
				 "dns=$(uci -q get network.lan.dns 2>/dev/null | awk \"{print \\$1; exit}\"); "
				 "out=/tmp/i29_rdns.cache.tmp; : > \"$out\"; now=$(date +%%s); "
				 "for ip in %s; do "
				 "h=$(nslookup \"$ip\" ${dns:+\"$dns\"} 2>/dev/null | "
				 "awk \"/in-addr\\\\.arpa.*name/{sub(/^.*= /, \\\"\\\"); sub(/\\\\.$/, \\\"\\\"); print; exit}\"); "
				 "echo \"${ip}|${now}|${h:--}\" >> \"$out\"; done; "
				 "mv -f \"$out\" /tmp/i29_rdns.cache' >/dev/null 2>&1 </dev/null &",
				 ip_args);
		}
		if (system(cmd) == -1) {
			/* ignore */
		}
	}
}

/* ---------- Startup Hardware Capability Auto-Detection ---------- */

static void parse_uci_iface_override(const char *raw, const char *opt,
				     char *dst, size_t dst_sz)
{
	char pat[64];
	const char *p;

	snprintf(pat, sizeof(pat), "option %s ", opt);
	p = strstr(raw, pat);
	if (!p)
		return;
	p = skip_ws(p + strlen(pat));
	if (*p == '\'' || *p == '"') {
		char q = *p++;
		size_t i = 0;
		while (*p && *p != q && i + 1 < dst_sz)
			dst[i++] = *p++;
		dst[i] = '\0';
	} else {
		size_t i = 0;
		while (*p && !isspace((unsigned char)*p) && i + 1 < dst_sz)
			dst[i++] = *p++;
		dst[i] = '\0';
	}
}

static void detect_hw_caps(void)
{
	static char buf[4096];
	struct stat st;

	init_default_watch_if();
	g.owrt = detect_owrt();
	g.cap_mtlk = (stat("/proc/net/mtlk", &st) == 0 && S_ISDIR(st.st_mode));
	g.cap_ppa = (stat("/proc/ppa/api", &st) == 0 && S_ISDIR(st.st_mode));
	g.cap_gswip = (access("/dev/switch_api/0", F_OK) == 0);
	g.cap_eip97 = (read_file_buf("/proc/crypto", buf, sizeof(buf)) > 0 &&
		       (strstr(buf, "ltq_crypto") != NULL ||
			(g.owrt && strstr(buf, "safexcel") != NULL)));

	if (read_file_buf("/etc/config/i29pro", buf, sizeof(buf)) > 0) {
		parse_uci_iface_override(buf, "uplink_iface", g.watch_if[0], sizeof(g.watch_if[0]));
		parse_uci_iface_override(buf, "lan_iface", g.watch_if[1], sizeof(g.watch_if[1]));
		parse_uci_iface_override(buf, "radio_5g", g.watch_if[3], sizeof(g.watch_if[3]));
		parse_uci_iface_override(buf, "radio_24g", g.watch_if[4], sizeof(g.watch_if[4]));
	}
}

/* ---------- Portable Pure-C nl80211 Attribute Parser ---------- */

#define I29_NLA_ALIGN(n)   (((size_t)(n) + 3u) & ~(size_t)3u)
#define I29_NLA_TYPE(t)    ((uint16_t)((t) & 0x3fffu))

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

struct ipv6_neigh {
	char mac[20];
	char ip[64];
	bool is_global;
};

static void record_ipv6_neigh(struct ipv6_neigh *tbl, int *cnt, int max_cnt,
			      const char *mac, const char *ip)
{
	char lmac[20];
	bool is_global;

	if (!tbl || !cnt || !mac || !ip || !ip[0] || strcmp(ip, "::") == 0)
		return;
	/* Ignore IPv6 multicast destinations (ff00::/8) */
	if ((ip[0] == 'f' || ip[0] == 'F') && (ip[1] == 'f' || ip[1] == 'F'))
		return;
	str_lower_mac(lmac, sizeof(lmac), mac);
	if (!is_mac_token(lmac) || strcmp(lmac, "00:00:00:00:00:00") == 0)
		return;
	is_global = (strncmp(ip, "fe80:", 5) != 0 && strncmp(ip, "FE80:", 5) != 0);

	for (int i = 0; i < *cnt; i++) {
		if (strcmp(tbl[i].mac, lmac) == 0) {
			if (is_global && !tbl[i].is_global) {
				str_copy(tbl[i].ip, sizeof(tbl[i].ip), ip);
				tbl[i].is_global = true;
			} else if (is_global == tbl[i].is_global) {
				str_copy(tbl[i].ip, sizeof(tbl[i].ip), ip);
			}
			return;
		}
	}
	if (*cnt < max_cnt) {
		str_copy(tbl[*cnt].mac, sizeof(tbl[*cnt].mac), lmac);
		str_copy(tbl[*cnt].ip, sizeof(tbl[*cnt].ip), ip);
		tbl[*cnt].is_global = is_global;
		(*cnt)++;
	}
}

#if defined(__linux__) && !defined(I29PROD_UNIT_TEST)
static int collect_ipv6_neighbors(struct ipv6_neigh *tbl, int max_cnt)
{
	int fd, cnt = 0;
	struct timeval tv = { 0, 200000 };
	struct sockaddr_nl sa;
	struct {
		struct nlmsghdr nlh;
		struct ndmsg ndm;
	} req;
	uint8_t resp[16384];
	bool done = false;

	fd = socket(AF_NETLINK, SOCK_RAW | SOCK_CLOEXEC, NETLINK_ROUTE);
	if (fd < 0)
		return 0;
	(void)setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
	memset(&sa, 0, sizeof(sa));
	sa.nl_family = AF_NETLINK;
	if (bind(fd, (struct sockaddr *)&sa, sizeof(sa)) < 0) {
		close(fd);
		return 0;
	}

	memset(&req, 0, sizeof(req));
	req.nlh.nlmsg_len = NLMSG_LENGTH(sizeof(req.ndm));
	req.nlh.nlmsg_type = RTM_GETNEIGH;
	req.nlh.nlmsg_flags = NLM_F_REQUEST | NLM_F_DUMP;
	req.nlh.nlmsg_seq = 1;
	req.ndm.ndm_family = AF_INET6;

	if (send(fd, &req, req.nlh.nlmsg_len, 0) < 0) {
		close(fd);
		return 0;
	}

	while (!done) {
		ssize_t n = recv(fd, resp, sizeof(resp), 0);
		struct nlmsghdr *nlh;
		if (n <= 0)
			break;
		for (nlh = (struct nlmsghdr *)resp;
		     n > 0 && NLMSG_OK(nlh, (unsigned int)n);
		     nlh = NLMSG_NEXT(nlh, n)) {
			struct ndmsg *ndm;
			struct rtattr *rta;
			int rlen;
			char ip[INET6_ADDRSTRLEN] = "";
			char mac[20] = "";

			if (nlh->nlmsg_type == NLMSG_DONE) {
				done = true;
				break;
			}
			if (nlh->nlmsg_type == NLMSG_ERROR) {
				done = true;
				break;
			}
			if (nlh->nlmsg_type != RTM_NEWNEIGH ||
			    nlh->nlmsg_len < NLMSG_LENGTH(sizeof(*ndm)))
				continue;
			ndm = (struct ndmsg *)NLMSG_DATA(nlh);
			if (ndm->ndm_family != AF_INET6 ||
			    (ndm->ndm_state & (NUD_FAILED | NUD_INCOMPLETE)))
				continue;

			rta = (struct rtattr *)((uint8_t *)ndm + NLMSG_ALIGN(sizeof(*ndm)));
			rlen = (int)nlh->nlmsg_len - (int)NLMSG_LENGTH(sizeof(*ndm));
			for (; RTA_OK(rta, rlen); rta = RTA_NEXT(rta, rlen)) {
				if (rta->rta_type == NDA_DST && RTA_PAYLOAD(rta) == 16) {
					if (!inet_ntop(AF_INET6, RTA_DATA(rta), ip, sizeof(ip)))
						ip[0] = '\0';
				} else if (rta->rta_type == NDA_LLADDR && RTA_PAYLOAD(rta) == 6) {
					const uint8_t *m = (const uint8_t *)RTA_DATA(rta);
					snprintf(mac, sizeof(mac),
						 "%02x:%02x:%02x:%02x:%02x:%02x",
						 m[0], m[1], m[2], m[3], m[4], m[5]);
				}
			}
			if (mac[0] && ip[0])
				record_ipv6_neigh(tbl, &cnt, max_cnt, mac, ip);
		}
	}
	close(fd);
	return cnt;
}
#else
static int collect_ipv6_neighbors(struct ipv6_neigh *tbl, int max_cnt)
{
	(void)tbl; (void)max_cnt;
	return 0;
}
#endif

static bool station_mac_present(const char *mac)
{
	if (!mac)
		return false;
	for (int i = 0; i < g.n_stations; i++) {
		if (strcasecmp(g.stations[i].mac, mac) == 0)
			return true;
	}
	return false;
}

static void collect_stations(void)
{
	static char buf[CMD_BUF_SZ];
	static struct host_entry arp[MAX_HOSTS];
	static struct host_entry hosts[MAX_HOSTS];
	static struct rdns_entry rc[MAX_HOSTS];
	static struct ipv6_neigh v6_neigh[MAX_HOSTS];
	static struct peer_flow pflow[MAX_STATIONS];
	int n_arp = 0, n_hosts = 0, n_rc = 0, n_v6 = 0;
	char *line;
	char *save = NULL;

	g.n_stations = 0;

	/* /proc/net/arp */
	if (read_file_buf("/proc/net/arp", buf, sizeof(buf)) > 0) {
		for (line = strtok_r(buf, "\n", &save); line;
		     line = strtok_r(NULL, "\n", &save)) {
			char ip[48], hw[16], fl[16], mac[24];
			if (sscanf(line, "%47s %15s %15s %23s",
				   ip, hw, fl, mac) == 4 &&
			    is_mac_token(mac) &&
			    strcmp(mac, "00:00:00:00:00:00") != 0 &&
			    is_ipv4_chars(ip)) {
				char lm[24];
				str_lower_mac(lm, sizeof(lm), mac);
				if (find_arp_mac_idx(arp, n_arp, lm) < 0 && n_arp < MAX_HOSTS) {
					str_copy(arp[n_arp].ip, sizeof(arp[n_arp].ip), lm);
					str_copy(arp[n_arp].name, sizeof(arp[n_arp].name), ip);
					n_arp++;
				}
			}
		}
	}
	/* Passive L2 ARP table (for silent AP bridge clients) */
	{
		time_t mnow = mono_sec();
		for (int i = 0; i < g.n_learned_arp && n_arp < MAX_HOSTS; i++) {
			if ((mnow - g.learned_arp[i].last_seen) <= 3600 &&
			    find_arp_mac_idx(arp, n_arp, g.learned_arp[i].mac) < 0) {
				str_copy(arp[n_arp].ip, sizeof(arp[n_arp].ip),
					 g.learned_arp[i].mac);
				str_copy(arp[n_arp].name, sizeof(arp[n_arp].name),
					 g.learned_arp[i].ip);
				n_arp++;
			}
		}
		if (g.learned_arp_dirty && (mnow - g.last_arp_flush) >= 30)
			flush_learned_arp_cache();
	}

	for (int r = 0; r < g.n_radios; r++) {
		const struct radio_info *rad = &g.radios[r];
		char cmd[96];
		int n_pf;
		struct station_info *st = NULL;

		n_pf = read_mtlk_peer_flow(rad->ifname, pflow, MAX_STATIONS);
		if (collect_radio_stations_nl80211(rad, arp, n_arp, pflow, n_pf))
			continue;
		snprintf(cmd, sizeof(cmd), "iw dev %s station dump 2>/dev/null",
			 rad->dev);
		if (exec_cmd_buf(cmd, buf, sizeof(buf)) <= 0)
			continue;

		save = NULL;
		for (line = strtok_r(buf, "\n", &save); line;
		     line = strtok_r(NULL, "\n", &save)) {
			const char *p = skip_ws(line);

			if (strncmp(line, "Station ", 8) == 0 &&
			    is_mac_token(line + 8)) {
				const char *ip_found = NULL;
				char fallback_mac[24];
				str_lower_mac(fallback_mac, sizeof(fallback_mac), line + 8);
				if (st) {
					enrich_station(st, pflow, n_pf);
					st = NULL;
				}
				if (station_mac_present(fallback_mac))
					continue;
				if (g.n_stations >= MAX_STATIONS)
					break;
				st = &g.stations[g.n_stations++];
				memset(st, 0, sizeof(*st));
				str_copy(st->ifname, sizeof(st->ifname),
					 rad->ifname);
				str_copy(st->band, sizeof(st->band), rad->band);
				str_copy(st->ssid, sizeof(st->ssid), rad->ssid);
				str_lower_mac(st->mac, sizeof(st->mac), line + 8);
				for (int a = 0; a < n_arp; a++) {
					if (strcmp(arp[a].ip, st->mac) == 0) {
						ip_found = arp[a].name;
						break;
					}
				}
				str_copy(st->ip, sizeof(st->ip),
					 ip_found ? ip_found : "-");
				str_copy(st->ipv6, sizeof(st->ipv6), "-");
				str_copy(st->hostname, sizeof(st->hostname), "-");
			} else if (st) {
				unsigned long uval;
				unsigned long long ullval;
				int ival;

				if (sscanf(p, "inactive time: %lu", &uval) == 1)
					st->inactive_ms = (uint32_t)uval;
				else if (sscanf(p, "rx bytes: %llu", &ullval) == 1)
					st->rx_bytes = (uint64_t)ullval;
				else if (sscanf(p, "tx bytes: %llu", &ullval) == 1)
					st->tx_bytes = (uint64_t)ullval;
				else if (sscanf(p, "tx retries: %lu", &uval) == 1)
					st->tx_retries = (uint32_t)uval;
				else if (sscanf(p, "tx failed: %lu", &uval) == 1)
					st->tx_failed = (uint32_t)uval;
				else if (sscanf(p, "signal: %d", &ival) == 1) {
					st->signal = ival;
					st->has_signal = true;
				} else if (strncmp(p, "tx bitrate:", 11) == 0) {
					const char *v = skip_ws(p + 11);
					str_copy(st->tx_bitrate,
						 sizeof(st->tx_bitrate), v);
					str_trim_right(st->tx_bitrate);
					if (g.owrt)
						st->tx_mbps = round1(strtod(v, NULL));
				} else if (g.owrt && strncmp(p, "rx bitrate:", 11) == 0) {
					st->rx_mbps = round1(strtod(skip_ws(p + 11), NULL));
				} else if (sscanf(p, "connected time: %lu",
						  &uval) == 1)
					st->connected_sec = (uint32_t)uval;
			}
		}
		if (st)
			enrich_station(st, pflow, n_pf);
	}

	/* Resolve hostnames from /etc/hosts, /tmp/dhcp.leases, /tmp/i29_rdns.cache */
	if (read_file_buf("/etc/hosts", buf, sizeof(buf)) > 0) {
		save = NULL;
		for (line = strtok_r(buf, "\n", &save); line;
		     line = strtok_r(NULL, "\n", &save)) {
			char ip[48], name[64];
			if (sscanf(line, "%47s %63s", ip, name) == 2 &&
			    isdigit((unsigned char)ip[0]) &&
			    strcmp(name, "localhost") != 0)
				add_host(hosts, &n_hosts, ip, name);
		}
	}
	if (read_file_buf("/tmp/dhcp.leases", buf, sizeof(buf)) > 0) {
		save = NULL;
		for (line = strtok_r(buf, "\n", &save); line;
		     line = strtok_r(NULL, "\n", &save)) {
			char t1[32], mac[32], ip[48], name[64];
			if (sscanf(line, "%31s %31s %47s %63s",
				   t1, mac, ip, name) == 4) {
				add_host(hosts, &n_hosts, ip, name);
				if (is_mac_token(mac) && is_ipv4_chars(ip) &&
				    n_arp < MAX_HOSTS) {
					char lm[24];
					str_lower_mac(lm, sizeof(lm), mac);
					if (find_arp_mac_idx(arp, n_arp, lm) < 0) {
						str_copy(arp[n_arp].ip,
							 sizeof(arp[n_arp].ip), lm);
						str_copy(arp[n_arp].name,
							 sizeof(arp[n_arp].name), ip);
						n_arp++;
					}
				}
			}
		}
	}
	if (read_file_buf("/tmp/i29_rdns.cache", buf, sizeof(buf)) > 0) {
		save = NULL;
		for (line = strtok_r(buf, "\n", &save); line;
		     line = strtok_r(NULL, "\n", &save)) {
			char *p1 = strchr(line, '|');
			char *p2 = p1 ? strchr(p1 + 1, '|') : NULL;
			if (p1 && p2 && n_rc < MAX_HOSTS) {
				*p1 = '\0';
				*p2 = '\0';
				str_copy(rc[n_rc].ip, sizeof(rc[n_rc].ip), line);
				rc[n_rc].ts = (time_t)strtoull(p1 + 1, NULL, 10);
				str_copy(rc[n_rc].host, sizeof(rc[n_rc].host),
					 p2 + 1);
				str_trim_right(rc[n_rc].host);
				add_host(hosts, &n_hosts, rc[n_rc].ip,
					 rc[n_rc].host);
				n_rc++;
			}
		}
	}

	n_v6 = collect_ipv6_neighbors(v6_neigh, MAX_HOSTS);

	/* If DHCP lease or IPv6 NDP matched a station MAC, backfill missing IPs */
	for (int i = 0; i < g.n_stations; i++) {
		if (strcmp(g.stations[i].ip, "-") == 0) {
			int idx = find_arp_mac_idx(arp, n_arp, g.stations[i].mac);
			if (idx >= 0)
				str_copy(g.stations[i].ip, sizeof(g.stations[i].ip),
					 arp[idx].name);
		}
		for (int j = 0; j < n_v6; j++) {
			if (strcmp(v6_neigh[j].mac, g.stations[i].mac) == 0) {
				str_copy(g.stations[i].ipv6, sizeof(g.stations[i].ipv6),
					 v6_neigh[j].ip);
				break;
			}
		}
		if (strcmp(g.stations[i].ip, "-") != 0) {
			const char *h = lookup_host(hosts, n_hosts,
						    g.stations[i].ip);
			if (h)
				str_copy(g.stations[i].hostname,
					 sizeof(g.stations[i].hostname), h);
		}
	}
	trigger_rdns_if_needed(hosts, n_hosts, rc, n_rc);
	diff_stations_events();
}

/* Returns false when the switch gave no answer: the port is then shown without link, but that is
 * not a reading, and must not count as a cable drop. */
static bool parse_switch_port(int dev, int port_id, const char *name,
			      const char *role, struct switch_port *pt)
{
	char cmd[96];
	char buf[2048];
	int elink = 1, speed = 0, duplex = 1;
	bool answered = false;

	memset(pt, 0, sizeof(*pt));
	str_copy(pt->name, sizeof(pt->name), name);
	str_copy(pt->role, sizeof(pt->role), role);
	if (g.owrt)
		return owrt_read_port(dev == 1 ? "lan0" : "lan1", pt);

#if defined(__linux__) && !defined(I29PROD_UNIT_TEST)
	{
		int fd = gswip_open_fd(dev);
		if (fd >= 0) {
			uint8_t raw[GSW_LINK_CFG_SZ];
			memset(raw, 0, sizeof(raw));
			gsw_put_be16(raw + 0x00, (uint16_t)port_id);
			if (ioctl(fd, GSW_IOCTL_PORT_LINK_CFG_GET, raw) == 0) {
				gswip_decode_link_buf(raw, pt);
				g.gswip_ioctl_ok = true;
				return true;
			}
		}
	}
#endif

	snprintf(cmd, sizeof(cmd),
		 "switch_cli dev=%d GSW_PORT_LINK_CFG_GET nPortId=%d 2>/dev/null",
		 dev, port_id);
	if (exec_cmd_buf(cmd, buf, sizeof(buf)) > 0) {
		answered = parse_int_after(buf, "eLink:", &elink);
		parse_int_after(buf, "eSpeed:", &speed);
		parse_int_after(buf, "eDuplex:", &duplex);
	}
	pt->up = (elink == 0);
	pt->speed = pt->up ? speed : 0;
	str_copy(pt->duplex, sizeof(pt->duplex), (duplex == 0) ? "Full" : "Half");
	return answered;
}

/* Counts one drop each time a socket goes from link to no link. The first
 * reading only primes the state: a cable missing at start-up is not a drop.
 * Returns +1 on a drop, -1 when the link comes back, 0 otherwise. */
static int port_flap_update(struct port_flap *f, bool up, time_t mono_now,
			    time_t wall_now)
{
	int ret = 0;

	if (!f->seen) {
		f->seen = true;
		f->last_up = up;
		f->last_change = mono_now;
		return 0;
	}
	if (f->last_up && !up) {
		f->downs++;
		f->last_down = wall_now;
		ret = 1;
	} else if (!f->last_up && up) {
		ret = -1;
	}
	if (ret != 0)
		f->last_change = mono_now;
	f->last_up = up;
	return ret;
}

/* Reads both RJ45 sockets and logs each cable drop and return. Called by the
 * medium tick, and by the fast tick when the switch ioctl works (no fork), so
 * a drop longer than about 2.5 s (10 s when nobody watches /pro/) is seen. */
static void refresh_ports(void)
{
	static const int sw_dev[MAX_PORTS] = { 1, 0 };
	static const int sw_port[MAX_PORTS] = { 15, 5 };
	static const char *const sw_role[MAX_PORTS] = { "gswr", "gswl" };
	time_t mono_now = mono_sec(), wall_now = time(NULL);

	for (int i = 0; i < MAX_PORTS; i++) {
		struct switch_port *pt = &g.ports[i];
		char det[128];
		int ch;

		if (!parse_switch_port(sw_dev[i], sw_port[i], g.watch_if[i], sw_role[i], pt))
			continue;
		ch = port_flap_update(&g.port_flaps[i], pt->up, mono_now, wall_now);
		if (ch > 0) {
			snprintf(det, sizeof(det), "%.15s cable link lost (drop %u)",
				 pt->name, g.port_flaps[i].downs);
			record_live_event("link_down", "warn", det);
		} else if (ch < 0) {
			snprintf(det, sizeof(det), "%.15s cable link back, %d Mb/s %.7s",
				 pt->name, pt->speed, pt->duplex);
			record_live_event("link_up", "info", det);
		}
	}
}

static bool extract_pipe_field(const char *line, const char *eol, int target_idx,
			       char *out, size_t out_sz)
{
	const char *p = line;
	const char *seg_start = line;
	int idx = 0;

	while (p <= eol) {
		if (p == eol || *p == '|') {
			if (idx == target_idx) {
				const char *a = seg_start;
				const char *b_end = p;
				size_t len;

				while (a < b_end && isspace((unsigned char)*a))
					a++;
				while (b_end > a && isspace((unsigned char)*(b_end - 1)))
					b_end--;
				len = (size_t)(b_end - a);
				if (len >= out_sz)
					len = out_sz - 1;
				if (len > 0)
					memcpy(out, a, len);
				out[len] = '\0';
				return true;
			}
			idx++;
			seg_start = p + 1;
		}
		p++;
	}
	return false;
}

static void parse_ppa_session_buf(const char *buf, struct ppa_info *ppa)
{
	const char *p = buf;
	int sec = 0; /* 1=Unicast Routing, 2=Bridging */
	uint32_t total;

	ppa->bridge_hw = 0;
	ppa->bridge_sw = 0;
	ppa->route_hw = 0;
	ppa->route_sw = 0;
	if (!buf) {
		ppa->hw_ratio_pct = ppa->lan_enabled ? 100 : 0;
		ppa->bridge_hw_pct = ppa->lan_enabled ? 100 : 0;
		return;
	}

	while (*p) {
		const char *nl = strchr(p, '\n');
		const char *eol = nl ? nl : (p + strlen(p));
		const char *trimmed = p;

		while (trimmed < eol && isspace((unsigned char)*trimmed))
			trimmed++;
		if (trimmed < eol) {
			size_t line_len = (size_t)(eol - trimmed);
			char lbuf[256];
			size_t cpy = line_len < sizeof(lbuf) - 1 ? line_len : sizeof(lbuf) - 1;

			memcpy(lbuf, trimmed, cpy);
			lbuf[cpy] = '\0';
			if (strstr(lbuf, "Unicast Routing") != NULL) {
				sec = 1;
			} else if (strstr(lbuf, "Bridging") != NULL) {
				sec = 2;
			} else if (isdigit((unsigned char)lbuf[0])) {
				char hw_flg[16];

				if (sec == 1 &&
				    extract_pipe_field(trimmed, eol, 8, hw_flg, sizeof(hw_flg))) {
					if (strcmp(hw_flg, "Yes") == 0)
						ppa->route_hw++;
					else
						ppa->route_sw++;
				} else if (sec == 2 &&
					   extract_pipe_field(trimmed, eol, 6, hw_flg, sizeof(hw_flg))) {
					if (strcmp(hw_flg, "Yes") == 0)
						ppa->bridge_hw++;
					else
						ppa->bridge_sw++;
				}
			}
		}
		if (!nl)
			break;
		p = nl + 1;
	}

	total = ppa->bridge_hw + ppa->bridge_sw + ppa->route_hw + ppa->route_sw;
	if (total > 0)
		ppa->hw_ratio_pct = (uint8_t)(((ppa->bridge_hw + ppa->route_hw) * 100U) / total);
	else
		ppa->hw_ratio_pct = ppa->lan_enabled ? 100 : 0;
	{
		uint32_t btot = ppa->bridge_hw + ppa->bridge_sw;
		ppa->bridge_hw_pct = btot > 0
			? (uint8_t)((ppa->bridge_hw * 100U) / btot)
			: (ppa->lan_enabled ? 100 : 0);
	}
}

static void parse_ppa_mpe_buf(const char *sc_buf, const char *ac_buf,
			      struct ppa_info *ppa)
{
	const char *p;
	unsigned int v = 0;

	ppa->mpe_ipv4 = 0;
	ppa->mpe_ipv6 = 0;
	ppa->mpe_accel = false;

	if (sc_buf) {
		p = strstr(sc_buf, "IPv4 session count");
		if (p && sscanf(p, "IPv4 session count = %u", &v) == 1)
			ppa->mpe_ipv4 = v;
		p = strstr(sc_buf, "IPv6 session count");
		if (p && sscanf(p, "IPv6 session count = %u", &v) == 1)
			ppa->mpe_ipv6 = v;
	}
	if (ac_buf && strstr(ac_buf, "enable") != NULL)
		ppa->mpe_accel = true;
}

static void collect_medium(void)
{
	static char buf[CMD_BUF_SZ];
	double t0 = now_ms();
	char *line;
	char *save = NULL;
	struct radio_info cur;
	bool in_cur = false;
	int phy = -1;

	/* ppacmd status */
	if (g.cap_ppa &&
	    exec_cmd_buf("ppacmd status 2>/dev/null", buf, sizeof(buf)) > 0) {
		const char *p;
		int lm = 0, lc = 0, wm = 0, wc = 0;

		p = strstr(buf, "LAN Acceleration:");
		g.ppa.lan_enabled = (p && strstr(p, "enabled") &&
				     (!strchr(p, '\n') ||
				      strstr(p, "enabled") < strchr(p, '\n')));
		p = strstr(buf, "WAN Acceleration:");
		g.ppa.wan_enabled = (p && strstr(p, "enabled") &&
				     (!strchr(p, '\n') ||
				      strstr(p, "enabled") < strchr(p, '\n')));
		p = strstr(buf, "LAN max entries:");
		if (p)
			sscanf(p, "LAN max entries:%d(Collision:%d)", &lm, &lc);
		p = strstr(buf, "WAN max entries:");
		if (p)
			sscanf(p, "WAN max entries:%d(Collision:%d)", &wm, &wc);
		g.ppa.lan_max = (uint32_t)(lm > 0 ? lm : 0);
		g.ppa.lan_collisions = (uint32_t)(lc > 0 ? lc : 0);
		g.ppa.wan_max = (uint32_t)(wm > 0 ? wm : 0);
		g.ppa.wan_collisions = (uint32_t)(wc > 0 ? wc : 0);
	}
	if (g.cap_ppa) {
		char mpe_sc[256] = {0}, mpe_ac[128] = {0};

		if (read_file_buf("/proc/ppa/api/session", buf, sizeof(buf)) > 0)
			parse_ppa_session_buf(buf, &g.ppa);
		else
			parse_ppa_session_buf(NULL, &g.ppa);
		read_file_buf("/proc/ppa/mpe/session_count", mpe_sc, sizeof(mpe_sc));
		read_file_buf("/proc/ppa/mpe/accel", mpe_ac, sizeof(mpe_ac));
		parse_ppa_mpe_buf(mpe_sc, mpe_ac, &g.ppa);
	}

	if (g.owrt)
		owrt_collect_offload();

	/* Switch ports */
	if (g.cap_gswip || g.owrt)
		refresh_ports();

	/* Temp moved here from fast loop so fast tick stays zero-fork */
	collect_temp();

	/* iw dev -> radios */
	g.n_radios = 0;
	if (exec_cmd_buf("iw dev 2>/dev/null", buf, sizeof(buf)) > 0) {
		memset(&cur, 0, sizeof(cur));
		for (line = strtok_r(buf, "\n", &save); line;
		     line = strtok_r(NULL, "\n", &save)) {
			const char *p = skip_ws(line);

			if (strncmp(p, "phy#", 4) == 0) {
				phy = atoi(p + 4);
			} else if (strncmp(p, "Interface ", 10) == 0) {
				if (in_cur && strcmp(cur.type, "AP") == 0 &&
				    strncmp(cur.ssid, "dump_ssid", 9) != 0 &&
				    g.n_radios < MAX_RADIOS)
					g.radios[g.n_radios++] = cur;
				memset(&cur, 0, sizeof(cur));
				in_cur = true;
				if (sscanf(p + 10, "%23s", cur.ifname) != 1)
					in_cur = false;
				str_copy(cur.dev, sizeof(cur.dev), cur.ifname);
				cur.phy = phy;
			} else if (in_cur) {
				int ch = 0, freq = 0;
				double txp = 0.0;
				char *w;

				if (strncmp(p, "ssid ", 5) == 0) {
					str_copy(cur.ssid, sizeof(cur.ssid),
						 p + 5);
					str_trim_right(cur.ssid);
				} else if (strncmp(p, "addr ", 5) == 0) {
					if (is_mac_token(p + 5))
						str_lower_mac(cur.bssid,
							      sizeof(cur.bssid),
							      p + 5);
				} else if (strncmp(p, "type ", 5) == 0) {
					sscanf(p + 5, "%15s", cur.type);
				} else if (sscanf(p, "channel %d (%d MHz)",
						  &ch, &freq) == 2) {
					cur.channel = ch;
					cur.freq = freq;
					str_copy(cur.band, sizeof(cur.band),
						 (freq >= 5000) ? "5 GHz"
								: "2.4 GHz");
					w = strstr(p, "width:");
					if (w) {
						char *comma;
						w = (char *)skip_ws(w + 6);
						str_copy(cur.width,
							 sizeof(cur.width), w);
						comma = strchr(cur.width, ',');
						if (comma)
							*comma = '\0';
						str_trim_right(cur.width);
					}
				} else if (sscanf(p, "txpower %lf", &txp) == 1) {
					cur.txpower = txp;
					cur.has_txpower = true;
				}
			}
		}
		if (in_cur && strcmp(cur.type, "AP") == 0 &&
		    strncmp(cur.ssid, "dump_ssid", 9) != 0 &&
		    g.n_radios < MAX_RADIOS)
			g.radios[g.n_radios++] = cur;
	}

	if (g.owrt) {
		owrt_map_wifi();
		owrt_collect_temp();
	}
	for (int i = 0; i < g.n_radios; i++) {
		char cmd[96];
		char path[96];
		int ns = 0;

		snprintf(cmd, sizeof(cmd), "iw dev %s survey dump 2>/dev/null",
			 g.radios[i].dev);
		if (g.owrt) {
			if (exec_cmd_buf(cmd, buf, sizeof(buf)) > 0)
				owrt_parse_survey(buf, &g.radios[i]);
			g.radios[i].has_rxd = owrt_net_stat(g.radios[i].dev, "rx_dropped",
							    &g.radios[i].rx_dropped);
			continue;
		}
		if (exec_cmd_buf(cmd, buf, sizeof(buf)) > 0 &&
		    parse_int_after(buf, "noise:", &ns)) {
			g.radios[i].noise_dbm = ns;
			g.radios[i].has_noise = true;
		}
		snprintf(path, sizeof(path), "/proc/net/mtlk/%s/General",
			 g.radios[i].ifname);
		if (read_file_buf(path, buf, sizeof(buf)) > 0) {
			uint64_t val = 0;
			char *tp;

			if (parse_u64_before(buf, "Disconnections:", &val)) {
				g.radios[i].disconnections = val;
				g.radios[i].has_disconn = true;
			}
			if (parse_u64_before(buf, "Channel load [%]", &val))
				g.radios[i].channel_load_pct = (int)val;
			if (parse_u64_before(buf, "Channel utilization [%]", &val)) {
				g.radios[i].channel_util_pct = (int)val;
				g.radios[i].has_airtime = true;
			}
			if (parse_u64_before(buf, "Total Airtime [%]", &val)) {
				g.radios[i].airtime_pct = (int)val;
				g.radios[i].has_airtime = true;
			}
			if (parse_u64_before(buf, "Total Airtime Efficiency [bytes/sec]", &val))
				g.radios[i].airtime_eff_bps = val;
			if (parse_u64_before(buf, "Probe responses sent (per VAP)", &val)) {
				g.radios[i].probe_resp_sent = val;
				g.radios[i].has_probes = true;
			}
			if (parse_u64_before(buf, "Probe responses dropped (per VAP)", &val))
				g.radios[i].probe_resp_dropped = val;

			tp = buf;
			while ((tp = strstr(tp, "Total")) != NULL) {
				unsigned long long a = 0, b_cnt = 0, rxd_ll = 0;
				const char *after = skip_ws(tp + 5);
				if (*after == '|' &&
				    sscanf(tp, "Total | %llu | %llu | %llu",
					   &a, &b_cnt, &rxd_ll) == 3) {
					g.radios[i].rx_dropped = (uint64_t)rxd_ll;
					g.radios[i].has_rxd = true;
					break;
				}
				tp += 5;
			}
		}
	}

	/* Refresh HW RMON for eth1 alongside switch_cli */
	collect_netdev_and_rmon(true);

	g.med_ticks++;
	g.last_med_ms = now_ms() - t0;
}

static void read_default_gw(char *out, size_t out_sz)
{
	char buf[2048];
	char *line, *save = NULL;

	out[0] = '\0';
	if (read_file_buf("/proc/net/route", buf, sizeof(buf)) <= 0)
		return;
	for (line = strtok_r(buf, "\n", &save); line;
	     line = strtok_r(NULL, "\n", &save)) {
		char ifn[32] = "", dest[32] = "", gw_hex[32] = "";
		if (sscanf(line, "%31s %31s %31s", ifn, dest, gw_hex) == 3 &&
		    strcmp(dest, "00000000") == 0 &&
		    strlen(gw_hex) == 8 && strcmp(gw_hex, "00000000") != 0) {
			uint32_t raw = (uint32_t)strtoul(gw_hex, NULL, 16);
			const uint8_t *oct = (const uint8_t *)&raw;
			snprintf(out, out_sz, "%u.%u.%u.%u",
				 oct[0], oct[1], oct[2], oct[3]);
			return;
		}
	}
}

static void parse_ping_output(const char *buf, struct ping_stat *out)
{
	const char *p;
	unsigned long long lp = 100;
	double mn = 0.0, avg = 0.0, mx = 0.0;

	out->ok = false;
	out->loss_pct = 100;
	out->rtt_ms = 0.0;
	out->jitter_ms = 0.0;
	if (!buf || !*buf)
		return;

	p = strstr(buf, "packet loss");
	if (p) {
		unsigned long long v = 100;
		const char *q = p;
		while (q > buf && (q[-1] == ' ' || q[-1] == '%'))
			q--;
		while (q > buf && isdigit((unsigned char)q[-1]))
			q--;
		if (sscanf(q, "%llu", &v) == 1 && v <= 100ULL)
			lp = v;
	}
	out->loss_pct = (int)lp;

	p = strstr(buf, "round-trip min/avg/max");
	if (p) {
		const char *eq = strchr(p, '=');
		if (eq && sscanf(eq + 1, " %lf/%lf/%lf", &mn, &avg, &mx) == 3) {
			out->rtt_ms = round2(avg);
			out->jitter_ms = round2(mx > mn ? (mx - mn) : 0.0);
			out->ok = (out->loss_pct < 100);
		}
	}
}

static void collect_ping(void)
{
	static char buf[4096];
	char gw[32] = "";
	char cmd[512];

	read_default_gw(gw, sizeof(gw));
	if (is_ipv4_chars(gw))
		str_copy(g.gw_ping.target, sizeof(g.gw_ping.target), gw);
	str_copy(g.wan_ping.target, sizeof(g.wan_ping.target), "1.1.1.1");

	if (read_file_buf("/tmp/i29_ping.txt", buf, sizeof(buf)) > 0) {
		char *sep = strstr(buf, "---PING_SPLIT---");
		if (sep) {
			*sep = '\0';
			parse_ping_output(buf, &g.gw_ping);
			parse_ping_output(sep + 16, &g.wan_ping);
		} else {
			parse_ping_output(buf, &g.wan_ping);
		}
	}
	if (g.gw_ping.target[0]) {
		uint8_t cur_state = g.gw_ping.ok ? 2 : 1;
		if (g.gw_state_prev != 0 && cur_state != g.gw_state_prev) {
			char gdet[128];
			snprintf(gdet, sizeof(gdet), "Gateway %.31s %s (%.1f ms)",
				 g.gw_ping.target,
				 g.gw_ping.ok ? "reachable" : "unreachable",
				 g.gw_ping.rtt_ms);
			record_live_event("gw_flap",
					  g.gw_ping.ok ? "info" : "warn", gdet);
		}
		g.gw_state_prev = cur_state;
	}

	snprintf(cmd, sizeof(cmd),
		 "PATH=/usr/sbin:/usr/bin:/sbin:/bin sh -c '"
		 "out=/tmp/i29_ping.tmp; : > \"$out\"; "
		 "%s%s%s "
		 "printf \"---PING_SPLIT---\\n\" >> \"$out\"; "
		 "ping -c 3 -W 1 1.1.1.1 >> \"$out\" 2>&1; "
		 "mv -f \"$out\" /tmp/i29_ping.txt' >/dev/null 2>&1 </dev/null &",
		 is_ipv4_chars(gw) ? "ping -c 3 -W 1 " : "",
		 is_ipv4_chars(gw) ? gw : "",
		 is_ipv4_chars(gw) ? " >> \"$out\" 2>&1;" : "");
	if (system(cmd) == -1) {
		/* ignore */
	}
}

static bool is_cron_clean(const char *buf)
{
	static const char *const VENDOR_CRONS[] = {
		"check_ucloud_process.sh",
		"check_wifi_cfg_process.sh",
		"check_openlldp_process.sh",
		"iw_scan.sh",
		"/etc/sh/schedulereboot"
	};

	if (!buf)
		return true;
	for (size_t i = 0; i < ARRAY_SIZE(VENDOR_CRONS); i++) {
		if (strstr(buf, VENDOR_CRONS[i]) != NULL)
			return false;
	}
	return true;
}

static void collect_slow(void)
{
	static char buf[8192];
	char *line;
	char *save = NULL;

	collect_ping();
	load_dhcp_allowlist();

	if (read_file_buf("/etc/crontabs/root", buf, sizeof(buf)) >= 0)
		g.cron_clean = is_cron_clean(buf);
	else
		g.cron_clean = true;

	g.ssh_rl_drops = 0;
	g.web_rl_drops = 0;
	if (g.owrt) {
		if (exec_cmd_buf("nft list chain inet fw4 i29_ratelimit 2>/dev/null",
				 buf, sizeof(buf)) > 0)
			owrt_parse_nft_ratelimit(buf);
	} else if (exec_cmd_buf("iptables -L i29_ratelimit -n -v -x 2>/dev/null",
			 buf, sizeof(buf)) > 0) {
		for (line = strtok_r(buf, "\n", &save); line;
		     line = strtok_r(NULL, "\n", &save)) {
			unsigned long long pkts = 0, bytes = 0;
			char target[32] = "";
			if (sscanf(line, " %llu %llu %31s",
				   &pkts, &bytes, target) == 3 &&
			    strcmp(target, "DROP") == 0) {
				if (strstr(line, "i29_ssh_rl") ||
				    strstr(line, "dpt:22"))
					g.ssh_rl_drops += pkts;
				else if (strstr(line, "i29_web_rl") ||
					 strstr(line, "80,443"))
					g.web_rl_drops += pkts;
			}
		}
	}
	g.slow_ticks++;
}

/* One more alert, kept in a file by i29-health-guard.sh or i29-cfgbackup while it lasts */
static void alert_from_file(const char *path)
{
	char text[64];

	if (g.n_alerts >= MAX_ALERTS || read_file_buf(path, text, sizeof(text)) <= 0)
		return;
	text[strcspn(text, "\r\n")] = '\0';
	if (!text[0])
		return;
	str_copy(g.alerts[g.n_alerts++], 64, text);
	g.health_ok = false;
}

static void eval_health(void)
{
	int n = 0;

	if (g.owrt) {
		owrt_eval_health();
		alert_from_file(WIFI_ALERT_PATH);
		alert_from_file(RESTORE_ALERT_PATH);
		return;
	}

	g.chk_thermal_guard = g.services.thermal;
	g.chk_temp_ok = (g.has_temp && g.temp_c < 95);
	g.chk_ppa_lan = g.ppa.lan_enabled;
	g.chk_ppa_wan = g.ppa.wan_enabled;
	g.chk_watchdog = g.services.watchdog;
	g.chk_steerd = g.services.steerd;
	g.chk_mem_ok = (g.mem_avail_kb >= 15360);
	g.chk_overlay_ok = (g.ov_avl_kb >= 300);
	g.chk_ucloud_stopped = !g.services.ucloud;
	g.chk_cron_clean = g.cron_clean;

	if (!g.chk_thermal_guard && n < MAX_ALERTS)
		str_copy(g.alerts[n++], 64, "limitTemperature.sh stopped");
	if (!g.chk_temp_ok && n < MAX_ALERTS)
		str_copy(g.alerts[n++], 64,
			 "Radio temperature >= 95C or unreadable");
	if ((!g.chk_ppa_lan || !g.chk_ppa_wan) && n < MAX_ALERTS)
		str_copy(g.alerts[n++], 64, "Intel PPA offload disabled");
	if (!g.chk_watchdog && n < MAX_ALERTS)
		str_copy(g.alerts[n++], 64, "ap_watchdog.sh stopped");
	if (!g.chk_steerd && n < MAX_ALERTS)
		str_copy(g.alerts[n++], 64, "steerd stopped");
	if (!g.chk_mem_ok && n < MAX_ALERTS)
		str_copy(g.alerts[n++], 64, "Low available RAM (< 15 MiB)");
	if (!g.chk_overlay_ok && n < MAX_ALERTS)
		str_copy(g.alerts[n++], 64, "Low /overlay space (< 300 KiB)");
	if (!g.chk_ucloud_stopped && n < MAX_ALERTS)
		str_copy(g.alerts[n++], 64, "Tenda ucloud running");
	if (!g.chk_cron_clean && n < MAX_ALERTS)
		str_copy(g.alerts[n++], 64, "Legacy ucloud cron entry present");

	g.n_alerts = n;
	g.health_ok = (n == 0);
	alert_from_file(WIFI_ALERT_PATH);
}

static void push_ring_history(time_t wall_now, time_t mono_now)
{
	struct hist_sample *s;
	uint64_t eth1_b = g.netdevs[0].rx_bytes + g.netdevs[0].tx_bytes;
	uint64_t w5g_b = g.netdevs[3].rx_bytes + g.netdevs[3].tx_bytes;
	uint64_t w24g_b = g.netdevs[4].rx_bytes + g.netdevs[4].tx_bytes;
	int slot;

	if (g.hist_count > 0 && (mono_now - g.last_hist_ts) < HIST_INTERVAL_SEC)
		return;

	if (g.hist_count < HIST_CAP) {
		slot = (g.hist_head + g.hist_count) % HIST_CAP;
		g.hist_count++;
	} else {
		slot = g.hist_head;
		g.hist_head = (g.hist_head + 1) % HIST_CAP;
	}
	s = &g.hist[slot];
	s->ts = (uint32_t)wall_now;
	s->eth1 = eth1_b;
	s->w5g = w5g_b;
	s->w24g = w24g_b;
	s->temp = g.has_temp ? (int16_t)g.temp_c : 0;
	s->cpu = g.cpu_pct;
	s->sta = (uint16_t)g.n_stations;
	s->gw_ms_x10 = g.gw_ping.ok ? rtt_ms_x10(g.gw_ping.rtt_ms) : 0;
	s->wan_ms_x10 = g.wan_ping.ok ? rtt_ms_x10(g.wan_ping.rtt_ms) : 0;
	g.last_hist_ts = mono_now;
}

static uint64_t read_self_rss_bytes(void)
{
	char buf[128];
	unsigned long sz = 0, rss = 0;

	if (read_file_buf("/proc/self/statm", buf, sizeof(buf)) > 0 &&
	    sscanf(buf, "%lu %lu", &sz, &rss) == 2) {
		long pgsz = sysconf(_SC_PAGESIZE);
		if (pgsz <= 0)
			pgsz = 4096;
		return (uint64_t)rss * (uint64_t)pgsz;
	}
	return 0;
}

static void fputs_prom_esc(FILE *f, const char *s)
{
	if (!s)
		return;
	for (; *s; s++) {
		if (*s == '\\')
			fputs("\\\\", f);
		else if (*s == '"')
			fputs("\\\"", f);
		else if (*s == '\n')
			fputs("\\n", f);
		else
			fputc(*s, f);
	}
}

static void fputs_prom_label(FILE *f, const char *name, const char *value)
{
	fputs(name, f);
	fputc('"', f);
	fputs_prom_esc(f, value);
	fputc('"', f);
}

static void write_prom_file(void)
{
	FILE *f = fopen(PROM_TMP_PATH, "w");
	int counts[MAX_RADIOS] = {0};
	uint64_t rss_b;
	time_t now = time(NULL);

	if (!f)
		return;

	fprintf(f, "# i29prod_ts %llu\n", (unsigned long long)now);

	if (g.has_temp) {
		fputs("# HELP i29_radio_temp_celsius Intel Wave Wi-Fi 6 SoC temperature in Celsius\n"
		      "# TYPE i29_radio_temp_celsius gauge\n", f);
		fprintf(f, "i29_radio_temp_celsius %d\n", g.temp_c);
	}
	if (g.has_rf24_temp || g.has_rf5_temp) {
		fputs("# HELP i29_radio_rf_temp_celsius Intel Wave RF front-end temperature in Celsius\n"
		      "# TYPE i29_radio_rf_temp_celsius gauge\n", f);
		if (g.has_rf24_temp)
			fprintf(f, "i29_radio_rf_temp_celsius{band=\"2.4g\"} %d\n", g.rf24_temp_c);
		if (g.has_rf5_temp)
			fprintf(f, "i29_radio_rf_temp_celsius{band=\"5g\"} %d\n", g.rf5_temp_c);
	}

	fprintf(f,
		"# HELP i29_radio_thermal_guard_running Thermal protection script running (1=yes, 0=no)\n"
		"# TYPE i29_radio_thermal_guard_running gauge\n"
		"i29_radio_thermal_guard_running %d\n",
		g.services.thermal ? 1 : 0);

	fprintf(f,
		"# HELP i29_ppa_lan_enabled Intel PPA LAN hardware offload enabled\n"
		"# TYPE i29_ppa_lan_enabled gauge\n"
		"i29_ppa_lan_enabled %d\n"
		"# HELP i29_ppa_wan_enabled Intel PPA WAN hardware offload enabled\n"
		"# TYPE i29_ppa_wan_enabled gauge\n"
		"i29_ppa_wan_enabled %d\n"
		"# HELP i29_ppa_lan_collisions Intel PPA LAN hash collision count\n"
		"# TYPE i29_ppa_lan_collisions gauge\n"
		"i29_ppa_lan_collisions %u\n"
		"# HELP i29_ppa_wan_collisions Intel PPA WAN hash collision count\n"
		"# TYPE i29_ppa_wan_collisions gauge\n"
		"i29_ppa_wan_collisions %u\n"
		"# HELP i29_ppa_bridge_hw_sessions Active Intel PPA bridged sessions offloaded to HW\n"
		"# TYPE i29_ppa_bridge_hw_sessions gauge\n"
		"i29_ppa_bridge_hw_sessions %u\n"
		"# HELP i29_ppa_route_hw_sessions Active Intel PPA routed sessions offloaded to HW\n"
		"# TYPE i29_ppa_route_hw_sessions gauge\n"
		"i29_ppa_route_hw_sessions %u\n"
		"# HELP i29_ppa_route_sw_sessions Active Intel PPA routed sessions in SW path\n"
		"# TYPE i29_ppa_route_sw_sessions gauge\n"
		"i29_ppa_route_sw_sessions %u\n"
		"# HELP i29_ppa_hw_ratio_percent Intel PPA hardware offload session ratio (0-100)\n"
		"# TYPE i29_ppa_hw_ratio_percent gauge\n"
		"i29_ppa_hw_ratio_percent %u\n"
		"# HELP i29_ppa_bridge_hw_ratio_percent Intel PPA bridged client hardware offload ratio (0-100)\n"
		"# TYPE i29_ppa_bridge_hw_ratio_percent gauge\n"
		"i29_ppa_bridge_hw_ratio_percent %u\n"
		"# HELP i29_ppa_mpe_ipv4_sessions Active MPEFW IPv4 sessions\n"
		"# TYPE i29_ppa_mpe_ipv4_sessions gauge\n"
		"i29_ppa_mpe_ipv4_sessions %u\n"
		"# HELP i29_ppa_mpe_ipv6_sessions Active MPEFW IPv6 sessions\n"
		"# TYPE i29_ppa_mpe_ipv6_sessions gauge\n"
		"i29_ppa_mpe_ipv6_sessions %u\n",
		g.ppa.lan_enabled ? 1 : 0,
		g.ppa.wan_enabled ? 1 : 0,
		g.ppa.lan_collisions,
		g.ppa.wan_collisions,
		g.ppa.bridge_hw,
		g.ppa.route_hw,
		g.ppa.route_sw,
		(unsigned)g.ppa.hw_ratio_pct,
		(unsigned)g.ppa.bridge_hw_pct,
		g.ppa.mpe_ipv4,
		g.ppa.mpe_ipv6);

	fprintf(f,
		"# HELP i29_ndr_arp_spoof_total Passive ARP spoofing/IP conflict anomalies detected\n"
		"# TYPE i29_ndr_arp_spoof_total counter\n"
		"i29_ndr_arp_spoof_total %u\n"
		"# HELP i29_ndr_rogue_dhcp_total Passive Rogue DHCP server responses detected\n"
		"# TYPE i29_ndr_rogue_dhcp_total counter\n"
		"i29_ndr_rogue_dhcp_total %u\n"
		"# HELP i29_ndr_dhcp_servers Distinct LAN DHCP servers observed\n"
		"# TYPE i29_ndr_dhcp_servers gauge\n"
		"i29_ndr_dhcp_servers %d\n",
		g.ndr.arp_spoof_total,
		g.ndr.rogue_dhcp_total,
		g.ndr.n_dhcp_servers);

	fputs("# HELP i29_switch_port_up Ethernet switch port link state (1=up, 0=down)\n"
	      "# TYPE i29_switch_port_up gauge\n", f);
	for (int i = 0; i < MAX_PORTS; i++) {
		fputs("i29_switch_port_up{", f);
		fputs_prom_label(f, "port=", g.ports[i].name);
		fputc(',', f);
		fputs_prom_label(f, "role=", g.ports[i].role);
		fprintf(f, "} %d\n", g.ports[i].up ? 1 : 0);
	}
	fputs("# HELP i29_switch_port_speed_mbps Ethernet switch port negotiated speed in Mbps\n"
	      "# TYPE i29_switch_port_speed_mbps gauge\n", f);
	for (int i = 0; i < MAX_PORTS; i++) {
		fputs("i29_switch_port_speed_mbps{", f);
		fputs_prom_label(f, "port=", g.ports[i].name);
		fputc(',', f);
		fputs_prom_label(f, "role=", g.ports[i].role);
		fprintf(f, "} %d\n", g.ports[i].speed);
	}
	fputs("# HELP i29_switch_port_link_down_total Cable link drops seen on the port since i29prod started\n"
	      "# TYPE i29_switch_port_link_down_total counter\n", f);
	for (int i = 0; i < MAX_PORTS; i++) {
		fputs("i29_switch_port_link_down_total{", f);
		fputs_prom_label(f, "port=", g.ports[i].name);
		fputc(',', f);
		fputs_prom_label(f, "role=", g.ports[i].role);
		fprintf(f, "} %u\n", g.port_flaps[i].downs);
	}

	for (int s = 0; s < g.n_stations; s++) {
		for (int r = 0; r < g.n_radios; r++) {
			if (strcmp(g.stations[s].ifname, g.radios[r].ifname) == 0) {
				counts[r]++;
				break;
			}
		}
	}

	if (g.n_radios > 0) {
		bool wrote_air = false;
		fputs("# HELP i29_wifi_stations_count Associated Wi-Fi stations per radio\n"
		      "# TYPE i29_wifi_stations_count gauge\n", f);
		for (int r = 0; r < g.n_radios; r++) {
			fprintf(f, "i29_wifi_stations_count{band=\"");
			fputs_prom_esc(f, g.radios[r].band);
			fputs("\",ifname=\"", f);
			fputs_prom_esc(f, g.radios[r].ifname);
			fputs("\",ssid=\"", f);
			fputs_prom_esc(f, g.radios[r].ssid);
			fprintf(f, "\"} %d\n", counts[r]);
			if (g.radios[r].has_airtime)
				wrote_air = true;
		}
		if (wrote_air) {
			fputs("# HELP i29_radio_channel_util_percent Radio channel utilization percentage\n"
			      "# TYPE i29_radio_channel_util_percent gauge\n", f);
			for (int r = 0; r < g.n_radios; r++) {
				if (!g.radios[r].has_airtime && !g.radios[r].has_load)
					continue;
				fputs("i29_radio_channel_util_percent{", f);
				fputs_prom_label(f, "band=", g.radios[r].band);
				fputc(',', f);
				fputs_prom_label(f, "ifname=", g.radios[r].ifname);
				fprintf(f, "} %d\n", g.radios[r].channel_util_pct);
			}
			fputs("# HELP i29_radio_airtime_percent Radio total airtime percentage\n"
			      "# TYPE i29_radio_airtime_percent gauge\n", f);
			for (int r = 0; r < g.n_radios; r++) {
				if (!g.radios[r].has_airtime)
					continue;
				fputs("i29_radio_airtime_percent{", f);
				fputs_prom_label(f, "band=", g.radios[r].band);
				fputc(',', f);
				fputs_prom_label(f, "ifname=", g.radios[r].ifname);
				fprintf(f, "} %d\n", g.radios[r].airtime_pct);
			}
			fputs("# HELP i29_radio_airtime_efficiency_bps Radio airtime efficiency in bytes per second\n"
			      "# TYPE i29_radio_airtime_efficiency_bps gauge\n", f);
			for (int r = 0; r < g.n_radios; r++) {
				if (!g.radios[r].has_airtime)
					continue;
				fputs("i29_radio_airtime_efficiency_bps{", f);
				fputs_prom_label(f, "band=", g.radios[r].band);
				fputc(',', f);
				fputs_prom_label(f, "ifname=", g.radios[r].ifname);
				fprintf(f, "} %llu\n", (unsigned long long)g.radios[r].airtime_eff_bps);
			}
		}
	}

	if (g.n_stations > 0) {
		bool wrote_hdr = false;
		bool wrote_sta_air = false;
		for (int s = 0; s < g.n_stations; s++) {
			if (!g.stations[s].has_signal)
				continue;
			if (!wrote_hdr) {
				fputs("# HELP i29_wifi_station_signal_dbm Station signal strength in dBm\n"
				      "# TYPE i29_wifi_station_signal_dbm gauge\n", f);
				wrote_hdr = true;
			}
			fputs("i29_wifi_station_signal_dbm{", f);
			fputs_prom_label(f, "band=", g.stations[s].band);
			fputc(',', f);
			fputs_prom_label(f, "ifname=", g.stations[s].ifname);
			fputc(',', f);
			fputs_prom_label(f, "mac=", g.stations[s].mac);
			fputc(',', f);
			fputs_prom_label(f, "ip=", g.stations[s].ip);
			fprintf(f, "} %d\n", g.stations[s].signal);
		}
		for (int s = 0; s < g.n_stations; s++) {
			if (!g.stations[s].has_airtime)
				continue;
			if (!wrote_sta_air) {
				fputs("# HELP i29_wifi_station_airtime_percent Station airtime usage percentage\n"
				      "# TYPE i29_wifi_station_airtime_percent gauge\n", f);
				wrote_sta_air = true;
			}
			fputs("i29_wifi_station_airtime_percent{", f);
			fputs_prom_label(f, "band=", g.stations[s].band);
			fputc(',', f);
			fputs_prom_label(f, "ifname=", g.stations[s].ifname);
			fputc(',', f);
			fputs_prom_label(f, "mac=", g.stations[s].mac);
			fputc(',', f);
			fputs_prom_label(f, "ip=", g.stations[s].ip);
			fprintf(f, "} %d\n", g.stations[s].airtime_pct);
		}
		if (!g.owrt)
			fputs("# HELP i29_wifi_station_rx_bytes_total Station received bytes\n"
			      "# TYPE i29_wifi_station_rx_bytes_total counter\n", f);
		for (int s = 0; !g.owrt && s < g.n_stations; s++) {
			fputs("i29_wifi_station_rx_bytes_total{", f);
			fputs_prom_label(f, "band=", g.stations[s].band);
			fputc(',', f);
			fputs_prom_label(f, "ifname=", g.stations[s].ifname);
			fputc(',', f);
			fputs_prom_label(f, "mac=", g.stations[s].mac);
			fputc(',', f);
			fputs_prom_label(f, "ip=", g.stations[s].ip);
			fprintf(f, "} %llu\n", (unsigned long long)g.stations[s].rx_bytes);
		}
		fputs("# HELP i29_wifi_station_tx_bytes_total Station transmitted bytes\n"
		      "# TYPE i29_wifi_station_tx_bytes_total counter\n", f);
		for (int s = 0; s < g.n_stations; s++) {
			fputs("i29_wifi_station_tx_bytes_total{", f);
			fputs_prom_label(f, "band=", g.stations[s].band);
			fputc(',', f);
			fputs_prom_label(f, "ifname=", g.stations[s].ifname);
			fputc(',', f);
			fputs_prom_label(f, "mac=", g.stations[s].mac);
			fputc(',', f);
			fputs_prom_label(f, "ip=", g.stations[s].ip);
			fprintf(f, "} %llu\n", (unsigned long long)g.stations[s].tx_bytes);
		}
		if (!g.owrt)
			fputs("# HELP i29_wifi_station_tx_retries_total Station TX retry count\n"
			      "# TYPE i29_wifi_station_tx_retries_total counter\n", f);
		for (int s = 0; !g.owrt && s < g.n_stations; s++) {
			fputs("i29_wifi_station_tx_retries_total{", f);
			fputs_prom_label(f, "band=", g.stations[s].band);
			fputc(',', f);
			fputs_prom_label(f, "ifname=", g.stations[s].ifname);
			fputc(',', f);
			fputs_prom_label(f, "mac=", g.stations[s].mac);
			fputc(',', f);
			fputs_prom_label(f, "ip=", g.stations[s].ip);
			fprintf(f, "} %u\n", g.stations[s].tx_retries);
		}
	}

	fputs("# HELP i29_net_rx_bytes_total Network interface RX bytes\n"
	      "# TYPE i29_net_rx_bytes_total counter\n", f);
	for (int i = 0; i < MAX_NETDEVS; i++) {
		if (!g.netdevs[i].present)
			continue;
		fputs("i29_net_rx_bytes_total{", f);
		fputs_prom_label(f, "iface=", g.netdevs[i].name);
		fprintf(f, "} %llu\n", (unsigned long long)g.netdevs[i].rx_bytes);
	}
	fputs("# HELP i29_net_tx_bytes_total Network interface TX bytes\n"
	      "# TYPE i29_net_tx_bytes_total counter\n", f);
	for (int i = 0; i < MAX_NETDEVS; i++) {
		if (!g.netdevs[i].present)
			continue;
		fputs("i29_net_tx_bytes_total{", f);
		fputs_prom_label(f, "iface=", g.netdevs[i].name);
		fprintf(f, "} %llu\n", (unsigned long long)g.netdevs[i].tx_bytes);
	}

	fprintf(f,
		"# HELP i29_cpu_usage_percent Aggregate Linux CPU utilization percentage\n"
		"# TYPE i29_cpu_usage_percent gauge\n"
		"i29_cpu_usage_percent %.1f\n"
		"# HELP i29_cpu_freq_mhz Current CPU clock frequency in MHz\n"
		"# TYPE i29_cpu_freq_mhz gauge\n"
		"i29_cpu_freq_mhz %u\n"
		"# HELP i29_memory_total_bytes Total RAM bytes\n"
		"# TYPE i29_memory_total_bytes gauge\n"
		"i29_memory_total_bytes %llu\n"
		"# HELP i29_memory_free_bytes Free RAM bytes\n"
		"# TYPE i29_memory_free_bytes gauge\n"
		"i29_memory_free_bytes %llu\n"
		"# HELP i29_memory_available_bytes Available RAM bytes\n"
		"# TYPE i29_memory_available_bytes gauge\n"
		"i29_memory_available_bytes %llu\n"
		"# HELP i29_overlay_total_bytes JFFS2 overlay total bytes\n"
		"# TYPE i29_overlay_total_bytes gauge\n"
		"i29_overlay_total_bytes %llu\n"
		"# HELP i29_overlay_used_bytes JFFS2 overlay used bytes\n"
		"# TYPE i29_overlay_used_bytes gauge\n"
		"i29_overlay_used_bytes %llu\n"
		"# HELP i29_overlay_available_bytes JFFS2 overlay available bytes\n"
		"# TYPE i29_overlay_available_bytes gauge\n"
		"i29_overlay_available_bytes %llu\n"
		"# HELP i29_uptime_seconds System uptime in seconds\n"
		"# TYPE i29_uptime_seconds counter\n"
		"i29_uptime_seconds %llu\n",
		g.cpu_pct,
		(unsigned)(g.cpu_freq_khz / 1000U),
		(unsigned long long)g.mem_total_kb * 1024ULL,
		(unsigned long long)g.mem_free_kb * 1024ULL,
		(unsigned long long)g.mem_avail_kb * 1024ULL,
		(unsigned long long)g.ov_tot_kb * 1024ULL,
		(unsigned long long)g.ov_use_kb * 1024ULL,
		(unsigned long long)g.ov_avl_kb * 1024ULL,
		(unsigned long long)g.uptime_sec);

	fprintf(f,
		"# HELP i29_cpu_load1 1-minute CPU load average\n"
		"# TYPE i29_cpu_load1 gauge\n"
		"i29_cpu_load1 %s\n"
		"# HELP i29_cpu_load5 5-minute CPU load average\n"
		"# TYPE i29_cpu_load5 gauge\n"
		"i29_cpu_load5 %s\n"
		"# HELP i29_cpu_load15 15-minute CPU load average\n"
		"# TYPE i29_cpu_load15 gauge\n"
		"i29_cpu_load15 %s\n"
		"# HELP i29_health_ok Overall i29 Pro invariant health status (1=healthy, 0=alert)\n"
		"# TYPE i29_health_ok gauge\n"
		"i29_health_ok %d\n"
		"# HELP i29_firewall_ratelimit_drops_total Dropped packets by kernel rate-limiting rules\n"
		"# TYPE i29_firewall_ratelimit_drops_total counter\n"
		"i29_firewall_ratelimit_drops_total{rule=\"ssh\"} %llu\n"
		"i29_firewall_ratelimit_drops_total{rule=\"web\"} %llu\n",
		g.load1[0] ? g.load1 : "0",
		g.load5[0] ? g.load5 : "0",
		g.load15[0] ? g.load15 : "0",
		g.health_ok ? 1 : 0,
		(unsigned long long)g.ssh_rl_drops,
		(unsigned long long)g.web_rl_drops);

	rss_b = read_self_rss_bytes();
	fprintf(f,
		"# HELP i29_daemon_rss_bytes Native C i29prod resident memory in bytes\n"
		"# TYPE i29_daemon_rss_bytes gauge\n"
		"i29_daemon_rss_bytes %llu\n"
		"# HELP i29_daemon_fast_collect_ms Last fast collection pass duration in ms\n"
		"# TYPE i29_daemon_fast_collect_ms gauge\n"
		"i29_daemon_fast_collect_ms %.2f\n"
		"# HELP i29_daemon_idle_mode Native daemon adaptive low-CPU idle state (1=idle, 0=active)\n"
		"# TYPE i29_daemon_idle_mode gauge\n"
		"i29_daemon_idle_mode %d\n"
		"# HELP i29_daemon_nl80211_zero_fork 1 when fast station polling uses direct nl80211 Netlink with 0 forks\n"
		"# TYPE i29_daemon_nl80211_zero_fork gauge\n"
		"i29_daemon_nl80211_zero_fork %d\n"
		"# HELP i29_ping_gw_rtt_ms Gateway ICMP round-trip time in ms\n"
		"# TYPE i29_ping_gw_rtt_ms gauge\n"
		"i29_ping_gw_rtt_ms %.2f\n"
		"# HELP i29_ping_gw_loss_percent Gateway ICMP packet loss percent\n"
		"# TYPE i29_ping_gw_loss_percent gauge\n"
		"i29_ping_gw_loss_percent %d\n"
		"# HELP i29_ping_wan_rtt_ms WAN (1.1.1.1) ICMP round-trip time in ms\n"
		"# TYPE i29_ping_wan_rtt_ms gauge\n"
		"i29_ping_wan_rtt_ms %.2f\n"
		"# HELP i29_ping_wan_loss_percent WAN (1.1.1.1) ICMP packet loss percent\n"
		"# TYPE i29_ping_wan_loss_percent gauge\n"
		"i29_ping_wan_loss_percent %d\n",
		(unsigned long long)rss_b, g.last_fast_ms,
		g.idle_mode ? 1 : 0,
		g.nl_ready ? 1 : 0,
		g.gw_ping.rtt_ms, g.gw_ping.loss_pct,
		g.wan_ping.rtt_ms, g.wan_ping.loss_pct);

	fclose(f);
	if (rename(PROM_TMP_PATH, PROM_PATH) == 0) {
		g.prom_writes++;
		g.last_prom_ts = mono_sec();
	}
}

static void collect_fast(void)
{
	double t0 = now_ms();
	double dt;
	time_t wall_now = time(NULL);

	collect_procs();
	collect_sys_metrics();
	collect_leds_and_rollback();
	collect_netdev_and_rmon(false);
	if (g.owrt || (g.cap_gswip && g.gswip_ioctl_ok))
		refresh_ports();
	collect_stations();
	eval_health();
	push_ring_history(wall_now, mono_sec());

	dt = now_ms() - t0;
	g.fast_ticks++;
	g.last_fast_ms = round2(dt);
	if (g.fast_ticks == 1)
		g.avg_fast_ms = g.last_fast_ms;
	else
		g.avg_fast_ms = g.avg_fast_ms * 0.8 + g.last_fast_ms * 0.2;
}

/* ---------- Timers ---------- */

static bool is_active_mode(time_t now)
{
	return g.last_rpc_ts > 0 && (now - g.last_rpc_ts) < IDLE_AFTER_SEC;
}

static void note_rpc_activity(void)
{
	time_t now = mono_sec();
	bool was_idle = g.idle_mode;

	g.last_rpc_ts = now;
	g.idle_mode = false;
	if (was_idle && (now - g.last_fast_ts) >= 3)
		uloop_timeout_set(&t_fast, 100);
}

static void on_fast_timer(struct uloop_timeout *t)
{
	collect_fast();
	g.last_fast_ts = mono_sec();
	g.idle_mode = !is_active_mode(g.last_fast_ts);
	g.cur_fast_ms = g.idle_mode ? FAST_IDLE_MS : FAST_TICK_MS;
	uloop_timeout_set(t, g.cur_fast_ms);
}

/* ---------- Native C Thermal Guard & Cfgbackup Watch (T245, image 18) ---------- */
#define TH_HIGH_C	110
#define TH_LOW_C	105
#define TH_SOC_HIGH_C	115
#define TH_SOC_LOW_C	110
#define TH_OFF_C	120
#define TH_BACK_C	100
#define TH_BLIND_CHECKS	60
#define TH_CPU_LOW_KHZ	150000
#define TH_CPU_HIGH_KHZ	800000
#define TH_STATE_PATH	"/tmp/i29-thermal.state"
#define TH_NATIVE_FLAG	"/tmp/i29-thermal.native"
#define CFG_BIN_PATH	"/usr/sbin/i29-cfgbackup"
#define CFG_FIRST_SEC	300
#define CFG_PERIOD_SEC	600

/*
 * Pure state machine matching /usr/sbin/i29-thermal (thresholds agreed in B6).
 * Returns next state ("normal", "capped", or "off"). *want_cpu_khz is 0 when
 * unchanged, 150000 when throttling, 800000 when restoring.
 */
static const char *thermal_guard_decide(const char *cur_state,
					bool has_radio, int radio_c,
					bool has_soc, int soc_c,
					int *hot_cnt, int *blind_cnt,
					bool *radio_capped,
					bool *cpu_throttled,
					int *want_cpu_khz,
					bool *need_radio_action)
{
	bool is_off = (strcmp(cur_state, "off") == 0);
	bool is_cap = (strcmp(cur_state, "capped") == 0);
	int r = has_radio ? radio_c : 0;
	int s = has_soc ? soc_c : 0;

	*want_cpu_khz = 0;
	*need_radio_action = false;

	if (has_soc) {
		if (soc_c >= TH_SOC_HIGH_C) {
			*cpu_throttled = true;
			*want_cpu_khz = TH_CPU_LOW_KHZ;
		} else if (soc_c < TH_SOC_LOW_C && *cpu_throttled) {
			*cpu_throttled = false;
			*want_cpu_khz = TH_CPU_HIGH_KHZ;
		}
	}

	if (is_off) {
		if (has_radio)
			*blind_cnt = 0;
		else
			(*blind_cnt)++;
		if (r < TH_BACK_C && s < TH_BACK_C &&
		    (has_radio || *blind_cnt >= TH_BLIND_CHECKS)) {
			*hot_cnt = 0;
			*blind_cnt = 0;
			*radio_capped = false;
			*need_radio_action = true;
			return "normal";
		}
		return "off";
	}

	if (has_radio || has_soc) {
		if (r >= TH_OFF_C || s >= TH_OFF_C) {
			(*hot_cnt)++;
			if (*hot_cnt >= 2) {
				*blind_cnt = 0;
				*need_radio_action = true;
				return "off";
			}
		} else {
			*hot_cnt = 0;
		}
	}

	if (!is_cap && ((has_radio && radio_c >= TH_HIGH_C) ||
			(has_soc && soc_c >= TH_SOC_HIGH_C))) {
		*radio_capped = (has_radio && radio_c >= TH_HIGH_C);
		*need_radio_action = true;
		return "capped";
	}
	if (is_cap && (has_radio || !*radio_capped) &&
	    r < TH_LOW_C && s < TH_SOC_LOW_C) {
		*radio_capped = false;
		*need_radio_action = true;
		return "normal";
	}
	return is_cap ? "capped" : "normal";
}

#ifndef I29PROD_UNIT_TEST
static void bg_reap(void)
{
	if (g.bg_child_pid > 0 && waitpid(g.bg_child_pid, NULL, WNOHANG) > 0)
		g.bg_child_pid = 0;
}

static bool bg_spawn(const char *path, char *const argv[])
{
	pid_t pid;

	bg_reap();
	if (g.bg_child_pid > 0 || access(path, X_OK) != 0)
		return false;
	pid = fork();
	if (pid < 0)
		return false;
	if (pid == 0) {
		int fd = open("/dev/null", O_RDWR);

		if (fd >= 0) {
			dup2(fd, STDIN_FILENO);
			dup2(fd, STDOUT_FILENO);
			dup2(fd, STDERR_FILENO);
			if (fd > 2)
				close(fd);
		}
		execv(path, argv);
		_exit(127);
	}
	g.bg_child_pid = pid;
	return true;
}

static void th_write_state(const char *state)
{
	FILE *f = fopen(TH_STATE_PATH, "w");

	if (!f)
		return;
	fprintf(f, "%s\n", state);
	fclose(f);
}

static void th_set_cpu_max(int khz)
{
	char path[160], buf[32];
	int cur = 0;
	FILE *f;

	snprintf(path, sizeof(path),
		 "%s/sys/devices/system/cpu/cpu0/cpufreq/scaling_max_freq",
		 g_sysroot);
	if (read_file_buf(path, buf, sizeof(buf)) > 0)
		cur = atoi(buf);
	if (cur == khz || cur <= 0)
		return;
	f = fopen(path, "w");
	if (!f)
		return;
	fprintf(f, "%d\n", khz);
	fclose(f);
}

static void thermal_guard_tick(void)
{
	bool has_radio = (g.has_rf24_temp || g.has_rf5_temp);
	int radio_c = (g.has_rf24_temp && (!g.has_rf5_temp || g.rf24_temp_c >= g.rf5_temp_c))
			? g.rf24_temp_c : g.rf5_temp_c;
	int want_khz = 0;
	bool need_radio = false;
	const char *next;

	if (!g.th_native)
		return;
	next = thermal_guard_decide(g.th_state[0] ? g.th_state : "normal",
				    has_radio, radio_c,
				    g.has_soc_temp, g.soc_temp_c,
				    &g.th_hot_cnt, &g.th_blind_cnt,
				    &g.th_radio_capped, &g.th_cpu_throttled,
				    &want_khz, &need_radio);
	if (want_khz > 0)
		th_set_cpu_max(want_khz);
	if (strcmp(g.th_state, next) != 0) {
		str_copy(g.th_state, sizeof(g.th_state), next);
		th_write_state(next);
	}
	if (need_radio || strcmp(next, "normal") != 0) {
		char *const argv[] = { (char *)"/usr/sbin/i29-thermal", (char *)"--once", NULL };

		bg_spawn("/usr/sbin/i29-thermal", argv);
	}
}

static void cfgbackup_watch_tick(time_t mono_now)
{
	time_t wait_s = (g.cfg_last_save == 0) ? CFG_FIRST_SEC : CFG_PERIOD_SEC;
	time_t base = (g.cfg_last_save == 0) ? g.start_time : g.cfg_last_save;

	if (!g.owrt || access(CFG_BIN_PATH, X_OK) != 0)
		return;
	if ((mono_now - base) < wait_s)
		return;
	char *const argv[] = { (char *)CFG_BIN_PATH, (char *)"save", NULL };

	if (bg_spawn(CFG_BIN_PATH, argv))
		g.cfg_last_save = mono_now;
}
#endif

static void on_med_timer(struct uloop_timeout *t)
{
	bool idle;

	collect_medium();
#ifndef I29PROD_UNIT_TEST
	bg_reap();
	thermal_guard_tick();
#endif
	eval_health();
	write_prom_file();
	idle = !is_active_mode(mono_sec());
	uloop_timeout_set(t, idle ? MED_IDLE_MS : MED_TICK_MS);
}

static void on_slow_timer(struct uloop_timeout *t)
{
	collect_slow();
	eval_health();
#if defined(__linux__) && !defined(I29PROD_UNIT_TEST)
	sniffers_maintain();
#endif
#ifndef I29PROD_UNIT_TEST
	bg_reap();
	cfgbackup_watch_tick(mono_sec());
#endif
	uloop_timeout_set(t, SLOW_TICK_MS);
}

/* ---------- Ubus RPC Handlers ---------- */

static void append_health_fields(void)
{
	void *arr;
	void *sub;

	blobmsg_add_u8(&b, "ok", g.health_ok);
	arr = blobmsg_open_array(&b, "alerts");
	for (int i = 0; i < g.n_alerts; i++)
		blobmsg_add_string(&b, NULL, g.alerts[i]);
	blobmsg_close_array(&b, arr);
	sub = blobmsg_open_table(&b, "checks");
	blobmsg_add_u8(&b, "thermal_guard", g.chk_thermal_guard);
	blobmsg_add_u8(&b, "temp_ok", g.chk_temp_ok);
	blobmsg_add_u8(&b, "ppa_lan", g.chk_ppa_lan);
	blobmsg_add_u8(&b, "ppa_wan", g.chk_ppa_wan);
	blobmsg_add_u8(&b, "watchdog", g.chk_watchdog);
	blobmsg_add_u8(&b, "steerd", g.chk_steerd);
	blobmsg_add_u8(&b, "mem_ok", g.chk_mem_ok);
	blobmsg_add_u8(&b, "overlay_ok", g.chk_overlay_ok);
	blobmsg_add_u8(&b, "ucloud_stopped", g.chk_ucloud_stopped);
	blobmsg_add_u8(&b, "cron_clean", g.chk_cron_clean);
	blobmsg_close_table(&b, sub);
}

static int handle_get_fast(struct ubus_context *ctx, struct ubus_object *obj,
			   struct ubus_request_data *req, const char *method,
			   struct blob_attr *msg)
{
	void *tbl;
	void *arr;
	void *sub;

	(void)obj;
	(void)method;
	(void)msg;

	g.rpc_get_fast++;
	note_rpc_activity();
	blob_buf_init(&b, 0);

	/* thermal */
	tbl = blobmsg_open_table(&b, "thermal");
	if (g.has_temp) {
		blobmsg_add_u32(&b, "temp_c", (uint32_t)g.temp_c);
		if (!g.owrt)
			blobmsg_add_u32(&b, "raw", (uint32_t)g.temp_raw);
	}
	if (g.has_soc_temp)
		blobmsg_add_u32(&b, "soc_temp_c", (uint32_t)g.soc_temp_c);
	if (g.has_rf24_temp)
		blobmsg_add_u32(&b, "rf24_temp_c", (uint32_t)g.rf24_temp_c);
	if (g.has_rf5_temp)
		blobmsg_add_u32(&b, "rf5_temp_c", (uint32_t)g.rf5_temp_c);
	/* i29-thermal acts on the processor (115 C) when the radios give no
	 * temperature, as on the i29. */
	bool soc_only = g.owrt && !g.has_rf24_temp && !g.has_rf5_temp;
	blobmsg_add_u32(&b, "low_c", soc_only ? 110 : 105);
	blobmsg_add_u32(&b, "high_c", soc_only ? 115 : 110);
	blobmsg_add_u8(&b, "guard_running", g.services.thermal);
	blobmsg_close_table(&b, tbl);

	/* ppa */
	tbl = blobmsg_open_table(&b, "ppa");
	blobmsg_add_u8(&b, "lan_enabled", g.ppa.lan_enabled);
	blobmsg_add_u8(&b, "wan_enabled", g.ppa.wan_enabled);
	blobmsg_add_u32(&b, "lan_max", g.ppa.lan_max);
	blobmsg_add_u32(&b, "lan_collisions", g.ppa.lan_collisions);
	blobmsg_add_u32(&b, "wan_max", g.ppa.wan_max);
	blobmsg_add_u32(&b, "wan_collisions", g.ppa.wan_collisions);
	blobmsg_add_u32(&b, "bridge_hw", g.ppa.bridge_hw);
	blobmsg_add_u32(&b, "bridge_sw", g.ppa.bridge_sw);
	blobmsg_add_u32(&b, "route_hw", g.ppa.route_hw);
	blobmsg_add_u32(&b, "route_sw", g.ppa.route_sw);
	blobmsg_add_u32(&b, "mpe_ipv4", g.ppa.mpe_ipv4);
	blobmsg_add_u32(&b, "mpe_ipv6", g.ppa.mpe_ipv6);
	blobmsg_add_u8(&b, "mpe_accel", g.ppa.mpe_accel);
	blobmsg_add_u32(&b, "hw_ratio_pct", (uint32_t)g.ppa.hw_ratio_pct);
	blobmsg_add_u32(&b, "bridge_hw_pct", (uint32_t)g.ppa.bridge_hw_pct);
	if (g.owrt)
		blobmsg_add_string(&b, "backend", "flowtable");
	blobmsg_close_table(&b, tbl);

	/* ports */
	arr = blobmsg_open_array(&b, "ports");
	for (int i = 0; i < MAX_PORTS; i++) {
		sub = blobmsg_open_table(&b, NULL);
		blobmsg_add_string(&b, "name", g.ports[i].name);
		blobmsg_add_string(&b, "role", g.ports[i].role);
		blobmsg_add_u8(&b, "up", g.ports[i].up);
		blobmsg_add_u32(&b, "speed", (uint32_t)g.ports[i].speed);
		blobmsg_add_string(&b, "duplex", g.ports[i].duplex);
		blobmsg_add_u32(&b, "flaps", g.port_flaps[i].downs);
		blobmsg_add_u64(&b, "last_flap", (uint64_t)g.port_flaps[i].last_down);
		if (g.port_flaps[i].seen)
			blobmsg_add_u32(&b, "state_sec",
					(uint32_t)(mono_sec() - g.port_flaps[i].last_change));
		blobmsg_close_table(&b, sub);
	}
	blobmsg_close_array(&b, arr);

	/* radios */
	arr = blobmsg_open_array(&b, "radios");
	for (int i = 0; i < g.n_radios; i++) {
		const struct radio_info *r = &g.radios[i];
		sub = blobmsg_open_table(&b, NULL);
		blobmsg_add_string(&b, "ifname", r->ifname);
		if (r->bssid[0])
			blobmsg_add_string(&b, "bssid", r->bssid);
		blobmsg_add_string(&b, "ssid", r->ssid[0] ? r->ssid : "-");
		blobmsg_add_string(&b, "type", r->type);
		blobmsg_add_u32(&b, "channel", (uint32_t)r->channel);
		blobmsg_add_u32(&b, "freq", (uint32_t)r->freq);
		if (r->width[0])
			blobmsg_add_string(&b, "width", r->width);
		blobmsg_add_string(&b, "band", r->band);
		if (r->has_txpower)
			blobmsg_add_double(&b, "txpower", r->txpower);
		if (r->has_noise)
			blobmsg_add_u32(&b, "noise_dbm", (uint32_t)r->noise_dbm);
		if (r->has_disconn)
			blobmsg_add_u64(&b, "disconnections", r->disconnections);
		if (r->has_rxd)
			blobmsg_add_u64(&b, "rx_dropped", r->rx_dropped);
		if (r->has_airtime) {
			blobmsg_add_u32(&b, "channel_load_pct", (uint32_t)r->channel_load_pct);
			blobmsg_add_u32(&b, "channel_util_pct", (uint32_t)r->channel_util_pct);
			blobmsg_add_u32(&b, "airtime_pct", (uint32_t)r->airtime_pct);
			blobmsg_add_u64(&b, "airtime_eff_bps", r->airtime_eff_bps);
		} else if (r->has_load) {
			blobmsg_add_u32(&b, "channel_load_pct", (uint32_t)r->channel_load_pct);
			blobmsg_add_u32(&b, "channel_util_pct", (uint32_t)r->channel_util_pct);
		}
		if (r->has_probes) {
			blobmsg_add_u64(&b, "probe_resp_sent", r->probe_resp_sent);
			blobmsg_add_u64(&b, "probe_resp_dropped", r->probe_resp_dropped);
		}
		blobmsg_close_table(&b, sub);
	}
	blobmsg_close_array(&b, arr);

	/* stations */
	arr = blobmsg_open_array(&b, "stations");
	for (int i = 0; i < g.n_stations; i++) {
		const struct station_info *s = &g.stations[i];
		sub = blobmsg_open_table(&b, NULL);
		blobmsg_add_string(&b, "ifname", s->ifname);
		blobmsg_add_string(&b, "band", s->band);
		blobmsg_add_string(&b, "ssid", s->ssid[0] ? s->ssid : "-");
		blobmsg_add_string(&b, "mac", s->mac);
		blobmsg_add_string(&b, "ip", s->ip);
		blobmsg_add_string(&b, "ipv6", s->ipv6[0] ? s->ipv6 : "-");
		blobmsg_add_string(&b, "hostname", s->hostname);
		if (s->has_signal)
			blobmsg_add_u32(&b, "signal", (uint32_t)s->signal);
		if (s->has_snr)
			blobmsg_add_u32(&b, "snr_db", (uint32_t)s->snr_db);
		if (s->tx_mbps > 0.0)
			blobmsg_add_double(&b, "tx_mbps", s->tx_mbps);
		if (s->rx_mbps > 0.0)
			blobmsg_add_double(&b, "rx_mbps", s->rx_mbps);
		if (s->has_airtime) {
			blobmsg_add_u32(&b, "airtime_pct", (uint32_t)s->airtime_pct);
			blobmsg_add_u64(&b, "airtime_eff_bps", s->airtime_eff_bps);
		}
		if (s->tx_bitrate[0])
			blobmsg_add_string(&b, "tx_bitrate", s->tx_bitrate);
		/* 6.12: the driver gives 269 bytes for 17,861 packets, and 0
		 * for the retries and failures of every client. */
		if (!g.owrt)
			blobmsg_add_u64(&b, "rx_bytes", s->rx_bytes);
		blobmsg_add_u64(&b, "tx_bytes", s->tx_bytes);
		if (!g.owrt) {
			blobmsg_add_u32(&b, "tx_retries", s->tx_retries);
			blobmsg_add_u32(&b, "tx_failed", s->tx_failed);
		}
		blobmsg_add_u32(&b, "inactive_ms", s->inactive_ms);
		blobmsg_add_u32(&b, "connected_sec", s->connected_sec);
		blobmsg_close_table(&b, sub);
	}
	blobmsg_close_array(&b, arr);

	/* leds */
	tbl = blobmsg_open_table(&b, "leds");
	blobmsg_add_u32(&b, "green_brightness", (uint32_t)g.green_brightness);
	blobmsg_add_u32(&b, "red_brightness", (uint32_t)g.red_brightness);
	blobmsg_add_string(&b, "green_trigger", g.green_trigger);
	blobmsg_close_table(&b, tbl);

	/* netdev */
	tbl = blobmsg_open_table(&b, "netdev");
	for (int i = 0; i < MAX_NETDEVS; i++) {
		if (!g.netdevs[i].present)
			continue;
		sub = blobmsg_open_table(&b, g.netdevs[i].name);
		blobmsg_add_u64(&b, "rx_bytes", g.netdevs[i].rx_bytes);
		blobmsg_add_u64(&b, "tx_bytes", g.netdevs[i].tx_bytes);
		if (g.netdevs[i].hw_rmon) {
			blobmsg_add_u8(&b, "hw_rmon", true);
		}
		if (g.netdevs[i].hw_rmon || g.netdevs[i].has_errs) {
			blobmsg_add_u64(&b, "rx_fcs_err", g.netdevs[i].rx_fcs_err);
			blobmsg_add_u64(&b, "rx_drops", g.netdevs[i].rx_drops);
			blobmsg_add_u64(&b, "tx_drops", g.netdevs[i].tx_drops);
		}
		blobmsg_close_table(&b, sub);
	}
	blobmsg_close_table(&b, tbl);

	blobmsg_add_u8(&b, "iperf3_running", g.services.iperf3);

	/* health */
	tbl = blobmsg_open_table(&b, "health");
	append_health_fields();
	blobmsg_close_table(&b, tbl);

	/* rollback */
	tbl = blobmsg_open_table(&b, "rollback");
	blobmsg_add_u8(&b, "armed", g.rollback_armed);
	blobmsg_add_u32(&b, "remaining_sec", g.rollback_remaining);
	blobmsg_close_table(&b, tbl);

	/* ndr (Passive C Mini-NDR) */
	tbl = blobmsg_open_table(&b, "ndr");
	blobmsg_add_u32(&b, "arp_spoof_count", g.ndr.arp_spoof_total);
	blobmsg_add_u32(&b, "rogue_dhcp_count", g.ndr.rogue_dhcp_total);
	arr = blobmsg_open_array(&b, "dhcp_servers");
	for (int i = 0; i < g.ndr.n_dhcp_servers; i++)
		blobmsg_add_string(&b, NULL, g.ndr.dhcp_servers[i]);
	blobmsg_close_array(&b, arr);
	arr = blobmsg_open_array(&b, "dhcp_allow");
	for (int i = 0; i < g.ndr.n_dhcp_allow; i++)
		blobmsg_add_string(&b, NULL, g.ndr.dhcp_allow[i]);
	blobmsg_close_array(&b, arr);
	arr = blobmsg_open_array(&b, "events");
	for (int i = 0; i < g.ndr.n_events; i++) {
		int p = (g.ndr.head - 1 - i + MAX_NDR_EVENTS) % MAX_NDR_EVENTS;
		sub = blobmsg_open_table(&b, NULL);
		blobmsg_add_u64(&b, "ts", (uint64_t)g.ndr.events[p].wall_ts);
		blobmsg_add_string(&b, "type", g.ndr.events[p].type);
		blobmsg_add_string(&b, "severity", g.ndr.events[p].severity);
		blobmsg_add_string(&b, "detail", g.ndr.events[p].detail);
		blobmsg_close_table(&b, sub);
	}
	blobmsg_close_array(&b, arr);
	blobmsg_close_table(&b, tbl);

	/* live_events (zero-fork C network event ring, max 25 newest-first) */
	arr = blobmsg_open_array(&b, "live_events");
	{
		int n_emit = g.live_ev_count < 25 ? g.live_ev_count : 25;
		for (int i = 0; i < n_emit; i++) {
			int p = (g.live_ev_head - 1 - i + MAX_LIVE_EVENTS) % MAX_LIVE_EVENTS;
			sub = blobmsg_open_table(&b, NULL);
			blobmsg_add_u64(&b, "ts", (uint64_t)g.live_events[p].ts);
			blobmsg_add_string(&b, "kind", g.live_events[p].kind);
			blobmsg_add_string(&b, "severity", g.live_events[p].severity);
			blobmsg_add_string(&b, "detail", g.live_events[p].detail);
			blobmsg_close_table(&b, sub);
		}
	}
	blobmsg_close_array(&b, arr);

	/* system */
	tbl = blobmsg_open_table(&b, "system");
	blobmsg_add_u64(&b, "uptime_sec", g.uptime_sec);
	blobmsg_add_string(&b, "load", g.load_str[0] ? g.load_str : "0 0 0");
	blobmsg_add_u32(&b, "cpus", (uint32_t)g.cpus);
	blobmsg_add_double(&b, "cpu_pct", g.cpu_pct);
	if (g.cpu_freq_khz > 0)
		blobmsg_add_u32(&b, "cpu_freq_mhz", g.cpu_freq_khz / 1000U);
	if (g.cpu_min_khz > 0)
		blobmsg_add_u32(&b, "cpu_min_mhz", g.cpu_min_khz / 1000U);
	if (g.cpu_max_khz > 0)
		blobmsg_add_u32(&b, "cpu_max_mhz", g.cpu_max_khz / 1000U);
	if (g.cpu_governor[0])
		blobmsg_add_string(&b, "cpu_governor", g.cpu_governor);
	blobmsg_add_u64(&b, "mem_total_kb", g.mem_total_kb);
	blobmsg_add_u64(&b, "mem_free_kb", g.mem_free_kb);
	blobmsg_add_u64(&b, "mem_avail_kb", g.mem_avail_kb);
	blobmsg_add_u64(&b, "overlay_tot_kb", g.ov_tot_kb);
	blobmsg_add_u64(&b, "overlay_use_kb", g.ov_use_kb);
	blobmsg_add_u64(&b, "overlay_avl_kb", g.ov_avl_kb);
	blobmsg_add_string(&b, "overlay_pct", g.ov_pct[0] ? g.ov_pct : "0%");

	sub = blobmsg_open_table(&b, "services");
	blobmsg_add_u8(&b, "dropbear", g.services.dropbear);
	blobmsg_add_u8(&b, "uhttpd", g.services.uhttpd);
	blobmsg_add_u8(&b, "rpcd", g.services.rpcd);
	blobmsg_add_u8(&b, "steerd", g.services.steerd);
	blobmsg_add_u8(&b, "thermal", g.services.thermal);
	blobmsg_add_u8(&b, "watchdog", g.services.watchdog);
	blobmsg_add_u8(&b, "tenda_ui", g.services.tenda_ui);
	blobmsg_add_u8(&b, "ucloud", g.services.ucloud);
	blobmsg_add_u8(&b, "iperf3", g.services.iperf3);
	blobmsg_close_table(&b, sub);
	blobmsg_close_table(&b, tbl);

	/* ping (Mini-SmokePing) */
	tbl = blobmsg_open_table(&b, "ping");
	blobmsg_add_string(&b, "gw_ip", g.gw_ping.target[0] ? g.gw_ping.target : "");
	blobmsg_add_u8(&b, "gw_ok", g.gw_ping.ok);
	blobmsg_add_double(&b, "gw_rtt_ms", g.gw_ping.rtt_ms);
	blobmsg_add_double(&b, "gw_jitter_ms", g.gw_ping.jitter_ms);
	blobmsg_add_u32(&b, "gw_loss_pct", (uint32_t)g.gw_ping.loss_pct);
	blobmsg_add_string(&b, "wan_target", g.wan_ping.target[0] ? g.wan_ping.target : "1.1.1.1");
	blobmsg_add_u8(&b, "wan_ok", g.wan_ping.ok);
	blobmsg_add_double(&b, "wan_rtt_ms", g.wan_ping.rtt_ms);
	blobmsg_add_double(&b, "wan_jitter_ms", g.wan_ping.jitter_ms);
	blobmsg_add_u32(&b, "wan_loss_pct", (uint32_t)g.wan_ping.loss_pct);
	blobmsg_close_table(&b, tbl);

	ubus_send_reply(ctx, req, b.head);
	return 0;
}

enum {
	HIST_LIMIT,
	__HIST_MAX
};

static const struct blobmsg_policy hist_policy[__HIST_MAX] = {
	[HIST_LIMIT] = { .name = "limit", .type = BLOBMSG_TYPE_INT32 },
};

static int handle_get_history(struct ubus_context *ctx, struct ubus_object *obj,
			      struct ubus_request_data *req, const char *method,
			      struct blob_attr *msg)
{
	struct blob_attr *tb[__HIST_MAX] = {0};
	int req_lim = 120;
	int limit;
	int start;
	void *arr;

	(void)obj;
	(void)method;

	g.rpc_get_history++;
	note_rpc_activity();
	if (msg) {
		blobmsg_parse(hist_policy, __HIST_MAX, tb,
			      blobmsg_data(msg), (int)blobmsg_data_len(msg));
		if (tb[HIST_LIMIT]) {
			int v = (int)blobmsg_get_u32(tb[HIST_LIMIT]);
			if (v > 0)
				req_lim = v;
		}
	}
	if (req_lim > HIST_CAP)
		req_lim = HIST_CAP;
	limit = (req_lim < g.hist_count) ? req_lim : g.hist_count;

	blob_buf_init(&b, 0);
	blobmsg_add_u32(&b, "capacity", HIST_CAP);
	blobmsg_add_u32(&b, "interval_sec", HIST_INTERVAL_SEC);
	blobmsg_add_u32(&b, "count", (uint32_t)g.hist_count);

	arr = blobmsg_open_array(&b, "samples");
	start = g.hist_count - limit;
	for (int i = start; i < g.hist_count; i++) {
		int idx = (g.hist_head + i) % HIST_CAP;
		const struct hist_sample *s = &g.hist[idx];
		void *sub = blobmsg_open_table(&b, NULL);

		blobmsg_add_u32(&b, "ts", s->ts);
		blobmsg_add_u64(&b, "eth1", s->eth1);
		blobmsg_add_u64(&b, "w5g", s->w5g);
		blobmsg_add_u64(&b, "w24g", s->w24g);
		blobmsg_add_u32(&b, "temp", (uint32_t)(int)s->temp);
		blobmsg_add_double(&b, "cpu", s->cpu);
		blobmsg_add_u32(&b, "sta", s->sta);
		blobmsg_add_double(&b, "gw_ms", (double)s->gw_ms_x10 / 10.0);
		blobmsg_add_double(&b, "wan_ms", (double)s->wan_ms_x10 / 10.0);
		blobmsg_close_table(&b, sub);
	}
	blobmsg_close_array(&b, arr);

	ubus_send_reply(ctx, req, b.head);
	return 0;
}

static int handle_get_stats(struct ubus_context *ctx, struct ubus_object *obj,
			    struct ubus_request_data *req, const char *method,
			    struct blob_attr *msg)
{
	time_t mono = mono_sec();
	uint64_t rss_b = read_self_rss_bytes();
	void *tbl;

	(void)obj;
	(void)method;
	(void)msg;

	g.rpc_get_stats++;
	blob_buf_init(&b, 0);
	blobmsg_add_string(&b, "version", I29PROD_VERSION);
	blobmsg_add_u64(&b, "uptime_sec",
			(mono >= g.start_time) ? (uint64_t)(mono - g.start_time) : 0);
	blobmsg_add_u64(&b, "rss_kb", rss_b / 1024ULL);
	blobmsg_add_u64(&b, "fast_ticks", g.fast_ticks);
	blobmsg_add_u64(&b, "med_ticks", g.med_ticks);
	blobmsg_add_u64(&b, "slow_ticks", g.slow_ticks);
	blobmsg_add_u64(&b, "prom_writes", g.prom_writes);
	blobmsg_add_u32(&b, "prom_age_sec",
			(g.last_prom_ts && mono >= g.last_prom_ts) ?
			(uint32_t)(mono - g.last_prom_ts) : 0);
	blobmsg_add_u64(&b, "rpc_get_fast", g.rpc_get_fast);
	blobmsg_add_u64(&b, "rpc_get_history", g.rpc_get_history);
	blobmsg_add_u64(&b, "rpc_get_stats", g.rpc_get_stats);
	blobmsg_add_double(&b, "last_fast_ms", g.last_fast_ms);
	blobmsg_add_double(&b, "avg_fast_ms", round2(g.avg_fast_ms));
	blobmsg_add_double(&b, "last_med_ms", round2(g.last_med_ms));
	blobmsg_add_u32(&b, "hist_capacity", HIST_CAP);
	blobmsg_add_u32(&b, "hist_count", (uint32_t)g.hist_count);
	blobmsg_add_u32(&b, "hist_interval_sec", HIST_INTERVAL_SEC);
	blobmsg_add_u8(&b, "idle_mode", g.idle_mode);
	blobmsg_add_u32(&b, "fast_interval_ms",
			(uint32_t)(g.cur_fast_ms ? g.cur_fast_ms : FAST_TICK_MS));
	blobmsg_add_u8(&b, "nl80211_zero_fork", g.nl_ready);
	blobmsg_add_u8(&b, "gswip_direct_ioctl", g.gswip_ioctl_ok);
	blobmsg_add_u32(&b, "fast_forks",
			g.nl_ready ? 0u : (uint32_t)(g.n_radios > 0 ? g.n_radios : 2));
	blobmsg_add_string(&b, "platform", g.owrt ? "owrt" : "stock");
	tbl = blobmsg_open_table(&b, "caps");
	blobmsg_add_u8(&b, "mtlk", g.cap_mtlk);
	blobmsg_add_u8(&b, "ppa", g.cap_ppa);
	blobmsg_add_u8(&b, "gswip", g.cap_gswip);
	blobmsg_add_u8(&b, "gswip_ioctl", g.gswip_ioctl_ok);
	blobmsg_add_u8(&b, "eip97", g.cap_eip97);
	blobmsg_add_u8(&b, "nl80211", g.nl_ready);
	blobmsg_close_table(&b, tbl);

	ubus_send_reply(ctx, req, b.head);
	return 0;
}

static int handle_reset_ndr(struct ubus_context *ctx, struct ubus_object *obj,
			    struct ubus_request_data *req, const char *method,
			    struct blob_attr *msg)
{
	(void)obj;
	(void)method;
	(void)msg;

	g.ndr.arp_spoof_total = 0;
	g.ndr.rogue_dhcp_total = 0;
	g.ndr.n_dhcp_servers = 0;
	g.ndr.n_events = 0;
	g.ndr.head = 0;
	load_dhcp_allowlist();
	blob_buf_init(&b, 0);
	blobmsg_add_u8(&b, "ok", true);
	ubus_send_reply(ctx, req, b.head);
	return 0;
}

static int handle_get_health(struct ubus_context *ctx, struct ubus_object *obj,
			     struct ubus_request_data *req, const char *method,
			     struct blob_attr *msg)
{
	(void)obj;
	(void)method;
	(void)msg;

	eval_health();
	blob_buf_init(&b, 0);
	blobmsg_add_string(&b, "platform", g.owrt ? "owrt" : "stock");
	append_health_fields();
	ubus_send_reply(ctx, req, b.head);
	return 0;
}

#define TS_MAX_CATS 9
#define TS_MAX_CLIENTS 64
#define TS_TOP_CLIENTS 10
#define TS_IP_MAX 46

struct ts_cat {
	const char *name;
	uint32_t flows;
	uint64_t bytes;
};

struct ts_client {
	char ip[TS_IP_MAX];
	uint32_t flows;
	uint64_t bytes;
};

struct ts_summary {
	uint32_t flows;
	uint64_t total_bytes;
	struct ts_cat cats[TS_MAX_CATS];
	int n_cats;
	struct ts_client clients[TS_MAX_CLIENTS];
	int n_clients;
};

static const char *ts_classify_proto(const char *proto, uint16_t dport)
{
	if (strcmp(proto, "icmp") == 0 || strcmp(proto, "icmpv6") == 0)
		return "ICMP";
	if (dport == 443)
		return "HTTPS/QUIC";
	if (dport == 80 || dport == 8080)
		return "HTTP";
	if (dport == 53 || dport == 853)
		return "DNS";
	if (dport == 1883 || dport == 8883)
		return "MQTT/IoT";
	if (dport == 22)
		return "SSH";
	if (dport == 123)
		return "NTP";
	if (dport == 500 || dport == 4500 || dport == 51820)
		return "VPN";
	return "Other";
}

static void ts_parse_conntrack_line(const char *line, struct ts_summary *s)
{
	char l3[16], proto[16], src[TS_IP_MAX];
	unsigned int l3n = 0;
	unsigned long dport_ul = 0;
	const char *p;
	uint64_t bsum = 0;
	int i;

	if (sscanf(line, "%15s %u %15s", l3, &l3n, proto) != 3)
		return;
	src[0] = '\0';
	p = strstr(line, "src=");
	if (p) {
		size_t k = 0;
		p += 4;
		while (p[k] && k + 1 < sizeof(src) &&
		       ((p[k] >= '0' && p[k] <= '9') ||
			(p[k] >= 'a' && p[k] <= 'f') ||
			(p[k] >= 'A' && p[k] <= 'F') ||
			p[k] == '.' || p[k] == ':')) {
			src[k] = p[k];
			k++;
		}
		src[k] = '\0';
	}
	p = strstr(line, "dport=");
	if (p)
		dport_ul = strtoul(p + 6, NULL, 10);
	p = line;
	while ((p = strstr(p, "bytes=")) != NULL) {
		p += 6;
		bsum += (uint64_t)strtoull(p, NULL, 10);
	}

	s->flows++;
	s->total_bytes += bsum;

	const char *cat = ts_classify_proto(proto, (uint16_t)dport_ul);
	for (i = 0; i < s->n_cats; i++) {
		if (strcmp(s->cats[i].name, cat) == 0) {
			s->cats[i].flows++;
			s->cats[i].bytes += bsum;
			goto add_client;
		}
	}
	if (s->n_cats < TS_MAX_CATS) {
		s->cats[s->n_cats].name = cat;
		s->cats[s->n_cats].flows = 1;
		s->cats[s->n_cats].bytes = bsum;
		s->n_cats++;
	}

add_client:
	if (src[0] == '\0')
		return;
	for (i = 0; i < s->n_clients; i++) {
		if (strcmp(s->clients[i].ip, src) == 0) {
			s->clients[i].flows++;
			s->clients[i].bytes += bsum;
			return;
		}
	}
	if (s->n_clients < TS_MAX_CLIENTS) {
		snprintf(s->clients[s->n_clients].ip,
			 sizeof(s->clients[s->n_clients].ip), "%s", src);
		s->clients[s->n_clients].flows = 1;
		s->clients[s->n_clients].bytes = bsum;
		s->n_clients++;
	}
}

static int ts_cmp_cat_desc(const void *a, const void *b)
{
	const struct ts_cat *ca = (const struct ts_cat *)a;
	const struct ts_cat *cb = (const struct ts_cat *)b;
	if (cb->bytes > ca->bytes) return 1;
	if (cb->bytes < ca->bytes) return -1;
	return (cb->flows > ca->flows) - (cb->flows < ca->flows);
}

static int ts_cmp_cli_desc(const void *a, const void *b)
{
	const struct ts_client *ca = (const struct ts_client *)a;
	const struct ts_client *cb = (const struct ts_client *)b;
	if (cb->bytes > ca->bytes) return 1;
	if (cb->bytes < ca->bytes) return -1;
	return (cb->flows > ca->flows) - (cb->flows < ca->flows);
}

static void ts_read_file(const char *path, struct ts_summary *s)
{
	FILE *f;
	char line[512];

	memset(s, 0, sizeof(*s));
	f = fopen(path, "r");
	if (!f)
		return;
	while (fgets(line, sizeof(line), f))
		ts_parse_conntrack_line(line, s);
	fclose(f);
	if (s->n_cats > 1)
		qsort(s->cats, (size_t)s->n_cats, sizeof(s->cats[0]), ts_cmp_cat_desc);
	if (s->n_clients > 1)
		qsort(s->clients, (size_t)s->n_clients, sizeof(s->clients[0]), ts_cmp_cli_desc);
}

static int handle_get_traffic_summary(struct ubus_context *ctx,
				      struct ubus_object *obj,
				      struct ubus_request_data *req,
				      const char *method,
				      struct blob_attr *msg)
{
	struct ts_summary s;
	void *arr, *sub;
	int i, lim;
	(void)obj;
	(void)method;
	(void)msg;

	ts_read_file("/proc/net/nf_conntrack", &s);
	blob_buf_init(&b, 0);
	blobmsg_add_u8(&b, "ok", true);
	blobmsg_add_u32(&b, "flows", s.flows);
	blobmsg_add_u64(&b, "total_bytes", s.total_bytes);

	arr = blobmsg_open_array(&b, "categories");
	for (i = 0; i < s.n_cats; i++) {
		sub = blobmsg_open_table(&b, NULL);
		blobmsg_add_string(&b, "name", s.cats[i].name);
		blobmsg_add_u32(&b, "flows", s.cats[i].flows);
		blobmsg_add_u64(&b, "bytes", s.cats[i].bytes);
		blobmsg_close_table(&b, sub);
	}
	blobmsg_close_array(&b, arr);

	arr = blobmsg_open_array(&b, "clients");
	lim = s.n_clients < TS_TOP_CLIENTS ? s.n_clients : TS_TOP_CLIENTS;
	for (i = 0; i < lim; i++) {
		sub = blobmsg_open_table(&b, NULL);
		blobmsg_add_string(&b, "ip", s.clients[i].ip);
		blobmsg_add_u32(&b, "flows", s.clients[i].flows);
		blobmsg_add_u64(&b, "bytes", s.clients[i].bytes);
		blobmsg_close_table(&b, sub);
	}
	blobmsg_close_array(&b, arr);

	ubus_send_reply(ctx, req, b.head);
	return 0;
}

static const struct ubus_method i29_methods[] = {
	UBUS_METHOD_NOARG("getFast", handle_get_fast),
	UBUS_METHOD("getHistory", handle_get_history, hist_policy),
	UBUS_METHOD_NOARG("getStats", handle_get_stats),
	UBUS_METHOD_NOARG("getHealth", handle_get_health),
	UBUS_METHOD_NOARG("getTrafficSummary", handle_get_traffic_summary),
	UBUS_METHOD_NOARG("resetNdr", handle_reset_ndr),
};

static struct ubus_object_type i29_obj_type =
	UBUS_OBJECT_TYPE("i29prod", i29_methods);

static struct ubus_object i29_obj = {
	.name = "i29prod",
	.type = &i29_obj_type,
	.methods = i29_methods,
	.n_methods = ARRAY_SIZE(i29_methods),
};

/* ---------- ubus connection management ---------- */

static const char *pick_ubus_socket(void)
{
	if (access("/var/run/ubus/ubus.sock", F_OK) == 0)
		return "/var/run/ubus/ubus.sock";
	if (access("/var/run/ubus.sock", F_OK) == 0)
		return "/var/run/ubus.sock";
	return NULL;
}

static void on_reconnect_timer(struct uloop_timeout *t)
{
	const char *sock = pick_ubus_socket();

	if (!g_ctx) {
		uloop_end();
		return;
	}
	if (ubus_reconnect(g_ctx, sock) == 0) {
		ubus_add_uloop(g_ctx);
		return;
	}
	uloop_timeout_set(t, 2000);
}

static void on_connection_lost(struct ubus_context *ctx)
{
	(void)ctx;
	uloop_timeout_set(&t_reconn, 1000);
}

static void on_sigterm(int sig)
{
	(void)sig;
	uloop_end();
}

#ifndef I29PROD_UNIT_TEST
int main(int argc, char **argv)
{
	const char *sock;

	if (argc == 2 &&
	    (strcmp(argv[1], "--has-thermal-guard") == 0 ||
	     strcmp(argv[1], "--has-cfgbackup-watch") == 0))
		return 0;

	setenv("PATH", "/usr/sbin:/usr/bin:/sbin:/bin", 1);
	signal(SIGPIPE, SIG_IGN);
	signal(SIGTERM, on_sigterm);
	signal(SIGINT, on_sigterm);

	memset(&g, 0, sizeof(g));
	g.nl_sock = -1;
	g.gswip_fd[0] = -1;
	g.gswip_fd[1] = -1;
	g.start_time = mono_sec();
	g.last_rpc_ts = g.start_time;
	g.last_fast_ts = g.start_time;
	g.cur_fast_ms = FAST_TICK_MS;
	str_copy(g.green_trigger, sizeof(g.green_trigger), "none");
	str_copy(g.ov_pct, sizeof(g.ov_pct), "0%");
	str_copy(g.load_str, sizeof(g.load_str), "0 0 0");
	g.cron_clean = true;
	detect_hw_caps();
	if (g.owrt) {
		FILE *nf;

		g.th_native = true;
		str_copy(g.th_state, sizeof(g.th_state), "normal");
		th_write_state("normal");
		nf = fopen(TH_NATIVE_FLAG, "w");
		if (nf) {
			fputs("1\n", nf);
			fclose(nf);
		}
	}
	nl80211_init();

	/* Initial full collection BEFORE entering uloop / registering ubus */
	collect_medium();
	collect_slow();
	collect_fast();
	write_prom_file();

	uloop_init();
#if defined(__linux__) && !defined(I29PROD_UNIT_TEST)
	sniffers_maintain();
#endif

	for (int retry = 0; retry < 15; retry++) {
		sock = pick_ubus_socket();
		g_ctx = ubus_connect(sock);
		if (g_ctx)
			break;
		sleep(1);
	}
	if (!g_ctx) {
		fprintf(stderr, "i29prod: failed to connect to ubus\n");
		uloop_done();
		return 1;
	}

	g_ctx->connection_lost = on_connection_lost;
	ubus_add_uloop(g_ctx);
	if (ubus_add_object(g_ctx, &i29_obj) != 0) {
		fprintf(stderr, "i29prod: failed to register ubus object\n");
		for (int i = 0; i < 2; i++) {
		if (g.gswip_fd[i] >= 0) {
			close(g.gswip_fd[i]);
			g.gswip_fd[i] = -1;
		}
	}
	ubus_free(g_ctx);
		uloop_done();
		return 1;
	}

	t_fast.cb = on_fast_timer;
	t_med.cb = on_med_timer;
	t_slow.cb = on_slow_timer;
	t_reconn.cb = on_reconnect_timer;

	uloop_timeout_set(&t_fast, FAST_TICK_MS);
	uloop_timeout_set(&t_med, MED_TICK_MS);
	uloop_timeout_set(&t_slow, SLOW_TICK_MS);

	uloop_run();

	for (int i = 0; i < 2; i++) {
		if (g.gswip_fd[i] >= 0) {
			close(g.gswip_fd[i]);
			g.gswip_fd[i] = -1;
		}
	}
	if (g.th_native)
		unlink(TH_NATIVE_FLAG);
	ubus_free(g_ctx);
	blob_buf_free(&b);
	uloop_done();
	return 0;
}
#endif /* I29PROD_UNIT_TEST */
