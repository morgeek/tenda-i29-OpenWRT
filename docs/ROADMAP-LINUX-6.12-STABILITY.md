# Linux 6.12 Stability and Performance Roadmap

**Target platform:** Tenda i29 V1.0  
**Development baseline:** OpenWrt 25.12.x / Linux 6.12.x  
**Status:** Engineering plan — validation results must be recorded separately  
**Decision:** Linux 4.9 is legacy/reference only. New development and acceptance work targets Linux 6.12.

## 1. Objectives and rules

Deliver a reproducible, stable and performant Linux 6.12 firmware for the Tenda i29. Priorities are: (1) Wi-Fi reliability on both bands, (2) Ethernet/datapath throughput and stability, (3) recovery and long-run stability, (4) automated regression coverage, and (5) reproducible release builds.

Do not treat historical test figures as guarantees. Every result must identify firmware commit, configuration, hardware revision, test topology, duration and raw logs. Never claim a test passed unless it was run. Mark a change **HARDWARE TESTED** only after testing on a physical Tenda i29 V1.0.

## 2. Baseline and known work

The project history contains two tracks: OpenWrt 19.07.1 / Linux 4.9.206 and experimental OpenWrt 25.12.6 / Linux 6.12.112. Linux 6.12 has been reported to boot on hardware, with Ethernet, SSH, 2.4/5 GHz Wi-Fi, WPA2/WPA3, VLAN, CPU frequency scaling, LEDs and anti-brick recovery exercised. Reconfirm each capability against current main before release.

### Wi-Fi / WAV600

- PR #57 addressed a Data Bus Error associated with an invalid physical address.
- PR #62 addressed RX/TX datapath handling, RX buffers (reported as 2048 × 1728 bytes), DMA and DCDP/TMU/GSWIP interactions.
- PR #64 proposed recovery and datapath improvements: DCDP/UMT/GTK recovery, DMA blackout handling, UMT/DQM synchronization, GTK key preservation, regulatory domain, 802.1X, station RX activity and WPA3 beacon handling. Its merge state must be checked before relying on it.
- Historical spot checks reported 14–15 clients on 2.4 GHz (RX 32.1 MB, TX 4.6 MB, zero reported errors) and 3 clients on 5 GHz (RX 23.3 MB, TX 269.5 MB, zero reported errors). These are limited observations, not soak-test evidence.

### Ethernet / datapath

A historical comparison reported TCP LAN1 throughput of 88.1 Mbps on Linux 4.9.206 versus 44.7 Mbps on Linux 6.12.112 (approximately 49% lower). Reproduce this under controlled, identical conditions. Investigate GRX350, GSWIP, DCDP, CBM/DQM, TMU, DMA, IRQ affinity/coalescing and hardware/software offload. Linux 4.9 figures are a diagnostic reference, not a development target.

### Recovery and feature parity

- PR #63 reportedly added anti-brick recovery after three failed boots, with rescue access at 192.168.2.1. Validate on hardware.
- PR #59 reportedly added iperf3, tc, i29-acme and QoS-related functionality.
- Earlier RPC parity tracking reported 85/92 checks. Re-run and publish a current inventory, including RPC, EIP-97 and required network packages.
- A previous First Flash Gate report was 10/13 validations. Recalculate from current tests; do not carry the old count forward as current status.

## 3. Work phases

### Phase 0 — Establish the Linux 6.12 source of truth
- Inventory branches, tags, open/merged PRs, patches, build configs and CI workflows.
- Record exact kernel/OpenWrt revisions and board configuration.
- Reconcile documentation that still describes Linux 4.9; mark it LEGACY or archive it without deleting factory, bootloader or recovery knowledge.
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
- Test LAN-LAN, LAN-WAN, LAN-Wi-Fi and Wi-Fi-LAN paths.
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
- LAN-LAN, LAN-WAN, wired-to-Wi-Fi and Wi-Fi-to-wired paths.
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
- DHCP, DNS, VLAN, LAN/WAN and required packages verified.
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

Maintain a living matrix with one row per feature/test and these fields: status (NOT STARTED / IN PROGRESS / CI PASS / HARDWARE TESTED / BLOCKED), commit, hardware revision, test date, test duration, result, log/artifact link and known limitations.

This roadmap defines intended work and acceptance criteria. It does not assert that the phases or release gate have already been completed.
