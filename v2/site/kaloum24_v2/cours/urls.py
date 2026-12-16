from django.urls import path

from . import vues

app_name = "cours"

urlpatterns = [
    path("", vues.index, name="index"),
    path("reviser/", vues.reviser, name="reviser"),
    path("studio/", vues.studio, name="studio"),
    path("studio/<int:pk>/avis/", vues.studio_avis, name="studio_avis"),
    path("studio/<int:pk>/son/", vues.studio_enregistrer, name="studio_enregistrer"),
    path("lecon/<slug:slug>/", vues.lecon, name="lecon"),
]
