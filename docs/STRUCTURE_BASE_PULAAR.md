# Structure de la base du dictionnaire Pulaar (modèle « v6 » porté en Django)

> État au 2026-11-22, commits `6df203a` et `77b89b8`, en production sur Supabase. Généré à partir des modèles `v2/site/kaloum24_v2/pulaar/models.py`. Le plan et les décisions : `docs/PLAN_DICTIONNAIRE_PULAAR.md`.

## 1. Principes

1. **Le pulaar est la base** : une entrée n'est « validée » que si elle a au moins un sens rédigé en pulaar.
2. **Les autres langues sont des traductions, pas des définitions**, avec un lien facultatif vers un dictionnaire externe (Wiktionnaire fr, Wiktionary en au départ).
3. **Provenance partout** : entrée, sens, exemple et traduction pointent vers une source. Chaque source a un statut de droits ; tant qu'il est « à vérifier », « demandée » ou « restreinte », ses entrées **ne sont pas affichées au public**.
4. **L'IA propose, un humain valide** : les propositions passent par `pulaar_pulaarproposal`. Une zone d'import complète (lots, texte brut, auteur « IA ») viendra à la phase suivante.
5. **Une langue, plusieurs variétés** : chaque entrée porte le code ISO 639-3 de sa variété (`fuf` Pular de Guinée, `fuc` Pulaar du Sénégal et de Mauritanie, `ffm`, `fue`, `fuh`, `fuq`, `fuv`, `fub`, `fui`), plus `ful` pour « variété non précisée ».

## 2. Schéma des relations

```mermaid
erDiagram
    PulaarDialect ||--o{ PulaarEntry : "variété"
    PulaarPos ||--o{ PulaarEntry : "classe grammaticale"
    PulaarNounClass |o--o{ PulaarEntry : "classe nominale"
    PulaarDialect |o--o{ PulaarNounClass : "propre à"
    PulaarDomain |o--o{ PulaarEntry : "domaine"
    PulaarSource ||--o{ PulaarEntry : "source (PROTECT)"
    PulaarEntry ||--o{ PulaarSense : "définitions en pulaar"
    PulaarEntry ||--o{ PulaarExample : "exemples"
    PulaarEntry ||--o{ PulaarTranslation : "traductions"
    PulaarSource |o--o{ PulaarSense : "source du sens"
    PulaarSource |o--o{ PulaarExample : "source"
    PulaarSource |o--o{ PulaarTranslation : "source"
    PulaarExternalDictionary |o--o{ PulaarTranslation : "lien externe"
    PulaarEntry ||--o{ PulaarEntryVariant : "autres formes"
    PulaarImportBatch |o--o{ PulaarEntry : "lot d'import"
    PulaarSource ||--o{ PulaarImportBatch : "source du lot"
    PulaarProposal |o--o| PulaarEntry : "publie"
    PulaarDialect |o--o{ PulaarProposal : "variété"
    PulaarPos |o--o{ PulaarProposal : "classe"
```

## 3. Règles imposées

| Règle | Où |
|---|---|
| Entrée « validée » ⇒ au moins un sens en pulaar | modèle (`save`), formulaire d'admin (message clair), commande `verifier_dictionnaire` |
| Pas de doublon d'entrée : (dialecte, mot, classe, n° d'homonyme) | contrainte d'unicité en base |
| Pas de doublon de traduction : (entrée, langue, mot) | contrainte d'unicité en base |
| Langue d'une traduction : code ISO 639-3 sur 3 lettres | validateur |
| Lien externe : `https`, contient `{term}`, domaine dans `wiktionary.org`, `wikipedia.org`, `webonary.org` (ou sous-domaine) ; mot encodé à l'affichage | `PulaarExternalDictionary.clean()` / `url_for()` |
| Source supprimable seulement si plus aucune entrée, sens, exemple ou traduction ne l'utilise | `PROTECT` |
| Public : ni brouillon, ni source aux droits non établis (`public_domain`, `open_license`, `permission_granted` seulement) | `PulaarEntry.objects.publiques()` |
| Une proposition validée crée une entrée « documentée », jamais « validée » ; la traduction française reste une traduction | `PulaarProposal._publier()` |
| Mot du jour : seulement une entrée publique **avec** une définition en pulaar | `mot_du_jour()` |

## 4. Tables

### `pulaar_pulaardialect` — dialecte

Variété de la langue. Le code est le code ISO 639-3. `ful` = macro-langue (variété non précisée).

| Champ | Type | Contraintes / rôle |
|---|---|---|
| `id` | AutoField | ID — clé primaire |
| `code` | CharField(10) | code ISO 639-3 — unique |
| `name` | CharField(120) | nom |
| `region` | CharField(200) | région / pays — facultatif |

### `pulaar_pulaarpos` — classe grammaticale

Classes grammaticales (table modifiable dans l'admin). Aucun nom pulaar n'est inventé : `name_ff` reste vide tant qu'un locuteur ne le fournit pas.

| Champ | Type | Contraintes / rôle |
|---|---|---|
| `id` | AutoField | ID — clé primaire |
| `code` | SlugField(30) | code — unique |
| `name_fr` | CharField(60) | nom en français |
| `name_ff` | CharField(60) | nom en pulaar — facultatif |
| `is_verbal` | BooleanField | verbe — défaut `False` |

### `pulaar_pulaarnounclass` — classe nominale

Classes nominales (24 à 26 selon les variétés). Structure prête, **vide** : la liste vient d'une source citée.

| Champ | Type | Contraintes / rôle |
|---|---|---|
| `id` | AutoField | ID — clé primaire |
| `marker` | CharField(30) | marqueur |
| `dialect` | ForeignKey | dialecte — → `pulaar_pulaardialect` (PROTECT); nul possible |
| `note` | TextField | description / source — facultatif |

**Contraintes d'unicité :** `uq_nounclass_dialect_marker` (dialect, marker)

### `pulaar_pulaardomain` — domaine

Domaine thématique (Agriculture, Technologie…), créé depuis l'admin.

| Champ | Type | Contraintes / rôle |
|---|---|---|
| `id` | AutoField | ID — clé primaire |
| `name` | CharField(100) | nom — unique |
| `slug` | SlugField(120) | slug — unique |

### `pulaar_pulaarsource` — source

Provenance de chaque donnée, avec le statut des droits de réutilisation.

| Champ | Type | Contraintes / rôle |
|---|---|---|
| `id` | AutoField | ID — clé primaire |
| `name` | CharField(200) | nom |
| `url` | CharField(500) | lien — facultatif |
| `license` | CharField(100) | licence — facultatif |
| `method` | CharField(30) | méthode |
| `rights_status` | CharField(30) | droits de réutilisation — défaut `to_check`; choix : `public_domain`, `open_license`, `permission_granted`, `permission_pending`, `to_check`, `restricted` |
| `rights_note` | TextField | note sur les droits — facultatif |

### `pulaar_pulaarexternaldictionary` — dictionnaire externe

Dictionnaire externe (Wiktionnaire…). Le lien est construit à l'affichage : modèle + mot encodé, domaines autorisés uniquement.

| Champ | Type | Contraintes / rôle |
|---|---|---|
| `id` | AutoField | ID — clé primaire |
| `code` | SlugField(30) | code — unique |
| `name` | CharField(100) | nom |
| `language_code` | CharField(3) | langue (ISO 639-3) |
| `url_template` | CharField(300) | modèle d'adresse |
| `notes` | TextField | notes — facultatif |

### `pulaar_pulaarentry` — entrée

**Le mot (lemme)**. Une entrée = un dialecte + un mot + une classe grammaticale + un n° d'homonyme.

| Champ | Type | Contraintes / rôle |
|---|---|---|
| `id` | AutoField | ID — clé primaire |
| `lemma` | CharField(200) | mot (lemme) |
| `slug` | SlugField(220) | slug — unique |
| `dialect` | ForeignKey | dialecte — → `pulaar_pulaardialect` (PROTECT) |
| `pos` | ForeignKey | classe grammaticale — → `pulaar_pulaarpos` (PROTECT) |
| `homonym_index` | PositiveSmallIntegerField | n° d'homonyme — défaut `1` |
| `noun_class` | ForeignKey | classe nominale — → `pulaar_pulaarnounclass`; nul possible |
| `domain` | ForeignKey | domaine — → `pulaar_pulaardomain`; nul possible |
| `source` | ForeignKey | source — → `pulaar_pulaarsource` (PROTECT) |
| `status` | CharField(20) | statut — défaut `documented`; choix : `draft`, `documented`, `validated` |
| `created_at` | DateTimeField | created at |

**Contraintes d'unicité :** `uq_entry_homonym` (dialect, lemma, pos, homonym_index)

### `pulaar_pulaarsense` — sens

Un sens = une définition **en pulaar uniquement**.

| Champ | Type | Contraintes / rôle |
|---|---|---|
| `id` | AutoField | ID — clé primaire |
| `sort_order` | IntegerField | sort order — nul possible |
| `entry` | ParentalKey | entry — → `pulaar_pulaarentry` |
| `text` | TextField | définition en pulaar |
| `source` | ForeignKey | source de la définition — → `pulaar_pulaarsource` (PROTECT); nul possible |
| `source_locator` | CharField(100) | page / n° d'entrée — facultatif |

### `pulaar_pulaarexample` — exemple

Exemple d'emploi en pulaar, avec traduction facultative et source.

| Champ | Type | Contraintes / rôle |
|---|---|---|
| `id` | AutoField | ID — clé primaire |
| `sort_order` | IntegerField | sort order — nul possible |
| `entry` | ParentalKey | entry — → `pulaar_pulaarentry` |
| `sense_number` | PositiveSmallIntegerField | n° du sens illustré — nul possible |
| `text` | TextField | exemple en pulaar |
| `translation` | TextField | traduction (facultatif) — facultatif |
| `source` | ForeignKey | source — → `pulaar_pulaarsource` (PROTECT); nul possible |
| `source_locator` | CharField(100) | page / n° d'entrée — facultatif |

### `pulaar_pulaartranslation` — traduction

Équivalent dans une autre langue. **Ce n'est pas une définition.**

| Champ | Type | Contraintes / rôle |
|---|---|---|
| `id` | AutoField | ID — clé primaire |
| `sort_order` | IntegerField | sort order — nul possible |
| `entry` | ParentalKey | entry — → `pulaar_pulaarentry` |
| `sense_number` | PositiveSmallIntegerField | n° du sens (facultatif) — nul possible |
| `language_code` | CharField(3) | langue (ISO 639-3) |
| `term` | CharField(300) | mot ou expression |
| `external_dictionary` | ForeignKey | dictionnaire externe — → `pulaar_pulaarexternaldictionary`; nul possible |
| `source` | ForeignKey | source — → `pulaar_pulaarsource` (PROTECT); nul possible |
| `is_validated` | BooleanField | vérifiée — défaut `False` |

**Contraintes d'unicité :** `uq_translation_entry_lang_term` (entry, language_code, term)

### `pulaar_pulaarproposal` — proposition

File de relecture des propositions du public. Jamais publiée directement.

| Champ | Type | Contraintes / rôle |
|---|---|---|
| `id` | AutoField | ID — clé primaire |
| `term_lemma` | CharField(200) | mot proposé |
| `definition_ff` | TextField | définition en pulaar — facultatif |
| `translation_fr` | CharField(300) | traduction en français (facultatif) — facultatif |
| `dialect` | ForeignKey | dialecte — → `pulaar_pulaardialect`; nul possible |
| `pos` | ForeignKey | classe grammaticale — → `pulaar_pulaarpos`; nul possible |
| `domain` | ForeignKey | domaine — → `pulaar_pulaardomain`; nul possible |
| `justification` | TextField | d'où vient ce mot ? — facultatif |
| `contributor_name` | CharField(120) | nom du contributeur — facultatif |
| `contributor_contact` | CharField(200) | contact du contributeur — facultatif |
| `proposed_by` | ForeignKey | proposed by — → `users_user`; nul possible |
| `status` | CharField(20) | statut — défaut `en_attente`; choix : `en_attente`, `valide`, `rejete` |
| `published_term` | ForeignKey | published term — → `pulaar_pulaarentry`; nul possible |
| `created_at` | DateTimeField | created at |

## 5. Données de départ (commande `seed_pulaar`, idempotente)

- **10 dialectes** : `ful`, `fuf`, `fuc`, `ffm`, `fue`, `fuh`, `fuq`, `fuv`, `fub`, `fui` (codes ISO 639-3 vérifiés).
- **10 classes grammaticales** : nom, verbe, adjectif, adverbe, pronom, conjonction, interjection, numéral, particule, à préciser (noms français seulement).
- **2 dictionnaires externes** : Wiktionnaire (français), Wiktionary (English).
- **22 entrées** issues de Wiktionary (CC BY-SA), rattachées à `ful`, sans définition en pulaar, avec leurs gloses françaises et anglaises enregistrées comme **traductions**.
- **Classes nominales : aucune** (à remplir depuis une source citée).

## 5 bis. Import par lots (migration 0003)

- **PulaarImportBatch** : source (PROTECT), nom du fichier, empreinte SHA-256, version du parseur, importé par, date, statut (`done`/`removed`), compteurs (entrées créées/ignorées, sens, exemples, variantes), notes (corrections appliquées).
- **PulaarEntryVariant** : entrée (cascade), forme, note ; unique (entrée, forme). Sert aux formes alternatives du mot vedette (« Aamde: Aamude »).
- **PulaarSense.origine** (migration 0014, SET_NULL, hors formulaire) : sens du livre que reprend une définition standard pan-dialectale. La fiche montre la définition standard avec le numéro du sens du livre, puis le texte du livre dessous, sous le nom de sa source (public : seulement si les droits de cette source sont établis). Les deux textes sont gardés. `sense_number` des exemples et des traductions = rang du sens **affiché** : une définition qui en reprend une autre ne compte pas. Même entrée, une seule reprise par sens : contrôlé par `verifier_dictionnaire`.
- **PulaarEntry.import_batch** : lot d'origine (SET_NULL) ; permet « Retirer le lot ».
- Import idempotent (clé dialecte + mot + classe + homonyme), entrées en `documented`, droits de la source forcés à `to_check`.
- **Aperçu équipe** : les entrées non publiques sont visibles des seuls comptes équipe (bandeau « Non public »), le public reçoit 404.

## 5 ter. Recherche et enrichissements (migrations 0004 et 0005, 2026-11-22)

- **Clés de recherche** (calculées à l'enregistrement et à l'import, remplies par la migration) : `PulaarEntry.search_key`, `PulaarEntryVariant.search_key`, `PulaarSense.text_key` = minuscules, sans accents, ɓ→b ɗ→d ƴ→y ŋ→ng. Fonction `slug.cle_recherche`.
- **Classement** (`recherche.py`) : mot exact, commence par, contient, forme variante, définition, traduction (plein texte plafonné à 300, écarté pour 1–2 lettres). Résultats paginés par 30 avec la raison affichée ; filtres variété et classe ; index alphabétique (`?lettre=`).
- **Champs facultatifs, rien d'affiché tant qu'ils sont vides** : `PulaarPronunciation` (API, variété), `PulaarAudio` (document Wagtail, locuteur, **public seulement si consentement coché**), `PulaarImage` (image Wagtail, légende, crédit, **public seulement si droits vérifiés**), `PulaarRelation` (synonyme, contraire, dérivé, même famille, pluriel, singulier, voir aussi ; affichée dans les deux sens, jamais vers une entrée non visible), et sur l'entrée : `origin` (hérité / emprunt / inconnu, choix du lexicographe), `origin_language`, `etymology`, `usage_note`.
- Stockage média Supabase : types audio (mp3, m4a, aac, ogg, wav, webm, flac) autorisés le 2026-11-22 (ils étaient refusés, y compris pour la version audio des articles) ; limite 10 Mo par fichier inchangée.

## 5 quater. Liens dans les définitions (migration 0006, 2026-11-26)

- `pulaar_pulaarsense` : `text_html` (définition avec liens `<a class="tc-lien" data-entry-id data-match data-homonyms data-alternatives>`, calculée à l'enregistrement, vide = pas encore calculée → texte brut) et `liens_version` (`liens-v1`, permet de tout refaire après un changement de règles).
- `pulaar_pulaarstopword` : mots sans lien. `forme`, `cle` (forme exacte), `mode` (`exclude` / `link`), `origine` (`auto` = fréquence, recréée à chaque recalcul complet ; `manual` = équipe, jamais écrasée), `occurrences`.
- `pulaar_pulaarmutation` : alternances d'initiales `(initiale_a, initiale_b, actif)`, désactivées par défaut.
- Code : `liens.py` (tokenisation, index, résolution, stockage), `signaux.py` (recalcul après validation de la transaction), commande `hypertextualiser`. Voir `PLAN_DICTIONNAIRE_PULAAR.md` §6 bis.
- **`liens-v3` (2026-12-13, sans migration)** : `pulaar_pulaarstopword` reçoit aussi des lignes automatiques par **mot vedette** (`note` = « mot courant : cité dans N définitions »), qui excluent toutes ses formes ; pronoms jamais liés ; renvois remplacés par leur cible ; première occurrence seulement sur la fiche (à l'affichage). Réglages : `LIENS_CIBLE_PART`, `LIENS_CIBLE_MIN`, `LIENS_CLASSES_SANS_LIEN`. `hypertextualiser` refait tout seul le calcul complet quand le préfixe de version change.

## 5 quinquies. Formes, renvois, contributions (migrations 0008 et 0009, 2026-12-05)

- `pulaar_pulaarentryvariant` : `kind` (`variant`, `plural`, `agreement`, `verbal` ; défaut `variant`), `noun_class` (→ classe nominale, facultatif). Le pluriel d'un nom est une forme de l'entrée singulier.
- `pulaar_pulaarentry` : statut `redirect` (renvoi) + `redirect_to` (→ entrée, `SET_NULL`). Un renvoi doit pointer vers une autre entrée (refusé sinon).
- `pulaar_pulaarproposal` : `plural_form`, `contenu` (JSON : sens, traductions, autres formes, classes nominales, API, locuteur, consentement, origine, étymologie, mots liés, usage, crédit/droits image), `audio_file`, `image_file` (dossier `propositions/<aléatoire>/`), `show_name`.
- Migration 0009 (données) : relations « pluriel » sûres → forme `plural` sur le singulier + entrée plurielle en renvoi. Voir `SPEC_FICHE_ET_CONTRIBUTION_PULAAR.md`.

## 5 sexies. Morphologie et conjugaison (migration 0012, 2026-12-05) — structure seule, tables vides

- `pulaar_pulaarvoice` (code unique, nom fr/ff, note), `pulaar_pulaarverbalextension` (marqueur, valeur fr/ff, dialecte, note ; unique dialecte + marqueur), `pulaar_pulaarroot` (racine, dialecte, note, source, localisation ; unique dialecte + forme).
- `pulaar_pulaarentry` : `root` (→ racine, SET_NULL), `voice` (→ voix), `extensions` (plusieurs extensions).
- `pulaar_pulaarconjugation` (Orderable, par entrée) : temps / aspect / mode (libellé de la source), voix, personne, forme, note, source + localisation.
- **Aucune donnée semée** : paradigmes, voix, extensions et racines viennent d'un linguiste et d'une source citée. Sur la fiche : ligne « Racine · Voix · Extensions » et tableau « Conjugaison » **masqués tant qu'ils sont vides**.
- Fiche : exemples et traductions portant un `sense_number` s'affichent **sous leur sens** ; sans numéro, dans les blocs « Exemples » / « Traductions » (avant le 2026-12-05 ils étaient tous groupés à part, malgré le champ).

## 6. État de ce qui était listé « pas encore modélisé » (revu le 2026-12-05 sur le code)

- Zone d'import : lots faits (`PulaarImportBatch`) ; la file de propositions sert de zone de relecture ; reste le texte brut conservé et le relecteur nominatif.
- Racines, extensions verbales, voix verbale, conjugaison : **structure faite** (§5 sexies), tables vides.
- Mutations consonantiques : `PulaarMutation` existe (§5 quater) mais c'est un **outil de liens** (paires d'initiales globales, désactivées), pas une description lexicale : ni série à trois degrés, ni dialecte, ni classe nominale, ni source en clé. Une forme mutée attestée se range comme forme de l'entrée (`PulaarEntryVariant`) ; une table des séries d'alternance ne sera créée que sur la base d'une source fournie par un linguiste.
- Relations entre entrées : faites (`PulaarRelation` : synonyme, contraire, dérivé, famille, pluriel, singulier, voir aussi). **Reste** : lien « variante dialectale » entre entrées de deux variétés.
- Origine du mot : faite (`origin`, `origin_language`, `etymology`, migration 0005).
- Import / export **LIFT** : en attente du format exact de la copie Webonary du propriétaire (LIFT de FieldWorks ou pages HTML) ; l'export ne sera construit qu'après un import validé.
