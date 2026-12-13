"""Ajout des photos d'une réalisation : une requête par photo (délai de 25 s de Render), même pipeline
que la galerie (réduction dans le navigateur, puis WebP ≤ 2048 px sans aucune métadonnée)."""
import logging

from django.contrib.auth.decorators import permission_required
from django.db import transaction
from django.db.models import Max
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from kaloum24_v2.galerie.traitement import PhotoRefusee, enregistrer_image, normaliser, ouvrir

from .formats import COLLECTION, GRANDE, GRILLE, PHOTOS_MAX
from .models import Realisation, RealisationPhoto

log = logging.getLogger(__name__)


def ajouter_photo(realisation, donnees, nom_fichier="photo", utilisateur=None):
    if realisation.photos.count() >= PHOTOS_MAX:
        raise PhotoRefusee(f"{PHOTOS_MAX} photos au maximum par réalisation.")
    webp, taille = normaliser(ouvrir(donnees))
    with transaction.atomic():
        image = enregistrer_image(webp, taille, titre=f"{realisation.titre} — {realisation.vitrine.nom}",
                                  prefixe="vitrine", collection=COLLECTION, utilisateur=utilisateur)
        rang = (realisation.photos.aggregate(m=Max("sort_order"))["m"] or 0) + 1
        photo = RealisationPhoto.objects.create(realisation=realisation, image=image, sort_order=rang)
    try:
        image.get_renditions(GRILLE, GRANDE)
    except Exception:  # Wagtail les refera à la première demande
        log.exception("vitrine : formats non générés pour l'image %s", image.pk)
    return photo


@permission_required("vitrine.change_realisation", raise_exception=True)
def photos(request, pk):
    realisation = get_object_or_404(Realisation.objects.select_related("vitrine", "metier"), pk=pk)
    if request.method == "POST":
        fichier = request.FILES.get("photo")
        if fichier is None:
            return JsonResponse({"ok": False, "message": "Aucun fichier reçu."}, status=400)
        try:
            ajouter_photo(realisation, fichier.read(), fichier.name, request.user)
        except PhotoRefusee as e:
            return JsonResponse({"ok": False, "message": f"{fichier.name} : {e}"}, status=400)
        return JsonResponse({"ok": True, "message": f"{fichier.name} : ajoutée.", "nb": realisation.photos.count()})
    return render(request, "vitrine/admin/photos.html", {
        "realisation": realisation,
        "photos": realisation.photos.select_related("image").order_by("sort_order"),
        "max": PHOTOS_MAX,
        "edit_url": reverse("wagtailsnippets_vitrine_realisation:edit", args=[realisation.pk]),
        "spec": GRILLE,
    })
