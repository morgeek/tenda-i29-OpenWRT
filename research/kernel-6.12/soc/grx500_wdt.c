// SPDX-License-Identifier: GPL-2.0-only
/*
 * Watchdog of the Intel/Lantiq GRX350/GRX500 (MIPS GIC, one per virtual processor), for Linux 6.12.
 *
 * Written for the Tenda i29. Register use (second countdown, count while waiting, RCU enable) as in Lantiq's GPL
 * driver grx500_wdt.c for Linux 3.10 (Copyright (c) 2012-2015 Lantiq Deutschland GmbH); the rest is new:
 * one watchdog, the one of the boot CPU, set from any CPU, and long timeouts left to the watchdog core.
 *
 * The counter runs at the CPU clock, 32 bits: about 5 s at 800 MHz. At the end of a first countdown it only raises an
 * interrupt, which stays masked; at the end of a second one it resets the SoC. Nothing for about 10 s = reset.
 * The core keeps it alive until user space opens /dev/watchdog, then only as long as user space does its part.
 *
 * A panic is the end of the pings, whoever sends them: when a processor is stuck, the panic that follows waits for it before
 * it restarts (smp_send_stop()), while the other processors, and procd, may go on.
 *
 * Command line: grx500_wdt.enable=0 (off) or 1 (on, also with a device tree that asks to leave it off).
 */
#include <linux/bits.h>
#include <linux/clk.h>
#include <linux/err.h>
#include <linux/irqflags.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/panic.h>
#include <linux/platform_device.h>
#include <linux/watchdog.h>
#include <asm/mips-cps.h>
#include <lantiq_soc.h>

/* Not in asm/mips-gic.h: GIC_Vx_WD_CONFIG0 and GIC_Vx_WD_INITIAL0 */
GIC_VX_ACCESSOR_RW(32, 0x090, wd_config0)
GIC_VX_ACCESSOR_RO(32, 0x094, wd_count0)
GIC_VX_ACCESSOR_RW(32, 0x098, wd_initial0)
#define WD_INTR			BIT(6)	/* first countdown over; write 1 to clear */
#define WD_COUNT_IN_WAIT	BIT(5)	/* go on while the CPU idles in WAIT */
#define WD_SECOND_COUNTDOWN	BIT(1)	/* reset at the end of the second countdown only */
#define WD_START		BIT(0)
#define WD_MODE			(WD_COUNT_IN_WAIT | WD_SECOND_COUNTDOWN)

#define RCU_RST_STAT		0x14
#define RCU_RST_STAT_WDT	BIT(31)
#define RCU_IAP_WDT_RST_EN	0x50	/* lets the watchdogs of the four virtual processors reset the SoC */

static int enable = -1;
module_param(enable, int, 0444);
MODULE_PARM_DESC(enable, "0 off, 1 on, -1 as the device tree says (default)");

static bool nowayout = WATCHDOG_NOWAYOUT;
module_param(nowayout, bool, 0444);
MODULE_PARM_DESC(nowayout, "Cannot be stopped once started");

struct grx500_wdt {
	struct watchdog_device wdd;
	struct clk *clk;
};

static u32 grx500_wdt_ticks(struct grx500_wdt *w)
{
	unsigned long rate = clk_get_rate(w->clk);

	/* As long as 32 bits allow, whatever the clock is now */
	return rate ? U32_MAX / rate * rate : U32_MAX;
}

/* The "other" window is one per CPU: no interrupt may use it in between. */
static void grx500_wdt_set(struct grx500_wdt *w, bool start)
{
	u32 ticks = start ? grx500_wdt_ticks(w) : 0;	/* may take a lock: not with interrupts off */
	unsigned long flags;

	local_irq_save(flags);
	write_gic_vl_other(mips_cm_vp_id(0));
	write_gic_vo_wd_config0(WD_MODE | WD_INTR);	/* stop, forget a first countdown that ended */
	if (start) {
		write_gic_vo_wd_initial0(ticks);
		write_gic_vo_wd_config0(WD_MODE | WD_START);
	}
	read_gic_vo_wd_config0();			/* posted writes */
	local_irq_restore(flags);
}

/* Also the ping: a start reloads the counter. */
static int grx500_wdt_start(struct watchdog_device *wdd)
{
	if (panic_in_progress())
		return 0;
	grx500_wdt_set(watchdog_get_drvdata(wdd), true);
	return 0;
}

static int grx500_wdt_stop(struct watchdog_device *wdd)
{
	grx500_wdt_set(watchdog_get_drvdata(wdd), false);
	return 0;
}

static const struct watchdog_info grx500_wdt_info = {
	.options = WDIOF_SETTIMEOUT | WDIOF_KEEPALIVEPING | WDIOF_MAGICCLOSE | WDIOF_CARDRESET,
	.identity = "GRX500 watchdog",
};

static const struct watchdog_ops grx500_wdt_ops = {
	.owner = THIS_MODULE,
	.start = grx500_wdt_start,
	.stop = grx500_wdt_stop,
};

static int grx500_wdt_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct grx500_wdt *w;
	unsigned long rate;
	u32 stat;
	int ret;

	stat = ltq_rcu_r32(RCU_RST_STAT);
	dev_info(dev, "last reset: %s (0x%08x)\n", stat & RCU_RST_STAT_WDT ? "watchdog" : "not the watchdog", stat);

	if (!enable || (enable < 0 && of_property_read_bool(dev->of_node, "tenda,off-by-default"))) {
		dev_info(dev, "left off\n");
		return -ENODEV;
	}
	if (!mips_gic_present())
		return -ENODEV;

	w = devm_kzalloc(dev, sizeof(*w), GFP_KERNEL);
	if (!w)
		return -ENOMEM;
	w->clk = clk_get_cpu();
	if (IS_ERR_OR_NULL(w->clk))
		return dev_err_probe(dev, -ENODEV, "no CPU clock\n");
	rate = clk_get_rate(w->clk);
	if (!rate || U32_MAX / rate < 2)
		return dev_err_probe(dev, -EINVAL, "CPU clock %lu Hz\n", rate);

	w->wdd.info = &grx500_wdt_info;
	w->wdd.ops = &grx500_wdt_ops;
	w->wdd.parent = dev;
	w->wdd.min_timeout = 1;
	w->wdd.max_hw_heartbeat_ms = U32_MAX / rate * 1000;
	w->wdd.timeout = 30;
	w->wdd.bootstatus = stat & RCU_RST_STAT_WDT ? WDIOF_CARDRESET : 0;
	watchdog_set_drvdata(&w->wdd, w);
	watchdog_set_nowayout(&w->wdd, nowayout);
	/*
	 * Not stopped on reboot (no watchdog_stop_on_reboot()): the core would stop it at the start of kernel_restart(), before
	 * the drivers shut down and RCU_RD_SRST is written. A shutdown that hangs then waited for a hand on the power: seen on
	 * the i29 on 2026-12-21 after a Wi-Fi firmware recovery (docs/reference/HW_FINDINGS_2026-12-20.md section 22). Left running, it
	 * resets the SoC about 10 s after the last ping. A poweroff then restarts instead of staying off: an access point has
	 * no use for that.
	 */

	/* On from here: the core feeds it until user space takes over, so a frozen kernel restarts during the boot too. */
	ltq_rcu_w32(0xf, RCU_IAP_WDT_RST_EN);
	grx500_wdt_start(&w->wdd);
	set_bit(WDOG_HW_RUNNING, &w->wdd.status);

	ret = devm_watchdog_register_device(dev, &w->wdd);
	if (ret) {
		grx500_wdt_stop(&w->wdd);
		return ret;
	}
	dev_info(dev, "on: the SoC restarts after about %u s without a sign of life\n", w->wdd.max_hw_heartbeat_ms / 1000 * 2);
	return 0;
}

static const struct of_device_id grx500_wdt_match[] = {
	{ .compatible = "lantiq,grx500wdt" },
	{ }
};
MODULE_DEVICE_TABLE(of, grx500_wdt_match);

static struct platform_driver grx500_wdt_driver = {
	.probe = grx500_wdt_probe,
	.driver = {
		.name = "grx500-wdt",
		.of_match_table = grx500_wdt_match,
	},
};
module_platform_driver(grx500_wdt_driver);

MODULE_DESCRIPTION("Intel/Lantiq GRX350/GRX500 watchdog");
MODULE_LICENSE("GPL");
