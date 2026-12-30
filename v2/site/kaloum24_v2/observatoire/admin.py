from django.contrib import admin

from .models import ElementRoadmap, EntreeChangement, VersionPlateforme


@admin.register(VersionPlateforme)
class VersionPlateformeAdmin(admin.ModelAdmin):
    list_display = ("numero", "titre", "date_publication", "statut_deploiement", "visibilite", "commit_sha")
    list_filter = ("statut_deploiement", "visibilite", "date_publication")
    search_fields = ("numero", "titre", "commit_sha", "resume_public")


@admin.register(EntreeChangement)
class EntreeChangementAdmin(admin.ModelAdmin):
    list_display = ("code", "description_courte", "categorie", "version", "statut", "visibilite", "date_changement")
    list_filter = ("categorie", "statut", "visibilite", "version")
    search_fields = ("code", "description_courte", "responsable", "ticket_ref")


@admin.register(ElementRoadmap)
class ElementRoadmapAdmin(admin.ModelAdmin):
    list_display = ("titre", "statut", "priorite", "categorie", "version_cible", "visibilite", "ordre")
    list_filter = ("statut", "priorite", "categorie", "visibilite")
    search_fields = ("titre", "slug", "description")
    prepopulated_fields = {"slug": ("titre",)}
