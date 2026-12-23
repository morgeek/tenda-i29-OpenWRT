#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The SPI flash driver of the 6.12 kernel against a model of the GRX500 controller and of the flash, on the PC.

    python3 test_grx500_spi.py <kernel tree, already patched, or its spi-lantiq-ssc.c>

The kernel's file is compiled as it is, with small stand-ins for its headers. The model follows what Tenda's kernel does with the
registers (docs/history/DTS_REVIEW.md): events kept at 0xf8 until written back, interrupt lines seen on their rising edge only, flash
on output 1. Interrupts come late by random amounts. Does not prove: the chip itself.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

KERNEL = r"""
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef int irqreturn_t;
#define __iomem
#define BIT(n) (1u << (n))
#define GENMASK(h, l) ((0xffffffffu >> (31 - (h))) & ~((1u << (l)) - 1))
#define IRQ_HANDLED 1
#define IRQ_NONE 0
#define ENOMEM 12
#define EINVAL 22
#define EIO 5
#define WARN_ON(x) ((x) ? (printf("WARN_ON\n"), exit(3)) : (void)0)
#define SPI_CPHA 1
#define SPI_CPOL 2
#define SPI_MODE_0 0
#define SPI_CS_HIGH 4
#define SPI_LSB_FIRST 8
#define SPI_LOOP 0x20
#define SPI_BPW_RANGE_MASK(a, b) 0
#define SPI_BPW_MASK(a) 0
#define WQ_MEM_RECLAIM 0
#define IS_ERR(p) (!(p))
#define PTR_ERR(p) (-22)
#define MODULE_DEVICE_TABLE(a, b)
#define MODULE_DESCRIPTION(a)
#define MODULE_AUTHOR(a)
#define MODULE_LICENSE(a)
#define MODULE_ALIAS(a)
#define module_platform_driver(d)
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#define do_div(n, b) ((n) /= (b))
#define msecs_to_jiffies(m) (m)
#define time_after_eq(a, b) ((long)((a) - (b)) >= 0)
#define dev_dbg(d, ...) ((void)(d))
#define dev_info(d, ...) ((void)(d))
#define dev_err(d, ...) ((void)(d), errors++)
typedef int spinlock_t;
typedef irqreturn_t (*irq_handler_t)(int, void *);
struct clk { unsigned long rate; };
struct device_node { const char *compatible; int base_cs; };
struct device { struct device_node *of_node; };
struct platform_device { struct device dev; void *priv; };
struct of_device_id { const char *compatible; const void *data; };
struct platform_driver { int (*probe)(struct platform_device *); void (*remove)(struct platform_device *); void (*remove_new)(struct platform_device *); struct { const char *name; const struct of_device_id *of_match_table; } driver; };
struct work_struct { void (*fn)(struct work_struct *); };
struct workqueue_struct { int x; };
struct spi_controller;
struct spi_device { struct spi_controller *controller; unsigned cs; u32 mode; };
struct spi_transfer { const void *tx_buf; void *rx_buf; unsigned len, speed_hz, bits_per_word; };
struct spi_message { struct spi_device *spi; int status; };
struct spi_controller { struct device dev; int num_chipselect; bool use_gpio_descriptors; u32 mode_bits, bits_per_word_mask; struct spi_message *cur_msg;
	int (*setup)(struct spi_device *); void (*set_cs)(struct spi_device *, bool); void (*handle_err)(struct spi_controller *, struct spi_message *);
	int (*prepare_message)(struct spi_controller *, struct spi_message *); int (*unprepare_message)(struct spi_controller *, struct spi_message *);
	int (*transfer_one)(struct spi_controller *, struct spi_device *, struct spi_transfer *); void *data; };
static int errors;

/* --- the controller: FIFOs of 32 words, events kept at 0xf8, three lines to the interrupt controller --- */
struct word { u8 b[4]; int n; };
static struct { u32 con, rxfcon, txfcon, brt, gpocon, irnen, irncr, err; bool active; u8 out; struct word tx[32], rx[32]; int txn, rxn; u32 todo; struct word got;
	struct word shift; int shifting; } hw;
static bool line[3], pending[3], irqs_off, in_irq, finalized;	/* T, R, E: the bits of IRNEN */
static irq_handler_t handler[3]; static void *handler_data;
static struct work_struct *queued;
static double now;			/* microseconds */
#define jiffies ((unsigned long)(now / 1000))
static unsigned seed = 1;
static unsigned rnd(void) { seed = seed * 1103515245u + 12345u; return (seed >> 16) & 0x7fff; }

/* --- the flash, on output 1 --- */
#define SIZE 0x20000
static u8 mem[SIZE];
static struct { bool sel, wel; int n; u8 op; u32 addr; } nor;
static bool selected(void) { return (hw.gpocon & BIT(9)) && !(hw.out & 2); }
static u8 nor_byte(u8 in)
{
	u8 out = 0xff; int n = nor.n;
	if (!selected()) return 0xff;
	nor.n++;
	if (n == 0) { nor.op = in; nor.addr = 0; if (in == 0x06) nor.wel = true; return out; }
	switch (nor.op) {
	case 0x9f: { static const u8 id[3] = { 0xef, 0x40, 0x18 }; return n <= 3 ? id[n - 1] : 0xff; }
	case 0x05: return nor.wel ? 2 : 0;
	case 0x03: case 0x0b: case 0x02: case 0x20:
		if (n <= 3) { nor.addr = nor.addr << 8 | in; return out; }
		if (nor.op == 0x03 || (nor.op == 0x0b && n > 4)) return mem[nor.addr++ % SIZE];
		if (nor.op == 0x02 && nor.wel) { mem[nor.addr % SIZE] &= in; nor.addr = (nor.addr & ~0xffu) | ((nor.addr + 1) & 0xff); }
	}
	return out;
}
static void nor_select(void)
{
	bool s = selected();
	if (nor.sel && !s) {
		if (nor.op == 0x20 && nor.n == 4 && nor.wel) memset(mem + (nor.addr & (SIZE - 1) & ~0xfffu), 0xff, 4096);
		if (nor.op == 0x20 || nor.op == 0x02) nor.wel = false;
	}
	if (s && !nor.sel) { nor.n = 0; nor.op = 0; }
	nor.sel = s;
}

static void lines(void)
{
	for (int i = 0; i < 3; i++) {
		bool l = hw.irncr & hw.irnen & BIT(i);
		if (l && !line[i]) pending[i] = true;		/* rising edge */
		line[i] = l;
	}
}
static void event(u32 bits) { hw.irncr |= bits; lines(); }
static bool busy(void) { return hw.shifting || hw.todo; }
static void push_rx(struct word w) { if (hw.rxn == 32) { hw.err |= BIT(9); event(4); return; } hw.rx[hw.rxn++] = w; if (hw.rxn == (int)((hw.rxfcon >> 8) & 63)) event(2); }
static void byte_time(void)		/* one byte on the wire */
{
	now += 0.32;
	if (!hw.active) return;
	if (!(hw.con & 1)) {		/* transmitter on: one byte per word at 8 bits */
		if (!hw.shifting && hw.txn) {
			hw.shift = hw.tx[0]; hw.shifting = 1; memmove(hw.tx, hw.tx + 1, sizeof(hw.tx[0]) * --hw.txn);
			if (hw.txn <= (int)((hw.txfcon >> 8) & 63)) event(1);
		}
		if (hw.shifting) {
			u8 in = nor_byte(hw.shift.b[0]); hw.shifting = 0;
			if (!(hw.con & 2)) push_rx((struct word){ { in }, 1 });
		}
	} else if (hw.todo) {		/* receiver alone: packs four bytes a word */
		hw.got.b[hw.got.n++] = nor_byte(0); hw.todo--;
		if (hw.got.n == 4 || !hw.todo) { push_rx(hw.got); hw.got.n = 0; if (!hw.todo) event(2); }
	}
}
static void tick(void) { for (unsigned n = rnd() % 4; n--; ) byte_time(); }
static void deliver(void)		/* interrupts come when they can, not at once */
{
	if (irqs_off || in_irq) return;
	for (int i = 0; i < 3; i++)
		if (pending[i] && rnd() % 8 < 3) { pending[i] = false; in_irq = true; handler[i](i, handler_data); in_irq = false; }
}

static u8 regs[1];
static u32 __raw_readl(const volatile void *p)
{
	u32 reg = (const u8 *)p - regs, v = 0;
	tick();
	switch (reg) {
	case 0x08: return 32u << 24 | 32u << 16 | 9;
	case 0x10: return hw.con;
	case 0x14: if (hw.rxn) v |= (u32)(hw.rx[0].n & 7) << 28; return v | (busy() ? BIT(13) : 0) | hw.err | (hw.active ? 1 : 0) | 2;
	case 0x24:
		if (!hw.rxn) { hw.err |= BIT(12); event(4); return 0; }
		{ struct word w = hw.rx[0]; memmove(hw.rx, hw.rx + 1, sizeof(hw.rx[0]) * --hw.rxn);
		  if (w.n == 4) memcpy(&v, w.b, 4); else for (int i = 0; i < w.n; i++) v = v << 8 | w.b[i]; return v; }	/* a full word is stored as it is */
	case 0x30: return hw.rxfcon;
	case 0x34: return hw.txfcon;
	case 0x38: return (u32)hw.txn << 8 | (u32)hw.rxn;
	case 0x70: return hw.gpocon;
	case 0x84: return hw.todo;
	case 0xf4: return hw.irnen;
	case 0xf8: return hw.irncr;
	}
	return 0;
}
static void __raw_writel(u32 v, volatile void *p)
{
	u32 reg = (u8 *)p - regs;
	tick();
	switch (reg) {
	case 0x10: hw.con = v; break;
	case 0x18: if (v & 1) { if (busy() || hw.txn) { printf("      controller stopped in the middle of a transfer\n"); errors++; } hw.active = false; } if (v & 2) hw.active = true; if (v & 0xf50) hw.err = 0; break;
	case 0x20: if (hw.txn == 32) { hw.err |= BIT(8); event(4); break; } hw.tx[hw.txn].b[0] = v; hw.tx[hw.txn++].n = 1; break;
	case 0x30: hw.rxfcon = v & ~2u; if (v & 2) { hw.rxn = 0; hw.got.n = 0; } break;
	case 0x34: hw.txfcon = v & ~2u; if (v & 2) hw.txn = 0; break;
	case 0x40: hw.brt = v; break;
	case 0x70: hw.gpocon = v; nor_select(); break;
	case 0x78: hw.out &= ~(v & 0xff); hw.out |= v >> 8; nor_select(); break;
	case 0x80: hw.todo = v & 0xffff; break;
	case 0xf4: hw.irnen = v; lines(); break;
	case 0xf8: hw.irncr &= ~v; lines(); break;
	}
}

/* --- the kernel around the driver --- */
#define spin_lock_init(l) ((void)(l))
#define spin_lock(l) ((void)(l))
#define spin_unlock(l) ((void)(l))
#define spin_lock_irqsave(l, f) do { (f) = irqs_off; irqs_off = true; (void)(l); } while (0)
#define spin_unlock_irqrestore(l, f) do { irqs_off = (f); (void)(l); } while (0)
static void cond_resched(void) { tick(); deliver(); }
static bool queue_work(struct workqueue_struct *w, struct work_struct *k) { (void)w; queued = k; return true; }
static void flush_workqueue(struct workqueue_struct *w) { (void)w; }
static void destroy_workqueue(struct workqueue_struct *w) { (void)w; }
static struct workqueue_struct wq0;
#define alloc_ordered_workqueue(...) (&wq0)
#define INIT_WORK(w, f) ((w)->fn = (f))
static const char *dev_name(struct device *d) { (void)d; return "16800000.spi"; }
static struct clk fpi = { 200000000 };
static unsigned long clk_get_rate(struct clk *c) { return c->rate; }
static struct clk *clk_get(struct device *d, const char *n) { (void)d; (void)n; return &fpi; }
static void clk_put(struct clk *c) { (void)c; }
static struct clk *devm_clk_get_enabled(struct device *d, const char *n) { (void)d; (void)n; return &fpi; }
static struct spi_controller ctl; static void *ctl_data;
static struct spi_controller *spi_alloc_host(struct device *d, size_t n) { (void)d; memset(&ctl, 0, sizeof(ctl)); free(ctl_data); ctl.data = ctl_data = calloc(1, n); return &ctl; }
static void *spi_controller_get_devdata(struct spi_controller *c) { return c->data; }
static int spi_register_controller(struct spi_controller *c) { (void)c; return 0; }
static void spi_unregister_controller(struct spi_controller *c) { (void)c; }
static struct spi_controller *spi_controller_get(struct spi_controller *c) { return c; }
static void spi_controller_put(struct spi_controller *c) { (void)c; }
static void spi_finalize_current_transfer(struct spi_controller *c) { (void)c; finalized = true; }
static unsigned spi_get_chipselect(struct spi_device *s, int i) { (void)i; return s->cs; }
static void *spi_get_csgpiod(struct spi_device *s, int i) { (void)s; (void)i; return 0; }
static void platform_set_drvdata(struct platform_device *p, void *d) { p->priv = d; }
static void *platform_get_drvdata(struct platform_device *p) { return p->priv; }
static void *devm_platform_ioremap_resource(struct platform_device *p, int i) { (void)p; (void)i; return regs; }
static int platform_get_irq(struct platform_device *p, int i) { (void)p; return i; }
static int platform_get_irq_byname(struct platform_device *p, const char *n) { (void)p; return !strcmp(n, "spi_tx") ? 0 : !strcmp(n, "spi_rx") ? 1 : 2; }
static int devm_request_irq(struct device *d, int irq, irq_handler_t h, unsigned long f, const char *n, void *data) { (void)d; (void)f; (void)n; handler[irq] = h; handler_data = data; return 0; }
static void of_property_read_u32(struct device_node *n, const char *p, u32 *v) { if (!strcmp(p, "base-cs") && n->base_cs >= 0) *v = n->base_cs; }
static const void *of_device_get_match_data(struct device *d);
"""

TEST = r"""
static const void *of_device_get_match_data(struct device *d)
{
	for (const struct of_device_id *m = lantiq_ssc_match; m->compatible; m++) if (!strcmp(m->compatible, d->of_node->compatible)) return m->data;
	printf("  no such compatible: %s\n", d->of_node->compatible); exit(2);
}
static int bad;
static void check(bool ok, const char *what) { printf("  %s %s\n", ok ? "ok:  " : "FAIL:", what); if (!ok) bad++; }
static struct device_node node; static struct platform_device pdev = { { &node }, 0 };
static struct spi_device flash = { &ctl, 1, 0 };
static bool start(const char *compatible, int base_cs)
{
	memset(&hw, 0, sizeof(hw)); memset(&nor, 0, sizeof(nor)); memset(line, 0, sizeof(line)); memset(pending, 0, sizeof(pending));
	hw.out = 0xff; queued = 0; errors = 0; node.compatible = compatible; node.base_cs = base_cs;
	return lantiq_ssc_probe(&pdev) == 0 && ctl.setup(&flash) == 0;
}
static int transfer(struct spi_message *m, struct spi_transfer *t)	/* spi_transfer_one_message() */
{
	double limit = now + 8000.0 * t->len * 2 / 25000 * 1000 + 200000;
	finalized = false;
	if (ctl.transfer_one(&ctl, &flash, t) < 0) return -1;
	while (!finalized && now < limit) {
		now += 0.1; tick(); deliver();
		if (queued) { struct work_struct *w = queued; queued = 0; w->fn(w); }
	}
	if (!finalized) { m->status = -110; ctl.handle_err(&ctl, m); return -110; }
	return m->status;
}
static int message(struct spi_transfer *t, int n)
{
	struct spi_message m = { &flash, 0 }; int err = 0;
	ctl.cur_msg = &m; ctl.prepare_message(&ctl, &m);
	ctl.set_cs(&flash, false);				/* the core gives the level: low selects */
	for (int i = 0; i < n && !err; i++) err = transfer(&m, t + i);
	ctl.set_cs(&flash, true);
	ctl.unprepare_message(&ctl, &m); ctl.cur_msg = 0;
	return err;
}
static int cmd(const void *c, int cl, const void *tx, void *rx, int len)
{
	struct spi_transfer t[2] = { { c, 0, cl, 25000000, 8 }, { tx, rx, len, 25000000, 8 } };
	return message(t, len ? 2 : 1);
}
static bool id_ok(void) { u8 c = 0x9f, id[6] = { 0 }; return !cmd(&c, 1, 0, id, 6) && id[0] == 0xef && id[1] == 0x40 && id[2] == 0x18 && id[3] == 0xff; }
static bool read_ok(u32 a, int n)
{
	static u8 b[70000]; u8 c[5] = { 0x0b, a >> 16, a >> 8, a, 0 };
	memset(b, 0x5a, sizeof(b));
	return !cmd(c, 5, 0, b, n) && !memcmp(b, mem + a, n) && b[n] == 0x5a && !hw.rxn;
}

int main(void)
{
	setbuf(stdout, 0);
	for (int i = 0; i < SIZE; i++) mem[i] = rnd();

	check(start("lantiq,xrx100-spi", -1) && !id_ok(), "before the fix (lantiq,xrx100-spi, base-cs 1): the model cannot even read the flash's name");
	check(start("lantiq,xrx100-spi", 0) && !(id_ok() && id_ok() && read_ok(0, 4096)), "with the chip select put right alone: still no");
	check(start("lantiq,grx500-spi", -1) && !id_ok(), "with the interrupts put right alone: still no");

	check(start("lantiq,grx500-spi", 0), "lantiq,grx500-spi, base-cs 0: the driver starts");
	check(hw.irnen == 0, "no interrupt enabled at rest");
	check(id_ok(), "name of the flash: ef 40 18");
	bool ok = true;
	for (int n = 1; n <= 300 && ok; n++) ok = read_ok(rnd() % 1000, n);
	check(ok, "reads of 1 to 300 bytes");
	for (int i = 0; i < 1500 && ok; i++) { seed += i * 7919; ok = id_ok() && read_ok(rnd(), 1 + rnd() % 5000); }
	check(ok, "1,500 reads of random lengths, interrupts late at random");
	check(read_ok(0, 65536), "64 KiB at once");

	static u8 page[256], want[SIZE]; u8 c[4], s = 0; memcpy(want, mem, SIZE);
	for (int i = 0; i < 60 && ok; i++) {
		u32 a = (rnd() % 32) * 4096; u8 we = 0x06, rd = 0x05;
		ok = !cmd(&we, 1, 0, 0, 0) && !cmd(&rd, 1, 0, &s, 1) && s == 2;
		c[0] = 0x20; c[1] = a >> 16; c[2] = a >> 8; c[3] = a; ok = ok && !cmd(c, 4, 0, 0, 0); memset(want + a, 0xff, 4096);
		for (int p = 0; p < 16 && ok; p++) {
			int n = p & 1 ? 256 : 1 + rnd() % 256;
			for (int k = 0; k < 256; k++) page[k] = rnd();
			ok = !cmd(&we, 1, 0, 0, 0);
			c[0] = 0x02; c[1] = (a + p * 256) >> 16; c[2] = (a + p * 256) >> 8; c[3] = 0; ok = ok && !cmd(c, 4, page, 0, n); memcpy(want + a + p * 256, page, n);
		}
	}
	check(ok && !memcmp(want, mem, SIZE), "60 sectors erased and written, 1 to 256 bytes a page: the flash holds exactly that");

	u8 out[100], in[100]; ok = true;
	for (int n = 2; n <= 100 && ok; n++) { memset(out, 0, sizeof(out)); memset(in, 0, sizeof(in)); out[0] = 0x9f; struct spi_transfer t = { out, in, n, 25000000, 8 }; ok = !message(&t, 1) && in[1] == 0xef && (n < 4 || in[3] == 0x18) && !hw.rxn; }
	check(ok, "both ways at once, 2 to 100 bytes");
	check(hw.irnen == 0 && hw.irncr == 0 && errors == 0, "nothing left over, no error reported, never stopped in the middle of a transfer");
	hw.err = BIT(9); struct spi_message m = { &flash, 0 }; ctl.cur_msg = &m; hw.irnen = 7; event(4); while (pending[2]) deliver();
	check(m.status == -EIO && hw.irnen == 0 && hw.irncr == 0 && hw.err == 0, "an error of the controller: reported, cleared"); queued = 0; ctl.cur_msg = 0;
	check(id_ok() && read_ok(5, 1000), "and the next reads work");
	return bad != 0;
}
"""


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    path = sys.argv[1]
    if os.path.isdir(path):
        path = os.path.join(path, "drivers", "spi", "spi-lantiq-ssc.c")
    with open(path, encoding="utf-8") as fh:
        src = fh.read()
    if "lantiq,grx500-spi" not in src:
        sys.exit("FAIL: %s has not received 991-i29-grx500-spi.patch" % path)
    with open(os.path.join(HERE, "..", "grx500_tenda_i29.dts"), encoding="utf-8") as fh:
        node = re.search(r"spi0: spi@800000 \{(.*?)flash@1 \{(.*?)spi-max", re.sub(r"/\*.*?\*/", "", fh.read(), flags=re.S), re.S)
    if not node or 'compatible = "lantiq,grx500-spi"' not in node[1] or "base-cs = <0>" not in node[1] or "reg = <1>" not in node[2]:
        sys.exit("FAIL: the device tree does not use the settings tested here")
    src = re.sub(r"^#include .*$", "", src, flags=re.M)
    with tempfile.TemporaryDirectory() as tmp:
        c, exe = os.path.join(tmp, "t.c"), os.path.join(tmp, "t")
        with open(c, "w", encoding="utf-8") as fh:
            fh.write(KERNEL + src + TEST)
        subprocess.run([os.environ.get("CC", "gcc"), "-std=gnu11", "-O1", "-Wall", "-Wno-unused-function", "-Wno-unused-variable",
                        "-Wno-pointer-arith", "-fsanitize=undefined", "-fno-sanitize=alignment,pointer-overflow,bounds,object-size", "-o", exe, c], check=True)
        r = subprocess.run([exe], timeout=600)
    print("ALL OK" if r.returncode == 0 else "FAILED")
    sys.exit(r.returncode != 0)


if __name__ == "__main__":
    main()
