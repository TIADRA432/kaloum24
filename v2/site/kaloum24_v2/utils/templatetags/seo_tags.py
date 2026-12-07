"""Balises SEO partagées : données structurées JSON-LD."""
import json

from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

register = template.Library()

# Mêmes échappements que django.utils.html.json_script : rien dans les données
# ne peut fermer la balise <script>.
_ECHAPPEMENTS = {ord(">"): "\\u003E", ord("<"): "\\u003C", ord("&"): "\\u0026"}


@register.simple_tag
def jsonld(donnees):
    """<script type="application/ld+json"> à partir d'un dict (ou d'une liste de dicts)."""
    if not donnees:
        return ""
    texte = json.dumps(donnees, ensure_ascii=False, separators=(",", ":")).translate(_ECHAPPEMENTS)
    return format_html('<script type="application/ld+json">{}</script>', mark_safe(texte))
