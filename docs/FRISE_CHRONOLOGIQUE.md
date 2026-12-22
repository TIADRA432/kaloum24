# Frise chronologique événementielle & Architecture modulaire — Kaloum24

> [!NOTE]
> Document établi exclusivement à partir des faits vérifiés : historique Git (`212` commits sur `feat/kaloum24-v2-render`), Pull Requests fusionnées, état live Supabase (`qlkeieckyhvpjmyzuwjk` au **2026-12-22**), [HANDOFF_AGENT.md](HANDOFF_AGENT.md) et [PLAN_EVOLUTION.md](PLAN_EVOLUTION.md). Aucune date ni métrique inventée.

---

## 1. Vue d’ensemble (d’août 2026 à 2027)

```mermaid
flowchart LR
    P1["Août–Sept. 2026<br/>V1 Flask<br/>(Fondation & Rédaction)"]
    P2["Nov. 2026<br/>Refonte V2<br/>Wagtail + Supabase + Render"]
    P3["1–16 Déc. 2026<br/>Dictionnaire v6,<br/>Galerie, SEO & Pilote Cours"]
    P4["17–22 Déc. 2026<br/>Morphologie, ARPRIM,<br/>35 leçons & Mémento"]
    P5["Vague 1 (T1 2027)<br/>Publication,<br/>Audio & Consolidation"]
    P6["Vague 2 (2027)<br/>Prix P2–P4, Adlam,<br/>Marchés & Nouvelles langues"]
    P7["Vague 3 (2027+)<br/>Communauté C1–C2,<br/>API ouverte & Podcasts"]

    P1 --> P2 --> P3 --> P4 --> P5 --> P6 --> P7
```

---

## 2. Frise chronologique détaillée (événements réels vérifiés)

### Phase 1 — Genèse V1 Flask (`août – septembre 2026`)
| Date | Jalon | Source / Commit | Portée concrète |
| :--- | :--- | :--- | :--- |
| `2026-08-20` | Naissance de **Kaloum24** | `ba51775` | Site Flask initial, agrégation, commentaires, réseaux sociaux, compatibilité PostgreSQL Render (`28554ab`, `c048466`) |
| `2026-08-21` | Workflow éditorial & collecte | `fbf63c2`, `5382128` | Collecte RSS à la demande depuis l’admin, états *en relecture / programmé / archivé* |
| `2026-08-22` | Salle de rédaction Phase 1 | `92a8e09`, `76aaded` | Types de contenu, sources citées, commentaires éditoriaux internes, historique |
| `2026-08-23` | Salle de rédaction Phase 2 & Éditeur | `778dafa`, `fcca451`, `d208073`, `9dfad8c` | Rôle rédacteur, nettoyage copier-coller Word/Docs, embeds YouTube sécurisés, tableaux Quill |
| `2026-09-01` | Durcissement base de données | `c7fa611` | `ON DELETE CASCADE/SET NULL` sur les clés étrangères articles |
| *(Automne 2026)* | Perte de la base Render gratuite V1 | `HANDOFF_AGENT.md` | Leçon fondatrice : **ne jamais dépendre d’une base éphémère sans sauvegarde chiffrée externe** → passage à la V2 |

### Phase 2 — Refonte V2 Wagtail / Django / Supabase (`novembre 2026`)
| Date | Jalon | Détail vérifié |
| :--- | :--- | :--- |
| `2026-11-20` | Mise en ligne V2 & médias persistants | Stack Python 3.13 · Django 6.0 · Wagtail 7.4 · PostgreSQL 17 Supabase (`qlkeieckyhvpjmyzuwjk`, Paris) · Render (Francfort) ; **RLS** activée sur 74 tables + déclencheur `kaloum24_auto_rls` ; bucket public S3 `media` |
| `2026-11-21` | Portail vivant (S0, S0b, S1, S1b, S1c, S2, S3, L) | Accueil éditorial, rôles *Rédacteurs / Relecteurs / Lexicographes Pulaar*, météo **MET Norway** (18 villes), revue de presse RSS licite (extrait ≤ 400 car.), convertisseur de devises **BCRG** (`/convertisseur/`), identité indigo/ocre (`Unbounded` + `Charis SIL`), premier article bilingue Pulaar |
| `2026-11-21/22` | Distribution & hors-ligne (S5, S7) | OpenGraph/Twitter, partage WhatsApp/Facebook, RSS par rubrique, **PWA** (`/manifest.webmanifest`, `/sw.js`, `/hors-ligne/`), lecture vocale *Écouter* (`ArticlePage.audio` + Web Speech FR) |
| `2026-11-22` | Dictionnaire Pulaar **v6** (`65c09f6`) | Modèles v6 portés en Django, import admin par lots JSON, recherche tolérante au clavier, charte Tiadra cantonnée à `/pulaar/`, tableau de bord admin (`cfee74c`) ; incident visibilité source Abuu Sih corrigé par garde-fou explicite |

### Phase 3 — Industrialisation, qualité, SEO & Galerie (`1 – 16 décembre 2026`)
| Date | Jalon | PR / Commit | Impact |
| :--- | :--- | :--- | :--- |
| `2026-12-02` à `04` | Hypertextualisation & Refonte UX | `0b1b318`, `2619e39`, `87b7b5b` | Liens internes dans les définitions (`liens.py`, `PulaarFormeFlechie`), recherche unifiée `/search/`, refonte « classes en couleur » sur `/pulaar/` |
| `2026-12-05` | Sauvegarde nocturne chiffrée | **PR #8** (`bc189c1`) | `pg_dump` quotidien (03:17 UTC) + test de restauration + GPG → **Cloudflare R2** privé `kaloum24-sauvegardes` (30 archives) |
| `2026-12-05` | Fiche singulier/pluriel, bucket privé & LIFT | **PR #5, #6, #9, #10** | 255 pluriels passés en renvoi `301`, bucket privé `propositions`, contrôle `verifier_dictionnaire`, structure racines/voix/extensions/conjugaisons |
| `2026-12-07` à `14` | SEO & Liens définitions v3 | **PR #11, #12, #13** | JSON-LD `NewsArticle` & `DefinedTerm`, `sitemap.xml`, `robots.txt`, liens v3 inspirés des règles de Wikipédia |
| `2026-12-12` | App **`galerie`** (carte + photos) | `7960901`, `6c03b06`, `d30fe5d` | Carte OSM, contribution publique modérée, WebP sans EXIF ≤ 2048 px |
| `2026-12-16` | Définition standard, traductions & **Pilote Cours** | **PR #15–#19** | `PulaarSense.origine`, retrait de lot propre, **app `cours`** lancée (`/pulaar/cours/`, **Studio** HTTPS micro, 48 mots enregistrés et validés par Samba) |

### Phase 4 — Morphologie, ARPRIM, Parcours complet 35 leçons & Mémento (`17 – 22 décembre 2026`)
| Date | Jalon | PR / Commit | Impact |
| :--- | :--- | :--- | :--- |
| `2026-12-18` | Cours Niveau 1 (J. 2–12) | **PR #20** (`42ea387`) | 11 leçons ajoutées en brouillon (`niveau1.json`) + page de relecture rapide |
| `2026-12-19/20` | Conjugaisons, **ARPRIM** & Morphologie verbale | **PR #21, #22, #24, #25** | `PulaarSenseDomain` aligné sur Supabase, affichage conjugaison par parler, rattachement voix/racines/extensions sur **8 017 verbes** |
| `2026-12-22` | Articles multilingues & Catalogue éditorial | **PR #31, #32** | Articles Pulaar/Anglais + catalogue de **142 rubriques** |
| `2026-12-22` | Dictionnaire interactif (Racines, Filtres, Suggest) | **PR #29, #30, #33, #34** | `/pulaar/racine/<pk>-<slug>/`, `/pulaar/racines/`, filtres avancés + portée `tout\|lemme`, priorité traductions, cache facettes (`300 s`), autocomplétion `GET /pulaar/api/suggest/` |
| `2026-12-22` | **Écosystème `cours` ↔ `pulaar` (PR #35–#39)** | `24c6dc2` → `c1c5175` | Pont bidirectionnel `Cours ↔ Dico ↔ Racine`, `/pulaar/cours/entrainer/`, **Feccere 4** (`niveau2.json`, J. 13–22), **Feccere 5** (`niveau3.json`, J. 23–33), **Feccere 6** (`/pulaar/cours/memento/`). **Déployé et vérifié en direct sur Render** (`200` sur les 5 routes, `35` leçons en brouillon). |
| `2026-12-22` | Audit Feccere 7, variantes `-n ↔ -m` & classement | **PR #40** (`acfc28c`) | `977 / 1 379` entrées retrouvées en lecture seule (`70,8 %`), **9 variantes nasales Fuuta Jaloo** ajoutées dans Supabase (`6158–6166`), rang `2` `autre forme exacte` devant `contient` *(à redéployer)* |
| `2026-12-22` | Clôture documentaire | **PR #41** (`1b7de54`) | Mise à jour `HANDOFF_AGENT.md` et `PLAN_COURS_PULAAR.md` (§15) |

---

## 3. Instantané réel de Kaloum24 au `2026-12-22`

- **Codebase V2** : `14` apps métier (`home`, `news`, `standardpages`, `navigation`, `utils`, `pulaar`, `cours`, `galerie`, `prix`, `search`, `forms`, `images`, `users`, `public`) · `212` commits.
- **Dictionnaire Pulaar (Supabase live)** :
  - **`27 627`** entrées actives (hors renvois)
  - **`5 800`** variantes / formes fléchies / pluriels
  - **`2 087`** racines morphologiques
  - **`22 950`** formes conjuguées (**`765 / 7 974`** verbes conjugués)
  - **`18 990`** rattachements sens ↔ domaine
  - **`688`** noms encore sans `noun_class_id` *(chantier rapide à fort impact !)*
- **Module Cours (Supabase live)** : **`4`** modules · **`35`** leçons *(toutes `brouillon`)* · **`545`** mots/phrases · **`271`** exercices.

---

## 4. Réalité guinéenne & principes structurants (ce qui ne doit pas casser)

Toute naissance d’un nouveau module doit respecter 5 réalités de terrain :
1. **Faible débit / mobile d’abord** : pages légères, HTML/JS natif sans framework lourd, images WebP compressées, PWA hors-ligne.
2. **Cadre légal sensible (HAC, loi 2010, cybersécurité)** : aucune publication ouverte sans relecture humaine préalable, provenance traçable, droit de réponse clair.
3. **Souveraineté linguistique** : *« IA ≠ autorité linguistique »* — tout contenu pulaar/maninka/soussou reste en brouillon jusqu’à validation d’un locuteur.
4. **Audio humain prioritaire** : pas de voix synthétique médiocre pour les langues locales ; enregistrement court par locuteur (modèle Studio HTTPS déjà éprouvé).
5. **Architecture modulaire sans dette** : une nouvelle fonction = **une nouvelle app Django** branchée sur le socle commun (auth, rôles, RLS auto, sauvegardes R2, SEO JSON-LD, cache, `settings.test`), **sans** contaminer `/pulaar/` (charte Tiadra) ni les apps existantes.

---

## 5. Feuille de route modulaire 2027 (proposée, en 3 vagues)

```mermaid
flowchart TD
    Socle["Socle commun Kaloum24 V2<br/>Django 6 / Wagtail 7.4 / Supabase RLS / R2 Backups / PWA"]
    Socle --> A["Médias & Info<br/>news · revue RSS · galerie · meteo"]
    Socle --> B["Langues & Savoirs<br/>pulaar · cours · memoires"]
    Socle --> C["Services Pratiques<br/>prix · convertisseur · marches (à naître)"]
    Socle --> D["Communauté & Écosystème<br/>comptes/forum (à naître) · API ouverte (à naître)"]
```

### Vague 1 — Consolider & Ouvrir au public (`T1 2027`, priorité absolue)
| Chantier | Effort | Valeur | Dépendance / Action |
| :--- | :---: | :---: | :--- |
| Redéployer Render (`1b7de54`) pour activer **PR #40** | XS | Haute | 1 clic Manual Deploy sur Render |
| **Ouvrir progressivement les 35 leçons** (d’abord le pilote + Module 1) | M | Très haute | Relecture humaine & audio dans `/pulaar/cours/studio/` |
| **Compléter les `688` noms sans classe nominale** + extension conjugaisons au-delà de `765` verbes | M | Haute | Script d’analyse + validation humaine |
| **Cadre légal & SEO** : publier *À propos / Charte / Mentions légales*, domaine propre, Google Search Console | S | Très haute | Validation propriétaire (+ juriste HAC) |
| **Contribution pré-remplie** depuis chaque fiche terme `/pulaar/terme/<slug>/` | S | Haute | Réutilise `/pulaar/proposer/` + bucket privé |
| Nettoyage branches mortes (`agent/cours-niveau-2`, `agent/cours-niveau-3`, etc.) | XS | Moyenne | Arbitrage Samba |

### Vague 2 — Nouveaux modules à fort impact local (`T2 – T3 2027`)
| Nouveau module (app Django) | Pourquoi il colle à la réalité guinéenne | Réutilisation du socle |
| :--- | :--- | :--- |
| **Observatoire des Prix complet (`prix` P2–P4)** | Besoin quotidien (riz, carburant, transport, bétail, loyers) | Déjà amorcé ; ajouter relevés citoyens modérés + historique courbes |
| **Marchés publics & Emplois (`marches` / `opportunites`)** | Très forte rétention sur les portails guinéens et zéro concurrence structurée | Workflow brouillon→relecture Wagtail + filtres/RSS par région |
| **Pulaar en Adlam (RTL) + `noto-sans-adlam`** | Écriture née en Guinée, différenciation culturelle majeure | Champ parallèle sur `PulaarEntry`/`ArticlePage`, **sans** translittération auto présentée comme fiable |
| **Autres langues nationales (Maninka / Soussou)** | Même moteur *dictionnaire + cours + Studio audio* | Factoriser un gabarit générique ou dupliquer le pattern `pulaar`/`cours` avec clé ISO (`man`, `sus`) |
| **Mode révision hors-ligne (PWA)** | Permet d’apprendre même sans crédit data | Cache Service Worker du JSON des leçons publiées + `localStorage` |
| **Espace Éducation / Examens (BEPC · BAC · Fiches)** | Forte audience jeune guinéenne récurrente | Réutilise exactement `K24Jeu` (`cours/static/cours/js/jeu.js`) pour les quiz |

### Vague 3 — Communauté, Audio & Écosystème ouvert (`T4 2027+`)
| Nouveau module | Valeur stratégique | Garde-fous |
| :--- | :--- | :--- |
| **Communauté (`communaute`, C1–C2)** | Comptes lecteurs, commentaires modérés, questions/réponses linguistiques | Modération stricte (HAC / loi cybersécurité), zéro tracking pub intrusif |
| **Audio & Podcasts locaux (`audio`)** | Consommation naturelle sur mobile + accessibilité | Enregistrements compressés Opus/MP3 légers, consentement locuteur obligatoire |
| **API publique lecture seule (`/api/v1/pulaar/`)** | Fait de Kaloum24 la référence ouverte pour chercheurs, étudiants et apps africaines | Uniquement sources aux droits publiables (`open_license` / `public_domain`), rate-limiting, attribution obligatoire |
| **Distribution WhatsApp / Newsletter** | Premier canal de lecture en Guinée | Résumé court quotidien (mot du jour + 3 actus + 1 prix repère) |
| **Gouvernance & pérennité financière** | Financer l’hébergement (Render payant, domaine, sauvegardes, audio) | Sponsors culturels/institutionnels, mécénat ou services pros (jamais de scripts pub lourds) |

---

## 6. Protocole standard pour faire naître un nouveau module (« Kit de naissance »)

À appliquer avant chaque nouvelle app Django (`v2/site/kaloum24_v2/<nom_module>/`) :
1. **Fiche d’intention (1 page dans `docs/PLAN_<MODULE>.md`)** : besoin réel, public cible, source de données licite, critère de réussite mesurable.
2. **Isolation** : app Django dédiée + préfixe CSS propre + zéro couplage fort avec `pulaar` ou `news` (imports locaux si pont optionnel).
3. **Sécurité & données** : aucune table publique via API Supabase (le trigger `kaloum24_auto_rls` couvre automatiquement les nouvelles tables) ; aucun secret dans le dépôt ; validation humaine pour tout contenu citoyen ou linguistique.
4. **Tests & migrations** : `makemigrations --check --dry-run` + suite `settings.test` verte + CI GitHub verte.
5. **Budget léger** : vérification mobile (`320 / 390 px`), zéro CDN bloquant, poids compatible faible débit.
6. **Clôture** : vérification en direct sur Render + mise à jour de `HANDOFF_AGENT.md` et de la frise ci-dessus.
