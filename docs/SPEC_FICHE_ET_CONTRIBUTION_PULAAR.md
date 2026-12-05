# Spécification — Fiche-mot (singulier/pluriel) et formulaire de contribution complet

> Rédigé le 2026-12-05 à partir des consignes du propriétaire (captures de l'app « Livio » comme référence, puis précisions orales). Décisions tranchées le 2026-12-05 (§4). **Réalisé le 2026-12-05 : voir §6 (écarts avec la spec inclus).**

## 1. Consignes du propriétaire (2026-12-05)

1. Garder dans la base la structure et les règles du pluriel, et conserver les entrées existantes.
2. **Le pluriel s'affiche sur la fiche du mot** (tableau Singulier | Pluriel, comme chez Livio).
3. **Chercher le pluriel renvoie au singulier** : une seule définition, portée par le singulier.
4. Verbes, adjectifs et autres : même logique de « formes rattachées à une fiche ».
5. **Priorité : le formulaire de contribution.** Le contributeur peut remplir *tout* ce qu'une fiche contient ; certains champs sont obligatoires.

## 2. Fiche-mot

- Ordre : mot + audio + prononciation, classe, **tableau Singulier | Pluriel** (classe nominale de chaque forme), autres formes, définitions numérotées, exemples, traductions, origine, usage, mots liés, fiabilité et source. Tout bloc vide est masqué.
- Une seule entrée, plusieurs formes : `PulaarEntryVariant.kind` = `variant` | `plural` | `agreement` | `verbal`, + `noun_class`.
- Recherche exacte d'un pluriel (avec ou sans ɓ ɗ ŋ ƴ) → redirection vers le singulier, bandeau « *worɓe* est le pluriel de *gorko* ». Pas de redirection si la saisie est aussi un mot vedette, ou si elle est le pluriel de plusieurs mots.
- Entrée en statut **`redirect` (renvoi)** + `redirect_to` : sa fiche redirige (301) vers la cible ; elle n'apparaît ni dans les listes, ni dans la recherche, ni dans le plan du site, ni comme mot du jour. Son contenu reste en base.

## 3. Formulaire « Proposer un mot »

| Bloc | Champ | Obligatoire |
|---|---|---|
| Mot | Mot, variété (pré-rempli `fuf`), classe grammaticale (pré-rempli « À préciser ») | **oui** |
| | Pluriel | **oui pour un nom**, sans échappatoire |
| | Classe nominale singulier / pluriel | non |
| Définition | Au moins un sens en pulaar ; sens supplémentaires, chacun avec exemple + traduction | **1 sens** |
| Traductions | Langue (liste ou code ISO) + mot, plusieurs | non |
| Autres formes | Forme + type, plusieurs | non |
| Prononciation | API ; audio (+ locuteur, **consentement et contact obligatoires**) | non |
| Origine | Origine, langue d'origine, étymologie | non |
| Mots liés / usage | Synonymes, contraires, famille, domaine, note d'usage | non |
| Image | Fichier + crédit (**droits déclarés et contact obligatoires**) | non |
| Provenance | D'où vient ce mot, nom, « afficher mon nom », contact (jamais publié) | non |

Anonymat (choix délégué par le propriétaire) : texte anonyme accepté ; contact obligatoire pour audio et image ; contact jamais affiché ; le nom n'apparaît que si la case est cochée, sinon « Contribution anonyme ».

## 4. Décisions du propriétaire (2026-12-05)

1. Les 255 entrées plurielles passent en renvoi, sans suppression.
2. Pluriel obligatoire pour un nom proposé, « pas de pluriel » refusé.
3. Contributions anonymes acceptées (règle du §3).

## 5. Écran de relecture

Admin « Propositions à relire » : aperçu lisible de la fiche proposée (sens, exemples, traductions, formes, audio à écouter, image, origine, mots liés, mention du contributeur), alerte si le mot ou le pluriel existe déjà, contenu modifiable (JSON) avant validation. Passer à « Validée » publie en une transaction : entrée (ou enrichissement de l'entrée existante même mot / variété / classe), sens (source = « Contribution communautaire », localisation = « Contribution de X » ou « Contribution anonyme »), exemples rattachés à leur sens, traductions, pluriel et autres formes, prononciation, champs d'origine et d'usage **seulement s'ils sont vides**, mots liés **seulement s'ils existent une seule fois dans la variété**, audio (public si consentement), image (**non publique** tant que « droits vérifiés » n'est pas coché sur l'entrée). Statut : « documenté », jamais « validé ».

## 6. Réalisation (2026-12-05, branche `agent/pulaar-fiche-contribution`)

- Migrations `pulaar/0008` (champs) et `pulaar/0009` (reprise des pluriels, réversible : `migrate pulaar 0008` remet les statuts d'origine et retire les formes créées). La 0009 ne convertit que les cas sûrs : un seul singulier, même variété, pluriel jamais lui-même singulier, ni « validé » ni déjà renvoi. Contrôle en base avant déploiement : 255 relations, toutes dans ces conditions ; 21 pluriels ont un contenu en plus de « innde keewal X » (15 avec plusieurs sens, 6 avec exemples/traductions) : **18 de ces entrées ont été remises en fiche normale le 2026-12-05** (SQL, statut « documenté », `redirect_to` vidé ; la forme pluriel reste sur le singulier) : leur contenu en plus est en fait un **autre mot de même écriture** (ex. *Nayi* « quatre », *Ɓale* « noir », *Baaɗe* 2ᵉ sens), que le renvoi cachait. À trier par un lexicographe : séparer le sens « pluriel de X » (renvoi) de l'homonyme (fiche propre). Ids : 450, 501, 1239, 2012, 2454, 7319, 7978, 8748, 9671, 9871, 10547, 10713, 10717, 10851, 11024, 13004, 13025, 13043.

**Séparation faite le 2026-12-05 (SQL, demande du propriétaire), règle mécanique sans rédaction :** le sens contenant « innde keewal X » (et l'exemple rattaché à ce sens par son numéro) est déplacé sur une **nouvelle entrée homonyme en renvoi** vers le singulier (slug `<slug>-pluriel`, ids 17107–17121 et la suivante pour *Pergitte*) ; la relation « pluriel » pointe vers elle ; l'entrée d'origine garde les autres sens, exemples et traductions.
- 14 homographes gardent une vraie fiche (Baaɗe 2, Cekke, Cowe, Kaake, Koɗi, Liɓe, Mute, Pergitte, Perle, Poɗɗe, Purge, Tagge, Takke, Talki).
- **Ɓale** (1239) et **Nayi** (9871) n'avaient pas d'autre définition, seulement un exemple et une traduction (« noir », « quatre ») : passés en **brouillon** (non publics) en attente d'une définition en pulaar.
- **Baawɗe** (501) n'avait que le sens pluriel : de nouveau renvoi.
- **Pale** (10547) est le pluriel de deux mots (*palal*, *falo*) : laissé tel quel, fiche avec deux sens.
- *Baaɗe* (450) garde la traduction erronée « Puisque » (id 538), toujours à supprimer sur décision.
Renvois : 254.
- Tests : `pulaar/tests_contribution.py` (20 tests).

**Écarts avec la première version de la spec, assumés :**
- Pas de nouvelle table `StagingEntry` : `PulaarProposal` est étendue (`plural_form`, `contenu` JSON, `audio_file`, `image_file`, `show_name`). Même rôle, aucune migration de données.
- Fichiers envoyés : stockés dans le stockage médias existant (bucket **public** Supabase) sous un dossier au nom aléatoire, non listé. Pas de stockage privé (il faudrait un second bucket). Risque : un fichier non relu est accessible à qui connaît son adresse exacte. À durcir si les contributions audio/image deviennent nombreuses.
- Après validation, l'entrée reprend la source existante « Contribution communautaire » (droits « autorisation obtenue », donc publique) : comportement déjà en place, le contributeur publie en connaissance de cause.
- Pas de champ `source` sur les formes.

**Défaut antérieur corrigé le 2026-12-05 (migration `pulaar/0010`) :** `PulaarImage.image` pointait vers `wagtailimages.Image` au lieu de la médiathèque du site (`images.CustomImage`, `WAGTAILIMAGES_IMAGE_MODEL`) ; aucune illustration n'était encore enregistrée, aucune reprise de données.
