import hashlib
import json
from urllib.parse import urlencode, urlsplit

from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from kaloum24_v2.news.models import ArticlePage
from kaloum24_v2.utils.avis import avertir_equipe
from kaloum24_v2.utils.models import ArticleTopic
from kaloum24_v2.utils.suivi import nouveau_code_suivi

from .models import (
    CODES_REACTION,
    InformationLecteur,
    OptionSondage,
    ReactionArticle,
    Sondage,
    VoteSondage,
)

INFOS_PAR_HEURE_IP = 5
INFOS_PAR_HEURE_GLOBAL = 100
REACTIONS_PAR_HEURE_IP = 60
REACTIONS_PAR_HEURE_GLOBAL = 1000
VOTES_PAR_HEURE_IP = 30
VOTES_PAR_HEURE_GLOBAL = 1000


def _ip_hash(request):
    ip = (
        request.META.get("HTTP_X_FORWARDED_FOR")
        or request.META.get("REMOTE_ADDR")
        or ""
    ).split(",")[0].strip()
    return hashlib.sha256(ip.encode("utf-8")).hexdigest()[:24]


def _compter(cle):
    """Fenêtre fixe d'une heure : les demandes suivantes ne la prolongent pas."""
    cache.add(cle, 0, 3600)
    try:
        return cache.incr(cle)
    except ValueError:
        return 1


def _lire_json_meme_origine(request, max_bytes=1000):
    origine = request.headers.get("origin")
    if not origine or urlsplit(origine).netloc != request.get_host():
        return None
    if len(request.body) > max_bytes:
        return None
    try:
        donnees = json.loads(request.body)
    except ValueError:
        return None
    return donnees if isinstance(donnees, dict) else None


def _article_public_existe(page_id):
    return ArticlePage.objects.live().public().filter(pk=page_id).exists()


@require_GET
def reactions_etat(request, page_id):
    if not _article_public_existe(page_id):
        raise Http404
    return JsonResponse({"counts": ReactionArticle.compteurs(page_id)})


# csrf_exempt : appel JSON sans authentification ; Origin est vérifié par _lire_json_meme_origine.
@csrf_exempt
@require_POST
def reagir(request, page_id):
    if not _article_public_existe(page_id):
        raise Http404
    donnees = _lire_json_meme_origine(request)
    if donnees is None:
        return JsonResponse({"ok": False}, status=400)

    kind = donnees.get("type")
    jeton = donnees.get("jeton")
    if (
        not isinstance(kind, str)
        or kind not in CODES_REACTION
        or not isinstance(jeton, str)
        or not (16 <= len(jeton) <= 64)
        or not (jeton.isascii() and jeton.isprintable())
    ):
        return JsonResponse({"ok": False}, status=400)

    cle_ip = f"k24-react-ip:{_ip_hash(request)}"
    if (
        _compter(cle_ip) > REACTIONS_PAR_HEURE_IP
        or _compter("k24-react-global") > REACTIONS_PAR_HEURE_GLOBAL
    ):
        return JsonResponse({"ok": False, "erreur": "Trop de réactions en peu de temps."}, status=429)

    jeton_hash = hashlib.sha256(jeton.encode("utf-8")).hexdigest()
    existante = ReactionArticle.objects.filter(
        page_id=page_id,
        type=kind,
        jeton_hash=jeton_hash,
    )
    if existante.exists():
        existante.delete()
        actif = False
    else:
        ReactionArticle.objects.create(
            page_id=page_id,
            type=kind,
            jeton_hash=jeton_hash,
        )
        actif = True

    return JsonResponse({
        "ok": True,
        "type": kind,
        "actif": actif,
        "counts": ReactionArticle.compteurs(page_id),
    })


@require_http_methods(["GET", "POST"])
def j_ai_une_info(request):
    """Formulaire « J'ai une information » avec contact facultatif consenti."""
    rubriques = list(ArticleTopic.objects.order_by("title").values_list("title", flat=True))
    valeurs = {
        "sujet": "",
        "message": "",
        "lieu": "",
        "rubrique": "",
        "nom": "",
        "contact": "",
        "accord_recontact": False,
    }
    if request.method == "POST":
        if request.POST.get("site_web"):  # piège à robots
            return redirect("/")
        valeurs = {
            "sujet": " ".join((request.POST.get("sujet") or "").split())[:160],
            "message": (request.POST.get("message") or "").strip()[:4000],
            "lieu": " ".join((request.POST.get("lieu") or "").split())[:120],
            "rubrique": " ".join((request.POST.get("rubrique") or "").split())[:80],
            "nom": " ".join((request.POST.get("nom") or "").split())[:120],
            "contact": " ".join((request.POST.get("contact") or "").split())[:160],
            "accord_recontact": bool(request.POST.get("accord_recontact")),
        }
        erreur = ""
        cle_ip = f"k24-info-ip:{_ip_hash(request)}"
        if (
            cache.get(cle_ip, 0) >= INFOS_PAR_HEURE_IP
            or cache.get("k24-info-global", 0) >= INFOS_PAR_HEURE_GLOBAL
        ):
            erreur = "Trop d'envois en peu de temps. Réessaie dans une heure."
        elif len(valeurs["sujet"]) < 5:
            erreur = "Indique un sujet clair (5 caractères au moins)."
        elif len(valeurs["message"]) < 20:
            erreur = "Décris l'information plus précisément (20 caractères au moins)."
        elif valeurs["contact"] and not valeurs["accord_recontact"]:
            erreur = "Coche la case d'accord si tu laisses un contact pour que la rédaction puisse te rappeler."

        if erreur:
            return render(request, "interaction/j_ai_une_info.html", {
                "valeurs": valeurs,
                "rubriques": rubriques,
                "erreur": erreur,
                "envoye": False,
            }, status=400)

        info = InformationLecteur.objects.create(
            **valeurs,
            auteur=request.user if request.user.is_authenticated else None,
            code_suivi=nouveau_code_suivi(),
        )
        _compter(cle_ip)
        _compter("k24-info-global")

        # Jamais de nom ni de contact dans l'e-mail d'avis (PLAN_INTERACTION §8 / avis.py).
        lignes = [
            f"Sujet : {info.sujet}",
            f"Lieu : {info.lieu or '(non précisé)'}",
            f"Rubrique : {info.rubrique or '(non précisée)'}",
            f"Code de suivi : {info.code_suivi}",
            f"Contact laissé : {'oui (dans l’admin uniquement)' if info.contact else 'non'}",
            f"File de relecture : {request.build_absolute_uri(reverse('interaction_infos_file'))}",
        ]
        avertir_equipe(f"Information lecteur : {info.sujet}", "\n".join(lignes))
        return redirect(f"{reverse('j_ai_une_info')}?{urlencode({'envoye': '1', 'code': info.code_suivi})}")

    return render(request, "interaction/j_ai_une_info.html", {
        "valeurs": valeurs,
        "rubriques": rubriques,
        "erreur": "",
        "envoye": request.GET.get("envoye") == "1",
        "code_suivi": (request.GET.get("code") or "").strip()[:20],
    })


# csrf_exempt : appel JSON sans authentification ; Origin est vérifié par _lire_json_meme_origine.
@csrf_exempt
@require_POST
def voter_sondage(request, sondage_id):
    sondage = get_object_or_404(Sondage, pk=sondage_id, actif=True)
    if sondage.clos:
        return JsonResponse({"ok": False, "erreur": "Ce sondage est clos.", **sondage.resultats()}, status=400)

    donnees = _lire_json_meme_origine(request)
    if donnees is None:
        return JsonResponse({"ok": False}, status=400)

    option_id = donnees.get("option_id")
    jeton = donnees.get("jeton")
    if (
        not isinstance(option_id, int)
        or not isinstance(jeton, str)
        or not (16 <= len(jeton) <= 64)
        or not (jeton.isascii() and jeton.isprintable())
    ):
        return JsonResponse({"ok": False}, status=400)

    option = OptionSondage.objects.filter(pk=option_id, sondage=sondage).first()
    if option is None:
        return JsonResponse({"ok": False}, status=400)

    cle_ip = f"k24-sond-ip:{_ip_hash(request)}"
    if (
        _compter(cle_ip) > VOTES_PAR_HEURE_IP
        or _compter("k24-sond-global") > VOTES_PAR_HEURE_GLOBAL
    ):
        return JsonResponse({"ok": False, "erreur": "Trop de votes en peu de temps."}, status=429)

    jeton_hash = hashlib.sha256(jeton.encode("utf-8")).hexdigest()
    try:
        with transaction.atomic():
            VoteSondage.objects.create(sondage=sondage, option=option, jeton_hash=jeton_hash)
    except IntegrityError:
        return JsonResponse(
            {"ok": False, "deja_vote": True, "erreur": "Vous avez déjà voté à ce sondage.", **sondage.resultats()},
            status=409,
        )

    return JsonResponse({"ok": True, **sondage.resultats()})
