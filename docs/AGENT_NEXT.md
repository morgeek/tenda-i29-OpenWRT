# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-26, 21:30 (Paris).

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

T224 to T230 have their pull requests, but for T229. **First, the corrections of PR 164 (T230, `night.sh`)**, on its branch, before the night. Then T229, a draft for after image 17: why no beacon comes in during a scan (W24), reading only. What each one is: [the plan](PLAN.md#without-the-router). **No other new thing in image 17.**

**PR 164, before it runs a night:**

1. **It would not see D14.** The network stopped with both links up. Look at what passes: a `ping` to the gateway and to a Wi-Fi client, or a queue whose `waiting` is above 0 while `out` does not move (§39).
2. **It would stop at the first cut of the PoE switch** (D12: `lan0`, 10 to 14 s, nine times in a day) when `lan1` has no cable. Give up after 60 s without network, not at one reading.
3. **It says "enabled" without looking:** `write_file` hides a wrong path. Read each switch back, write what was read, and stop before the night if one is missing. For `right_auto`, take the path of `first_checks.sh` (`grx500-dsa/*/right_auto`); the same in PR 134.
4. `bad` counts frames that arrived damaged, from anywhere: write it, do not stop for it. **`missed` and `false_alarm` are the faults** (my line in the plan said it wrong). And the kernel's log turns round: when the count falls, take the new one as the start.

**The pull requests.** The lead agent merges those of image 17.

| PR | State at 21:30 | Remark |
|---|---|---|
| **154**, **155** | Merged at 21:02 | E82 stays forbidden |
| **159** (T224), **160** (T227; 158 closes with it) | Read, right. They pointed at the branches of 154 and 158, where **the CI does not run**: `dev` merged into them, base changed to `dev`, jobs started at 21:03 | A branch for image 17 starts from `dev`, or its base is changed as soon as the other is merged. |
| **163** (T228) | Read, right. The cause is still one of two; the next E82 will say which | Merged when `mock` is green |
| **164** (T230) | Four corrections above | Not in the image |
| **161** (T225), **162** (T226) | Drafts, after image 17 | 161: the right idea, `mock` still runs. 162: one channel with a neighbour is little to conclude from; T229 looks for the cause |
| **134** (T199) | Draft, green | After a good night with the seven switches |

**Then, in this order, each installation with the maintainer's word for that commit:**

1. `dev` builds with 154, 155, 159 and 160: the **second candidate**. `first_checks.sh`, then nobody changes anything.
2. The seven switches of T199 on, by hand, all together, and **a whole night**.
3. PR 134 merged: the **final image 17**. The [long runs](guides/I29_TRIALS.md#the-long-runs) start, four to five days.
4. With a phone, when nothing is being watched: a guest (E45), the read-only account, ten minutes with the screen off (E76: none sent away in 4 h 45, §57).

A line of the plan is taken when a branch with its number exists on `origin`. A47 waits for the maintainer's word. Nobody starts what is [after the release](PLAN.md#after-the-release).

**With the router**, by the [rules of the trials](guides/I29_TRIALS.md#rules): the order above, then [stage 1a](PLAN.md#stage-1a-image-15-what-image-16-waits-for), and between two of its lines one of [stage 1b](PLAN.md#stage-1b-each-function-once-on-image-15-or-16). `short_path` stays at 0, but for the day of D14. Before `path_load.sh` or `wifi_down.sh`, write `off` to `right_auto` ([why](reference/HW_BRIDGE_OFFLOAD_6.12.md#then-right_auto), T197).

**Do not look further:** the drops of `lan0` come from the switch it is cabled to (D12). `rx_spread`, `short_path` 1 and 2, `dc_mcast_fair`, RTS/CTS and the fall of the rates near the i29 bring nothing.

## Numbers

Branches start from `dev`. Next free: task T231 (T196 to T230 are taken), Wi-Fi patch `0058`, packet path patch `0027`, trial E84, lines W25 and S17.
