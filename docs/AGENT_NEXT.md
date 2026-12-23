# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

The maintainer sets the order; the lead agent keeps the page. Updated on 2026-12-23, 11:25 (Paris). Rules of the repository: [`AGENTS.md`](../AGENTS.md).

## What changed on 2026-12-23

- **The old branches are merged, with their whole history, and deleted** (T66 to T124, T101 included; the [list](PARALLEL_WORK_2026-12-22.md)). Do not push them again: `agent/T101-follow-the-bridge`, sent again this morning at `99cff5e`, holds nothing that is not already merged. `git fetch --prune`, then start a new branch.
- **Four permanent branches:** `main` (code that ran on the i29), `dev` (the next image), `research` (ideas not chosen for an image), `legacy` (the 4.9 system). `dev` is the new name of `fix/audit-p0`, which no longer exists. Start from `dev`, and send your pull requests to it; `research` takes a draft that no image waits for.
- `T126` and `T127` are merged in `dev` with PR 105, the image now on trial on the i29. Its exact code is the tag `trial-13-2026-12-23`.

**Done:** T131, the [review of image 13](REVIEW_TRIAL_13.md), merged on 2026-12-23. The i29 stays on image 13; its first checks passed (`HW_FINDINGS` §33). Do not push that branch again.

## Tasks, in this order

| # | Branch | Task | Done when |
|---|---|---|---|
| 1 | `agent/T132-wifi-statistics` | **Finish the draft `0021`**, the Wi-Fi firmware's statistics ([drafts](../research/kernel-6.12/wave600-gen6b/drafts/README.md)): on top of `0018` and `0026`, with the corrections listed there. It is needed to find why 2.4 GHz is slow (D13) | It compiles, and passes on the simulated firmware (`wave600-gen6b/mock`) |
| 2 | `agent/T133-lan0-drops` | **What can take the link of `lan0` down for 10 to 12 seconds?** Read [`LAN0_LINK_DROPS.md`](LAN0_LINK_DROPS.md) and `HW_FINDINGS` §32 and §33.1 (new: the PHY recorded no failed negotiation), then the code of the PHY and switch drivers | Causes in order of likelihood, and for each one a reading or a test that settles it on the i29 |
| 3 | `agent/T136-review-defects` | **Correct what your review found:** the recovery that is not cancelled when the driver fails to load, the certificate replaced when the web server is only late, then the upgrade and return in the CI (G10) | Each correction has a test that fails without it |
| 4 | `agent/T134-openwrt-patches` | **Cut the work into clean patches in OpenWrt's format** ([`AGENTS.md`](../AGENTS.md), rule 8). Nothing is sent: the maintainer alone signs and submits | A list of patches with what each one needs, and the first ones ready to read |

## Rules for these tasks

- Do not touch the router. Do not merge anything. Do not push to a permanent branch.
- One small branch and one draft pull request per task. If the branch of a task already exists, somebody has taken it.
- **A weakness that someone could exploit goes to the maintainer alone, never in git:** the repository is public. The same for passwords, real MAC addresses, dumps and the security state of the i29.
- **Note your progress in the text of your pull request**, under the headings "Done", "Left" and "Question for the maintainer". If you cannot open one, put the same three headings in the message of your last commit. The lead agent reads them, merges, and updates this page.
- Give the maintainer a summary in French, conclusion first.
- When all the tasks are done, read this page again, then take the next line of [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md) §2 that needs no router.
