# The plan

The goal, the order, and **the only list of open work**. State: 2026-12-25. What runs and what is proven: [`STATUS.md`](STATUS.md). What an agent takes next: [`AGENT_NEXT.md`](AGENT_NEXT.md).

## The goal

One image that replaces the whole system of the i29 by Linux 6.12 (OpenWrt 25.12), **better than the i29 as Tenda sells it** (maintainer, 2026-12-24), that others can install.

- It is accepted by the [release criteria](STATUS.md#release-criteria), measured on the i29. A simulation closes nothing.
- It keeps what the 4.9 system of the project did. Several networks per radio and hardware acceleration may come after the first release (maintainer, 2026-12-23).
- **The hardware must be fully under control** (maintainer, 2026-12-25). For image 17, each part of the chip is used and proven on the i29, or left out with its reason. Not there yet: cables without the processor (S6: by hand 940 Mb/s, not yet by itself), the slow 2.4 GHz, whose cause is not known (W3), radar channels (W7), transmit power (W14), slow clock under load (S11), button (G6, E47), restart when too hot or stuck (B6).
- A function that only we have does not make up for something that Tenda's system does better. Today:

| Tenda's system | Ours | Lines |
|---|---|---|
| Internet to a 5 GHz client: 439 to 550 Mb/s, processor at 15 to 18 % (another day, another test: an order of size) | 326 Mb/s at best | S13, S14, S6 |
| 2.4 GHz: data protected by RTS/CTS, rate not lowered at once when frames are lost | Neither; 31 to 62 Mb/s down (D13). Tried on 2026-12-25 next to the i29: no gain (§45) | W3 |
| 127 clients for each band | 32; 64 written | W8 |
| Announces only what its firmware takes | Announced more; corrected, to be tried | W13, W15 |

## The order

**Image 17 must be near a production image** (maintainer, 2026-12-25). So what is new stops with image 16.

1. **The network must not stop** (D14): the [readings of the page](reference/NETWORK_STOP_2026-12-23.md#on-the-i29-in-this-order). Nothing restarts, reloads or cuts the Wi-Fi during a watch.
2. **Image 15** (`0a441b0`), on the i29 since 2026-12-25: its switches one at a time, then the accelerations ([order, rules, results](guides/TRIAL_15_SWITCHES.md)). An acceleration is on by default once its trial has passed, not before. Then 24 h with every switch off, without D15.
3. **Image 16, the last one with something new:** T170 to T183, Linux 6.12.122 (T184), a build that anybody can repeat (T185), the boot guard (A43, A44, A47, A48), and what passed its trial on image 15. Every function that was [never tried](guides/I29_TRIALS.md) is tried once, on image 15 or 16: it works, or it is corrected or hidden.
4. **Image 17: image 16 with corrections only.** It is built when no P0 line is left, when each P1 line is closed or accepted here with its reason, and when D14 is explained, or the maintainer accepts what is known of it.
5. **The long runs** on image 17, unchanged ([E60 to E65](guides/I29_TRIALS.md#the-long-runs)): four to five days at least. A serious defect means another image, and the count starts again.
6. **The release**, on the maintainer's word.

`main` takes a newer image than trial 12 once D14 is explained.

## What is left

One line for each piece of work. A line leaves this page when its proof is in the [hardware log](reference/HW_FINDINGS_2026-12-20.md) or in the CI. **Do not start a second list elsewhere.**

- **P0** blocks everything, **P1** is needed by the release, **P2** is parity or comfort, **P3** is optional.
- **E** numbers: the commands and what must be seen, in [`I29_TRIALS.md`](guides/I29_TRIALS.md). The ones that need a phone are also in French: [`FICHE_ESSAIS_I29.md`](guides/FICHE_ESSAIS_I29.md).
- Everything on the i29 needs the maintainer's word first, and the maintainer beside it if the network is cut.
- What each line went through until 2026-12-25 is in the [former list](history/PATH_TO_THE_GOAL.md). The numbers are the same.

### On the i29, with image 14

| ID | Prio | What is left | Trial |
|---|---|---|---|
| N1 | P0 | 24 h at level 0, a whole night among them: **done on image 14** (§43), one crash of the Wi-Fi firmware (D15). Again on image 15, without a crash | E2 |
| S4 | P0 | **D14, the network stop:** the reading after the night, then a day at `short_path` 3 with somebody near the i29. Then only decide on `short_path` | [Page](reference/NETWORK_STOP_2026-12-23.md#on-the-i29-in-this-order), E7 |
| W1 | P0 | **D11:** a restart of the Wi-Fi chip in the middle of a reload | E12 |
| W2 | P0 | **D7:** ping clients before and after each change of driver; if it comes back, [what to read](STATUS.md#if-d7-comes-back) | E10 |
| W3 | P1 | **D13, slow 2.4 GHz:** the statistics of the firmware, never read yet. **E74 done on 2026-12-25 (§45): RTS/CTS and the rates are not the cause next to the i29**; a phone far away was not tried. The rest is in W21 | E43, then E74 with image 15 |
| W5, W6 | P1 | Several networks per radio with real devices: DHCP, isolation of the guests on one band and between the bands. Then a VLAN, to hide the home network from the guests | E21, E22, E45 |
| W9 | P1 | Group frames: SSDP, renewal of an address, numbered UDP. ARP, mDNS and printing are done | E5, E20, E36 |
| W10 | P1 | WPA2/WPA3: counts of association, renewal of the group key | E6 |
| W16 | P3 | Are silent devices sent away? Not seen in five and a half hours of the day, nor from 23:42 to 07:50 (§43) | E75 |
| S0, S8 | P1 | The matrix of speeds, against Tenda's figures | E5 |
| S13 | P1 | Slow download from the cable to 5 GHz, 122 to 154 Mb/s: [the minute that settles it](reference/WIFI_LOCAL_DOWNLOAD_6.12.md#the-readings-that-settle-it). Step 1 of W21 | E4 |
| S6 | P1 | `right_fdb`: do the two sockets exchange frames without the processor? If so, `right_auto` for a night. **Yes, 940 Mb/s (2026-12-25, §45).** **`right_auto` works too, 82 min (§46), on for the night of 2026-12-25.** Left: the night, the count of the drops of `lan0`, the 5 s of listening that lose UDP above 400 Mb/s. | E14 |
| S2 | P1 | GRO off | E13 |
| S4b | P1 | Load spread over the CPUs: one phone lost 7 % over the Wi-Fi ([checks](reference/PACKET_STEERING_6.12.md#checks-on-the-i29)) | E5 |
| S7 | P2 | Checksums by the switch, jumbo pool, detour of `lan0` | E15 |
| S11 | P3 | An hour at the slow clock, under traffic | E19 |
| U1 | P1 | `/pro/`: what the [audit of the page](reference/PRO_UI_AUDIT_6.12.md) marks "not tried yet". To correct: a client below the *weak signals* threshold is sent away every minute | E11, E18, E21 to E37, E47, E50 |
| T163 | P2 | Band steering: -60 dBm for 2.4 GHz and -85 for the "5 GHz threshold", which acts on both bands, on trial ([§41, §42](reference/HW_FINDINGS_2026-12-20.md)). **Not confirmed yet:** one phone changed band 12 times in the night, at an unknown signal; the others did not move (§43). **The driver did not refresh the signal from the data a client sends, and its average hardly went down (§43): W19 first.** Both thresholds were chosen with those values. Then its signal during a change, the proposed values and the text of `/pro/`; and `usteer` that repeats a useless invitation every two minutes | — |
| N6 | P1 | Six wrong passwords from a phone: it has to wait, the Mac does not. A day with `0028`, clients of both bands still there | E27, E28 |
| A3 | P1 | A network that is not on the air: who says it? | E16 |
| B4, B5 | P1 | Wi-Fi schedule and second factor after a power cut | E49 |
| B6 | P1 | The protection against heat and stuck processors is there; no "lockup" line in the first days | E1 |
| U5 | P2 | One alert seen by the receiver of the webhook | E29 |
| U6, B8 | P1 | The refusals: an image without Wi-Fi files, a radar channel | E46 |
| U8 | P2 | Home Assistant: each entity and each command; remove the old topics of the false second i29 | E30 |
| U10 | P2 | The speed limit, reached for the first time | E25 |

### On the i29, with image 15

| ID | Prio | What is left | Trial |
|---|---|---|---|
| C1 | P1 | **Complete the image with [`tools/i29_wifi_fw.py`](../tools/i29_wifi_fw.py) before it is installed**, so that a factory reset keeps the Wi-Fi files. On images 13 and 14 a reset erases them: do not reset. **Done for image 15** (§44); the reset itself is not tried | [Before](guides/I29_TRIALS.md#the-next-image) |
| W13 | P0 | **D15**, the assert 170/18/4: `0036`. Then 24 h without it | E67 |
| W7 | P1 | Country, scan, then the radar channels (`0032` to `0034`, `0041`). `/pro/` opens the country once parts 1 and 2 pass; the radar channels only on the maintainer's word: no trial at home shows that a real radar is heard | E66 |
| W14 | P2 | A scan that comes back to the networks, a power that counts at once | E73 |
| W15 | P2 | The announcement of Tenda's driver: a phone far away, **before** (done, §44) and after | E69 |
| W3 | P1 | RTS/CTS and no fast drop of the rates (`0042`, `0043`), off. **Tried 2026-12-25: no gain, stay off (§45).** | E74 |
| A9 | P1 | One copy of a group frame for each client, `dc_mcast_fair`, off. **Tried 2026-12-25: nothing was lost without it, stays off (§45).** | E44 |
| S12 | P2 | The count of what `lan0` sends | E51 |
| S14 | P1 | `shortcut` 1 between the cables, off. Mode 2 waits for D14. **Tried 2026-12-25: 583 to 654 Mb/s instead of 341 to 400 (§45).** Left: an hour, a night. | E68 |
| A12, C1 | P1 | Last of all: the factory reset, and the first sign-in on a system that has no settings yet | E70 |

### On the i29, with image 16

| ID | Prio | What is left | Trial |
|---|---|---|---|
| T184, A10 | P1 | **Linux 6.12.122** in place of 6.12.112 (maintainer, 2026-12-25), so that image 17 does not change its kernel: the same readings and speeds as before the installation, then 24 h | E80 |
| W8, A8 | P1 | 64 clients for each band: nothing is worse with 18 devices | E77 |
| W16, W17 | P2 | A sleeping device is asked before it is sent away; a third request to the chip waits | E76 |
| W18, A21, A24, A25 | P2 | Beacons and small faults of the driver (`0049` to `0052`): a day without an error | E2 |
| W19 | P1 | The signal of a device follows its data (`0053`), and its average can go down (`0054`). `stats_period` stays 0 until E43 has passed, then 2 is proposed by default | E43, then E79 |
| S15 | P2 | `copy_prepare`, off | E78 |
| G9 | P2 | Programs at a random address: [two values to read](../research/kernel-6.12/README.md#programs-at-a-random-address) | — |
| U4 | P2 | The time zone button of `/pro/`, then Save | By hand |
| U9, C2 | P2 | One look at two texts of `/pro/`: 802.11k neighbours, question before a factory reset (answer "no") | By hand |

### Without the router

For the agents, in this order, one branch at a time ([how](AGENT_NEXT.md)).

| ID | Prio | What | Done when |
|---|---|---|---|
| S16 | P1 | **`right_auto` without its 5 s of listening** (for image 16 if the night on the i29 is good). It empties the whole table every 75 s: the speed falls from 940 to about 400 Mb/s and UDP at 600 Mb/s loses 19 % for these 5 s ([§46](reference/HW_FINDINGS_2026-12-20.md)). Read the age of the entries as the vendor does, or take the addresses out a few at a time ([page](reference/HW_BRIDGE_OFFLOAD_6.12.md)). The bridge must still keep the busy devices and find one that has moved | In `offload/test/follow.sh`, a steady flow never goes back to the CPU as a whole, and a device that changes socket without a word is still found within 75 s; red with today's driver |
| W20 | P3 | A phone that refuses the invitations to 5 GHz (`status_code` 1, eight times, §46). To weigh, not to write yet: a short refusal on 2.4 GHz, for a device well heard on 5 GHz only. After W19, since `usteer` decides on a frozen signal until then | A written opinion: gain, and what a device that sees 2.4 GHz only would lose |
| W21 | P1 | **Full speed on both bands, without loss** (maintainer, 2026-12-25): [the plan, step by step](reference/WIFI_LOCAL_DOWNLOAD_6.12.md#the-plan-full-speed-on-both-bands-without-loss). First suspect, read in the code: our driver tells the Wi-Fi chip to keep 32 frames for both bands, Intel's 8192. Without the router: step 2, patch `0055`, a parameter off by default, **for image 16**, with the packet buffers given back at each restart of the chip. On the i29: E4 and E43 before, E82 after | On the false firmware, ten restarts under load with 2048 frames leave as many free buffers as before, red without the return. Then E82 and the targets of the page |
| G5 | P2 | **Reproducible build** (R14), what is left of it: build one commit with `tools/build_like_ci.py` and compare it with the checksums that the CI now gives in an annotation (T188). [Two builds here give the same bytes](../research/kernel-6.12/README.md#the-same-bytes-twice) (T185) | The image of the CI is the one that `tools/build_like_ci.py` builds |
| A43, A44, A47, A48 | P1 | **Boot guard, before images for others** (lead). A43: a restore that fails at the first start is only in the log (`10-i29-cfgbackup.uci-defaults`): say it in `/pro/`, count the tries. A44: with SSH off or `/overlay` full, no start is confirmed and the third goes to the rescue (`i29-confirm.init`): accept another proof of life. A47: no version number in the rescue system. A48: one failed read of the counter of starts erases it (`guard.c`): skip the erase | Each case fails before and passes after, on the real U-Boot in the emulator |
| A46 | P2 | The CI refuses an image that leaves less than 1 MiB for `/overlay` (lead) | A build too large is red |
| A16, G7 | P1 | An image others can install: the source and the licences next to it (GPL), the recovery guides, no Tenda file. A binary patch of Tenda's image is not a way out: it spreads its content too ([why](history/FIRMWARE_DISTRIBUTION_SPEC.md)) | A person without us could do it with the pages alone |
| F3 | P2 | Wi-Fi health of a device: disconnect reasons, a history over days | Tested against a broker |
| W11 | P2 | WMM, U-APSD, radio tuning, limits per client or network, RADIUS: a trial for each | On the simulated radios, then a line in `I29_TRIALS.md` |
| B2 | P2 | The last tests outside the CI: `datapath/profile/check.sh`, `offload/test/follow*.sh`, `test_login_limit.py` (lead) | Red on a fault put in on purpose |
| F2 | P2 | [Isolated IoT network](reference/FEATURES_6.12_PLAN.md#f2-isolated-iot-network), after W5 and W6 | — |
| F1 | P2 | [Roaming between two i29](reference/FEATURES_6.12_PLAN.md#f1-fast-roaming-between-access-points-80211r-k-v), then 802.11r. Between the bands of one i29 it works | Two virtual access points |
| O1 | P2 | [Patches ready to be offered](upstream/patches/README.md): prepare the next ones. An agent never sends | — |
| F4, F6, F7 | P3 | Automatic channel at night (after W7); guest QR code, schedule and limit (after W5); `i29-acme` with mbedTLS 3.6, without which the [fleet](history/FLEET_TLS_PINNING_DESIGN.md) cannot work; SNMP | — |
| S9 | P3 | [What the hardware could do next](reference/HARDWARE_READINGS_2026-12-22.md#what-the-hardware-could-do-next): channel load, presence by room, priorities by the chip, beam forming, 160 MHz. Ask before you start one | — |

### For the maintainer

| ID | Prio | What |
|---|---|---|
| A15 | P1 | Fork [`mordesku/openwrt-tp-link-ax50`](https://github.com/mordesku/openwrt-tp-link-ax50) on the project's account: the whole build depends on one repository of a third party. Decided on 2026-12-23, still to be made |
| N4 | P1 | D12: the power supply and the heat of the PoE switch, which drops its ports several times a day |
| G1, G2 | P1 | Three cold starts and an hour of use, then 30 cold starts, one power cut each: E63 |
| G6 | P1 | The button held at power-on leads to the rescue system: E48, serial console connected |
| U7 | P1 | The key of the NAS on the i29, one fetch, then one restore ([how](guides/NAS_BACKUP.md)): E31, E8, E71, E72 |
| F5 | P2 | The logs sent to the NAS, ten minutes ([how](guides/NAS_BACKUP.md#the-logs-on-the-nas)): a restart no longer erases them. Useful for D14 and D15 |
| O1, O2 | P2 | Send the patches and the [`usteer` report](upstream/usteer-dialog-token.md) |
| W12 | P2 | Decide: is client/bridge mode out of scope? |
| A13 | P2 | Decide, before images for others: Intel's microcode of the sockets (`phy11g_ip_BE.bin`) stays in the image. Without it no socket works |
| A30 | P2 | Decide: the second addresses `169.254.29.29` and `fe80::29` are the same on every i29, and two on one network clash |
| O4 | P3 | Tenda's GPL sources: asked, no answer recorded |

## Decisions in force

Taken by the maintainer. The former ones, and those about 4.9: [history](history/ROADMAP.md#decisions-in-force).

- **Linux 6.12 only** (2026-12-21). The 4.9 system is frozen on `legacy`; no i29 is left in service on it, nothing is corrected there.
- **The i29 stays an access point** (2026-12-16): no router mode. LAN/WAN tests do not apply.
- **`/pro/` is the page of the product**, not LuCI. Its second factor protects `/pro/` only, not SSH.
- **One system and a rescue system**, not two systems. When `/overlay` cannot be mounted, the i29 stays up on default settings and says so; it does not go to the rescue.
- **Wi-Fi driver: plan A**, the port's `wave600_wifi` with our patches. [Plan B](history/WIFI_PLAN_B.md) (MaxLinear's driver) and [K6](history/K6_SECOND_KERNEL.md) (a second kernel) are out of the CI; their code stays.
- **`main` holds a test version**, not a release. The first release waits for the release criteria and for the maintainer.
- **An agent installs an image only with the maintainer present and `J1` connected.**
- **The firmware files of Tenda, Intel and MaxLinear are never published.** Each i29 gets its own with `tools/i29_wifi_fw.py`.
- **The repository is public**, and its history is not rewritten.
- **`flow_offloading_hw` stays off**: it takes routed traffic only, and the i29 is a bridge.
