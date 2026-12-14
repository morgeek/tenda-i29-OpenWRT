# M7 / Gate G1 — Recent kernel keeping Wi-Fi 6 (WAV600) + PPA: source availability

Status: **second pass, 2026-12-14 — verdict revised, see the section below** (first pass: desk research). Several sources could not be read
(OpenWrt i29 ToH page blocked, Tenda GPL pages 404, prpl GitLab search thin): most negative findings
are *absence of evidence*, not proof. Verdict to be revisited when the items in "Next steps" return.

## Verdict (first pass — superseded for Wi-Fi 6 by the second pass)

| Target | Rating | Why |
|---|---|---|
| Kernel 5.15 / 6.x **with** WAV600 + PPA | **Not feasible today** | No public WAV600 driver source for any 5.x/6.x kernel was found; PPA / MPE / CBM / datapath / GSWIP-3 exist only as vendor (Intel UGW) patches for 4.9. |
| Kernel 4.9.x newer than 4.9.206 (e.g. 4.9.337) **with** WAV600 + PPA | Feasible with major effort, **if** the UGW patch set + WAV600 sources are obtained | Community builds from Intel UGW 7.5.1.x GPL drops booted 4.9.268. |
| Kernel 4.14 | Attempted by the community: built, **panicked** (MIPS GIC IRQ changes); abandoned | — |
| Mainline kernel **without** Wi-Fi 6 / PPA | Major porting effort (no xrx500 support upstream), loses the features the maintainer wants to keep | Rejected by the maintainer's goal. |

## Second pass (2026-12-14) — a working Linux 6.12 port exists ✔

**`mordesku/openwrt-tp-link-ax50`** (<https://github.com/mordesku/openwrt-tp-link-ax50>, branch
`archer-ax50v1eu`, last push 2026-12-13): OpenWrt **25.12.6 on Linux 6.12.112** for the TP-Link
Archer AX50 v1 = **GRX350 + WAV654**, the same SoC family and Wi-Fi generation as the i29. Checked
through the GitHub API:
- ✔ a `target/linux/lantiq/xrx500` target (`config-6.12`, `image/xrx500.mk`) and GPL-2.0 kernel
  patches `410`–`419`: GRX500 GSWIP MDIO, **ethernet datapath**, GPIO, PCIe, **`wave600` Wi-Fi**,
  DSA tag + switch, **PAE** and **UMT** (`418`, `419` — PAE = the GRX500 packet engine: offload
  status to be checked).
- ✔ Issue #1 (2026-11-30): both radios (`phy0` 2.4 GHz, `phy1` 5 GHz) up with the **`wave600_wifi`**
  cfg80211 driver — a *reimplemented* FullMAC driver (vendor iwlwav/mtlk used as reference) — and a
  known limit: **one SSID per radio** (second VAP fails with `-ENOSPC`).
- ~ Vendor sources for reference/fallback (kernel 4.9 only): <https://gitlab.com/prpl-foundation/intel/iwlwav-dev>
  (branches `ugw-8.4.1`, `ugw-8.4.2-cleanup`), <https://github.com/prplfoundation/feed-intel>
  (archived, `intel-19.07`: `ppa`, `directconnect_dp`, `intel_mips`, switch API), TP-Link AX50 v1 GPL
  (UGW 7.5.1.x), <https://github.com/Aleck59/ax50-openwrt> (prplWrt 19.07/4.9, PPA disabled).

**Revised verdict:** a recent kernel **with Wi-Fi 6** on GRX350 is **feasible** via the AX50 6.12
port (community, GPL). **PPA/MPE offload on 6.12: unknown** (vendor PPA is 4.9-only; the PAE/UMT
patches are the candidate). **i29-specific blockers to check first:**
1. **Kernel partition = 2 MiB** on the i29 (`mtd5`): does a 6.12 xrx500 kernel fit (size of the AX50
   kernel image), or is a re-partition needed (then G2 matters even more)?
2. WAV600 **firmware/calibration**: reuse the i29's `/lib/firmware` + `calibration` MTD with
   `wave600_wifi` (format compatibility with the AX50's WAV654).
3. Device tree for the i29 (switch ports, LEDs, reset button, flash layout: SPI NOR vs AX50 NAND).
4. Multi-SSID limit (guest/IoT SSIDs are used by this project) and PAE offload state.

## Findings — first pass (✔ read on the page · ~ inference)

1. **WAV600 `mtlk`** — ~ no public WAV600/WAV654 source repository found (MaxLinear, GitHub, prpl). ✔ Public "wave300" repos are the older Wi-Fi 4 WAVE300 driver (proprietary `MODULE_LICENSE`, binary rflib; community ports to 4.9/5.4, 5.4 build failing): <https://repo.or.cz/wave300.git>, <https://github.com/garlett/wave300>, <https://forum.openwrt.org/t/support-for-wave-300-wi-fi-chip/24690>. ✔ Users rebuilt from Intel UGW GPL drops 7.5.1.40 / 7.5.1.50 (4.9.268 boot log): <https://forum.openwrt.org/t/the-abandonment-of-lantiq-wav300-600-intel-interaptiv/95193>. ~ WAV600 = vendor-patched mac80211 driver + proprietary firmware/libraries tied to UGW 7.x / kernel 4.9.
2. **PPA / MPE / CBM / GSWIP / datapath** — ✔ Intel patch set (~317 patches) applies on 4.9; a 4.14 port panicked (same thread). ✔ OpenWrt accepts Lantiq patches only once upstream; the GRX350 series was not accepted. ✔ Upstream DSA `lantiq_gswip` covers xrx200 (GSWIP 2.1), being generalised for MaxLinear GSW1xx in 2025: <https://patchew.org/linux/cover.1762170107.git.daniel@makrotopia.org/mbox>. ✔ Intel posted "MIPS: intel: Add initial support for Intel MIPS SoCs" in 2018 (<https://patchwork.kernel.org/patch/10459355/>), merge not confirmed. ~ No mainline xrx500 / PPA / MPE / CBM support.
3. **prplOS** — ✔ an `intel_mips` feed existed in prpl repositories in 2021 (RAX40 = GRX350 + WAV654 support commit, per the thread above); current state unread. ~ best lead for patches, probably 4.9 (4.14 at most).
4. **Tenda GPL** — ~ Tenda GPL Code Center (<https://tenda.com.cn/downloads/gpl>, page not readable), requests by e-mail to `gpl@tendacn.com` (search-snippet level). No public i29 tarball found. GPL covers GPL parts only: `mtlk` may come as binaries.
5. **Recovery without UART (gate G2)** — ✔ Tenda TX9 Pro (GRX500) U-Boot 2016.07-INTEL log shows `Wait for upgrade... use GRX500-Switch` / `tenda upgrade timeout` and the same `ubootconfigA/B` layout: <https://forum.openwrt.org/t/tenda-tx9-grx500/137905>. ~ suggests a network upgrade listener at boot on the switch port: **unverified, no documented procedure**. Dual-image failover via `ubootconfigA/B` not confirmed.

## Next steps

1. **Maintainer:** e-mail Tenda's GPL address for the **i29 V1.0** source (kernel 4.9.206 tree + Intel patches, `mtlk`, PPA, build tree), citing the exact firmware version.
2. **Lead:** browse prpl GitLab/GitHub for `intel_mips` / `feed-intel` and the UGW 7.5.1.x GPL drops; check whether they contain WAV600 sources (and for which kernel).
3. **Lead (G2, no device risk):** disassemble the i29 U-Boot from a backup of the `uboot` MTD (read-only, kept outside Git) to confirm the `tenda upgrade` network listener: protocol, port, trigger. This decides whether a recovery path without UART exists.
4. Re-rate this document; until then **M7 = no kernel change**, and M6 (userland modernization on the 4.9.206 kernel) proceeds.
