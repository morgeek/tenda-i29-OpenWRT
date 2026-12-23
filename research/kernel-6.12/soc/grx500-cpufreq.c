// SPDX-License-Identifier: GPL-2.0-only
/*
 * CPU frequency of the Tenda i29 (Intel/Lantiq GRX350), for the Linux 6.12 image.
 *
 * The CPU clock is PLL0A (40 MHz x 60 = 2.4 GHz) through the CPU divider, bits 12-15 of CGU_PLL0A_CFG1
 * (CGU + 0x8). Bit 29 of the same register picks PLL0B instead; this driver only runs when it is clear.
 * Field values and dividers: Intel's GRX500 clock driver (posted to linux-mips in 2018, "clk: intel: Add
 * clock driver for GRX500 SoC": pll_div[], CPU0_CLK_SHIFT 12, CPU_CLK_SHIFT 29), which changes the rate
 * with a read-modify-write of that field and nothing else. The vendor kernel of the i29 (4.9) offers 800,
 * 600 and 150 MHz through cpufreq-dt over the same clock, with a latency of 500 us (stock device tree).
 *
 * The timers of this kernel run from the GPTC at a fixed 200 MHz (arch/mips/lantiq/grx500/timer.c), not
 * from the CPU clock, so a change does not move the time. udelay() and the R4K clock events follow the
 * change through the MIPS transition notifiers (arch/mips/kernel/time.c, cevt-r4k.c).
 *
 * Nothing changes at boot: the default governor is "userspace", which keeps the clock U-Boot left.
 * The rate changes only when user space asks (/etc/init.d/i29-cpufreq, /pro/, sysfs).
 */
#define pr_fmt(fmt) "grx500-cpufreq: " fmt

#include <linux/bitfield.h>
#include <linux/cpufreq.h>
#include <linux/init.h>
#include <linux/io.h>
#include <linux/of.h>
#include <linux/of_address.h>
#include <linux/spinlock.h>

#define CGU_PLL0A_CFG1		0x8
#define CPU_DIV			GENMASK(15, 12)
#define CPU_SEL_PLL0B		BIT(29)
#define PLL0A_KHZ		2400000
#define LATENCY_NS		500000

static void __iomem *cgu;
static DEFINE_SPINLOCK(cgu_lock);

/* driver_data: value of the divider field (Intel's pll_div[]: 2 -> /3, 3 -> /4, 9 -> /16). */
static struct cpufreq_frequency_table grx500_freqs[] = {
	{ .driver_data = 2, .frequency = PLL0A_KHZ / 3 },	/* 800 MHz */
	{ .driver_data = 3, .frequency = PLL0A_KHZ / 4 },	/* 600 MHz */
	{ .driver_data = 9, .frequency = PLL0A_KHZ / 16 },	/* 150 MHz */
	{ .frequency = CPUFREQ_TABLE_END },
};

/* The table entry the hardware is at, or NULL when the register holds anything this driver does not know. */
static const struct cpufreq_frequency_table *grx500_current(u32 *reg)
{
	const struct cpufreq_frequency_table *f;
	u32 v = __raw_readl(cgu + CGU_PLL0A_CFG1);

	if (reg)
		*reg = v;
	if (v & CPU_SEL_PLL0B)
		return NULL;
	for (f = grx500_freqs; f->frequency != CPUFREQ_TABLE_END; f++)
		if (f->driver_data == FIELD_GET(CPU_DIV, v))
			return f;
	return NULL;
}

static unsigned int grx500_get(unsigned int cpu)
{
	const struct cpufreq_frequency_table *f = grx500_current(NULL);

	return f ? f->frequency : 0;
}

static int grx500_target_index(struct cpufreq_policy *policy, unsigned int index)
{
	unsigned long flags;
	u32 v;

	spin_lock_irqsave(&cgu_lock, flags);
	v = __raw_readl(cgu + CGU_PLL0A_CFG1);
	if (v & CPU_SEL_PLL0B) {
		spin_unlock_irqrestore(&cgu_lock, flags);
		return -EIO;
	}
	v &= ~CPU_DIV;
	v |= FIELD_PREP(CPU_DIV, grx500_freqs[index].driver_data);
	__raw_writel(v, cgu + CGU_PLL0A_CFG1);
	v = __raw_readl(cgu + CGU_PLL0A_CFG1);
	spin_unlock_irqrestore(&cgu_lock, flags);

	return FIELD_GET(CPU_DIV, v) == grx500_freqs[index].driver_data ? 0 : -EIO;
}

static int grx500_cpu_init(struct cpufreq_policy *policy)
{
	/* One clock for every CPU: one policy for all of them. */
	cpufreq_generic_init(policy, grx500_freqs, LATENCY_NS);
	return 0;
}

static struct cpufreq_driver grx500_driver = {
	.name		= "grx500-cpufreq",
	.verify		= cpufreq_generic_frequency_table_verify,
	.target_index	= grx500_target_index,
	.get		= grx500_get,
	.init		= grx500_cpu_init,
	.attr		= cpufreq_generic_attr,
};

static int __init grx500_cpufreq_init(void)
{
	const struct cpufreq_frequency_table *f;
	struct device_node *np;
	u32 reg;
	int ret;

	/* Only the board whose clocks were read: the i29 (its guard image says "tenda,i29" too). */
	if (!of_machine_is_compatible("tenda,i29"))
		return -ENODEV;

	/* The time must not depend on the CPU clock: the GPTC timers must be the ones in use. */
	np = of_find_compatible_node(NULL, NULL, "lantiq,grx500-system-timer");
	if (!np || !of_device_is_available(np)) {
		of_node_put(np);
		pr_warn("no GPTC system timer: the CPU clock is left as it is\n");
		return -ENODEV;
	}
	of_node_put(np);

	np = of_find_compatible_node(NULL, NULL, "lantiq,cgu-grx500");
	if (!np)
		return -ENODEV;
	cgu = of_iomap(np, 0);
	of_node_put(np);
	if (!cgu)
		return -ENOMEM;

	f = grx500_current(&reg);
	if (!f) {
		pr_warn("CGU_PLL0A_CFG1 0x%08x is not a known CPU clock: left as it is\n", reg);
		iounmap(cgu);
		return -ENODEV;
	}
	pr_info("CPU at %u MHz (CGU_PLL0A_CFG1 0x%08x), offers 800, 600 and 150 MHz\n",
		f->frequency / 1000, reg);

	ret = cpufreq_register_driver(&grx500_driver);
	if (ret)
		iounmap(cgu);
	return ret;
}
late_initcall(grx500_cpufreq_init);
