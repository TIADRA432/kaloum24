# Kaloum24 Winndere — Changelog & Observatoire (`kaloum24_v2.observatoire`)

> **Domaine cible :** `kaloum24windere.com` · **Lots livrés :** O1 (PR #85), O2 (PR #86), O3 (PR #87) et O4 (automatisation brouillon Git, export Confluence, entrée discrète pied de page & documentation).

## 1. Architecture & isolation
- Application Django dédiée et isolée (`v2/site/kaloum24_v2/observatoire/`), branchée sur le Design System S0b+ (`k24-ds.css`, tokens `--k24-*`, clair/sombre WCAG AA, mobile-first 320 px+, zéro CDN externe).
- **Zéro couplage avec `/pulaar/`** (charte Tiadra Consortium intacte).
- Toutes les nouvelles tables créées par migrations (`0001` à `0003`) sont automatiquement couvertes par le déclencheur Supabase **RLS** `kaloum24_auto_rls`.

## 2. Routes publiques & cockpit privé

| Visibilité | Route | Rôle |
| :--- | :--- | :--- |
| Public | `/evolutions/` | Vue d'ensemble (KPIs réels, progression roadmap, timeline verticale) |
| Public | `/evolutions/versions/` · `/evolutions/versions/<numero>/` | Historique SemVer `MAJOR.MINOR.PATCH` et fiches détaillées |
| Public | `/evolutions/journal/` | Journal filtrable (`categorie`, `version`, `statut`, `periode`) |
| Public | `/evolutions/roadmap/` | Feuille de route publique (8 statuts officiels, planifié ≠ disponible) |
| Public | `/evolutions/performances/` | Performance Web, Disponibilité, Audience first-party (`audience.MesurePageJour`), SEO — courbes SVG uniquement si ≥ 2 points réels |
| Public | `/evolutions/galerie/` | Galerie chronologique avant/après (WebP ≤ 2048 px sans EXIF) |
| Public (`no-cache`) | `/evolutions/statut/` | État réel des 9 composants + incidents publics résolus/en cours (exclu de `sw.js`) |
| Privé (`noindex`, `@editeur_requis`) | `/edition/observatoire/` | Cockpit éditeurs (`is_staff=False` autorisé) : sondes, maintenance, incidents + `postmortem_prive`, changements `K24-CHANGE-XXX`, versions, métriques, médias WebP |
| Privé (`noindex`, `@editeur_requis`) | `/edition/observatoire/confluence/<id>/` | Export Markdown interne Module H prêt pour Confluence |

L'entrée publique discrète **« Évolutions du site »** figure dans la colonne *Participer & Sources* du pied de page (`templates/navigation/footer.html`).

## 3. Règles non négociables
1. **Zéro métrique inventée** : sans donnée réelle datée, un indicateur affiche explicitement `Indisponible — Source non connectée`.
2. **Zéro faux `Opérationnel`** : `ComposantService.statut_effectif()` repasse automatiquement à `Non surveillé` si aucune sonde réelle n'a tourné depuis 24 heures (sauf maintenance explicite).
3. **Zéro fuite EXIF/GPS** : toute capture téléversée passe par `galerie.traitement.ouvrir` + `normaliser` (WebP sans EXIF/XMP/ICC).
4. **Validation humaine obligatoire** : aucune automatisation Git ni IA ne publie directement en `visibilite="public"`.
5. **Étanchéité public/privé** : `notes_techniques_privees`, `sauvegarde_ref`, `plan_intervention`, `procedure_rollback`, `url_confluence` et `postmortem_prive` ne sortent jamais sur `/evolutions/*`.

## 4. Commandes CLI & workflow CI

```bash
# Initialisation idempotente (versions 0.1.0 → 1.6.0, K24-CHANGE-001 → 013, roadmap, 9 composants)
python manage.py initialiser_observatoire

# Sondes réelles des 9 services (ajouter --inclure-externes pour météo/TauxChange/S3)
python manage.py verifier_services

# Agrégation des mesures locales (audience first-party + sondes)
python manage.py synchroniser_metriques --jours 30

# Proposition de note de version depuis Git (toujours en 'brouillon', jamais publiée)
python manage.py proposer_brouillon_release --version 1.7.0 --depuis HEAD~20 --dry-run --sortie-md brouillon-release.md
```

- **Workflow GitHub Actions :** `.github/workflows/observatoire-brouillon.yml` (`workflow_dispatch`, `permissions: contents: read`), exécute `--dry-run`, publie le Markdown dans `$GITHUB_STEP_SUMMARY` et l'uploade en artefact pendant 30 jours.

## 5. Bascule `kaloum24windere.com` & procédure de rollback
- **Domaine principal sur Render :** définir `SITE_URL=https://kaloum24windere.com` et vérifier `ALLOWED_HOSTS` / certificat TLS (`settings/render.py` est déjà compatible).
- **Préfixe des identifiants :** `OBSERVATOIRE_CHANGE_PREFIX` (défaut `K24-CHANGE`, ex. `CIVICOM-CHANGE`).
- **Rollback schéma isolé (sans impacter les autres apps) :**
  ```bash
  python manage.py migrate observatoire zero
  ```
- **Rollback applicatif :** revenir au déploiement précédent sur Render ou `git revert <merge-sha>`.
- **Restauration complète (dernier recours) :** archive chiffrée GPG quotidienne sur Cloudflare R2 `kaloum24-sauvegardes` (`gpg -d sauvegarde.dump.gpg | pg_restore --no-owner --no-acl --clean --if-exists -d "$DATABASE_URL"`).
