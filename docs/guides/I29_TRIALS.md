# What has never run on the i29, and how to try it

A part of this system has only been read, simulated or run on a virtual machine. This page says which part, and gives the trial of each thing: the commands, what must be seen, what it cuts. Which image the i29 has: [`STATUS.md`](../STATUS.md#what-runs).

- **It is not a list of work.** What is left, in what order and with what priority: [`PLAN.md`](../PLAN.md#what-is-left). Each trial names its line there.
- **After a trial:** the result goes in the [hardware log](../reference/HW_FINDINGS_2026-12-20.md) (HWF) with the commit of the image, its line leaves `PLAN.md`, `STATUS.md` says the new state, and the trial leaves this page. The numbers are not used again: a trial that is missing here has passed, its result is in the hardware log.

## Rules

1. **One change at a time**, and [`first_checks.sh`](../../tools/hwtest/first_checks.sh) (E1) before and after each trial. Put every setting back, and look that it is back.
2. Announce what cuts the network. For the cables and the Wi-Fi driver: `J1` connected, and somebody beside the i29.
3. **A switch is measured off, on, and off again.** A gain counts only if it goes away when the switch goes off.
4. Before and after: `dmesg | grep -cE 'APP_FATAL|RECOVERY'`. The number must not move.
5. **Stop** if the network stops, if a device cannot come back, or if that number moves: put the switch back, keep `logread` and `dmesg`, write it down, and do not go on to the next.
6. **What is in the image but closed** is opened on the i29 itself, in `/pro/`, *System & Startup*, *Functions on Trial*: one button for each, with what to do and what must be seen. By SSH the same: its name on a line of `/etc/i29pro_trials.conf` (`echo rts >> /etc/i29pro_trials.conf`). An upgrade keeps the file; without it, all is closed again. The names: `csa` (E99), `rts` (E86), `modes` (E91), `networks` (E93), `snmp` (E120), `fleet` (E121), `acme` (E122), `client` (E130), `night_channel` (E96), `radar` (E66); three are parameters of the driver, in `/etc/modules.d/60-wave600-wifi`: `uapsd=1` (E97) and `beamforming=1` (E102), which need a restart, and `address_first=1` (E101).
7. A switch typed by hand is in memory only: a restart puts back the default of the image, which is on for those that have passed ([the list](../STATUS.md#what-runs), in `/etc/init.d/i29-net-tune` and `/etc/modules.conf`). A new one that brings a gain stays on alone for an hour, then for a night, before the next one. It becomes the default by a commit of its own, not before.
8. No address, network name or key in what is published.

## In which order

After the installation (E50). The agent is the one beside the i29, on its network, with the maintainer's word for the trials of that day; the rest is done in `/pro/` and with a phone. Each step can wait for another day, and each trial can be left out: what it opens then stays closed.

| Step | Who | Which trials, in this order | What the house notices |
|---|---|---|---|
| **1. The day of the installation** | The agent | E1, E50, E89, E82 | The four minutes of the installation; the Wi-Fi, 5 s twice |
| **2. The same day, in the background** | The agent, a computer on the cable | E5, E51, E68, E78, E101, E85, E120, E123, E16 | Nothing; for E16, the guests of 2.4 GHz for a quarter of an hour |
| **3. An hour with a phone, nothing to open** | The maintainer | E45, E22, E20, E36, E67, E73, E69, E37, E35, E23, E24, E87 | The Wi-Fi, some seconds at each change of a network |
| **4. An hour with the card *Functions on Trial*** | The maintainer | In the order of the card: E99 first, then E93 with E94 and E104, E91, E86. Then U-APSD and beam forming opened together, **one restart**, E97, E102 | The band, some seconds at each change; one restart |
| **5. Nights and days that go by** | Nobody | E2 first, a day with the defaults of the image and nothing else. Then E96, E79, E26, E92, E105, E19, E15; E49 in the last night | Nothing; for E49, a power cut at night |
| **6. When nobody needs the network** | The maintainer, `J1` connected, the agent | E66, E88, E95, E6, E18, E47, E98, E90, E100, E130 | Cuts of some minutes, one restart or two |
| **7. With something more** | The maintainer | A second i29: E103, E121. A domain at Cloudflare: E122. Home Assistant: E30. The NAS: E31. An i29 that still has Tenda's system, with the console: E110 | Nothing |
| **8. The long runs**, on the image that will be released | Nobody | [E60 to E65](#the-long-runs) | The last three |
| **9. Last** | The maintainer, `J1` connected | [E48, E70 to E72](#last) | The whole i29, half an hour |

**E7 has no step:** it is what to read if the network stops by itself. Until the completed image is installed (step 1), nobody presses the button of the i29 for 5 s: [why](../STATUS.md#what-runs).

**To hold a device on 2.4 GHz:** both bands have the same name, and `usteer` invites to 5 GHz a device heard at -60 dBm or better. Stop `usteer`, and refuse this one device on 5 GHz for 33 minutes: `ubus call hostapd.phy1-ap0 del_client`, with `ban_time` 2000000
(milliseconds; **2400000 is ignored without an error**, check with `list_bans`). Check its band before each figure. Afterwards start `usteer` again; the refusal ends by itself.

## What has never run there

| Function | Seen on the i29 until now | Trial |
|---|---|---|
| **Wi-Fi** | | |
| Guest networks on both bands | A phone on the one of 2.4 GHz: the Internet, and the LAN blocked (HWF §65). Two phones that must not see each other: nothing. *Local only*: its rules on a virtual machine | E22, E45 |
| New name or passphrase of a main network | On the air, nobody joined with it | E37 |
| Several passwords for one network | Written and taken away (HWF §53); nobody joined with one | E23 |
| MAC filter | Nothing. Disconnect and pause passed (HWF §52) | E24 |
| Wi-Fi schedule | Its command, not its hour | E26; with a power cut E49 |
| Client limit, weak signals | In the configuration of `hostapd`; nobody refused nor disconnected | E18 |
| Band steering over a night, with a signal that moves | 79 minutes without a needless move (HWF §41), with a signal that did not move | E79 |
| Scan of the radio during a call | A scan with 15 devices connected, nobody lost (HWF §65) | E73 |
| Scan that finds the neighbours | One network only, before the longer wait of `0058` (W24) | E85 |
| RTS threshold | Nothing. `/pro/` hides it | E86 |
| A change of channel that the devices follow (CSA) | Nothing. Without it they lose the Wi-Fi for some seconds | E99 |
| Network mode, devices of 802.11b, WMM off | Nothing. `/pro/` hides them | E91 |
| More than two networks on a band | Two on 2.4 GHz (HWF §65). `/pro/` offers no third one | E93 |
| Speed limits of a network and of each device | The former one, for a whole band, was set and read back (HWF, E34); no speed measured under it | E94 |
| More than 64 devices on a band | 18 devices in all (HWF §43). The choice of 127 is in `/pro/` | E92 |
| Radar channels (52 to 140) | The wait of a minute on channel 36 at 160 MHz (HWF §64). Channel 52: nothing. `/pro/` refuses them, and 160 MHz | E66 |
| A Wi-Fi 6 device that sends voice, video and files at once | The firmware stopped once, probably for that (D15). Since image 15 the i29 no longer announces it (HWF §44) | E67 |
| Printing | Passed (2026-12-24). A speaker or a television found by a phone, renewal of an address: nothing | E20, E36 |
| Renewal of the group key, counts of associations | Never counted | E6 |
| 100 restarts of the Wi-Fi chip | 13 in a row on image 15, ten of them during a reload: the devices came back each time, but 89 buffers of the switch did not (HWF §53). With `tx_frames`, most come back; two restarts of six lost some (T257, §63) | E82, E61 |
| **Cables and packet path** | | |
| `right_auto` in turns, over days | 931 Mb/s on average, no second under 800 (HWF §55). On by default since; never watched on purpose for a night | E60 |
| Frames between two cables that skip the bridge (`shortcut`) | 583 to 654 Mb/s, some minutes (HWF §45) | E68 |
| The guard that restarts the i29 when the network has stopped | It reads, it has never had to act | None: E7 says what to read if it acts |
| **System** | | |
| Reset button: short press, held at power-on, 5 s | Nothing on 6.12 | E47, E48, E70 |
| Factory reset, first sign-in without a password | Nothing. The Wi-Fi files are in the image itself since image 15 (HWF §44) | E70 |
| Restore of the settings: from a file, from the copy outside `/overlay` | The copy is written and can be read; never put back | E71, E72 |
| Alert when a network is not on the air | Only the alert of the connection watch | E16 |
| Slow clock under traffic for an hour | The three clocks, for some seconds; the Eco hours since image 18 | E19 |
| Restart when a processor is stuck, or at 125 °C; Wi-Fi off at 120 °C | Nothing | **Never provoked:** E1 reads that the protection is there |
| **`/pro/` and links** | | |
| A new password | Nothing | E35 |
| Read-only account, address of the i29 and its gateway, IPv6, a certificate of one's own, 802.11k neighbours typed by hand | Nothing | By hand (U1, U4) |
| *Connection Watch* that acts | Off. It has warned on the i29 (HWF, E34), it has never had to act | E95 |
| Automatic channel at night (hidden) | Off. Nothing: until T265 it could not work | E96 |
| U-APSD (`uapsd` of the driver) | Off. It has never been announced on the i29 | E97 |
| 802.11r, between two i29 | It is there, off. Nothing. On simulated radios a phone walks from one to the other without a pause that is heard | E103 |
| Beam forming on 5 GHz (`beamforming` of the driver) | Nothing: the driver told the chip not to | E102 |
| A network for the smart devices, which reach two addresses of the home only | The filter on the guest network (HWF §65) | E104 |
| The Wi-Fi of a device over seven days | Nothing: an image of T268 | E105 |
| Home Assistant: disconnect a device, the guest network | The connection, the values, the LED and the copy of the settings passed (HWF §41, §52) | E30 |
| Settings fetched by the NAS | The export alone (HWF §52). The logs sent to the NAS: nothing | E31 |
| SNMP (hidden) | Nothing | E120 |
| Several i29 on one page (hidden) | Nothing | E121: an i29 reads itself, then a second one |
| A certificate of Let's Encrypt (hidden) | Nothing | E122 |
| A package of OpenWrt | The list, its signature (HWF §55) | E123 |

Never tried either, and **not to be tried yet**: see [Not yet](#not-yet).

## With each new image

In this order, on the maintainer's word for that commit. The result is one section of the hardware log.

| # | What | Must be seen | Line |
|---|---|---|---|
| **E1** | Before the installation, ten minutes after it, and after the last line of this table, below | `== 0 failure(s)`. The commit is the one of the CI | R12, R15 |
| **E50** | The installation, from `/pro/` (*System & Startup*, *Firmware Upgrade & Factory Reset*). By SSH: [below](#to-install-an-image), **the only way from `026e9a6` and from `fa05d43`** ([D19](../STATUS.md#open-defects)) | The settings, the networks and the links are as before. With T260 in the image, ten minutes later: `cat /tmp/i29_rescue.state` begins with `good`; and *Save the present system* gives a file with the SHA-256 of the image just installed. Note how long it takes: under 60 s | R15, T260 |
| **E89** | D18: the copy of the settings outside `/overlay` follows a change, below | A new copy, ten minutes after a change | D18, U7 |
| **E45** | Two phones, one on the guest network of each band, *Block Home LAN* on. Then the Wi-Fi restarted (*Apply* on the same form), and the same again | Both have the Internet. Neither reaches the other, nor a device of the house. `right_auto` says `on` all along: only a VLAN ID makes it wait | W5, W6 |
| **E87** | `/pro/`, *Wi-Fi*, *Edit* on *Main 5 GHz*, *Band*: *Both bands*, *Max Clients* 60, *Apply*, then *Confirm* once. The way back: do not confirm, or 64 in the same card | The Wi-Fi goes away once, not twice. *Edit* shows 60 on each band, and the names and passphrases are as before | U1 |
| **E82** | Two restarts of the Wi-Fi chip with the defaults of the image, below. The Wi-Fi is cut for 5 s each time. `J1` recorded | Both come back with the devices. The i29 does not stop. `lost=` counts what T257 loses | T257, R8 |

**E1.** It prints no address and no name:

```sh
ssh root@ROUTER 'sh -s' < tools/hwtest/first_checks.sh
ssh root@ROUTER 'cat /usr/share/i29-pro/commit'                  # the commit of the image, as /pro/ shows it (T262)
```

In PowerShell, which refuses `<`, the first command becomes two, from the folder of the repository:

```sh
scp -O tools/hwtest/first_checks.sh root@ROUTER:/tmp/
ssh root@ROUTER "cat /usr/share/i29-pro/commit; echo; sh /tmp/first_checks.sh"
```

The last line of `first_checks.sh` must be `== 0 failure(s)`. It also says `TAKE CARE` as long as the Wi-Fi files are in `/overlay` only (C1).

**E89.** Note the date of the newest copy, change something without effect in `/pro/` (the brightness of the LED), wait ten minutes, and read again. Do it twice: the first copy of `i29prod` was made even with D18, not the second.

```sh
ssh root@ROUTER 'i29-cfgbackup status; i29-state status'         # number, date and size of the newest copy; 0 attempt(s) not confirmed
```

At night, *System* shows the profile *Eco* from 23:00 to 07:00, and the usual one in the day.

**E82.** The driver gives the buffers of the chip back to the switch at each restart. Twice, five minutes apart, nobody in a call:

```sh
ssh root@ROUTER 'cat > /tmp/recoveries.sh' < tools/hwtest/recoveries.sh
ssh root@ROUTER 'grep ^tx_frames $(find /sys -name dc_diag)'             # param=2048 told=2048, and the numbers before
ssh root@ROUTER '(trap "" HUP; sh /tmp/recoveries.sh 1 > /tmp/recoveries.log 2>&1 < /dev/null &)'
ssh root@ROUTER 'tail -n 5 /tmp/recoveries.log'                          # until "== end"
ssh root@ROUTER 'grep ^tx_frames $(find /sys -name dc_diag); dmesg | grep -c "are lost for the switch"'
```

`lost` above 0 is the known defect: `/pro/` shows the number and the health guard says it once. Write it down with `held`, `free` and `back`, and with the line `step 3: out=` of `dmesg` (E88). A restart of the i29 gives them back. If the i29 stops, the last line of `J1`, `restart, step N`, says where.

## On any image, nothing is cut

The tools are in `tools/hwtest/`: update the repository on the computer first. `ROUTER` is the address of the i29.

| # | What | Line |
|---|---|---|
| **E2** | **24 h**, the night included, with the defaults of the image | G3, R5, R12, R13 |
| **E5** | **The speed of the paths**, below | S0, S8, R10 |
| **E7** | **If the network stops again** (D14), below | D14 |
| **E51** | The count of what `lan0` sends: a tool for E68 and E78, below | S14, S15 |
| **E67** | A video call during an upload, below | W13 |
| **E68** | The shortcut between two cables, below | S14 |
| **E69** | A phone far from the i29 sends and receives, below. The "before" is in HWF §44 | W15 |
| **E73** | A scan during a call, below | W14 |
| **E78** | A large file through `copy_prepare`, below | S15 |
| **E79** | The signal of a phone that walks away while it downloads, and the failed frames of a device that does nothing, below | T163, W23 |
| **E85** | A scan with the byte of Intel's driver, below | W24 |
| **E120** | SNMP, below. An image with `mini_snmpd` | F7b |
| **E121** | The other i29s, below. An image with `i29-acme`. One i29 is enough to begin | F7 |
| **E122** | A certificate of Let's Encrypt, below. The same image, and a name of your own whose DNS is at Cloudflare | F7 |
| **E123** | A package of OpenWrt and a kernel module of our build, below | F10 |

**E2.** One line every five minutes, kept by the computer. The computer must not go to sleep (`caffeinate -i` in front, on a Mac):

```sh
ssh root@ROUTER 'sh -s 43200' < tools/hwtest/run_log.sh | tee night.txt      # 12 h; 86400 for 24 h
sh tools/hwtest/run_log.sh summary night.txt                                 # at any time, on the computer
```

Five `PASS`: no restart, no missing line, no crash of the Wi-Fi firmware, no kernel warning, no network stop. `pieces used in the switches` must come back down after each load. If the network stops, `night.txt` has everything until then.

**E5.** A Linux machine on the `lan0` side runs `iperf3 -s` (on the NAS: `docker run --rm --network host networkstatic/iperf3 -s`). From a phone or a laptop at 2 m on 5 GHz, then on 2.4 GHz, then from both bands
at once: 30 s each way, twice. The load of the i29 is read at the same time:

```sh
ssh root@ROUTER 'sh -s 40 5ghz-to-lan0' < tools/hwtest/path_load.sh &
sleep 3; iperf3 -c SERVER -t 30         # and with -R for the other way
ssh root@ROUTER 'sh -s 40 numbered-udp' < tools/hwtest/path_load.sh &
sleep 3; iperf3 -c SERVER -t 30 -R -u -b 100M -l 1400      # on the Wi-Fi: lost and out of order must stay at 0 or close
```

Between the cables: 929 to 941 Mb/s with `right_auto`, the default (§45, §55). With `right_auto` off, 400 to 407 each way, 84 frames of 803,698 lost at 300 Mb/s in UDP (§40). To compare: Tenda's system gives 439 to 550 Mb/s from the Internet to 5 GHz with 15 to 18 % of the processor.

**E7.** The image watches once a minute. When nothing has left by a plugged cable for two minutes, it keeps the reading in `/etc/i29_net_stall.txt`. If the gateway does not answer either, it restarts the i29, but never in
its first hour. **After a restart that nobody asked for, copy this file before anything else:**

```sh
ssh root@ROUTER 'cat /etc/i29_net_stall.txt' > stall.txt         # holds lines of the log: read it before you publish it
```

If the network is gone and the i29 has not restarted after five minutes: `i29-net-watch` on the serial console, then a restart.

**E51.** Two wired computers, `iperf3 -s` on the `lan0` side. From the `lan1` side:

```sh
ssh root@ROUTER 'sh -s 40 "lan1 to lan0"' < tools/hwtest/frame_losses.sh &
sleep 3; iperf3 -c SERVER -t 30
```

`out by lan0: Linux, in and out of the queue, socket` gives four numbers. They must be equal within a few hundred. If the line says `this image does not count`, or if the fourth is far from the third, the new count is wrong: keep
`cat /sys/bus/platform/drivers/grx500-datapath/*/losses`, read twice.

**E67.** First on the i29. It cuts nothing. (Image 14, which stopped, said `0x7001128a11c4` and `Multi-TID Aggregation Support: 7`.)

```sh
for p in phy0 phy1; do iw phy $p info | grep -E 'HE MAC|Multi-TID'; done
dmesg | grep -c APP_FATAL                      # note the number
```

It must say `HE MAC Capabilities (0x000112801040)` for each band, and nothing else. Then a phone with Wi-Fi 6 makes a video call of ten minutes while it sends photos or a film to a site, on 2.4 GHz, then on 5 GHz: that is voice, video and normal traffic at once. `dmesg | grep -c APP_FATAL` must give the same number before
and after.

**E68.** After E51, whose count it needs. Two wired computers, one on each side, and `iperf3 -c SERVER -t 600` between them. First the commands of
[step 8](../reference/HARDWARE_MAX_6.12.md#test-on-the-i29), then the figures, about two minutes, everything goes back to 0 at the end:

```sh
ssh root@ROUTER 'cat > /tmp/net_bench.sh' < tools/hwtest/net_bench.sh
ssh root@ROUTER sh /tmp/net_bench.sh -t 15 -r 2 -c '"base cut"'
ssh root@ROUTER cat /tmp/net_bench.txt
```

`us0` of `cut` is about half of `base`, and `shortcut, round 1` says `open=2`. Then, with `echo 1` still on, a laptop on `lan1` loads a film, its cable is pulled and it goes on over the Wi-Fi: it must have its network back as
quickly as with 0. `frame_losses.sh` (E51) must find nothing missing. Only then an hour with 1, somebody beside the i29. **Mode 2 (`cutall`) waits for D14**, like `short_path` 3.

**E69.** The same phone, at the same place as in HWF §44. Choose the place on 5 GHz, where the i29 hears the phone at -70 to -78 dBm, and leave the phone there:

```sh
iw dev phy1-ap0 station dump | grep 'signal:'
```

Three times `iperf3 -c SERVER -t 20 -P 4` on the phone (it sends), three times with `-R` (it receives). The same on 2.4 GHz. What counts is the sending, on both bands: as fast as before, or faster. Slower in all three: write it down.

**E73.** A phone in a call over the Wi-Fi of the band, two metres from the i29. One band, then the other:

```sh
dmesg | grep -c APP_FATAL                                  # note the number
time iw dev phy1-ap0 scan ap-force | grep -c '^BSS'        # about 10 s on phy1-ap0, 4 s on phy0-ap0
dmesg | grep -c APP_FATAL                                  # the same number as before
```

The call goes on; before T168 it had a hole of four seconds on 5 GHz.

**E78.** `copy_prepare` is 2 by default. Copy a file of some GB from one wired computer to the other for ten minutes, with `right_auto` off so that the frames go through the processors. The checksum must be the same on both, and
`netstat -s | grep -i -E 'bad|checksum'` on the computer that receives must not rise. Then the same towards a phone on 5 GHz.

```sh
f=$(ls /sys/bus/platform/drivers/grx500-dsa/*/right_auto)
cat /sys/module/grx500_datapath/parameters/copy_prepare    # 2
echo off > $f                                              # before
echo "lan0 lan1" > $f                                      # after. A restart does the same
```

**E79.** `stats_period` is 2 by default: the driver asks the firmware for the signal of each device every two seconds. `sig` gives a number to each device in place of its address, then its signal, its average and its failed frames.

```sh
sig() { for d in $(iw dev | awk '/Interface/ {print $2}'); do iw dev $d station dump | awk -v d=$d '/^Station/ {n++} $1 == "signal:" {s = $2} $1 == "signal" && $2 == "avg:" {a = $3} $1 == "tx" && $2 == "failed:" {f = $3} /^Station/ && n > 1 {print d, n - 1, s, a, f} END {if (n) print d, n, s, a, f}'; done; }
cat /sys/module/wave600_wifi/parameters/stats_period                                  # 2
for i in $(seq 40); do date +%T; sig; sleep 3; done                                   # two minutes, while the phone walks away and comes back
dmesg | grep -c -E 'APP_FATAL|statistics: no answer'                                  # 0
```

Walk to the other end of the house with a phone that downloads, wait there for half a minute, and come back. Its signal must follow at once, its average within some twenty seconds. A device that does nothing keeps 0 failed frames, or near it, after an hour (W23).
Then a night: `logread -e usteer` counts the moves, and no device must go back and forth.

**E85.** Three scans as today, three with the byte, three as today again. The number is what counts: how many networks each one finds.

```sh
P=/sys/module/wave600_wifi/parameters/scan_param_d4
dmesg | grep -cE 'APP_FATAL|RECOVERY'                                                 # note the number
for v in 0 1 0; do echo $v > $P; for i in 1 2 3; do for d in phy0-ap0 phy1-ap0; do echo "$v $d $(iw dev $d scan ap-force | grep -c ^BSS)"; sleep 5; done; done; done
cat $P; dmesg | grep -cE 'APP_FATAL|RECOVERY'                                         # N, and the same number as at the start
```

Three networks or more with 1, one or none with 0: it is the answer, 1 becomes the default and F4 can start. The same with both: 0 stays, W24 looks elsewhere. If the number of `APP_FATAL` moves, stop there. The names of the neighbours are not written down.

**E120.** From a Linux machine of the house with `snmpget` (`apt install snmp` on Debian, `apk add net-snmp-tools` on Alpine, in a container of the NAS too). `house-word_1` stands for a community of your choice, which is not a password of anything else: it travels in clear.

```sh
ssh root@ROUTER 'echo snmp >> /etc/i29pro_trials.conf'           # then load /pro/ again
ssh root@ROUTER 'pidof mini-snmpd'                               # nothing: it is off
```

In `/pro/`, *System & Startup*, *SNMP*: the community, *Enable SNMP*, *Apply*. Then from the other machine:

```sh
snmpget -v 2c -c house-word_1 ROUTER .1.3.6.1.2.1.1.5.0 .1.3.6.1.2.1.1.3.0     # the name and the uptime
snmpwalk -v 2c -c house-word_1 ROUTER .1.3.6.1.2.1.2.2.1.2       # the interfaces: br-lan, lan0, lan1, the networks
snmpwalk -v 2c -c house-word_1 ROUTER .1.3.6.1.2.1.2.2.1.10      # the bytes received by each: twice, they go up
snmpget -v 2c -c another-word ROUTER .1.3.6.1.2.1.1.5.0          # an error, no value
ssh root@ROUTER 'grep VmRSS /proc/$(pidof mini-snmpd)/status'    # about 1,300 kB
```

The first command from a phone or a computer of a guest network gets no answer. After a restart of the i29 the readings are there again. The way back: the box off, *Apply*; `pidof mini-snmpd` prints nothing.

**E121.** With one i29 first. Open the trial, load `/pro/` again, and go to *Wi-Fi*, *802.11k Neighbors*, *My other i29s*:

```sh
ssh root@ROUTER 'echo fleet >> /etc/i29pro_trials.conf'
```

1. *Code of this i29*, copy it, paste it in *Code of the other i29*, *Add*. The i29 is in its own list, `ONLINE`, with the temperature, the load and the channels that *Overview* shows. Cut the last letter of the code: it is refused.
2. In *Admin & Security*, *Monitoring & Audit*, *Prometheus Token*, set another token: the line says `CODE REFUSED`, and a new code puts it right. A program that reads `/cgi-bin/metrics` needs the new token too.
3. With a second i29 on the same network and the same image: its code goes in this one. Cut its power: the line is no longer `ONLINE` after *Read Again*, and comes back with it.

The way back: *Remove* on each line. The code opens the readings of an i29 and no setting; it is not published.

**E122.** For who has a name (`i29.example.org`) whose DNS is at Cloudflare, with an API token that may edit this zone only. The name points to the address of the i29 in the house; no port is opened. Open the trial with `echo acme >> /etc/i29pro_trials.conf`, then *Admin & Security*, *HTTPS & Certificates*:

1. With *Use Let's Encrypt Staging* ticked: the name, the zone, the token, save, *Issue / Renew Now*. Within three minutes the card says that the certificate is there. The browser still warns: this one is for trials.
2. Without the box, once more: `https://i29.example.org/pro/` opens without a warning. The pairing code of this i29 (E121) has changed with its key, and does at each renewal.

If the page no longer opens, or to go back to a certificate made by the i29 itself:

```sh
ssh root@ROUTER 'rm /etc/uhttpd.crt /etc/uhttpd.key; /etc/init.d/uhttpd restart'
```

**E123.** What installs, and what does not: [the page](OPENWRT_PACKAGES_AND_ROUTER.md#1-openwrt-2512-packages-apk). Never `apk upgrade`.

```sh
ssh root@ROUTER 'df -k /overlay | tail -1; apk update 2>&1 | tail -1; apk add htop 2>&1 | tail -1'      # OK: ... packages
ssh -t root@ROUTER htop                                          # the four processors; q to leave
ssh root@ROUTER 'apk del htop 2>&1 | tail -1; df -k /overlay | tail -1'                                 # about the same room as before
```

Then, with an image of a build that kept its modules, `kmod-tun` of the same run, as the page says: `ssh root@ROUTER 'modprobe tun; ls -l /dev/net/tun'` shows the device. The way back: `apk del kmod-tun`, and a restart.

## On any image, not during a watch

| # | What | Cuts | Line |
|---|---|---|---|
| **E16** | A network that is not on the air: who says it? | The guest network of E45 | A3 |
| **E6** | The group key renewed every 10 minutes, for an hour | The 5 GHz devices reconnect twice | W10, R6 |
| **E18** | Weak signals disconnected, client limit | The weak devices | U1 |
| **E19** | The slow clock for an hour, under traffic | Nothing expected | S11 |
| **E15** | An hour with `rx_csum` at 1, the mode that compares the verdict of the switch with the one of the processor: [the counters](../reference/HARDWARE_MAX_6.12.md#test-on-the-i29). `missed` and `false_alarm` must stay at 0. Then back to 2 | Nothing expected. The processors work more | S7 |
| **E66** | Channel 52, below. `J1` connected | 5 GHz, about three minutes in all | W7 |
| **E86** | The RTS threshold, below | Nothing expected | W25 |
| **E88** | The buffers of the Wi-Fi chip with `tx_frames_late`, below. An image with `datapath/0030`. `J1` recorded | The Wi-Fi, for 5 s at each of up to 30 restarts | T257 |
| **E90** | A VLAN for `LAN1` and for the guest network, below. An image with `datapath/0031` | What is plugged into `LAN1`; cable to cable at about 400 Mb/s while it lasts | W29 |
| **E91** | The network mode, below. An image with `0071` | The 2.4 GHz band, some seconds at each change | F9 |
| **E92** | 127 devices for each band, below. An image with `0072` | Nothing expected | W8 |
| **E93** | Seven networks on 2.4 GHz and four on 5 GHz, below | The Wi-Fi, some seconds at the first one | W31 |
| **E94** | Speed limits, below. An image with `kmod-nft-netdev` | The guest network only; the Wi-Fi, some seconds at one restart | W32 |
| **E95** | *Connection Watch* that acts, below | The Wi-Fi, two or three minutes; then one restart of the i29 | F8 |
| **E96** | The automatic channel at night, below | 2.4 GHz, some seconds when its channel changes | F4 |
| **E97** | U-APSD and the tuning of the radio, below. An image with `0074` | One restart; the Wi-Fi, some seconds at each change | W11 |
| **E98** | A network with a RADIUS server, below. A phone | 5 GHz for its usual devices, a quarter of an hour | W11 |
| **E99** | Another channel during a call, below. An image of T268 | The band, some seconds, if a device does not follow | W28 |
| **E101** | The client of a frame found by its address, below. An image of T268 | Nothing expected | W22 |
| **E102** | Beam forming on 5 GHz, below. An image with `0077` | One restart; 5 GHz, if the chip does not like it | S9 |
| **E103** | A phone that walks from one i29 to another, below. **Two i29**, the same image | Nothing expected | F1 |
| **E100** | The router mode and back, below. An image of T268, a computer on a cable | The whole network of the i29, a minute at each change | F12 |
| **E130** | The i29 joins the hotspot of a phone, below. An image with `0078`; a computer on a cable | The networks of that band, until it is connected; then they are on its channel | W12 |

**E16.** Only with a guest network on 2.4 GHz, so that nobody loses anything:

```sh
ip link set phy0-ap1 down
sleep 660; cat /tmp/i29_wifi.alert             # Wi-Fi: 2.4 GHz without phy0-ap1
```

At the same time: a line in `logread -e i29-health`, the alert in `/pro/`, *Health problem* in Home Assistant, and the webhook if there is one. To bring the network back, switch the guest network off in `/pro/`, then on again:
`ip link set phy0-ap1 up` alone was not enough on the virtual machine. All the alerts must go away in the ten minutes after.

**E6.** With the 5 GHz band and its usual devices:

```sh
uci set wireless.radio1_0.wpa_group_rekey=600; uci commit wireless; wifi reload
# an hour later
iw dev phy1-ap0 station dump | grep -c '^Station'                       # as many as before
logread | grep -c 'phy1-ap0.*group key handshake completed'             # about 6 for each device
logread | grep -cE 'phy1-ap0: AP-STA-(CONNECTED|DISCONNECTED)'          # few: nobody lost the network at a renewal
uci delete wireless.radio1_0.wpa_group_rekey; uci commit wireless; wifi reload
```

After a renewal, broadcast must still arrive: on a computer of the cable, delete a phone of the band from the ARP table (`arp -d`), then `ping` it.

**E18.** Read first the weakest signal of the usual devices (`iw dev phy1-ap0 station dump | grep 'signal:'`), and choose a threshold **below** it, here -80. Then walk away with a phone:

```sh
ubus call i29pro setLoadBalance '{"enabled":true,"max_clients":32,"kick_below_rssi":-80}'; ubus call i29pro configGuard '{"action":"confirm"}'
logread -f -e i29-health                       # "Weak client disconnected", at the second check below the threshold, one check a minute
ubus call i29pro setLoadBalance '{"enabled":false,"max_clients":32,"kick_below_rssi":-80}'
```

A device that comes back as weak is left alone (T197): stay at the same place for five minutes, **one line only** is expected.
For the limit, give `max_clients` the number of devices that the band has now: once they are back, one more must be refused. The Wi-Fi restarts at each change of the limit.

**E19.** `/pro/`, *System*, processor profile *Balanced*, then `iperf3 -c SERVER -t 3600` and E2 with `3600 60` in place of `43200`. No fault, no restart, and the temperature lower at rest than before.

**E90.** The house stays on `LAN0/PoE`, without a tag. In `/pro/`, *Wi-Fi*, *Switch VLAN Configuration*: on, allowed VLANs `1 20`, management `1`, *Trunk Untagged PVID* `1`, `LAN0/PoE` *trunk*, `LAN1` *access* in `20`, the guest network of 5 GHz in `20` (*Block Home LAN* off). *Confirm* within the time given: without it, everything goes back by itself.

```sh
cat /sys/class/net/br-lan/bridge/vlan_filtering            # 1
ip -4 addr show br-lan.1 | grep -c 'inet '                 # 1: the i29 answers in the VLAN of the house
```

Nobody gives addresses in VLAN 20: give `10.20.0.2/24` to a computer on `LAN1` and `10.20.0.3/24` to one on the guest network. They must reach each other, and neither must reach a device of the house. Then `LAN1` as *trunk* and the computer with a VLAN interface `20`: the same.
The way back: the VLANs off, *Confirm*. The computer gets an address of the house again, `right_auto` says `on`, and `iperf3` between the cables is back at about 930 Mb/s.

**E66.** The country and a scan cut short passed (HWF §52). What is left is a radar channel. From `/pro/`: open *Radar channels* in *Functions on Trial*, then channel 52 in the settings of 5 GHz, and *Confirm* once the band is back. By SSH, as here, the new channel is not saved: a restart brings the usual one back.

```sh
dmesg | grep -cE 'APP_FATAL|RECOVERY'                      # note the number
uci set wireless.radio1.channel=52 && wifi reload          # 5 GHz is silent for a minute
sleep 75; dmesg | grep 'reports radars'                    # Radio 1: the firmware reports radars. No line: the trial ends here
logread | grep 'DFS-' | tail -n 3                          # DFS-CAC-START, then DFS-CAC-COMPLETED success=1
iw dev phy1-ap0 info | grep channel                        # channel 52
```

Stay there for a quarter of an hour, with a phone that joins and downloads as on channel 36. Then:

```sh
logread | grep -c DFS-RADAR-DETECTED                       # how many radars the firmware believes to have heard
uci revert wireless.radio1.channel; wifi reload            # back to the usual channel
dmesg | grep -cE 'APP_FATAL|RECOVERY'                      # the same number as at the start
```

If the firmware refuses the request, the channel does not start, and `dmesg` says `no radar reports`.
At each radar `hostapd` leaves the channel and draws another one, which may ask for a minute of silence too: on the simulated system 5 GHz was away for 62 s. That is what it must do, but probably without a radar: a note in Intel's driver
says that this chip hears some where there are none.

`/pro/` opens the radar channels only on the maintainer's word: this trial shows that the firmware takes the request, **not that it hears a real radar**. Nobody can check that at home.

**E86.** `iw` sets it for the band, the driver gives it to each network, also to one that starts later (`0068`). 500 protects every long frame; a restart of the i29 takes it away. A phone at the other end of the house, as in E69, where a hidden neighbour costs the most:

```sh
dmesg | grep -cE 'APP_FATAL|RECOVERY'                      # note the number
iw phy phy1 info | grep -i 'rts threshold'                 # nothing: no threshold, as the i29 starts
iw phy phy1 set rts 500; iw phy phy1 info | grep -i 'rts threshold'      # RTS threshold: 500
dmesg | grep 'RTS threshold not set'                       # nothing
iw phy phy1 set rts off                                    # the way back
dmesg | grep -cE 'APP_FATAL|RECOVERY'                      # the same number as at the start
```

Off, 500, off: three times `iperf3 -c SERVER -R -t 20` on the phone each time, then the same on 2.4 GHz (`phy0`). It must not be slower at 2 m by more than a tenth, and every device stays connected. A gain is not needed: Tenda's system has the setting.

Then the field of `/pro/`, which keeps the value through a restart. `echo rts >> /etc/i29pro_trials.conf`, load the page again, *Wi-Fi*, *RTS Threshold* 500, *Apply*, *Confirm*: the third line above gives 500 for `phy0` and `phy1`. Then 2347, *Apply*, *Confirm*: it gives nothing again. When both parts have passed, `caps.rts` is true for all in `rpcd/i29pro`.

**E91.** The chip must follow what the beacon says. A phone on 2.4 GHz; `11` stands for the channel that the band has now:

```sh
echo modes >> /etc/i29pro_trials.conf
dmesg | grep -cE 'APP_FATAL|RECOVERY'                      # note the number
ubus call i29pro setRadioConfig '{"band":"24g","channel":"11","htmode":"HT20","country":"FR","mode":"bgnax"}'; sleep 25
dmesg | grep 'Wi-Fi 4' | tail -n 1                         # Radio 0 ...: Wi-Fi 4 yes, 5 no, 6 yes, 802.11b yes
ubus call i29pro configGuard '{"action":"confirm"}'
ubus call i29pro setRadioConfig '{"band":"24g","channel":"11","htmode":"HT20","country":"FR","mode":"bg"}'; sleep 25
dmesg | grep 'Wi-Fi 4' | tail -n 1                         # Wi-Fi 4 no, 5 no, 6 no, 802.11b yes
ubus call i29pro configGuard '{"action":"confirm"}'
ubus call i29pro setRadioConfig '{"band":"24g","channel":"11","htmode":"HT20","country":"FR","mode":"gnax"}'; sleep 25    # the way back
dmesg | grep 'Wi-Fi 4' | tail -n 1                         # Wi-Fi 4 yes, 5 no, 6 yes, 802.11b no
ubus call i29pro configGuard '{"action":"confirm"}'
dmesg | grep -cE 'APP_FATAL|RECOVERY'                      # the same number as at the start
```

In each mode every device of the band comes back, the phone opens a page, and `iperf3 -c SERVER -t 20` passes both ways: about 20 Mb/s in `bg`, as before in the two others. In `bg`, *Wi-Fi*, *WMM* off, and the same again: that is the only kind of network where it can be off.
Then 5 GHz in `/pro/`, *Network Mode* `802.11a/n/ac`, and back. A device of 802.11b, if there is one, joins in `bgnax` and is refused in `gnax`. When all has passed, `caps.modes` and `caps.wmm_switch` are true for all in `rpcd/i29pro`.

**E92.** Nobody has 127 devices at home: this trial shows that the choice itself changes nothing for those that are there, and that it lasts.

```sh
P=/sys/module/wave600_wifi/parameters/max_clients; cat $P                # 64
iw phy | grep 'Maximum associated'                                       # 127, once for each band: what the chip takes
for d in $(iw dev | awk '/Interface/ {print $2}'); do echo "$d $(iw dev $d station dump | grep -c ^Station)"; done
grep MemAvailable /proc/meminfo
ubus call i29pro setMaxClients '{"max_clients":127}'; cat $P             # 127, and nobody loses the network
grep MemAvailable /proc/meminfo                                          # the same
```

Then a day with the choice on: as many devices as before, as fast. After a restart of the i29: `cat $P` still says 127. **Way back:** 64 in `/pro/`, or the same command with 64. With more than 64 devices one day: `MemAvailable`, and `grep ^mgmt $(find /sys -name dc_diag)` as in E77.

**E93.** As many networks as Tenda's page has. The main ones and, if there are some, the guest ones stay as they are; seven are added, with a key of your choice for `KEY`, then taken away:

```sh
echo networks >> /etc/i29pro_trials.conf
dmesg | grep -cE 'APP_FATAL|RECOVERY'                      # note the number
iw dev | grep -c 'ssid '; grep MemAvailable /proc/meminfo  # 2, or 4 with the guest networks
for n in 24g:2 24g:3 24g:4 24g:5 24g:6 5g:2 5g:3; do
	ubus call i29pro configureGuestSsid "{\"band\":\"${n%:*}\",\"slot\":${n#*:},\"enabled\":true,\"ssid\":\"Net ${n%:*} ${n#*:}\",\"key\":\"KEY\",\"isolate\":true}"
	sleep 20; ubus call i29pro configGuard '{"action":"confirm"}'
done | grep '"ok"'                                         # true, 14 times
iw dev | grep 'ssid '                                      # seven more
grep MemAvailable /proc/meminfo                            # 1 MB less on the simulated system. Under 8 MB: take them away
dmesg | grep -cE 'APP_FATAL|RECOVERY'                      # the same number as at the start
```

A phone joins `Net 24g 2`, `Net 24g 6` and `Net 5g 3`, and opens a page on each. The devices of the house stay connected, and `iperf3` on 2.4 GHz is the same as before to a tenth: seven names that announce themselves take 3 % of the air
(20 % in a mode with 802.11b; computed, for 350 bytes at 6 and at 1 Mb/s). An hour like that. Then *Wi-Fi*, *Remove* on `Net 24g 3`, *Confirm*: the others keep their names, their keys and their devices. The rest goes the same way. When all has passed, `caps.more_networks` is true for all in `rpcd/i29pro`.

**E94.** The limits are set on the guest network of 2.4 GHz, so that nobody in the house is slowed down. Two phones are on it, with a page that measures the speed of the Internet line, faster than 20 Mb/s down and 5 up:

```sh
ubus call i29pro getQosConfig                              # no limit at the start: "nets" is empty
ubus call i29pro setQosConfig '{"section":"radio0_1","down_kbps":20000,"up_kbps":5000,"dev_down_kbps":8000,"dev_up_kbps":2000}'
D=$(iw dev | awk '/Interface/ {d = $2} /ssid NAME$/ {print d}'); echo "$D"     # NAME: the guest network. phy0-ap1
tc qdisc show dev "$D"                                     # cake, bandwidth 20Mbit
nft list table netdev i29_rates | grep device              # twice, that interface and no other
cat $(find /sys -name right_auto)                          # as before: the switch goes on by itself
```

One phone measures 8 down and 2 up, to a tenth. Both at once: 8 and 2 for each. Then *Wi-Fi*, the card of the guest network, *Speed limits*: 0 for each device. One phone: 20 and 5. Both at once: 20 and 5 together, down about the same for each. A video call on one while the other measures: no cut. Meanwhile, on the main network of the same band, `iperf3` gives what it gave before, and 929 to 941 Mb/s between two cables.

Then the limits must come back by themselves after a restart of the Wi-Fi, and leave nothing behind:

```sh
wifi down; sleep 12; wifi up; sleep 60
ubus call i29pro getQosConfig                              # "live": true
tc qdisc show | grep cake; nft list table netdev i29_rates | grep device
ubus call i29pro setQosConfig '{"section":"radio0_1"}'     # no limit
tc qdisc show | grep cake; nft list tables | grep i29_rates   # nothing
```

Last, what a high limit costs: 300 Mb/s on the main network of 5 GHz, `iperf3` from the cable to a computer on that band, `top` beside it. The speed is the limit, and the processors do not work more than without it by a quarter. **Way back:** 0 everywhere in the card.

**E95.** The address that is watched is one of the i29 itself, given and taken away: no cable is pulled, and the house keeps its network but for the Wi-Fi. From a computer on a cable:

```sh
W='"enabled":true,"ip1":"192.0.2.1","ip2":"","interval_s":60,"fails_before_action":2'
ubus call i29pro setUplinkWatchdog "{$W,\"action\":\"wifi_off\"}"      # refused: it does not answer
ip addr add 192.0.2.1/32 dev lo
ubus call i29pro setUplinkWatchdog "{$W,\"action\":\"wifi_off\"}"      # "ok": true
sleep 70; ls /tmp/i29_uplink.seen                          # it has answered
ip addr del 192.0.2.1/32 dev lo; sleep 180
iw dev | grep -c Interface                                 # 0: the Wi-Fi is off. /pro/, over the cable, says why
ip addr add 192.0.2.1/32 dev lo; sleep 90
iw dev | grep ssid                                         # every network is back, and the devices with them
```

Then the restart. The i29 has been up for ten minutes at least:

```sh
ubus call i29pro setUplinkWatchdog "{$W,\"action\":\"reboot\"}"; sleep 70; ls /tmp/i29_uplink.seen
ip addr del 192.0.2.1/32 dev lo                            # it restarts within three minutes
```

After it, the Wi-Fi is on and the alert is there. A quarter of an hour later `uptime` still counts from that start: one restart, not two. **Way back:** *System*, *Connection Watch*, the address of the box, *Alert only*, `Apply`; `rm -f /etc/i29_uplink_reboots`.

**E96.** By hand first, in the day, then three nights by itself:

```sh
iw dev phy0-ap0 survey dump | grep -c frequency            # 1 after a start: only the channel in use has a load
time i29-auto-channel --dry-run                            # a minute and a half: the loads, and what it would do
iw dev phy0-ap0 survey dump | grep -c frequency            # 11 or more: the scans have measured the others
i29-auto-channel --now                                     # "stays", or "switch": 2.4 GHz is then cut for some seconds
iw dev phy0-ap0 info | grep channel                        # what it said
echo enable=1 > /etc/i29pro_autochannel.conf               # /pro/ shows the box from now on, to switch it off
logread -e i29-auto-channel                                # in the morning: a line for each band
```

If it stays on its channel, the busiest of 1, 6 and 11 is set in */pro/* first, and it must leave it. No device is lost during the scans. After a change, the load that it gives the next night for the new channel is under the one that it gave for the former. In three nights it changes once at most, and does not come back. 5 GHz at 80 MHz has one block of channels without the radar channels: it stays. **Way back:** the box off.

**E97.** With U-APSD a device that sleeps fetches what waits for it by itself, as with Tenda's system. The driver takes its parameter when it is loaded, hence the restart:

```sh
sed -i 's/^wave600_wifi$/& uapsd=1/' /etc/modules.d/60-wave600-wifi; cat /etc/modules.d/60-wave600-wifi; reboot
iw phy | grep -c u-APSD                                    # 2, one for each band
grep uapsd_adv /var/run/hostapd-phy*.conf                  # =1 for each network
grep -E '^(beacon_int|dtim_period|ap_max_inactivity|preamble)=' /var/run/hostapd-phy*.conf      # the values of before
```

The devices of the house come back, those on batteries too, and stay for a day: no more of them lost than the day before, no line `recovery`. Then the tuning, in */pro/*, *Wi-Fi*, *RF & Steering*: DTIM 3, station timeout 600, `Apply`, `Confirm`. The last command shows the new values, and a phone that sleeps still answers `ping`, a little later. **Way back:** the values of before in */pro/*; `sed -i 's/ uapsd=1$//' /etc/modules.d/60-wave600-wifi; reboot`.

**E98.** The image holds a RADIUS server, off: the i29 can be its own for the trial, with one made-up user.

```sh
px5g selfsigned -newkey ec -pkeyopt ec_paramgen_curve:P-256 -days 3650 -subj /CN=i29-radius -keyout /etc/radius/key.pem -out /etc/radius/cert.pem
cp /etc/radius/cert.pem /etc/radius/ca.pem
sed -i 's/"users": {/&\n\t\t\t"anne": { "password": "secret-of-anne", "methods": [ "MSCHAPV2" ] }/' /etc/radius/users
uci set radius.@radius[0].disabled=0; uci commit radius; /etc/init.d/radius restart
netstat -lnu | grep :1812                                  # it listens
ubus call i29pro setRadiusSsid '{"band":"5g","auth_server":"127.0.0.1","auth_port":1812,"auth_secret":"radius"}'
```

`Confirm` in */pro/*. On the phone: the network of 5 GHz, *PEAP*, *MSCHAPV2*, `anne`, a wrong password first, which is refused, then `secret-of-anne`. It has the Internet, and */pro/* shows the network as *WPA-Enterprise* and the phone as *WPA2-Enterprise*. **Way back:** the card of the network, *WPA2-PSK* and the passphrase of before, `Apply`, `Confirm`; then `uci set radius.@radius[0].disabled=1; uci commit radius; /etc/init.d/radius stop; rm /etc/radius/*.pem; cp /rom/etc/radius/users /etc/radius/users`.

**E100.** A time when nobody needs the network. `LAN0/PoE` stays on the box; the computer is on `LAN1`, its Wi-Fi off.

1. In `/pro/`, *Network*, *Operating mode*: **Router**, socket of the box `LAN0/PoE`, *Automatic*, the address proposed, `Apply`. The page says what changes and gives the new address.
2. Within a minute the computer has an address of the new network (`ipconfig` or `ip addr`), the new address of the page answers, and so does the Internet. `Confirm`.
3. A phone on the Wi-Fi: the Internet, a page, a call. `ssh` to the new address, then `sh f12_router_bench.sh` ([the tool](../../tools/f12_router_bench.sh)) while a speed test runs: note the speed, *MemAvailable* and the connections. Under 12 MB available: stop there.
4. *Access point* again, *Automatic*: the computer has an address of the box, the Wi-Fi its devices, the VLANs and the address of the i29 are the ones of before. `Confirm`.
5. Router once more, without `Confirm`: after five minutes the access point is back by itself.

**Way back:** do nothing for five minutes; or cut the power, the change is undone at the start as long as nobody has confirmed it. PPPoE needs the modem of the provider, or a box that accepts a second session: for who has one.

**E99.** `/pro/`, *System & Startup*, *Functions on Trial*: open *Another channel without a cut*. A phone in a video call, or a computer that pings the gateway, on each band. By SSH, to see it from the side of the i29:

```sh
dmesg | grep -cE 'APP_FATAL|RECOVERY'                                                   # note the number
iw dev phy0-ap0 station dump | grep -E '^Station|connected time'                        # who is there, and since when
```

Then *Wi-Fi*, *Edit* of the radio: another channel and nothing else (11 in place of 6; 44 in place of 36). The page says that the devices move with it.

```sh
logread | grep -E 'the clients are told|AP-CSA-FINISHED' | tail -n 4                      # Channel 6 -> 11 on phy phy0: the clients are told, then AP-CSA-FINISHED freq=2462
iw dev phy0-ap0 info | grep channel                                                     # the new channel
iw dev phy0-ap0 station dump | grep -E '^Station|connected time'                        # the same devices, and their time goes on: they have not joined again
dmesg | grep -cE 'APP_FATAL|RECOVERY'                                                   # the same number
```

Passed: the call goes on, at most one second of silence. A device that does not know the announcement joins again by itself in some seconds: write its kind down. Once on each band, then back. A change of width or of mode still restarts the band.

**E101.** The speed through the processors, off, on and off again, from a Wi-Fi 6 device to a server on the cable and back (`iperf3 -c SERVER -t 30`, then `-R`), with as many devices on the band as the house has:

```sh
P=/sys/module/wave600_wifi/parameters/address_first
for v in 0 1 0; do echo $v > $P; cat $P; cat /proc/stat | head -n 1; sleep 75; cat /proc/stat | head -n 1; done   # one iperf3 each way in each 75 s
```

Compared: the speed, and the share of `softirq` (the seventh figure of the line `cpu`) between two lines. Nothing to see with few devices is a result: the switch then stays off.

**E102.** `/pro/`, *System & Startup*, *Functions on Trial*: open *Beam forming on 5 GHz*, then restart the i29. By SSH:

```sh
iw phy phy1 info | grep -c 'SU Beamformer'      # 2: Wi-Fi 5 and Wi-Fi 6
dmesg | grep BF_MODE | tail -n 2                # Radio 1: mode=0. Radio 0: mode=4
```

A speed test from a phone at 2 m, then two rooms away, three times each; the same after the trial is closed and the i29 restarted. Gained: more than 10 % far away, and nothing lost at 2 m. Less than that, and it stays closed. A crash of the firmware turns it off by itself (`dmesg | grep BF_MODE` says 4 again): the trial has failed, close it.

**E103.** The same image and the same network on both i29: name, password, WPA2, *Fast roaming (802.11r)* ticked with the same domain, another channel on each. A call over the Wi-Fi on a phone, and a slow walk from one to the other, three times each way. On the i29 where it arrives:

```sh
logread -e AP-STA-CONNECTED | tail -n 3         # auth_alg=ft: the fast way. auth_alg=open: the phone does not know it, or did not want it
```

The call goes on without a word lost. Then an older device of the house: it joins both, as before. If one of them no longer joins, 802.11r goes back off.

**E130.** The i29 joins the hotspot of a phone for ten minutes. From a computer on a cable, with `ssh`; on the phone, the hotspot on, WPA2, if it asks on 5 GHz (for one on 2.4 GHz: `radio0` in place of `radio1`). `NAME` and `PASSPHRASE` are those of the hotspot. Nothing is saved: a restart of the i29 undoes it all.

```sh
uci set network.wwan=interface; uci set network.wwan.proto=dhcp; uci set network.wwan.metric=50; uci set network.wwan.peerdns=0
uci set wireless.wwan=wifi-iface; uci set wireless.wwan.device=radio1; uci set wireless.wwan.mode=sta; uci set wireless.wwan.network=wwan
uci set wireless.wwan.ssid='NAME'; uci set wireless.wwan.encryption=psk2; uci set wireless.wwan.key='PASSPHRASE'
i29-wifi-reload network; sleep 30
C=$(ls /sys/class/net | grep -- -sta); iw dev $C link          # Connected, its name, its channel, a signal
ifstatus wwan | grep -A2 ipv4-address                          # an address given by the phone
iw dev | grep -E 'Interface|ssid|channel'                      # our own networks of that band are there again, on its channel
ping -c 20 -I $C $(ifstatus wwan | jsonfilter -e '@.route[0].nexthop')
logread | grep -E 'recovery|RECOVERY|ASSERT'; dmesg | grep -E 'client network|joins|is connected|is gone|goes to|RECOVERY' | tail -n 20
```

Good: connected, no answer of `ping` lost or one or two, no restart of the firmware, and the devices of the house back on their network of 5 GHz. Then, each time with `iw dev $C link` and the last line: the hotspot off for a minute, and on again (it must say that it is gone after about 5 s, or **say nothing**: then this firmware hands over no beacon, which has to be known); `iw dev $C scan | grep -c ^BSS`; the same `ping` with `-c 300 -s 1400`, five minutes. A firmware that refuses a message says so at once: write the line down (`ADD_VAP`, `SET_BSS`, `STA_ADD`, or an assert with its three numbers), and take the way back. **Way back:**

```sh
uci revert wireless; uci revert network; i29-wifi-reload network
```

The networks are on their channel of before within half a minute. Passed? Then the same from the page, for who wants to keep it: `client` in *Functions on Trial*, and the third card of the setup wizard; the computer on the cable gets its address from the i29 and the Internet through the phone. Then the access point again.

With four addresses (`uci set wireless.wwan.wds=1`, `network=lan`) the other side has to be an access point that knows them, one with OpenWrt and `wds 1`: for who has one, and **never on a network that a cable joins to the same box**: that would be a loop.

**E88.** First as the image is, until a restart loses buffers: two of six did. `recoveries.sh` is the one of E82, about a minute for each round:

```sh
P=/sys/module/wave600_wifi/parameters/tx_frames_late; cat $P            # 0
grep ^tx_frames $(find /sys -name dc_diag)                             # note lost=
(trap "" HUP; sh /tmp/recoveries.sh 10 > /tmp/recoveries.log 2>&1 < /dev/null &)
tail -n 3 /tmp/recoveries.log                                          # until "== end"
grep ^tx_frames $(find /sys -name dc_diag); dmesg | grep 'step 3: out='
```

The end of that last line decides:

- `tx_frames_late=2 would give them back`: the cause is the one of the simulator. Go on.
- `they do not add up`: it is another one. Write the whole line down, and stop here: 1 or 2 would not help.
- No such line and `lost` unchanged: nothing was lost this time. Ten more, or leave it as it is.

Then ten with 1, and ten with 2: `echo 1 > $P`, the four last commands again, `echo 2 > $P`, and again. `lost` must not move any more. With 1 there must be no new line `step 3: out=`; with 2 a crash of the firmware by itself is covered too, which this trial does not provoke.
The way back: `echo 0 > $P`, at any time. A restart of the i29 puts 0 back too, and gives back what was lost.

## With a phone

What the maintainer does in `/pro/`, without a command. The form *Confirm within 60 seconds* is the way back of each Wi-Fi change.

| # | What | Must be seen | Line |
|---|---|---|---|
| **E20** | An application that looks for devices: a speaker, a television, a Chromecast | They appear in less than 10 s, on both bands | W9 |
| **E36** | The address renewed: *Renew lease* on an iPhone; on Android, forget the network and join it again | An address in less than 5 s, and the Internet | W9 |
| **E22** | Two phones on the same guest network, with an application that pings | Neither reaches the other. Both have the Internet | W5 |
| **E24** | *Wi-Fi*, *Edit* on the guest network, *Wi-Fi MAC Access Filter*: *Deny listed MACs*, the address of the phone. Then *Disabled* | The phone cannot join, then it can | U1 |
| **E26** | The Wi-Fi schedule on the guest network only: off at the next full hour, on an hour later. Then the same with *Scope* on one network, beside other hours for the guests | It goes in the minute after the hour, and comes back. The networks of the house stay | U1 |
| **E23** | A key for one device (*Multi-PSK*) on 2.4 GHz. The phone forgets the network and joins it with that key. Then *Revoke* | It joins, and no longer after that. The others stay | U1 |
| **E37** | The 5 GHz network with another name, the password left empty. The phone joins it. Then the old name again | The phone joins with the usual password. Every device comes back | U1 |
| **E35** | A new password for `/pro/`, sign out, sign in. Then the old one again | The old one does not work as long as the new one is there, by SSH neither | U1 |
| **E30** | In Home Assistant: *Disconnect* on the phone, then the guest network on and off | Each one acts in some seconds and is in the audit journal of `/pro/` | U5 |
| **E31** | The four steps of [`NAS_BACKUP.md`](NAS_BACKUP.md#set-up) | `check` says `OK`, a copy arrives on the NAS, `decrypt` opens it on the computer | U7 |
| **E104** | A network for the smart devices: *Add a network* on 2.4 GHz, WPA2, *Block Home LAN*, and in *Allowed LAN IPs* the addresses of Home Assistant and of the broker. One device of the house joins it | It answers in Home Assistant. From a phone on that network: the Internet, Home Assistant, nothing else of the home, and not the page of the i29. Between the cables the speed stays (`right_auto` says `on`) | F2 |
| **E105** | After a day: *Clients*, a device, *Details* | Its days and its comings and goings are those of the house. A phone that was taken out says *no answer any more*, one whose Wi-Fi was switched off says that it said goodbye | F3 |
| **E47** | Short presses of the button, under 3 s, in each mode of `/pro/` (LEDs, guest Wi-Fi, nothing, restart) | The LED, the network, nothing, the restart; a line `i29-button` in the log | U1 |
| **E49** | A night with the Wi-Fi schedule and a power cut in the middle; the Internet cut at the same time for the second factor | The Wi-Fi is as the hour wants once the time is known; while no server gives it, on after 11 minutes (T197). The sign-in page says that the time is not known | B4, B5 |

## To install an image

**First complete it with the Wi-Fi files of the i29.** An image of the CI holds none; completed, the button and the factory reset cannot remove them (C1). Two ways to have it, on the computer of the owner; the result is never published. With `brew install squashfs` or `apt install squashfs-tools`:

```sh
python3 tools/i29_wifi_fw.py image FACTORY.bin CI-guard-squashfs-sysupgrade.bin next-i29.bin
```

Or with Docker, nothing to install. `FACTORY.bin`, the official firmware of Tenda, and `CI.bin`, the image of the CI, are in a folder **outside the repository**, here `~/i29-private`:

```sh
docker run --rm -v "$PWD:/r:ro" -v "$HOME/i29-private:/w" debian:trixie-slim sh -c 'apt-get update -qq && apt-get install -qqy squashfs-tools python3 > /dev/null && python3 /r/tools/i29_wifi_fw.py image /w/FACTORY.bin /w/CI.bin /w/next-i29.bin'
```

It must say `firmware: 9 files, ... all as expected` and give the SHA-256 of the result. Then, on the maintainer's word for that commit (`J1` connected is better, and no longer required behind the guard):

```sh
scp -O next-i29.bin root@ROUTER:/tmp/next.bin
```

The same line works on a Mac, on Linux and in the PowerShell of Windows, which refuses `<`. `-O` is needed, the i29 has no `sftp`; an older `scp` that does not know it does the same without it.

And on the i29. The settings, the names of the Wi-Fi passwords per device included, are kept. The last command closes the SSH session with an error: that is normal:

```sh
sha256sum /tmp/next.bin                                                  # as on the computer
sysupgrade -T /tmp/next.bin && echo accepted
sysupgrade /tmp/next.bin
```

SSH is back in about four minutes (233 s for image 15, HWF §44). `first_checks.sh` then says `they are in the image: a factory reset keeps them`. **Way back:** the image before, with the same two last lines. Two ways to have it: the file that `/pro/` saves before each update ([from the image with T260 on](ANTIBRICK_DESIGN.md#the-way-back-to-the-image-before-t260)), or the same commit built again. Completed or not: from image 14 on, the i29 keeps its nine files with the settings.

## The long runs

On one image, unchanged, with its defaults. They are the [release criteria](../STATUS.md#release-criteria).

| # | What | How | Line |
|---|---|---|---|
| **E60** | 24 h on 2.4 GHz, 24 h on 5 GHz, 24 h on both | E2 with `86400`, and a device that downloads on the band | R5, G3 |
| **E61** | 100 restarts of the Wi-Fi chip | [`recoveries.sh`](../../tools/hwtest/recoveries.sh) as in E82, with `100`: two hours at most. After E88, with `tx_frames_late` as it was there: `buffers` must not fall round after round | R8, G4 |
| **E62** | 12 h of `iperf3` between the cables, then to the Wi-Fi | `iperf3 -c SERVER -t 43200`, with E2 beside it | R11, G4 |
| **E63** | 30 cold starts | Below | R1, G2 |
| **E64** | An hour with both bands and the cables loaded | E2 with `3600 60`: under 100 °C | G1, R13 |
| **E65** | 15 devices on 5 GHz | Name the 2.4 GHz network differently for an hour, or lower its limit | R7, G4 |

**E63.** On the computer. It says when to cut the power, waits for the new start, for the guard's confirmation and for both bands. About four minutes each. **Never cut before it says so:**
three starts that the guard has not confirmed lead to the rescue system.

```sh
I29_TARGET=root@ROUTER sh tools/hwtest/cold_boots.sh 30 | tee cold.txt
```

With a PoE switch or a plug that takes orders, put its command in `CUT`: nobody has to stay.

## Last

Once all the rest has passed, on an image that holds the Wi-Fi files (E1 says it), with a backup downloaded from `/pro/`, `J1` connected and the maintainer beside the i29.

| # | What | Must be seen | Line |
|---|---|---|---|
| **E48** | The button held at power-on | Below | G6, R3 |
| **E70** | Factory reset: 5 s on the button | The i29 comes back with default settings **and its Wi-Fi files**. `/pro/` asks for a password before anything else. Restart once more: the old settings are then out of the flash | A12, C1, U1 |
| **E71** | The backup restored from `/pro/`, confirmed within 60 s, then a restart | The same networks, passwords and links as before. The administrator's password is the new one | U7 |
| **E72** | From the rescue system of E48, the main system written again: `i29-flash IMAGE SHA256`, **without** `nosettings` | The settings come back by themselves, from the copy outside `/overlay`. On 2026-12-20 it was done with `nosettings`. `i29-cfgbackup status` still shows the request in the first five minutes if the power was cut; if `/pro/` says "Settings not put back", choose there | U7 |
| **E110** | The first installation by the page of Tenda's system, with `i29-page.bin`. **Only on an i29 that still has Tenda's system**, after steps 1 to 5 of [the guide](FIRST_FLASH_6.12.md) | [Below](#e110-the-page-of-tendas-system) | A58 |

**E48.** Cut the power, press the button, give the power back, and hold it until the LED turns blue: about 12 s. On `J1`, the guard says why it starts the rescue system. A computer on LAN1 with the address `192.168.2.2` answers to
`ssh root@192.168.2.1`, with the usual password. Look, write nothing, and leave with `reboot`: the main system starts, and `i29-state status` says `0 attempt(s) not confirmed`.
Pressed too late, the main system starts with the button held, and letting it go after 5 s is a factory reset: that is why this trial waits for a completed image.
**Never on Tenda's system, nor on an i29 without the guard:** there, the same press is always a factory reset.

### E110, the page of Tenda's system

The file holds Tenda's Wi-Fi firmware: never publish it. The command of [step 2 of the guide](FIRST_FLASH_6.12.md#2-prepare-the-files), with `--page` after `/out/i29`, makes it beside the others.

1. The guide first, up to its step 5: the backup says `READY`, so the boot loader is the known one, and the way back was done once. The console records.
2. In Tenda's page, where the firmware is updated, give `i29-page.bin`. **Do not touch the power.**
3. **Must be seen:** the page says that the system restarts. On the console, `guard:`, then Linux 6.12, within 5 minutes. Then [the first start](FIRST_FLASH_6.12.md#7-first-start) as after `i29-install`.
4. The page says `Insufficient memory`, or anything else: nothing is written. Restart the router and try once more before its Wi-Fi has clients.

**Way back:** [back to Tenda](FIRST_FLASH_6.12.md#9-back-to-tenda), from the console.

## Not yet

| What | Why | Waits for |
|---|---|---|
| Channels 52 to 140, 160 MHz, another country, but in E66 | `/pro/` refuses them while their trial is closed | W7, E66 |
| 160 MHz | Tried once on the i29, for some minutes on channel 36 (HWF §64). It needs the radar channels, and gives 20 dBm in place of 23. `/pro/` refuses it | W7, after E66 |
| `short_path` 3, `shortcut` 2 | The network stopped with the first (D14), the second gives received buffers to an output in the same way. Both off for good | — |
| `flow_offloading_hw` | Never in this configuration: it takes routed traffic only | F12 |
| `tx_frames` above 2048 | No gain (HWF §63), more buffers at risk | E88 |
| Channel "Auto (ACS)" | Would switch the band off | F4 |
| Factory reset, 5 s on the button | The last trial of all, with the maintainer | E70 |
| A kernel stuck on purpose, a chip heated to 120 °C, `/overlay` broken on purpose, the network driver removed | Tried on virtual machines. On the i29 the risk is for nothing | — |
| `tenda_restore.py write`, U-Boot or its environment | Only to save an i29 that does not start any more | — |

Nothing to do by hand for these: they are in the image, and only a rare event shows them. A login frame without its mark (`0023`), a cut beacon (`0024`), a beacon that changes (`0049`), a driver that fails to load (`0030`, `0065`), an answer of the firmware that comes too late (`0067`), a port of the switch removed (`0011`), an update that fails (T262).

## Where these commands were typed

- **On the i29 already:** `first_checks.sh`, `recoveries.sh`, `path_load.sh`, `frame_losses.sh`, the commands of the installation, of E1, E51, E73 and of the first line of E67 (HWF §52 to §64).
- **On a virtual machine** with OpenWrt 25.12, `/pro/` and simulated radios, a false Wi-Fi chip for the recoveries: `run_log.sh`, `cold_boots.sh`, the commands of E6, E16, E18, E49, E66 (with a radar made up after 40 s on channel 52). For E18, the simulated client was sent away and came back.
- **On the same machine, with a client on a third simulated radio:** the commands of E98 and the tuning of E97 (`tests/vm/wifi612_vm.py --settings`).
- **On the same machine, with a third radio as the access point of a neighbour:** the commands of E130 (`tests/vm/client612_vm.py`, which reads them here).
- **On the same machine, with a second access point as the other i29:** the walk of E103 during a stream of pings, and its line of the log (`tests/vm/wifi612_vm.py --roaming`).
- **On the same machine, with a client:** the change of channel of E99 (`tests/vm/wifi612_vm.py --channel`).
- **On the same machine, with its real `crond` and a real restart:** the commands of E95 (`tests/vm/schedule612_vm.py --watch`), and for E100 a power cut before the *Confirm* and after it (`--mode`).
- **In QEMU, on the files of the real driver:** `net_bench.sh` and the commands of step 8 for E68; the move from the cable to the Wi-Fi through the real bridge.
- **The real driver on the false firmware, in QEMU:** the commands of E79, E85 and E86 and the line `tx_frames` of E82, as written here, with `iw` of Alpine. The false firmware shows that the byte and the threshold are in the message. It finds no neighbour, and says nothing of what a real chip does with them.
- **The real driver on the false firmware, with the real packet path:** the commands of E88.
- **The whole system of the image on the simulated chip** (`research/kernel-6.12/iwlwav/vm`): the commands of E91 to E94 and of E96, and those of E97 for U-APSD, its line written before the start. The speeds of E94 were measured in a container, through the same rules (`tests/integration/guests612_it.sh`).
- **Between containers with OpenWrt 25.12 started by its own init:** the commands of E120 (`tests/integration/snmp612_it.sh`), steps 1 to 3 of E121 and the way back of E122 (`fleet612_it.sh`). For E122, the whole issue by a test server of Let's Encrypt with a DNS provider made up (`i29acme_tls_it.sh`, on Alpine); never with Cloudflare.
- **On a virtual machine with the image of the CI** (`fa05d43`): the commands of E123 but the module; the programs of E120 and E121 compiled for the processor of the i29, with an i29 that reads itself.
- **In a container:** E89 with the real `i29prod`; for E50, the file of the present system and the state of the rescue system. The button, the rescue system and the factory reset: [`ANTIBRICK_DESIGN.md`](ANTIBRICK_DESIGN.md#what-was-tested-and-how).
