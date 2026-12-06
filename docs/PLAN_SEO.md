# Plan SEO — Kaloum24 (indexation Google / Bing)

> Rédigé le 2026-12-06 à partir de l'état **mesuré en production**. Mis à jour le même jour : correction du constat `robots.txt` et réalisation des étapes 3 à 6 (§6).

## 0. Constat (mesures du 2026-12-06)

| Point | État réel | Gravité |
|---|---|---|
| `robots.txt` | **Ouvert** : `Disallow` seulement `/admin/`, `/django-admin/`, `/search/` + lien vers le sitemap ; pas de `noindex` dans les pages. *Correction* : un premier relevé a renvoyé `Disallow: /` ; six relectures ensuite donnent la version ouverte, sans redéploiement entre-temps (cause non identifiée). La variable `SEO_NOINDEX` existe sur Render, elle est inactive. | OK (à surveiller) |
| Domaine | `kaloum24.onrender.com` (sous-domaine Render). | Majeur |
| Hébergement | Render **plan gratuit** : mise en veille après ~15 min sans visite, réveil ~50 s. Pages chaudes : 0,75 à 1,3 s (TTFB). | Majeur |
| Pages Wagtail en ligne | 3 (accueil, Actualités, 1 article). 3 brouillons (Charte, Mentions légales, À propos) en attente d'informations légales. `seo_title` et `search_description` vides partout. | Majeur (contenu) |
| `<title>` | Accueil : « Kaloum24 - Kaloum24 » (doublon). Articles : « Titre - Kaloum24 ». | Mineur → corrigé |
| `<meta name="description">` | Absente partout. | Majeur → corrigé |
| Canonical / OpenGraph | Présents sur les pages Wagtail et hors CMS ; absents sur `/pulaar/`. | Majeur → corrigé |
| Doublons `/pulaar/` | `?lang=fr`, `?lang=ff`, `?depuis=…`, `?page=…`, `?q=…` sans canonical ni `noindex`. | Majeur → corrigé |
| Données structurées (JSON-LD) | Aucune. | Moyen → corrigé |
| `sitemap.xml` | 27 URL ; pas de `lastmod` pour le dictionnaire ; pages services absentes ; 22 fiches sans définition en pulaar soumises. | Moyen → corrigé |
| Codes HTTP | 404 correct sur une fiche inexistante ; pluriel → singulier en 301 ; HTTPS OK. | OK |
| Dictionnaire | **17 099 entrées sur 17 122 non publiques** (droits des sources non établis). | **Levier n° 1, non technique** |

**Conclusion** : la technique est prête (§6). Ce qui limite désormais l'indexation : le **domaine**, la **mise en veille Render**, le **peu de contenu publié** et les **droits des sources** du dictionnaire.

## 1. Stratégie d'indexation

### À indexer (par priorité)
1. **Fiches du dictionnaire publiques ayant une définition en pulaar** `/pulaar/terme/<slug>/` : contenu unique, longue traîne. Potentiel : de 1 aujourd'hui à ~17 000 quand les droits sont établis.
2. **Articles** `/actualites/<slug>/` et pages de rubrique.
3. **Pages services** : `/revue-de-presse/`, `/prix/`, `/meteo/`, `/convertisseur/`.
4. **Pages de confiance** dès leur publication : À propos, Mentions légales, Charte éditoriale.
5. Accueil du dictionnaire et index alphabétique (`?lettre=A`…) : `index, follow`.

### À ne pas indexer
| URL | Méthode |
|---|---|
| `/admin/`, `/django-admin/`, `/search/` | `robots.txt` |
| `/pulaar/?q=…`, `?cn=`, `?classe=`, `?dialecte=`, `?page=N` | `<meta name="robots" content="noindex, follow">` |
| `?lang=` / `?depuis=` / `?forme=` | canonical vers l'URL sans paramètre (pas de `hreflang` : la langue ne change que l'interface) |
| `/pulaar/proposer/` | `noindex` |
| Fiche sans définition en pulaar | `noindex` + hors sitemap (page mince) |
| Brouillons, entrées non publiques, renvois | 404 public / 301 (inchangé) |

## 2. Architecture (réalisée, voir §6)

- **Descriptions** : `search_description` de l'éditeur, sinon chapô de l'article, sinon résumé de liste, sinon phrase de présentation du site.
- **Dictionnaire** : `_seo()` / `_seo_fiche()` dans `pulaar/views.py` → canonical, description (mot, classe, 1er sens en pulaar, équivalent français), `noindex`, OpenGraph, JSON-LD.
- **JSON-LD** : `NewsArticle` + `BreadcrumbList` (articles, `ArticlePage.donnees_structurees`) ; `DefinedTerm` dans un `DefinedTermSet` + `BreadcrumbList` (fiches). Balise `{% jsonld %}` (`utils/templatetags/seo_tags.py`) : `json.dumps` + échappement `< > &` (un « </script> » dans une définition ne casse rien).
- **Sitemap** : sections Wagtail, pages services, dictionnaire (fiches publiques avec définition, `lastmod` = `PulaarEntry.updated_at`, nouveau champ, migration `pulaar/0013`).
- **Vérification Search Console / Bing** : variables Render `GOOGLE_SITE_VERIFICATION` et `BING_SITE_VERIFICATION` → balises meta sur tout le site (vides = rien d'affiché).
- **Maillage** : `text_html` ne lie que des fiches publiques (règle existante à garder) ; mots voisins et relations déjà présents.

## 3. Render et performance

1. **Plan Render « Starter » (≈ 7 $/mois)** : supprime la mise en veille, mesure la plus efficace contre les erreurs d'exploration. Alternative gratuite moins fiable : surveillance UptimeRobot toutes les 10 min sur `/healthz`.
2. **Médias** : persistants (Supabase) ; images avec `width`/`height` et `loading="lazy"`.
3. **Base Supabase gratuite** : premières requêtes lentes après inactivité (1,1 s au lieu de 9 ms) ; le maintien en éveil règle aussi ce point.
4. `/healthz` sans SQL, contrôle de santé Render dessus (déjà en place).

## 4. Suivi et soumission

**Prérequis : le domaine définitif.** Sur `onrender.com`, seule une propriété « préfixe d'URL » est possible, vérifiée par balise meta.

1. **Google Search Console** : ajouter la propriété → méthode « Balise HTML » → copier le code (la valeur de `content="…"`) dans la variable Render `GOOGLE_SITE_VERIFICATION` → redéployer → « Valider » → soumettre `https://…/sitemap.xml` → « Inspection d'URL » + « Demander l'indexation » pour l'accueil, `/pulaar/`, l'article et les pages services.
2. **Bing Webmaster Tools** : « Importer depuis Google Search Console », ou balise `msvalidate.01` → variable `BING_SITE_VERIFICATION`.
3. **Indicateurs** : pages indexées vs soumises et motifs d'exclusion ; temps de réponse et erreurs serveur (statistiques d'exploration) ; Core Web Vitals mobile ; requêtes (mots pulaar, « prix … Conakry »).

## 5. Plan d'action ordonné

| # | Action | Qui | État |
|---|---|---|---|
| 1 | Décider du domaine définitif et le brancher sur Render | Samba | à faire |
| 2 | Garder `SEO_NOINDEX` inactif (vérifier `robots.txt` après chaque changement de variables) | Samba | OK au 2026-12-06 |
| 3 | Balises `/pulaar/` : canonical, description, `noindex`, OpenGraph | agent dev | **fait** |
| 4 | Description de repli des pages Wagtail ; titre de l'accueil sans doublon | agent dev | **fait** — reste : `seo_title` de l'accueil à rédiger dans l'admin (aujourd'hui le titre est « Kaloum24 » seul) |
| 5 | Sitemap : `lastmod`, pages services, fiches sans définition exclues | agent dev | **fait** |
| 6 | JSON-LD `NewsArticle`, `DefinedTerm`, `BreadcrumbList` | agent dev | **fait** |
| 7 | Plan Render Starter (ou UptimeRobot) | Samba | à décider |
| 8 | Search Console + Bing + soumission du sitemap | Samba | à faire (marche à suivre §4) |
| 9 | Publier À propos / Mentions légales / Charte | Samba | à faire |
| 10 | Accords écrits des sources du dictionnaire | Samba | à faire |

## 6. Réalisé le 2026-12-06 (branche `agent/seo-preparation`)

- Effet immédiat en production : les 22 anciennes fiches Wiktionnaire (sans définition en pulaar) passent en `noindex` et sortent du sitemap ; seule *needi* reste soumise côté dictionnaire.
- Tests : `home/tests_seo.py` (8 tests) ; `home/tests.py::test_sitemap_pages_et_termes` adapté à la règle « définition en pulaar requise ».
