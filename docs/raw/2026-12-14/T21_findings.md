# T21 — Tenda i29 U-Boot: recovery path without UART (read-only analysis)

> **Never type the `update_*` and `reset_uboot_config` scripts listed below** (added 2026-12-24). They are printed as they were read. `update_uboot` erases U-Boot: there is no way back without a SPI clip.
> On an i29 that runs 6.12, `update_kernel`, `update_rootfs` and `update_fullimage` erase the boot guard, the rescue system and the settings.
> The only procedure that uses two of them on purpose: [way back to Tenda's system](../../guides/UART_RAM_BOOT.md#7-way-back-to-tendas-system-if-its-kernel-or-root-file-system-were-ever-overwritten).

Date: 2026-12-14. Read-only work: the router's flash was never written. The only device accesses were `cat /dev/mtd1..3` to /tmp, then `rm` of the copies.
Image base / link address: **0xa0400000** (uImage ih_load). Addresses below are virtual addresses; file offset in `uboot_main.bin` = address − 0xa0400000.

## 0. Inputs

| file | size | sha256 |
|---|---|---|
| mtd1 (uboot) | 0x80000 | b73429de9a51c2d5dbfea75162a032ce4cccea0a2a8d67b6968c9ea463d32117 |
| mtd2 (ubootconfigA) | 0x20000 | d5c3617f5ea9844555579d465b6253f318baf250e764435d639f84a9d90bfb0c |
| mtd3 (ubootconfigB) | 0x20000 | 21523f5a6f296e61c8c6bdfa16540f3c82d98d0799f75fa69a42fda03eb0c258 |
| uboot_main.bin (LZMA-decompressed main U-Boot) | 0x43e10 | fa781d9f63621b42718c22784be87b85d1238df58ffd4d53bacee05d1209d632 |

The hashes are identical on the router, on the Mac and in the backup `~/Downloads/i29/mtd_backups_20261212/`.
`/proc/mtd`: mtd1 uboot 0x80000, mtd2/3 ubootconfigA/B 0x20000, mtd4 calibration 0x40000, mtd5 kernel 0x200000, mtd6 rootfs 0xc00000, mtd7 rootfs_data 0x300000, mtd8 res 0x100000.
Flash map: uboot 0x000000, envA 0x080000, envB 0x0a0000, calibration 0x0c0000, kernel 0x100000, rootfs 0x300000–0xf00000, res 0xf00000.
`/proc/cmdline`: `... active_bank= update_chk= ... ethwan= ubootver= mem=128M@512M`. These variables are empty. `fw_printenv` is absent on the router.
CPU: GRX500 rev 1.2, EASY350 ANYWAN (GRX350), MIPS interAptiv (multi) V2.0.

## 1. mtd1 layout

| offset | content |
|---|---|
| 0x000000 | 1st stage "U-Boot 2010.06-dirty-LANTIQ-v-2.3.149 (Apr 15 2020 - 18:42:33)" |
| 0x006000 | uImage "u-boot image": size 0x1ab80, load/ep 0xa0400000, MIPS, type firmware(5), comp LZMA. It decompresses to 0x43e10 bytes: **U-Boot 2016.07-INTEL-v-3.1.177 (Feb 01 2021 - 10:23:56 +0000)** |
| 0x026000 | uImage "GPHY Firmware": size 0x71c8, LZMA |
| 0x02e000–0x80000 | 0xff |

The main image is PIC (`$gp`/GOT, `.rel.dyn` at file 0x3cb74). It keeps a `.dynsym` table (file 0x3e2b4, 593 entries) with `.dynstr` (file 0x407c4), so 592 functions and variables have their real names. I used that table to name everything below.

## 2. Environments (mtd2 = A, mtd3 = B)

Format: redundant env. CRC32 is big-endian at 0x0 and covers bytes 0x5..0x2000 (env size 0x2000 = `f_ubootconfig_size`). The flag byte is at 0x4.
- A: CRC 0xc5f494e6 **valid**, flag **0x12**. 4505 bytes used.
- B: CRC 0xd1c8b12a **valid**, flag **0x03**. 4340 bytes used.
- The highest flag wins, so **A is the current copy**. B is an older one: it still has the default ethaddr 00:90:4C:xx and ucloud_sn, and lacks the Tenda factory variables (RFTestFlag, pin_code, serialnumber, RestoreFlag...).
- MAC addresses are truncated below. The factory test dates and the values marked `<redacted>` are masked too.

```
===== mtd2.bin 131072
CRC OK layout=redundant(flag) envsize=0x2000 stored=0xc5f494e6 endian=BE flag=0x12
first 8 bytes: c5f494e612616464
   addip=setenv bootargs ${bootargs} ip=${ipaddr}:${serverip}:${gatewayip}:${netmask}:${hostname}:${netdev}:on
   addmisc=setenv bootargs root=${rootfsmtd} rw rootfstype=squashfs do_overlay console=${console},${baudrate} ethaddr=${ethaddr} panic=1 ${mtdparts} init=/etc/preinit active_bank=${active_bank} update_chk=${update_chk} maxcpus=4 pci=pcie_bus_perf ethwan=${ethwan} ubootver=${ver} mem=128M@512M 
   baudrate=115200
   bootcmd=run flash_flash
   bootcore=openwrt-intel_mips-xrx500_4kec-easy350550_bootcore-initramfs-kernel.bin
   bootdelay=5
   bootfile=uImage
   console=ttyLTQ0
   data_block0=uboot
   data_block1=rootfs
   data_block2=kernel
   data_block3=sysconfig
   data_block4=ubootconfig
   data_block5=dectconfig
   ethact=GRX500-Switch
   f_ddrconfig_addr=0x0000FFE8
   f_ddrconfig_end=0x0000ffff
   f_ddrconfig_size=24
   f_dectconfig_addr=0x007FF000
   f_dectconfig_size=0x400
   f_gphy_firmware_addr=IFX_CFG_FLASH_GPHY_FIRMWARE_IMAGE_START_ADDR
   f_gphy_firmware_end=IFX_CFG_FLASH_GPHY_FIRMWARE_IMAGE_END_ADDR
   f_gphy_firmware_size=IFX_CFG_FLASH_GPHY_FIRMWARE_IMAGE_SIZE
   f_kernel_addr=0x007EDFFF
   f_kernel_end=IFX_CFG_FLASH_KERNEL_IMAGE_END_ADDR
   f_kernel_size=0
   f_rootfs_addr=0x00020000
   f_rootfs_end=IFX_CFG_FLASH_ROOTFS_IMAGE_END_ADDR
   f_rootfs_size=0
   f_sysconfig_addr=0x007EE000
   f_sysconfig_size=0x10000
   f_uboot_addr=0x00000000
   f_uboot_size=0
   f_ubootconfig_addr=0x80000
   f_ubootconfig_end=0x007FEFFF
   f_ubootconfig_size=0x2000
   f_wlanconfig_addr= IFX_CFG_FLASH_WLAN_CFG_START_ADDR
   f_wlanconfig_size=IFX_CFG_FLASH_WLAN_CFG_SIZE
   firmware=firmware.img
   flash_end=0x007FFFFF
   flash_flash=sf probe 1 25000000; sf read ${loadaddr} 100000 200000;run addmisc;bootm ${loadaddr}
   flash_nfs=run nfsargs addip addmisc;bootm ${kernel_addr}
   flashargs=setenv bootargs ubi.mtd=system_sw ubi.block=0,${rootfsname} root=254:0 ro rootfstype=squashfs
   fullimage=fullimage.img
   gatewayip=192.162.1.1
   ipaddr=192.168.1.1
   load=tftp ${loadaddr} ${u-boot}
   loadaddr=0x80800000
   mem=224M
   mtdparts=mtdparts=spi32766.1:512k(uboot),128k(ubootconfigA),128k(ubootconfigB),256k(calibration),2m(kernel),12m(rootfs),-(res)
   net_flash=run run_bootcore;tftp ${loadaddr} ${tftppath}${bootfile}; run flashargs addip addmisc; bootm
   net_nfs=run run_bootcore;tftp ${loadaddr} ${tftppath}${bootfile};run nfsargs addip addmisc;bootm
   net_ram=run run_bootcore;tftp ${loadaddr} ${tftppath}${bootfile}; run ramargs addip addmisc; bootm
   netdev=eth0
   netmask=255.255.255.0
   nfsargs= setenv bootargs ubi.mtd=system_sw root=/dev/nfs rw nfsroot=${serverip}:${rootpath}
   part0_begin=0x00000000
   part1_begin=0x00020000
   phym=224M
   preboot=echo;echo Type "run flash_nfs" to mount root filesystem over NFS;echo
   ramargs=setenv bootargs root=/dev/ram rw
   reset_ddr_config=nand write.partial 80400000 ${f_ddrconfig_addr} ${f_ddrconfig_size}
   reset_sysconfig=run ubi_init;ubi remove sysconfig;ubi remove sysconfigA;ubi remove sysconfigB
   reset_uboot_config=sf probe 1; sf erase ${f_ubootconfig_addr} ${f_ubootconfig_size}
   rootfs=rootfs.img
   rootfsmtd=/dev/mtdblock6
   rootpath=/mnt/full_fs
   run_bootcore=sf probe 1; sf read 0xA0400000 ${tftppath}${bootcore}; secboot load_os 0x8E000000 0xA0400000 0x200000
   serverip=192.168.1.66
   stderr=serial
   stdin=serial
   stdout=serial
   total_db=6
   total_part=2
   totalimage=totalimage.img
   u-boot=u-boot.ltq
   update=protect off 1:0-2;era 1:0-2;cp.b ${loadaddr} B0000000 ${filesize}
   update_bootcore=tftpboot ${loadaddr} ${tftppath}${bootcore}; sf probe 1; sf erase A00000 40000; sf wrtie ${loadaddr} A00000 40000
   update_bootloader=run update_uboot;run update_gphyfirmware;
   update_fullimage=if tftp ${loadaddr} ${tftppath}fullimage.img;then sf probe 1; sf erase 100000 E00000; sf write 80800000 100000 ${filesize};else echo fullimage.img not Found !!;fi;reset
   update_kernel=if tftp ${loadaddr} ${tftppath}uImage;then sf probe 1; sf erase 100000 200000; sf write 80800000 100000 ${filesize};else echo Image not Found !!;fi
   update_rootfs=if tftp ${loadaddr} ${tftppath}rootfs;then sf probe 1; sf erase 300000 C00000; sf write 80800000 300000 ${filesize};else echo Image not Found !!;fi
   update_totalimage=run ubi_init;if tftpboot ${loadaddr} ${tftppath}${totalimage};then upgrade ${loadaddr} ${filesize}; else echo Image not Found !!;fi
   update_uboot=if tftp ${loadaddr} ${tftppath}${u-boot};then sf probe 1; sf erase 0 0x80000;sf write ${loadaddr} 0 ${filesize};else echo Image not Found !!;fi;reset
   wl0_ssid=<redacted>
   RFTestFlag=<redacted>
   ThroughputTestFlag=<redacted>
   ethaddr=58:D9:D5:xx:xx:xx
   pin_code=<redacted>
   serialnumber=<redacted>
   FinishTestFlag=<redacted>
   RestoreFlag=1
bytes used: 4505 rest nonFF/non0: 0
===== mtd3.bin 131072
CRC OK layout=redundant(flag) envsize=0x2000 stored=0xd1c8b12a endian=BE flag=0x03
first 8 bytes: d1c8b12a03616464
   addip=setenv bootargs ${bootargs} ip=${ipaddr}:${serverip}:${gatewayip}:${netmask}:${hostname}:${netdev}:on
   addmisc=setenv bootargs root=${rootfsmtd} rw rootfstype=squashfs do_overlay console=${console},${baudrate} ethaddr=${ethaddr} panic=1 ${mtdparts} init=/etc/preinit active_bank=${active_bank} update_chk=${update_chk} maxcpus=4 pci=pcie_bus_perf ethwan=${ethwan} ubootver=${ver} mem=128M@512M 
   baudrate=115200
   bootcmd=run flash_flash
   bootcore=openwrt-intel_mips-xrx500_4kec-easy350550_bootcore-initramfs-kernel.bin
   bootdelay=5
   bootfile=uImage
   console=ttyLTQ0
   data_block0=uboot
   data_block1=rootfs
   data_block2=kernel
   data_block3=sysconfig
   data_block4=ubootconfig
   data_block5=dectconfig
   ethact=GRX500-Switch
   ethaddr=00:90:4C:xx:xx:xx
   f_ddrconfig_addr=0x0000FFE8
   f_ddrconfig_end=0x0000ffff
   f_ddrconfig_size=24
   f_dectconfig_addr=0x007FF000
   f_dectconfig_size=0x400
   f_gphy_firmware_addr=IFX_CFG_FLASH_GPHY_FIRMWARE_IMAGE_START_ADDR
   f_gphy_firmware_end=IFX_CFG_FLASH_GPHY_FIRMWARE_IMAGE_END_ADDR
   f_gphy_firmware_size=IFX_CFG_FLASH_GPHY_FIRMWARE_IMAGE_SIZE
   f_kernel_addr=0x007EDFFF
   f_kernel_end=IFX_CFG_FLASH_KERNEL_IMAGE_END_ADDR
   f_kernel_size=0
   f_rootfs_addr=0x00020000
   f_rootfs_end=IFX_CFG_FLASH_ROOTFS_IMAGE_END_ADDR
   f_rootfs_size=0
   f_sysconfig_addr=0x007EE000
   f_sysconfig_size=0x10000
   f_uboot_addr=0x00000000
   f_uboot_size=0
   f_ubootconfig_addr=0x80000
   f_ubootconfig_end=0x007FEFFF
   f_ubootconfig_size=0x2000
   f_wlanconfig_addr= IFX_CFG_FLASH_WLAN_CFG_START_ADDR
   f_wlanconfig_size=IFX_CFG_FLASH_WLAN_CFG_SIZE
   firmware=firmware.img
   flash_end=0x007FFFFF
   flash_flash=sf probe 1 25000000; sf read ${loadaddr} 100000 200000;run addmisc;bootm ${loadaddr}
   flash_nfs=run nfsargs addip addmisc;bootm ${kernel_addr}
   flashargs=setenv bootargs ubi.mtd=system_sw ubi.block=0,${rootfsname} root=254:0 ro rootfstype=squashfs
   fullimage=fullimage.img
   gatewayip=192.162.1.1
   ipaddr=192.168.1.1
   load=tftp ${loadaddr} ${u-boot}
   loadaddr=0x80800000
   mem=224M
   mtdparts=mtdparts=spi32766.1:512k(uboot),128k(ubootconfigA),128k(ubootconfigB),256k(calibration),2m(kernel),12m(rootfs),-(res)
   net_flash=run run_bootcore;tftp ${loadaddr} ${tftppath}${bootfile}; run flashargs addip addmisc; bootm
   net_nfs=run run_bootcore;tftp ${loadaddr} ${tftppath}${bootfile};run nfsargs addip addmisc;bootm
   net_ram=run run_bootcore;tftp ${loadaddr} ${tftppath}${bootfile}; run ramargs addip addmisc; bootm
   netdev=eth0
   netmask=255.255.255.0
   nfsargs= setenv bootargs ubi.mtd=system_sw root=/dev/nfs rw nfsroot=${serverip}:${rootpath}
   part0_begin=0x00000000
   part1_begin=0x00020000
   phym=224M
   preboot=echo;echo Type "run flash_nfs" to mount root filesystem over NFS;echo
   ramargs=setenv bootargs root=/dev/ram rw
   reset_ddr_config=nand write.partial 80400000 ${f_ddrconfig_addr} ${f_ddrconfig_size}
   reset_sysconfig=run ubi_init;ubi remove sysconfig;ubi remove sysconfigA;ubi remove sysconfigB
   reset_uboot_config=sf probe 1; sf erase ${f_ubootconfig_addr} ${f_ubootconfig_size}
   rootfs=rootfs.img
   rootfsmtd=/dev/mtdblock6
   rootpath=/mnt/full_fs
   run_bootcore=sf probe 1; sf read 0xA0400000 ${tftppath}${bootcore}; secboot load_os 0x8E000000 0xA0400000 0x200000
   serverip=192.168.1.66
   stderr=serial
   stdin=serial
   stdout=serial
   total_db=6
   total_part=2
   totalimage=totalimage.img
   u-boot=u-boot.ltq
   update=protect off 1:0-2;era 1:0-2;cp.b ${loadaddr} B0000000 ${filesize}
   update_bootcore=tftpboot ${loadaddr} ${tftppath}${bootcore}; sf probe 1; sf erase A00000 40000; sf wrtie ${loadaddr} A00000 40000
   update_bootloader=run update_uboot;run update_gphyfirmware;
   update_fullimage=if tftp ${loadaddr} ${tftppath}fullimage.img;then sf probe 1; sf erase 100000 E00000; sf write 80800000 100000 ${filesize};else echo fullimage.img not Found !!;fi;reset
   update_kernel=if tftp ${loadaddr} ${tftppath}uImage;then sf probe 1; sf erase 100000 200000; sf write 80800000 100000 ${filesize};else echo Image not Found !!;fi
   update_rootfs=if tftp ${loadaddr} ${tftppath}rootfs;then sf probe 1; sf erase 300000 C00000; sf write 80800000 300000 ${filesize};else echo Image not Found !!;fi
   update_totalimage=run ubi_init;if tftpboot ${loadaddr} ${tftppath}${totalimage};then upgrade ${loadaddr} ${filesize}; else echo Image not Found !!;fi
   update_uboot=if tftp ${loadaddr} ${tftppath}${u-boot};then sf probe 1; sf erase 0 0x80000;sf write ${loadaddr} 0 ${filesize};else echo Image not Found !!;fi;reset
   ucloud_sn=<redacted>
bytes used: 4340 rest nonFF/non0: 0
```

## 3. Strings (offset in uboot_main.bin, add 0xa0400000 for the address)

```
31eb4 Hit ESC to stop autoboot: %2d 
3218c wait_os
32194 bootdelay
321a0 bootcmd
32cf8 bootcmd=run flash_flash
32d10 bootdelay=5
32e51 tftppath=
32f8f addmisc=setenv bootargs root=${rootfsmtd} rw rootfstype=squashfs do_overlay console=${console},${baudrate} ethaddr=${ethaddr} panic=1 ${mtdparts} init=/etc/preinit active_bank=${active_bank} update_chk=${update_chk} maxcpus=4 pci=pcie_bus_perf ethwan=${ethwan} ubootver=${ver} mem=128M@512M 
330ec net_nfs=run run_bootcore;tftp ${loadaddr} ${tftppath}${bootfile};run nfsargs addip addmisc;bootm
3314d net_flash=run run_bootcore;tftp ${loadaddr} ${tftppath}${bootfile}; run flashargs addip addmisc; bootm
331b4 net_ram=run run_bootcore;tftp ${loadaddr} ${tftppath}${bootfile}; run ramargs addip addmisc; bootm
33283 load=tftp ${loadaddr} ${u-boot}
333b5 update_uboot=if tftp ${loadaddr} ${tftppath}${u-boot};then sf probe 1; sf erase 0 0x80000;sf write ${loadaddr} 0 ${filesize};else echo Image not Found !!;fi;reset
33458 update_kernel=if tftp ${loadaddr} ${tftppath}uImage;then sf probe 1; sf erase 100000 200000; sf write 80800000 100000 ${filesize};else echo Image not Found !!;fi
334fa update_bootloader=run update_uboot;run update_gphyfirmware;
33536 update_rootfs=if tftp ${loadaddr} ${tftppath}rootfs;then sf probe 1; sf erase 300000 C00000; sf write 80800000 300000 ${filesize};else echo Image not Found !!;fi
335d8 update_fullimage=if tftp ${loadaddr} ${tftppath}fullimage.img;then sf probe 1; sf erase 100000 E00000; sf write 80800000 100000 ${filesize};else echo fullimage.img not Found !!;fi;reset
33692 update_totalimage=run ubi_init;if tftpboot ${loadaddr} ${tftppath}${totalimage};then upgrade ${loadaddr} ${filesize}; else echo Image not Found !!;fi
33728 update_bootcore=tftpboot ${loadaddr} ${tftppath}${bootcore}; sf probe 1; sf erase A00000 40000; sf wrtie ${loadaddr} A00000 40000
337aa run_bootcore=sf probe 1; sf read 0xA0400000 ${tftppath}${bootcore}; secboot load_os 0x8E000000 0xA0400000 0x200000
344f0 upgrade flashing: 0x%x--0x%x   0x%x
35040 Can not upgrade the image %s
354f5 Warning: %s MAC addresses don't match:
355a9 Warning: %s failed to set MAC address
35828 GRX500-Switch
36b50 Wait for upgrade... use %s
37ac0 !Tenda Environment
37cd4 SF: Timeout!
382e8 tftpboot
382f4 boot image via network using TFTP protocol
38354 boot image via network using BOOTP/TFTP protocol
38a38 upgrade
38a40 upgrade - forward/backward copy memory to pre-defined flash location
38ae9 secboot wait_os
395d1 TFTP error: 
39625 TFTP error: '%s' (%d)
39674 timeout
39710 TFTP %s server %pI4; our IP address is %pI4
3a11c ubi%d: volume table was restored
3a378 tenda upgrade timeout.
3a390 Mac addr not match
3a3a4 stats not in data!
3a3bc Tenda upgrade success
3a3d4 Upgrade failed,server find some error
3a424 upgrade boot sucess
3a554 TENDA_UPGRADE
3a564 restore_flag:%d
3a595 Upgrade overtime
3a5a9 Upgrade sucess
3a5c5 Upgrade failed
3afd0 upgrade <source addr> <size> 
3afef - upgrade image to pre-define partition.
```

## 4. U_BOOT_CMD table (0xa043c7d8..0xa043cb08, 34 entries of 24 bytes: name, maxargs, rep, handler, usage, help)

```
base           max=2   0xa0401e80                   print or set address offset
bootm          max=32  do_bootm                     boot application image from memory
bootp          max=3   0xa04056fc                   boot image via network using BOOTP/TFTP protocol
chpart         max=2   0xa0404a68                   change active partition
cmp            max=4   0xa040216c                   memory compare
cp             max=4   0xa0402560                   memory copy
echo           max=32  0xa0401b88                   echo args to console
env            max=32  0xa0408348                   environment handling commands
exit           max=2   0xa0401cd4                   exit script
false          max=32  0xa04062d4                   do nothing, unsuccessfully
go             max=32  0xa04017ec                   start application at address 'addr'
help           max=32  0xa0401abc                   print command description/usage
loop           max=3   0xa0402020                   infinite loop on address range
md             max=3   0xa0401d2c                   memory display
mm             max=2   0xa0402530                   memory modify (auto-incrementing address)
mtdparts       max=6   0xa0404b78                   define flash/nand partitions
mw             max=4   0xa0401eec                   memory write (fill)
nm             max=2   0xa04026a4                   memory modify (constant address)
printenv       max=32  0xa04084f0                   print environment variables
?              max=32  0xa0401abc                   alias for 'help'
reset          max=1   do_reset                     Perform RESET of the CPU
run            max=32  0xa041222c                   run commands in an environment variable
saveenv        max=1   0xa04082f8                   save environment variables to persistent storage
secboot        max=5   0xa0408120                   Command to Boot TOS
setenv         max=32  0xa040892c                   set environment variables
sf             max=5   0xa0405810                   SPI flash sub-system
showvar        max=32  0xa0409b10                   print local hushshell variables
sleep          max=2   0xa04026d4                   delay execution for some time
test           max=32  0xa04062e4                   minimal test like /bin/sh
tftpboot       max=3   0xa040571c                   boot image via network using TFTP protocol
true           max=32  0xa04062dc                   do nothing, successfully
ubi            max=6   0xa0407414                   ubi commands
upgrade        max=3   0xa0407c18                   upgrade - forward/backward copy memory to pre-defined flash location
version        max=1   0xa0401b24                   print monitor, compiler and linker version
```

There is **no** `spi_nand`, `nand`, `httpd`, `tftpput`, `wdt` or `bootcount` command (`tftp` works as an abbreviation of `tftpboot`).

## 5. Key functions (from .dynsym)

| addr | name | role |
|---|---|---|
| 0xa040b9c4 | bootdelay_process | reads `bootdelay` (default 5 if missing) |
| 0xa040ba50 | autoboot_command | "Hit ESC" countdown, then **net_loop(0xe)** = Tenda listener, then `run_command_list(bootcmd)` |
| 0xa042f7b4 | net_loop | proto 0xe → prints "Wait for upgrade... use %s", timeout 500 ms × 10, installs the 0x5151/0x5252 handler |
| 0xa042f328 | (anonymous, set as net "udp" handler) | dispatches EtherType 0x5151 → upgrade_request, 0x5252 → upgrade_data_handler |
| 0xa042f594 | (timeout handler) | counter @0xa043be28 (init .data = 10), −1 every 500 ms; at 0 prints "tenda upgrade timeout." and NETLOOP_FAIL |
| 0xa04317f0 | upgrade_request | validates the 0x5151 request, acks, enters the state machine (never returns) |
| 0xa0431184 | upgrade_data_handler | 0x5252 data/ctrl frames |
| 0xa04310e8 | (send helper) | builds the reply frame: dst=PC MAC, src=router MAC, EtherType, 0x26 bytes of header, len 0x34 |
| 0xa0431608 | upgrade_update_state_machine | eth_rx loop; states 0..6; 15 s timeouts, 4 retries |
| 0xa0431470 | upgrade_flashing | parses the image, check_boot_head, do_flash |
| 0xa04061fc | check_boot_head | magic 0x48844884 = bootloader block, otherwise firmware |
| 0xa0431384 | do_flash | sprintf + run_command of `sf` (firmware) or `spi_nand` (bootloader) |
| 0xa0431580 / 0xa04315f4 | upgrade_led_blink / upgrade_led_on | **infinite loops** (GPIO MMIO 0xb6c00140/0xb6c00144, mask 0x18) |
| 0xa0431368 | upgrade_disable | state = 5 (ignore later frames) when net_loop fails |
| 0xa040f1d0 | set_tenda_env_safe | env import with CRC check; on bad CRC → default env "!Tenda Environment" while keeping ethaddr |
| 0xa040ec30 | upgrade_img | Intel `upgrade` command (UBI volumes, f_uboot_addr, gphyfw). Only reachable through the manual `update_totalimage`, **not** from the network listener |

## 6. Disassembly excerpts

### 6.1 Trigger: autoboot_command (0xa040ba50)
```
a040ba68: lw    $s1, -0x2bc0($v0)    ; stored_bootdelay
a040ba8c: beq   $s1, -1, out         ; bootdelay == -1 -> no autoboot, no listener
a040ba9c: bgez  $s1, countdown       ; bootdelay >= 0 -> "Hit ESC to stop autoboot: %2d"
a040baa4: lw    $t9, GOT(net_loop)
a040baa8: jalr  $t9
a040baac: addiu $a0, $zero, 0xe      ; net_loop(14) = Tenda upgrade protocol
a040bab0: bgez  $v0, run_bootcmd
a040babc: jalr  upgrade_disable      ; listener failed/timeout
a040bae4: ... run_command_list(bootcmd)
countdown: tstc()/getc() for 1 s per tick; key 0x1b (ESC) sets s0=1 -> return to the prompt (no listener)
a040bb40: beqz  $s0, 0xa040baa4      ; countdown ran out without ESC -> listener
```
### 6.2 net_loop proto 0xe (0xa042fb18)
```
a042fb18: bal   eth_get_name
a042fb24: lw    $a0, 0x30($sp)       ; "Wait for upgrade... use %s\n"
a042fb2c: bal   printf               ; -> "Wait for upgrade... use GRX500-Switch"
a042fb38: addiu $a0, $zero, 0x1f4    ; 500 ms
a042fb40: bal   net_set_timeout_handler   ; handler 0xa042f594 (counter 10 -> 5 s)
a042fb58: addiu $a0, $a0, -0xcd8     ; 0xa042f328 = ethertype dispatcher
a042fb08: jalr  net_set_udp_handler
```
### 6.3 Dispatcher (0xa042f328)
```
a042f344: addiu $v1, $zero, 0x5151
a042f348: beq   $v0, $v1, ->upgrade_request
a042f34c: addiu $v1, $zero, 0x5252
a042f350: beq   $v0, $v1, ->upgrade_data_handler
```
### 6.4 upgrade_request (0xa04317f0), frame offsets (payload = frame+0xe)
```
a0431810: lw    $v0, 0x870(state)    ; must be 0
a0431838: addiu $a1, .., 'TENDA_UPGRADE'
a043183c: bal   strcmp(frame+0xe, "TENDA_UPGRADE")
a043184c: lhu   $s1, 0x30($s0)       ; payload+0x22 = type, must be 1
a0431860: lhu   $v1, 0x34($s0)       ; payload+0x26 = restore_flag -> 0xa043be3c
a0431874: memcpy(net_server_ethaddr, frame+6, 6)   ; remembers the PC's MAC
a0431880: a2=0xd, a1=0x5151 -> send_helper(payload) ; ACK, type field = 0x0d
a04318a0: state = 1 ; printf "restore_flag:%d"
a04318cc: bal   upgrade_update_state_machine   ; never returns
```
### 6.5 upgrade_data_handler (0xa0431184)
```
a04311d4: memcmp(frame+0 /*dst*/, net_ethaddr, 6) else "Mac addr not match"
a0431230: state must be 1 else "stats not in data!"
a0431238: lhu  $s5, 0x30($s0)        ; type
type==2 (DATA):
a0431288: lhu  $a2, 0x45a($s0)       ; payload+0x44c = chunk length
a043128c: addiu $a1, $s0, 0x5a       ; payload+0x4c  = chunk data (max 0x400)
a04312a4: memcpy(load_addr + total, data, len); total += len (0xa0440868); count++ (0xa044086c)
a04312cc: lhu  $v0, 0x32($s0)        ; payload+0x24 == 2 -> last chunk: state=2, save header to 0xa0440840
a0431300: sh   count, 0x2e($s0)      ; payload+0x20 = chunk counter
a0431310: send_helper(payload, 0x5252, 0xd)   ; data ACK
type==4: "Tenda upgrade success\n" state=5 ; type==5: "Upgrade failed,server find some error\n" state=6
```
### 6.6 upgrade_update_state_machine (0xa0431608), jump table 0xa043a578 (gp 0xa0443e40)
```
state 0,1 -> 0xa0431680: rx; if now - t0 > 15000 ms: puts "T ", state=0, total=0, count=0, retries++
             retries >= 4 -> "\nUpgrade overtime\n", state=6
state 2   -> upgrade_flashing
state 3,4 -> rx only
state 5   -> "\nUpgrade sucess\n", send 0x5151 type 4 (saved header), upgrade_led_blink()  (infinite loop)
state 6   -> "\n%d\n\nUpgrade failed\n", send 0x5151 type 5, upgrade_led_on()          (infinite loop)
```
### 6.7 upgrade_flashing (0xa0431470) / check_boot_head (0xa04061fc) / do_flash (0xa0431384)
```
a0431498: printf("hcrc=%lx ,size=%lu,dcrc=%lx ,name=%s", hdr[1], hdr[3], hdr[6], hdr+0x30)  ; outer 0x40 header: PRINTED ONLY
a04314d8: check_boot_head(load_addr+0x40)
   check_boot_head: if *(u32*)p != 0x48844884 -> return 1 (firmware)
                    else zlib crc32 over the 0x40-byte header (hcrc @+4 zeroed) and over data[size@+0xc] (dcrc @+0x18); bad -> -2/-3
ret 1 (firmware): do_flash(load_addr+0x40, total, 0x100000)
   restore_flag!=0: "sf probe 1; sf erase 0x100000 0xE00000 && sf write 0x%x 0x100000 0x%x;"
   restore_flag==0: "sf probe 1; sf erase 0x100000 0xC00000 && sf write 0x%x 0x100000 0x%x;"
ret 0 (bootloader): do_flash(load_addr+0x80, size, 0) ->
   "spi_nand erase 0x%x 0x%x; spi_nand write.raw 0x%x 0x%x 0x%x" (offset 0!)  -> 'spi_nand' is NOT a command in this build
   then the rest (total-0x40-size) is flashed at 0x100000 like firmware
run_command < 0 -> state 6 (fail), else state 5 (success)
```

## 7. Answers

**(1) Does a network upgrade mode exist? YES. Confidence: high (static).**
The Tenda raw-Ethernet listener lives in net_loop(proto 0xe) at 0xa042f7b4. Its handlers are upgrade_request (0xa04317f0) and upgrade_data_handler (0xa0431184), and its engine is upgrade_update_state_machine (0xa0431608). Evidence: the strings "Wait for upgrade... use %s" (0x36b50), "TENDA_UPGRADE" (0x3a554), "tenda upgrade timeout." (0x3a378), and the excerpts in 6.1–6.6.

**(2) Trigger: EVERY boot, unconditionally. Confidence: high.**
After the `bootdelay` countdown (5 s, "Hit ESC to stop autoboot") ends without ESC on the serial line, autoboot_command calls net_loop(0xe). The listener then waits **5 s** (10 × 500 ms, counter in .data at 0xa043be28 = 10) before `bootcmd` runs.
- No button, no GPIO input, no env flag and no kernel CRC result is involved. I found no GPIO read in the autoboot path.
- It is skipped only if bootdelay == −1 or ESC is pressed.
- `RestoreFlag=1` in envA is a Tenda factory variable that U-Boot never reads. The cmdline `active_bank`/`update_chk` are empty variables used only in `addmisc`; no U-Boot code reads them.
- Timeline after power-on: init → ~5 s countdown → ~5 s "Wait for upgrade" window → kernel. The counter is never re-armed, so there is one window per boot.
- Once a valid request is received, U-Boot stays in the state machine and **never boots** until a power cycle.

**(3) Protocol: raw Ethernet, not TFTP or HTTP. Confidence: high for the layout; medium for the meaning of the fields that are not checked.**
- Interface: `ethact=GRX500-Switch` (the internal GSW). Which physical ports are enabled is not determined statically; try a LAN port first.
- No IP is used. The router MAC is env `ethaddr` = 58:D9:D5:xx:xx:xx (the device label MAC). The PC MAC is learnt from the request.
- Payload layout (payload starts right after the 14-byte Ethernet header; frame offset = payload offset + 0xe):

| payload off | size | field |
|---|---|---|
| 0x00 | ≥14 | "TENDA_UPGRADE\0" (strcmp, request only) |
| 0x20 | u16 BE | chunk counter (written by the router in data ACKs) |
| 0x22 | u16 BE | type: 1=request, 2=data, 4=PC says success, 5=PC says error; router replies 0x0d=ACK, 4=final success, 5=final failure |
| 0x24 | u16 BE | 2 = last data chunk (data frames) |
| 0x26 | u16 BE | restore_flag (request only): ≠0 → erase 0x100000+0xE00000 (wipes overlay/config) |
| 0x4c | ≤0x400 | data chunk |
| 0x44c | u16 BE | chunk length |

- PC → router 0x5151 REQUEST: any destination (the driver is expected to accept broadcast or the router MAC), type=1.
- Router → PC 0x5151 ACK: the first 0x26 payload bytes echoed with type=0x0d, frame length 0x34 (driver pads to 60).
- PC → router 0x5252 DATA: **destination must be the router MAC**, type=2, length@0x44c, data@0x4c, last chunk flagged with @0x24=2. There is no offset field: chunks are appended in arrival order (no sequence check, so a duplicate is appended twice).
- Router → PC 0x5252 ACK per chunk: type=0x0d, @0x20=count. After flashing, router → PC 0x5151 type 4 (success) or 5 (failure).
- Timeouts: each 15 s period without completion resets the transfer (state 0). After 4 such periods, "Upgrade overtime" and failure.
- Caution: the 15 s timer reference (0xa044083c) is only updated on timeout, not per packet. The **whole transfer must therefore fit within one 15 s window**. The first window may be short because its reference starts at 0. A ~15 MB image is ~15000 chunks: the PC must stream fast, acking per chunk.

**(4) Accepted image and regions written. Confidence: high (static).**
- Buffer: `load_addr` (env loadaddr = 0x80800000). The total is counted at 0xa0440868. There is no maximum-size check (RAM to 0x8e000000 is ample).
- The image is expected as the **Tenda external wrapper (0x40 bytes) + payload**, i.e. the same layout as the official `US_i29...bin`. The wrapper is **not verified**: hcrc, size, dcrc and name are only printed. There is no check of magic 0x27051956 and no use of poly 0xebb480e0 in this path. U-Boot's crc32 is the standard zlib CRC.
- If payload+0 (image+0x40) ≠ 0x48844884 (normal firmware), U-Boot writes **image+0x40 .. (total bytes)** at flash **0x100000** after erasing 0x100000–0xD00000 (restore_flag=0) or 0x100000–0xF00000 (restore_flag=1). This is kernel + rootfs (+ rootfs_data).
  - The kernel uImage CRC is verified only at the next boot, by bootm.
  - It writes 0x40 bytes more than received (stale RAM), which is harmless.
  - An image larger than the erased area would be written over unerased NOR, up to the `res` partition at 0xF00000. It never goes below 0x100000.
- If the payload starts with 0x48844884 (Tenda bootloader container), U-Boot would run `spi_nand erase/write.raw` at **flash offset 0**. **`spi_nand` does not exist in this build**, so the command fails and the upgrade ends in state 6. uboot, env and calibration (0x0–0x100000) are therefore **never written by the network path**.
- Practical rule for a recovery image: never let image+0x40 start with 0x48844884. A normal factory .bin starts its inner part with the kernel uImage 0x27051956.

**(5) ubootconfigA/B: two copies of ONE environment (CONFIG_ENV_OFFSET_REDUND style, flag byte), not a dual image. Confidence: high.**
There is no `active_bank` or bootcount logic, and no image-valid check other than bootm's uImage CRC. `bootcmd=run flash_flash` = `sf read 0x80800000 0x100000 0x200000; run addmisc; bootm`.

**(6) Bad kernel that hangs. Confidence: high (static), to be confirmed live.**
- U-Boot has no watchdog or bootcount (no wdt symbols, commands or strings).
- But the network listener runs **before** `bootcmd` on **every** power-on. A power cycle followed by a 0x5151 request inside the ~5 s window (after the ~5 s countdown) is enough to reflash kernel+rootfs, with no button and no UART.
- If U-Boot itself (mtd1) or the env are damaged, this does not help. The network path never writes them.
- After success or failure, U-Boot loops forever (LED blink or LED on, GPIO MMIO 0xb6c00140/0x144, mask 0x18), so a manual power cycle is required.

## 8. Verdict

**Recovery without UART: plausible-to-proven (static analysis).** Everything needed is in the code: an always-on 5 s raw-Ethernet listener at every boot, a known frame format, and writes limited to ≥0x100000.

Not yet verified:
1. Live confirmation: wired PC on LAN, `tcpdump -e`, power cycle, send one 0x5151 type 1 request and expect a 0x5151 ACK with type 0x0d. Without the ACK, nothing is flashed: answering only the request, then letting it time out, ends in "Upgrade overtime" with **no flash write**. Then power-cycle.
2. Which switch ports are active in U-Boot.
3. Whether a ~15 MB transfer fits the 15 s window, and the restore_flag=0 behaviour on the overlay: erasing to 0xD00000 cuts the first 1 MiB of rootfs_data (0xC00000–0xF00000), so restore_flag=1 is cleaner.

I found no reference to an official Tenda PC tool name in U-Boot. The protocol shape (PC "server" that can report an error with type 5) suggests a Tenda factory/recovery utility exists.

Files (not in git): ~/Desktop/i29-dumps/{mtd1,mtd2,mtd3}.bin, uboot_main.bin, syms.json, uboot_full.dis (full annotated disassembly), .venv (capstone).

## 9. Port map & emulation (2026-12-14, after the live test)

### 9.1 Live test (Proxmox vmbr0 → Livebox → i29 eth1), 22:04
- The probe sent 1150 type-1 requests over 120 s, to the router MAC and to broadcast, while `ssh i29 reboot` was running.
- The router's MAC was **completely silent from 22:04:45 to 22:05:48** (63 s: shutdown, U-Boot, kernel). There was no 0x5151/0x5252 frame and no frame of any type during the U-Boot window. Linux then came back normally.
- Result: no ACK, nothing flashed.

### 9.2 Physical port map (device tree + kernel, read-only on the router)
| Linux | DT node | switch | MAC port | PHY (MDIO addr) | physical socket |
|---|---|---|---|---|---|
| eth0_1..eth0_5 | eth@a00000/interface@1..5, ethernet@N reg 2..6 | **GSWIP-L** (ssx1 @0x1c000000 = KSEG1 0xbc000000) | 2..6 | ethernet-phy@2..6 | internal LAN GPHYs |
| **eth0_4** (PoE socket, carrier 0) | interface@4 / ethernet@4 reg 5, phy-handle 0xc | GSWIP-L | 5 | **phy@5** | PoE port |
| **eth1** (Livebox socket, carrier 1, 1 Gb/s) | interface@6 `lantiq,wan`, dp-port 15, ethernet@6 reg 1, phy-handle 0xe | **GSWIP-R** (ssx2 @0x1a000000 = KSEG1 0xba000000) | 1 | ethernet-phy@1 on the GSWIP-R MDIO | Livebox port |

### 9.3 What U-Boot initialises ("GRX500-Switch" = grx500_eth_initialize 0xa0422068 → ltq_grx500_sw_chip_init 0xa0421d48)
- Only GSWIP-L registers (0xbc00xxxx) and the GSWIP-L PMAC/DMA (0xbc100000 / 0xbc200000) are set up:
  - MDIO PHY address registers 0xbc003d10..0xbc003d50 = 0x1801..0x1805
  - per-port registers 0xbc00240c + 0x30·n
  - GPHY firmware load ("GRX500 V1.1 GPHY BE")
  - MDIO write `xway_mii_write(phy=5, reg=9, 0x1300)` (1000BASE-T control: advertise 1000FD/HD, manual master), which configures **PHY 5 = the PoE socket**
  - MDIO read of PHY 4 reg 0x1e ("Internal phy firmware version")
- **GSWIP-R (0xba00xxxx) is only touched by mdio_init (MDIO auto-polling off) and by switch_reset_and_disable** (reset, called from arch_preboot_os just before the kernel starts). No port, MAC, PCE or DMA set-up is done for GSWIP-R.
- Conclusion: in U-Boot the **Livebox socket (eth1, GSWIP-R / WAN) is not forwarded to the CPU**. That explains the silent live test. Confidence high.
- The **PoE socket (eth0_4, GSWIP-L port 5 / PHY 5) is configured by U-Boot** and is the socket the listener is reachable on. Confidence medium-high: the PHY 5 write and the 0x1805 PHY-address register match Linux's MAC 5 / PHY 5.

### 9.4 Emulation (Unicorn 2.1.4, tools/emu_uboot.py)
Set-up: uboot_main.bin loaded at 0xa0400000, BSS 0xa043cb70..0xa0441348 zeroed. These were stubbed: printf, puts, putc, tstc, ctrlc, udelay, mdelay, get_timer (+10 ms per call), eth_rx (no packet), eth_send (captured), eth_halt, run_command, run_command_list, do_flash, upgrade_flashing, upgrade_led_on/blink, do_reset (logged, then the run stops).

**Test A: autoboot_command, bootdelay=5, no key pressed.**
```
     0 ms  Hit ESC to stop autoboot: 5
  1010 ms  4 ... 5050 ms  0
  5050 ms  >>> net_loop(proto=0xe)          <- Tenda listener, on every boot, no condition
  5050 ms  >>> upgrade_disable()            (net_loop stub returned -1 = timeout)
  5050 ms  >>> run_command_list(run flash_flash)
```
Confirmed: the listener runs after the 5 s countdown on every boot, with no button or flag involved. Confidence high.

**Test B: upgrade_request() with the exact probe frame (type 1, restore_flag 0).** Same result for unicast to 58:d9:d5:xx:xx:xx and for broadcast.
```
state 0 -> 1 ; printf "restore_flag:0"
     0 ms  TX len=52 dst=<PC MAC> src=58:d9:d5:xx:xx:xx et=0x0000 payload "TENDA_UPGRADE..." type@+0x22=0x0d   <- ACK
 15010 / 30030 / 45050 / 60070 ms  "T "   (4 timeouts of 15 s)
 60080 ms  "Upgrade overtime" ; TX type 0x05 (failure) ; "Upgrade failed" ; upgrade_led_on() (infinite loop)
flash-path functions hit: NONE (no do_flash, upgrade_flashing, run_command or sf erase)
```
Confirmed: a lone request can never write to flash. U-Boot answers, waits 4 × 15 s, then stays stuck with the LED on until a power cycle. Confidence high.

**New finding: the ACK EtherType.** The send helper builds its header with `net_update_ether()`, which only *updates* an existing header. When the tx buffer is fresh (zeroed BSS, nothing sent before), the ACK goes out with **EtherType/length = 0x0000**, not 0x5151. The 0x5151 written at +0x14 is then overwritten by the payload. Both probe tools now also accept a frame from the router MAC with EtherType 0x0000, the "TENDA_UPGRADE" magic and type 0x0d as the ACK. The live pcap was filtered on the router MAC only, any EtherType, and contains nothing in the U-Boot window, so the 9.1 conclusion stands.

### 9.5 Updated verdict
- The listener exists and runs at every boot for ~5 s after the 5 s countdown (emulated). It reacts to a lone request without ever flashing (emulated).
- The live test failed only because the only connected socket (Livebox, eth1) is on GSWIP-R, which U-Boot leaves unconfigured.
- Recovery without UART is **plausible, not yet proven on the hardware**. It needs a data link on the PoE socket (GSWIP-L port 5): connect the injector's **LAN/DATA-IN** side (never its PoE/OUT side) to a switch, or use a separate non-PoE test cable on that port.

## 10. Hardware inventory (read-only, 2026-12-14 21:26–21:32)

`cat /sys/bus/pci/devices/*/vendor /sys/bus/pci/devices/*/device`. The four vendors come first, then the four devices; the BDFs are 0000:00:00.0, 0000:01:00.0, 0001:00:00.0, 0001:01:00.0.
```
0x1bef 0x8086 0x1bef 0x8086 / 0x0030 0x09d0 0x0030 0x09d0
```

| BDF | vendor:device | class | driver | role |
|---|---|---|---|---|
| 0000:00:00.0 / 0001:00:00.0 | 1bef:0030 (Lantiq) | 0x060400 PCI bridge | – | GRX350 PCIe root ports |
| 0000:01:00.0 | 8086:09d0, subsys 8086:0000 | 0x0d8000 wireless | mtlk | WAVE600 (WAV6xx), wiphy0 = wlan0, 2.4 GHz (ch 11 / 20 MHz) |
| 0001:01:00.0 | 8086:09d0, subsys 8086:0000 | 0x0d8000 wireless | mtlk | WAVE600, wiphy1 = wlan2, 5 GHz (ch 36 / 80 MHz) |

- mtlk driver: `6.1.0_bp.0.27.5ee0c7f0c08ae08b64b7044206bccb89e0c97208.PcieG6.Release`.
- Wi-Fi firmware: `ap_ram_gen6b_wrx_600b_real_phy.bin` = FW_WLAN6.1.1.72_CAE_20201204 (WAVE600 B-step "gen6b"); tx_sender base release 24150.
- Related modules: mtlk, mtlkroot, mac80211, cfg80211, ppa_api, ppa_api_sw_accel_mod, ppa_drv_stack_al, ltq_tmu_hal_drv, ltq_mpe_hal_drv, litepath_hw0, mac_violation_mirror.

`/lib/firmware` (`ls -la`, no subdirectories, files dated Jul 9 2024):
LICENSE 22222, PSD.bin 108828, ProgModel_gen6b_Ant_Rx.bin 16000, ProgModel_gen6b_Ant_Tx.bin 8000, ProgModel_gen6b_Common.bin 56000, ap_ram_gen6b_wrx_600b_real_phy.bin 1572864, cal_wlan0.bin → /tmp/wlanconfig/cal_wlan0.bin, cal_wlan0.bin.bk 1024, cal_wlan2.bin → /tmp/wlanconfig/cal_wlan2.bin, fw_scd_file.scd 279942, host_interface_gen6b.bin 12288 (+ .scd 1745), host_interface_gen6b_dc_mode0..3.bin 12288 each, ltq_fw_PHY11G_IP_xRx5xx_A21.bin 65536 (GPHY firmware), mpe_fw_be.img 167508 (MPE/PPA offload firmware), regulatory.bin 5256, regulatory.db 3260, regulatory.db.p7s 1182, rx_handler_gen6b.bin 16384 (+ .scd 2393), shared_header_checksum.txt 32 (59bcd19c60ae5c0a32b5927c4f48b69b), tx_sender_gen6b.bin 62464 (+ .scd 7284).

Wi-Fi calibration: /tmp/wlanconfig is rebuilt at boot from the `calibration` MTD (wlanconfig_cal_files.tar.gz, 563 bytes). Only cal_wlan0.bin (2048 bytes) is present there; cal_wlan2.bin does not resolve.

`dmesg | grep -iE 'aux|dual|chip|card'`: **empty**. The kernel ring buffer (1406 lines) starts at +754 s: the boot messages have been overwritten by the `td_multiap_steer` DBG spam, and there is no persistent log. Capturing them requires reading `dmesg` right after a reboot.
