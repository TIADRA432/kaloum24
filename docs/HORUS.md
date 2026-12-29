# HORUS — L’Œil des Marchés

**Observatoire régional des prix, des marchés et du coût de la vie en Afrique de l’Ouest (Kaloum24)**  
*Signature : Observer. Comparer. Comprendre.*

## 1. Architecture livrée (Incréments H1 → H5)

| Incrément | Périmètre | PR |
| --- | --- | --- |
| **H1** | Socle multi-pays (`GIN`, `SEN`, `MLI`, `CIV`, `SLE`, `WLD` + 11 extensions CEDEAO/Sahel), 14 sources vérifiées, normalisation d’unités, redénomination `SLL→SLE`, conversions historiques (pivots jusqu’à 2 sauts), collecteurs WFP/FAO/WB/Change | #75 (`dd8cd83`) |
| **H2** | Identité visuelle `--horus-*` & monogramme géométrique, alias `/horus/` → `/prix/`, Dashboard, Fiches 3 niveaux, Comparateur régional multi-courbes SVG, Carte SVG Afrique de l’Ouest, Page `/prix/methodologie/` | #76 (`90cd6d0`) |
| **H3** | Baromètre participatif multi-pays (`/prix/signaler/`), normalisation unité saisie, disponibilité terrain (règle locale ≠ nationale), photo justificative WebP sans EXIF/GPS, score de confiance 0–100, Studio `/edition/horus/` & saisie arrêtés officiels | #77 (`ef626b4`) |
| **H4** | Indicateur signature **PEOA-S** (standardisé) & **PEOA-N** (national), blocage strict `< 80 %`, moteur d’alertes 4 règles (séparation faits/facteurs/hypothèses), pages `/prix/peoa/` & `/prix/analyses/`, modération alertes | #78 (`ec8de64`) |
| **H5** | Extension 16 pays CEDEAO/Sahel (parité fixe `EUR/CVE = 110,265`, carte SVG dynamique, commande `activer_pays_horus`, denrées Vague 2) + API publique JSON `/api/horus/v1/` | en cours |

## 2. Commandes d’exploitation (Render / Cron)

```bash
# Alimentation initiale des 5 pays pilotes
python manage.py importer_horus_wfp --pays GIN,SEN,MLI,CIV,SLE
python manage.py importer_change_regional
python manage.py calculer_peoa_et_alertes --init-compositions

# Références mondiales Niveau 1 (CSV vérifiés)
python manage.py importer_horus_mondial --source ffpi --fichier <ffpi.csv>
python manage.py importer_horus_mondial --source pink_sheet --fichier <pink_sheet.csv>

# Extension progressive (pays d'Afrique de l'Ouest & Vague 2)
python manage.py activer_pays_horus --pays BFA,GMB,GNB,NER --init-vague2
# Ou activer toute la vague 2 / 3 / les 16 pays :
python manage.py activer_pays_horus --vague 2
python manage.py activer_pays_horus --tous
```

## 3. API publique JSON v1 (`/api/horus/v1/`)

Lecture seule, `Cache-Control: public, max-age=300`, attribution et licence systématiques :

- `GET /api/horus/v1/` — index auto-documenté
- `GET /api/horus/v1/pays/?actif=1|0&vague=1|2|3` — pays suivis
- `GET /api/horus/v1/sources/` — inventaire des sources & licences
- `GET /api/horus/v1/prix/?pays=&produit=&niveau=&limit=&offset=` — séries agrégées (max 500/page)
- `GET /api/horus/v1/comparer/?produit=<id>&devise=USD&niveau=detail&pays=GIN,SEN` — comparaison à taux historiques
- `GET /api/horus/v1/peoa/?type=standard|national&pays=` — indices PEOA (sépare `classables` / `insuffisants`)
- `GET /api/horus/v1/alertes/?type=&pays=` — alertes publiées/validées uniquement

## 4. Règles de gouvernance non négociables

- **3 niveaux séparés** : `international` (Niveau 1), `gros` (Niveau 2), `detail` (Niveau 3) — jamais agrégés ensemble.
- **Redénomination Sierra Leone** : `SLL` → `SLE` (`/ 1 000`), valeur brute et devise brute conservées.
- **Conversions historiques uniquement** : jamais le taux du jour appliqué à une date ancienne ; parités fixes `EUR/XOF = 655,957` (BCEAO) et `EUR/CVE = 110,265`.
- **Disponibilité** : tension sur 1–2 marchés = observation `locale` ; portée `nationale` uniquement à partir de `≥ 3` zones en tension recoupée.
- **PEOA** : report borné à `≤ 2` mois ; complétude `< 80 %` = `insuffisant` (non classé).
- **Traçabilité** : toute correction ou validation éditoriale est enregistrée dans `JournalCorrection`.
- **Vie privée** : IP hachée, jamais de nom de commerçant/boutique, EXIF/GPS supprimés sur les photos citoyennes.

## 5. Calendrier de maintenance

- **Quotidien** : synchronisation taux de change (`BCRG`, `BCEAO`, `BSL` quand disponible).
- **Hebdomadaire** : modération des relevés citoyens et validation des alertes (`/edition/horus/`), veille arrêtés carburants.
- **Mensuel** : import PAM/HDX + références mondiales Niveau 1 + `calculer_peoa_et_alertes`.
- **Trimestriel** : audit de fraîcheur des sources, mise à jour SMIG sourcés et activation progressive des pays d’extension.
