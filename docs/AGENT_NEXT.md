# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

Updated on 2026-12-31 (T262, the audit; T263, the card of a Wi-Fi network).

## In one minute

- **What we make:** a Linux 6.12 (OpenWrt 25.12) system replacing Tenda's firmware on the i29. Access point up to the release; client and router modes after it. Eight objectives: [the goal](PLAN.md#the-goal).
- **Where it stands:** `main` and `dev` are the same commit, `v6.60` (`fa4872d`). The i29 has an older image, with newer pages put in by hand: [what runs](STATUS.md#what-runs).
- **The code is in modules since `v6.60`:** `app.js` and its pages (`luci-app-i29-pro/www/pro/*.js`), `rpcd/i29pro` and its Lua modules (`usr/libexec/i29pro/*.lua`, loaded when needed), `i29prod.c` and its five `.inc` (one compilation unit). A new method goes in a module, not in the main file.
- **The 4.9 system is retired.** What is left of it: the branch `legacy`.

Everything else: [`PLAN.md`](PLAN.md), [`STATUS.md`](STATUS.md), [`AGENTS.md`](../AGENTS.md), [`README.md`](README.md).

## Handoff: in this order

> **Rule reminder:** No `sysupgrade` or parameter change on the live i29 without the maintainer's explicit word for that commit.

1. **T262, the corrections of the audit** (`agent/T262-audit-fixes`, `#261`): to read and merge first. It corrects **D18** ([the defect](STATUS.md#open-defects)) and what the audit found in the driver, the page, the updates and the CI: [the list](../CHANGELOG.md). Then T263 (`agent/T263-wifi-network-card`), which starts from it: the page only, one card for each Wi-Fi network.
2. **One image of `dev` on the i29**, on the maintainer's word, checksum compared before. It ends the state "image of one commit, pages of another". The checks: [with each new image](guides/I29_TRIALS.md#with-each-new-image), written in the hardware log as §65.
3. **The long runs** on that image, then **the release `v6.0.0`** with [`tools/make_release.py`](../tools/make_release.py), once the maintainer accepts what is missing in the [release criteria](STATUS.md#release-criteria).
4. **Two draft pull requests, to rebase on `dev`:**
   - **`#232` (`0063`, W22):** the address is compared before the memory is waited for. Missing: its row in the [README of the patches](../research/kernel-6.12/wave600-gen6b/README.md), and a measure before and after.
   - **`#233` (T257):** the case `-71` provoked in the simulator. Its test asserts that the defect exists: it must be turned round with the correction, not merged alone.
5. **T257 (P0)**, then the lines of [the plan](PLAN.md#without-the-router) that need no router.

**Do not touch `0010-wave600-dc-group-frames-flag.patch`:** the correction of group frames of AX50 Alpha 9 is in it already, with the bit of our chip (`BIT(13)`, not `BIT(14)`).

**Privacy:** never commit real MACs, SSIDs, passphrases, addresses of the home, tokens or host names. Do not disassemble Tenda's modules again: what was found is in [`HARDWARE_MAX_6.12.md`](reference/HARDWARE_MAX_6.12.md).

## Numbers

Branches start from `dev`. Next free: task T264, Wi-Fi patch `0070` (`0063` is the draft `#232`), packet path patch `0030`, trial E88, lines W28, S19, A56, U13 and G12. A number that `docs/history/` has used is not free again.
