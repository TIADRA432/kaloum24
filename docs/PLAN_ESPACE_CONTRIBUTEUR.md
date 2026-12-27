# Kaloum24 — Plateforme participative : comptes, carte, interface éditoriale hors admin

> Révision du 2026-12-27 (orientation participative à publication directe). **Plan uniquement — rien n'est encore codé (« go » requis).**
> S'articule avec `PLAN_EVOLUTION.md` (§5 sexies et §5 bis), `PLAN_COMMUNAUTE.md` (C1), `PLAN_INTERACTION.md` et le module existant `galerie`.

---

## 1. Vision et principe directeur

Faire de Kaloum24 une **plateforme participative avec publication directe, contributions anonymes ou identifiées, et une véritable interface éditoriale applicative (CMS frontend) totalement indépendante de `/admin/` (Wagtail) et `/django-admin/`**.

**Trois niveaux d'usage distincts :**
1. **Contribution anonyme** : ajout de lieux/photos sur la carte, propositions Pulaar, « J'ai une info » et commentaires sous pseudonyme, sans obligation de créer un compte ni de vérifier un e-mail — avec un **identifiant de suivi** pour retrouver l'état de sa contribution.
2. **Contribution avec compte** (`/compte/`) : profil public, rattachement des contributions (carte, Pulaar, signalements, commentaires), suivi centralisé, préférences et suppression autonome du compte.
3. **Gestion éditoriale par les contributeurs autorisés** (`/edition/`) : véritable CMS frontend permettant de rédiger, illustrer, prévisualiser, publier directement en `ArticlePage` et gérer ses contenus **sans jamais passer par l'administration Wagtail ni par une validation administrative obligatoire**.

**Principe fondamental :** les contributeurs disposent de toutes les fonctionnalités éditoriales nécessaires sans recevoir pour autant des droits d'administration technique (`is_staff = False`, `is_superuser = False`).

---

## 2. Architecture des 5 espaces

| Espace | Périmètre |
|---|---|
| **1. Interface publique** | Lecture • Carte participative • Articles • Dictionnaire & cours Pulaar • Commentaires |
| **2. Espace personnel (`/compte/`)** | Inscription • Connexion • Profil • Mes contributions • Suivi • Paramètres & suppression |
| **3. Espace éditorial (`/edition/`)** | Tableau de bord éditorial • Rédaction & édition d'articles • Brouillons & publications • Médias & galeries • Catégories & étiquettes • Aperçu • Auteurs & contributeurs • Historique |
| **4. Backend applicatif** | Django • Wagtail (moteur CMS en arrière-plan) • API • Permissions granulaires • Stockage médias |
| **5. Administration technique séparée (`/admin/`, `/django-admin/`)** | Superadministration • Configuration système • Sécurité • Gestion technique |

---

## 3. Paliers de contribution et publication (U1 → U4)

| Palier | Périmètre fonctionnel | Taille |
|---|---|---|
| **U1 — Comptes et identités** | Comptes publics (`/compte/`), inscription, connexion, vérification e-mail via API transactionnelle, profil public, gestion et suppression du compte. Isolation stricte entre espace public et administration technique. | **M** |
| **U2 — Carte participative** | Ajout de lieux et de photos sur la carte, possibilité de contribuer anonymement ou avec un compte, propositions Pulaar, fonctionnalité « J'ai une info », identifiant de suivi sans compte, suivi des contributions et de leurs statuts. **Publication des contributions sans validation administrative préalable.** | **M** |
| **U3 — Publication d'articles (CMS frontend)** | Création, modification, sauvegarde et publication d'articles depuis une **interface éditoriale publique dédiée** (`/edition/`). Brouillons, images/galeries, catégories, tags, auteurs, aperçu, historique et **publication directe en `ArticlePage`**. Aucun passage obligatoire par une validation administrateur. | **L** |
| **U4 — Communauté et contributeurs** | Pages publiques `/contributeurs/<slug>/`, profil et niveau « Contributeur vérifié », commentaires sur les articles avec compte, sous pseudonyme ou sous identité publique, gestion des contributions, ponts vers C1 (commentaires) et P2 (prix). | **M** |

> **Dimensionnement U3 (taille L)** : U3 est conçu comme un véritable CMS frontend (et non un simple formulaire de soumission), avec tableau de bord, médiathèque, taxonomies, aperçu, permissions par rôle/contenu et historique de révisions, tout en s'appuyant sur Wagtail en arrière-plan.

---

## 4. Règles fonctionnelles détaillées

### 4.1 Publication sans validation administrative
- Les utilisateurs autorisés peuvent **publier directement** sans workflow bloquant de validation par un administrateur.
- Les articles publiés deviennent immédiatement accessibles publiquement (`ArticlePage` live dans Wagtail).
- Les statuts **Brouillon** et **Publié** (ainsi que *Dépublié / Archivé*) restent disponibles à tout moment.
- Les auteurs conservent leurs droits de modification selon leurs permissions (ex. modifier ses propres articles ; droits étendus pour les éditeurs autorisés).
- La modération s'exerce **a posteriori** (signalement par les lecteurs, outils de retrait rapide, suspension en cas d'abus) plutôt que par blocage préalable systématique.

### 4.2 Contributions anonymes et identifiées sur la carte (`galerie`) & autres modules
- L'ajout d'une **information géographique** et/ou d'une **photo** sur la carte (`/galerie/contribuer/`) est possible **sans créer de compte** (dans le respect des règles de sécurité : validation MIME, poids max, ré-encodage Pillow, limitation de fréquence).
- Un utilisateur connecté peut rattacher automatiquement ses contributions à son profil et pré-remplir son crédit photo.
- Les **propositions Pulaar** (`/pulaar/proposer/`) et **« J'ai une info »** (`/j-ai-une-info/`) fonctionnent avec ou sans compte.
- **Identifiant de contribution (suivi sans compte)** : chaque envoi anonyme génère un code/lien de suivi unique permettant au contributeur de retrouver le statut de sa contribution sans posséder de compte.
- Publication directe sans validation administrative préalable (avec mécanisme de signalement et retrait rapide en cas d'abus).

### 4.3 Commentaires sur les articles (U4 / C1)
Trois modes pris en charge :

| Mode | Fonctionnement |
|---|---|
| **Connecté** | Commentaire associé au compte et au profil du membre. |
| **Pseudonyme** | Commentaire publié sous un pseudonyme libre, sans obligation de créer un compte. |
| **Identité publique** | Affichage du nom public et lien vers `/contributeurs/<slug>/` pour les contributeurs connectés. |

Fonctionnalités associées :
- Modification et suppression selon les droits (auteur connecté dans une fenêtre donnée, modérateur/éditeur autorisé).
- Signalement d'un commentaire abusif avec mise en examen / retrait rapide.
- Protection antispam (honeypot, filtres de liens/mots, limitation de fréquence).

### 4.4 Interface éditoriale complète hors admin (`/edition/`)
Décision structurante : l'espace éditorial est une **application frontend dédiée**, indépendante de `/admin/` et de l'interface d'administration Wagtail.

Fonctionnalités incluses :
- **Tableau de bord éditorial** : vue d'ensemble des brouillons, articles publiés, photos récentes, signalements.
- **Création et édition d'articles** : éditeur structuré (titres, paragraphes, citations, listes, images intégrées, sources, langue `fr`/`ff`/`en`, lieu/`dateline`, SEO title & description).
- **Gestion des brouillons et publications** : enregistrer en brouillon, publier directement en `ArticlePage`, dépublier, planifier.
- **Gestion des médias et galeries** : upload, recadrage/compression automatique, crédits photo, réutilisation de ses médias et gestion des galeries carte.
- **Gestion des catégories et étiquettes** : sélection/organisation des rubriques (`ArticleTopic`) et tags.
- **Aperçu avant publication** : rendu fidèle de la page article avant mise en ligne.
- **Gestion des auteurs et contributeurs** : attribution de la signature (`AuthorSnippet` liée au profil), co-auteurs, niveau « Contributeur vérifié ».
- **Historique des modifications et traçabilité** : journal des créations, éditions, publications et retraits (qui, quand, diff/version).

---

## 5. Modèle de permissions granulaires

| Rôle applicatif (hors `/admin/`) | Droits |
|---|---|
| **Visiteur anonyme** | Lecture, ajout lieu/photo sur la carte (avec code de suivi), proposition Pulaar, « J'ai une info », commentaire sous pseudonyme, signalement. |
| **Membre (compte vérifié)** | Tout ce qui précède rattaché au profil + « Mon espace » (`/compte/`), édition/suppression de ses contributions selon droits, commentaires sous identité publique. |
| **Contributeur autorisé / vérifié** | Accès à `/edition/` : création, édition et **publication directe** de ses articles (`ArticlePage`), gestion de ses médias, badge « Contributeur vérifié », page `/contributeurs/<slug>/`. |
| **Éditeur (hors admin technique)** | Gestion éditoriale étendue dans `/edition/` : édition/retrait d'articles signalés, gestion des catégories/tags et des auteurs, traitement des signalements. |
| **Administrateur technique** | Accès exclusif à `/admin/` et `/django-admin/` (configuration système, sécurité, sauvegardes, gestion technique). |

---

## 6. Conditions techniques transversales

- **Antispam et limitation de fréquence** : quotas stricts par IP et par compte (surtout sur les contributions anonymes : carte, commentaires, propositions) + honeypot / détection de rafales.
- **Validation des fichiers** : contrôle strict des formats MIME, limites de taille, ré-encodage Pillow (reprise de `galerie/traitement.py`), nettoyage des métadonnées sensibles.
- **Traçabilité** : journal horodaté des publications, modifications, dépublications et retraits (auteur ou empreinte technique anonymisée, horodatage, action).
- **Permissions granulaires** : vérifications côté serveur sur chaque vue/API par utilisateur et par objet (impossible de modifier ou supprimer le contenu d'un autre utilisateur sans permission explicite).
- **Signalement et retrait *a posteriori*** : bouton « Signaler » sur articles, photos carte et commentaires + file de retrait rapide pour les éditeurs autorisés, sans bloquer la publication initiale.
- **Vérification e-mail ciblée** : obligatoire pour activer un compte utilisateur (`/compte/`) via API transactionnelle (ex. Brevo/Resend, car SMTP est bloqué sur Render gratuit), **jamais obligatoire** pour les contributions anonymes.
- **Conformité données personnelles** : collecte minimale (loi guinéenne L/2016/037/AN), politique de confidentialité, suppression autonome du compte.

---

## 7. Critères de réussite par palier

- **U1** : inscription, vérification e-mail via API, connexion, profil, suppression de compte ; un compte public est bloqué sur `/admin/` et `/django-admin/`.
- **U2** : un visiteur anonyme ajoute un lieu + photo sur la carte et obtient un code de suivi ; un membre connecté ajoute une photo rattachée à son profil ; publication directe sans validation admin ; spam bloqué par rate limiting.
- **U3** : un contributeur autorisé rédige un article dans `/edition/`, ajoute une image, prévisualise, publie directement en `ArticlePage` visible sur `/actualites/`, puis le modifie avec historique tracé — sans jamais ouvrir `/admin/`.
- **U4** : `/contributeurs/<slug>/` affiche le profil et les publications ; un lecteur commente en mode connecté, pseudonyme ou identité publique ; le signalement et le retrait fonctionnent.

---

## 8. Points à confirmer avant le « go » de U1

1. **API e-mail transactionnelle** sur Render gratuit : **Brevo** ou **Resend** ?
2. **Accès à la publication directe d'articles (U3)** : tout compte vérifié peut publier directement dès l'inscription, ou l'attribution du rôle *Contributeur autorisé* se fait sur demande / automatiquement après vérification e-mail ?
3. **Lancement** : démarrage par **U1** (comptes & identités) puis **U2** (carte participative), **U3** (CMS frontend) et **U4** (communauté & commentaires) ?
