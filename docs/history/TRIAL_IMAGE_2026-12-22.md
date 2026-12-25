# Trial image of 2026-12-22

> **Archived on 2026-12-25.** Nothing here is a task or a state.

> **Superseded: do not install this image again.** It was installed on 2026-12-22 at 02:53 (Paris). After the first `APP_FATAL`, `0013` left the Wi-Fi without
> traffic until a restart ([hardware log, section 27](../reference/HW_FINDINGS_2026-12-20.md#27-trial-image-349a500-installed-0013-breaks-the-wi-fi-recovery-2026-12-22-0250-to-0350-local)). PR 72 was closed without merging. The image that replaces it is `c234dd0`
> ([PR 78](https://github.com/morgeek/tenda-i29-OpenWRT/pull/78)), with `0013` corrected, installed the same morning.
>
> The simulated driver test had passed: its DMA functions were stubs then. PR 69 put the real channel functions in, with a check
> of the channel after a crash.

One image with the open Wi-Fi and MQTT fixes, built to be tried on the bench i29. The rest of this page is the record made **before** the
installation: what the image holds and what was checked.

| | |
|---|---|
| Source | branch `agent/trial-2026-12-22`, commit `349a500` ([PR 72](https://github.com/morgeek/tenda-i29-OpenWRT/pull/72), closed), on `dev` (then called `fix/audit-p0`) at `c122001` |
| Build | [run 50915839565](https://github.com/morgeek/tenda-i29-OpenWRT/actions/runs/50915839565), success; artifact `xrx500-6.12-i29-trim-research`, SHA-256 of the zip `54b1f993267423d53ed3a8c49be035634d0d8a648903e20e66a4a4a389d8c4aa`, kept until 2027-01-20 |
| Main image | 6,357,263 B, 51.3 % of its area; kernel 1,908,196 B, 91.0 % of 2 MiB |

## Contents, on top of `dev`

| Change | PR |
|---|---|
| `0012` copies every group frame to Wi-Fi clients, with a limit for streams | [71](https://github.com/morgeek/tenda-i29-OpenWRT/pull/71), with 66 |
| `0013` receive buffers returned by the hardware | [69](https://github.com/morgeek/tenda-i29-OpenWRT/pull/69) |
| `0014` parameter for the interferer detection, **detection still on** | branch `agent/T66-wave600-interferer-param` |
| `i29-mqttd` waits for the broker before leaving | [70](https://github.com/morgeek/tenda-i29-OpenWRT/pull/70) |

## Checked, all without the board

- CI Checks and the full build with its emulated installation and start: success. Simulated Wi-Fi driver: 4 of 4 scenarios
  ([run 50915841255](https://github.com/morgeek/tenda-i29-OpenWRT/actions/runs/50915841255)).
- A rare crash of the simulated driver test is not explained; it is older than these fixes
  ([details](../../research/kernel-6.12/wave600-gen6b/mock/README.md#kasan-and-a-rare-crash-not-explained-2026-12-22)).

## Before and after the installation

1. **Never install the raw CI image:** it has no Wi-Fi firmware (the AX50's before T127, no better), so the i29 would have no Wi-Fi. `/pro/` does not
   detect it. `tools/i29_prepare_install.py` makes `main-i29.bin` from the artifact and the factory image.
2. Keep the settings during `sysupgrade`: TX power, SSIDs and SSH keys live there. The modules copied by hand on 2026-12-20/21 go away with
   the old `/overlay`; the image has its own.
3. Check: `i29-state status` confirmed after two minutes, both bands with clients, ARP and ping from a wired host, IPv6 address on a phone,
   DHCP renewal, printing, SSDP and WS-Discovery, then `reboot` after a Wi-Fi recovery (`d60fe62`).
4. `0014` is inactive by default. Judge `0013` and `0014` in separate tests of the `APP_FATAL` crash.
