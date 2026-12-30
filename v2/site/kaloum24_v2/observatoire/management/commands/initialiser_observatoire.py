"""Commande idempotente initialisant l'historique réel vérifié de Kaloum24 Winndere (Lot O1).

Ne modifie jamais une fiche déjà présente en base ; aucune métrique ni date inventée.
"""
from datetime import date

from django.core.management.base import BaseCommand

from kaloum24_v2.observatoire.models import (
    ElementRoadmap,
    EntreeChangement,
    VersionPlateforme,
)
from kaloum24_v2.observatoire.sondes import initialiser_composants

VERSIONS_INITIALES = [
    {
        "numero": "0.1.0",
        "titre": "Genèse V1 Flask (archivée)",
        "date_publication": date(2026, 8, 20),
        "statut_deploiement": "rollback",
        "visibilite": "public",
        "commit_sha": "ba51775",
        "resume_public": "Première version Flask de Kaloum24 : salle de rédaction, agrégation RSS et durcissement base de données.",
        "impact_utilisateur": "Version historique hors service, remplacée par la refonte V2 Wagtail / Django / Supabase.",
        "notes_techniques_privees": "Commits ba51775 à c7fa611. Leçon fondatrice : ne jamais dépendre d'une base éphémère sans sauvegarde chiffrée externe.",
    },
    {
        "numero": "1.0.0",
        "titre": "Refonte V2 Wagtail, Supabase & Portail vivant",
        "date_publication": date(2026, 11, 20),
        "statut_deploiement": "deploye",
        "visibilite": "public",
        "commit_sha": "65c09f6",
        "resume_public": "Lancement de la V2 sur Python 3.13, Django 6.0, Wagtail 7.4 et PostgreSQL Supabase (Paris) avec météo MET Norway, revue de presse RSS licite, convertisseur BCRG et PWA hors-ligne.",
        "impact_utilisateur": "Portail d'actualités rapide, lisible hors-ligne et enrichi de services quotidiens (météo 18 villes, change BCRG, lecture audio).",
        "notes_techniques_privees": "RLS activée sur toutes les tables publiques avec trigger automatique kaloum24_auto_rls. Médias persistants Supabase Storage S3.",
    },
    {
        "numero": "1.1.0",
        "titre": "Dictionnaire Pulaar v6, Sauvegardes R2, SEO & Carte photos",
        "date_publication": date(2026, 12, 16),
        "statut_deploiement": "deploye",
        "visibilite": "public",
        "commit_sha": "bc189c1",
        "resume_public": "Consolidation du dictionnaire Pulaar v6 (hypertextualisation, renvois 301, classes en couleur), SEO structuré (JSON-LD, sitemap), application Galerie photos géolocalisées et pilote Cours.",
        "impact_utilisateur": "Recherche tolérante au clavier sans accents, navigation claire par classes nominales et première carte participative de la Guinée.",
        "notes_techniques_privees": "PR #5 à #19. Sauvegarde nocturne pg_dump + test de restauration + GPG vers Cloudflare R2 privé kaloum24-sauvegardes.",
    },
    {
        "numero": "1.2.0",
        "titre": "Morphologie verbale, 35 leçons Pulaar & Acquisition N0–N3",
        "date_publication": date(2026, 12, 27),
        "statut_deploiement": "deploye",
        "visibilite": "public",
        "commit_sha": "c1c5175",
        "resume_public": "Rattachement morphologique (voix, extensions, racines), pages /pulaar/racine/, 35 leçons de cours en brouillon, mémento de grammaire, traduction d'interface pulaar 18/18 validée et outils d'audience first-party.",
        "impact_utilisateur": "Apprentissage structuré lié au dictionnaire, suggestions en direct et réactions/sondages respectueux de la vie privée.",
        "notes_techniques_privees": "PR #20 à #62. Mesure first-party audience sans cookie tiers, e-mails Brevo HTTPS, notifications Web Push opt-in.",
    },
    {
        "numero": "1.3.0",
        "titre": "Plateforme participative (comptes, carte directe, /edition/, commentaires)",
        "date_publication": date(2026, 12, 28),
        "statut_deploiement": "deploye",
        "visibilite": "public",
        "commit_sha": "a42b06d",
        "resume_public": "Ouverture des comptes membres (/compte/), publication directe des photos carte avec codes de suivi anonymes K24-, CMS frontend /edition/ et commentaires modérés sur les articles.",
        "impact_utilisateur": "Les lecteurs peuvent contribuer avec ou sans compte, suivre leurs envois et réagir aux articles en toute transparence.",
        "notes_techniques_privees": "PR #63, #64, #65, #67. Isolation stricte is_staff=False sur /compte/ et /edition/ ; vérification e-mail Brevo par jeton SHA-256.",
    },
    {
        "numero": "1.4.0",
        "titre": "HORUS — Observatoire régional des prix Afrique de l'Ouest",
        "date_publication": date(2026, 12, 29),
        "statut_deploiement": "deploye",
        "visibilite": "public",
        "commit_sha": "84a01f7",
        "resume_public": "Déploiement d'HORUS (H1 à H5) : suivi multi-pays (5 pilotes + 11 extensions CEDEAO), 14 sources vérifiées, normalisation unités/devises, indicateur PEOA-S/N, baromètre participatif, carte SVG et API publique JSON v1.",
        "impact_utilisateur": "Comparaison rigoureuse des prix entre pays (international / gros / détail), disponibilité terrain et données ouvertes CSV/JSON.",
        "notes_techniques_privees": "PR #72, #73, #75 à #80. API /api/horus/v1/ en lecture seule avec Cache-Control public max-age=300.",
    },
    {
        "numero": "1.5.0",
        "titre": "Refonte Front-End S0b+ « Presse de Conakry » (Lots R1–R4)",
        "date_publication": date(2026, 12, 30),
        "statut_deploiement": "deploye",
        "visibilite": "public",
        "commit_sha": "e73ac0f",
        "resume_public": "Nouveau Design System éditorial (k24-ds.css + Inter OFL), navigation 5 univers et pied de page 4 colonnes, Une immédiate sans écran bloquant, harmonisation mobile des espaces participatifs, accessibilité clavier et PWA.",
        "impact_utilisateur": "Lecture plus fluide dès le premier écran sur mobile (320 px+), contrastes renforcés en clair et sombre, navigation claire vers chaque service.",
        "notes_techniques_privees": "PR #74, #82, #83, #84. /pulaar/ reste strictement isolé sur la charte Tiadra Consortium.",
    },
]

CHANGEMENTS_INITIAUX = [
    {
        "code": "K24-CHANGE-001",
        "version": "0.1.0",
        "categorie": "infrastructure",
        "statut": "annule",
        "visibilite": "public",
        "responsable": "Équipe Kaloum24",
        "date_changement": date(2026, 8, 20),
        "description_courte": "Lancement initial V1 Flask et outils éditoriaux de base",
        "probleme_initial": "Besoin d'un premier portail d'actualités et d'un workflow éditorial simple.",
        "solution_apportee": "Mise en ligne Flask + PostgreSQL + collecte RSS à la demande.",
        "resultat_attendu": "Publier et modérer les premiers articles de Kaloum24.",
        "resultat_constate": "Archivé après expiration de la base gratuite ; a motivé la refonte V2 pérenne.",
        "ticket_ref": "ba51775",
    },
    {
        "code": "K24-CHANGE-002",
        "version": "1.0.0",
        "categorie": "infrastructure",
        "statut": "deploye",
        "visibilite": "public",
        "responsable": "Équipe Kaloum24",
        "date_changement": date(2026, 11, 20),
        "description_courte": "Migration vers V2 Wagtail / Django 6 / PostgreSQL Supabase",
        "probleme_initial": "La V1 dépendait d'une base éphémère sans persistance média fiable.",
        "solution_apportee": "Déploiement sur Render avec Supabase PostgreSQL 17, médias S3 et protection RLS automatique.",
        "resultat_attendu": "Base durable, médias persistants et administration éditoriale structurée.",
        "resultat_constate": "Service V2 actif sur Render et Supabase avec RLS activée sur toutes les tables publiques.",
        "ticket_ref": "S0",
    },
    {
        "code": "K24-CHANGE-003",
        "version": "1.0.0",
        "categorie": "fonctionnalites",
        "statut": "deploye",
        "visibilite": "public",
        "responsable": "Équipe Kaloum24",
        "date_changement": date(2026, 11, 21),
        "description_courte": "Portail vivant : météo MET Norway, revue de presse RSS, convertisseur BCRG et PWA",
        "probleme_initial": "Offrir des services quotidiens utiles sans API payante ni surconsommation de données.",
        "solution_apportee": "Intégration de sources officielles/publiques mises en cache et d'un Service Worker hors-ligne.",
        "resultat_attendu": "Services fiables accessibles même sur connexion intermittente.",
        "resultat_constate": "18 villes météo, 9+ sources presse et cours de référence BCRG opérationnels avec fallback.",
        "ticket_ref": "S1b/S2/S3/S7/L",
    },
    {
        "code": "K24-CHANGE-004",
        "version": "1.1.0",
        "categorie": "securite",
        "statut": "deploye",
        "visibilite": "public",
        "responsable": "Équipe Kaloum24",
        "date_changement": date(2026, 12, 5),
        "description_courte": "Sauvegarde nocturne chiffrée GPG avec test de restauration vers Cloudflare R2",
        "probleme_initial": "Risque de perte définitive des données après l'incident de la V1.",
        "solution_apportee": "Workflow automatisé quotidien réalisant pg_dump, restauration sur base éphémère, chiffrement GPG et archivage R2 (30 copies).",
        "resultat_attendu": "Sauvegarde vérifiée et indépendante de l'hébergeur principal.",
        "resultat_constate": "Archives nocturnes actives et restaurables.",
        "sauvegarde_ref": "Bucket privé R2 kaloum24-sauvegardes (30 archives GPG)",
        "procedure_rollback": "Déchiffrer via gpg -d puis restaurer via pg_restore --no-owner --no-acl.",
        "ticket_ref": "PR #8 (bc189c1)",
    },
    {
        "code": "K24-CHANGE-005",
        "version": "1.1.0",
        "categorie": "fonctionnalites",
        "statut": "deploye",
        "visibilite": "public",
        "responsable": "Équipe Kaloum24",
        "date_changement": date(2026, 12, 12),
        "description_courte": "Application Galerie photos géolocalisées de Guinée (WebP sans EXIF)",
        "probleme_initial": "Valoriser le territoire par des photos citoyennes sans exposer les métadonnées GPS privées.",
        "solution_apportee": "Carte OpenStreetMap interactive et pipeline serveur convertissant les photos en WebP sans EXIF.",
        "resultat_attendu": "Publication visuelle sécurisée et légère sur mobile.",
        "resultat_constate": "Carte et galerie en ligne sur /galerie/.",
        "ticket_ref": "7960901",
    },
    {
        "code": "K24-CHANGE-006",
        "version": "1.2.0",
        "categorie": "fonctionnalites",
        "statut": "deploye",
        "visibilite": "public",
        "responsable": "Équipe Kaloum24",
        "date_changement": date(2026, 12, 22),
        "description_courte": "Morphologie verbale, 35 leçons de cours pulaar et traduction d'interface 18/18",
        "probleme_initial": "Relier le dictionnaire à l'apprentissage progressif et aux racines morphologiques.",
        "solution_apportee": "Pages /pulaar/racine/, /pulaar/cours/entrainer/, mémento et validation locuteur des clés i18n.",
        "resultat_attendu": "Un écosystème linguistique cohérent et respectueux des locuteurs.",
        "resultat_constate": "35 leçons structurées en brouillon prêtes pour relecture audio humaine et 18/18 clés d'interface validées.",
        "ticket_ref": "PR #25–#61",
    },
    {
        "code": "K24-CHANGE-007",
        "version": "1.2.0",
        "categorie": "seo",
        "statut": "deploye",
        "visibilite": "public",
        "responsable": "Équipe Kaloum24",
        "date_changement": date(2026, 12, 27),
        "description_courte": "Mesure d'audience first-party, sondages et lettre d'information Brevo",
        "probleme_initial": "Comprendre les attentes des lecteurs sans déployer de traceurs publicitaires intrusifs.",
        "solution_apportee": "Compteurs journaliers anonymes MesurePageJour, journal des recherches et envois opt-in Brevo.",
        "resultat_attendu": "Données d'audience réelles et respectueuses de la confidentialité.",
        "resultat_constate": "Module audience actif et exploitable par l'Observatoire.",
        "ticket_ref": "PR #55, #56, #62",
    },
    {
        "code": "K24-CHANGE-008",
        "version": "1.3.0",
        "categorie": "fonctionnalites",
        "statut": "deploye",
        "visibilite": "public",
        "responsable": "Équipe Kaloum24",
        "date_changement": date(2026, 12, 28),
        "description_courte": "Plateforme participative U1–U4 : comptes, /edition/, contributeurs et commentaires",
        "probleme_initial": "Permettre aux citoyens et auteurs de contribuer sans accès à l'administration Wagtail.",
        "solution_apportee": "Apps compte et edition (is_staff=False), suivi anonyme K24-XXXXXXXX et commentaires modérés.",
        "resultat_attendu": "Contribution autonome et modération a posteriori maîtrisée.",
        "resultat_constate": "U1 à U4 déployés et vérifiés en production.",
        "ticket_ref": "PR #63, #64, #65, #67",
    },
    {
        "code": "K24-CHANGE-009",
        "version": "1.4.0",
        "categorie": "integrations",
        "statut": "deploye",
        "visibilite": "public",
        "responsable": "Équipe Kaloum24",
        "date_changement": date(2026, 12, 29),
        "description_courte": "HORUS H1–H5 : observatoire régional des prix (16 pays, PEOA, API v1)",
        "probleme_initial": "Comparer rigoureusement les prix et le coût de la vie en Afrique de l'Ouest.",
        "solution_apportee": "Normalisation unités/devises, 14 sources vérifiées, PEOA-S/N, alertes et API /api/horus/v1/.",
        "resultat_attendu": "Transparence économique sans jamais confondre prix international, gros et détail.",
        "resultat_constate": "Dashboard /prix/, comparateur, carte SVG, PEOA et exports ouverts CSV/JSON actifs.",
        "ticket_ref": "PR #72, #73, #75–#80",
    },
    {
        "code": "K24-CHANGE-010",
        "version": "1.5.0",
        "categorie": "ux_ui",
        "statut": "deploye",
        "visibilite": "public",
        "responsable": "Équipe Kaloum24",
        "date_changement": date(2026, 12, 30),
        "description_courte": "Design System S0b+ k24-ds.css, navigation 5 univers et Une immédiate",
        "probleme_initial": "Héritage visuel Wagtail starter (mackerel) et hero plein écran bloquant sur mobile.",
        "solution_apportee": "Socle k24-ds.css, police Inter OFL, en-tête/pied 4 colonnes et Une lisible dès le premier écran.",
        "resultat_attendu": "Identité « Presse de Conakry » cohérente et lisible sur mobile.",
        "resultat_constate": "Lots R1 et R2 fusionnés et testés en CI.",
        "ticket_ref": "PR #74, #82",
    },
    {
        "code": "K24-CHANGE-011",
        "version": "1.5.0",
        "categorie": "ux_ui",
        "statut": "deploye",
        "visibilite": "public",
        "responsable": "Équipe Kaloum24",
        "date_changement": date(2026, 12, 30),
        "description_courte": "Harmonisation services & espaces participatifs (zéro style inline)",
        "probleme_initial": "Styles inline dispersés dans commentaires, compte, édition et galerie ; tableaux peu adaptés au mobile.",
        "solution_apportee": "Migration vers les classes k24-ds.css, bandeaux d'univers et conteneurs .k24-table-wrap.",
        "resultat_attendu": "Rendu homogène et tableaux navigables dès 320 px.",
        "resultat_constate": "0 style inline de mise en page sur 20 templates et 9/9 tableaux responsives.",
        "ticket_ref": "PR #83 (cbbc65c)",
    },
    {
        "code": "K24-CHANGE-012",
        "version": "1.5.0",
        "categorie": "corrections",
        "statut": "deploye",
        "visibilite": "public",
        "responsable": "Équipe Kaloum24",
        "date_changement": date(2026, 12, 30),
        "description_courte": "Accessibilité clavier, contrastes mode sombre et exclusion /api/ du Service Worker",
        "probleme_initial": "Absence de lien d'évitement, contrastes sombres parfaits sur .cv-form/.k24-ecouter et risque de cache API.",
        "solution_apportee": "Ajout .k24-skip, :focus-visible ocre, prefers-reduced-motion, correctifs .dark et exclusion /^\\/api\\//.",
        "resultat_attendu": "Navigation clavier accessible et fraîcheur garantie des réponses JSON.",
        "resultat_constate": "Lot R4 fusionné avec 106/106 tests locaux et 6/6 checks CI verts.",
        "ticket_ref": "PR #84 (e73ac0f)",
    },
]

ROADMAP_INITIALE = [
    {
        "slug": "plateforme-participative-u1-u4",
        "titre": "Plateforme participative (comptes, carte directe, /edition/, commentaires)",
        "description": "Ouverture des espaces membres, CMS hors administration et commentaires modérés.",
        "statut": "deploye",
        "priorite": "haute",
        "categorie": "fonctionnalites",
        "version_cible": "1.3.0",
        "visibilite": "public",
        "ordre": 10,
    },
    {
        "slug": "horus-observatoire-prix",
        "titre": "HORUS — Observatoire régional des prix Afrique de l'Ouest",
        "description": "Suivi multi-pays, normalisation unités/devises, PEOA-S/N, alertes et API v1.",
        "statut": "deploye",
        "priorite": "haute",
        "categorie": "integrations",
        "version_cible": "1.4.0",
        "visibilite": "public",
        "ordre": 20,
    },
    {
        "slug": "refonte-frontend-s0b-plus",
        "titre": "Refonte Front-End S0b+ « Presse de Conakry » (R1–R4)",
        "description": "Design System, navigation 5 univers, Une immédiate, accessibilité et PWA.",
        "statut": "deploye",
        "priorite": "haute",
        "categorie": "ux_ui",
        "version_cible": "1.5.0",
        "visibilite": "public",
        "ordre": 30,
    },
    {
        "slug": "observatoire-o1-socle",
        "titre": "Observatoire O1 — Versions SemVer, Journal & Roadmap",
        "description": "Espace public transparent retraçant l'évolution réelle de Kaloum24 Winndere.",
        "statut": "deploye",
        "priorite": "haute",
        "categorie": "maintenance",
        "version_cible": None,
        "visibilite": "public",
        "ordre": 40,
    },
    {
        "slug": "bascule-domaine-kaloum24windere",
        "titre": "Bascule sur le domaine principal kaloum24windere.com",
        "description": "Configuration DNS, certificat TLS et SITE_URL canonique sur Render.",
        "statut": "pret_publication",
        "priorite": "haute",
        "categorie": "infrastructure",
        "version_cible": None,
        "visibilite": "public",
        "ordre": 50,
    },
    {
        "slug": "ouverture-progressive-35-lecons-pulaar",
        "titre": "Relecture audio et ouverture publique des 35 leçons Pulaar",
        "description": "Validation locuteur humain au Studio avant passage de brouillon à publié.",
        "statut": "en_test",
        "priorite": "haute",
        "categorie": "fonctionnalites",
        "version_cible": None,
        "visibilite": "public",
        "ordre": 60,
    },
    {
        "slug": "observatoire-o2-sondes-statut",
        "titre": "Observatoire O2 — État des 9 services, sondes réelles & cockpit privé",
        "description": "Vérifications automatisées réelles, gestion des incidents et /edition/observatoire/.",
        "statut": "deploye",
        "priorite": "haute",
        "categorie": "infrastructure",
        "version_cible": None,
        "visibilite": "public",
        "ordre": 70,
    },
    {
        "slug": "observatoire-o3-perf-galerie",
        "titre": "Observatoire O3 — Métriques d'audience/CWV & Galerie avant/après",
        "description": "Branchement sur audience.MesurePageJour, snapshots Lighthouse et comparateur visuel.",
        "statut": "planifie",
        "priorite": "moyenne",
        "categorie": "performance",
        "version_cible": None,
        "visibilite": "public",
        "ordre": 80,
    },
    {
        "slug": "observatoire-o4-automatisation-confluence",
        "titre": "Observatoire O4 — Brouillons Git automatisés & lien Confluence",
        "description": "Propositions de notes de version depuis GitHub soumises à validation humaine obligatoire.",
        "statut": "planifie",
        "priorite": "moyenne",
        "categorie": "automatisations",
        "version_cible": None,
        "visibilite": "public",
        "ordre": 90,
    },
    {
        "slug": "ecriture-adlam-rtl",
        "titre": "Support de l'écriture Adlam (RTL) sur le dictionnaire et les articles",
        "description": "Étude d'affichage bilingue avec police Adlam dédiée et validation locuteur.",
        "statut": "a_etudier",
        "priorite": "basse",
        "categorie": "fonctionnalites",
        "version_cible": None,
        "visibilite": "public",
        "ordre": 100,
    },
]


class Command(BaseCommand):
    help = "Initialise de façon idempotente la rétrospective vérifiée de Kaloum24 Winndere (Lot O1)."

    def handle(self, *args, **options):
        versions_par_num = {}
        nb_v = 0
        for data in VERSIONS_INITIALES:
            obj, cree = VersionPlateforme.objects.get_or_create(
                numero=data["numero"],
                defaults={k: v for k, v in data.items() if k != "numero"},
            )
            versions_par_num[obj.numero] = obj
            if cree:
                nb_v += 1

        nb_c = 0
        for data in CHANGEMENTS_INITIAUX:
            v_num = data["version"]
            defaults = {k: v for k, v in data.items() if k not in ("code", "version")}
            defaults["version"] = versions_par_num.get(v_num) if v_num else None
            _, cree = EntreeChangement.objects.get_or_create(
                code=data["code"],
                defaults=defaults,
            )
            if cree:
                nb_c += 1

        nb_r = 0
        for data in ROADMAP_INITIALE:
            v_num = data["version_cible"]
            defaults = {k: v for k, v in data.items() if k not in ("slug", "version_cible")}
            defaults["version_cible"] = versions_par_num.get(v_num) if v_num else None
            _, cree = ElementRoadmap.objects.get_or_create(
                slug=data["slug"],
                defaults=defaults,
            )
            if cree:
                nb_r += 1

        nb_comp = initialiser_composants()
        self.stdout.write(
            f"Observatoire initialisé : {nb_v} version(s), {nb_c} changement(s), {nb_r} élément(s) roadmap, {nb_comp} composant(s) ajouté(s)."
        )
