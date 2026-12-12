"""Administration de la galerie : liste filtrable + fiche (avec carte), et import de photos."""
from django.urls import path, reverse
from wagtail import hooks
from wagtail.admin.menu import MenuItem
from wagtail.admin.ui.tables import Column
from wagtail.snippets.models import register_snippet
from wagtail.snippets.views.snippets import SnippetViewSet

from . import admin_views
from .models import PhotoGeo


class PhotoGeoViewSet(SnippetViewSet):
    model = PhotoGeo
    icon = "image"
    menu_label = "Galerie photos"
    menu_order = 258
    add_to_admin_menu = True
    list_per_page = 40
    list_display = [
        "__str__",  # première colonne = lien vers la fiche
        Column("apercu", label="Photo", accessor=lambda o: o.apercu_admin()),
        "statut",
        "nom_lieu",
        Column("situee", label="Sur la carte", accessor=lambda o: "oui" if o.a_position else "à localiser"),
        "origine",
        "cree_le",
    ]
    list_filter = ["statut", "origine", "source_position", "licence"]
    search_fields = ["titre", "nom_lieu", "description", "credit"]
    search_backend_name = None  # recherche simple en base (modèle non indexé)
    ordering = ["-cree_le"]

    def get_queryset(self, request):
        return PhotoGeo.objects.select_related("image")


register_snippet(PhotoGeoViewSet)


@hooks.register("register_admin_urls")
def urls_galerie():
    return [path("galerie/importer/", admin_views.importer, name="galerie_importer")]


class ImportMenuItem(MenuItem):
    def is_shown(self, request):
        return request.user.has_perm("galerie.add_photogeo")


@hooks.register("register_admin_menu_item")
def menu_import():
    return ImportMenuItem("Importer des photos (galerie)", reverse("galerie_importer"), icon_name="upload", order=259)
