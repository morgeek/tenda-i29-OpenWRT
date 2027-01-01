# Offering this work to OpenWrt

Maintainer's goal, 2026-12-22: as much of this project as possible should be able to join the community's. Rules read on 2026-12-22
in [`openwrt/openwrt`](https://github.com/openwrt/openwrt) and [`openwrt/packages`](https://github.com/openwrt/packages). Read them again before each submission: they change.

**Ready to read since 2026-12-23: seven patches, with what each one needs, and what the others need: [`upstream/patches/`](patches/README.md).** None has been sent. Which project gets what, in which order: [below](#the-projects-this-work-can-help).

## The projects this work can help

Asked by the maintainer on 2027-01-01. Each line was alive on that day. In the order of what it brings for the work it takes; the patches themselves, with what each one needs: [`patches/`](patches/README.md).

| Project | Who it helps | What we can give | In which form, and what comes first |
|---|---|---|---|
| [openwrt/usteer](https://github.com/openwrt/usteer) | Everybody with several access points on OpenWrt: devices on `wpa_supplicant` ignore band steering and are cut off | One line, with its proof on a virtual machine | A pull request. Nothing else |
| [mordesku's port](https://github.com/mordesku/openwrt-tp-link-ax50), which ours is built on | The owners of a TP-Link Archer AX50, and every board with the GRX350 and the WAV654 | Five small repairs of the driver, ready. Then, to talk over with its author: the second firmware (`gen6b`), U-APSD, the RTS threshold, more than 64 devices, a change of channel that the devices follow, the client mode for that second firmware (they wrote the one of theirs), buffers lost at a restart of the chip | Pull requests, one by one. What the i29 has measured goes with each. **The fake firmware** ([`mock/`](../../research/kernel-6.12/wave600-gen6b/mock/README.md)) may be worth more to them than the patches: it runs the driver without a router and finds what comes in the wrong order |
| [NexeliaWRT](https://github.com/nexelia/NexeliaWRT) | The same router, on Linux 7.3 | The same five repairs: the driver has the same origin. We owe them three corrections | An issue with a link to what the port has taken, not the same pull request twice |
| [openwrt/openwrt](https://github.com/openwrt/openwrt), `hostapd` and `wifi-scripts` | Every access point on OpenWrt: a new channel in the settings cuts the Wi-Fi for some seconds, where the devices could be told. And small ones: 3.4 MB of memory for a `wpa_supplicant` that nobody uses | [`hostapd-follow-channel.patch`](../../research/kernel-6.12/wifi-scripts/hostapd-follow-channel.patch), and the two lines of [`port/apply.sh`](../../research/kernel-6.12/port/apply.sh) for the second | To write again: both are for 25.12, and `main` has another `hostapd.uc` since. The first after E99 on the i29, without the switch of our image |
| [openwrt/uci](https://github.com/openwrt/uci) | Every OpenWrt: a storage that is full can leave an empty settings file | [`uci/100`](../../research/kernel-6.12/uci/README.md), with its test | A pull request, after uci's own tests |
| [openwrt/uhttpd](https://github.com/openwrt/uhttpd) | Every OpenWrt with a page | A limit on failed sign-ins | A question first: do they want it there |
| Linux, `linux-mips` | Boards with several MIPS processors: a restart that hangs after one of them is stuck; a kernel that is not the same in two folders | `soc/989`, `soc/988` | Two patches by mail, after a look at the present `master` |
| [grische's Linux for xRX500](https://github.com/grische/linux) | The FRITZ!Box with this processor, and the way of the chip into Linux | A report: the MIPS corrections run on a second board, for days. Our readings of the watchdog, the clock and the switch | A mail or an issue on OpenWrt's forum: that repository takes no issues |
| The OpenWrt wiki and forum | The owners of an i29, and of the [Tenda TX9 Pro](https://forum.openwrt.org/t/tenda-tx9-grx500/137905), the closest board, where nobody has an image yet | The board, the pads of `J1`, the recovery by LAN1, the layout of the flash, how to install and to go back | Written by the maintainer in their own words: the forum removes what an AI has written |
| Home Assistant, its community forum | Who has any OpenWrt access point and wants its devices in Home Assistant | The [alerts blueprint](../guides/HOME_ASSISTANT.md), and `i29-mqttd` as an example of a small program in C that announces itself by MQTT | After E30. The blueprint alone is useful without an i29 only if its sensors exist there: to say |

**What stays here:** the files of Tenda, Intel and MaxLinear, and what was found in them beyond names and offsets; whatever touches the security of somebody's device ([the rule](../../AGENTS.md#1-never)); every address, name or log of a home.

## What can go where

The last column is our reading of the code and the rules. Nobody at OpenWrt has been asked yet.

| Work | Where | What stands in the way |
|---|---|---|
| Band steering fix in usteer (dialog token) | [openwrt/usteer](https://github.com/openwrt/usteer) | **Closest to ready.** Report written, tested in a VM, not sent: [`upstream/usteer-dialog-token.md`](usteer-dialog-token.md) |
| Wi-Fi driver patches (`wave600-gen6b/`) | First the port they apply to, [mordesku/openwrt-tp-link-ax50](https://github.com/mordesku/openwrt-tp-link-ax50) | They apply on `04bbf10`, not on its current head ([`SIMILAR_PROJECTS.md`](../history/SIMILAR_PROJECTS.md)); `0012` and `0013` work on the i29 (ARP, mDNS and speed measured on 2026-12-22, not every protocol); `0010` alone was not enough there, and `0011` has no test of its own; `0019` and `0020` run there since 2026-12-22, 12 h 44 without an assert |
| SoC support: watchdog, SPI, CPU frequency (`soc/`) | The same port, or [grische's 6.18 work](https://github.com/grische/linux/tree/intel-mips-xrx500-v6.18); fixes that are not specific to the chip belong in Linux | Compare with what grische already has. The three MIPS EVA fixes in this folder (`992` to `994`) are grische's own: only a test report can be offered for them |
| Tenda i29 device support (device tree, image recipe) | `openwrt/openwrt`, branch `main` | `main` has no `xrx500` subtarget and its Lantiq target is on Linux 6.18: the chip must be accepted first. The Wi-Fi firmware needs a licence that allows redistribution |
| Hardware facts, `J1` pinout, LAN1 recovery | The OpenWrt wiki and forum | Written by the maintainer: the forum removes AI content |
| `/pro/`, `i29prod`, `i29-mqttd` | Stay here, as a separate package | Made for one device; parts would have to be made generic first |
| Tenda and Intel binaries (stock images, U-Boot, Wi-Fi firmware) | Nowhere | Proprietary; none in the tree since 2026-12-22 |

## Before a submission

1. **The maintainer understands every line** and can explain it in review.
2. **One change per patch.** The subject has a prefix (`lantiq: ...`) and at most 60 characters; the body says what and why, in lines of 100 characters at most.
3. **`Signed-off-by` is added by the maintainer, never by a tool**, with a real name and a real e-mail address. GitHub's `noreply` addresses are refused, and author and signature must match.
4. **AI assistance is disclosed**: one sentence in the description on what it was used for and what was reviewed and tested. No trailer naming a tool and no link to a session. This is written in the [AI policy](https://github.com/openwrt/packages/blob/master/AI_POLICY.md) of `openwrt/packages`. We found no equivalent text in `openwrt/openwrt`, so we apply it there too. Seen on 2026-12-23: recent commits of `openwrt/usteer` and `openwrt/uhttpd` carry a line `Assisted-by: Claude:<model>`. There, follow what the project does.
5. **Comments and forum posts are written by the maintainer**, not by an AI. No agent opens a pull request or replies on its own.
6. **Origin and licence:** an SPDX header in every new file, and credit for code taken from TP-Link, ASUS, MaxLinear, mordesku, NexeliaWRT or grische. No code from a source with an incompatible licence.
7. **Tests:** say what was run, on which revision, and where (build, virtual machine, i29). Never claim a test that was not run.
8. **Patches are refreshed with OpenWrt's own command** (`make target/linux/refresh` or `make package/<name>/refresh`), not written with `git diff`.
9. **A new device** needs three sections in its commit message: hardware, flash instructions with the way back to stock, and where each MAC address comes from.

Our commits here keep their usual form. Commits sent to OpenWrt are prepared again to follow this list.
