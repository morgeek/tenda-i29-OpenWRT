# Offering this work to OpenWrt

Maintainer's goal, 2026-12-22: as much of this project as possible should be able to join the community's. Rules read on 2026-12-22
in [`openwrt/openwrt`](https://github.com/openwrt/openwrt) and [`openwrt/packages`](https://github.com/openwrt/packages). Read them again before each submission: they change.

**Ready to read since 2026-12-23: seven patches, with what each one needs, and what the others need: [`upstream/patches/`](upstream/patches/README.md).** None has been sent.

## What can go where

The last column is our reading of the code and the rules. Nobody at OpenWrt has been asked yet.

| Work | Where | What stands in the way |
|---|---|---|
| Band steering fix in usteer (dialog token) | [openwrt/usteer](https://github.com/openwrt/usteer) | **Closest to ready.** Report written, tested in a VM, not sent: [`upstream/usteer-dialog-token.md`](upstream/usteer-dialog-token.md) |
| Wi-Fi driver patches (`wave600-gen6b/`) | First the port they apply to, [mordesku/openwrt-tp-link-ax50](https://github.com/mordesku/openwrt-tp-link-ax50) | They apply on `04bbf10`, not on its current head ([`SIMILAR_PROJECTS.md`](SIMILAR_PROJECTS.md)); `0012` and `0013` work on the i29 (ARP, mDNS and speed measured on 2026-12-22, not every protocol); `0010` alone was not enough there, and `0011` has no test of its own; `0019` and `0020` run there since 2026-12-22, 12 h 44 without an assert |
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
