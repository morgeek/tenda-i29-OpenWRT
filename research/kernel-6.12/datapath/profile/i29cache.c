// SPDX-License-Identifier: GPL-2.0-only
/*
 * QEMU plugin: what one part of a MIPS kernel costs on caches the size of those of the i29.
 * L1 32 KB instructions + 32 KB data, 4 ways; L2 256 KB, 8 ways; lines of 32 bytes (boot log of the i29). LRU.
 *
 * fwd.c marks its own code with instructions that do nothing (sll $0, $0, N):
 *   27 stop and write the counts, 28 start, 29 the hardware starts to work, 30 it has finished,
 *   25 and 26 around one access per line that the driver has just written back and invalidated,
 *   24 before two accesses that give the first and the last byte of the frame buffers,
 *   21 before one write that stands for PrepareForStore: the line enters the caches without being read,
 *   22 from here on, another core of the i29 does the work; 23 the first one again (rx_spread). QEMU runs both in turn.
 * What the "hardware" executes is not counted. What it writes leaves the caches, as the frames that a DMA writes.
 *
 * Coherence. QEMU has no caches, so a forgotten write-back would go unseen. Here every line of the frame buffers that the
 * processor touched counts as cached until the driver gives it back, however long that takes. Two faults are reported in
 * OUT.coherence: the hardware reads a line that the processor changed, or writes a line that the processor may still hold.
 *
 * Output, one line per instruction address and core:  A address runs l1i_miss l1i_l2_miss l1d_miss l1d_l2_miss word core
 * Each core has its L1, both share the L2. A line that one core writes leaves the L1 of the other, whose next access to it
 * is counted as one to the L2.
 * Not modelled: the second thread that shares the L1, the TLB, the write buffers, the time that one core waits for the other.
 * The set is taken from the virtual address, also for modules, which are not mapped one to one.
 */
#include <glib.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "qemu-plugin.h"

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;

#define LINE 5
struct cache { unsigned ways, sets; uint32_t *tag; uint64_t *used; };
struct insn { uint32_t pc, word; uint64_t n[2][5]; };

static struct cache l1i[2], l1d[2], l2;
static int core;
static uint64_t now;
static GHashTable *insns;
static qemu_plugin_id_t id;
static const char *out = "profile";
static int device, on, armed, parts, syncing, ranging, preparing;
static uint32_t pool, pool_end;
static uint8_t *held;		/* per line of the frame buffers: 1 may be cached, 2 changed by the processor */
static uint64_t faults[2];
static struct { uint32_t addr, pc; } first[2];

static void make(struct cache *c, unsigned kb, unsigned ways)
{
	c->ways = ways;
	c->sets = (kb << 10) / (ways << LINE);
	c->tag = calloc(ways * c->sets, sizeof(*c->tag));
	c->used = calloc(ways * c->sets, sizeof(*c->used));
}

/* Returns true on a miss. @drop: only take the line out */
static bool touch(struct cache *c, uint32_t addr, bool drop)
{
	uint32_t line = addr >> LINE, set = line % c->sets, i, old = 0;
	uint32_t *tag = c->tag + set * c->ways;
	uint64_t *used = c->used + set * c->ways;

	for (i = 0; i < c->ways; i++) {
		if (used[i] && tag[i] == line) {
			used[i] = drop ? 0 : ++now;
			return false;
		}
		if (used[i] < used[old])
			old = i;
	}
	if (!drop) {
		tag[old] = line;
		used[old] = ++now;
	}
	return true;
}

static void run(unsigned int cpu, void *p)
{
	struct insn *in = p;

	if (device || syncing)
		return;
	in->n[core][0] += on;
	if (touch(&l1i[core], in->pc, false)) {
		in->n[core][1] += on;
		in->n[core][2] += touch(&l2, in->pc, false) && on;
	}
}

static void check(uint32_t a, uint32_t pc, bool store)
{
	uint8_t *h = &held[(a >> LINE) - (pool >> LINE)];

	if (syncing) {
		*h = 0;
	} else if (!device) {
		*h |= store ? 3 : 1;
	} else if (*h & (store ? 1 : 2)) {
		if (!faults[store]++) {
			first[store].addr = a;
			first[store].pc = pc;
		}
	}
}

static void mem(unsigned int cpu, qemu_plugin_meminfo_t info, uint64_t vaddr, void *p)
{
	struct insn *in = p;
	uint32_t a = vaddr;

	if (ranging) {
		if (ranging++ == 1) {
			pool = a;
		} else if (!held) {
			pool_end = a;
			held = calloc((pool_end >> LINE) - (pool >> LINE) + 1, 1);
		}
		ranging %= 3;
		return;
	}
	if (held && a >= pool && a <= pool_end)
		check(a, in->pc, qemu_plugin_mem_is_store(info));
	if (syncing || (device && qemu_plugin_mem_is_store(info))) {
		touch(&l1d[0], a, true);
		touch(&l1d[1], a, true);
		touch(&l2, a, true);
		return;
	}
	if (device)
		return;
	if (qemu_plugin_mem_is_store(info))
		touch(&l1d[!core], a, true);
	if (preparing) {		/* takes the place of other lines, as any line that comes in, but nobody waits for it */
		preparing = 0;
		if (touch(&l1d[core], a, false))
			touch(&l2, a, false);
		return;
	}
	if (touch(&l1d[core], a, false)) {
		in->n[core][3] += on;
		in->n[core][4] += touch(&l2, a, false) && on;
	}
}

static void write_line(gpointer key, gpointer val, gpointer f)
{
	struct insn *in = val;

	for (int c = 0; c < 2; c++)
		if (in->n[c][0])
			fprintf(f, "A %08x %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 " %08x %d\n", in->pc,
				in->n[c][0], in->n[c][1], in->n[c][2], in->n[c][3], in->n[c][4], in->word, c);
	memset(in->n, 0, sizeof(in->n));
}

static void translate(qemu_plugin_id_t i, struct qemu_plugin_tb *tb);
static void arm(qemu_plugin_id_t i)
{
	qemu_plugin_register_vcpu_tb_trans_cb(i, translate);
}

static void mark(unsigned int cpu, void *p)
{
	char name[300];
	FILE *f;

	switch (GPOINTER_TO_INT(p)) {
	case 28:
		if (!armed) {	/* the kernel started without being watched: translate everything again */
			armed = 1;
			qemu_plugin_reset(id, arm);
		}
		on = 1;
		break;
	case 27:
		on = 0;
		snprintf(name, sizeof(name), "%s.%d", out, parts++);
		f = fopen(name, "w");
		g_hash_table_foreach(insns, write_line, f);
		fclose(f);
		snprintf(name, sizeof(name), "%s.coherence", out);
		f = fopen(name, "w");
		fprintf(f, "%" PRIu64 " %" PRIu64 " (changed lines read, held lines written, by the hardware), %u KB of buffers watched",
			faults[0], faults[1], held ? (pool_end + 1 - pool) >> 10 : 0);
		for (int k = 0; k < 2; k++)
			if (faults[k])
				fprintf(f, " first %s: %08x at %08x", k ? "write" : "read", first[k].addr, first[k].pc);
		fprintf(f, "\n");
		fclose(f);
		break;
	case 21:
		preparing = 1;
		break;
	case 22:
	case 23:
		core = GPOINTER_TO_INT(p) == 22;
		break;
	case 24:
		ranging = 1;
		break;
	case 25:
		syncing++;
		break;
	case 26:
		syncing--;
		break;
	case 29:
		device++;
		break;
	case 30:
		device--;
		break;
	}
}

static void translate(qemu_plugin_id_t i, struct qemu_plugin_tb *tb)
{
	size_t n = qemu_plugin_tb_n_insns(tb), k;

	for (k = 0; k < n; k++) {
		struct qemu_plugin_insn *q = qemu_plugin_tb_get_insn(tb, k);
		uint32_t pc = qemu_plugin_insn_vaddr(q), word = 0;
		uint8_t b[4] = {};
		struct insn *in;

		qemu_plugin_insn_data(q, b, 4);
		word = (uint32_t)b[0] << 24 | b[1] << 16 | b[2] << 8 | b[3];
		if (armed) {
			in = g_hash_table_lookup(insns, GUINT_TO_POINTER(pc));
			if (!in) {
				in = calloc(1, sizeof(*in));
				in->pc = pc;
				g_hash_table_insert(insns, GUINT_TO_POINTER(pc), in);
			}
			in->word = word;
			qemu_plugin_register_vcpu_insn_exec_cb(q, run, QEMU_PLUGIN_CB_NO_REGS, in);
			qemu_plugin_register_vcpu_mem_cb(q, mem, QEMU_PLUGIN_CB_NO_REGS, QEMU_PLUGIN_MEM_RW, in);
		}
		if (!(word & ~0x7c0u) && (word >> 6) >= 21 && (word >> 6) <= 30)
			qemu_plugin_register_vcpu_insn_exec_cb(q, mark, QEMU_PLUGIN_CB_NO_REGS, GINT_TO_POINTER(word >> 6));
	}
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t i, const qemu_info_t *info, int argc, char **argv)
{
	unsigned kb[3] = { 32, 32, 256 };

	for (int k = 0; k < argc; k++) {
		if (!strncmp(argv[k], "out=", 4))
			out = strdup(argv[k] + 4);
		else if (!strncmp(argv[k], "l1i=", 4))
			kb[0] = atoi(argv[k] + 4);
		else if (!strncmp(argv[k], "l1d=", 4))
			kb[1] = atoi(argv[k] + 4);
		else if (!strncmp(argv[k], "l2=", 3))
			kb[2] = atoi(argv[k] + 3);
		else
			return -1;
	}
	for (int k = 0; k < 2; k++) {
		make(&l1i[k], kb[0], 4);
		make(&l1d[k], kb[1], 4);
	}
	make(&l2, kb[2], 8);
	insns = g_hash_table_new(NULL, NULL);
	id = i;
	qemu_plugin_register_vcpu_tb_trans_cb(i, translate);
	return 0;
}
