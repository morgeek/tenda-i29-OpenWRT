/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * A WAV600 revision B ("gen6b", chip 0x0910) for QEMU: enough of the chip and of its firmware to run MaxLinear's driver without
 * the hardware. The firmware files are loaded by the driver and ignored here: what answers is fw_*() below.
 *
 * Register addresses: MaxLinear's headers (HwRegs/WAVE600B), computed by the compiler for the i29. Memory map, queue sizes, counter
 * addresses, boot strap and answer time: the i29's own boot log (docs/history/STOCK_WIFI_REFERENCE_2026-12-17.md).
 *
 * -device wave600b            the first PCIe link, with the chip behind it
 * -device wave600b,aux=on     the second link: chip identifier 0
 * Environment: WAVE_LOG=file  every message between the driver and the firmware
 *              WAVE_RDS=n     receive descriptors announced (default 20480, as on the i29)
 *              WAVE_FW=i29    the interface of the i29's own firmware (6.1.1.72), for the driver wave600_wifi. Without it, the one
 *                             of MaxLinear's 2025 firmware, for its driver.
 *              WAVE_INTERF_MS=n   time between two samples of the interferer detection (default 1000; about 6300 on the i29), 0: none
 *              WAVE_RADAR_MS=n    a radar, n ms after a radio has taken a radar channel for its networks (default: none ever comes)
 *              WAVE_STA=list  a station joins these networks one after the other, then sends ARP and a ping to 192.168.7.1:
 *                             "Guests;Home:password;5/Home:password" (WPA2 when there is a password, 5/ for the 5 GHz radio).
 *                             The keys of the handshake must be those that the driver gives to the chip.
 *              WAVE_STAYS=1   the station does not leave the last network of the list: it sleeps there, with an empty frame every 2 s,
 *                             which only the chip sees (POLL_CLIENT)
 *              WAVE_ANSWER_MS=n   time that the firmware takes for each request, one after the other (default 0: at once)
 *              WAVE_CROWD=n   n more stations on each radio (at most 128), on its first open network: they come together, ask for
 *                             192.168.7.1 (ARP), and stay. One that is sent away comes back
 */
#include "qemu/osdep.h"
#include "qemu/log.h"
#include "qemu/module.h"
#include "qemu/timer.h"
#include "qemu/units.h"
#include "qemu/bswap.h"
#include "hw/pci/pci_device.h"
#include "hw/qdev-properties.h"
#include "crypto/aes.h"
#include "qom/object.h"
#include "wave600b_msgs.h"

#define TYPE_WAVE "wave600b"
OBJECT_DECLARE_SIMPLE_TYPE(WaveState, WAVE)

#define BAR_SIZE        (32 * MiB)
#define MEM_SIZE        (16 * MiB)      /* what the driver can reach */

#define R_LM0_CTL       0x200074
#define R_LM1_CTL       0x210074
#define R_UM_CTL        0x220074
#define R_PLL_LOCK      0x220050
#define R_CLOCK_SELECT  0x220058
#define R_SYSTEM_INFO   0x220060
#define R_IRQ_STATUS    0x238040
#define R_IRQ_MASK      0x238044
#define R_PHI_CLEAR     0x2380bc
#define R_HYP_GPI       0x2380fc
#define R_SOFT_RESET    0x270004
#define R_RCU_BOOT      0x27000c
#define R_EFUSE_DATA    0x270070
#define R_EFUSE_STATUS  0x27007c
#define R_FCSI_BUSY     0xb414d8
#define R_TSF_LOW       0x900760
#define R_TSF_HIGH      0x900764

#define SHRAM           0x300000
#define SHRAM_SIZE      0x50000
#define MAGIC           0xBEADFEED

/* Vector area */
#define VA_FIFO         0x00
#define VA_MAN          0x10
#define VA_DBG          0x20
#define VA_BSS          0x30
#define VA_TX           0x40
#define VA_RX           0x58
#define VA_MTX          0x70
#define VA_MRX          0x88
#define VA_RD           0xa0
#define VA_PD           0xbc
#define VA_MAGIC        0xe8
#define VA_CALIBR       0xec
#define VA_MIPS         0x104
#define VA_LOGGER       0x114
#define VA_NSTA         0x128
#define VA_NVAP         0x138
#define VA_LOGBUF       0x148
#define VA_FRAG         0x16c
#define VA_DEBUG        0x180
#define VA_CARD         0x19c
#define VA_RINGS        0x238

/* Messages in the shared memory (sizes of mhi_umi.h) */
#define MAN_REQ_SZ      0x464
#define MAN_IND_SZ      0x270
#define DBG_SZ          0x210
#define MAN_REQ_AT      0x2000
#define MAN_IND_AT      0x3000
#define MAN_INDS        8
#define DBG_REQ_AT      0x5000
#define DBG_IND_AT      0x5400
/* Where the i29's firmware has them (its boot log); slots of 624 and 528 bytes */
#define I29_MAN_REQ_AT  0x47cc
#define I29_DBG_REQ_AT  0x4cc8
#define I29_DBG_IND_AT  0x4ed8
#define I29_MAN_IND_AT  0x50f0
#define I29_MAN_SZ      0x270
#define FIFO_REQ_AT     0x6470
#define FIFO_IND_AT     0x64b0
#define FIFO_N          16
#define PROGMODEL_AT    0x8000
#define MIPS_CTRL_AT    0x4e868

#define T_MAN_IND       3
#define MC_MAN_BEACON_TEMPLATE_WAS_SET_IND 0x3327
#define MC_MAN_CONTINUOUS_INTERFERER_IND_I29 0x3317
#define MC_MAN_MAC_EVENT_IND_I29 0x3323
#define MC_MAN_RADAR_IND_I29 0x3318
#define INTERF_QUEUE    32
#define T_MAN_REQ       4
#define T_DBG_REQ       6

#define RD_POOL         0x4aff60
#define PD_POOL         0x400000
#define RD_SIZE         0x20
#define RD_BDINDEX      0x1c
#define MGMT_RDS        128

#define CROWD_MAX       128
#define I29_SIDS        128     /* station numbers of each radio. The firmware keeps the last one for its log */

enum { C_RX, C_TX, C_MRX, C_MTX, C_MBOX, C_N };
static const struct { hwaddr in_add, in_count, out_sub, out_count; uint32_t irq; } ctr[C_N] = {
    [C_RX]   = { 0x2570c8, 0x257118, 0x2570f8, 0x257120, 1 << 1 },
    [C_TX]   = { 0x2570cc, 0x25711c, 0x2570fc, 0x257124, 1 << 0 },
    [C_MRX]  = { 0x2570d8, 0x257128, 0x257108, 0x257130, 1 << 3 },
    [C_MTX]  = { 0x2570dc, 0x25712c, 0x25710c, 0x257134, 1 << 2 },
    [C_MBOX] = { 0x2570e8, 0x257138, 0x257114, 0x25713c, 1 << 4 },
};
#define IRQ_CONTROL     (1 << 5)

struct WaveState {
    PCIDevice pdev;
    MemoryRegion mmio;
    uint8_t *mem;
    bool aux;
    bool i29;                   /* the i29's firmware: other message numbers, another description of the memory */
    QEMUTimer *boot;
    FILE *log;
    bool running, control;
    uint32_t mask, nrds;
    uint32_t out[C_N];          /* filled by the firmware, not yet acknowledged by the driver */
    uint32_t req_rd, ind_wr, ind_busy;
    bool bad_slot;
    QEMUTimer *work;            /* requests that wait for their turn, see fw_work() */
    uint32_t todo[FIFO_N];
    unsigned ntodo;
    struct { uint32_t base, n, rd, wr; } ring[C_N];     /* in the memory of the host */
    uint32_t mgmt_rd, data_rd, next_sid, given;
    unsigned unknown;
    /* The detection of continuous interferers of the i29's firmware, one per lower processor (interf_sample() below) */
    QEMUTimer *interf;
    struct { bool on, waiting; unsigned queued, sent, answered; } det[2];
    uint32_t vaps;              /* active VAPs, in the firmware's numbering */
    uint8_t vap_state[32];      /* the same numbering, see vap_step() */
    /* The channel process of each lower processor, see chan_step(), and its search for radars, see radar() */
    struct { bool open, limits, reports, radars; uint8_t region, primary; } chan[2];
    QEMUTimer *radar;
    /* The start of the chip as the vendor driver does it on the i29 (W1): lower processors 0 and 1, then the upper one */
    int cpu[3];                 /* 0 not known, 1 held in reset, 2 released */
    int64_t cpu_at[3];          /* virtual time of the last change, ms */
    int key[3];                 /* secure unlock: 1 after 0xAAAA, 2 after 0x5555, open for the next write only */
    uint64_t copied;            /* bytes written to the chip since the upper processor was held in reset */
    bool start_failed;
    /* What is on the air, from the beacons */
    struct { uint8_t bssid[6]; char ssid[33]; int radio, vap; bool rsn; unsigned tids; } bss[32];
    unsigned nbss;
    /* The station: one network of the list at a time */
    QEMUTimer *sta;
    enum { S_OFF, S_LOOK, S_AUTH, S_ASSOC, S_KEYS, S_UP, S_ARP, S_PING, S_NEXT, S_ASLEEP } step;
    char **plan;
    int sta_radio, sta_vap, sta_sid, tries, at, joined;
    unsigned sta_tids;          /* kinds of traffic (TIDs) that its network takes in one frame */
    bool heard;                 /* it has sent something since the last POLL_CLIENT */
    uint8_t bssid[6], gw[6];
    char ssid[33], psk[65];
    uint8_t pmk[32], ptk[48], snonce[32], gtk[16], key_tk[16], key_gtk[16];
    bool got_tk, got_gtk;
    /* The crowd, one for each radio: see crowd_step() */
    QEMUTimer *crowd_timer;
    struct {
        int bss;                /* its network in bss[], from 1; 0: none yet */
        bool said;
        struct { enum { C_OUT, C_AUTH, C_ASSOC, C_ARP, C_IN, C_REFUSED } step; int tries, sid; int64_t next; } sta[CROWD_MAX];
    } crowd[2];
    enum { SID_FREE, SID_GIVEN, SID_ADDED } sid[2][I29_SIDS];
    /* The beacon of each network, and for each radio the change that waits for the next one: see beacon_set() */
    struct tmpl { hwaddr at; unsigned len; uint8_t b[512]; } tmpl[2][32];
    struct { struct tmpl t; unsigned vap; uint8_t req[44]; } change[2];
    QEMUTimer *take[2];
};

static int interf_ms(void) { return getenv("WAVE_INTERF_MS") ? atoi(getenv("WAVE_INTERF_MS")) : 1000; }
static int answer_ms(void) { return getenv("WAVE_ANSWER_MS") ? atoi(getenv("WAVE_ANSWER_MS")) : 0; }

static const uint8_t sta_mac[6] = { 0x02, 0xc1, 0x1e, 0x47, 0x00, 0x01 };
static const uint8_t sta_ip[4] = { 192, 168, 7, 50 }, ap_ip[4] = { 192, 168, 7, 1 };

static void sta_go(WaveState *s, int step, int ms);
static void crowd_network(WaveState *s, unsigned radio, int bss);
static void crowd_gone(WaveState *s, unsigned radio, int vap);
static void sid_req(WaveState *s, unsigned id, unsigned radio, uint8_t *p);
static void sta_key(WaveState *s, int vap, const uint8_t *p);

static void G_GNUC_PRINTF(2, 3) wlog(WaveState *s, const char *f, ...)
{
    va_list ap;

    if (!s->log) {
        return;
    }
    fprintf(s->log, "%10.4f ", qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) / 1e9);
    va_start(ap, f);
    vfprintf(s->log, f, ap);
    va_end(ap);
    fputc('\n', s->log);
    fflush(s->log);
}

static void hexlog(WaveState *s, const char *what, const uint8_t *p, unsigned n)
{
    GString *g = g_string_new(NULL);
    for (unsigned i = 0; i < n; i++) {
        g_string_append_printf(g, "%02x%s", p[i], (i & 3) == 3 ? " " : "");
    }
    wlog(s, "    %s %s", what, g->str);
    g_string_free(g, true);
}

static uint32_t irq_status(WaveState *s)
{
    uint32_t v = s->control ? IRQ_CONTROL : 0;
    for (int i = 0; i < C_N; i++) {
        v |= s->out[i] ? ctr[i].irq : 0;
    }
    return v;
}

static void irq_update(WaveState *s)
{
    pci_set_irq(&s->pdev, !s->aux && (irq_status(s) & s->mask));
}

/* The i29's firmware describes one more area before this one (sDAT), and 16 bytes less in the pool of descriptors. */
static uint32_t va(WaveState *s, uint32_t at) { return s->i29 && at >= VA_MAN && at < VA_MAGIC ? at + 16 : at; }
/*
 * Start of the chip (task W1). What the vendor driver does for this chip (MaxLinear, mtlk_ccr_pcieg6_a0_b0_common_src.h:
 * _mtlk_pcie_put_cpus_to_reset, _mtlk_pcie_release_cpus_reset; hw_mmb.c: mtlk_hw_mmb_start_card), and the order seen in the
 * i29's own boot log (docs/history/STOCK_WIFI_REFERENCE_2026-12-17.md): each MIPS_CTL write right after the secure unlock of its
 * processor (0xAAAA then 0x5555 at its SECURE_WRITE); lower 0, lower 1, then upper put in reset; the firmware copied; lower 0,
 * 20 ms, lower 1, 20 ms, then upper released. A driver that does otherwise gets what the real chip would most likely give:
 * an ignored write, or a firmware that never answers.
 */
static const hwaddr cpu_ctl[3] = { R_LM0_CTL, R_LM1_CTL, R_UM_CTL };
static const char *const cpu_name[3] = { "lower processor 0", "lower processor 1", "upper processor" };
#define CPU_SECURE(c)   (cpu_ctl[c] - 0x74 + 0x68)
#define FW_MIN_BYTES    65536   /* the smallest firmware set of either driver is far larger */
#define RELEASE_GAP_MS  19      /* the vendor driver sleeps 20 ms */

static void start_bad(WaveState *s, const char *why, const char *what)
{
    wlog(s, "BAD: start of the chip: %s %s", what, why);
    s->unknown++;
    s->start_failed = true;
}

/* A write to the MIPS_CTL of processor c. Returns false when the chip ignores it. */
static bool cpu_ctl_write(WaveState *s, int c, uint32_t v)
{
    int64_t now = qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL);

    if (s->key[c] != 2) {
        start_bad(s, "written without its secure unlock (0xAAAA, then 0x5555): the chip ignores it", cpu_name[c]);
        return false;
    }
    s->key[c] = 0;
    if (v & 2) {
        if (c == 2) {
            s->start_failed = false;
            s->copied = 0;
        }
        if (c > 0 && s->cpu[c - 1] != 1) {
            start_bad(s, "held in reset before the one before it (vendor order: lower 0, lower 1, upper)", cpu_name[c]);
        }
        s->cpu[c] = 1;
        s->cpu_at[c] = now;
        wlog(s, "%s: reset", cpu_name[c]);
    } else if (v & 1) {
        if (s->cpu[c] != 1) {
            start_bad(s, "released without being held in reset first", cpu_name[c]);
        }
        if (c > 0 && s->cpu[c - 1] != 2) {
            start_bad(s, "released before the one before it (vendor order: lower 0, lower 1, upper)", cpu_name[c]);
        } else if (c > 0 && now - s->cpu_at[c - 1] < RELEASE_GAP_MS) {
            start_bad(s, "released less than 20 ms after the one before it (the vendor driver waits 20 ms)", cpu_name[c]);
        }
        if (c == 0 && s->copied < FW_MIN_BYTES) {
            start_bad(s, "released with no firmware copied to the chip since the upper processor was held in reset", cpu_name[c]);
        }
        s->cpu[c] = 2;
        s->cpu_at[c] = now;
        wlog(s, "%s: released", cpu_name[c]);
    }
    return true;
}

static uint32_t va_card(WaveState *s) { return s->i29 ? VA_CARD - 4 : VA_CARD; }

static void put(WaveState *s, uint32_t at, uint32_t v) { stl_le_p(s->mem + SHRAM + va(s, at), v); }

static void put_ext(WaveState *s, uint32_t at, uint32_t id, uint32_t size)
{
    put(s, at, MAGIC);
    put(s, at + 4, id);
    put(s, at + 8, size);
    memset(s->mem + SHRAM + at + 12, 0, size);
}

static void put_ring(WaveState *s, uint32_t at, int c)
{
    put(s, at, ctr[c].in_add);
    put(s, at + 4, ctr[c].in_count);
    put(s, at + 8, ctr[c].out_sub);
    put(s, at + 12, ctr[c].out_count);
    put(s, at + 16, 0);
    put(s, at + 20, 0);
}

/* The firmware starts: it describes its memory, then rings. */
static void fw_boot(void *opaque)
{
    WaveState *s = opaque;
    const uint8_t *card = s->mem + SHRAM + va_card(s);

    s->running = true;
    wlog(s, "firmware started; card configuration: magic %08x id %u bands %u pcie %u", ldl_le_p(card), ldl_le_p(card + 4),
         ldl_le_p(card + 12), ldl_le_p(card + 16));
    if (s->i29) {
        wlog(s, "    master VAPs %u and %u", ldl_le_p(card + 24), ldl_le_p(card + 28));
    }
    if (ldl_le_p(card) != MAGIC || ldl_le_p(card + 4) != 9) {
        wlog(s, "BAD: the card configuration is not readable: byte order, or wrong place");
        s->unknown++;
    }
    put(s, VA_FIFO, FIFO_IND_AT); put(s, VA_FIFO + 4, FIFO_N); put(s, VA_FIFO + 8, FIFO_REQ_AT); put(s, VA_FIFO + 12, FIFO_N);
    put(s, VA_MAN, s->i29 ? I29_MAN_IND_AT : MAN_IND_AT); put(s, VA_MAN + 4, MAN_INDS);
    put(s, VA_MAN + 8, s->i29 ? I29_MAN_REQ_AT : MAN_REQ_AT); put(s, VA_MAN + 12, 2);
    put(s, VA_DBG, s->i29 ? I29_DBG_IND_AT : DBG_IND_AT); put(s, VA_DBG + 4, 1);
    put(s, VA_DBG + 8, s->i29 ? I29_DBG_REQ_AT : DBG_REQ_AT); put(s, VA_DBG + 12, 1);
    memset(s->mem + SHRAM + va(s, VA_BSS), 0, 16);
    put_ring(s, VA_TX, C_TX); put_ring(s, VA_RX, C_RX); put_ring(s, VA_MTX, C_MTX); put_ring(s, VA_MRX, C_MRX);
    put(s, VA_RD, RD_POOL); put(s, VA_RD + 4, RD_SIZE); put(s, VA_RD + 8, 0); put(s, VA_RD + 12, RD_BDINDEX);
    put(s, VA_RD + 16, s->nrds); put(s, VA_RD + 20, MGMT_RDS); put(s, VA_RD + 24, 0);
    put(s, VA_PD, PD_POOL); put(s, VA_PD + 4, 0); put(s, VA_PD + 8, 0x20); put(s, VA_PD + 12, 0x18); put(s, VA_PD + 16, 8);
    put(s, VA_PD + 20, 0xffffff); put(s, VA_PD + 24, s->i29 ? 20480 : 0);
    if (!s->i29) {
        put(s, VA_PD + 28, 0); put(s, VA_PD + 32, 0); put(s, VA_PD + 36, 0); put(s, VA_PD + 40, 20480);
    }
    put_ext(s, VA_CALIBR, 1, 12); put(s, VA_CALIBR + 12, 0); put(s, VA_CALIBR + 16, 128770); put(s, VA_CALIBR + 20, PROGMODEL_AT);
    put_ext(s, VA_MIPS, 2, 4); put(s, VA_MIPS + 12, MIPS_CTRL_AT);
    put_ext(s, VA_LOGGER, 3, 8);
    put_ext(s, VA_NSTA, 4, 4); put(s, VA_NSTA + 12, 256);
    put_ext(s, VA_NVAP, 5, 4); put(s, VA_NVAP + 12, 32);
    put_ext(s, VA_LOGBUF, 6, 24);
    put_ext(s, VA_FRAG, 7, 8);
    put_ext(s, VA_DEBUG, 8, s->i29 ? 12 : 16);
    if (!s->i29) {
        put_ext(s, VA_RINGS, 12, 16);
    }
    put(s, VA_MAGIC, MAGIC);
    s->control = true;
    irq_update(s);
}

static void fw_reset(WaveState *s)
{
    timer_del(s->boot);
    s->running = s->control = false;
    memset(s->out, 0, sizeof(s->out));
    memset(s->ring, 0, sizeof(s->ring));
    s->req_rd = s->ind_wr = s->ind_busy = s->mgmt_rd = s->data_rd = s->given = 0;
    timer_del(s->work);
    s->ntodo = 0;
    s->next_sid = 0;
    memset(s->sid, 0, sizeof(s->sid));
    memset(s->crowd, 0, sizeof(s->crowd));
    memset(s->tmpl, 0, sizeof(s->tmpl));
    for (int r = 0; r < 2; r++) {
        s->change[r].t.len = 0;
        timer_del(s->take[r]);
    }
    s->heard = false;
    s->step = S_OFF;
    s->nbss = 0;
    timer_del(s->sta);
    timer_del(s->interf);
    memset(s->det, 0, sizeof(s->det));
    s->vaps = 0;
    memset(s->vap_state, 0, sizeof(s->vap_state));
    memset(s->chan, 0, sizeof(s->chan));
    timer_del(s->radar);
    irq_update(s);
}

static void push_mailbox(WaveState *s, uint32_t desc)
{
    uint8_t *slot = s->mem + SHRAM + FIFO_IND_AT + 4 * s->ind_wr;
    if (ldl_le_p(slot)) {
        wlog(s, "BAD: the driver does not empty the mailbox");
        s->unknown++;
    }
    stl_le_p(slot, desc);
    s->ind_wr = (s->ind_wr + 1) % FIFO_N;
    s->out[C_MBOX]++;
}

static void set_ring(WaveState *s, int c, const uint8_t *p)
{
    s->ring[c].base = ldl_le_p(p);
    s->ring[c].n = ldl_le_p(p + 4) / 20;
    s->ring[c].rd = s->ring[c].wr = 0;
}

/* A message of the firmware's own. The driver gives the buffer back with the same descriptor. */
static void indicate(WaveState *s, unsigned radio, unsigned vap, unsigned id, const uint8_t *p, unsigned n)
{
    unsigned i = ctz32(~s->ind_busy);
    uint8_t *m = s->mem + SHRAM + (s->i29 ? I29_MAN_IND_AT : MAN_IND_AT) + i * MAN_IND_SZ;

    if (i >= MAN_INDS) {
        wlog(s, "BAD: the driver does not give the message buffers back");
        s->unknown++;
        return;
    }
    s->ind_busy |= 1u << i;
    memset(m, 0, MAN_IND_SZ);
    stw_le_p(m + 6, id);
    memcpy(m + 16, p, n);
    push_mailbox(s, T_MAN_IND | i << 5 | radio << 16 | vap << 18);
}

/*
 * The detection of continuous interferers, as read in the i29's firmware 6.1.1.72 (docs/reference/WIFI_APP_FATAL_ANALYSIS.md):
 * - the firmware numbers the VAPs of both radios together: 0 to 15 are radio 1 (lower processor 1), 16 to 31 radio 0 (lower
 *   processor 0);
 * - a lower processor sends its message for the "master VAP" that the driver wrote for it in the card configuration, then waits;
 *   while it waits, its next samples are queued, and one more than 32 is the assert 244/2/34;
 * - the upper processor hands the driver's answer to the lower processor that owns the VAP of the descriptor. The answer itself is
 *   not tested: it takes one sample out of the queue and sends it.
 */
static unsigned vap_of_fw(unsigned radio, unsigned vap) { return radio ? vap & 15 : (vap & 15) + 16; }
static unsigned lower_of(unsigned fw_vap) { return fw_vap < 16; }

static void interf_send(WaveState *s, unsigned lm)
{
    const uint8_t *card = s->mem + SHRAM + va_card(s);
    unsigned master = ldl_le_p(card + 24 + 4 * lm) & 0xff;
    uint8_t p[4] = { 0xc4, 1 };         /* measured maximum, -60 dBm, and channel */

    s->det[lm].waiting = true;
    s->det[lm].sent++;
    indicate(s, lower_of(master), master & 15, MC_MAN_CONTINUOUS_INTERFERER_IND_I29, p, sizeof(p));
}

static void interf_answer(WaveState *s, unsigned radio, unsigned vap)
{
    unsigned lm = lower_of(vap_of_fw(radio, vap));

    s->det[lm].waiting = false;
    s->det[lm].answered++;
    if (s->det[lm].answered % 100 == 0) {
        wlog(s, "    interferer detection, lower processor %u: messages %u, answers %u, queued %u", lm, s->det[lm].sent,
             s->det[lm].answered, s->det[lm].queued);
    }
    if (s->det[lm].queued) {
        s->det[lm].queued--;
        interf_send(s, lm);
    }
}

static void fw_assert(WaveState *s, unsigned core, unsigned line, unsigned file, unsigned group)
{
    uint8_t ev[44] = { 0 };             /* MAC_EVENT: APP_FATAL */

    wlog(s, "BAD: firmware assert %u/%u/%u on processor %u", line, file, group, core);
    s->unknown++;
    s->det[0].on = s->det[1].on = false;
    stl_le_p(ev, 4); stl_le_p(ev + 8, core); stl_le_p(ev + 16, line); stl_le_p(ev + 28, file); stl_le_p(ev + 32, group);
    stl_le_p(ev + 36, 1);
    indicate(s, core != 1 ? 0 : 1, 0, MC_MAN_MAC_EVENT_IND_I29, ev, sizeof(ev));
    irq_update(s);
}

/*
 * The upper processor (2) keeps a list of the active VAPs of both radios, without the two master VAPs. A station that comes or
 * goes is reported to each of them: with an empty list it stops, 2302/0/71 for a new station ID, 137/5/33 for a removal.
 */
static bool no_active_vap(WaveState *s)
{
    const uint8_t *card = s->mem + SHRAM + va_card(s);

    return s->i29 && !(s->vaps & ~(1u << (ldl_le_p(card + 24) & 31) | 1u << (ldl_le_p(card + 28) & 31)));
}

/*
 * The life of a VAP in the upper processor (i29's firmware 6.1.1.72): a request in the wrong state stops it, file 2, group 9. The
 * list above follows SET_WMM_PARAMETERS and STOP_VAP_TRAFFIC. REMOVE_VAP tests nothing; removing a VAP that is not there, or that
 * still sends, is reported as a fault of the driver all the same.
 */
enum { VAP_NONE = 0, VAP_ADDED = 3, VAP_BSS_SET = 6, VAP_ACTIVE = 9, VAP_STOPPED = 12 };

static bool vap_step(WaveState *s, unsigned id, unsigned v)
{
    uint8_t *st = &s->vap_state[v];
    unsigned line = 0;

    if (!s->i29) {
        return true;
    }
    if (s->chan[lower_of(v)].open && (id == UM_MAN_ADD_VAP_REQ || id == UM_MAN_REMOVE_VAP_REQ)) {
        fw_assert(s, lower_of(v), id == UM_MAN_ADD_VAP_REQ ? 2072 : 2118, 0, 10);
        return false;
    }
    switch (id) {
    case UM_MAN_ADD_VAP_REQ:
        line = *st == VAP_NONE ? 0 : 602;
        *st = VAP_ADDED;
        break;
    case UM_BSS_SET_BSS_REQ:
        line = *st == VAP_ADDED || *st == VAP_ACTIVE ? 0 : 732;
        *st = *st == VAP_ACTIVE ? VAP_ACTIVE : VAP_BSS_SET;
        break;
    case UM_MAN_SET_WMM_PARAMETERS_REQ:
        line = *st == VAP_BSS_SET || *st == VAP_ACTIVE ? 0 : 880;
        *st = VAP_ACTIVE;
        s->vaps |= 1u << v;
        break;
    case UM_MAN_STOP_VAP_TRAFFIC_REQ:
        line = *st == VAP_ACTIVE ? 0 : 1138;
        *st = VAP_STOPPED;
        s->vaps &= ~(1u << v);
        break;
    case UM_MAN_REMOVE_VAP_REQ:
        if (*st == VAP_NONE || *st == VAP_ACTIVE) {
            wlog(s, "BAD: VAP %u removed in state %u", v, *st);
            s->unknown++;
        }
        *st = VAP_NONE;
        s->vaps &= ~(1u << v);
        break;
    }
    if (line) {
        fw_assert(s, 2, line, 2, 9);
    }
    return !line;
}

/*
 * A channel message, in the lower processor of its radio (i29's firmware 6.1.1.72). One of type SCAN leaves its channel process
 * open until one of type NORMAL: a VAP that comes or goes meanwhile is an assert, see vap_step(). So is a radio without a VAP.
 * The rest does not stop it: a fault of the driver all the same. The order (power limits first, traffic of the networks stopped
 * step by step for a scan, radars looked for where they have to be) is the one of the vendor's driver; the radar patterns are
 * those of region 0, the FCC, until SET_REG_DOMAIN_CONFIG. The firmware keeps its radars to itself until ENABLE_RADAR_INDICATION.
 */
static bool chan_step(WaveState *s, unsigned radio, const uint8_t *p)
{
    unsigned low = p[0], width = p[2], type = p[6];
    bool vap = false, on_air = false, radars = false;
    const char *bad = NULL;

    for (unsigned v = 0; v < 32; v++) {
        if (lower_of(v) == radio) {
            vap |= s->vap_state[v] != VAP_NONE;
            on_air |= s->vap_state[v] == VAP_ACTIVE;
        }
    }
    for (unsigned i = 0; i < 1u << (width & 3); i++) {
        radars |= low + 4 * i >= 52 && low + 4 * i <= 144;
    }
    if (!vap) {
        fw_assert(s, radio, 620, 0, 10);
        return false;
    }
    if (!s->chan[radio].limits) {
        bad = "without the power limits of the channel";
    } else if (type == 1 && on_air && !p[9]) {
        bad = "takes the networks off their channel without saying so (bg_scan)";
    } else if (p[11] ? !radars : radars && type != 1) {
        bad = p[11] ? "looks for radars where there are none" : "does not look for radars";
    } else if (p[11] && !s->chan[radio].reports) {
        bad = "looks for radars, and the firmware has not been asked to report them";
    } else if ((s->chan[radio].region == 1) != (p[34] >> 4 == 3)) {
        bad = "has the code of another region than the radar patterns";
    }
    if (bad) {
        wlog(s, "BAD: channel message %s", bad);
        s->unknown++;
    }
    s->chan[radio].open = type == 1;
    s->chan[radio].limits = false;
    s->chan[radio].radars = p[11];
    s->chan[radio].primary = low + 4 * p[3];
    if (p[11] && !type && getenv("WAVE_RADAR_MS")) {
        timer_mod(s->radar, qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) + atoi(getenv("WAVE_RADAR_MS")));
    }
    return true;
}

/*
 * A radar, for WAVE_RADAR_MS. A lower processor says so once until the next channel message, for its master VAP as the interferer
 * detection does, and only if it has been asked to since its start (read in the i29's firmware 6.1.1.72).
 */
static void radar(void *opaque)
{
    WaveState *s = opaque;

    for (unsigned lm = 0; lm < 2; lm++) {
        unsigned master = ldl_le_p(s->mem + SHRAM + va_card(s) + 24 + 4 * lm) & 0xff;
        uint8_t p[4] = { s->chan[lm].primary, 5 };              /* channel, kind of radar */

        if (s->chan[lm].radars) {
            wlog(s, "a radar on channel %u, %s", p[0], s->chan[lm].reports ? "reported" : "of which nobody hears");
            if (s->chan[lm].reports) {
                indicate(s, lower_of(master), master & 15, MC_MAN_RADAR_IND_I29, p, sizeof(p));
            }
            s->chan[lm].radars = false;
        }
    }
    irq_update(s);
}

static void interf_sample(void *opaque)
{
    WaveState *s = opaque;

    for (unsigned lm = 0; lm < 2; lm++) {
        if (!s->det[lm].on) {
            continue;
        }
        if (!s->det[lm].waiting) {
            interf_send(s, lm);
        } else if (s->det[lm].queued < INTERF_QUEUE) {
            s->det[lm].queued++;
        } else {
            wlog(s, "queue full on lower processor %u: messages %u, answers %u (lower processor %u: messages %u, answers %u)", lm,
                 s->det[lm].sent, s->det[lm].answered, !lm, s->det[!lm].sent, s->det[!lm].answered);
            fw_assert(s, lm, 244, 2, 34);
            return;
        }
    }
    irq_update(s);
    timer_mod(s->interf, qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) + interf_ms());
}

/*
 * What Intel's driver announces for this chip with two streams, on 2.4 and on 5 GHz (GPL release ugw_8.4.2, mac80211.c): the HT, VHT,
 * HE MAC and HE PHY capabilities. A client may send whatever a network announces. What Intel leaves out, the chip or its firmware may
 * not take (task T166).
 */
static const struct {
    uint8_t ht[2], vht[4], he[17];
} intel[2] = {
    { { 0xef, 0x18 }, { 0xf6, 0x38, 0xa9, 0x13 },
      { 0x05, 0x00, 0x80, 0x12, 0x40, 0x10, 0x22, 0x30, 0x02, 0x80, 0x6f, 0x49, 0x84, 0x0c } },
    { { 0xef, 0x18 }, { 0xf6, 0x38, 0xa9, 0x13 },
      { 0x05, 0x00, 0x80, 0x12, 0x40, 0x18, 0x0c, 0x30, 0x02, 0x80, 0x6f, 0x49, 0x84, 0x0c } },
};

static void announced(WaveState *s, const char *ssid, const char *what, const uint8_t *ours, const uint8_t *theirs, unsigned n)
{
    for (unsigned k = 0; k < n; k++) {
        if (ours[k] & ~theirs[k]) {
            wlog(s, "BAD: '%s' announces %s byte %u = %02x, Intel's driver only %02x for this chip", ssid, what, k, ours[k], theirs[k]);
            s->unknown++;
            return;
        }
    }
}

/* A beacon: the network is on the air. */
static void beacon(WaveState *s, int radio, int vap, const uint8_t *b, unsigned n)
{
    unsigned i;

    if (b[0] != 0x80 || b[36] || !b[37] || b[37] > 32) {
        return;
    }
    for (i = 0; i < s->nbss && memcmp(s->bss[i].bssid, b + 16, 6); i++) {
    }
    if (i == ARRAY_SIZE(s->bss)) {
        return;
    }
    memset(&s->bss[i], 0, sizeof(s->bss[i]));
    memcpy(s->bss[i].bssid, b + 16, 6);
    memcpy(s->bss[i].ssid, b + 38, b[37]);
    s->bss[i].radio = radio;
    s->bss[i].vap = vap;
    for (unsigned e = 38 + b[37]; e + 1 < n && e + 1 + b[e + 1] < n && (b[e] || b[e + 1]); e += 2 + b[e + 1]) {
        s->bss[i].rsn |= b[e] == 48;
        if (b[e] == 255 && b[e + 1] > 6 && b[e + 2] == 35) {    /* HE capabilities */
            s->bss[i].tids = 1 + (b[e + 4] >> 4 & 7);
        }
        if (!s->i29 || i < s->nbss) {
            continue;
        }
        if (b[e] == 45 && b[e + 1] >= 2) {
            announced(s, s->bss[i].ssid, "HT", b + e + 2, intel[!!radio].ht, 2);
        } else if (b[e] == 191 && b[e + 1] >= 4) {
            announced(s, s->bss[i].ssid, "VHT", b + e + 2, intel[!!radio].vht, 4);
        } else if (b[e] == 255 && b[e + 1] >= 18 && b[e + 2] == 35) {
            announced(s, s->bss[i].ssid, "HE", b + e + 3, intel[!!radio].he, 17);
            if (!(b[e + 15] & 0x80)) {
                wlog(s, "BAD: '%s' asks for no padding behind Wi-Fi 6 frames, Intel's driver for 16 us", s->bss[i].ssid);
                s->unknown++;
            }
        }
    }
    if (i == s->nbss) {
        s->nbss++;
        wlog(s, "on the air: '%s' radio %d vap %d, %s%s", s->bss[i].ssid, radio, vap, b[34] & 0x10 ? "encrypted" : "open",
             s->bss[i].tids ? ", Wi-Fi 6" : "");
        if (s->i29 && !s->bad_slot) {   /* once: a message in a buffer that does not exist. The answer to it would be a BAD */
            s->bad_slot = true;
            push_mailbox(s, T_MAN_IND | (MAN_INDS + 32) << 5 | radio << 16 | vap << 18);
        }
        if (getenv("WAVE_STA") && s->step == S_OFF) {
            s->plan = s->plan ? s->plan : g_strsplit(getenv("WAVE_STA"), ";", 0);
            sta_go(s, S_LOOK, 3000);
        }
    }
    if (radio < 2 && !s->bss[i].rsn) {
        crowd_network(s, radio, i + 1);
    }
}

/*
 * The chip reads a beacon from the memory of the i29 each time that it sends it. A change waits until the next beacon is due, 100 ms at
 * most; then the firmware says so, and only from there on may the driver use the old buffer for something else.
 */
static void beacon_take(WaveState *s, unsigned radio)
{
    struct tmpl *old = &s->tmpl[radio][s->change[radio].vap];
    uint8_t now[512];

    if (!s->change[radio].t.len) {
        return;
    }
    pci_dma_read(&s->pdev, old->at, now, old->len);
    if (memcmp(now, old->b, old->len)) {
        wlog(s, "BAD: radio %u vap %u: the beacon on the air has changed, its buffer serves something else", radio, s->change[radio].vap);
        s->unknown++;
    }
    *old = s->change[radio].t;
    s->change[radio].t.len = 0;
    indicate(s, radio, s->change[radio].vap, MC_MAN_BEACON_TEMPLATE_WAS_SET_IND + s->i29, s->change[radio].req, 44);
}

static void beacon_take0(void *opaque) { beacon_take(opaque, 0); }
static void beacon_take1(void *opaque) { beacon_take(opaque, 1); }

static void beacon_set(WaveState *s, unsigned radio, unsigned vap, const uint8_t *p)
{
    struct tmpl t = { .at = ldl_le_p(p) };

    radio &= 1;
    vap &= 31;
    for (int i = 0; i < 5; i++) {
        t.len += lduw_le_p(p + 4 + 2 * i);
    }
    t.len = MIN(t.len, sizeof(t.b));
    pci_dma_read(&s->pdev, t.at, t.b, t.len);
    if (!s->tmpl[radio][vap].len) {             /* the first one of this network */
        s->tmpl[radio][vap] = t;
        indicate(s, radio, vap, MC_MAN_BEACON_TEMPLATE_WAS_SET_IND + s->i29, p, 44);
        return;
    }
    if (s->change[radio].t.len) {
        wlog(s, "BAD: radio %u vap %u: another beacon while the firmware has not taken that of vap %u", radio, vap, s->change[radio].vap);
        s->unknown++;
        beacon_take(s, radio);
    }
    s->change[radio].t = t;
    s->change[radio].vap = vap;
    memcpy(s->change[radio].req, p, 44);
    timer_mod(s->take[radio], qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) + 100);
}

/* The network goes, its beacon too */
static void beacon_gone(WaveState *s, unsigned radio, unsigned vap)
{
    radio &= 1;
    vap &= 31;
    if (s->change[radio].t.len && s->change[radio].vap == vap) {
        beacon_take(s, radio);
    }
    s->tmpl[radio][vap].len = 0;
}

/* One request of the driver. Default: done, status 0, everything else as received. */
static void fw_request(WaveState *s, uint32_t desc)
{
    unsigned type = desc & 31, idx = desc >> 5 & 1023, radio = desc >> 16 & 3, vap = desc >> 18 & 63;
    uint8_t *m = s->mem + SHRAM + (s->i29 ? (type == T_MAN_REQ ? I29_MAN_REQ_AT + idx * I29_MAN_SZ : I29_DBG_REQ_AT) :
                                   type == T_MAN_REQ ? MAN_REQ_AT + idx * MAN_REQ_SZ : DBG_REQ_AT + idx * DBG_SZ);
    uint8_t *p = m + 16;
    unsigned id = lduw_le_p(m + 6);
    const char *name = NULL;

    if (type == T_MAN_IND && idx < MAN_INDS) {
        s->ind_busy &= ~(1u << idx);
        if (s->i29 && lduw_le_p(s->mem + SHRAM + I29_MAN_IND_AT + idx * MAN_IND_SZ + 6) == MC_MAN_CONTINUOUS_INTERFERER_IND_I29) {
            interf_answer(s, radio, vap);
        }
        return;
    }
    if ((type != T_MAN_REQ || idx > 1) && (type != T_DBG_REQ || idx > 0)) {
        wlog(s, "BAD: descriptor %08x", desc);
        s->unknown++;
        return;
    }
    for (const struct wave_msg *w = s->i29 ? wave_msgs_i29 : wave_msgs; w->name; w++) {
        if (w->id == id) {
            name = w->name;
        }
    }
    wlog(s, "radio %u vap %2u  %04x %s", radio, vap, id, name ? name : "BAD: unknown message");
    for (const struct wave_msg *w = wave_msgs; s->i29 && name && w->name; w++) {
        if (!strcmp(w->name, name)) {
            id = w->id;                 /* from here on, the numbers of the 2025 interface */
        }
    }
    if (!name) {
        s->unknown++;
    }
    hexlog(s, "", p, 64);

    switch (id) {
    case UM_MAN_DATA_PATH_INIT_REQ:
        set_ring(s, C_TX, p); set_ring(s, C_RX, p + 16); set_ring(s, C_MTX, p + 32); set_ring(s, C_MRX, p + 40);
        wlog(s, "    rings: tx %x/%u rx %x/%u mgmt tx %x/%u mgmt rx %x/%u; buffers rx %u tx %u; mode %u, host %s endian",
             s->ring[C_TX].base, s->ring[C_TX].n, s->ring[C_RX].base, s->ring[C_RX].n, s->ring[C_MTX].base, s->ring[C_MTX].n,
             s->ring[C_MRX].base, s->ring[C_MRX].n, lduw_le_p(p + 78), lduw_le_p(p + 80), p[82], p[84] ? "big" : "little");
        break;
    case UM_MAN_ADD_VAP_REQ:
    case UM_BSS_SET_BSS_REQ:
    case UM_MAN_SET_WMM_PARAMETERS_REQ:
    case UM_MAN_STOP_VAP_TRAFFIC_REQ:
    case UM_MAN_REMOVE_VAP_REQ:
        if (!vap_step(s, id, vap_of_fw(radio, vap))) {
            return;                          /* no confirmation */
        }
        if (id == UM_MAN_REMOVE_VAP_REQ) {
            crowd_gone(s, radio, vap);
            beacon_gone(s, radio, vap);
        }
        break;
    case UM_MAN_STA_REMOVE_REQ:
        if (no_active_vap(s)) {
            fw_assert(s, 2, 137, 5, 33);
            return;
        }
        if (s->i29) {
            sid_req(s, id, radio & 1, p);
        }
        break;
    case UM_MAN_REQUEST_SID_REQ:
        if (no_active_vap(s)) {
            fw_assert(s, 2, 2302, 0, 71);
            return;                          /* no confirmation */
        }
        if (s->i29) {
            sid_req(s, id, radio & 1, p);
        } else {
            stw_le_p(p + 6, s->next_sid++);  /* u16SID */
        }
        if (!memcmp(p, sta_mac, 6)) {
            s->sta_sid = lduw_le_p(p + 6);
        }
        break;
    case UM_MAN_STA_ADD_REQ:
    case UM_MAN_REMOVE_SID_REQ:
        if (s->i29) {
            sid_req(s, id, radio & 1, p);
        }
        break;
    case UM_MAN_SET_REG_DOMAIN_CONFIG_REQ:
        if (!p[1]) {                         /* 1: only asks which one it is */
            s->chan[radio & 1].region = p[0];
        }
        break;
    case UM_MAN_PVT_READ_REQ:
        stl_le_p(p + 4, 62);                 /* degrees */
        break;
    case UM_MAN_GET_CHANNEL_LOAD_REQ: {      /* per cent, of the channel where the radio is now. WAVE_LOAD="11:60,6:40": 0 elsewhere */
        unsigned load = 0;

        for (const char *e = getenv("WAVE_LOAD"); e && *e; e = strchr(e, ',') ? strchr(e, ',') + 1 : NULL) {
            if (atoi(e) == s->chan[radio & 1].primary && strchr(e, ':')) {
                load = atoi(strchr(e, ':') + 1);
            }
        }
        stl_le_p(p, load);
        break;
    }
    case UM_MAN_POLL_CLIENT_REQ:             /* one bit for each station, which the question clears */
        p[2] = lduw_le_p(p) == s->sta_sid && s->heard;
        p[3] = 0;
        s->heard &= lduw_le_p(p) != s->sta_sid;
        for (int i = 0; i < CROWD_MAX; i++) {
            p[2] |= s->crowd[radio & 1].sta[i].step == C_IN && s->crowd[radio & 1].sta[i].sid == lduw_le_p(p);
        }
        wlog(s, "    station %u: %s since the last question", lduw_le_p(p), p[2] ? "heard" : "nothing");
        break;
    case UM_MAN_ENABLE_RADAR_INDICATION_REQ:
        s->chan[radio & 1].reports = p[0] == 1;
        break;
    case UM_MAN_SET_TPC_CONFIG_REQ:
        s->chan[radio & 1].limits = true;
        break;
    case UM_SET_CHAN_REQ:
        if (s->i29 && !chan_step(s, radio & 1, p)) {
            return;                          /* no confirmation */
        }
        if (s->i29 && radio < 2 && interf_ms() > 0) {
            s->det[radio].on = p[14];           /* isContinuousInterfererDetectionNeeded */
            if (s->det[radio].on && !timer_pending(s->interf)) {
                timer_mod(s->interf, qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) + interf_ms());
            }
        }
        break;
    case UM_MAN_SET_KEY_REQ:
        sta_key(s, radio << 8 | vap, p);
        break;
    case UM_MAN_SET_BEACON_TEMPLATE_REQ: {
        uint8_t b[512];
        pci_dma_read(&s->pdev, ldl_le_p(p), b, sizeof(b));
        hexlog(s, "beacon", b, 96);
        beacon(s, radio, vap, b, sizeof(b));
        break;
    }
    }
    push_mailbox(s, desc);
    if (id == UM_MAN_SET_BEACON_TEMPLATE_REQ) {
        beacon_set(s, radio, vap, p);
    }
}

/* A firmware that takes its time: WAVE_ANSWER_MS for each request, one after the other. Without it each is answered at once */
static void fw_work(void *opaque)
{
    WaveState *s = opaque;
    uint32_t desc = s->todo[0];

    memmove(s->todo, s->todo + 1, --s->ntodo * sizeof(s->todo[0]));
    fw_request(s, desc);
    irq_update(s);
    if (s->ntodo) {
        timer_mod(s->work, qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) + answer_ms());
    }
}

static uint32_t hd_vap(WaveState *s) { return (uint32_t)s->sta_vap << 8; }
static uint32_t hd_ep(WaveState *s) { return (uint32_t)(s->sta_radio ^ 1) << 8; }

/* A management frame from the air: in the next management buffer, followed by what the radio measured. */
static void air_bss(WaveState *s, const uint8_t *f, unsigned len, uint32_t info)
{
    uint8_t hd[20] = { 0 }, phy[96] = { 0 };
    const uint8_t *rd = s->mem + RD_POOL + RD_SIZE * (s->mgmt_rd % MGMT_RDS);
    uint32_t addr = ldl_le_p(rd), at = (addr + len + 15) & ~15u;

    s->mgmt_rd++;
    s->heard = true;
    pci_dma_write(&s->pdev, addr, f, len);
    memset(phy + 8, -42, 8);                        /* signal */
    memset(phy + 16, 0x10, 8);                      /* noise */
    stl_le_p(phy + 48, 3);                          /* both measures are valid */
    pci_dma_write(&s->pdev, at, phy, sizeof(phy));
    stl_le_p(hd, hd_vap(s) | info);
    stl_le_p(hd + 4, hd_ep(s));
    stl_le_p(hd + 8, addr);
    stl_le_p(hd + 12, len | 3u << 28 | 1u << 31);
    stl_le_p(hd + 16, ldl_le_p(rd + RD_BDINDEX));
    pci_dma_write(&s->pdev, s->ring[C_MRX].base + 20 * s->ring[C_MRX].wr, hd, 20);
    s->ring[C_MRX].wr = (s->ring[C_MRX].wr + 1) % s->ring[C_MRX].n;
    s->out[C_MRX]++;
    irq_update(s);
}

static void air_mgmt(WaveState *s, const uint8_t *f, unsigned len)
{
    air_bss(s, f, len, 1 << 13 | (uint32_t)(f[0] >> 2 & 3) << 24 | (uint32_t)(f[0] >> 4) << 26);
}

/* A frame of the key handshake: as Ethernet, but through the management ring. */
static void air_eapol(WaveState *s, const uint8_t *f, unsigned len)
{
    air_bss(s, f, len, s->sta_sid | 3 << 15 | 2 << 24);
}

/* A data frame from the station, already decrypted and turned into Ethernet, in the next buffer that the host gave. */
static void air_data(WaveState *s, const uint8_t *f, unsigned len)
{
    uint8_t hd[20];
    uint32_t at = s->ring[C_RX].base + 20 * s->ring[C_RX].wr;

    if (s->data_rd == s->given) {
        wlog(s, "BAD: no receive buffer left");
        s->unknown++;
        return;
    }
    s->data_rd++;
    s->heard = true;
    pci_dma_read(&s->pdev, at, hd, 20);
    pci_dma_write(&s->pdev, ldl_le_p(hd + 8), f, len);
    stl_le_p(hd, hd_vap(s) | s->sta_sid);
    stl_le_p(hd + 4, hd_ep(s));
    stl_le_p(hd + 12, len | 3u << 28 | 1u << 31);
    pci_dma_write(&s->pdev, at, hd, 20);
    s->ring[C_RX].wr = (s->ring[C_RX].wr + 1) % s->ring[C_RX].n;
    s->out[C_RX]++;
    irq_update(s);
}

static unsigned mgmt_from(uint8_t *f, int subtype, const uint8_t *bssid, const uint8_t *sta, int seq)
{
    memset(f, 0, 24);
    f[0] = subtype << 4;
    memcpy(f + 4, bssid, 6);
    memcpy(f + 10, sta, 6);
    memcpy(f + 16, bssid, 6);
    f[22] = seq << 4;
    return 24;
}

static unsigned mgmt_head(WaveState *s, uint8_t *f, int subtype)
{
    return mgmt_from(f, subtype, s->bssid, sta_mac, s->tries);
}

static const uint8_t rsn_ie[22] = { 0x30, 20, 1, 0, 0, 0x0f, 0xac, 4, 1, 0, 0, 0x0f, 0xac, 4, 1, 0, 0, 0x0f, 0xac, 2, 0, 0 };

/* What an association request asks for: the network, the rates of the band, the keys if any, and WMM. Returns the length. */
static unsigned assoc_body(uint8_t *f, const char *ssid, bool five, bool rsn)
{
    unsigned n = 4, l = strlen(ssid);

    f[0] = rsn ? 0x31 : 0x21; f[1] = 0x04; f[2] = 10; f[3] = 0;
    f[n++] = 0; f[n++] = l; memcpy(f + n, ssid, l); n += l;
    if (five) {
        memcpy(f + n, "\x01\x08\x8c\x12\x98\x24\xb0\x48\x60\x6c", 10); n += 10;
    } else {
        memcpy(f + n, "\x01\x08\x82\x84\x8b\x96\x0c\x12\x18\x24\x32\x04\x30\x48\x60\x6c", 16); n += 16;
    }
    if (rsn) {
        memcpy(f + n, rsn_ie, sizeof(rsn_ie)); n += sizeof(rsn_ie);
    }
    memcpy(f + n, "\xdd\x07\x00\x50\xf2\x02\x00\x01\x00", 9);
    return n + 9;
}

static void arp_from(uint8_t *f, const uint8_t *mac, const uint8_t *ip)
{
    memset(f, 0xff, 6); memcpy(f + 6, mac, 6);
    memcpy(f + 12, "\x08\x06\x00\x01\x08\x00\x06\x04\x00\x01", 10);
    memcpy(f + 22, mac, 6); memcpy(f + 28, ip, 4); memcpy(f + 38, ap_ip, 4);
}

static uint16_t csum(const uint8_t *p, unsigned n)
{
    uint32_t v = 0;
    for (unsigned i = 0; i + 1 < n; i += 2) {
        v += p[i] << 8 | p[i + 1];
    }
    while (v >> 16) {
        v = (v & 0xffff) + (v >> 16);
    }
    return ~v;
}

/* --- WPA2, station side ------------------------------------------------------------------------------------------ */
static void hmac(const uint8_t *key, unsigned kn, const uint8_t *d, unsigned n, uint8_t out[20])
{
    GHmac *h = g_hmac_new(G_CHECKSUM_SHA1, key, kn);
    gsize l = 20;

    g_hmac_update(h, d, n);
    g_hmac_get_digest(h, out, &l);
    g_hmac_unref(h);
}

static void pmk_of(WaveState *s)
{
    uint8_t salt[36], u[20], x[40];
    unsigned n = strlen(s->ssid), k = strlen(s->psk);

    memcpy(salt, s->ssid, n);
    for (int b = 1; b <= 2; b++) {
        stl_be_p(salt + n, b);
        hmac((uint8_t *)s->psk, k, salt, n + 4, u);
        memcpy(x + 20 * (b - 1), u, 20);
        for (int i = 1; i < 4096; i++) {
            hmac((uint8_t *)s->psk, k, u, 20, u);
            for (int j = 0; j < 20; j++) {
                x[20 * (b - 1) + j] ^= u[j];
            }
        }
    }
    memcpy(s->pmk, x, 32);
}

static void ptk_of(WaveState *s, const uint8_t *anonce)
{
    uint8_t d[23 + 12 + 64 + 1], out[60];
    bool ap_first = memcmp(s->bssid, sta_mac, 6) < 0, an_first = memcmp(anonce, s->snonce, 32) < 0;

    memcpy(d, "Pairwise key expansion", 23);
    memcpy(d + 23, ap_first ? s->bssid : sta_mac, 6);
    memcpy(d + 29, ap_first ? sta_mac : s->bssid, 6);
    memcpy(d + 35, an_first ? anonce : s->snonce, 32);
    memcpy(d + 67, an_first ? s->snonce : anonce, 32);
    for (int i = 0; i < 3; i++) {
        d[99] = i;
        hmac(s->pmk, 32, d, 100, out + 20 * i);
    }
    memcpy(s->ptk, out, 48);
}

/* RFC 3394. False if the check value is wrong. */
static bool unwrap(const uint8_t *kek, const uint8_t *in, unsigned n, uint8_t *out)
{
    uint8_t a[8], b[16];
    AES_KEY k;
    int blocks = n / 8 - 1;

    AES_set_decrypt_key(kek, 128, &k);
    memcpy(a, in, 8);
    memcpy(out, in + 8, 8 * blocks);
    for (int j = 5; j >= 0; j--) {
        for (int i = blocks; i >= 1; i--) {
            memcpy(b, a, 8);
            b[7] ^= blocks * j + i;
            memcpy(b + 8, out + 8 * (i - 1), 8);
            AES_decrypt(b, b, &k);
            memcpy(a, b, 8);
            memcpy(out + 8 * (i - 1), b + 8, 8);
        }
    }
    return ldq_be_p(a) == 0xa6a6a6a6a6a6a6a6ull;
}

static void key_frame(WaveState *s, const uint8_t *replay, uint16_t info, const uint8_t *data, unsigned n)
{
    uint8_t f[256] = { 0 }, mic[20];

    memcpy(f, s->bssid, 6); memcpy(f + 6, sta_mac, 6);
    memcpy(f + 12, "\x88\x8e\x02\x03", 4);
    stw_be_p(f + 16, 95 + n);
    f[18] = 2;
    stw_be_p(f + 19, info);
    memcpy(f + 23, replay, 8);
    if (n) {
        memcpy(f + 31, s->snonce, 32);
    }
    stw_be_p(f + 111, n);
    memcpy(f + 113, data, n);
    hmac(s->ptk, 16, f + 14, 99 + n, mic);
    memcpy(f + 95, mic, 16);
    air_eapol(s, f, 113 + n);
}

static void sta_eapol(WaveState *s, const uint8_t *f, unsigned len)
{
    uint16_t info = lduw_be_p(f + 19), n = lduw_be_p(f + 111);
    uint8_t copy[512], mic[20], plain[256];

    if (len > sizeof(copy) || n > len - 113 || n > sizeof(plain)) {
        return;
    }
    if (!(info & 0x100)) {
        wlog(s, "station: handshake 1 of 4");
        for (int i = 0; i < 32; i++) {
            s->snonce[i] = i * 7 + s->at;
        }
        ptk_of(s, f + 31);
        key_frame(s, f + 23, 0x010a, rsn_ie, sizeof(rsn_ie));
        return;
    }
    memcpy(copy, f, len);
    memset(copy + 95, 0, 16);
    hmac(s->ptk, 16, copy + 14, 99 + n, mic);
    if (memcmp(mic, f + 95, 16) || !unwrap(s->ptk + 16, f + 113, n, plain)) {
        wlog(s, "BAD: handshake 3 of 4 is not signed with the key of the network");
        s->unknown++;
        return;
    }
    for (unsigned i = 0; i + 24 <= n - 8; i += 2 + plain[i + 1]) {
        if (plain[i] == 0xdd && !memcmp(plain + i + 2, "\x00\x0f\xac\x01", 4)) {
            memcpy(s->gtk, plain + i + 8, 16);
        }
    }
    wlog(s, "station: handshake 3 of 4, signature right");
    key_frame(s, f + 23, 0x030a, NULL, 0);
    sta_go(s, S_UP, 1000);
}

/* UMI_SET_KEY: the driver gives a key to the chip. */
static void sta_key(WaveState *s, int vap, const uint8_t *p)
{
    unsigned type = lduw_le_p(p + 4), sid = lduw_le_p(p + 2);

    wlog(s, "    key: %s, station %u, cipher %u, index %u", type ? "group" : "pairwise", sid, lduw_le_p(p + 6), lduw_le_p(p + 8));
    if (vap != (s->sta_radio << 8 | s->sta_vap)) {
        return;
    }
    if (type == 0 && sid == s->sta_sid) {
        memcpy(s->key_tk, p + (s->i29 ? 26 : 28), 16);
        s->got_tk = true;
    }
}

/* --- the station ------------------------------------------------------------------------------------------------- */
static bool look(WaveState *s)
{
    const char *e = s->plan[s->at], *c;
    int radio = -1;

    if (g_str_has_prefix(e, "5/") || g_str_has_prefix(e, "2/")) {
        radio = e[0] == '5';
        e += 2;
    }
    c = strchr(e, ':');
    g_strlcpy(s->psk, c ? c + 1 : "", sizeof(s->psk));
    g_strlcpy(s->ssid, e, c ? MIN(c - e + 1, sizeof(s->ssid)) : sizeof(s->ssid));
    for (unsigned i = 0; i < s->nbss; i++) {
        if (!strcmp(s->bss[i].ssid, s->ssid) && s->bss[i].rsn == !!c && (radio < 0 || radio == s->bss[i].radio)) {
            memcpy(s->bssid, s->bss[i].bssid, 6);
            s->sta_radio = s->bss[i].radio;
            s->sta_vap = s->bss[i].vap;
            s->sta_tids = s->bss[i].tids;
            s->got_tk = false;
            return true;
        }
    }
    return false;
}

static void sta_next(void *opaque)
{
    WaveState *s = opaque;
    uint8_t f[256] = { 0 };
    unsigned n;

    if (!s->running || s->step == S_OFF || !s->plan[s->at]) {
        return;
    }
    if (++s->tries > 10 && s->step != S_LOOK && s->step != S_ASLEEP) {
        wlog(s, "BAD: station: no answer from '%s', step %d", s->ssid, s->step);
        s->unknown++;
        sta_go(s, S_NEXT, 10);
        return;
    }
    switch (s->step) {
    case S_LOOK:
        if (look(s)) {
            wlog(s, "station: joins '%s' on radio %d%s", s->ssid, s->sta_radio, s->psk[0] ? " with WPA2" : ", open");
            if (s->psk[0]) {
                pmk_of(s);
            }
            sta_go(s, S_AUTH, 10);
            return;
        }
        break;
    case S_AUTH:
        n = mgmt_head(s, f, 11);
        f[n + 2] = 1;
        air_mgmt(s, f, n + 6);
        break;
    case S_ASSOC:
        n = mgmt_head(s, f, 0);
        n += assoc_body(f + n, s->ssid, s->sta_radio, s->psk[0]);
        air_mgmt(s, f, n);
        break;
    case S_KEYS:
        break;
    case S_UP:
        if (s->psk[0]) {
            bool ok = s->got_tk && !memcmp(s->key_tk, s->ptk + 32, 16);
            wlog(s, ok ? "station: OK, the chip was given the right key" : "BAD: the chip has no key for the station, or a wrong one");
            s->unknown += !ok;
        }
        /*
         * A Wi-Fi 6 client puts as many kinds of traffic in one frame as the network says it takes. The i29's firmware leaves that
         * off for every client: such a frame is an error of the block that answers the clients, and an assert (D15, task T165).
         */
        if (s->i29 && s->sta_tids > 1) {
            fw_assert(s, s->sta_radio, 170, 18, 4);
        }
        s->step = S_ARP;
        s->tries = 1;
        /* fall through */
    case S_ARP:
        arp_from(f, sta_mac, sta_ip);
        air_data(s, f, 60);
        break;
    case S_PING:
        memcpy(f, s->gw, 6); memcpy(f + 6, sta_mac, 6);
        memcpy(f + 12, "\x08\x00\x45\x00\x00\x54\x00\x01\x00\x00\x40\x01\x00\x00", 14);
        memcpy(f + 26, sta_ip, 4); memcpy(f + 30, ap_ip, 4);
        stw_be_p(f + 24, csum(f + 14, 20));
        f[34] = 8; f[38] = 0x47; f[41] = 1;
        for (int i = 42; i < 98; i++) {
            f[i] = i;
        }
        stw_be_p(f + 36, csum(f + 34, 64));
        air_data(s, f, 98);
        break;
    case S_ASLEEP:
        s->heard = true;
        break;
    case S_NEXT:
        if (getenv("WAVE_STAYS") && !s->plan[s->at + 1]) {
            wlog(s, "station: stays in '%s', asleep", s->ssid);
            s->step = S_ASLEEP;
            break;
        }
        if (s->tries == 1) {
            n = mgmt_head(s, f, 12);
            f[n] = 3;
            air_mgmt(s, f, n + 2);
            break;
        }
        s->at++;
        if (!s->plan[s->at]) {
            wlog(s, "station: end of the list, %d network(s) joined", s->joined);
            return;
        }
        sta_go(s, S_LOOK, 10);
        return;
    default:
        break;
    }
    timer_mod(s->sta, qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) + 2000);
}

static void sta_go(WaveState *s, int step, int ms)
{
    s->step = step;
    s->tries = 0;
    timer_mod(s->sta, qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) + ms);
}

/* What the access point sends */
static void sta_hears(WaveState *s, int c, const uint8_t *f, unsigned len)
{
    if (len >= 113 && !memcmp(f, sta_mac, 6) && f[12] == 0x88 && f[13] == 0x8e) {
        if (s->step == S_KEYS) {
            sta_eapol(s, f, len);
        }
    } else if (c == C_MTX && len >= 26 && !memcmp(f + 4, sta_mac, 6)) {
        if (f[0] == 0xb0 && s->step == S_AUTH && !lduw_le_p(f + 28)) {
            sta_go(s, S_ASSOC, 20);
        } else if (f[0] == 0x10 && s->step == S_ASSOC) {
            wlog(s, "station: association answered, status %u, AID %u", lduw_le_p(f + 26), lduw_le_p(f + 28) & 0x3fff);
            if (!lduw_le_p(f + 26)) {
                sta_go(s, s->psk[0] ? S_KEYS : S_UP, 1000);
            }
        } else if ((f[0] == 0xc0 || f[0] == 0xa0) && s->step != S_NEXT) {
            wlog(s, "BAD: the access point sends the station away, reason %u", lduw_le_p(f + 24));
            s->unknown++;
        }
    } else if (c == C_TX && len >= 42 && !memcmp(f, sta_mac, 6)) {
        if (s->step == S_ARP && f[12] == 8 && f[13] == 6 && f[21] == 2 && !memcmp(f + 28, ap_ip, 4)) {
            memcpy(s->gw, f + 22, 6);
            sta_go(s, S_PING, 20);
        } else if (s->step == S_PING && len >= 98 && f[12] == 8 && f[13] == 0 && f[23] == 1 && f[34] == 0 && f[97] == 97) {
            wlog(s, "station: OK, '%s' answers ARP and ping, every byte as sent", s->ssid);
            s->joined++;
            sta_go(s, S_NEXT, 500);
        }
    }
}

/* --- the crowd --------------------------------------------------------------------------------------------------- */
static void crowd_mac(uint8_t *mac, unsigned radio, unsigned i)
{
    memcpy(mac, "\x02\xc1\x1e\x48", 4);
    mac[4] = radio;
    mac[5] = i;
}

/* An open network is on the air: the first one of its radio has the crowd */
static void crowd_network(WaveState *s, unsigned radio, int bss)
{
    if (getenv("WAVE_CROWD") && !s->crowd[radio].bss) {
        s->crowd[radio].bss = bss;
        if (!timer_pending(s->crowd_timer)) {
            timer_mod(s->crowd_timer, qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) + 3000);
        }
    }
}

/* The network goes, and everybody with it. They come back when it does */
static void crowd_gone(WaveState *s, unsigned radio, int vap)
{
    if (radio < 2 && s->crowd[radio].bss && s->bss[s->crowd[radio].bss - 1].vap == vap) {
        memset(&s->crowd[radio], 0, sizeof(s->crowd[radio]));
    }
}

/* The next frame of one of them. What the station of WAVE_STA is and where, air_*() take from it: lent for the time of a frame. */
static void crowd_send(WaveState *s, unsigned radio, unsigned i)
{
    const uint8_t *bssid = s->bss[s->crowd[radio].bss - 1].bssid, ip[4] = { 192, 168, 8 + radio, 1 + i };
    int was_radio = s->sta_radio, was_vap = s->sta_vap, was_sid = s->sta_sid;
    bool was_heard = s->heard;
    uint8_t f[256] = { 0 }, mac[6];
    unsigned n;

    crowd_mac(mac, radio, i);
    s->sta_radio = radio;
    s->sta_vap = s->bss[s->crowd[radio].bss - 1].vap;
    s->sta_sid = s->crowd[radio].sta[i].sid;
    switch (s->crowd[radio].sta[i].step) {
    case C_AUTH:
        n = mgmt_from(f, 11, bssid, mac, s->crowd[radio].sta[i].tries);
        f[n + 2] = 1;
        air_mgmt(s, f, n + 6);
        break;
    case C_ASSOC:
        n = mgmt_from(f, 0, bssid, mac, s->crowd[radio].sta[i].tries);
        air_mgmt(s, f, n + assoc_body(f + n, s->bss[s->crowd[radio].bss - 1].ssid, radio, false));
        break;
    case C_ARP:
        arp_from(f, mac, ip);
        air_data(s, f, 60);
        break;
    default:
        break;
    }
    s->sta_radio = was_radio;
    s->sta_vap = was_vap;
    s->sta_sid = was_sid;
    s->heard = was_heard;
}

static void crowd_go(WaveState *s, unsigned radio, unsigned i, int step, int ms)
{
    s->crowd[radio].sta[i].step = step;
    s->crowd[radio].sta[i].tries = 0;
    s->crowd[radio].sta[i].next = qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) + ms;
}

/* Every 20 ms: at most 8 of each radio at once on their way in, each frame again after 2 s without an answer. */
static void crowd_step(void *opaque)
{
    WaveState *s = opaque;
    int64_t now = qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL);
    unsigned all = MIN(atoi(getenv("WAVE_CROWD")), CROWD_MAX);

    if (!s->running) {
        return;
    }
    for (unsigned r = 0; r < 2; r++) {
        unsigned busy = 0, out = 0, in = 0, refused = 0;

        for (unsigned i = 0; s->crowd[r].bss && i < all; i++) {
            int step = s->crowd[r].sta[i].step;

            busy += step >= C_AUTH && step <= C_ARP;
            in += step == C_IN;
            refused += step == C_REFUSED;
        }
        for (unsigned i = 0; s->crowd[r].bss && i < all; i++) {
            int step = s->crowd[r].sta[i].step;

            if (step == C_OUT) {
                out++;
                if (busy >= 8 || now < s->crowd[r].sta[i].next) {
                    continue;
                }
                busy++;
                crowd_go(s, r, i, C_AUTH, 0);
            } else if (step == C_IN || step == C_REFUSED || now < s->crowd[r].sta[i].next) {
                continue;
            }
            if (++s->crowd[r].sta[i].tries > 10) {
                wlog(s, "BAD: crowd: radio %u station %u: no answer, step %d", r, i, step);
                s->unknown++;
                crowd_go(s, r, i, C_REFUSED, 0);
                continue;
            }
            crowd_send(s, r, i);
            s->crowd[r].sta[i].next = now + 2000;
        }
        if (s->crowd[r].bss && !busy && !out && !s->crowd[r].said) {
            wlog(s, "crowd: radio %u: %u of %u in '%s', %u refused", r, in, all, s->bss[s->crowd[r].bss - 1].ssid, refused);
            s->crowd[r].said = true;
        }
    }
    timer_mod(s->crowd_timer, now + 20);
}

/* What the access point sends to one of them, under the number that it has: hd is the first word of the descriptor */
static void crowd_hears(WaveState *s, int c, const uint8_t *f, unsigned len, uint32_t hd)
{
    const uint8_t *to = c == C_MTX ? f + 4 : f;
    unsigned r = to[4] & 1, i = to[5], step;

    if (len < 26 || i >= CROWD_MAX || memcmp(to, "\x02\xc1\x1e\x48", 4)) {
        return;
    }
    step = s->crowd[r].sta[i].step;
    if (c == C_TX && (hd & 0xff) != s->crowd[r].sta[i].sid) {
        wlog(s, "BAD: crowd: radio %u station %u has the number %d, a frame for it left under %u", r, i, s->crowd[r].sta[i].sid, hd & 0xff);
        s->unknown++;
    } else if (c == C_TX && step == C_ARP && f[12] == 8 && f[13] == 6 && f[21] == 2 && !memcmp(f + 28, ap_ip, 4)) {
        crowd_go(s, r, i, C_IN, 0);
    } else if (c == C_MTX && f[0] == 0xb0 && step == C_AUTH) {
        crowd_go(s, r, i, lduw_le_p(f + 28) ? C_REFUSED : C_ASSOC, 0);
    } else if (c == C_MTX && f[0] == 0x10 && step == C_ASSOC) {
        if (lduw_le_p(f + 26)) {
            wlog(s, "crowd: radio %u station %u is refused, status %u", r, i, lduw_le_p(f + 26));
            crowd_go(s, r, i, C_REFUSED, 0);
        } else {
            crowd_go(s, r, i, C_ARP, 500);
        }
    } else if (c == C_MTX && (f[0] == 0xc0 || f[0] == 0xa0) && step != C_REFUSED) {
        wlog(s, "crowd: radio %u station %u is sent away, reason %u", r, i, lduw_le_p(f + 24));
        s->crowd[r].said = false;
        crowd_go(s, r, i, C_OUT, 7000);         /* 5 s: hostapd forgets it at that very moment */
    }
}

/*
 * The station numbers of the i29's firmware: 128 for each radio, the last one is never given. A number is asked for, then its station
 * added; the station goes before its number.
 */
static void sid_req(WaveState *s, unsigned id, unsigned radio, uint8_t *p)
{
    unsigned sid = lduw_le_p(p), i, want;

    if (id == UM_MAN_REQUEST_SID_REQ) {
        for (i = 0; i < I29_SIDS - 1 && s->sid[radio][i] != SID_FREE; i++) {
        }
        p[8] = i == I29_SIDS - 1;               /* u8Status */
        if (p[8]) {
            return;
        }
        s->sid[radio][i] = SID_GIVEN;
        stw_le_p(p + 6, i);
        if (!memcmp(p, "\x02\xc1\x1e\x48", 4) && p[4] == radio && p[5] < CROWD_MAX) {
            s->crowd[radio].sta[p[5]].sid = i;
        }
        return;
    }
    want = id == UM_MAN_STA_REMOVE_REQ ? SID_ADDED : SID_GIVEN;
    if (sid >= I29_SIDS || s->sid[radio][sid] != want) {
        wlog(s, "BAD: station number %u of radio %u: %s", sid, radio, id == UM_MAN_STA_ADD_REQ ? "added without having been asked for, or twice" :
             id == UM_MAN_STA_REMOVE_REQ ? "removed without having been added" : "given back before its station, or twice");
        s->unknown++;
        return;
    }
    s->sid[radio][sid] = id == UM_MAN_STA_ADD_REQ ? SID_ADDED : id == UM_MAN_STA_REMOVE_REQ ? SID_GIVEN : SID_FREE;
}

static void host_tx(WaveState *s, int c)
{
    uint8_t hd[20], data[2048];
    uint32_t len, addr;

    if (!s->ring[c].n) {
        wlog(s, "BAD: frame before the rings are known");
        s->unknown++;
        return;
    }
    pci_dma_read(&s->pdev, s->ring[c].base + 20 * s->ring[c].rd, hd, 20);
    s->ring[c].rd = (s->ring[c].rd + 1) % s->ring[c].n;
    addr = ldl_le_p(hd + 8);
    len = MIN(ldl_le_p(hd + 12) & 0xffff, sizeof(data));
    addr += ldl_le_p(hd + 12) >> 23 & 7;
    pci_dma_read(&s->pdev, addr, data, len);
    wlog(s, "%s frame: hd %08x %08x %08x %08x %08x len %u", c == C_TX ? "data" : "mgmt", ldl_le_p(hd), ldl_le_p(hd + 4), ldl_le_p(hd + 8),
         ldl_le_p(hd + 12), ldl_le_p(hd + 16), len);
    hexlog(s, "", data, MIN(len, 96));
    sta_hears(s, c, data, len);
    crowd_hears(s, c, data, len, ldl_le_p(hd));
    /* sent: the descriptor goes back, owned by the host */
    if (c == C_MTX) {
        stl_le_p(hd, ldl_le_p(hd) | 1u << 30);      /* acknowledged by the station */
    }
    stl_le_p(hd + 12, ldl_le_p(hd + 12) ^ 0x80000000u);
    pci_dma_write(&s->pdev, s->ring[c].base + 20 * s->ring[c].wr, hd, 20);
    s->ring[c].wr = (s->ring[c].wr + 1) % s->ring[c].n;
    s->out[c]++;
}

/* An empty receive buffer, through the RX ring (RX_IN). Kept until a frame needs it. */
static void host_gives_buffer(WaveState *s)
{
    uint8_t hd[20];

    s->given++;
    if (!s->ring[C_RX].n) {
        return;                 /* before the rings are known: read later, in order */
    }
    pci_dma_read(&s->pdev, s->ring[C_RX].base + 20 * ((s->given - 1) % s->ring[C_RX].n), hd, 20);
}

static uint64_t wave_read(void *opaque, hwaddr a, unsigned size)
{
    WaveState *s = opaque;

    if (a >= MEM_SIZE) {
        return 0xffffffff;
    }
    if (size == 4) {
        switch (a) {
        case R_SYSTEM_INFO: return s->aux ? 0 : 0x0910;
        case R_RCU_BOOT: return 0x3007;
        case R_PLL_LOCK: return 1;
        case R_EFUSE_STATUS: return 2;
        case R_EFUSE_DATA: return 0;
        case R_FCSI_BUSY: return 0;
        case R_IRQ_STATUS: return irq_status(s);
        case R_IRQ_MASK: return s->mask;
        case R_TSF_LOW: return (uint32_t)qemu_clock_get_us(QEMU_CLOCK_VIRTUAL);
        case R_TSF_HIGH: return qemu_clock_get_us(QEMU_CLOCK_VIRTUAL) >> 32;
        }
        for (int i = 0; i < C_N; i++) {
            if (a == ctr[i].out_count) {
                return s->out[i];
            }
        }
    }
    return ldn_le_p(s->mem + a, size);
}

static void wave_write(void *opaque, hwaddr a, uint64_t v, unsigned size)
{
    WaveState *s = opaque;

    if (a >= MEM_SIZE) {
        return;
    }
    stn_le_p(s->mem + a, size, v);
    if (s->aux) {
        return;
    }
    s->copied += size;
    if (size != 4) {
        return;
    }
    for (int c = 0; c < 3; c++) {
        if (a == CPU_SECURE(c)) {
            s->key[c] = v == 0xAAAA ? 1 : v == 0x5555 && s->key[c] == 1 ? 2 : 0;
            return;
        }
        if (a == cpu_ctl[c]) {
            if (cpu_ctl_write(s, c, v) && c == 2) {
                if (v & 2) {
                    fw_reset(s);
                } else if ((v & 1) && !s->start_failed) {
                    timer_mod(s->boot, qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) + 40);
                } else if (v & 1) {
                    wlog(s, "the firmware does not start");
                }
            }
            return;
        }
    }
    for (int c = 0; c < 3; c++) {
        s->key[c] = 0;          /* the unlock is for the very next write only */
    }
    switch (a) {
    case R_IRQ_MASK:
        s->mask = v;
        irq_update(s);
        return;
    case R_PHI_CLEAR:
        s->control = false;
        irq_update(s);
        return;
    case R_SOFT_RESET:
        wlog(s, "chip reset");
        fw_reset(s);
        memset(s->cpu, 0, sizeof(s->cpu));
        return;
    }
    for (int i = 0; i < C_N; i++) {
        if (a == ctr[i].out_sub) {
            if (v > s->out[i]) {
                wlog(s, "BAD: the driver acknowledges %u of %u on counter %d", (unsigned)v, s->out[i], i);
                s->unknown++;
                v = s->out[i];
            }
            s->out[i] -= v;
            irq_update(s);
            return;
        }
        if (a == ctr[i].in_add) {
            if (!s->running && i != C_RX) {
                wlog(s, "BAD: the driver rings while the firmware is stopped");
                s->unknown++;
                return;
            }
            while (v--) {
                if (i == C_MBOX) {
                    uint8_t *slot = s->mem + SHRAM + FIFO_REQ_AT + 4 * s->req_rd;
                    uint32_t desc = ldl_le_p(slot);
                    s->req_rd = (s->req_rd + 1) % FIFO_N;
                    if (!answer_ms() || s->ntodo == FIFO_N) {
                        fw_request(s, desc);
                    } else {
                        s->todo[s->ntodo++] = desc;
                        if (s->ntodo == 1) {
                            timer_mod(s->work, qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) + answer_ms());
                        }
                    }
                } else if (i == C_TX || i == C_MTX) {
                    host_tx(s, i);
                } else if (i == C_RX) {
                    host_gives_buffer(s);
                }
            }
            irq_update(s);
            return;
        }
    }
}

static const MemoryRegionOps wave_ops = {
    .read = wave_read,
    .write = wave_write,
    /* The bridge of the i29 does not swap (lantiq,outbound-swap = 0): on this big-endian processor a register is read with its own
     * value. The other order would hide a driver that swaps too much. */
    .endianness = DEVICE_BIG_ENDIAN,
    .impl = { .min_access_size = 1, .max_access_size = 4 },
    .valid = { .min_access_size = 1, .max_access_size = 4 },
};

static void wave_realize(PCIDevice *pdev, Error **errp)
{
    WaveState *s = WAVE(pdev);
    const char *e = getenv("WAVE_LOG");

    s->mem = g_malloc0(MEM_SIZE);
    s->nrds = getenv("WAVE_RDS") ? atoi(getenv("WAVE_RDS")) : 20480;
    if (e && !s->aux) {
        s->log = fopen(e, "w");
    }
    s->i29 = !g_strcmp0(getenv("WAVE_FW"), "i29");
    stl_le_p(s->mem + R_CLOCK_SELECT, 1);       /* slow clock, until the driver starts the PLL */
    s->boot = timer_new_ms(QEMU_CLOCK_VIRTUAL, fw_boot, s);
    s->work = timer_new_ms(QEMU_CLOCK_VIRTUAL, fw_work, s);
    s->sta = timer_new_ms(QEMU_CLOCK_VIRTUAL, sta_next, s);
    s->crowd_timer = timer_new_ms(QEMU_CLOCK_VIRTUAL, crowd_step, s);
    s->take[0] = timer_new_ms(QEMU_CLOCK_VIRTUAL, beacon_take0, s);
    s->take[1] = timer_new_ms(QEMU_CLOCK_VIRTUAL, beacon_take1, s);
    s->interf = timer_new_ms(QEMU_CLOCK_VIRTUAL, interf_sample, s);
    s->radar = timer_new_ms(QEMU_CLOCK_VIRTUAL, radar, s);
    pci_config_set_interrupt_pin(pdev->config, 1);
    memory_region_init_io(&s->mmio, OBJECT(s), &wave_ops, s, "wave600b", BAR_SIZE);
    pci_register_bar(pdev, 0, PCI_BASE_ADDRESS_SPACE_MEMORY, &s->mmio);
}

static Property wave_props[] = {
    DEFINE_PROP_BOOL("aux", WaveState, aux, false),
    DEFINE_PROP_END_OF_LIST(),
};

static void wave_class_init(ObjectClass *klass, void *data)
{
    DeviceClass *dc = DEVICE_CLASS(klass);
    PCIDeviceClass *k = PCI_DEVICE_CLASS(klass);

    k->realize = wave_realize;
    k->vendor_id = 0x8086;
    k->device_id = 0x09d0;
    k->subsystem_vendor_id = 0x8086;
    k->subsystem_id = 0x09d0;
    k->class_id = PCI_CLASS_NETWORK_OTHER;
    device_class_set_props(dc, wave_props);
    set_bit(DEVICE_CATEGORY_NETWORK, dc->categories);
    dc->desc = "MaxLinear WAV600 rev. B, with a stand-in for its firmware";
}

static const TypeInfo wave_info = {
    .name = TYPE_WAVE,
    .parent = TYPE_PCI_DEVICE,
    .instance_size = sizeof(WaveState),
    .class_init = wave_class_init,
    .interfaces = (InterfaceInfo[]) { { INTERFACE_CONVENTIONAL_PCI_DEVICE }, { } },
};

static void wave_register(void) { type_register_static(&wave_info); }
type_init(wave_register)
