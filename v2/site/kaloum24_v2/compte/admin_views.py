from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache

from .models import CODES_ROLE_MEMBRE, ROLES_MEMBRE, ProfilMembre


@never_cache
def membres_admin(request):
    """Validation des demandes de rôle Contributeur (hors /admin/ technique). Superuser seul."""
    if not getattr(request.user, "is_authenticated", False) or not request.user.is_superuser:
        raise PermissionDenied

    if request.method == "POST":
        profil = get_object_or_404(ProfilMembre, pk=request.POST.get("profil_id"))
        action = request.POST.get("action") or ""
        if action == "approuver":
            profil.role = "contributeur"
            profil.demande_contributeur = False
            profil.save(update_fields=["role", "demande_contributeur", "modifie_le"])
            messages.success(request, f"{profil.nom_public} est maintenant Contributeur autorisé (hors admin).")
        elif action == "refuser":
            profil.demande_contributeur = False
            profil.save(update_fields=["demande_contributeur", "modifie_le"])
            messages.success(request, f"Demande de {profil.nom_public} classée.")
        elif action == "changer_role":
            nouveau_role = (request.POST.get("role") or "").strip()
            if nouveau_role in CODES_ROLE_MEMBRE:
                profil.role = nouveau_role
                if nouveau_role != "membre":
                    profil.demande_contributeur = False
                profil.save(update_fields=["role", "demande_contributeur", "modifie_le"])
                messages.success(request, f"Rôle de {profil.nom_public} mis à jour : {profil.get_role_display()}.")
        return redirect(reverse("compte_admin_membres"))

    filtre = (request.GET.get("filtre") or "").strip()
    qs = ProfilMembre.objects.select_related("user")
    if filtre == "demandes":
        qs = qs.filter(demande_contributeur=True)
    elif filtre == "contributeurs":
        qs = qs.filter(role__in=["contributeur", "editeur"])

    return render(request, "compte/admin_membres.html", {
        "profils": list(qs[:100]),
        "roles": ROLES_MEMBRE,
        "filtre": filtre,
        "nb_total": ProfilMembre.objects.count(),
        "nb_demandes": ProfilMembre.objects.filter(demande_contributeur=True).count(),
        "nb_contributeurs": ProfilMembre.objects.filter(role__in=["contributeur", "editeur"]).count(),
    })
