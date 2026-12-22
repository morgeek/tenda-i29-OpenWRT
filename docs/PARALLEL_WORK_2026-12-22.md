# To the agents who work in parallel: what changed on 2026-12-22, 23:00 (Paris)

Read this before your next push or merge. Decided by the maintainer on 2026-12-22, in the evening.

- **`main` takes the 6.12 system, as a test version.** It goes through PR 102, then PR 2. `fix/audit-p0` stays the branch where work is integrated.
- **Do not merge into `main` or `fix/audit-p0`.** One agent does it, so that two merges do not cross.
- **The Tenda 4.9 system left the tree.** It is whole on the branch `legacy-4.9`: `packages/`, the `build-*.yml` workflows, `deploy_pro_stack.sh` and the like. Do not bring these files back in a merge.
- **Tenda's U-Boot left the tree.** Before the emulator tests: `python3 tools/uboot_dump.py`. It takes the files from commit `6ec2c5a`.
- **PR 102 already holds** patch `0014` (T66), the `uhttpd` part of T103, the Intel PHY driver with `ethtool` (PR 96) and `HW_FINDINGS` §30.9 to §31.

## Update of 2026-12-23: start again from `fix/audit-p0`

Asked by the maintainer while no agent was working. The branches of the table below, with T105 to T123, are merged in `fix/audit-p0` with their whole history (T124, from `agent/T110-trial-merge-2026-12-22`). **Do not go on from the old branches:** make a new one from `fix/audit-p0`.

- `main` = the code that ran on the i29. `fix/audit-p0` = the next image, simulated only. `main` takes it after a trial on the i29.
- Not merged on purpose: `agent/T69-live-findings-2026-12-21` (its old commits hold a private identifier; its findings are copied) and `agent/T75-trial-4`, `-6`, `-11`, `-12` (commits of images that ran on the i29).
- `0021` (T108) is a draft in `wave600-gen6b/drafts/`, applied by nothing.

## Your branches on the new base

Tried with git on `173ba38`: every open branch merges without bringing back a removed file.

| Branch | Conflict to expect |
|---|---|
| T101, T104, T105, T107, T108, T109, T111, T113, T114, T115, T83 | None |
| T112, T87, T66 | `wave600-gen6b/README.md`, one row: keep both sides |
| T110-full-audit | `AGENTS.md` |
| T103, T110-trial-merge | `port/apply.sh` and `port/openwrt-update.sh`: keep the version of T103, which has all 17 packages |
| T116-lan0-drops-reading | `docs/STABILITY_STATUS.md` |
| T69-pro-ui-followup | `docs/AGENT_TASKBOARD.md`, `docs/PRO_UI_AUDIT_6.12.md` |

## Branches deleted on 2026-12-22

Their content is in the base, in a newer branch, or abandoned. T71, T95, T96, T98, T99 and T100 are all in `agent/T101-follow-the-bridge`. Where a document still names one of them, read T101; for T80, read `0019` and `0020` in the base.

| Branch | Last commit |
|---|---|
| `agent/T75-trial-2-2026-12-22` | `0c8dbef` |
| `agent/T75-trial-3-2026-12-22` | `f3100b8` |
| `agent/T75-trial-5-2026-12-22` | `b6e9dfb` |
| `agent/T75-trial-7-2026-12-22` | `4061d47` |
| `agent/T75-trial-8-2026-12-22` | `b07e256` |
| `agent/T75-trial-9-2026-12-22` | `9a4685f` |
| `agent/T75-trial-10-2026-12-22` | `5470a43` |
| `agent/trial-2026-12-22` | `349a500` |
| `agent/T71-hw-offload` | `8473d17` |
| `agent/T95-hardware-max` | `cce19e1` |
| `agent/T96-queues-and-bench` | `4998fb2` |
| `agent/T98-frame-cost` | `eaef343` |
| `agent/T99-no-copy` | `7452b21` |
| `agent/T100-spread-reception` | `66b0dad` |
| `agent/T63-wave600-0012` | `c98b01c` |
| `agent/T80-interferer-master-vap` | `7a7bb1c` |
| `agent/T80-review-0019` | `e9f84b1` |
| `agent/T70-handoff-2026-12-22` | `0172e4d` |
| `agent/T97-docs-2026-12-22` | `f0f2822` |
| `agent/hardware-use-6.12` | `76621d3` |
| `agent/T67-diag` | `310656d` |
| `backport/main-4.9-fixes` | `b808deb` |
