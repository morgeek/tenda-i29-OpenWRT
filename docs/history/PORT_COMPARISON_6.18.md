# Our port, compared with two others on the same chip

> **History (2026-12-21):** Comparison of our 6.12 port with two others, 2026-12-17, before any boot; 6.12 has since run on the board. Current state: [STATUS.md](../STATUS.md); the 6.12 system on the board: [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md).

Task T40, 2026-12-17, by the lead. The question: what did others have to repair on a real GRX350, and do we have the same fault?

| | Compared | How |
|---|---|---|
| **Ours** | The AX50 port at `04bbf10`, Linux 6.12.112, with our patches | Sources, and the kernel compiled from them |
| **FRITZ!Box** | [`grische/linux`, `intel-mips-xrx500-v6.18`](https://github.com/grische/linux/tree/intel-mips-xrx500-v6.18). Written apart from ours. Its author reports it at work on a FRITZ!Box 7560 (GRX350) | Commit messages, platform code, the device trees |
| **NexeliaWRT** | [`experimental/ax50-linux-7.3`](https://github.com/nexelia/NexeliaWRT/tree/experimental/ax50-linux-7.3), which continues the port we use | Difference of the shared drivers |
| **The i29 itself** | Its first boot stage (`mtd1`), disassembled | To know in what state it leaves the processors |

**Result: three faults of Linux itself were in our kernel, all three fixed.** The addresses, interrupts and resets of our device tree agree with a third, independent source. The i29 parks its other processors exactly as our kernel expects. Nothing here had run on the i29 on 2026-12-17 (6.12 has run on it since 2026-12-20).

## 1. Faults we had, now fixed

They come from the memory layout of this chip (EVA: the kernel and the programs use different instructions to reach memory). The corrections are those of the FRITZ!Box port, under its author's name, in [`soc/`](../../research/kernel-6.12/soc).

| Fault | What would have happened on the i29 | Patch |
|---|---|---|
| **The kernel cannot read its own code to repair an unaligned access** that falls just after a branch | The kernel stops. Network and Wi-Fi drivers do such accesses, so it would look like a random crash under traffic. **Captured by its author on a GRX350** | [`992`](../../research/kernel-6.12/soc/992-mips-branch-read-kernel-instruction-under-eva.patch) |
| Reading 8 bytes or more of kernel memory "safely" uses the instructions meant for programs | Crash while reading memory for a diagnosis, such as `/dev/mem` | [`993`](../../research/kernel-6.12/soc/993-mips-asm-eva-kernel-doubleword-access.patch) |
| Some accesses to a program's memory are watched at the wrong instruction | A program that fails with a bad stack stops the whole router instead of being killed. **Seen in our own compiled kernel: 16 places**, in the delivery of signals | [`994`](../../research/kernel-6.12/soc/994-mips-uaccess-eva-offset.patch) |

[`check_extable.py`](../../research/kernel-6.12/soc/check_extable.py) counts those places in a compiled kernel. The CI runs it.

## 2. Checked, nothing to change

| Point | Finding |
|---|---|
| PCIe: addresses, windows, interrupts (136 and 9), byte order, resets 12 and 13 | Same in the three ports, and the interrupt seen on the i29 (143 = 136 + 7) agrees |
| Ethernet: switches, queues, the four DMA engines, PHY resets 29, 28, 26, 25 | Same |
| Memory reserved at the bottom of the RAM | Right for the i29. Its waiting loop is loaded at `0xa0001000`, its stacks are at `0xa0009000` to `0xa000f000`, its mailbox at `0xa0000000`: all inside the two reserved areas |
| Waking the other processors | The i29's first stage uses the same mailbox (176 bytes each), the same "I am waiting" value (8), the same bells (20, 21, 85) as our kernel. Four processors should start |
| Watchdog | Its author measured the same register meaning on the chip. There is one watchdog per processor, and his board restarted at every boot while one was started and another fed. Our driver always uses the first processor's |
| Uncached memory | Same correction in both ports. Its 256 MiB limit does not concern a board with 128 MiB |
| Clocks | His port must not switch off unused clocks. Ours never does: it has no such mechanism |
| Reset status bits | They differ from the request bits. Our reset driver confuses them in one function that nothing calls |
| Timer interrupt lost on recent kernels | Added to Linux after our version. **To remember if 6.12 is updated beyond 6.12.112**: the kernel would stop before `Calibrating delay loop`. His fix: `e7ea0d988` |
| PCIe interrupt workaround in `056-mips-gic-…` | Compares the wrong numbers (144 to 147). Dead code: the PCIe driver does the work |

## 3. What NexeliaWRT changed in the drivers we share

Most of it adapts the code to newer kernels. Two real corrections:

| Correction | For the i29 |
|---|---|
| Broadcasts sent by the router reached one LAN port only | Not concerned: it happens between ports of the same switch, and the i29 has one port on each |
| **Hardware flow offload with a Wi-Fi interface reads the wrong structure** in the kernel | Off in our images. **Never turn on `flow_offloading_hw` before this is taken over** (T42) |

Its changes to the Wi-Fi driver itself are the rest of T42.

## 4. Consequence for the plan

- Two ports by different people agree with ours on every number. The estimate for a first start goes up a little, from about 60 % to about 65 %. Judgement, not measurement.
- The images to try are those of the commit that adds this page, or later.
- If our kernel does not start at all, the FRITZ!Box port is a second one to try from RAM, with our device tree translated to its names. Not prepared.
