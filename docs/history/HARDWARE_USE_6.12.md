# Le matériel de l'i29 sous Linux 6.12 : vu, utilisé, inactif

> **Archived on 2026-12-25.** Nothing here is a task or a state. Maintenant : [`HARDWARE_MAX_6.12.md`](../reference/HARDWARE_MAX_6.12.md) et [`PLAN.md`](../PLAN.md).

État au 24 décembre 2026, image installée `eaf5e5e` (la 14e). Demandé par le mainteneur : tout le matériel est-il vu et utilisé à son
maximum, et où en est l'accélération PPA ? Le [relevé](#relevé-du-22-décembre) en lecture seule date de l'image `c234dd0`.

**Réponse.** Non. Le système démarre et fait fonctionner tout ce qui est nécessaire à une borne Wi-Fi, mais l'accélération réseau
ne sert pas : chaque paquet passe par le processeur, qui plafonne à environ 400 Mb/s entre les deux prises (360 avant l'image 13, 400 à 407 avec la 14e). C'est le plus gros potentiel inutilisé.
Un réglage logiciel, `short_path` 3, donne 719 à 898 Mb/s, mais il reste coupé : le réseau s'est arrêté avec lui ([analyse](../reference/NETWORK_STOP_2026-12-23.md)).
Décidé le 23 décembre : l'accélération matérielle n'est pas nécessaire pour la première version.

Niveaux de preuve : **mesuré** (sur l'i29), **lu** (dans le code), **supposé** (déduction à vérifier).

## Où en est l'accélération PPA

- **Le PPA de Tenda n'existe pas en 6.12.** C'était un ensemble de modules propres au noyau 4.9. Les circuits qu'il pilotait sont
  toujours là, et le port contient un pilote pour l'un d'eux, le PAE (table de routage matérielle).
- **Aucun trafic n'y passe** (mesuré : `pae_bind=0`, `replace_ok=0`, `hit=0`) : `flow_offloading_hw` est coupé. L'activer ne suffirait pas, car ce pilote n'accepte que du trafic
  routé, alors que l'i29 est un pont entre ses prises et le Wi-Fi. Le défaut côté Wi-Fi qui l'interdisait aussi est
  corrigé (`offload/0001`, depuis l'image 13, coupé) ; ce correctif seul n'accélère rien pour un pont.
- **Le travail (T71) est dans `dev`** : [étude du pont matériel](../reference/HW_BRIDGE_OFFLOAD_6.12.md), réglage d'essai `right_fdb`, correctif de la table de flux (dossier `offload/`), et la suite logicielle
  (dossier `datapath/`, [page](../reference/HARDWARE_MAX_6.12.md)). Pour les priorités 1 à 3, ces pages remplacent celle-ci. L'image 14 contient les patchs `0001` à `0019` ; `right_fdb` n'a pas encore été essayé.
- **La puce en est capable :**

| Système | Trafic | Débit | Processeur |
|---|---|---|---|
| i29, Tenda 4.9 (mesuré le 16/12) | Internet vers Wi-Fi 5 GHz, ponté | 439 à 550 Mb/s | 15 à 18 % |
| i29, 6.12 (mesuré le 22/12) | Internet par LAN1, ponté | 293 à 362 Mb/s | `cpu0` de 77 à 100 % |
| i29, 6.12, image 13 (mesuré le 23/12) | Entre LAN0 et LAN1, ponté | 393 à 417 Mb/s | `cpu0` à 94 % |
| i29, 6.12 (mesuré le 22/12) | Internet vers mobile 5 GHz | 268 / 289 Mb/s | non relevé |
| Archer AX50, 6.12, même puce (chiffres de son auteur) | Wi-Fi vers WAN, **routé** | 786 à 840 Mb/s | 2,5 % |

Les conditions diffèrent d'une ligne à l'autre : ces chiffres donnent un ordre de grandeur, pas un gain promis.

## Inventaire

| Bloc | État en 6.12 | Preuve | Ce qui manque |
|---|---|---|---|
| Processeur, 2 cœurs, 4 fils | **Utilisé, mieux que chez Tenda** : Linux a les 4 fils, contre 3 en 4.9 | mesuré | Réseau filaire : une seule interruption, sur `cpu0` ; le reste du travail est réparti depuis l'image 13 |
| Fréquence 150 / 600 / 800 MHz | **Utilisé** : 800 MHz fixe par défaut, profils de `/pro/` | mesuré | Rien pour le débit : 800 MHz est le maximum prévu par Tenda |
| Files du processeur (CBM) | **Partiel** : 4 interruptions prévues, 1 demandée, toute sur `cpu0` ; chaque paquet est copié à l'arrivée et au départ | mesuré ; copies : lu | Plusieurs files, moins de copies |
| Commutateurs GSWIP (2) | **Partiel** : les deux prises à 1 Gb/s, mais le pont entre elles est fait par le processeur | mesuré, lu | Transfert direct |
| PAE | **Inactif** : pilote présent, aucun flux | mesuré | Trafic ponté |
| DirectConnect (Wi-Fi vers réseau par DMA) | **Utilisé**, mais les paquets remontent ensuite au processeur | mesuré, lu | Suite du trajet en matériel |
| TMU (files de sortie) | **Partiel** : sert au transport, pas à la limitation de débit | lu | Limites de débit matérielles |
| MPE (4e fil chez Tenda) | **Absent** ; ce fil sert à Linux | lu | Rien : 0 session MPE chez Tenda aussi |
| TOE (découpage TCP) | **Absent** ; découpage et sommes de contrôle désactivés sur `eth0` | lu | Peu utile à un pont |
| Chiffrement EIP-97 | **Inactif** : horloge allumée, aucun pilote choisi | mesuré (`/proc/crypto`), lu | Utile pour un VPN IPsec, pas pour le Wi-Fi |
| Wi-Fi 2,4 et 5 GHz, 2x2, Wi-Fi 6 | **Utilisé** : HE20 et HE80, 20 / 23 dBm | mesuré | Rien d'urgent : les plantages 244/2/34 et 2302 n'ont pas reparu depuis leur correction (12 h 44, puis 13 h 49) |
| Wi-Fi 160 MHz | **Annoncé, jamais essayé** | mesuré (annonce) | Essai ; canaux soumis au radar en Europe |
| Formation de faisceau (SU / MU) | **Inactif** : le pilote demande le mode sans faisceau et ne l'annonce pas ; le pilote Tenda l'annonce | mesuré (annonce), lu (mode) | Essai ; gain inconnu |
| Clients par bande | **Limité à 32** jusqu'à l'image 14 ; 64 dans le code (`0048`, T170), contre 127 chez Tenda | lu, simulé | E77 ; 17 clients au plus vus (§31) |
| Mémoire, 128 Mio | **Partiel** : environ 97 Mo pour Linux ; 26 Mio réservés au réseau | mesuré, lu | Voir priorité 3 |
| Flash 16 Mio | **Utilisé** à 25 MHz, comme Tenda | mesuré | Rien : ne joue que sur le démarrage |
| Capteurs de température | **Utilisés** : le processeur, avec protection à 115 °C, et la puce Wi-Fi depuis l'image 13 (57 °C lus, §33.3) | mesuré | Voir la protection agir sur l'i29 |
| Voyants | **Utilisé** | mesuré | Rien |
| Bouton | **Vu** ; le nouveau script n'est testé qu'en simulation | mesuré, simulé | Un appui court, moins de 3 s ([essais](../guides/I29_TRIALS.md)). **Jamais 5 s avec les images 13 et 14 :** la remise à zéro effacerait les fichiers du Wi-Fi, qui ne sont que dans `/overlay` (C1) |
| Watchdog | **Utilisé** : un seul, armé par Linux ; les autres étaient inactifs en 4.9 aussi | mesuré | Rien |
| PCIe, 2 liens | **Utilisé** par la puce Wi-Fi | mesuré | Rien |
| USB (2), 3 ports Ethernet internes | **Non câblés** sur la carte | documenté | Rien |

## Ce qui n'est pas encore identifié

Vérifié le 24 décembre 2026, à la question du mainteneur : « avons-nous identifié chaque capacité ? » Les blocs du processeur et de la carte sont dans l'inventaire
ci-dessus : l'arbre matériel de l'i29 en marche n'en montre pas d'autre d'importance. **Les commandes du firmware Wi-Fi ont été lues une par une depuis (T167)** : [ce que chacune fait, ce que Tenda
en envoie, et si elle nous sert](../reference/TENDA_WIFI_COMMANDS.md). Lu dans les fichiers, sans l'i29. Aucune fonction importante de Tenda ne manque au pilote 6.12. Ce qui compte :

| Fonction | Ce qu'on sait | État en 6.12 |
|---|---|---|
| Protection des envois (RTS/CTS) | **Toujours chez Tenda, jamais chez nous** : la plus grande différence trouvée | Réglable, coupée (`0042`). Première piste pour la lenteur du 2,4 GHz (D13), à mesurer : E74 |
| Baisse immédiate du débit quand des trames se perdent | Coupée chez Tenda, en marche chez nous | Réglable (`0043`), E74 |
| Partage du temps d'antenne entre appareils (ATF) | Tenda ne s'en servait pas : malgré `atf='1'`, ses scripts écrivent 0 | Absent. Le `wpad` de l'image sait déjà fixer les parts, si on le veut un jour |
| Envoi à plusieurs appareils à la fois (MU) | Wi-Fi 5 : coupé chez Tenda aussi, malgré `muOperation='1'`. Wi-Fi 6 (OFDMA) : le firmware le fait seul | Comme chez Tenda. Le message `HE_MU_OPERATION` du port, refusé à chaque démarrage (-122), n'existe pas dans ce firmware |
| Charge du canal | Le scan de Tenda la demande au firmware (`0x40c`) | Absent. Nécessaire à un choix automatique du canal |
| Un appareil silencieux est-il encore là ? | Le pilote de Tenda le demande à la puce (`0x438`) | Le nôtre aussi (`0044`), simulé. À voir sur l'i29 : E76 |
| Faisceau pour OFDMA | `0x47d` | Absent, sans objet tant que le faisceau est coupé |
| Réveil programmé des appareils (TWT) | Le pilote d'origine en lit les paramètres | Absent, `he_twt_required=0` |
| Écoute radar sans coupure (ZWDFS) | Le pilote d'origine a un réseau spécial pour cela | Absent. Concerne les canaux 52 à 140 (T148) |
| Liaison entre bornes (WDS) | Un gestionnaire complet dans le pilote d'origine | Le pilote 6.12 n'annonce que `managed` et `AP` |
| Trois noms qui trompaient | `2_4GHZ_COEX` : partage avec une puce Bluetooth, absente ici. `QOS_PD_THRESH` : tampons gardés pour les priorités. `RTS_RATE_SET` : débit des trames RTS | Sans intérêt |
| Seuils de l'interférence | `SET_INTERFERER_DETECTION_PARAMS` | Connu, déjà dans S9 |

**Aucune commande nouvelle ne doit être envoyée à l'i29 sans avoir lu sa ligne dans la page :** `0x47a` arrête le firmware, `0x469` aussi avec certaines valeurs.

## Priorités

La stabilité du Wi-Fi passe avant tout ce qui suit : un débit doublé ne sert à rien si le firmware redémarre.

| Rang | Travail | Gain attendu | Effort | Risque |
|---|---|---|---|---|
| 1 | **Pont accéléré (T71)** : LAN0 vers LAN1, puis Wi-Fi | Fort : retrouver au moins le niveau de Tenda, processeur presque libre | Élevé | Limites de débit, compteurs et isolation contournés |
| 2 | **Soulager `cpu0`** : plusieurs files, moins de copies | Moyen, non chiffré ; aide même le trafic non accéléré | Moyen | Ordre des paquets, défauts mémoire |
| 3 | **Réduire la réserve « jumbo » de 8 Mio** | Jusqu'à 7,75 Mio, pour environ 22 Mo disponibles | Faible à moyen | Réseau muet si la puce l'utilise |
| 4 | **Clients par bande au-delà de 32 (T84)** | Nul aujourd'hui, utile à plus grande échelle | Moyen | Pile et tables du pilote |
| 5 | **Faisceau, puis 160 MHz** | Inconnu, à mesurer appareil par appareil | Faible à essayer | Plantage du firmware, radar |
| - | EIP-97, MPE, TOE, flash plus rapide | Très faible pour une borne | Moyen à élevé | Ne pas y passer de temps |

## Trois pistes pour T71 et la suite

1. **LAN1 traverse déjà le second commutateur** (lu). `grx500_cbm_start_p2p()` copie par DMA ce qui sort du GSWIP-L vers le GSWIP-R,
   auquel LAN0 et les ports Wi-Fi sont reliés, et c'est de là que les paquets montent au processeur. Le relevé va dans ce sens :
   les 4 liens DMA sont prêts, l'entrée venant du GSWIP-R compte 3 497 112 trames, autant que la file du processeur (3 497 118), et l'entrée
   directe `eqm5_dma2rx14` est à 0. La part de LAN1 dans ce trafic n'a pas été relevée. Le GSWIP-R est donc un point
   commun où une règle par adresse MAC pourrait envoyer directement vers LAN0 ou le Wi-Fi (supposé). **Étudié depuis :** c'est la méthode du
   système d'origine (lu dans les sources GPL du fabricant) ; l'essai entre les deux prises est prêt (`right_fdb`, ligne S6 du [plan](PATH_TO_THE_GOAL.md)).
2. **Le chemin logiciel a de la marge** (lu ; file unique mesurée). `grx500_poll()` et `grx500_xmit()` copient chaque trame entière ; seule l'interruption
   `GRX500_RX_IRQ_INDEX` est demandée sur les quatre `dqm-cpu0..3` du device tree. Un commentaire du pilote dit que le flux
   arrive toujours sur la même file : il faut comprendre le répartiteur avant de promettre un partage.
   **Écrit depuis**, désactivé par défaut : mesure du temps par trame, copies allégées, sommes de contrôle vérifiées par le commutateur, et compteurs de pertes.
   Trouvé en route (lu) : **chaque file de sortie n'accepte que 32 trames venant du
   processeur**, les deux bandes Wi-Fi partagent la même file, et une perte à cet endroit n'apparaît dans aucun compteur de Linux.
3. **La réserve jumbo semble inutile** (supposé). Le pilote limite la MTU à 1 536 octets et refuse à l'arrivée toute trame hors de la réserve
   standard, mais des routes DMA « jumbo » sont tout de même configurées. Vérifier leurs compteurs à zéro avant de réduire.

## Relevé du 22 décembre

Fait en lecture seule sur l'i29 par le fil qui a accès à la console (image `c234dd0`, 3 475 s de fonctionnement, aucun plantage, 14 clients en 2,4 GHz et 2 en 5 GHz).

| Point | Valeur |
|---|---|
| PAE | `pae_bind=0`, `replace_ok=0`, `replace_err=0`, `hit=0` ; aucune ligne « offload » dans la configuration du pare-feu |
| Interruption réseau `grx500-ports` | 1 717 806 sur `cpu0`, 0 sur les autres |
| Files du processeur | `ls2` : 3 497 118 trames ; `ls0`, `ls1`, `ls3` : 0 |
| Interruption Wi-Fi | 7 664, sur `cpu0` : le Wi-Fi ne charge pas le processeur par ses interruptions |
| Wi-Fi annoncé | 160 MHz en 5 GHz : oui ; « Beamformer » : aucun |
| Mémoire | 96 628 ko au total, 23 904 ko disponibles |
| Commutateur GSWIP-R | aucun rejet ni erreur CRC |
| Minuterie de `cpu2` | 17 515 168 interruptions, contre 0,7 à 0,8 million sur les autres |

### Files de sortie : pas de perte notable vers LAN1

Mesuré le 22/12 sur l'image de la PR 93 (`HW_FINDINGS_2026-12-20.md` §30.1, commit `01f2cc1`), avec la lecture proposée par `HARDWARE_MAX_6.12.md` : 63 puis 40 trames manquantes sur environ 550 000,
en 30 s de téléchargement à 263-309 Mb/s, et -3 au repos. C'est dans la marge de la méthode : la limite de 32 tampons n'explique pas le débit de LAN1. **Vers le Wi-Fi, rien ne manquait non plus** pendant des téléchargements à 79-154 Mb/s (§36, §37).

### La minuterie de `cpu2` : le relais Wi-Fi du pilote

**D'où elle vient** (code et relevé concordent). `grx500_umt_sw_timer_cb()` lit un compteur du CBM et prévient la puce Wi-Fi des trames à émettre. Elle se
réarme sans fin, trafic ou non : 17 191 031 passages, soit une toutes les 200 microsecondes environ, 5 000 par seconde. Seuls 623 050 passages (3,6 %) avaient quelque chose à transmettre.

**Ce qu'elle coûte.** Rien de mesurable au repos (mesuré, `HW_FINDINGS_2026-12-20.md` §29.2, commit `1eef62c`) : le même calcul à 800 MHz, en passes de 8 s alternées, prend 8,09 s sur `cpu2` et
8,07 s sur `cpu3`, soit 0,3 %, alors qu'un même cœur varie jusqu'à 3 %. Le coût sous fort trafic Wi-Fi n'est pas mesuré. Ce n'est pas elle qui limite LAN1 : le cœur saturé est `cpu0`.

**Évitable ?** En partie. Le mode logiciel est repris du pilote d'origine, donc la supprimer demande de comprendre pourquoi. Tant que tout le trafic passe par le processeur, le
pilote pourrait l'arrêter au repos et la relancer à chaque envoi. Avec un pont accéléré (T71), les trames arriveraient sans prévenir le processeur : il faudrait alors la garder, ou la ralentir au
repos au prix d'un peu de latence. À décider après T71. Aucun gain mesurable au repos, donc hors du classement.

## Les essais de débit, faits les 22 et 23 décembre

Les prévisions et les modes d'essai qui se trouvaient ici sont remplacés par leurs résultats.

**Le goulet est le processeur.** Entre les deux prises, sans Internet, 311 à 353 Mb/s avec `cpu0` à 93-100 % ([§30.7](../reference/HW_FINDINGS_2026-12-20.md)). Aucune perte nette dans les files de sortie, ni vers les
câbles (§30.1, §33.4), ni vers un téléphone en 5 GHz (§36, §37).

| Réglage | LAN0 vers LAN1 | LAN1 vers LAN0 | État |
|---|---|---|---|
| Le travail en ligne sur les quatre cœurs (masques `2`, `c`, `c`) | 405 à 417 Mb/s | 393 à 400 | **En service** depuis l'image 13 (§33.3, [page](../reference/PACKET_STEERING_6.12.md)) |
| `short_path` 1 ou 2 | 354 à 398 | 337 à 393 | N'apporte rien |
| **`short_path` 3** | **719 à 729** | **885 à 898** | **Coupé.** Le réseau s'est arrêté après 11 h 24 avec lui, cause non prouvée ([analyse](../reference/NETWORK_STOP_2026-12-23.md)) |
| `shortcut` 1 ou 2 (T152) | pas mesuré | pas mesuré | Pas encore dans une image. Simulé : 56 % et 92 % de temps processeur en moins par trame ([page](../reference/HARDWARE_MAX_6.12.md#between-two-cables-past-the-network-stack)) |
| `copy_prepare` 1 ou 2 (T172) | pas mesuré | pas mesuré | Pas encore dans une image. Simulé : 8 % de temps processeur en moins par trame, 26 % avec `shortcut` 1 ([page](../reference/HARDWARE_MAX_6.12.md#a-copy-that-does-not-read-what-it-overwrites)) |
| `rx_spread` | 305 à 350 | 297 à 348 | N'apporte rien, reste coupé |

**Vers un téléphone en 5 GHz, à 2 m** (§37) : 154 Mb/s en réception depuis le réseau de la maison avec `short_path` 3, 122 sans. La limite n'est alors ni dans les files ni dans un cœur plein. Premier suspect, pas prouvé : une trame sur 200
perdue dans la puce Wi-Fi ou dans l'air ([causes et relevé d'une minute](../reference/WIFI_LOCAL_DOWNLOAD_6.12.md)).

Outils : [`path_load.sh`](../../tools/hwtest/path_load.sh) relève la charge pendant un transfert, sans rien changer ; [`rps_try.sh`](../../tools/hwtest/rps_try.sh) essaie d'autres masques et remet ceux d'avant.

**Et ensuite :** expliquer l'arrêt du 23 décembre, puis essayer `right_fdb` : si le commutateur transmet seul, le processeur ne voit plus ces trames.

## Sources

- Mesures 6.12 : [`HW_FINDINGS_2026-12-20.md`](../reference/HW_FINDINGS_2026-12-20.md), §16 à §18, §26 à §39.
- Mesures 4.9 : [`READONLY_TESTS_2026-12-16.md`](READONLY_TESTS_2026-12-16.md), test 5 ; [`LIVE_READONLY_2026-12-16.md`](LIVE_READONLY_2026-12-16.md), §5 ;
  `tests/fixtures/stock-2026-12-16/3-wifi/iw_list.txt`.
- Code : port `mordesku/openwrt-tp-link-ax50` à `04bbf10` (`grx500-datapath.c`, `grx500-dsa.c`, `grx500-pae.c`, `wave600_cfg80211.c`),
  `research/kernel-6.12/grx500_tenda_i29.dts`, `config-i29-trim`.
- AX50 : message du commit [`83b3300`](https://github.com/mordesku/openwrt-tp-link-ax50/commit/83b330090ee982a4d105f757ee3fcd303f137753).
- T71 : [`HANDOFF_2026-12-22.md`](HANDOFF_2026-12-22.md#t71-network-hardware-acceleration).
