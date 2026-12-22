# Le matériel de l'i29 sous Linux 6.12 : vu, utilisé, inactif

État au 22 décembre 2026, image installée `c234dd0`. Demandé par le mainteneur : tout le matériel est-il vu et utilisé à son
maximum, et où en est l'accélération PPA ? Un relevé en lecture seule a été fait sur l'i29 pour cette page (voir [Relevé](#relevé-du-22-décembre)), et aucun code n'a été changé.

**Réponse.** Non. Le système démarre et fait fonctionner tout ce qui est nécessaire à une borne Wi-Fi, mais l'accélération réseau
ne sert pas : chaque paquet passe par le processeur, qui plafonne près de 360 Mb/s sur LAN1. C'est le plus gros potentiel inutilisé.

Niveaux de preuve : **mesuré** (sur l'i29), **lu** (dans le code), **supposé** (déduction à vérifier).

## Où en est l'accélération PPA

- **Le PPA de Tenda n'existe pas en 6.12.** C'était un ensemble de modules propres au noyau 4.9. Les circuits qu'il pilotait sont
  toujours là, et le port contient un pilote pour l'un d'eux, le PAE (table de routage matérielle).
- **Aucun trafic n'y passe** (mesuré : `pae_bind=0`, `replace_ok=0`, `hit=0`) : `flow_offloading_hw` est coupé. L'activer ne suffirait pas, car ce pilote n'accepte que du trafic
  routé, alors que l'i29 est un pont entre ses prises et le Wi-Fi. Le défaut côté Wi-Fi qui l'interdisait aussi est
  corrigé dans le code (`offload/0001`, branche `agent/T71-hw-offload`), pas sur l'i29 ; ce correctif seul n'accélère rien pour un pont.
- **Le travail (T71) est sur la branche `agent/T71-hw-offload`** : étude du pont matériel (`HW_BRIDGE_OFFLOAD_6.12.md`), commutateur d'essai `right_fdb`, correctif de la
  table de flux. La suite logicielle va de `agent/T95-hardware-max` à `agent/T101-follow-the-bridge`, qui contient toutes les autres (`HARDWARE_MAX_6.12.md`). Pour les priorités 1 à 3, ces pages
  remplacent celle-ci. Aucun de ces patchs n'a encore été essayé sur l'i29.
- **La puce en est capable :**

| Système | Trafic | Débit | Processeur |
|---|---|---|---|
| i29, Tenda 4.9 (mesuré le 16/12) | Internet vers Wi-Fi 5 GHz, ponté | 439 à 550 Mb/s | 15 à 18 % |
| i29, 6.12 (mesuré le 22/12) | Internet par LAN1, ponté | 293 à 362 Mb/s | `cpu0` de 77 à 100 % |
| i29, 6.12 (mesuré le 22/12) | Internet vers mobile 5 GHz | 268 / 289 Mb/s | non relevé |
| Archer AX50, 6.12, même puce (chiffres de son auteur) | Wi-Fi vers WAN, **routé** | 786 à 840 Mb/s | 2,5 % |

Les conditions diffèrent d'une ligne à l'autre : ces chiffres donnent un ordre de grandeur, pas un gain promis.

## Inventaire

| Bloc | État en 6.12 | Preuve | Ce qui manque |
|---|---|---|---|
| Processeur, 2 cœurs, 4 fils | **Utilisé, mieux que chez Tenda** : Linux a les 4 fils, contre 3 en 4.9 | mesuré | Réseau filaire : une seule interruption, sur `cpu0` |
| Fréquence 150 / 600 / 800 MHz | **Utilisé** : 800 MHz fixe par défaut, profils de `/pro/` | mesuré | Rien pour le débit : 800 MHz est le maximum prévu par Tenda |
| Files du processeur (CBM) | **Partiel** : 4 interruptions prévues, 1 demandée, toute sur `cpu0` ; chaque paquet est copié à l'arrivée et au départ | mesuré ; copies : lu | Plusieurs files, moins de copies |
| Commutateurs GSWIP (2) | **Partiel** : les deux prises à 1 Gb/s, mais le pont entre elles est fait par le processeur | mesuré, lu | Transfert direct |
| PAE | **Inactif** : pilote présent, aucun flux | mesuré | Trafic ponté |
| DirectConnect (Wi-Fi vers réseau par DMA) | **Utilisé**, mais les paquets remontent ensuite au processeur | mesuré, lu | Suite du trajet en matériel |
| TMU (files de sortie) | **Partiel** : sert au transport, pas à la limitation de débit | lu | Limites de débit matérielles |
| MPE (4e fil chez Tenda) | **Absent** ; ce fil sert à Linux | lu | Rien : 0 session MPE chez Tenda aussi |
| TOE (découpage TCP) | **Absent** ; découpage et sommes de contrôle désactivés sur `eth0` | lu | Peu utile à un pont |
| Chiffrement EIP-97 | **Inactif** : horloge allumée, aucun pilote choisi | mesuré (`/proc/crypto`), lu | Utile pour un VPN IPsec, pas pour le Wi-Fi |
| Wi-Fi 2,4 et 5 GHz, 2x2, Wi-Fi 6 | **Utilisé** : HE20 et HE80, 20 / 23 dBm | mesuré | Stabilité d'abord (244/2/34, 2302) |
| Wi-Fi 160 MHz | **Annoncé, jamais essayé** | mesuré (annonce) | Essai ; canaux soumis au radar en Europe |
| Formation de faisceau (SU / MU) | **Inactif** : le pilote demande le mode sans faisceau et ne l'annonce pas ; le pilote Tenda l'annonce | mesuré (annonce), lu (mode) | Essai ; gain inconnu |
| Clients par bande | **Limité à 32**, contre 127 chez Tenda | lu | T84 ; 16 clients au plus vus |
| Mémoire, 128 Mio | **Partiel** : environ 97 Mo pour Linux ; 26 Mio réservés au réseau | mesuré, lu | Voir priorité 3 |
| Flash 16 Mio | **Utilisé** à 25 MHz, comme Tenda | mesuré | Rien : ne joue que sur le démarrage |
| Capteurs de température | **Processeur seulement**, avec protection à 115 °C. Les capteurs des radios répondent « Not supported » avec ce pilote (corrigé le 22 décembre au soir) | mesuré | Pas de protection contre une radio trop chaude |
| Voyants | **Utilisé** | mesuré | Rien |
| Bouton | **Vu** ; le nouveau script n'est testé qu'en simulation | mesuré, simulé | Un essai à la main |
| Watchdog | **Utilisé** : un seul, armé par Linux ; les autres étaient inactifs en 4.9 aussi | mesuré | Rien |
| PCIe, 2 liens | **Utilisé** par la puce Wi-Fi | mesuré | Rien |
| USB (2), 3 ports Ethernet internes | **Non câblés** sur la carte | documenté | Rien |

## Priorités

La stabilité du Wi-Fi passe avant tout ce qui suit : un débit doublé ne sert à rien si le firmware redémarre.

| Rang | Travail | Gain attendu | Effort | Risque |
|---|---|---|---|---|
| 1 | **Pont accéléré (T71)** : LAN0 vers LAN1, puis Wi-Fi | Fort : retrouver au moins le niveau de Tenda, processeur presque libre | Élevé | Limites de débit, compteurs et isolation contournés |
| 2 | **Soulager `cpu0`** : plusieurs files, moins de copies | Moyen, non chiffré ; aide même le trafic non accéléré | Moyen | Ordre des paquets, défauts mémoire |
| 3 | **Réduire la réserve « jumbo » de 8 Mio** | Jusqu'à 8 Mio, pour environ 22 Mo disponibles | Faible à moyen | Réseau muet si la puce l'utilise |
| 4 | **Clients par bande au-delà de 32 (T84)** | Nul aujourd'hui, utile à plus grande échelle | Moyen | Pile et tables du pilote |
| 5 | **Faisceau, puis 160 MHz** | Inconnu, à mesurer appareil par appareil | Faible à essayer | Plantage du firmware, radar |
| - | EIP-97, MPE, TOE, flash plus rapide | Très faible pour une borne | Moyen à élevé | Ne pas y passer de temps |

## Trois pistes pour T71 et la suite

1. **LAN1 traverse déjà le second commutateur** (lu). `grx500_cbm_start_p2p()` copie par DMA ce qui sort du GSWIP-L vers le GSWIP-R,
   auquel LAN0 et les ports Wi-Fi sont reliés, et c'est de là que les paquets montent au processeur. Le relevé va dans ce sens :
   les 4 liens DMA sont prêts, l'entrée venant du GSWIP-R compte 3 497 112 trames, autant que la file du processeur (3 497 118), et l'entrée
   directe `eqm5_dma2rx14` est à 0. La part de LAN1 dans ce trafic n'a pas été relevée. Le GSWIP-R est donc un point
   commun où une règle par adresse MAC pourrait envoyer directement vers LAN0 ou le Wi-Fi (supposé). **Étudié depuis :** c'est la méthode du
   système d'origine (lu dans les sources GPL du fabricant) ; un essai entre les deux prises est prêt sur `agent/T71-hw-offload`.
2. **Le chemin logiciel a de la marge** (lu ; file unique mesurée). `grx500_poll()` et `grx500_xmit()` copient chaque trame entière ; seule l'interruption
   `GRX500_RX_IRQ_INDEX` est demandée sur les quatre `dqm-cpu0..3` du device tree. Un commentaire du pilote dit que le flux
   arrive toujours sur la même file : il faut comprendre le répartiteur avant de promettre un partage.
   **Écrit depuis**, désactivé par défaut et non mesuré (`agent/T95-hardware-max`, `agent/T96-queues-and-bench`) : mesure du temps par trame, copies allégées,
   sommes de contrôle vérifiées par le commutateur, et compteurs de pertes. Trouvé en route (lu) : **chaque file de sortie n'accepte que 32 trames venant du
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
en 30 s de téléchargement à 263-309 Mb/s, et -3 au repos. C'est dans la marge de la méthode : la limite de 32 tampons n'explique pas le débit de LAN1. **Vers le Wi-Fi, pas encore mesuré.**

### La minuterie de `cpu2` : le relais Wi-Fi du pilote

**D'où elle vient** (code et relevé concordent). `grx500_umt_sw_timer_cb()` lit un compteur du CBM et prévient la puce Wi-Fi des trames à émettre. Elle se
réarme sans fin, trafic ou non : 17 191 031 passages, soit une toutes les 200 microsecondes environ, 5 000 par seconde. Seuls 623 050 passages (3,6 %) avaient quelque chose à transmettre.

**Ce qu'elle coûte.** Rien de mesurable au repos (mesuré, `HW_FINDINGS_2026-12-20.md` §29.2, commit `1eef62c`) : le même calcul à 800 MHz, en passes de 8 s alternées, prend 8,09 s sur `cpu2` et
8,07 s sur `cpu3`, soit 0,3 %, alors qu'un même cœur varie jusqu'à 3 %. Le coût sous fort trafic Wi-Fi n'est pas mesuré. Ce n'est pas elle qui limite LAN1 : le cœur saturé est `cpu0`.

**Évitable ?** En partie. Le mode logiciel est repris du pilote d'origine, donc la supprimer demande de comprendre pourquoi. Tant que tout le trafic passe par le processeur, le
pilote pourrait l'arrêter au repos et la relancer à chaque envoi. Avec un pont accéléré (T71), les trames arriveraient sans prévenir le processeur : il faudrait alors la garder, ou la ralentir au
repos au prix d'un peu de latence. À décider après T71. Aucun gain mesurable au repos, donc hors du classement.

## Où est le goulet ? Essai des trois trajets

Demandé par Morgeek le 22/12 : LAN0 vers LAN1, LAN1 vers le Wi-Fi, LAN0 vers le Wi-Fi. **Mesurés le soir même, sans Internet** ([`HW_FINDINGS_2026-12-20.md`](HW_FINDINGS_2026-12-20.md) §30.7) : LAN0 vers LAN1 à 311-353 Mb/s, `cpu0` à 93-100 % ; Wi-Fi vers LAN1 à 317 Mb/s, `cpu0` à 77 % ; vers le Wi-Fi environ 150 Mb/s, `cpu0` sous 40 %, une seule passe, à refaire avec `iperf3`.
Aucune perte nette dans les files. Le tableau ci-dessous est la prévision écrite avant.

| Trajet | Ce qu'on sait (par Internet, sur l'i29) | Ce que le code laisse attendre (déduit, pas mesuré) |
|---|---|---|
| LAN0 vers LAN1 | 263 à 362 Mb/s, `cpu0` à 65-91 % | Limite proche de 360 Mb/s, à `cpu0` |
| LAN1 vers LAN0 | 323 à 358 Mb/s, `cpu0` à 89-100 % | Même limite : `cpu0` est plein |
| LAN0 vers le Wi-Fi 5 GHz, et retour | 268 / 289 Mb/s sur un téléphone, charge non relevée | `cpu0`, ou la radio, ou la file de sortie du Wi-Fi |
| LAN1 vers le Wi-Fi, et retour | Rien | Comme LAN0 vers le Wi-Fi : mêmes files, même processeur |

**Points communs aux trois.** Chaque trame arrive par une seule interruption, sur `cpu0`, et est copiée deux fois. Les deux bandes Wi-Fi partagent une seule file de sortie de 32 tampons : c'est le seul endroit où des
pertes sont attendues et pas encore cherchées.

**Relevé :** [`tools/hwtest/path_load.sh`](../tools/hwtest/path_load.sh), en lecture seule, sur l'i29 pendant chaque transfert. Utilisé sur l'i29 le 22/12 au soir (§30.7).

1. Sans Internet : `iperf3` d'une machine côté LAN0 à une machine sur LAN1, puis à un client 5 GHz proche ; enfin de LAN1 à ce client. L'i29 ne doit être ni serveur ni client : cela chargerait son processeur.
2. Chaque trajet dans les deux sens (`-R`), avec 1 puis 4 flux (`-P 4`), 30 s, deux fois. Pendant ce temps, sur l'i29 : `sh path_load.sh 20 "LAN0 vers LAN1, 4 flux"`.
3. Noter la vitesse de lien de chaque machine : 1 Gb/s sur chaque câble, et pour le Wi-Fi la bande, la largeur, le signal et le débit de lien.

| On voit | Goulet |
|---|---|
| `cpu0` au-dessus de 90 %, les autres libres | La réception sur un seul cœur |
| Un autre cœur au-dessus de 90 % | La répartition : un seul flux reste sur un seul cœur. Comparer 1 et 4 flux |
| Aucun cœur plein, `missing` élevé vers le Wi-Fi | La file de 32 tampons |
| Aucun cœur plein, rien de perdu, Wi-Fi seul lent | La radio ou l'appareil : comparer au débit de lien, dont la moitié environ est utile |
| `backlog` refuse des trames | La file d'attente d'un cœur |
| Aucun cœur plein, rien de perdu, câble lent | La machine d'essai, ou la fréquence du processeur (première ligne du relevé) |

## Répartir la charge sur plusieurs cœurs

Demandé par Morgeek le 22/12 : `cpu0` est plein, d'autres cœurs ne font presque rien. **Oui, c'est possible, et l'autre agent l'a déjà écrit** (T100, `rx_spread`, dans `agent/T101-follow-the-bridge`). Simulé seulement.

**Pourquoi `cpu0` reste plein malgré la répartition actuelle** (lu). Il reçoit l'unique interruption, copie chaque trame, vérifie sa somme de contrôle et regroupe les trames (GRO). RPS ne confie aux autres cœurs que la
suite : le pont et l'envoi, avec sa deuxième copie.

| Moyen | Effet attendu | État |
|---|---|---|
| **`rx_spread`** (T100) : `cpu0` lit seulement l'en-tête, le cœur de la connexion fait le reste | 2 000 cycles par trame sur `cpu0` au lieu de 41 600 | Simulé. Relu ici sans défaut bloquant ; test rejoué : 203 contrôles réussis, 0 échec, sous KASAN |
| **`short_path`** (T99) : moins de copies, puis aucune | Jusqu'à 57 % de temps en moins, tous cœurs confondus. C'est ce qui aide **une connexion seule** | Simulé |
| Les quatre interruptions de la puce | Le répartiteur matériel sait partager par numéro de flux ou à tour de rôle. À tour de rôle, les trames d'une connexion se doubleraient. Par flux, il faut des règles dans le switch | Lu. Seulement si `cpu0` reste plein avec `rx_spread` |
| Autres masques RPS, sans nouvelle image | Inconnu, voir ci-dessous | Déduit, à essayer |
| NAPI en fil sur `eth0` | 267 / 230 Mb/s sans RPS, moins bien que RPS seul. Déplace le travail, ne le partage pas | Mesuré, §26 |

**Un indice dans les mesures.** `cpu0` et `cpu1` sont deux fils du même cœur physique (déduit de l'ordre de Linux ; à confirmer par `thread_siblings_list`). Or, de LAN0 vers LAN1, moins `cpu1` travaille, plus le débit est haut :

| `cpu1` | 8 % | 32 % | 51 % | 61 % |
|---|---|---|---|---|
| Mb/s | 353 | 328 | 311 | 322 |

Quatre mesures ne prouvent rien, mais le masque actuel `e` donne du travail à `cpu1`. Lui préférer `cpu2` et `cpu3` peut laisser plus de place à `cpu0`.

### Essai possible sans nouvelle image

[`tools/hwtest/rps_try.sh`](../tools/hwtest/rps_try.sh), à côté de `path_load.sh`, change les masques RPS pendant un transfert, relève la charge, puis remet les réglages d'avant. **Fait sur l'i29 le 22/12 au soir** ([§30.8](HW_FINDINGS_2026-12-20.md)) : `line` donne 430 à 438 Mb/s, contre 298 à 378 avec les réglages d'alors. `cpu0` et `cpu1` sont bien deux fils du même cœur. Le réglage permanent est la PR 99, à vérifier avant fusion.

```sh
cat /sys/devices/system/cpu/cpu0/topology/thread_siblings_list
for c in now c line flow now; do sh rps_try.sh $c 20; done
```

| Cas | `eth0` / `lan0` et `lan1` | Partage |
|---|---|---|
| `now` | 0 / e | Aujourd'hui |
| `c` | 0 / c | `cpu1` ne reçoit plus de travail |
| `line` | 2 / c | `cpu0` copie, `cpu1` vérifie et regroupe, `cpu2` et `cpu3` envoient |
| `flow` | e / 0 | `cpu0` copie, un cœur fait tout le reste pour chaque connexion |

- Un transfert de LAN0 vers LAN1 doit durer pendant toute la série : une fois avec 1 connexion, une fois avec 4 ou 8.
- **Risque : faible.** Rien n'est enregistré, aucune interface ne redémarre, un redémarrage remet tout. Quelques trames peuvent se doubler au moment du changement. `flow` peut être **plus lent** avec une seule connexion.
- L'ordre des trames d'une connexion est gardé hors du moment du changement : chaque étape choisit le cœur par connexion.
- Si un cas gagne au moins 5 % deux fois de suite, il peut remplacer les masques de `packet-steering.sh`.

### Recommandation pour l'image d'après la PR 96

1. Cette image = PR 96 + **la fin** de `agent/T101-follow-the-bridge` (`ac20a1f`, qui contient T71 et T95 à T101). Son auteur demande de ne pas partir des commits précédents. Tout y est coupé par défaut.
2. Essayer, un changement à la fois, Morgeek près de l'i29 : `short_path` 1, 2 puis 3 ; `rx_spread` à `e` ; puis les deux ensemble.
3. Ce qui gagne et tient une nuit devient le réglage par défaut.
4. Ensuite `right_fdb` : si le switch transmet seul, le processeur ne voit plus ces trames. La répartition reste utile pour les invités, les règles et le Wi-Fi.

## Sources

- Mesures 6.12 : [`HW_FINDINGS_2026-12-20.md`](HW_FINDINGS_2026-12-20.md), §16 à §18, §26 à §29.2.
- Mesures 4.9 : [`READONLY_TESTS_2026-12-16.md`](history/READONLY_TESTS_2026-12-16.md), test 5 ; [`LIVE_READONLY_2026-12-16.md`](history/LIVE_READONLY_2026-12-16.md), §5 ;
  `tests/fixtures/stock-2026-12-16/3-wifi/iw_list.txt`.
- Code : port `mordesku/openwrt-tp-link-ax50` à `04bbf10` (`grx500-datapath.c`, `grx500-dsa.c`, `grx500-pae.c`, `wave600_cfg80211.c`),
  `research/kernel-6.12/grx500_tenda_i29.dts`, `config-i29-trim`.
- AX50 : message du commit [`83b3300`](https://github.com/mordesku/openwrt-tp-link-ax50/commit/83b330090ee982a4d105f757ee3fcd303f137753).
- T71 : [`HANDOFF_2026-12-22.md`](HANDOFF_2026-12-22.md#t71-network-hardware-acceleration).
