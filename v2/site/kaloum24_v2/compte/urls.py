from django.urls import path

from . import views

app_name = "compte"

urlpatterns = [
    path("", views.tableau, name="tableau"),
    path("inscription/", views.inscription, name="inscription"),
    path("verifier/<str:jeton>/", views.verifier, name="verifier"),
    path("renvoyer-verification/", views.renvoyer_verification, name="renvoyer_verification"),
    path("connexion/", views.connexion, name="connexion"),
    path("deconnexion/", views.deconnexion, name="deconnexion"),
    path("mot-de-passe/", views.mdp_oublie, name="mdp_oublie"),
    path("mot-de-passe/reinit/<str:jeton>/", views.mdp_reinit, name="mdp_reinit"),
    path("supprimer/", views.supprimer, name="supprimer"),
    path("suivi/", views.suivi, name="suivi"),
    path("suivi/<str:code>/", views.suivi, name="suivi_code"),
    path("membres/<slug:slug>/", views.profil_public, name="profil_public"),
]
