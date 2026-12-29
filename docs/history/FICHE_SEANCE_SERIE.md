# Fiche de séance : premier démarrage de Linux 6.12 depuis la RAM, par la console série

> **Historique (2026-12-21) :** fiche du premier démarrage depuis la RAM, fait le 20 décembre 2026 ; le système 6.12 est installé sur l'i29 depuis. Ses commandes restent celles de [`UART_RAM_BOOT.md`](../guides/UART_RAM_BOOT.md) (un test du CI le vérifie). État actuel : [STATUS.md](../STATUS.md).

Pour le mainteneur, au banc, le soir où la console série fonctionne. Tâche S6 de
[`FIRST_BOOT_ODDS_6.12.md`](../history/FIRST_BOOT_ODDS_6.12.md). Tout ce qui suit a été vérifié dans les émulateurs (U-Boot réel,
démarrage du noyau), **jamais sur l'i29**. Le détail en anglais est dans [`UART_RAM_BOOT.md`](../guides/UART_RAM_BOOT.md). Les
commandes U-Boot ci-dessous en sont recopiées à l'identique, et un test du CI (`tests/test_bench_sheet.py`) vérifie
qu'elles le restent.

## 0. Règles du soir

- On ne fait **que démarrer depuis la RAM**. **Couper le courant ramène le système de la flash**, quoi qu'il arrive : celui de Tenda, ou 6.12 là où il est installé.
- À l'invite d'U-Boot, ne **jamais** taper : `saveenv`, `sf erase`, `sf write`, `upgrade`, `ubi`, `update_uboot`,
  `update_bootloader`, `update_fullimage`, `update_totalimage`, `update_bootcore`, `reset_uboot_config`, `mw`.
  `update_uboot` efface le chargeur de démarrage : sans pince SOIC-8, pas de retour possible.
- Dans le système 6.12 : pas de `sysupgrade`, `mtd`, `firstboot`, `i29-install`.
- Le bouton reset : jamais 8 s (remise à zéro de Tenda).

## 1. Avant la séance (la veille)

- [ ] La sauvegarde complète `READY` (test 0, fait le 2026-12-18), copiée à un deuxième endroit.
- [ ] Le dernier artefact vert du CI *Research - xrx500 Linux 6.12* (`xrx500-6.12-i29-trim-research`), avec
      `SHA256SUMS`. On en utilise :
      - `…-tenda_i29-initramfs-kernel.bin` (l'image RAM, **pas** celle marquée `guard`) ;
      - `debug/i29-ram-debug.bin` et `debug/i29-ram-debug.System.map` (image de diagnostic) ;
      - `variants/i29-ram-*.bin` (images variantes) ;
      - `debug/System.map` (pour lire un plantage de l'image normale).
- [ ] Le fichier Wi-Fi pour le deuxième démarrage, fait depuis votre image d'usine (ne jamais le publier) :
      `python3 tools/i29_wifi_fw.py initrd US_i29V1.0in_V1.0.0.8_ORIG.bin ~/i29-tftp/i29-wifi.cpio`
- [ ] **Un câble entre l'adaptateur USB-C du Mac et LAN1.** U-Boot ne charge l'image que par LAN1. Le PoE reste sur LAN0.
- [ ] L'adaptateur série sur `J1` : la masse sur la pastille **à côté du marquage `J1`**, le RX de l'adaptateur sur la pastille TX du i29 (voisine de la carrée), le TX de l'adaptateur sur la pastille RX (voisine de la masse), **rien sur la pastille carrée à l'autre bout (3,3 V)** ([brochage vérifié](../reference/HW_FINDINGS_2026-12-20.md#15-verified-uart-j1-pinout--b1-u-boot-register-diff)).
      Il faut maintenant le troisième fil : TX de l'adaptateur vers le RX de l'i29.

## 2. Sur le Mac

```sh
mkdir -p ~/i29-tftp && cp …-tenda_i29-initramfs-kernel.bin ~/i29-tftp/i29-ram.bin
sudo ifconfig enX 192.168.2.2 netmask 255.255.255.0          # enX = l'adaptateur USB-C
sudo python3 -I tools/tftp_serve.py ~/i29-tftp               # le laisser tourner
screen -L /dev/cu.usbmodemXXXX 115200                        # autre terminal ; -L garde le journal
```

Garder le journal hors du dépôt : il contient l'adresse MAC. Si macOS demande si Python peut recevoir des connexions :
accepter.

## 3. Arrêter U-Boot, charger, démarrer

Mettre l'i29 sous tension et appuyer sur **ESC** pendant `Hit ESC to stop autoboot` (5 s). Aucune autre touche ne marche ;
si c'est raté, couper le courant et recommencer. À l'invite, une ligne à la fois (sans le `#`) :

```uboot
# tftpboot 0x84000000 i29-ram.bin
# setenv bootargs console=ttyLTQ0,115200 ethaddr=${ethaddr} mem=128M@512M panic=3
# bootm 0x84000000
```

- `tftpboot` doit finir par `Bytes transferred`, avec la taille du fichier. Sinon, **ne pas taper `bootm`** (voir §6).
- Toujours `0x84000000`.

## 4. Ce que la console doit afficher

Le tableau ligne par ligne, avec ce que veut dire chaque **dernière ligne vue**, est dans
[`UART_RAM_BOOT.md`, « The console, line by line »](../guides/UART_RAM_BOOT.md#the-console-line-by-line). Les 17 premières lignes
sont celles du démarrage émulé. À noter au passage :

- [ ] `GRX500 EVA: SegCtl0=002d0a0a SegCtl1=040d020a SegCtl2=0038004d` (recopier la ligne) ;
- [ ] `LTQ_MPS_CHIPID raw=0x20020713` (valeur lue sur l'i29 par le test 7) ;
- [ ] `Failed to allocate CPS vectors` et `ebase(…) should better be in KSeg0` sont **normaux** ;
- [ ] la ligne `Calibrating delay loop... … BogoMIPS` : c'est le premier point que l'émulateur ne pouvait pas atteindre.
      Tenda : `531.66 BogoMIPS (lpj=2658304)`.

## 5. Une fois le shell obtenu

Appuyer sur Entrée dans la console : shell root, sans mot de passe. Par le câble LAN1, l'image répond aussi en SSH, sans
rien changer au Mac (N5) : `ssh root@192.168.2.1` (le Mac est encore en `192.168.2.2` après le TFTP), sinon
`ssh root@169.254.29.29` ou `ssh root@fe80::29%enX`, et toujours à `192.168.1.1`. Le système de secours répond aux trois
premières.

D'abord :

```sh
i29-report
```

Puis :

```sh
cat /proc/cmdline /proc/mtd /proc/meminfo
cat /sys/class/mtd/mtd*/flags                  # aucun bit 0x400 (écriture)
cat /sys/bus/spi/devices/spi*/spi-nor/partname; sha256sum /dev/mtd0
dmesg
ls /sys/class/net; cat /sys/class/net/lan*/carrier
cat /sys/class/hwmon/hwmon*/name /sys/class/hwmon/hwmon*/temp1_input     # grx500 = processeur
```

| Attendu | Prouve |
|---|---|
| Un shell | Processeur, mémoire, minuteurs, port série |
| `w25q128`, la somme `b73429de9a51…d32117` | La flash se lit : une installation sera possible |
| `lan0` et `lan1`, `carrier` = 1 avec un câble | L'Ethernet |
| La LED blanche clignote au démarrage, puis reste fixe (bleue fixe si aucun port n'est à 1 Gb/s) | Les LED et leurs règles, comme sur le système 4.9 |
| `grx500` entre 50 000 et 100 000 | Le capteur du processeur, lu sur le canal 0 comme Tenda. **S'il manque** : `i29-thermal` le signale dans `logread`, et seules les radios sont surveillées |

Deuxième démarrage, avec le Wi-Fi : mêmes étapes avec le fichier Wi-Fi en plus.

```uboot
# tftpboot 0x84000000 i29-ram.bin
# tftpboot 0xa5000000 i29-wifi.cpio
# setenv bootargs console=ttyLTQ0,115200 ethaddr=${ethaddr} mem=128M@512M panic=3 rd_start=0x65000000 rd_size=0x${filesize}
# bootm 0x84000000
```

Puis : `dmesg | grep -i -E 'initramfs|initrd|wave600'`, `iw dev`. Le pilote tourne sur l'i29 de test
depuis le 20 décembre : les deux réseaux Wi-Fi doivent démarrer. Sur un autre i29, vérifier d'abord qu'il charge son firmware.

Pour finir : couper le courant, retirer l'adaptateur du Mac, vérifier que le système de la flash revient.

## 6. Si ça ne marche pas

| Ce qu'on voit | Ce que ça veut dire | Quoi faire |
|---|---|---|
| `Loading: T T T…` | Pas de lien sur LAN1, ou pas de serveur | Vérifier le câble LAN1, l'adresse du Mac, le serveur. L'invite reste : recommencer |
| `File not found` | Mauvais nom dans `~/i29-tftp` | Renommer, recommencer |
| `Bad Data CRC` | Transfert abîmé | U-Boot redémarre seul. ESC à nouveau |
| Rien après `Uncompressing Kernel Image ... OK` pendant 1 min | Le noyau meurt avant sa console | Couper le courant. Recommencer avec l'essai 1 ci-dessous |
| Dernière ligne `sched_clock: 32 bits at 100 Hz`, puis rien | Le premier tic du minuteur n'arrive pas | Couper le courant, garder le journal |
| Messages puis redémarrage au bout de 3 s | Panique du noyau | Le journal dit pourquoi : c'est un résultat |

**Un essai = une seule ligne en plus**, tapée juste avant `bootm`, dans cet ordre :

```uboot
# setenv bootargs ${bootargs} earlycon=lantiq,0x16600000 ignore_loglevel initcall_debug
# setenv bootargs ${bootargs} module_blacklist=wave600_wifi
# setenv bootargs ${bootargs} module_blacklist=wave600_wifi,grx500_dsa,grx500_datapath,grx500_umt,grx500_pae,grx500_gswip,mdio_grx500
# setenv bootargs ${bootargs} maxcpus=1
```

1. Tout ce que le noyau sait dire : la dernière ligne `calling …` nomme le pilote qui bloque.
2. Sans le Wi-Fi : si ça démarre, c'est le Wi-Fi ou le PCIe.
3. Sans Wi-Fi ni Ethernet : si ça démarre, c'est l'Ethernet.
4. Un seul processeur : si ça démarre, c'est le démarrage des autres processeurs.

**Les images variantes** : une seule différence chacune, vers la valeur de Tenda. Les copier sous le nom
`~/i29-tftp/i29-ram.bin`, mêmes commandes, **une variante par essai** :

| Symptôme avec l'image normale | Fichier |
|---|---|
| LAN1 a un lien mais ne reçoit rien | `i29-ram-dma2rx-sram0.bin` |
| LAN1 n'a jamais de lien | `i29-ram-lan1-rgmii.bin` |
| Arrêt au démarrage des autres processeurs, ou l'essai 4 répare | `i29-ram-timer118-edge.bin` |

**L'image de diagnostic** (`i29-ram-debug.bin`, même nom une fois copiée), pour tout essai qui bloque ou redémarre
sans raison lisible :

- **Bloqué, sans message** : dans `screen`, `Ctrl-A b` envoie un BREAK, puis une seule lettre : `l` (où en est chaque
  processeur), `t` (toutes les tâches), `w` (tâches bloquées). Ne rien taper d'autre après un BREAK.
- **Redémarré tout seul** : ESC à U-Boot, recharger l'image de diagnostic, puis `cat /sys/fs/pstore/*` : la console et le
  rapport de plantage du démarrage d'avant. Seulement si rien d'autre qu'U-Boot n'a tourné entre-temps ; une coupure de
  courant efface tout.

Lire un plantage de l'image normale (adresses sans noms) :
`python3 tools/decode_oops.py debug/System.map screenlog.0`

## 7. À noter et à renvoyer

- [ ] Le journal **entier** de chaque essai (`screenlog.0`), avec la ligne tapée et le nom du fichier chargé.
- [ ] Pour chaque essai : la dernière ligne vue.
- [ ] La sortie de `i29-report` et des commandes du §5.
- [ ] Le résultat de chaque variante essayée.
- [ ] Ce qui a surpris.
