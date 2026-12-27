from django import template

from ..models import TYPES_REACTION, ReactionArticle

register = template.Library()


@register.inclusion_tag("interaction/reactions.html")
def reactions_article(page):
    counts = ReactionArticle.compteurs(page.pk)
    boutons = [
        {"code": code, "libelle": libelle, "total": counts.get(code, 0)}
        for code, libelle in TYPES_REACTION
    ]
    return {"page": page, "boutons": boutons}
