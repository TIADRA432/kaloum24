from django.urls import path

from . import views

app_name = "edition"

urlpatterns = [
    path("", views.tableau_bord, name="tableau_bord"),
    path("articles/nouveau/", views.editer_article, name="nouvel_article"),
    path("articles/<int:article_id>/", views.editer_article, name="editer_article"),
    path("articles/<int:article_id>/apercu/", views.apercu_article, name="apercu_article"),
    path("articles/<int:article_id>/depublier/", views.depublier_article, name="depublier_article"),
    path("articles/<int:article_id>/historique/", views.historique_article, name="historique_article"),
    path("medias/", views.mediatheque, name="mediatheque"),
    path("rubriques/", views.rubriques, name="rubriques"),
    path("signalements/", views.signalements, name="signalements"),
    path("commentaires/", views.commentaires, name="commentaires"),
    path("horus/", views.prix_moderation, name="horus_moderation"),
    path("prix/", views.prix_moderation, name="prix_moderation"),
    path("prix/officiel/", views.prix_officiel_saisir, name="prix_officiel_saisir"),
    path("prix/alerte/", views.prix_alerte_moderer, name="prix_alerte_moderer"),
    path("prix/panier/", views.generer_panier, name="generer_panier"),
    path("signaler/<int:article_id>/", views.signaler_article, name="signaler_article"),
]
