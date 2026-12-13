"""Admin « Vitrine des métiers » : vocabulaire (métiers, caractéristiques), vitrines, réalisations, photos."""
from django.urls import path, reverse
from django.utils.html import format_html
from wagtail import hooks
from wagtail.admin.ui.tables import Column
from wagtail.snippets.models import register_snippet
from wagtail.snippets.views.snippets import SnippetViewSet, SnippetViewSetGroup

from . import admin_views
from .formats import GRILLE
from .models import Caracteristique, Domaine, Metier, Realisation, Vitrine


def _apercu(realisation):
    photo = realisation.photos.first()
    if photo is None:
        return format_html('<a href="{}">ajouter des photos</a>',
                           reverse("vitrine_photos", args=[realisation.pk]))
    try:
        r = photo.image.get_rendition(GRILLE)
    except Exception:
        return "—"
    return format_html('<img src="{}" width="72" alt="" style="border-radius:3px">', r.url)


class DomaineViewSet(SnippetViewSet):
    model = Domaine
    icon = "folder-open-inverse"
    menu_label = "Domaines"
    list_display = ["nom", "ordre"]


class MetierViewSet(SnippetViewSet):
    model = Metier
    icon = "tag"
    menu_label = "Métiers"
    list_display = ["nom", "domaine", "slug", "actif", "ordre"]
    list_filter = ["domaine", "actif"]


class CaracteristiqueViewSet(SnippetViewSet):
    model = Caracteristique
    icon = "list-ul"
    menu_label = "Caractéristiques"
    list_display = ["libelle", "metier",
                    Column("valeurs", label="Valeurs", accessor=lambda c: ", ".join(v.libelle for v in c.valeurs.all()))]
    list_filter = ["metier"]


class VitrineViewSet(SnippetViewSet):
    model = Vitrine
    icon = "user"
    menu_label = "Vitrines"
    list_display = ["nom", "quartier",
                    Column("metiers_liste", label="Métiers", accessor=lambda v: ", ".join(m.nom for m in v.metiers.all())),
                    "verifiee", "publiee", "modifie_le"]
    list_filter = ["publiee", "verifiee", "metiers"]
    search_fields = ["nom", "quartier", "presentation"]
    search_backend_name = None


class RealisationViewSet(SnippetViewSet):
    model = Realisation
    icon = "image"
    menu_label = "Réalisations"
    list_display = ["titre", Column("photo", label="Photo", accessor=_apercu), "vitrine", "metier",
                    Column("nb", label="Photos", accessor=lambda r: r.photos.count()), "publiee", "modifie_le"]
    list_filter = ["publiee", "metier", "vitrine"]
    search_fields = ["titre", "description"]
    search_backend_name = None

    def get_queryset(self, request):
        return Realisation.objects.select_related("vitrine", "metier")


class VitrineGroupe(SnippetViewSetGroup):
    items = (VitrineViewSet, RealisationViewSet, MetierViewSet, CaracteristiqueViewSet, DomaineViewSet)
    menu_icon = "user"
    menu_label = "Vitrine des métiers"
    menu_name = "vitrine-des-metiers"
    menu_order = 257


register_snippet(VitrineGroupe)


@hooks.register("register_admin_urls")
def urls_vitrine():
    return [path("vitrine/realisation/<int:pk>/photos/", admin_views.photos, name="vitrine_photos")]
