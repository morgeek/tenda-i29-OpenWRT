# Patches prepared for other projects (T134)

**Nothing here has been sent, and nobody there has been asked.** Seven patches are ready to read, each on the version of the project
that was current on 2026-12-23. Only the maintainer signs and sends them ([rules](../UPSTREAMING.md)).

## Ready to read, in the order we would send them

| Patch | For | What it repairs | Needs | Tested | Not tested |
|---|---|---|---|---|---|
| [`usteer/0001`](usteer/0001-band_steering-send-BTM-requests-with-a-nonzero-token.patch) | [openwrt/usteer](https://github.com/openwrt/usteer), on `e654981` | A client that uses wpa_supplicant ignores band steering: it is disconnected 10 s later instead of moving | Nothing. Report: [`usteer-dialog-token.md`](../usteer-dialog-token.md) | On this version, 2026-12-23, OpenWrt 25.12.0 in a virtual machine with simulated radios ([`wifi612_vm.py`](../../../tests/vm/wifi612_vm.py)). Without: request ignored, link lost after 10 s, on 5 GHz after 17 s. With: on 5 GHz within a second, no disconnection | A real phone |
| [`uhttpd/0001`](uhttpd/0001-ubus-limit-failed-logins-per-address.patch) | [openwrt/uhttpd](https://github.com/openwrt/uhttpd), on `93b05e0` | Passwords can be tried without limit over `/ubus` | A question first: do they want this limit, and with which numbers? They are fixed in the code. 134 lines | The same change on the same version: [`test_login_limit.py`](../../../research/kernel-6.12/uhttpd/test_login_limit.py), against the real `uhttpd` and `rpcd` of 25.12.7 | uhttpd's own tests; LuCI |
| [`ax50/0001`](openwrt-tp-link-ax50/0001-wave600-ignore-beacons-shorter-than-their-fixed-part.patch) | [mordesku's port](https://github.com/mordesku/openwrt-tp-link-ax50), on `83b3300` | A beacon that is too short fills the log with kernel warnings | Nothing | See below | See below |
| [`ax50/0002`](openwrt-tp-link-ax50/0002-wave600-accept-clients-whose-address-holds-88-8e.patch) | The same | One random address in 65,536 cannot connect | Nothing | See below | See below |
| [`ax50/0003`](openwrt-tp-link-ax50/0003-wave600-fix-NULL-pointer-in-the-stuck-IRQ-diagnostic.patch) | The same | Kernel fault when the Wi-Fi port is taken away | Nothing | See below | See below |
| [`ax50/0004`](openwrt-tp-link-ax50/0004-wave600-check-the-address-of-a-received-frame.patch) | The same | Kernel fault when the firmware gives a wrong address | `0002`, just before it in the file | See below. Ours, in another form, runs on the i29 | See below |
| [`ax50/0005`](openwrt-tp-link-ax50/0005-wave600-stop-the-recovery-when-the-probe-fails.patch) | The same | A load that fails leaves a recovery running in freed memory | Nothing | See below | See below |

**The five patches for the port:** compiled for the GRX350 without a warning, with the kernel of our image (6.12.112). Our own versions
([`wave600-gen6b/`](../../../research/kernel-6.12/wave600-gen6b/README.md) `0024`, `0023`, `0011`, `0007`, `0030`) pass on the fake
firmware. The versions here were **not run**: neither on the fake firmware, which is made for our driver, nor on an AX50. Say so when
sending them, or ask the port's author to try them.

## Before sending one

In a clone of the project, on the version named above:

```sh
git am /path/to/0001-....patch
git commit --amend --reset-author --signoff      # your name and e-mail address, as set in git
git format-patch -1                              # or push to your fork and open a pull request
```

- Read the change until you can explain each line.
- Say that an AI helped, and for what. The last commits of `usteer` and `uhttpd` do it with a line `Assisted-by: Claude:<model>`;
  `openwrt/packages` asks for a sentence and no such line.
- Add what was tested, from the table.

## The others, and what each one needs

| Work | Where | What it needs first |
|---|---|---|
| `offload/0001`, a flowtable can bind to the Wi-Fi interfaces | The port | It still applies on `83b3300`. A test on hardware: written and simulated only |
| `wave600-gen6b/` `0012` (group frames as unicast), `0013` (receive buffers returned by the hardware) | The port | `0013` comes from the port's own `83b3300`: nothing to send. `0012` has to be written again on the port's new driver, and tried on an AX50, whose firmware is another one |
| `0018` with `0026` (a recovery and a command at the same time; a recovery tried again), `0028` (group key counter) | The port | To write again: the port has its own multi-SSID and recovery code since 2026-12-17. First check there that each defect is still present. Then a run on the i29 |
| `0002` (several SSIDs), `0005`, `0009` | The port | Nothing to send as it is: the port has its own multi-SSID code, `0005` is the work of NexeliaWRT, and part of `0009` came from the port |
| `0001`, `0004`, `0008`, `0010`, `0014`, `0019`, `0020`, `0025`, `0029` (firmware of the i29's generation) | The port, as support for a second chip version | To be asked: does the author want `gen6b`? Then one series. The i29 has run a full night (12 h 44) without a firmware assert |
| `0003`, `0006`, `0027` (memory, antennas, received bytes) | The port | `0003` and `0006` still apply. To read again on the new driver; `0027` runs on the i29, its value is still to be compared there |
| `0022` (the signal of a client when it associates) | The port | Read in the firmware of the i29's generation only: to read in the AX50's first. Then a run on the i29 |
| `datapath/`, `offload/0002` to `0004` (network speed) | The port | Measures of each switch on hardware. Too large for one series: `0001` (measure) and `0007` (queues) first. `0006` is half of a change by the port's author |
| `soc/992`, `993`, `994` (MIPS with EVA) | Linux, `linux-mips` | **Not ours: written by Grische**, who should send them. The three defects are still in Linux `master` on 2026-12-23. Not known whether they were sent already. We can offer a test report: they run on the i29 |
| [`uci/100`](../../../research/kernel-6.12/uci/README.md) (a full storage empties the settings file) | [openwrt/uci](https://github.com/openwrt/uci) | Nothing much: the defect is still there on 2026-12-23. To read once more, and to run uci's own tests |
| `soc/989` (the restart after a stuck processor, MIPS) | Linux, `linux-mips` | To check on Linux `master`, where nobody looked yet. Tested on a virtual machine with four processors (6.12.112), which stops for ever without it |
| [`hostapd-follow-channel.patch`](../../../research/kernel-6.12/wifi-scripts/hostapd-follow-channel.patch) (a new channel is announced, the devices follow) | `openwrt/openwrt`, package `hostapd` | It applies to 25.12. On `main` the file has changed (read on 2027-01-01): to write again there, without `iface_may_follow()`, the switch of our image. Tested with simulated radios and a client |
| `wpa_supplicant` is not started for an access point, and the Wi-Fi does not wait 30 s for it (two lines in [`port/apply.sh`](../../../research/kernel-6.12/port/apply.sh), `T246`) | `openwrt/openwrt`, `hostapd` and `wifi-scripts` | To write as a patch, and to ask whether the service may follow the settings. On the i29 since image 18.1 |
| `wave600-gen6b/` `0066` to `0077` (times of the firmware's answers, RTS threshold, network modes, 127 devices, the end of the driver, U-APSD, change of channel, beam forming) | The port | Each one after its trial on the i29, and to compare with the port's own code first |
| `datapath/0030` (the buffers that the chip was about to give back when it stopped) | The port | After E88 on the i29 |
| `soc/988` (the build folder in the vDSO's build ID, MIPS) | Linux, `linux-mips` | The same lines are still in Linux `master` (7.4, read on 2026-12-25). One line to add; tested by building 6.12.122 in two folders |
| `soc/990`, `995`, `996` (watchdog, CPU frequency, console clock), `991` (SPI) | The port, or [grische's Linux 6.18](https://github.com/grische/linux/tree/intel-mips-xrx500-v6.18) | Compare with grische's versions; a device tree binding for each new driver |
| `soc/998` (restart at 125 °C on the processor) | The port | A device tree zone for each board. Tested with false sensors only |
| `soc/997` (PHY setting) | Nowhere | It did not cure what it was made for: the fault was in the switch at the other end ([D12](../../history/LAN0_LINK_DROPS.md)) |
| Support of the Tenda i29 | `openwrt/openwrt` | The chip has to be accepted there first, and the licence of the Wi-Fi firmware settled |
