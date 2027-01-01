from django.contrib import admin

from .models import AvisMarche, SourceMarche


@admin.register(SourceMarche)
class SourceMarcheAdmin(admin.ModelAdmin):
    list_display = ("nom", "code", "type_source", "pays", "actif", "derniere_collecte")
    list_filter = ("type_source", "pays", "actif")
    search_fields = ("nom", "code", "url_site")


@admin.register(AvisMarche)
class AvisMarcheAdmin(admin.ModelAdmin):
    list_display = ("titre", "source", "type_avis", "categorie_marche", "date_publication", "date_cloture", "visible")
    list_filter = ("source", "type_avis", "categorie_marche", "visible", "pays")
    search_fields = ("titre", "reference", "autorite_contractante", "identifiant_externe")
    date_hierarchy = "date_publication"
