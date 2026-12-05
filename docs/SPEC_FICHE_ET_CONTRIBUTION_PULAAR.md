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

- Migrations `pulaar/0008` (champs) et `pulaar/0009` (reprise des pluriels, réversible : `migrate pulaar 0008` remet les statuts d'origine et retire les formes créées). La 0009 ne convertit que les cas sûrs : un seul singulier, même variété, pluriel jamais lui-même singulier, ni « validé » ni déjà renvoi. Contrôle en base avant déploiement : 255 relations, toutes dans ces conditions ; 21 pluriels ont un contenu en plus de « innde keewal X » (15 avec plusieurs sens, 6 avec exemples/traductions) : contenu conservé sur l'entrée renvoi, à reporter au besoin sur le singulier par un lexicographe.
- Tests : `pulaar/tests_contribution.py` (20 tests).

**Écarts avec la première version de la spec, assumés :**
- Pas de nouvelle table `StagingEntry` : `PulaarProposal` est étendue (`plural_form`, `contenu` JSON, `audio_file`, `image_file`, `show_name`). Même rôle, aucune migration de données.
- Fichiers envoyés : stockés dans le stockage médias existant (bucket **public** Supabase) sous un dossier au nom aléatoire, non listé. Pas de stockage privé (il faudrait un second bucket). Risque : un fichier non relu est accessible à qui connaît son adresse exacte. À durcir si les contributions audio/image deviennent nombreuses.
- Après validation, l'entrée reprend la source existante « Contribution communautaire » (droits « autorisation obtenue », donc publique) : comportement déjà en place, le contributeur publie en connaissance de cause.
- Pas de champ `source` sur les formes.

**Défaut existant repéré, non corrigé :** `PulaarImage.image` pointe vers `wagtailimages.Image` alors que le site utilise `images.CustomImage` (`WAGTAILIMAGES_IMAGE_MODEL`). Le code de publication s'aligne sur le champ ; le sélecteur d'image de l'admin peut ne pas proposer les images de la médiathèque. À corriger par une migration dédiée.
