import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.utils import timezone
from wagtail.models import Page
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.views.decorators.cache import never_cache
from wagtail.admin import messages

from ..news.models import ArticlePage
from .envoi import actif, lancer, refus
from .models import Abonnement, Alerte


def _b64(octets):
    return base64.urlsafe_b64encode(octets).rstrip(b"=").decode()


def nouvelles_cles():
    cle = ec.generate_private_key(ec.SECP256R1())
    privee = cle.private_numbers().private_value.to_bytes(32, "big")
    publique = cle.public_key().public_bytes(serialization.Encoding.X962,
                                             serialization.PublicFormat.UncompressedPoint)
    return {"VAPID_PUBLIC_KEY": _b64(publique), "VAPID_PRIVATE_KEY": _b64(privee)}


@never_cache
def tableau(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    contexte = {"actif": actif(), "sans_cles": _sans_cles()}
    if request.method == "POST" and request.POST.get("action") == "cles" and _sans_cles():
        contexte["cles"] = nouvelles_cles()  # affichées une fois, jamais enregistrées
    elif request.method == "POST" and request.POST.get("action") == "envoyer" and actif():
        article = ArticlePage.objects.live().public().filter(pk=_entier(request.POST.get("article"))).first()
        titre = " ".join(request.POST.get("titre", "").split())[:120]
        texte = " ".join(request.POST.get("texte", "").split())[:200]
        urgente = request.POST.get("urgente") == "on"
        motif = None
        if article is None:
            motif = "Choisissez un article publié."
        elif request.POST.get("confirme") != "on":
            motif = "Cochez la case de confirmation."
        alerte = None
        if not motif:
            try:
                with transaction.atomic():
                    # Verrou : deux envois simultanés ne doivent pas dépasser le quota.
                    Page.objects.select_for_update().get(depth=1)
                    motif = refus(urgente)
                    if not motif:
                        alerte = Alerte.objects.create(
                            page=article, titre=titre or article.title[:120], texte=texte,
                            urgente=urgente, auteur=request.user)
            except IntegrityError:
                motif = "Une alerte a déjà été envoyée pour cet article."
        if motif:
            messages.error(request, motif)
        else:
            lancer(alerte.pk)
            messages.success(request, "Envoi lancé. Actualisez la page pour voir le résultat.")
            return redirect("alertes_tableau")
    elif request.method == "POST" and request.POST.get("action") == "relancer" and actif():
        alerte = Alerte.objects.filter(pk=_entier(request.POST.get("alerte"))).first()
        # La mise à jour conditionnelle empêche deux relances à la fois.
        if (alerte and alerte.a_relancer() and Alerte.objects.filter(pk=alerte.pk, lancee_le=alerte.lancee_le)
                .update(lancee_le=timezone.now(), terminee=False)):
            lancer(alerte.pk)
            messages.success(request, "Envoi relancé.")
            return redirect("alertes_tableau")
        messages.error(request, "Cette alerte ne peut pas être relancée.")
    contexte.update({
        "articles": ArticlePage.objects.live().public().exclude(
            pk__in=Alerte.objects.values("page_id")).order_by("-first_published_at")[:20],
        "alertes": Alerte.objects.all()[:10],
        "nb_abonnes": Abonnement.objects.count(),
    })
    return TemplateResponse(request, "alertes/admin_tableau.html", contexte)


def _sans_cles():
    """Ne jamais proposer de nouvelles clés quand il y en a : les abonnés seraient perdus."""
    return not (settings.VAPID_PUBLIC_KEY or settings.VAPID_PRIVATE_KEY)


def _entier(valeur):
    try:
        return int(valeur)
    except (TypeError, ValueError):
        return 0
