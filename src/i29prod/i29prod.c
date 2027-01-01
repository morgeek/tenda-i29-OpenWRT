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

#define I29PROD_VERSION       "2.9.0"
#define FAST_TICK_MS          2500
#define FAST_IDLE_MS          10000
#define MED_TICK_MS           10000
#define MED_IDLE_MS           20000
#define SLOW_TICK_MS          30000
#define IDLE_AFTER_SEC        30
#define HIST_CAP              2880
#define HIST_INTERVAL_SEC     30
#define MAX_RADIOS            12	/* networks on the air: 7 on 2.4 GHz and 4 on 5 GHz (O.NETS of rpcd/i29pro) */
#define MAX_STATIONS          256	/* both bands with 127 each, the most of the Wi-Fi driver */
#define MAX_PORTS             2
#define MAX_NETDEVS           5
#define MAX_HOSTS             256
#define MAX_ALERTS            12
#define CMD_BUF_SZ            32768
#define PROM_TMP_PATH         "/tmp/i29prod.prom.tmp"
#define PROM_PATH             "/tmp/i29prod.prom"
/* Written by i29-health-guard.sh while a Wi-Fi band is down: one line, the alert text */
#define WIFI_ALERT_PATH       "/tmp/i29_wifi.alert"
/* Written by i29-health-guard.sh --led while the targets of the uplink watchdog do not answer (Linux 6.12) */
#define UPLINK_ALERT_PATH     "/tmp/i29_uplink.alert"
/* Written by i29-cfgbackup while the settings could not be put back after an installation (Linux 6.12) */
#define RESTORE_ALERT_PATH    "/tmp/i29_restore.alert"
/* Written by i29-health-guard.sh while the rescue system in the flash is damaged (Linux 6.12) */
#define RESCUE_ALERT_PATH     "/tmp/i29_rescue.alert"

struct radio_info {
	char ifname[24];		/* name shown by /pro/: that of Tenda's system, wlan0.1, wlan2.1... */
	char dev[24];			/* interface of the system */
	int phy;			/* N of phyN, -1 if unknown */
	bool has_load;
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
	uint64_t rx_dropped;
	bool has_rxd;
	int channel_load_pct;
	int channel_util_pct;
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
	double tx_mbps;
	double rx_mbps;
	char tx_bitrate[64];
	uint64_t tx_bytes;		/* the driver counts neither what a client sends nor its retries */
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
 * struct switch_port because refresh_ports() clears that one on each read. */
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
	bool has_errs;
	uint64_t rx_fcs_err;
	uint64_t rx_drops;
	uint64_t tx_drops;
};

/* The flows of the router mode that go through the flow table of the kernel. /pro/ calls it "ppa", as on Tenda's system */
struct offload_info {
	bool on;			/* fw4 gives them to the hardware */
	uint32_t hw;
	uint32_t sw;
	uint8_t hw_ratio_pct;
};

struct services_info {
	bool dropbear;
	bool uhttpd;
	bool rpcd;
	bool steerd;
	bool thermal;
	bool watchdog;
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
	bool has_rf24_temp;
	int rf24_temp_c;
	bool has_rf5_temp;
	int rf5_temp_c;
	bool has_soc_temp;
	int soc_temp_c;

	/* CPUfreq */
	uint32_t cpu_freq_khz;
	uint32_t cpu_min_khz;
	uint32_t cpu_max_khz;
	char cpu_governor[24];

	/* Medium cache (10s) */
	struct offload_info offload;
	struct switch_port ports[MAX_PORTS];
	struct port_flap port_flaps[MAX_PORTS];
	struct radio_info radios[MAX_RADIOS];
	int n_radios;

	/* Slow cache (30s) */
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
	bool chk_watchdog;
	bool chk_steerd;
	bool chk_mem_ok;
	bool chk_overlay_ok;
	bool chk_settings_kept;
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
	bool cap_eip97;
	bool nl_ready;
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
	time_t bg_child_since;	/* mono_sec() of its start */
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
 * single uloop thread: a hung command used to freeze ubus, the timers and the sniffers with popen(). On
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

/* What is read from the kernel and from OpenWrt: i29prod_owrt.inc */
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
		if (strstr(cmd, "iperf3 -s"))
			sv.iperf3 = true;
		if (strstr(cmd, "i29-thermal"))
			sv.thermal = true;
		if (strstr(cmd, "usteer") || strstr(cmd, "dawn"))
			sv.steerd = true;
		if (strncmp(cmd, "/sbin/procd", 11) == 0)	/* it starts a service again that has stopped */
			sv.watchdog = true;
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

/* ---------- What comes from the kernel and from OpenWrt ----------
 *
 * Same rules and same names as the platform layer of rpcd/i29pro: /pro/ keeps the names of
 * Tenda's system (eth1 for the LAN0 socket, wlan0.1, wlan2.1...), whatever the interfaces are called.
 * Everything is read from sysfs, procfs and nl80211; what the kernel does not count is left out
 * of the answer rather than shown as 0.
 */

#include "i29prod_owrt.inc"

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

#include "i29prod_ndr.inc"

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

	init_default_watch_if();
	g.cap_eip97 = read_file_buf("/proc/crypto", buf, sizeof(buf)) > 0 && strstr(buf, "safexcel") != NULL;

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

#include "i29prod_nl80211.inc"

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
		struct station_info *st = NULL;

		if (collect_radio_stations_nl80211(rad, arp, n_arp))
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
				st = NULL;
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
				else if (sscanf(p, "tx bytes: %llu", &ullval) == 1)
					st->tx_bytes = (uint64_t)ullval;
				else if (sscanf(p, "signal: %d", &ival) == 1) {
					st->signal = ival;
					st->has_signal = true;
				} else if (strncmp(p, "tx bitrate:", 11) == 0) {
					const char *v = skip_ws(p + 11);
					str_copy(st->tx_bitrate,
						 sizeof(st->tx_bitrate), v);
					str_trim_right(st->tx_bitrate);
					st->tx_mbps = round1(strtod(v, NULL));
				} else if (strncmp(p, "rx bitrate:", 11) == 0) {
					st->rx_mbps = round1(strtod(skip_ws(p + 11), NULL));
				} else if (sscanf(p, "connected time: %lu",
						  &uval) == 1)
					st->connected_sec = (uint32_t)uval;
			}
		}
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
 * medium and the fast tick, so
 * a drop longer than about 2.5 s (10 s when nobody watches /pro/) is seen. */
static void refresh_ports(void)
{
	static const char *const dev[MAX_PORTS] = { "lan0", "lan1" };
	static const char *const role[MAX_PORTS] = { "gswr", "gswl" };	/* the two switches of the chip */
	time_t mono_now = mono_sec(), wall_now = time(NULL);

	for (int i = 0; i < MAX_PORTS; i++) {
		struct switch_port *pt = &g.ports[i];
		char det[128];
		int ch;

		/* No answer: the port is shown without link, but that is not a reading, and must not count as a cable drop */
		memset(pt, 0, sizeof(*pt));
		str_copy(pt->role, sizeof(pt->role), role[i]);
		if (!owrt_read_port(dev[i], pt))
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

static void collect_medium(void)
{
	static char buf[CMD_BUF_SZ];
	double t0 = now_ms();
	char *line;
	char *save = NULL;
	struct radio_info cur;
	bool in_cur = false;
	int phy = -1;

	owrt_collect_offload();
	refresh_ports();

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

	owrt_map_wifi();
	owrt_collect_temp();
	for (int i = 0; i < g.n_radios; i++) {
		char cmd[96];

		snprintf(cmd, sizeof(cmd), "iw dev %s survey dump 2>/dev/null",
			 g.radios[i].dev);
		if (exec_cmd_buf(cmd, buf, sizeof(buf)) > 0)
			owrt_parse_survey(buf, &g.radios[i]);
		g.radios[i].has_rxd = owrt_net_stat(g.radios[i].dev, "rx_dropped",
						    &g.radios[i].rx_dropped);
	}
	owrt_collect_netdev();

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

static void collect_slow(void)
{
	static char buf[8192];

	collect_ping();
	load_dhcp_allowlist();

	g.ssh_rl_drops = 0;
	g.web_rl_drops = 0;
	if (exec_cmd_buf("nft list chain inet fw4 i29_ratelimit 2>/dev/null", buf, sizeof(buf)) > 0)
		owrt_parse_nft_ratelimit(buf);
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
	owrt_eval_health();
	alert_from_file(WIFI_ALERT_PATH);
	alert_from_file(RESTORE_ALERT_PATH);
	alert_from_file(RESCUE_ALERT_PATH);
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

#include "i29prod_prom.inc"

#include "i29prod_story.inc"

static void collect_fast(void)
{
	double t0 = now_ms();
	double dt;
	time_t wall_now = time(NULL);

	collect_procs();
	collect_sys_metrics();
	collect_leds_and_rollback();
	owrt_collect_netdev();
	refresh_ports();
	collect_stations();
	story_tick(wall_now, mono_sec());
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
#ifndef BG_CHILD_MAX_S
#define BG_CHILD_MAX_S 180
#endif

/* One program at a time (i29-thermal --once, i29-cfgbackup save). uloop reaps every child itself at SIGCHLD, so that an end
 * is seen here as "no such child" most of the time. One that hangs would keep the place for ever, and with it the action on
 * the radios when it is hot and the copy of the settings: it is stopped, with what it started. */
static void bg_reap(void)
{
	pid_t w;

	if (g.bg_child_pid <= 0)
		return;
	w = waitpid(g.bg_child_pid, NULL, WNOHANG);
	if (w > 0 || (w < 0 && errno == ECHILD))
		g.bg_child_pid = 0;
	else if (mono_sec() - g.bg_child_since > BG_CHILD_MAX_S)
		kill(-g.bg_child_pid, SIGKILL);	/* reaped at the next turn */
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

		setpgid(0, 0);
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
	g.bg_child_since = mono_sec();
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

	if (access(CFG_BIN_PATH, X_OK) != 0)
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

#include "i29prod_rpc.inc"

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
	g.start_time = mono_sec();
	g.last_rpc_ts = g.start_time;
	g.last_fast_ts = g.start_time;
	g.cur_fast_ms = FAST_TICK_MS;
	str_copy(g.green_trigger, sizeof(g.green_trigger), "none");
	str_copy(g.ov_pct, sizeof(g.ov_pct), "0%");
	str_copy(g.load_str, sizeof(g.load_str), "0 0 0");
	detect_hw_caps();
	{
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

	if (g.th_native)
		unlink(TH_NATIVE_FLAG);
	ubus_free(g_ctx);
	blob_buf_free(&b);
	uloop_done();
	return 0;
}
#endif /* I29PROD_UNIT_TEST */
