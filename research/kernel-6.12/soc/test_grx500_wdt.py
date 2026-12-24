#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The watchdog driver against a model of the hardware (MIPS GIC watchdog, reset enable), on the PC. Needs a C compiler.

The driver source is compiled as it is, with small stand-ins for the kernel headers. Does not prove: the chip itself.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "grx500_wdt.c"), encoding="utf-8") as fh:
    SRC = fh.read()

KERNEL = r"""
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint32_t u32; typedef unsigned long long ktime;
#define U32_MAX 0xffffffffu
#define BIT(n) (1u << (n))
#define THIS_MODULE 0
#define WATCHDOG_NOWAYOUT 0
#define WDIOF_SETTIMEOUT 1
#define WDIOF_KEEPALIVEPING 2
#define WDIOF_MAGICCLOSE 4
#define WDIOF_CARDRESET 8
#define WDOG_HW_RUNNING 3
#define GFP_KERNEL 0
#define ENODEV 19
#define ENOMEM 12
#define EINVAL 22
#define module_param(a, b, c)
#define MODULE_PARM_DESC(a, b)
#define MODULE_DEVICE_TABLE(a, b)
#define MODULE_DESCRIPTION(a)
#define MODULE_LICENSE(a)
#define module_platform_driver(d)
#define IS_ERR_OR_NULL(p) (!(p))
#define dev_info(d, ...) printf("      log: " __VA_ARGS__)
#define dev_err_probe(d, e, ...) (printf("      log: " __VA_ARGS__), (e))
struct device_node { bool off; };
struct device { struct device_node *of_node; };
struct platform_device { struct device dev; };
struct of_device_id { const char *compatible; };
struct platform_driver { int (*probe)(struct platform_device *); struct { const char *name; const struct of_device_id *of_match_table; } driver; };
struct watchdog_info { u32 options; const char *identity; };
struct watchdog_device;
struct watchdog_ops { int owner; int (*start)(struct watchdog_device *); int (*stop)(struct watchdog_device *); };
struct watchdog_device { const struct watchdog_info *info; const struct watchdog_ops *ops; struct device *parent; unsigned min_timeout, max_hw_heartbeat_ms, timeout, bootstatus;
	unsigned long status; void *data; bool nowayout, stop_on_reboot; };
struct clk { unsigned long rate; };

/* --- the hardware --- */
static struct { u32 config, count, initial, other, rcu_stat, rcu_en; bool second, reset; int irqs; } hw;
static bool irqs_off, bad_window, clk_in_atomic;
static struct clk cpu_clk = { 800000000 };
static int vp_boot = 0;
static void window(void) { if (!irqs_off || hw.other != (u32)vp_boot) bad_window = true; }
static void write_gic_vl_other(u32 v) { if (!irqs_off) bad_window = true; hw.other = v; }
static void write_gic_vo_wd_config0(u32 v)
{
	window();
	if (v & BIT(6)) hw.config &= ~BIT(6);
	if ((v & 1) && !(hw.config & 1)) { hw.count = hw.initial; hw.second = false; }	/* start reloads */
	hw.config = (hw.config & BIT(6)) | (v & 0x3f);
}
static u32 read_gic_vo_wd_config0(void) { window(); return hw.config; }
static void write_gic_vo_wd_initial0(u32 v) { window(); if (hw.config & 1) bad_window = true; hw.initial = v; }
static void run(double seconds)		/* time goes by without a ping */
{
	double left = seconds * cpu_clk.rate;
	while (hw.config & 1 && !hw.reset && left >= hw.count) {
		left -= hw.count;
		if (((hw.config >> 1) & 7) != 1) { printf("unknown mode\n"); break; }
		if (hw.second) { hw.reset = (hw.rcu_en & 1); return; }
		hw.second = true; hw.config |= BIT(6); hw.irqs++; hw.count = hw.initial;
	}
	if (hw.config & 1) hw.count -= (u32)left;
}

static int mips_cm_vp_id(int cpu) { return cpu + vp_boot; }
static bool mips_gic_present(void) { return true; }
#define local_irq_save(f) do { (f) = irqs_off; irqs_off = true; } while (0)
#define local_irq_restore(f) (irqs_off = (f))
static unsigned long clk_get_rate(struct clk *c) { if (irqs_off) clk_in_atomic = true; return c->rate; }
static struct clk *clk_get_cpu(void) { return &cpu_clk; }
static u32 ltq_rcu_r32(u32 r) { return r == 0x14 ? hw.rcu_stat : 0; }
static void ltq_rcu_w32(u32 v, u32 r) { if (r == 0x50) hw.rcu_en = v; }
static bool of_property_read_bool(struct device_node *n, const char *p) { return n->off && !strcmp(p, "tenda,off-by-default"); }
static char pool[256];
static void *devm_kzalloc(struct device *d, size_t n, int f) { (void)d; (void)f; memset(pool, 0, sizeof(pool)); return n <= sizeof(pool) ? pool : 0; }
static void watchdog_set_drvdata(struct watchdog_device *w, void *p) { w->data = p; }
static void *watchdog_get_drvdata(struct watchdog_device *w) { return w->data; }
static void watchdog_set_nowayout(struct watchdog_device *w, bool n) { w->nowayout = n; }
static void watchdog_stop_on_reboot(struct watchdog_device *w) { w->stop_on_reboot = true; }
static void set_bit(int n, unsigned long *p) { *p |= 1ul << n; }
static struct watchdog_device *core;
static int register_fails;
static bool panicking;
static bool panic_in_progress(void) { return panicking; }
static int devm_watchdog_register_device(struct device *d, struct watchdog_device *w) { (void)d; if (register_fails) return -EINVAL; core = w; return 0; }
"""

TEST = r"""
static int bad;
static void check(bool ok, const char *what) { printf("  %s %s\n", ok ? "ok:  " : "FAIL:", what); if (!ok) bad++; }
static struct device_node node;
static struct platform_device pdev = { { &node } };
static int power_on(u32 stat) { memset(&hw, 0, sizeof(hw)); hw.rcu_stat = stat; hw.other = 7; core = 0; return grx500_wdt_probe(&pdev); }

int main(void)
{
	setbuf(stdout, 0);
	node.off = true; enable = -1;
	check(power_on(0x20000008) == -ENODEV && hw.config == 0 && hw.rcu_en == 0, "RAM tests (device tree says off): no register written");
	enable = 1;
	check(power_on(0x20000008) == 0 && (hw.config & 1), "grx500_wdt.enable=1 turns it on there");
	node.off = false; enable = 0;
	check(power_on(0) == -ENODEV && hw.config == 0, "grx500_wdt.enable=0 leaves it off");
	enable = -1;

	check(power_on(0x20000008) == 0 && core && (core->status & (1 << WDOG_HW_RUNNING)) && core->bootstatus == 0, "guard layout: on from the probe, fed by the core until user space opens it");
	check(hw.initial == 4000000000u && core->max_hw_heartbeat_ms == 5000, "800 MHz: 5 s countdown, and the core is told so");
	for (int i = 0; i < 200; i++) { run(2.5); core->ops->start(core); }
	check(!hw.reset && hw.irqs == 0, "fed every 2.5 s for 500 s: nothing happens");
	run(6); check(!hw.reset && hw.irqs == 1, "6 s without a sign of life: first countdown over, no reset");
	core->ops->start(core); check(!(hw.config & 64), "a late ping clears it");
	run(9.9); check(!hw.reset, "then 9.9 s of silence: still running");
	core->ops->start(core); run(10.1); check(hw.reset, "10.1 s of silence: the SoC is reset");
	check(power_on(0x20000008) == 0, "again"); run(2);
	panicking = true; for (int i = 0; i < 4 && !hw.reset; i++) { core->ops->start(core); run(2.5); }
	check(hw.reset, "a panic that does not end, pinged all the same: the SoC is reset within 10 s"); panicking = false;
	check(power_on(0xa0000008) == 0 && core->bootstatus == WDIOF_CARDRESET, "after such a reset: reported as a watchdog reset");
	core->ops->stop(core); run(1000); check(!hw.reset && !(hw.config & 1), "stopped: never resets");
	/* A reboot that hangs (a driver stuck in its shutdown, or a reset write that does not take): the kernel stops the
	 * watchdog at the start of a restart only if the driver asked for it, then nothing pings any more. */
	check(!core->stop_on_reboot, "not stopped by the kernel on reboot");
	core->ops->start(core); if (core->stop_on_reboot) core->ops->stop(core);
	run(10.1); check(hw.reset, "a reboot that hangs: the watchdog resets the SoC about 10 s after the last ping");
	cpu_clk.rate = 400000000; core->ops->start(core); check(hw.initial == 4000000000u, "slower clock: the countdown still fits 32 bits"); cpu_clk.rate = 800000000;
	register_fails = 1; check(power_on(0) < 0 && !(hw.config & 1), "registration refused: not left running"); register_fails = 0;
	cpu_clk.rate = 3000000000u; check(power_on(0) < 0 && hw.config == 0, "absurd clock: refused"); cpu_clk.rate = 800000000;
	check(!bad_window, "other-CPU window only used with interrupts off, on the boot CPU, counter stopped while set");
	check(!clk_in_atomic, "clock never read with interrupts off");
	return bad != 0;
}
"""

# The accessor macros only declare functions that the model provides
body = re.sub(r"^#include <.*>\n", "", SRC, flags=re.M)
body = re.sub(r"^GIC_VX_ACCESSOR_R[OW]\(.*\)\n", "", body, flags=re.M)
offsets = dict(re.findall(r"^GIC_VX_ACCESSOR_R[OW]\(32, (0x\w+), (\w+)\)", SRC, re.M)[i][::-1] for i in range(3))
if offsets != {"wd_config0": "0x090", "wd_count0": "0x094", "wd_initial0": "0x098"}:
    sys.exit("register offsets changed: %s" % offsets)
with tempfile.TemporaryDirectory() as d:
    c, exe = os.path.join(d, "t.c"), os.path.join(d, "t")
    with open(c, "w", encoding="utf-8") as fh:
        fh.write(KERNEL + body + TEST)
    subprocess.run([os.environ.get("CC", "cc"), "-std=gnu11", "-Wall", "-Wno-unused-function", "-Wno-unused-variable", "-Wno-unused-const-variable", "-Werror", "-o", exe, c], check=True)
    rc = subprocess.run([exe], check=False).returncode
print("watchdog driver: " + ("ALL OK" if rc == 0 else "FAILED"))
sys.exit(rc)
