# Ce qui ira sur `main`, et ce qu'il faut nettoyer

> **Historique (24 décembre 2026) :** tout est fait. `main` porte le système 6.12 depuis le 23 décembre, `fix/audit-p0` s'appelle `dev` et `legacy-4.9` s'appelle `legacy`.

Proposition du 22 décembre 2026, à la demande du mainteneur. **Décision du 22 décembre au soir :** passer sur `main` tout de suite, en version d'essai, sans attendre la nuit complète, et faire le ménage. Fait : les morceaux du §2, le retrait du U-Boot de Tenda, le `README.md`. Accordés ensuite, à 23 h 11 : l'archive du système 4.9 (branche `legacy-4.9`, puis retrait) et la suppression des 22 branches. Le reste de la page est la proposition d'origine.
Le reste à faire est toujours dans [`PATH_TO_THE_GOAL.md`](PATH_TO_THE_GOAL.md), §2.

## 1. En bref

- `main` porte encore l'ancien système, basé sur Linux 4.9 de Tenda. Tout le travail 6.12 est sur `fix/audit-p0` : 397 commits, 764 fichiers changés.
- `fix/audit-p0` n'est pas encore l'image qui tourne sur l'i29 (PR 96, `6cdeea5`). Quatre morceaux de cette image lui manquent (§2).
- Ordre proposé : faire entrer ces morceaux, construire une image depuis `fix/audit-p0`, la laisser tourner, nettoyer, puis passer sur `main`.
- La fusion elle-même est simple : un seul conflit, dans `tests/e2e_demo.mjs`.

## 2. D'abord, compléter `fix/audit-p0`

| Morceau de l'image PR 96 | Où il est | Vu sur l'i29 |
|---|---|---|
| Corrections de `/pro/` | PR 74 (`6c55b2f`) | Oui : relu sur cette image, 0 échec. Pas encore essayés : la connexion à la page sur cette image, le refus du canal « Auto », un téléphone sur le réseau invité |
| Réglage de la détection de brouilleur (`0014`) | `agent/T66-wave600-interferer-param`, sans PR | Oui, détection active |
| Correctif du serveur web (GHSA-788h-w5m4-j5xv) | Commit `aa35751` ; les 16 autres paquets sont sur `agent/T103-web-server-hole` | `uhttpd` seulement. **Obligatoire** : une image de `fix/audit-p0` seule a encore la faille |
| Pilote des deux prises et `ethtool` | Commit `6cdeea5` | Oui : 1 Gb/s sur les deux prises. Il ne guérit pas les coupures de LAN0 |

À ajouter aussi : les mesures de cette image (`HW_FINDINGS` §31, sur `agent/T69-live-findings-2026-12-21`), **recopiées en un seul commit sur une branche neuve**.
L'ancienne branche ne doit pas devenir une PR : GitHub garde pour toujours les commits d'une PR, et les siens contiennent un identifiant privé, d'après le relevé du fil matériel.

## 3. Ce qui va sur `main`

| Contenu | État |
|---|---|
| Système 6.12 : portage, démarrage protégé, système de secours, chien de garde, fréquence du processeur (`research/kernel-6.12/`) | **Prouvé sur l'i29** |
| Pilote Wi-Fi, patchs `0001` à `0014`, `0019`, `0020` | **Prouvé sur l'i29** dans l'ensemble. `0010` et `0011` n'ont pas d'essai propre. Aucune nuit complète avec `0019` et `0020` |
| `/pro/`, `i29prod`, `i29-mqttd` | **Prouvé sur l'i29**, sauf les points du §2 |
| Plusieurs réseaux par bande, sauvegarde par le NAS | Prouvé en simulation |
| Outils de préparation, de récupération et de mesure (`tools/`, `tools/hwtest/`), tests | Oui. `build_final.py` reste : il sert à quitter le système de Tenda |
| `src/dropbear`, `src/busybox` | Non, correction : le système de secours a ses propres réglages. Archivés avec le 4.9 |
| `src/acme` | Oui, la source seulement. Pas encore porté en 6.12 |
| Documents matériels, relevés bruts, photos, guides de récupération, `docs/history/` | Oui : ces faits restent vrais |

**Pas avant un essai sur l'i29 :** reprise du Wi-Fi (`0018` avec `0026` : PR 83 et `agent/T112-recovery-tries-again`), `0023` à `0025` (T104, T109), alerte de bande (T113), garde thermique (T114),
pont accéléré et copies en moins (T101, coupés par défaut), partage de la charge réseau (PR 99). Ils sont prévus pour l'image suivante et ne bloquent pas `main`.

## 4. Ce qui n'y va pas

### Fichiers

| Quoi | Proposition | À savoir |
|---|---|---|
| Système Tenda 4.9 : 46 paquets `.ipk`, 9 workflows `build-*.yml` (`build-firmware.yml` compris), `build_pro_firmware.py`, `deploy_pro_stack.sh`, `harden_pro.sh`, `overlay_guard.sh`, `remove_luci.sh`, `tune_ap_modules.sh`, `setup_guest_iot_ssid.sh`, `install_ipk.sh`, `verify_on_device.sh`, `src/ubus-stack`, `tools/abi` | **Archiver** : branche `legacy-4.9` prise sur `fix/audit-p0`, puis retrait | L'archive part de `fix/audit-p0`, pas de `main` : les derniers correctifs 4.9 n'ont jamais atteint `main`. La CI fait encore tourner ces fichiers : retrait dans une PR à part, tests verts |
| U-Boot de Tenda : `mtd1.bin`, `uboot_main.bin`, `uboot_full.dis` (`dumps/2026-12-14/`) | **Retirer** | Fichiers propriétaires, publiés par décision du 14 décembre. Quatre tests de démarrage et les émulateurs les lisent : ils devront les prendre ailleurs, avec contrôle de somme. **Ils resteront dans l'historique public** |
| Pages sur le seul 4.9 : `DELIVERED`, `PACKAGE_MODERNIZATION_M6`, `FIRMWARE_DISTRIBUTION_SPEC`, `FACTORY_VS_PRO_COMPARISON`, `PRO_STACK_AND_DEPLOYMENT` | Archiver avec `legacy-4.9`, puis `docs/history/` | La règle actuelle est « marquer, ne pas supprimer » : elle reste valable, les pages sont seulement déplacées |
| Pages datées : `TRIAL_IMAGE_2026-12-22`, `HANDOFF_2026-12-22`, `AUDIT_BRIEF_2026-12-22`, `OPENWRT_STATUS_2026-12-20` | `docs/history/`, une fois l'audit fini | Ce qui est encore ouvert est repris dans la liste unique |
| `README.md` | **Réécrire** autour de 6.12 | Il présente surtout le système 4.9 |

### Branches : 22 à supprimer

Leur contenu est déjà dans `fix/audit-p0`, dans une branche plus récente, ou abandonné. Le numéro du commit permet de recréer la branche tant que GitHub garde ce commit.

| Branche | Commit | Pourquoi |
|---|---|---|
| `agent/T75-trial-2-2026-12-22`, `-3-` | `0c8dbef`, `f3100b8` | Contenues dans l'essai 4 |
| `agent/T75-trial-5-`, `-10-` | `b6e9dfb`, `5470a43` | Contenues dans l'essai 12 ; images à ne jamais installer |
| `agent/T75-trial-7-`, `-8-`, `-9-` | `4061d47`, `b07e256`, `9a4685f` | Patch `0015`, retiré |
| `agent/trial-2026-12-22` | `349a500` | Contenue dans l'essai 4 ; image à ne pas installer |
| `agent/T71-hw-offload`, `T95-hardware-max`, `T96-queues-and-bench`, `T98-frame-cost`, `T99-no-copy`, `T100-spread-reception` | `8473d17`, `cce19e1`, `4998fb2`, `eaef343`, `7452b21`, `66b0dad` | Contenues dans T101, qui corrige un défaut des versions d'avant |
| `agent/T63-wave600-0012` | `c98b01c` | Remplacée par la PR 71 |
| `agent/T80-interferer-master-vap`, `T80-review-0019` | `7a7bb1c`, `e9f84b1` | Repris par les PR 92 et 97 |
| `agent/T70-handoff-2026-12-22`, `T97-docs-2026-12-22`, `hardware-use-6.12` | `0172e4d`, `f0f2822`, `76621d3` | Repris par les PR 97 et 98 |
| `agent/T67-diag` | `310656d` | Diagnostic temporaire, terminé |
| `backport/main-4.9-fixes` | `b808deb` | PR 50, fermée ; 4.9 |

**À garder comme repli :** les essais 4 (`c234dd0`), 6 (`8e3cf35`, PR 81), 11 (`d3a1ee2`, PR 93) et 12 (`6cdeea5`, PR 96). Une étiquette `i29-image-…` sur chacun permettra ensuite de fermer aussi ces branches.
**À garder, travail en cours :** T66, T69 (trois branches), T83, T87, T101, T103, T104, T105, T107 à T115.

## 5. Ce qui manque avant `main`

Les critères de sortie sont dans [`ROADMAP-LINUX-6.12-STABILITY.md`](ROADMAP-LINUX-6.12-STABILITY.md), §5, et leur état dans [`STABILITY_STATUS.md`](STABILITY_STATUS.md).

| Critère | Aujourd'hui | Avant `main`, si `main` est une version d'essai | Avant une version pour tous |
|---|---|---|---|
| Faille du serveur web | Corrigée sur l'i29, pas dans `fix/audit-p0` | **Oui** | Oui |
| Image construite depuis `fix/audit-p0` et installée telle quelle | Non | **Oui** | Oui |
| Stabilité du Wi-Fi | 5 h 25 sans plantage avec `0019` et `0020` ; image PR 96 en cours | **Une nuit complète** | 24 h par bande, puis les deux |
| Coupures de LAN0 (10 à 14 s) | Cause inconnue ; le pilote dédié ne les guérit pas | Défaut annoncé | Résolu, ou limite acceptée |
| 5 GHz sourd après un plantage (D11), Wi-Fi bloqué (D7) | Correctif de D11 simulé ; D7 sans cause connue | Défauts annoncés | Oui |
| 30 démarrages à froid, 100 reprises | Pas commencés | Non | Oui |
| Audit complet | Première version écrite sur `agent/T110-full-audit`. Un blocage avant toute version : la faille web. Un blocage avant la PR 83 : `0026` | Faille web seulement | Points « sérieux » traités |

Tout passage sur `main` avant la fin des critères **change la règle écrite dans la PR 2**, qui attend la validation complète. C'est un choix du mainteneur.
La première version 6.12 publiée devra être une *pre-release* : le bouton de mise à jour de `/pro/` sur les i29 encore en 4.9 montre la dernière version, quelle qu'elle soit (audit, §8).

## 6. Une forme acceptable par OpenWrt

`main` reste le dépôt du projet « i29 Pro ». Ce qui est proposé à OpenWrt part en patchs séparés, selon [`UPSTREAMING.md`](../upstream/UPSTREAMING.md). Le mainteneur seul signe et envoie.

| Point | Aujourd'hui | À faire |
|---|---|---|
| Licence | `LICENSE` : GPL-2.0-only. Une soixantaine de sources et scripts n'ont pas la ligne SPDX | L'ajouter, après contrôle de l'origine de chaque fichier |
| Patchs | 25, dont 21 sans auteur ni description en tête. Certains mêlent plusieurs sujets (`0004`, `0005`, `0009`) | Un sujet par patch, avec un titre et une explication. Pas de signature ajoutée par un outil |
| Fichiers propriétaires | U-Boot dans `dumps/` ; firmware Wi-Fi de l'AX50 dans les images de la CI, sans licence | Retirer le premier (§4). Pour le second, suivre l'audit (A13) |
| Données privées | Adresses MAC des tests fictives | Refaire le contrôle avant la fusion |
| Source avec l'image (GPL) | Tout est dans git, rien ne le dit | Une page à côté du `.bin` (audit, A16) |

Le plus proche d'un envoi est le rapport pour `usteer`. La prise en charge de l'i29 elle-même doit attendre que la puce soit acceptée par OpenWrt.

## 7. Décisions du mainteneur

1. **Quand passer sur `main` ?** Conseil : version d'essai, après une nuit complète sur une image construite depuis `fix/audit-p0`, défauts connus écrits.
2. **Archiver le 4.9 ?** Conseil : oui, branche `legacy-4.9`, puis retrait de la future `main`.
3. **Retirer le U-Boot de Tenda ?** Conseil : oui.
4. **Supprimer les 22 branches ?** Conseil : oui.

## 8. Ordre des étapes

1. PR 74, puis une PR pour chacun des trois autres morceaux du §2, et les mesures en un commit.
2. Image construite depuis `fix/audit-p0`, installée avec l'accord du mainteneur, une nuit.
3. Archive `legacy-4.9` et étiquettes des images de repli ; puis les retraits décidés, dans des PR séparées.
4. `README.md` et texte de la PR 2 réécrits, contrôle des données privées.
5. Fusion de la PR 2, avec un commit de fusion pour garder l'historique.

Titre proposé pour la PR 2 : « i29 Pro on Linux 6.12 / OpenWrt 25.12 (test version) ».
