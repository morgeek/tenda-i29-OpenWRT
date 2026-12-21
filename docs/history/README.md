# History

Documents that were true on their date and are no longer the way to work: plans, handoffs, session runbooks and
results of 2026-12-14 to 2026-12-19, before the i29 ran Linux 6.12 (2026-12-20). Kept as they were, links updated.
For the current state see [`../ROADMAP.md`](../ROADMAP.md), for the plan [`../PATH_TO_THE_GOAL.md`](../PATH_TO_THE_GOAL.md),
for the 6.12 system on the board [`../HW_FINDINGS_2026-12-20.md`](../HW_FINDINGS_2026-12-20.md). Index of all documents: [`../README.md`](../README.md).

| Document | What it was |
|---|---|
| [`PATH_TO_THE_GOAL_2026-12-17.md`](PATH_TO_THE_GOAL_2026-12-17.md) | The plan before the first start, with what to do after each answer of the board |
| [`RISK_REDUCTION_PLAN.md`](RISK_REDUCTION_PLAN.md) | The plan of 2026-12-15, ranked by gain (already replaced by the plan of 2026-12-17) |
| [`HANDOFF_2026-12-16.md`](HANDOFF_2026-12-16.md), [`HANDOFF_2026-12-17.md`](HANDOFF_2026-12-17.md), [`HANDOFF_2026-12-18.md`](HANDOFF_2026-12-18.md) | Handoffs between agents, each replaced by the next one, then by the start section of the [task board](../AGENT_TASKBOARD.md) |
| [`HARDWARE_SESSION_T15.md`](HARDWARE_SESSION_T15.md) | Runbook to install PR #2 (4.9 Pro stack) on the i29: no longer possible on this unit, which runs 6.12 |
| [`M7_RAM_BOOT_TEST.md`](M7_RAM_BOOT_TEST.md) | A RAM start without a serial console, studied and dropped; replaced by [`../UART_RAM_BOOT.md`](../UART_RAM_BOOT.md) |
| [`BENCH_TESTS_2026-12-19.md`](BENCH_TESTS_2026-12-19.md) | The bench session of 19-20 December (cables, LAN1, serial console, button); done, results in [`../BENCH_RESULTS_2026-12-18.md`](../BENCH_RESULTS_2026-12-18.md) and HW_FINDINGS |
| [`NO_UART_RESULTS_2026-12-18.md`](NO_UART_RESULTS_2026-12-18.md) | Results of the restart-safe tests on Tenda's 4.9 system |
| [`READONLY_TESTS_2026-12-16.md`](READONLY_TESTS_2026-12-16.md), [`LIVE_READONLY_2026-12-16.md`](LIVE_READONLY_2026-12-16.md) | Read-only tests on Tenda's 4.9 system, 2026-12-16 (128 MiB measured, flash read twice) |
| [`RAM_TRIAL_2026-12-16.md`](RAM_TRIAL_2026-12-16.md), [`RAM_TESTS_2026-12-17.md`](RAM_TESTS_2026-12-17.md) | The Pro stack of `fix/audit-p0` tried from RAM on Tenda's 4.9 system |
| [`OVERLAY_SPACE_2026-12-16.md`](OVERLAY_SPACE_2026-12-16.md) | What filled `/overlay` on Tenda's layout |
| [`HOSTAPD_IPV6_2026-12-17.md`](HOSTAPD_IPV6_2026-12-17.md) | `hostapd` with the new `libnl` and the IPv6 rules, on Tenda's 4.9 system |
| [`FULL_DUMP_ANALYSIS_GUIDE.md`](FULL_DUMP_ANALYSIS_GUIDE.md) | The brief of task T22; its result is [`../FULL_DUMP_ANALYSIS.md`](../FULL_DUMP_ANALYSIS.md) |
| [`DEVICE_INVENTORY_2026-12-14.md`](DEVICE_INVENTORY_2026-12-14.md), [`BOOTLOG_2026-12-14.md`](BOOTLOG_2026-12-14.md) | First inventory and boot log of Tenda's system; the raw data is in [`../raw/2026-12-14/`](../raw/2026-12-14/README.md), the synthesis in [`../HARDWARE_MAP.md`](../HARDWARE_MAP.md) |
