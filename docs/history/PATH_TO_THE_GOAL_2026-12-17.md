# The way to the goal

> **History (2026-12-24):** the plan before the first start, which happened on 2026-12-20. The plan of today: [PATH_TO_THE_GOAL.md](PATH_TO_THE_GOAL.md). Current state: [ROADMAP.md](ROADMAP.md); the 6.12 system on the board: [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

State: 2026-12-17, lead. The goal: one flashable image that replaces the whole system of the i29 with Linux 6.x and keeps everything `main` does today, several Wi-Fi networks and hardware acceleration included.

**Where we are:** everything above the kernel is written and has run on virtual machines. What is left is on the board: the kernel, its Ethernet driver, its Wi-Fi driver. **The next useful result can only come from the router.** This page says in which order to ask it,
what to do with each answer, and what can still be prepared meanwhile.

## 1. The order, and why

| # | Step | Risk for the router | It decides |
|---|---|---|---|
| 1 | ~~Full backup, second copy~~ **Done 2026-12-20** (local + NAS `11/11` SHA-256 OK) | None | Everything after it |
| 2 | Serial console, both ways ([bench](BENCH_TESTS_2026-12-19.md)) | None | Without it there is neither a start from RAM nor a way back: nothing else of this page is possible |
| 3 | ~~`tenda_restore.py rehearse` on LAN1~~ **Done 2026-12-18** ([results](BENCH_RESULTS_2026-12-18.md#rehearsal-of-the-full-transfer-1916)) | None: nothing is written | Gate G2, and whether U-Boot's network is fast and reliable |
| 4 | **T15**: the current stack on today's system ([runbook](HARDWARE_SESSION_T15.md)) | Low: `/overlay` only, backup first | PR #2 goes to `main`, release v4.3.0 |
| 5 | **Linux 6.12 from RAM**, without Wi-Fi ([procedure](../guides/UART_RAM_BOOT.md)) | None | Does the kernel run? Do the sockets work? |
| 6 | Rescue system from RAM, SSH over the cable (part 6) | None | Can a failed installation be repaired? |
| 7 | 6.12 from RAM with the i29's Wi-Fi firmware | None | The largest unknown of the project |
| 8 | Watchdog, temperatures, an hour of use, then days from RAM | None | Is it stable? |
| 9 | [First installation](../guides/FIRST_FLASH_6.12.md) | Real, with a rehearsed way back | Only when every line of its table is true |
| 10 | Speed, number of clients, channel change, comparison with today's system | None | Feature parity (gate G4), then a release |

Steps 5 to 8 can be repeated as often as needed. Cutting the power always brings Tenda's system back (true until 2026-12-20: the i29 now starts 6.12 from its flash). **They are where time is best spent.**

## 2. What to do with each answer

| Answer | Next |
|---|---|
| 6.12 prints nothing | The [four lines to try](../guides/UART_RAM_BOOT.md#if-it-does-not-reach-a-shell-learn-the-most-from-each-try), in order, one log each. Then the lead works on the log, off the board |
| 6.12 stops on a driver | `initcall_debug` names it. Try without it: everything else can still be tested |
| A shell, but no Ethernet | `i29-report`. Continue with the Wi-Fi on the serial console: the two do not depend on each other |
| Ethernet works, the Wi-Fi firmware does not start | Expected at first. `i29-report`, then the comparison with what Tenda's driver does (T38). Count on several rounds |
| The Wi-Fi firmware starts, no access point | Close to the end: hostapd and the scripts are tested, the messages between driver and firmware remain |
| Our Wi-Fi driver does not start its firmware after a few rounds | [Plan B](WIFI_PLAN_B.md): MaxLinear's own driver and firmware, from RAM too |
| Wi-Fi works | Days from RAM with the family on it, then step 9 |

## 3. What can be prepared without the router

In the order of what it adds to our chances. Details in the [board](AGENT_TASKBOARD.md#3-open-tasks).

More, with who can do each and what it should add: [`FIRST_BOOT_ODDS_6.12.md`](FIRST_BOOT_ODDS_6.12.md).

| Task | Why it helps |
|---|---|
| ~~**T37**~~ **Done**: our device tree against Tenda's ([result](DTS_REVIEW.md)) | It found two faults that made the flash unreadable with 6.12. The rest agrees |
| **T38** 🔌 read-only: what Tenda's Wi-Fi driver and PCIe look like when they work | The reference to compare with, the day ours does not. Must be taken on Tenda's system, before any installation |
| ~~**T40**~~ **Done**: our port against the Linux 6.18 one that runs on another GRX350 ([result](PORT_COMPARISON_6.18.md)) | Three faults of Linux itself were in our kernel, one a crash under traffic. Fixed. All the addresses agree |
| ~~**T39**~~ **Done**: [plan B for the Wi-Fi](WIFI_PLAN_B.md). ~~**T41**~~ **Done**: the CI builds it, and both drivers run on a simulated chip ([results](WIFI_DRIVERS_VM_2026-12-18.md)); T43 puts that test in the CI | MaxLinear still publishes its driver, with our chip in it and based on Linux 6.6. A second chance on the same evening, not after a month |
| **T42** Take over the corrections made to our Wi-Fi driver on the AX50 | Tested by others on real hardware |
| Wi-Fi gaps known in advance: 32 clients per radio, channel change without disconnection | After the first start only: a driver that does not run needs no features |

## 4. What we learned about working on it

1. **Start the whole system, not its parts.** That is how the missing Wi-Fi scripts were found. The CI does it at each build now.
2. **Type the commands of a procedure before you publish it.** On 2026-12-17 alone, three written ways back were wrong: the failsafe key that Tenda has disabled, a missing device file, and a factory image in which nobody can log in. Each looked right on paper.
3. **Prepare the failure.** For each step on the board, know before what to record and what to try next. A session is short, and the maintainer's evening too.
4. **One change at a time on the board**, and the same commit for all the trials that count for the installation.
5. **Say what is proven and where**: read in the code, run in an emulator, run on a virtual machine, run on the i29. Only the last one counts for the table of the first installation.

Everything found by simulation is in [`SIMULATION_FINDINGS.md`](SIMULATION_FINDINGS.md).
