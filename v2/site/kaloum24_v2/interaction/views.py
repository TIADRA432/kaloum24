import hashlib
import json
import re
from datetime import timedelta
from urllib.parse import urlencode, urlsplit

from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import F
from django.http import Http404, HttpResponseForbidden, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from kaloum24_v2.edition.models import ArticleEditorial
from kaloum24_v2.news.models import ArticlePage
from kaloum24_v2.utils.avis import avertir_equipe
from kaloum24_v2.utils.models import ArticleTopic
from kaloum24_v2.utils.suivi import nouveau_code_suivi

from .models import (
    CODES_MODE_COMMENTAIRE,
    CODES_REACTION,
    CommentaireArticle,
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
COMMENTAIRES_PAR_HEURE_IP = 5
COMMENTAIRES_PAR_HEURE_COMPTE = 15
COMMENTAIRES_PAR_HEURE_GLOBAL = 300
SEUIL_MASQUAGE_COMMENTAIRE = 3
FENETRE_EDITION_MINUTES = 15
RE_LIEN_SPAM = re.compile(r"(https?://|www\.)", re.IGNORECASE)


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


def _commentaires_fermes(article):
    ed = ArticleEditorial.objects.filter(article=article).only("commentaires_fermes").first()
    return bool(ed and ed.commentaires_fermes)


def _contenu_spam(texte):
    if len(RE_LIEN_SPAM.findall(texte)) > 2:
        return "Ton commentaire contient trop de liens (2 liens maximum)."
    mots_bloques = getattr(settings, "COMMENTAIRES_MOTS_BLOQUES", ()) or ()
    bas = texte.lower()
    for mot in mots_bloques:
        m = (mot or "").strip().lower()
        if m and m in bas:
            return "Ce commentaire contient un terme non autorisé par la charte."
    return ""


@require_POST
def publier_commentaire(request, article_id):
    """Publie un commentaire sur un article (connecté, identité publique ou pseudonyme)."""
    article = get_object_or_404(ArticlePage.objects.live().public(), pk=article_id)
    retour = f"{article.url}#commentaires"
    if request.POST.get("site_web"):  # piège à robots
        return HttpResponseRedirect(retour)
    if _commentaires_fermes(article):
        messages.error(request, "Les commentaires sont fermés pour cet article.")
        return HttpResponseRedirect(retour)

    contenu = (request.POST.get("contenu") or "").strip()[:1500]
    erreur = ""
    if len(contenu) < 3:
        erreur = "Écris un commentaire d'au moins 3 caractères."
    else:
        erreur = _contenu_spam(contenu)

    h = _ip_hash(request)
    if not erreur:
        if request.user.is_authenticated:
            cle_user = f"k24-comm-u:{request.user.pk}"
            if (
                cache.get(cle_user, 0) >= COMMENTAIRES_PAR_HEURE_COMPTE
                or cache.get("k24-comm-global", 0) >= COMMENTAIRES_PAR_HEURE_GLOBAL
            ):
                erreur = "Trop de commentaires en peu de temps. Réessaie plus tard."
        else:
            cle_ip = f"k24-comm-ip:{h}"
            if (
                cache.get(cle_ip, 0) >= COMMENTAIRES_PAR_HEURE_IP
                or cache.get("k24-comm-global", 0) >= COMMENTAIRES_PAR_HEURE_GLOBAL
            ):
                erreur = "Trop de commentaires depuis cette connexion. Réessaie dans une heure."

    auteur = None
    mode = "pseudo"
    nom_affiche = ""
    if not erreur:
        if request.user.is_authenticated:
            auteur = request.user
            profil = getattr(request.user, "profil_membre", None)
            nom_profil = (profil.nom_public if profil else (request.user.get_full_name().strip() or request.user.username))[:80]
            mode_demande = (request.POST.get("mode") or "identite").strip()
            if mode_demande not in CODES_MODE_COMMENTAIRE:
                mode_demande = "identite"
            if mode_demande == "pseudo":
                pseudo = " ".join((request.POST.get("pseudo") or "").split())[:60]
                if len(pseudo) < 2:
                    erreur = "Indique un pseudonyme (2 caractères au moins)."
                else:
                    mode = "pseudo"
                    nom_affiche = pseudo
            elif mode_demande == "identite" and profil and profil.profil_public and profil.email_verifie:
                mode = "identite"
                nom_affiche = nom_profil
            else:
                mode = "compte"
                nom_affiche = nom_profil
        else:
            pseudo = " ".join((request.POST.get("pseudo") or "").split())[:60]
            if len(pseudo) < 2:
                erreur = "Indique un pseudonyme (2 caractères au moins)."
            else:
                mode = "pseudo"
                nom_affiche = pseudo

    if erreur:
        messages.error(request, erreur)
        return HttpResponseRedirect(retour)

    parent = None
    parent_id = (request.POST.get("parent_id") or "").strip()
    if parent_id.isdigit():
        cible = CommentaireArticle.objects.filter(pk=int(parent_id), article=article, statut="publie").first()
        if cible:
            # Réponses imbriquées sur un seul niveau (PLAN_COMMUNAUTE §3).
            parent = cible.parent if cible.parent_id else cible

    comm = CommentaireArticle.objects.create(
        article=article,
        parent=parent,
        auteur=auteur,
        mode=mode,
        nom_affiche=nom_affiche,
        contenu=contenu,
        statut="publie",
        ip_hash=h,
    )
    if request.user.is_authenticated:
        _compter(f"k24-comm-u:{request.user.pk}")
    else:
        _compter(f"k24-comm-ip:{h}")
    _compter("k24-comm-global")
    messages.success(request, "Ton commentaire a été publié.")
    return HttpResponseRedirect(f"{article.url}#commentaire-{comm.pk}")


@require_POST
def modifier_commentaire(request, commentaire_id):
    """Modification d'un commentaire par son auteur connecté dans une fenêtre de 15 minutes."""
    if not request.user.is_authenticated:
        return HttpResponseForbidden("Connexion requise.")
    comm = get_object_or_404(CommentaireArticle.objects.select_related("article"), pk=commentaire_id)
    if comm.auteur_id != request.user.pk:
        return HttpResponseForbidden("Accès refusé.")
    retour = f"{comm.article.url}#commentaire-{comm.pk}"
    if timezone.now() - comm.cree_le > timedelta(minutes=FENETRE_EDITION_MINUTES):
        messages.error(request, f"La fenêtre de modification ({FENETRE_EDITION_MINUTES} minutes) est dépassée.")
        return HttpResponseRedirect(retour)
    contenu = (request.POST.get("contenu") or "").strip()[:1500]
    erreur = "Écris un commentaire d'au moins 3 caractères." if len(contenu) < 3 else _contenu_spam(contenu)
    if erreur:
        messages.error(request, erreur)
        return HttpResponseRedirect(retour)
    comm.contenu = contenu
    comm.edite = True
    comm.save(update_fields=["contenu", "edite", "modifie_le"])
    messages.success(request, "Commentaire modifié.")
    return HttpResponseRedirect(retour)


@require_POST
def supprimer_commentaire(request, commentaire_id):
    """Suppression autonome par l'auteur connecté (ou éditeur autorisé)."""
    if not request.user.is_authenticated:
        return HttpResponseForbidden("Connexion requise.")
    comm = get_object_or_404(CommentaireArticle.objects.select_related("article"), pk=commentaire_id)
    profil = getattr(request.user, "profil_membre", None)
    est_ed = request.user.is_superuser or bool(profil and profil.email_verifie and profil.role == "editeur")
    if comm.auteur_id != request.user.pk and not est_ed:
        return HttpResponseForbidden("Accès refusé.")
    retour = f"{comm.article.url}#commentaires"
    comm.delete()
    messages.success(request, "Commentaire supprimé.")
    return HttpResponseRedirect(retour)


@require_POST
def signaler_commentaire(request, commentaire_id):
    """Signalement d'un commentaire (1/IP/24h ; mise en examen automatique au seuil de 3)."""
    comm = get_object_or_404(CommentaireArticle.objects.select_related("article"), pk=commentaire_id, statut="publie")
    retour = f"{comm.article.url}#commentaires"
    cle = f"k24-comm-sig:{comm.pk}:{_ip_hash(request)}"
    if cache.add(cle, 1, 86400):
        CommentaireArticle.objects.filter(pk=comm.pk).update(nb_signalements=F("nb_signalements") + 1)
        comm.refresh_from_db(fields=["nb_signalements"])
        masque_auto = comm.nb_signalements >= SEUIL_MASQUAGE_COMMENTAIRE
        if masque_auto:
            comm.statut = "en_attente"
            comm.save(update_fields=["statut", "modifie_le"])
        avertir_equipe(
            f"Commentaire signalé ({comm.nb_signalements}) : {comm.article.title}",
            "\n".join([
                f"Article : {comm.article.title}",
                f"Auteur affiché : {comm.nom_affiche}",
                f"Signalements : {comm.nb_signalements}" + (" — mis en examen automatiquement." if masque_auto else ""),
                f"Modération /edition/ : {request.build_absolute_uri(reverse('edition:commentaires'))}",
            ]),
        )
    messages.success(request, "Merci — ce commentaire a été signalé pour examen.")
    return HttpResponseRedirect(retour)
