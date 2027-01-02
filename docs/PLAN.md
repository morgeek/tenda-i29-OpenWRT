# The plan

The goal, the order, and **the only list of open work**. State: 2027-01-01. What runs and what is proven: [`STATUS.md`](STATUS.md). What an agent takes next: [`AGENT_NEXT.md`](AGENT_NEXT.md).

## The goal

One image that replaces the whole system of the i29 V1.0 by Linux 6.12 (OpenWrt 25.12), **better than the i29 as Tenda sells it** (maintainer, 2026-12-24), that others can install. The i29 is an access point; the router mode is in the same image, closed until its trial (F12).

**Eight objectives.** Each one is reached when its measure is read on the i29; a simulation closes nothing. All eight are for the release `v6.0.0`, what comes from OpenWrt included (maintainer, 2027-01-01). One that is not reached is written in [`STATUS.md`](STATUS.md) as a limit, with its reason, and only the maintainer accepts it. HWF = [hardware log](reference/HW_FINDINGS_2026-12-20.md), with its section.

| # | Objective | Reached when | Today | Lines |
|---|---|---|---|---|
| **1** | **The network never stops** | On one image: three times 24 h, 12 h of traffic, 100 restarts of the Wi-Fi chip. No stop, no crash of the Wi-Fi firmware, no memory that grows (R5, R8, R11, R12) | 24 h on image 15 without a crash (HWF §51). `v6.2` had been up for 1 day 19 h when it was read on 2026-12-31. The stop of 2026-12-23 never came back (D14) | W13, T257, G3, G4 |
| **2** | **It always comes back, with its settings** | 30 cold starts, the button at power-on, a factory reset, a restore from a file and from the NAS (R1, R3) | Three failed starts lead to the rescue system: proven. The rest: never tried | G1, G2, G6, A12, U7, T260 |
| **3** | **The cables at the speed of the sockets, without the processor** | By itself after each start: 900 Mb/s each way, no second below 800, less than 1 % of UDP lost at 600 Mb/s | **Reached.** `right_auto`, on by default: 931 Mb/s on average, no second under 800, nothing lost at 600 Mb/s in UDP (HWF §55) | Done |
| **4** | **The Wi-Fi as fast as Tenda's, without loss** | High-throughput Wi-Fi 6 on 5 GHz and 2.4 GHz without drops | **Accepted by the maintainer** (2026-12-29). 5 GHz at 80 MHz: 461 Mb/s from the cable, a phone at 516 down and 319 up. 2.4 GHz: 66 Mb/s (HWF §64) | Done |
| **5** | **Each part of the hardware is under control** (maintainer, 2026-12-25) | It is used and proven, or left out with its reason | 64 devices per band (127 by a choice, E92), transmit power, another country, protection against heat: done (HWF §52, §55). Left: the radar channels, the slow clock for an hour | W7, W14, S11 |
| **6** | **Each function of `/pro/` really works** | The list of [what has never run](guides/I29_TRIALS.md#what-has-never-run-there) is empty: it works, or it is corrected or hidden | Most of it passed on image 15 (HWF §52, §53). Left: what needs a phone, a button or a power cut | U1, U4, W5, W10, B4, A3, S11 |
| **7** | **Others can install it** | A person without us does it with the pages alone. The source and the licences are beside it, no file of a vendor is in it but [those decided](#decisions-in-force), and somebody else can build the same bytes (R14) | GitHub and a PC build the same bytes. The [guide](guides/FIRST_FLASH_6.12.md) and the [folder to publish](../research/kernel-6.12/README.md#the-folder-of-a-release) are written, tried by nobody else. No download yet | A16, G10, G12 |
| **8** | **Every function that Tenda's system had, but its cloud and its controller, and the ones wanted from OpenWrt** (maintainer, 2026-12-25): 802.11r, client mode, channel load, RTS threshold; router mode if the memory allows it | Each line of [the comparison](STATUS.md#compared-with-tendas-system) is proven on the i29, or taken out by the maintainer | [All of them are written](#functions-that-wait-for-their-trial); what is left is their trials | Tenda's: F4, F8, F9, W8, W11, W25, W28, W29, W31, W32. The others: F1, F2, F7, F7b, F12, W12 |

## The order

**Before everything: a defect seen on the i29.** Then as few images as possible, because each one takes two hours and a half to build (maintainer, 2026-12-31): one now, for the defects; one with every function of this page; the long runs on that one. **A function that waits for its trial is in the image, closed, and is opened on the i29 itself:** no image is built only to open it. An image is named by its version and its commit; the numbers (13 to 18.3) are those of the trials until 2026-12-28.

| Stage | What it is | It ends when |
|---|---|---|
| **1. One image of `dev` on the i29** | Done on 2027-01-01 with `026e9a6` (HWF §66; overnight soak 23 h 21 min clean, HWF §67). It held the corrections of [the audit](../CHANGELOG.md) (T262), D18 among them | Done (`E1` and `E89` passed on `2861973`, HWF §67; **D18 closed**) |
| **2. One image with every function** | **`2861973` (T265, T268) is on the i29** (HWF §67): [the list](#functions-that-wait-for-their-trial). `E1` (`0` failures after T271) and `E89` passed. Left: remaining [trials, step by step](guides/I29_TRIALS.md#in-which-order) (`E50` authenticated download, `E45`, `E87`, `E82`, *Functions on Trial*). What they show is corrected once, in one more image | Each one has passed its trial on the i29, or the maintainer has taken it out |
| **3. The long runs**, on that image, unchanged | [The release criteria](STATUS.md#release-criteria) | Each one is proven, or accepted as a limit by the maintainer |
| **4. The release `v6.0.0`** | The button, the factory reset and the restore (step 9 of the trials), G12, a full copy of the repository outside GitHub (A60), then [`tools/make_release.py`](../tools/make_release.py) | The maintainer publishes it. Then [what the work can give to others](upstream/UPSTREAMING.md), which the maintainer signs and sends |

- **A change of the packet path or of the Wi-Fi is on by default once its trial has passed,** one at a time, never before. What is on today: [`STATUS.md`](STATUS.md#what-runs).
- Nothing restarts, reloads or cuts the Wi-Fi during a watch.
- `main` follows `dev` when the CI of `dev` is green, by a pull request that the agent named by the maintainer merges (2026-12-31). The gate `round612` upgrades from the latest green build of `dev` and goes back to it, not from the image that the i29 has.

## What is left

One line for each piece of work, in one place. A line leaves this page when its proof is in the hardware log or in the CI. **Do not start a second list elsewhere.**

- **P0** blocks everything, **P1** is needed by an objective, **P2** is comfort, **P3** is optional.
- **E** numbers: the commands and what must be seen, in [`I29_TRIALS.md`](guides/I29_TRIALS.md).
- Everything on the i29 needs the maintainer's word first, and the maintainer beside it if the network is cut.
- What the lines went through until 2026-12-25: the [former list](history/PATH_TO_THE_GOAL.md). The numbers are the same.

### On the i29, each function once

An hour or two at a time, in any order, but one at a time. What the maintainer does with a phone: [the list](guides/I29_TRIALS.md#with-a-phone).

| ID | Prio | What is left | Trial |
|---|---|---|---|
| W13 | P0 | **D15:** the i29 no longer announces what stopped the firmware (`0036`, HWF §44). Left: a video call during an upload, on each band | E67 |
| W7 | P1 | Another country passed (HWF §52), and the wait of one minute on channel 36 at 160 MHz (HWF §64). Left: channel 52 for a quarter of an hour. Then `/pro/` opens the country and, on the maintainer's word, the radar channels | E66 |
| W14 | P1 | A scan of the radio during a call. The transmit power passed (HWF §52) | E73 |
| S11 | P1 | An hour at the slow clock, under traffic. `/pro/` uses it at night (*Eco*) | E19 |
| S0, S8, S4b | P1 | The matrix of speeds against Tenda's figures on one image, and the load spread over the processors | E5 |
| W5, W6 | P1 | The guest network with real devices: a phone passed on 2.4 GHz (HWF §65). Left: two phones, one on each band, that must not see each other; a tagged VLAN | E22, E45 |
| W10 | P1 | WPA2 and WPA3: counts of association, renewal of the group key | E6 |
| U1 | P1 | What nobody has used for real in `/pro/`: a key for each device, the MAC filter, the schedule at its hour, a new name for a main network, a new password, the button, the client limit. By hand: the read-only account, the address of the i29 and its gateway, IPv6, a certificate of one's own | E18, E23, E24, E26, E35, E37, E47, E87 |
| B4, B5 | P1 | Wi-Fi schedule and second factor after a power cut | E49 |
| A3 | P1 | A network that is not on the air: who says it? | E16 |
| U5, U8 | P2 | From Home Assistant: disconnect a device, the guest network, a radio on and off; block a device and restart the i29, both off at the start. The LED and the copy of the settings passed (HWF §52). And one look there: each entity, the merge of the clients, the [alerts blueprint](guides/HOME_ASSISTANT.md#7-alerts-blueprint-on-the-mqtt-sensors-i29-mqttd-no-router-change), which nobody has loaded | E30, by hand |
| W9 | P2 | Renewal of an address, a speaker or a television found by a phone. Group frames passed (HWF §52), but 2 or 3 questions of 30 for the printer have no answer from the Wi-Fi, all 30 by the cable (HWF §43): not explained | E20, E36 |
| T163, W23 | P2 | Band steering for a night with a signal that moves (`stats_period`, on by default). **`W23` (`0057`) proven on `2861973` (HWF §68):** up to `130k` `too_old` drops excluded while `iw tx failed` stays `0..245` | E79 |
| W24 | P2 | **Done (HWF §68):** `scan_param_d4=0` and `1` gave identical counts across 18 scans on `2861973` (`2` probe responses on 2.4 GHz, `1` passive DFS beacon on `5500 MHz` on 5 GHz); `0` stays default, beacons do arrive on passive scans. Check whether active 2.4 GHz scans miss distant beacons if more neighbours are expected | — |
| W15 | P2 | The phone far away: the "before" is in HWF §44, the "after" is missing | E69 |
| U4 | P2 | One look at `/pro/`: the time zone button then Save, the 802.11k neighbours typed by hand, the question before a factory reset (answer "no") | By hand |
| S15 | P3 | `copy_prepare`, on by default since image 18.2: 100 MB without a damaged byte (HWF §55). Left: a large file over ten minutes | E78 |
| S7 | P3 | An hour with `rx_csum` 1 on ordinary traffic, to widen the proof (HWF §61); the detour of `lan0`, on a test image only | E15 |
| S14 | P3 | `shortcut` 1 between the cables, for the time when `right_auto` steps aside (a tagged guest network): 583 to 654 Mb/s instead of 341 to 400 (HWF §45). An hour, then a night | E68 |

**Last, with the maintainer beside it and `J1` connected:**

| ID | Prio | What is left | Trial |
|---|---|---|---|
| G6 | P1 | The button held at power-on leads to the rescue system | E48 |
| U7 | P1 | The key of the NAS on the i29, one fetch, then one restore ([how](guides/NAS_BACKUP.md)). [The logs on the NAS](guides/NAS_BACKUP.md#the-logs-on-the-nas): written, never tried there | E31, E71, E72 |
| A12, C1 | P1 | The factory reset, and the first sign-in on a system without settings. The image must hold the Wi-Fi files ([before](guides/I29_TRIALS.md#to-install-an-image)) | E70 |
| A58 | P1 | **One file that Tenda's own page takes**, so that the first installation needs no console (maintainer, 2026-12-31). Written and passed on a virtual machine (T268): Tenda's factory system, its own web server and programs take the file, write it at the right places and restart, and i29 Pro starts. [What a power cut leaves, and what was not shown](guides/ANTIBRICK_DESIGN.md#by-the-page-of-tendas-own-system-a58): in the first 3 MiB, only the console or the network recovery of U-Boot bring the router back, and nobody checks the boot loader before. Needs an i29 that still has Tenda's system. Until then the console stays required | E110 |

### The long runs on the i29

| ID | Prio | What is left | Trial |
|---|---|---|---|
| G1, G2 | P1 | Three cold starts and an hour of use, then 30 cold starts, one power cut each | E63 |
| G3, G4 | P1 | Three times 24 h, 12 h of traffic, 100 restarts of the Wi-Fi chip, an hour with everything loaded, 15 devices on 5 GHz. With the defaults of the image | E60 to E62, E64, E65 |

### Without the router

For the agents, in this order, one branch at a time ([how](AGENT_NEXT.md)).

| ID | Prio | What is left | Done when |
|---|---|---|---|
| T257 | P0 | **The buffers lost at some restarts of the Wi-Fi chip**, with `tx_frames` raised. Two restarts of six ended in `-71` on image 18.1, with 5 and 43 buffers lost; they come back at the next reboot only (HWF §63). **A cause that explains both, and its correction (`datapath/0030`), in the simulator:** the chip frees the descriptor of a frame a moment before it gives the frame back, and stops in between. With this order the simulator gives the message of the i29, number for number. 100 restarts with 32, 2048 and 8192 frames: none lost. `tx_frames_late` is off at the start. Left: the i29, where nobody has seen that order yet; the new line of the kernel log says it at the first loss | E88, then 100 restarts on the i29 with nothing lost (E61). Then `tx_frames_late=2` in the image |
| T260 | P1 | **The update from `/pro/`, with a safe way back.** It does not work from `026e9a6` nor from the image of T265 ([D19](STATUS.md#open-defects)), corrected by T267. Written: the upload, the check, the boot guard, the end of an update that fails (T262), the warning when the rescue system is damaged, and [the present system saved as a file before each update](guides/ANTIBRICK_DESIGN.md#the-way-back-to-the-image-before-t260) (the maintainer's choice, 2026-12-31). [Passed on the virtual machine](guides/ANTIBRICK_DESIGN.md#what-was-tested-and-how) (T268): a good image, refused ones, one that does not start, the power cut at five moments of the writing, a damaged rescue system; the settings now come back also when the power goes before they are written. Left: the i29. Each update also writes `VFS: Busy inodes after unmount of jffs2` in the kernel log (HWF §40, §54): no effect seen, not looked into. No change to the guard or the rescue of units already installed | E50, once on the i29, with the maintainer's word |
| G10 | P1 | **The start of an image on the virtual machine fails from time to time in the CI** ("the main image starts with its own scripts"). Red twice on 2026-12-31, green on the same code the other times: `52896581022` stopped at "installed once more, SSH stopped", `53025630992` at "installed again, power cut in the first minute". Both are starts of a new system that takes its settings back from their copy: the console shows a normal start up to the bridge, and SSH gives no answer in 400 s. **The cause is not known.** On a PC, every start of that kind has answered: 76 with the image of `026e9a6` (T265), then 27 with two processors for three machines (T268), after 122 to 188 s. Left out by this: a slow machine (the test waits 400 s); another address (one request, always `192.168.1.1`); the shared SSH connection that T264 corrected (they answer without that correction too); and the limit of our firewall, 10 new SSH connections at once, then 6 a minute. A crowd of connections does meet that limit, the test does not: it opens one each 32 s. **The next red run says which of the four it is**, after "last answer of SSH" (T268): the key is refused, no SSH server runs, the address is not there, or the whole system is stuck, with the place where its processor is. In the first three cases the console ends with its addresses, programs, log and the counter of that limit, asked on the serial port. One lead, not tied to those starts: on this machine a program that reads or writes the flash as `/dev/mtdblockN` can stop for ever (seen twice of two in a test of T268, corrected there). Nothing that the image starts does that | The cause is written, 20 starts in a row pass |
| W33 | P3 | The survey of a channel leaves the noise out when the driver is just reading the statistics of the chip (`0059`): one whole run in five on the simulated chip (T268), **`22/36` scanned channels and `1/10` `[in use]` polls on `2861973` (HWF §68)**. Mitigated in `/pro/` `getRadioSurvey` by caching last valid `freq=noise_dbm` (T272); driver `0059` still skips `noise:` under `g6b_stats_lock` contention | The last noise is given by driver `0059` itself in that case, or it is kept as a documented limit |

### For the maintainer

| ID | Prio | To do |
|---|---|---|
| A16, G7 | P1 | **Somebody outside the project installs with the pages alone**: [the guide](guides/FIRST_FLASH_6.12.md), then [the folder of a release](../research/kernel-6.12/README.md#the-folder-of-a-release). Both are written and tried on virtual machines (T192). A binary patch of Tenda's image is not a way out: it spreads its content too ([why](history/FIRMWARE_DISTRIBUTION_SPEC.md)) |
| A60 | P1 | **The release has an image complete with the nine Wi-Fi files** ([decision](#decisions-in-force)). `make_release.py --wifi FACTORY.bin` makes it and puts the licence beside it. Before it is published: a full copy of the repository somewhere else than GitHub (`git clone --mirror`), which is the only place where all of it is today. It does not open the page of Tenda's system: that is A58 |
| A61 | P2 | **A second i29, or not?** Two trials need it: the walk from one i29 to another during a call (E103, for F1, which is obligatory) and the other i29s on one page (E121, for F7). With one i29 only, F1 is tried between its two bands, and F7 reads itself: the maintainer then says whether that is enough for `v6.0.0` |
| N4 | P3 | `lan1`, the cable of the Mac, was lost five times for 4 to 5 s, never explained (HWF §32, §39, §42, §47). To read again with another cable |
| O1, O2 | P2 | Send the [patches](upstream/patches/README.md) and the [`usteer` report](upstream/usteer-dialog-token.md) |
| O4 | P3 | Tenda's GPL sources: asked, no answer recorded |

**Last of all, on the files of the release:**

| ID | Prio | What is left | Done when |
|---|---|---|---|
| G12 | P1 | **Before the release, by hand**, three tests that the CI does not run; the last two need Tenda's file, which cannot be there: [`test_install_vm.py`](../research/kernel-6.12/antibrick/test_install_vm.py), [`test_install_tenda_vm.py`](../research/kernel-6.12/antibrick/test_install_tenda_vm.py), [`test_way_back_vm.py`](../research/kernel-6.12/antibrick/test_way_back_vm.py) | They pass on the files of the release candidate, with their last lines in its pull request |

### Functions that wait for their trial

**All before the release** (maintainer, 2026-12-31 for what Tenda's system does, 2027-01-01 for the rest): every function is written and in one image, off or closed at the start, and [is opened on the i29 itself](#the-order) for its trial. Nothing is left to write here; what a trial shows is corrected, and a function is then open for all.

| ID | Prio | What is left | Done when |
|---|---|---|---|
| W25 | P1 | **The RTS threshold.** The driver keeps it since `0068`, `/pro/` has its field, closed until the trial; a line in `/etc/i29pro_trials.conf` opens it on one i29, without another image. Part 1 (`iw phy set rts 500 -> off` on both bands, `0` errors) passed on `2861973` (HWF §68) | E86, then open for all |
| F9 | P1 | **The network mode.** Written (`0071`, T265), closed in `/pro/` until its trial: seven modes on 2.4 GHz, with 802.11b or without, four on 5 GHz. WMM can be off in a mode without Wi-Fi 4, 5 and 6 only. At the start the devices of 802.11b are refused, as OpenWrt does; Tenda's system takes them. **The time between two keys of a network** has its field, open for all: a day at the start, as OpenWrt. What Tenda's pages hide or show without an effect is not due: [the comparison](STATUS.md#compared-with-tendas-system) | E91, then open for all; E6 for the keys |
| W31 | P1 | **More networks for each band**, 7 on 2.4 GHz and 4 on 5 GHz as on Tenda's page. Written (T265), closed in `/pro/` until its trial: *Add a network*, *Remove*, and for each one what the guest network has (key, isolation, VLAN, filter). On the whole simulated system a client joined all eleven, and the nine more took less than 1 MB. The guest switch of Home Assistant and the button act on the guest network only; the schedule *Guest / IoT* on all but the main ones | E93, then open for all |
| W32 | P1 | **Limits of speed for each network and for each of its devices, both ways.** Written (T265), in the card of each network, open for all: no limit at the start, as with Tenda. `cake` shares what goes to the devices of a network; the three other limits are `nftables` rules on its Wi-Fi interface, so the switch goes on by itself between the cables. In a container, on real frames, the speed is the one that was asked for to 5 %. The image needs `kmod-nft-netdev` for it | E94 |
| W29 | P1 | **A VLAN for each network, and tagged frames on the cables.** Corrected in the driver (`datapath/0031`, T265), after the port (`25029e5`, alpha 10, tried there on an AX50): the switch looks its table up by the number of the VLAN, ours was written by place. Nothing changes for who has no VLAN: the same registers, on the simulated switch | E90 |
| F4, F11 | P1 | The automatic channel at night (`i29-auto-channel`). **Written again** (T265): the former one read the loads without a scan, so it knew only the channel in use, and it gave up as soon as one device was connected: it could never change anything. Now five scans and their average, the networks of the neighbours, not while somebody uses the band, back to the former channel if the new one does not start. Off, and `/pro/` hides its box (`caps.night_channel`). While a scan finds one network only (W24), the load alone decides | E96: it chooses a better channel than the one it leaves |
| F8 | P1 | *Connection Watch* that acts, as Tenda's uplink check did: the Wi-Fi off while neither address answers, or one restart of the i29. **Written** (T265); an alert only at the start. Never before an address has answered, so that a wrong one does not leave the house without Wi-Fi. The former choice, "reload the Wi-Fi" (T205), did nothing: netifd restarts nothing when no setting has changed | E95 on the i29 |
| W11 | P1 | **U-APSD, radio tuning, RADIUS.** On simulated radios (T265, `tests/vm/wifi612_vm.py --settings`) a client receives each value of the tuning, and joins a network by a name and a password. U-APSD had no effect on the i29: written in the driver (`0074`), closed until its trial. WMM goes with E91 | E97, E98 |
| W28 | P1 | **Another channel without a cut** (maintainer, 2027-01-01: wanted so that nobody notices). Written (`0075`, `0076`, T268): the devices are told first and follow the i29, at the same width; a change of width still restarts the network. Closed until its trial. On simulated radios and with the false chip a client follows both ways without a disconnection. Needed by the radar channels too, to leave one without losing the devices | E99, then open for all |
| W8 | P2 | **127 devices per band, as Tenda's system takes.** Written (`0072`, T265): a choice in `/pro/`, *Wi-Fi*, 64 or 127, with what it costs beside it. 64 at the start. On the simulated system with 127 devices on each band the memory available stays the same, about 42 MB of 128, `hostapd` takes 0.2 MB more, and all of them come back after three restarts of the Wi-Fi | E92, with the memory of the i29 |
| W22 | P2 | The driver finds the client of a frame by its address instead of reading its table from the start (`address_first`, T268), off at the start. The gain is small with few devices | E101: `net_bench.sh` off, on, off |

**Wanted from OpenWrt.** F1 is obligatory ([decision](#decisions-in-force)): it does not leave this list without its proof on the i29.

| ID | Prio | What is left | Done when |
|---|---|---|---|
| F1 | P1 | **802.11r, between the bands and between two i29** ([what was studied](history/FEATURES_6.12_PLAN.md#f1-fast-roaming-between-access-points-80211r-k-v)). It is in `/pro/`, with WPA2, off at the start. On a virtual machine a phone walks between two i29 (`tests/vm/wifi612_vm.py --roaming`). One i29 is enough to begin: from one band to the other | E103 |
| F2 | P1 | [Isolated IoT network](history/FEATURES_6.12_PLAN.md#f2-isolated-iot-network), **by the filter of the i29 only** ([decision](#decisions-in-force)): *Block Home LAN*, up to four addresses stay reachable. Written and tried in a container, and the cables keep their speed. Left: real devices | E104: Home Assistant and the broker answer, nothing else of the home does, and `right_auto` says `on` all along |
| W12 | P2 | Client mode: the i29 joins another access point. **Not a function of Tenda's i29**: its system has neither the page nor the program, they are for other models (read, T265). Wanted all the same, for `v6.0.0` (maintainer, 2027-01-01). **In the driver** (T268, `0078` with `datapath/0032`): the messages are those of Intel's driver of the same generation, simulated with the real `wpa_supplicant`; [what it does, and its limits](../research/kernel-6.12/wave600-gen6b/README.md#client-mode-0078). Off as long as no network of the settings has the mode `sta`. In `/pro/`, the third mode of the wizard, closed until its trial ([what it does](guides/OPENWRT_PACKAGES_AND_ROUTER.md#4-router-mode-f12-client-mode-w12)). Left: whether the firmware of the i29 takes it | E130 |
| F7b | P2 | SNMP: OpenWrt's `mini_snmpd`, read only, v2c (this program has no v3), off and without a community at the start. 29 KB of the flash, 1.3 MB of memory while it runs. In the image and in `/pro/`, closed until its trial; read from another machine in a container (`snmp612_it.sh`). **Not a function of Tenda's i29** either (read, T265) | E120 |
| F3 | P2 | The Wi-Fi of a device over seven days: its time on each band, its signal, why it left. In *Clients*, *Details*, and for Home Assistant (T268) | E105 |
| F6 | P2 | A schedule, a limit and a QR code for each network, guest networks included: with W31 and W32 | E26 and E94 on a guest network, a phone that joins with the QR code |
| F7 | P2 | The [other i29s of the owner](history/FLEET_TLS_PINNING_DESIGN.md) on one page: their state, read over HTTPS by `i29acme` with the mbedTLS of the image, after a check of the key of each one; a pairing code carries address, key and token. 19 KB of the flash. Let's Encrypt comes with it. Closed until their trials; two OpenWrt systems in containers (`fleet612_it.sh`). **Left out:** settings sent from one i29 to another (the backup of one is restored on the other) | E121, E122 |
| F10 | P2 | OpenWrt's packages on the i29: [what installs, its room, and the kernel modules of our build](guides/OPENWRT_PACKAGES_AND_ROUTER.md#1-openwrt-2512-packages-apk). Tried on a virtual machine with the image of the CI. `bpf()` stays off: with it the kernel is 36 KB over its 2 MiB. Left: a module of the first build that keeps them | E123 |
| F12 | P1 | **Router mode**, and back, without losing a setting (maintainer, 2027-01-01): each mode keeps its own network settings beside the Wi-Fi, which is common to both, and a switch that nobody confirms goes back by itself. In the wizard of `/pro/` and in *Network*, *Operating mode*. On a virtual machine, a power cut before and after the *Confirm*. Between containers with a box, the i29 and a computer: both ways, DHCP, PPPoE, IPv6, the firewall ([what it does](guides/OPENWRT_PACKAGES_AND_ROUTER.md)). Left: a real WAN, the speed and the memory under load, which `tools/f12_router_bench.sh` reads. The hardware table for routed traffic stays off | E100 |
| S9 | P3 | [What the hardware could do](history/HARDWARE_READINGS_2026-12-22.md#what-the-hardware-could-do-next). **Beam forming** on 5 GHz: in the driver (`0077`), closed until its trial. **160 MHz:** opened with the radar channels (E66). **Presence by room:** the devices of each i29, for Home Assistant, are there; listening to the phones that only pass by is left out, for the privacy of the neighbours. **Priorities by the chip:** not needed, the limits of W32 do it | E102, E66 |

## Decisions in force

Taken by the maintainer. The former ones, and those about 4.9: [history](history/ROADMAP.md#decisions-in-force).

- **Linux 6.12 only** (2026-12-21). The 4.9 system is frozen on `legacy`; no i29 is left in service on it, nothing is corrected there.
- **Everything on this page is for `v6.0.0`, written or ready to be tried; what is left to do is the user's** (2027-01-01). Nothing waits for "after the release" any more.
- **In the end, at least all that Tenda's system did must be there and really work: it is obligatory** (2026-12-25). Shown in `/pro/` or simulated is not enough. The list, with what is missing: [the comparison](STATUS.md#compared-with-tendas-system).
  **Before the release `v6.0.0`, not after it** (2026-12-31): the advanced settings too, the RTS threshold among them.
- **Tenda's cloud and Tenda's controller are forbidden** (2026-12-25), not only left out.
- **From OpenWrt, wanted as well** (2026-12-25): fast roaming 802.11r (F1), client mode (W12), the measure of how busy the channels are (F11), the RTS threshold (W25).
- **Router mode is wanted if the memory is better managed first** (2026-12-25; until then: access point only, since 2026-12-16). 128 MiB may be too tight: F12 measures. Since 2027-01-01: written, and one goes from a mode to another without losing a setting. LAN/WAN tests apply to that mode only.
- **`/pro/` is the page of the product**, not LuCI. Its second factor protects `/pro/` only, not SSH.
- **Several networks for each band, as many as Tenda's page has**: they belong to the parity asked for on 2026-12-31 (W31). Until then they were not needed for the first release (2026-12-23).
- **One system and a rescue system**, not two systems. When `/overlay` cannot be mounted, the i29 stays up on default settings and says so; it does not go to the rescue.
- **Wi-Fi driver: plan A**, the port's `wave600_wifi` with our patches. [Plan B](history/WIFI_PLAN_B.md) (MaxLinear's driver) and [K6](history/K6_SECOND_KERNEL.md) (a second kernel) are out of the CI; their code stays.
- **`main` holds the code of the next release**, every check of the CI green. It is tried on the i29 when the release comes out, not before each merge (maintainer, 2026-12-31). The first release waits for the release criteria and for the maintainer.
- **An agent installs an image only with the maintainer's explicit word for that commit** (via `sysupgrade` / `/pro/` once CI is green; `J1` is no longer required on a guarded 6.12 i29).
- **The firmware files of Tenda, Intel and MaxLinear are never published, but ten.** Intel's microcode of the two sockets, `phy11g_ip_BE.bin` (A13, 2026-12-25), stays in the images, in the rescue system and in the source archive: without it no socket works. **The nine Wi-Fi files of the i29** (A60, 2026-12-31), without which there is no Wi-Fi on Linux 6.12, go in one image, with Intel's licence beside it. The image without them stays beside it: its source gives the same bytes. [`tools/make_release.py`](../tools/make_release.py) knows the ten by their checksums and refuses any other. They are never in Git nor in an image of the CI, and nothing else of Tenda's is published. The maintainer alone publishes.
- **One exception, the releases `v1.0.0` and `v3.0.0`** (maintainer, 2026-12-31): the modified images of Tenda's system stay published there. `v1.0.0` opens the way to the first installation. No other release takes such a file.
- **No image is kept as a way back** (maintainer, 2026-12-31). An older one is built again from its commit.
- **Cutting the guests off from the LAN is an option**, switched on or off by the person who runs the i29 (maintainer, 2026-12-31). Off is not a defect.
- **64 devices per band at the start, 127 for who chooses it in `/pro/`**, where the consequences are written (2026-12-31).
- **A change of channel must not be noticed** (2027-01-01; until then a short cut was accepted): W28. Objective 3 is reached as it was measured, without a night of watching.
- **The first installation needs the serial console** (2026-12-31), unless A58 is proven one day.
- **`v6.2` to `v6.60` are names of trials** (2026-12-31). The first version for others is `v6.0.0`.
- **Connected objects: the filter of the i29, no VLAN** (2026-12-31). A VLAN would take the cables from 930 to about 400 Mb/s for everybody.
- **`/pro/` hides what cannot be trusted yet** (2026-12-31): the automatic channel at night (F4), the fleet (F7).
- **An `SPDX` line in each new file, not in the old ones** (2026-12-31). A patch gets its `Subject:` line when it is sent (O1).
- **The repository is public**, and its history is not rewritten. The checksums and the places of the speed tests that the pages already hold stay (2026-12-31).
- **The second addresses are the same on every i29, on purpose** (2026-12-31): `169.254.29.29` and `fe80::29` are written in the guide, to reach an i29 that has no other. [What to do with two of them](guides/FIRST_FLASH_6.12.md#7-first-start).
- **The changes of the port are read at each of its versions** (2026-12-31): [what was read](../research/kernel-6.12/README.md#what-the-port-has-changed-since-our-commit).
- **`flow_offloading_hw` stays off**: it takes routed traffic only, and the i29 is a bridge.
- **The boot guard and the rescue system of an i29 already installed are not replaced** (2026-12-26): a new version goes to new installations only.
- **Protection against heat: accepted as tried on a virtual machine** (2026-12-26). Nobody heats an i29 to 120 °C on purpose. The radios are turned down at 110 °C and off at 120, the processor goes to 150 MHz at 115, and the i29 restarts at 125.
- **WEP and TKIP are not offered** (2026-12-26): broken for years.
- **GRO stays off on the sockets**: it helps only what the i29 itself downloads, and costs 5 to 6 % from the cable to a Wi-Fi 6 device (T231, T236).
- **Closed by the maintainer on 2026-12-29:** D7, D13, D14 and D17, and the speed test as a gate of the release. `short_path` stays at 0.
