from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache

from .models import CODES_STATUT_INFO, STATUTS_INFO, InformationLecteur, ReactionArticle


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
