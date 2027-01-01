from django.urls import path

from . import views

urlpatterns = [
    path("", views.accueil, name="prix"),
    path("comparer/", views.comparateur, name="prix_comparateur"),
    path("carte/", views.carte_regionale, name="prix_carte"),
    path("mines/", views.mines, name="prix_mines"),
    path("peoa/", views.peoa_observatoire, name="prix_peoa"),
    path("analyses/", views.analyses_alertes, name="prix_analyses"),
    path("methodologie/", views.methodologie, name="prix_methodologie"),
    path("signaler/", views.signaler, name="prix_signaler"),
    path("export.csv", views.export_csv, name="prix_export_csv"),
    path("export.json", views.export_json, name="prix_export_json"),
    path("<int:pk>/", views.produit, name="prix_produit"),
]
