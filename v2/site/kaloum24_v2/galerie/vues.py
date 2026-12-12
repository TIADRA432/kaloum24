"""Vues publiques de la galerie, appelées par les routes de GaleriePage."""
import hashlib
import logging

from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.http import HttpResponseRedirect, JsonResponse
from django.template.response import TemplateResponse
from django.urls import reverse

from . import donnees
from .forms import ContributionForm, mots_cles
from .models import PhotoGeo
from .traitement import PhotoRefusee, creer_photo

log = logging.getLogger(__name__)

PREMIERE_PAGE = 24
ENVOIS_PAR_HEURE = 10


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
    destinataire = getattr(settings, "GALERIE_EMAIL_MODERATION", None) or settings.DEFAULT_FROM_EMAIL
    lien = request.build_absolute_uri(reverse("wagtailsnippets_galerie_photogeo:edit", args=[photo.pk]))
    send_mail(
        f"[Kaloum24] Photo à valider : {photo.titre}",
        f"Une photo a été proposée pour la galerie.\n\nTitre : {photo.titre}\nLieu : {photo.nom_lieu}\n"
        f"Crédit : {photo.credit}\n\nÀ valider ou rejeter ici : {lien}\n",
        settings.DEFAULT_FROM_EMAIL, [destinataire], fail_silently=True,
    )


def contribuer(page, request):
    ajax = request.headers.get("x-requested-with") == "XMLHttpRequest"
    form = ContributionForm(request.POST or None, request.FILES or None)
    merci = request.GET.get("envoi") == "ok"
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
            try:
                photo = creer_photo(
                    fichier.read(), nom_fichier=fichier.name, origine=PhotoGeo.CONTRIBUTION,
                    position=form.position(), source_position=d.get("source_position") or PhotoGeo.SOURCE_CARTE,
                    approx=d["precision"] == "approx", prise_le=d.get("prise_le"), precision_m=d.get("precision_m"),
                    titre=d["titre"], nom_lieu=d["nom_lieu"], description=d["description"],
                    credit=d["credit"], licence=d["licence"], contact=d["contact"], tags=mots_cles(d["mots_cles"]),
                    statut=PhotoGeo.EN_ATTENTE,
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
                message = ("Merci ! Votre photo est arrivée. Elle sera visible après relecture par la rédaction."
                           + ("" if photo.a_position else " Elle n'a pas de position : la rédaction la placera."))
                if ajax:
                    return JsonResponse({"ok": True, "message": message})
                return HttpResponseRedirect(page.url + "contribuer/?envoi=ok")
        if ajax:
            erreurs = [f"{form.fields[c].label if c in form.fields else ''} : {' '.join(m)}".lstrip(" :")
                       for c, m in form.errors.items()]
            return JsonResponse({"ok": False, "message": " ".join(erreurs) or "Envoi refusé."}, status=400)
    return TemplateResponse(request, "galerie/contribuer.html", {
        "page": page, "self": page, "form": form, "merci": merci, "config_carte": _config_carte(),
    })
