from django.urls import path

from . import vues

app_name = "cours"

urlpatterns = [
    path("", vues.index, name="index"),
    path("entrainer/", vues.entrainer, name="entrainer"),
    path("memento/", vues.memento, name="memento"),
    path("reviser/", vues.reviser, name="reviser"),
    path("studio/", vues.studio, name="studio"),
    path("studio/lecon/<slug:slug>/", vues.studio_relire, name="studio_relire"),
    path("studio/lecon/<slug:slug>/valider/", vues.studio_valider_lecon, name="studio_valider_lecon"),
    path("studio/<int:pk>/avis/", vues.studio_avis, name="studio_avis"),
    path("studio/<int:pk>/son/", vues.studio_enregistrer, name="studio_enregistrer"),
    path("lecon/<slug:slug>/", vues.lecon, name="lecon"),
]
