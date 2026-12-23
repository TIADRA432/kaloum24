# Winndere — Plan et cahier des charges de l'identité visuelle

> Rédigé le 2026-12-23 à la demande du propriétaire. Destiné à être remis à un professionnel de l'identité visuelle.
> Statut : **proposition à valider**. Les points marqués **[À FOURNIR]** ou **[À DÉCIDER]** reviennent au propriétaire.
> Aucun secret dans ce document (le dépôt est public).

## 1. En bref

Winndere est le nom retenu pour une plateforme unique qui regroupe plusieurs services, **conçue par TIADRA Consortium**. Il faut une identité qui couvre ce qui existe, ce qui est prévu et ce qui n'est pas encore imaginé, sans être refaite à chaque ajout.

La mission n'est pas « un logo ». C'est un **système** : architecture de marques, logo, couleurs, typographie, iconographie, motifs, composants d'interface et règles d'extension.

## 2. Décisions à prendre avant de contacter un designer

| Id | Décision | Proposition par défaut |
|---|---|---|
| D1 | **Orthographe** : « Winndere » (deux n, comme la page Facebook) ou « Windere » (un n) | Une seule graphie partout ; « Winndere » après confirmation du sens et de l'orthographe par le propriétaire. Posséder les deux domaines si possible |
| D2 | **Domaine** : qui détient quoi, jusqu'à quand | Vérifier chez le registrar avant toute dépense de design |
| D3 | **Kaloum24** : nom du média à l'intérieur de Winndere, ou remplacé | Conservé, comme média de Winndere |
| D4 | **Lien avec TIADRA** : signature discrète, ou couleurs et symbole repris | Signature « conçu par TIADRA Consortium » ; identité propre à Winndere |
| D5 | **Identité actuelle** de Kaloum24 (indigo, ocre, médaillon, Unbounded, Charis SIL) | Point de départ à évaluer, que le designer peut garder ou remplacer en le justifiant |
| D6 | Budget et calendrier | Demander 2 ou 3 devis sur ce même cahier des charges |

## 3. Ce que la plateforme couvre

| Univers | En service | En préparation | Envisagé |
|---|---|---|---|
| **Informer** | Actualités, flash info, revue de presse, rubriques, audio | Contributeurs, fiche auteur | Blogs, newsletter |
| **Comprendre et apprendre (langues)** | Dictionnaire pulaar | Cours de pulaar (en brouillon) | Autres langues, écriture Adlam, voix |
| **Voir et situer** | Carte et galerie photos | Vitrine des métiers et commerces, cartes postales | Signalements sur carte |
| **Services pratiques** | Météo, prix, convertisseur, recherche, installation sur téléphone | Baromètre des prix enrichi | Appels d'offres, emplois, avis |
| **Échanger** | Partage WhatsApp et Facebook | Comptes, commentaires | Forum |

Le système doit permettre d'ajouter un sixième univers ou un nouveau service avec des règles écrites, sans redessiner la marque.

## 4. Architecture de marques (proposition)

```
TIADRA Consortium            (l'entreprise, qui signe)
└── Winndere                 (la plateforme, marque principale)
    ├── Kaloum24             (le média : actualités, presse)
    ├── Winndere <Langues>   (dictionnaire, cours) — nom à choisir
    ├── Winndere <Carte>     (photos, lieux, vitrine) — nom à choisir
    ├── Winndere <Services>  (météo, prix, convertisseur)
    └── Winndere <Forum>     (à venir)
```

Règle proposée : **un seul symbole et une seule typographie ; chaque univers se reconnaît à une couleur d'accent, un motif et un nom descriptif**. Pas de logo différent par service. Le designer doit comparer au moins deux modèles (marque unique, ou marques soutenues) et argumenter.

## 5. Intentions

- **Racines** : monde peul (Fuuta Jaloo et au-delà), Guinée, Afrique de l'Ouest.
- **Modernité** : technologie, service, outil du quotidien.
- **Sérieux éditorial** : lisibilité d'abord, confiance.
- **Ouverture** : accueillir d'autres langues et cultures de Guinée ; la plateforme ne doit pas paraître réservée à une seule communauté.

**À éviter** : folklore de carte postale, motifs copiés sans source, sens inventés à un symbole, couleurs politiques ou partisanes, lettres pulaar décoratives mal formées.

## 6. Contraintes techniques (non négociables)

| Sujet | Exigence |
|---|---|
| Écran | Mobile d'abord, lisible à 320 px ; logo reconnaissable en 16 px (favicon) et en avatar rond |
| Débit | Pages légères : SVG, WebP, peu de polices, pas d'animation lourde |
| Lettres | ɓ ɗ ŋ ƴ ɲ et leurs majuscules dans toutes les polices de texte |
| Écritures futures | Adlam (droite à gauche) ; N'Ko à terme |
| Polices | Licence libre (OFL) ou licence web payée et documentée |
| Accessibilité | Contraste WCAG AA, mode clair et sombre, mouvement réduit, couleur jamais seule porteuse d'information |
| Supports | Web, application installable, WhatsApp (statut 1080×1920), Facebook, impression A6 et noir et blanc, broderie ou gravure |
| Intégration | Couleurs et polices livrées sous forme de jetons CSS |

## 7. Ce que le propriétaire doit fournir

**Indispensable**
- [ ] Réponses D1 à D6.
- [ ] Une page « vision » : pourquoi Winndere, pour qui, ce que le nom signifie (avec ses mots).
- [ ] Trois adjectifs voulus et trois refusés.
- [ ] Publics par ordre de priorité (Conakry, Fouta, diaspora, étudiants, artisans, journalistes…).
- [ ] 10 références aimées et 5 détestées, avec une phrase « pourquoi » chacune.
- [ ] Fichiers existants : logo TIADRA, charte Kaloum24, captures du site, logos ou visuels déjà utilisés.
- [ ] Personne qui valide, et nombre de validateurs (idéalement un seul décideur).

**Utile**
- [ ] Vos propres photos (tissages, vannerie, architecture, paysages, objets), avec accord des personnes visibles.
- [ ] Avis de 2 ou 3 locuteurs ou personnes âgées sur les motifs et symboles.
- [ ] Le nom des services en pulaar, fourni par un locuteur.
- [ ] Liste des concurrents et des médias de référence.

### Dossier d'inspiration (à organiser)

| Dossier | Y mettre |
|---|---|
| `01-monde-peul` | leppi, calebasses, vannerie, coiffures, architecture des cases, écritures (Ajami, Adlam) |
| `02-guinee` | paysages, rues, enseignes peintes, marchés |
| `03-tech` | applications tout-en-un, tableaux de bord, cartes |
| `04-presse` | unes, maquettes de journaux, sites d'actualité |
| `05-illustrations` | styles de dessin et d'icônes |
| `06-a-eviter` | ce qui ne doit pas ressembler à Winndere |

Pour chaque image : source, auteur si connu, et « ce que j'aime ». Ces images servent à inspirer, pas à être reproduites.

## 8. Livrables attendus du designer

1. Synthèse de compréhension et plateforme de marque (mission, personnalité, ton).
2. Architecture de marques et règles de nommage.
3. **Trois pistes** créatives, montrées en situation (accueil mobile, article, fiche de dictionnaire, carte, statut WhatsApp, avatar).
4. Logo retenu : horizontal, vertical, symbole seul, monochrome, icône d'application ; zones de protection et usages interdits.
5. Couleurs (clair et sombre, contrastes mesurés) et couleur par univers.
6. Typographie avec preuve d'affichage des lettres pulaar.
7. Iconographie, motifs originaux, style d'illustration et de photo.
8. Composants d'interface : en-tête, navigation entre services, cartes, boutons, étiquettes, formulaires.
9. Gabarits : publication réseaux sociaux, présentation, carte de visite, affiche.
10. **Règle d'extension** : comment créer l'identité d'un nouveau service.
11. Guide de marque (PDF et web) et **tous les fichiers sources** (SVG, fichiers de travail, jetons).

## 9. Phases et critères de passage

| Phase | Contenu | On passe à la suite quand |
|---|---|---|
| **0 — Préparation** (propriétaire) | D1 à D6, domaines, éléments du §7 | Dossier complet, orthographe figée |
| **1 — Choix du prestataire** | 2 ou 3 devis, portfolios | Contrat signé |
| **2 — Découverte** | Atelier, audit de l'existant | Synthèse validée par écrit |
| **3 — Pistes** | 3 directions en situation | Une direction choisie |
| **4 — Test** | 5 à 10 personnes (dont non-lecteurs du français et locuteurs pulaar), sur téléphone | Retours traités |
| **5 — Système** | Livrables 4 à 11 | Contrôle des contraintes du §6 |
| **6 — Intégration** | Jetons CSS, logo, composants dans le site | Vérifié en production |

## 10. Choisir et contractualiser le prestataire

- Portfolio avec des **systèmes** de marque et des interfaces, pas seulement des logos.
- Expérience mobile et, si possible, des langues à caractères spéciaux.
- Contrat écrit : **cession des droits** (tous supports, sans limite de durée), remise des sources, licences des polices et images, nombre d'allers-retours, échéancier de paiement, originalité garantie.

## 11. Protection du nom

- Faire une **recherche d'antériorité** auprès de l'OAPI avant de finaliser le logo : un dépôt couvre ses 17 États membres, dont la Guinée, pour 10 ans renouvelables.
- Classes de Nice à examiner avec un mandataire : 9, 35, 38, 41, 42.
- Réserver les noms de domaine et les comptes sociaux dans la graphie retenue.

Ce document n'est pas un avis juridique.

## 12. Impacts sur le projet

- La règle « charte Tiadra confinée à `/pulaar/` » (`AGENTS.md` §4) reste en vigueur jusqu'à la livraison du nouveau système ; elle sera alors révisée.
- Ce plan prolonge le chantier S0b (`CHARTE_GRAPHIQUE.md`). En attendant : pas de nouvelle refonte visuelle majeure.
- Le passage de `kaloum24.onrender.com` au domaine définitif touche le référencement (`PLAN_SEO.md`) : à planifier avec la phase 6.
