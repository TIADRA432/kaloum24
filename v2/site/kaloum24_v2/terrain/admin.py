from django.contrib import admin

from .models import SignalementTerrain, VoteSignalementTerrain


@admin.register(SignalementTerrain)
class SignalementTerrainAdmin(admin.ModelAdmin):
    list_display = (
        "pk",
        "categorie",
        "sous_etat",
        "zone",
        "repere",
        "statut",
        "nb_confirmations",
        "nb_abus",
        "cree_le",
        "expire_le",
    )
    list_filter = ("statut", "categorie", "zone")
    search_fields = ("repere", "details", "code_suivi")
    readonly_fields = (
        "cree_le",
        "modifie_le",
        "code_suivi",
        "ip_hash",
        "auteur",
        "nb_confirmations",
        "nb_resolutions",
        "nb_abus",
    )


@admin.register(VoteSignalementTerrain)
class VoteSignalementTerrainAdmin(admin.ModelAdmin):
    list_display = ("pk", "signalement", "type_vote", "cree_le")
    list_filter = ("type_vote",)
    readonly_fields = ("signalement", "type_vote", "ip_hash", "cree_le")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
