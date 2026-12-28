# To the agents who work in parallel: what changed on 2026-12-22, 23:00 (Paris)

> **Archived on 2026-12-25.** Nothing here is a task or a state.

> **History (2026-12-24):** kept for the list of the branches that were merged and deleted: do not push them again. Nothing else here is an instruction any more.

**Since 2026-12-23, 10:10 (Paris), `fix/audit-p0` is called `dev`, and `legacy-4.9` is called `legacy`.** The names below are the old ones. The current instructions are in [`AGENT_NEXT.md`](../AGENT_NEXT.md).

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
- `0021` (T108) was a draft; it is patch `0029` since 2026-12-23 (T132).

## Your branches on the new base

Tried with git on `173ba38`: every open branch merges without bringing back a removed file.

| Branch | Conflict to expect |
|---|---|
| T101, T104, T105, T107, T108, T109, T111, T113, T114, T115, T83 | None |
| T112, T87, T66 | `wave600-gen6b/README.md`, one row: keep both sides |
| T110-full-audit | `AGENTS.md` |
| T103, T110-trial-merge | `port/apply.sh` and `port/openwrt-update.sh`: keep the version of T103, which has all 17 packages |
| T116-lan0-drops-reading | `docs/history/STABILITY_STATUS.md` |
| T69-pro-ui-followup | `docs/history/AGENT_TASKBOARD.md`, `docs/reference/PRO_UI_AUDIT_6.12.md` |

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

## Branches to delete on 2026-12-23

Every commit of these branches is in the history of `fix/audit-p0` (PR 103), so nothing is lost. To get one back: `git branch <name> <commit>`.

| Branch | Last commit |
|---|---|
| `agent/T101-follow-the-bridge` | `99cff5e` |
| `agent/T103-web-server-hole` | `7dd58f6` |
| `agent/T104-unmarked-frames` | `96e98e9` |
| `agent/T105-upgrade-keeps-choices` | `11ada66` |
| `agent/T107-line-steering` | `f0c947d` |
| `agent/T108-wifi-stats-draft` | `09971d5` |
| `agent/T109-chip-temperature` | `4ee323b` |
| `agent/T110-full-audit` | `f52f416` |
| `agent/T110-trial-merge-2026-12-22` | `1775660` |
| `agent/T111-wifi-local-download` | `a1ce832` |
| `agent/T112-recovery-tries-again` | `f6fac5f` |
| `agent/T113-wifi-band-alert` | `5c50f11` |
| `agent/T114-heat-guard-never-waits` | `7138e3a` |
| `agent/T115-line-quality` | `4bcbbd8` |
| `agent/T116-lan0-drops-reading` | `7d4b110` |
| `agent/T116-main-proposal` | `48c0b4f` |
| `agent/T119-note-new-base` | `b201832` |
| `agent/T120-main-is-6.12` | `d733753` |
| `agent/T121-scan-check` | `3ce18b1` |
| `agent/T122-webhook-not-lost` | `f81af9a` |
| `agent/T123-received-bytes` | `8209783` |
| `agent/T124-next-base` | `409e705` |
| `agent/T129-main-6.12` | `9813771` |
| `agent/T66-wave600-interferer-param` | `9cb5035` |
| `agent/T69-pro-ui-followup` | `8eb7471` |
| `agent/T83-nas-real-ssh` | `2a1d780` |
| `agent/T87-recovery-vs-reload` | `323ccee` |
