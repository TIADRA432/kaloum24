"""Interface bilingue FR / EN du portail Kaloum24 (Sprint S6 Lot 2).

Strictement limitée aux libellés d'interface (navigation, pied de page, filtres et
métadonnées éditoriales). Les articles eux-mêmes ne sont jamais traduits automatiquement ;
le dictionnaire /pulaar/ conserve son propre système FR/FF isolé.
"""

COOKIE_LANGUE = "k24_ui_lang"
LANGUES_SITE = ("fr", "en")

STRINGS: dict[str, tuple[str, str]] = {
    # Navigation principale (5 univers)
    "nav_actualites": ("Actualités", "News"),
    "nav_prix_services": ("Prix & Services", "Prices & Services"),
    "nav_carte_guinee": ("Carte Guinée", "Guinea Map"),
    "nav_pulaar": ("Pulaar", "Pulaar"),
    "nav_communaute": ("Communauté", "Community"),
    # Actions en-tête
    "hdr_ecrire": ("Écrire", "Write"),
    "hdr_mon_compte": ("Mon compte", "My account"),
    "hdr_contribuer": ("Contribuer", "Contribute"),
    "hdr_connexion": ("Connexion", "Sign in"),
    "hdr_rechercher": ("Rechercher", "Search"),
    "hdr_afficher_recherche": ("Afficher la recherche", "Show search"),
    "hdr_ouvrir_menu": ("Ouvrir le menu", "Open menu"),
    "hdr_menu": ("Menu", "Menu"),
    "hdr_theme_label": ("Thème clair / sombre", "Light / dark theme"),
    "hdr_langue_label": ("Langue de l'interface", "Interface language"),
    # Tiroir mobile
    "drawer_informer": ("S'informer", "News & Info"),
    "drawer_revue_presse": ("Revue de presse", "Press review"),
    "drawer_flux_rss": ("Flux RSS", "RSS feeds"),
    "drawer_services": ("Services du quotidien", "Daily services"),
    "drawer_barometre": ("Baromètre des prix", "Price tracker"),
    "drawer_signaler_prix": ("Signaler un prix", "Report a price"),
    "drawer_marches": ("Marchés publics", "Public tenders"),
    "drawer_convertisseur": ("Convertisseur BCRG", "BCRG converter"),
    "drawer_meteo": ("Météo", "Weather"),
    "drawer_priere": ("Horaires de prière", "Prayer times"),
    "drawer_terrain": ("Carte terrain (carburant, EDG, trafic)", "Field map (fuel, power, traffic)"),
    "drawer_ajouter_photo": ("Ajouter une photo", "Add a photo"),
    "drawer_langues_pulaar": ("Langues Pulaar", "Pulaar Languages"),
    "drawer_dico_pulaar": ("Dictionnaire pulaar", "Pulaar dictionary"),
    "drawer_cours_pulaar": ("Cours de pulaar", "Pulaar courses"),
    "drawer_comparateur": ("Comparateur", "Dialect comparator"),
    "drawer_proposer_mot": ("Proposer un mot", "Suggest a word"),
    "drawer_communaute_espace": ("Communauté & Mon espace", "Community & My space"),
    "drawer_contributeurs": ("Contributeurs", "Contributors"),
    "drawer_jai_info": ("J'ai une info", "Submit a tip"),
    "drawer_suivi": ("Suivi K24-", "Track K24-"),
    "drawer_espace_editorial": ("Espace éditorial", "Editorial desk"),
    "drawer_connexion_inscrire": ("Connexion / S'inscrire", "Sign in / Sign up"),
    # Ruban rapide
    "rib_prix": ("Prix", "Prices"),
    "rib_marches": ("Marchés", "Tenders"),
    "rib_carte": ("Carte", "Map"),
    "rib_cours": ("Cours", "Courses"),
    "rib_change": ("Change", "FX"),
    "rib_suivi": ("Suivi", "Track"),
    # Pied de page
    "ftr_desc": (
        "L'actualité de Guinée et d'Afrique de l'Ouest, rédigée à Conakry — presse, baromètre des prix, carte participative et patrimoine linguistique pulaar.",
        "News from Guinea and West Africa, written in Conakry — journalism, price tracker, citizen map and Pulaar language heritage.",
    ),
    "ftr_inscrire_cta": ("S'inscrire aux nouveautés", "Subscribe to updates"),
    "ftr_col_services": ("Services & Langues", "Services & Languages"),
    "ftr_col_participer": ("Participer & Sources", "Contribute & Sources"),
    "ftr_alertes": ("Mes alertes", "My alerts"),
    "ftr_whatsapp": ("Chaîne WhatsApp", "WhatsApp channel"),
    "ftr_mines": ("Cours miniers (or, fer, alu)", "Mining prices (gold, iron, alu)"),
    "ftr_priere_guinee": ("Horaires de prière (Guinée)", "Prayer times (Guinea)"),
    "ftr_galerie": ("Carte & galerie Guinée", "Guinea map & gallery"),
    "ftr_pandialectal": ("Comparateur pandialectal", "Pan-dialectal comparator"),
    "ftr_contributeurs_verifies": ("Contributeurs vérifiés", "Verified contributors"),
    "ftr_jai_info_long": ("J'ai une information", "Submit a news tip"),
    "ftr_suivre_contrib": ("Suivre une contribution", "Track a contribution"),
    "ftr_espace_membre": ("Espace membre (connexion)", "Member area (sign in)"),
    "ftr_evolutions": ("Évolutions du site", "Site changelog"),
    "ftr_credits_images": ("Crédits des images", "Image credits"),
    "ftr_cookies": ("Gérer les cookies", "Manage cookies"),
    "ftr_donnees_ouvertes": ("Données ouvertes :", "Open data:"),
    # Articles & listes éditoriales
    "art_tout": ("Tout", "All"),
    "art_toutes_langues": ("Toutes les langues", "All languages"),
    "art_filtrer_rubrique": ("Filtrer par rubrique", "Filter by topic"),
    "art_filtrer_langue": ("Filtrer par langue", "Filter by language"),
    "art_min_lecture": ("min de lecture", "min read"),
    "art_contributeur_verifie": ("Contributeur vérifié", "Verified contributor"),
    "art_lire_en": ("Lire cet article en :", "Read this article in:"),
    "art_autres_langues": ("Autres langues disponibles", "Available languages"),
}


def langue_interface(request) -> str:
    """Résout la langue d'interface active ('fr' ou 'en') depuis ?ui_lang= ou le cookie."""
    if request is None:
        return "fr"
    param = (request.GET.get("ui_lang") or "").strip().lower()
    if param in LANGUES_SITE:
        return param
    cookie = (request.COOKIES.get(COOKIE_LANGUE) or "").strip().lower()
    if cookie in LANGUES_SITE:
        return cookie
    return "fr"


def traduire_ui(cle: str, langue: str = "fr") -> str:
    paire = STRINGS.get(cle)
    if paire is None:
        return cle
    return paire[1] if langue == "en" else paire[0]
