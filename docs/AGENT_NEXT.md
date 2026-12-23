# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-23, 16:45 (Paris). Rules of the repository: [`AGENTS.md`](../AGENTS.md).

## What changed on 2026-12-23

- **The old branches are merged, with their whole history, and deleted** (T66 to T124, T101 included; the [list](PARALLEL_WORK_2026-12-22.md)). Do not push them again: `agent/T101-follow-the-bridge`, sent again this morning at `99cff5e`, holds nothing that is not already merged. `git fetch --prune`, then start a new branch.
- **Four permanent branches:** `main` (code that ran on the i29), `dev` (the next image), `research` (ideas not chosen for an image), `legacy` (the 4.9 system). `dev` is the new name of `fix/audit-p0`, which no longer exists. Start from `dev`, and send your pull requests to it; `research` takes a draft that no image waits for.
- `T126` and `T127` are merged in `dev` with PR 105, the image now on trial on the i29. Its exact code is the tag `trial-13-2026-12-23`.

**Done:** T131, the [review of image 13](REVIEW_TRIAL_13.md), merged on 2026-12-23. The i29 stays on image 13; its first checks passed (`HW_FINDINGS` §33). T133, the causes of the `lan0` drops in order ([page](LAN0_LINK_DROPS.md)), merged too: **you were right, the cause is outside the i29:** the whole switch drops its ports, seen in the log of another machine. Do not look further into `lan0`. Do not push these branches again. **T132 and T136 are merged** (PR 110, whole CI green, upgrade and return included), and **T134** (patches in OpenWrt's format): your question on sending `usteer` first went to the maintainer. `dev` holds all of it: start from there. **T137 and T138** are read and under test together in PR 111: do not push to them unless a test fails there. Your question on T138: no, an upgrade does not keep `/lib/firmware` by itself. The refusal is enough, and old Wi-Fi files must not hide those of a new image.

## Tasks, in this order

| # | Branch | Task | Done when |
|---|---|---|---|
| 1 | `agent/T140-group-frames` | **Group frames that do not lose the last clients** (audit [A9](AUDIT_RESULT_2026-12.md)): room in queue 36, and each copy starts where the last one stopped. Needed before more than 32 clients (W8). Off by default if it changes what image 13 does | The simulator loses frames of the same clients without the change, and not with it |
| 2 | `agent/T141-country-channel` | **Country, channel and radar changes that cannot stop the firmware** (W7), patch `0016`: the [sheet of T82](HANDOFF_2026-12-22.md#t82-country-channel-and-radar-changes). A legal limit is never bypassed | The simulated chip refuses the wrong orders; the driver refuses the request cleanly and the access point stays on |

## Rules for these tasks

- Do not touch the router. Do not merge anything. Do not push to a permanent branch.
- One small branch and one draft pull request per task. If the branch of a task already exists, somebody has taken it.
- **A weakness that someone could exploit goes to the maintainer alone, never in git:** the repository is public. The same for passwords, real MAC addresses, dumps and the security state of the i29.
- **Note your progress in the text of your pull request**, under the headings "Done", "Left" and "Question for the maintainer". If you cannot open one, put the same three headings in the message of your last commit. The lead agent reads them, merges, and updates this page.
- Give the maintainer a summary in French, conclusion first.
- When all the tasks are done, read this page again, then take the next line of [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md) §2 that needs no router.
