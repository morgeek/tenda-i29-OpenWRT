# What the agents do next

**Read this page when you start and before each new task**, always in its latest version:

```sh
git fetch --prune origin
git show origin/dev:docs/AGENT_NEXT.md
```

Updated on 2027-01-01 (T267, after the installation of `026e9a6` on the i29 and the merge of `#265`).

## In one minute

- **What we make:** a Linux 6.12 (OpenWrt 25.12) system replacing Tenda's firmware on the i29. Access point up to the release; client and router modes after it. Eight objectives: [the goal](PLAN.md#the-goal).
- **Where it stands:** the i29 runs `026e9a6`, the files of `main` ([the state](STATUS.md#what-runs)). `dev` is ahead with T265, which has never run there. **The next image goes in by SSH, not from `/pro/`** (D19).
- **The code is in modules since `v6.60`:** `app.js` and its pages (`luci-app-i29-pro/www/pro/*.js`), `rpcd/i29pro` and its Lua modules (`usr/libexec/i29pro/*.lua`, loaded when needed), `i29prod.c` and its five `.inc` (one compilation unit). A new method goes in a module, not in the main file.
- **The 4.9 system is retired.** What is left of it: the branch `legacy`.

Everything else: [`PLAN.md`](PLAN.md), [`STATUS.md`](STATUS.md), [`AGENTS.md`](../AGENTS.md), [`README.md`](README.md).

## In this order

> **Rule reminder:** No `sysupgrade` or parameter change on the live i29 without the maintainer's explicit word for that commit.

1. **The image of T265 on the i29** (`dev`, merged on 2027-01-01), on the maintainer's word, checksum compared before, [by SSH](guides/I29_TRIALS.md#to-install-an-image) because of D19. It holds everything of `026e9a6`. First the checks [with each new image](guides/I29_TRIALS.md#with-each-new-image), written in the hardware log as §67: a second copy of the settings closes D18 (E89). Then the buffers of the Wi-Fi chip (E88, T257: `tx_frames_late` is off at the start).
2. **Its trials, E86 and E90 to E98:** what Tenda's system does and ours did not. What waits for its trial is in the image, closed, and is opened on the i29 itself: no image is built for that. What they show is corrected with T267 in the next image, **one image for all of it**.
3. **The long runs** on that image, then **the release `v6.0.0`** with [`tools/make_release.py`](../tools/make_release.py), once the maintainer accepts what is missing in the [release criteria](STATUS.md#release-criteria).
4. **One draft pull request, not to merge as it is: `#232` (`0063`, W22).** The address is compared before the memory is waited for. To rebase on `dev`: its red check is a mirror that did not answer once, corrected there since. Missing: a switch, off at the start ([rule 9](../AGENTS.md#3-how-to-work)), its row in the [README of the patches](../research/kernel-6.12/wave600-gen6b/README.md), and a measure before and after on the i29. `#233` was closed on the maintainer's word (2026-12-31): it asserted the defect that `datapath/0030` corrects.
5. **Without the router:** the other lines of [the plan](PLAN.md#without-the-router), in their order. What needs an answer first: [for the maintainer](PLAN.md#for-the-maintainer).

Red in the CI at *"the main image starts with its own scripts"*? It may be G10. The check that failed is written on the page of the run; start the run again before looking for the cause in the code. **A push to a branch with an open pull request cancels its image build** and starts the two hours and a half again: group them.

**Do not touch `0010-wave600-dc-group-frames-flag.patch`:** the correction of group frames of AX50 Alpha 9 is in it already, with the bit of our chip (`BIT(13)`, not `BIT(14)`).

**Privacy:** never commit real MACs, SSIDs, passphrases, addresses of the home, tokens or host names. Do not disassemble Tenda's modules again: what was found is in [`HARDWARE_MAX_6.12.md`](reference/HARDWARE_MAX_6.12.md).

## Numbers

Branches start from `dev`. Next free: task T268, Wi-Fi patch `0075` (`0063` is the draft `#232`), packet path patch `0032`, trial E99, lines W33, S19, A61, U13 and G13. A number that `docs/history/` has used is not free again.
