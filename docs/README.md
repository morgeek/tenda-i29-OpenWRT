# Documents

**Four pages say all that counts.** Agents read these four first; **`history/` is archived** and must never be read as current state or open work. The rest is looked up when needed.

| Page | Answers |
|---|---|
| [`AGENT_NEXT.md`](AGENT_NEXT.md) | What do I do now? |
| [`PLAN.md`](PLAN.md) | What is the goal, what is left, what is decided? **The only list of open work** |
| [`STATUS.md`](STATUS.md) | What runs, what is proven, what is broken? |
| [`../AGENTS.md`](../AGENTS.md) | What are the rules? |

Where a new fact goes: a measurement in the [hardware log](reference/HW_FINDINGS_2026-12-20.md), the state in `STATUS.md`, work in `PLAN.md`, the reason of a patch in the README of its folder. [No new page](../AGENTS.md#the-documents) when one of these can hold it.

## `guides/`: what one does

| Page | When |
|---|---|
| [`I29_TRIALS.md`](guides/I29_TRIALS.md) | **To try something on the i29, or to install an image:** the rules, the commands, what must be seen. In French, with a phone: [`FICHE_ESSAIS_I29.md`](guides/FICHE_ESSAIS_I29.md) |
| [`FIRST_FLASH_6.12.md`](guides/FIRST_FLASH_6.12.md) | **To install i29 Pro on an i29 that still has Tenda's system:** from the files to the first start, for somebody who has never seen this project |
| [`UART_RAM_BOOT.md`](guides/UART_RAM_BOOT.md) | With the serial console: a start from RAM, the rescue, the way back. The evening in French: [`FICHE_SEANCE_SERIE.md`](guides/FICHE_SEANCE_SERIE.md) |
| [`ANTIBRICK_DESIGN.md`](guides/ANTIBRICK_DESIGN.md) | The boot guard, the rescue system, `i29-flash`, the layout of the flash |
| [`RECUPERATION_LAN1.md`](guides/RECUPERATION_LAN1.md) | In French: Tenda's network recovery on LAN1, without a console. How it works inside: [`UBOOT_RECOVERY_G2.md`](guides/UBOOT_RECOVERY_G2.md) |
| [`HOME_ASSISTANT.md`](guides/HOME_ASSISTANT.md) | Home Assistant, Prometheus, Grafana |
| [`NAS_BACKUP.md`](guides/NAS_BACKUP.md) | Settings backup and logs on the NAS |
| [`OPENWRT_PACKAGES_AND_ROUTER.md`](guides/OPENWRT_PACKAGES_AND_ROUTER.md) | OpenWrt `apk` packages (`F10`), SNMP (`F7`), and router mode memory budget (`F12`) |

## `reference/`: what one looks up

| Page | Holds |
|---|---|
| **The board** | |
| [`HW_FINDINGS_2026-12-20.md`](reference/HW_FINDINGS_2026-12-20.md) | **The hardware log:** all that was seen on the i29, by date. Each new measurement goes there |
| [`IMAGE17_FIRST_CANDIDATE.md`](reference/IMAGE17_FIRST_CANDIDATE.md) | The first candidate of image 17 on the i29: its health, what was tried once, the faults found |
| [`../VERIFIED_FACTS.md`](../VERIFIED_FACTS.md) | The verified facts, Tenda's system included |
| [`HARDWARE_MAP.md`](reference/HARDWARE_MAP.md) | The chips and how they are wired. [Photos](reference/pcb-photos/README.md) |
| [`FLASH_LAYOUT_AND_UBOOT_NOTES.md`](reference/FLASH_LAYOUT_AND_UBOOT_NOTES.md) | Tenda's flash layout and its U-Boot, disassembled |
| [`KERNEL_START_EMULATION.md`](reference/KERNEL_START_EMULATION.md) | The emulator that starts each kernel of the CI |
| **Cables and packet path** | |
| [`NETWORK_STOP_2026-12-23.md`](reference/NETWORK_STOP_2026-12-23.md) | **D14, the network stop:** the place, the causes in order, what to read |
| [`HARDWARE_MAX_6.12.md`](reference/HARDWARE_MAX_6.12.md) | Each switch of the packet path: what it does, what it brought |
| [`HW_BRIDGE_OFFLOAD_6.12.md`](reference/HW_BRIDGE_OFFLOAD_6.12.md) | The bridge done by the switch, without the processor |
| [`PACKET_STEERING_6.12.md`](reference/PACKET_STEERING_6.12.md) | The load shared between the processors, and how to measure |
| [`HARDWARE_READINGS_2026-12-22.md`](reference/HARDWARE_READINGS_2026-12-22.md) | What the chips can do and we do not use: beam forming, limits by the hardware, channel load; the leads |
| **Wi-Fi** | |
| [The driver](../research/kernel-6.12/wave600-gen6b/README.md) | Each patch, where it is proven, the known limits |
| [`WIFI_APP_FATAL_ANALYSIS.md`](reference/WIFI_APP_FATAL_ANALYSIS.md) | The crashes of the Wi-Fi firmware, their causes, [the rules for a VAP](reference/WIFI_APP_FATAL_ANALYSIS.md#the-rules-for-a-vap) |
| [`TENDA_WIFI_COMMANDS.md`](reference/TENDA_WIFI_COMMANDS.md) | The commands of the firmware: what Tenda sends, what we send; what each access point announces. **Read a line there before you send a new one** |
| [`WAV600_GEN6B_STUDY.md`](reference/WAV600_GEN6B_STUDY.md) | The chip and its firmware interface |
| [`WIFI_LOCAL_DOWNLOAD_6.12.md`](reference/WIFI_LOCAL_DOWNLOAD_6.12.md) | Slow downloads: **the plan for full speed on both bands**, the causes in order, the statistics of the firmware |
| [`STEERING_6.12.md`](reference/STEERING_6.12.md) | Band steering |
| **`/pro/` and Home Assistant** | |
| [`PRO_UI_AUDIT_6.12.md`](reference/PRO_UI_AUDIT_6.12.md) | What each control of `/pro/` really does, and how it was proven |
| [`FEATURES_6.12_PLAN.md`](reference/FEATURES_6.12_PLAN.md) | The new functions: how each is meant to work |
| [`MQTT_HOME_ASSISTANT_SPEC.md`](reference/MQTT_HOME_ASSISTANT_SPEC.md) | The MQTT link, topic by topic |

## The other folders

- [`../research/kernel-6.12/`](../research/kernel-6.12/README.md): **the system itself**, in spite of its name: device tree, patches, boot guard, build.
- [`upstream/`](upstream/UPSTREAMING.md): what can be offered to OpenWrt, and the rules to follow. [Patches ready](upstream/patches/README.md), [a draft for `usteer`](upstream/usteer-dialog-token.md).
- [`history/`](history/README.md): what is past. **Nothing there is a task or a state.**
- [`raw/`](raw/2026-12-14/README.md): readings of Tenda's system. [`screenshots/`](screenshots): `/pro/`. [`demo/`](demo): the false i29 of the online demo and of the CI. [`ha-blueprints/`](ha-blueprints): the alerts for Home Assistant. [`grafana/`](grafana): the dashboard.
