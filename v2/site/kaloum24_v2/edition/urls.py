from django.urls import path

from . import views, views_marches, views_observatoire, views_terrain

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
    path("observatoire/", views_observatoire.cockpit_observatoire, name="observatoire"),
    path("observatoire/sonder/", views_observatoire.lancer_sondes, name="observatoire_sonder"),
    path("observatoire/maintenance/", views_observatoire.basculer_maintenance, name="observatoire_maintenance"),
    path("observatoire/incident/", views_observatoire.gerer_incident, name="observatoire_incident"),
    path("observatoire/changement/", views_observatoire.gerer_changement, name="observatoire_changement"),
    path("observatoire/version/", views_observatoire.basculer_visibilite_version, name="observatoire_version"),
    path("observatoire/metriques/", views_observatoire.gerer_metriques, name="observatoire_metriques"),
    path("observatoire/media/", views_observatoire.gerer_media, name="observatoire_media"),
    path("observatoire/confluence/<int:changement_id>/", views_observatoire.exporter_confluence, name="observatoire_confluence"),
    path("marches/", views_marches.cockpit_marches, name="marches"),
    path("marches/ajouter/", views_marches.ajouter_avis, name="marches_ajouter"),
    path("marches/<int:avis_id>/visibilite/", views_marches.basculer_visibilite, name="marches_visibilite"),
    path("marches/collecter/", views_marches.lancer_collecte, name="marches_collecter"),
    path("terrain/", views_terrain.cockpit_terrain, name="terrain"),
    path("terrain/<int:signalement_id>/moderer/", views_terrain.moderer_signalement, name="terrain_moderer"),
    path("signaler/<int:article_id>/", views.signaler_article, name="signaler_article"),
]
