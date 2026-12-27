import base64
import binascii
import hashlib
import json
from urllib.parse import urlsplit

from django.conf import settings
from django.core.cache import cache
from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from ..utils.models import ArticleTopic
from .envoi import actif, adresse_permise
from .models import Abonnement

NOUVEAUX_PAR_IP = 100
NOUVEAUX_PAR_HEURE = 500
ABONNEMENTS_MAX = 20000


def rubriques_ouvertes():
    return ArticleTopic.objects.filter(article_pages__live=True).distinct().order_by("title")


@require_GET
def preferences(request):
    # Envoi coupé : la page reste ouverte aux abonnés pour qu'ils puissent partir.
    if not actif() and not Abonnement.objects.exists():
        raise Http404
    return render(request, "alertes/preferences.html", {"rubriques": rubriques_ouvertes()})


def _lire(request):
    """JSON envoyé par notre propre page (même origine), ou None."""
    origine = request.headers.get("origin")
    if not origine or urlsplit(origine).netloc != request.get_host():
        return None
    if len(request.body) > 4000:
        return None
    try:
        donnees = json.loads(request.body)
    except ValueError:
        return None
    if not isinstance(donnees, dict):
        return None
    endpoint = donnees.get("endpoint")
    if (not isinstance(endpoint, str) or len(endpoint) > 1000
            or not (endpoint.isascii() and endpoint.isprintable())):
        return None
    return donnees


def _cle_valide(valeur, taille):
    if not isinstance(valeur, str) or len(valeur) > 200:
        return False
    try:
        return len(base64.urlsafe_b64decode(valeur + "=" * (-len(valeur) % 4))) == taille
    except (binascii.Error, ValueError):
        return False


def _compter(cle):
    """Fenêtre fixe d'une heure : les demandes suivantes ne la prolongent pas."""
    cache.add(cle, 0, 3600)
    try:
        return cache.incr(cle)
    except ValueError:
        return 1


def _trop(request):
    """Ne compte que les nouveaux abonnements. Le plafond par IP est large (les opérateurs
    mobiles partagent des adresses) ; le plafond global tient même si l'IP est falsifiée."""
    ip = (request.META.get("HTTP_X_FORWARDED_FOR") or request.META.get("REMOTE_ADDR") or "").split(",")[0].strip()
    cle = "alertes:" + hashlib.sha256(ip.encode()).hexdigest()[:24]
    return _compter(cle) > NOUVEAUX_PAR_IP or _compter("alertes:total") > NOUVEAUX_PAR_HEURE


# csrf_exempt : appel en JSON sans formulaire ; l'en-tête Origin est vérifié par _lire.
@csrf_exempt
@require_POST
def abonner(request):
    if not actif():
        raise Http404
    d = _lire(request)
    if d is None:
        return JsonResponse({"ok": False}, status=400)
    cles = d.get("keys") if isinstance(d.get("keys"), dict) else {}
    endpoint = d["endpoint"]
    if (not adresse_permise(endpoint)
            or not _cle_valide(cles.get("p256dh"), 65) or not _cle_valide(cles.get("auth"), 16)):
        return JsonResponse({"ok": False}, status=400)
    valeurs = {"p256dh": cles["p256dh"], "auth": cles["auth"]}
    # Sans « rubriques », on ne touche pas au choix déjà fait.
    if isinstance(d.get("rubriques"), list):
        connues = set(rubriques_ouvertes().values_list("slug", flat=True))
        valeurs["rubriques"] = sorted({r for r in d["rubriques"] if isinstance(r, str) and r in connues})
    if not Abonnement.objects.filter(endpoint=endpoint).exists():
        if _trop(request):
            return JsonResponse({"ok": False}, status=429)
        if Abonnement.objects.count() >= ABONNEMENTS_MAX:
            return JsonResponse({"ok": False}, status=503)
    abonnement, _ = Abonnement.objects.update_or_create(endpoint=endpoint, defaults=valeurs)
    return JsonResponse({"ok": True, "rubriques": abonnement.rubriques})


@csrf_exempt
@require_POST
def desabonner(request):
    """Possible même si l'envoi est coupé : on doit toujours pouvoir partir."""
    d = _lire(request)
    if d is None:
        return JsonResponse({"ok": False}, status=400)
    Abonnement.objects.filter(endpoint=d["endpoint"]).delete()
    return JsonResponse({"ok": True})
