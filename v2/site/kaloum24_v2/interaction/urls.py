from django.urls import path

from . import views

app_name = "interaction"

urlpatterns = [
    path("reactions/<int:page_id>/", views.reactions_etat, name="reactions_etat"),
    path("reactions/<int:page_id>/voter/", views.reagir, name="reagir"),
    path("sondage/<int:sondage_id>/voter/", views.voter_sondage, name="voter_sondage"),
    path("commentaires/<int:article_id>/publier/", views.publier_commentaire, name="publier_commentaire"),
    path("commentaires/<int:commentaire_id>/modifier/", views.modifier_commentaire, name="modifier_commentaire"),
    path("commentaires/<int:commentaire_id>/supprimer/", views.supprimer_commentaire, name="supprimer_commentaire"),
    path("commentaires/<int:commentaire_id>/signaler/", views.signaler_commentaire, name="signaler_commentaire"),
]
