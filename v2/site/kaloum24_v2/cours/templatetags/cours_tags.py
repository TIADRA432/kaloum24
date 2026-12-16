from django import template

from ..models import Lecon, peut_editer

register = template.Library()


@register.simple_tag(takes_context=True)
def cours_visible(context):
    """Le lien « Cours » n'apparaît que s'il mène quelque part : leçon publiée, ou équipe connectée."""
    request = context.get("request")
    return peut_editer(getattr(request, "user", None)) or Lecon.objects.publiees().exists()
