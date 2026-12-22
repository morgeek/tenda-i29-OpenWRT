# Linux 6.12 Stability and Performance Roadmap

**Target platform:** Tenda i29 V1.0  
**Development baseline:** OpenWrt 25.12.x / Linux 6.12.x  
**Status:** Engineering plan — validation results must be recorded separately  
**Decision (maintainer, 2026-12-21):** all development and validation tasks for Linux 4.9 are discontinued; 4.9 remains a feature reference only. All active work and acceptance target Linux 6.12.
**Branch:** Linux 6.12 is integrated on `fix/audit-p0`; `main` takes it as a test version (maintainer, 2026-12-22). The 4.9 stack is on `legacy-4.9`.  
**Results:** [`STABILITY_STATUS.md`](STABILITY_STATUS.md) for all release gates and [`WIFI_6.12_PARITY.md`](WIFI_6.12_PARITY.md) for the Wi-Fi feature scope and acceptance plan. **Facts checked on 2026-12-21** are marked *(checked 2026-12-21)* below.

## 1. Objectives and rules

Deliver a reproducible, stable and performant Linux 6.12 firmware for the Tenda i29. Priorities are: (1) Wi-Fi reliability on both bands, (2) Ethernet/datapath throughput and stability, (3) recovery and long-run stability, (4) automated regression coverage, and (5) reproducible release builds.

Do not treat historical test figures as guarantees. Every result must identify firmware commit, configuration, hardware revision, test topology, duration and raw logs. Never claim a test passed unless it was run. Mark a change **HARDWARE TESTED** only after testing on a physical Tenda i29 V1.0.

## 2. Baseline and known work

The project has a historical OpenWrt 19.07.1 / Linux 4.9.206 reference and one active target: OpenWrt 25.12.6 / Linux 6.12.112. The bench i29 has run Linux 6.12 from flash behind the boot guard since 2026-12-20. Ethernet, SSH, 2.4/5 GHz Wi-Fi, WPA2/WPA3, VLAN, CPU frequency scaling, LEDs and anti-brick recovery have been exercised on the board; reconfirm each capability on the release candidate of `fix/audit-p0` before release. Evidence and limits are in [`HW_FINDINGS_2026-12-20.md`](HW_FINDINGS_2026-12-20.md) sections 16-29.

### Wi-Fi / WAV600

- PR #57 addressed a Data Bus Error associated with an invalid physical address. *(checked 2026-12-21: its first guard looped on an EAPOL frame, an RCU stall that the boot guard caught; replaced by patch `0007` in PR #62.)*
- PR #62 addressed RX/TX datapath handling, RX buffers (2048 × 1728 bytes, *checked 2026-12-21 in patch `0008`*), DMA and DCDP/TMU/GSWIP interactions.
- PR #64 proposed recovery and datapath improvements: DCDP/UMT/GTK recovery, DMA blackout handling, UMT/DQM synchronization, GTK key preservation, regulatory domain, 802.1X, station RX activity and WPA3 beacon handling. *(checked 2026-12-21: merged into `fix/audit-p0` as `e82fd24`. Its "WPA3 beacon handling" was `beacon_prot=0`, set by hand on the router; it is in the image for the port's driver since `d60fe62`.)*
- Historical spot checks reported 14–15 clients on 2.4 GHz (RX 32.1 MB, TX 4.6 MB, zero reported errors) and 3 clients on 5 GHz (RX 23.3 MB, TX 269.5 MB, zero reported errors). These are limited observations, not soak-test evidence.

### Ethernet / datapath

A historical comparison reported TCP LAN1 throughput of 88.1 Mbps on Linux 4.9.206 versus 44.7 Mbps on Linux 6.12.112 (approximately 49% lower). *(checked 2026-12-21: both figures come from `dd | nc` of 128 MiB sent by the router itself over LAN1, not iperf3 and not traffic through the switch; moving IRQ 47 and RPS changed nothing. It measures the router's own sending path. Checked 2026-12-22: one sending process is the limit there. Traffic that crosses the router through LAN1 reaches 293-362 Mb/s down and 323-358 up, limited by `cpu0`, HW_FINDINGS §26 and §29.1.)* Reproduce this under controlled, identical conditions, with iperf3. Investigate GRX350, GSWIP, DCDP, CBM/DQM, TMU, DMA, IRQ affinity/coalescing and hardware/software offload. Linux 4.9 figures are a diagnostic reference, not a development target.

### Recovery and feature parity

- Anti-brick recovery after three failed boots, with rescue access at 192.168.2.1. *(checked 2026-12-21: written in `research/kernel-6.12/antibrick/` from 2026-12-17; PR #63 only documented it. Validated on hardware on 2026-12-20: three failed boots started the rescue system, which restored the main system with `i29-flash`, HW_FINDINGS §20.)*
- PR #59 added iperf3, `tc-tiny`, CAKE/PIE, `fw-upload` and the minified `/pro/`. *(checked 2026-12-21: i29-acme was deferred in the same PR, until its mbedtls 3.6 port. On the router since image `c234dd0`, 2026-12-22.)*
- Earlier RPC parity tracking reported 85/92 checks *(on RAM image `1339c04`, before PRs #59-#64)*. Re-run and publish a current inventory, including RPC, EIP-97 and required network packages.
- A previous First Flash Gate report was 10/13 validations. Recalculate from current tests; do not carry the old count forward as current status. *(checked 2026-12-21: 10/13 in [`FIRST_FLASH_6.12.md`](FIRST_FLASH_6.12.md); the installation itself was made at 9/13. Those 13 conditions are for installing, not this release gate.)*

### Open board issues and fixes awaiting validation *(state checked 2026-12-21)*

*(Checked 2026-12-22: this list is the state of 2026-12-21. Since then, on the router with image `c234dd0`: group frames reach Wi-Fi clients (`0012`), `reboot` after a recovery and the WPA3 setting are fixed, and the assert 244 has a cause read in the firmware, with a fix that is only simulated. Current state: [`STABILITY_STATUS.md`](STABILITY_STATUS.md#open-defects).)*

- Broadcast and multicast still fail on the installed image in `dc_mode0` (ARP, mDNS, printing), both bands. Patch `0010` fixes DirectConnect group-frame encoding in code; local fake-firmware scenarios and Wave600 mock CI #17 pass, but the patch has not been tested on the board.
- Intermittent firmware asserts `APP_FATAL core=0 line=244`, each recovered in about 4 s.
- A software `reboot` hung after a firmware recovery on the installed image. Fix `d60fe62` passes CI but has not been tested on the router.
- WPA3 currently needs `beacon_prot=0`, which was set manually on the router. `d60fe62` adds it to the image configuration; that change is not installed yet.
- The simulated-chip CI found an intermittent `NULL pointer dereference` in `wave600_dma_poll()`. Patch `0011` passes local fake-firmware scenarios and Wave600 mock CI #17; hardware validation is still required.

Details and next steps: [`STABILITY_STATUS.md`](STABILITY_STATUS.md#open-defects).

## 3. Work phases

### Phase 0 — Establish the Linux 6.12 source of truth
- Inventory branches, tags, open/merged PRs, patches, build configs and CI workflows.
- Record exact kernel/OpenWrt revisions and board configuration.
- Keep Linux 4.9 documentation clearly marked as historical reference; retain factory, bootloader and recovery knowledge without reopening 4.9 implementation or validation work.
- Create a current feature-parity matrix and hardware test baseline.

### Phase 1 — Wi-Fi correctness and recovery
- Stabilize WAV600 RX/TX, DMA descriptors, buffer ownership/size, NAPI and interrupt paths.
- Verify DCDP, UMT, DQM, TMU and GSWIP interactions under bidirectional load.
- Exercise recovery after stalled RX/TX, DMA timeout/blackout and lost firmware/driver state.
- Validate WPA2, WPA3, GTK rekey, 802.1X, regulatory settings, beacon handling and reconnect behavior.
- Test 2.4 GHz and 5 GHz independently and concurrently.

### Phase 2 — Ethernet and datapath performance
- Reproduce the reported throughput regression with controlled iperf3 tests.
- Profile CPU utilization, IRQ distribution, DMA, queueing, packet drops and offload paths.
- Test LAN-LAN, LAN-WAN, LAN-Wi-Fi and Wi-Fi-LAN paths (LAN-WAN only if router mode is ever wanted: the i29 stays an access point, maintainer decision 2026-12-16).
- Fix correctness issues before tuning throughput. Record before/after numbers and configuration.

### Phase 3 — Stability, memory and recovery
- Investigate kernel panic/Oops, RCU stalls, soft/hard lockups, memory corruption/leaks, DMA errors and interface hangs.
- Validate watchdog behavior, cold boot, warm reboot, power interruption and rescue mode.
- Check thermal behavior and memory pressure during sustained concurrent workloads.

### Phase 4 — Automated regression and CI
- CI: reproducible build, package checks, static analysis and available unit tests.
- Add mocked tests for DMA/RX/TX state machines where practical.
- Run hardware-in-the-loop tests separately; CI success is not hardware validation.
- Preserve logs and machine-readable test results as build artifacts.

### Phase 5 — Performance optimization
- Establish repeatable baselines before tuning.
- Measure throughput, latency, jitter, packet loss, CPU, IRQ load and memory.
- Optimize only with evidence; reject changes that improve peak throughput while degrading stability or latency.

### Phase 6 — Reproducible release
- Pin source revisions and build dependencies.
- Produce checksums, build manifest, configuration, release notes and recovery instructions.
- Run the complete release gate below on the release candidate.

## 4. Test plan

### Wi-Fi functional matrix
- Bands: 2.4 GHz, 5 GHz, then both simultaneously.
- Security: WPA2-PSK and WPA3-SAE; include rekey/reconnect and mixed-client compatibility where supported.
- Client counts: 1, 5, 10 and 15 per radio, increasing only as stability permits.
- Validate association, DHCP, DNS, gateway/LAN reachability, WAN access, bidirectional RX/TX, roaming/reconnect and sustained traffic.
- Capture station statistics, driver counters, kernel logs and packet loss.

### Ethernet and network matrix
- iperf3 TCP and UDP in both directions; record throughput, retransmits, jitter and loss.
- LAN-LAN, LAN-WAN, wired-to-Wi-Fi and Wi-Fi-to-wired paths (LAN-WAN: not applicable to an access point).
- Test VLAN, QoS/tc and offload both enabled and disabled where applicable.
- Compare identical endpoints, cables, MTU, CPU governor and firmware settings.

### Recovery and soak tests
- 100 Wi-Fi recovery/reconnect cycles without manual reboot.
- 30 cold boots.
- 24-hour Wi-Fi soak per band and concurrent dual-band soak.
- 12-hour sustained TCP/UDP and 12-hour Ethernet load.
- 24-hour concurrent network workload and 12-hour combined stress test.
- Record temperature, memory use, uptime, errors and any throughput degradation.

## 5. Release acceptance gate

A release candidate is not accepted until all applicable items are demonstrated on physical hardware:

- 30 successful cold boots and working watchdog/recovery.
- 24-hour stable operation on each Wi-Fi band and simultaneous dual-band operation.
- WPA2 and WPA3 validation; up to 15 clients per radio under the defined test conditions.
- 100 successful recovery/reconnect cycles.
- DHCP, DNS, VLAN, LAN/WAN and required packages verified (LAN/WAN: accepted limitation while the i29 stays an access point).
- Ethernet Gigabit path performance measured and regression explained; no unexplained severe regression.
- Sustained TCP/UDP tests complete without interface lockup or unbounded packet loss.
- No unexplained memory growth, DMA errors, kernel panic, Oops, RCU stall or lockup.
- Thermal behavior remains within safe operating limits.
- CI build and regression jobs are green; firmware build is reproducible.

Any unmet criterion must be listed explicitly as a release blocker or accepted limitation with rationale.

## 6. Agent / contributor roles

- **A0 — Lead Engineer:** architecture, task coordination, review, integration and release decisions.
- **A1 — Wi-Fi Driver:** WAV600, RX/TX, DMA, WPA2/WPA3 and recovery.
- **A2 — Ethernet & Datapath:** GRX350, GSWIP, DCDP, CBM/DQM, TMU, DMA and throughput.
- **A3 — Stability & Recovery:** crashes, watchdog, reboot, memory, thermal and anti-brick.
- **A4 — Test Engineering:** test automation, regression matrix, CI and hardware-in-the-loop.
- **A5 — Performance:** CPU, IRQ, DMA, throughput, latency and profiling.
- **A6 — Build & Integration:** Linux 6.12 firmware, packaging, reproducibility and integration.

Roles may be assigned to people or coding agents; ownership does not imply that work is complete.

## 7. Contributor / agent contract

1. Read `AGENTS.md` and relevant documentation before changing code.
2. Inspect current commits, branches and related PRs; do not assume historical status is current.
3. Use a dedicated branch for each task and keep changes scoped.
4. Build the affected target and run relevant automated tests.
5. Provide before/after measurements for performance or behavior changes.
6. Never invent results, hide errors or label untested work as validated.
7. Do not merge untested driver/datapath changes.
8. Mark **HARDWARE TESTED** only after a physical Tenda i29 V1.0 test.
9. Every change report must include: problem, root cause, files/changes, build, tests, results, risks and validation status.

## 8. Required status reporting

Maintain a living matrix ([`STABILITY_STATUS.md`](STABILITY_STATUS.md)) with one row per feature/test and these fields: status (NOT STARTED / IN PROGRESS / CI PASS / HARDWARE TESTED / BLOCKED), commit, hardware revision, test date, test duration, result, log/artifact link and known limitations.

This roadmap defines intended work and acceptance criteria. It does not assert that the phases or release gate have already been completed.
