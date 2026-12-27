# Architecture et Intégration — Module `pandialectal` sur Kaloum24 V2

> Spécification technique d’intégration du lot **Fondations Pulaar Pandialectal** dans `v2/site/kaloum24_v2/pandialectal/`.
> Coexiste sans collision avec `/pulaar/` (dictionnaire monolingue/bilingue) et `/pulaar/cours/` (cours existant 35 leçons Fuuta Jaloo).

---

## 1. Principes d’intégration sans collision dans `kaloum24_v2`

1. **Isolation complète des tables (`pdl_*`)** : aucune migration ni clé étrangère intrusive ajoutée aux apps `pulaar` ou `cours`. Sur Supabase (`kaloum24-production`), le déclencheur `kaloum24_auto_rls` active automatiquement la RLS sur les nouvelles tables publiques `pdl_*`.
2. **Zéro dépendance Python externe ajoutée** : `v2/site/requirements.txt` reste inchangé ; le cœur FSRS v5, l’automate adaptatif, la normalisation Unicode NFC et le validateur télémétrique utilisent exclusivement la bibliothèque standard Python 3.13.
3. **Parité Offline-First Python ↔ JavaScript** :
   - Serveur : `kaloum24_v2/pandialectal/core/{orthography,fsrs,adaptive,telemetry}.py`
   - Client (PWA Web & future app mobile Expo React Native) : `kaloum24_v2/pandialectal/static/pandialectal/core/pulaar-core.mjs` (+ typings `pulaar-core.d.ts`), sans référence `.map` pour une compatibilité stricte avec `ManifestStaticFilesStorage` sur Render.
4. **Routes montées sous `/pulaar/pandialectal/`** (déclarées avant `/pulaar/` dans `kaloum24_v2/urls.py`).

---

## 2. Cartographie des 6 domaines logiques (`models.py`)

| Domaine logique | Préfixe SQL | Tables principales | Garanties d’intégrité |
|---|---|---|---|
| **1. Gouvernance & FPIC** | `pdl_gov_*` | `license`, `source`, `contributor`, `fpic_consent`, `validation_review`, `version_history`, `tombstone` | 7 statuts distincts, double signature distincte (`native_reviewed` + `committee_validated`), révocation FPIC transactionnelle avec `tombstone`. |
| **2. Linguistique multivariétés** | `pdl_ling_*` | `variety`, `region`, `noun_class`, `morph_rule`, `lexical_form`, `orthographic_variant`, `grammatical_form`, `translation`, `cross_alignment` | Variétés ISO 639-3 dynamiques (`fuc` référence, `fuf`, `ffm`, `fub`, `fuh`), 22 classes `fuc`, 8 séries de mutation, coefficient de transfert $\tau \in [0, 0.35]$. |
| **3. Médias & Hors ligne** | `pdl_media_*` | `speaker`, `audio`, `transcription`, `offline_pack` | Garde-fou acoustique (`true_peak_dbtp <= -0.3`, `pre_attack_margin_ms >= 80` pour consonnes faibles `f, h, '`), packs `< 15 Mo` SHA-256. |
| **4. Pédagogie & Culture** | `pdl_ped_*` | `course`, `level`, `unit`, `concept`, `lesson`, `exercise`, `cultural_node` | `PRE_A1` et `B1_PLUS` marqués paliers opérationnels (`is_cefr_official_level = False`), max 7 nouveaux lexèmes/leçon, portes culturelles verrouillées par maîtrise FSRS ($R \ge 0.80, S \ge 3\text{ j}$) + `elder_validated`. |
| **5. Progression & Sync** | `pdl_prog_*` | `learner_profile`, `fsrs_card`, `sync_log` | Cartes FSRS v5 cloisonnées par `(learner, concept, variety)`, journal `append-only` idempotent par `event_id` UUID, rejeu déterministe multi-appareils. |
| **6. Télémétrie anonyme** | `pdl_telem_*` | `event` | **Zéro clé étrangère vers `users.User` ou `learner_profile`**, rejet automatique (`HTTP 400`) si `pedagogical_telemetry != "granted"` ou si un champ PII est présent. |

---

## 3. Commandes et vérification

```bash
cd v2/site
DJANGO_SETTINGS_MODULE=kaloum24_v2.settings.test python manage.py test kaloum24_v2.pandialectal
DJANGO_SETTINGS_MODULE=kaloum24_v2.settings.test python manage.py makemigrations --check --dry-run
python manage.py init_pandialectal
```

---

## 4. Feuille de route 90 jours — Enchaînement des prochains lots (PR suivantes)

1. **Lot 1 (cette PR — J1 à J20)** : Modèle 6 domaines + migrations, cœur `@pulaar/core` Python & JS (FSRS v5, adaptatif, Unicode NFC), commande idempotente `init_pandialectal` (5 variétés, 22 classes `fuc`, 8 séries de mutation), API JSON de synchronisation hors ligne & télémétrie, chartes orthographique et FPIC.
2. **Lot 2 (J21 à J45)** : Interface Web/PWA apprenant (`/pulaar/pandialectal/`) avec Ruban Clavier Pulaar (`ɓ ɗ ŋ ñ ƴ '`), composant visuel *Pont d’Accord* des classes nominales, animation `MutationMorphCard`, et Studio de double validation `fuc`/`fuf`.
3. **Lot 3 (J46 à J75)** : Cache hors ligne Service Worker / IndexedDB des packs `.opus`/`.m4a`, Module « Comparer » synchronisé mot à mot (`fuc ↔ fuf`), Arbre culturel et import contrôlé des 40 leçons Pré-A1/A1 validées.
4. **Lot 4 (J76 à J90)** : Coquille mobile Expo React Native consommant `pulaar-core.mjs` et `/pulaar/pandialectal/api/v1/*`, tests des 6 cohortes et bilan Go/No-Go pilote.
