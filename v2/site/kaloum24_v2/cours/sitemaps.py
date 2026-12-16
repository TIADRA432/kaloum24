from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from .models import Lecon


class CoursSitemap(Sitemap):
    """Accueil du cours et leçons publiées. Vide tant que rien n'est publié."""

    changefreq = "monthly"
    priority = 0.6

    def items(self):
        lecons = list(Lecon.objects.publiees().only("slug"))
        return ["index", *lecons] if lecons else []

    def location(self, item):
        return reverse("cours:index") if item == "index" else item.get_absolute_url()
