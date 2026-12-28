# Boot guard checks, 2026-12-16

Outputs of read-only commands on the live Tenda i29 V1.0 (stock kernel 4.9.206). Interpretation:
[`docs/history/ANTIBRICK_READONLY_2026-12-16.md`](../../../docs/history/ANTIBRICK_READONLY_2026-12-16.md).

- `registers.txt`: every register read, one 32-bit word each, with `mem -d` (never `-w`).
- `button-leds.txt`: debugfs GPIO state, LED sysfs, pin state (excerpt). `flash.txt`, `watchdog.txt`: as named.
- `overlay-sizes.txt`: file names and sizes only. No file of the router's configuration was opened.
