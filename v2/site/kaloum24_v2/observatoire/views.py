"""Vues publiques du Changelog & Observatoire Kaloum24 Winndere (Lot O1)."""
from django.http import Http404
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .models import (
    CATEGORIES_CHANGEMENT,
    STATUTS_CHANGEMENT,
    STATUTS_ROADMAP,
    TYPES_MEDIA_EVOLUTION,
    VersionPlateforme,
)
from .metriques import galerie_evolutions_publique, observatoire_performances_public
from .services import (
    PERIODES_VALIDES,
    etat_services_public,
    filtrer_journal_public,
    grouper_changements_version,
    roadmap_publique,
    synthese_publique,
    versions_publiques,
    voisinage_version,
)


@require_GET
def accueil(request):
    contexte = synthese_publique()
    contexte["onglet"] = "accueil"
    return render(request, "observatoire/accueil.html", contexte)


@require_GET
def liste_versions(request):
    return render(
        request,
        "observatoire/versions.html",
        {
            "onglet": "versions",
            "versions": versions_publiques(),
        },
    )


@require_GET
def detail_version(request, numero: str):
    version = VersionPlateforme.objects.filter(numero=numero, visibilite="public").first()
    if version is None:
        raise Http404("Version introuvable.")
    return render(
        request,
        "observatoire/version_detail.html",
        {
            "onglet": "versions",
            "version": version,
            "groupes": grouper_changements_version(version),
            "voisinage": voisinage_version(version),
        },
    )


@require_GET
def journal_modifications(request):
    categorie = (request.GET.get("categorie") or "").strip()
    version = (request.GET.get("version") or "").strip()
    statut = (request.GET.get("statut") or "").strip()
    periode = (request.GET.get("periode") or "").strip()

    codes_cat = {c for c, _ in CATEGORIES_CHANGEMENT}
    codes_statut = {s for s, _ in STATUTS_CHANGEMENT}
    if categorie not in codes_cat:
        categorie = ""
    if statut not in codes_statut:
        statut = ""
    if periode not in PERIODES_VALIDES:
        periode = ""

    changements = filtrer_journal_public(
        categorie=categorie,
        version=version,
        statut=statut,
        periode=periode,
    )
    return render(
        request,
        "observatoire/journal.html",
        {
            "onglet": "journal",
            "changements": changements,
            "categories": CATEGORIES_CHANGEMENT,
            "statuts": STATUTS_CHANGEMENT,
            "versions": versions_publiques(),
            "filtres": {
                "categorie": categorie,
                "version": version,
                "statut": statut,
                "periode": periode,
            },
        },
    )


@require_GET
def roadmap(request):
    statut = (request.GET.get("statut") or "").strip()
    categorie = (request.GET.get("categorie") or "").strip()

    codes_statut = {s for s, _ in STATUTS_ROADMAP}
    codes_cat = {c for c, _ in CATEGORIES_CHANGEMENT}
    if statut not in codes_statut:
        statut = ""
    if categorie not in codes_cat:
        categorie = ""

    donnees = roadmap_publique(statut=statut, categorie=categorie)
    donnees.update(
        {
            "onglet": "roadmap",
            "statuts_choix": STATUTS_ROADMAP,
            "categories_choix": CATEGORIES_CHANGEMENT,
            "filtres": {"statut": statut, "categorie": categorie},
        }
    )
    return render(request, "observatoire/roadmap.html", donnees)


@never_cache
@require_GET
def etat_services(request):
    donnees = etat_services_public()
    donnees["onglet"] = "statut"
    return render(request, "observatoire/statut.html", donnees)


@require_GET
def performances(request):
    brut = (request.GET.get("periode") or "30").strip()
    periode = int(brut) if brut in ("7", "30", "90") else 30
    donnees = observatoire_performances_public(periode_jours=periode)
    donnees["onglet"] = "performances"
    return render(request, "observatoire/performances.html", donnees)


@require_GET
def galerie_evolutions(request):
    version = (request.GET.get("version") or "").strip()
    type_media = (request.GET.get("type_media") or "").strip()
    if type_media not in {k for k, _ in TYPES_MEDIA_EVOLUTION}:
        type_media = ""
    return render(
        request,
        "observatoire/galerie.html",
        {
            "onglet": "galerie",
            "medias": galerie_evolutions_publique(version=version, type_media=type_media),
            "versions": versions_publiques(),
            "types_media": TYPES_MEDIA_EVOLUTION,
            "filtres": {"version": version, "type_media": type_media},
        },
    )
