from django.urls import path

from . import views

app_name = "marches"

urlpatterns = [
    path("", views.liste_marches, name="liste"),
    path("export.csv", views.export_csv, name="export_csv"),
    path("export.json", views.export_json, name="export_json"),
    path("<int:pk>/", views.detail_marche, name="detail"),
]
