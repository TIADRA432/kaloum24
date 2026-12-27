"""Traductions pulaar de l'interface du dictionnaire.

RÈGLE ABSOLUE : aucune traduction inventée. Chaque terme pulaar ci-dessous
provient soit de la localisation fulah officielle de Firefox
(https://github.com/mozilla-l10n/firefox-l10n, locale `ff`, licence MPL 2.0,
réalisée par Ibrahima Sarr / FULCOM-ACALAN), soit d'une validation explicite
d'un locuteur pulaar (ici Samba Barry, propriétaire de Kaloum24).
La provenance de chaque entrée est indiquée pour vérification.

Les chaînes sans équivalent attesté ou validé restent EN FRANÇAIS plutôt que
d'être approximées : l'IA n'est pas une autorité linguistique.
"""

PROVENANCE_LOCUTEUR = "Validé par Samba Barry (locuteur pulaar, 2026-12-27)"

# clé : (français, pulaar ou None si non attesté, provenance)
TRADUCTIONS = {
    "chercher": ("Chercher", "Yiylo", "browser.ftl / newtab.ftl (.title, .aria-label)"),
    "langue": ("Langue", "Ɗemngal", "preferences.ftl (language-header)"),
    "choisir": ("Choisir", "Suɓo", "preferences.ftl (choose-language-description)"),
    "mot": ("Mot", "Helmere", "preferences.ftl (.label = Helmere yiylorde)"),
    "ajouter": ("Ajouter", "Ɓeydu", "newtab.ftl (newtab-topsites-add-button)"),
    "envoyer": ("Envoyer", "Neldu", "browser.ftl (.label = Neldu Jokkol e Iimeel)"),
    "ou": ("ou", "walla", "browser.ftl (.placeholder = Yiylo walla naatnu ñiiɓirde)"),
    # Validées par le propriétaire locuteur pulaar (2026-12-27) :
    "dictionnaire": ("Dictionnaire", "Saggitorde", PROVENANCE_LOCUTEUR),
    "definition": ("Définition", "Siftinol", PROVENANCE_LOCUTEUR),
    "domaine": ("Domaine", "Fannu", PROVENANCE_LOCUTEUR),
    "domaines": ("Domaines", "Fannuuji", PROVENANCE_LOCUTEUR),
    "proposer_un_mot": ("Proposer un mot", "Hollude helmere", PROVENANCE_LOCUTEUR),
    "tous_les_termes": ("Tous les termes", "Gowlaali fof", PROVENANCE_LOCUTEUR),
    "documente": ("Documenté", "Winndaande", f"{PROVENANCE_LOCUTEUR} (cl. nde, un mot)"),
    "documentes": ("Documentés", "Binndaaɗe", f"{PROVENANCE_LOCUTEUR} (cl. ɗe, pluriel kelme)"),
    "valide": ("Validé", "Tabitinaande", f"{PROVENANCE_LOCUTEUR} (cl. nde, un mot)"),
    "valides": ("Validés", "Tabitinaaɗe", f"{PROVENANCE_LOCUTEUR} (cl. ɗe, pluriel kelme)"),
    "source": ("Source", "Tuugnorde", f"{PROVENANCE_LOCUTEUR} (référence bibliographique)"),
}

LANGUES = ("fr", "ff")


def traduire(cle: str, langue: str = "fr") -> str:
    entree = TRADUCTIONS.get(cle)
    if not entree:
        return cle
    fr, ff, _ = entree
    return ff if (langue == "ff" and ff) else fr


def couverture() -> tuple[int, int]:
    """(chaînes traduites, total) — affiché pour ne pas laisser croire à une
    traduction complète."""
    traduites = sum(1 for _, ff, _ in TRADUCTIONS.values() if ff)
    return traduites, len(TRADUCTIONS)
