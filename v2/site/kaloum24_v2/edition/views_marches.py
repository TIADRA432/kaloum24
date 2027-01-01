"""Cockpit éditeur des marchés publics (/edition/marches/, is_staff=False autorisé)."""
from datetime import date
import secrets

from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from kaloum24_v2.marches.collecteurs import collecter_tout, initialiser_sources_marches
from kaloum24_v2.marches.models import (
    CATEGORIES_MARCHE,
    CODES_CATEGORIE_MARCHE,
    CODES_TYPE_AVIS,
    TYPES_AVIS,
    AvisMarche,
    SourceMarche,
)

from .views import editeur_requis, est_editeur


@never_cache
@editeur_requis
@require_GET
def cockpit_marches(request):
    initialiser_sources_marches()
    sources = list(SourceMarche.objects.annotate(nb_avis=Count("avis")).order_by("nom"))
    sources_manuelles = [s for s in sources if s.code in ("redaction-kaloum24", "armp-guinee")]
    avis = list(AvisMarche.objects.select_related("source")[:50])
    return render(
        request,
        "edition/marches.html",
        {
            "sources": sources,
            "sources_manuelles": sources_manuelles,
            "avis_liste": avis,
            "types_avis": TYPES_AVIS,
            "categories": CATEGORIES_MARCHE,
            "date_defaut": timezone.localdate().isoformat(),
            "est_editeur": est_editeur(request.user),
        },
    )


@never_cache
@editeur_requis
@require_POST
def ajouter_avis(request):
    initialiser_sources_marches()
    source_code = (request.POST.get("source_code") or "redaction-kaloum24").strip()
    if source_code not in ("redaction-kaloum24", "armp-guinee"):
        source_code = "redaction-kaloum24"
    source = get_object_or_404(SourceMarche, code=source_code)

    titre = " ".join((request.POST.get("titre") or "").split())[:350]
    url_off = (request.POST.get("url_officielle") or "").strip()[:600]
    if len(titre) < 5:
        messages.error(request, "Le titre de l'avis doit contenir au moins 5 caractères.")
        return redirect("edition:marches")
    if not (url_off.startswith("https://") or url_off.startswith("http://")):
        messages.error(request, "Le lien officiel doit commencer par https:// ou http://.")
        return redirect("edition:marches")

    type_avis = (request.POST.get("type_avis") or "aao").strip()
    if type_avis not in CODES_TYPE_AVIS:
        type_avis = "aao"
    categorie = (request.POST.get("categorie_marche") or "non_precise").strip()
    if categorie not in CODES_CATEGORIE_MARCHE:
        categorie = "non_precise"

    date_pub_str = (request.POST.get("date_publication") or "").strip()
    try:
        date_pub = date.fromisoformat(date_pub_str)
    except ValueError:
        date_pub = timezone.localdate()

    date_clot_str = (request.POST.get("date_cloture") or "").strip()
    date_clot = None
    if date_clot_str:
        try:
            date_clot = date.fromisoformat(date_clot_str)
        except ValueError:
            date_clot = None

    AvisMarche.objects.create(
        source=source,
        identifiant_externe=f"manuel-{secrets.token_hex(6)}",
        reference=" ".join((request.POST.get("reference") or "").split())[:160],
        titre=titre,
        resume=(request.POST.get("resume") or "").strip()[:1000],
        type_avis=type_avis,
        categorie_marche=categorie,
        autorite_contractante=" ".join((request.POST.get("autorite_contractante") or "").split())[:220],
        pays="GIN",
        date_publication=date_pub,
        date_cloture=date_clot,
        url_officielle=url_off,
        langue="fr",
        visible=True,
    )
    messages.success(request, f"Avis publié : « {titre[:80]} ».")
    return redirect("edition:marches")


@never_cache
@editeur_requis
@require_POST
def basculer_visibilite(request, avis_id: int):
    avis = get_object_or_404(AvisMarche, pk=avis_id)
    avis.visible = not avis.visible
    avis.save(update_fields=["visible", "modifie_le"])
    etat = "visible" if avis.visible else "masqué"
    messages.success(request, f"Avis #{avis.pk} désormais {etat}.")
    return redirect("edition:marches")


@never_cache
@editeur_requis
@require_POST
def lancer_collecte(request):
    bilan = collecter_tout(source_filtre="toutes", limite=25)
    if bilan["erreurs"]:
        messages.warning(
            request,
            f"Collecte partielle : {bilan['crees']} créé(s), {bilan['mis_a_jour']} mis à jour, "
            f"{len(bilan['erreurs'])} erreur(s) enregistrée(s).",
        )
    else:
        messages.success(
            request,
            f"Collecte terminée : {bilan['crees']} créé(s), {bilan['mis_a_jour']} mis à jour.",
        )
    return redirect("edition:marches")
