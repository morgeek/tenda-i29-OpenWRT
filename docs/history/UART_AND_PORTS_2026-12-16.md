# UART session and Ethernet sockets, 2026-12-16

> **Archived on 2026-12-25.** Nothing here is a task or a state. The pinout of `J1` that counts: [`UART_RAM_BOOT.md`](../guides/UART_RAM_BOOT.md#1-what-you-need).

Evening session on the opened i29. The serial line was only listened to. Over SSH, nothing but status was read: no setting and no flash write.

**Result:** the pads of the serial port are mostly identified, but no boot log was captured. The session also showed that our documents had the two Ethernet sockets swapped, which changes the recovery procedure.

## 1. Serial port (`J1`)

> **Pinout superseded (2026-12-21).** The console works since 2026-12-20: GND is the pad next to the `J1` marking (as
> below), the **square pad at the other end is 3.3 V**, and between them TX then RX, counted from the square pad. The
> later documents number the pads from the square one (pad 1 = 3.3 V, pad 4 = GND): never mix the two numberings.
> [`HW_FINDINGS_2026-12-20.md`](../reference/HW_FINDINGS_2026-12-20.md#15-verified-uart-j1-pinout--b1-u-boot-register-diff).

Four bare pads in a row, next to the `J1` marking. Measured by the maintainer with a multimeter, router off:

| Pad | Role | How we know |
|---|---|---|
| 1, nearest to the `J1` marking | GND | 0 Ω |
| 2 | TX or RX | by elimination, **not told apart yet** |
| 3 | TX or RX | by elimination, **not told apart yet** |
| 4, at the other end | 3.3 V, **never connect it** | 0 Ω to the `3V3` test point |

Line settings: `ttyLTQ0`, 115200 8N1 (U-Boot environment and boot log). U-Boot waits 5 s and **ESC stops the boot**, so leave the adapter's TX wire off while only listening.

**Adapter:** a Raspberry Pi Pico 2 with the official `debugprobe` firmware. Pin 3 = GND, pin 6 (GP4) = TX, pin 7 (GP5) = RX. It is 3.3 V, like the i29.

**Self-test without the router:** touch the adapter's RX and GND wires together. `tools/uart_capture.py` must record a burst of mostly `00` bytes. This worked (593 bytes in 4 bursts).

**Four attempts with the i29 gave only contact noise:** bursts of random bytes, about 40 % of them `00`, and never a line of text. The wires were only pushed into the holes of the Pico and held on the pads. **Solved on 2026-12-20:** the console works with the pinout above. What was planned then:

1. Find TX first with a multimeter (DC volts, black on pad 1): it is the pad whose voltage moves during the first 20 s after power-on.
2. Solder the wires or a 4-pin header on `J1`, and solder the Pico side too.
3. Capture a cold boot: `python3 tools/uart_capture.py -o <directory outside the repo> -q 60 -m 3000`.

If neither pad moves at boot, the serial output may be disconnected on the board.

## 2. The two sockets were swapped in our documents

| Socket (Tenda's name) | Linux | Switch | Under U-Boot |
|---|---|---|---|
| **LAN0/PoE** | `eth1` | R, port 1 | dead |
| **LAN1** | `eth0_4` | L, port 5 / PHY 5 | **the only port brought up** |

- **Seen live:** the maintainer's i29 has always had a single cable, on LAN0/PoE (switch → PoE injector → LAN0). With that cable alone, `eth1` has the link and `eth0_4` has none.
- **By elimination:** `eth0_4` is therefore LAN1. The maintainer confirms this mapping, and that LAN0 and LAN1 are the names printed on the case. Nobody had seen a link on LAN1 on that day; seen at 1 Gb/s on 2026-12-18 ([`BENCH_RESULTS_2026-12-18.md`](BENCH_RESULTS_2026-12-18.md), part A).

**What it changes:** the recovery listener and the TFTP of U-Boot should answer on **LAN1**, not on the PoE socket. This makes the handshake test easier: LAN0 stays on the injector for power, and a plain cable goes from the PC to LAN1. No DC adapter and no injector data path are needed. U-Boot using only the L switch rested on static analysis and emulation; it answered on LAN1 on the board on 2026-12-18 (same page, part C).

The documents and the comments of the probe tools are corrected in the same change. Files under `docs/raw/` are kept as they were recorded.

**Done since, `research/kernel-6.12/`:** the 6.12 device tree names the sockets `lan0` (port 1, LAN0/PoE) and `lan1` (port 5, LAN1), and the installed image has both in `br-lan`, with no `wan` ([`ANTIBRICK_DESIGN.md`](../guides/ANTIBRICK_DESIGN.md)). The first draft had named them `wan` and `lan`, which would have refused SSH on the only cable of an i29 wired as usual.

## 3. The SYSTEM LED blinks after every boot

This is normal with the Pro stack and is not a fault:

- the device tree gives `green_led` (white on the i29) the `timer` trigger by default;
- `tools/harden_pro.sh` (branch `legacy`) disables Tenda's `led_ctl`, which would take the LED over;
- so it blinks until the LED schedule sets it solid at 07:00, or turns it off at 23:00.

Possible fix, not done: set `green_led` to `default-on` at the end of the boot when it is not night time.

## 4. Link loss on LAN0

After the board was handled, the i29 booted and its Wi-Fi worked, but it was absent from the wired network. `carrier_changes` was 0 on both sockets about 10 minutes after boot: no cable had ever been detected.

The link came back at about 21:49, after the cabling was handled again and **without a reboot**. So the system was not at fault: the cause is in the cable path or a connector. The exact cause is not known.

The link is now **100 Mb/s** instead of 1 Gb/s on 2026-12-14. The i29 offers 1000BASE-T, its link partner advertises 100BASE-TX at most. No receive errors.

**Explained on 2026-12-18:** the cable from the injector to the i29 was faulty. Replaced, the link is back at 1 Gb/s ([part A](BENCH_RESULTS_2026-12-18.md#part-a-cables-and-lan1)).

**Useful when the cable is down:** the i29 stays reachable over its own Wi-Fi without any IP setting, through its IPv6 link-local address: `ssh root@fe80::<from the br-lan MAC>%en0`.
**No longer true since 2026-12-17** (T31: SSH listens on IPv4 only). Join the i29's Wi-Fi, give the computer a fixed address such as `192.168.1.250/24`, then use `ssh root@192.168.1.7`.

The clock read 1999 until the link returned, then set itself by NTP.
