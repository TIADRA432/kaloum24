# Kaloum24 — Espace membre et contributeur hors périmètre admin

> Conception du 2026-12-27. **Plan uniquement — rien n'est encore codé (« go » requis).**
> S'articule avec `PLAN_EVOLUTION.md` (§5 sexies et §5 bis), `PLAN_COMMUNAUTE.md` (C1), `PLAN_INTERACTION.md` et le module existant `galerie`.

---

## 1. Objectif et principe directeur

Permettre à tout utilisateur de **créer un compte sur le site public** et de contribuer activement à Kaloum24 — **écrire des articles**, **publier des photos géolocalisées sur la carte**, **proposer des mots pulaar**, **envoyer une info ou un relevé de prix** — **sans jamais accéder à `/admin/` (Wagtail) ni à `/django-admin/`**.

**Trois règles non négociables :**
1. **Isolation stricte hors admin** : un compte créé publiquement a toujours `is_staff = False`, `is_superuser = False` et aucun rôle Wagtail. Les routes `/admin/` et `/django-admin/` lui restent totalement inaccessibles.
2. **Modération systématique avant publication** : aucun article ni aucune photo ne paraît directement en ligne sans validation humaine de la rédaction (responsabilité éditoriale HAC / loi guinéenne L/2016/037/AN).
3. **Un seul compte pour toute la plateforme** : le même compte sert pour les articles, la carte photo, le dictionnaire pulaar, les signalements, les commentaires (C1) et les relevés de prix (P2).

---

## 2. Architecture du compte utilisateur (`/compte/`)

### 2.1 Modèle de données
Le projet dispose déjà de `kaloum24_v2.users.User` (héritant d'`AbstractUser`). On ajoute une nouvelle application Django légère `kaloum24_v2.comptes` (ou un modèle dans `users`) contenant :

- **`ProfilContributeur`** (`OneToOneField` vers `User`) :
  - `nom_affiche` : nom ou pseudonyme affiché en signature publique.
  - `slug` : identifiant lisible pour le futur profil public (`/contributeurs/<slug>/`).
  - `bio` : courte présentation (250 caractères max).
  - `ville` : ville / préfecture (ex. Conakry, Labé, Kankan…).
  - `avatar` : image optionnelle redimensionnée et nettoyée (sans EXIF).
  - `niveau` : `membre` (par défaut) · `contributeur_verifie` · `correspondant_local`.
  - `statut` : `actif` · `suspendu` · `banni` (avec `motif_moderation`).
  - `charte_acceptee_le` : horodatage d'acceptation de la charte éditoriale.
  - `email_verifie` : booléen (vérification requise avant toute soumission).
  - `auteur_wagtail` : `ForeignKey` optionnelle vers `utils.AuthorSnippet` (créée/liée par la rédaction lors de la première publication d'un article).

### 2.2 Parcours d'authentification publique
- `/compte/inscription/` : pseudo, e-mail, mot de passe (règles Django), case obligatoire d'acceptation de la charte et de la politique de confidentialité + protection anti-bot (honeypot + limite de débit).
- `/compte/verifier-email/<token>/` : lien signé envoyé via API e-mail transactionnelle (ex. Brevo/Resend — **note** : SMTP direct bloqué sur Render gratuit, voir `PLAN_INTERACTION.md`).
- `/compte/connexion/` et `/compte/deconnexion/` : sessions sécurisées (`HttpOnly`, `SameSite=Lax`, HTTPS).
- `/compte/mot-de-passe-oublie/` : réinitialisation par lien signé valable 1 heure.
- `/compte/parametres/` : modification du profil, changement de mot de passe, **suppression du compte** (droit à l'effacement : suppression des données personnelles et anonymisation des contributions conservées).

---

## 3. Tableau de bord personnel « Mon espace » (`/compte/`)

Page d'accueil privée du membre connecté, sobre et rapide sur mobile :
- **Résumé** : nombre d'articles publiés / en attente, photos sur la carte, mots pulaar proposés.
- **Accès rapides** :
  - *Écrire un article* (`/compte/articles/nouveau/`)
  - *Ajouter une photo sur la carte* (`/galerie/contribuer/`)
  - *Proposer un mot pulaar* (`/pulaar/proposer/`)
  - *Envoyer une info à la rédaction* (`/j-ai-une-info/`)
- **Suivi de mes contributions** : liste unifiée avec badge de statut clair :
  - `Brouillon` · `En attente de relecture` · `Modifications demandées` (avec note de la rédaction) · `Publié` (avec lien direct) · `Refusé`.

---

## 4. Écrire et soumettre des articles hors admin (`/compte/articles/`)

### 4.1 Pourquoi un modèle dédié plutôt que l'admin Wagtail
Donner accès à Wagtail à des centaines d'utilisateurs expose l'arbre de pages, la médiathèque partagée et des permissions complexes. On utilise donc un modèle tampon **`ArticleSoumis`** :

- `auteur` (`ForeignKey(User)`)
- `titre`, `rubrique` (`ForeignKey(ArticleTopic)`), `dateline` (ville/lieu), `langue` (`fr`, `ff`, `en`)
- `chapo` (`introduction`), `corps` (texte structuré : paragraphes, intertitres, citations, listes — sanitizé côté serveur, zéro HTML arbitraire)
- `image_principale` (stockée dans un dossier/bucket dédié aux soumissions, taille et format vérifiés), `credit_image`, `droits_confirmes` (case obligatoire)
- `sources` (liens / références vérifiables par la rédaction)
- `statut` : `brouillon` · `soumis` · `a_revoir` · `publie` · `refuse`
- `note_redaction` (retour affiché au contributeur si `a_revoir` ou `refuse`)
- `article_wagtail` (`ForeignKey` vers `news.ArticlePage`, renseigné après validation)
- `cree_le`, `modifie_le`, `soumis_le`

### 4.2 Flux éditorial
1. Le membre rédige et enregistre son **brouillon** (éditable autant de fois que voulu).
2. Il clique sur **Soumettre à la rédaction** → statut `soumis`, notification à l'équipe.
3. Dans l'admin Wagtail (menu *Contributions → Articles soumis*), un rédacteur relit :
   - **Demander des modifications** (`a_revoir` + commentaire visible par l'auteur dans son espace).
   - **Refuser** (`refuse` + motif court).
   - **Valider et créer l'article** : en 1 clic, crée l'`ArticlePage` Wagtail correspondante (en brouillon ou publiée), associe la fiche `AuthorSnippet` du contributeur et appose l'étiquette *Contribution* / *Tribune*.

---

## 5. Ajouter des photos sur la carte (Map / Galerie) (`/galerie/contribuer/` & `/compte/photos/`)

Le module `kaloum24_v2.galerie` existe déjà (carte Leaflet, extraction EXIF, validation `PhotoGeo.EN_ATTENTE`, modération dans Wagtail). On l'enrichit sans casser la contribution existante :

- Ajout sur `PhotoGeo` d'un champ `auteur = ForeignKey(User, null=True, blank=True, on_delete=SET_NULL)` et `motif_refus = TextField(blank=True)`.
- **Quand l'utilisateur est connecté** sur `/galerie/contribuer/` :
  - `credit` et `contact` sont pré-remplis depuis son profil (modifiables).
  - La photo est automatiquement rattachée à son compte (`auteur = request.user`).
  - L'utilisateur choisit la position exacte ou approximative sur la carte (ou via EXIF), la licence et les mots-clés.
- **Dans `/compte/photos/`** :
  - L'utilisateur voit toutes ses photos envoyées, leur position sur la carte et leur statut (`En attente`, `Publiée`, `Refusée`).
  - Tant que la photo est `En attente`, il peut modifier le titre, la légende, le lieu ou la retirer.
  - Pour une photo publiée, il peut demander son retrait en 1 clic.

---

## 6. Autres éléments hors périmètre admin rattachés au compte

| Module existant ou prévu | Ce que le compte utilisateur apporte |
|---|---|
| **Dictionnaire Pulaar** (`/pulaar/proposer/`) | Champ `auteur` optionnel sur les propositions de mots, définitions, exemples et audios → suivi dans `/compte/pulaar/` + attribution de crédit si accepté. |
| **« J'ai une info »** (`/j-ai-une-info/`) | Rattachement optionnel au compte (l'envoi anonyme reste possible pour la protection des sources) → suivi de prise en compte dans `/compte/`. |
| **Observatoire des prix** (`prix`, palier P2) | Relevés de prix soumis par des membres vérifiés avec historique et score de fiabilité. |
| **Commentaires & réactions** (`PLAN_COMMUNAUTE.md`, C1) | Commentaires sous pseudo vérifié, historique et notifications de réponse. |
| **Préférences & alertes** (`audience`, `alertes`) | Gestion centralisée des rubriques suivies, de la lettre d'info et des notifications push. |

---

## 7. Sécurité, anti-abus et cadre légal

- **Quotas (rate limiting)** par compte et par IP :
  - Inscription : 5 / heure par IP.
  - Soumissions d'articles : 3 / jour (nouveau compte), relevable pour `contributeur_verifie`.
  - Envois de photos sur la carte : 10 / heure (déjà en place dans `galerie/vues.py`, étendu par compte).
- **Sécurité des contenus** :
  - Assainissement strict du texte des articles (aucune balise `<script>`, `<iframe>`, `on*`).
  - Validation MIME + ré-encodage Pillow des images uploadées (déjà présent dans `galerie/traitement.py`, réutilisé pour `ArticleSoumis` et les avatars).
- **Modération & gouvernance** :
  - Suspension ou bannissement d'un compte en 1 clic depuis Wagtail (n'efface pas les contenus déjà publiés sous contrat/licence, bloque toute nouvelle soumission).
  - Journal des décisions de modération (qui, quand, pourquoi).
- **Cadre légal guinéen** :
  - Loi **L/2016/037/AN** : collecte minimale (pseudo + e-mail), politique de confidentialité claire, suppression de compte autonome.
  - **HAC / loi sur la liberté de la presse** : relecture obligatoire avant publication, confirmation des droits photo/texte, droit de réponse et retrait rapide.

---

## 8. Feuille de route proposée (4 paliers)

| Palier | Contenu | Taille | Dépend de | Critère de réussite |
|---|---|---|---|---|
| **U1** | **Comptes publics & « Mon espace »** : inscription, vérification e-mail, connexion, mot de passe oublié, profil, suppression de compte, isolation stricte hors `/admin/`. | M | API e-mail transactionnelle (Render bloque SMTP) | Un utilisateur crée son compte, vérifie son e-mail, accède à `/compte/`, reçoit 403/redirection sur `/admin/`, et peut supprimer son compte. |
| **U2** | **Rattachement Carte Photo + Pulaar + « J'ai une info »** : liaison `auteur` sur `PhotoGeo` et propositions Pulaar/info, tableau de suivi des statuts dans `/compte/`. | S | U1 | Une photo envoyée sur `/galerie/contribuer/` par un membre apparaît dans `/compte/photos/` et passe à *Publiée* dès validation dans Wagtail. |
| **U3** | **Rédaction d'articles hors admin** : `ArticleSoumis`, brouillons, soumission, file de relecture Wagtail, conversion en 1 clic vers `ArticlePage`. | M | U1 | Un membre rédige un brouillon, le soumet, reçoit un retour ou voit son article publié sur `/actualites/` avec sa signature. |
| **U4** | **Profil public & niveaux de confiance** : page `/contributeurs/<slug>/`, badge *Contributeur vérifié*, pont vers C1 (commentaires) et P2 (relevés de prix). | S à M | U2, U3 | La fiche publique d'un contributeur liste ses articles publiés, ses photos carte et ses contributions pulaar. |

---

## 9. Décisions à valider avant le « go »

1. **Vérification e-mail** : quel service API utiliser sur Render gratuit (ex. **Brevo** ou **Resend**, gratuits jusqu'à 100–300 e-mails/jour) ?
2. **Contributions anonymes** : garder l'envoi de photos sur la carte et de mots pulaar possible *sans compte* (recommandé pour ne pas freiner les contributions ponctuelles), tout en offrant le suivi et les articles *avec compte* ?
3. **Ordre de déploiement** : démarrer par **U1 + U2** (comptes + carte photo + Pulaar) puis **U3** (articles hors admin) ?
