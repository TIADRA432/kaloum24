# Carte et galerie photos — guide de la rédaction

Page publique : **/galerie/** (lien « Carte et galerie photos » en pied de page). Une photo n'y apparaît que lorsqu'elle est **publiée**.

## 1. Ajouter des photos de la rédaction

Admin → **Importer des photos (galerie)**.

1. Choisir les photos (et, si vous en avez un, le fichier `manifeste.json` préparé avec elles).
2. Vérifier le **crédit** (nom affiché sous chaque photo) et la **licence** (par défaut : « Tous droits réservés : publication sur Kaloum24 uniquement »).
3. « Importer ». Les photos partent une par une ; chaque ligne indique « située » ou « SANS position (à localiser) ».

Le navigateur lit la position GPS et la date dans chaque photo, puis la réduit (≈ 300 à 900 Ko) avant l'envoi. Les photos HEIC d'iPhone passent bien depuis Safari ; depuis Chrome ou Firefox, au-delà de 12 millions de pixels, elles sont refusées : utiliser le script de préparation (ci-dessous) ou les convertir en JPEG.

Rien n'est publié à l'import : chaque photo arrive **en attente**, sans titre.

## 2. Compléter et publier

Admin → **Galerie photos** (filtres : statut, origine, origine de la position).

Pour chaque photo :

- **Titre** (obligatoire pour publier) et **lieu** (quartier, ville) ;
- description courte et mots-clés, si utile ;
- **Position sur la carte** : cliquer dans le champ pour ouvrir la carte, puis cliquer ou déplacer le repère. Une photo sans position peut être publiée : elle apparaît dans la galerie mais pas sur la carte ;
- **Statut** → « Publiée », puis « Enregistrer ».

N'inventez rien : pas de titre ni de lieu au hasard. Si vous ne savez pas, laissez la photo en attente.

## 3. Modérer les photos du public

Les visiteurs proposent des photos depuis **/galerie/contribuer/**. La rédaction reçoit un e-mail avec le lien de la fiche. Chaque proposition est « en attente », origine « Contribution du public ».

Avant de publier, vérifier :

- que la photo est bien prise en Guinée ou dans la région, et qu'elle n'est pas reprise d'un média ou d'un réseau social (droits) ;
- pas de mineur identifiable, pas de scène privée, pas de contenu choquant ni politique partisan ;
- titre et lieu corrects (les corriger si besoin) ;
- la position : par défaut, la position d'un contributeur est **arrondie à environ 100 m** (il a pu choisir « exacte »).

Sinon : statut « Rejetée ». L'e-mail du contributeur (s'il l'a donné) n'est jamais publié.

## 4. Préparer un gros lot de photos (hors du site)

Pour des dizaines de HEIC, utiliser sur un ordinateur :

```bash
pip install pillow pillow-heif
python v2/site/scripts/preparer_photos_galerie.py DOSSIER_DES_PHOTOS DOSSIER_DE_SORTIE
```

Le script crée des JPEG de 2048 px **sans aucune métadonnée** et un `manifeste.json` (positions, dates). Importer ensuite le dossier de sortie (photos + manifeste) comme au §1. **Ne jamais mettre ces fichiers dans le dépôt GitHub** (il est public).

## 5. Ce que le site garantit

- Les fichiers publiés sont des WebP sans métadonnées : ni GPS, ni modèle de téléphone, ni date d'origine.
- Seuls le titre, le lieu, la date, les mots-clés, le crédit, la licence et la position (arrondie si demandé) sont affichés.
- Carte : © contributeurs OpenStreetMap. En cas de forte audience, prévoir un fournisseur de tuiles dédié (réglage `GALERIE_TUILES_URL`).
