# Kaloum24 — Charte graphique (S0b) : état et choix en attente

> Statut : **direction « indigo + ocre » (inspirée des références africaines de Samba) appliquée le 2026-11-21 — voir « Implémentation S0b » en bas.** Les 3 directions A/B/C ci-dessous sont l'historique. Aucun secret ici.

## 1. Constat (vérifié dans le code et en production, 2026-11-21)

- Les couleurs viennent du gabarit Wagtail « news-template » : *mackerel* `#26899E` / `#96D7E5` / `#1A2A2E` + gris. Ce n'est pas une identité Kaloum24.
- **Les polices Source Serif 4 et Source Sans 3 sont déclarées dans Tailwind mais jamais chargées** : le CSS compilé ne contient des `@font-face` que pour Source Code Pro. Les titres s'affichent donc avec la police serif/sans **par défaut de l'appareil** : le rendu varie d'un téléphone à l'autre.
- **Aucune des polices du site (ni Source Serif 4, Source Sans 3, Source Code Pro, ni Montserrat/Roboto Slab de `/pulaar/`) ne contient les lettres du Pulaar ɓ ɗ ŋ ƴ.** Ces lettres s'affichent par repli sur une autre police (visible, mais irrégulier). Mesuré sur les fichiers `.woff2` du dépôt avec fontTools.
- Couleurs ajoutées sans charte : rouge `#c8102e` du flash info, reflet du logo (provisoires).
- Logo : le nom « KALOUM24 » en texte (police de titre). **Conservé.**

## 2. Polices vérifiées pour les lettres du Pulaar

Couverture de ɓ ɗ ŋ ƴ (majuscules comprises) mesurée sur les fichiers `latin` + `latin-ext` de Fontsource :

| Police | ɓ ɗ ŋ ƴ Ɓ Ɗ Ŋ Ƴ | Rôle possible |
|---|---|---|
| Noto Sans, Noto Serif, Inter, Merriweather, Andika | **toutes présentes** | retenues |
| Source Sans 3 | manque ƴ Ƴ | écartée |
| Source Serif 4, Fraunces, Lora, IBM Plex (Sans/Serif), Work Sans | manque ɓ ɗ ƴ (et majuscules) | écartées |

Toutes les polices retenues sont sous licence libre (OFL). À auto-héberger en `woff2` (sous-ensembles latin + latin-ext) : pas de dépendance à Google, poids maîtrisé.

## 3. Les trois directions

| | **A — Encre** | **B — Drapeau** | **C — Terre** |
|---|---|---|---|
| Ambiance | presse sérieuse, sobre | couleurs guinéennes, identitaire | chaleureuse, humaine |
| Titres / texte | Merriweather / Noto Sans | Noto Serif / Inter | Noto Serif / Andika |
| Marque | bleu nuit `#12263A` | vert `#0B6B3A` | terre cuite `#A2411F` |
| Accent | bleu-vert `#0E7C86` | jaune `#FCD116` (aplat seulement) | ocre `#C98A1B` (aplat seulement) |
| Urgence (flash info) | `#C8102E` | `#CE1126` | `#B3261E` |
| Fond clair | `#FFFFFF` | `#FFFDF5` | `#FBF6EE` |
| Mode sombre | fond `#0F1A24` | fond `#0C1710` | fond `#1C1410` |

Contrastes calculés (WCAG, 4,5 minimum pour le texte) : tous les couples texte/fond, marque/fond, texte/étiquette et blanc/urgence sont ≥ 4,5 en clair et en sombre. **Règle** : le jaune (B) et l'ocre (C) ne servent jamais de couleur de texte sur fond clair (1,4 et 2,7).

Détails complets dans l'aperçu HTML.

## 4. À décider (propriétaire)

1. Direction A, B, C, ou mélange (ex. palette B avec polices A).
2. Logo : garder le nom en texte (défaut) ; faut-il un pictogramme (icône carrée pour WhatsApp, favicon) ? Si oui, un logo existant à reprendre, ou conception sur demande.
3. Mode sombre : conservé (défaut) ou retiré.

## 5. Mise en œuvre (après choix)

1. Variables CSS uniques `--k24-*` (couleurs, polices, espacements) ; suppression des couleurs en dur (`#c8102e` etc.).
2. Auto-hébergement des polices retenues (`static/fonts/`, `@font-face` avec `font-display: swap`) ; correction du chargement actuel.
3. Application : bandeau, accueil, cartes, article, étiquettes (Rédaction / Tribune / Contribution / Décryptage), boutons, formulaires. Gabarit `/pulaar/` : charte Tiadra, allégée le 2026-12-04 (plus de décors, pastilles de classes nominales en couleur, voir HANDOFF).
4. Tests : présence des `@font-face`, contraste, rendu des quatre lettres ; vérification en production sur téléphone.
5. Mettre à jour ce document avec la direction retenue et les jetons définitifs.

## Implémentation S0b (déployée le 2026-11-21)

Direction retenue : **indigo + ocre sur crème**, inspirée des photos de référence de Samba (cercles concentriques sculptés, indigo tissé, bandes de couvertures, vannerie). Les photos ne sont pas reproduites : motifs refaits à la main en SVG/CSS.

- Tokens `--k24-*` dans `kaloum24_v2/home/static/home/k24.css` : indigo #1E2B63, nuit #0E1433, ocre #E08A2E (ocre foncé #9A4F0B pour texte), crème #F6EEDF, sable #E8DAC0, rouille #A3442A, encre #141A33.
- Polices auto-hébergées (woff2, `home/static/home/fonts/`) : **Unbounded 600** (titres, nav) et **Charis SIL 400/700** (texte). Sous-ensemble latin-ext limité aux lettres ɓ ɗ ŋ ƴ ɲ ɛ ɔ ƙ + diacritiques : vérifié en production.
- Signature : médaillon concentrique (`medaillon.svg`, masque CSS) dans le logo (rotation lente) et le hero ; bande tissée ocre/indigo sous l'en-tête.
- Mode sombre : fond nuit indigo, liens ocre clair.
- Accessibilité : focus visible ocre, `prefers-reduced-motion` respecté.
- Fait ensuite : pages article, pied de page, mobile, recherche en français, teintes du gabarit remplacées. Reste : listes par rubrique, dictionnaire `/pulaar/`, Safari, et la diversification par page (voir « Une charte, plusieurs ambiances »).

## Images (2026-11-21)

- **Pas d'image dans ni près de l'en-tête** (retour du propriétaire) : la mosaïque photo et le balayage lumineux de la barre supérieure ont été retirés. Le damier sous l'en-tête reste.
- Photos libres Wikimedia Commons (CC0, CC BY, CC BY-SA, domaine public ; jamais ND), attribution obligatoire, page `/credits-images/`.
- Miniatures de la revue de presse : validées par le propriétaire.
- Produits (prix) : pictogrammes SVG dessinés pour Kaloum24 (trait indigo, aplats ocre), aucune photo tierce.
- Photos de référence du propriétaire : non utilisées tant que source et droits sont inconnus ; usage prévu en fond discret (teinte unique, faible contraste, léger mouvement).

## Principe : une charte, plusieurs ambiances (demande du propriétaire, 2026-11-21)

Le propriétaire veut une **hyperdiversification** : chaque type de page a son propre décor et ses propres éléments, au lieu d'un seul habillage répété. Se fait **au fil du temps**, page type par page type. Non planifié en sprint pour l'instant.

**Règle** : ce qui reste commun = les tokens `--k24-*` (couleurs, polices, contrastes, accessibilité, mouvement réduit). Ce qui change par page = motif, composition, mouvement, illustration. Chaque ambiance est un fichier CSS (+ JS léger) chargé **uniquement** sur sa page (poids maîtrisé pour les connexions lentes).

| Page type | Ambiance proposée (à valider) | État |
|---|---|---|
| Accueil | Le seuil (cercles), étoffes par rubrique, lettres du pulaar | **fait** |
| Article | Lecture calme, barre de progression | base faite, à enrichir |
| Liste / rubrique | À décider : une ambiance par rubrique (motif et teinte dominante propres) | à faire |
| Dictionnaire pulaar | Charte Tiadra conservée pour l'interface ; **texte en pulaar en Charis SIL** (2026-11-22, `86612d2`) ; motifs peuls seulement sur validation des locuteurs | **polices faites**, motifs à décider |
| Météo, Prix, Revue de presse | Une identité par service (données lisibles d'abord) | à faire |
| Pages cadre (À propos, mentions) | Sobre | à faire |

**Contraintes** : pas d'imitation de motifs réels sans source ; aucun sens inventé ; poids de page surveillé ; contraste ≥ 4,5 ; respect de « mouvement réduit ».

## Dictionnaire `/pulaar/` — police du texte en pulaar (2026-11-22)

Constat : Montserrat et Roboto Slab (charte Tiadra) ne contiennent pas ɓ ɗ ŋ ƴ ; ces lettres s'affichaient dans une police de secours, de forme irrégulière. Correction : `pulaar.css` charge **Charis SIL** (4 fichiers `woff2` dans `pulaar/static/pulaar/fonts/charis/`, mêmes sous-ensembles latin + latin-ext que le reste du site) sous le nom `Charis Pulaar`, appliquée à tout ce qui est balisé `lang="ff"` (mot vedette, définitions, exemples, formes variantes), à la prononciation, à la saisie de recherche et à l'index alphabétique. L'interface, les titres de page et les boutons gardent Montserrat / Roboto Slab. Règle : tout texte pulaar affiché dans `/pulaar/` doit porter `lang="ff"`. Vérifié en production (ɓ de « aaɓnde » rendu en Charis). Limite : l'API (IPA) n'est couverte que pour ɲ ɔ ɛ ; les autres symboles phonétiques demanderont une police API (ex. Charis SIL complet ou Gentium) quand les prononciations seront saisies.

## Dictionnaire `/pulaar/` — décor culturel (2026-11-22, `9835cf9`)

Demande du propriétaire : aller « à fond » sur la charte Tiadra pour `/pulaar/`, avec des éléments de culture qui bougent (calebasses, vache, pictogrammes), des motifs fractionnés, les éléments de référence déjà fournis (anneaux concentriques, vannerie, indigo tissé, bandes de couverture *leppi*). Il indique que la source des références est propre.

- **Motifs originaux** redessinés en SVG (aucune photo reproduite, aucun logo repris), générés par `v2/site/scripts/generer_motifs_pulaar.py` vers `pulaar/static/pulaar/img/decor/` : bande tissée à losanges à 60° (`leppi-h/v`), médaillon d'anneaux à frise en zigzag, étoile à 12 branches et petits carrés (`anneaux-*`), chevrons de vannerie (`vannerie-*`), vache (zébu de profil à facettes, cornes en lyre, un hexagone Tiadra sur le flanc), calebasse-bol et gourde (`*-or/bordeaux`). Palette Tiadra seulement. Formes seulement : **aucun sens attribué** aux motifs.
- **Placement** : anneaux qui tournent (300 s) dans l'angle de l'en-tête, bande leppi sous l'en-tête, frise leppi comme séparateur de bas de fiche, calebasse dans les états vides, **pied de page « transhumance »** (3 vaches qui traversent lentement sur un sol de vannerie), grands écrans : bande leppi verticale au bord gauche et pictogrammes très pâles en marge (calebasse et gourde qui se balancent). Toute la décoration est `aria-hidden`.
- **Accessibilité** : `prefers-reduced-motion` arrête toutes les animations (les vaches se figent à trois places fixes) ; contraste du texte inchangé (les pictogrammes de marge sont à 7 % d'opacité).
- **À valider par un locuteur / le propriétaire** : la forme des pictogrammes (vache, calebasse) et la lecture de « lépi » comme *leppi* (couverture tissée en bandes).
- **Piste suivante** : photos libres de Wikimedia Commons ou fichiers du propriétaire pour des illustrations réelles (instruments, objets) dans les fiches, avec crédit et droits vérifiés (champs d'illustration déjà prêts).

## Refonte Front-End S0b+ — « Presse de Conakry » (Lots R1 à R4, décembre 2026)

Le système éditorial unifié remplace progressivement l'habillage Wagtail starter (`mackerel-*`, `font-codepro`, styles inline) sur l'ensemble du portail Kaloum24 — **en gardant `/pulaar/` strictement isolé sur la charte Tiadra Consortium** (`.tc`, `--tc-*`, `Charis Pulaar` pour `lang="ff"`).

- **Socle Design System :** `v2/site/kaloum24_v2/home/static/home/k24-ds.css` (chargé globalement après `k24.css`, jamais sur `/pulaar/`). Jetons principaux `--k24-*` :
  - Mode clair : fond `#FFFFFF`, surface papier coton `#F7F3EA`, bordure `#D9D0BE`, encre `#141A33`, texte doux `#47506B`, lien indigo `#1E2B63`.
  - Mode sombre (`.dark`) : fond nuit `#0E1433`, surface `#161F4A`, bordure `#2D3B7A`, parchemin `#EFE6D2`, texte doux `#C6BEAA`, lien ocre clair `#F2B36B`.
  - Contrastes texte/fond vérifiés **WCAG AA (≥ 4,5:1)** ; l'ocre `#E08A2E` n'est utilisé qu'en aplat avec texte nuit `#0E1433` ou en filet/accent.
- **3 polices auto-hébergées (OFL, zéro CDN) :**
  1. `K24 Display` — **Unbounded 600** (titres, marque, chiffres clés) ;
  2. `K24 Texte` — **Charis SIL 400/700** (lecture éditoriale et caractères guinéens `ɓ ɗ ŋ ƴ ɲ`) ;
  3. `K24 UI` — **Inter 400/600** (`latin` + `latin-ext` contenant `ɓ ɗ ŋ ƴ`, ~23 Ko par graisse standard, pour menus, boutons, formulaires et tableaux).
- **5 univers visuels identifiables :**
  1. **Presse (Indigo `#1E2B63` / Ocre `#E08A2E`)** — Une immédiate, actualités, articles (PR #74, #82).
  2. **HORUS — Baromètre des prix (Latérite `#A3442A`)** — `/prix/`, comparateur, carte SVG, PEOA, analyses (`prix/static/prix/horus.css`).
  3. **Carte Guinée (Vert Fouta `#1F5E43`)** — `/galerie/` et `/galerie/contribuer/` (PR #83).
  4. **Communauté & Espace éditorial (Indigo nuit `#0E1433` / Or `#D19F5E`)** — `/compte/`, `/contributeurs/`, `/edition/` (PR #83).
  5. **Langues Pulaar (Bordeaux Tiadra `#5D2E38`)** — strictement isolé sur `/pulaar/`.
- **Accessibilité & mobilité (320 px+, Lot R4) :**
  - Lien d'évitement `.k24-skip` vers `#main-content` en tête de `base.html`.
  - Anneaux `:focus-visible` ocre (`3px solid var(--k24-ocre)`) sur tous les contrôles interactifs du design system.
  - Neutralisation complète des transitions/animations via `@media (prefers-reduced-motion: reduce)`.
  - Tous les tableaux `.k24-ed-table` enveloppés dans `.k24-table-wrap` (scroll horizontal tactile) et sous-formulaires commentaires `min-width: 0`.
  - Correctifs mode sombre sur `.cv-form` et `.k24-ecouter`.
- **PWA & budget statiques :**
  - `sw.js` précache désormais `k24-ds.css`, `horus.css`, `inter-400.woff2` et `inter-600.woff2` (en plus de `main.css`, `k24.css`, `vie.css`, `accueil.css`, `unbounded-600.woff2`, `charis-400.woff2`).
  - Les routes `/api/*` (dont `/api/horus/v1/`) sont exclues du cache Service Worker pour éviter toute donnée périmée.

## Préparation typographique Adlam (RTL — S6 Lot 2)

- **Feuille dédiée :** `v2/site/kaloum24_v2/home/static/home/adlam.css` (encapsulée dans `@layer foundations`, zéro CDN externe) + règles miroir isolées dans `pulaar/static/pulaar/css/pulaar.css`.
- **Variables :** `--k24-font-adlam` / `--tc-adlam` (`Noto Sans Adlam`, repli `Ebrima` puis police texte locale).
- **Attributs requis :** tout extrait ou article validé en Adlam doit porter `lang="ff-Adlm"` (avec `direction: rtl; unicode-bidi: isolate; text-align: start; line-height: 1.65`).
- **Règle éditoriale :** aucune conversion automatique latin ↔ Adlam présentée comme valide (**IA ≠ autorité linguistique**). Le fichier `.woff2` `Noto Sans Adlam` (OFL) pourra être auto-hébergé lors de la mise en ligne des premiers contenus validés.
