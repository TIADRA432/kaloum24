# Charte Orthographique et Dialectologique — Pulaar Pandialectal

> Référentiel normatif du module `kaloum24_v2.pandialectal`. Aucun secret dans ce document.
> Règles intangibles : **aucune fusion orthographique artificielle entre variétés**, conservation intégrale de la graphie originale en Unicode `NFC`, distinction stricte entre **variante orthographique documentée** et **erreur linguistique**.

---

## 1. Organisation dialectale et variétés enregistrées

Chaque variété est identifiée par son code **ISO 639-3** dans la table dynamique `pdl_ling_variety` (aucune énumération figée dans le schéma SQL) :

| Code ISO 639-3 | Variété | Statut dans le parcours | Norme orthographique de référence | Traits morphosyntaxiques distinctifs clés |
|---|---|---|---|---|
| **`fuc`** | **Pulaar du Fuuta Tooro** (Sénégal, Mauritanie, Gambie, Mali occ.) | **Variété principale active** (Niveaux 1 à 5) | **SN-2005** — Décret sénégalais n° 71-566 (21/05/1971) & **Décret n° 2005-988 du 21 octobre 2005** (*JO* n° 6280) ; normes ILN Mauritanie | 21–22 classes nominales ; infinitifs `-de / -ude` (actif), `-aade` (moyen), `-eede` (passif) ; déterminant défini postposé non nasalisé (*lekki ki, ndiyam ɗam*) ; nasale labiale finale `-m` (*ndiyam, kosam, ɗum*) ; **mutation consonantique initiale du verbe obligatoire au pluriel et en inversion** (*o yahii → ɓe njahii*, *ko aan njah-ɗaa*). |
| **`fuf`** | **Pular du Fuuta Jaloo** (Guinée, Guinée-Bissau, Sierra Leone) | **Module Comparer** dès la fin du Niveau 1 (et futur Parcours actif 2) | **GN-POST-1989** — Alphabet harmonisé guinéen IRLA / MEN (`ɓ, ɗ, ŋ, ñ, ƴ`) | ~24 classes (dont diminutifs `ngel / kun`, pl. `koy`, augm. `ngii`) ; infinitifs en **`-ugol / -agol / -egol`** ; déterminants définis nasalisés (*gorko on, lekki kin, ndiyan ɗan*) ; nasale finale `-n` (*ndiyan, kosan, ɗun*) ; statif en `no` (*no ɓuuɓi*) ; négation accomplie active `-aali` ; **neutralisation de la mutation initiale du verbe conjugué au pluriel** (*o yahii / ɓe yahii*). |
| **`ffm`** | **Fulfulde du Maasina** (Mali central — Delta intérieur du Niger) | **Module Comparer** (à partir du Niveau 3 / A2) | **ML-DNAFLA** — Conventions DNAFLA / AMALAN (Mali) | 22 classes (Breedveld 1995) ; nasale finale `-m` conservée (*ndiyam ɗam*) ; marqueur statif `ana` (*ana ɓuuɓi*) ; mutation verbale plurielle active. |
| **`fub`** | **Fulfulde de l’Adamawa** (Cameroun septentrional, Nigéria oriental, Tchad) | **Module Comparer** (Niveaux 4–5) | **CM-BAMAKO** — Alphabet harmonisé Bamako 1966 / pratiques scientifiques Cameroun | 24–25 classes incluant l’augmentatif singulier `nga`, l’augmentatif pluriel `ko` et le diminutif péjoratif `ngum` ; infinitifs en `-go / -ugo` (*yahugo*). |
| **`fuh` / `fuv`** | **Fulfulde du Niger** (occidental `fuh` / central-oriental `fuv`) | **En option** (conditionné à la validation comité et aux ressources audio) | **NE-NIAMEY-1978** — Conventions INDRAP / Niamey 1978 | Maintien de la mutation verbale plurielle ; lexique et emprunts aréolaires sahéliens propres (contact zarma/haoussa/tamasheq). |

---

## 2. Alphabet latin peul, normalisation Unicode et saisie

### 2.1. Caractères spéciaux obligatoires
L’intégralité de la chaîne technique (PostgreSQL UTF-8, Python `orthography.py`, ES Module `pulaar-core.mjs`, polices embarquées **Charis SIL** et **Noto Sans**, ruban clavier mobile/web) prend en charge :
- Minuscules : **`ɓ` (`U+0253`), `ɗ` (`U+0257`), `ŋ` (`U+014B`), `ñ` (`U+00F1`), `ƴ` (`U+01B4`), `'` (`U+0027`, attaque/occlusive glottale)** ;
- Majuscules : **`Ɓ` (`U+0181`), `Ɗ` (`U+018A`), `Ŋ` (`U+014A`), `Ñ` (`U+00D1`), `Ƴ` (`U+01B3`)** ;
- Voyelles brèves (`a, e, i, o, u`) et **voyelles longues notées par redoublement** (`aa, ee, ii, oo, uu`) ;
- Consonnes géminées (`bb, cc, dd, ɗɗ, gg, jj, kk, ll, mm, nn, ññ, ŋŋ, pp, rr, ss, tt, yy, ƴƴ, ɓɓ`) et **prénasalisées** (`mb, nd, nj, ng`).

### 2.2. Règles de normalisation technique non destructives
1. Toute chaîne stockée ou évaluée passe par `unicodedata.normalize("NFC", texte)` afin d’éliminer les divergences invisibles entre `ñ` précomposé (`U+00F1`) et `n + ◌̃` décomposé (`U+006E U+0303`).
2. Les apostrophes typographiques courbes ou modificatrices (`’`, `‘`, `ʼ`, `` ` ``) sont unifiées vers `'` (`U+0027`) sans jamais être supprimées lorsqu’elles notent l’occlusive glottale phonémique (ex. *ko'e* « têtes », *na'i* « vaches », *yi'ude* « voir »).
3. La clé de recherche tolérante (`tolerant_search_key` : `ɓ→b, ɗ→d, ƴ→y, ŋ→ng, ñ→ny`) sert **exclusivement** à l’index de recherche pour les claviers non équipés ; elle n’écrase **jamais** `canonical_form`.

---

## 3. Matrice de décision : Variante orthographique vs Erreur linguistique

Le moteur `evaluer_saisie_pulaar` (`orthography.py` & `pulaar-core.mjs`) applique quatre verdicts distincts :

| Verdict | Définition précise | Exemple concret (cible `fuc` : *ñalawma* / *ndiyam* / *ɓuri*) | Effet FSRS & UX |
|---|---|---|---|
| **`EXACT`** | Correspondance exacte (en NFC) avec la graphie canonique de la variété active. | Saisie `ñalawma` pour *ñalawma*. | Réussite pleine (`score = 1.0`, grade FSRS `4` en rappel libre au 1er essai). |
| **`ORTHO_VARIANT`** | Variante répertoriée dans `pdl_ling_orthographic_variant` avec `accept_without_penalty = True` (graphie pré-2005 `ny` ou variante sous-régionale légitime). | Saisie `nyalawma` pour *ñalawma* (ou variante locale Podor/Matam documentée). | **Acceptée sans pénalité** (`score = 1.0`), bandeau pédagogique affichant la norme officielle `SN-2005` (*ñalawma*). |
| **`NEAR_MISS`** | (a) Omission d’un crochet, d’une longueur vocalique ou d’une géminée **au 1er essai** sur un exercice ne ciblant pas cette paire minimale ; ou (b) saisie d’un cognat d’une autre variété peule (`accept_without_penalty = False`, ex. `ndiyan` guinéen dans une dictée `fuc`). | Saisie `dadol` pour *ɗaɗol* au 1er essai ; ou saisie `ndiyan` au lieu de `ndiyam` au 1er essai. | **Invite d’autocorrection immédiate** sans compter d’erreur définitive ; si corrigé au 2e jet → `NEAR_MISS_RETRY_OK` (grade FSRS `2 = Hard`, zéro perte de stabilité). |
| **`LINGUISTIC_ERROR`** | (a) Confusion sur une paire minimale phonémique explicitement évaluée (`cible_phonologique = "hooked_consonant"` ou `"vowel_length"`) ; (b) échec persistant au 2e essai ; (c) faute d’accord de classe, de mutation initiale ou de suffixe verbal. | Saisie `buri` (« dépasser/être supérieur » attendu : *ɓuri*) dans un test de contraste `b/ɓ` ; ou `laawol nde` au lieu de `laawol ngol` ; ou `ɓe yahii` au lieu de `ɓe njahii` en `fuc`. | Échec pédagogique (`score = 0.0`, grade FSRS `1 = Again`, plafonné à **une seule baisse de stabilité par session** + affichage de la règle précise). |

---

## 4. Références bibliographiques et réglementaires de la charte

- République du Sénégal, **Décret n° 71-566 du 21 mai 1971** et **Décret n° 2005-988 du 21 octobre 2005** relatif à l’orthographe et la séparation des mots en pulaar (*Journal officiel* n° 6280 du 27 mai 2006).
- Yéro Sylla, *Grammaire moderne du pulaar*, Nouvelles Éditions Africaines, Dakar, 1982 ; *Syntaxe peule*, L’Harmattan, 1993.
- Carole Paradis, *Lexical Phonology and Morphology: The Nominal Classes in Fula*, Garland Publishing, New York, 1992.
- Abdourahmane Diallo, *Grammaire descriptive du pular du Fuuta Jaloo*, Peter Lang, 2000 ; *Précis de grammaire et de lexique du peul du Fouta Djallon*, ILCAA, Tokyo, 2015.
- Mamadou Saliou Diallo, *La suffixation verbale en pular (peul du Fouta-Djallon)*, Thèse de doctorat d’État, Université Mohammed V, Rabat, 1992.
- Janneke O. Breedveld, *Form and Meaning in Fulfulde: A Morphophonemic Study of Maasinankoore*, CNWS, Leyde, 1995.
- D. W. Arnott, *The Nominal and Verbal Systems of Fula*, Oxford University Press, 1970.
- Christiane Seydou (dir.), *Dictionnaire pluridialectal des racines verbales du peul : peul-français-anglais*, Karthala / ACCT, Paris, 1998.
