# Documents

Index by role, updated 2026-12-22. The bench i29 runs Linux 6.12 behind the boot guard. The maintainer stopped all 4.9
development and validation on 2026-12-21; its files are on the branch `legacy`, for units still on Tenda's system. Use [`ROADMAP.md`](ROADMAP.md) for the project summary,
[`STABILITY_STATUS.md`](STABILITY_STATUS.md) for current validation results and blockers, and
[`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md) for the plan and the only list of open work. [`../VERIFIED_FACTS.md`](../VERIFIED_FACTS.md)
is authoritative for hardware facts. Contributor rules: [`../AGENTS.md`](../AGENTS.md). Historical plans, handoffs and
session records: [`history/`](history/README.md).

## State and plan (one document each)

| Document | Role |
|---|---|
| [`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md) | **The objective** (maintainer, 2026-12-21): a stable, performant, reproducible 6.12 firmware; work phases, test plan, release acceptance gate |
| [`STABILITY_STATUS.md`](STABILITY_STATUS.md) | **The results** against that objective: every release criterion and feature, its status and its proof; the open defects |
| [`TRIAL_IMAGE_2026-12-22.md`](TRIAL_IMAGE_2026-12-22.md) | First trial image `349a500`, **superseded**: contents, checks made before the installation, why it was dropped |
| [`ROADMAP.md`](ROADMAP.md) | **The current state**: direction, milestones, gates, what waits for the maintainer |
| [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md) | **The plan and the only list of open work**, with priority, proof and who acts; review of the roadmap documents |
| [`PARALLEL_WORK_2026-12-22.md`](PARALLEL_WORK_2026-12-22.md) | **For agents working in parallel:** the new base, what left the tree, the deleted branches |
| [`MAIN_PROPOSAL_2026-12-22.md`](MAIN_PROPOSAL_2026-12-22.md) | What goes on `main`, what to archive or delete (in French), with the maintainer's decisions |
| [`PRO_STACK_4.9_README.md`](PRO_STACK_4.9_README.md) | The former README: the Pro stack on Tenda's 4.9 system, no longer developed |
| [`AUDIT_BRIEF_2026-12-22.md`](AUDIT_BRIEF_2026-12-22.md) | **For the agent of the full audit**: task, order, proof, limits |
| [`AUDIT_2026-12-23.md`](AUDIT_2026-12-23.md) | **The latest audit**: the real state of each function, what is corrected, the next versions in order |
| [`AUDIT_RESULT_2026-12.md`](AUDIT_RESULT_2026-12.md) | **Result of that audit**: verdict, findings A1 to A53, answers to the doubtful points, merge order of the pending branches, statements corrected |
| [`REVIEW_TRIAL_13.md`](REVIEW_TRIAL_13.md) | **Review of trial image 13**: stay on it or go back, what to read on the i29, the way back to `6cdeea5` |
| [`AGENT_NEXT.md`](AGENT_NEXT.md) | What the agents do next, in order: read it first |
| [`AGENT_TASKBOARD.md`](AGENT_TASKBOARD.md) | Tasks for other agents and the rules of engagement |
| [`DELIVERED.md`](DELIVERED.md) | Historical delivery notes for the Linux 4.9 / Pro stack |
| [`UPSTREAMING.md`](UPSTREAMING.md) | What can be offered to OpenWrt, where, and the rules to follow |
| [`OPENWRT_STATUS_2026-12-20.md`](OPENWRT_STATUS_2026-12-20.md) | Summary to share with the OpenWrt port maintainers |

## Procedures on the router

| Document | When |
|---|---|
| [`FIRST_FLASH_6.12.md`](FIRST_FLASH_6.12.md) | Installing 6.12 on an i29 still on Tenda's layout: the 13 conditions and the steps |
| [`UART_RAM_BOOT.md`](UART_RAM_BOOT.md) | Starting an image from RAM with the serial console; the rescue system; the way back with U-Boot (French: [`FICHE_SEANCE_SERIE.md`](FICHE_SEANCE_SERIE.md)) |
| [`ANTIBRICK_DESIGN.md`](ANTIBRICK_DESIGN.md) | The boot guard, the rescue system, `i29-flash`, the flash layout of the 6.12 image |
| [`UBOOT_RECOVERY_G2.md`](UBOOT_RECOVERY_G2.md) | U-Boot's network recovery on LAN1, without a serial console (French community guide: [`RECUPERATION_LAN1.md`](RECUPERATION_LAN1.md)) |
| [`K6_SECOND_KERNEL.md`](K6_SECOND_KERNEL.md) | A second kernel kept ready, if ours ever stops starting |
| [`PRO_STACK_AND_DEPLOYMENT.md`](PRO_STACK_AND_DEPLOYMENT.md) | The Pro stack on Tenda's 4.9 system (branch `legacy`) |
| [`NO_UART_TESTS.md`](NO_UART_TESTS.md) | Restart-safe tests for an i29 on Tenda's system without a serial console |

## Facts about the hardware

| Document | Holds |
|---|---|
| [`HW_FINDINGS_2026-12-20.md`](HW_FINDINGS_2026-12-20.md) | **What was seen on the board**: stock system (§1-15), the 6.12 system (§16-30), `J1` pinout (§15) |
| [`NETWORK_STOP_2026-12-23.md`](NETWORK_STOP_2026-12-23.md) | **Why the network stopped on 2026-12-23 while Linux ran on** (D14): where, the causes in order, what to read on the i29 |
| [`HARDWARE_MAP.md`](HARDWARE_MAP.md) | The board: SoC, switch, sockets, Wi-Fi chip |
| [`HARDWARE_USE_6.12.md`](HARDWARE_USE_6.12.md) | What Linux 6.12 sees and uses of the board, what stays idle, priorities (in French) |
| [`HARDWARE_READINGS_2026-12-22.md`](HARDWARE_READINGS_2026-12-22.md) | Read in the sources for whoever writes the code: beam forming, rate limits by the hardware, more than 32 clients, channel load and noise |
| [`HARDWARE_AND_ARCHITECTURE.md`](HARDWARE_AND_ARCHITECTURE.md) | Kernel and switch architecture of Tenda's system |
| [`FLASH_LAYOUT_AND_UBOOT_NOTES.md`](FLASH_LAYOUT_AND_UBOOT_NOTES.md) | The SPI flash layout and U-Boot, disassembled |
| [`FIRMWARE_FORMAT_AND_REVERSE_ENGINEERING.md`](FIRMWARE_FORMAT_AND_REVERSE_ENGINEERING.md) | Tenda's image format and services |
| [`FULL_DUMP_ANALYSIS.md`](FULL_DUMP_ANALYSIS.md) | The full flash dump, decoded |
| [`STOCK_WIFI_REFERENCE_2026-12-17.md`](STOCK_WIFI_REFERENCE_2026-12-17.md) | Tenda's Wi-Fi when it works: the reference to compare with |
| [`WIFI_6.12_PARITY.md`](WIFI_6.12_PARITY.md) | Wi-Fi feature scope, current evidence and acceptance plan for Linux 6.12 |
| [`UART_AND_PORTS_2026-12-16.md`](UART_AND_PORTS_2026-12-16.md), [`ANTIBRICK_READONLY_2026-12-16.md`](ANTIBRICK_READONLY_2026-12-16.md), [`BENCH_RESULTS_2026-12-18.md`](BENCH_RESULTS_2026-12-18.md) | Dated records that other rules still point to (sockets, failsafe and button, LAN1 recovery on the board) |

## The Linux 6.12 system

| Document | Holds |
|---|---|
| [`../research/kernel-6.12/README.md`](../research/kernel-6.12/README.md) | The device tree and the build |
| [`KERNEL_START_EMULATION.md`](KERNEL_START_EMULATION.md), [`SIMULATION_FINDINGS.md`](SIMULATION_FINDINGS.md) | The emulators run on each image, and what simulation taught |

## Wi-Fi

| Document | Holds |
|---|---|
| [`WAV600_GEN6B_STUDY.md`](WAV600_GEN6B_STUDY.md) | The chip and its firmware interface; the patches of plan A |
| [`LAN0_LINK_DROPS.md`](LAN0_LINK_DROPS.md) | The link of lan0 falls for 10 to 14 s (D12): what the code excludes, what to read, the trials in order |
| [`WIFI_APP_FATAL_ANALYSIS.md`](WIFI_APP_FATAL_ANALYSIS.md) | The Wi-Fi firmware asserts (D2, T59): decoding and tests. The cause and the fix are in its version on `agent/T80-interferer-master-vap` |
| [`WIFI_VAP_RULES_REVIEW_0019.md`](WIFI_VAP_RULES_REVIEW_0019.md) | Reviews of patches `0019` and `0020` (hidden master VAP): **`0019` must never be installed without `0020`**; the firmware's rules to add, start, stop and remove a VAP |
| [`../research/kernel-6.12/wave600-gen6b/README.md`](../research/kernel-6.12/wave600-gen6b/README.md) | **The driver of the i29 (plan A)**: patches `0001`-`0013`, where each is proven, open defects, known limits |
| [`../research/kernel-6.12/wave600-gen6b/mock/README.md`](../research/kernel-6.12/wave600-gen6b/mock/README.md), [`../research/kernel-6.12/iwlwav/README.md`](../research/kernel-6.12/iwlwav/README.md) | The driver on a fake firmware, and both drivers on a simulated chip: what the CI proves |
| [`WIFI_PLAN_B.md`](WIFI_PLAN_B.md) | MaxLinear's driver: built, simulated, and its result on the real chip |
| [`WIFI_LOCAL_DOWNLOAD_6.12.md`](WIFI_LOCAL_DOWNLOAD_6.12.md) | Slow download from the cable to a 5 GHz client: what the code says, the readings that settle it |
| [`STEERING_6.12.md`](STEERING_6.12.md) | Band steering: `usteer` |
| [`PACKET_STEERING_6.12.md`](PACKET_STEERING_6.12.md) | Wired traffic shared between the CPUs: the masks, and the checks left |
| [`SIMILAR_PROJECTS.md`](SIMILAR_PROJECTS.md) | Our defects compared with other GRX350/WAV600 projects; upstream fixes to consider |

## Features

| Document | Holds |
|---|---|
| [`FEATURES_6.12_PLAN.md`](FEATURES_6.12_PLAN.md) | **What is done on 6.12**, feature by feature |
| [`PRO_UI_AUDIT_6.12.md`](PRO_UI_AUDIT_6.12.md) | `/pro/` on 6.12: what each control really does, and how to prove it on the router |
| [`STOCK_UI_PARITY.md`](STOCK_UI_PARITY.md) | Tenda's web UI against `/pro/`: the gap list |
| [`FACTORY_VS_PRO_COMPARISON.md`](FACTORY_VS_PRO_COMPARISON.md) | Tenda's firmware against the Pro stack (4.9) |
| [`HOME_ASSISTANT.md`](HOME_ASSISTANT.md), [`MQTT_HOME_ASSISTANT_SPEC.md`](MQTT_HOME_ASSISTANT_SPEC.md) | Home Assistant and Grafana; the MQTT link's specification |
| [`NAS_BACKUP.md`](NAS_BACKUP.md) | Settings backup pulled by the NAS |
| [`FLEET_TLS_PINNING_DESIGN.md`](FLEET_TLS_PINNING_DESIGN.md) | Pinned TLS between several i29 |
| [`FIRMWARE_DISTRIBUTION_SPEC.md`](FIRMWARE_DISTRIBUTION_SPEC.md), [`PACKAGE_MODERNIZATION_M6.md`](PACKAGE_MODERNIZATION_M6.md) | Reference specifications for the discontinued 4.9 image and package work |

## Data

[`raw/`](raw/2026-12-14/README.md) (Tenda's system, 2026-12-14), [`screenshots/`](screenshots) (`/pro/` on 2026-12-14),
[`demo/`](demo) (the mock used by the online demo and the CI), [`ha-blueprints/`](ha-blueprints), [`upstream/`](upstream)
(a bug report for `usteer`, not sent yet).
