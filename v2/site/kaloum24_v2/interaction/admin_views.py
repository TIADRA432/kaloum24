from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache

from .models import (
    CODES_STATUT_INFO,
    STATUTS_INFO,
    InformationLecteur,
    OptionSondage,
    ReactionArticle,
    Sondage,
)


def acces_infos(user):
    """Accès restreint : super-utilisateur ou groupe Relecteurs (protection des sources)."""
    if not getattr(user, "is_authenticated", False):
        return False
    return user.is_superuser or user.groups.filter(name="Relecteurs").exists()


@never_cache
def file_infos(request):
    if not acces_infos(request.user):
        raise PermissionDenied

    if request.method == "POST":
        info = get_object_or_404(InformationLecteur, pk=request.POST.get("info_id"))
        statut = (request.POST.get("statut") or "").strip()
        note = (request.POST.get("note_equipe") or "").strip()[:2000]
        if statut in CODES_STATUT_INFO:
            info.statut = statut
            info.note_equipe = note
            if statut != "nouveau" and not info.traite_le:
                info.traite_le = timezone.now()
            info.save(update_fields=["statut", "note_equipe", "traite_le"])
            messages.success(request, f"Information #{info.pk} mise à jour ({info.get_statut_display()}).")
        filtre = request.POST.get("filtre") or ""
        url = reverse("interaction_infos_file")
        if filtre in CODES_STATUT_INFO:
            url += f"?statut={filtre}"
        return redirect(url)

    filtre = (request.GET.get("statut") or "").strip()
    qs = InformationLecteur.objects.all()
    if filtre in CODES_STATUT_INFO:
        qs = qs.filter(statut=filtre)

    comptes = {code: 0 for code, _ in STATUTS_INFO}
    for row in InformationLecteur.objects.values("statut").annotate(total=Count("id")):
        if row["statut"] in comptes:
            comptes[row["statut"]] = row["total"]

    top_reactions = list(
        ReactionArticle.objects.values("page_id", "page__title")
        .annotate(
            total=Count("id"),
            pertinent=Count("id", filter=Q(type="pertinent")),
            utile=Count("id", filter=Q(type="utile")),
            debattre=Count("id", filter=Q(type="debattre")),
        )
        .order_by("-total")[:10]
    )

    return render(request, "interaction/admin_file.html", {
        "infos": list(qs[:50]),
        "statuts": STATUTS_INFO,
        "filtres_statuts": [(code, libelle, comptes[code]) for code, libelle in STATUTS_INFO],
        "filtre": filtre if filtre in CODES_STATUT_INFO else "",
        "total_infos": sum(comptes.values()),
        "top_reactions": top_reactions,
    })


@never_cache
def sondages_admin(request):
    """Création et suivi des sondages (« Question de la semaine »)."""
    if not acces_infos(request.user):
        raise PermissionDenied

    if request.method == "POST":
        action = request.POST.get("action") or ""
        if action == "creer":
            question = " ".join((request.POST.get("question") or "").split())[:200]
            contexte = " ".join((request.POST.get("contexte") or "").split())[:300]
            brutes = [
                " ".join((request.POST.get(f"option_{i}") or "").split())[:120]
                for i in range(1, 6)
            ]
            options = [o for o in brutes if o]
            if len(question) < 8 or len(options) < 2:
                messages.error(request, "Indique une question (8 caractères min.) et au moins 2 choix.")
            else:
                # Désactive les anciens sondages ouverts pour n'afficher que la nouvelle question.
                Sondage.objects.filter(actif=True, clos=False).update(actif=False)
                sondage = Sondage.objects.create(question=question, contexte=contexte, actif=True, clos=False)
                for idx, lib in enumerate(options, start=1):
                    OptionSondage.objects.create(sondage=sondage, libelle=lib, ordre=idx)
                messages.success(request, f"Sondage « {sondage.question} » publié sur l'accueil.")
        elif action in ("clore", "rouvrir", "masquer"):
            sondage = get_object_or_404(Sondage, pk=request.POST.get("sondage_id"))
            if action == "clore":
                sondage.clos = True
                sondage.ferme_le = timezone.now()
                sondage.save(update_fields=["clos", "ferme_le"])
                messages.success(request, "Sondage clos (résultats finaux visibles).")
            elif action == "rouvrir":
                Sondage.objects.filter(actif=True).exclude(pk=sondage.pk).update(actif=False)
                sondage.actif = True
                sondage.clos = False
                sondage.ferme_le = None
                sondage.save(update_fields=["actif", "clos", "ferme_le"])
                messages.success(request, "Sondage réouvert sur l'accueil.")
            elif action == "masquer":
                sondage.actif = False
                sondage.save(update_fields=["actif"])
                messages.success(request, "Sondage masqué de l'accueil.")
        return redirect(reverse("interaction_sondages"))

    sondages = [
        {"obj": s, "res": s.resultats()}
        for s in Sondage.objects.prefetch_related("options").all()[:20]
    ]
    return render(request, "interaction/admin_sondages.html", {"sondages": sondages})
