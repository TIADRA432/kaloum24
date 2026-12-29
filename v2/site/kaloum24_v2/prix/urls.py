from django.urls import path

from . import views

urlpatterns = [
    path("", views.accueil, name="prix"),
    path("signaler/", views.signaler, name="prix_signaler"),
    path("<int:pk>/", views.produit, name="prix_produit"),
]
