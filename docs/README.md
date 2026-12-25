# Documents

Index by role, updated 2026-12-24. The bench i29 runs Linux 6.12 behind the boot guard. The maintainer stopped all 4.9
development and validation on 2026-12-21; its files are on the branch `legacy`, for units still on Tenda's system. Use [`ROADMAP.md`](history/ROADMAP.md) for the project summary,
[`STABILITY_STATUS.md`](history/STABILITY_STATUS.md) for current validation results and blockers, and
[`PATH_TO_THE_GOAL.md`](history/PATH_TO_THE_GOAL.md) for the plan and the only list of open work. [`../VERIFIED_FACTS.md`](../VERIFIED_FACTS.md)
is authoritative for hardware facts. Contributor rules: [`../AGENTS.md`](../AGENTS.md). Historical plans, handoffs and
session records: [`history/`](history/README.md).

## State and plan (one document each)

| Document | Role |
|---|---|
| [`ROADMAP-LINUX-6.12-STABILITY.md`](history/ROADMAP-LINUX-6.12-STABILITY.md) | **The objective** (maintainer, 2026-12-21): a stable, performant, reproducible 6.12 firmware; work phases, test plan, release acceptance gate |
| [`STABILITY_STATUS.md`](history/STABILITY_STATUS.md) | **The results** against that objective: every release criterion and feature, its status and its proof; the open defects |
| [`ROADMAP.md`](history/ROADMAP.md) | **The current state**: direction, milestones, gates, what waits for the maintainer |
| [`PATH_TO_THE_GOAL.md`](history/PATH_TO_THE_GOAL.md) | **The plan and the only list of open work**, with priority, proof and who acts; review of the roadmap documents |
| [`PRO_STACK_4.9_README.md`](history/PRO_STACK_4.9_README.md) | The former README: the Pro stack on Tenda's 4.9 system, no longer developed |
| [`AGENT_NEXT.md`](AGENT_NEXT.md) | What the agents do next, in order: read it first |
| [`AUDIT_2026-12-24.md`](history/AUDIT_2026-12-24.md) | **The latest audit**: what holds, which findings are closed or open in the code of today, what was corrected |
| [`AUDIT_2026-12-23.md`](history/AUDIT_2026-12-23.md) | The audit of the day before: the real state of each function, the next versions in order, the maintainer's decisions |
| [`AUDIT_RESULT_2026-12.md`](history/AUDIT_RESULT_2026-12.md) | The full audit of 2026-12-22: findings A1 to A53, with the state of each one on 2026-12-24 |
| [`REVIEW_TRIAL_13.md`](history/REVIEW_TRIAL_13.md) | Review of trial image 13: what to read on the i29, the way back to `6cdeea5` |
| [`I29_TRIALS.md`](guides/I29_TRIALS.md) | **What has never run on the i29**: the commands ready to type, what to expect, in the right order. For the maintainer with a phone, in French: [`FICHE_ESSAIS_I29.md`](guides/FICHE_ESSAIS_I29.md) |
| [`TRIAL_15_SWITCHES.md`](guides/TRIAL_15_SWITCHES.md) | The switches of image 15 that are off: in what order to try them on the i29, when to stop, and the results |
| [`HANDOFF_2026-12-22.md`](history/HANDOFF_2026-12-22.md) | Task sheets of 2026-12-22, with the state of each |
| [`PARALLEL_WORK_2026-12-22.md`](history/PARALLEL_WORK_2026-12-22.md), [`TRIAL_IMAGE_2026-12-22.md`](history/TRIAL_IMAGE_2026-12-22.md) | History: the branches merged and deleted, never to be pushed again; the first trial image, dropped |
| [`AGENT_TASKBOARD.md`](history/AGENT_TASKBOARD.md) | The rules of engagement of the agents, and the older tasks |
| [`DELIVERED.md`](history/DELIVERED.md) | Historical delivery notes for the Linux 4.9 / Pro stack |
| [`UPSTREAMING.md`](upstream/UPSTREAMING.md) | What can be offered to OpenWrt, where, and the rules to follow |
| [`OPENWRT_STATUS_2026-12-20.md`](upstream/OPENWRT_STATUS_2026-12-20.md) | Summary to share with the OpenWrt port maintainers |

## Procedures on the router

| Document | When |
|---|---|
| [`FIRST_FLASH_6.12.md`](guides/FIRST_FLASH_6.12.md) | Installing 6.12 on an i29 still on Tenda's layout: the 13 conditions and the steps |
| [`UART_RAM_BOOT.md`](guides/UART_RAM_BOOT.md) | Starting an image from RAM with the serial console; the rescue system; the way back with U-Boot (French: [`FICHE_SEANCE_SERIE.md`](guides/FICHE_SEANCE_SERIE.md)) |
| [`ANTIBRICK_DESIGN.md`](guides/ANTIBRICK_DESIGN.md) | The boot guard, the rescue system, `i29-flash`, the flash layout of the 6.12 image |
| [`UBOOT_RECOVERY_G2.md`](guides/UBOOT_RECOVERY_G2.md) | U-Boot's network recovery on LAN1, without a serial console (French community guide: [`RECUPERATION_LAN1.md`](guides/RECUPERATION_LAN1.md)) |
| [`K6_SECOND_KERNEL.md`](history/K6_SECOND_KERNEL.md) | A second kernel kept ready, if ours ever stops starting |
| [`PRO_STACK_AND_DEPLOYMENT.md`](history/PRO_STACK_AND_DEPLOYMENT.md) | The Pro stack on Tenda's 4.9 system (branch `legacy`) |
| [`NO_UART_TESTS.md`](history/NO_UART_TESTS.md) | Restart-safe tests for an i29 on Tenda's system without a serial console |

## Facts about the hardware

| Document | Holds |
|---|---|
| [`HW_FINDINGS_2026-12-20.md`](reference/HW_FINDINGS_2026-12-20.md) | **What was seen on the board**: stock system (§1-15), the 6.12 system (§16-41), `J1` pinout (§15) |
| [`NETWORK_STOP_2026-12-23.md`](reference/NETWORK_STOP_2026-12-23.md) | **Why the network stopped on 2026-12-23 while Linux ran on** (D14): where, the causes in order, what to read on the i29 |
| [`LAN0_LINK_DROPS.md`](history/LAN0_LINK_DROPS.md) | The link of lan0 falls for 10 to 14 s (D12): the switch it is cabled to, not the i29 |
| [`HARDWARE_MAP.md`](reference/HARDWARE_MAP.md) | The board: SoC, switch, sockets, Wi-Fi chip |
| [`HARDWARE_USE_6.12.md`](history/HARDWARE_USE_6.12.md) | What Linux 6.12 sees and uses of the board, what stays idle, priorities (in French) |
| [`HARDWARE_READINGS_2026-12-22.md`](reference/HARDWARE_READINGS_2026-12-22.md) | Read in the sources for whoever writes the code: beam forming, rate limits by the hardware, more than 32 clients, channel load and noise |
| [`HARDWARE_MAX_6.12.md`](reference/HARDWARE_MAX_6.12.md) | How to get the most out of the board: what was measured, what each switch brings, what is left |
| [`HW_BRIDGE_OFFLOAD_6.12.md`](reference/HW_BRIDGE_OFFLOAD_6.12.md) | The road to a bridge done by the switch itself (T71), and its trials on the i29 |
| [`HARDWARE_AND_ARCHITECTURE.md`](history/HARDWARE_AND_ARCHITECTURE.md) | Kernel and switch architecture of Tenda's system |
| [`FLASH_LAYOUT_AND_UBOOT_NOTES.md`](reference/FLASH_LAYOUT_AND_UBOOT_NOTES.md) | The SPI flash layout and U-Boot, disassembled |
| [`FIRMWARE_FORMAT_AND_REVERSE_ENGINEERING.md`](history/FIRMWARE_FORMAT_AND_REVERSE_ENGINEERING.md) | Tenda's image format and services |
| [`STOCK_WIFI_REFERENCE_2026-12-17.md`](history/STOCK_WIFI_REFERENCE_2026-12-17.md) | Tenda's Wi-Fi when it works: the reference to compare with |
| [`WIFI_6.12_PARITY.md`](reference/WIFI_6.12_PARITY.md) | Wi-Fi feature scope, current evidence and acceptance plan for Linux 6.12 |
| [`UART_AND_PORTS_2026-12-16.md`](history/UART_AND_PORTS_2026-12-16.md), [`ANTIBRICK_READONLY_2026-12-16.md`](history/ANTIBRICK_READONLY_2026-12-16.md), [`BENCH_RESULTS_2026-12-18.md`](history/BENCH_RESULTS_2026-12-18.md) | Dated records that other rules still point to (sockets, failsafe and button, LAN1 recovery on the board) |

## The Linux 6.12 system

| Document | Holds |
|---|---|
| [`../research/kernel-6.12/README.md`](../research/kernel-6.12/README.md) | The device tree and the build |
| [`KERNEL_START_EMULATION.md`](reference/KERNEL_START_EMULATION.md), [`SIMULATION_FINDINGS.md`](history/SIMULATION_FINDINGS.md) | The emulators run on each image, and what simulation taught |

## Wi-Fi

| Document | Holds |
|---|---|
| [`WAV600_GEN6B_STUDY.md`](reference/WAV600_GEN6B_STUDY.md) | The chip and its firmware interface; the patches of plan A |
| [`WIFI_APP_FATAL_ANALYSIS.md`](reference/WIFI_APP_FATAL_ANALYSIS.md) | The Wi-Fi firmware asserts (D2, T59 and T80; D15, T165): decoding, causes, fixes, simulation |
| [`WIFI_VAP_RULES_REVIEW_0019.md`](history/WIFI_VAP_RULES_REVIEW_0019.md) | Reviews of patches `0019` and `0020` (hidden master VAP): **`0019` must never be installed without `0020`**; the firmware's rules to add, start, stop and remove a VAP |
| [`../research/kernel-6.12/wave600-gen6b/README.md`](../research/kernel-6.12/wave600-gen6b/README.md) | **The driver of the i29 (plan A)**: patches `0001`-`0031`, where each is proven, open defects, known limits |
| [`../research/kernel-6.12/wave600-gen6b/mock/README.md`](../research/kernel-6.12/wave600-gen6b/mock/README.md), [`../research/kernel-6.12/iwlwav/README.md`](../research/kernel-6.12/iwlwav/README.md) | The driver on a fake firmware, and both drivers on a simulated chip: what the CI proves |
| [`WIFI_PLAN_B.md`](history/WIFI_PLAN_B.md) | MaxLinear's driver: built, simulated, and its result on the real chip |
| [`WIFI_LOCAL_DOWNLOAD_6.12.md`](reference/WIFI_LOCAL_DOWNLOAD_6.12.md) | Slow download from the cable to a 5 GHz client: the causes in order, and the minute that settles it |
| [`STEERING_6.12.md`](reference/STEERING_6.12.md) | Band steering: `usteer` |
| [`PACKET_STEERING_6.12.md`](reference/PACKET_STEERING_6.12.md) | Wired traffic shared between the CPUs: the masks, and the checks left |
| [`SIMILAR_PROJECTS.md`](history/SIMILAR_PROJECTS.md) | Our defects compared with other GRX350/WAV600 projects; upstream fixes to consider |
| [`TENDA_WIFI_COMMANDS.md`](reference/TENDA_WIFI_COMMANDS.md) | The commands Tenda's driver sends to the Wi-Fi firmware, with numbers and sizes; the layout of the air time and MU commands; what Tenda still does better |

## Features

| Document | Holds |
|---|---|
| [`FEATURES_6.12_PLAN.md`](reference/FEATURES_6.12_PLAN.md) | **What is done on 6.12**, feature by feature |
| [`PRO_UI_AUDIT_6.12.md`](reference/PRO_UI_AUDIT_6.12.md) | `/pro/` on 6.12: what each control really does, and how to prove it on the router |
| [`STOCK_UI_PARITY.md`](history/STOCK_UI_PARITY.md) | Tenda's web UI against `/pro/`: the gap list |
| [`FACTORY_VS_PRO_COMPARISON.md`](history/FACTORY_VS_PRO_COMPARISON.md) | Tenda's firmware against the Pro stack (4.9) |
| [`HOME_ASSISTANT.md`](guides/HOME_ASSISTANT.md), [`MQTT_HOME_ASSISTANT_SPEC.md`](reference/MQTT_HOME_ASSISTANT_SPEC.md) | Home Assistant and Grafana; the MQTT link's specification |
| [`NAS_BACKUP.md`](guides/NAS_BACKUP.md) | Settings backup pulled by the NAS |
| [`FLEET_TLS_PINNING_DESIGN.md`](history/FLEET_TLS_PINNING_DESIGN.md) | Pinned TLS between several i29 |
| [`FIRMWARE_DISTRIBUTION_SPEC.md`](history/FIRMWARE_DISTRIBUTION_SPEC.md), [`PACKAGE_MODERNIZATION_M6.md`](history/PACKAGE_MODERNIZATION_M6.md) | Reference specifications for the discontinued 4.9 image and package work |

## Data

[`raw/`](raw/2026-12-14/README.md) (Tenda's system, 2026-12-14), [`screenshots/`](screenshots) (`/pro/`: `6.12-*` on 2026-12-25, `pro-*` on Tenda's Linux 4.9 on 2026-12-14),
[`demo/`](demo) (the mock used by the online demo and the CI), [`ha-blueprints/`](ha-blueprints), [`upstream/`](upstream/patches/README.md)
(a bug report for `usteer` and the first patches in OpenWrt's format, not sent yet).
