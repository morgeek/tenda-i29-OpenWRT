# 🛟 Récupérer un Tenda i29 V1.0 par le port LAN1, sans console série

> **Au 2026-12-21 :** un i29 qui tourne déjà sous l'image Linux 6.12 avec le garde de démarrage a son propre système de secours (prouvé le 2026-12-20, voir [HW_FINDINGS_2026-12-20.md](../reference/HW_FINDINGS_2026-12-20.md)) ; `write` effacerait ce système pour remettre celui de Tenda.

Guide pour la communauté. Il explique comment parler au chargeur de démarrage (U-Boot) de l'i29 par un simple câble
Ethernet branché sur **LAN1**, pour y renvoyer le firmware de Tenda quand le système ne démarre plus. Pas de soudure, pas
d'adaptateur série, pas de pince SOIC-8.

> [!WARNING]
> **Où en est la preuve, au 2026-12-18 :** U-Boot répond sur LAN1 et reçoit un fichier d'usine complet à temps, cela a
> été vu sur un vrai i29. **L'écriture finale (`write`) n'a jamais été exécutée sur la carte**, seulement sur le vrai
> code d'U-Boot dans un émulateur. Tant que personne ne l'a faite une fois avec une image saine, ce n'est pas une
> méthode de secours garantie. Lisez [ce qui est prouvé et ce qui ne l'est pas](#-ce-qui-est-prouvé-et-ce-qui-ne-lest-pas)
> avant de vous en servir.

Sommaire :
[principe](#-le-principe) ·
[matériel et câblage](#-matériel-et-câblage) ·
[procédure](#-la-procédure-pas-à-pas) ·
[preuves](#-ce-qui-est-prouvé-et-ce-qui-ne-lest-pas) ·
[limites](#-les-limites) ·
[en cas de problème](#-en-cas-de-problème-et-retour-arrière) ·
[sources](#-pour-aller-plus-loin)

---

## 💡 Le principe

À **chaque mise sous tension**, l'U-Boot de Tenda (`2016.07-INTEL-v-3.1.177`) compte 5 s, puis ouvre pendant environ
5 s une **écoute Ethernet brute** avant de lire le noyau. Rien à activer : pas de bouton à tenir, pas de réglage, pas de
console série.

- **Ce n'est pas du TFTP ni du HTTP.** Pas d'adresse IP, pas de serveur à installer. U-Boot attend des trames Ethernet
  « nues » :
  - EtherType **`0x5151`** pour les messages de contrôle (demande, accusés) ;
  - EtherType **`0x5252`** pour les données ;
  - une charge utile qui commence par le texte **`TENDA_UPGRADE`**.
- **C'est le protocole de mise à jour de Tenda, et seulement lui.** Le PC envoie une demande (type `1`), U-Boot répond
  (type `0x0d`), puis accepte le fichier `.bin` officiel tel quel, par morceaux de 1 Kio, chacun accusé, dans une
  fenêtre de **15 s**. Il n'efface et n'écrit la mémoire flash **qu'à l'arrivée du dernier morceau**.
- **U-Boot ne parle jamais le premier.** Si personne ne lui envoie de demande, il démarre normalement. Une simple écoute
  du câble ne montre donc rien.
- **Seul LAN1 entend.** U-Boot n'allume que le commutateur interne relié à **LAN1** (`eth0_4` sous Linux). La prise
  **LAN0** (DATA + PoE, `eth1` sous Linux) reste sourde pendant toute cette phase. C'est pour cela que les premiers
  essais, faits par LAN0, n'ont jamais eu de réponse.
- **Ce qu'il ne peut pas toucher.** Ce chemin écrit à partir de l'adresse `0x100000` de la flash. U-Boot lui-même, son
  environnement (`ubootconfigA/B`) et la calibration Wi-Fi (`calibration`) sont en dessous : hors de portée.

Les commandes `tftpboot`, `update_kernel` ou `update_rootfs` existent aussi dans U-Boot, mais elles demandent la console
série pour être tapées. Ce guide ne s'en sert pas.

D'où vient cette découverte : désassemblage de l'U-Boot extrait de l'i29, émulation de son code, puis test sur la carte
le 2026-12-18. La seule trace publique que nous avons trouvée est un journal série du Tenda TX9 (même puce GRX500) qui
affiche `Wait for upgrade... use GRX500-Switch` ([forum OpenWrt](https://forum.openwrt.org/t/tenda-tx9-grx500/137905)).
À notre connaissance, ni le protocole, ni le port, ni un outil pour s'en servir n'avaient été publiés.

---

## 🔌 Matériel et câblage

### Ce qu'il faut

| Élément | Détail |
|---|---|
| Un **Tenda i29 en révision matérielle V1.0** | Vérifiez `Hardware Version: V1.0` sur l'étiquette. Les autres révisions n'ont pas été étudiées |
| Un ordinateur sous **macOS ou Linux** | Droits administrateur (`sudo`) obligatoires : l'outil envoie des trames brutes. Windows n'est pas pris en charge (une clé USB Linux « live » fait l'affaire) |
| Une **prise Ethernet filaire** sur l'ordinateur | Intégrée ou adaptateur USB. **Jamais le Wi-Fi.** Testé : adaptateur USB-C gigabit (`AX88179A`) sur un Mac |
| Un **câble Ethernet** en bon état | Cat 5e ou mieux. Un câble défectueux a fait tomber un lien à 100 Mb/s pendant nos tests |
| Le **firmware d'usine** `US_i29V1.0in_V1.0.0.8(1975)` | À télécharger vous-même sur le site de Tenda. **Aucun `.bin` n'est fourni par ce dépôt.** L'outil le reconnaît à son empreinte SHA-256 |
| L'**alimentation** de l'i29 | Injecteur PoE ou bloc secteur, selon votre installation. Il faudra la couper et la remettre à la main |
| Python 3 | Aucune bibliothèque supplémentaire |
| *(facultatif)* L'adresse MAC de l'i29 | Sur l'étiquette, de la forme `58:D9:D5:xx:xx:xx`. Utile seulement si d'autres appareils partagent le câble |

### Le câblage

```
                       ┌──────────────── Tenda i29 ────────────────┐
  injecteur PoE ──────▶│ LAN0 (DATA + PoE, eth1)   sourd sous U-Boot│
  (courant seulement)  │                                            │
  ordinateur ─────────▶│ LAN1 (eth0_4)             écouté par U-Boot│
  (câble direct)       └────────────────────────────────────────────┘
```

1. **Laissez l'alimentation sur LAN0** (injecteur PoE) ou sur la prise secteur. Elle ne sert qu'à donner du courant.
2. **Branchez l'ordinateur sur LAN1**, de préférence en direct. Un petit commutateur simple entre les deux marche en
   principe, mais évitez le réseau de la maison : d'autres appareils pourraient répondre ou perturber l'échange.
3. Notez le nom de la carte réseau filaire :
   - macOS : `networksetup -listallhardwareports` (par exemple `en7`, `en13`) ;
   - Linux : `ip link` (par exemple `eth0`, `enp3s0`, `enx…`). Elle doit être **activée** (`sudo ip link set <carte> up`),
     une adresse IP n'est pas nécessaire.

---

## 🧭 La procédure pas à pas

Récupérez l'outil en clonant ce dépôt. Tout se passe dans [`tools/tenda_restore.py`](../../tools/tenda_restore.py).

```sh
git clone https://github.com/morgeek/tenda-i29-OpenWRT.git
cd tenda-i29-OpenWRT
```

Dans les commandes ci-dessous, `<carte>` est le nom de la carte filaire et `FACTORY.bin` le chemin du fichier Tenda.

### Étape 1 : vérifier le fichier (rien n'est envoyé)

```sh
python3 tools/tenda_restore.py check FACTORY.bin
```

Le résultat attendu cite `US_i29V1.0in_V1.0.0.8(1975), factory firmware`. L'outil vérifie l'en-tête, le noyau, la
présence du système de fichiers et la taille maximale qu'U-Boot efface (`0xC00000` octets). Il refuse tout autre
fichier, sauf si vous ajoutez `--other-image` (voir [plus bas](#utiliser-sa-propre-image)).

### Étape 2 : la répétition générale `rehearse` (rien n'est écrit) ✅

C'est **l'étape à faire en premier, toujours**. L'outil fait tout le transfert à pleine vitesse dans la mémoire vive
d'U-Boot, vérifie que chaque morceau est bien compté, mesure le temps pris sur les 15 s permises… et **n'envoie jamais
le dernier morceau**. Sans lui, U-Boot n'efface rien.

1. L'i29 est **éteint** (courant coupé).
2. Lancez l'outil :
   ```sh
   sudo python3 -I tools/tenda_restore.py rehearse <carte> FACTORY.bin
   ```
   Ajoutez `--mac 58:D9:D5:xx:xx:xx` si le câble n'est pas direct.
3. Quand il affiche `Waiting for U-Boot. Power the i29 on NOW.`, **remettez le courant**. L'outil attend jusqu'à
   3 minutes.
4. Après une vingtaine de secondes, U-Boot répond (`U-Boot answers …`). Il ne démarrera plus tout seul. L'outil attend
   la fenêtre suivante de 15 s, puis envoie le fichier.
5. Résultat attendu :
   ```
   REHEARSAL PASSED: the whole file fits in the window (5.2 s of 15). Nothing was written.
   ```
6. **Coupez le courant, puis remettez-le.** U-Boot attend cela. L'i29 redémarre exactement comme avant.

Si la répétition échoue, **n'allez pas plus loin** : voir [En cas de problème](#-en-cas-de-problème-et-retour-arrière).

### Étape 3 : l'écriture `write` ⚠️ jamais testée sur un i29

> [!CAUTION]
> Cette commande **efface le système et les réglages de l'i29** puis écrit le fichier. Elle n'a tourné que dans un
> émulateur. Ne la lancez que si votre i29 ne démarre plus de toute façon, ou si vous acceptez d'être le premier à
> l'essayer. Si vous le faites, merci de partager le résultat (voir la fin du guide).

1. La répétition de l'étape 2 est passée, avec le même câble, la même carte et le même fichier.
2. L'i29 est éteint. Lancez :
   ```sh
   sudo python3 -I tools/tenda_restore.py write <carte> FACTORY.bin ERASE
   ```
   Le mot `ERASE` est obligatoire : c'est votre confirmation.
3. Remettez le courant quand l'outil le demande.
4. Quand il affiche `Last piece. ERASING AND WRITING: DO NOT CUT THE POWER`, **ne touchez plus à rien** pendant
   environ 2 minutes. Couper ici peut laisser un système incomplet (U-Boot, lui, reste intact).
5. À `WRITTEN.`, coupez le courant et remettez-le. Le système de Tenda doit démarrer.
6. **Effacez les anciens réglages.** U-Boot n'efface pas le dernier Mio de la zone de réglages (`rootfs_data`) : des
   restes du système précédent peuvent s'y trouver. Avec un accès en ligne de commande, tapez
   `firstboot -y && reboot`. Avec le firmware d'usine pur, qui n'en offre pas, faites une remise à zéro par le bouton
   reset tenu 8 s une fois le système démarré.

### Utiliser sa propre image

Le firmware d'usine pur n'ouvre aucun accès en ligne de commande. Si vous voulez retrouver tout de suite un système
déverrouillé, vous pouvez envoyer l'image produite par [`tools/tenda_unlock.py`](../../tools/tenda_unlock.py) depuis ce même fichier
d'usine, avec `--other-image` :

```sh
sudo python3 -I tools/tenda_restore.py rehearse <carte> unlock.bin --other-image
```

L'outil vérifie quand même la structure et la somme de contrôle Tenda du fichier, et refuse un fichier abîmé ou trop
gros. Faites aussi la répétition avec ce fichier avant tout `write`.

### Comment l'outil compense ce qu'U-Boot ne vérifie pas

U-Boot ajoute les morceaux dans l'ordre où ils arrivent, sans numéro ni somme de contrôle : un morceau perdu ou reçu deux
fois donnerait un système abîmé qu'il écrirait quand même. L'outil range donc le numéro de chaque morceau dans des octets
qu'U-Boot ignore mais renvoie dans son accusé, compare ce numéro au compte d'U-Boot à chaque fois, n'envoie jamais un
morceau deux fois, et n'envoie le dernier que si tous les autres ont été comptés. Un essai raté n'écrit rien et attend la
fenêtre suivante (trois sont utilisables).

---

## 🔬 Ce qui est prouvé et ce qui ne l'est pas

Banc du 2026-12-18, sur un i29 V1.0 sous le système Tenda 4.9 modifié, depuis un Mac avec un adaptateur USB-C gigabit
branché sur LAN1. Compte rendu complet (en anglais) :
[`BENCH_RESULTS_2026-12-18.md`](../history/BENCH_RESULTS_2026-12-18.md#part-c-u-boots-network-recovery-on-lan1).

| Point | Statut | Où c'est prouvé |
|---|---|---|
| LAN1 = `eth0_4`, LAN0 = `eth1` (PoE) | ✅ vu | Sur l'i29, lien 1000 Mb/s sur les deux prises |
| U-Boot n'envoie rien de lui-même à l'allumage | ✅ vu | Sur l'i29, écoute seule sur LAN1 |
| U-Boot répond à la demande sur LAN1 | ✅ vu | Sur l'i29 : `et=0x5151 type=0x0d payload "TENDA_UPGRADE"`, environ 26 s après le lancement de l'outil (coupure de courant comprise) |
| Une demande seule n'écrit rien | ✅ vu | Sur l'i29 : redémarrage normal après coupure, réglages intacts |
| Le fichier d'usine entier (10,96 Mo) tient dans la fenêtre | ✅ vu | Sur l'i29 : `rehearse` réussi en **5,2 s sur 15**, depuis macOS |
| `rehearse` ne touche pas à la flash | ✅ vu | Relu après coup : U-Boot, environnement, calibration, noyau et `res` identiques octet pour octet à la sauvegarde |
| LAN0 est sourd sous U-Boot | ✅ vu | Sur le réseau de la maison par LAN0 : 1 150 demandes, aucune réponse (2026-12-14) |
| Effacement et écriture (`write`) | ❌ **jamais sur l'i29** | Seulement sur le vrai code d'U-Boot dans un émulateur ([`tests/test_tenda_restore.py`](../../tests/test_tenda_restore.py)) : pertes, doublons, dernier morceau perdu, câble débranché, carte lente |
| LED clignotante = réussite, fixe = échec | ❓ lu dans le code | Jamais observé |
| L'outil sous Linux sur une vraie carte | ❓ pas sur l'i29 | Testé sur un câble virtuel seulement ; le banc a été fait depuis macOS |
| Autres révisions matérielles, autres modèles Tenda | ❓ inconnu | Le TX9 (même puce) affiche le même message, rien de plus |

---

## 🚧 Les limites

- **Ne répare pas U-Boot.** Ce chemin ne peut pas écrire sous `0x100000`. C'est ce qui le rend sûr, mais si U-Boot,
  son environnement ou la calibration sont abîmés, il ne servira à rien : il faudra la console série ou un programmateur
  de flash. U-Boot refuse aussi d'écrire un chargeur de démarrage envoyé par ce chemin.
- **U-Boot doit démarrer.** Si l'i29 ne montre aucun signe de vie à l'allumage (pas de LED), ce guide ne peut rien.
- **Câble sur LAN1 obligatoire.** Une installation qui n'utilise que la prise PoE n'est pas joignable sans ajouter ce
  second câble.
- **Seulement le firmware Tenda ou une image de même format.** U-Boot saute l'en-tête Tenda de 64 octets et écrit le
  reste à partir de `0x100000`. Il ne vérifie rien lui-même : c'est l'outil qui contrôle le fichier.
- **Taille maximale : `0xC00000` octets** après l'en-tête. Au-delà, U-Boot écrirait sur une zone qu'il n'a pas effacée.
- **Pas de Wi-Fi, pas de Windows natif.** L'outil a besoin d'une carte Ethernet filaire et des trames brutes de macOS
  (`/dev/bpf`) ou de Linux (`AF_PACKET`).
- **Une seule chance par allumage pour la demande.** La fenêtre d'écoute dure environ 5 s : c'est pour cela qu'il faut
  lancer l'outil **avant** de remettre le courant.

---

## 🧯 En cas de problème et retour arrière

**Règle générale : tant que l'outil n'a pas affiché `Last piece. ERASING AND WRITING`, rien n'a été écrit.** Couper le
courant et le remettre ramène toujours l'i29 à son état d'avant.

| Ce que vous voyez | Ce que cela veut dire | Que faire |
|---|---|---|
| `no answer in 180 s` | U-Boot n'a pas entendu la demande | Vérifiez que le câble est sur **LAN1** et pas sur LAN0, que la carte filaire est active, que vous avez bien remis le courant **après** avoir lancé l'outil. Recommencez |
| `… is the Wi-Fi` | Mauvaise carte réseau | Donnez le nom de la carte filaire |
| `root is needed: sudo` | Droits manquants | Relancez avec `sudo` |
| `two routers answer` | Plusieurs appareils sur le câble | Câble direct, ou `--mac` avec la MAC de l'étiquette |
| `too slow` ou `no answer after piece …` | Carte réseau trop lente, ou morceaux perdus | Rien n'est écrit, l'outil réessaie à la fenêtre suivante. Sinon, coupez le courant, changez de câble ou de carte, et refaites `rehearse` |
| `U-Boot has given up` / `no window left` | Les fenêtres de 15 s sont épuisées | Rien n'est écrit. Coupez et remettez le courant, recommencez |
| L'i29 reste injoignable après `rehearse` | U-Boot attend une coupure | Coupez le courant 10 s puis remettez-le |
| `U-Boot reports a failure` (pendant `write`) | L'écriture a échoué | U-Boot est intact : coupez le courant et relancez **la même commande** |
| Coupure de courant pendant l'écriture | Système probablement incomplet | U-Boot est intact et l'écoute revient à chaque allumage : relancez `write` |

**Retour arrière après un `write` réussi :** l'i29 est revenu au système dont vous avez envoyé le fichier, sans vos
réglages. Pour revenir à une installation modifiée (par exemple la pile Pro de ce dépôt), reprenez la procédure
d'installation habituelle depuis ce système de Tenda : [`PRO_STACK_AND_DEPLOYMENT.md`](../history/PRO_STACK_AND_DEPLOYMENT.md).

**Avant toute chose, une sauvegarde.** Si votre i29 démarre encore, faites une copie complète de sa flash avant de jouer
avec la récupération. Gardez-la hors de Git : elle contient des secrets (mots de passe, clés Wi-Fi, numéro de série).

---

## 📚 Pour aller plus loin

- [`UBOOT_RECOVERY_G2.md`](UBOOT_RECOVERY_G2.md) : l'analyse détaillée (désassemblage, format des trames, régions
  effacées selon `restore_flag`, émulation), en anglais.
- [`BENCH_RESULTS_2026-12-18.md`](../history/BENCH_RESULTS_2026-12-18.md) : le banc du 18 décembre.
- [`NO_UART_TESTS.md`](../history/NO_UART_TESTS.md) : les tests faits sans console série, dont celui de LAN1.
- [`ANTIBRICK_DESIGN.md`](ANTIBRICK_DESIGN.md) : la place de cette récupération dans le plan anti-brique du futur
  système Linux 6.12.
- [`tools/hwtest/uboot_lan1.sh`](../../tools/hwtest/uboot_lan1.sh) : sur macOS, envoie **seulement** la demande (aucune
  donnée) et enregistre ce qui passe sur le câble. Le test le plus léger pour vérifier que votre i29 répond.

**Vous avez essayé ?** Ouvrez une *issue* sur le dépôt avec la révision de votre i29, le système de votre ordinateur, la
carte réseau, la sortie de l'outil (masquez la fin de l'adresse MAC) et, surtout, le résultat d'un éventuel `write`.
C'est la pièce qui manque pour que cette méthode devienne une vraie voie de secours.
