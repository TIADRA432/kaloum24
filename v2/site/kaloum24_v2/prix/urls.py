from django.urls import path

from . import views

urlpatterns = [
    path("", views.accueil, name="prix"),
    path("signaler/", views.signaler, name="prix_signaler"),
    path("export.csv", views.export_csv, name="prix_export_csv"),
    path("export.json", views.export_json, name="prix_export_json"),
    path("<int:pk>/", views.produit, name="prix_produit"),
]
