# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-26, 14:40 (Paris).

## In one minute

- **What we make:** a system that replaces Tenda's on the i29, better than Tenda's, on Linux 6.12. An access point up to the release; after it, client mode, and a router mode if the memory allows it. Eight objectives, seven for image 17 and one after it, each with its measure: [the goal](PLAN.md#the-goal).
- **Where we are:** [stage 1 of 4](PLAN.md#the-order). Image 16, `68f444a` (T197 in it, whole build green), is on the maintainer's i29 since 2026-12-26 and closed to anything new. **Do not install `118c360`** ([why](STATUS.md)). Image 17 takes corrections only and must be near a production image.
- **What counts most:** the network stopped once (D14), the Wi-Fi firmware crashed once (D15). A defect seen on the i29 goes before every task below.
- **What we lack is trials on the i29, not code.** The functions of Option A (T205 to T208, T210) are in image 17 by [the plan](PLAN.md#the-order), written there as the maintainer's choice of 2026-12-26; nothing else is added before image 17 has passed. **After it, every missing function must come:** the maintainer said on 2026-12-25 that all that Tenda's system did must exist in the end, and more. Only Tenda's cloud and controller are forbidden. None of the others is dropped without the maintainer's word.

| You want | Read |
|---|---|
| What is left, in what order, what is decided | [`PLAN.md`](PLAN.md) |
| What runs, what is proven, what is broken | [`STATUS.md`](STATUS.md) |
| The rules, and how a piece of work is finished | [`AGENTS.md`](../AGENTS.md) |
| Everything else | [`README.md`](README.md), the index |

## Your next task

> **STOP, 2026-12-26, 10:40 (Paris). No trial and no installation on the i29 without the maintainer's own word for that very thing. Reading only.**
> - **Do not write to `tx_frames`, do not run E82 or E61.** With `tx_frames` at 32, the second restart of the Wi-Fi chip froze the whole i29 at 10:32; the watchdog restarted it ([§54](reference/HW_FINDINGS_2026-12-20.md)). Leave it at 0, its default.
> - **Image 16 is on the i29** since 10:23: `68f444a`, read back from the flash. **Authorized by the maintainer in chat** ("Install la 16 et fais tous les tests nécessaires, tout devra être prêt et utilisable dans la version 17 qui devra être une version stable"). Nobody installs another image, nor goes back to image 15, before the maintainer has decided.
> - **Seven validated options are currently live in RAM on image 16 (volatile, reset on reboot):** `gro=off` (`lan0`/`lan1`), `rx_csum=2`, `rx_prefetch=Y`, `tx_short_sync=Y`, `copy_prepare=2`, `right_auto='lan0 lan1'`, `stats_period=2` (`tx_frames=0`, `short_path=0`). Leave them untouched during the soak. **`right_auto` runs without a guard since about 10:51:** nothing puts it back to off by itself if the network stops. Start one before the night, after 15:35 and with the maintainer's word.
> - **Do not touch the i29 at all before 15:35 (Paris) on 2026-12-26**, not even a restart of the Wi-Fi: at 15:31 the sleeping devices that it sent away are counted, by reading only, against image 15 (45 in 4 h 44). The three restarts of the chip by hand, the last at 10:46, set the count back. Image 15 ran without most of the seven options: a good count will say that the fault is gone with the whole, not that `0044` alone cured it. After 15:35 the first rule still holds: no trial without the maintainer's word.

**Without the router, first**, read on 2026-12-26, 14:40. None of it has run on an i29.

1. **Read, good to merge when every job is green:** PR 146 (T211) and 147 (T212). PR 137, 148 and 149 are in `dev`. The `mock` job of `dev` failed again at `177d219`, by the same check: 12 to 28 frames out of 114 to 178, which 147 accepts. It is not the driver.
2. **PR 150 (T213):** both corrections are made (`6f295f6`). It has had no CI, for its base is the branch of 146: once 146 is merged, set its base to `dev` and push, so that the jobs run, and read in the log of `integration` that the part on the isolation ran.
3. **T216: say what the isolation costs.** `right_auto` keeps its table empty while the bridge has any `nftables` rule ([limits](reference/HW_BRIDGE_OFFLOAD_6.12.md#then-right_auto)). So the isolation of the guests, once on, takes the cables from about 930 Mb/s back to the speed of the processor (about 400), for the whole house. PR 134 puts `right_auto` on by default: the two are not to be promised together.
   - Now: a sentence next to the box in `/pro/`, in the four languages, and a line in the comparison and in `I29_TRIALS.md` (isolation on: `right_auto` must read `waiting`, and `on` again once it is off).
   - After image 17: whether rules that name only a Wi-Fi interface may leave `right_auto` on. The guests' own frames go through the processor, but the switch must not let them reach a written address. To be proven, not supposed.
4. **PR 134 (T199):** every job is green, no conflict with `dev`. It stays a draft until a good night on image 16.
5. **Then stop adding to image 17.** What is left is on the i29, with the maintainer's word.

**Then:** the first free line of [the plan](PLAN.md#without-the-router), from the top. None is left since T196. A line is taken when a branch with its number exists on `origin`. A47 waits for the maintainer's word. Nobody starts what is [after the release](PLAN.md#after-the-release).

**With the router**, one change at a time, by the [rules of the trials](guides/I29_TRIALS.md#rules):

1. **Image 15 passed `24 h 00` with `0` `APP_FATAL`, `0` `RECOVERY`, `0` kernel warnings** ([§50](reference/HW_FINDINGS_2026-12-20.md)), E4 (§48), **E43 on both bands** (§51), **safe live trials** (§52), and **`E11`/`E12` (`3` alone + `10` reload, `0` D11, `A28` `-89` buffers)/`E21`/`E23`/`E28` + `rx_csum` corrupted-frame proof** (§53).
   - **Next:** the cause of the freeze of E82. `T200` (PR #135) is in `dev` since 13:19: it names each step before the hardware is touched, it corrects nothing. E82 stays forbidden until an image that holds it, a serial console and the maintainer's word. On the i29, after `15:35` Paris and the maintainer's word: read `E76` at `15:31`, start a guard before the night, complete the 24 h of `E80` and night of `E81` (§55), and re-check §53 `E21`/`right_auto` (`state=off` implies `auto_ports == 0`, not `waiting`). **PR #134 (`T199`, draft, 7 defaults including `copy_prepare=2` & `stats_period=2`)** stays a draft until the soak and `E21` check pass. Open image 17 PRs in CI: **#146 (`T211`)**, #147, #150. `echo off` to `right_auto` before `path_load.sh` or `wifi_down.sh` ([why](reference/HW_BRIDGE_OFFLOAD_6.12.md#then-right_auto), T197).
2. The other lines of [stage 1a](PLAN.md#stage-1a-image-15-what-image-16-waits-for), in their order.
3. Between two of them, a line of [stage 1b](PLAN.md#stage-1b-each-function-once-on-image-15-or-16). `short_path` stays at 0, but for the day of D14.

**Do not look further:** the drops of `lan0` come from the switch it is cabled to (D12). `rx_spread`, `short_path` 1 and 2, `dc_mcast_fair`, RTS/CTS and the fall of the rates near the i29 bring nothing.

## Numbers

Branches start from `dev`. Next free: task T217 (T196 to T216 are taken), Wi-Fi patch `0057`, packet path patch `0027`, trial E84, lines W23 and S17.
