# History

What is past, kept with its dates and its reasons. **Nothing here is a task or a state:** those are in [`PLAN.md`](../PLAN.md) and [`STATUS.md`](../STATUS.md). Index of the pages in use: [`../README.md`](../README.md).

A page named in the code or in a patch and not found under `guides/` or `reference/` is here, under the same name. These pages call `build_final.py` what is now [`tools/tenda_unlock.py`](../../tools/tenda_unlock.py), the program that opens Tenda's firmware.

## Steering, plans, audits

| Page | What it was |
|---|---|
| [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md) | The list of open work until 2026-12-25: what each line went through |
| [`STABILITY_STATUS.md`](STABILITY_STATUS.md) | The release criteria, functions and defects until 2026-12-25, with the proof of each |
| [`ROADMAP.md`](ROADMAP.md), [`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md) | The summary with the milestones and all the decisions; the objective, its phases and its test plan |
| [`AGENT_TASKBOARD.md`](AGENT_TASKBOARD.md), [`AGENT_TASKBOARD_COMPLETED_2026-12-21.md`](AGENT_TASKBOARD_COMPLETED_2026-12-21.md) | The tasks T01 to T62 and what became of them; the rules are in `AGENTS.md` |
| [`AUDIT_2026-12-24.md`](AUDIT_2026-12-24.md), [`AUDIT_2026-12-23.md`](AUDIT_2026-12-23.md), [`AUDIT_RESULT_2026-12.md`](AUDIT_RESULT_2026-12.md), [`AUDIT_BRIEF_2026-12-22.md`](AUDIT_BRIEF_2026-12-22.md) | The three audits, latest first, and the method. Findings A1 to A53, B1 to B9, C1 to C3; what was looked at and rejected |
| [`HANDOFF_2026-12-22.md`](HANDOFF_2026-12-22.md), [`-18`](HANDOFF_2026-12-18.md), [`-17`](HANDOFF_2026-12-17.md), [`-16`](HANDOFF_2026-12-16.md) | Task sheets and handoffs between agents (T71 to T84 in the first) |
| [`PARALLEL_WORK_2026-12-22.md`](PARALLEL_WORK_2026-12-22.md), [`MAIN_PROPOSAL_2026-12-22.md`](MAIN_PROPOSAL_2026-12-22.md) | The branches merged and deleted, with their commits; how `main` took 6.12 |
| [`PATH_TO_THE_GOAL_2026-12-17.md`](PATH_TO_THE_GOAL_2026-12-17.md), [`RISK_REDUCTION_PLAN.md`](RISK_REDUCTION_PLAN.md) | The plans before the first start |

## Linux 6.12: studies, trials, closed questions

| Page | What it was |
|---|---|
| [`REVIEW_TRIAL_13.md`](REVIEW_TRIAL_13.md), [`TRIAL_IMAGE_2026-12-22.md`](TRIAL_IMAGE_2026-12-22.md) | Image 13 read before its trial, and the way back from it; image 5, dropped |
| [`FIRST_INSTALLATION_2026-12-20.md`](FIRST_INSTALLATION_2026-12-20.md) | The first installation, on the maintainer's i29: its thirteen conditions, with what was seen for each |
| [`TRIAL_15_SWITCHES.md`](TRIAL_15_SWITCHES.md) | The switches of image 15, tried on 2026-12-25: order, rules, results |
| [`WIFI_6.12_PARITY.md`](WIFI_6.12_PARITY.md) | What the Wi-Fi had to do before a release, line by line, until 2026-12-25: now the seven objectives of the plan |
| [`OPENWRT_STATUS_2026-12-20.md`](OPENWRT_STATUS_2026-12-20.md) | The state after the first installation, written for the maintainers of the port |
| [`LAN0_LINK_DROPS.md`](LAN0_LINK_DROPS.md) | D12, the drops of `lan0`: the switch it is cabled to |
| [`WIFI_VAP_RULES_REVIEW_0019.md`](WIFI_VAP_RULES_REVIEW_0019.md) | The reviews of patches `0019` and `0020` |
| [`WIFI_PLAN_B.md`](WIFI_PLAN_B.md), [`WIFI_DRIVERS_VM_2026-12-18.md`](WIFI_DRIVERS_VM_2026-12-18.md) | MaxLinear's driver on the real chip; both drivers on a simulated one |
| [`K6_SECOND_KERNEL.md`](K6_SECOND_KERNEL.md) | A second kernel, kept ready, never needed |
| [`HARDWARE_USE_6.12.md`](HARDWARE_USE_6.12.md) | In French: what 6.12 used of the board on 22 December |
| [`SIMULATION_FINDINGS.md`](SIMULATION_FINDINGS.md) | What the simulators found before the first installation |
| [`SIMILAR_PROJECTS.md`](SIMILAR_PROJECTS.md), [`PORT_COMPARISON_6.18.md`](PORT_COMPARISON_6.18.md) | Our port beside the others for the same chip |
| [`FIRST_BOOT_ODDS_6.12.md`](FIRST_BOOT_ODDS_6.12.md), [`DTS_REVIEW.md`](DTS_REVIEW.md), [`M7_RAM_BOOT_TEST.md`](M7_RAM_BOOT_TEST.md) | The work before the first start (K1-K7, S1-S6, N1-N7: scripts still use these names) |
| [`KERNEL_FEASIBILITY_G1.md`](KERNEL_FEASIBILITY_G1.md), [`LOW_LEVEL_FEASIBILITY.md`](LOW_LEVEL_FEASIBILITY.md), [`CONTROL_SURFACE_MAP.md`](CONTROL_SURFACE_MAP.md) | The feasibility studies of 2026-12-15 |
| [`FEATURE_PORT_INVENTORY.md`](FEATURE_PORT_INVENTORY.md), [`STOCK_UI_PARITY.md`](STOCK_UI_PARITY.md), [`PRO_UI_AUDIT_6.12.md`](PRO_UI_AUDIT_6.12.md) | What depended on Tenda's system and how it was ported; Tenda's page beside `/pro/`; what each control of `/pro/` really did on 22 December, and why it was changed |
| [`FLEET_TLS_PINNING_DESIGN.md`](FLEET_TLS_PINNING_DESIGN.md) | Several i29 that know each other by their key: the decisions hold, the function waits for `i29-acme` |

## Tenda's system and the 4.9 stack

| Page | What it was |
|---|---|
| [`PRO_STACK_4.9_README.md`](PRO_STACK_4.9_README.md), [`PRO_STACK_AND_DEPLOYMENT.md`](PRO_STACK_AND_DEPLOYMENT.md) | The former README and the installation of the 4.9 stack, for a unit still on Tenda's system |
| [`CHANGELOG_4.9.md`](CHANGELOG_4.9.md) | The changes of the 4.9 stack, until v4.3.0 |
| [`DELIVERED.md`](DELIVERED.md), [`FACTORY_VS_PRO_COMPARISON.md`](FACTORY_VS_PRO_COMPARISON.md), [`PACKAGE_MODERNIZATION_M6.md`](PACKAGE_MODERNIZATION_M6.md) | What the 4.9 stack did, compared with Tenda's; its packages |
| [`FIRMWARE_DISTRIBUTION_SPEC.md`](FIRMWARE_DISTRIBUTION_SPEC.md), [`FIRMWARE_FORMAT_AND_REVERSE_ENGINEERING.md`](FIRMWARE_FORMAT_AND_REVERSE_ENGINEERING.md) | Why a complete image cannot be published; the format of Tenda's images |
| [`HARDWARE_AND_ARCHITECTURE.md`](HARDWARE_AND_ARCHITECTURE.md), [`UART_AND_PORTS_2026-12-16.md`](UART_AND_PORTS_2026-12-16.md), [`ANTIBRICK_READONLY_2026-12-16.md`](ANTIBRICK_READONLY_2026-12-16.md) | The board under 4.9: partitions, sockets, button, watchdog |
| [`STOCK_WIFI_REFERENCE_2026-12-17.md`](STOCK_WIFI_REFERENCE_2026-12-17.md) | Tenda's Wi-Fi when it starts: compare with it if our driver does not |
| [`NO_UART_TESTS.md`](NO_UART_TESTS.md), [`NO_UART_RESULTS_2026-12-18.md`](NO_UART_RESULTS_2026-12-18.md) | What may be tried without a serial console, and the results |
| [`BENCH_TESTS_2026-12-19.md`](BENCH_TESTS_2026-12-19.md), [`BENCH_RESULTS_2026-12-18.md`](BENCH_RESULTS_2026-12-18.md) | The bench sessions: cables, recovery on LAN1, button |
| [`READONLY_TESTS_2026-12-16.md`](READONLY_TESTS_2026-12-16.md), [`LIVE_READONLY_2026-12-16.md`](LIVE_READONLY_2026-12-16.md), [`OVERLAY_SPACE_2026-12-16.md`](OVERLAY_SPACE_2026-12-16.md), [`HOSTAPD_IPV6_2026-12-17.md`](HOSTAPD_IPV6_2026-12-17.md) | Readings on the 4.9 system |
| [`RAM_TRIAL_2026-12-16.md`](RAM_TRIAL_2026-12-16.md), [`RAM_TESTS_2026-12-17.md`](RAM_TESTS_2026-12-17.md), [`HARDWARE_SESSION_T15.md`](HARDWARE_SESSION_T15.md) | The 4.9 stack tried from RAM; its installation, never done |
| [`FULL_DUMP_ANALYSIS.md`](FULL_DUMP_ANALYSIS.md), [`FULL_DUMP_ANALYSIS_GUIDE.md`](FULL_DUMP_ANALYSIS_GUIDE.md), [`DEVICE_INVENTORY_2026-12-14.md`](DEVICE_INVENTORY_2026-12-14.md), [`BOOTLOG_2026-12-14.md`](BOOTLOG_2026-12-14.md) | The flash of Tenda's system decoded; the first inventory and start log |
| [`FICHE_SEANCE_SERIE.md`](FICHE_SEANCE_SERIE.md), [`FICHE_ESSAIS_I29.md`](FICHE_ESSAIS_I29.md) | French bench sheets from the first 6.12 RAM boot and phone trials (superseded by `UART_RAM_BOOT.md` and `I29_TRIALS.md`) |
| [`IMAGE17_FIRST_CANDIDATE.md`](IMAGE17_FIRST_CANDIDATE.md), [`FEATURES_6.12_PLAN.md`](FEATURES_6.12_PLAN.md), [`HARDWARE_READINGS_2026-12-22.md`](HARDWARE_READINGS_2026-12-22.md), [`PACKET_STEERING_6.12.md`](PACKET_STEERING_6.12.md), [`WIFI_LOCAL_DOWNLOAD_6.12.md`](WIFI_LOCAL_DOWNLOAD_6.12.md) | Early 6.12 feature plan, image 17 candidate report, and bring-up performance studies (superseded by `PLAN.md`, `STATUS.md`, and `HARDWARE_MAX_6.12.md`) |
