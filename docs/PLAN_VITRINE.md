# Kaloum24 — Vitrine des métiers (V0 → V2)

> Plan du 2026-12-13, « GO » du propriétaire le même jour. Idée : un « Pinterest guinéen » où couturiers, coiffeurs, maquilleurs et autres métiers montrent leurs réalisations, classées et filtrables. Règles du projet inchangées : aucun contenu inventé (aucun artisan fictif), données personnelles au minimum, aucun secret dans le code.

## 1. Pourquoi les artisans viendraient

Ils sont déjà sur Facebook, TikTok et les statuts WhatsApp. La vitrine n'a de valeur que si elle apporte ce que ces réseaux ne donnent pas :

- **être trouvé localement** : métier + quartier + style (« tresses, Ratoma ») ;
- **une page légère** à partager sur WhatsApp (moins de 100 Ko de photos à l'ouverture) ;
- **apparaître sur Google** (pages indexées, plan du site) ;
- un **badge « vérifié par la rédaction »** contre les arnaques à l'acompte.

Démarrage à vide = échec : la rédaction inscrit elle-même **20 à 30 artisans d'un métier pilote** avant toute communication.

## 2. Modèle objet

| Objet | Champs | Liens |
|---|---|---|
| **Domaine** | nom, ordre | regroupe des métiers (« Mode et beauté ») |
| **Métier** | nom, slug, description, ordre, actif | appartient à un domaine ; définit des caractéristiques |
| **Caractéristique** | libellé, choix multiple oui/non, ordre | appartient à un métier ; a une liste de **valeurs** fermée |
| **Valeur** | libellé, ordre | appartient à une caractéristique (« Tissu » → wax, bazin, lépi…) |
| **Vitrine** (le professionnel) | nom commercial, slug, présentation, photo, quartier, ville, atelier / à domicile / se déplace, horaires, langues, WhatsApp, téléphone, **consentement à publier le contact**, vérifiée (+ date), publiée | exerce un ou plusieurs métiers ; organise des catalogues ; publie des réalisations |
| **Catalogue** | titre, description, ordre | appartient à une vitrine (« Collection Tabaski », « Mariages ») |
| **Réalisation** | titre, description, prix indicatif min / max (GNF), publiée, date | une vitrine, un métier, un catalogue facultatif, des **valeurs** choisies parmi celles du métier, 1 à 10 photos |
| **Photo de réalisation** | image (WebP ≤ 2048 px **sans métadonnées**), ordre | une réalisation |

**Choix d'implémentation** : une seule classe « Réalisation » et des caractéristiques **déclarées dans l'admin** (pas une classe Python par métier). Ajouter un métier, une caractéristique ou une valeur se fait sans code ni déploiement. Les valeurs sont des listes fermées (harmonisation) ; les filtres publics se construisent à partir d'elles.

## 3. V0 (ce chantier) — vitrines gérées par la rédaction

- **Admin** : menus « Métiers », « Caractéristiques » (avec leurs valeurs), « Vitrines », « Réalisations » ; page « Ajouter des photos » d'une réalisation (photos réduites dans le navigateur, puis normalisées par le pipeline de la galerie : WebP sans GPS ni modèle de téléphone).
- **Pages publiques** (`/vitrines/`) :
  - accueil : métiers, dernières réalisations, recherche ;
  - `/vitrines/<métier>/` : grille de réalisations, filtres par caractéristique, quartier, « vérifiées seulement » ;
  - `/vitrines/pro/<vitrine>/` : présentation, badges, catalogues, bouton WhatsApp ;
  - `/vitrines/realisation/<id>/` : photos en plein écran, caractéristiques, prix indicatif, vitrine de l'auteur.
- Liste de départ (modifiable, **à valider par le propriétaire ou des gens du métier**) : domaine « Mode et beauté », métiers Couture, Coiffure, Maquillage, avec quelques caractéristiques.

## 4. Décisions prises par défaut (modifiables)

| Question | Choix par défaut |
|---|---|
| Nom de la rubrique | « Vitrine des métiers », adresse `/vitrines/` |
| Contact affiché | lien WhatsApp et téléphone **seulement si** la case « consentement à publier le contact » est cochée |
| Position | quartier et ville en texte ; **pas de point sur la carte** en V0 (beaucoup travaillent à domicile) |
| Avis clients | non (faux avis, diffamation) |
| Visages des clientes | la rédaction ne publie que des photos dont la cliente a donné son accord (case à cocher sur la réalisation) |
| Prix | indicatif, en GNF, facultatif |
| Métier pilote, quartier pilote, personnes qui inscrivent les artisans | **à décider par le propriétaire** |

## 5. Suite

- **V1** : comptes artisans (chacun gère sa vitrine ; publication après validation ; badge sur demande).
- **V2** : comptes visiteurs (enregistrer des réalisations dans ses tableaux, suivre un artisan) — dépend de C1 (`PLAN_COMMUNAUTE.md`).
- **Plus tard** : mise en avant payante clairement signalée ; carte des ateliers volontaires.

## 6. Limites connues

- Stockage gratuit Supabase : 1 Go de fichiers et 10 Go de transfert par mois (offre gratuite) ; ~300 à 450 Ko par photo avec ses formats → **2 500 à 3 500 photos** au total pour tout le site. Prévoir un autre stockage avant la croissance.
- Render gratuit (512 Mo) : photos réduites dans le navigateur, envoyées une par une.
- Modération : la rédaction relit tout en V0 ; le temps humain est le vrai coût.

## 7. Critères de réussite V0

Une vitrine de test complète (métier, valeurs, 2 réalisations avec photos) s'affiche sur toutes les pages ; les filtres réduisent la grille ; une vitrine non publiée et une réalisation non publiée sont invisibles ; le contact n'apparaît qu'avec consentement ; les photos publiées n'ont aucune métadonnée ; tests, déploiement et vérification en production.
