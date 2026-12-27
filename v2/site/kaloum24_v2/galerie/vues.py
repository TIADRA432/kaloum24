"""Vues publiques de la galerie, appelées par les routes de GaleriePage."""
import hashlib
import logging

from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.db.models import F
from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse
from django.urls import reverse
from urllib.parse import urlencode

from ..utils.avis import avertir_equipe
from ..utils.suivi import nouveau_code_suivi
from . import donnees
from .forms import ContributionForm, mots_cles
from .models import PhotoGeo
from .traitement import PhotoRefusee, creer_photo

log = logging.getLogger(__name__)

PREMIERE_PAGE = 24
ENVOIS_PAR_HEURE = 10
SEUIL_RETRAIT_AUTO = 3


def _config_carte():
    return {
        "tuiles": settings.GALERIE_TUILES_URL,
        "attribution": settings.GALERIE_TUILES_ATTRIBUTION,
        "centre": settings.GALERIE_CENTRE,
    }


def accueil(page, request):
    data = donnees.collection()
    entites = data["features"]
    return page.render(request, context_overrides={
        "photos": entites[:PREMIERE_PAGE],
        "nb_photos": len(entites),
        "nb_situees": sum(1 for f in entites if f["geometry"]),
        "donnees_galerie": data,
        "config_carte": _config_carte(),
    })


def geojson(page, request):
    reponse = JsonResponse(donnees.collection(), content_type="application/geo+json",
                           json_dumps_params={"ensure_ascii": False})
    reponse["Cache-Control"] = "public, max-age=300"
    return reponse


def _cle_debit(request):
    ip = (request.META.get("HTTP_X_FORWARDED_FOR") or request.META.get("REMOTE_ADDR") or "").split(",")[0].strip()
    return "galerie:envois:" + hashlib.sha256(ip.encode()).hexdigest()[:24]


def _notifier(photo, request):
    lien = request.build_absolute_uri(reverse("wagtailsnippets_galerie_photogeo:edit", args=[photo.pk]))
    avertir_equipe(
        f"Nouvelle photo publiée : {photo.titre}",
        f"Une photo a été publiée directement sur la carte et la galerie.\n\n"
        f"Titre : {photo.titre}\nLieu : {photo.nom_lieu}\nCode de suivi : {photo.code_suivi or '—'}\n"
        f"\nModération a posteriori / retrait rapide : {lien}\n",
    )


def _initial_utilisateur(request):
    if request.method != "GET" or not request.user.is_authenticated:
        return None
    profil = getattr(request.user, "profil_membre", None)
    credit = profil.nom_public if profil else (request.user.get_full_name().strip() or request.user.username)
    return {"credit": credit[:120], "contact": request.user.email or ""}


def contribuer(page, request):
    ajax = request.headers.get("x-requested-with") == "XMLHttpRequest"
    form = ContributionForm(request.POST or None, request.FILES or None, initial=_initial_utilisateur(request))
    merci = request.GET.get("envoi") == "ok"
    code_merci = (request.GET.get("code") or "").strip()[:20]
    if request.method == "POST":
        cle = _cle_debit(request)
        if cache.get(cle, 0) >= ENVOIS_PAR_HEURE:
            message = "Trop d'envois depuis cette connexion. Réessayez dans une heure."
            if ajax:
                return JsonResponse({"ok": False, "message": message}, status=429)
            form.add_error(None, message)
        elif form.is_valid():
            d = form.cleaned_data
            fichier = d["photo"]
            code_suivi = nouveau_code_suivi()
            auteur = request.user if request.user.is_authenticated else None
            try:
                photo = creer_photo(
                    fichier.read(), nom_fichier=fichier.name, origine=PhotoGeo.CONTRIBUTION,
                    utilisateur=auteur,
                    position=form.position(), source_position=d.get("source_position") or PhotoGeo.SOURCE_CARTE,
                    approx=d["precision"] == "approx", prise_le=d.get("prise_le"), precision_m=d.get("precision_m"),
                    titre=d["titre"], nom_lieu=d["nom_lieu"], description=d["description"],
                    credit=d["credit"], licence=d["licence"], contact=d["contact"], tags=mots_cles(d["mots_cles"]),
                    statut=PhotoGeo.PUBLIEE, auteur=auteur, code_suivi=code_suivi,
                )
            except PhotoRefusee as e:
                if ajax:
                    return JsonResponse({"ok": False, "message": str(e)}, status=400)
                form.add_error("photo", str(e))
            else:
                try:
                    cache.incr(cle)
                except ValueError:
                    cache.set(cle, 1, 3600)
                _notifier(photo, request)
                suivi_url = reverse("compte:suivi_code", args=[photo.code_suivi])
                message = (
                    f"Merci ! Votre photo est publiée sur la carte et la galerie. Code de suivi : {photo.code_suivi}"
                    + ("" if photo.a_position else " (sans position : la rédaction pourra la placer).")
                )
                if ajax:
                    return JsonResponse({
                        "ok": True,
                        "message": message,
                        "code_suivi": photo.code_suivi,
                        "suivi_url": suivi_url,
                    })
                return HttpResponseRedirect(f"{page.url}contribuer/?{urlencode({'envoi': 'ok', 'code': photo.code_suivi})}")
        if ajax:
            erreurs = [f"{form.fields[c].label if c in form.fields else ''} : {' '.join(m)}".lstrip(" :")
                       for c, m in form.errors.items()]
            return JsonResponse({"ok": False, "message": " ".join(erreurs) or "Envoi refusé."}, status=400)
    return TemplateResponse(request, "galerie/contribuer.html", {
        "page": page, "self": page, "form": form, "merci": merci, "code_merci": code_merci,
        "config_carte": _config_carte(),
    })


def signaler(page, request, photo_id):
    """Signalement a posteriori d'une photo publiée (retrait automatique au seuil de 3)."""
    if request.method != "POST":
        return HttpResponseRedirect(page.url)
    photo = get_object_or_404(PhotoGeo, pk=photo_id, statut=PhotoGeo.PUBLIEE)
    cle = f"galerie:signal:{photo.pk}:{_cle_debit(request)}"
    if cache.add(cle, 1, 86400):
        PhotoGeo.objects.filter(pk=photo.pk).update(nb_signalements=F("nb_signalements") + 1)
        photo.refresh_from_db(fields=["nb_signalements"])
        retrait_auto = photo.nb_signalements >= SEUIL_RETRAIT_AUTO
        if retrait_auto:
            photo.statut = PhotoGeo.EN_ATTENTE
            photo.save(update_fields=["statut"])
        lien = request.build_absolute_uri(reverse("wagtailsnippets_galerie_photogeo:edit", args=[photo.pk]))
        avertir_equipe(
            f"Photo signalée ({photo.nb_signalements}) : {photo.titre}",
            f"Une photo publiée a été signalée par un lecteur.\n\nTitre : {photo.titre}\n"
            f"Signalements : {photo.nb_signalements}"
            + (" — mise en attente automatiquement." if retrait_auto else "")
            + f"\n\nExaminer / retirer : {lien}\n",
        )
    messages.success(request, "Merci — votre signalement a été transmis pour examen.")
    return HttpResponseRedirect(page.url)
