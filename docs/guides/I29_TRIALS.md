# What has never run on the i29, and how to try it

A good part of this system has only been read, simulated or run on a virtual machine. This page says which part, and gives the trial of each thing: the commands, what must be seen, what it cuts. Which image the i29 has: [`STATUS.md`](../STATUS.md#what-runs).

- **For the session that has the router.** The trials that need a person with a phone next to the i29 are on a sheet in French: [`FICHE_ESSAIS_I29.md`](../history/FICHE_ESSAIS_I29.md).
- **It is not a list of work.** What is left, in what order and with what priority: [`PLAN.md`](../PLAN.md#what-is-left). Each trial names its line there.
- **After a trial:** the result goes in the [hardware log](../reference/HW_FINDINGS_2026-12-20.md) with the commit of the image, its line leaves `PLAN.md`, `STATUS.md` says the new state, and the trial leaves this page.

## Rules

1. **One change at a time**, and [`first_checks.sh`](../../tools/hwtest/first_checks.sh) (E1) before and after each trial. Put every setting back, and look that it is back.
2. Announce what cuts the network. For the cables and the Wi-Fi driver: `J1` connected, and somebody beside the i29.
3. **A switch is measured off, on, and off again.** A gain counts only if it goes away when the switch goes off.
4. Before and after: `dmesg | grep -cE 'APP_FATAL|RECOVERY'`. The number must not move.
5. **Stop** if the network stops, if a device cannot come back, or if that number moves: put the switch back, keep `logread` and `dmesg`, write it down, and do not go on to the next.
6. The switches are in memory only: a restart puts them back to off. One that brings a gain stays on alone for an hour, then for a night, before the next one. It becomes the default by a commit of its own, not before.
7. No address, network name or key in what is published.

**To hold a device on 2.4 GHz:** both bands have the same name, and `usteer` invites to 5 GHz a device heard at -60 dBm or better. Stop `usteer`, and refuse this one device on 5 GHz for 33 minutes: `ubus call hostapd.phy1-ap0 del_client`, with `ban_time` 2000000
(milliseconds; **2400000 is ignored without an error**, check with `list_bans`). Check its band before each figure. Afterwards start `usteer` again; the refusal ends by itself.

## What has never run there

| Function | Seen on the i29 until now | Trial |
|---|---|---|
| **Wi-Fi** | | |
| Guest network, isolation of the guests | **Passed live** on `d29ba5c` (`2026-12-28`, `0062`): phone joined `phy0-ap1` (`.152`, Internet OK) and `block_lan=true` blocked router/LAN (`11` pkts + `5` IPv6 dropped by `nftables`). `local_only=true`: in the image since `v6`, its rules seen on a virtual machine only | E21, E22, E45 **PASS** |
| New name or passphrase of a main network | On the air, nobody joined with it | E37 |
| Several passwords for one network | API + `hostapd.psk.radio0_1` written/cleared (§53); nobody joined with one | E23 |
| Disconnect a device, pause it, MAC filter | `kickStation` (`wlan2.1`) and `managePausedMacs` (`12` pkt dropped, `right_auto` stepped aside and returned) passed (§52); MAC filter left | E24 |
| Speed limit | `cake` `20 Mbit` capped `63.5 → 15.7 → 82.2 Mb/s` (§52) | E25 |
| Wi-Fi schedule | Its command, not its hour | E26; with a power cut E49 |
| Client limit, weak signals | In the configuration of `hostapd`; nobody refused nor disconnected | E18 |
| Band steering over a night; 802.11k neighbours typed by hand | Steering works (§41), 79 minutes without a needless move; the neighbours: nothing | T163 |
| Radio scan while the networks are on the air | **Passed live** on `d29ba5c` (`2026-12-28`): `12` clients on 2.4 GHz + `3` on 5 GHz stayed connected, `0` `rx_unknown_sender`. During a call: nothing | E73 **PASS** |
| New country with the networks on the air | `DE` and `FR` applied, a scan cut short recovered (§52) | E66, part 3 is left |
| Radar channels (52 to 144) | Nothing. Up to T169 our driver never asked the firmware to report radars: **closed on every image without it** | E66, part 3 |
| A Wi-Fi 6 device that sends voice, video and files at once | The firmware stopped once, probably for that (D15). Since image 15 the i29 no longer announces it (§44) | E67 |
| SSDP, printing, renewal of an address, a long stream of numbered UDP | ARP, mDNS and IPv6 discovery only | E20, E36, E5 |
| Renewal of the group key, counts of associations | Never counted | E6 |
| Restart of the Wi-Fi chip | 13 in a row, ten of them during a reload, nothing lost (§53) | E61 |
| Statistics of the Wi-Fi firmware, bytes received from a device | Read on both bands (§51). The failed frames are wrong (W23) | — |
| More frames in the Wi-Fi chip (`tx_frames`), and back in the switch when it restarts | **Active by default (`tx_frames=2048`, `q35/q36=2048`)** since `image18.3` (`db6d62e`): spontaneous `APP_FATAL` recovered in `4.1 s` (`11` back, `0` freeze) on `J1`; `T257` monitors rare `-71` loss | E82 (**PASS** on `J1`) |
| Protection of the data by RTS/CTS, no fast drop of the rates (both as Tenda's) | No gain next to the i29 (§45). A phone far away: nothing | E74 |
| **Cables and packet path** | | |
| Speed of a socket lowered | `lan1` `100f` → `auto` passed (§53) | E11 |
| Prefetch, short write-back, longer queues, checksums by the switch | `rx_prefetch`, `tx_short_sync`, `rx_csum` (`947,751` valid + `40` bad frames, `0` errors) passed (§52, §53) | E15 |
| GRO off | Passed (§52): `poll -11.6 %`, `rx_stack -20.5 %` (`gro` stays off: costs `5–6 %` cable→Wi-Fi 6, `T236`) | E13 |
| Frames that the switch passes without the processor (`right_fdb`, `right_auto`) | 929 to 941 Mb/s, a night of 17 h 36 (§45 to §47). The version that works in turns: 931 on average, no second under 800 (§55); a night: nothing | E81 |
| Frames between two cables that skip the bridge (`shortcut`) | 583 to 654 Mb/s, some minutes (§45) | E68 |
| A copy that does not first read what it overwrites (`copy_prepare`) | +8.4 %, 100 MB without a damaged byte (§55). A night: nothing | E78 |
| The guard that restarts the i29 when the network has stopped | It reads, it has never had to act | None: E7 says what to read if it acts |
| **System** | | |
| Reset button: short press, held at power-on, 5 s | Nothing on 6.12 | E47, E48, E70 |
| Factory reset, first sign-in without a password | Nothing. The Wi-Fi files are in the image itself since image 15 (§44) | E70 |
| A start confirmed without SSH | Seen on images 16 and 17 (§55) | — |
| Restore of the settings: from a file, from the copy outside `/overlay` | The copy is written, never read back | E8, E71, E72 |
| Installation of an image from the page of `/pro/` | **Passed** in prior live tests (and `E50` confirmed by maintainer) | E50 **PASS** |
| An image without the Wi-Fi files refused; the files kept by an upgrade | Raw image refused with `-n`, accepted without it (§55) | E46 |
| Alert when a network is not on the air | Only the alert of the connection watch | E16 |
| Slow clock under traffic for an hour | The three clocks, for some seconds | E19 |
| Restart when a processor is stuck, or at 125 °C; Wi-Fi off at 120 °C | Nothing | **Never provoked:** E1 reads that the protection is there |
| **`/pro/` and links** | | |
| The page itself in a browser | `pro_ui_check.sh` read/write `0` failures (§52) + phone check on `d143147` (2026-12-27) | E34 |
| Limit of wrong passwords, second factor, own password | `E27` (`-32004` on 6th try) and `E28` (TOTP replay refused) passed (§52, §53) | E27, E28, E35 |
| Webhook received | `POST /hook` received `200 OK`, chunked JSON (§52) | E29 |
| Home Assistant: entities and commands | Connection + health sent (§41), seen in HA (2026-12-25). `E30` `led` + `config_backup` passed (§52); remaining commands left | E30 |
| Settings fetched by the NAS | `i29-cfgexport` stream verified (`check` + `25` files, §52); NAS fetch left | E31 |
| LEDs, Wake-on-LAN | `E32` (`locate` timer) and `E33` (`sendWol` `102` B dummy MAC) passed (§52) | E32, E33 |
| Several i29 together (fleet) | Nothing | None: it needs a second i29, and `i29-acme` in the image (F7) |

Never tried either, and **not to be tried yet**: see [Not yet](#not-yet).

## On any image, nothing is cut

The tools are in `tools/hwtest/`: update the repository on the computer first. `ROUTER` is the address of the i29.

| # | What | Line |
|---|---|---|
| **E1** | **Is it well?** 15 s | N1, B6 |
| **E2** | **24 h at level 0**, the night included | N1, N1b, D14, R5, R12, R13 |
| **E4** | **Why a local download over the Wi-Fi is slow**: one minute, with a phone and a Linux computer on the cable, [two commands](../history/WIFI_LOCAL_DOWNLOAD_6.12.md#the-readings-that-settle-it) | S13 |
| **E5** | **The speed of the paths that were never measured**, below | S0, S8, R10, W9 |
| **E7** | **If the network stops again** (D14) | S4 |
| **E8** | Can the copy of the settings outside `/overlay` be read? | U7, A43 |
| **E75** | Are silent devices sent away? Ten seconds, below | W16 |

**E1.** Before and after every trial. It prints no address and no name:

```sh
ssh root@ROUTER 'sh -s' < tools/hwtest/first_checks.sh
```

The last line must be `== 0 failure(s)`. It also says `TAKE CARE` as long as the Wi-Fi files are in `/overlay` only (C1).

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

Between the cables it is done: 400 to 407 Mb/s each way, 84 frames of 803,698 lost at 300 Mb/s in UDP (§40). To compare: Tenda's system gives 439 to 550 Mb/s from the Internet to 5 GHz with 15 to 18 % of the processor.

**E7.** The image watches once a minute. When nothing has left by a plugged cable for two minutes, it keeps the reading in `/etc/i29_net_stall.txt`. If the gateway does not answer either, it restarts the i29, but never in
its first hour. **After a restart that nobody asked for, copy this file before anything else:**

```sh
ssh root@ROUTER 'cat /etc/i29_net_stall.txt' > stall.txt         # holds lines of the log: read it before you publish it
```

If the network is gone and the i29 has not restarted after five minutes: `i29-net-watch` on the serial console, then a restart.

**E8.** It only reads. The archive holds passwords: it goes at once.

```sh
i29-cfgbackup status                                             # number, date and size of the newest copy
i29-cfgbackup extract /tmp/copy.tgz && tar -tzf /tmp/copy.tgz | grep -c '^etc/config/'      # above 10
rm /tmp/copy.tgz
```

**E75.** A device that says nothing for five minutes may be sent away, and has to come back (W16):

```sh
logread | grep -c 'disassociated due to inactivity'        # 0: nobody was
logread | grep 'disassociated due to inactivity' | tail -n 20      # when, and which ones. Addresses: never in the repository
logread | head -n 1; uptime                                # how far back the log goes
dmesg | grep -c 'free IPC'                                 # W17. 0: no request was refused because two others were under way
silent() { for d in $(iw dev | awk '/Interface/ {print $2}'); do iw dev $d station dump; done | awk '/inactive time/ {printf "%d s ", $3 / 1000} END {print ""}'; }
silent                                                     # for each device, how long it has said nothing
```

Count `disassociated` only: `hostapd` writes a second line, `deauthenticated due to inactivity`, for a device that had already gone. **First reading, image 14, 2026-12-24, 14:32 to 20:05:** 14 lines with `inactivity`, 3 real removals, of two devices. Those looked at came back after 28 minutes and after two hours, not at once: devices that had left, not W16. **Second reading, 23:42 to 07:50:** no removal at all (§43). **Third reading, image 15, 2026-12-26, 4 h 44:** 45 removals of four devices, back after 0 to 8 s: W16 (§50). **Fourth reading, image 16, 2026-12-26, 4 h 45:** none, the same four devices present all along (§57).

After a stop of the network everybody is silent: such removals do not count. The same devices again and again on a normal day: W16 is real here. `0044` corrects it: E76.

## On any image, not during a watch

| # | What | Cuts | Line |
|---|---|---|---|
| **E43** | [The statistics of the firmware](../history/WIFI_LOCAL_DOWNLOAD_6.12.md#the-statistics-of-the-firmware), during a download at 2 m, on 2.4 GHz, then on 5 GHz, with `fw_drops` beside them | Nothing expected. A first time on the real chip: at worst it restarts, 5 s | W3, D13, S13 |
| **E45** | Two phones, one on the guest network of each band; with *Block Home LAN* on, `right_auto` must read `waiting`, and `on` again once it is off (`T216`) | The guest networks; cables ~400 Mb/s while isolation is on | W5, W6 |
| **E46** | The refusals: a raw image, a radar channel, below | Nothing | U6, B8 |
| **E16** | A network that is not on the air: who says it? | The guest network of E21 | A3 |
| **E10** | A scan while the networks are on the air | Nothing expected | W2 |
| **E6** | The group key renewed every 10 minutes, for an hour | The 5 GHz devices reconnect twice | W10, R6 |
| **E18** | Weak signals disconnected, client limit | The weak devices | U1 |
| **E19** | The slow clock for an hour, under traffic | Nothing expected | S11 |
| **E15** | Each switch of the packet path, one after the other, 4 minutes: [step 1](../reference/HARDWARE_MAX_6.12.md#test-on-the-i29) | Nothing expected | S7 |
| **E13** | GRO off: [commands](../reference/HARDWARE_MAX_6.12.md#gro-off-without-a-new-image) | The cables, some seconds, twice | S2 |
| **E11** | `lan1` at 100 Mb/s, then automatic | `lan1`, some seconds, twice | U1 |
| **E14** | `lan0` and `lan1` without the processor: [test](../reference/HW_BRIDGE_OFFLOAD_6.12.md#test-on-the-i29). Done on 2026-12-25 (§45, §46), and a night of `right_auto` (§47). No guest network | Nothing expected | S16 |
| **E12** | The Wi-Fi chip restarted on purpose, then with a reload in the middle | All the Wi-Fi, about 5 s each time | W1, D11, R8 |
| **E50** | The same image installed again from `/pro/` | Everything, about two minutes | U1 |

**E43.** Beside the statistics, the bytes received from the phone (`0027`): after an upload of a known size, its line `rx bytes` must have risen by a little more than that size.

**For W19**, once the first reading has passed without a restart of the firmware: walk away with the phone during a download, read `fw_stats` three times, 20 s apart, and `iw dev <interface> station dump` at the same moments. Expected: the two levels (`rssi`) of the phone fall in `fw_stats` and the signal of `iw` does not move. If those of `fw_stats` do not move either, `0053` needs another source.

```sh
iw dev phy1-ap0 station dump | grep -E 'rx bytes|signal:'        # before the upload, then after
```

**E46.** `raw.bin` is an image of the CI as it comes, without the Wi-Fi files. Only checks, nothing is written:

```sh
sysupgrade -T /tmp/raw.bin && echo accepted                              # accepted: the nine files go with the settings
sysupgrade -T -n /tmp/raw.bin || echo refused                            # refused, and it says why
ubus call i29pro setRadioConfig '{"band":"5g","channel":"100","htmode":"VHT80"}'     # "ok": false: radar channels stay closed
```

**E16.** Only with the guest network of E21 on 2.4 GHz, so that nobody loses anything:

```sh
ip link set phy0-ap1 down
sleep 660; cat /tmp/i29_wifi.alert             # Wi-Fi: 2.4 GHz without phy0-ap1
```

At the same time: a line in `logread -e i29-health`, the alert in `/pro/`, *Health problem* in Home Assistant, and the webhook if there is one. To bring the network back, switch the guest network off in `/pro/`, then on again:
`ip link set phy0-ap1 up` alone was not enough on the virtual machine. All the alerts must go away in the ten minutes after.

**E10.** One band, then the other. Since image 15 the driver waits for the end of the scan by itself (T148) before a network is added or removed.

```sh
iw dev phy0-ap0 scan ap-force | grep -c '^BSS'
iw dev phy1-ap0 scan ap-force | grep -c '^BSS'
```

It must give a number above 0 in some seconds, and `first_checks.sh` nothing new: both bands on their channel, with their devices. The button of `/pro/` (*Wi-Fi, VLAN & RF*) does the same.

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

Image 15 sends a device that stays below the threshold away **again every minute** (seen on the virtual machine): there, switch it off as soon as the line has appeared. Since T197 it is left alone when it comes back as weak: stay at the
same place for five minutes, **one line only** is expected.
For the limit, give `max_clients` the number of devices that the band has now: once they are back, one more must be refused. The Wi-Fi restarts at each change of the limit.

**E19.** `/pro/`, *System*, processor profile *Balanced*, then `iperf3 -c SERVER -t 3600` and E2 with `3600 60` in place of `43200`. No fault, no restart, and the temperature lower at rest than before.

**E11.** From the Wi-Fi or `J1`, not from `lan1`:

```sh
ubus call i29pro setLanPortSpeed '{"iface":"lan1","mode":"100f"}'; ubus call i29pro configGuard '{"action":"confirm"}'
sleep 10; cat /sys/class/net/lan1/speed        # 100
ubus call i29pro setLanPortSpeed '{"iface":"lan1","mode":"auto"}'; ubus call i29pro configGuard '{"action":"confirm"}'
sleep 10; cat /sys/class/net/lan1/speed        # 1000
```

**E12.** Three alone, then ten with a reload one second into each. About a minute each. The script stops at the first fault and changes nothing more, so that the i29 can be read as it is:

```sh
ssh root@ROUTER 'cat > /tmp/recoveries.sh' < tools/hwtest/recoveries.sh
ssh root@ROUTER '(trap "" HUP; sh /tmp/recoveries.sh 3 > /tmp/recoveries.log 2>&1 < /dev/null &)'
ssh root@ROUTER 'tail -n 5 /tmp/recoveries.log'                         # until "== end"
ssh root@ROUTER '(trap "" HUP; sh /tmp/recoveries.sh 10 reload > /tmp/recoveries.log 2>&1 < /dev/null &)'
```

Each line must say `recovered`, with as many clients as before. Take a phone on 5 GHz along: with D11 this band sends and no longer hears. A restart cures it.

## To install an image

**First complete it with the Wi-Fi files of the i29.** An image of the CI holds none; completed, the button and the factory reset cannot remove them (C1). Two ways to have it, on the computer of the owner; the result is never published. With `brew install squashfs` or `apt install squashfs-tools`:

```sh
python3 tools/i29_wifi_fw.py image FACTORY.bin CI-guard-squashfs-sysupgrade.bin next-i29.bin
```

Or with Docker, nothing to install. `FACTORY.bin`, the official firmware of Tenda, and `CI.bin`, the image of the CI, are in a folder **outside the repository**, here `~/i29-private`:

```sh
docker run --rm -v "$PWD:/r:ro" -v "$HOME/i29-private:/w" debian:trixie-slim sh -c 'apt-get update -qq && apt-get install -qqy squashfs-tools python3 > /dev/null && python3 /r/tools/i29_wifi_fw.py image /w/FACTORY.bin /w/CI.bin /w/next-i29.bin'
```

It must say `firmware: 9 files, ... all as expected` and give the SHA-256 of the result. Then, with the maintainer present and `J1` connected:

```sh
ssh root@ROUTER 'cat > /tmp/next.bin' < next-i29.bin
```

And on the i29. The settings, the names of the Wi-Fi passwords per device included, are kept:

```sh
sha256sum /tmp/next.bin                                                  # as on the computer
sysupgrade -T /tmp/next.bin && echo accepted
sysupgrade /tmp/next.bin
```

SSH is back in about four minutes (233 s for image 15). `first_checks.sh` then says `they are in the image: a factory reset keeps them`. **Way back:** the image before, completed or not, with the same two last lines: from image 14 on, the i29 keeps its nine files with the settings.

## With image 15 or 16

"Holds T170" to "holds T189", and T197: image 16. The others are in image 15 too.

| # | What | Must be seen | Line |
|---|---|---|---|
| **E51** | With the image that holds T162: the count of what `lan0` sends, below | The four numbers of `out by lan0` nearly equal. Done on image 15 (§52) | S14, S15 |
| **E66** | With the image that holds T148: a new country, a scan cut short and, **only if it holds T169 too**, channel 52, below. `J1` connected. 5 GHz is cut for about three minutes in all | At the new country nobody loses the network. The Wi-Fi firmware does not stop. Channel 52 is on the air after a minute of silence | W7, B8 |
| **E67** | With the image that holds T165: what the beacons announce (read, §44), then a video call during an upload, below | No line `Multi-TID`. The call and the upload go on; no `APP_FATAL` | W13 |
| **E68** | With the image that holds T152: the shortcut between two cables, below. Nothing is cut | The speed rises, or the load of the CPUs falls by half. A device that goes from the cable to the Wi-Fi keeps its network | S14 |
| **E69** | With the image that holds T166: a phone far from the i29 sends and receives, **before** the installation and after, below. The "before" is in §44. Nothing is cut | It sends at least as fast as before | W15 |
| **E73** | With the image that holds T168: a scan during a call, then a lower transmit power with devices connected, below. Nothing is cut | Nobody notices the scan. The signal at the phone falls and comes back with the power. No `APP_FATAL` | W14 |
| **E74** | With the image that holds T167: 2.4 GHz with the protection of the data, then without the fast drop of the rates, both as Tenda's, below. 2.4 GHz is cut for ten seconds at each change. **Done next to the i29: no gain (§45).** Left, only if somebody wants it: a phone far away | One of them makes the download clearly faster | W3, D13 |
| **E76** | With the image that holds T171: a phone that sleeps for ten minutes, then eight readings of the temperature at once, below. Nothing is cut | The phone stays connected, and the i29 knows that it is there. Eight temperatures, no error | W16, W17 |
| **E77** | With the image that holds T170: nothing is worse with a driver that takes 64 devices for each band, below. Nothing is cut | Every device of the house is there. `lost=0` and `unknown=0` after a day | W8, A8 |
| **E78** | With the image that holds T172: the copy that does not first read what it overwrites, below. Nothing is cut | The CPUs work less for the same traffic, and no frame is damaged | S15 |
| **E79** | With the image that holds T183, **after E43**: the signal of a phone that walks away while it downloads, below. Nothing is cut | It falls and comes back within some seconds | W19, T163 |
| **E80** | With the image that holds T184: Linux 6.12.122 in place of 6.12.112, below. Nothing is cut | The same readings and the same speeds as before the installation, then 24 h without a line of the kernel | T184 |
| **E81** | With the image that holds T186: `right_auto` with its addresses that leave in turns, [on its page](../reference/HW_BRIDGE_OFFLOAD_6.12.md#with-the-turns-e81). Nothing is cut | No second under 800 Mb/s from cable to cable, less than 1 % lost by UDP at 600 Mb/s, then a night | S16 |
| **E82** | With the image that holds T187, **after E4 and E43**: the Wi-Fi chip may keep 1024 frames, then 2048, instead of 32, below. The Wi-Fi is cut for about 5 s at each change | 2.4 GHz first: more than 45 Mb/s down, with larger aggregates and fewer segments sent again. The free buffers come back | W21, D13, S13 |
| **E83** | With the image that holds T189: the start confirmed without SSH, and the settings after the installation, below. Nothing is cut but SSH, for two minutes | `boot confirmed` twice, nothing about settings that wait | A43, A44, A47 |
| **E84** | With T258, once its script exists, on the image that runs and on the next one: cable to 5 GHz and to 2.4 GHz, both ways, three runs each, with a ping during the load. One Wi-Fi client, always in the same place. Loads the network; never during a watch | A table for each image: median, spread, state of the switches. A run with a drop of `lan0` does not count | D13, W21 |
| **E47** | Short presses of the button, under 3 s, in each mode of `/pro/` (LEDs, guest Wi-Fi, nothing, restart) | The LED, the network, nothing, the restart; a line `i29-button` in the log | U1 |
| **E48** | The button held at power-on | Below | G6, R3 |
| **E49** | A night with the Wi-Fi schedule and a power cut in the middle; the Internet cut at the same time for the second factor | The Wi-Fi is as the hour wants once the time is known; while no server gives it, on after 11 minutes (T197, from image 16). The sign-in page says that the time is not known | B4, B5 |

**E51.** Cuts nothing. Two wired computers, `iperf3 -s` on the `lan0` side. From the `lan1` side:

```sh
ssh root@ROUTER 'sh -s 40 "lan1 to lan0"' < tools/hwtest/frame_losses.sh &
sleep 3; iperf3 -c SERVER -t 30
```

`out by lan0: Linux, in and out of the queue, socket` gives four numbers. They must be equal within a few hundred. If the line says `this image does not count`, or if the fourth is far from the third, the new count is wrong: keep
`cat /sys/bus/platform/drivers/grx500-datapath/*/losses`, read twice.

**E66.** One part after the other, and the next only if the one before has passed. The new channel is not saved: a restart brings the usual one back.

```sh
dmesg | grep -cE 'APP_FATAL|RECOVERY'                      # note the number
iw reg set DE; sleep 5; iw reg set FR; sleep 5             # 1. a new country, twice
dmesg | grep 'TPC configured' | tail -n 4                  # two lines with DE, then two with FR
iw dev phy1-ap0 scan trigger ap-force; sleep 1; wifi down radio1; sleep 3; wifi up radio1       # 2. a scan cut short
sleep 10; iw dev phy1-ap0 info | grep channel              # channel 36, as before
grep -q 'no radar channel' /lib/modules/*/wave600_wifi.ko && uci set wireless.radio1.channel=52 && wifi reload      # 3. with T169 only, a radar channel: 5 GHz is silent for a minute
sleep 75; dmesg | grep 'reports radars'                    # Radio 1: the firmware reports radars. No line: no T169, the trial ends here
logread | grep 'DFS-' | tail -n 3                          # DFS-CAC-START, then DFS-CAC-COMPLETED success=1
iw dev phy1-ap0 info | grep channel                        # channel 52
```

Stay there for a quarter of an hour, with a phone that joins and downloads as on channel 36. Then:

```sh
logread | grep -c DFS-RADAR-DETECTED                       # how many radars the firmware believes to have heard
uci revert wireless.radio1.channel; wifi reload            # back to the usual channel
dmesg | grep -cE 'APP_FATAL|RECOVERY'                      # the same number as at the start
```

**No radar channel (52 to 144) without T169.** Up to it, our driver never asked the firmware to report radars: the i29 would stay on the channel of a radar, and the law does not allow that. If the firmware refuses the request, the channel does not start, and `dmesg` says `no radar reports`.
At each radar `hostapd` leaves the channel and draws another one, which may ask for a minute of silence too: on the simulated system 5 GHz was away for 62 s. That is what it must do, but probably without a radar: a note in Intel's driver
says that this chip hears some where there are none.

If parts 1 and 2 pass, `/pro/` can open the country (W7). Part 3 opens the radar channels only on the maintainer's word: it shows that the firmware takes the request, **not that it hears a real radar**. Nobody can check that at home.

**E67.** First on the i29. It cuts nothing. (Image 14 says `0x7001128a11c4`, `Multi-TID Aggregation Support: 7` and `Multi-TID Aggregation TX: 3`.)

```sh
for p in phy0 phy1; do iw phy $p info | grep -E 'HE MAC|Multi-TID'; done
dmesg | grep -c APP_FATAL                      # note the number
```

It must say `HE MAC Capabilities (0x0001128a1044)` for each band, or `(0x000112801040)` if the image holds T166 too, and nothing else. Then a phone with Wi-Fi 6 makes a video call of ten minutes while it sends photos or a film to a site, on 2.4 GHz, then on 5 GHz: that is voice, video and normal traffic at once. `dmesg | grep -c APP_FATAL` must give the same number before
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

**E69.** The same phone, at the same place, the same day, before the installation and after it. Choose the place on 5 GHz, where the i29 hears the phone at -70 to -78 dBm, and leave the phone there:

```sh
iw dev phy1-ap0 station dump | grep 'signal:'
```

Three times `iperf3 -c SERVER -t 20 -P 4` on the phone (it sends), three times with `-R` (it receives). The same on 2.4 GHz. What counts is the sending, on both bands: as fast as before, or faster. Slower in all three: write it down, and the two lines below.
After the installation, first look at what the i29 announces:

```sh
for p in phy0 phy1; do iw phy $p info | grep -E 'STBC|VHT Cap|HE MAC Cap|HE PHY Cap|PPE'; done
```

It must say, for 2.4 GHz and then for 5 GHz (typed on the whole simulated system, with OpenWrt's own scripts):

```
			No RX STBC
			HE MAC Capabilities (0x000112801040):
			HE PHY Capabilities: (0x0220000000008000000000):
				PPE Threshold Present
			PPE Threshold 0x79 0x1c 0xc7 0x71 0x1c 0xc7 0x71
			No RX STBC
		VHT Capabilities (0x03800076):
			HE MAC Capabilities (0x000112801040):
			HE PHY Capabilities: (0x0c20000000008000000000):
				PPE Threshold Present
			PPE Threshold 0x79 0x1c 0xc7 0x71 0x1c 0xc7 0x71
```

`RX STBC 1-stream`, or no line `PPE`: the image does not hold T166.

**E73.** A phone in a call over the Wi-Fi of the band, two metres from the i29. One band, then the other:

```sh
dmesg | grep -c APP_FATAL                                  # note the number
time iw dev phy1-ap0 scan ap-force | grep -c '^BSS'        # 1. about 10 s on phy1-ap0, 4 s on phy0-ap0
iw phy phy1 set txpower fixed 800                          # 2. 8 dBm, at once
dmesg | grep 'TPC configured' | tail -n 1                  # 64 or less after OFDM: 1/8 dBm
sleep 30; iw phy phy1 set txpower auto                     # back to the usual power
dmesg | grep 'TPC configured' | tail -n 1
dmesg | grep -c APP_FATAL                                  # the same number as before
```

1: the call goes on; before T168 it had a hole of four seconds on 5 GHz. 2: the signal that the phone shows (a "Wi-Fi analyzer") falls by 10 dB or more, then comes back; nobody loses the network. If the signal does not move although `dmesg` shows the new
limits, the firmware does not take them there: tell us, nothing is broken.

**E74.** One phone on 2.4 GHz, two metres from the i29, that does not move, and nobody else who downloads. At each letter the same download three times, from a computer on the cable (`iperf3 -c SERVER -R -t 20` on the phone), and note the three figures. With the statistics of E43 beside it, A and B also say
how many frames were sent twice.

```sh
P=/sys/module/wave600_wifi/parameters
again() { t=$(cut -d. -f1 /proc/uptime); wifi down radio0; wifi up radio0; sleep 20; dmesg | awk -F '[][ .]+' -v t=$t '$2 >= t && /protection mode|fast drop|AP started|APP_FATAL/'; }
cat $P/protection $P/fast_drop                             # A. 0 and -1: as today
echo 2 > $P/protection; again                              # B. RTS/CTS always, as Tenda's: "protection mode 2"
echo 1 > $P/protection; again                              # C. only where frames get lost, as Intel's driver starts
echo 0 > $P/protection; echo 0 > $P/fast_drop; again       # D. without the fast drop, as Tenda's: "fast drop off"
echo 2 > $P/protection; again                              # E. both, as Tenda's
echo 0 > $P/protection; echo 1 > $P/fast_drop; again       # A again, for the comparison: "fast drop on", and nothing of the protection
echo -1 > $P/fast_drop                                     # nothing is sent any more. A restart does the same
```

From B on, each letter must show `AP started`, once for each network: without it the band did not restart, type the letter again. A gain counts if the three figures of a letter are all above those of both A. Then the same letter on 5 GHz (`radio1`), where the protection may cost some speed. With a phone in Wi-Fi 6, D changes less than with an older one.

**E76.** 1: put a phone down, screen off, on 2.4 GHz, and type `silent` (from E75) now and then for ten minutes. 2: the rest.

```sh
silent                                                     # 1. never far above 20 s for a phone that sleeps in the house. Before T171 it kept growing
logread | grep -c 'due to inactivity'                      # does not grow, unless a device has left the house
for h in /sys/class/hwmon/hwmon*; do [ "$(cat $h/name)" = wave600 ] && t=$h/temp1_input; done
for i in 1 2 3 4 5 6 7 8; do cat $t & done; wait           # 2. eight temperatures, no error
dmesg | grep -c 'free IPC'                                 # 0
dmesg | grep 'cmd 0x0451'                                  # nothing: the firmware answers when it is asked about a silent device
```

**The last line, already in the first ten minutes of image 16:** if it says `timed out`, the firmware does not know this question. It is then asked once and the Wi-Fi goes on (`0056`, T197): write it down, and look whether sleeping phones are sent away.

A phone that leaves the house without a word is still sent away, after five to ten minutes.

**E77.** The house has too few devices to try the 33rd: this looks for harm, not for the gain.

```sh
iw phy | grep 'Maximum associated'                         # 64, once for each band
uci show wireless | grep maxassoc                          # a limit saved in /pro/ stays: with 32, the 33rd device is refused as before. /pro/, Wi-Fi, now goes up to 64
for d in $(iw dev | awk '/Interface/ {print $2}'); do echo "$d $(iw dev $d station dump | grep -c ^Station)"; done
grep -h ^mgmt $(find /sys -name dc_diag)                   # at once, after an hour, after a day
```

The last line counts the frames by which devices look for the i29, join it and leave it. `waiting` comes back to a few. `most` is the most that waited at once: near 127, the busy air of the block fills all the places. `full` above 0: some were refused, their devices ask again.
`lost` above 0: the chip did not give some back within ten seconds. `unknown` above 0: it gives them back in a way that the driver does not expect. The last two would be news: note them, with the hour.

**E78.** After E51, whose count it needs. Two wired computers, one on each side, and `iperf3 -c SERVER -t 600` between them. First the commands of
[step 9](../reference/HARDWARE_MAX_6.12.md#test-on-the-i29), then the figures, about five minutes, everything goes back to 0 at the end:

```sh
ssh root@ROUTER 'cat > /tmp/net_bench.sh' < tools/hwtest/net_bench.sh
ssh root@ROUTER sh /tmp/net_bench.sh -t 15 -r 2 -c '"base prepare prepareall cut cut+prepare"'
ssh root@ROUTER cat /tmp/net_bench.txt
```

A frame that this damaged would be thrown away by the computer that receives it, and sent again: with `prepare` on, a copy of a large file from one computer to the other must give the same checksum, and
`netstat -s | grep -i -E 'bad|checksum'` on the computer that receives must not rise. Then the same towards a phone on 5 GHz, where the copy is the same. Only then a day with the best value, somebody at home.

**E79.** Only after E43: this asks the firmware for its statistics every two seconds, and the first reading must have passed. `sig` gives a number to each device in place of its address, then its signal and its average.

```sh
P=/sys/module/wave600_wifi/parameters; F=/sys/bus/pci/devices/0000:01:00.0
sig() { for d in $(iw dev | awk '/Interface/ {print $2}'); do iw dev $d station dump | awk -v d=$d '/^Station/ {n++} $1 == "signal:" {s = $2} $1 == "signal" && $2 == "avg:" {print d, n, s, $3}'; done; }
sig; cat $F/fw_stats > /dev/null; sleep 20; cat $F/fw_stats > /dev/null; echo; sig    # 1. the first reading is only a start: the second one gives the signals
echo 2 > $P/stats_period; sleep 60; sig                                               # 2. from now on by themselves
for i in $(seq 40); do date +%T; sig; sleep 3; done                                   # 3. two minutes, while the phone walks away and comes back
dmesg | grep -c -E 'APP_FATAL|statistics: no answer'                                  # 4. 0
echo 0 > $P/stats_period                                                              # the way back. A restart does the same
```

At 3, walk to the other end of the house with a phone that downloads, wait there for half a minute, and come back. Its signal must follow at once, its average within some twenty seconds. The devices that say nothing keep their figures.
At 1, a device whose two figures are far from those of before had an old signal: note how many, they are what `usteer` was wrong about. At 4, above 0: back to 0 at once, and E43 again.
If the signal follows, leave 2 for a day, with E2 beside it, before it becomes the default.

**E80.** A new kernel touches everything, so nothing else is judged before this. On the image that runs, just before the installation, then on the new one after ten minutes, at the same place and with the same devices:

1. E1, and the three speeds of E5 from a phone at 2 m on 5 GHz: down, up, and from cable to cable.
2. On the i29:

```sh
uname -r; grep -c '^processor' /proc/cpuinfo               # 6.12.122 on the new one; 4
grep -E 'MemAvailable|SUnreclaim' /proc/meminfo            # as before, within 2 MB
dmesg | grep -c -E 'WARNING:|BUG:|Oops|rcu: INFO'          # 0
ls /etc/apk/keys                                           # openwrt-25.12.pem alone (T185)
date; sleep 60; date                                       # one minute on a watch too: the clock of the system is right
```

3. Two minutes for each switch that passed on image 15 (`shortcut`, `right_fdb`): the same gain, and it goes away with the switch.
4. E2 for 24 h, every switch off.

A speed that falls by more than a tenth, three times out of three: go back to the image before, measure again, and tell us both figures. If the new kernel does not start at all, the rescue system comes by itself after three starts.

**E82. Do not run it for now: on 2026-12-26 it froze the whole i29 twice, the second time after `step 4`** ([hardware log §54 and §59](../reference/HW_FINDINGS_2026-12-20.md)). If the maintainer wants it again one day: only with an image that holds T200, the serial console recorded, `tx_frames` at 32 and two `again`, nothing else. The last `restart, step` line says which part of the hardware stopped the i29. The bench and the stop rules are those of [the plan](../history/WIFI_LOCAL_DOWNLOAD_6.12.md#the-plan-full-speed-on-both-bands-without-loss). Nobody in a call: each `again` cuts the Wi-Fi for about 5 s, and devices take up to a minute to come back. 32 is the number of today, and serves for the comparison: the buffers already come back with it.

```sh
P=/sys/module/wave600_wifi/parameters/tx_frames
for T in /sys/bus/pci/devices/*/recovery_trigger; do :; done
frames() { grep ^tx_frames ${T%/*}/dc_diag; }
again() { t=$(cut -d. -f1 /proc/uptime); echo $1 > $P; echo 1 > $T; sleep 60; dmesg | awk -F '[][ .]+' -v t=$t '$2 >= t && /asked to stop|MAC_EVENT|of the chip are|may hold|RECOVERY COMPLETED/'; frames; }
frames                                                     # A. param=0 told=32
again 32; again 32                                         # B. told=32. The first may cost up to 64 buffers, as every restart until now. The second none: free + held the same, within 20, and lost=0. Else stop, and tell us
again 1024                                                 # C. told=1024
again 32                                                   # B again
again 2048                                                 # D. told=2048
again 0                                                    # as before the trial. A restart of the i29 does the same
```

At each letter from B on, five minutes of calm, then three downloads and three uploads on each band with `fw_stats`, `fw_drops`, `frames` and a ping to the client beside them. During a download, `held` says how many frames the chip has: if it never goes above 100 with 1024 allowed, the number was not the limit.
Each `again` makes the chip stop on purpose: the line `FW MAC_EVENT_IND ... core=2 line/cause=830` right after `asked to stop` is that, not a fault. Any other assertion is one. **Stop, and `again 0`,** if `lost` is above 0, if `free` + `held` falls from one letter to the next, or if `free` stays under 2048 when nothing runs.

Then, with the smallest number that gives the full speed: both bands at once, UDP, a phone far away (E69), the speeds between the cables; three restarts during a download (`recoveries.sh 3`, as in E12), after which `buffers` is what it was; 24 h with E2 beside it.

**E83.** Ten minutes after the first start of the new image, from the computer. SSH stops for two minutes and comes back by itself; if it does not, restart the i29 (`/pro/` has the button). The Wi-Fi and the cables go on.
The first `sleep` waits for the next round of the health guard: every five minutes, it starts SSH again when it finds it stopped.

```sh
ssh root@ROUTER 'i29-state version; i29-cfgbackup status'      # version 1, layout 1, twice (installed on 2026-12-20); a copy, and no line "could not be put back"
ssh root@ROUTER '(sleep $((320 - $(date +%s) % 300)); /etc/init.d/dropbear stop; killall dropbear; /etc/init.d/i29-confirm start; sleep 130; /etc/init.d/dropbear start) >/dev/null 2>&1 </dev/null &'
sleep 480; ssh root@ROUTER 'logread | grep -E "dropbear.*(Terminated|Not back)|i29-confirm"; i29-state status'
# "boot confirmed" twice, the second between "Terminated by signal" and "Not backgrounding"; main system, 0 attempt(s) not confirmed
```

If the log says `boot not confirmed, neither SSH nor /pro/ answers`: nothing is broken, but do not switch SSH off for good, and tell us. A full `/overlay` and a copy that cannot be unpacked are not provoked on the i29: they were on the virtual machine.

**E48.** Cut the power, press the button, give the power back, and hold it until the LED turns blue: about 12 s. On `J1`, the guard says why it starts the rescue system. A computer on LAN1 with the address `192.168.2.2` answers to
`ssh root@192.168.2.1`, with the usual password. Look, write nothing, and leave with `reboot`: the main system starts, and `i29-state status` says `0 attempt(s) not confirmed`.
Pressed too late, the main system starts with the button held, and letting it go after 5 s is a factory reset: that is why this trial waits for a completed image.
**Never on Tenda's system, nor on an i29 without the guard:** there, the same press is always a factory reset.

## The long runs

On one image, unchanged, once D14 is explained. They are the [release criteria](../STATUS.md#release-criteria).

| # | What | How | Line |
|---|---|---|---|
| **E60** | 24 h on 2.4 GHz, 24 h on 5 GHz, 24 h on both | E2 with `86400`, and a device that downloads on the band | R5, G3 |
| **E61** | 100 restarts of the Wi-Fi chip | E12 with `100`: two hours at most, with `tx_frames` at 32 or the number that E82 has kept: at 0, each restart loses up to 64 of 9215 buffers (A28). `buffers` must not fall round after round | R8, G4 |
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

Once all the rest has passed, on an image that holds the Wi-Fi files (E1 says it), with a backup downloaded from `/pro/` and `J1` connected.

| # | What | Must be seen | Line |
|---|---|---|---|
| **E70** | Factory reset: 5 s on the button | The i29 comes back with default settings **and its Wi-Fi files**. `/pro/` asks for a password before anything else. Restart once more: the old settings are then out of the flash | A12, C1, U1 |
| **E71** | The backup restored from `/pro/`, confirmed within 60 s, then a restart | The same networks, passwords and links as before. The administrator's password is the new one | U7 |
| **E72** | From the rescue system of E48, the main system written again: `i29-flash IMAGE SHA256`, **without** `nosettings` | The settings come back by themselves, from the copy of E8. On 2026-12-20 it was done with `nosettings`. With T189, `i29-cfgbackup status` still shows the request in the first five minutes if the power was cut; if `/pro/` says "Settings not put back", choose there | U7, A43 |

## Not yet

| What | Why | Waits for |
|---|---|---|
| Another country, channels 52 to 140, by any other way than E66 | Can stop the Wi-Fi firmware. `/pro/` refuses them | W7, E66 |
| 160 MHz | In the driver, never tried, not even simulated. `/pro/` refuses it | W7, after E66 |
| Change of channel without a cut | The driver does not offer it to `hostapd` | W7, after E66 |
| `short_path` 3 for more than some minutes | The network stopped with it | D14; then [reading 6](../reference/NETWORK_STOP_2026-12-23.md#on-the-i29-in-this-order) |
| `shortcut` 2 | Gives received buffers to an output, as `short_path` 3 | D14 |
| `flow_offloading_hw` | Never in this configuration: it takes routed traffic only | — |
| More than 32 devices per band | The driver stops there up to image 15, and the house has 18 | W8, E77 |
| More than two networks per radio, IoT network | One guest network with real devices comes first (E21) | W5 |
| Channel "Auto (ACS)" | Would switch the band off | A survey of the channels |
| Factory reset, 5 s on the button | The last trial of all, with the maintainer | E70 |
| A kernel stuck on purpose, a chip heated to 120 °C, `/overlay` broken on purpose, the network driver removed | Tried on virtual machines. On the i29 the risk is for nothing | — |
| `tenda_restore.py write`, U-Boot or its environment | Only to save an i29 that does not start any more | — |

Nothing to do by hand for these: they are in the image, and only a rare event shows them. An `EAPOL` frame without its mark (`0023`), a cut beacon (`0024`), a beacon that changes (`0049`), a driver that fails to load (`0030`), a port of the switch removed (`0011`).
WMM, U-APSD and RADIUS have no trial yet (W11).

## Where these commands were typed

None of this page has run on the i29. `first_checks.sh`, `run_log.sh`, `recoveries.sh` and `cold_boots.sh`, and the commands of E6, E10, E16, E18 and the third line of E46: on a virtual machine with OpenWrt 25.12, `/pro/` and
simulated radios, a false Wi-Fi chip for the recoveries. For E18, the simulated client was sent away, came back, and was sent away again a minute later. E8, E46 and the commands of the installation: the programs of image 14 in a container, nothing written. The Docker line: with a real image of the CI and Tenda's file.
E4: its page in a browser on a PC, its program on a model of the network with five faults. E4 and E51: `frame_losses.sh` in QEMU, on the files of the real driver. E66: on the same virtual machine, all but the lines of the driver (`TPC configured`, `APP_FATAL`), which the real driver wrote on the false chip; part 3 on the simulated chip with the whole image, once in peace and once with a radar made up after 40 s on channel 52. E74, E75 and E76: on that same system too; the simulated chip got the messages of E74, it has no speed to show, and its client slept for nearly three minutes with a limit of 30 s (E76), where its Wi-Fi chip always has 62 degrees. E77: there too, with 65 clients on each band. E67, and the last command of E69: on the
simulated chip with the whole image, with the driver of image 14 and with the new one. E68: the commands of step 8 and `net_bench.sh` in QEMU, on the files of the real driver; the move from the cable to the Wi-Fi through the real bridge.
E78: the commands of step 9 and `net_bench.sh` in QEMU, on the files of the real driver.
E79: with BusyBox and the real driver on the false firmware, with shorter waits and the two paths of that test, while the signal of a client fell by 1 dB every half second.
E80: on the virtual machine with the whole image and its kernel 6.12.122; that machine has one processor, not four.
E81: by `follow.sh` in QEMU, in front of the real bridge, without `iperf3`.
E82: with OpenWrt's BusyBox and the real driver on the false firmware, with waits of 8 s and the paths of that test. The number 830 was read in the firmware of the i29; the false one gives 0.
E83: on the virtual machine with the whole image, installed with the new guard and rescue system: it says version 2.
E11: `/pro/` with false programs, `netifd` in a container. E13, E14 and E15: in the tests of their own pages. The button, the rescue system and the factory reset: [`ANTIBRICK_DESIGN.md`](ANTIBRICK_DESIGN.md#what-was-tested-and-how).
