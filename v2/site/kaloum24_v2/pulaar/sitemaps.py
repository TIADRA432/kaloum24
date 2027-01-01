from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from .models import PulaarEntry


class PulaarSitemap(Sitemap):
    """Accueil du dictionnaire + une URL par fiche publique AYANT une définition en pulaar
    (une fiche sans définition est « noindex » : on ne la soumet pas)."""

    changefreq = "monthly"
    priority = 0.5

    def items(self):
        fiches = (PulaarEntry.objects.publiques().sans_renvois().filter(senses__isnull=False)
                  .distinct().only("slug", "updated_at", "created_at").order_by("lemma"))
        return ["accueil", *fiches]

    def location(self, item):
        if item == "accueil":
            return reverse("pulaar:accueil")
        return reverse("pulaar:terme", args=[item.slug])

    def lastmod(self, item):
        if item == "accueil":
            return None
        return item.updated_at or item.created_at


class PagesFixesSitemap(Sitemap):
    """Pages hors CMS utiles aux lecteurs (services)."""

    changefreq = "daily"
    priority = 0.6

    def items(self):
        return ["revue_de_presse", "prix", "prix_mines", "marches:liste", "terrain:carte", "meteo", "horaires_priere", "convertisseur"]

    def location(self, nom):
        return reverse(nom)
