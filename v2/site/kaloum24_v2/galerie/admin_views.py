"""Import de photos par la rédaction : le navigateur lit les métadonnées, réduit chaque photo
et l'envoie seule (une requête par photo, pour tenir dans le délai de 25 s de Render)."""
from django.contrib.auth.decorators import permission_required
from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse

from .forms import ImportRedactionForm
from .models import PhotoGeo
from .traitement import PhotoRefusee, creer_photo


@permission_required("galerie.add_photogeo", raise_exception=True)
def importer(request):
    if request.method == "POST":
        form = ImportRedactionForm(request.POST, request.FILES)
        if not form.is_valid():
            return JsonResponse({"ok": False, "message": form.errors.as_text()}, status=400)
        d = form.cleaned_data
        fichier = d["photo"]
        try:
            photo = creer_photo(
                fichier.read(), nom_fichier=fichier.name, origine=PhotoGeo.REDACTION, utilisateur=request.user,
                position=form.position(), source_position=d.get("source_position") or PhotoGeo.SOURCE_EXIF,
                prise_le=d.get("prise_le"), precision_m=d.get("precision_m"),
                credit=d["credit"], licence=d["licence"], nom_lieu=d["nom_lieu"], statut=PhotoGeo.EN_ATTENTE,
            )
        except PhotoRefusee as e:
            return JsonResponse({"ok": False, "message": f"{fichier.name} : {e}"}, status=400)
        situee = "située" if photo.a_position else "SANS position (à localiser)"
        return JsonResponse({
            "ok": True,
            "message": f"{fichier.name} : importée, {situee}.",
            "url": reverse("wagtailsnippets_galerie_photogeo:edit", args=[photo.pk]),
        })

    compte = {s: PhotoGeo.objects.filter(statut=s).count() for s, _ in PhotoGeo.STATUTS}
    return render(request, "galerie/admin_importer.html", {
        "page_title": "Importer des photos (galerie)",
        "compte": compte,
        "a_localiser": PhotoGeo.objects.filter(latitude__isnull=True).exclude(statut=PhotoGeo.REJETEE).count(),
        "licences": PhotoGeo.LICENCES,
        "credit_defaut": request.user.get_full_name() or request.user.get_username(),
        "liste_url": reverse("wagtailsnippets_galerie_photogeo:list"),
    })
