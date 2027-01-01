"""Cockpit éditeurs des signalements terrain (/edition/terrain/, is_staff=False autorisé)."""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from kaloum24_v2.terrain.models import SignalementTerrain

from .views import editeur_requis, est_editeur

FILTRES_STATUT = ("tous", "en_examen", "actif", "expires", "resolu", "rejete")
ACTIONS_MODERATION = {
    "valider": ("actif", "remis en ligne"),
    "resoudre": ("resolu", "marqué comme résolu"),
    "rejeter": ("rejete", "rejeté et masqué"),
}


@never_cache
@editeur_requis
@require_GET
def cockpit_terrain(request):
    filtre = (request.GET.get("statut") or "tous").strip()
    if filtre not in FILTRES_STATUT:
        filtre = "tous"

    maintenant = timezone.now()
    tous = SignalementTerrain.objects.all()

    compteurs = {
        "en_examen": tous.filter(statut="en_examen").count(),
        "actifs": tous.visibles_en_cours(maintenant).count(),
        "expires": tous.expires(maintenant).count(),
        "resolus": tous.filter(statut="resolu").count(),
        "rejetes": tous.filter(statut="rejete").count(),
    }

    if filtre == "en_examen":
        qs = tous.filter(statut="en_examen")
    elif filtre == "actif":
        qs = tous.visibles_en_cours(maintenant)
    elif filtre == "expires":
        qs = tous.expires(maintenant)
    elif filtre == "resolu":
        qs = tous.filter(statut="resolu")
    elif filtre == "rejete":
        qs = tous.filter(statut="rejete")
    else:
        qs = tous

    return render(
        request,
        "edition/terrain.html",
        {
            "signalements": list(qs[:100]),
            "filtre": filtre,
            "compteurs": compteurs,
            "est_editeur": est_editeur(request.user),
        },
    )


@never_cache
@editeur_requis
@require_POST
def moderer_signalement(request, signalement_id: int):
    sig = get_object_or_404(SignalementTerrain, pk=signalement_id)
    act = (request.POST.get("action") or "").strip()
    if act not in ACTIONS_MODERATION:
        messages.error(request, "Action de modération invalide.")
        return redirect("edition:terrain")

    nouveau_statut, libelle = ACTIONS_MODERATION[act]
    sig.statut = nouveau_statut
    note = " ".join((request.POST.get("note_moderation") or "").split())[:240]
    if note:
        sig.note_moderation = note
    sig.save(update_fields=["statut", "note_moderation", "modifie_le"])
    messages.success(request, f"Signalement #{sig.pk} {libelle}.")
    return redirect("edition:terrain")
