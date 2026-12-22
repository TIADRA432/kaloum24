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
    path("api/suggest/", views.suggest, name="suggest"),
]
