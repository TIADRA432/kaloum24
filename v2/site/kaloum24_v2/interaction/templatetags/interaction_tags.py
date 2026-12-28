from datetime import timedelta

from django import template
from django.utils import timezone

from kaloum24_v2.edition.models import ArticleEditorial

from ..models import TYPES_REACTION, CommentaireArticle, ReactionArticle, Sondage
from ..views import FENETRE_EDITION_MINUTES

register = template.Library()


@register.inclusion_tag("interaction/reactions.html")
def reactions_article(page):
    counts = ReactionArticle.compteurs(page.pk)
    boutons = [
        {"code": code, "libelle": libelle, "total": counts.get(code, 0)}
        for code, libelle in TYPES_REACTION
    ]
    return {"page": page, "boutons": boutons}


@register.inclusion_tag("interaction/sondage.html")
def sondage_semaine():
    sondage = Sondage.objects.filter(actif=True).prefetch_related("options").first()
    if not sondage:
        return {"sondage": None, "resultats": None}
    return {"sondage": sondage, "resultats": sondage.resultats()}


@register.inclusion_tag("interaction/commentaires.html", takes_context=True)
def commentaires_article(context, page):
    request = context.get("request")
    user = getattr(request, "user", None)
    ed = ArticleEditorial.objects.filter(article_id=page.pk).only("commentaires_fermes").first()
    fermes = bool(ed and ed.commentaires_fermes)
    limite_edit = timezone.now() - timedelta(minutes=FENETRE_EDITION_MINUTES)

    tous = list(
        CommentaireArticle.objects.filter(article_id=page.pk, statut="publie")
        .select_related("auteur", "auteur__profil_membre")
        .order_by("cree_le")[:200]
    )
    racines = []
    par_parent = {}
    for c in tous:
        c.peut_modifier = bool(user and user.is_authenticated and c.auteur_id == user.pk and c.cree_le >= limite_edit)
        c.peut_supprimer = bool(user and user.is_authenticated and c.auteur_id == user.pk)
        if c.parent_id:
            par_parent.setdefault(c.parent_id, []).append(c)
        else:
            racines.append(c)
    for r in racines:
        r.liste_reponses = par_parent.get(r.pk, [])

    profil_user = getattr(user, "profil_membre", None) if (user and user.is_authenticated) else None
    peut_identite = bool(profil_user and profil_user.profil_public and profil_user.email_verifie)

    return {
        "page": page,
        "request": request,
        "user": user,
        "profil_user": profil_user,
        "peut_identite": peut_identite,
        "fermes": fermes,
        "racines": racines,
        "nb_commentaires": len(tous),
    }
