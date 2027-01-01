// SPDX-License-Identifier: GPL-2.0
/*
 * A WAV600 without hardware: runs the real cfg80211, station, VAP, message, DMA and
 * recovery code of wave600_wifi against a fake firmware. Test only, never shipped.
 *
 * The fake firmware keeps the state the real one keeps (VAPs, stations, radio) and
 * refuses what the vendor driver never does: adding a VAP twice or during a scan, tuning a
 * radio away from its beacons, switching a radio off under a running VAP... Each refusal is
 * counted in debugfs wave600_mock/errors.
 *
 * debugfs wave600_mock/:
 *   log      every firmware request and transmitted frame since the last read
 *   errors   rule violations
 *   cmd      rx  <radio> <vap> <sid> <hex frame>   data frame, receive ring
 *            rxm <radio> <vap> <hex frame>         802.11 management frame
 *            rxe <radio> <vap> <hex frame>         EAPOL frame
 *            dc  <port> <sub-interface> <hex frame>  data frame through the switch
 *            prefetch                              frames the switch has not read yet, see dc_prefetch()
 *            port                                  state of the switch port and its DMA1-TX channel
 *            radar <radio>                         a radar on the channel of this radio, see fw_radar()
 *            mix <radio> <sid>                     a Wi-Fi 6 client with several kinds of traffic to send, see cmd_mix()
 *            crash                                 firmware crash and recovery
 *            hold <radio> <station> <ms>           the data path has found this client, and works with it for so long
 *            level <sid> <a> <b> <c> <d>           what the four antennas measure from now on in the frames of this client, dBm
 *            hang                                  the firmware answers nothing any more, and says nothing
 *            late <busy>                           a request is answered after its time limit, see cmd_late()
 *            load <n>                              n frames wait in the switch for the chip, which takes as many as it may
 *            sent <n>                              the chip gives n of its frames back, not in the order they came
 *            others <n>                            the rest of the machine has n frames of the switch
 *            found 0                               the switch has those again that nobody gave back, as after a start of the i29
 *   answer_ms  time the firmware takes to answer a request (0: at once)
 *   stats_ms   the same for its statistics only (0: answer_ms)
 *   boot_ms    time it takes to start again after a crash
 *   waiting    1 (2.4 GHz) or 2 (5 GHz) while a request that is not the recovery's waits for its answer (read only)
 *   fail_wmm   refuse the next n SET_WMM_PARAMETERS
 *   fail_boot  the next n restarts of the firmware fail
 *   lose_stats the firmware keeps the next n requests for its statistics, without an answer
 *   refuse_chan, lose_chan  the n-th SET_CHAN from now on is refused, or kept without an answer (1: the next one)
 *   lose_power  the same for a SET_TPC_CONFIG that is kept without an answer
 *   lose_poll  the firmware keeps the next n questions about a silent client, without an answer
 *   late_radar  the same for a radar on the channel that this SET_CHAN leaves, heard just before its answer
 *   refuse_csa      1: a change of channel that is announced is refused
 *   refuse_reports  so many ENABLE_RADAR_INDICATION are answered with an error
 *   crash_at  the firmware crashes at the n-th request from now on that is not the recovery's (1: the next one)
 *   mute_beacon  so many times the firmware does not say that it has taken a new beacon
 *   fw_stats, fw_drops   what the sysfs files of these names give on the i29 (gen6b only)
 *   frames_free, frames_chip, frames_ring, frames_lost   of the switch: free, in the chip, in its ring, and those nobody gives back
 *   frames_told  what the chip has been told that it may hold
 *   stops      so many times the firmware has stopped because the driver asked
 *   arrivals   1: while the chip is stopped, frames for it go on arriving in the switch
 *   pd_late    so many frames are back in the switch when the chip stops, and their descriptors not yet in its free list
 *   pd_early   so many frames have left while the port is open, with descriptors in the free list, and the switch waits for them: they
 *              come when the port has been closed for a moment, and never from a chip that has stopped (T257)
 *   pd_after   ms after which these come all the same from a chip that has stopped (0: never)
 *   pd_bad     what its memory says when it stops is wrong: 1 a frame twice, 2 a free list without end, 3 not a frame of the switch,
 *              4 the port has counted a frame that is nowhere, 5 the last place of the ring names a frame that is free
 */
#include <linux/crc32.h>
#include <linux/debugfs.h>
#include <linux/delay.h>
#include <linux/etherdevice.h>
#include <linux/grx500-dcdp.h>
#include <linux/hex.h>
#include <linux/init.h>
#include <linux/jhash.h>
#include <linux/module.h>
#include <linux/platform_device.h>
#include <linux/seq_file.h>
#include <linux/uaccess.h>
#include <linux/unaligned.h>
#include <linux/vmalloc.h>
#include "wave600.h"
#include "wave600_regs.h"
#include "wave600_dma.h"
#include "wave600_fw.h"
#include "wave600_recovery.h"
#include "wave600_sta.h"
#include "wave600_umi.h"

static bool gen6b = true;
module_param(gen6b, bool, 0444);
MODULE_PARM_DESC(gen6b, "i29 firmware interface (default) or AX50");
static bool dc;
module_param(dc, bool, 0444);
MODULE_PARM_DESC(dc, "data through the switch (DirectConnect) instead of the host rings");
static int fail_probe;
module_param(fail_probe, int, 0444);
MODULE_PARM_DESC(fail_probe, "the driver fails to load: 1 = just after a crash of the firmware, 2 = while its recovery waits for the next try");
static int fail_map;
module_param(fail_map, int, 0444);
MODULE_PARM_DESC(fail_map, "the n-th buffer cannot be given to the chip, and the driver fails to load");

/*
 * Up to the end of the shared RAM: the driver also writes the interrupt registers (0x238044, 0x2380bc, 0x270050). Past the
 * end of a smaller area they fall into the memory of another program, and KASAN does not see it.
 */
#define BAR_SIZE	0x400000
#define RING_REGS	0x1000	/* see mock_chi() */
#define RD_POOL		0x10000
#define PD_POOL		0x100000	/* see pd_start() */
#define CONTROL		0x20000		/* in the shared memory: a word for each processor, see fw_look() */
#define PD_FIRST	0x40		/* the first descriptor is not at the start of the pool: so nobody forgets to look */
#define PD_SIZE		32
#define PD_NEXT		8
#define PD_PAYLOAD	24
#define PD_NONE		0xffffff
#define PD_MOST		20480
/*
 * Station numbers. 2.4 GHz has 0 to 126 and 5 GHz 128 to 254: the firmware has one table for both, and 127 belongs to its log
 * (i29's firmware 6.1.1.72, upper processor, read on 2026-12-25)
 */
#define MOCK_SIDS	256
#define MOCK_SIDS_RADIO	128
#define MOCK_SLOTS	2	/* requests that the firmware holds at once: boot log of the i29, "CHI MAN: Req=... (2 elements" */

static struct wave600_dev *mdev;
static struct platform_device *mpdev;
static struct dentry *mdir;
static DEFINE_MUTEX(mock_lock);
static DEFINE_SPINLOCK(mlog_lock);
static char *mlog;
static size_t mlog_len, mlog_shown;
#define MLOG_SIZE	(1 << 20)
static unsigned int merrors;
static u32 answer_ms, stats_ms, boot_ms, fail_wmm, fail_boot, lose_stats, refuse_chan, refuse_csa, lose_chan, lose_power, lose_poll, late_radar, refuse_reports, refuse_sta, mute_beacon, crash_at;
static u32 sids_out[2];	/* station numbers given and not taken back, for each radio */
static u32 waiting;		/* a request of cfg80211 waits for its answer: 1 + its radio */
static bool fw_dead;		/* between a crash and the end of the restart */
static bool fw_runs = true;	/* it reads and writes the memory of the driver by itself, until it is held in reset */
static bool rings_old;		/* from a reset until the driver gives its rings again: the firmware does not know them */
static u32 fw_resets;		/* how often it was held in reset */

/*
 * State of a VAP in the i29's firmware 6.1.1.72 (upper processor, read on 2026-12-22). A request in the wrong state is
 * APP_FATAL on core 2, file 2, group 9, with the line given in fw_vap_state().
 */
enum fw_vap_state { VAP_NONE = 0, VAP_ADDED = 3, VAP_BSS_SET = 6, VAP_ACTIVE = 9, VAP_STOPPED = 12 };

static struct {
	bool on, preactivated, tuned, beam;
	u8 chan;
	/* The channel process, see fw_channel() */
	bool open;		/* the last message was a scan: no VAP may come or go */
	bool radar;		/* listens for radars, and has reported none since the last message */
	bool reports;		/* has been asked to tell the driver of them. The firmware starts without */
	u8 primary, on_air;	/* primary channel: of the radio, of the beacons */
	unsigned long since;	/* the last message */
	u8 region;		/* the firmware starts with the radar patterns of region 0, FCC */
	bool limits;		/* since the last message: power limits given, and channel of the points of each antenna and width */
	u8 points[4][4];
	struct {
		bool added, beacon, bss;
		enum fw_vap_state state;
		u8 bssid[ETH_ALEN];
		u8 gtk[4];	/* place in gtk_seen + 1 of the group key of each index */
		u8 tids;	/* most kinds of traffic (TIDs) in one frame that the beacon allows. 0: not a Wi-Fi 6 beacon */
		u32 caps;	/* checksum of what the beacon announces */
		u8 modes;	/* Wi-Fi 4 (1), 5 (2) and 6 (4), in the beacon */
		bool cck;	/* its rates have one of 802.11b */
		bool apsd;	/* it says that a sleeping client may fetch its frames (U-APSD) */
		bool client;	/* operation mode VSTA: it joins another access point, its only station */
		u16 interval;	/* what SET_BEACON_INTERVAL says of that one */
		/* The beacon that it sends, read again for each one, and the one that takes its place: see fw_beacon_time() */
		struct mock_beacon { const u8 *at; u32 len, sum; } bcn, bcn_new;
	} vap[16];
	struct {
		bool used, added;
		bool active;	/* has sent something since the last question about it (POLL_CLIENT), if only an empty frame */
		bool open;	/* its 802.1X port: see fw_client_frame() */
		bool wds;	/* data with four addresses */
		u8 vap;
		u8 mac[ETH_ALEN];
	} sta[MOCK_SIDS];
} fw[2];
static u32 rx_ptr, mrx_ptr, rx_bd, mrx_bd, tx_ptr, mtx_ptr, tx_done, mtx_done;

/*
 * The management frames that the chip has read and not given back. The knob "hold": 1, it keeps those for a station that it knows, as
 * for one that sleeps, while the others leave; 2, all of them; 3, it never counts any. Each comes back in the next free place of the
 * ring, with its own number, and must still be what it was: the chip reads the buffer when it sends the frame. A ring whose places are
 * all taken looks empty, here too.
 */
static struct {
	struct wave600_host_dsc hd;
	u32 sum;
} held[WAVE600_DMA_MGMT_RING_SIZE];
static u32 hold, held_n, mtx_out;
static u32 eapol_out[2];	/* for each radio, a bit for each VAP: a login frame has not left yet */

/*
 * Every group key given since the module was loaded, with the first frame counter that is still free. A crash does not empty it:
 * the counter must not come back with the same key. MOCK_GTK_ROOM is a day of group frames, 10,000 every second.
 */
#define MOCK_GTK_ROOM	(1ULL << 30)
static struct {
	u8 tk[WAVE600_UMI_RSN_TK_LEN];
	u64 free;
} gtk_seen[128];
static int gtk_count;

static void fw_collect(void);
static void fw_crash(void);
static void pd_start(u32 told);
static void pd_reset(void);

static __printf(1, 2) void ml(const char *fmt, ...)
{
	unsigned long flags;
	va_list ap;

	spin_lock_irqsave(&mlog_lock, flags);	/* also used by the transmit path */
	va_start(ap, fmt);
	mlog_len += vscnprintf(mlog + mlog_len, MLOG_SIZE - mlog_len, fmt, ap);
	va_end(ap);
	spin_unlock_irqrestore(&mlog_lock, flags);
}

/* One transmitted frame, up to 512 bytes of it */
static void ml_frame(const char *how, int radio, u32 vap, const char *to, u32 sid, const u8 *d, u32 len)
{
	char hex[1025];

	*bin2hex(hex, d, min(len, 512U)) = '\0';
	ml("%s %d.%u %s%u len=%u %s\n", how, radio, vap, to, sid, len, hex);
}

#define violation(fmt, ...) do {					\
	merrors++;							\
	ml("VIOLATION " fmt "\n", ##__VA_ARGS__);			\
	pr_err("wave600_mock: VIOLATION " fmt "\n", ##__VA_ARGS__);	\
} while (0)

/* ------------------------------------------------------------------ */
/* Fake firmware: management requests                                  */
/* ------------------------------------------------------------------ */

static bool fw_beaconing(int r)
{
	int v;

	for (v = 0; v < 16; v++)
		if (fw[r].vap[v].bss && !fw[r].vap[v].client)
			return true;
	return false;
}

/* A client network has a channel to keep too, that of its access point, and no beacon */
static bool fw_on_air(int r)
{
	int v;

	for (v = 0; v < 16; v++)
		if (fw[r].vap[v].bss)
			return true;
	return false;
}

static bool fw_any_vap(int r)
{
	int v;

	for (v = 0; v < 16; v++)
		if (fw[r].vap[v].added)
			return true;
	return false;
}

static void fw_vap_state(int r, u32 vap, u16 id)
{
	enum fw_vap_state *s = &fw[r].vap[vap].state;
	int line = 0;

	switch (id) {
	case WAVE600_UM_BSS_SET_BSS_REQ:
		if (*s != VAP_ADDED && *s != VAP_ACTIVE)
			line = 732;
		if (*s != VAP_ACTIVE)
			*s = VAP_BSS_SET;
		break;
	case WAVE600_UM_MAN_SET_WMM_PARAMETERS_REQ:
		if (*s != VAP_BSS_SET && *s != VAP_ACTIVE)
			line = 880;
		*s = VAP_ACTIVE;
		break;
	case WAVE600_UM_MAN_STOP_VAP_TRAFFIC_REQ:
		if (*s != VAP_ACTIVE)
			line = 1138;
		*s = VAP_STOPPED;
		break;
	}
	if (line)
		violation("message %04x for VAP %d.%u in the wrong state: firmware assert %d/2/9", id, r, vap, line);
}

/*
 * A VAP has one counter for its group frames. Firmware 6.1.1.72 (upper processor, read on 2026-12-23) loads it from each SET_KEY,
 * with zero in bytes 2 and 3, and goes on with the key in use until SET_DEFAULT_KEY_INDEX: every key of the VAP may be used from there.
 */
static u64 fw_group_key(int r, u32 vap, const struct wave600_umi_set_key *k)
{
	const u8 *seq = k->tx_seq_num;
	u64 pn = seq[0] | seq[1] << 8 | (u64)seq[4] << 32 | (u64)seq[5] << 40;
	u8 *slot = fw[r].vap[vap].gtk;
	int i;

	for (i = 0; i < gtk_count && memcmp(gtk_seen[i].tk, k->tk, sizeof(k->tk)); i++)
		;
	if (i == ARRAY_SIZE(gtk_seen)) {
		violation("the fake firmware has no room for more group keys");
		return pn;
	}
	if (i == gtk_count) {
		memcpy(gtk_seen[i].tk, k->tk, sizeof(k->tk));
		gtk_seen[i].free = 0;
		gtk_count++;
	}
	slot[le16_to_cpu(k->key_index) & 3] = i + 1;

	for (i = 0; i < 4; i++)
		if (slot[i] && pn < gtk_seen[slot[i] - 1].free)
			violation("group key %4phN of VAP %d.%u: counter %llx again", gtk_seen[slot[i] - 1].tk, r, vap, pn);
	for (i = 0; i < 4; i++)
		if (slot[i])
			gtk_seen[slot[i] - 1].free = pn + MOCK_GTK_ROOM;
	return pn;
}

/*
 * Statistics of the i29's firmware 6.1.1.72 (upper processor, read on 2026-12-22). APP_FATAL on core 2, file 5, group 22: buffer
 * too small (line 1202), a request while another one waits (1203) or is served (1204). The rule "a network on the air" is the
 * vendor driver's. Offsets of StatisticsDb_t_wave600b, written here once more on purpose: a wrong one in the driver reads 0xa5.
 */
#define MOCK_STATS_SIZE	114536
static atomic_t stats_pending;	/* requests that the firmware holds */
static u32 stats_seq;		/* answers since the firmware started: every counter grows with it */
/*
 * What the chip notes of the last frame of each station number (stationPhyRxStatusDb_t). It stays when the number goes to another
 * client: whether the real firmware clears it is not known.
 */
static struct { s8 level[4]; u32 frames; } fw_rec[MOCK_SIDS];
static s8 fw_level[MOCK_SIDS][4];

static bool fw_is_stats(u16 id) { return gen6b && id == WAVE600_UM_MAN_GET_STATISTICS_TABLE_REQ; }

/*
 * The channel process of a radio, in its lower processor (i29's firmware 6.1.1.72, read on 2026-12-24). A SET_CHAN of type SCAN
 * leaves it open until one of type NORMAL. Meanwhile, or while a SET_CHAN waits for its answer, a VAP that comes or goes is
 * APP_FATAL of file 0, group 10; so is a second SET_CHAN before the answer to the first. The upper processor looks at every
 * field first: with a wrong one it answers 1 in byte 10 and 2 in byte 35, and nothing changes.
 * The rest is the order of the vendor driver (core_config.c, core_cfg_set_chan(); scan_support.c).
 */
static atomic_t chan_pending[2], ant_pending[2];	/* requests that the firmware holds */
static u32 chan_ms[2];	/* the countdown of an announced change of channel: its answer comes once the radio has moved */

static bool fw_moves_vap(u16 id) { return id == WAVE600_UM_MAN_ADD_VAP_REQ || id == WAVE600_UM_MAN_REMOVE_VAP_REQ; }

static void fw_arrived(int r, u16 id, int pending)
{
	mutex_lock(&mock_lock);
	if (fw_moves_vap(id) && (fw[r].open || pending))
		violation("a VAP of radio %d %s while the channel process is %s: firmware assert %d/0/10", r,
			  id == WAVE600_UM_MAN_ADD_VAP_REQ ? "comes" : "goes", pending ? "at work" : "open",
			  id == WAVE600_UM_MAN_ADD_VAP_REQ ? 2072 : 2118);
	if (id == WAVE600_UM_SET_CHAN_REQ && pending > 1)
		violation("a second SET_CHAN for radio %d before the answer to the first: firmware assert 825/0/10", r);
	if (id == WAVE600_MC_MAN_SET_ANTENNAS_REQ && (pending > 1 || !fw_any_vap(r)))
		violation("SET_ANTENNAS for radio %d, %d at once: firmware assert %d/0/11", r, pending, pending > 1 ? 106 : 107);
	mutex_unlock(&mock_lock);
}

static bool fw_channel_valid(const u8 *p)
{
	static const u8 codes[] = { 0, 0x10, 0x20, 0x30, 0x31, 0x32, 0x33, 0x34, 0x40, 0x41, 0x42, 0x44, 0x45, 0x46, 0x47, 0x50, 0x51 };
	u16 ms = get_unaligned_le16(p + 4);

	return p[0] && p[0] <= 165 && !p[1] && p[2] < 5 && p[3] < 8 && ms <= 3000 && (ms || p[6] != W600_SWITCH_TYPE_CSA) && p[6] < 7 &&
	       p[7] < 2 && p[8] < 2 && p[9] < 2 && p[11] < 2 && p[14] < 2 && p[32] < 0x40 && p[33] < 4 && memchr(codes, p[34], sizeof(codes));
}

/* Calibration points for this channel on each antenna of the radio. mock_cal() has 20 MHz only on 2.4 GHz */
static bool fw_points_ok(int r, u8 low, u8 width, u8 primary)
{
	int a;

	for (a = r; a < 4; a += 2)
		if (fw[r].points[a][0] != primary || (r && fw[r].points[a][width & 3] != low + (2 << width) - 2))
			return false;
	return true;
}

/*
 * A radar. After a SET_CHAN that asks for it, the firmware says so once ("until next SET_CHANNEL message", vendor core.c).
 * That of the i29 only if ENABLE_RADAR_INDICATION has come since its start (read on 2026-12-24).
 */
static void fw_radar(int r)
{
	bool told = fw[r].radar && (fw[r].reports || !gen6b);

	ml("RADAR %d %s\n", r, told ? "reported" : fw[r].radar ? "heard, and not reported" : "not heard");
	if (told) {
		local_bh_disable();	/* the driver hears of it in its tasklet */
		wave600_cfg80211_radar(&mdev->radios[r]);
		local_bh_enable();
	}
	fw[r].radar = false;
}

static void fw_channel(int r, const u8 *p, u8 *cfm)
{
	u8 low = p[0], width = p[2], type = p[6], primary = low + 4 * p[3];
	bool valid = fw_channel_valid(p), radar_chan = false;
	int i;

	ml("SET_CHAN %d low=%u width=%u type=%u ch=%u ms=%u radar=%u bg=%u silent=%u code=%02x\n", r, low, width, type, primary,
	   get_unaligned_le16(p + 4), p[11], p[9], p[7], p[34]);
	if (!valid)
		violation("SET_CHAN for radio %d with a field that the firmware refuses: %36ph", r, p);
	if (late_radar && !--late_radar)
		fw_radar(r);
	if (!valid || (refuse_chan && !--refuse_chan) || (refuse_csa && type == W600_SWITCH_TYPE_CSA)) {
		ml("SET_CHAN %d refused\n", r);
		cfm[10] = 1;
		if (gen6b)
			cfm[35] = 2;
		return;
	}

	if (!fw[r].on)
		violation("SET_CHAN on radio %d, which is off", r);
	if (!fw_any_vap(r))
		violation("SET_CHAN on radio %d without a VAP: firmware assert 620/0/10", r);
	if (type > W600_SWITCH_TYPE_CSA)
		violation("SET_CHAN of type %u: firmware assert 710/0/10", type);
	if (type == W600_SWITCH_TYPE_CSA && !fw_beaconing(r))
		violation("radio %d announces a change of channel, and no network is on the air", r);
	if (p[8] || (p[7] && type != W600_SWITCH_TYPE_CSA))
		violation("SET_CHAN of type %u stops the traffic: before %u, after %u", type, p[7], p[8]);
	if (type == W600_SWITCH_TYPE_NORMAL && fw_beaconing(r) && primary != fw[r].on_air)
		violation("radio %d tuned to channel %u under APs whose beacons say %u", r, primary, fw[r].on_air);
	for (i = 0; i < 1 << width; i++)
		radar_chan |= low + 4 * i >= 52 && low + 4 * i <= 144;
	if (p[11] ? !radar_chan : radar_chan && type != W600_SWITCH_TYPE_SCAN)
		violation("radio %d, channel %u: listens for radars %u, radar channel %u", r, primary, p[11], radar_chan);
	if (gen6b && p[11] && !fw[r].reports)
		violation("radio %d, channel %u: listens for radars, and has not been asked to report them", r, primary);
	if ((gen6b || type != W600_SWITCH_TYPE_CSA) && (!fw[r].limits || !fw_points_ok(r, low, width, primary)))
		violation("SET_CHAN %u on radio %d without the power limits (%d) and the calibration (%u) of this channel", primary, r,
			  fw[r].limits, fw[r].points[r][0]);
	if (gen6b && type == W600_SWITCH_TYPE_SCAN && fw_on_air(r) && !p[9])
		violation("radio %d leaves its APs for a scan without saying so (bg_scan)", r);
	if (type == W600_SWITCH_TYPE_SCAN && fw_on_air(r)) {
		if (fw[r].open)
			violation("radio %d goes from channel %u to channel %u without a stay with its APs", r, fw[r].primary, primary);
		ml("AWAY %d after %u ms\n", r, jiffies_to_msecs(jiffies - fw[r].since));
	}
	/* The firmware knows "Europe or not" only */
	if (gen6b && (fw[r].region == 1) != (p[34] >> 4 == 3))
		violation("radio %d looks for the radars of region %u, its SET_CHAN has code %02x", r, fw[r].region, p[34]);

	fw[r].limits = false;
	memset(fw[r].points, 0, sizeof(fw[r].points));
	fw[r].tuned = true;
	fw[r].chan = low;
	fw[r].primary = primary;
	fw[r].open = type == W600_SWITCH_TYPE_SCAN;
	fw[r].since = jiffies;
	fw[r].radar = p[11];
	if (type == W600_SWITCH_TYPE_CSA)
		fw[r].on_air = primary;
}

static void fw_stats_asked(int pending)
{
	mutex_lock(&mock_lock);
	ml("STATS\n");
	if (pending > 1)
		violation("%d requests for the statistics at once: firmware assert 1203/5/22", pending);
	if (!fw_on_air(0) && !fw_on_air(1))
		violation("statistics asked without a network on the air");
	mutex_unlock(&mock_lock);
}

static void fw_statistics(const u8 *p, size_t len)
{
	/* dBm of four antennas; 0 and 0x80: none */
	static const u8 noise[2][4] = { { (u8)-97, (u8)-93, 0, 0x80 }, { 0x80, 0x80, (u8)-90, (u8)-101 } };
	u8 *db = phys_to_virt(get_unaligned_le32(p));
	int r, i, k;

	if (len != 12 || get_unaligned_le32(p + 4) < MOCK_STATS_SIZE) {
		violation("statistics: request of %zu bytes, buffer of %u: firmware assert 1202/5/22", len, get_unaligned_le32(p + 4));
		return;
	}
	if (!fw_on_air(0) && !fw_on_air(1))
		violation("the last network left the air before the answer with the statistics");
	stats_seq++;
	memset(db, 0xa5, MOCK_STATS_SIZE);
	for (r = 0; r < 2; r++) {
		u8 *dev = db + 99016 + r * 28;

		memcpy(dev, noise[r], 4);
		dev[16] = 40 + r;		/* load, % */
		dev[17] = 55 + r;		/* utilization, % */
		dev[18] = (u8)-60;		/* not the noise */
		for (i = 0; i < 6; i++)
			put_unaligned_le64((1ULL << 32) + stats_seq * 10 + i, db + 114432 + r * 48 + i * 8);
		db[114530 + r] = fw[r].chan;
		put_unaligned_le32(stats_seq * 1000 + r, db + 98952 + r * 4);	/* frames taken from the host */
		for (i = r * MOCK_SIDS_RADIO; i < (r + 1) * MOCK_SIDS_RADIO; i++) {
			memcpy(db + 99072 + i * 60, fw_rec[i].level, 4);
			put_unaligned_le32(fw_rec[i].frames * 1000, db + 99072 + i * 60 + 12);	/* when it came */
			if (!fw[r].sta[i].added)
				continue;
			put_unaligned_le32(stats_seq * 2, db + 31144 + i * 20);		/* MPDUs retried */
			put_unaligned_le32(stats_seq * 100, db + 31144 + i * 20 + 4);	/* MPDUs */
			put_unaligned_le32(stats_seq * 1500, db + 31144 + i * 20 + 8);	/* bytes */
			put_unaligned_le32(stats_seq * 3, db + 31144 + i * 20 + 12);	/* retries */
			db[51480 + i] = 1;		/* 40 MHz: second column of the next five */
			db[44056 + i * 4 + 1] = 4;	/* HE */
			db[46104 + i * 4 + 1] = 38;	/* power, half dBm */
			db[50200 + i * 4 + 1] = 2;	/* guard interval 0.8 us */
			db[52760 + i * 4 + 1] = 2;	/* streams */
			db[54808 + i * 4 + 1] = 9;	/* MCS */
			put_unaligned_le32(stats_seq * 11, db + 57128 + i * 4);		/* PPDUs */
			put_unaligned_le32(stats_seq * 13, db + 58152 + i * 4);		/* airtime */
			put_unaligned_le32(stats_seq * 17, db + 59240 + i * 4);		/* MPDUs in PPDUs */
			put_unaligned_le32(7, db + 63336 + i * 4);			/* error rate */
			put_unaligned_le32(stats_seq * 19, db + 81392 + i * 4);		/* sent */
			put_unaligned_le32(stats_seq * 28, db + 82416 + i * 4);		/* 5 retry-exhausted + 23 too_old */
			put_unaligned_le32(stats_seq * 23, db + 18560 + i * 8 + 4);	/* too old */
			for (k = 0; k < 9; k++)						/* dropped, by reason */
				put_unaligned_le32(stats_seq * (29 + k), db + 86512 + k * 1024 + i * 4);
		}
	}
}

/*
 * What Intel's driver announces for this chip with two streams, on 2.4 and on 5 GHz (GPL release ugw_8.4.2, mac80211.c; the module
 * in the i29's own system holds the same). A client may send whatever is announced to it. What Intel leaves out, the chip or its
 * firmware may not take: every bit of ours has to be one of theirs.
 */
static const struct {
	u8 ht[2], vht[4], he[17];
} intel[2] = {
	{ { 0xef, 0x18 }, { 0xf6, 0x38, 0xa9, 0x13 }, { 0x05, 0x00, 0x80, 0x12, 0x40, 0x10, 0x22, 0x30, 0x02, 0x80, 0x6f, 0x49, 0x84, 0x0c } },
	{ { 0xef, 0x18 }, { 0xf6, 0x38, 0xa9, 0x13 }, { 0x05, 0x00, 0x80, 0x12, 0x40, 0x18, 0x0c, 0x30, 0x02, 0x80, 0x6f, 0x49, 0x84, 0x0c } },
};

static void fw_announced(int r, const char *who, const char *what, const u8 *ours, const u8 *theirs, int len)
{
	int i = 0;

	while (gen6b && i < len && !(ours[i] & ~theirs[i]))
		i++;
	if (gen6b && i < len)
		violation("%s of radio %d announces %s %*phN, Intel's driver only %*phN", who, r, what, len, ours, len, theirs);
}

/* The driver to cfg80211: hostapd and OpenWrt's scripts make the beacons with it */
static void fw_band_caps(int r, const struct ieee80211_supported_band *band)
{
	const struct ieee80211_sta_he_cap *he = ieee80211_get_he_iftype_cap(band, NL80211_IFTYPE_AP);
	__le16 ht = cpu_to_le16(band->ht_cap.cap);
	__le32 vht = cpu_to_le32(band->vht_cap.cap);

	fw_announced(r, "driver", "HT", (u8 *)&ht, intel[r].ht, 2);
	fw_announced(r, "driver", "VHT", (u8 *)&vht, intel[r].vht, 4);
	if (he)
		fw_announced(r, "driver", "HE", (const u8 *)&he->he_cap_elem, intel[r].he, 17);
}

/* A list of rates with its length in front, or an element: one of 802.11b in it? */
static bool fw_cck_in(const u8 *rates, int len)
{
	while (len-- > 0)
		if (memchr("\x02\x04\x0b\x16", rates[len] & 0x7f, 4))
			return true;
	return false;
}

static bool fw_cck(const u8 *ie)
{
	return ie && fw_cck_in(ie + 2, ie[1]);
}

/*
 * SET_BSS says to the firmware what the beacon says to the clients: Intel's driver reads it there (beacon_manager.c). Bytes of the
 * message of the AX50, before wave600_gen6b.c: rates 7, how many 39, Wi-Fi 4 40, Wi-Fi 5 50, Wi-Fi 6 58, flags 67
 */
static void fw_bss_modes(int r, u32 vap, const u8 *p)
{
	int len = min_t(int, p[39], 32);

	ml("MODES %d.%u flags=%x rates=%*phN mcs=%*phN %*phN %*phN\n", r, vap, p[67], len, p + 7, 2, p + 40, 8, p + 50, 8, p + 58);
	if (fw[r].vap[vap].client)	/* the beacon is that of another, which the firmware has not seen */
		goto agree;
	if ((p[67] & 7) != fw[r].vap[vap].modes)
		violation("SET_BSS %d.%u with the modes %x, its beacon has %x", r, vap, p[67] & 7, fw[r].vap[vap].modes);
	if (fw_cck_in(p + 7, len) != fw[r].vap[vap].cck)
		violation("SET_BSS %d.%u: 802.11b %d, in its beacon %d", r, vap, fw_cck_in(p + 7, len), fw[r].vap[vap].cck);
agree:
	if (!(p[67] & 1) != !(p[40] | p[41]) || !(p[67] & 4) != (p[58] == 0xff))
		violation("SET_BSS %d.%u: flags %x and modulations do not agree", r, vap, p[67]);
}

/* A beacon. Its elements go to the log when they change */
static void fw_beacon_caps(int r, u32 vap, const struct wave600_umi_beacon_set *b, const u8 *bcn)
{
	u32 len = le16_to_cpu(b->part1_len) + le16_to_cpu(b->part2_len) + le16_to_cpu(b->part3_len) + le16_to_cpu(b->part4_len) +
		  le16_to_cpu(b->part5_len);
	const u8 *ht = cfg80211_find_ie(WLAN_EID_HT_CAPABILITY, bcn + 36, len - 36);
	const u8 *vht = cfg80211_find_ie(WLAN_EID_VHT_CAPABILITY, bcn + 36, len - 36);
	const u8 *he = cfg80211_find_ext_ie(WLAN_EID_EXT_HE_CAPABILITY, bcn + 36, len - 36);
	const u8 *wmm = cfg80211_find_vendor_ie(WLAN_OUI_MICROSOFT, WLAN_OUI_TYPE_MICROSOFT_WMM, bcn + 36, len - 36);
	bool apsd = wmm && wmm[1] > 6 && wmm[8] & IEEE80211_WMM_IE_AP_QOSINFO_UAPSD;
	u32 caps = 0;

	if (apsd != fw[r].vap[vap].apsd)
		ml("APSD %d.%u %d\n", r, vap, apsd);
	fw[r].vap[vap].apsd = apsd;
	fw[r].vap[vap].modes = (ht ? 1 : 0) | (vht ? 2 : 0) | (he ? 4 : 0);
	fw[r].vap[vap].cck = fw_cck(cfg80211_find_ie(WLAN_EID_SUPP_RATES, bcn + 36, len - 36)) ||
			     fw_cck(cfg80211_find_ie(WLAN_EID_EXT_SUPP_RATES, bcn + 36, len - 36));
	fw[r].vap[vap].tids = he ? 1 + FIELD_GET(IEEE80211_HE_MAC_CAP1_MULTI_TID_AGG_RX_QOS_MASK, he[4]) : 0;
	if (ht)
		caps = jhash(ht, 2 + ht[1], caps);
	if (vht)
		caps = jhash(vht, 2 + vht[1], caps);
	if (he)
		caps = jhash(he, 2 + he[1], caps);
	if (caps == fw[r].vap[vap].caps)
		return;
	fw[r].vap[vap].caps = caps;
	ml("CAPS %d.%u ht=%*phN vht=%*phN he=%*phN\n", r, vap, ht ? ht[1] : 0, ht + 2, vht ? vht[1] : 0, vht + 2, he ? he[1] - 1 : 0, he + 3);
	if (ht)
		fw_announced(r, "beacon", "HT", ht + 2, intel[r].ht, 2);
	if (vht)
		fw_announced(r, "beacon", "VHT", vht + 2, intel[r].vht, 4);
	if (he)
		fw_announced(r, "beacon", "HE", he + 3, intel[r].he, 17);
}

static u32 pvt_temp = 77;	/* 948 mV and 77: what gPVT gave on the i29 with Tenda's system */

/* The chip reads the buffer of a beacon each time that it sends it */
static void fw_beacon_read(int r, u32 vap)
{
	const struct mock_beacon *b = &fw[r].vap[vap].bcn;

	if (b->at && crc32_le(~0, b->at, b->len) != b->sum)
		violation("the beacon of VAP %d.%u is on the air, and its buffer holds something else", r, vap);
}

/* The new beacon takes the place of the old one. Its mark is what follows dd 05 00 11 22: scenario.py puts it there */
static void fw_beacon_take(int r, u32 vap)
{
	struct mock_beacon b = fw[r].vap[vap].bcn_new;
	u32 i;

	fw[r].vap[vap].bcn = b;
	fw[r].vap[vap].bcn_new.at = NULL;
	for (i = 0; i + 7 <= b.len && memcmp(b.at + i, "\xdd\x05\x00\x11\x22", 5); i++)
		;
	ml("ON_AIR %d.%u mark=%u\n", r, vap, i + 7 <= b.len ? get_unaligned_be16(b.at + i + 5) : 0);
	if (mute_beacon)
		mute_beacon--;
	else
		wave600_beacon_taken(&mdev->radios[r], vap);
}

/*
 * When the next beacon is due, the firmware goes over to the new one, and says so (BEACON_TEMPLATE_WAS_SET). Until then it sends the old
 * one. Read in the firmware of the i29 on 2026-12-24: for a VAP that is not active yet it says so at once.
 */
static void fw_beacon_time(struct work_struct *work)
{
	int r;
	u32 v;

	mutex_lock(&mock_lock);
	for (r = 0; r < 2 && !READ_ONCE(fw_dead); r++)
		for (v = 0; v < 16; v++) {
			fw_beacon_read(r, v);
			if (fw[r].vap[v].bcn_new.at)
				fw_beacon_take(r, v);
		}
	mutex_unlock(&mock_lock);
}
static DECLARE_DELAYED_WORK(beacon_time, fw_beacon_time);

static void fw_beacon_set(int r, u32 vap, const struct wave600_umi_beacon_set *b, const u8 *bcn)
{
	struct mock_beacon *n = &fw[r].vap[vap].bcn_new;
	u32 v;

	for (v = 0; v < 16; v++)
		if (fw[r].vap[v].bcn_new.at)
			violation("a change of the beacon of VAP %d.%u, while the firmware has not taken that of VAP %d.%u", r, vap, r, v);
	n->at = bcn;
	n->len = le16_to_cpu(b->part1_len) + le16_to_cpu(b->part2_len) + le16_to_cpu(b->part3_len) + le16_to_cpu(b->part4_len) +
		 le16_to_cpu(b->part5_len);
	n->sum = crc32_le(~0, bcn, n->len);
	if (fw[r].vap[vap].state == VAP_ACTIVE)
		schedule_delayed_work(&beacon_time, HZ / 10);
	else
		fw_beacon_take(r, vap);
}

/*
 * The channel in a beacon (DS parameters, HT operation) is the one of the radio. The firmware announces a change by itself and writes
 * the new channel in the beacons that it has: the next ones from hostapd must agree, and must not carry an announcement of their own.
 */
static void fw_beacon_channel(int r, u8 vap, const struct wave600_umi_beacon_set *b, const u8 *bcn)
{
	u16 len = le16_to_cpu(b->part1_len) + le16_to_cpu(b->part2_len) + le16_to_cpu(b->part3_len) + le16_to_cpu(b->part4_len) +
		  le16_to_cpu(b->part5_len);
	const u8 *ds = cfg80211_find_ie(WLAN_EID_DS_PARAMS, bcn + 36, len - 36), *ht = cfg80211_find_ie(WLAN_EID_HT_OPERATION, bcn + 36, len - 36);
	u8 says = ht && ht[1] ? ht[2] : ds && ds[1] ? ds[2] : 0;

	if (cfg80211_find_ie(WLAN_EID_CHANNEL_SWITCH, bcn + 36, len - 36) || cfg80211_find_ie(WLAN_EID_EXT_CHANSWITCH_ANN, bcn + 36, len - 36))
		violation("beacon of VAP %d.%u announces a change of channel: the firmware does that", r, vap);
	if (fw[r].vap[vap].bss && says && says != fw[r].primary && !fw[r].open)
		violation("beacon of VAP %d.%u says channel %u, the radio is on %u", r, vap, says, fw[r].primary);
}

static void fw_request(int r, u16 id, const u8 *p, size_t len, u8 *cfm, size_t cfm_len, u32 vap)
{
	int i;

	if (cfm && cfm_len) {
		memset(cfm, 0, cfm_len);
		memcpy(cfm, p, min(len, cfm_len));
	}

	/* Messages of a VAP: the VAP must exist, and name itself in the descriptor */
	switch (id) {
	case WAVE600_UM_BSS_SET_BSS_REQ:
	case WAVE600_UM_MAN_SET_BEACON_TEMPLATE_REQ:
	case WAVE600_UM_MAN_SET_BEACON_INTERVAL_REQ:
	case WAVE600_UM_MAN_SET_WMM_PARAMETERS_REQ:
	case WAVE600_UM_MAN_TS_VAP_CONFIGURE_REQ:
	case WAVE600_UM_MAN_SET_KEY_REQ:
	case WAVE600_UM_MAN_SET_DEFAULT_KEY_INDEX_REQ:
	case WAVE600_UM_MAN_STA_ADD_REQ:
	case WAVE600_UM_MAN_REQUEST_SID_REQ:
	case WAVE600_UM_MAN_STOP_VAP_TRAFFIC_REQ:
	case WAVE600_UM_MAN_REMOVE_VAP_REQ:
		if (vap >= 16 || !fw[r].vap[vap].added) {
			violation("message %04x for VAP %u.%u, which does not exist", id, r, vap);
			return;
		}
		fw_vap_state(r, vap, id);
	}

	switch (id) {
	case WAVE600_UM_MAN_MBSS_PRE_ACTIVATE_REQ:
		ml("PRE_ACTIVATE %d\n", r);
		if (fw_any_vap(r))
			violation("radio %d pre-activated with a VAP running", r);
		fw[r].preactivated = true;
		break;
	case WAVE600_UM_MAN_ADD_VAP_REQ: {
		u8 v = p[6];

		ml("ADD_VAP %d.%u %pM%s\n", r, v, p, p[7] ? " vsta" : "");
		if (p[7] && (p[7] != W600_OPERATION_MODE_VSTA || !gen6b))
			violation("ADD_VAP %d.%u with the operation mode %u", r, v, p[7]);
		if (v != vap)
			violation("ADD_VAP %d.%u sent for VAP %u", r, v, vap);
		if (v >= 16 || fw[r].vap[v].added) {
			violation("VAP %d.%u added twice: firmware assert 602/2/9", r, v);
			break;
		}
		if (!fw[r].preactivated)
			violation("VAP %d.%u added before MBSS_PRE_ACTIVATE", r, v);
		for (i = 0; i < 16; i++)
			if (fw[r].vap[i].added && ether_addr_equal(fw[r].vap[i].bssid, p))
				violation("BSSID %pM used twice", p);
		memset(&fw[r].vap[v], 0, sizeof(fw[r].vap[v]));
		fw[r].vap[v].added = true;
		fw[r].vap[v].state = VAP_ADDED;
		fw[r].vap[v].client = p[7];
		ether_addr_copy(fw[r].vap[v].bssid, p);
		break;
	}
	case WAVE600_UM_MAN_ENABLE_RADIO_REQ:
		ml("ENABLE_RADIO %d %u\n", r, p[0]);
		if (!p[0] && fw_any_vap(r))
			violation("radio %d switched off under a VAP", r);
		fw[r].on = p[0];
		fw[r].tuned = false;
		if (!p[0]) {
			fw[r].preactivated = false;
			fw[r].chan = 0;
		}
		break;
	case WAVE600_UM_MAN_SET_TPC_CONFIG_REQ:
		/* 1/8 dBm: 802.11b, then OFDM at 20, 40, 80 and 160 MHz */
		ml("POWER %d %u %u %u %u %u\n", r, get_unaligned_le16(p + 24), get_unaligned_le16(p), get_unaligned_le16(p + 2),
		   get_unaligned_le16(p + 4), get_unaligned_le16(p + 6));
		if (memcmp(p, p + 16, 8))	/* the limits for a beam, when they are others */
			ml("POWER_BF %d %u %u %u %u\n", r, get_unaligned_le16(p + 16), get_unaligned_le16(p + 18),
			   get_unaligned_le16(p + 20), get_unaligned_le16(p + 22));
		/* The i29's firmware only keeps the values for the next SET_CHAN, in any state */
		if (!gen6b && fw_beaconing(r))
			violation("SET_TPC_CONFIG on beaconing radio %d (said to crash the LM core of the AX50)", r);
		fw[r].limits = true;
		break;
	case WAVE600_UM_MAN_FAST_DROP_CONFIG_REQ:
		if (!p[0])
			ml("FAST_DROP %d %u\n", r, p[1]);
		break;
	case WAVE600_UM_MAN_SET_POWER_LIMIT_REQ:
		ml("POWER_OFFSET %d %u\n", r, p[1]);
		break;
	case WAVE600_UM_MAN_SET_TPC_ANT_PARAMS_REQ:
		for (i = 0; i < 8; i++) {	/* made by mock_cal(): channel, width, used */
			const u8 *point = p + 4 + i * WAVE600_TPC_FREQ_SIZE;

			if (point[2])
				fw[r].points[p[0] & 3][point[1] & 3] = point[0];
		}
		break;
	case WAVE600_UM_MAN_SET_REG_DOMAIN_CONFIG_REQ:
		if (p[1])
			break;
		ml("REGION %d %u\n", r, p[0]);
		fw[r].region = p[0];
		break;
	case WAVE600_UM_MAN_ENABLE_RADAR_INDICATION_REQ:
		if (refuse_reports && cfm && cfm_len > 1) {
			refuse_reports--;
			cfm[1] = 1;
			break;
		}
		ml("RADAR_REPORTS %d %u\n", r, p[0]);
		fw[r].reports = p[0] == 1;
		break;
	case WAVE600_UM_SET_CHAN_REQ:
		fw_channel(r, p, cfm);
		break;
	case WAVE600_UM_MAN_SET_BEACON_TEMPLATE_REQ: {
		const struct wave600_umi_beacon_set *b = (const void *)p;
		const u8 *bcn = phys_to_virt(le32_to_cpu(b->host_address));

		if (fw[r].vap[vap].client)
			violation("a beacon for VAP %d.%u, which joins another access point", r, vap);
		ml("BEACON %d.%u ssid=%.*s\n", r, vap, bcn[37], bcn + 38);
		if (b->vap_index != vap)
			violation("beacon of VAP %u sent for VAP %u", b->vap_index, vap);
		if (!ether_addr_equal(bcn + 16, fw[r].vap[vap].bssid))
			violation("beacon of VAP %d.%u carries BSSID %pM", r, vap, bcn + 16);
		fw_beacon_caps(r, vap, b, bcn);
		fw_beacon_channel(r, vap, b, bcn);
		fw[r].vap[vap].beacon = true;
		fw_beacon_set(r, vap, b, bcn);
		break;
	}
	case WAVE600_UM_MAN_SET_BEACON_INTERVAL_REQ: {	/* UMI_BEACON_INTERVAL: interval, VAP, status */
		u32 tu = get_unaligned_le32(p);

		ml("BEACON_INTERVAL %d.%u %u\n", r, vap, tu);
		if (len != 12 || get_unaligned_le32(p + 4) != vap || !tu || tu > 1000 || !fw[r].vap[vap].bss)
			violation("SET_BEACON_INTERVAL %u for VAP %u through VAP %d.%u, %zu bytes", tu, get_unaligned_le32(p + 4), r, vap, len);
		fw[r].vap[vap].interval = tu;
		break;
	}
	case WAVE600_MC_MAN_SET_ANTENNAS_REQ:
		ml("SET_ANTENNAS %d tx=%x rx=%x\n", r, p[0], p[1]);
		if (!fw[r].on)
			violation("SET_ANTENNAS on radio %d, which is off", r);
		if (fw[r].beam && hweight8(p[0]) < 2)
			violation("one antenna left on radio %d, which forms beams", r);
		break;
	case WAVE600_UM_MAN_BF_MODE_CONFIG_REQ:
		ml("BF %d %u\n", r, p[0]);
		fw[r].beam = p[0] == WAVE600_BF_MODE_EXPLICIT;
		break;
	case WAVE600_UM_BSS_SET_BSS_REQ:
		ml("SET_BSS %d.%u\n", r, p[4]);
		if (p[4] != vap || (!fw[r].vap[vap].beacon && !fw[r].vap[vap].client) || !fw[r].on || !fw[r].tuned)
			violation("SET_BSS %d.%u for VAP %u: beacon %d, radio %d, tuned %d", r, p[4], vap,
				  fw[r].vap[vap].beacon, fw[r].on, fw[r].tuned);
		if (fw[r].open)
			violation("SET_BSS %d.%u while the channel process is open", r, vap);
		if (p[5] > 4)
			violation("SET_BSS %d.%u with protection mode %u", r, vap, p[5]);
		if (p[5])
			ml("PROTECTION %d.%u %u\n", r, vap, p[5]);
		fw_bss_modes(r, vap, p);
		if (!fw_beaconing(r))
			fw[r].on_air = fw[r].primary;
		fw[r].vap[vap].bss = true;
		break;
	case WAVE600_UM_MAN_SET_KEY_REQ: {
		const struct wave600_umi_set_key *k = (const void *)p;
		u16 sid = le16_to_cpu(k->sid);

		if (fw[r].vap[vap].client && le16_to_cpu(k->key_type) == WAVE600_UMI_RSN_GROUP_KEY)
			/* To hear the groups of another: nothing is sent with it, and it may come back as it was */
			ml("SET_KEY %d.%u sid=%x idx=%u key=%4phN of the access point\n", r, vap, sid, le16_to_cpu(k->key_index), k->tk);
		else if (le16_to_cpu(k->key_type) == WAVE600_UMI_RSN_GROUP_KEY)
			ml("SET_KEY %d.%u sid=%x idx=%u key=%4phN pn=%llx\n", r, vap, sid,
			   le16_to_cpu(k->key_index), k->tk, fw_group_key(r, vap, k));
		else
			ml("SET_KEY %d.%u sid=%x idx=%u key=%4phN\n", r, vap, sid, le16_to_cpu(k->key_index), k->tk);
		/* The fourth message of the handshake is in clear. Intel's driver waits until it is acknowledged */
		if (fw[r].vap[vap].client && sid < MOCK_SIDS && eapol_out[r] & BIT(vap))
			violation("the key of VAP %d.%u is there before its last login frame has left: it would be ciphered", r, vap);
		if (sid < MOCK_SIDS && (!fw[r].sta[sid].added || fw[r].sta[sid].vap != vap))
			violation("key for station %d.%u through VAP %u", r, sid, vap);
		if (sid >= MOCK_SIDS && gen6b && sid != WAVE600_GEN6_ALL_STA_SID)
			violation("group key for station ID %x", sid);
		break;
	}
	case WAVE600_UM_MAN_REQUEST_SID_REQ: {
		struct wave600_umi_request_sid *c = (void *)cfm;
		int s = -1;

		for (i = (r + 1) * MOCK_SIDS_RADIO - 2; i >= r * MOCK_SIDS_RADIO; i--) {
			if (!fw[r].sta[i].used)
				s = i;
			else if (ether_addr_equal(fw[r].sta[i].mac, p))
				violation("station %pM registered twice on radio %d", p, r);
		}
		if (s < 0) {
			c->status = 1;
			break;
		}
		fw[r].sta[s].used = true;
		fw[r].sta[s].vap = vap;
		fw[r].sta[s].open = false;
		sids_out[r]++;
		fw[r].sta[s].added = false;
		fw[r].sta[s].active = false;
		ether_addr_copy(fw[r].sta[s].mac, p);
		c->sid = cpu_to_le16(s);
		c->status = 0;
		break;
	}
	case WAVE600_UM_MAN_STA_ADD_REQ: {
		const struct wave600_umi_sta_add *a = (const void *)p;
		u16 sid = le16_to_cpu(a->sid);

		ml("STA_ADD %d.%u sid=%u %pM flags=%02x apsd=%x/%u rssi=%d\n", r, a->vap_id, sid, a->addr, a->flags, a->uapsd_queues, a->max_sp, a->rssi);
		if (fw[r].vap[vap].client) {
			ml("JOINED %d.%u wds=%u ht=%04x vht=%08x he=%*phN mode=%02x aid=%u\n", r, vap, a->wds_client_type, le16_to_cpu(a->ht_cap_info),
			   le32_to_cpu(a->vht_cap_info), (int)sizeof(a->he_mac_phy_cap_info), a->he_mac_phy_cap_info, a->vht_op_mode_notif, le16_to_cpu(a->aid));
			for (i = 0; i < MOCK_SIDS; i++)
				if (fw[r].sta[i].added && fw[r].sta[i].vap == vap)
					violation("a second access point for VAP %d.%u", r, vap);
		} else if (a->flags & W600_STA_FLAG_WDS) {
			violation("client sid %u of VAP %d.%u with four addresses", sid, r, vap);
		}
		if ((a->uapsd_queues || a->max_sp) && !fw[r].vap[vap].apsd)
			violation("STA_ADD sid %u with U-APSD, which the beacon does not announce", sid);
		/* The firmware takes the first rate from it: 0 is stronger than any real client (patch 0022) */
		if (a->rssi >= 0)
			violation("STA_ADD sid %u with a signal of %d dBm: the firmware starts at its fastest rate", sid, a->rssi);
		if (a->vap_id != vap || sid >= MOCK_SIDS || !fw[r].sta[sid].used)
			violation("STA_ADD sid %u for VAP %u through VAP %u", sid, a->vap_id, vap);
		else if (refuse_sta) {
			refuse_sta--;
			((struct wave600_umi_sta_add *)cfm)->status = 1;
		} else {
			fw[r].sta[sid].added = true;
			fw[r].sta[sid].vap = vap;
			fw[r].sta[sid].open = a->flags & W600_STA_FLAG_8021X_OPEN;
			fw[r].sta[sid].wds = a->flags & W600_STA_FLAG_WDS;
		}
		break;
	}
	case WAVE600_UM_MAN_POLL_CLIENT_REQ: {	/* i29's firmware 6.1.1.72 (upper processor, read on 2026-12-24) */
		struct wave600_umi_poll_client *c = (void *)cfm;
		u16 sid = p[0] | p[1] << 8;

		if (sid >= MOCK_SIDS || !fw[r].sta[sid].added || !c || cfm_len < sizeof(*c)) {
			violation("POLL_CLIENT for station %d.%u, which does not exist, or without room for the answer", r, sid);
			break;
		}
		c->is_active = fw[r].sta[sid].active;
		c->status = 0;
		fw[r].sta[sid].active = false;
		ml("POLL_CLIENT %d.%u sid=%u active=%u\n", r, vap, sid, c->is_active);
		break;
	}
#ifdef WAVE600_UM_MAN_GET_CHANNEL_LOAD_REQ
	case WAVE600_UM_MAN_GET_CHANNEL_LOAD_REQ: {	/* F11 / 0059: gen6b 0x040C */
		u32 load = r ? 4 : 12;

		if (len != 4 || !cfm || cfm_len < 4) {
			violation("GET_CHANNEL_LOAD: req=%zu cfm=%zu (expected 4)", len, cfm_len);
			break;
		}
		put_unaligned_le32(load, cfm);
		ml("CH_LOAD %d.%u load=%u\n", r, vap, load);
		break;
	}
#endif
#ifdef WAVE600_UM_MAN_SET_RTS_THRESHOLD_REQ
	case WAVE600_UM_MAN_SET_RTS_THRESHOLD_REQ: {	/* F9 / 0060: gen6b 0x0478 */
		struct wave600_umi_rts_threshold *rt = (void *)cfm;

		if (len != 8 || !cfm || cfm_len < 8) {
			violation("SET_RTS_THRESHOLD: req=%zu cfm=%zu (expected 8)", len, cfm_len);
			break;
		}
		rt->status = 0;
		ml("RTS %d.%u off=%u thr=%u\n", r, vap, p[3], p[0] | (p[1] << 8));
		break;
	}
#endif
	case WAVE600_UM_MAN_SET_802_1X_FILTER_REQ: {
		u16 sid = p[2] | p[3] << 8;	/* u16Status comes first */

		ml("PORT_OPEN %d.%u sid=%u\n", r, vap, sid);
		if (sid >= MOCK_SIDS || !fw[r].sta[sid].added || fw[r].sta[sid].vap != vap)
			violation("802.1X port of station %d.%u opened through VAP %u", r, sid, vap);
		else
			fw[r].sta[sid].open = true;
		break;
	}
	case WAVE600_UM_MAN_STA_REMOVE_REQ:
	case WAVE600_UM_MAN_REMOVE_SID_REQ: {
		u16 sid = p[0] | p[1] << 8;

		if (sid >= MOCK_SIDS || !fw[r].sta[sid].used || fw[r].sta[sid].vap != vap) {
			violation("station %d.%u removed through VAP %u", r, sid, vap);
			break;
		}
		if (id == WAVE600_UM_MAN_STA_REMOVE_REQ) {
			ml("STA_REMOVE %d.%u sid=%u\n", r, vap, sid);
			fw[r].sta[sid].added = false;
		} else {
			if (fw[r].sta[sid].added)
				violation("the number of station %d.%u taken back before the station", r, sid);
			fw[r].sta[sid].used = false;
			sids_out[r]--;
		}
		break;
	}
	case WAVE600_UM_MAN_STOP_VAP_TRAFFIC_REQ:
		ml("STOP_VAP %d.%u\n", r, p[2]);
		if (p[2] != vap)
			violation("STOP_VAP_TRAFFIC %u for VAP %u", p[2], vap);
		for (i = 0; i < MOCK_SIDS; i++)
			if (fw[r].sta[i].used && fw[r].sta[i].vap == vap)
				violation("VAP %d.%u stopped with station %d", r, vap, i);
		fw[r].vap[vap].bss = false;
		break;
	case WAVE600_UM_MAN_PHY_STATUS_REQ:	/* PVT_READ for the i29's firmware: UMI_PVT {voltage, temperature} */
		if (!gen6b)
			break;
		ml("PVT %d vap=%x len=%zu\n", r, vap, len);
		if (len != 8 || !cfm || cfm_len < 8) {
			violation("PVT_READ of %zu bytes, answer %zu", len, cfm_len);
			break;
		}
		((__le32 *)cfm)[0] = cpu_to_le32(948);
		((__le32 *)cfm)[1] = cpu_to_le32(pvt_temp);
		break;
	case 0x042c:	/* HDK_USER_DEMAND of the AX50: one temperature for each antenna */
		ml("USER_DEMAND %d\n", r);
		for (i = 0; cfm && i < 3; i++)
			((__le32 *)cfm)[i] = cpu_to_le32(50 + i);
		break;
	case WAVE600_UM_MAN_REMOVE_VAP_REQ:
		ml("REMOVE_VAP %d.%u\n", r, p[2]);
		if (p[2] != vap || fw[r].vap[vap].state == VAP_ACTIVE)
			violation("REMOVE_VAP %u for VAP %u, state %d", p[2], vap, fw[r].vap[vap].state);
		fw_beacon_read(r, vap);
		memset(&fw[r].vap[vap], 0, sizeof(fw[r].vap[vap]));
		break;
	}
}

#include "ipc_extract.h"

/* mock_map.h */
bool mock_map_fails(void) { return fail_map > 0 && !--fail_map; }
void mock_ring_back(void)
{
	/* A scan goes on until its radio is gone, and the chip reads what waits in the rings */
	if (mdev && (mdev->radios[0].wiphy || mdev->radios[1].wiphy))
		violation("the memory of a ring goes back while there is still a radio");
	if (READ_ONCE(fw_runs))
		violation("the memory of a ring goes back while the firmware runs");
}

/*
 * Wait for the answer the way wave600_ipc.c does: in one of the two command slots of the i29's firmware, which the recovery
 * aborts. A dead firmware never answers. A firmware that restarts belongs to the recovery: a request of anybody else then
 * reaches it half configured, or lands between two requests of the recovery.
 */
static int fw_wait_answer(struct wave600_dev *wdev, u8 radio_idx, u16 id, unsigned long timeout_ms)
{
	struct wave600_ipc_cmd *cmd = NULL;
	bool ours = current == READ_ONCE(wdev->recovery_task), dead, done;
	int i, busy, ret, pending = 0, r = radio_idx & 1;
	u32 slow = READ_ONCE(answer_ms);

	spin_lock_irq(&wdev->ipc.lock);
	wait_event_lock_irq_timeout(wdev->ipc_slot_wait, wave600_recovery_refuses(wdev) ||
				    (cmd = wave600_ipc_free_slot(&wdev->ipc)), wdev->ipc.lock, msecs_to_jiffies(timeout_ms));
	if (wave600_recovery_refuses(wdev)) {
		spin_unlock_irq(&wdev->ipc.lock);
		ml("REFUSED %04x\n", id);
		return -ENETRESET;
	}
	if (!cmd) {
		spin_unlock_irq(&wdev->ipc.lock);
		ml("NO SLOT %04x\n", id);
		return -EBUSY;
	}
	for (i = 0, busy = 1; i < WAVE600_IPC_MAX_MAN_REQS; i++) {
		busy += wdev->ipc.cmds[i].in_use;
		/* The first request to a firmware that has just started */
		if (id == WAVE600_UM_MAN_DATA_PATH_INIT_REQ && wdev->ipc.cmds[i].late)
			violation("slot %d still waits for an answer of the firmware before", i);
	}
	if (busy > MOCK_SLOTS)
		violation("message %04x is the one number %d that waits for its answer: the firmware has %d slots", id, busy, MOCK_SLOTS);
	cmd->in_use = true;
	cmd->status = -ETIMEDOUT;
	init_completion(&cmd->done);
	if (fw_is_stats(id))
		pending = atomic_inc_return(&stats_pending);
	else if (id == WAVE600_UM_SET_CHAN_REQ) {
		pending = atomic_inc_return(&chan_pending[r]);
		slow = max(slow, chan_ms[r]);
	}
	else if (id == WAVE600_MC_MAN_SET_ANTENNAS_REQ)
		pending = atomic_inc_return(&ant_pending[r]);
	else if (fw_moves_vap(id))
		pending = atomic_read(&chan_pending[r]);
	spin_unlock_irq(&wdev->ipc.lock);

	dead = READ_ONCE(fw_dead);
	if (fw_is_stats(id)) {
		fw_stats_asked(pending);
		if (stats_ms)
			slow = stats_ms;
		if (lose_stats) {
			lose_stats--;
			dead = true;
		}
	} else if (!dead) {
		fw_arrived(r, id, pending);
	}
	if ((id == WAVE600_UM_SET_CHAN_REQ && lose_chan && !--lose_chan) ||
	    (id == WAVE600_UM_MAN_SET_TPC_CONFIG_REQ && lose_power && !--lose_power))
		dead = true;
	if (id == WAVE600_UM_MAN_POLL_CLIENT_REQ && lose_poll) {
		lose_poll--;
		dead = true;
	}
	if (!ours && (atomic_read(&wdev->in_recovery) || wdev->state == W600_STATE_RECOVERY))
		violation("request %04x from outside while the recovery restarts the firmware", id);
	if (!ours && crash_at && !--crash_at) {
		ml("CRASH at %04x\n", id);
		dead = true;
		fw_crash();
	}
	if (!ours)
		WRITE_ONCE(waiting, 1 + (radio_idx & 1));
	done = wait_for_completion_timeout(&cmd->done, msecs_to_jiffies(dead ? timeout_ms : slow));
	if (!ours)
		WRITE_ONCE(waiting, 0);
	ret = done ? cmd->status : dead || READ_ONCE(fw_dead) ? -ETIMEDOUT : 0;
	spin_lock_irq(&wdev->ipc.lock);
	cmd->late = !done && ret;
	cmd->in_use = false;
	spin_unlock_irq(&wdev->ipc.lock);
	wake_up(&wdev->ipc_slot_wait);
	if (ret)
		ml("NO ANSWER %04x: %d\n", id, ret);
	/* as wave600_ipc.c does */
	wdev->ipc.consecutive_timeouts = done || !ret ? 0 : wdev->ipc.consecutive_timeouts + 1;
	if (wdev->ipc.consecutive_timeouts >= 2)
		wave600_recovery_trigger(wdev, "2 consecutive IPC timeouts");
	return ret;
}

int wave600_ipc_cmd_radio(struct wave600_dev *wdev, u8 radio_idx, u16 req_id, u16 cfm_id,
			  const void *req, size_t req_len, void *cfm, size_t cfm_len,
			  unsigned long timeout_ms, u32 vap)
{
	u8 out[WAVE600_GEN6B_MAX_REQ];
	u16 fw_id = req_id;
	int ret;

	might_sleep();
	/* The real payload adaptation and translation must accept every request */
	if (gen6b) {
		int n = wave600_gen6b_adapt_req(wdev, req_id, req, req_len, out, sizeof(out));

		if (n < 0)
			violation("request %04x not adapted: %d", req_id, n);
		if (!wave600_msg_xlate(wdev, &fw_id))
			return -EOPNOTSUPP;
	}
	if (req_id == WAVE600_UM_SET_CHAN_REQ) {
		const u8 *p = req;

		chan_ms[radio_idx & 1] = p[6] == W600_SWITCH_TYPE_CSA ? get_unaligned_le16(p + 4) : 0;
	}
	ret = fw_wait_answer(wdev, radio_idx, req_id, timeout_ms);
	if (ret)
		return ret;
	if (req_id == WAVE600_UM_MAN_DATA_PATH_INIT_REQ) {
		WRITE_ONCE(rings_old, false);
		if (gen6b && dc)
			pd_start(get_unaligned_le16(out + 76));
	}
	if (req_id == WAVE600_UM_MAN_SET_WMM_PARAMETERS_REQ && fail_wmm) {
		fail_wmm--;
		return -EIO;
	}
	mutex_lock(&mock_lock);
	fw_collect();
	fw_request(radio_idx & 1, req_id, req, req_len, cfm, cfm_len, vap);
	if (fw_is_stats(req_id)) {
		if (fw_id != 0x041b)
			violation("statistics asked with message %04x", fw_id);
		fw_statistics(req, req_len);
		atomic_set(&stats_pending, 0);
	}
	if (req_id == WAVE600_UM_SET_CHAN_REQ)
		atomic_set(&chan_pending[radio_idx & 1], 0);
	if (req_id == WAVE600_MC_MAN_SET_ANTENNAS_REQ)
		atomic_set(&ant_pending[radio_idx & 1], 0);
	mutex_unlock(&mock_lock);
	return 0;
}

int wave600_ipc_cmd_raw(struct wave600_dev *wdev, u8 radio_idx, u16 req_id, u16 cfm_id,
			const void *req, size_t req_len, u32 vap)
{
	const u8 *p = req;
	int ret = fw_wait_answer(wdev, radio_idx, req_id, 5000);

	if (ret)
		return ret;
	mutex_lock(&mock_lock);
	ml("BEACON_INFO %u.%u group=%u\n", radio_idx, p[4], p[5]);
	if (fw[radio_idx & 1].vap[vap & 15].client)
		violation("the beacons of VAP %u.%u, which joins another access point and has none", radio_idx, vap);
	if (p[4] != vap || !fw[radio_idx & 1].vap[vap & 15].bss)
		violation("beacon info of VAP %u for VAP %u", p[4], vap);
	mutex_unlock(&mock_lock);
	return 0;
}

int wave600_ipc_cmd(struct wave600_dev *wdev, u16 req_id, u16 cfm_id, const void *req,
		    size_t req_len, void *cfm, size_t cfm_len, unsigned long timeout_ms)
{
	return wave600_ipc_cmd_radio(wdev, 0, req_id, cfm_id, req, req_len, cfm, cfm_len,
				     timeout_ms, 0);
}

int wave600_ipc_dbg_set_severity(struct wave600_dev *wdev, u32 level, u32 cpu) { return 0; }
int wave600_ipc_fw_logger_init(struct wave600_dev *wdev) { return 0; }
void wave600_ipc_service_control(struct wave600_dev *wdev) { }
int wave600_hw_send_dep_cfg(struct wave600_dev *wdev) { return 0; }
int wave600_cal_init(struct wave600_dev *wdev) { return 0; }
void wave600_cal_cleanup(struct wave600_dev *wdev) { }
void wave600_ipc_cleanup(struct wave600_dev *wdev) { }
void wave600_ipc_fw_logger_cleanup(struct wave600_dev *wdev) { }
void wave600_hw_reset(struct wave600_dev *wdev) { WRITE_ONCE(fw_runs, false); }

/* Another limit for each channel and region (1/8 dBm), and none for the highest channels */
int wave600_psdb_regd_limits(struct wave600_dev *wdev, u8 regd_code, u8 chan_num, u16 pw[13])
{
	int i;

	if (chan_num > 144)
		return -ENOENT;
	for (i = 0; i < 13; i++)
		pw[i] = 24 + 2 * (chan_num > 14 ? chan_num / 4 : chan_num) + (regd_code == WAVE600_REGD_CODE_FCC);
	return 0;
}

/* One calibration point for each channel and width, on each antenna, which says where it belongs */
static void mock_cal(struct wave600_cal *cal)
{
	static const struct { u8 band, bw, first, last, step; } rows[] = {
		{ 0, 0, 1, 13, 1 }, { 1, 0, 36, 64, 4 }, { 1, 0, 100, 144, 4 }, { 1, 0, 149, 165, 4 },
		{ 1, 1, 38, 62, 8 }, { 1, 1, 102, 142, 8 }, { 1, 1, 151, 159, 8 },
		{ 1, 2, 42, 58, 16 }, { 1, 2, 106, 138, 16 }, { 1, 2, 155, 155, 1 }, { 1, 3, 50, 114, 64 },
	};
	int a, i, chan;

	for (a = 0; a < WAVE600_CAL_MAX_ANT; a++)
		for (i = 0; i < ARRAY_SIZE(rows); i++)
			for (chan = rows[i].first; chan <= rows[i].last; chan += rows[i].step)
				cal->entries[a][cal->entry_count[a]++] = (struct wave600_cal_tssi_entry){
					.band = rows[i].band, .chan = chan, .bw = rows[i].bw, .raw = { chan, rows[i].bw, 1 },
				};
	cal->parsed = true;
}

static void fw_rings_empty(void);

void wave600_hw_put_cpus_to_reset(struct wave600_dev *wdev)
{
	WRITE_ONCE(fw_runs, false);
	mutex_lock(&mock_lock);
	ml("RESET\n");
	memset(fw, 0, sizeof(fw));
	atomic_set(&stats_pending, 0);
	atomic_set(&chan_pending[0], 0);
	atomic_set(&chan_pending[1], 0);
	atomic_set(&ant_pending[0], 0);
	atomic_set(&ant_pending[1], 0);
	stats_seq = 0;
	memset(fw_rec, 0, sizeof(fw_rec));
	rx_ptr = mrx_ptr = tx_ptr = mtx_ptr = tx_done = mtx_done = 0;
	held_n = mtx_out = 0;
	memset(eapol_out, 0, sizeof(eapol_out));
	memset(sids_out, 0, sizeof(sids_out));
	rings_old = true;
	fw_resets++;
	fw_rings_empty();
	mutex_unlock(&mock_lock);
	pd_reset();
}

int wave600_hw_init(struct wave600_dev *wdev)
{
	wave600_hw_put_cpus_to_reset(wdev);
	return 0;
}

int wave600_fw_load_and_boot(struct wave600_dev *wdev)
{
	msleep(boot_ms);
	if (fail_boot) {
		fail_boot--;
		return -ETIMEDOUT;
	}
	memset_io(wdev->bar0 + WAVE600_SHARED_RAM_BASE + CONTROL, 0, 12);
	WRITE_ONCE(fw_runs, true);
	WRITE_ONCE(fw_dead, false);
	return 0;
}

/* ------------------------------------------------------------------ */
/* Fake firmware: rings                                                */
/* ------------------------------------------------------------------ */

static DEFINE_SPINLOCK(ring_lock);

static void ring_done(struct wave600_dma_ring *r, u32 n)
{
	unsigned long flags;

	spin_lock_irqsave(&ring_lock, flags);
	__raw_writel(0, r->out_cntr);
	__raw_writel(n, r->out_status);
	spin_unlock_irqrestore(&ring_lock, flags);
}

/* A firmware that starts has handed over nothing: a frame of before waited for the driver in rings that it had emptied */
static void fw_rings_empty(void)
{
	struct wave600_dma_ring *r[] = { &mdev->dma.tx, &mdev->dma.rx, &mdev->dma.mgmt_tx, &mdev->dma.mgmt_rx };
	int i;

	for (i = 0; i < ARRAY_SIZE(r); i++)
		if (r[i]->out_status)
			ring_done(r[i], 0);
}

/*
 * What the driver writes to the registers of its rings (mock_map.h). The chip takes those that it acknowledges from those that
 * wait, at once: with a number that stayed until ring_done(), a second NAPI run took a descriptor that had not come.
 */
void mock_ring_writel(u32 v, volatile void __iomem *reg)
{
	struct wave600_dma_ring *r[] = { &mdev->dma.tx, &mdev->dma.rx, &mdev->dma.mgmt_tx, &mdev->dma.mgmt_rx };
	unsigned long flags;
	int i;

	for (i = 0; i < ARRAY_SIZE(r); i++) {
		if (!v || reg != r[i]->out_cntr)
			continue;
		spin_lock_irqsave(&ring_lock, flags);
		__raw_writel(__raw_readl(r[i]->out_cntr) + v, r[i]->out_cntr);
		__raw_writel(__raw_readl(r[i]->out_status) - min(v, __raw_readl(r[i]->out_status)), r[i]->out_status);
		spin_unlock_irqrestore(&ring_lock, flags);
		return;
	}
	__raw_writel(v, reg);
}

/* Until the firmware has the rings and the driver reads them, the radio is off: a frame of a client is lost in the air */
static bool fw_listens(void)
{
	return READ_ONCE(fw_runs) && !READ_ONCE(fw_dead) && !READ_ONCE(rings_old) && READ_ONCE(mdev->dma.napi_added);
}

/*
 * A frame of a client network. It goes to the access point, whoever it is for, and not to a group. With three addresses the air
 * has no room for that of somebody behind us: the frame would say that it is ours. Before the login nothing but that goes out.
 */
static void fw_client_frame(int r, u32 vap, u32 sid, bool mcf, const u8 *d)
{
	bool eapol = d[12] == 0x88 && d[13] == 0x8e;

	if (!fw[r].vap[vap & 15].client)
		return;
	if (mcf)
		violation("client network %d.%u sends to a group by itself", r, vap);
	else if (sid < MOCK_SIDS && !eapol && !fw[r].sta[sid].open)
		violation("client network %d.%u sends before the login", r, vap);
	if (sid < MOCK_SIDS && !fw[r].sta[sid].wds && !ether_addr_equal_unaligned(d + 6, fw[r].vap[vap & 15].bssid))
		violation("client network %d.%u sends a frame of %pM with three addresses", r, vap, d + 6);
}

static u32 frame_sum(const struct wave600_host_dsc *hd)
{
	u32 info3 = le32_to_cpu(hd->info3);

	return jhash(phys_to_virt(le32_to_cpu(hd->payload_addr) + FIELD_GET(W600_TX_OFFSET, info3)),
		     FIELD_GET(W600_TX_LENGTH, info3), 0);
}

static bool fw_login_frame(const struct wave600_host_dsc *hd)
{
	return FIELD_GET(W600_TX_FRAMETYPE, le32_to_cpu(hd->info0)) == W600_FRAME_TYPE_EAPOL;
}

static void fw_mgmt_hold(struct wave600_dma_ring *r, const struct wave600_host_dsc *hd)
{
	if (fw_login_frame(hd))
		eapol_out[(FIELD_GET(W600_TX_EP, le32_to_cpu(hd->info1)) ^ 1) & 1] |= BIT(FIELD_GET(W600_TX_VAPID, le32_to_cpu(hd->info0)));
	if (hold == 3)
		return;
	if (held_n == r->size - 1) {
		violation("more than %u management frames under way", held_n);
		return;
	}
	held[held_n].hd = *hd;
	held[held_n++].sum = frame_sum(hd);
}

static void fw_mgmt_back(struct wave600_dma_ring *r)
{
	u32 i, kept = 0;

	for (i = 0; i < held_n; i++) {
		struct wave600_host_dsc hd = held[i].hd;

		if (hold == 2 || (hold && !(le32_to_cpu(hd.info0) & (W600_TX_MCF | W600_TX_UNKNOWN_SID)))) {
			held[kept++] = held[i];
			continue;
		}
		if (frame_sum(&hd) != held[i].sum)
			violation("a management frame was replaced by another while the chip still held it");
		hd.info3 |= cpu_to_le32(W600_TX_OWN);
		r->descs[mtx_out] = hd;
		mtx_out = (mtx_out + 1) % r->size;
		mtx_done++;
	}
	held_n = kept;
}

/*
 * Read what the driver transmitted and check it, in order with the requests. The
 * descriptors go back to the driver in log_show().
 */
static void fw_collect_ring(struct wave600_dma_ring *r, u32 *ptr, u32 *done, const char *name)
{
	if (!r->descs)
		return;

	while (*ptr != READ_ONCE(r->write_ptr)) {
		struct wave600_host_dsc *hd = &r->descs[*ptr];
		u32 info0 = le32_to_cpu(hd->info0), info3 = le32_to_cpu(hd->info3);
		int radio = (FIELD_GET(W600_TX_EP, le32_to_cpu(hd->info1)) ^ 1) & 1;
		u32 vap = FIELD_GET(W600_TX_VAPID, info0), sid = FIELD_GET(W600_TX_STAID, info0);
		const u8 *d = phys_to_virt(le32_to_cpu(hd->payload_addr) + FIELD_GET(W600_TX_OFFSET, info3));
		u32 len = FIELD_GET(W600_TX_LENGTH, info3);
		bool known = !(info0 & (W600_TX_MCF | W600_TX_UNKNOWN_SID));

		ml_frame(name, radio, vap, info0 & W600_TX_MCF ? "mc" : known ? "sid" : "unknown", sid, d, len);
		if (!fw[radio].vap[vap].added)
			violation("frame for VAP %d.%u, which does not exist", radio, vap);
		if (known && (sid >= MOCK_SIDS || !fw[radio].sta[sid].added || fw[radio].sta[sid].vap != vap))
			violation("frame for station %u through VAP %d.%u", sid, radio, vap);
		if (r == &mdev->dma.tx || fw_login_frame(hd))
			fw_client_frame(radio, vap, known ? sid : MOCK_SIDS, info0 & W600_TX_MCF, d);
		*ptr = (*ptr + 1) % r->size;
		if (r == &mdev->dma.mgmt_tx) {
			fw_mgmt_hold(r, hd);
			continue;
		}
		hd->info3 = cpu_to_le32(info3 | W600_TX_OWN);
		++*done;
	}
}

static void fw_collect(void)
{
	if (READ_ONCE(rings_old))
		return;
	fw_collect_ring(&mdev->dma.tx, &tx_ptr, &tx_done, "TX");
	fw_collect_ring(&mdev->dma.mgmt_tx, &mtx_ptr, &mtx_done, "MTX");
	if (mdev->dma.mgmt_tx.descs)
		fw_mgmt_back(&mdev->dma.mgmt_tx);
}

static void fw_poll(void)
{
	if (!mdev->dma.data_path_ready)
		return;
	local_bh_disable();
	wave600_dma_schedule_napi(mdev);
	local_bh_enable();
	/* Not napi_synchronize(): the driver leaves NAPI off when a restart fails, and that would never end */
	while (READ_ONCE(mdev->dma.napi_added) && test_bit(NAPI_STATE_SCHED, &mdev->dma.napi.state))
		msleep(1);
	msleep(20);
}

static int rx_signal = -55;	/* dBm, measured on the management frames; 0: the chip gives no measure */

/* What the chip writes behind a management frame, on the next 16 bytes: word 12 says that it is valid, the signals are in word 18 */
static void fw_metrics(u8 *buf, u32 len)
{
	u8 *m = buf + len + 16 - (len & 15);

	if (!rx_signal)
		return;
	*(__le32 *)(m + 48) = cpu_to_le32(BIT(1));
	m[72] = rx_signal - 3;
	m[73] = rx_signal;
}

/* The chip notes every frame of a client, and hands over those that carry something */
static void fw_heard(int r, u32 sid)
{
	if (sid >= MOCK_SIDS)
		return;
	WRITE_ONCE(fw[r].sta[sid].active, true);
	memcpy(fw_rec[sid].level, fw_level[sid], 4);
	WRITE_ONCE(fw_rec[sid].frames, fw_rec[sid].frames + 1);
}

/* What the driver has given goes out, and comes back to it */
static void fw_frames_leave(void)
{
	static DEFINE_MUTEX(one);
	int i;

	mutex_lock(&one);
	mutex_lock(&mock_lock);
	fw_collect();
	ring_done(&mdev->dma.tx, tx_done);
	ring_done(&mdev->dma.mgmt_tx, mtx_done);
	tx_done = mtx_done = 0;
	eapol_out[0] = eapol_out[1] = 0;
	for (i = 0; i < held_n; i++)
		if (fw_login_frame(&held[i].hd))
			eapol_out[(FIELD_GET(W600_TX_EP, le32_to_cpu(held[i].hd.info1)) ^ 1) & 1] |=
				BIT(FIELD_GET(W600_TX_VAPID, le32_to_cpu(held[i].hd.info0)));
	mutex_unlock(&mock_lock);
	fw_poll();
	ring_done(&mdev->dma.tx, 0);
	ring_done(&mdev->dma.mgmt_tx, 0);
	mutex_unlock(&one);
}

static int fw_receive_one(bool mgmt, bool eapol, int radio, u32 vap, u32 sid, const u8 *frame, u32 len)
{
	struct wave600_dma *d = &mdev->dma;
	struct wave600_dma_ring *r = mgmt ? &d->mgmt_rx : &d->rx;
	u32 *ptr = mgmt ? &mrx_ptr : &rx_ptr, *bd = mgmt ? &mrx_bd : &rx_bd;
	struct wave600_dma_buf *buf;
	struct wave600_host_dsc *hd;
	u32 info0 = FIELD_PREP(W600_TX_VAPID, vap) | FIELD_PREP(W600_TX_STAID, sid), resets;

	if (len > 1500)
		return -EINVAL;
	mutex_lock(&mock_lock);		/* against the reset, which puts the pointers back at the start */
	resets = fw_resets;
	if (!fw_listens() || !fw[radio & 1].on) {
		mutex_unlock(&mock_lock);
		return 0;
	}
	buf = &(mgmt ? d->mgmt_bufs : d->rx_bufs)[*bd];
	hd = &r->descs[*ptr];
	if (!mgmt)
		fw_heard(radio, sid);
	if (eapol)
		info0 |= FIELD_PREP(W600_TX_FRAMETYPE, W600_FRAME_TYPE_EAPOL) | FIELD_PREP(GENMASK(25, 24), 2);
	memset(phys_to_virt(buf->dma), 0, len + 120);
	memcpy(phys_to_virt(buf->dma), frame, len);
	if (mgmt)
		fw_metrics(phys_to_virt(buf->dma), len);
	hd->info0 = cpu_to_le32(info0);
	hd->info1 = cpu_to_le32(FIELD_PREP(W600_TX_EP, radio ^ 1));
	hd->payload_addr = cpu_to_le32((u32)buf->dma);
	hd->bd_index = cpu_to_le32(*bd);
	wmb();
	hd->info3 = cpu_to_le32(W600_TX_OWN | FIELD_PREP(W600_TX_LENGTH, len) |
				FIELD_PREP(W600_TX_SOP_EOP, W600_NO_FRAG));
	*ptr = (*ptr + 1) % r->size;
	*bd = (*bd + 1) % (mgmt ? d->rd_mgmt_num : d->rx_buf_num);
	ring_done(r, 1);
	mutex_unlock(&mock_lock);
	fw_poll();
	/* A whole restart fits in that time when this thread has to wait for a processor: the frame is gone with the rings of before */
	if (__raw_readl(r->out_cntr) != 1 && fw_listens() && READ_ONCE(fw_resets) == resets)
		violation("receive ring: %u descriptors acknowledged", __raw_readl(r->out_cntr));
	ring_done(r, 0);
	return 0;
}

/* client.py has two threads that send: one frame at a time */
static int fw_receive(bool mgmt, bool eapol, int radio, u32 vap, u32 sid, const u8 *frame, u32 len)
{
	static DEFINE_MUTEX(one);
	int ret;

	mutex_lock(&one);
	ret = fw_receive_one(mgmt, eapol, radio, vap, sid, frame, len);
	mutex_unlock(&one);
	return ret;
}

/* ------------------------------------------------------------------ */
/* DMA1-TX channel: the real grx500/dma.c functions on fake registers   */
/* ------------------------------------------------------------------ */

enum { DMA_CS, DMA_CCTRL, DMA_CDBA, DMA_CDLEN, DMA_CIS, DMA_CIE, DMA_REGS };
#define DMA_CCTRL_ON	BIT(0)
#define DMA_CCTRL_RST	BIT(1)
#define DMA_CI_EOP	BIT(1)
#define DMA_CI_DESCPT	BIT(3)
#define DMA_CI_ALL	GENMASK(5, 1)

struct dma_ctrl {
	spinlock_t ctrl_lock;
	struct device *dev;
	const char *name;
	u32 regs[DMA_REGS];
};
static struct dma_ctrl dma1tx = { .ctrl_lock = __SPIN_LOCK_UNLOCKED(dma1tx.ctrl_lock), .name = "DMA1TX" };

struct dmax_chan {
	int nr, onoff, rst, curr_desc, prev_desc, desc_len;
	dma_addr_t desc_phys;
	bool desc_configured;
};
static struct dmax_chan dc_chan = { .nr = 7, .desc_len = 2048, .desc_phys = 0x1000000 };
static unsigned int dc_chan_resets;

static struct dma_ctrl *dma_chan_get_controller(struct dmax_chan *ch) { return &dma1tx; }
static struct dmax_chan *dma_chan_l2p(u32 chan) { return &dc_chan; }
static bool dma_chan_rx(struct dmax_chan *ch) { return false; }
static void dma_chan_desc_reset(struct dmax_chan *ch) { dc_chan_resets++; }
static u32 ltq_dma_r32(struct dma_ctrl *c, u32 reg) { return c->regs[reg]; }
static void ltq_dma_w32(struct dma_ctrl *c, u32 val, u32 reg) { c->regs[reg] = val; }
static void ltq_dma_w32_mask(struct dma_ctrl *c, u32 clr, u32 set, u32 reg)
{
	c->regs[reg] = (c->regs[reg] & ~clr) | set;
	if (reg == DMA_CCTRL)
		c->regs[reg] &= ~DMA_CCTRL_RST;		/* the reset is over at once */
}

int ltq_dma_chan_on(u32 chan);
int ltq_dma_chan_reset(u32 chan);
int ltq_dma_chan_open(u32 chan);
int ltq_dma_chan_close(u32 chan);
#include "dma_extract.h"

/* ------------------------------------------------------------------ */
/* Switch: the real grx500-datapath functions, extracted by run.sh      */
/* ------------------------------------------------------------------ */

#include "regs_extract.h"
struct grx500_datapath {
	struct grx500_dcdp_port dcdp_ports[GRX500_DCDP_MAX_RADIOS];
	struct mutex dcdp_lock;
	struct device *dev;
	bool started;
	bool own_ports;
	void __iomem *base[GRX500_RESOURCE_COUNT];
	phys_addr_t pool_phys[GRX500_POOL_COUNT];
	resource_size_t pool_size[GRX500_POOL_COUNT];
};
static struct grx500_datapath *g_grx500_dp;
static bool umt_enabled;

static int grx500_umt_enable(u32 umt_id, u32 ep_id, bool enable) { umt_enabled = enable; return 0; }

/*
 * The ordinary frames of the switch. The free ones are in a list: everybody takes from its head and gives back behind its tail, also
 * while the driver reads it, see sw_read(). The port of the chip takes one for each frame of its queue, writes the address in a ring
 * of 32 places and counts it (DQPC). The chip reads the ring while it has a free descriptor, keeps the address in it, and gives the
 * frame back to the same port, which counts that too (BPRC). Who has each frame is noted here: one that comes back from somebody
 * who does not have it is in use twice from then on.
 */
#define SW_PORT		4
#define SW_FRAMES	9216		/* the last one is never used */
#define SW_RING_SIZE	32
enum sw_owner { SW_FREE, SW_RING, SW_CHIP, SW_OTHERS, SW_LOST, SW_OWNERS };
static u8 sw_owner[SW_FRAMES];
static u32 sw_has[SW_OWNERS];
static u16 sw_others[SW_FRAMES];	/* what the rest of the machine has, the oldest at sw_old */
static u32 sw_old, sw_queue, sw_reads, arrivals;
static DEFINE_SPINLOCK(sw_lock);
/* The chip's side. Descriptors are numbered as it does: words of 32 bits from the start of the pool */
static u32 pd_told, pd_free_first, pd_free_last, pd_ring, pd_late, pd_early, pd_after, pd_bad;
static DECLARE_BITMAP(pd_used, PD_MOST);
static u32 pd_due[SW_RING_SIZE], pd_dues;	/* has left, and the switch waits for it */

static u32 sw_get(int res, u32 reg) { return __raw_readl(g_grx500_dp->base[res] + reg); }
static void sw_set(int res, u32 reg, u32 val) { __raw_writel(val, g_grx500_dp->base[res] + reg); }
#define SW_DQM(reg)	(SW_PORT * GRX500_CBM_CPU_PORT_STRIDE + (reg))

static void sw_owned(u32 frame, u8 owner)
{
	sw_has[sw_owner[frame]]--;
	sw_owner[frame] = owner;
	sw_has[owner]++;
}

static u32 sw_take(u8 owner)
{
	u32 ofsq = sw_get(GRX500_FSQM0, GRX500_FSQM_OFSQ), frame = ofsq & 0x7fff;

	if (frame >= SW_FRAMES - 1 || sw_owner[frame] != SW_FREE) {
		violation("the switch hands out frame %u, which has an owner", frame);
		return 0;
	}
	sw_set(GRX500_FSQM0, GRX500_FSQM_OFSQ, (ofsq & ~0x7fff) | sw_get(GRX500_FSQM0, GRX500_FSQM_RAM + frame * 4));
	sw_set(GRX500_FSQM0, GRX500_FSQM_OFSC, sw_get(GRX500_FSQM0, GRX500_FSQM_OFSC) - 1);
	sw_owned(frame, owner);
	return frame;
}

static void sw_give(u32 frame)
{
	u32 ofsq = sw_get(GRX500_FSQM0, GRX500_FSQM_OFSQ);

	sw_set(GRX500_FSQM0, GRX500_FSQM_RAM + frame * 4, 0x7fff);
	sw_set(GRX500_FSQM0, GRX500_FSQM_RAM + (ofsq >> 16) * 4, frame);
	sw_set(GRX500_FSQM0, GRX500_FSQM_OFSQ, (ofsq & 0x7fff) | frame << 16);
	sw_set(GRX500_FSQM0, GRX500_FSQM_OFSC, sw_get(GRX500_FSQM0, GRX500_FSQM_OFSC) + 1);
	sw_owned(frame, SW_FREE);
}

/* The rest of the machine: n frames in all, given back in the order they were taken */
static void sw_others_have(u32 n)
{
	while (sw_has[SW_OTHERS] < n && sw_has[SW_FREE] > 1) {
		u32 at = (sw_old + sw_has[SW_OTHERS]) % SW_FRAMES;

		sw_others[at] = sw_take(SW_OTHERS);
	}
	while (sw_has[SW_OTHERS] > n) {
		sw_give(sw_others[sw_old]);
		sw_old = (sw_old + 1) % SW_FRAMES;
	}
}

static void sw_back(u32 addr)
{
	u32 frame = (addr - (u32)g_grx500_dp->pool_phys[GRX500_STANDARD_POOL]) / 0x800;

	if (frame >= SW_FRAMES - 1 || (sw_owner[frame] != SW_RING && sw_owner[frame] != SW_CHIP)) {
		violation("frame %u (%08x) comes back to the switch from the chip, which does not have it (owner %d)", frame, addr,
			  frame < SW_FRAMES ? sw_owner[frame] : -1);
		return;
	}
	sw_give(frame);
	sw_set(GRX500_DQM, SW_DQM(GRX500_DQM_CPU_BPRC), sw_get(GRX500_DQM, SW_DQM(GRX500_DQM_CPU_BPRC)) + 1);
}

static void __iomem *pd_at(u32 at) { return mdev->bar0 + PD_POOL + at * 4; }
static u32 pd_number(u32 at) { return (at * 4 - PD_FIRST) / PD_SIZE; }

/* The port and the chip, until none of them can go on */
static void sw_run(void)
{
	for (;;) {
		u32 given = sw_get(GRX500_DQM, SW_DQM(GRX500_DQM_CPU_DQPC)), place, frame, at = pd_free_first;

		if (!READ_ONCE(fw_dead) && pd_told && pd_ring != given && at != PD_NONE) {
			u32 addr = sw_get(GRX500_DQM, SW_DQM(GRX500_DQM_CPU_DESC) + pd_ring++ % SW_RING_SIZE * 16 + 8);

			pd_free_first = __raw_readl(pd_at(at) + PD_NEXT) & PD_NONE;
			__raw_writel(addr, pd_at(at) + PD_PAYLOAD);
			__raw_writel(0xee123456, pd_at(at) + PD_NEXT);
			__set_bit(pd_number(at), pd_used);
			sw_owned((addr - (u32)g_grx500_dp->pool_phys[GRX500_STANDARD_POOL]) / 0x800, SW_CHIP);
		} else if (sw_queue && (sw_get(GRX500_DQM, SW_DQM(GRX500_DQM_CPU_CFG)) & 1) && given - pd_ring < SW_RING_SIZE &&
			   sw_has[SW_FREE] > 1) {
			place = sw_get(GRX500_DQM, SW_DQM(GRX500_DQM_CPU_DPTR)) >> 16;
			frame = sw_take(SW_RING);
			sw_set(GRX500_DQM, SW_DQM(GRX500_DQM_CPU_DESC) + place * 16 + 8,
			       g_grx500_dp->pool_phys[GRX500_STANDARD_POOL] + frame * 0x800 + 0xc0);
			sw_set(GRX500_DQM, SW_DQM(GRX500_DQM_CPU_DPTR), (place + 1) % SW_RING_SIZE << 16 | 0x1f);
			sw_set(GRX500_DQM, SW_DQM(GRX500_DQM_CPU_DQPC), given + 1);
			sw_queue--;
		} else {
			return;
		}
	}
}

/* The machine goes on while the driver reads the list of the free frames */
static u32 sw_read(const void __iomem *reg)
{
	unsigned long flags, ram = (unsigned long)(g_grx500_dp->base[GRX500_FSQM0] + GRX500_FSQM_RAM);
	u32 val, others;

	spin_lock_irqsave(&sw_lock, flags);
	others = sw_has[SW_OTHERS];
	if ((unsigned long)reg - ram < SW_FRAMES * 4 && !(++sw_reads % 8) && others) {
		sw_others_have(others - 1);
		sw_others_have(others);
		sw_queue += arrivals;
		sw_run();
	}
	val = __raw_readl(reg);
	spin_unlock_irqrestore(&sw_lock, flags);
	return val;
}

static void sw_write(u32 val, void __iomem *reg)
{
	unsigned long flags, off = (unsigned long)reg - (unsigned long)g_grx500_dp->base[GRX500_DQM];
	unsigned long at = off - SW_DQM(0);
	int i;

	spin_lock_irqsave(&sw_lock, flags);
	if (off >= GRX500_DQM_CPU_PTR_RTN &&
	    off < GRX500_DQM_CPU_PTR_RTN + GRX500_CBM_CPU_PORTS * GRX500_CBM_CPU_PORT_STRIDE &&
	    (off - GRX500_DQM_CPU_PTR_RTN) % GRX500_CBM_CPU_PORT_STRIDE == 0) {
		sw_back(val);
	} else if (at == GRX500_DQM_CPU_PTR_RTN) {
		violation("buffer %08x returned through DirectConnect port %u instead of a CPU port (E82)", val, SW_PORT);
	} else {
		__raw_writel(val, reg);
		if (at == GRX500_DQM_CPU_DPTR) {	/* the port starts again: nobody knows any more what the chip had */
			for (i = 0; i < SW_FRAMES; i++)
				if (sw_owner[i] == SW_RING || sw_owner[i] == SW_CHIP)
					sw_owned(i, SW_LOST);
			pd_ring = 0;
		}
		if (at == GRX500_DQM_CPU_CFG)
			sw_run();
	}
	spin_unlock_irqrestore(&sw_lock, flags);
}

/*
 * DATA_PATH_INIT: the firmware makes a list of so many free descriptors (32 bytes each on the i29, 6.1.1.72). When it stops it
 * gives the head of this list with its last words.
 */
static void pd_start(u32 told)
{
	u32 i, free = sw_get(GRX500_FSQM0, GRX500_FSQM_OFSC);

	spin_lock_irq(&sw_lock);
	ml("FRAMES told=%u free=%u\n", told, free);
	if (!told || told > PD_MOST || (told > SW_RING_SIZE && free < told + 2048))
		violation("the chip may hold %u frames of a switch that has %u free", told, free);
	if (pd_ring)
		violation("the chip starts on a ring that goes on");
	pd_told = min(told, PD_MOST);
	for (i = 0; i < pd_told; i++)
		__raw_writel(0x5a000000 | (i + 1 < pd_told ? (PD_FIRST + (i + 1) * PD_SIZE) / 4 : PD_NONE),
			     mdev->bar0 + PD_POOL + PD_FIRST + i * PD_SIZE + PD_NEXT);
	pd_free_first = PD_FIRST / 4;
	pd_free_last = (PD_FIRST + (pd_told - 1) * PD_SIZE) / 4;
	sw_run();
	spin_unlock_irq(&sw_lock);
}

/* After a reset the memory of the chip says nothing any more */
static void pd_reset(void)
{
	spin_lock_irq(&sw_lock);
	pd_told = 0;
	pd_dues = 0;
	bitmap_zero(pd_used, PD_MOST);
	memset_io(mdev->bar0 + PD_POOL, 0xa5, PD_FIRST + PD_MOST * PD_SIZE);
	spin_unlock_irq(&sw_lock);
}

static void pd_free(u32 i)
{
	u32 at = (PD_FIRST + i * PD_SIZE) / 4;

	__raw_writel(PD_NONE, pd_at(at) + PD_NEXT);
	if (pd_free_first == PD_NONE)
		pd_free_first = at;
	else
		__raw_writel(at, pd_at(pd_free_last) + PD_NEXT);
	pd_free_last = at;
}

static bool sw_port_open(void) { return sw_get(GRX500_DQM, SW_DQM(GRX500_DQM_CPU_CFG)) & GRX500_DQM_CPU_CFG_DQREQ; }

/* The other order, which explains the losses of the i29 (T257): the descriptor is free, and the frame on its way to the switch */
static void pd_leave(void)
{
	u32 i;

	while (sw_port_open() && pd_dues < min(pd_early, SW_RING_SIZE) && !bitmap_empty(pd_used, PD_MOST)) {
		i = find_first_bit(pd_used, PD_MOST);
		pd_due[pd_dues++] = __raw_readl(pd_at((PD_FIRST + i * PD_SIZE) / 4) + PD_PAYLOAD);
		__clear_bit(i, pd_used);
		pd_free(i);
	}
}

static void pd_arrive(struct work_struct *work)
{
	spin_lock_irq(&sw_lock);
	while (pd_dues)
		sw_back(pd_due[--pd_dues]);
	spin_unlock_irq(&sw_lock);
}
static DECLARE_DELAYED_WORK(pd_arrives, pd_arrive);

/* n frames leave by air, from here and there. The last "late" ones are back in the switch, and the chip has not yet noted that */
static void pd_sent(u32 n, u32 late)
{
	u32 i = 0;

	while (n && !bitmap_empty(pd_used, PD_MOST)) {
		u32 at;

		i = find_next_bit(pd_used, PD_MOST, i + 7);
		if (i >= PD_MOST)
			i = find_first_bit(pd_used, PD_MOST);
		at = (PD_FIRST + i * PD_SIZE) / 4;
		sw_back(__raw_readl(pd_at(at) + PD_PAYLOAD));
		__clear_bit(i, pd_used);
		if (n-- > late)
			pd_free(i);
	}
}

static u32 pd_stop(void)
{
	u32 a, b, first = PD_FIRST / 4, size = PD_SIZE / 4;

	pd_sent(pd_late, pd_late);
	pd_leave();
	if (pd_dues && pd_after)
		schedule_delayed_work(&pd_arrives, msecs_to_jiffies(pd_after));
	a = find_first_bit(pd_used, PD_MOST);
	b = find_next_bit(pd_used, PD_MOST, a + 1);
	if (pd_bad == 1 && b < PD_MOST)
		__raw_writel(__raw_readl(pd_at(first + a * size) + PD_PAYLOAD), pd_at(first + b * size) + PD_PAYLOAD);
	else if (pd_bad == 2 && pd_free_first != PD_NONE)
		__raw_writel(pd_free_first, pd_at(pd_free_last) + PD_NEXT);
	else if (pd_bad == 3 && a < PD_MOST)
		__raw_writel(0x1000, pd_at(first + a * size) + PD_PAYLOAD);
	else if (pd_bad == 4) {
		/* Step 3 -EPROTO (-71) case A: out - had > SW_RING_SIZE */
		u32 dqpc = sw_get(GRX500_DQM, SW_DQM(GRX500_DQM_CPU_DQPC));

		sw_set(GRX500_DQM, SW_DQM(GRX500_DQM_CPU_DQPC), dqpc + 1);
	} else if (pd_bad == 5) {
		/* Step 3 -EPROTO (-71) case B: ring slot holds an already-free buffer */
		u32 rat = sw_get(GRX500_DQM, SW_DQM(GRX500_DQM_CPU_DPTR)) >> 16;
		u32 slot = (rat - 1) & (SW_RING_SIZE - 1);
		u32 free_frame = sw_get(GRX500_FSQM0, GRX500_FSQM_OFSQ) & 0x7fff;

		sw_set(GRX500_DQM, SW_DQM(GRX500_DQM_CPU_DESC) + slot * 16 + 8,
		       g_grx500_dp->pool_phys[GRX500_STANDARD_POOL] + free_frame * 0x800 + 0xc0);
	}
	return pd_free_first;
}

static void sw_init(void)
{
	struct grx500_datapath *dp = g_grx500_dp;
	u32 i;

	dp->pool_phys[GRX500_STANDARD_POOL] = 0x20000000;
	dp->pool_phys[GRX500_JUMBO_POOL] = 0x22000000;
	dp->pool_size[GRX500_STANDARD_POOL] = SW_FRAMES * 0x800;
	dp->pool_size[GRX500_JUMBO_POOL] = 0x100000;
	for (i = 0; i < SW_FRAMES; i++)
		sw_set(GRX500_FSQM0, GRX500_FSQM_RAM + i * 4, i >= SW_FRAMES - 2 ? 0x7fff : i + 1);
	sw_set(GRX500_FSQM0, GRX500_FSQM_OFSQ, (SW_FRAMES - 2) << 16);
	sw_set(GRX500_FSQM0, GRX500_FSQM_OFSC, SW_FRAMES - 1);
	sw_has[SW_FREE] = SW_FRAMES - 1;
	sw_owner[SW_FRAMES - 1] = SW_OWNERS;
	/* As after some traffic: the frames are no longer in order */
	for (i = 0; i < 4000; i++)
		sw_others[i] = sw_take(SW_OTHERS);
	for (i = 0; i < 4000; i++)
		sw_give(sw_others[i * 7 % 4000]);
	sw_others_have(300);
	dp->started = true;
}

/* The real functions, on these registers */
#pragma push_macro("__raw_readl")
#pragma push_macro("__raw_writel")
#undef __raw_readl
#undef __raw_writel
#define __raw_readl(reg)	sw_read(reg)
#define __raw_writel(val, reg)	sw_write(val, reg)
#include "dcdp_extract.h"
#pragma pop_macro("__raw_readl")
#pragma pop_macro("__raw_writel")

int grx500_dcdp_setup_tc(enum tc_setup_type type, void *type_data) { return -EOPNOTSUPP; }
int grx500_dcdp_register_radio(u32 ep, struct net_device *dev, u32 dst, u32 entries,
			       struct grx500_dcdp_port **out) { return -ENODEV; }
void grx500_dcdp_unregister_radio(struct grx500_dcdp_port *port) { }

/*
 * DW0 as the firmware reads it in DirectConnect mode (iwlwav ugw_8.4.2, mtlk_df_user.c, TX_DEV_SPEC_INFO_*): group flag
 * in bit 13, VAP in 12:8, group index in 5:0 or station ID in 7:0. A group frame without the flag is unicast to a
 * station for the firmware (0xff: none, so dropped: the broadcast blackout of the i29, patch 0010).
 */
static void dc_to_firmware(struct grx500_dcdp_port *port, u16 subif, const struct sk_buff *skb)
{
	int radio = port->ep_id & 1;
	bool mcf = subif & BIT(13);
	u32 vap = (subif >> 8) & 0x1f, sid = subif & 0xff;

	ml_frame("DCTX", radio, vap, mcf ? "mc" : "sid", mcf ? (subif & 0x3f) : sid, skb->data, skb->len);
	if (is_multicast_ether_addr(skb->data) && !mcf && !fw[radio].vap[vap & 15].client)
		violation("group frame %pM sent without the group flag (DW0 %#06x): unicast to station %u for the firmware",
			  skb->data, subif, sid);
	else if (!is_multicast_ether_addr(skb->data) && mcf)
		violation("unicast frame %pM sent with the group flag (DW0 %#06x)", skb->data, subif);
	else if (!mcf && (!fw[radio].sta[sid].added || fw[radio].sta[sid].vap != vap))
		violation("frame for station %u through VAP %d.%u", sid, radio, vap);
	fw_client_frame(radio, vap, sid, mcf, skb->data);
}

/*
 * The queue of the switch towards the chip, one for both bands. As read in the vendor's source, it takes a frame when less
 * than 32 wait, and a green one, which only grx500_dcdp_xmit_copy() sends, when less than 144 do. The switch says nothing of
 * what it drops. The command "queue <n>" lets n frames of others wait there, and the chip takes none until the next command.
 * -1: it is never full.
 */
static int dc_waiting = -1;

static bool dc_queue(int room)
{
	if (dc_waiting < 0)
		return true;
	return dc_waiting < room && ++dc_waiting;
}

int grx500_dcdp_xmit(struct grx500_dcdp_port *port, u16 subif, struct sk_buff *skb)
{
	if (dc_queue(32))
		dc_to_firmware(port, subif, skb);
	dev_consume_skb_any(skb);
	return 0;
}

/* Where 144 stands in the real one, and what it does at that point: ../../datapath/test */
int grx500_dcdp_xmit_copy(struct grx500_dcdp_port *port, u16 subif, const struct sk_buff *skb, const u8 *dest)
{
	struct sk_buff *copy;

	if (!dc_queue(144))
		return -ENOSPC;
	copy = skb_copy(skb, GFP_ATOMIC);
	if (!copy)
		return -EBUSY;
	memcpy(copy->data, dest, ETH_ALEN);
	dc_to_firmware(port, subif, copy);
	dev_consume_skb_any(copy);
	return 0;
}

static void dc_receive(u32 port, u16 subif, const u8 *frame, u32 len)
{
	u8 *data = kzalloc(len + GRX500_PMAC_SIZE, GFP_KERNEL);
	struct net_device *ndev;
	struct sk_buff *skb;

	if (!data)
		return;
	data[2] = port << 4;
	data[4] = subif >> 8;
	data[5] = subif;
	memcpy(data + GRX500_PMAC_SIZE, frame, len);
	local_bh_disable();
	ndev = grx500_dcdp_rx_netdev(g_grx500_dp, data, len + GRX500_PMAC_SIZE);
	ml("DCRX %s\n", IS_ERR(ndev) ? "kept from everybody" : ndev ? ndev->name : "dropped");
	if (IS_ERR(ndev))
		ndev = NULL;
	if (ndev)
		fw_heard(wave600_ndev_to_vif(ndev)->radio->radio_idx, subif & 0xff);
	skb = ndev ? dev_alloc_skb(len + 2) : NULL;
	if (skb) {
		skb_reserve(skb, 2);
		skb_put_data(skb, frame, len);
		skb->protocol = eth_type_trans(skb, ndev);
		ndev->stats.rx_packets++;
		netif_rx(skb);
	}
	local_bh_enable();
	kfree(data);
}

/* Without its channel or its UMT the port moves no received frame: every client associates, none has a network */
static int dc_port_state(void)
{
	struct grx500_dcdp_port *port = mdev->dcdp_port;
	bool on = dma1tx.regs[DMA_CCTRL] & DMA_CCTRL_ON;

	if (!port)
		return -EINVAL;
	ml("PORT resets=%u open=%d on=%d ring=%d irq=%#x umt=%d\n", dc_chan_resets, port->dma_ch_open, on,
	   dma1tx.regs[DMA_CDBA] == dc_chan.desc_phys && dma1tx.regs[DMA_CDLEN] == dc_chan.desc_len,
	   dma1tx.regs[DMA_CIE], umt_enabled);
	if (!on || !port->dma_ch_open || !umt_enabled)
		violation("switch port dead: channel %d, open %d, UMT %d", on, port->dma_ch_open, umt_enabled);
	return 0;
}

/*
 * Frames received by the firmware and handed to the DMA1-TX channel, which has read the descriptors (OWN cleared) but
 * not yet the frames: it prefetches descriptors (dma-lab-cnt). A receive buffer the driver returns now is filled again
 * before the switch has its frame, so the switch forwards another one (patch 0013).
 */
#define PREFETCHED	8
static int dc_prefetch(void)
{
	struct grx500_dcdp_port *port = mdev->dcdp_port;
	void __iomem *returned = mdev->dma.rx.in_cntr;
	u32 *ring, before, cleared = 0;
	typeof(port->rx_out) saved;
	int i;

	if (!port)
		return -EINVAL;
	ring = kcalloc(PREFETCHED, 16, GFP_KERNEL);
	if (!ring)
		return -ENOMEM;
	for (i = 0; i < PREFETCHED; i++)
		ring[i * 4 + 2] = 0x30000000 | 1500;	/* first and last part of a frame, no OWN (bit 31) */
	before = __raw_readl(returned);
	__raw_writel(0, returned);
	saved = port->rx_out;
	port->rx_out.entries = PREFETCHED;
	port->rx_out.virt = (__force typeof(port->rx_out.virt))ring;
	fw_poll();
	port->rx_out = saved;
	for (i = 0; i < PREFETCHED; i++)
		cleared += !ring[i * 4 + 2];
	ml("PREFETCH returned=%u cleared=%u\n", __raw_readl(returned), cleared);
	if (__raw_readl(returned) || cleared)
		violation("%u receive buffers returned before the switch has read their frames", __raw_readl(returned));
	__raw_writel(before, returned);
	kfree(ring);
	return 0;
}

#include "event_extract.h"

/* The last words of the firmware: APP_FATAL */
static u32 stops;

static void fw_crash(void)
{
	struct {
		struct wave600_umi_msg_hdr hdr;
		struct wave600_umi_mac_event ev;
	} __packed words = { .ev.event_id = cpu_to_le32(4), .ev.core_num = cpu_to_le32(2) };
	unsigned long flags;

	WRITE_ONCE(fw_dead, true);
	if (dc) {
		spin_lock_irqsave(&sw_lock, flags);
		words.ev.first_free_pd = cpu_to_le32(pd_stop());
		spin_unlock_irqrestore(&sw_lock, flags);
	}
	wave600_mac_event(mdev, (const u8 *)&words, sizeof(words));
}

/* The upper processor looks at its word each time it wakes up. With bit 0 it stops, as by any other of its assertions (6.1.1.72) */
static void fw_look(struct work_struct *work);
static DECLARE_DELAYED_WORK(fw_idle, fw_look);

static bool fw_any_client(void)
{
	return READ_ONCE(mdev->radios[0].client) || READ_ONCE(mdev->radios[1].client);
}

static void fw_look(struct work_struct *work)
{
	/* Elsewhere they wait until the test reads the log: a client waits for its own (wave600_dma_mgmt_left()) */
	if (fw_any_client())
		fw_frames_leave();
	if (!READ_ONCE(fw_dead) && wave600_read32(mdev, WAVE600_SHARED_RAM_BASE + CONTROL + 8) & BIT(0)) {
		if (dc) {
			unsigned long flags;
			u32 cfg;

			spin_lock_irqsave(&sw_lock, flags);
			cfg = sw_get(GRX500_DQM, SW_DQM(GRX500_DQM_CPU_CFG));
			spin_unlock_irqrestore(&sw_lock, flags);
			if (umt_enabled || (cfg & 1))
				violation("the chip is asked to stop while UMT (%d) or DQM DQREQ (%#x) is active (E82)",
					  umt_enabled, cfg);
		}
		stops++;
		fw_crash();
	} else if (dc && !READ_ONCE(fw_dead)) {
		bool open;

		spin_lock_irq(&sw_lock);
		open = sw_port_open() && pd_early;
		if (open)
			pd_leave();
		spin_unlock_irq(&sw_lock);
		if (!open)
			pd_arrive(NULL);
	}
	schedule_delayed_work(&fw_idle, msecs_to_jiffies(20));
}

/* ------------------------------------------------------------------ */
/* Controls                                                            */
/* ------------------------------------------------------------------ */

static int cmd_radar(const char *radio)
{
	u8 r;

	if (kstrtou8(radio, 0, &r) || r > 1)
		return -EINVAL;
	mutex_lock(&mock_lock);
	fw_radar(r);
	mutex_unlock(&mock_lock);
	return 0;
}

/*
 * A Wi-Fi 6 client puts as many kinds of traffic (TIDs) in one A-MPDU as the access point says it takes. The chip can take several,
 * but the i29's firmware 6.1.1.72 (read on 2026-12-24) leaves that off for every client: its STA_ADD clears the bits in the client's
 * capabilities and writes "0 TIDs" in the station table. Such a frame is then an error of the block that answers the clients, and
 * APP_FATAL on the lower processor of the radio: AutoResponse.c, line 170 (file 18, group 4).
 */
static int cmd_mix(const char *radio, const char *station)
{
	u8 r, sid, tids;

	if (kstrtou8(radio, 0, &r) || r > 1 || kstrtou8(station, 0, &sid) || sid >= MOCK_SIDS)
		return -EINVAL;
	mutex_lock(&mock_lock);
	tids = fw[r].sta[sid].added ? fw[r].vap[fw[r].sta[sid].vap].tids : 0;
	ml("MIX %u sid=%u tids=%u\n", r, sid, tids);
	if (gen6b && tids > 1)
		violation("a frame with %u TIDs from station %u.%u: firmware assert 170/18/4", tids, r, sid);
	mutex_unlock(&mock_lock);
	if (gen6b && tids > 1)
		fw_crash();
	return 0;
}

/* A frame without data: a sleeping client shows with it that it is still there. The driver never sees it */
static int cmd_empty(const char *radio, const char *station)
{
	u8 r, sid;

	if (kstrtou8(radio, 0, &r) || r > 1 || kstrtou8(station, 0, &sid) || sid >= MOCK_SIDS)
		return -EINVAL;
	fw_heard(r, sid);
	return 0;
}

static int cmd_level(char **tok)
{
	int i, v;
	u8 sid;

	if (kstrtou8(tok[1], 0, &sid))
		return -EINVAL;
	for (i = 0; i < 4; i++) {
		if (kstrtoint(tok[2 + i], 0, &v))
			return -EINVAL;
		fw_level[sid][i] = v;
	}
	return 0;
}

/* What the data path does with a client that it has found: the entry must not become the one of another client meanwhile */
static int cmd_hold(const char *radio, const char *station, const char *time)
{
	struct wave600_station *sta;
	struct wave600_vif *vif;
	u8 r, sid, mac[ETH_ALEN];
	u32 ms, i;

	if (kstrtou8(radio, 0, &r) || r > 1 || kstrtou8(station, 0, &sid) || kstrtou32(time, 0, &ms))
		return -EINVAL;
	rcu_read_lock_bh();
	for (i = 0; i < WAVE600_MAX_STATIONS; i++)
		if (mdev->radios[r].stations[i].valid && mdev->radios[r].stations[i].sid == sid)
			break;
	if (i == WAVE600_MAX_STATIONS) {
		rcu_read_unlock_bh();
		return -ENOENT;
	}
	sta = &mdev->radios[r].stations[i];
	vif = sta->vif;
	ether_addr_copy(mac, sta->mac);
	ml("HOLD %u sid=%u\n", r, sid);
	while (ms--) {
		mdelay(1);
		if (READ_ONCE(sta->vif) != vif || READ_ONCE(sta->sid) != sid || !ether_addr_equal(sta->mac, mac)) {
			violation("the entry of client %u.%u changes under the data path, which still sends to it", r, sid);
			break;
		}
	}
	rcu_read_unlock_bh();
	ml("HELD %u sid=%u\n", r, sid);
	return 0;
}

/* What the switch and the chip do with their frames */
static int cmd_frames(const char *what, const char *number)
{
	u32 n;

	if (!dc || kstrtou32(number, 0, &n) || n > SW_FRAMES)
		return -EINVAL;
	spin_lock_irq(&sw_lock);
	if (!strcmp(what, "load"))
		sw_queue = n;
	else if (!strcmp(what, "sent"))
		pd_sent(n, 0);
	else if (!strcmp(what, "others"))
		sw_others_have(n);
	else
		for (n = 0; n < SW_FRAMES; n++)
			if (sw_owner[n] == SW_LOST)
				sw_give(n);
	sw_run();
	spin_unlock_irq(&sw_lock);
	return 0;
}

/*
 * late <busy>: the real message queue (real_ipc.c), on a chip of its own that answers when we want. The first request gets no
 * answer within its time, a second one is asked, then comes the answer to the first, then the one to the second. <busy>: the
 * other slot is taken, so that the second request goes to the one of the first. The log says what each of the two got.
 */
int real_ipc_request(struct wave600_dev *w, u16 id, void *cfm, size_t len, unsigned long ms);
void real_ipc_read(struct wave600_dev *w);

#define LATE_FIRST	0x0441
#define LATE_SECOND	0x0442

struct late_request {
	struct work_struct work;
	struct wave600_dev *w;
	int ret;
	u8 got[8];
};

static void late_request_fn(struct work_struct *work)
{
	struct late_request *l = container_of(work, struct late_request, work);

	l->ret = real_ipc_request(l->w, LATE_SECOND, l->got, sizeof(l->got), 3000);
}

static void late_answer(struct wave600_dev *w, u32 slot, u16 id, u8 value)
{
	void __iomem *at = w->bar0 + w->ipc.man_req_offset + slot * w->ipc.man_req_slot_size;
	struct wave600_umi_msg_hdr hdr = { .msg_id = (__force u16)cpu_to_le16(id) };
	u8 body[8];

	memset(body, value, sizeof(body));
	wave600_pas_put(at, &hdr, sizeof(hdr));
	wave600_pas_put(at + sizeof(hdr), body, sizeof(body));
	wave600_write32(w, w->ipc.ind_offset + w->ipc.ind_idx * 4, wave600_msg_to_descr(WAVE600_MSG_TYPE_MAN_REQ, slot, 0, 0));
	wave600_write32(w, WAVE600_GEN6B_MBOX_COUNT, 1);
	real_ipc_read(w);
}

static int cmd_late(const char *busy)
{
	struct wave600_dev *w = kzalloc(sizeof(*w), GFP_KERNEL);
	struct late_request *second = kzalloc(sizeof(*second), GFP_KERNEL);
	void *bar = kzalloc(BAR_SIZE, GFP_KERNEL);
	u8 got[8] = { };
	int i, slot, ret = -ENOMEM;

	if (!w || !second || !bar)
		goto out;
	w->dev = mdev->dev;
	w->bar0 = (void __iomem __force *)bar;
	w->bar0_len = BAR_SIZE;
	w->gen6b = true;
	w->state = W600_STATE_RUNNING;
	init_waitqueue_head(&w->ipc_slot_wait);
	spin_lock_init(&w->ipc.lock);
	spin_lock_init(&w->ipc.ind_lock);
	w->ipc.wdev = w;
	w->ipc.req_offset = 0x1000;
	w->ipc.ind_offset = 0x1100;
	w->ipc.man_req_offset = 0x2000;
	w->ipc.req_num = w->ipc.ind_num = 16;
	w->ipc.man_req_num = MOCK_SLOTS;
	w->ipc.man_req_slot_size = WAVE600_GEN6B_MAN_SLOT;

	ret = real_ipc_request(w, LATE_FIRST, got, sizeof(got), 50);
	ml("LATE first %d\n", ret);
	w->ipc.cmds[1].in_use = *busy == '1';
	second->w = w;
	INIT_WORK(&second->work, late_request_fn);
	schedule_work(&second->work);
	for (i = 0, slot = -1; i < 100 && slot < 0; i++) {
		msleep(10);
		for (slot = MOCK_SLOTS - 1; slot >= 0; slot--)
			if (READ_ONCE(w->ipc.cmds[slot].in_use) && w->ipc.cmds[slot].req_id == LATE_SECOND)
				break;
	}
	msleep(50);
	late_answer(w, 0, LATE_FIRST, 0xaa);
	msleep(100);
	if (slot >= 0)
		late_answer(w, slot, LATE_SECOND, 0xbb);
	flush_work(&second->work);
	ml("LATE slot %d second %d %02x first %02x\n", slot, second->ret, second->got[0], got[0]);
	ret = 0;
out:
	kfree(bar);
	kfree(second);
	kfree(w);
	return ret;
}

static ssize_t cmd_write(struct file *f, const char __user *ub, size_t n, loff_t *pos)
{
	char *b = memdup_user_nul(ub, n), *tok[6] = { }, *s;
	u8 *frame = NULL;
	u32 a[3] = { }, len = 0;
	int i = 0, ret = n;

	if (IS_ERR(b))
		return PTR_ERR(b);
	s = strim(b);
	while (i < 6 && (tok[i] = strsep(&s, " ")))
		i++;
	if (i > 1 && strcmp(tok[0], "signal") && strcmp(tok[0], "queue") && strcmp(tok[0], "radar") && strcmp(tok[0], "mix") &&
	    strcmp(tok[0], "empty") && strcmp(tok[0], "hold") && strcmp(tok[0], "level") && strcmp(tok[0], "load") &&
	    strcmp(tok[0], "sent") && strcmp(tok[0], "others") && strcmp(tok[0], "found") && strcmp(tok[0], "late")) {
		int k;

		for (k = 1; k < i - 1 && k <= 3; k++)
			if (kstrtou32(tok[k], 0, &a[k - 1]))
				goto bad;
		len = strlen(tok[i - 1]) / 2;
		frame = kmalloc(len + 1, GFP_KERNEL);
		if (!frame || hex2bin(frame, tok[i - 1], len))
			goto bad;
	}
	if (!strcmp(tok[0], "signal") && i == 2)
		ret = kstrtoint(tok[1], 0, &rx_signal) ?: n;
	else if (!strcmp(tok[0], "queue") && i == 2)
		ret = kstrtoint(tok[1], 0, &dc_waiting) ?: n;
	else if (!strcmp(tok[0], "radar") && i == 2)
		ret = cmd_radar(tok[1]) ?: n;
	else if (!strcmp(tok[0], "mix") && i == 3)
		ret = cmd_mix(tok[1], tok[2]) ?: n;
	else if (!strcmp(tok[0], "empty") && i == 3)
		ret = cmd_empty(tok[1], tok[2]) ?: n;
	else if (!strcmp(tok[0], "hold") && i == 4)
		ret = cmd_hold(tok[1], tok[2], tok[3]) ?: n;
	else if (!strcmp(tok[0], "late") && i == 2)
		ret = cmd_late(tok[1]) ?: n;
	else if (!strcmp(tok[0], "level") && i == 6)
		ret = cmd_level(tok) ?: n;
	else if ((!strcmp(tok[0], "load") || !strcmp(tok[0], "sent") || !strcmp(tok[0], "others") || !strcmp(tok[0], "found")) && i == 2)
		ret = cmd_frames(tok[0], tok[1]) ?: n;
	else if (!strcmp(tok[0], "rx") && i == 5)
		fw_receive(false, false, a[0], a[1], a[2], frame, len);
	else if (!strcmp(tok[0], "rxm") && i == 4)
		fw_receive(true, false, a[0], a[1], 0, frame, len);
	else if (!strcmp(tok[0], "rxe") && i == 4)
		fw_receive(true, true, a[0], a[1], 0, frame, len);
	else if (!strcmp(tok[0], "dc") && i == 4)
		dc_receive(a[0], a[1], frame, len);
	else if (!strcmp(tok[0], "crash"))
		fw_crash();
	else if (!strcmp(tok[0], "hang"))
		WRITE_ONCE(fw_dead, true);
	else if (!strcmp(tok[0], "prefetch"))
		ret = dc_prefetch() ?: n;
	else if (!strcmp(tok[0], "port"))
		ret = dc_port_state() ?: n;
	else
bad:		ret = -EINVAL;
	kfree(frame);
	kfree(b);
	return ret;
}

static const struct file_operations cmd_fops = { .owner = THIS_MODULE, .write = cmd_write };

static int log_show(struct seq_file *m, void *v)
{
	fw_frames_leave();
	spin_lock_irq(&mlog_lock);
	seq_write(m, mlog, mlog_len);
	mlog_shown = mlog_len;
	spin_unlock_irq(&mlog_lock);
	return 0;
}

static int log_open(struct inode *i, struct file *f) { return single_open_size(f, log_show, NULL, MLOG_SIZE); }

static int log_release(struct inode *i, struct file *f)
{
	/* Only what was read: a line written since then comes with the next reading */
	spin_lock_irq(&mlog_lock);
	mlog_len -= mlog_shown;
	memmove(mlog, mlog + mlog_shown, mlog_len);
	mlog_shown = 0;
	spin_unlock_irq(&mlog_lock);
	return single_release(i, f);
}

static const struct file_operations log_fops = {
	.owner = THIS_MODULE, .open = log_open, .read = seq_read, .release = log_release,
};

/* As wave600_pci.c */
static void telemetry_fn(struct work_struct *w)
{
	wave600_stats_update_telemetry(mdev);
	if (mdev->state == W600_STATE_RUNNING)
		schedule_delayed_work(&mdev->telemetry_work, msecs_to_jiffies(1000));
}

static void mock_chi(struct wave600_dev *w)
{
	struct wave600_chi_ring *r[] = { &w->chi.basic.tx_ring, &w->chi.basic.rx_ring,
					 &w->chi.basic.mang_tx_ring, &w->chi.basic.mang_rx_ring };
	/* The chip has RX_IN_HD_ACCUM_ADD (0xc8) just before TX_IN_HD_ACCUM_ADD (0xcc): one UMT writes both */
	static const u32 in_counter[] = { 4, 0, 0xc, 8 };
	int i;

	for (i = 0; i < 4; i++) {
		u32 other = RING_REGS + 0x40 + i * 0x10;

		r[i]->in_counter_addr = RING_REGS + in_counter[i];
		r[i]->in_status_addr = other;
		r[i]->out_counter_addr = other + 4;
		r[i]->out_status_addr = other + 8;
	}
	w->chi.basic.rd_pool = (struct wave600_chi_rd_pool){
		.pool_base_addr = RD_POOL, .rd_size = 16, .bd_index_offset = 4,
		.num_rds = gen6b && dc ? 20480 : 64,	/* 20480 on the i29 */
		.num_mgt_rds = 16,
	};
	if (gen6b) {
		w->chi_pd_max = PD_MOST;
		w->chi_pd = (struct wave600_chi_pd_pool_gen6b){
			.pool_base_addr = PD_POOL, .data_pd_pool_offset = PD_FIRST, .pd_size = PD_SIZE, .payload_offset = PD_PAYLOAD,
			.next_pd_ptr_offset = PD_NEXT, .next_pd_ptr_mask = PD_NONE, .max_num_pds = PD_MOST,
		};
		w->chi.mips_control_ext.desc_location = CONTROL;
	}
}

/* debugfs temp1...: what a program that reads tempN_input gets; pvt_temp: what the sensor of the chip measures */
#include <linux/hwmon.h>
#include "hwmon_extract.h"

static int temp_get(void *data, u64 *val)
{
	long t = 0;
	int ret = wave600_hwmon_read(&mpdev->dev, hwmon_temp, hwmon_temp_input, (long)data, &t);

	*val = t;
	return ret;
}
DEFINE_DEBUGFS_ATTRIBUTE(temp_fops, temp_get, NULL, "%lld\n");

/* The test kernel has no hwmon */
struct device *devm_hwmon_device_register_with_info(struct device *dev, const char *name, void *drvdata, const struct hwmon_chip_info *chip,
						    const struct attribute_group **extra)
{
	return ERR_PTR(-ENODEV);
}

static int fw_stats_show(struct seq_file *m, void *v)
{
	ssize_t (*show)(struct wave600_dev *wdev, char *buf) = m->private;
	char *page = (char *)get_zeroed_page(GFP_KERNEL);
	ssize_t n = page ? show(mdev, page) : -ENOMEM;

	if (n > 0)
		seq_write(m, page, n);
	free_page((unsigned long)page);
	return n < 0 ? n : 0;
}
static int fw_stats_open(struct inode *i, struct file *f) { return single_open_size(f, fw_stats_show, i->i_private, 2 * PAGE_SIZE); }
static const struct file_operations fw_stats_fops = {
	.owner = THIS_MODULE, .open = fw_stats_open, .read = seq_read, .release = single_release,
};

#include "probe_extract.h"

static void diag_fn(struct work_struct *w) { }

static void mock_free(void)
{
	kfree((void __force *)mdev->bar0);
	kfree(mdev);
	platform_device_unregister(mpdev);
	vfree((void __force *)g_grx500_dp->base[GRX500_DQM]);
	vfree((void __force *)g_grx500_dp->base[GRX500_FSQM0]);
	kfree(g_grx500_dp);
	vfree(mlog);
}

static int __init mock_init(void)
{
	int i, ret;

	mlog = vzalloc(MLOG_SIZE);
	g_grx500_dp = kzalloc(sizeof(*g_grx500_dp), GFP_KERNEL);
	mdev = kzalloc(sizeof(*mdev), GFP_KERNEL);
	mpdev = platform_device_register_simple("wave600_mock", -1, NULL, 0);
	if (!mlog || !g_grx500_dp || !mdev || IS_ERR(mpdev))
		return -ENOMEM;
	ret = dma_coerce_mask_and_coherent(&mpdev->dev, DMA_BIT_MASK(32));
	if (ret)
		return ret;
	mutex_init(&g_grx500_dp->dcdp_lock);
	g_grx500_dp->base[GRX500_DQM] = (void __iomem __force *)vzalloc(0x30000);
	g_grx500_dp->base[GRX500_FSQM0] = (void __iomem __force *)vzalloc(0x100000);
	if (!g_grx500_dp->base[GRX500_DQM] || !g_grx500_dp->base[GRX500_FSQM0])
		return -ENOMEM;
	sw_init();
	mdev->dev = &mpdev->dev;
	mdev->gen6b = gen6b;
	mdev->chip_id = gen6b ? 0x0910 : 0x0900;
	mdev->bar0 = (void __iomem __force *)kzalloc(BAR_SIZE, GFP_KERNEL);
	mdev->bar0_len = BAR_SIZE;
	mdev->ipc.irq_enabled = true;
	strscpy(mdev->fw_version, "mock", sizeof(mdev->fw_version));
	INIT_DELAYED_WORK(&mdev->telemetry_work, telemetry_fn);
	INIT_DELAYED_WORK(&mdev->diag_work, diag_fn);
	spin_lock_init(&mdev->ipc.lock);
	mdev->ipc.man_req_num = MOCK_SLOTS;
	mock_cal(&mdev->cal);
	ret = wave600_sta_init(mdev);
	if (ret)
		return ret;
	wave600_recovery_init(mdev);
	mock_chi(mdev);
	ret = wave600_dma_init(mdev);
	for (i = 0; dc && i < 2; i++) {	/* what grx500_dcdp_register_radio() does */
		g_grx500_dp->dcdp_ports[i].ep_id = GRX500_DCDP_EP_WLAN0 + i;
		g_grx500_dp->dcdp_ports[i].active = true;
		g_grx500_dp->dcdp_ports[i].tmu_port = SW_PORT;
		g_grx500_dp->dcdp_ports[i].tx_in.entries = SW_RING_SIZE;
		mdev->radios[i].dcdp_port = &g_grx500_dp->dcdp_ports[i];
	}
	mdev->dcdp_port = mdev->radios[0].dcdp_port;
	if (dc) {
		g_grx500_dp->dev = dma1tx.dev = mdev->dev;
		g_grx500_dp->dcdp_ports[1].shared_res = true;
		dma_chan_desc_hw_cfg(&dc_chan, dc_chan.desc_phys, dc_chan.desc_len);
		umt_enabled = true;
		grx500_dcdp_reset_dqm_cpu_port(g_grx500_dp, SW_PORT);
		ret = ret ?: ltq_dma_chan_on(0);
		g_grx500_dp->dcdp_ports[0].dma_ch_open = true;
	}
	ret = ret ?: wave600_dma_post_rx_pool(mdev);
	if (ret) {	/* the driver gives back what it has, as after err_dma of wave600_pci.c */
		wave600_recovery_cleanup(mdev);
		wave600_hw_reset(mdev);
		wave600_dma_cleanup(mdev);
		mock_free();
		return ret;
	}
	ret = wave600_dma_data_path_start(mdev);
	if (ret)
		return ret;
	/* probe order of wave600_pci.c */
	if (gen6b && wave600_stats_init(mdev))
		return -ENOMEM;
	ret = wave600_cfg80211_init(mdev);
	if (ret)
		return ret;
	for (i = 0; i < 2; i++)
		fw_band_caps(i, mdev->radios[i].wiphy->bands[i ? NL80211_BAND_5GHZ : NL80211_BAND_2GHZ]);
	wave600_dma_attach(mdev);
	if (fail_probe) {	/* as if wave600_cal_init() had failed */
		fail_boot = fail_probe == 2 ? 9 : 0;
		fw_crash();
		if (fail_probe == 2)
			msleep(1000);
		ret = wave600_probe_failed(mdev, -EIO);
		mock_free();
		return ret;
	}
	mdir = debugfs_create_dir("wave600_mock", NULL);
	debugfs_create_file("log", 0400, mdir, NULL, &log_fops);
	debugfs_create_file("cmd", 0200, mdir, NULL, &cmd_fops);
	debugfs_create_u32("errors", 0400, mdir, &merrors);
	debugfs_create_u32("answer_ms", 0600, mdir, &answer_ms);
	debugfs_create_u32("stats_ms", 0600, mdir, &stats_ms);
	debugfs_create_u32("boot_ms", 0600, mdir, &boot_ms);
	debugfs_create_u32("waiting", 0400, mdir, &waiting);
	debugfs_create_u32("fail_wmm", 0600, mdir, &fail_wmm);
	debugfs_create_u32("fail_boot", 0600, mdir, &fail_boot);
	debugfs_create_u32("lose_stats", 0600, mdir, &lose_stats);
	debugfs_create_u32("refuse_chan", 0600, mdir, &refuse_chan);
	debugfs_create_u32("refuse_csa", 0600, mdir, &refuse_csa);
	debugfs_create_u32("lose_chan", 0600, mdir, &lose_chan);
	debugfs_create_u32("lose_power", 0600, mdir, &lose_power);
	debugfs_create_u32("lose_poll", 0600, mdir, &lose_poll);
	debugfs_create_u32("late_radar", 0600, mdir, &late_radar);
	debugfs_create_u32("refuse_reports", 0600, mdir, &refuse_reports);
	debugfs_create_u32("refuse_sta", 0600, mdir, &refuse_sta);
	debugfs_create_u32("mute_beacon", 0600, mdir, &mute_beacon);
	debugfs_create_u32("crash_at", 0600, mdir, &crash_at);
	debugfs_create_u32("sids0", 0400, mdir, &sids_out[0]);
	debugfs_create_u32("sids1", 0400, mdir, &sids_out[1]);
	debugfs_create_u32("hold", 0600, mdir, &hold);
	debugfs_create_u32("mgmt_waiting", 0400, mdir, &mdev->dma.mgmt_tx_waiting);
	debugfs_create_u32("mgmt_full", 0400, mdir, &mdev->dma.mgmt_tx_full);
	debugfs_create_u32("mgmt_lost", 0400, mdir, &mdev->dma.mgmt_tx_lost);
	debugfs_create_u32("mgmt_unknown", 0400, mdir, &mdev->dma.mgmt_tx_unknown);
	if (gen6b) {
		debugfs_create_file("fw_stats", 0400, mdir, wave600_gen6b_stats_show, &fw_stats_fops);
		debugfs_create_file("fw_drops", 0400, mdir, wave600_gen6b_drops_show, &fw_stats_fops);
	}
	debugfs_create_u32("rx_buffers", 0400, mdir, &mdev->dma.rx_buf_num);
	debugfs_create_u32("frames_free", 0400, mdir, &sw_has[SW_FREE]);
	debugfs_create_u32("frames_chip", 0400, mdir, &sw_has[SW_CHIP]);
	debugfs_create_u32("frames_ring", 0400, mdir, &sw_has[SW_RING]);
	debugfs_create_u32("frames_lost", 0400, mdir, &sw_has[SW_LOST]);
	debugfs_create_u32("frames_told", 0400, mdir, &pd_told);
	debugfs_create_u32("stops", 0400, mdir, &stops);
	debugfs_create_u32("arrivals", 0600, mdir, &arrivals);
	debugfs_create_u32("pd_late", 0600, mdir, &pd_late);
	debugfs_create_u32("pd_early", 0600, mdir, &pd_early);
	debugfs_create_u32("pd_after", 0600, mdir, &pd_after);
	debugfs_create_u32("pd_bad", 0600, mdir, &pd_bad);
	debugfs_create_u32("pvt_temp", 0600, mdir, &pvt_temp);
	platform_set_drvdata(mpdev, mdev);
	for (i = 0; i < 6; i++) {
		char name[8];

		snprintf(name, sizeof(name), "temp%d", i + 1);
		if (wave600_hwmon_visible(mdev, hwmon_temp, hwmon_temp_input, i))
			debugfs_create_file(name, 0400, mdir, (void *)(long)i, &temp_fops);
	}
	schedule_delayed_work(&mdev->telemetry_work, msecs_to_jiffies(1000));
	schedule_delayed_work(&fw_idle, 0);
	wave600_recovery_sysfs_create(mdev);
	pr_info("wave600_mock: ready (gen6b %d, dc %d, ring register 0x%px)\n", gen6b, dc, mdev->bar0 + RING_REGS);
	return 0;
}

static void __exit mock_exit(void)
{
	debugfs_remove(mdir);
	cancel_delayed_work_sync(&fw_idle);
	cancel_delayed_work_sync(&pd_arrives);
	cancel_delayed_work_sync(&beacon_time);
	wave600_driver_removed(mdev);
	cancel_delayed_work_sync(&beacon_time);
	mock_free();
}

module_init(mock_init);
module_exit(mock_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("wave600 driver on a fake firmware (test only)");
