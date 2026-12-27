from django.urls import path

from . import views

app_name = "audience"

urlpatterns = [
    path("mesure/", views.mesure, name="mesure"),
    path("quitter/<str:jeton>/", views.desinscrire, name="desinscrire"),
]
