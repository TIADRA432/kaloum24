# Kaloum24 — Vitrine : métiers, commerces et lieux de Guinée, sur une carte

> **Plan révisé le 2026-12-13 (soir)** après les demandes du propriétaire : la carte au centre, tous les métiers (pas seulement mode et beauté), des comptes pour que chacun crée son profil « comme un réseau », un lien avec Facebook et les autres réseaux, des cartes postales, nos langues, nos cultures et nos façons de vivre.
> Le plan du matin (V0 → V2) est remplacé par les phases F0 → F4 du §9. Règles du projet inchangées : aucun contenu inventé (aucun artisan, aucun prix fictif), données personnelles au minimum (loi L/2016/037/AN), aucun secret dans le code, IA ≠ autorité linguistique.
> « Montrer le Bouddha » dans la demande dictée a été compris comme « montrer le **Fouta** » : la carte couvre donc toute la Guinée, pas seulement Conakry.

## 1. État au 2026-12-13

| Élément | État vérifié |
|---|---|
| Carte + galerie photos `/galerie/` | **En ligne** (200), carte Leaflet avec regroupement, contribution publique modérée. **0 photo publiée** : les 56 photos préparées le 12/12 n'ont pas encore été importées. |
| Vitrine V0 (app `vitrine`) | Codée et testée (304 tests), branche `agent/v0-vitrine-metiers`, commit `643d8c0`. **Pas en ligne.** Aucune donnée en production. |
| Modèle de la V0 | Déjà ouvert à tous les métiers : domaines, métiers, caractéristiques et valeurs se créent dans l'admin, sans code. Mais il ne connaît que la « réalisation », n'a **pas de carte**, pas de comptes. |

**Conséquence** : comme aucune donnée n'existe encore, c'est le bon moment pour refondre le modèle **avant** la première mise en ligne (phase F0), plutôt que de migrer des données plus tard.

## 2. Ce que dit le terrain (sources au §12)

| Constat | Conséquence pour la plateforme |
|---|---|
| Guinée, oct. 2026 : 5,17 M d'internautes (33,3 %), 4,35 M d'identités sur les réseaux sociaux (28 %). Audience publicitaire : **TikTok 4,35 M, Facebook 3,80 M, Instagram 228 000**. | TikTok et Facebook d'abord. Instagram est marginal : inutile de bâtir dessus. |
| Taux d'alphabétisation des adultes : 39,6 % (2018, dernière valeur de la Banque mondiale). | Pictogrammes, gros boutons, **voix** (notes vocales) à côté du texte. |
| 1 Go de données mobiles : 1,51 $ en moyenne en 2023. | Pages légères, photos réduites, rien de lourd chargé sans le demander. |
| Études au Kenya et au Nigeria : le **statut WhatsApp** sert de vitrine (stock, prix, travaux finis, promotions). À vérifier en Guinée, mais très probable. | Tout doit **sortir vers WhatsApp** : bouton de contact, image prête pour le statut. |
| Peu d'adresses de rue ; on se repère par des repères. Le renommage des avenues de Conakry (2024) visait ce problème. | Champ **repère** + quartier + **plus code** (code de lieu ouvert et gratuit) + bouton « Y aller ». |
| Écritures **Adlam** (pulaar) et **N'Ko** (maninka) dans Unicode, avec polices Noto ; les deux s'écrivent de droite à gauche. | Le site doit afficher ces écritures correctement. Les libellés en langues nationales viennent de locuteurs, pas de l'IA. |
| Concurrence : CoinAfrique (petites annonces, annoncé en Guinée par la presse, racheté par Autochek), Fifoow (place de marché guinéenne lancée en février 2026). | Ne pas faire « encore un site d'annonces ». Notre différence : **profil + carte + confiance éditoriale + langues**, et Kaloum24, média connu, derrière. |

## 3. Modèle objet révisé (POO)

Principe : **peu de classes Python, stables** ; tout le vocabulaire des métiers vit **dans les données** (admin). Ajouter « mécanicien », « vendeur de véhicules » ou « photographe » se fait sans code ni déploiement.

```
Compte (téléphone vérifié)  ──<  Membre (rôle : propriétaire | gestionnaire)  >──  Profil
Profil ──< Lieu                         (atelier, boutique, étal ; position + précision)
Profil ──< LienSocial                   (Facebook, TikTok, Instagram, YouTube, catalogue WhatsApp…)
Profil ──< Publication                  (une seule table, un « type » qui porte les règles)
Publication ──< Photo, NoteVocale ; >── Métier, Valeurs, Mots-clés, Saison, Lieu
Domaine ──< Métier ──< Caractéristique ──< Valeur (+ synonymes dans nos langues)
```

**Types de publication** = classes Python qui portent les règles (patron « stratégie »), stockées dans **une seule table** :

```
TypePublication (abstrait) : champs obligatoires, caractéristiques permises, visible sur la carte ?, licence ?
├── Realisation   « voici un travail que j'ai fait »  (tenue, coiffure, meuble, peinture, maison…)
├── Offre         « je vends / je loue / je propose » (véhicule, tissu, service…) — prix, état, disponibilité
├── PhotoDeLieu   « voici un lieu »  (rue, marché, paysage du Fouta…) — licence, date de prise ; va sur la carte
└── CartePostale  « photo + message + cadre » → image générée (§7.11)
```

| Objet | Champs principaux |
|---|---|
| **Profil** (remplace « Vitrine ») | type (artisan ou prestataire, commerce, créateur : photographe, vidéaste, artiste, contributeur qui montre sa ville, association ou institution), nom, adresse courte, présentation (texte **et/ou note vocale**), photo, métiers (0..n), langues parlées, contacts + **consentement à les publier**, niveau de confiance (§7.9), publié |
| **Lieu** | nom (« Atelier », « Boutique marché Madina »), position, **précision** (exacte / approchée ~100 m / quartier seulement / masquée), repère en texte, plus code (calculé), région → préfecture → commune → quartier, accueil (sur place / à domicile / se déplace), horaires |
| **Publication** | type, titre, description, note vocale, langue(s) du texte, métier (facultatif pour une photo de lieu), valeurs, mots-clés libres, saison, lieu, 1 à 10 photos, prix (min/max, « à débattre », « sur devis »), statut (brouillon → en attente → publiée / refusée / retirée), accords (personnes photographiées, droits sur la photo), licence |
| **Caractéristique** | libellé, choix multiple, ordre, **types de publication concernés** (ex. « Kilométrage » seulement pour une Offre) |
| **Valeur** | libellé français + **synonymes et libellés en pulaar, maninka, soussou…** (fournis et validés par des locuteurs), pictogramme facultatif |
| **LienSocial** | réseau, adresse, code de vérification, vérifié le, vérifié par |
| **Saison** | nom (« Tabaski 2027 »), dates, page dédiée |
| **Signalement** | publication ou profil, motif, statut, décision (journal) |

La galerie actuelle (`PhotoGeo`) reste telle quelle : la rédaction et les contributions anonymes continuent d'y passer. Les deux sources alimentent **la même carte** (§4). Une fusion des deux modèles pourra être décidée plus tard, données réelles en main.

## 4. La carte au centre

- **Une carte unique** (`/carte/`) avec des calques qu'on allume ou éteint : photos de la galerie, ateliers et boutiques, publications localisées, cartes postales. Filtres : type, métier, valeurs, quartier ou région, « vérifiés seulement ».
- **Carte ↔ grille** comme dans la galerie : un clic sur un groupe filtre la grille façon Pinterest, un clic sur une vignette centre la carte. Sur téléphone, un bouton bascule entre carte et grille. Chaque page métier et chaque profil a sa petite carte.
- **Toute la Guinée** : Conakry par défaut, boutons de zoom rapide par région (Basse-Guinée, Moyenne-Guinée / Fouta, Haute-Guinée, Guinée forestière). La liste officielle des régions, préfectures et communes sera **importée d'une source vérifiée**, pas saisie de mémoire.
- **Vie privée** : celui qui travaille chez lui choisit « quartier seulement » (par défaut) : pas de point, juste un compteur par quartier. Une position « approchée » est arrondie comme dans la galerie (~100 m). **Jamais** l'adresse exacte d'un domicile.
- **« Autour de moi »** : la position du téléphone sert au tri **dans le navigateur** et n'est pas envoyée au serveur.
- **« Y aller »** : lien `geo:` (ouvre l'application de cartes du téléphone), lien OpenStreetMap, plus code et repère à copier ou à envoyer sur WhatsApp.
- **Saisie** : l'artisan pose son point sur la carte, prend la position de son téléphone ou tape un plus code.
- **Technique** : on réutilise Leaflet, le regroupement des marqueurs et PhotoSwipe, déjà en production ; GeoJSON mis en cache, comme `/galerie/geojson/`. Tuiles OSM selon leurs règles ; prévoir un fournisseur de tuiles dédié si l'audience grandit.

## 5. Comptes : chacun crée son profil

- **Identité = numéro de téléphone**, sans mot de passe obligatoire : un code à usage unique à chaque connexion. Bibliothèque : **django-allauth 65.23.1** (compatible Django 6.0) ; elle gère la connexion par téléphone et propose aussi Facebook, Google et TikTok si on les veut plus tard.
- **Envoi du code**, trois options :

| Option | Coût | Pour | Contre |
|---|---|---|---|
| **SMS Orange (API « SMS Guinea Conakry »)** — recommandé | Prix affichés : 500 SMS = 100 000 GNF (200 GNF/SMS) ; 5 000 = 750 000 GNF ; 50 000 = 5 000 000 GNF | Local, tous opérateurs guinéens, payable en Orange Money ; ~1 000 inscriptions ≈ 200 000 à 300 000 GNF avec les renvois | Paquets à durée limitée (30 à 60 jours) ; tarifs à reconfirmer à l'achat |
| **WhatsApp « code inversé »** | Les messages **envoyés par l'utilisateur** à l'entreprise ne sont pas facturés par Meta | L'artisan touche un lien `wa.me` qui ouvre WhatsApp avec un code pré-rempli vers le numéro Kaloum24 ; le serveur reçoit le message : numéro prouvé, presque gratuit | Exige un compte WhatsApp Business Platform (numéro dédié, portefeuille Meta, webhook) ; une réponse WhatsApp est payante depuis le 1er oct. 2026 au-delà de 1 000 par mois et par numéro, d'où une confirmation affichée sur la page web, sans réponse WhatsApp |
| Code WhatsApp classique (modèle « authentification ») | Payant à chaque message (environ 0,004 $ « Reste de l'Afrique » d'après un tableau d'intégrateur ; classement de la Guinée à confirmer sur la grille de Meta) | Familier | Payant, et même dépendance à Meta |

- **Parcours** : « Je montre mon travail / mon commerce / mes photos » → assistant en 4 écrans (métier, lieu, contact, première publication), pictogrammes, note vocale possible → publications **en attente** → validation par la rédaction → en ligne. Après plusieurs publications validées sans problème : **compte de confiance**, publication directe et contrôle après coup.
- **Espace « Mon profil »** sur le site public, pensé pour le téléphone (pas l'admin Wagtail) : photos réduites dans le navigateur (module déjà écrit pour la galerie), envoi une par une.
- **Plusieurs personnes par profil** (atelier familial, assistant) et plusieurs profils par personne.
- **Données personnelles** : numéro jamais publié sans accord, suppression du compte par l'utilisateur, conservation minimale, politique de confidentialité publiée, **validation juridique** avant l'ouverture.
- **Anti-abus** : un compte par numéro, limites de fréquence, signalement, **liste de catégories interdites** à valider (armes, médicaments, faux documents, espèces protégées…), catégories sensibles modérées a priori (terrains et immobilier, véhicules).

## 6. Facebook et les autres réseaux : relier, vérifier, montrer

| Besoin | Possible ? | Recommandation |
|---|---|---|
| **Afficher ses réseaux** sur le profil (Facebook, TikTok, Instagram, YouTube, catalogue WhatsApp Business `wa.me/c/<numéro>`) | Oui, simples liens | **F1** |
| **Prouver que la page Facebook ou TikTok est bien à lui** | Par l'API Facebook : il faut la permission `pages_show_list` en accès avancé, donc examen de l'application **et** vérification d'entreprise par Meta. Lire automatiquement une page Facebook sans l'API est interdit par les conditions de Meta. | **F1 : vérification par code.** On donne un code (`K24-7F3Q`) que l'artisan met dans la description de sa page ou de son profil TikTok, ou publie une fois. La rédaction **ouvre la page et contrôle à la main**, puis valide. Badge « Page Facebook vérifiée ». L'artisan peut ensuite retirer le code. |
| **Montrer quelques publications Facebook, Instagram ou TikTok** sur son profil | Oui : depuis le **15 juin 2026**, les oEmbed de Meta pour les publications publiques s'appellent **sans jeton ni examen** ; l'oEmbed TikTok est public (TikTok annonce remplacer bientôt « Embed Videos » par son « Embed Player »). | **F2**, au plus 3 par profil, en **façade** : une carte légère « Voir sur Facebook » ; le lecteur de Meta ou TikTok (lourd, traceurs) ne se charge **qu'au toucher**. |
| **Importer ses photos Instagram** | Seulement pour les comptes professionnels, avec examen par Meta (l'API pour comptes personnels a fermé le 4 déc. 2024). | **Non** : 228 000 utilisateurs d'Instagram en Guinée, le coût ne se justifie pas. |
| **Publier depuis Kaloum24 sur sa page Facebook** | Permissions d'écriture sur les pages = examen + vérification d'entreprise | **Non.** À la place : Kaloum24 **fabrique l'image** (statut WhatsApp, Facebook, TikTok) et l'artisan la publie lui-même (§7.1). |
| **Se connecter avec Facebook, Google ou TikTok** | Oui (fournisseurs django-allauth), mais cela prouve seulement qu'il a un compte, pas qu'il possède une page | **Plus tard**, comme confort, si les artisans le demandent. Conditions de Meta à vérifier à ce moment-là. |

## 7. Fonctions pensées pour la Guinée et l'Afrique de l'Ouest

1. **WhatsApp d'abord.** Bouton « Écrire sur WhatsApp » avec un message pré-rempli contenant le lien de la publication. Bouton **« Partager en statut »** : image 1080×1920 (photo, nom, métier, quartier, lien court et QR code) ; variante 1080×1350 pour Facebook. Une image par publication, générée à la demande et mise en cache.
2. **La voix.** Présentation et descriptions en **note vocale** (pulaar, soussou, maninka, français…), lues sur la page. Environ 200 Ko par minute en Opus. Aucune transcription automatique présentée comme fiable.
3. **Nos langues et nos écritures.** Interface en français d'abord ; libellés des métiers et des valeurs avec leurs équivalents en langues nationales, **fournis et validés par des locuteurs**, utilisés aussi pour la recherche (« lépi » trouve aussi son nom pulaar). Affichage correct de l'**Adlam** et du **N'Ko** (police chargée seulement si la page en contient, sens d'écriture automatique). Lien avec le sprint S6 de `PLAN_EVOLUTION.md`.
4. **Pictogrammes** pour les métiers et les filtres, gros boutons, peu de texte obligatoire.
5. **Économe en données.** Moins de 100 Ko de photos à l'ouverture d'une page ; mode « économie de données » (vignettes seules, vidéos et lecteurs externes jamais chargés d'office).
6. **Adresse sans rue.** Quartier + repère (« en face de la station, derrière la mosquée ») + plus code + « Y aller ».
7. **Prix à notre façon.** GNF, « à débattre », « sur devis » ; caractéristiques propres au métier, à valider par les gens du métier (en couture : tissu apporté par le client ou fourni par l'atelier).
8. **Saisons et fêtes.** Collections transversales gérées par la rédaction : Tabaski, Ramadan et Korité, saison des mariages, rentrée scolaire, fin d'année, fête du 2 octobre. Chaque saison a sa page et son filtre.
9. **Confiance, contre les arnaques.** Trois niveaux affichés : numéro vérifié → réseau social vérifié → **rencontré par la rédaction**. Rappel « ne payez jamais d'acompte avant d'avoir vu » sur chaque contact, signalement en un geste, pas de notes ni d'avis au début (faux avis, diffamation).
10. **Photographes et créateurs.** Crédit et licence choisis (CC BY 4.0, CC BY-SA, tous droits réservés), bandeau de crédit facultatif sur l'image, jamais plus de 2048 px servis, métadonnées retirées comme dans la galerie.
11. **Cartes postales de Guinée.** À partir d'une photo de la galerie (licence libre) ou de la sienne : message dans n'importe quelle langue et écriture, choix d'un cadre, puis génération d'une **image pour WhatsApp** (1080×1350) et d'un **PDF A6 imprimable** (148 × 105 mm à 300 dpi, soit 1748 × 1240 px), avec crédit et licence imprimés et un lien vers le lieu sur la carte. Privée par défaut (lien seul) ; publique sur la carte seulement après modération.
12. **Véhicules et autres offres.** Vocabulaire proposé, à valider : marque, modèle, année, carburant, boîte, kilométrage, état, dédouané. Avertissement anti-arnaque renforcé. Ce n'est pas le cœur du projet : CoinAfrique y est déjà.
13. **Plus tard** : version anglaise pour la diaspora, prix indicatif en euros (dépend d'une source officielle de taux de change), ouverture au Mali, au Sénégal et en Guinée-Bissau (pays du lieu, numéros étrangers déjà acceptés par le champ WhatsApp), mise en avant payante clairement signalée, payée en Orange Money ou MTN MoMo (API à étudier).

## 8. Ce que devient la V0 déjà codée

Presque tout est réutilisé : vocabulaire piloté par les données, pipeline photo sans métadonnées, filtres, pages, WhatsApp avec consentement, tests. Changements de F0 : `Vitrine` → `Profil`, `Realisation` → `Publication` avec un type, ajout de `Lieu` et de la carte. **Aucune donnée n'existe en production** : on réécrit la migration initiale sans migration de données.

**Recommandation franche** : ne pas mettre la V0 en ligne telle quelle. Elle n'a pas de carte, et sa mise en ligne suivie d'une refonte coûterait une migration pour rien. Les artisans ne seront de toute façon pas inscrits avant le choix du métier pilote.

## 9. Phases

| Phase | Contenu | Critères de réussite (vérifiés en production) | Taille | Propriétaire |
|---|---|---|---|---|
| **F0 — Fondations + carte** | Refonte du modèle (§3), types Réalisation et Offre, Lieu avec précision, repère, plus code et « Y aller », **carte unique** `/carte/` (galerie + lieux + publications) liée à la grille, petites cartes sur les pages, profils gérés par la rédaction dans l'admin (comme la V0) | Un profil de test avec lieu « quartier seulement » n'affiche aucun point ; un lieu « exact » s'affiche ; filtre métier synchronisé carte ↔ grille ; « Y aller » ouvre l'application de cartes ; aucune métadonnée dans les photos | M | Métier et quartier pilotes ; valider le vocabulaire |
| **F1 — Comptes et inscription** | allauth + code par SMS Orange, assistant d'inscription, espace « Mon profil », modération et niveau de confiance, liens sociaux et **vérification par code**, signalement, suppression de compte, charte et politique de confidentialité | Inscription complète sur un vrai téléphone ; publication en attente invisible ; lien Facebook validé à la main affiche le badge ; compte supprimé = profil et numéro effacés | L | Acheter le paquet SMS et saisir la clé dans Render ; valider charte et catégories interdites ; idéalement avis d'un juriste |
| **F2 — Partage et cartes postales** | Images statut et Facebook, cartes postales (image + PDF A6), publications Facebook/TikTok en façade, favoris sur le téléphone, saisons, type PhotoDeLieu | Image de statut correcte sur WhatsApp ; carte postale imprimable ; aucun script de Meta ou TikTok chargé avant un toucher | M | Choisir les cadres de cartes postales |
| **F3 — Voix et langues** | Notes vocales, libellés en langues nationales, recherche par synonymes, Adlam et N'Ko | Note vocale enregistrée et lue sur Android ; libellé pulaar validé par un locuteur affiché et trouvé par la recherche | M | Fournir ou faire valider les libellés |
| **F4 — Visiteurs** | Comptes visiteurs, tableaux façon Pinterest, suivre un profil | Dépend de C1 (`PLAN_COMMUNAUTE.md`) | M | — |
| **À étudier** | WhatsApp Business Platform (code inversé, notifications), connexion Facebook/Google/TikTok, mise en avant payante, autres pays | — | — | Décider le moment venu |

## 10. Coûts et limites

- **Stockage** : offre gratuite Supabase = 1 Go de fichiers et 5 Go de transfert par mois (+ 5 Go en cache). Avec ~300 à 450 Ko par photo et ses formats, cela fait 2 500 à 3 500 photos pour **tout** le site, notes vocales comprises. **Avant F1 (comptes ouverts), il faut un stockage payant ou un autre fournisseur** : coût à chiffrer.
- **Render gratuit (512 Mo)** : suffit pour F0 ; génération d'images (statuts, cartes postales) à la demande puis mise en cache.
- **SMS** : ~200 GNF par code, renvois compris dans l'estimation du §5.
- **Le vrai coût est humain** : modération (au moins deux personnes formées avant d'ouvrir les comptes), vérification des réseaux sociaux, visites « rencontré par la rédaction ».

## 11. Décisions attendues du propriétaire

1. **Refondre avant la mise en ligne (F0, recommandé)** ou mettre la V0 en ligne telle quelle ?
2. Envoi des codes : **SMS Orange (recommandé)**, WhatsApp « code inversé », ou les deux ?
3. Comptes ouverts à tous dès F1, ou **sur invitation pour le métier pilote** d'abord (recommandé) ?
4. Catégories interdites et sensibles : terrains et immobilier ? véhicules ?
5. Nom de la rubrique : « Vitrine » ou un nom en langue nationale proposé par des locuteurs ?
6. Métier pilote, quartier pilote, qui inscrit et qui modère.

## 12. Sources

- Usages : DataReportal, *Digital 2027: Guinea* (5 nov. 2026) — https://datareportal.com/reports/digital-2027-guinea ; Banque mondiale, taux d'alphabétisation des adultes, Guinée (SE.ADT.LITR.ZS) ; Statista, prix d'1 Go en Guinée (2023) ; TechTrends Kenya (mai 2026), étude sur WhatsApp et les commerçantes au Kenya et au Nigeria.
- Concurrence : TechCabal (rachat de CoinAfrique par Autochek) ; Digital Business Africa (CoinAfrique en Guinée) ; We Are Tech Africa (Fifoow, février 2026).
- Meta : fin de l'Instagram Basic Display API au 4 déc. 2024 (blog Meta for Developers, TechCrunch) ; accès avancé = examen + vérification d'entreprise (documentation Meta « Access Levels », « Access Verification ») ; oEmbed sans jeton, 15 juin 2026 (blog Meta for Developers) ; interdiction de la collecte automatisée hors API (Meta, « Automated Data Collection ») ; lien de catalogue `wa.me/c/` (documentation WhatsApp Business Platform).
- WhatsApp Business Platform : tarification par message depuis le 1er juil. 2025, messages de service payants depuis le 1er oct. 2026 avec 1 000 gratuits par mois et par numéro, messages entrants non facturés (documentation Meta « Pricing ») ; tarifs « Reste de l'Afrique » (tableau SleekFlow, juil. 2026).
- SMS : Orange Developer, « SMS Guinea Conakry », page tarifs — https://developer.orange.com/apis/sms-gn/pricing
- Comptes : django-allauth, documentation « Phone » et paquet 65.23.1 (classificateur Django 6.0, fournisseurs facebook, google, tiktok, instagram).
- TikTok : documentation « Embed Videos » et « Embed Player » (TikTok for Developers, 2026).
- Écritures : Unicode (Adlam, version 9.0, 2016 ; N'Ko, version 5.0) ; note technique Unicode UTN #58 (Noto Sans Adlam fournie avec Android et iOS) ; W3C, ressources N'Ko.
- Adressage : Open Location Code (licence Apache 2.0, plus codes gratuits) ; Guinéenews, renommage des avenues de Conakry (oct. 2024).
