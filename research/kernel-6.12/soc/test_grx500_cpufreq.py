#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The CPU frequency driver against a model of its one register (CGU_PLL0A_CFG1), on the PC. Needs a C compiler.

The driver source is compiled as it is, with small stand-ins for the kernel headers. Checks that it changes the CPU divider
(bits 12-15) and nothing else, with the values of Intel's GRX500 clock driver, and that it stays away from a register it
does not recognise, from another board, and from a kernel whose time would follow the CPU clock.
Does not prove: the chip itself (a start from RAM on the i29, docs/reference/FEATURES_6.12_PLAN.md C0).
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "grx500-cpufreq.c"), encoding="utf-8") as fh:
    SRC = fh.read()

KERNEL = r"""
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint32_t u32;
#define BIT(n) (1u << (n))
#define GENMASK(h, l) (((~0u) << (l)) & (~0u >> (31 - (h))))
#define FIELD_GET(m, v) (((v) & (m)) >> __builtin_ctz(m))
#define FIELD_PREP(m, v) (((u32)(v) << __builtin_ctz(m)) & (m))
#define ENODEV 19
#define ENOMEM 12
#define EIO 5
#define __init
#define __iomem
#define late_initcall(f)
#define pr_info(...) printf("      log: " __VA_ARGS__)
#define pr_warn(...) printf("      log: " __VA_ARGS__)
#define CPUFREQ_TABLE_END (~1u)
struct cpufreq_frequency_table { unsigned int flags, driver_data, frequency; };
struct cpufreq_policy { struct cpufreq_frequency_table *table; unsigned int latency; };
struct freq_attr;
struct cpufreq_driver { const char *name; int (*verify)(void *); int (*target_index)(struct cpufreq_policy *, unsigned int);
	unsigned int (*get)(unsigned int); int (*init)(struct cpufreq_policy *); struct freq_attr **attr; };
static struct freq_attr *cpufreq_generic_attr[1];
static int cpufreq_generic_frequency_table_verify(void *p) { return 0; }
static void cpufreq_generic_init(struct cpufreq_policy *p, struct cpufreq_frequency_table *t, unsigned int l)
{ p->table = t; p->latency = l; }

/* --- the hardware and the device tree --- */
struct device_node { const char *compat; bool available; };
static struct device_node timer_np = { "lantiq,grx500-system-timer", true }, cgu_np = { "lantiq,cgu-grx500", true };
static bool is_i29 = true, has_timer = true, irqs_off;
static u32 reg;
static int writes, node_puts, node_gets;
static char cgu_window[0x100];
static int registered;
static struct cpufreq_driver *drv;

static bool of_machine_is_compatible(const char *c) { return is_i29 && !strcmp(c, "tenda,i29"); }
static struct device_node *of_find_compatible_node(void *from, void *type, const char *c)
{
	if (!strcmp(c, timer_np.compat))
		return has_timer ? (node_gets++, &timer_np) : NULL;
	if (!strcmp(c, cgu_np.compat))
		return node_gets++, &cgu_np;
	return NULL;
}
static bool of_device_is_available(struct device_node *n) { return n->available; }
static void of_node_put(struct device_node *n) { if (n) node_puts++; }
static void *of_iomap(struct device_node *n, int i) { return cgu_window; }
static void iounmap(void *p) { }
static u32 __raw_readl(const volatile void *a)
{
	if ((const char *)a != cgu_window + 0x8) { printf("  FAIL read outside CGU_PLL0A_CFG1\n"); return 0; }
	return reg;
}
static void __raw_writel(u32 v, volatile void *a)
{
	if ((char *)a != cgu_window + 0x8) printf("  FAIL write outside CGU_PLL0A_CFG1\n");
	if (!irqs_off) printf("  FAIL register written with interrupts on\n");
	reg = v; writes++;
}
typedef int spinlock_t;
#define DEFINE_SPINLOCK(x) spinlock_t x
#define spin_lock_irqsave(l, f) do { (void)(l); (f) = 0; irqs_off = true; } while (0)
#define spin_unlock_irqrestore(l, f) do { (void)(f); irqs_off = false; } while (0)
static int cpufreq_register_driver(struct cpufreq_driver *d) { registered++; drv = d; return 0; }
"""

HARNESS = r"""
static int fails;
#define CHECK(c, what) do { if (c) printf("  ok   %s\n", what); else { printf("  FAIL %s\n", what); fails++; } } while (0)

static void reset(u32 r, bool i29, bool timer)
{
	reg = r; is_i29 = i29; has_timer = timer; writes = 0; registered = 0; drv = NULL; node_gets = node_puts = 0;
}

int main(void)
{
	struct cpufreq_policy pol;
	u32 other;
	int ret;

	printf("== 1. not the i29\n");
	reset(0x40402869, false, true);
	CHECK(grx500_cpufreq_init() == -ENODEV && !registered && !writes, "another board: not registered, register untouched");

	printf("== 2. time would follow the CPU clock\n");
	reset(0x40402869, true, false);
	CHECK(grx500_cpufreq_init() == -ENODEV && !registered && !writes, "no GPTC system timer: not registered");
	reset(0x40402869, true, true); timer_np.available = false;
	CHECK(grx500_cpufreq_init() == -ENODEV && !registered, "GPTC timer disabled in the device tree: not registered");
	timer_np.available = true;

	printf("== 3. a register this driver does not know\n");
	reset(0x40402869 | BIT(29), true, true);
	CHECK(grx500_cpufreq_init() == -ENODEV && !registered && !writes, "CPU on PLL0B (bit 29): not registered, untouched");
	reset(0x40405869, true, true);
	CHECK(grx500_cpufreq_init() == -ENODEV && !registered && !writes, "divider 6 (400 MHz, not offered): not registered");

	printf("== 4. the i29 at 800 MHz, as U-Boot leaves it (stock boot log)\n");
	reset(0x40412869, true, true);	/* bit 16 set: a bit next to the field, must survive */
	other = reg & ~0xF000u;
	ret = grx500_cpufreq_init();
	CHECK(ret == 0 && registered == 1 && !writes, "registered, nothing written at start");
	CHECK(drv->get(0) == 800000, "reads 800 MHz");
	CHECK(node_gets == node_puts, "every device tree node handed back");
	drv->init(&pol);
	CHECK(pol.latency == 500000, "latency 500 us, as the stock device tree");
	CHECK(pol.table[0].frequency == 800000 && pol.table[1].frequency == 600000 && pol.table[2].frequency == 150000
	      && pol.table[3].frequency == CPUFREQ_TABLE_END, "offers 800, 600 and 150 MHz, the values /pro/ writes");

	printf("== 5. changes\n");
	CHECK(drv->target_index(&pol, 1) == 0 && ((reg >> 12) & 0xF) == 3 && (reg & ~0xF000u) == other && writes == 1,
	      "600 MHz: divider field 3 (/4), every other bit kept");
	CHECK(drv->get(0) == 600000, "reads 600 MHz back");
	CHECK(drv->target_index(&pol, 2) == 0 && ((reg >> 12) & 0xF) == 9 && (reg & ~0xF000u) == other,
	      "150 MHz: divider field 9 (/16), every other bit kept");
	CHECK(drv->target_index(&pol, 0) == 0 && ((reg >> 12) & 0xF) == 2 && (reg & ~0xF000u) == other,
	      "800 MHz: divider field 2 (/3), every other bit kept");
	CHECK(!irqs_off, "interrupts back on after each change");
	writes = 0; reg |= BIT(29);
	CHECK(drv->target_index(&pol, 1) == -EIO && !writes, "CPU moved to PLL0B behind the driver's back: refused, untouched");
	reg &= ~BIT(29);
	CHECK(drv->get(0) == 800000, "back on PLL0A: 800 MHz");

	printf("== 6. U-Boot left the reset value (150 MHz)\n");
	reset(0x40409869, true, true);
	CHECK(grx500_cpufreq_init() == 0 && drv->get(0) == 150000 && !writes, "registered at 150 MHz, nothing written");

	if (fails) { printf("cpufreq driver test FAILED (%d)\n", fails); return 1; }
	printf("cpufreq driver test PASSED\n");
	return 0;
}
"""


def main():
    body = "\n".join(l for l in SRC.splitlines() if not l.startswith("#include"))
    with tempfile.TemporaryDirectory() as tmp:
        c = os.path.join(tmp, "t.c")
        exe = os.path.join(tmp, "t")
        with open(c, "w", encoding="utf-8") as fh:
            fh.write(KERNEL + body + HARNESS)
        cc = os.environ.get("CC", "cc")
        r = subprocess.run([cc, "-std=gnu11", "-Wall", "-Werror", "-Wno-unused-function", "-o", exe, c],
                           capture_output=True, text=True)
        if r.returncode:
            print(r.stdout + r.stderr)
            return 1
        r = subprocess.run([exe], capture_output=True, text=True)
        print(r.stdout, end="")
        return 1 if r.returncode or "FAIL" in r.stdout else 0


if __name__ == "__main__":
    sys.exit(main())
