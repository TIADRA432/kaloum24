"""Moteur de sondes réelles des 9 composants de Kaloum24 Winndere (Lot O2).

Règles strictes :
- Aucun statut 'operationnel' n'est jamais simulé ou fabriqué.
- Un composant explicitement placé en 'maintenance' n'est jamais écrasé par une sonde.
- Les messages enregistrés restent neutres (jamais de secret, DSN, stacktrace ou IP).
"""
import json
import time

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connection
from django.test import RequestFactory
from django.urls import resolve
from django.utils import timezone

from .models import ComposantService, SondeService

MAX_SONDES_PAR_COMPOSANT = 500
SEUIL_DEGRADE_MS = 1000

COMPOSANTS_INITIAUX = [
    {
        "slug": "site-web",
        "nom": "Site web (kaloum24windere.com)",
        "groupe": "Plateforme",
        "description": "Rendu public du portail et de la page d'accueil.",
        "ordre": 10,
    },
    {
        "slug": "serveur-render",
        "nom": "Serveur applicatif (Render)",
        "groupe": "Infrastructure",
        "description": "Sonde de vivacité /healthz sans dépendance SQL.",
        "ordre": 20,
    },
    {
        "slug": "base-donnees",
        "nom": "Base de données (Supabase PostgreSQL)",
        "groupe": "Infrastructure",
        "description": "Exécution d'une requête réelle SELECT 1.",
        "ordre": 30,
    },
    {
        "slug": "api-publique",
        "nom": "API publique (HORUS / Suggest)",
        "groupe": "Services",
        "description": "Disponibilité des points d'entrée JSON en lecture seule.",
        "ordre": 40,
    },
    {
        "slug": "services-externes",
        "nom": "Services externes (MET Norway, BCRG, WFP, Brevo)",
        "groupe": "Intégrations",
        "description": "Fraîcheur des données externes mises en cache ou importées.",
        "ordre": 50,
    },
    {
        "slug": "publication",
        "nom": "Système de publication (Wagtail / /edition/)",
        "groupe": "Éditorial",
        "description": "Routage et lecture des articles éditoriaux.",
        "ordre": 60,
    },
    {
        "slug": "recherche",
        "nom": "Moteur de recherche (/search/)",
        "groupe": "Services",
        "description": "Routage et exécution de la recherche interne.",
        "ordre": 70,
    },
    {
        "slug": "medias",
        "nom": "Médias (Supabase Storage S3)",
        "groupe": "Infrastructure",
        "description": "Configuration et accessibilité du stockage médias.",
        "ordre": 80,
    },
    {
        "slug": "authentification",
        "nom": "Authentification (/compte/)",
        "groupe": "Sécurité",
        "description": "Routage de connexion et lecture de la table utilisateurs.",
        "ordre": 90,
    },
]


def initialiser_composants() -> int:
    """Crée les 9 composants officiels manquants en statut 'non_surveille' (idempotent)."""
    crees = 0
    for data in COMPOSANTS_INITIAUX:
        _, cree = ComposantService.objects.get_or_create(
            slug=data["slug"],
            defaults={
                "nom": data["nom"],
                "groupe": data["groupe"],
                "description": data["description"],
                "ordre": data["ordre"],
                "statut_courant": "non_surveille",
                "est_surveille": False,
                "visibilite_publique": True,
            },
        )
        if cree:
            crees += 1
    return crees


def _eval_latence(ms: int) -> str:
    return "degrade" if ms >= SEUIL_DEGRADE_MS else "operationnel"


def _sonder_base_donnees(inclure_externes: bool = False) -> tuple[str, int, int | None, str]:
    t0 = time.perf_counter()
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
        ms = int((time.perf_counter() - t0) * 1000)
        return _eval_latence(ms), ms, None, "Requête SELECT 1 réussie."
    except Exception:
        ms = int((time.perf_counter() - t0) * 1000)
        return "indisponible", ms, None, "Échec de connexion à la base de données."


def _sonder_serveur_render(inclure_externes: bool = False) -> tuple[str, int, int | None, str]:
    from kaloum24_v2.public.views import health

    req = RequestFactory().get("/healthz")
    t0 = time.perf_counter()
    try:
        rep = health(req)
        ms = int((time.perf_counter() - t0) * 1000)
        payload = json.loads(rep.content.decode("utf-8"))
        if rep.status_code == 200 and payload.get("status") == "ok":
            return _eval_latence(ms), ms, rep.status_code, "Sonde /healthz active."
        return "degrade", ms, rep.status_code, "Réponse /healthz inattendue."
    except Exception:
        ms = int((time.perf_counter() - t0) * 1000)
        return "indisponible", ms, None, "Erreur lors du contrôle /healthz."


def _sonder_site_web(inclure_externes: bool = False) -> tuple[str, int, int | None, str]:
    from .views import accueil

    req = RequestFactory().get("/evolutions/")
    t0 = time.perf_counter()
    try:
        resolve("/")
        rep = accueil(req)
        ms = int((time.perf_counter() - t0) * 1000)
        if rep.status_code == 200:
            return _eval_latence(ms), ms, rep.status_code, "Routage racine et rendu public valides."
        return "degrade", ms, rep.status_code, "Code de réponse public inhabituel."
    except Exception:
        ms = int((time.perf_counter() - t0) * 1000)
        return "indisponible", ms, None, "Échec du contrôle de rendu public."


def _sonder_api_publique(inclure_externes: bool = False) -> tuple[str, int, int | None, str]:
    req = RequestFactory().get("/api/horus/v1/")
    t0 = time.perf_counter()
    try:
        match = resolve("/api/horus/v1/")
        rep = match.func(req, *match.args, **match.kwargs)
        ms = int((time.perf_counter() - t0) * 1000)
        if rep.status_code == 200:
            return _eval_latence(ms), ms, rep.status_code, "API /api/horus/v1/ répond en HTTP 200."
        return "degrade", ms, rep.status_code, "Réponse API inattendue."
    except Exception:
        ms = int((time.perf_counter() - t0) * 1000)
        return "indisponible", ms, None, "API publique inaccessible."


def _sonder_services_externes(inclure_externes: bool = False) -> tuple[str, int | None, int | None, str]:
    if not inclure_externes:
        return "non_surveille", None, None, "Sonde externe désactivée (mode local)."
    from kaloum24_v2.prix.models import TauxChange

    t0 = time.perf_counter()
    try:
        meteo_ok = bool(cache.get("meteo:v3"))
        taux_count = TauxChange.objects.count()
        ms = int((time.perf_counter() - t0) * 1000)
        if meteo_ok and taux_count > 0:
            return "operationnel", ms, None, "Cache météo et cours de change présents."
        if meteo_ok or taux_count > 0:
            return "degrade", ms, None, "Couverture partielle des données externes."
        return "non_surveille", ms, None, "Aucune donnée externe récente détectée."
    except Exception:
        return "indisponible", None, None, "Échec de vérification des sources externes."


def _sonder_publication(inclure_externes: bool = False) -> tuple[str, int, int | None, str]:
    from kaloum24_v2.news.models import ArticlePage

    t0 = time.perf_counter()
    try:
        resolve("/edition/")
        nb = ArticlePage.objects.count()
        ms = int((time.perf_counter() - t0) * 1000)
        return _eval_latence(ms), ms, None, f"Routage /edition/ valide ({nb} article(s) indexé(s))."
    except Exception:
        ms = int((time.perf_counter() - t0) * 1000)
        return "indisponible", ms, None, "Échec du contrôle du système éditorial."


def _sonder_recherche(inclure_externes: bool = False) -> tuple[str, int, int | None, str]:
    req = RequestFactory().get("/search/")
    t0 = time.perf_counter()
    try:
        match = resolve("/search/")
        rep = match.func(req, *match.args, **match.kwargs)
        ms = int((time.perf_counter() - t0) * 1000)
        if rep.status_code == 200:
            return _eval_latence(ms), ms, rep.status_code, "Recherche /search/ répond en HTTP 200."
        return "degrade", ms, rep.status_code, "Réponse recherche inhabituelle."
    except Exception:
        ms = int((time.perf_counter() - t0) * 1000)
        return "indisponible", ms, None, "Échec du contrôle de la recherche."


def _sonder_medias(inclure_externes: bool = False) -> tuple[str, int | None, int | None, str]:
    bucket = (getattr(settings, "AWS_STORAGE_BUCKET_NAME", "") or "").strip()
    if bucket:
        if not inclure_externes:
            return "non_surveille", None, None, "Sonde S3 distante désactivée (mode local)."
        from django.core.files.storage import default_storage

        t0 = time.perf_counter()
        try:
            default_storage.exists("healthcheck_inexistant_k24")
            ms = int((time.perf_counter() - t0) * 1000)
            return _eval_latence(ms), ms, None, "Stockage S3 joignable."
        except Exception:
            return "indisponible", None, None, "Stockage S3 injoignable."
    return "non_surveille", None, None, "Stockage distant non configuré sur cet environnement."


def _sonder_authentification(inclure_externes: bool = False) -> tuple[str, int, int | None, str]:
    t0 = time.perf_counter()
    try:
        resolve("/compte/connexion/")
        get_user_model().objects.exists()
        ms = int((time.perf_counter() - t0) * 1000)
        return _eval_latence(ms), ms, None, "Routage /compte/connexion/ et table comptes actifs."
    except Exception:
        ms = int((time.perf_counter() - t0) * 1000)
        return "indisponible", ms, None, "Échec du contrôle d'authentification."


FONCTIONS_SONDES = {
    "site-web": _sonder_site_web,
    "serveur-render": _sonder_serveur_render,
    "base-donnees": _sonder_base_donnees,
    "api-publique": _sonder_api_publique,
    "services-externes": _sonder_services_externes,
    "publication": _sonder_publication,
    "recherche": _sonder_recherche,
    "medias": _sonder_medias,
    "authentification": _sonder_authentification,
}


def _purger_anciennes_sondes(composant: ComposantService) -> None:
    anciennes = list(
        SondeService.objects.filter(composant=composant)
        .order_by("-verifie_le", "-id")
        .values_list("pk", flat=True)[MAX_SONDES_PAR_COMPOSANT:]
    )
    if anciennes:
        SondeService.objects.filter(pk__in=anciennes).delete()


def executer_sondes(slugs=None, inclure_externes: bool = False) -> list[dict]:
    """Exécute les sondes réelles et enregistre l'historique (sans toucher aux maintenances)."""
    initialiser_composants()
    qs = ComposantService.objects.all().order_by("ordre", "id")
    if slugs:
        qs = qs.filter(slug__in=list(slugs))

    resultats = []
    maintenant = timezone.now()
    for comp in qs:
        if comp.statut_courant == "maintenance":
            resultats.append(
                {
                    "slug": comp.slug,
                    "statut": "maintenance",
                    "latence_ms": None,
                    "message": "Maintenu en maintenance (non écrasé).",
                }
            )
            continue

        fn = FONCTIONS_SONDES.get(comp.slug)
        if fn is None:
            continue

        statut, latence_ms, code_http, message = fn(inclure_externes=inclure_externes)
        message_sur = (message or "")[:200]
        SondeService.objects.create(
            composant=comp,
            verifie_le=maintenant,
            statut=statut,
            latence_ms=latence_ms,
            code_http=code_http,
            message_court=message_sur,
        )
        comp.statut_courant = statut
        comp.est_surveille = statut != "non_surveille"
        comp.derniere_sonde_le = maintenant
        comp.derniere_latence_ms = latence_ms
        comp.save(
            update_fields=[
                "statut_courant",
                "est_surveille",
                "derniere_sonde_le",
                "derniere_latence_ms",
                "modifie_le",
            ]
        )
        _purger_anciennes_sondes(comp)
        resultats.append(
            {
                "slug": comp.slug,
                "statut": statut,
                "latence_ms": latence_ms,
                "message": message_sur,
            }
        )
    return resultats
