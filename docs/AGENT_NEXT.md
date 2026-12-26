# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-26, 23:10 (Paris).

## In one minute

- **What we make:** a system that replaces Tenda's on the i29, better than Tenda's, on Linux 6.12. An access point up to the release; after it, client mode, and a router mode if the memory allows it. Eight objectives, seven for image 17 and one after it, each with its measure: [the goal](PLAN.md#the-goal).
- **Where we are:** [stage 1 of 4](PLAN.md#the-order). Image 16, `68f444a`, ran on the maintainer's i29 on 2026-12-26 from 10:23 to about 16:20; a first candidate of image 17, `49440d2`, is there now. **Do not install `118c360`** ([why](STATUS.md)). Image 17 takes corrections only and must be near a production image.
- **What counts most:** the network stopped once (D14), the Wi-Fi firmware crashed once (D15). A defect seen on the i29 goes before every task below.
- **What we lack is trials on the i29, not code.** The functions of Option A (T205 to T208, T210) are in image 17 by [the plan](PLAN.md#the-order), written there as the maintainer's choice of 2026-12-26; nothing else is added before image 17 has passed. **After it, every missing function must come:** the maintainer said on 2026-12-25 that all that Tenda's system did must exist in the end, and more. Only Tenda's cloud and controller are forbidden. None of the others is dropped without the maintainer's word.

What is left and what is decided: [`PLAN.md`](PLAN.md). What runs and what is broken: [`STATUS.md`](STATUS.md). The rules: [`AGENTS.md`](../AGENTS.md). Everything else: [`README.md`](README.md).

## Your next task

> **STOP, since 2026-12-26, 10:40 (Paris). No trial and no installation on the i29 without the maintainer's own word for that very thing. Reading only.**
> - **Do not write to `tx_frames`, do not run E82 or E61 again.** It froze the whole i29 twice on 2026-12-26: at 10:32 on image 16 ([§54](reference/HW_FINDINGS_2026-12-20.md)), at 16:24 on the image below (§59). Not again before PR 159 and 163 are merged, and then only with the maintainer's word on that day, with the serial console.
> - **On the i29 since about 18:50: `image17-rc1`, the CI image of `49440d2`** (T200, T202, T205 to T216; neither T219, T220 nor T224, nor the options of PR 134). Installed on the maintainer's word, as the agent that did it reports (PR 155, §60). It is the first candidate of image 17, not image 17. **The 24 h (E80) and the night (E81) start again** on one image that nobody changes meanwhile.
> - **No night trial from 2026-12-26 to 27: the maintainer's choice, 17:17.** Nobody turns an option on, installs another image or restarts the i29 that night: it runs as it is, and is only read. **It runs with five of the seven switches of T199 on** (not `right_auto`, not `stats_period`): leave them so, the hours count for those five. When you change a switch on the i29, write which one and at what time. An installation is asked for by its commit, each time.

**Tonight, 2026-12-26: without the router.** The readings of T222 are in `dev`, in order on [their own page](reference/IMAGE17_FIRST_CANDIDATE.md). They were useful; the i29 now stays as it is until the maintainer's word.

T224 to T231 are done, but for T229. **What is left tonight, without the router:**

1. **T229:** why no beacon comes in during a scan (W24). Reading only, a draft for after image 17.
2. **T232:** a warning in `/pro/` when two bands with the same name have different kinds of WPA (seen in T231, clients are cut). A draft for after image 17, with its test.

**T231, read:** useful, and the interrupt rightly left on processor 0. Two remarks. The gain of GRO (+60 to +70 %) is measured on downloads that end in the i29: it says nothing yet of a phone behind it, so **T199 keeps `gro` off**; the trial that decides is cable to Wi-Fi, off, on, off, on, after the night. And switches were changed on the i29 until about 22:50 (its clock said 21:50, at 3 h 59 of uptime) although this page says that nobody touches it tonight: **the undisturbed hours start again at 22:50.** Write in the pull request on whose word a live trial is made.

`night.sh` (T230): the four remarks are answered, right. I corrected one thing on the branch: a stall is a queue that waits at **two** readings, or one frame that has just come into an idle queue would end the night.

**The pull requests.** The lead agent merges those of image 17.

| PR | State at 23:10 | Remark |
|---|---|---|
| **154**, **155** | Merged at 21:02 | E82 stays forbidden |
| **159** (T224), **160** (T227; 158 closes with it) | Read, right. They pointed at the branches of 154 and 158, where **the CI does not run**: `dev` merged into them, base changed to `dev`, every job green | A branch for image 17 starts from `dev`, or its base is changed as soon as the other is merged. |
| **163** (T228) | Merged at 22:16 | The cause is still one of two; the next E82 will say which |
| **164** (T230) | **Merged** (`4d744b4`) | `night.sh` ready for the next night soak (not in the image) |
| **161** (T225) | Read, right; `mock` green, `kernel` runs | **Taken into the second candidate**, not after image 17: PR 134 turns `stats_period` on, and the wrong count with it |
| **162** (T226, T229) | Draft, after image 17 | Includes stock `mtlk.ko` disassembly: `SET_CHAN` offset `212` (`param 142`) and `0x040C` `4 B -> LE32` wire format |
| **165** (T231) | **Merged** (`cb4780b`) | `IRQ 47=CPU2` `-39 %` counter-proof (keep `f`), `GRO=on + right_auto=on` `+59-60 %`, `softnet_stat` skew, Wi-Fi findings |
| **166** (T233) | Draft (UI + `rpcd`) | Obsidian/Porcelain `/pro/` CSS redesign (~9.4 KB gz) + exposes `soc_temp_c` in `getStatus` (Wi-Fi + CPU temps visible) |
| **134** (T199) | Draft, `kernel` running | After a good night with the seven switches (decide `GRO=on` vs `GRO=off` with `right_auto=on`) |

**Then, in this order, each installation with the maintainer's word for that commit:**

1. `dev` builds with 154, 155, 159, 160 and 161: the **second candidate**. `first_checks.sh`, then nobody changes anything.
2. The seven switches of T199 on, with `night.sh start`, and **a whole night**.
3. PR 134 merged: the **final image 17**. The [long runs](guides/I29_TRIALS.md#the-long-runs) start, four to five days.
4. With a phone, when nothing is being watched: a guest (E45), the read-only account, ten minutes with the screen off (E76: none sent away in 4 h 45, §57).

A line of the plan is taken when a branch with its number exists on `origin`. A47 waits for the maintainer's word. Nobody starts what is [after the release](PLAN.md#after-the-release).

**With the router**, by the [rules of the trials](guides/I29_TRIALS.md#rules): the order above, then [stage 1a](PLAN.md#stage-1a-image-15-what-image-16-waits-for), and between two of its lines one of [stage 1b](PLAN.md#stage-1b-each-function-once-on-image-15-or-16). `short_path` stays at 0, but for the day of D14. Before `path_load.sh` or `wifi_down.sh`, write `off` to `right_auto` ([why](reference/HW_BRIDGE_OFFLOAD_6.12.md#then-right_auto), T197).

**Do not look further:** the drops of `lan0` come from the switch it is cabled to (D12). `rx_spread`, `short_path` 1 and 2, `dc_mcast_fair`, RTS/CTS and the fall of the rates near the i29 bring nothing.

## Numbers

Branches start from `dev`. Next free: task T235 (T196 to T234 are taken), Wi-Fi patch `0058`, packet path patch `0027`, trial E84, lines W25 and S17.
