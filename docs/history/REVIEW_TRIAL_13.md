# Review of trial image 13 (T131)

> **Archived on 2026-12-25.** Nothing here is a task or a state.

**The i29 can stay on image 13. No defect found that asks to go back** (2026-12-23, 10:35, Paris).

> **Since then:** the network stopped that night at 23:55, after 11 h 24 with `short_path` 3 (D14, [analysis](../reference/NETWORK_STOP_2026-12-23.md)). The switches were off when this review was written, and it says below that they were not read.
> The i29 stays on image 13, at level 0.

- Reviewed: commit `5c81b79`, tag `trial-13-2026-12-23`, against `6cdeea5` (PR 96), the image before it.
- How: two readers who did not write the code (kernel and Wi-Fi; system scripts), then a real upgrade and a real return on the virtual i29.
- **Nothing here comes from the i29.** The virtual i29 has another kernel, no Wi-Fi chip and no Intel network path.

## First, on the i29

No setting changes. Do this early in the trial:

```sh
i29-state status                                    # "main system, 0 attempt(s) not confirmed"
ls /lib/firmware                                    # the i29's nine Wi-Fi files must be there
i29-thermal --once                                  # hottest temperature, then "normal"
logread | grep -E 'i29-https|i29-thermal|i29-health'
```

- **The temperature of the Wi-Fi chip is new** (`0025`). Its scale has never been checked on the i29. A false value of 110 °C or more would
  leave one transmit antenna per band: `i29-thermal --once` then says `capped`.
- **A 5 s press on the reset button erases more than before:** the settings, their copy outside `/overlay`, and the i29's Wi-Fi files if
  they are only in `/overlay`. The i29 would then have no Wi-Fi until they are copied again. To see where they are: `ls /rom/lib/firmware`.
  Files put in the image itself with `tools/i29_wifi_fw.py image` stay.

Go back to `6cdeea5` if: no clients on a band, a firmware crash that comes again, a kernel fault, or a start that the guard does not confirm.

## Going back to `6cdeea5`, tried on the virtual i29

```sh
tar -czf /tmp/keep.tgz $(sysupgrade -l) /lib/firmware/*     # the settings and the Wi-Fi files
tar -tzf /tmp/keep.tgz | grep lib/firmware                  # the nine files must be in the list
sysupgrade -f /tmp/keep.tgz /tmp/the-image-of-PR-96.bin
```

A plain `sysupgrade` keeps the settings but **not** the files of `/lib/firmware`: no Wi-Fi after it (seen: a file put there is gone).
From the image that has T140 on, a plain `sysupgrade` keeps them. The commands above still pass.

After the return:

- `/pro/` still opens over HTTPS. The password, the settings and RSA keys work.
- **An SSH key of type Ed25519 is refused** by the older image. Keep an RSA key or the password until image 13 is accepted.
- Band steering is switched off if it was on: the older image does that at each upgrade.

## Evidence, point by point

| Point | Result | Proof |
|---|---|---|
| Boot and guard | Start confirmed after two minutes, both ways. The guard and what confirms a start did not change since `6cdeea5` | Virtual i29, read |
| Upgrade from `6cdeea5` | Settings, password, SSH keys, certificate and Wi-Fi power kept | Virtual i29 |
| Return to `6cdeea5` | As above; 1.5 MB in `/lib/firmware` kept with the archive, checked by MD5 | Virtual i29 |
| HTTPS | HTTP leads to HTTPS, page and login work, on both images afterwards. No program of the image calls its own web server over HTTP | Virtual i29, read |
| Sign-out of `/pro/` | Closes its own session only | Read; `pro612_stack_it.sh` in the CI |
| Factory reset | Not on the way of a normal trial. A power cut halfway leaves a system that starts | Virtual i29 (T126), read |
| SSH | RSA key kept. Ed25519 key accepted, and refused after the return | Virtual i29 |
| Wi-Fi group keys (`0028`) | First start of a network: as before. Later starts jump the packet number by 2^32. No client known to refuse it, not tried with real ones | Read, simulated firmware |
| Temperature request (`0025`) | The same message as the statistics that `6cdeea5` already sends about once a second, with another content | Read |
| Network path (T101) | With every switch off, same order of work as before. No script turns one on. Default size of the buffer pool unchanged | Read |
| CI of `5c81b79` | 9 checks of 9 passed | CI |

**About the images of the round trip.** Both were built on a PC. "Image 13" was made from `1f3fb9b`: the only difference with `5c81b79`, outside
documents and tests, is the access rule of the sign-out. `6cdeea5` was built again and is not the CI's file, byte for byte.

## Small defects, none urgent

1. **Wi-Fi stop during a recovery** (`0018`, `0026`). After a firmware crash, commands to the Wi-Fi wait about 5 s, and again at each new
   attempt if the recovery fails. No deadlock found. During that time `hostapd` gets errors; its reaction is not known.
2. **Driver load that fails** (`wave600_pci.c`, labels `err_rf` and `err_dma`). A recovery already asked for is not cancelled, and could use
   freed memory. Only if the driver fails to load just after a firmware crash.
   **Corrected after image 13** (T136, patch `0030`), shown with the fake firmware.
3. **HTTPS check** (`i29-https`). If the web server does not answer for two to four minutes after a start, the certificate is replaced, a
   valid ACME one too. The old one stays beside it (`.bad`).
   **Corrected after image 13** (T136): the certificate is replaced only once a second web server has refused it.
4. One more small point was reported to the maintainer directly.
5. **`i29-thermal -h`** started a second guard. **Corrected after image 13** (T136): an unknown option is refused.

## Not checked

- The 17 packages updated to OpenWrt 25.12.7 were not read line by line. `hostapd` and `wifi-scripts` matter most. The Wi-Fi was restarted
  on the i29 on 2026-12-23: the clients came back on both bands (hardware log §33.3).
- The cache handling of the acceleration switches (T101), which are off. Read again before they were turned on, on 2026-12-23 (§34).
- No test of the CI upgraded from the installed image and went back. One does since T136: [`i29_upgrade_paths.py round612`](../../tests/vm/i29_upgrade_paths.py).
