from django.contrib import admin

from .models import (
    ComposantService,
    ElementRoadmap,
    EntreeChangement,
    IncidentService,
    MediaEvolution,
    SnapshotMetrique,
    SondeService,
    VersionPlateforme,
)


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


@admin.register(ComposantService)
class ComposantServiceAdmin(admin.ModelAdmin):
    list_display = ("nom", "slug", "groupe", "statut_courant", "est_surveille", "derniere_latence_ms", "derniere_sonde_le", "visibilite_publique")
    list_filter = ("statut_courant", "est_surveille", "visibilite_publique", "groupe")
    search_fields = ("nom", "slug", "description")


@admin.register(SondeService)
class SondeServiceAdmin(admin.ModelAdmin):
    list_display = ("composant", "statut", "latence_ms", "code_http", "verifie_le", "message_court")
    list_filter = ("statut", "composant")
    search_fields = ("composant__nom", "message_court")


@admin.register(IncidentService)
class IncidentServiceAdmin(admin.ModelAdmin):
    list_display = ("titre", "composant", "gravite", "statut", "visibilite", "debut_le", "resolu_le")
    list_filter = ("gravite", "statut", "visibilite", "composant")
    search_fields = ("titre", "resume_public", "postmortem_prive")


@admin.register(SnapshotMetrique)
class SnapshotMetriqueAdmin(admin.ModelAdmin):
    list_display = ("jour", "famille", "cle", "valeur", "unite", "source", "fiabilite", "visibilite")
    list_filter = ("famille", "source", "fiabilite", "visibilite")
    search_fields = ("cle", "libelle")


@admin.register(MediaEvolution)
class MediaEvolutionAdmin(admin.ModelAdmin):
    list_display = ("titre", "type_media", "version", "changement", "visibilite", "ordre")
    list_filter = ("type_media", "visibilite", "version")
    search_fields = ("titre", "legende")
