# Brief for the full audit

> **History (2026-12-24):** the audit is done ([result](AUDIT_RESULT_2026-12.md)), and two others followed ([latest](AUDIT_2026-12-24.md)). Sections 2 (not allowed) and 4 (how to prove) still hold; `fix/audit-p0` is now `dev`.

Written on 2026-12-22 for the agent that audits the whole project, at the maintainer's request (Morgeek). This page is enough to start.
The maintainer reads French: write the summary for them in French, short, conclusion first. The documents of the repository are in English.

## 1. The task

Audit everything, in depth, and say what is wrong, what is only believed, and what is missing before this firmware can be called stable.
**Doubt the documents, this one included.** A statement holds only if you can trace it to code, to a test that would fail without it, or to a measure on the router.

**Project.** i29 Pro, based on OpenWrt: one image that replaces the whole system of a Tenda i29 V1.0 (ceiling access point, Intel GRX350, WAV654 Wi-Fi 6, 128 MiB of RAM, 16 MiB of flash) with Linux 6.12.112 / OpenWrt 25.12.6.
**Goal and release gate:** [`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md). Linux 4.9 (`main`) is a reference only: do not audit it as a product.

**You deliver** a branch `agent/T110-full-audit` from `fix/audit-p0`, with a draft pull request that holds:

1. `docs/history/AUDIT_RESULT_2026-12.md`: the verdict first, then the findings, each with severity (blocker, serious, minor), file and line, how you know (section 4), how to reproduce it, and the fix you propose;
2. a list of statements of the documents that you found false, outdated or unproven;
3. what you did **not** audit, and why.

Small and certain fixes go in separate branches and draft pull requests, one subject each. Then add or correct lines in the single list of open work, [`PATH_TO_THE_GOAL.md` §2](PATH_TO_THE_GOAL.md#2-everything-that-is-left). Do not start a second list.

## 2. Not allowed

- **Do not touch the router**: no SSH, web, serial, scan or image. Write the test you need; the maintainer decides.
- **Merge nothing**, close nothing, mark nothing ready. Never push to `main` or `fix/audit-p0`, never rewrite the history of a branch.
- **The repository is public.** No password, key, MAC address, serial number, client name, flash dump, Tenda or Intel binary. **A security hole that someone could use today goes to the maintainer directly, not in git**: write in git only that one point was reported.
- No `Signed-off-by`, no message to OpenWrt or any other project ([`UPSTREAMING.md`](../upstream/UPSTREAMING.md)). The name is "i29 Pro", never "OpenWrt Pro".
- Never skip or weaken a test to get green.

## 3. Real state, 2026-12-22, evening

- **On the router:** image `d3a1ee2` (PR 93) since 13:33 local, an unchanged CI build plus the nine Wi-Fi firmware files of the i29. Wi-Fi 6 on both bands, about 20 clients.
- **Being built:** PR 96 (`6cdeea5`), not installed when this was written: adds PR 74, the `uhttpd` of 25.12.7, the Intel PHY driver, `ethtool`.
- **`fix/audit-p0` alone has never run on the router.** It holds the merged fixes, but not `0014` nor PR 74.
- **No full night without a crash is proven yet** on an image with `0019` and `0020`. Longest run without a Wi-Fi firmware crash: about 5 h 25.

### Where the code is

| Branch or PR | Content | Proof |
|---|---|---|
| `fix/audit-p0` | The base: boot guard, rescue, driver patches `0001`-`0013`, `0019`, `0020`, `/pro/`, MQTT | Router, in the trial images |
| `agent/T75-trial-11-2026-12-22` (93), `agent/T75-trial-12-2026-12-22` (96) | Trial images. Never to be merged | Router; CI |
| `agent/T69-pro-ui-audit` (74) | `/pro/` control by control; read its `docs/reference/PRO_UI_AUDIT_6.12.md` | CI, most Wi-Fi settings on the router |
| `agent/T66-wave600-interferer-param` | `0014`, a parameter to turn the interferer detection off | Router |
| `agent/T87-recovery-vs-reload` (83) | `0018`: a recovery does not cross a Wi-Fi reload | Fake firmware |
| `agent/T107-line-steering` (99) | Network load on the four CPUs in a line; `docs/reference/PACKET_STEERING_6.12.md` | Values set by hand on the router: 430-438 Mb/s |
| `agent/T101-follow-the-bridge`, at `ac20a1f` or later | Holds T71 and T95-T100: 3 + 14 patches, switches off by default; `docs/reference/HARDWARE_MAX_6.12.md`, `docs/reference/HW_BRIDGE_OFFLOAD_6.12.md` | Simulated; **no CI run ever** |
| `agent/T103-web-server-hole` | 17 packages of OpenWrt 25.12.7 | Applies; not built |
| `agent/T105-upgrade-keeps-choices`, `agent/T83-nas-real-ssh` | Settings kept by an upgrade; NAS backup | Integration tests, containers |
| `agent/T108-wifi-stats-draft` | `0021`, firmware statistics: a draft | Not compiled |

**Never to be installed**, do not take code from them: images of PRs 72 (`349a500`), 80 (`b6e9dfb`), 86, 87 (patch `0015`) and 88 (`0019` without `0020`). Older commits of T99, T100 and T101 hold a fault in `0009`.

## 4. How to prove

Give one level to each finding: **read** (code or firmware), **simulated**, **CI**, **measured on the i29** (with the section of [`HW_FINDINGS_2026-12-20.md`](../reference/HW_FINDINGS_2026-12-20.md)). Only the last one counts for the router.

- **A green simulator proves only the rules someone put in it.** `0015`, then `0019` alone, passed both simulators and would have stopped the real firmware ([rules](WIFI_VAP_RULES_REVIEW_0019.md)).
- **A test must fail without its fix.** Take the fix out and run it: this is the best use of your time on the existing tests.
- An absence of crash proves little without its duration and its load.
- The commands of the tests are in [`ci.yml`](../../.github/workflows/ci.yml), [`wave600-mock.yml`](../../.github/workflows/wave600-mock.yml), [`antibrick.yml`](../../.github/workflows/antibrick.yml) and [`research-kernel-xrx500.yml`](../../.github/workflows/research-kernel-xrx500.yml) (about 1 h 45). The fake-firmware test does not run on pull requests: only on a push to `fix/audit-p0`, or by hand.

## 5. What to read first

1. [`AGENTS.md`](../../AGENTS.md), then the [index of the documents](../README.md).
2. [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md): what is left. [`STABILITY_STATUS.md`](STABILITY_STATUS.md): release criteria and open defects D1-D13.
3. [`HW_FINDINGS_2026-12-20.md`](../reference/HW_FINDINGS_2026-12-20.md) from §16: what was really seen on the board.
4. [`research/kernel-6.12/README.md`](../../research/kernel-6.12/README.md) and the [driver patches](../../research/kernel-6.12/wave600-gen6b/README.md). They apply to `mordesku/openwrt-tp-link-ax50` at `04bbf10`: audit the result, not only the patches.
5. [`ANTIBRICK_DESIGN.md`](../guides/ANTIBRICK_DESIGN.md), [`WIFI_APP_FATAL_ANALYSIS.md`](../reference/WIFI_APP_FATAL_ANALYSIS.md), [`HARDWARE_USE_6.12.md`](HARDWARE_USE_6.12.md) (French).

## 6. What to audit, in this order

1. **What could brick or lock out the router.** Boot guard, rescue, `i29-flash`, `sysupgrade`, settings backup. There is no SPI programmer. Does the guard confirm a boot that has no network or no Wi-Fi? What happens with a full or damaged `/overlay`, a power cut at each step, a raw CI image sent through `/pro/`?
2. **The Wi-Fi driver** (`wave600-gen6b`). Races between recovery, reload, `stop_ap` and station changes; what survives a recovery; memory given back on each error path; locks and sleeping in atomic context; big-endian fields; sizes sent to the firmware.
3. **The security of the network services**: `rpcd` plugin and its access lists, `/ubus`, CGI scripts, sessions and second factor, uploads, restore of a backup, `i29-mqttd`, TLS, secrets in logs or readable files, firewall for guests. Packages behind on security fixes.
4. **The network path**: `packet-steering.sh`, DSA and datapath patches of the port, then T101 (buffers, order of frames, caches, what happens when a switch is turned at full load).
5. **Memory and long runs.** About 22 MB are free. Look for slow leaks in the daemons, the driver and `/tmp`; flash writes per day.
6. **The tests and the CI**: what they do not cover, what passes for the wrong reason, actions and downloads that are not pinned, reproducible build.
7. **`/pro/`**: controls that do nothing, wrong values, unproven features shown as working. Use PR 74, not the base.
8. **The documents**: contradictions, statements without proof, licences and origin of the code.

## 7. Doubtful points to dig first

| Point | What is known | Question |
|---|---|---|
| **D7**, Wi-Fi data path stuck until a reset | Seen once, 2026-12-21; not cured by a driver reload | Which state outside the driver can block, and what would show it? |
| **D11**, 5 GHz deaf after a crash during a reload | Seen once; a restart cures it. `0018` is a guess | Does `0018` cover every path, and can it hang a command? |
| **`0019` + `0020`**, hidden network of the firmware | No crash since, but the firmware is only read in part. Tenda also sends it `SET_BSS`, we do not | Other requests sent in a state that the firmware refuses? Effect on the radio? |
| **D1**, group frames copied one by one (`0012`) | Works, but the firmware's own group path still does not, cause unknown | Cost with 30 clients; what the limit of 100 frames per second drops |
| **D12**, `lan0` drops for 10-14 s, 8 times in a day | Three images. The PHY used the generic driver; the 1 Gb/s "multi-port" bit differs from Tenda. PR 96 tries it | Is there another difference with Tenda's system? |
| **D13**, 2.4 GHz slow downwards | The driver sends signal 0 when a client joins, Tenda sends the real one. Not proven to be the cause | What else differs in the station and rate settings? |
| About 150 Mb/s from the cable to Wi-Fi on the local network, 270-359 from the Internet | One pass, HTTP, `cpu0` under 40 % (§30.7) | Queue of 32 buffers shared by both bands? Aggregation? The test itself? |
| No protection against a hot radio | The driver gives no radio temperature; only the processor is watched | Can the firmware give it? |
| Country, radar channels, 160 MHz | Never tried; a country change can stop the firmware | What must be refused until then? |
| Guests without a VLAN, or on two bands | Not isolated from the home network, or from each other across bands | Is it said clearly, and can the firewall do it? |
| The jumbo pool, 8 MiB | Seems unused | Can it be given back? |

## 8. Already decided by the maintainer: do not reopen

- Linux 6.12 only since 2026-12-21; access point only for now; `/pro/` and not LuCI.
- Flash layout with one system and a rescue, no A/B. The flash lock of U-Boot is put aside.
- The driver is plan A (`wave600_wifi`), not MaxLinear's.
- The fix of the crashes (PR 92) was merged before a full night, knowingly.
- The repository stays public and its history is not rewritten.
- MQTT 5 for Home Assistant; the NAS pulls the settings backup.
- Order of work: Wi-Fi stability, then the network path, then features.

If the audit shows that one of these choices is dangerous, say so with the proof, once.
