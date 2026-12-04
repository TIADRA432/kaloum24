from django import template

from .. import i18n

register = template.Library()


@register.simple_tag(takes_context=True)
def t(context, cle):
    return i18n.traduire(cle, context.get("langue_ui", "fr"))


@register.simple_tag
def couverture():
    return i18n.couverture()


# Teinte d'une pastille de classe nominale : famille « singulier » (s1…s11) ou « pluriel » (p1…p3).
# La couleur n'est jamais seule à porter l'information : le marqueur est toujours écrit.
TEINTES_CLASSES = {
    "ngal": "s1", "ngol": "s2", "ngel": "s3", "ngoo": "s4", "nduu": "s5", "ndii": "s6",
    "nguu": "s7", "oo": "s8", "ndee": "s9", "ngee": "s10",
    "ɗee": "p1", "ɗii": "p2", "ɓee": "p3", "kon": "p3",
}


@register.inclusion_tag("pulaar/_classe.html")
def pastille_classe(classe, lien=False):
    marqueur = getattr(classe, "marker", classe) or ""
    return {"marqueur": marqueur, "teinte": TEINTES_CLASSES.get(marqueur, "n"), "lien": lien}
