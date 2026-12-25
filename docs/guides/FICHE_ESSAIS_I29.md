# Fiche : les essais à faire près du i29, avec un téléphone

État : 24 décembre 2026, midi. Le i29 a l'image 14 depuis ce matin. Les fonctions de cette fiche ont été simulées, jamais utilisées pour de vrai par un appareil. Les commandes, elles, sont dans
[`I29_TRIALS.md`](I29_TRIALS.md) (en anglais, pour la session qui a le routeur).

| Quand | Essais | Temps |
|---|---|---|
| **Dès maintenant.** Rien ne coupe le Wi-Fi | [E34, E30, E20, E36, E32, E33, E27, E28, E35, E29, E25, E4, E31](#dès-maintenant) | 1 h 20 |
| **Après le 25 décembre, 8 h.** Le i29 est observé pendant 24 heures : d'ici là, rien qui relance le Wi-Fi ou le i29 | [E21, E22, E45, E24, E26, E23, E37, E49](#après-le-25-décembre-8-h) | 1 h, et une nuit |
| **Avec l'image suivante** | [E67, E69, E73, E74, puis E47, E48, E70, E63](#avec-limage-suivante) | Avec la session |

Il faut un téléphone et un ordinateur. Vous n'avez que vingt minutes ? Faites E34, E30 et E20.

## Avant de commencer

- **N'appuyez pas 5 secondes sur le bouton du i29, et ne faites pas de retour aux réglages d'usine.** Avec l'image 14 comme avec la 13, il perdrait ses fichiers Wi-Fi.
- Ne changez rien pendant qu'un scan des canaux tourne.
- Un essai à la fois. Pour les réseaux Wi-Fi, un bandeau demande après *Appliquer* de **confirmer dans les 60 secondes**. Sans réponse, le i29 remet l'ancien réglage : c'est voulu, et c'est votre retour en arrière.
- Si le Wi-Fi ne revient pas après deux minutes : notez l'heure, coupez le courant 10 secondes, remettez-le. Une seule fois. S'il ne revient toujours pas, prévenez la session.
- **Si le i29 redémarre tout seul, ne le débranchez pas :** notez l'heure et prévenez la session. Il a gardé un relevé de ce qui s'est passé.
- Notez le résultat dans le tableau [de la fin](#ce-quil-faut-noter), sans mot de passe ni adresse.

Tout se passe dans `/pro/`, à l'adresse habituelle du i29.

## Dès maintenant

**E34. La page elle-même** (10 min)

Ouvrez-la sur le téléphone, puis sur l'ordinateur, et passez par tous les onglets. Attendu : aucune carte vide, pas de `undefined` ni de `NaN`, et des valeurs crédibles : température, nombre d'appareils, débit qui monte pendant un téléchargement.

**E30. Home Assistant** (10 min)

1. Ouvrez l'appareil *Tenda i29*. Attendu : chaque entité a une valeur, aucune n'est « indisponible » ou « inconnue ». Les températures, les débits et le nombre d'appareils sont ceux de `/pro/`.
2. Ouvrez un de vos appareils Wi-Fi. Attendu, depuis ce matin : *Wi-Fi signal*, *Wi-Fi band*, *Wi-Fi reconnections (24 h)*, *Wi-Fi last seen* et *Wi-Fi problem*. Un appareil loin du i29, sous -80 dBm, est en problème ; les autres non.
3. Essayez le voyant (éteindre, allumer), *Déconnecter* sur votre téléphone, *Sauvegarder les réglages*. Chaque action agit en quelques secondes et figure dans le journal d'audit de `/pro/`.

Le Wi-Fi invité depuis Home Assistant attend le 25 décembre : il relance le Wi-Fi. Le redémarrage et le blocage sont coupés d'origine : laissez-les ainsi.
Facultatif, **seulement si vous n'avez encore rien renommé ni automatisé avec ces entités** : *Retirer de Home Assistant* dans `/pro/`. Tout doit disparaître de Home Assistant, et revenir quand vous rallumez la liaison.

**E20. Imprimer, trouver les appareils** (5 min)

Le téléphone est sur le Wi-Fi de la maison. Imprimez une page. Ouvrez une application qui cherche des appareils (enceinte, téléviseur, Chromecast). Attendu : la page sort, et les appareils apparaissent en moins de 10 secondes, sur 2,4 GHz comme sur 5 GHz.

Sur Android, si l'application Brother affiche « Connexion impossible », regardez le SSID qu'elle indique. Si c'est celui de l'imprimante (Wi-Fi direct) : oubliez ce réseau et choisissez de nouveau l'imprimante, ou entrez son adresse IP.

**Impression : réussie le 24 décembre 2026** (Android et iPhone). Reste à faire : trouver une enceinte ou un téléviseur.

**E36. Le renouvellement de l'adresse** (2 min)

Sur un iPhone : *Réglages*, *Wi-Fi*, le *i* du réseau, *Renouveler le bail*. Sur Android : oubliez le réseau et rejoignez-le. Attendu : une adresse en moins de 5 secondes, et Internet marche.

**E32. Le voyant** (2 min) : *Mode Furtif*, *Allumer*, *Trouve-moi*, en regardant le i29. Attendu : éteint, blanc, puis clignotant.

**E33. Réveiller un ordinateur** (2 min) : un ordinateur en veille, relié par câble et réglé pour cela, bouton *WoL*. Attendu : il se réveille.

**E27. Les mauvais mots de passe** (3 min)

Sur le téléphone, fenêtre privée : six mauvais mots de passe de suite. Attendu : au plus tard au septième, « Trop d'essais ratés depuis cet appareil ». Le bon mot de passe est alors refusé aussi, sur ce téléphone. Sur l'ordinateur, la connexion marche tout de suite.
Le téléphone est accepté de nouveau après 15 minutes sans essai.

**E28. Le second facteur** (10 min)

Gardez une session SSH ouverte avant de commencer : en cas de problème, `rm /etc/i29pro_totp.secret` retire le second facteur.

1. *Admin & Sécurité*, carte **Double Authentification** : *Générer QR 2FA*, ajoutez-le dans votre application, tapez le code, *Vérifier & Activer 2FA*.
2. Déconnectez-vous, reconnectez-vous. Essayez d'abord un code faux.
3. *Désactiver 2FA*.

Attendu : le code est demandé, le faux est refusé, le bon ouvre la page, et après la désactivation le mot de passe suffit.

**E35. Le mot de passe** (3 min) : changez-le, déconnectez-vous, reconnectez-vous avec le nouveau, puis remettez l'ancien. Attendu : l'ancien ne marche plus tant que le nouveau est en place, en SSH non plus.

**E29. Le message d'alerte** (5 min)

1. *Admin & Sécurité*, carte **Jeton Prometheus & Webhook Santé** : l'adresse de votre récepteur (par exemple un sujet ntfy), *Enregistrer Webhook*.
2. *Interfaces & DNS*, carte **Surveillance de la connexion** : surveillez une adresse que personne n'utilise.

Attendu : le message arrive sur le téléphone en deux ou trois minutes. Remettez ensuite la surveillance comme avant, et *Effacer* le webhook si vous n'en voulez pas.

**E25. La limite de débit** (5 min, tout le monde est ralenti sur la bande : prévenez)

1. Faites un test de vitesse sur le téléphone, en 5 GHz.
2. *Interfaces & DNS*, carte **Limite de débit Wi-Fi** : la bande 5 GHz, `20000` kbps, *Activer la limite*, *Appliquer*. Ici, rien à confirmer. Refaites le test.
3. Retirez la limite, et refaites le test.

Attendu : la réception tombe à 20 Mb/s ou un peu moins, l'envoi ne change pas, et la vitesse du début revient.

**E4. Le téléchargement depuis la maison** (3 min, avec la session)

Il est deux fois plus lent que depuis Internet, et cet essai dit pourquoi. Il faut un ordinateur **Linux** relié par câble : la session y lance [ses deux programmes](../reference/WIFI_LOCAL_DOWNLOAD_6.12.md#the-readings-that-settle-it), qui ne changent aucun réglage.

1. Le téléphone en 5 GHz, à 2 m du i29, écran allumé. Ouvrez l'adresse que la session vous donne.
2. Appuyez sur *Start* quand elle le dit, et laissez faire : cinq téléchargements, moins d'une minute.

Attendu : la page affiche cinq débits, puis « Finished ». La réponse s'écrit sur l'ordinateur.

**E31. La sauvegarde par le NAS** (20 min) : les quatre étapes de [`NAS_BACKUP.md`](NAS_BACKUP.md#set-up). Attendu : `check` répond `OK`, une copie arrive sur le NAS, et `decrypt` la rouvre sur l'ordinateur avec les réglages du réseau et du Wi-Fi.

## Après le 25 décembre, 8 h

Chaque *Appliquer* de cette partie relance le Wi-Fi : tous les appareils le perdent quelques secondes.

**E21. Un appareil rejoint le réseau invité** (5 min)

1. *Wi-Fi, VLAN & RF*, carte **Assistant SSID secondaire Invité / IoT** : bande 2,4 GHz, un nom d'essai, un mot de passe d'au moins 8 caractères, *Activé*, *Isolation clients*, puis *Appliquer* et *Confirmer*.
2. Le téléphone rejoint ce réseau.

Attendu : il obtient une adresse et ouvre une page Internet. *Clients Wi-Fi* le montre avec le nom du réseau invité. Aucun appareil de la maison n'est resté dehors.

**E22. Les invités ne se voient pas entre eux** (5 min, deux téléphones sur le réseau invité)

Avec une application de ping, l'un essaie de joindre l'adresse de l'autre. Attendu : pas de réponse, et Internet marche sur les deux.
Il est normal qu'un invité voie encore l'imprimante de la maison : sans VLAN, il est sur le même réseau.

**E45. Un invité sur chaque bande** (5 min, deux téléphones)

La même carte, bande 5 GHz, un autre nom. Un téléphone sur chaque réseau invité. Attendu : ils ne se voient pas non plus, et Internet marche sur les deux. C'est nouveau dans l'image 14 : avant, ils se voyaient.

**E24. Déconnecter, mettre en pause, bloquer** (10 min)

| Faites | Attendu |
|---|---|
| *Clients Wi-Fi*, le téléphone : *Reconnecter* | Il perd le Wi-Fi, puis revient seul en quelques secondes |
| *Couper Internet (L2)* | Plus aucune page ne s'ouvre, le Wi-Fi reste affiché |
| *Rétablir Internet* (ou *Tout réactiver*) | Internet revient sans rien faire d'autre |
| Carte **Filtrage MAC Wi-Fi** : la section du réseau invité, *Bloquer les MAC listées*, l'adresse du téléphone lue dans *Clients Wi-Fi*, *Appliquer*, *Confirmer* | Le téléphone ne peut plus rejoindre ce réseau |
| *Désactivé*, *Appliquer*, *Confirmer* | Il le rejoint |

**E26. La planification** (1 h, sans rester devant)

1. *Système* : fuseau horaire Europe/Paris, enregistrer, et vérifiez l'heure affichée.
2. Carte **Planification Wi-Fi nocturne** : *Activé*, portée *Invité / IoT uniquement*, *Éteint* à la prochaine heure ronde, *Allumé* une heure après, *Enregistrer*.

Attendu : le réseau invité disparaît du téléphone dans la minute qui suit l'heure, et revient une heure plus tard. Les réseaux de la maison restent.

**À la fin**, éteignez les réseaux invités (décochez *Activé*, *Appliquer*, *Confirmer*), sauf si la session veut faire E16.

**E23. Un mot de passe par appareil** (5 min)

1. *Wi-Fi, VLAN & RF*, carte **Multi-PSK**, le réseau 2,4 GHz. **Regardez d'abord la liste :** si vous aviez déjà des clés par appareil, elles doivent y être, avec un nom perdu peut-être. Si elles manquent, arrêtez là et prévenez la session.
2. *Ajouter la clé*. Le téléphone oublie le réseau, puis le rejoint avec cette clé.
3. *Révoquer*.

Attendu : il entre avec la nouvelle clé, et plus jamais après la révocation. Les autres appareils restent.

**E37. Un nouveau nom pour un réseau de la maison** (5 min, prévenez : le 5 GHz change de nom pendant ce temps)

1. Carte **SSID Wi-Fi principaux**, bande 5 GHz : le même nom avec `-essai` à la fin. Laissez le mot de passe vide : il ne change pas. *Appliquer*, *Confirmer*.
2. Le téléphone rejoint ce réseau avec le mot de passe habituel.
3. Remettez l'ancien nom.

Attendu : le téléphone entre, et tous les appareils du 5 GHz reviennent une fois l'ancien nom remis.

**E49. Une nuit avec une coupure de courant**

Une planification pour la nuit, réseau invité seulement, et le courant coupé 10 secondes pendant la nuit. Attendu : dans les minutes qui suivent, puis au matin, le réseau invité est dans l'état voulu à cette heure.

## Avec l'image suivante

À faire avec la session, quand elle aura installé une image qui contient les fichiers Wi-Fi, et l'aura vérifié. E67 n'a pas besoin de ces fichiers, seulement de la correction de la panne du 24 décembre.

| Essai | Ce que vous faites | Attendu |
|---|---|---|
| **E67** | Avec un téléphone en Wi-Fi 6 : un appel vidéo de dix minutes pendant qu'il envoie des photos ou un film, une fois en 2,4 GHz, une fois en 5 GHz | Ni l'appel ni l'envoi ne s'arrêtent. Le 24 décembre, c'est sans doute un tel mélange qui a coupé tout le Wi-Fi pendant quatre secondes |
| **E69** | Un test de débit au bout du logement, là où le Wi-Fi est faible, trois fois. À faire **juste avant** l'installation, puis après, au même endroit avec le même téléphone. Notez surtout l'**envoi** | L'envoi est au moins aussi rapide qu'avant. Le i29 n'invitera plus les appareils éloignés à envoyer d'une façon que sa puce ne lit peut-être pas |
| **E73** | Un appel en Wi-Fi à deux mètres du i29 pendant que la session lance une recherche des réseaux voisins, puis baisse la puissance d'émission et la remet | L'appel n'a pas de trou. Le signal affiché par le téléphone baisse, puis revient. Personne ne perd le réseau |
| **E74** | En 2,4 GHz, à deux mètres du i29, sans bouger le téléphone : trois téléchargements à chaque réglage que la session met. Six fois trois, une demi-heure | Un des réglages rend le 2,4 GHz nettement plus rapide, ou aucun. Les deux répondent à la question de sa lenteur |
| **E47** | Des appuis **courts** sur le bouton, moins de 3 secondes, un par mode choisi dans `/pro/` | Le voyant, le réseau invité, rien, un redémarrage |
| **E48** | Couper le courant, appuyer sur le bouton, remettre le courant, tenir environ 12 secondes jusqu'au voyant bleu | Le système de secours répond à `192.168.2.1`. Un redémarrage ramène le système normal |
| **E70** | En dernier, avec une sauvegarde téléchargée : 5 secondes sur le bouton | Réglages d'usine, le Wi-Fi marche encore, `/pro/` demande un mot de passe avant tout |
| **E63** | 30 coupures de courant, quand l'outil le demande. Environ deux heures. Seulement quand l'arrêt du réseau du 23 décembre sera expliqué | 30 démarrages réussis sur 30 |
| **E76**, une image plus tard | Poser un téléphone, écran éteint, en 2,4 GHz, pendant dix minutes. Ne pas y toucher | Il est encore connecté quand vous le reprenez, sans attendre le Wi-Fi. La session voit que le i29 le sait présent |
| **E77**, la même image | Rien : utiliser le Wi-Fi comme d'habitude pendant une journée | Tous vos appareils sont là. La session lit quatre lignes, au début et à la fin |
| **E78**, la même image | Copier un gros fichier d'un ordinateur à l'autre, les deux reliés par câble, pendant que la session met le réglage | Le fichier copié est identique à l'original. La session voit le processeur travailler moins |
| **E79**, la même image | Lancer un long téléchargement sur le téléphone, marcher jusqu'au bout du logement, y rester une demi-minute, revenir | La session voit le signal du téléphone baisser puis remonter. Jusqu'ici, il restait celui de son arrivée |

## Ce qu'il faut noter

| Essai | Date et heure | Résultat | Remarque |
|---|---|---|---|
| E34 | | | |
| E30 | | | |

Donnez ce tableau à la session : elle écrit le résultat dans le journal du matériel et retire la mention « pas encore essayé » de la page.
