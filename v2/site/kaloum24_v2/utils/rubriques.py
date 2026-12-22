"""Catalogue des rubriques proposées (journalisme, blogs, science, astuces, vidéo…).

Créées par `init_kaloum24` (idempotent). Une rubrique sans article n'apparaît ni dans
la navigation ni sur l'accueil : elle est « désactivée » tant qu'on n'y publie rien.
Pour en retirer une définitivement : Admin → Extraits → Rubriques → Supprimer.
"""

CATALOGUE = {
    "Actualité": [
        "Politique", "Économie", "Société", "Afrique", "Monde", "Régions", "Faits divers", "Justice",
        "Éducation", "Santé", "Environnement & Climat", "Mines & Énergie", "Agriculture & Élevage",
        "Transport & Infrastructures", "Diaspora", "Jeunesse", "Femmes & Famille", "Religion",
        "Sécurité & Défense", "Élections", "Urbanisme & Habitat", "Eau & Assainissement",
    ],
    "Opinion & Enquête": [
        "Opinions & Tribunes", "Éditorial", "Chroniques", "Analyses", "Enquêtes & Investigations",
        "Reportages", "Portraits", "Interviews", "Fact-checking", "Humour & Satire", "Courrier des lecteurs",
    ],
    "Économie & Entreprise": [
        "Entreprises", "Start-up & Innovation", "Finance & Banque", "Mobile money", "Commerce & Marchés",
        "Emploi & Carrières", "Entrepreneuriat", "Immobilier", "Bourse & Matières premières",
        "Marchés agricoles", "Artisanat",
    ],
    "Science & Savoirs": [
        "Sciences", "Revue scientifique", "Recherche & Universités", "Médecine & Recherche", "Astronomie & Espace",
        "Nature & Biodiversité", "Histoire", "Géographie", "Archéologie & Patrimoine", "Philosophie",
        "Mathématiques", "Linguistique", "Langues africaines", "Pulaar",
    ],
    "Technologie": [
        "Technologie", "Numérique", "Intelligence artificielle", "Internet des objets (IoT)", "Électronique & Embarqué",
        "Télécoms & Réseaux", "Cybersécurité", "Logiciels libres & Open source", "Programmation & Développement",
        "Énergies renouvelables", "Robotique", "Jeux vidéo", "Applications mobiles",
    ],
    "Culture & Divertissement": [
        "Culture", "Musique", "Cinéma & Séries", "Littérature & Livres", "Théâtre & Spectacle", "Arts & Expositions",
        "Mode & Beauté", "Médias & Presse", "Célébrités & People", "Patrimoine & Traditions", "Contes & Proverbes",
        "Danse", "Photographie", "Festivals & Événements",
    ],
    "Sport": [
        "Sport", "Football", "Basketball", "Athlétisme", "Lutte & Sports de combat", "Handball", "Cyclisme",
        "Tennis", "Sports mécaniques", "Sport féminin", "Sports traditionnels",
    ],
    "Vie pratique & Astuces": [
        "Astuces & Conseils", "Tutoriels & Guides pratiques", "Bricolage & DIY", "Maison & Jardin",
        "Cuisine & Recettes", "Santé & Bien-être", "Nutrition", "Sport & Fitness", "Parentalité & Éducation",
        "Finances personnelles", "Droit au quotidien", "Démarches administratives", "Auto & Moto", "Animaux",
        "Voyage & Tourisme", "Développement personnel", "Relations & Couple", "Mariage & Cérémonies",
        "Études & Orientation", "Offres d'emploi", "Bons plans",
    ],
    "Blogs & Communauté": [
        "Blogs", "Témoignages", "Carnets de voyage", "Billets d'humeur", "Poésie & Écriture", "Nouvelles & Fictions",
        "Initiatives citoyennes", "Associations & ONG", "Vie des quartiers", "Annonces & Communiqués",
        "Avis de décès & Hommages", "Faire-part",
    ],
    "Vidéo & Audio": [
        "Vidéos", "Podcasts", "Webséries", "Documentaires", "Clips musicaux", "Direct & Émissions",
        "Humour en vidéo", "Courts métrages",
    ],
    "Jeunesse & Éducation": [
        "Enfants", "Quiz & Jeux", "Éducation civique", "Concours & Examens", "Cours en ligne",
    ],
}

RUBRIQUES = list(dict.fromkeys(t for liste in CATALOGUE.values() for t in liste))
