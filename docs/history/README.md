# History

Historical plans, handoffs, session records and completed task details are kept here with their original dates. Most records describe work before the i29 moved to Linux 6.12 on 2026-12-20. For the current state see [`../ROADMAP.md`](ROADMAP.md), for the plan [`../PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md),
for the 6.12 system on the board [`../HW_FINDINGS_2026-12-20.md`](../reference/HW_FINDINGS_2026-12-20.md). Index of all documents: [`../README.md`](../README.md).

| Document | What it was |
|---|---|
| [`AGENT_TASKBOARD_COMPLETED_2026-12-21.md`](AGENT_TASKBOARD_COMPLETED_2026-12-21.md) | Completed agent task rows and briefs moved out of the active queue |
| [`PATH_TO_THE_GOAL_2026-12-17.md`](PATH_TO_THE_GOAL_2026-12-17.md) | The plan before the first start, with what to do after each answer of the board |
| [`RISK_REDUCTION_PLAN.md`](RISK_REDUCTION_PLAN.md) | The plan of 2026-12-15, ranked by gain (already replaced by the plan of 2026-12-17) |
| [`HANDOFF_2026-12-16.md`](HANDOFF_2026-12-16.md), [`HANDOFF_2026-12-17.md`](HANDOFF_2026-12-17.md), [`HANDOFF_2026-12-18.md`](HANDOFF_2026-12-18.md) | Handoffs between agents, each replaced by the next one, then by the start section of the [task board](AGENT_TASKBOARD.md) |
| [`HARDWARE_SESSION_T15.md`](HARDWARE_SESSION_T15.md) | Runbook to install PR #2 (4.9 Pro stack) on the i29: no longer possible on this unit, which runs 6.12 |
| [`M7_RAM_BOOT_TEST.md`](M7_RAM_BOOT_TEST.md) | A RAM start without a serial console, studied and dropped; replaced by [`../UART_RAM_BOOT.md`](../guides/UART_RAM_BOOT.md) |
| [`BENCH_TESTS_2026-12-19.md`](BENCH_TESTS_2026-12-19.md) | The bench session of 19-20 December (cables, LAN1, serial console, button); done, results in [`../BENCH_RESULTS_2026-12-18.md`](BENCH_RESULTS_2026-12-18.md) and HW_FINDINGS |
| [`NO_UART_RESULTS_2026-12-18.md`](NO_UART_RESULTS_2026-12-18.md) | Results of the restart-safe tests on Tenda's 4.9 system |
| [`READONLY_TESTS_2026-12-16.md`](READONLY_TESTS_2026-12-16.md), [`LIVE_READONLY_2026-12-16.md`](LIVE_READONLY_2026-12-16.md) | Read-only tests on Tenda's 4.9 system, 2026-12-16 (128 MiB measured, flash read twice) |
| [`RAM_TRIAL_2026-12-16.md`](RAM_TRIAL_2026-12-16.md), [`RAM_TESTS_2026-12-17.md`](RAM_TESTS_2026-12-17.md) | The Pro stack of `fix/audit-p0` tried from RAM on Tenda's 4.9 system |
| [`OVERLAY_SPACE_2026-12-16.md`](OVERLAY_SPACE_2026-12-16.md) | What filled `/overlay` on Tenda's layout |
| [`HOSTAPD_IPV6_2026-12-17.md`](HOSTAPD_IPV6_2026-12-17.md) | `hostapd` with the new `libnl` and the IPv6 rules, on Tenda's 4.9 system |
| [`FULL_DUMP_ANALYSIS_GUIDE.md`](FULL_DUMP_ANALYSIS_GUIDE.md) | The brief of task T22; its result is the next line |
| [`FULL_DUMP_ANALYSIS.md`](FULL_DUMP_ANALYSIS.md) | The full flash dump of Tenda's system, decoded, with what can be restored and how |
| [`MAIN_PROPOSAL_2026-12-22.md`](MAIN_PROPOSAL_2026-12-22.md) | What had to go on `main`, be archived or be deleted (in French), with the maintainer's decisions: done |
| [`AUDIT_BRIEF_2026-12-22.md`](AUDIT_BRIEF_2026-12-22.md) | The brief of the full audit of 2026-12-22. Its method still serves; its result is [`../AUDIT_RESULT_2026-12.md`](AUDIT_RESULT_2026-12.md) |
| [`DEVICE_INVENTORY_2026-12-14.md`](DEVICE_INVENTORY_2026-12-14.md), [`BOOTLOG_2026-12-14.md`](BOOTLOG_2026-12-14.md) | First inventory and boot log of Tenda's system; the raw data is in [`../raw/2026-12-14/`](../raw/2026-12-14/README.md), the synthesis in [`../HARDWARE_MAP.md`](../reference/HARDWARE_MAP.md) |
| [`FIRST_BOOT_ODDS_6.12.md`](FIRST_BOOT_ODDS_6.12.md) | The work list for the first start (K1-K7, S1-S6, N1-N7); the start happened on 2026-12-20. Scripts still name its tasks |
| [`KERNEL_FEASIBILITY_G1.md`](KERNEL_FEASIBILITY_G1.md), [`LOW_LEVEL_FEASIBILITY.md`](LOW_LEVEL_FEASIBILITY.md) | The feasibility studies of 2026-12-15, with the research log of gate G1 |
| [`CONTROL_SURFACE_MAP.md`](CONTROL_SURFACE_MAP.md) | What was under our control, layer by layer, on 2026-12-15 (cells updated 2026-12-21) |
| [`DTS_REVIEW.md`](DTS_REVIEW.md) | Task T37: our device tree against Tenda's (two flash controller faults found and fixed) |
| [`PORT_COMPARISON_6.18.md`](PORT_COMPARISON_6.18.md) | Task T40: our port against the FRITZ!Box 6.18 one (three Linux faults fixed; the offload warning still holds) |
| [`WIFI_DRIVERS_VM_2026-12-18.md`](WIFI_DRIVERS_VM_2026-12-18.md) | Tasks T41/T43: both Wi-Fi drivers on a simulated chip, 2026-12-17/18 (the CI still runs it) |
| [`FEATURE_PORT_INVENTORY.md`](FEATURE_PORT_INVENTORY.md) | What `main` did that depended on Tenda's system, and how it was ported; feature status now in [`../FEATURES_6.12_PLAN.md`](../reference/FEATURES_6.12_PLAN.md) |
