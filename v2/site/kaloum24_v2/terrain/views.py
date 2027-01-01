"""Vues publiques des signalements citoyens sur carte (Sprint P4)."""
import hashlib
import re

from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.db import transaction
from django.db.models import Count, F
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from kaloum24_v2.utils.avis import avertir_equipe

from .models import (
    CATEGORIES_TERRAIN,
    CODES_CATEGORIE,
    CODES_SOUS_ETAT_PAR_CATEGORIE,
    DUREES_HEURES,
    SEUIL_ABUS_AUTO,
    SEUIL_RECOUPEMENT,
    SEUIL_RESOLUTION_AUTO,
    SOUS_ETATS_PAR_CATEGORIE,
    SignalementTerrain,
    VoteSignalementTerrain,
)
from .zones import (
    CHOIX_ZONES,
    CODES_ZONE,
    coordonnees_zone,
    valider_coordonnees_guinee,
    zones_coords_json,
)

SIGNALEMENTS_PAR_HEURE_IP = 5
SIGNALEMENTS_PAR_HEURE_COMPTE = 10
SIGNALEMENTS_PAR_HEURE_GLOBAL = 150
ACTIONS_PAR_HEURE_IP = 30
ACTIONS_AUTORISEES = {"confirmer", "resolu", "abus"}
RE_LIEN_SPAM = re.compile(r"(https?://|www\.)", re.IGNORECASE)


def _ip_hash(request) -> str:
    ip = (
        request.META.get("HTTP_X_FORWARDED_FOR")
        or request.META.get("REMOTE_ADDR")
        or ""
    ).split(",")[0].strip()
    return hashlib.sha256(ip.encode("utf-8")).hexdigest()[:24]


def _compter(cle: str) -> int:
    """Fenêtre fixe d'une heure."""
    cache.add(cle, 0, 3600)
    try:
        return cache.incr(cle)
    except ValueError:
        return 1


def _config_carte() -> dict:
    return {
        "tuiles": settings.GALERIE_TUILES_URL,
        "attribution": settings.GALERIE_TUILES_ATTRIBUTION,
        "centre": settings.GALERIE_CENTRE,
    }


def _collection_geojson(queryset) -> dict:
    features = [sig.vers_feature_geojson() for sig in queryset]
    return {
        "type": "FeatureCollection",
        "metadata": {
            "source": "Kaloum24 — Signalements citoyens terrain (Guinée)",
            "licence": "CC BY 4.0 (attribution Kaloum24 obligatoire)",
            "avertissement": (
                "Signalements utilitaires citoyens à durée de vie courte. "
                "Ne constituent pas un constat officiel."
            ),
            "genere_le": timezone.now().isoformat(),
            "total": len(features),
        },
        "features": features,
    }


def _quota_creation(request) -> tuple[str, int]:
    ip_h = _ip_hash(request)
    if request.user.is_authenticated:
        profil = getattr(request.user, "profil_membre", None)
        if profil is not None and profil.email_verifie:
            return f"k24-tr-new-u:{request.user.pk}", SIGNALEMENTS_PAR_HEURE_COMPTE
    return f"k24-tr-new-ip:{ip_h}", SIGNALEMENTS_PAR_HEURE_IP


@never_cache
@require_GET
def carte(request):
    filtre_cat = (request.GET.get("categorie") or "").strip()
    if filtre_cat not in CODES_CATEGORIE:
        filtre_cat = ""
    filtre_zone = (request.GET.get("zone") or "").strip()
    if filtre_zone not in CODES_ZONE:
        filtre_zone = ""

    code_ajoute = (request.GET.get("ajoute") or "").strip().upper()[:20]
    if code_ajoute and not code_ajoute.startswith("K24-"):
        code_ajoute = ""

    maintenant = timezone.now()
    actifs_tous = SignalementTerrain.objects.visibles_en_cours(maintenant)

    par_cat = {code: 0 for code, _ in CATEGORIES_TERRAIN}
    for row in actifs_tous.values("categorie").annotate(n=Count("id")):
        if row["categorie"] in par_cat:
            par_cat[row["categorie"]] = row["n"]

    compteurs = {
        "total": sum(par_cat.values()),
        "recoupes": actifs_tous.filter(nb_confirmations__gte=SEUIL_RECOUPEMENT).count(),
        "carburant": par_cat["carburant"],
        "electricite": par_cat["electricite"],
        "circulation": par_cat["circulation"],
        "eau": par_cat["eau"],
    }

    qs = actifs_tous
    if filtre_cat:
        qs = qs.filter(categorie=filtre_cat)
    if filtre_zone:
        qs = qs.filter(zone=filtre_zone)
    signalements = list(qs[:150])

    return render(
        request,
        "terrain/carte.html",
        {
            "signalements": signalements,
            "geojson_data": _collection_geojson(signalements),
            "config_carte": _config_carte(),
            "compteurs": compteurs,
            "categories": CATEGORIES_TERRAIN,
            "zones": CHOIX_ZONES,
            "filtre_categorie": filtre_cat,
            "filtre_zone": filtre_zone,
            "code_ajoute": code_ajoute,
            "durees_heures": DUREES_HEURES,
        },
    )


def _contexte_formulaire(valeurs: dict, erreur: str = "") -> dict:
    return {
        "valeurs": valeurs,
        "erreur": erreur,
        "categories": CATEGORIES_TERRAIN,
        "sous_etats_par_categorie": SOUS_ETATS_PAR_CATEGORIE,
        "zones": CHOIX_ZONES,
        "zones_coords": zones_coords_json(),
        "config_carte": _config_carte(),
        "durees_heures": DUREES_HEURES,
    }


@never_cache
@require_http_methods(["GET", "POST"])
def signaler(request):
    valeurs = {
        "categorie": "carburant",
        "sous_etat": "file_attente",
        "zone": "kaloum",
        "repere": "",
        "details": "",
        "latitude": "",
        "longitude": "",
        "accord_charte": False,
    }
    if request.method == "GET":
        cat_get = (request.GET.get("categorie") or "").strip()
        if cat_get in CODES_CATEGORIE:
            valeurs["categorie"] = cat_get
            valeurs["sous_etat"] = SOUS_ETATS_PAR_CATEGORIE[cat_get][0][0]
        zone_get = (request.GET.get("zone") or "").strip()
        if zone_get in CODES_ZONE:
            valeurs["zone"] = zone_get
        return render(request, "terrain/signaler.html", _contexte_formulaire(valeurs))

    # Pot de miel anti-robots
    if request.POST.get("site_web"):
        return redirect("/")

    valeurs = {
        "categorie": (request.POST.get("categorie") or "").strip(),
        "sous_etat": (request.POST.get("sous_etat") or "").strip(),
        "zone": (request.POST.get("zone") or "").strip(),
        "repere": " ".join((request.POST.get("repere") or "").split())[:120],
        "details": " ".join((request.POST.get("details") or "").split())[:240],
        "latitude": (request.POST.get("latitude") or "").strip(),
        "longitude": (request.POST.get("longitude") or "").strip(),
        "accord_charte": bool(request.POST.get("accord_charte")),
    }

    cle_quota, plafond = _quota_creation(request)
    if (
        cache.get(cle_quota, 0) >= plafond
        or cache.get("k24-tr-new-global", 0) >= SIGNALEMENTS_PAR_HEURE_GLOBAL
    ):
        return render(
            request,
            "terrain/signaler.html",
            _contexte_formulaire(
                valeurs,
                "Trop de signalements envoyés en peu de temps. Réessaie dans une heure.",
            ),
            status=429,
        )

    erreur = ""
    lat_lng = None
    if valeurs["categorie"] not in CODES_CATEGORIE:
        erreur = "Choisis une catégorie utilitaire valide (carburant, électricité, circulation ou eau)."
    elif valeurs["sous_etat"] not in CODES_SOUS_ETAT_PAR_CATEGORIE.get(valeurs["categorie"], set()):
        erreur = "Choisis une situation correspondant à la catégorie sélectionnée."
    elif valeurs["zone"] not in CODES_ZONE:
        erreur = "Choisis une commune ou une ville de Guinée valide."
    elif len(valeurs["repere"]) < 3:
        erreur = "Indique un repère clair (quartier, carrefour, station ou axe — 3 caractères minimum)."
    elif RE_LIEN_SPAM.search(valeurs["repere"]) or RE_LIEN_SPAM.search(valeurs["details"]):
        erreur = "Les liens web ne sont pas autorisés dans un signalement terrain."
    elif not valeurs["accord_charte"]:
        erreur = "Confirme que ton signalement respecte la charte (factuel, hors politique/sécurité, sans nommer de personne ni de boutique)."
    elif valeurs["latitude"] or valeurs["longitude"]:
        lat_lng = valider_coordonnees_guinee(valeurs["latitude"], valeurs["longitude"])
        if lat_lng is None:
            erreur = "Les coordonnées indiquées doivent se situer en Guinée."

    if erreur:
        return render(
            request,
            "terrain/signaler.html",
            _contexte_formulaire(valeurs, erreur),
            status=400,
        )

    if lat_lng is None:
        lat, lng = coordonnees_zone(valeurs["zone"])
    else:
        lat, lng = lat_lng

    sig = SignalementTerrain.objects.create(
        categorie=valeurs["categorie"],
        sous_etat=valeurs["sous_etat"],
        zone=valeurs["zone"],
        repere=valeurs["repere"],
        details=valeurs["details"],
        latitude=lat,
        longitude=lng,
        auteur=request.user if request.user.is_authenticated else None,
        ip_hash=_ip_hash(request),
    )
    _compter(cle_quota)
    _compter("k24-tr-new-global")

    return redirect(f"{reverse('terrain:carte')}?ajoute={sig.code_suivi}")


@never_cache
@require_POST
def action(request, pk: int):
    sig = get_object_or_404(SignalementTerrain, pk=pk)
    act = (request.POST.get("action") or "").strip()
    if act not in ACTIONS_AUTORISEES:
        return JsonResponse({"ok": False, "erreur": "Action invalide."}, status=400)

    cible = (request.POST.get("next") or "").strip()
    if not (
        cible
        and url_has_allowed_host_and_scheme(
            cible,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        )
    ):
        cible = reverse("terrain:carte")

    ip_h = _ip_hash(request)
    if _compter(f"k24-tr-act:{ip_h}") > ACTIONS_PAR_HEURE_IP:
        messages.error(request, "Trop de retours en peu de temps. Réessaie plus tard.")
        return redirect(cible)

    if not sig.est_visible_public:
        messages.info(request, "Ce signalement n'est plus actif ou a déjà expiré.")
        return redirect(cible)

    passe_en_examen = False
    with transaction.atomic():
        _, cree = VoteSignalementTerrain.objects.get_or_create(
            signalement=sig,
            type_vote=act,
            ip_hash=ip_h,
        )
        if not cree:
            messages.info(request, "Ton retour a déjà été pris en compte pour ce signalement.")
            return redirect(cible)

        if act == "confirmer":
            SignalementTerrain.objects.filter(pk=sig.pk).update(
                nb_confirmations=F("nb_confirmations") + 1,
                modifie_le=timezone.now(),
            )
            messages.success(request, "Merci : ta confirmation renforce la fiabilité de ce signalement.")
        elif act == "resolu":
            SignalementTerrain.objects.filter(pk=sig.pk).update(
                nb_resolutions=F("nb_resolutions") + 1,
                modifie_le=timezone.now(),
            )
            sig.refresh_from_db(fields=["nb_resolutions", "statut"])
            if sig.statut == "actif" and sig.nb_resolutions >= SEUIL_RESOLUTION_AUTO:
                sig.statut = "resolu"
                sig.save(update_fields=["statut", "modifie_le"])
                messages.success(request, "Signalement marqué comme résolu suite aux retours citoyens.")
            else:
                messages.success(request, "Merci : ton retour « résolu » a été enregistré.")
        elif act == "abus":
            SignalementTerrain.objects.filter(pk=sig.pk).update(
                nb_abus=F("nb_abus") + 1,
                modifie_le=timezone.now(),
            )
            sig.refresh_from_db(fields=["nb_abus", "statut"])
            if sig.statut == "actif" and sig.nb_abus >= SEUIL_ABUS_AUTO:
                sig.statut = "en_examen"
                sig.save(update_fields=["statut", "modifie_le"])
                passe_en_examen = True
                messages.warning(
                    request,
                    "Ce signalement a été retiré de la carte le temps d'une vérification éditoriale.",
                )
            else:
                messages.info(request, "Signalement d'abus enregistré. Merci pour ta vigilance.")

    if passe_en_examen:
        lien = request.build_absolute_uri(reverse("edition:terrain"))
        avertir_equipe(
            f"Signalement terrain placé en examen (#{sig.pk})",
            f"Le signalement #{sig.pk} ({sig.get_categorie_display()} — {sig.nom_zone}) "
            f"a atteint {SEUIL_ABUS_AUTO} signalements d'abus et a été masqué automatiquement.\n\n"
            f"Modération : {lien}\n",
        )

    return redirect(cible)


@require_GET
def export_geojson(request):
    filtre_cat = (request.GET.get("categorie") or "").strip()
    if filtre_cat not in CODES_CATEGORIE:
        filtre_cat = ""
    filtre_zone = (request.GET.get("zone") or "").strip()
    if filtre_zone not in CODES_ZONE:
        filtre_zone = ""

    qs = SignalementTerrain.objects.visibles_en_cours()
    if filtre_cat:
        qs = qs.filter(categorie=filtre_cat)
    if filtre_zone:
        qs = qs.filter(zone=filtre_zone)
    donnees = _collection_geojson(list(qs[:300]))

    reponse = JsonResponse(
        donnees,
        content_type="application/geo+json",
        json_dumps_params={"ensure_ascii": False},
    )
    reponse["Cache-Control"] = "public, max-age=60"
    return reponse
