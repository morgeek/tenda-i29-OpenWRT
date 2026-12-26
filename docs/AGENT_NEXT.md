# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-26, 20:45 (Paris).

## In one minute

- **What we make:** a system that replaces Tenda's on the i29, better than Tenda's, on Linux 6.12. An access point up to the release; after it, client mode, and a router mode if the memory allows it. Eight objectives, seven for image 17 and one after it, each with its measure: [the goal](PLAN.md#the-goal).
- **Where we are:** [stage 1 of 4](PLAN.md#the-order). Image 16, `68f444a`, ran on the maintainer's i29 on 2026-12-26 from 10:23 to about 16:20; a first candidate of image 17, `49440d2`, is there now. **Do not install `118c360`** ([why](STATUS.md)). Image 17 takes corrections only and must be near a production image.
- **What counts most:** the network stopped once (D14), the Wi-Fi firmware crashed once (D15). A defect seen on the i29 goes before every task below.
- **What we lack is trials on the i29, not code.** The functions of Option A (T205 to T208, T210) are in image 17 by [the plan](PLAN.md#the-order), written there as the maintainer's choice of 2026-12-26; nothing else is added before image 17 has passed. **After it, every missing function must come:** the maintainer said on 2026-12-25 that all that Tenda's system did must exist in the end, and more. Only Tenda's cloud and controller are forbidden. None of the others is dropped without the maintainer's word.

What is left and what is decided: [`PLAN.md`](PLAN.md). What runs and what is broken: [`STATUS.md`](STATUS.md). The rules: [`AGENTS.md`](../AGENTS.md). Everything else: [`README.md`](README.md).

## Your next task

> **STOP, since 2026-12-26, 10:40 (Paris). No trial and no installation on the i29 without the maintainer's own word for that very thing. Reading only.**
> - **Do not write to `tx_frames`, do not run E82 or E61 again.** It froze the whole i29 twice on 2026-12-26: at 10:32 on image 16 ([§54](reference/HW_FINDINGS_2026-12-20.md)), at 16:24 on the image below (§59). Not again before PR 154 and T224 are merged, and then only with the maintainer's word on that day, with the serial console.
> - **On the i29 since about 18:50: `image17-rc1`, the CI image of `49440d2`** (T200, T202, T205 to T216; neither T219 nor T220, nor the options of PR 134). Installed on the maintainer's word, as the agent that did it reports (PR 155, §60). It is the first candidate of image 17, not image 17. **The 24 h (E80) and the night (E81) start again** on one image that nobody changes meanwhile.
> - **No night trial from 2026-12-26 to 27: the maintainer's choice, 17:17.** Nobody turns an option on, installs another image or restarts the i29 that night: it runs as it is, and is only read. An installation is asked for by its commit, each time.

**Tonight, 2026-12-26: without the router.** The readings of T222 are in `dev`, in order on [their own page](reference/IMAGE17_FIRST_CANDIDATE.md). They were useful; the i29 now stays as it is until the maintainer's word.

| Order | Task | Branch from | Merged when |
|---|---|---|---|
| **1** | **T224: why 41 buffers were lost** at the second restart of E82 (`-71`) | the branch of PR 154, or `dev` once it is merged | Before any new E82. Green, and the cause written |
| **2** | **T227: a test of the package list**, and what `apk upgrade` would replace | the branch of PR 158, or `dev` once it is merged | Green |
| 3 | T225: the failed frames of a device, W23 | `dev` | Draft: after image 17 |
| 4 | T226: a scan that finds one network only, W24. Reading first | `dev` | Draft: after image 17 |

What each one is, and when it is done: [the plan](PLAN.md#without-the-router). One branch at a time. **No other new thing in image 17.**

**T224, where to begin.** I read `grx500_dcdp_frames_back()` with the trace of §59. The messages that PR 154 adds tell the two cases apart:

- Step 3 was reached, so `-71` comes from there. Either `out - had` is above 32, and then `had` is below 9; or a frame of the ring is in the free list already (`grx500_dcdp_mark_back()` answers 0, which becomes `-71`).
- **`held=18` of §59 does not help:** `dc_diag` prints there what is out at the moment of the reading, after the restart, not the frames that the chip had.
- Suspects, none proven: the place `at` read in `GRX500_DQM_CPU_DPTR`, descriptors no longer in use, frames that come back between the walk of the list and the reading of the ring.
- `grx500_cbm_cpu_return()` can refuse a buffer and its answer is not read: count it. "The port was the cause" stays **likely** until a restart passes on the i29.

**The pull requests.** The lead agent merges them in one go, so that `dev` builds once: do not merge them one by one.

| PR | State at 20:40 | Remark |
|---|---|---|
| **154** (T219) | Every job green | E82 stays forbidden after the merge |
| **155** (T220) | `kernel` still runs, the rest is green | The three remarks are answered. Not proven: a phone that moves between two i29 |
| **158** (T223) | `kernel` still runs, the rest is green | Read, and the script run twice on a list without a line feed at its end: right. Two small things for T227: no test in the CI, and the comment says MIPS32r2 where `0x50001005` is release 1, which this processor runs as well |
| **134** (T199) | Draft, green | After a good night with the seven switches |

**Then, in this order, each installation with the maintainer's word for that commit:**

1. `dev` builds with 154, 155 and 158: the **second candidate**. `first_checks.sh`, then nobody changes anything.
2. The seven switches of T199 on, by hand, all together, and **a whole night**.
3. PR 134 merged: the **final image 17**. The [long runs](guides/I29_TRIALS.md#the-long-runs) start, four to five days.
4. With a phone, when nothing is being watched: a guest (E45), the read-only account, ten minutes with the screen off (E76: none sent away in 4 h 45, §57).

PR 156 and 157, documents, were merged at 20:37. **T221 to T227, W23, W24 and `0057` are taken: the next free ones are T228, W25 and `0058`** (the line at the end of the page follows with PR 155). A47 waits for the maintainer's word. Nobody starts what is [after the release](PLAN.md#after-the-release).

**With the router**, by the [rules of the trials](guides/I29_TRIALS.md#rules): the order above, then [stage 1a](PLAN.md#stage-1a-image-15-what-image-16-waits-for), and between two of its lines one of [stage 1b](PLAN.md#stage-1b-each-function-once-on-image-15-or-16). `short_path` stays at 0, but for the day of D14. Before `path_load.sh` or `wifi_down.sh`, write `off` to `right_auto` ([why](reference/HW_BRIDGE_OFFLOAD_6.12.md#then-right_auto), T197).

**Do not look further:** the drops of `lan0` come from the switch it is cabled to (D12). `rx_spread`, `short_path` 1 and 2, `dc_mcast_fair`, RTS/CTS and the fall of the rates near the i29 bring nothing.

## Numbers

Branches start from `dev`. Next free: task T221 (T196 to T220 are taken), Wi-Fi patch `0057`, packet path patch `0027`, trial E84, lines W23 and S17.
