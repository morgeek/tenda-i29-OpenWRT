# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-26, 19:10 (Paris).

## In one minute

- **What we make:** a system that replaces Tenda's on the i29, better than Tenda's, on Linux 6.12. An access point up to the release; after it, client mode, and a router mode if the memory allows it. Eight objectives, seven for image 17 and one after it, each with its measure: [the goal](PLAN.md#the-goal).
- **Where we are:** [stage 1 of 4](PLAN.md#the-order). Image 16, `68f444a`, ran on the maintainer's i29 on 2026-12-26 from 10:23 to about 16:20; a first candidate of image 17, `49440d2`, is there now. **Do not install `118c360`** ([why](STATUS.md)). Image 17 takes corrections only and must be near a production image.
- **What counts most:** the network stopped once (D14), the Wi-Fi firmware crashed once (D15). A defect seen on the i29 goes before every task below.
- **What we lack is trials on the i29, not code.** The functions of Option A (T205 to T208, T210) are in image 17 by [the plan](PLAN.md#the-order), written there as the maintainer's choice of 2026-12-26; nothing else is added before image 17 has passed. **After it, every missing function must come:** the maintainer said on 2026-12-25 that all that Tenda's system did must exist in the end, and more. Only Tenda's cloud and controller are forbidden. None of the others is dropped without the maintainer's word.

| You want | Read |
|---|---|
| What is left, in what order, what is decided | [`PLAN.md`](PLAN.md) |
| What runs, what is proven, what is broken | [`STATUS.md`](STATUS.md) |
| The rules, and how a piece of work is finished | [`AGENTS.md`](../AGENTS.md) |
| Everything else | [`README.md`](README.md), the index |

## Your next task

> **STOP, since 2026-12-26, 10:40 (Paris). No trial and no installation on the i29 without the maintainer's own word for that very thing. Reading only.**
> - **Do not write to `tx_frames`, do not run E82 or E61 again.** It froze the whole i29 twice on 2026-12-26: at 10:32 on image 16 ([§54](reference/HW_FINDINGS_2026-12-20.md)), at 16:24 on the image below (§59). Not again before PR 154 is merged and the point on restart 2 below is answered, and then only with the maintainer's word on that day, with the serial console.
> - **On the i29 since about 18:50: `image17-rc1`, the CI image of `49440d2`** (T200, T202, T205 to T216; neither T219 nor T220, nor the options of PR 134). Installed on the maintainer's word, as the agent that did it reports (PR 155, §60). It is the first candidate of image 17, not image 17. **The 24 h (E80) and the night (E81) start again** on one image that nobody changes meanwhile.
> - **No night trial from 2026-12-26 to 27: the maintainer's choice, 17:17.** Nobody turns an option on, installs another image or restarts the i29 that night: it runs as it is, and is only read. An installation is asked for by its commit, each time.
> - **E76** ([§57](reference/HW_FINDINGS_2026-12-20.md)): 0 sleeping devices sent away in 4 h 45, 45 in 4 h 44 on image 15. `0044` is the likely cause, not the proven one. Left: a phone, screen off, for ten minutes.

**Without the router, first**, read on 2026-12-26, 19:10.

1. **PR 155 (T220), read at 19:10:** both faults are real, and found on the i29. OpenWrt 25.12.6 gives no `nas_identifier` by itself, and `nasid` is another name for it in its scripts (read in `wifi-scripts`), so the correction acts. Before the merge:
   - **The name must differ from one i29 to the next.** `<hostname>-<sec>-<md>` is the same on two i29 that kept their host name, and two i29 are what 802.11r is for. Take the address of the network (BSSID) without colons, as a name that nobody has to choose.
   - A test: `setPrimarySsid` with `ft` writes `nasid`, and `hostapd -t` accepts the file made from it. That would have found the fault without the i29.
   - `ft=false` removes `nasid` whatever wrote it: only remove ours.
2. **Every other PR of image 17 is in `dev` but 134.** `49440d2` is green to its end. The build of `8ec91d0`, the last code of `dev`, still runs: merge no code before its end, documents only, with `[skip ci]`.
3. **T207 to T216 are in `dev`** (PR 146, 148 to 151). The isolation of the guests passes its test with real frames in a container, in IPv4 and IPv6, and after `--reapply` ("guest networks PASSED", `integration`). `allow_hosts` is a text with commas, not a list: the test sent a list, corrected in `0f81909`. Not seen there: the Wi-Fi chip, `hostapd`, a real restart. E45 on the i29 is what proves it.
4. **PR 134 (T199):** every job is green, no conflict with `dev`. It stays a draft until a good night with its options on.
5. **PR 154 (T219), read on 2026-12-26, 17:20: the direction is right; `mock` is green, `kernel` still runs.** To say or to answer:
   - §59 clears my first suspect, the list of the free buffers (step 2): it passed twice. It shows that the i29 stops after "step 4" is written, and before anything else is. It does not show that the first write does it, nor that the port is the cause: say "likely" until a restart passes. In restart 1 nothing went back (`back=0`), so step 4 has never worked on the i29.
   - **Restart 2 is a second fault, and 154 only logs it:** the count of step 3 did not agree (`-71`) and 41 buffers were lost for good, more than the 32 that the chip may hold. With 1024 or 2048 frames, that empties the switch. Find why before the next E82.
   - The answer of `grx500_cbm_cpu_return()` is not read, although a refusal loses the buffer: count it.
6. **Then stop adding to image 17.** What is left is on the i29, with the maintainer's word. After image 17: whether rules that name only a Wi-Fi interface may leave `right_auto` on (T216).

**Then:** the first free line of [the plan](PLAN.md#without-the-router), from the top. None is left since T196. A line is taken when a branch with its number exists on `origin`. A47 waits for the maintainer's word. Nobody starts what is [after the release](PLAN.md#after-the-release).

**With the router**, one change at a time, by the [rules of the trials](guides/I29_TRIALS.md#rules):

1. **Image 15 passed `24 h 00` with `0` `APP_FATAL`, `0` `RECOVERY`, `0` kernel warnings** ([§50](reference/HW_FINDINGS_2026-12-20.md)), E4 (§48), **E43 on both bands** (§51), **safe live trials** (§52), and **`E11`/`E12` (`3` alone + `10` reload, `0` D11, `A28` `-89` buffers)/`E21`/`E23`/`E28` + `rx_csum` corrupted-frame proof** (§53).
   - **Next:** **`E82` root cause isolated (`§59`, `T200` on `J1`):** `step 1`–`3` pass; freeze happens **inside `step 4`** writing `__raw_writel(..., regs + GRX500_DQM_CPU_PTR_RTN)` on DirectConnect port `tmu_port = 8` (plus secondary `-EPROTO` `-71` at `step 3` on recovery #2 with `41` frames). Fix `datapath/0025` to return buffers via a CPU return port (`0..3`, `grx500_cbm_cpu_return()`) and reject `SW_PORT` `PTR_RTN` writes in `wave600_mock.c`. Keep `tx_frames=0` until that fix is built and tested! `echo off` to `right_auto` before `path_load.sh` or `wifi_down.sh` ([why](reference/HW_BRIDGE_OFFLOAD_6.12.md#then-right_auto), T197).
2. The other lines of [stage 1a](PLAN.md#stage-1a-image-15-what-image-16-waits-for), in their order.
3. Between two of them, a line of [stage 1b](PLAN.md#stage-1b-each-function-once-on-image-15-or-16). `short_path` stays at 0, but for the day of D14.

**Do not look further:** the drops of `lan0` come from the switch it is cabled to (D12). `rx_spread`, `short_path` 1 and 2, `dc_mcast_fair`, RTS/CTS and the fall of the rates near the i29 bring nothing.

## Numbers

Branches start from `dev`. Next free: task T221 (T196 to T220 are taken), Wi-Fi patch `0057`, packet path patch `0027`, trial E84, lines W23 and S17.
