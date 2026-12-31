# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

Updated on 2026-12-31 (T262, the audit; T263, the card of a Wi-Fi network; their handoff; T257 and T260).

## In one minute

- **What we make:** a Linux 6.12 (OpenWrt 25.12) system replacing Tenda's firmware on the i29. Access point up to the release; client and router modes after it. Eight objectives: [the goal](PLAN.md#the-goal).
- **Where it stands:** `main` and `dev` are the same commit, `v6.60` (`fa4872d`). The i29 has an older image, with newer pages put in by hand: [what runs](STATUS.md#what-runs).
- **The code is in modules since `v6.60`:** `app.js` and its pages (`luci-app-i29-pro/www/pro/*.js`), `rpcd/i29pro` and its Lua modules (`usr/libexec/i29pro/*.lua`, loaded when needed), `i29prod.c` and its five `.inc` (one compilation unit). A new method goes in a module, not in the main file.
- **The 4.9 system is retired.** What is left of it: the branch `legacy`.

Everything else: [`PLAN.md`](PLAN.md), [`STATUS.md`](STATUS.md), [`AGENTS.md`](../AGENTS.md), [`README.md`](README.md).

## Handoff: in this order

> **Rule reminder:** No `sysupgrade` or parameter change on the live i29 without the maintainer's explicit word for that commit.

1. **`#261` (`agent/T262-audit-fixes`): the corrections of the audit (T262) and one card for each Wi-Fi network in `/pro/` (T263).** To read and merge first. It corrects **D18** ([the defect](STATUS.md#open-defects)) and what the audit found in the driver, the page, the updates and the CI: [the list](../CHANGELOG.md).
   - On its last commit, `23d752d`, `CI Checks`, `Boot guard` and the simulated Wi-Fi chip are green. The image build (run `52967618871`) was not finished when this was written: look at it first.
   - **Do not push to that branch before the merge**, not even a page: it cancels the build and starts its two hours and a half again.
   - Red at *"the main image starts with its own scripts"*? It may be G10 ([the plan](PLAN.md#without-the-router)). The check that failed is written on the page of the run; start the run again before looking for the cause in this code.
   - The text on GitHub is the one of its first part. The present one is the message of the commit *"docs: handoff of T262 and T263"* on `agent/T262-handoff`, to paste there.
   - The maintainer, or the agent that they name, merges. Then this page: merge `agent/T262-handoff`, and take this item out.
2. **One image of `dev` on the i29**, on the maintainer's word, checksum compared before. It ends the state "image of one commit, pages of another". The checks: [with each new image](guides/I29_TRIALS.md#with-each-new-image), written in the hardware log as §65.
3. **The long runs** on that image, then **the release `v6.0.0`** with [`tools/make_release.py`](../tools/make_release.py), once the maintainer accepts what is missing in the [release criteria](STATUS.md#release-criteria).
4. **Two draft pull requests, to rebase on `dev`:**
   - **`#232` (`0063`, W22):** the address is compared before the memory is waited for. With the corrections of `#261`, the whole scenario of the simulated chip passes (`1:1`, 2026-12-31). Missing: its row in the [README of the patches](../research/kernel-6.12/wave600-gen6b/README.md), and a measure before and after.
   - **`#233` (T257):** the case `-71` provoked in the simulator. Its test asserts that the defect exists: it must be turned round with the correction, not merged alone. It passes with `tx_frames=32` only. With 2048, the default of the image, it fails on its own branch too (`restarts.py`, 12 restarts): the ring is empty, so the wrong place in it is not read. **Not needed any more with item 5**, whose tests provoke the same message and correct it: to close then.
5. **T257 (P0): `agent/T257-lost-buffers`**, on top of `agent/T262-handoff`: its pull request also shows the commits of `#261` until that one is merged. To merge after both. It needs an image of the CI, then E88 on the i29. The same branch holds **T260**, two commits of its own: the alert when the rescue system is damaged, and the present system saved as a file before an update. Both are to try with the image (E50).
6. Then the lines of [the plan](PLAN.md#without-the-router) that need no router.

**Do not touch `0010-wave600-dc-group-frames-flag.patch`:** the correction of group frames of AX50 Alpha 9 is in it already, with the bit of our chip (`BIT(13)`, not `BIT(14)`).

**Privacy:** never commit real MACs, SSIDs, passphrases, addresses of the home, tokens or host names. Do not disassemble Tenda's modules again: what was found is in [`HARDWARE_MAX_6.12.md`](reference/HARDWARE_MAX_6.12.md).

## Numbers

Branches start from `dev`. Next free: task T264, Wi-Fi patch `0070` (`0063` is the draft `#232`), packet path patch `0031`, trial E89, lines W28, S19, A56, U13 and G12. A number that `docs/history/` has used is not free again.
