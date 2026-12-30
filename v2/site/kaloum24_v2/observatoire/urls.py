from django.urls import path

from . import views

app_name = "observatoire"

urlpatterns = [
    path("", views.accueil, name="accueil"),
    path("versions/", views.liste_versions, name="versions"),
    path("versions/<str:numero>/", views.detail_version, name="version_detail"),
    path("journal/", views.journal_modifications, name="journal"),
    path("roadmap/", views.roadmap, name="roadmap"),
    path("statut/", views.etat_services, name="statut"),
    path("performances/", views.performances, name="performances"),
    path("galerie/", views.galerie_evolutions, name="galerie"),
]
