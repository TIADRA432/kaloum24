"""Services métier lecture seule pour les pages publiques de l'Observatoire (Lot O1)."""
from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone

from .models import (
    CATEGORIES_AMELIORATIONS,
    STATUTS_ROADMAP,
    STATUTS_SERVICE,
    ComposantService,
    ElementRoadmap,
    EntreeChangement,
    IncidentService,
    SondeService,
    VersionPlateforme,
    cle_semver,
)

PERIODES_VALIDES = {
    "30j": 30,
    "90j": 90,
    "365j": 365,
}


def versions_publiques():
    """Retourne les versions publiques triées par SemVer décroissant."""
    items = list(
        VersionPlateforme.objects.filter(visibilite="public").annotate(
            nb_changements_publics=Count(
                "changements",
                filter=Q(changements__visibilite="public"),
            )
        )
    )
    items.sort(key=lambda v: (cle_semver(v.numero), v.date_publication, v.pk), reverse=True)
    return items


def version_actuelle():
    """Dernière version publique effectivement déployée (ou None si aucune)."""
    for v in versions_publiques():
        if v.statut_deploiement == "deploye":
            return v
    return None


def voisinage_version(version: VersionPlateforme) -> dict:
    """Version précédente et suivante parmi les versions publiques."""
    liste = versions_publiques()
    for idx, v in enumerate(liste):
        if v.pk == version.pk:
            return {
                "suivante": liste[idx - 1] if idx > 0 else None,
                "precedente": liste[idx + 1] if idx + 1 < len(liste) else None,
            }
    return {"suivante": None, "precedente": None}


def grouper_changements_version(version: VersionPlateforme) -> dict:
    """Regroupe les changements publics d'une version par famille éditoriale."""
    qs = EntreeChangement.objects.filter(version=version, visibilite="public").order_by(
        "-date_changement", "code"
    )
    fonctionnalites = []
    ameliorations = []
    corrections = []
    techniques = []
    for c in qs:
        if c.categorie == "fonctionnalites":
            fonctionnalites.append(c)
        elif c.categorie == "corrections":
            corrections.append(c)
        elif c.categorie in ("infrastructure", "securite", "automatisations", "maintenance"):
            techniques.append(c)
        else:
            ameliorations.append(c)
    return {
        "fonctionnalites": fonctionnalites,
        "ameliorations": ameliorations,
        "corrections": corrections,
        "techniques": techniques,
        "total": len(fonctionnalites) + len(ameliorations) + len(corrections) + len(techniques),
    }


def filtrer_journal_public(categorie: str = "", version: str = "", statut: str = "", periode: str = ""):
    """Filtre le journal public (ne retourne jamais brouillon ni interne)."""
    qs = (
        EntreeChangement.objects.filter(visibilite="public")
        .select_related("version")
        .filter(Q(version__isnull=True) | Q(version__visibilite="public"))
    )
    if categorie:
        qs = qs.filter(categorie=categorie)
    if version:
        qs = qs.filter(version__numero=version)
    if statut:
        qs = qs.filter(statut=statut)
    if periode in PERIODES_VALIDES:
        seuil = timezone.localdate() - timedelta(days=PERIODES_VALIDES[periode])
        qs = qs.filter(date_changement__gte=seuil)
    return qs.order_by("-date_changement", "-id")


def roadmap_publique(statut: str = "", categorie: str = "") -> dict:
    """Retourne les éléments publics de la roadmap et la progression réelle."""
    tous = list(
        ElementRoadmap.objects.filter(visibilite="public")
        .select_related("version_cible")
        .order_by("ordre", "id")
    )
    compteurs = {code: 0 for code, _ in STATUTS_ROADMAP}
    for el in tous:
        compteurs[el.statut] = compteurs.get(el.statut, 0) + 1

    actifs = [el for el in tous if el.statut != "reporte"]
    nb_deployes = sum(1 for el in actifs if el.statut == "deploye")
    progression_pct = round((nb_deployes / len(actifs)) * 100) if actifs else 0

    filtres = tous
    if statut:
        filtres = [el for el in filtres if el.statut == statut]
    if categorie:
        filtres = [el for el in filtres if el.categorie == categorie]

    statuts_resume = [
        {"code": code, "libelle": libelle, "nb": compteurs.get(code, 0)}
        for code, libelle in STATUTS_ROADMAP
    ]
    return {
        "elements": filtres,
        "compteurs": compteurs,
        "statuts_resume": statuts_resume,
        "progression_pct": progression_pct,
        "nb_deployes": nb_deployes,
        "nb_actifs": len(actifs),
        "nb_total": len(tous),
    }


def etat_services_public() -> dict:
    """Synthèse honnête des 9 composants et des incidents publics (jamais postmortem_prive)."""
    libelles = dict(STATUTS_SERVICE)
    seuil_30j = timezone.now() - timedelta(days=30)
    composants = []
    compteurs = {code: 0 for code, _ in STATUTS_SERVICE}
    derniere_maj = None

    for comp in ComposantService.objects.filter(visibilite_publique=True).order_by("ordre", "id"):
        eff = comp.statut_effectif()
        compteurs[eff] = compteurs.get(eff, 0) + 1
        if comp.derniere_sonde_le and (derniere_maj is None or comp.derniere_sonde_le > derniere_maj):
            derniere_maj = comp.derniere_sonde_le

        sondes_30j = SondeService.objects.filter(composant=comp, verifie_le__gte=seuil_30j).exclude(
            statut="non_surveille"
        )
        total_30j = sondes_30j.count()
        uptime_30j = None
        if total_30j > 0:
            ok_30j = sondes_30j.filter(statut__in=("operationnel", "maintenance")).count()
            uptime_30j = round((ok_30j / total_30j) * 100, 1)

        composants.append(
            {
                "composant": comp,
                "statut_effectif": eff,
                "libelle_statut": libelles.get(eff, "Non surveillé"),
                "derniere_sonde_le": comp.derniere_sonde_le,
                "derniere_latence_ms": comp.derniere_latence_ms,
                "uptime_30j": uptime_30j,
            }
        )

    nb_total = len(composants)
    nb_surveilles = nb_total - compteurs.get("non_surveille", 0)
    if nb_total == 0 or nb_surveilles == 0:
        niveau_global = "non_surveille"
        resume_global = "Aucun composant n'est encore surveillé par une sonde récente."
    elif compteurs.get("indisponible", 0) > 0:
        niveau_global = "indisponible"
        resume_global = f"{compteurs['indisponible']} service(s) indisponible(s) sur {nb_surveilles} surveillé(s)."
    elif compteurs.get("degrade", 0) > 0:
        niveau_global = "degrade"
        resume_global = f"{compteurs['degrade']} service(s) dégradé(s) sur {nb_surveilles} surveillé(s)."
    elif compteurs.get("maintenance", 0) > 0 and compteurs.get("operationnel", 0) == 0:
        niveau_global = "maintenance"
        resume_global = "Maintenance en cours."
    elif compteurs.get("non_surveille", 0) > 0:
        niveau_global = "operationnel"
        resume_global = (
            f"{compteurs['operationnel']} service(s) opérationnel(s), "
            f"{compteurs['non_surveille']} non surveillé(s)."
        )
    else:
        niveau_global = "operationnel"
        resume_global = f"{compteurs['operationnel']} / {nb_total} services vérifiés opérationnels."

    incidents_pub = IncidentService.objects.filter(visibilite="public").select_related("composant")
    incidents_actifs = list(incidents_pub.exclude(statut="resolu").order_by("-debut_le", "-id"))
    incidents_resolus = list(incidents_pub.filter(statut="resolu").order_by("-resolu_le", "-debut_le")[:20])

    return {
        "composants": composants,
        "compteurs": compteurs,
        "nb_total": nb_total,
        "nb_surveilles": nb_surveilles,
        "derniere_maj": derniere_maj,
        "niveau_global": niveau_global,
        "resume_global": resume_global,
        "incidents_actifs": incidents_actifs,
        "incidents_resolus": incidents_resolus,
    }


def synthese_publique() -> dict:
    """Indicateurs synthétiques réels pour la page d'accueil /evolutions/."""
    versions = versions_publiques()
    courante = next((v for v in versions if v.statut_deploiement == "deploye"), None)
    changements_pub = EntreeChangement.objects.filter(visibilite="public")
    nb_fonctionnalites = changements_pub.filter(categorie="fonctionnalites").count()
    nb_ameliorations = changements_pub.filter(categorie__in=CATEGORIES_AMELIORATIONS).count()
    nb_corrections = changements_pub.filter(categorie="corrections").count()
    statut = etat_services_public()

    timeline = []
    for v in versions[:6]:
        items_v = list(
            EntreeChangement.objects.filter(version=v, visibilite="public").order_by("code")[:4]
        )
        timeline.append({"version": v, "changements": items_v})

    return {
        "version_courante": courante,
        "date_derniere_maj": courante.date_publication if courante else None,
        "nb_versions": len(versions),
        "nb_fonctionnalites": nb_fonctionnalites,
        "nb_ameliorations": nb_ameliorations,
        "nb_corrections": nb_corrections,
        "roadmap": roadmap_publique(),
        "timeline_versions": timeline,
        "etat_services_resume": statut["resume_global"],
        "niveau_services": statut["niveau_global"],
    }
