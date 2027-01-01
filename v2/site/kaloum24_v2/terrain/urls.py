from django.urls import path

from . import views

app_name = "terrain"

urlpatterns = [
    path("", views.carte, name="carte"),
    path("signaler/", views.signaler, name="signaler"),
    path("<int:pk>/action/", views.action, name="action"),
    path("export.geojson", views.export_geojson, name="geojson"),
]
