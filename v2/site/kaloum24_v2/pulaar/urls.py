from django.urls import path

from . import views

app_name = "pulaar"

urlpatterns = [
    path("", views.accueil, name="accueil"),
    path("terme/<slug:slug>/", views.terme, name="terme"),
    path("racines/", views.racines, name="racines"),
    path("racine/<int:pk>-<slug:slug>/", views.racine, name="racine"),
    path("domaine/<slug:slug>/", views.domaine, name="domaine"),
    path("proposer/", views.proposer, name="proposer"),
    path("hors-ligne/", views.hors_ligne, name="hors_ligne"),
    path("api/hors-ligne/version/", views.hors_ligne_version, name="hors_ligne_version"),
    path("api/hors-ligne/dictionnaire/", views.hors_ligne_donnees, name="hors_ligne_donnees"),
    path("api/suggest/", views.suggest, name="suggest"),
]
