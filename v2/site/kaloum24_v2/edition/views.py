"""Vues du CMS frontend /edition/ (strictement indépendant de /admin/ et /django-admin/)."""
import hashlib
import json
from functools import wraps

from django.contrib import messages
from django.core.cache import cache
from django.db.models import F
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from wagtail.images import get_image_model

from kaloum24_v2.galerie.models import PhotoGeo
from kaloum24_v2.galerie.traitement import PhotoRefusee
from kaloum24_v2.interaction.models import CommentaireArticle
from kaloum24_v2.news.models import ArticlePage
from kaloum24_v2.prix import services as prix_services
from kaloum24_v2.prix.models import (
    AlerteMarche,
    JournalCorrection,
    Lieu,
    Observation,
    Pays,
    Produit,
    REGIMES_PRIX,
    ReleveCitoyen,
    STATUTS_DISPONIBILITE,
    SourceDonnee,
)
from kaloum24_v2.utils.avis import avertir_equipe
from kaloum24_v2.utils.models import ArticleTopic, AuthorSnippet

from .models import (
    CODES_LANGUE_ARTICLE,
    CODES_MOTIF_SIGNALEMENT,
    LANGUES_ARTICLE,
    MOTIFS_SIGNALEMENT,
    ArticleEditorial,
    HistoriqueEditorial,
    SignalementArticle,
)
from .services import (
    depublier_article_wagtail,
    enregistrer_article,
    est_contributeur_editorial,
    est_editeur,
    extraire_blocs_depuis_article,
    journaliser,
    medias_accessibles,
    nom_public_utilisateur,
    peut_gerer_article,
    televerser_media,
)

CREATIONS_PAR_HEURE = 10
MEDIAS_PAR_HEURE = 20


def _ip_hash(request):
    ip = (
        request.META.get("HTTP_X_FORWARDED_FOR")
        or request.META.get("REMOTE_ADDR")
        or ""
    ).split(",")[0].strip()
    return hashlib.sha256(ip.encode("utf-8")).hexdigest()[:24]


def _compter(cle):
    cache.add(cle, 0, 3600)
    try:
        return cache.incr(cle)
    except ValueError:
        return 1


def contributeur_requis(vue):
    @wraps(vue)
    def _wrap(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"{reverse('compte:connexion')}?next={request.get_full_path()}")
        if not est_contributeur_editorial(request.user):
            return render(request, "edition/acces_refuse.html", {
                "profil": getattr(request.user, "profil_membre", None),
            }, status=403)
        return vue(request, *args, **kwargs)
    return _wrap


def editeur_requis(vue):
    @wraps(vue)
    def _wrap(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"{reverse('compte:connexion')}?next={request.get_full_path()}")
        if not est_editeur(request.user):
            return render(request, "edition/acces_refuse.html", {
                "profil": getattr(request.user, "profil_membre", None),
                "editeur_requis": True,
            }, status=403)
        return vue(request, *args, **kwargs)
    return _wrap


def _article_autorise(request, article_id):
    article = get_object_or_404(ArticlePage.objects.select_related("topic", "author"), pk=article_id)
    if not peut_gerer_article(request.user, article):
        return None
    return article


def _lire_blocs_post(request):
    """Lit les blocs depuis le JSON du constructeur visuel, ou replie sur le champ texte simple sans JS."""
    brut_json = (request.POST.get("blocs_json") or "").strip()
    if brut_json:
        try:
            donnees = json.loads(brut_json)
            if isinstance(donnees, list):
                return donnees
        except ValueError:
            pass
    texte_simple = (request.POST.get("corps_simple") or "").strip()
    if texte_simple:
        return [{"type": "paragraph", "text": texte_simple}]
    return []


@never_cache
@contributeur_requis
@require_GET
def tableau_bord(request):
    editeur = est_editeur(request.user)
    filtre = (request.GET.get("statut") or "tous").strip()

    if editeur:
        qs = ArticlePage.objects.select_related("topic", "author", "editorial").order_by("-latest_revision_created_at", "-pk")
    else:
        qs = (
            ArticlePage.objects.filter(editorial__auteur_compte=request.user)
            .select_related("topic", "author", "editorial")
            .order_by("-latest_revision_created_at", "-pk")
        )

    nb_total = qs.count()
    nb_publies = qs.filter(live=True).count()
    nb_brouillons = qs.filter(live=False).count()

    if filtre == "publies":
        qs = qs.filter(live=True)
    elif filtre == "brouillons":
        qs = qs.filter(live=False)
    else:
        filtre = "tous"

    nb_medias = medias_accessibles(request.user).count()
    nb_signalements = SignalementArticle.objects.filter(statut="ouvert").count() if editeur else 0
    nb_commentaires_attente = CommentaireArticle.objects.filter(statut="en_attente").count() if editeur else 0
    nb_prix_attente = ReleveCitoyen.objects.filter(statut__in=("a_confirmer", "aberrant")).count() if editeur else 0
    photos_recentes = list(
        PhotoGeo.objects.filter(auteur=request.user).order_by("-cree_le")[:5]
    )

    return render(request, "edition/tableau_bord.html", {
        "articles": list(qs[:50]),
        "filtre": filtre,
        "nb_total": nb_total,
        "nb_publies": nb_publies,
        "nb_brouillons": nb_brouillons,
        "nb_medias": nb_medias,
        "nb_signalements": nb_signalements,
        "nb_commentaires_attente": nb_commentaires_attente,
        "nb_prix_attente": nb_prix_attente,
        "photos_recentes": photos_recentes,
        "est_editeur": editeur,
        "nom_public": nom_public_utilisateur(request.user),
    })


@never_cache
@contributeur_requis
@require_http_methods(["GET", "POST"])
def editer_article(request, article_id=None):
    editeur = est_editeur(request.user)
    article = None
    ed = None
    if article_id is not None:
        article = _article_autorise(request, article_id)
        if article is None:
            return render(request, "edition/acces_refuse.html", {
                "profil": getattr(request.user, "profil_membre", None),
                "objet_interdit": True,
            }, status=403)
        ed = getattr(article, "editorial", None)

    rubriques_list = list(ArticleTopic.objects.order_by("title"))
    auteurs_list = list(AuthorSnippet.objects.order_by("title")) if editeur else []
    medias_list = list(medias_accessibles(request.user)[:30])
    medias_json = [
        {"id": m.pk, "title": m.title, "url": m.get_rendition("fill-240x160").url}
        for m in medias_list
    ]
    produits_prix_json = [
        {"id": p.pk, "nom": p.nom, "unite": p.unite}
        for p in Produit.objects.order_by("ordre", "nom")
    ]

    if article is not None:
        brouillon = article.get_latest_revision_as_object()
        blocs_init = extraire_blocs_depuis_article(brouillon)
        valeurs = {
            "titre": brouillon.title,
            "topic_id": str(brouillon.topic_id or ""),
            "author_id": str(brouillon.author_id or ""),
            "dateline": brouillon.dateline,
            "introduction": brouillon.introduction,
            "langue": brouillon.langue or (ed.langue if ed else "fr"),
            "groupe_traduction": brouillon.groupe_traduction or "",
            "etiquettes": ed.etiquettes if ed else "",
            "sources_brut": ed.sources_brut if ed else "",
            "seo_title": brouillon.seo_title,
            "search_description": brouillon.search_description,
            "image_principale_id": str(ed.image_principale_id or (brouillon.listing_image_id or "")) if ed else str(brouillon.listing_image_id or ""),
            "image_alt": ed.image_alt if ed else "",
            "image_legende": ed.image_legende if ed else "",
            "image_credit": ed.image_credit if ed else "",
            "commentaires_fermes": bool(ed.commentaires_fermes) if ed else False,
        }
    else:
        blocs_init = [{"type": "paragraph", "text": ""}]
        valeurs = {
            "titre": "",
            "topic_id": str(rubriques_list[0].pk) if rubriques_list else "",
            "author_id": "",
            "dateline": "",
            "introduction": "",
            "langue": "fr",
            "groupe_traduction": "",
            "etiquettes": "",
            "sources_brut": "",
            "seo_title": "",
            "search_description": "",
            "image_principale_id": "",
            "image_alt": "",
            "image_legende": "",
            "image_credit": "",
            "commentaires_fermes": False,
        }

    erreur = ""
    if request.method == "POST":
        action = request.POST.get("action") or "brouillon"
        publier = action == "publier"

        valeurs = {
            "titre": " ".join((request.POST.get("titre") or "").split())[:255],
            "topic_id": (request.POST.get("topic_id") or "").strip(),
            "author_id": (request.POST.get("author_id") or "").strip(),
            "dateline": " ".join((request.POST.get("dateline") or "").split())[:80],
            "introduction": (request.POST.get("introduction") or "").strip()[:1000],
            "langue": (request.POST.get("langue") or "fr").strip(),
            "groupe_traduction": slugify((request.POST.get("groupe_traduction") or "").strip())[:100],
            "etiquettes": (request.POST.get("etiquettes") or "").strip()[:250],
            "sources_brut": (request.POST.get("sources_brut") or "").strip()[:4000],
            "seo_title": " ".join((request.POST.get("seo_title") or "").split())[:255],
            "search_description": " ".join((request.POST.get("search_description") or "").split())[:300],
            "image_principale_id": (request.POST.get("image_principale_id") or "").strip(),
            "image_alt": " ".join((request.POST.get("image_alt") or "").split())[:200],
            "image_legende": " ".join((request.POST.get("image_legende") or "").split())[:255],
            "image_credit": " ".join((request.POST.get("image_credit") or "").split())[:160],
            "commentaires_fermes": bool(request.POST.get("commentaires_fermes")),
        }
        if valeurs["langue"] not in CODES_LANGUE_ARTICLE:
            valeurs["langue"] = "fr"

        blocs_bruts = _lire_blocs_post(request)
        blocs_init = blocs_bruts or [{"type": "paragraph", "text": ""}]

        cle_creation = f"k24-ed-crea:{request.user.pk}"
        topic = ArticleTopic.objects.filter(pk=valeurs["topic_id"]).first() if valeurs["topic_id"].isdigit() else None
        author_snippet = None
        if editeur and valeurs["author_id"].isdigit():
            author_snippet = AuthorSnippet.objects.filter(pk=valeurs["author_id"]).first()

        image_principale = None
        if request.FILES.get("nouvelle_image"):
            cle_media = f"k24-ed-media:{request.user.pk}"
            if cache.get(cle_media, 0) >= MEDIAS_PAR_HEURE:
                erreur = "Trop d'images envoyées en une heure. Réessaie plus tard."
            else:
                try:
                    image_principale = televerser_media(
                        request.FILES["nouvelle_image"],
                        request.user,
                        titre=valeurs["titre"] or "Illustration d'article",
                    )
                    _compter(cle_media)
                    valeurs["image_principale_id"] = str(image_principale.pk)
                except PhotoRefusee as exc:
                    erreur = str(exc)
        elif valeurs["image_principale_id"].isdigit():
            img_id = int(valeurs["image_principale_id"])
            image_principale = medias_accessibles(request.user).filter(pk=img_id).first()
            if image_principale is None and editeur:
                image_principale = get_image_model().objects.filter(pk=img_id).first()

        if not erreur:
            if article is None and cache.get(cle_creation, 0) >= CREATIONS_PAR_HEURE:
                erreur = "Trop d'articles créés en une heure. Réessaie plus tard."
            elif len(valeurs["titre"]) < 5:
                erreur = "Le titre doit contenir au moins 5 caractères."
            elif topic is None:
                erreur = "Choisis une rubrique valide."

        if not erreur:
            etait_en_ligne = bool(article and article.live)
            try:
                article, ed = enregistrer_article(
                    user=request.user,
                    article=article,
                    titre=valeurs["titre"],
                    topic=topic,
                    dateline=valeurs["dateline"],
                    introduction=valeurs["introduction"],
                    blocs_bruts=blocs_bruts,
                    sources_brut=valeurs["sources_brut"],
                    langue=valeurs["langue"],
                    groupe_traduction=valeurs["groupe_traduction"],
                    etiquettes=valeurs["etiquettes"],
                    seo_title=valeurs["seo_title"],
                    search_description=valeurs["search_description"],
                    image_principale=image_principale,
                    image_alt=valeurs["image_alt"],
                    image_legende=valeurs["image_legende"],
                    image_credit=valeurs["image_credit"],
                    commentaires_fermes=valeurs["commentaires_fermes"],
                    author_snippet=author_snippet,
                    publier=publier,
                )
            except (ValueError, RuntimeError) as exc:
                erreur = str(exc)
            else:
                if article_id is None:
                    _compter(cle_creation)
                if publier and not etait_en_ligne:
                    avertir_equipe(
                        f"Article publié via /edition/ : {article.title}",
                        "\n".join([
                            f"Titre : {article.title}",
                            f"Signature : {article.author}",
                            f"Rubrique : {article.topic}",
                            f"Adresse publique : {request.build_absolute_uri(article.url)}",
                        ]),
                    )
                if action == "apercu":
                    return redirect("edition:apercu_article", article_id=article.pk)
                if publier:
                    messages.success(request, f"Article publié directement : « {article.title} ».")
                else:
                    messages.success(request, f"Brouillon enregistré : « {article.title} ».")
                return redirect("edition:editer_article", article_id=article.pk)

    corps_simple = "\n\n".join(
        b.get("text") or b.get("quote") or ""
        for b in blocs_init
        if b.get("text") or b.get("quote")
    )

    return render(request, "edition/editer_article.html", {
        "article": article,
        "editorial": ed,
        "valeurs": valeurs,
        "blocs_init": blocs_init,
        "corps_simple": corps_simple,
        "rubriques": rubriques_list,
        "auteurs": auteurs_list,
        "langues": LANGUES_ARTICLE,
        "medias": medias_list,
        "medias_json": medias_json,
        "produits_prix_json": produits_prix_json,
        "est_editeur": editeur,
        "erreur": erreur,
    }, status=400 if erreur else 200)


@never_cache
@contributeur_requis
@require_GET
def apercu_article(request, article_id):
    article = _article_autorise(request, article_id)
    if article is None:
        return render(request, "edition/acces_refuse.html", {
            "profil": getattr(request.user, "profil_membre", None),
            "objet_interdit": True,
        }, status=403)
    brouillon = article.get_latest_revision_as_object()
    ctx = brouillon.get_context(request)
    ctx["page"] = brouillon
    ctx["self"] = brouillon
    ctx["mode_apercu_edition"] = True
    ctx["article_id_edition"] = article.pk
    return render(request, "edition/apercu_article.html", ctx)


@never_cache
@contributeur_requis
@require_POST
def depublier_article(request, article_id):
    article = _article_autorise(request, article_id)
    if article is None:
        return render(request, "edition/acces_refuse.html", {
            "profil": getattr(request.user, "profil_membre", None),
            "objet_interdit": True,
        }, status=403)
    if article.live:
        depublier_article_wagtail(article, request.user)
        journaliser(article, request.user, "depublication", f"Dépublié — {article.title}")
        messages.success(request, f"L'article « {article.title} » a été dépublié.")
    return redirect("edition:tableau_bord")


@never_cache
@contributeur_requis
@require_GET
def historique_article(request, article_id):
    article = _article_autorise(request, article_id)
    if article is None:
        return render(request, "edition/acces_refuse.html", {
            "profil": getattr(request.user, "profil_membre", None),
            "objet_interdit": True,
        }, status=403)
    entrees = list(
        HistoriqueEditorial.objects.filter(article=article)
        .select_related("acteur")
        .order_by("-horodate")[:100]
    )
    return render(request, "edition/historique.html", {
        "article": article,
        "entrees": entrees,
        "est_editeur": est_editeur(request.user),
    })


@never_cache
@contributeur_requis
@require_http_methods(["GET", "POST"])
def mediatheque(request):
    erreur = ""
    if request.method == "POST":
        cle = f"k24-ed-media:{request.user.pk}"
        fichier = request.FILES.get("image")
        titre = " ".join((request.POST.get("titre") or "").split())[:200]
        if cache.get(cle, 0) >= MEDIAS_PAR_HEURE:
            erreur = "Trop d'images envoyées en une heure. Réessaie plus tard."
        elif not fichier:
            erreur = "Choisis une image (JPEG, PNG, WebP ou HEIC, 10 Mo maximum)."
        else:
            try:
                img = televerser_media(fichier, request.user, titre=titre)
            except PhotoRefusee as exc:
                erreur = str(exc)
            else:
                _compter(cle)
                messages.success(request, f"Image ajoutée à ta médiathèque : « {img.title} ».")
                return redirect("edition:mediatheque")

    medias = list(medias_accessibles(request.user)[:60])
    return render(request, "edition/mediatheque.html", {
        "medias": medias,
        "erreur": erreur,
        "est_editeur": est_editeur(request.user),
    }, status=400 if erreur else 200)


@never_cache
@editeur_requis
@require_http_methods(["GET", "POST"])
def rubriques(request):
    erreur = ""
    if request.method == "POST":
        titre = " ".join((request.POST.get("title") or "").split())[:120]
        if len(titre) < 2:
            erreur = "Indique un nom de rubrique (2 caractères au moins)."
        elif ArticleTopic.objects.filter(title__iexact=titre).exists():
            erreur = "Cette rubrique existe déjà."
        else:
            ArticleTopic.objects.create(title=titre)
            messages.success(request, f"Rubrique « {titre} » ajoutée.")
            return redirect("edition:rubriques")

    liste = list(ArticleTopic.objects.order_by("title"))
    return render(request, "edition/rubriques.html", {
        "rubriques": liste,
        "erreur": erreur,
        "est_editeur": True,
    }, status=400 if erreur else 200)


@never_cache
@editeur_requis
@require_http_methods(["GET", "POST"])
def signalements(request):
    if request.method == "POST":
        sig = get_object_or_404(SignalementArticle.objects.select_related("article"), pk=request.POST.get("signalement_id"))
        decision = request.POST.get("decision")
        if decision == "retirer":
            if sig.article.live:
                depublier_article_wagtail(sig.article, request.user)
            sig.statut = "traite"
            sig.traite_par = request.user
            sig.traite_le = timezone.now()
            sig.save(update_fields=["statut", "traite_par", "traite_le"])
            journaliser(sig.article, request.user, "retrait_signalement", f"Retiré suite à signalement ({sig.get_motif_display()})")
            messages.success(request, f"Article « {sig.article.title} » dépublié suite au signalement.")
        elif decision == "ecarter":
            sig.statut = "rejete"
            sig.traite_par = request.user
            sig.traite_le = timezone.now()
            sig.save(update_fields=["statut", "traite_par", "traite_le"])
            journaliser(sig.article, request.user, "signalement_ecarte", f"Signalement écarté ({sig.get_motif_display()})")
            messages.success(request, "Signalement écarté.")
        return redirect("edition:signalements")

    ouverts = list(
        SignalementArticle.objects.filter(statut="ouvert")
        .select_related("article", "article__author")
        .order_by("-cree_le")[:50]
    )
    traites = list(
        SignalementArticle.objects.exclude(statut="ouvert")
        .select_related("article", "traite_par")
        .order_by("-traite_le")[:25]
    )
    return render(request, "edition/signalements.html", {
        "ouverts": ouverts,
        "traites": traites,
        "est_editeur": True,
    })


@never_cache
@editeur_requis
@require_http_methods(["GET", "POST"])
def commentaires(request):
    """Modération des commentaires d'articles dans /edition/ (hors /admin/)."""
    if request.method == "POST":
        comm = get_object_or_404(CommentaireArticle, pk=request.POST.get("commentaire_id"))
        decision = request.POST.get("decision")
        if decision == "masquer":
            comm.statut = "masque"
            comm.save(update_fields=["statut", "modifie_le"])
            messages.success(request, "Commentaire masqué.")
        elif decision == "retablir":
            comm.statut = "publie"
            comm.save(update_fields=["statut", "modifie_le"])
            messages.success(request, "Commentaire rétabli.")
        elif decision == "supprimer":
            comm.delete()
            messages.success(request, "Commentaire supprimé définitivement.")
        return redirect("edition:commentaires")

    a_examiner = list(
        CommentaireArticle.objects.filter(statut="en_attente")
        .select_related("article", "auteur")
        .order_by("-nb_signalements", "-cree_le")[:50]
    )
    signales = list(
        CommentaireArticle.objects.filter(statut="publie", nb_signalements__gt=0)
        .select_related("article", "auteur")
        .order_by("-nb_signalements", "-cree_le")[:30]
    )
    recents = list(
        CommentaireArticle.objects.select_related("article", "auteur")
        .order_by("-cree_le")[:40]
    )
    return render(request, "edition/commentaires.html", {
        "a_examiner": a_examiner,
        "signales": signales,
        "recents": recents,
        "est_editeur": True,
    })


@never_cache
@editeur_requis
@require_http_methods(["GET", "POST"])
def prix_moderation(request):
    """Modération des relevés citoyens et supervision HORUS (/edition/prix/ & /edition/horus/)."""
    if request.method == "POST":
        releve = get_object_or_404(ReleveCitoyen.objects.select_related("produit", "pays"), pk=request.POST.get("releve_id"))
        decision = request.POST.get("decision")
        ancien_statut = releve.statut
        if decision == "confirmer":
            releve.statut = "publie"
            releve.motif_controle = "Confirmé par un éditeur."
            releve.modere_par = request.user
            releve.modere_le = timezone.now()
            releve.score_confiance = min(100, max(releve.score_confiance, 70) + 15)
            releve.save(update_fields=["statut", "motif_controle", "modere_par", "modere_le", "score_confiance", "modifie_le"])
            prix_services.enregistrer_correction(
                releve, "statut", ancien_statut, "publie", "Confirmation éditoriale HORUS.", auteur=request.user
            )
            messages.success(request, f"Relevé confirmé : {releve.produit.nom} ({int(releve.prix)} {releve.devise}).")
        elif decision == "rejeter":
            releve.statut = "rejete"
            releve.motif_controle = "Rejeté par un éditeur."
            releve.modere_par = request.user
            releve.modere_le = timezone.now()
            releve.save(update_fields=["statut", "motif_controle", "modere_par", "modere_le", "modifie_le"])
            prix_services.enregistrer_correction(
                releve, "statut", ancien_statut, "rejete", "Rejet éditorial HORUS.", auteur=request.user
            )
            messages.success(request, "Relevé rejeté.")
        return redirect("edition:prix_moderation")

    a_examiner = list(
        ReleveCitoyen.objects.filter(statut__in=("a_confirmer", "aberrant"))
        .select_related("produit", "lieu", "pays", "auteur")
        .order_by("-cree_le")[:60]
    )
    recents = list(
        ReleveCitoyen.objects.filter(statut__in=("publie", "rejete"))
        .select_related("produit", "lieu", "pays")
        .order_by("-modifie_le")[:30]
    )
    pays_actifs = list(Pays.objects.filter(actif=True).exclude(iso3="WLD").order_by("vague", "nom"))
    produits = list(Produit.objects.exclude(niveau_defaut="international").order_by("ordre", "nom"))
    sources_officielles = list(SourceDonnee.objects.filter(nature="officielle").order_by("nom"))
    corrections = list(JournalCorrection.objects.select_related("auteur")[:15])
    alertes_a_examiner = list(
        AlerteMarche.objects.filter(statut="detectee").select_related("pays", "produit")[:30]
    )
    return render(request, "edition/prix_moderation.html", {
        "a_examiner": a_examiner,
        "recents": recents,
        "pays_actifs": pays_actifs,
        "produits": produits,
        "sources_officielles": sources_officielles,
        "regimes_prix": REGIMES_PRIX,
        "statuts_disponibilite": STATUTS_DISPONIBILITE,
        "corrections": corrections,
        "alertes_a_examiner": alertes_a_examiner,
        "date_defaut": timezone.localdate().isoformat(),
        "est_editeur": True,
    })


@never_cache
@editeur_requis
@require_POST
def prix_alerte_moderer(request):
    """Publie ou écarte une alerte de marché détectée automatiquement par HORUS."""
    alerte = get_object_or_404(AlerteMarche, pk=request.POST.get("alerte_id"))
    decision = request.POST.get("decision")
    ancien = alerte.statut
    if decision == "publier":
        alerte.statut = "publiee"
        alerte.save(update_fields=["statut", "modifie_le"])
        prix_services.enregistrer_correction(
            alerte, "statut", ancien, "publiee", "Validation éditoriale alerte HORUS.", auteur=request.user
        )
        messages.success(request, f"Alerte publiée : {alerte.titre}")
    elif decision == "ecarter":
        alerte.statut = "ecartee"
        alerte.save(update_fields=["statut", "modifie_le"])
        prix_services.enregistrer_correction(
            alerte, "statut", ancien, "ecartee", "Alerte écartée après vérification.", auteur=request.user
        )
        messages.success(request, "Alerte écartée.")
    return redirect("edition:prix_moderation")


@never_cache
@editeur_requis
@require_POST
def prix_officiel_saisir(request):
    """Saisie éditoriale d'un prix officiel (ex. arrêté carburant SONAP/CNH/ONAP/DGH/NPRA) avec audit."""
    from datetime import date as date_cls
    from decimal import Decimal, InvalidOperation

    pays_code = (request.POST.get("pays_iso3") or "").strip().upper()
    produit_id = (request.POST.get("produit_id") or "").strip()
    source_code = (request.POST.get("source_code") or "").strip()
    prix_brut = (request.POST.get("prix") or "").strip().replace(" ", "").replace(",", ".")
    date_brut = (request.POST.get("date_obs") or "").strip()
    regime = (request.POST.get("regime_prix") or "plafonne").strip()
    dispo = (request.POST.get("statut_disponibilite") or "disponible").strip()
    reference = " ".join((request.POST.get("reference") or "").split())[:200]

    pays = Pays.objects.filter(iso3=pays_code, actif=True).exclude(iso3="WLD").first()
    produit = Produit.objects.filter(pk=produit_id).first() if produit_id.isdigit() else None
    source = SourceDonnee.objects.filter(code=source_code, nature="officielle").first()
    try:
        prix_dec = Decimal(prix_brut)
    except InvalidOperation:
        prix_dec = None
    try:
        date_mois = date_cls.fromisoformat(date_brut).replace(day=1)
    except ValueError:
        date_mois = None

    if not pays or not produit or not source or prix_dec is None or prix_dec <= 0 or not date_mois:
        messages.error(request, "Saisie officielle incomplète ou invalide.")
        return redirect("edition:prix_moderation")

    if regime not in {c for c, _ in REGIMES_PRIX}:
        regime = "plafonne"
    if dispo not in {c for c, _ in STATUTS_DISPONIBILITE}:
        dispo = "disponible"

    lieu, _ = Lieu.objects.get_or_create(
        pays=pays,
        nom=f"Référence nationale ({pays.nom})",
        defaults={"region": pays.nom, "type_marche": "national"},
    )
    obs, cree = Observation.objects.get_or_create(
        produit=produit,
        lieu=lieu,
        date=date_mois,
        niveau_prix="detail",
        defaults={
            "pays": pays,
            "source_donnee": source,
            "source": source.attribution or source.nom,
            "prix": prix_dec.quantize(Decimal("0.01")),
            "devise": pays.devise_defaut,
            "devise_brute": pays.devise_defaut,
            "prix_brut": prix_dec,
            "unite_brute": produit.unite,
            "regime_prix": regime,
            "statut_disponibilite": dispo,
            "niveau_confiance": source.fiabilite_defaut,
            "date_collecte": timezone.localdate(),
        },
    )
    ancien = "" if cree else str(obs.prix)
    if not cree:
        obs.prix = prix_dec.quantize(Decimal("0.01"))
        obs.source_donnee = source
        obs.source = source.attribution or source.nom
        obs.regime_prix = regime
        obs.statut_disponibilite = dispo
        obs.date_collecte = timezone.localdate()
        obs.save()

    motif = f"Arrêté officiel {source.code}" + (f" — {reference}" if reference else "")
    prix_services.enregistrer_correction(obs, "prix", ancien, obs.prix, motif, auteur=request.user)
    messages.success(
        request,
        f"Prix officiel enregistré : {produit.nom} ({pays.nom}) = {obs.prix} {pays.devise_defaut} ({date_mois:%m/%Y}).",
    )
    return redirect("edition:prix_moderation")


@never_cache
@editeur_requis
@require_POST
def generer_panier(request):
    """Génère un brouillon « Panier de la ménagère » (live=False, à relire avant publication)."""
    try:
        donnees = prix_services.construire_brouillon_panier()
    except ValueError as exc:
        messages.error(request, str(exc))
        return redirect("edition:prix_moderation")

    rubrique = (
        ArticleTopic.objects.filter(slug__icontains="econom").first()
        or ArticleTopic.objects.filter(title__icontains="économ").first()
        or ArticleTopic.objects.order_by("title").first()
    )
    if rubrique is None:
        rubrique = ArticleTopic.objects.create(title="Économie")

    try:
        article, _ = enregistrer_article(
            user=request.user,
            titre=donnees["titre"],
            topic=rubrique,
            dateline=donnees["dateline"],
            introduction=donnees["introduction"],
            blocs_bruts=donnees["blocs"],
            sources_brut=donnees["sources_brut"],
            langue="fr",
            etiquettes=donnees["etiquettes"],
            publier=False,
        )
    except (ValueError, RuntimeError) as exc:
        messages.error(request, str(exc))
        return redirect("edition:prix_moderation")

    messages.success(
        request,
        "Brouillon « Panier de la ménagère » créé à partir des derniers chiffres. Relis-le avant toute publication.",
    )
    return redirect("edition:editer_article", article_id=article.pk)


@require_POST
def signaler_article(request, article_id):
    """Signalement a posteriori d'un article publié (1/IP/24h par article, file /edition/signalements/)."""
    article = get_object_or_404(ArticlePage.objects.live().public(), pk=article_id)
    if request.POST.get("site_web"):  # piège à robots
        return HttpResponseRedirect(article.url)

    motif = (request.POST.get("motif") or "autre").strip()
    if motif not in CODES_MOTIF_SIGNALEMENT:
        motif = "autre"
    details = (request.POST.get("details") or "").strip()[:600]
    h = _ip_hash(request)
    cle = f"k24-ed-sig:{article.pk}:{h}"
    if cache.add(cle, 1, 86400):
        SignalementArticle.objects.create(
            article=article,
            motif=motif,
            details=details,
            ip_hash=h,
        )
        ArticleEditorial.objects.filter(article=article).update(nb_signalements=F("nb_signalements") + 1)
        avertir_equipe(
            f"Article signalé : {article.title}",
            "\n".join([
                f"Article : {article.title}",
                f"Motif : {dict(MOTIFS_SIGNALEMENT).get(motif, motif)}",
                f"Examiner dans /edition/ : {request.build_absolute_uri(reverse('edition:signalements'))}",
            ]),
        )
    messages.success(request, "Merci — ton signalement a été transmis aux éditeurs pour examen.")
    return HttpResponseRedirect(article.url)
