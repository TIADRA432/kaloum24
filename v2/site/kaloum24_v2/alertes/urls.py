from django.urls import path

from . import views

app_name = "alertes"
urlpatterns = [
    path("", views.preferences, name="preferences"),
    path("abonner/", views.abonner, name="abonner"),
    path("desabonner/", views.desabonner, name="desabonner"),
]
