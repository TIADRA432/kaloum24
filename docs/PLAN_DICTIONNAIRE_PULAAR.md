# Plan — Dictionnaire monolingue Pulaar (logique d'abord)

> Rédigé le 2026-11-22 à la demande du propriétaire. Références fournies par lui : `dictionnaire-pulaar-erd.mermaid` (schéma v5, 9 tables) et `v6_proposition_delta.sql` (proposition v6 du 21/11/2026, 21 tables, **non appliquée**).
> Principe fixé par le propriétaire : **la logique et les règles d'abord, les données ensuite.** Perdre les 22 termes actuels n'est pas un problème ; un modèle qui ne tient pas les bonnes règles en est un.

## 1. Cible (les décisions D1–D4 de la v6, reprises telles quelles)

- **D1** Le Pulaar est la base : une entrée n'est « validée » que si elle a une définition **en Pulaar**.
- **D2** Les autres langues sont des **mots de traduction**, jamais des définitions. Chaque traduction peut pointer vers un dictionnaire externe (Wiktionnaire / Wiktionary ou autre) par une adresse **construite à l'affichage** (`modèle avec {term}` + mot encodé). Aucune URL de mot stockée en dur.
- **D3** Sources premières multiples : la provenance est portée **par définition et par exemple** (source + localisation : page, n° d'entrée), pas seulement par terme. Chaque source a un **statut des droits** (par défaut « à vérifier »).
- **D4** Tout ce qui vient d'un fichier, d'un texte ou d'une IA entre par une **zone d'import**. L'IA propose, **un humain nommé valide**. Rien n'écrit directement dans le dictionnaire.

## 2. Évaluation de l'existant (app `pulaar`, 1 migration)

| Sujet | Aujourd'hui | Écart avec la cible |
|---|---|---|
| Entrée | `PulaarTerm` : lemme, classe grammaticale en texte libre, domaine, source unique, statut documenté/validé | Pas de dialecte, pas d'indice d'homonyme (deux mots écrits pareil fusionnent), pas de numéro de sens, classe grammaticale non contrôlée |
| Définition | `PulaarDefinition` : champ `lang` (ff/fr/en) | **Contredit D1/D2** : le français y est une définition. Pas de source ni de localisation par définition |
| Traductions | aucune table | à créer |
| Dictionnaires externes | aucun | à créer |
| Sources | `PulaarSource` : nom, lien, licence, méthode ; `PROTECT` | pas de statut de droits ; la licence est un texte libre |
| Import / IA | `PulaarProposal` (file de modération, une seule définition ff + fr) | pas de lot d'import, pas de texte brut conservé, pas d'auteur « IA / parseur / humain », pas de relecteur nominatif obligatoire |
| Règle « validé ⇒ définition Pulaar » | absente | à imposer |
| Morphologie | absente | racines, classes nominales, mutations consonantiques, extensions verbales, voix : à modéliser, **à remplir par un linguiste** |
| Relations / variantes | absentes | synonymes, dérivés, variantes dialectales |
| Exemples | absents | à créer, avec source |

Ce qui dépend de l'ancien modèle et sera touché : `mot_du_jour` (accueil), `sitemaps.py`, vues et gabarits `/pulaar/`, `wagtail_hooks.py`, `forms.py` (proposer un mot), `seed_pulaar` + `data/wiktionary.json`, les tests `pulaar/tests.py` et ceux de l'accueil.

## 3. Standards à suivre (ne rien inventer)

| Besoin | Standard | Usage prévu |
|---|---|---|
| Échange avec Webonary / FLEx (SIL) | **LIFT** (Lexicon Interchange FormaT, XML) | **Import** de dictionnaires publiés par leurs auteurs → zone d'import ; export LIFT |
| Publication / archivage scientifique | **TEI Lex-0** (sous-ensemble de TEI Dictionaries) | export optionnel, plus tard |
| Modèle conceptuel de l'entrée | **LMF (ISO 24613)** / **OntoLex-Lemon** (W3C) | inspiration : entrée lexicale → formes → sens ; pas d'implémentation RDF |
| Codes de langue et dialecte | **ISO 639-3** (`fuf` Pular de Guinée, `fra`, `eng`, `wol`…), étiquettes **BCP 47** pour l'affichage (`ff`, `fr`) | tables `Dialect`, traductions |
| Texte | Unicode **NFC** ; vraies lettres ɓ ɗ ŋ ƴ ; recherche tolérante (`ɗ→d`) déjà en place | normalisation à l'enregistrement |

À vérifier avec le propriétaire avant de coder : la liste exacte des étiquettes de dialecte (la v6 utilise `fuf-GN`) ; les codes sont ceux de l'ISO, le suffixe pays est une convention du projet.

Réserve : je n'ai pas relu les spécifications officielles dans cette session ; elles seront relues et citées dans le code avant l'import LIFT.

## 4. Modèle cible (Django, en s'appuyant sur la v6 — pas de SQL brut sur Supabase)

Le SQL v6 suppose des tables `lemmas`, `definitions`… Appliqué tel quel sur la base du site, il casserait les migrations Django. On **porte les règles** en modèles Django.

1. `Dialect` (code, nom, pays) — une ligne par variété ; aucune valeur inventée.
2. `PartOfSpeech` (code, nom français, nom Pulaar, verbal oui/non) — table, pas du texte libre.
3. `Entry` (ex-`PulaarTerm`) : `lemma`, `dialect`, `pos`, `homonym_index`, domaine, `status` (brouillon → documenté → validé), unicité `(dialect, lemma, pos, homonym_index)`.
4. `Sense` (ex-`PulaarDefinition`) : `entry`, `sense_number`, texte **Pulaar uniquement**, `source`, `source_locator`.
5. `Example` : rattaché à un sens, texte Pulaar + traduction facultative, source + localisation.
6. `Translation` : `entry` (et sens facultatif), langue ISO 639-3, mot, `external_dictionary` facultatif, source, `is_validated`. Unicité `(entry, langue, mot)`.
7. `ExternalDictionary` : code, nom, langue, `url_template` contenant `{term}`. **Liste blanche de domaines `https`** ; lien rendu avec le mot encodé, `rel="noopener nofollow"`.
8. `Source` : + `rights_status` (domaine public / autorisation accordée / en attente / à vérifier / restreint) + note. **Une source non « publiable » n'alimente pas l'affichage public.**
9. Import : `ImportBatch` (source, fichier, empreinte SHA-256, version du parseur, importé par) et `StagingEntry` (texte brut intact, JSON analysé, `proposed_by` = `parser:` / `ai:<modèle>` / `human:<nom>`, statut en attente / accepté / rejeté / fusionné, relecteur et date obligatoires dès que le statut change, note obligatoire si rejet). Remplace `PulaarProposal` (la page « proposer un mot » alimente cette file).
10. Plus tard (phase 5, structure seulement) : `Root`, `NounClass`, `VerbalExtension`, `MutationRule`, `EntryRelation`, `DialectalVariant`.

Règles imposées (en code + tests, car SQLite en test ne sait pas faire de déclencheurs) :
- une entrée ne passe à « validée » que si elle a au moins un sens en Pulaar ;
- on ne supprime pas le dernier sens d'une entrée validée ;
- un sens, un exemple ou une traduction sans source est refusé à l'enregistrement par un import ;
- une proposition « IA » ne peut être acceptée sans relecteur humain nominatif ;
- commande `verifier_dictionnaire` : liste les violations (entrées validées sans sens, sources sans droits clairs utilisées en public…). Lancée aux tests et en production.

## 5. Phases (une à la fois, comme pour le reste du backlog)

| Phase | Contenu | Besoin du propriétaire |
|---|---|---|
| **P0 — Cadrage** | Valider ce plan, la liste des dialectes, la liste des classes grammaticales, le rôle « relecteur » (qui valide ?), la politique de droits | **ses réponses (§6)** |
| **P1 — Noyau** | `Dialect`, `PartOfSpeech`, `Entry`, `Sense`, `Example`, `Source` + droits ; migrations propres (l'ancien modèle est remplacé, les 22 termes sont re-semés avec leur source) ; admin Wagtail ; adaptation de `/pulaar/`, accueil, sitemap, mot du jour (qui ne propose que des entrées **avec définition Pulaar**) ; tests | — |
| **P2 — Traductions** | `Translation` + `ExternalDictionary` + affichage des liens ; Wiktionnaire fr/en comme premiers dictionnaires externes | choix des dictionnaires externes |
| **P3 — Zone d'import** | `ImportBatch` / `StagingEntry`, écran de relecture dans Wagtail (accepter / fusionner / rejeter avec note), la page « proposer un mot » branchée dessus, `verifier_dictionnaire` | — |
| **P4 — Interchange** | Import **LIFT** (vers la zone d'import), export LIFT/CSV, API JSON en lecture seule | accord du propriétaire d'un dictionnaire avant tout import (Webonary : on prend un export que l'auteur publie, on ne moissonne pas) |
| **P5 — Morphologie** | Structure des racines, classes nominales, mutations, extensions verbales, relations, variantes | un **linguiste** : le modèle est prêt, le contenu vient de lui |
| **P6 — Interface de travail** | File « mots à définir en Pulaar » (entrées sans sens), tableau de bord de couverture (entrées / définies / validées / traduites), recherche par dialecte | — |

Chaque phase : modèle → tests → déploiement → vérification en production → mise à jour du HANDOFF.

## 6. Décisions attendues du propriétaire (P0)

1. **Dialectes** : quelles variétés au lancement ? (Fuuta Jaloo seul, ou aussi Fuuta Tooro, etc.) et les codes à utiliser.
2. **Classes grammaticales** : liste de départ en Pulaar et en français (je ne la remplis pas de mémoire).
3. **Qui valide ?** Rôle « Lexicographes Pulaar » existant : est-ce le seul groupe habilité à passer une entrée en « validée » ?
4. **Droits** : par défaut « à vérifier » = rien d'affiché publiquement tant que la source n'est pas passée à « autorisation accordée » ou « domaine public » ? (recommandé : oui)
5. **Dictionnaires externes** de départ pour les traductions (recommandé : Wiktionnaire fr, Wiktionary en) et langues de traduction à proposer.
6. **Source de référence** : quel dictionnaire sur Webonary exactement (nom ou lien) et son auteur, pour demander l'autorisation de réutilisation avant tout import.
7. **Reprise de l'existant** : confirmation qu'on repart propre (les 22 termes actuels sont re-semés avec leur source Wiktionnaire, rien de plus).

### Réponses du propriétaire (2026-11-22) — décisions prises

1. **Dialectes** : tous, Fuuta Jaloo (`fuf`) en premier, puis les autres dont Fuuta Tooro (`fuc`). Vision « dictionnaire universel » : macro-code `ful` + sous-code ISO 639-3 par entrée.
2. **Classes nominales** : une vingtaine (~24–26), à remplir depuis une source citée, jamais de mémoire.
3. **Validation** : le propriétaire valide en tant que lexicographe ; règles légères (seule règle dure : pas de « validé » sans définition en pulaar).
4. **Droits** : « à vérifier » par défaut ; rien de public tant que la source n'est pas autorisée.
5. **Dictionnaires externes** : Wiktionnaire fr, Wiktionary en.
6. **Source de référence** : Webonary https://www.webonary.org/pular/en/ (le site bloque les robots ; le propriétaire dispose d'une copie locale).
7. **Reprise** : les 22 anciens termes peuvent être abandonnés.

### État d'avancement (2026-11-22)

- **P1 (modèle) et P2 (vues, recherche, liens externes) : faits et en production.**
- **Import Abuu Sih** (« Saggitorde Mawnde », don de l'auteur) : page d'admin « Importer un lot (dictionnaire) », nettoyage déterministe du mot vedette (version `v6-nettoyage-1`), 10 lots ≈ 16 100 entrées, statut « documentée », source en droits « à vérifier » (forcé côté serveur), invisible au public, aperçu réservé à l'équipe, retrait d'un lot en un clic. Les données ne sont jamais dans le dépôt public.
- **Bloquant avant ouverture publique** : autorisation écrite d'Abuu Sih (remise orale seulement).
- À confirmer : dialecte `fuc` (hypothèse), classes grammaticales (déduites par Gemini).

### Contrôle qualité de l'import Abuu Sih (2026-11-22, en production, mis en attente par le propriétaire)

16 099 entrées, 17 361 sens, 1 159 variantes, 265 exemples. Cas douteux restants (non corrigés, à reprendre plus tard avec un lexicographe) :
- 48 mots vedettes contenant un espace : variantes collées (« Caakgol caakagol », « Hinnee Hinney ») ou vraies expressions (« Fendere weɗere ») — indécidable sans lecture humaine ;
- 24 mots avec majuscule interne ; défauts d'extraction isolés (« Copoƴƴ i », « turulle (ɗee) », « Boro - boro ») ;
- 91 définitions commençant par « ( » ; 13 définitions de moins de 8 caractères ;
- 810 entrées en classe « à préciser » ; 7 564 sans classe nominale (normal) ;
- les entrées d'une ou deux lettres (ƴ, Nj, Ng, Mb, Aa…) sont les lettres de l'alphabet : légitimes.
Reprise possible : sortir ces listes pour relecture, ajuster `importer.py` (version du parseur), retirer le lot et le réimporter.

## 6 bis. Liens automatiques dans les définitions (faisabilité mesurée le 2026-11-26)

**Demande** : transformer chaque mot d'une définition qui est lui-même une entrée en lien cliquable (lemmatisation, flexions, alternances de consonnes initiales, homonymes, mots-outils, résultat pré-calculé).

**Mesures sur les 17 361 définitions en production** (lecture seule, SQL) :

| Mesure | Résultat |
|---|---|
| Mots dans les définitions | 115 114 occurrences, 19 892 formes distinctes |
| Correspondance exacte avec un lemme ou une variante (autre entrée) | **63 %** des occurrences (59 154 avec ≥ 3 lettres) |
| … dont 15 mots seulement (*ina, ko, e, huunde, noon, mum, no, neɗɗo, goɗɗo, mbaydi…*) | 16 600 liens : du bruit, pas de l'aide |
| Après retrait des mots présents plus de 500 fois (25 mots) | 38 357 liens, **91 % des définitions** ont au moins un lien |
| Occurrences sans correspondance exacte | 35 % (14 343 formes distinctes) : surtout des formes conjuguées ou fléchies (*waɗa, tawi, wayi, njamɗe…*) |
| Retrouvées en ignorant ɓ ɗ ŋ ƴ (*ƴettude* → *Yettude*) | 912 occurrences seulement (1,5 %), avec risque de faux liens (*ɓe* ≠ *be*) |
| Retrouvées par alternance d'initiale (g/w, h/k, w/b… testées comme hypothèses) | de 2 à 666 occurrences par paire, **mais la plupart sont des faux rapprochements** (*waɗa* → *gaɗa*) |

**Ce qui est livré (fiable)** : tokenisation Unicode qui conserve ponctuation, espaces, lettres spéciales, Adlam ; correspondance **exacte** (casse ignorée) sur lemmes et formes variantes ; homonymes (lien principal = même variété puis plus petit n° d'homonyme, les autres dans `data-alternatives`, liste au survol/clavier) ; jamais d'auto-lien ; un lien par cible et par définition ; mots-outils : exclusion **automatique par fréquence** (statistique, aucun jugement de grammaire) + liste modifiable par l'équipe (« ne pas lier » / « toujours lier ») ; résultat stocké dans `PulaarSense.text_html`, recalculé par signaux (nouveau mot, mot supprimé, variante, définition modifiée, changement de droits d'une source) ; commande `hypertextualiser` (rattrapage, `--tout`, `--simuler`) exécutée à chaque déploiement.

**Règle de visibilité (essentielle)** : une définition d'une entrée *publique* ne pointe que vers des entrées *publiques* ; sinon le public verrait des liens vers des pages en 404 et la liste des mots non publics. Un changement de droits d'une source recalcule tout.

**Ce qui n'est PAS livré, et pourquoi** :
- **Lemmatisation des flexions** (pluriels, conjugaisons, extensions verbales) : elle demande des paradigmes validés (classes nominales, conjugaisons, suffixes) qui n'existent pas dans la base ; les deviner créerait des liens faux sans qu'on s'en aperçoive. Les entrées verbales sont à l'infinitif (*waɗde*), les définitions emploient des formes conjuguées (*waɗa*).
- **Alternances de consonnes** : le mécanisme existe (table « Alternances de consonnes », paires désactivées, jamais pré-remplies) mais, sans la classe nominale du mot, une alternance seule donne trop de faux rapprochements. À activer paire par paire, après `hypertextualiser --rapport --paires g:w` et validation par un lexicographe.
- **Rapprochement sans lettres spéciales** : prévu (`LIENS_APPROX`), désactivé par défaut.
- **Expressions à plusieurs mots** (48 entrées) : non liables mot à mot.
- Les exemples et les traductions ne sont pas hypertextualisés (extension possible).

**Mise à jour du 2026-12-02 — règles verbales et formes fléchies (en production)** :
- *Règles de terminaison proposées* (R1 -ee → +de ; R2 -i et R3 -a → -de/-ude ; R4 -aa et R5 -noo → -de/-ude), issues d'un travail du propriétaire avec une IA, **à valider par un lexicographe**. Elles ne lient une forme que si le verbe candidat **existe** dans le dictionnaire et qu'il est **unique** (sinon rien : *woni* → *wonde* ou *wonude* reste ambigu). Lien marqué `data-match="flexion"` (trait en tirets). Interrupteur : réglage `LIENS_FLEXIONS`. Mesure : environ 9 200 occurrences retrouvables avant branchement ; 5 650 liens créés en production.
- *Table « Formes fléchies (liens) »* (`PulaarFormeFlechie`, menu Dictionnaire Pulaar) : correspondances explicites forme → entrée, ne modifie jamais le mot vedette ni les variantes de la source. 35 lignes importées du fichier `formes_frequentes_sans_entree_complete-v2.csv` (propriétaire) ; 5 248 liens. Un changement de la table recalcule les définitions au prochain déploiement (version `liens-v2.<n>`).
- *Non rattachées* : 7 cibles du fichier n'existent pas dans le dictionnaire (*wiyireede, soowireede, waɗeede, gollaade, heltaade, gooto, newuya*) ; *waɗa* et *waɗi* sont gérées par la règle (deux homonymes *Waɗde*, le n° 1 est le lien principal). 15 mots sont à créer (*innde, gootel, ngel, ngal, ƴettude, heen, kuutorgal, reedu, junngo, laawol, ngol, kosam, ngaska, ngesa, kaalis*). *ƴettude* ≠ *Yettude* (paire minimale) : ne pas fusionner.
- À relire : *gollude → gollaade*, *wayino → wayde*, *ngonaaka → ngonka*, *gootol → gooto*, *tokosere → tokosel*, *comcol → comci* (formes dont la correspondance est moins sûre).

- *Entrées créées le 2026-12-02* : *innde, gootel, ngel, ngal, ƴettude* (variété `fuf`, statut « validée »). Définitions proposées avec l'aide d'une IA, reprises mot pour mot et validées par le propriétaire ; source « Rédaction Kaloum24 » aux droits « à vérifier » (donc non publiques tant que les droits ne sont pas fixés). Classe grammaticale « à préciser » pour *gootel, ngel, ngal*. *ƴettude* (`yettude-2`) est distinct de *Yettude*.
- *CSV v3 (2026-12-02)* : ajout à la table des formes fléchies de *wiyiree → wiyeede* et de *waɗa, waɗi, waɗee → waɗde* (deux entrées homonymes : le lecteur choisit). Restent « à créer » (définition à fournir par le propriétaire) : heen, kuutorgal, reedu, junngo, laawol, ngol, kosam, ngaska, ngesa, kaalis, newuya, gooto, soowireede, heltaade, gollaade.
- *15 entrées créées le 2026-12-02 (ids 16127–16141)* : heen, kuutorgal, reedu, junngo, laawol, ngol, kosam, ngaska, ngesa, kaalis, newuya, gooto, soowireede, heltaade, gollaade. Définitions rédigées avec une IA, validées telles quelles par le propriétaire (sans relecture détaillée : points à revoir signalés pour *ngesa, soowireede, heltaade, gollaade*). Source non publique ; classe « à préciser » pour heen, ngol, gooto. Formes ajoutées à la table : gootol, gollude, heltaande, soowiree, newuyaaji. Version des liens `liens-v2.47.16141`, aucune définition publique avec lien.

**Relations pluriel / dérivé (2026-12-04, données en base, aucun code modifié)** — la source (Abuu Sih) annonce elle-même ces liens dans ses définitions : « *innde keewal X* » (mot pluriel de X) et « *innde heltaande | mawninaande | fuuynaande | famɗinaande X* » (mot dérivé de X). Rien n'est deviné de la grammaire : on a extrait ces formules.
- *Créées* : **255 liens pluriel** (singulier → pluriel : *Gorko → Worɓe*, *Debbo → Rewɓe*, *Nagge → Na'i*…) et **51 liens dérivé**, chacun avec en note la définition de la source qui l'atteste. Conditions : définition « propre » (la formule est suivie d'une virgule, d'un point ou de la fin), le mot X correspond à **une seule** entrée, et pour les pluriels la classe nominale du pluriel est ɗee / ɗii / ɓee et celle du singulier n'en est pas une (contrôle de cohérence tiré des données : paires ɗee↔ndee/ngal, ɗii↔ngol/nduu/nguu, ɓee↔oo…).
- *Laissées de côté (≈ 125 pluriels, ≈ 30 dérivés)* à faire relire : le mot cité n'est pas dans le dictionnaire (ex. *wahre, caringal*, ≈ 20 fois *keltangal* dont le sens de la formule n'est pas établi), ou plusieurs homonymes (*ko, puccu, falo, tiimde*), ou la formule est suivie d'autres mots (*innde keewal lekki ɓulɓi* : pluriel d'un mot précis, pas de *lekki*), ou classes incohérentes. Affichage réservé aux entrées visibles ; la file « Sans lien vers un autre mot » du tableau de bord les liste.
- La nature exacte de *heltaande, mawninaande, fuuynaande, famɗinaande* n'est pas interprétée : le lien est « mot dérivé » et la note cite la source.

**Règles v3 (2026-12-13) : adaptées du Manuel de style de Wikipédia (« pas de surliage »)** — `liens-v3`, recalcul complet automatique au déploiement.
- *Constat en production avant* : 59 098 liens, 3,2 par définition, 97 % des définitions liées. **50 mots reçoivent 32 % des liens** (*wiyeede* 1 605 définitions, *innde* 1 457, *wonde* 1 112, *waɗde* 938, *tawde*, *wayde*, *nder*, *walla*, pronoms *nde, ɗum, ndi*…). Le seuil v2 comptait les **formes** (≥ 500) : *wiyetee, wiyee, wiyaa…* restaient chacune sous le seuil alors que *wiyeede* était liée partout. 453 liens visaient un renvoi (redirection 301 à suivre).
- *Appliqué* : (1) **mots compris de tous** : un mot vedette cité dans au moins 1 % des définitions, toutes formes confondues, n'est plus lié (`LIENS_CIBLE_PART` = 0,01, plancher `LIENS_CIBLE_MIN` = 50 ; ligne automatique « mot courant : cité dans N définitions » dans *Mots sans lien*) ; (2) **mots-outils** : pas de lien vers une classe de `LIENS_CLASSES_SANS_LIEN` (pronoms), et un mot dont une lecture possible est un mot-outil ou un mot courant reste en texte ; (3) **une fois par fiche** : seule la première occurrence d'un mot sur la fiche est un lien (`liens.premiere_occurrence`, à l'affichage ; le stockage reste par définition) ; (4) **renvois** : le lien va directement au singulier ; (5) l'équipe garde la main : « toujours lier » / « ne pas lier » sur un mot vedette vaut pour toutes ses formes.
- *Mesuré en production après déploiement (2026-12-14)* : **38 279 liens** (−35 %), 2,1 par définition, 16 338 / 18 346 définitions (89 %) gardent au moins un lien ; 0 lien vers un pronom ou un renvoi ; 67 lignes automatiques dans *Mots sans lien* (44 mots courants, seuil 184 définitions, en tête *Ena* 4 919, *Wiyeede* 1 605, *Waɗde* 938 ; 23 formes très fréquentes) ; le mot encore lié le plus cité l'est dans 175 définitions. Calcul complet au build : 11 s.
- *Non appliqué, volontairement* : « seulement les noms ». C'est une règle d'encyclopédie ; dans un dictionnaire monolingue, un verbe peu courant est justement ce que le lecteur vient chercher (le Wiktionnaire lie les verbes de ses définitions). Les verbes très courants sortent déjà par la règle (1). Réversible : ajouter `verbe` à `LIENS_CLASSES_SANS_LIEN`. Pas non plus de règle « pas de lien vers une fiche sans définition » : 3 liens concernés, et Wikipédia accepte les liens vers les ébauches.
- *À trancher par l'équipe* : *ekn* (129 définitions, classe « à préciser ») ressemble à une abréviation ; si c'en est une, la mettre en « ne pas lier ».

**Pour monter en précision plus tard** : (1) remplir la classe nominale des noms, (2) fournir à la base les paires singulier/pluriel (relations « pluriel » / « singulier » déjà prévues), (3) valider un tableau de suffixes verbaux avec la source citée. Chaque règle validée alimente le palier suivant sans toucher au reste.

## 6 ter. Intégration de la terminologie pédagogique bilingue Lecture Pour Tous (2026-12-04)

**Demande du propriétaire** : fichier PDF envoyé sans autre consigne que « tu intègres sans équivoque » ce qui peut servir au dictionnaire Pulaar.

**Document source** : « Terminologie bilingue de l'enseignement-apprentissage de la lecture initiale » (Pulaar-Français), Ministère de l'Éducation nationale de Guinée, programme « Lecture Pour Tous » (USAID), 2020. Licence déclarée dans le document : CC BY 3.0 IGO. 37 pages, tableau à trois colonnes (terme français, glose Pulaar, exemple Pulaar).

**Nouvelle source créée** : `PulaarSource` id **4**, droits forcés à **« à vérifier »** côté serveur (convention déjà en place pour tout import, quelle que soit la licence déclarée dans le document) — note détaillée en base citant la licence réelle (CC BY 3.0 IGO) pour vérification manuelle ultérieure par le propriétaire.

**Extraction et validation (avant tout écrit en base)** :
- 1 046 triplets (terme français / glose Pulaar / exemple Pulaar / page) extraits du PDF, avec correction de 10 erreurs de découpage trouvées lors de l'auto-contrôle (termes coupés entre deux lignes de tableau, champs mal répartis).
- **Validation finale à 100 %** : chaque triplet reconstitué a été vérifié par recherche de sous-chaîne (espaces normalisés) dans le texte brut réellement extrait du PDF — 0 écart sur les 1 046 enregistrements avant toute écriture en base.

**Rapprochement avec le dictionnaire existant** (par la même normalisation de recherche que le site, `cle_recherche()`, relue dans `slug.py`) :
- **392 enregistrements** correspondent à une entrée Pulaar déjà existante (parmi les 16 100+ entrées en base) → **enrichis**.
- **637 enregistrements** ne correspondent à aucune entrée existante → candidats à une nouvelle entrée, **non créés** : une entrée Pulaar exige une définition rédigée en Pulaar (règle D1), que ce document pédagogique ne fournit pas (il ne donne qu'un terme français + une glose/exemple, pas une définition lexicographique).
- **17 cas de collision d'homonymes** résolus (la normalisation du site fait ɓ→b, ɗ→d : des mots distincts comme *Baaɗe/Baade/Ɓaade* partagent la même clé de recherche ; recoupement avec les diacritiques réels du PDF pour trouver la correspondance exacte).
- **16 cas restés ambigus**, volontairement **non traités** : même orthographe exacte, plusieurs sens distincts déjà en base (plusieurs `homonym_index`) — aucun moyen fiable de décider automatiquement lequel enrichir ; laissés pour relecture humaine.

**Écrit en base (conforme à D3 : chaque traduction/exemple porte sa propre source et sa localisation)** :
- **488 traductions françaises** (`PulaarTranslation`, langue `fra`) ajoutées aux entrées déjà existantes, source id=4, localisation = page du document.
- **490 exemples Pulaar** (`PulaarExample`) ajoutés aux mêmes entrées, source id=4, localisation = page.
- **379 entrées distinctes** touchées au total.
- Idempotence : traductions via `ON CONFLICT ON CONSTRAINT uq_translation_entry_lang_term DO NOTHING` ; exemples via `WHERE NOT EXISTS` sur (entrée, texte) — aucun doublon possible en cas de ré-exécution.

**Contrôle de sécurité critique, vérifié après écriture** : la visibilité publique d'une entrée dépend **uniquement** du statut des droits de la source **de l'entrée elle-même** (`EntreeQuerySet.publiques()`), pas des sources des traductions/exemples qu'on lui attache. Une requête de vérification confirme que **zéro** des 379 entrées touchées n'a une source aux droits « open_license » (public) — seules des entrées dont la source est déjà « à vérifier » (donc non publiques) ont été enrichies. Aucune entrée publique (les 22 anciennes entrées Wiktionnaire) n'a été touchée.

**Ce qui est délibérément laissé de côté, pour relecture du propriétaire** :
- Les **637 candidats à une nouvelle entrée** (terme français sans correspondance Pulaar en base) : liste à fournir, nécessite une définition Pulaar rédigée par un lexicographe avant toute création d'entrée (règle D1 — aucun contenu inventé).
- Les **16 cas d'homonymes ambigus** : liste à fournir, nécessite de choisir le bon sens (`homonym_index`) parmi ceux déjà en base.

**Livrables à envoyer au propriétaire** : jeu de données complet validé (1 046 triplets), liste des 637 candidats, liste des 16 cas ambigus.

## 6 quater. Paquets « fusion » externes (Abuu Sih + LPT, puis Oumar Bah/Fouta Djallon) et workflow de validation par liste (2026-12-04)

**Contexte** : après la livraison du §6 ter, le propriétaire a transmis deux paquets « fusion » (zip contenant base de données JSON + script d'import Django `importer_base_pulaar_v6.py`), construits par un autre outil IA à partir de nos livrables. Consigne explicite reçue en cours de traitement, qui **prévaut désormais sur toute intégration directe** pour ce type de paquet : *« ce que je veux c'est que tu fasses une liste des termes correspondants ou proches que je valide, et ça pourra être intégré comme les exemples ou les nouveaux mots qui n'existaient pas dans Kaloum24. »* → **je ne propose plus que des listes CSV à valider ; rien n'est écrit en base sans validation explicite du propriétaire, paquet par paquet.**

### Paquet 1 — fusion Abuu Sih + terminologie LPT

Deux problèmes trouvés avant tout import, aucun n'a été corrigé silencieusement :
- **Contournement de la convention de sécurité** : le script forçait `rights_status` à la valeur déclarée dans le paquet (`open_license`) au lieu du `to_check` systématique appliqué par notre propre `importer.py`. Si exécuté tel quel, la source se serait retrouvée publique immédiatement.
- **968 « nouveaux mots »** proposés avaient `"senses": []` (aucune définition Pulaar) → viole D1, non importables en l'état.
- Métadonnée de provenance fausse dans le README du paquet (« MEN Sénégal » au lieu de Guinée — le PDF source, lu en entier au §6 ter, est bien guinéen).
- 36 des 362 lemmes à enrichir ne correspondaient à aucun slug exact (vedettes composées type « Ɓataake: Ɓatakere », cf. les 48 cas déjà documentés au §2 de contrôle qualité Abuu Sih) : laissés de côté plutôt que devinés.

**Décision prise avec le propriétaire** : ni le script ni le paquet ne sont exécutés. À la place, diff exact contre ce qui était déjà en base (source id=4, écrit le même jour) : **51 enrichissements nets** (traductions/exemples manquants sur des entrées déjà enrichies) et **968 candidats « nouveaux mots »** (tous bloqués par D1) extraits en deux CSV envoyés pour validation.

### Paquet 2 — fusion Fouta Djallon (Oumar Bah) + Fuuta Tooro

Consentement de réutilisation obtenu oralement par le propriétaire sur Messenger (même statut que Abuu Sih : stockage privé/« à vérifier » autorisé, mise en public non).

Contrôle de contenu (lecture des 8 lots `lot_0[1-8]_fuf_*.json`, 10 084 entrées fuf) : **~86 % des « sens » attachés ne sont pas des définitions Pulaar** — ce sont des métadonnées de dictionnaire (registre/domaine, renvois, formes de pluriel, étymologie) ou de simples répétitions vedette+classe grammaticale, et une partie glisse du français dans le champ Pulaar (viole D2). Seules 3 287 entrées ont quelque chose qui ressemble à une définition, et celles-ci sont en réalité **empruntées au corpus Abuu Sih (Fuuta Tooro)** via un rapprochement automatique de cognats, pas rédigées par Oumar Bah lui-même. Même défaut de `rights_status` non forcé que le paquet 1, repéré dans le script mis à jour.

**Décision** : aucune écriture. Les 10 084 entrées fuf sont traitées comme des **candidats** (même statut que les listes LPT), à faire valider/définir plus tard par un lexicographe — pas comme un corpus de définitions prêt à l'emploi.

**Approche validée explicitement par le propriétaire (2026-12-04)** : *« TON approche (candidats hors base jusqu'à rédaction d'une vraie définition Fouta Djallon + to_check sur les droits) est validée. »* → confirme définitivement la ligne tenue dans ce §6 quater pour tout paquet « fusion » à venir : candidats hors base tant qu'une définition Pulaar n'est pas rédigée par un humain (D1), droits forcés à « à vérifier » quelle que soit la licence déclarée dans le paquet, écriture en base uniquement après validation explicite, paquet par paquet.

### Validation du propriétaire sur la liste des 51 enrichissements (2026-12-04)

Le propriétaire a validé la liste ligne par ligne : **38 VALIDÉ, 10 VALIDÉ AVEC RÉSERVE** (l'exemple LPT illustre un synonyme proche plutôt que le mot vedette exact — gardé malgré tout, sur sa validation), **3 À CORRIGER/VÉRIFIER** pour écart orthographique :
- *Baaɗe* (entrée 450) — l'exemple proposé emploie *Ɓaade*, pas *Baaɗe* ;
- *Ndiga* (entrée 15727) — l'exemple proposé emploie *Ndinga*, pas *Ndiga* ;
- *Firde* (entrée 4617) — l'exemple proposé (« Hol e mom baawɗo fulde... ») appartient en réalité à l'entrée *Fulde* (4832), où il était déjà correctement attaché ; aucun contenu réel n'existe pour *Firde* dans ce paquet.

**Écrit en base le 2026-12-04** : les 48 lignes validées (38 + 10), soit **23 traductions françaises** et **25 exemples Pulaar**, insérés sur les entrées déjà enrichies (source id=4), mêmes garanties d'idempotence qu'au §6 ter (`ON CONFLICT` / `WHERE NOT EXISTS`). **Les 3 lignes « à corriger » n'ont pas été écrites** : *Baaɗe* et *Ndiga* attendent une décision du propriétaire (corriger l'orthographe de l'exemple, ou l'écarter si *Ɓaade*/*Ndinga* sont en réalité des mots distincts) ; pour *Firde*, rien à écrire, l'exemple reste uniquement sur *Fulde* où il est déjà exact.

### Fichier reçu — 968 candidats enrichis de correspondances Fouta Djallon (`f67e53b0-...968...csv`)

Le propriétaire a transmis les 968 candidats (bloqués D1, cf. paquet 1) enrichis d'un rapprochement avec le dictionnaire d'Oumar Bah : **384 des 968** ont désormais un équivalent `fuf` proposé, pour guider la rédaction humaine des définitions Pulaar — aucune de ces lignes n'est une définition prête à l'emploi, aucune écriture en base n'est possible tant qu'une définition Pulaar n'est pas rédigée (D1 inchangé). Qualité des 384 rapprochements, par fiabilité décroissante :
- **69 lemme identique** (le mot fuf s'écrit exactement comme le terme LPT) — base de départ fiable ;
- **21 règle morphologique** (alternances connues infinitif fuf/fuc : *-ude→-ugol*, *-de→-ugol*, *-aade→-agol*) — fiable si la règle s'applique bien au mot ;
- **294 rapprochement par glose française commune** (« sens_fr:X ») — le mot fuf partage seulement sa traduction française avec le terme LPT, ce n'est **pas la garantie que c'est le même mot pulaar** (deux mots distincts peuvent traduire le même mot français) ; à traiter comme une piste à vérifier, pas comme une source, même logique de prudence que le rapprochement cognat du paquet 2.

Rien n'est à écrire pour ce fichier à ce stade : il reste un outil de travail pour la rédaction future des 968 définitions, pas un livrable à valider ligne par ligne comme les 51/48.

## 6 quinquies. Rédaction humaine des 968 définitions et intégration complète en base (2026-12-04)

**Étape franchie** : le propriétaire a rédigé (avec son propre travail, hors de cette session) les 968 définitions Pulaar bloquées par D1 depuis le §6 quater, sur la base du fichier harmonisé candidats + rapprochements Fouta Djallon. Instruction reçue : *« si ya du boulo fai on a fait les definition »* (s'il y a du travail à faire, fais-le — les définitions sont faites) → autorisation d'exécuter l'intégration technique complète, de façon autonome, selon le protocole déjà validé (D1–D4, source id=3 pour les sens, id=4 pour exemples/traductions, droits forcés « à vérifier », statut jamais « validée »).

**Exclusions actées avant intégration** : 4 des 968 candidats écartés pour cause de doublon avec une entrée déjà présente ou déjà traitée dans le lot (103 *Kuutorgal*, 108 *laawol*, 117 et 149 *Innde*) → **964 entrées** effectivement à créer.

**Exécution** : 964 lignes harmonisées en 10 lots SQL idempotents (`batch_00.sql` à `batch_09.sql`, ~100 entrées chacun sauf le dernier à 64), exécutés séquentiellement contre Supabase (projet `qlkeieckyhvpjmyzuwjk`) via le patron CTE multi-insertion habituel (entrée → sens → exemples → traductions dans une seule requête atomique par lot). Convention : `dialect_id=2` (fuf), `pos_id=10` (« à préciser », classes grammaticales non attribuées pour cette terminologie pédagogique), `status='documented'` (jamais `'validated'` — D4), `source_id=3` *Rédaction Kaloum24* pour les sens (droits « à vérifier »), `source_id=4` *LPT* pour exemples et traductions (droits « à vérifier »). Lemmes fuf normalisés en minuscules (convention déjà établie : le dialecte fuf n'a pas de capitalisation dans les entrées existantes, contrairement au dialecte 3).

**Vérification finale (requêtes SQL de contrôle, 2026-12-04)** :
- **964 entrées** créées, **964 sens** (un par entrée), **1 042 exemples**, **1 045 traductions** — comptes confirmés par requête directe sur la base, correspondant exactement à la cible (968 moins les 4 doublons).
- Spot-check sur 5 entrées réparties sur l'ensemble des lots (*jeyaande, naamnal-laabtungal, hijjannde-2, golle-goomu, doondi-dum-maanaa*) : lemme, sens, statut et comptes d'exemples/traductions cohérents.
- Confirmation qu'aucune des 964 nouvelles entrées n'est passée en `'validated'` (seules 20 entrées au total ont ce statut en base, toutes antérieures à cet import) — D4 respecté : rien n'a été validé automatiquement, le propriétaire reste seul validateur.

**Reste en attente, non traité dans cette session** (nécessite une décision du propriétaire) :
- La suppression en attente de la traduction id=538 (« Puisque » mal rattachée sur l'entrée 450 *Baaɗe*, cf. §6 quater) — toujours non confirmée.
- Question éditoriale sur l'entrée 16122 (*innde*) : faut-il scinder son sens fusionné actuel en deux sens distincts (« Nom » général vs « Prénom » spécifique) ? Décision D4 à prendre par le propriétaire.
- Les 16 cas d'homonymes ambigus et les cas restés de côté lors des rapprochements précédents (§6 ter, §6 quater) restent non résolus et non repris dans ce lot de 964.

**Ce lot de 964 entrées est non public** (source id=3 et id=4 toutes deux en droits « à vérifier », conformément à la convention systématique). Prochaine étape naturelle : relecture par le propriétaire des classes grammaticales (« à préciser » pour les 964), puis décision sur le statut des droits des sources 3 et 4 avant toute ouverture publique.

## 7. Référence d'affichage et de saisie : le dictionnaire « Livio » (captures fournies, 2026-12-05)

**Demande du propriétaire** : captures d'écran de l'application mobile de dictionnaire français « Livio » (contenu Wiktionnaire), comme modèle de ce qu'une fiche-mot et un formulaire de proposition doivent couvrir pour le dictionnaire Pulaar. Tous les champs ne sont pas à remplir tout de suite, mais la structure doit être complète ; chaque bloc de la fiche s'affiche seulement s'il a du contenu.

### 7.1 Ce que montrent les captures

Une fiche « Livio » (ex. *raconter*, *commérage*, *comme*) comporte, dans l'ordre : mot vedette + bouton audio ; étymologie (dépliable) ; classe grammaticale (parfois plusieurs pour un même mot) ; pour un nom, un tableau singulier/pluriel ; des sens numérotés avec exemples ; des synonymes ; des traductions vers plusieurs langues, groupées par sens ; pour un verbe, une table de conjugaison complète. Les fonctions historique, favoris, notes, mot aléatoire relèvent de l'application, pas du contenu lexicographique.

### 7.2 Correspondance avec le modèle Pulaar déjà en production

| Élément Livio | Déjà modélisé côté Pulaar | État |
|---|---|---|
| Mot vedette + audio | `PulaarEntry.lemma` + `PulaarAudio` (locuteur, consentement) | **en place**, caché si pas d'audio |
| Étymologie | `PulaarEntry.etymology`, `origin`, `origin_language` | **en place** (migration 0005) |
| Prononciation (API) | `PulaarPronunciation` (API, variété) | **en place** |
| Classe grammaticale (+ plusieurs classes pour un même mot) | `PulaarPos` + `homonym_index` | **en place** |
| Sens numérotés | `PulaarSense.sort_order` | **en place** |
| Exemples par sens | `PulaarExample.sense_number` | **en place** |
| Synonymes | `PulaarRelation` (synonyme, contraire, dérivé, voir aussi) | **en place** |
| Traductions multilingues, groupées par sens | `PulaarTranslation.sense_number` + `external_dictionary` | **en place** |
| Image | `PulaarImage` (légende, crédit, droits) | **en place** |
| Tableau singulier / pluriel sur la fiche | relations pluriel entre deux entrées | **à revoir** → voir spécification |
| Conjugaison complète | — | Phase 5 (linguiste) |
| « Rien affiché si vide » | règle déjà en vigueur (`STRUCTURE_BASE_PULAAR.md` §5 ter) | **en place** |

### 7.3 Décision du propriétaire sur le pluriel et le formulaire (2026-12-05) — remplace la version précédente de ce §7

- **Pluriel** : il s'affiche **sur la fiche du singulier** (tableau Singulier | Pluriel) ; chercher le pluriel **renvoie au singulier** ; **une seule définition**, portée par le singulier. Les règles de pluriel restent en base, les entrées existantes sont conservées (les 255 entrées plurielles passent en « renvoi », sans suppression).
- **Formulaire de contribution** : le contributeur doit se voir proposer **tous** les champs d'une fiche (mot, formes, définitions, exemples, traductions, prononciation, audio, étymologie, relations, image, provenance), certains obligatoires.

Détail complet (modèle, redirection, reprise des 255 entrées, champs et règles du formulaire, écran de relecture, décisions ouvertes, ordre de réalisation) : **`SPEC_FICHE_ET_CONTRIBUTION_PULAAR.md`**.

## 8. Risques

- **Perdre le fil entre « dictionnaire » et « base de données de recherche »** : le modèle accepte une structure riche (racines, mutations), mais **rien n'est affiché ni rempli sans linguiste**. Une structure vide vaut mieux qu'une donnée approximative.
- **IA ≠ autorité linguistique** : les propositions IA restent dans la zone d'import et portent la mention de leur origine jusqu'à la validation.
- **Droits** : un dictionnaire publié en ligne n'est pas pour autant libre de droits (cas du Dictionnaire Pular d'Oumar Bah sur Webonary : consentement requis).
- **Ordre d'écriture** (piège repéré dans la v6) : un déclencheur interdisant d'insérer une entrée déjà validée oblige à créer l'entrée non validée, puis son sens, puis à la valider. Les imports suivront cet ordre.
- **Lien externe** : toujours construit par l'application avec le mot encodé, jamais copié d'une saisie libre ; domaines en liste blanche.
