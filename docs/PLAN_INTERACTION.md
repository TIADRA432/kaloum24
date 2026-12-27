# Kaloum24 / Winndere — Interaction, notifications et contributions des lecteurs

> Rédigé le 2026-12-23 · **Révisé le 2026-12-27 à la demande du propriétaire** (priorité stratégique : acquisition maximale de données visiteurs et lecteurs *first-party*, dans un cadre déclaré et consenti).
> **Plan seulement : rien de ce document n'est à construire sans le « go » du propriétaire.**
> Complète `PLAN_EVOLUTION.md`, `PLAN_COMMUNAUTE.md`, `PLAN_COURS_PULAAR.md` et `PLAN_OBSERVATOIRE_PRIX.md`.

## 1. But et règles

But : un site vivant qui **connaît finement son audience et bâtit une base propriétaire de lecteurs engagés** (données *first-party* dans notre base), où le lecteur est prévenu de ce qui l'intéresse, réagit, s'inscrit, contribue et retrouve ses préférences.

Règles non négociables (cadre légal Guinée L/2016/037/AN & L/2016/035/AN et confiance lecteur) :
1. **Collecte maximale, mais toujours déclarée et consentie.** On multiplie les points d'entrée utiles (mesure comportementale propriétaire, inscription lettre/WhatsApp, profils enrichis, sondages, comptes lecteurs), mais **jamais en cachette** : chaque collecte a une finalité affichée, un accord explicite par usage (alertes, lettre, statistiques, profil) et figure dans la politique de confidentialité.
2. **Demander au bon moment avec une vraie contrepartie** : fin d'article, résultat de quiz/cours, envoi d'une contribution, 2e visite — toujours en échange d'une valeur concrète (résumés, alertes, sauvegarde de progression, favoris, suivi). Un refus au navigateur ne peut généralement pas être redemandé : d'abord notre propre question, puis celle du navigateur.
3. **Peu et utile en envoi sortant** : plafond d'envois, heures calmes (21 h – 7 h, heure de Conakry), désinscription en un geste.
4. **Aucune alerte sur une information non vérifiée.** Une alerte ne se rattrape pas.
5. **Données sensibles exclues et droits garantis** (loi L/2016/037/AN) : pas de collecte d'opinion politique, de religion, de santé ni de position GPS cachée ; droit d'accès, de rectification et de suppression garanti ; aucune donnée de contact jamais rendue publique ni incluse dans un e-mail d'avis non chiffré.
6. Pas de fausse urgence, pas de compteur inventé, pas de case précochée.

## 2. Ce qui existe déjà (relevé dans le code le 2026-12-23)

| Élément | État |
|---|---|
| Application installable, lecture hors ligne (manifest, service worker) | En place ; **aucune notification poussée** |
| Flux RSS | En place |
| Partage WhatsApp, Facebook, copie du lien | En place |
| Bandeau cookies (Google Analytics, refus par défaut) | En place ; ne couvre que la mesure d'audience |
| Bloc lettre d'information au pied de page | Renvoie vers un lien externe réglé dans l'admin ; aucune liste gérée par le site |
| Contributions pulaar et galerie, avec consentement | En place |
| E-mail | Réglé par `EMAIL_HOST` ; sans lui, les messages vont seulement dans les journaux |

**À vérifier en premier** : sur l'offre gratuite, Render bloque les ports SMTP 25, 465 et 587 (changelog du 2025-09-16). Un envoi SMTP, par exemple l'avis de modération de la galerie, ne peut pas partir sur ces ports. Il faut passer par l'API HTTPS d'un service d'e-mail.

## 3. Carte des événements

### Lecteur (seulement ce qu'il a choisi de suivre)

| Événement | Canal proposé |
|---|---|
| Alerte importante (rare, décidée par la rédaction) | Poussée, chaîne WhatsApp |
| Nouvel article d'une rubrique, d'un auteur ou d'un sujet suivi | Poussée ou résumé |
| Mise à jour ou correction d'un article suivi | Poussée ou sur le site |
| Résumé du jour ou de la semaine | E-mail, chaîne WhatsApp |
| Réponse à mon commentaire, mention | Sur le site, e-mail |
| Nouvelle leçon de pulaar, mot du jour, reprise d'une leçon | Poussée, sur le site |
| Nouveau relevé de prix sur un produit suivi | Résumé |
| Météo forte, à partir d'une source officielle | Poussée (à étudier) |
| Nouvelle photo ou nouveau lieu dans une zone suivie | Résumé |
| Plus tard : sujet de forum suivi, offre d'emploi, appel d'offres | Selon préférence |

### Contributeur (suivi de ce qu'il envoie)

Proposition reçue → en relecture → question de l'équipe → acceptée et publiée (avec le lien) ou refusée (avec le motif). Vaut pour : mot ou audio pulaar, photo, article ou tribune, relevé de prix, correction, information signalée.

### Équipe

Nouvelle proposition, commentaire à modérer, signalement d'abus, demande de droit de réponse ou de retrait (prioritaire), erreur signalée, échec d'envoi, site indisponible, résumé quotidien de ce qui attend. Un avis par file et non par élément, pour éviter la saturation.

## 4. Toutes les façons d'interagir

| Interaction | Ce que fait le lecteur | Garde-fou | Effort |
|---|---|---|---|
| Suivre une rubrique, un auteur, un sujet | Un bouton « Suivre » | Sans compte au début | S |
| « J'ai une information » | Texte, photo ou audio | Jamais publié tel quel ; ne pas promettre l'anonymat ni la sécurité absolue | M |
| « Signaler une erreur » sur chaque article | Phrase et remarque | File de correction, historique visible | S |
| Réactions « Pertinent / Utile / À débattre » | Un geste | Une par appareil, limite de fréquence | S |
| Question de la semaine, sondage | Vote | Affiché « non représentatif » ; prudence en période électorale | S |
| « Posez votre question à la rédaction » | Question | Sélection humaine | S |
| Témoignage, appel à contributions sur un sujet | Formulaire | Identité vérifiée avant publication | M |
| Commentaires et comptes | Voir `PLAN_COMMUNAUTE.md` | Modération préalable | M à L |
| Quiz et progression pulaar | Jouer, reprendre | Progression sur l'appareil au début | S |
| Proposer un mot, une photo, un prix, un lieu | Formulaires | Relecture ; existant pour pulaar et galerie | S à M |
| « En direct » sur un événement | Lire, envoyer une question | Une personne de permanence, sinon ne pas ouvrir | M |
| Historique « Mes contributions » | Voir l'état de ses envois | Lien privé ou compte | M |

Vivacité sans envoi : bandeau « Nouveau depuis votre dernière visite » (mémorisé sur l'appareil), heure de dernière mise à jour, brèves horodatées.

## 4 bis. Stratégie d'acquisition de données visiteurs (first-party)

Objectif fixé le 2026-12-27 : **ne plus dépendre uniquement de Google Analytics** (bloqué par une part croissante des navigateurs et peu actionnable localement) et **construire dans Supabase/PostgreSQL un actif d'audience propriétaire** exploitable par la rédaction et le produit, en trois étages complémentaires :

| Étage | Données collectées | Mécanisme & base légale | Valeur pour Kaloum24 |
|---|---|---|---|
| **1. Mesure propriétaire (comportementale)** | Pages vues, rubriques, origine (referrer/UTM), profondeur de lecture (25 / 50 / 75 / 100 %), temps de lecture effectif, clics de partage, recherches internes (`/search/`, `/pulaar/` dont requêtes sans résultat), clics d'exercices/leçons pulaar, type d'appareil / largeur d'écran | Compteurs agrégés anonymes côté serveur (sans cookie ni PII) pour les volumes de base ; suivi de session/parcours fin activé **avec accord** sur le bandeau statistiques (remplace ou complète GA4) | Connaître les sujets qui retiennent vraiment, les mots pulaar manquants les plus cherchés, les horaires de pointe Guinée/diaspora |
| **2. Captation volontaire de contacts & profils** | E-mail, numéro WhatsApp/téléphone, prénom/nom, ville/préfecture, pays (Guinée / diaspora), langues parlées (FR, pulaar, soussou, maninka…), rubriques préférées, tranche d'âge, secteur/métier | Blocs d'inscription contextualisés (fin d'article, accueil, dictionnaire, fin de leçon pulaar), sondages / question de la semaine, formulaires enrichis (« J'ai une information », « Proposer un mot », « Galerie ») — **chaque champ facultatif avec finalité affichée et case d'accord non précochée** | Base directe d'abonnés (lettre, WhatsApp, alertes), ciblage éditorial et linguistique, indépendance vis-à-vis des algorithmes sociaux |
| **3. Comptes lecteurs légers (avancés dès N3–N4)** | Compte unifié (e-mail ou lien magique), profil complet volontaire, historique de progression cours pulaar, articles favoris, rubriques suivies, historique des contributions | Création en un geste motivée par une valeur concrète (ne pas perdre sa progression pulaar en changeant de téléphone, sauvegarder ses articles, suivre ses propositions, commenter) | Fidélisation long terme et connaissance fine de la communauté active |

**Tableau de bord Audience & Insights (Wagtail Admin)** : vue réservée à l'équipe regroupant top articles (vues + lecture complète + réactions), top recherches `/search/` et `/pulaar/` (avec filtre « 0 résultat »), croissance des abonnés/contacts par canal, répartition ville/pays/rubrique, et export CSV protégé par permission dédiée.

## 5. Canaux et contraintes

| Canal | Intérêt | Contraintes |
|---|---|---|
| Sur le site | Aucun accord technique, gratuit | Ne touche que les visiteurs qui reviennent |
| Notification poussée (Web Push, clés VAPID) | Directe, sans frais par message pour le standard | Sur iPhone et iPad : iOS 16.4+ et site ajouté à l'écran d'accueil, demande après un geste. Les navigateurs intégrés à WhatsApp ou Facebook sont à tester, ils risquent de ne pas la proposer |
| Chaîne WhatsApp | Usage courant, les abonnés restent discrets | Publication **manuelle** depuis l'application : aucune API officielle de chaîne trouvée. Ne pas utiliser de passerelle non officielle (risque de blocage du compte) |
| E-mail | Résumés, réponses, suivi | Offre gratuite Brevo : 300 envois par jour ; nom de domaine à soi nécessaire pour une bonne délivrabilité |
| Page Facebook | Relais | Voir F1–F5 dans `PLAN_EVOLUTION.md` |
| RSS | Déjà là | Public restreint |
| SMS | Sans Internet | Payant, tarif à demander ; réservé à plus tard |

## 6. Parcours d'accord

1. Première visite : **seulement** le bandeau cookies, avec « Refuser » aussi visible qu'« Accepter ».
2. Après un article lu jusqu'au bout ou à la 2e visite : carte discrète « Être prévenu quand il y a du nouveau ? », avec choix des rubriques.
3. Si oui : demande du navigateur. Si non : ne pas redemander avant 30 jours.
4. iPhone hors écran d'accueil : expliquer l'installation, ou proposer la chaîne WhatsApp.
5. Après un envoi : « Voulez-vous savoir ce qu'il devient ? », contact facultatif.
6. Page « Mes préférences » : tout voir, tout couper, tout effacer.

Informations qu'on peut demander explicitement (chaque champ facultatif, avec sa finalité affichée et accord dédié non précoché) : e-mail (lettre, suivi, compte), numéro téléphone/WhatsApp (alertes ou rappel rédaction), nom/prénom (signature ou suivi), ville/préfecture et pays (météo, prix locaux, carte audience Guinée/diaspora), langue(s) parlée(s) (FR, pulaar, soussou, maninka…), rubriques préférées, tranche d'âge et secteur/métier (études d'audience anonymisées). Jamais de donnée sensible non justifiée (santé, opinion politique, religion) ni de position GPS prélevée à l'insu du visiteur.

Les cookies/statistiques, la lettre/contacts et les notifications sont **des accords séparés**.

## 7. Architecture proposée (à confirmer au démarrage)

- Deux applications (ou modules dans `interaction`) :
  - `interaction` : réactions, signalements « J'ai une information », sondages, abonnés/profils volontaires (e-mail/WhatsApp/préférences/consentements horodatés), file d'attente d'envoi.
  - `audience` (first-party) : compteurs agrégés journaliers (articles, rubriques, recherches `/search/` & `/pulaar/`), événements de lecture consentis (profondeur, temps, partages), tableau de bord **Audience & Insights** dans Wagtail Admin (RLS activée sur toutes les nouvelles tables Supabase).
- Publication Wagtail → événement ; case « Envoyer une alerte » **décochée par défaut**, réservée à un rôle, avec aperçu avant envoi.
- Une panne d'un service d'envoi ne doit jamais bloquer la publication.
- **Limite Render gratuit** : pas de tâche permanente et mise en veille du service. Début : écritures légères (agrégats/lots) sans bloquer le rendu des pages ; envoi déclenché après publication par petits lots ; résumés et relances demandent un planificateur externe ou une offre payante.
- Secrets (clés VAPID, clé d'API e-mail) uniquement en variables d'environnement.
- Aucun script tiers lourd ajouté sans nécessité : privilégier la collecte propriétaire légère (< 3 Ko) pour préserver les données mobiles.

## 8. Droit et sécurité

- Politique de confidentialité publiée avant la première collecte ; durées de conservation ; droit d'accès et de suppression. **Validation par un juriste requise** (L/2016/037/AN, et L/2016/035/AN pour les messages publicitaires).
- Les informations signalées peuvent exposer des personnes : accès restreint, métadonnées des photos retirées, jamais de nom de source dans un avis envoyé.
- Anti-abus : limite de fréquence, anti-robots, signalement, blocage.
- Les rubriques suivies peuvent révéler des opinions : les garder liées à un abonnement anonyme tant qu'il n'y a pas de compte.

## 9. Phases

| Id | Contenu | Taille | Critère de réussite |
|---|---|---|---|
| N0 | Politique de confidentialité, choix du service d'e-mail par API, avis à l'équipe qui arrivent vraiment | S | Une proposition test déclenche un avis reçu |
| N1 | Sans compte : « Signaler une erreur » (**fait**, PR #50), « J'ai une information » (avec contact/lieu structurés facultatifs), réactions articles (*Pertinent / Utile / À débattre*), « Nouveau depuis votre visite », lien chaîne WhatsApp | M | Réactions comptabilisées, envoi « J'ai une info » visible en admin + avis équipe |
| N1 bis | **Acquisition first-party & Audience** : capture volontaire lettre/WhatsApp/profil (fin d'article, accueil, pulaar), télémétrie propriétaire (vues, profondeur de lecture, recherches `/search/` et `/pulaar/` sans résultat), tableau de bord **Audience & Insights** en admin | M | Événements réels + inscriptions visibles dans le tableau de bord admin, politique de confidentialité à jour |
| N2 | Notifications poussées par rubrique, page de préférences (**en ligne**, PR #52, clés VAPID à saisir) | M | Reçue sur Android et sur iPhone installé ; désinscription vérifiée |
| N3 | Suivi des contributions, lettre d'information automatisée et sondages / question de la semaine | M | Un contributeur reçoit les changements d'état ; un résumé part |
| N4 | Comptes lecteurs légers (progression cours pulaar multi-appareils, favoris, profil enrichi), réponses, commentaires (C1) | M à L | Voir `PLAN_COMMUNAUTE.md` |
| N5 | Alertes météo et prix, direct, forum | L | Source officielle et personne responsable désignées |

Mesures suivies dans le tableau de bord Audience : accords donnés et refusés, volumes de lecture et profondeur, top recherches (dont 0 résultat), inscriptions par canal/ville/rubrique, désinscriptions, contributions reçues et publiées, délai de réponse.

**État au 2026-12-27** : N0 en production (e-mail Brevo à vérifier). « Signaler une erreur » (partie de N1) en production (PR #50, `76a0479`). N2 en production (app `alertes`, PR #52, `42bb719`), inactive tant que les clés VAPID ne sont pas saisies : abonnement sans compte, rubriques, envoi par le seul super-utilisateur, une alerte par jour, heures calmes. Construite avant la fin de N1 à la demande du propriétaire, et avant l'achat du domaine : **les abonnements pris sur onrender.com seront perdus au changement de domaine.** Plan révisé le 2026-12-27 pour intégrer **N1 bis (acquisition first-party & tableau de bord Audience)** avant la suite.

## 10. Décisions à prendre (défaut entre parenthèses)

1. Qui relit et répond, et en combien de temps ? (vous + une personne, 48 h). **Sans cette personne, n'ouvrir que N0 et N2.**
2. Qui peut envoyer une alerte ? (vous seul).
3. Plafond d'alertes poussées ? (1 par jour, hors urgence).
4. Chaîne WhatsApp et service d'e-mail ? (créer la chaîne ; essayer Brevo gratuit).
5. Nom affiché sur les notifications : Kaloum24 ou Winndere ? (Kaloum24 tant que le domaine n'est pas acheté). L'installation et les abonnements sont liés au domaine : **acheter le domaine avant N2**.

## Sources (consultées le 2026-12-23)

- Apple, « Sending web push notifications in web apps and browsers » ; WebKit, « Web Push for Web Apps on iOS and iPadOS ».
- Render, changelog « Free web services will no longer allow outbound traffic to SMTP ports ».
- Brevo, aide « What are the limits of the Free plan? ».
- Whapi.Cloud (fournisseur tiers) : l'API officielle de Meta ne gère pas les chaînes WhatsApp.
- DLA Piper, Data Protection in Guinea ; DataGuidance, Guinea.
