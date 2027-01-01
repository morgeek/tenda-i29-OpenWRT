# Tenda i29 V1.0 device tree for OpenWrt Linux 6.12 (xrx500 port)

File: `grx500_tenda_i29.dts`. Includes the port's `grx500.dtsi`; the SoC-level blocks
(DMA, GSWIP, datapath, UMT, reserved memory) are copied from the AX50 dts because they live
there, not in the dtsi. Source of truth for values: `docs/raw/2026-12-14/i29.dts` (stock 4.9 DT),
`dmesg_boot_full.txt`, `docs/reference/HARDWARE_MAP.md`.

Status: the board runs this device tree (first installed behind the boot guard on 2026-12-20 with Linux 6.12.112, Linux 6.12.122 since image 16; board `tenda,i29-guard`, see [`HW_FINDINGS_2026-12-20.md`](../../docs/reference/HW_FINDINGS_2026-12-20.md) §16-§22). It first built with `cpp` + `dtc` (Alpine, Linux 6.12 dt-bindings headers) into a DTB
with no errors (3 pre-existing `interrupt_map` warnings from `grx500.dtsi`); no bindings check.

## The folders

| Folder | What it holds | In the image |
|---|---|---|
| `port/` | `apply.sh` puts everything below into a checkout of the community port, `openwrt-update.sh` brings the kernel and the packages up to date | It makes it |
| `antibrick/` | The boot guard, the layout of the flash (`layout.h`), the rescue system and `i29-install` ([design](../../docs/guides/ANTIBRICK_DESIGN.md)) | Yes |
| `soc/` | Kernel patches for the processor, its clocks, its watchdog and its temperature | Yes |
| [`datapath/`](datapath/README.md), [`offload/`](offload/README.md) | The path of the packets, and the bridge made by the switches | Yes |
| [`wave600-gen6b/`](wave600-gen6b/README.md) | The Wi-Fi driver, and `mock/`, its simulated chip | Yes |
| `wifi-scripts/`, `usteer/`, [`uhttpd/`](uhttpd/README.md), [`uci/`](uci/README.md) | Our changes to these OpenWrt programs | Yes |
| `files/`, `pro/`, `mqttd/` | The scripts and services of the i29, `/pro/`, Home Assistant | Yes |
| `debug/`, `variants/` | Images for a test from RAM: a kernel that says more, one doubt of the device tree in each file | No, beside it in the artifact of the CI |
| [`iwlwav/`](iwlwav/README.md) | MaxLinear's own Wi-Fi driver on this kernel (plan B, no longer built by the CI), and `vm/`, the virtual machine in which the CI tests the driver of the image | No |
| `k6/` | A second kernel, 6.18, for a test from RAM ([page](../../docs/history/K6_SECOND_KERNEL.md)). No longer built by the CI | No |

## The patches of `soc/`

`port/apply.sh` copies them into the kernel of the port, and says there why each one goes in. They run on the i29 with the images that hold them; what is proven for each is in the page named.

| Patch | What |
|---|---|
| `988` | The vDSO no longer keeps the name of the build folder: two builds give [the same bytes](#the-same-bytes-twice) |
| `989` | A restart no longer waits for ever for a processor that is stuck ([limits](../../docs/guides/ANTIBRICK_DESIGN.md#limits)). Virtual machine |
| `990`, `grx500_wdt.c` | The watchdog of the SoC |
| `991` | The SPI controller, hence the flash |
| `992`, `993`, `994` | Three faults of Linux on MIPS with the memory layout of this chip (EVA), found and corrected by Grische on a GRX350 ([comparison](../../docs/history/PORT_COMPARISON_6.18.md)) |
| `995`, `grx500-cpufreq.c` | The clock of the processor: 800, 600, 150 MHz. The time comes from the GPTC |
| `996` | The clock of the console is never switched off |
| `997` | The PHY of the two sockets gets its own driver, with Tenda's setting of the negotiation. A trial for D12, which came from the PoE switch in the end |
| `998` | A restart at 125 °C on the processor, by the kernel alone. Virtual machine |
| `optional/997` | The packet path compiled for speed. **Not applied**, in spite of its number |

## Coverage

| node | source | confidence |
|---|---|---|
| model / compatible `tenda,i29` | task, AX50 pattern | high |
| memory 128 MiB @ 0x20000000 | stock cmdline `mem=128M@512M` | high (size); 224 MiB ruled out |
| chosen stdout serial0 115200 | stock cmdline ttyLTQ0 | high |
| leds green gpio1 3, red gpio1 4 (active low) | stock `gpioled` | high (pins), medium (colour/role naming) |
| reset key gpio1 2 active low, KEY_RESTART | stock `gpio-keys-polled` (0x198) | high |
| SSC SPI node (0x16800000, IRQ 14/15/16, CS1, 25 MHz) | stock `spi@800000`, Tenda's driver | high (addr, IRQ, CS, registers), medium (clocks, pinmux) |
| SPI NOR partitions | stock mtdparts cmdline | high |
| `firmware` partition with `denx,uimage` | proposal | low-medium |
| pcie0/pcie1 resets gpio1 11 / gpio1 29 and swap/shift | stock pcie nodes | high |
| gswip/datapath/dma/umt/reserved-memory | copied from AX50 | medium (same SoC, board-specific route tables unverified) |
| DSA ports: `lan0` = port 1/phy1, `lan1` = port 5/phy5 | HARDWARE_MAP.md | high: both at 1 Gb/s on the board |
| watchdog | `lantiq,grx500wdt`, driver [`soc/grx500_wdt.c`](soc/grx500_wdt.c): off in tests from RAM, on with the boot guard | ASUS Blue Cave GPL sources (same SoC) |
| SoC temperature | the port's `grx500_hwmon`, opened to the i29 | stock DT: `chiptop` + 0x100 |
| usb, thermal zone, SSO LED, swreset | not covered | n/a |

## Open points

1. **SPI controller: corrected 2026-12-17** ([`docs/history/DTS_REVIEW.md`](../../docs/history/DTS_REVIEW.md)). `lantiq,xrx100-spi` and the default `base-cs = 1`, chosen on paper on 2026-12-15, could not read the flash:
   wrong interrupt register, wrong chip select.
   - **Compatible:** `lantiq,grx500-spi`, added to the kernel's driver by [`soc/991-i29-grx500-spi.patch`](soc/991-i29-grx500-spi.patch), tested by [`soc/test_grx500_spi.py`](soc/test_grx500_spi.py) against a model.
   - **Clocks:** no `clocks` property is needed. `arch/mips/lantiq/grx500/sysctrl.c` registers a
     clkdev PMU gate for `16800000.spi` (con_id NULL, so it matches `"gate"`). `"freq"` comes from
     `clk_get_fpi()`, exported by `grx500/clk.c`.
   - **Chip select:** `base-cs = <0>`, so that `reg = <1>` drives output 1, as Tenda's kernel and U-Boot do.
   - **Pinmux:** left to U-Boot, which reads the kernel from this flash.
   - On hardware: the board boots from this flash with this node (2026-12-20), so the SPI read path works; the write path is used by `i29-install` and by `i29-flash` in the rescue system, both run on the board on 2026-12-20; `sysupgrade` through the guard installed six images from 2026-12-22 to 24 (HW_FINDINGS §27 to §40).
2. **GPIO numbering.** Stock gpiochip numbering: bank0 (0xc00000, 32 pins) base 480 (424–447 is the LED controller; corrected 2026-12-16 from the live `/sys/kernel/debug/gpio`), bank1 (0xc00100,
   30 pins) base 448. So gpio-450/451/452 = bank1 pins 2/3/4, gpio-459 = pin 11, gpio-477 = pin 29. In
   `grx500.dtsi` bank1 is `gpio1` (same as AX50 PCIe resets), so DT uses `&gpio1 N`; global numbers
   differ in 6.12 and must not be used. Verify the port's gpio driver pin order matches the stock one.
3. **Switch port map.** Only two sockets: port 1 (right switch, LAN0/PoE, now `lan0`) and port 5 (left switch, LAN1, now `lan1`); the first draft had the roles the other way round ([`UART_AND_PORTS_2026-12-16.md`](../../docs/history/UART_AND_PORTS_2026-12-16.md)).
   Ports 2-4 removed: both sockets work on the board without them (2026-12-20). A possible GPHY mux between L and R is not modelled; `phy-mode` for port 1 copied from
   AX50 (`rgmii`) matches the live stock DT, where all 7 `eth` nodes use `rgmii` ([`HW_FINDINGS_2026-12-20.md`](../../docs/reference/HW_FINDINGS_2026-12-20.md) §5); `lan1` uses `gmii` here. Also check PHY firmware naming (stock `ltq_fw_PHY11G_IP_xRx5xx_A21.bin`
   vs the dtsi `lantiq/phy11g_ip_BE.bin`).
4. **PCIe resets.** Pins taken from stock, polarity ACTIVE_LOW as stock `reset-gpios` flag 1. The AX50
   port uses the same pins so the driver semantic matches. The `wave600` driver takes the chip on its two RCs: both bands work on the board since 2026-12-20.
5. **Reserved memory.** CBM pools copied from AX50 (18 MiB + 8 MiB, dynamic placement). Stock boot log shows
   CBM at 0x25c00000 / 0x26e00000, inside 128 MiB, consistent. Wi-Fi/MPE reservations not modelled.
   Stock DT says 480 MiB, U-Boot says 224 MiB, kernel cmdline 128 MiB; the real size is 128 MiB (address wrap test, 2026-12-16; [`VERIFIED_FACTS.md`](../../VERIFIED_FACTS.md)).
6. **Flash layout.** Task text said rootfs to end of flash; the stock cmdline shows rootfs 12 MiB at
   0x300000 and a 1 MiB `res` at 0xF00000, so the draft keeps `res` read-only. U-Boot reads exactly 2 MiB
   at 0x100000, so the OpenWrt uImage (lzma) must be <= 2 MiB; with `denx,uimage` mtdsplit the rootfs then
   starts right after the uImage (erase-block aligned), not at 0x300000. If U-Boot or the update scripts
   need the fixed layout, replace the `firmware` node with:
   `partition@100000 { label = "kernel"; reg = <0x100000 0x200000>; }` and
   `partition@300000 { label = "rootfs"; reg = <0x300000 0xc00000>; }`.
   U-Boot accepts a plain OpenWrt uImage, without Tenda's wrapper: the board starts from one since 2026-12-20. The
   stock cmdline also passes `root=/dev/mtdblock6` which must be dropped/adapted.
7. Watchdog: see the table above. Stock (stock `grx500wdt`, 5 s, RCU reset status at 0x14, i.e. 0x16000014), thermal zone (passive 115 C,
   critical 125 C: the critical one is in `soc/998`, the passive one in `i29-thermal`), SSO LED controller, USB (none described in HARDWARE_MAP). (`ltq_swreset` confirmed unbound leftover DT node 2026-12-20 — nothing to port.)

## Boot command line (what U-Boot really passes)

The xrx500 port builds with `CONFIG_MIPS_CMDLINE_FROM_BOOTLOADER=y`. The i29 U-Boot `addmisc` sets:
`root=/dev/mtdblock6 rw rootfstype=squashfs do_overlay console=ttyLTQ0,115200 ethaddr=… panic=1
mtdparts=spi32766.1:512k(uboot),…,-(res) init=/etc/preinit … maxcpus=4 pci=pcie_bus_perf … mem=128M@512M`.
What each part does to a 6.12 kernel:

- `mtdparts=spi32766.1:…` is harmless. The stock driver's bus was 32766. Upstream
  `spi-lantiq-ssc` gets a dynamic bus number (0), so the mtd is `spi0.1`, the cmdline parser finds no
  match, and the DT partitions apply.
- `root=/dev/mtdblock6` **overrides** OpenWrt's automatic "rootfs" root device (`prepare_namespace`
  runs after mtd registration). With this DTS the probable order is: 0 uboot, 1 ubootconfigA,
  2 ubootconfigB, 3 calibration, 4 firmware, 5 kernel, 6 rootfs, 7 rootfs_data, 8 res. That
  makes mtd6 the rootfs by coincidence, but it is unproven. Check `/proc/mtd` on the first
  (initramfs) boot before any flash boot. The alternative is a test `bootcmd` that sets its own
  `bootargs` instead of `run addmisc`.
- Initramfs boots ignore `root=` and `init=` (`/init` in the initramfs wins).
- `mem=128M@512M` matches the DTS memory node (`0x20000000`, 128 MiB).
- The stock kernel *prepended* `earlycon=lantiq,0x16600000 nr_cpus=4 nocoherentio clk_ignore_unused`
  (built-in `CONFIG_CMDLINE`); the port does not. If the first RAM boot shows no console, try adding
  `earlycon=lantiq,0x16600000` to the test `bootargs`.

## Kernel size

[`config-i29-trim`](config-i29-trim) plus OpenWrt's `small_flash` feature and `-Os` bring the uImage under the limit of
2,097,152 B: 1,934,791 B for image 14 (2026-12-24). `small_flash` also changes two things outside the kernel: it cuts the SSH server down to RSA keys, and
builds the programs at a fixed address. `port/apply.sh` gives both back ([below](#programs-at-a-random-address)). Check any kernel against the real boot loader (about 5 minutes, no router):
`python3 tools/emu_uboot_kernel.py <kernel uImage>`. Then the kernel's own first steps, from U-Boot's jump to
`calibrate_delay` (about 45 s): `python3 tools/emu_kernel_start.py <RAM image> System.map`
([what it proves](../../docs/reference/KERNEL_START_EMULATION.md)).

### What was measured (2026-12-15)

| Change | uImage | Gain |
|---|---:|---:|
| i29 trim + `-Os` | 2,286,862 B (CI: 2,287,111) | |
| + `small_flash`, `/proc` not stripped | 2,079,397 B | 207 KB |
| + no `bpf()` system call | 1,878,554 B (CI: 1,878,624) | 201 KB |
| Other LZMA settings (`lc`, `fb`, `mc`) | -1.1 KB to +4.5 KB | none kept |

Largest built-in parts left at that point: `net/` 2.2 MB, `kernel/` 1.7 MB, `drivers/` 1.0 MB, `fs/` 0.8 MB (uncompressed).
For comparison, the factory kernel: 2,076,624 B, LZMA `lc1 lp2 pb2` with an 8 MiB dictionary, 7,054,367 B unpacked.

### Programs at a random address

G9, written on 2026-12-25 (T181). An attack on a program usually has to know where its code is. OpenWrt starts the programs that the network
reaches at a random address (PIE), but not when `small_flash` is chosen: up to image 14 they always start at `0x00400000`. And the kernel put
the libraries in one place out of 256 only, OpenWrt's default.

- `port/apply.sh` gives back OpenWrt's usual choice: SSH, web server, DNS, DHCP, `hostapd`, `procd`, `ubus`, `rpcd`. Our own `i29-mqttd` and
  `i29prod`, and `usteer`, which also listen to the network, ask for it in their Makefile.
- `config-i29-trim`: one place out of 32,768, the most that a 32-bit MIPS kernel takes (`CONFIG_ARCH_MMAP_RND_BITS=15`).

| Measured | Before | After |
|---|---:|---:|
| Places of the program, 60 starts of the SSH server | 1 | 60 |
| Places of its libraries, 60 starts | 56 | 60 |
| Root file system of the image | 4,183,172 B | 4,323,508 B (+140 KB, 3.4 %) |
| `wpad` (`hostapd`), file | 1,835,445 B | 2,206,636 B |
| Memory that the SSH server writes for itself | 272 kB | 332 kB |
| Processor time of one SSH login, both ends | 100 % | 101.4 % |
| Processor time of one page of 20 kB | 100 % | 100 % |

The kernel changes by one constant. BusyBox stays at a fixed address, as in OpenWrt: every script starts it.
**Proven** with the i29's own programs, built twice from the same sources: 240 starts on a simulated big-endian MIPS machine, and the whole
simulated system of the CI. **Not on the i29.** There, with the image that holds it, two commands that change nothing:

```sh
cat /proc/sys/vm/mmap_rnd_bits                                        # 15; image 14 and older: 8
for p in $(pidof dropbear uhttpd); do head -n 1 /proc/$p/maps; done   # none at 00400000
```

### A faster loop than the CI

The CI needs about two hours. Locally, after one build of the toolchain (about 30 minutes on 12 cores), a new kernel takes about 3 minutes:

1. Work in a Docker **volume**, not in a Windows folder: the build needs a case-sensitive file system.
2. `python3 tools/build_like_ci.py FOLDER --until "Configure lantiq"`, then, in `FOLDER/port`, `make tools/install toolchain/install target/linux/compile`.
3. After a change: `make target/linux/clean target/linux/compile`. Do not export `STAGING_DIR`, `ARCH` or `CROSS_COMPILE` around
   OpenWrt's own `make`: it stops without a message.
4. Measure: `objcopy -O binary` the `vmlinux`, append the DTB, `lzma e -lc1 -lp2 -pb2`, add 64 bytes. It matches the CI within 300 bytes.
   Compare only kernels built the same way: the same configuration built outside OpenWrt's `make` was 21 KB larger.

## Boot guard, rescue system and flash layout

[`antibrick/`](antibrick), explained in [`docs/guides/ANTIBRICK_DESIGN.md`](../../docs/guides/ANTIBRICK_DESIGN.md). It is a second device, `tenda_i29-guard`, with its own flash
layout; `tenda_i29` keeps the factory one. Only that second layout lifts the 2 MiB kernel limit.

## Building

The research CI builds two devices from one kernel: [`research-kernel-xrx500.yml`](../../.github/workflows/research-kernel-xrx500.yml) runs
[`port/apply.sh`](port/apply.sh), which copies both device trees, appends [`xrx500-tenda_i29.mk`](xrx500-tenda_i29.mk) and
[`antibrick/xrx500-tenda_i29-guard.mk`](antibrick/xrx500-tenda_i29-guard.mk) to the port's `image/xrx500.mk`, and adds the i29 to the
port's board files (network, MAC from `ethaddr`, Wi-Fi calibration), the packages `i29-bootstate` and `i29-pro`, a sysupgrade
`platform.sh`, and `files/` of this folder into every image.

The port follows OpenWrt 25.12.6. [`port/openwrt-update.sh`](port/openwrt-update.sh), called by `apply.sh`, brings the packages of the image that
OpenWrt has corrected since then to 25.12.7, the web server first (a hole that needs no password), and the kernel from 6.12.112 to 6.12.122 (T184).
Before the next kernel, read K7 in [`port/apply.sh`](port/apply.sh). The build stops on any other version.

### What the port has changed since our commit

Our base is `04bbf10` (2026-12-13), between its alpha 5 and its alpha 6. Read up to **alpha 10** (`abb4fdc`, 2026-12-31). The port has the same processor and Wi-Fi chip, with another firmware (`gen6`, ours is `gen6b`). A change is taken by itself: our patches do not apply on its present head ([why](../../docs/history/SIMILAR_PROJECTS.md#upstream-fixes-since-our-base), with its former commit numbers).

| Commit | What it does | Here |
|---|---|---|
| `28563bb`, `802c1d7`, `82dc8bf` | Several networks, reload and restart of the firmware | Ours: `0002`, `0009` |
| `c710671` | Statuses, locks, scan, beacons | Ours: `0031` to `0052`, read point by point |
| `8899e18` | Upload from the Wi-Fi to the cable | Taken: `0013`, `datapath/0006` |
| `9d25500` | Group frames | Ours: `0010`, with the bit of our chip |
| `90d9760` | Flow table read again when a network appears | Not needed: `flow_offloading` is off, the i29 is a bridge |
| `26851e8` | Bytes, retries and failures of each device, counted by the firmware | To compare with ours (`0022`, `0029`, `0030`, `0057`): what is missing goes with W9 |
| `f0c88c3` | The chip stops before its memory is given back | Taken: `0073`. Its change of the switch driver is not needed here |
| `25029e5` | VLANs of the switch | Taken: `datapath/0031`, without its change for those who have no VLAN |
| `ff1f0b9`, `e2669d7` | Client mode; the bridge behind a client is off there, its firmware refuses it | Ours: `0078`, for the firmware of the i29, after Intel's driver of its generation (W12) |
| `89fc2d5`, `abb4fdc` | Hardware table for routed traffic, PPPoE | F12: the i29 routes nothing |
| OpenWrt 25.12.7 | Security updates | Taken by `openwrt-update.sh`, above |

The numbers W and F are lines of [the plan](../../docs/PLAN.md).

### The same bytes twice

Two builds of one commit give the same images (T185). Anybody can build again the image that runs on an i29, and check that it holds nothing
else. On Linux or in a container, as an ordinary user, with 25 GB free:

```sh
python3 tools/build_like_ci.py /build/one        # the steps of the CI, read from its workflow; the commit of this checkout
python3 tools/compare_builds.py /build/one/port/bin/targets/lantiq/xrx500 /build/two/port/bin/targets/lantiq/xrx500
```

The second command names what differs, down to the file. An image completed by `tools/i29_wifi_fw.py` is another image: compare before that.

| What differed | Now |
|---|---|
| The kernel named the user and the computer that built it | `i29@i29` |
| Each build made a package key, and the image trusted it | Not in the image: only OpenWrt's own key is there |
| The library that the kernel gives to programs (vDSO) kept a trace of the build folder: a fault of Linux on MIPS | [`soc/988`](soc/988-mips-vdso-no-build-folder-in-build-id.patch) |
| Our packages, `mtd` and two of LuCI had the hour of the `git clone` | The date of the port's sources at most |
| `iperf3` kept the length of the compiler's folder name | `libatomic.la` is not installed with the compiler |
| 200 files kept the rights given by the `umask` of the computer: with `002`, `/etc` could be written by its group. The rescue system then refused every SSH key | `port/apply.sh` and `antibrick/rescue/build-root.sh` set them |
| The rescue system held the hour and the time zone of its build | The date of the port's sources, in UTC |

**Proven on 2026-12-25**, in containers of one computer. One build from nothing with `build_like_ci.py`; the other in another folder, by another user, with another
computer name and time zone, some of its packages built again after a correction. The four images, the 73 packages, the kernel, the guard, `i29-install` and the three files of the rescue
system have the same bytes, the last ones with a `umask` of `002` and of `027`. A build from nothing takes about 50 minutes with 8 processors.

**With the image of the CI** (T190): GitHub publishes the checksums of each green build without a login, and this reads them for the commit that was built here:

```sh
python3 tools/compare_builds.py --ci COMMIT /build/one/port/bin/targets/lantiq/xrx500
```

**Proven on 2026-12-25 with commit `118c360`:** the [build of GitHub](https://github.com/morgeek/tenda-i29-OpenWRT/actions/runs/51822329173) and one made from nothing in a container on a PC give the same bytes: the four images, `rescue.img` and
`rescue-ram.bin`.

**Not compared:** two computers with another compiler of their own; the guard and `i29-install` with those of the CI, which gives no checksum for them. The package index
(`packages.adb`) still differs, signed by each build with its own key: it is not in an image.

### The folder of a release

What other people need beside an image (T192): the programs in it with their licences and texts, and the whole source, in the same place. One command makes the folder from the artifact of the CI and from the
same commit built with `build_like_ci.py`. It publishes nothing: that is the maintainer's.

```sh
python3 tools/make_release.py ARTIFACT /build/one ~/i29-release-to-publish
```

- **The source is the one of the images:** the main image and the one for a start from RAM must have the same bytes in the build. The archive (about 740 MB) holds this repository, the port as it was built, its feeds, its settings and every archive that the build used: it does not depend on
  a repository that may disappear (A15). **Proven on 2026-12-25 with `118c360`:** built from the archive alone, without a network, in a container on a PC, the four images and the rescue system
  are the bytes of the CI, `guard.img` and `i29-install` those of the other build on that PC. OpenWrt takes versions and dates from git, so the archive keeps the one commit of the port and of each feed, without the content of a file.
- **It stops** at a package without licence, a source or a licence file that is not there, a change that is in no commit, and **a file of Tenda, Intel or MaxLinear in an image**, but for one: the microcode of the
  sockets, `phy11g_ip_BE.bin`, which must be in each image and is published by [the maintainer's decision](../../docs/PLAN.md#decisions-in-force). `LICENSES.md` says that it is not free. `--draft` goes on, and writes in the folder that it must not be published.
- **`--wifi FACTORY.bin`** (A60) adds one image, `i29-pro-COMMIT.bin`: the main image complete with the nine Wi-Fi files of the i29, taken from Tenda's official firmware, and their licence, `WIFI_LICENSE.txt`, from the same firmware. The ten files are known by their checksums. The result is
  read again: these nine files and nothing else have changed. The image without them stays beside it, since the source gives that one. It is for the updates (`/pro/`, `sysupgrade`): a reset to the factory settings then keeps the Wi-Fi. The first installation still goes through the guide.
  Tried on 2026-12-31 with Tenda's files and an image of the CI: nine files more, nothing else changed, the same bytes twice.
- **Somebody who receives the folder** follows [the guide](../../docs/guides/FIRST_FLASH_6.12.md).

- `tenda_i29`: factory layout, for tests from RAM only (initramfs). `192.168.1.1` on `lan1` (LAN1, port 5) only, for a PC on a
  direct cable; `lan0` (LAN0/PoE, port 1) is left out, so that it cannot clash with a box at `192.168.1.1` on the home network.
- `tenda_i29-guard`: the main image of the boot guard's layout, the one `i29-install` needs. Same sockets, address by DHCP. The CI
  installs it on a simulated factory flash and starts it with the real U-Boot (`antibrick/test_main_image.py`).

It produces sysupgrade and initramfs images, with their sizes as annotations. The
AX50-specific preinit scripts in the port are guarded by board name or act only on UBI (disabled in
the i29 trim). None of them writes the i29 flash. These images have no Wi-Fi firmware (since T127; the
port's is the AX50's, `apply.sh` takes it out): [`tools/i29_wifi_fw.py`](../../tools/i29_wifi_fw.py) takes the i29's nine files from the owner's factory image and puts them in a built image, or in
an archive for a start from RAM. No rebuild. Names and checksums: [`firmware-i29.sha256`](wave600-gen6b/firmware-i29.sha256).

RAM boot test over TFTP, with the serial console: [`docs/guides/UART_RAM_BOOT.md`](../../docs/guides/UART_RAM_BOOT.md). The CI types its commands into the real
U-Boot, in an emulator, with the image it has just built. In the `tenda_i29` device tree every flash partition is read-only.

## Pro stack on 6.12

Both images carry `/pro/`: package `i29-pro` ([`pro/`](pro)), made from `luci-app-i29-pro/` by [`pro/stage.sh`](pro/stage.sh), with Lua 5.1,
`nixio`, `jsonc`, `uhttpd` and `rpcd` of OpenWrt 25.12. [`pro612_stack_it.sh`](../../tests/integration/pro612_stack_it.sh) runs it on a real
OpenWrt 25.12 user space: page, login, the methods that read, 2FA, metrics token, and what sysupgrade keeps (the 2FA secret among others).
`i29prod` is compiled into the same package; [`i29prod612_it.sh`](../../tests/integration/i29prod612_it.sh) runs it there on the real ubus and compares its
answer with the plugin's. The settings of /pro/ are translated for 25.12 and checked by OpenWrt's own
programs ([`settings612_it.sh`](../../tests/integration/settings612_it.sh)). Band steering is `usteer`, with a fix
([`STEERING_6.12.md`](../../docs/reference/STEERING_6.12.md)). The LED meanings of the stock image are in it (`i29-health-guard.sh --led` every minute, `94-i29-health`); on the i29 the white and the blue one were seen (HWF §64).

[`files/`](files) holds what the image needs besides. With the back end (`rpcd/i29pro`, which now detects this system: [`FEATURE_PORT_INVENTORY.md`](../../docs/history/FEATURE_PORT_INVENTORY.md#port-of-the-22-methods-2026-12-16)):

| File | Role |
|---|---|
| `usr/libexec/i29-wifi-compat`, `etc/uci-defaults/90-…`, `etc/hotplug.d/ieee80211/20-…` | Names the Wi-Fi sections as on the stock i29: `radio0` = 2.4 GHz, `radio1` = 5 GHz, SSIDs `radio0_0`, `radio1_0`... Interface names stay OpenWrt's (`phy1-ap0`): netifd would take `wlan0.1` for a VLAN |
| `usr/share/nftables.d/…/30-i29-ratelimit.nft` | fw4 version of the stock `i29_ratelimit` chain: SSH and web only from `br-lan`, new connections rate-limited |
| `usr/sbin/i29-thermal`, `etc/init.d/i29-thermal` | Replaces `limitTemperature.sh`: at 110 °C on a `wave600` sensor, or 115 °C on the processor (`grx500`), every radio transmits on one antenna, as Tenda's script does, and on all of them again below 105 and 110 °C; the TX power is cut to 10 dBm only when the driver refuses that. At 115 °C the processor is also held at 150 MHz. At 120 °C twice in a row on either, the Wi-Fi is switched off, and comes back below 100 °C. At 125 °C on the processor the kernel itself restarts the i29, without this program ([`soc/998`](soc/998-i29-grx500-critical-temperature.patch)) |
| `usr/sbin/i29-wifi-schedule` | The Wi-Fi schedule of `/pro/`, also after a power cut |
| `usr/sbin/i29-wifi-reload` | The only way `/pro/`, its guard, the schedule and the button reload the Wi-Fi: one reload at a time, never while the radios are starting |
| `usr/libexec/platform/packet-steering.sh` | Run by OpenWrt's `packet_steering` service. It starts OpenWrt's own rules, which leave the wired traffic on CPU 0, then writes ours for the cables: `eth0` on CPU 1, `lan0` and `lan1` on CPUs 2-3. These masks, set by hand on the i29: 430-438 Mb/s from the NAS to LAN1, against 298-378 with the former ones, and faster in both directions without a lost frame (HW_FINDINGS §30.8, §30.9). From this file since image 13: 397-416 Mb/s (§33.3, §33.4). Checks in [`PACKET_STEERING_6.12.md`](../../docs/history/PACKET_STEERING_6.12.md). `uci set network.@globals[0].packet_steering=0` switches it off |
| `etc/init.d/i29-net-tune`, `etc/modules.conf`, `etc/uci-defaults/97-i29-net-defaults` | What the image switches on in the packet path and in the Wi-Fi driver, with the measure of each one. To change a value: `/etc/i29pro_net_tune.conf` |
| `etc/init.d/i29-cpufreq`, `usr/sbin/i29-cpu-schedule`, `etc/uci-defaults/97-i29-schedules` | The profile of the processor, and the Eco hours (23:00 to 07:00). The same script puts `i29-auto-channel` in cron |
| `usr/sbin/i29-auto-channel` | The automatic channel at night. Off, and `/pro/` hides its box until it has been tried (F4) |
| `usr/sbin/i29-mode` | Says whether the i29 is an access point, a router or a client (the client mode waits for the driver, W12). `services`: `dnsmasq`, `odhcpd`, the firewall and the size of the connection table follow the mode, and the devices ask for an address of the new network |
| `etc/rc.button/reset`, `usr/sbin/i29-factory-reset` | The button, and the factory reset that also erases what the old settings left in the flash |
| `etc/init.d/i29-cert`, `etc/init.d/i29-https`, `etc/uci-defaults/93-i29-https` | HTTPS for `/pro/`: a pair of certificate and key that is never cut in two, and a certificate that cannot shut the door |
| `usr/sbin/i29-net-watch` | Says where the frames are stuck when the network stops (D14). Only reads |
| `usr/sbin/i29-report` | All that is worth knowing about a start, addresses and names masked. Only reads |
| `etc/hotplug.d/iface/30-…`, `etc/hotplug.d/net/30-…`, `etc/hotplug.d/ntp/30-…` | The addresses that a computer always finds; the rules of `/pro/` put back on a new Wi-Fi interface; the Wi-Fi schedule once the time is known |
| `etc/uci-defaults/91-…`, `92-…`, `94-…`, `95-…`, `96-…`, `98-…` | At the first start and after an upgrade: access point without DHCP server, band steering, health guard and LEDs, a timeout that `rpcd` accepts, guests kept apart on both bands, the package servers |

**Network.** Set in [`port/apply.sh`](port/apply.sh): the guard image has both sockets in `br-lan` (`lan0` = LAN0/PoE, `lan1` = LAN1), address by DHCP, no `wan`;
the RAM test image has `lan1` only. The plugin reads the ports as `lan0` and `lan1`.

Tests: [`tests/integration/image612_files_it.sh`](../../tests/integration/image612_files_it.sh) (OpenWrt 24.10 `uci` and `ash`), and
the rate limit include through the real `nft -c` in [`rpcd_port612_it.sh`](../../tests/integration/rpcd_port612_it.sh).
