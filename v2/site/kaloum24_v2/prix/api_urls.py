from django.urls import path

from . import api

urlpatterns = [
    path("", api.api_index, name="horus_api_index"),
    path("pays/", api.api_pays, name="horus_api_pays"),
    path("sources/", api.api_sources, name="horus_api_sources"),
    path("prix/", api.api_prix, name="horus_api_prix"),
    path("comparer/", api.api_comparer, name="horus_api_comparer"),
    path("peoa/", api.api_peoa, name="horus_api_peoa"),
    path("alertes/", api.api_alertes, name="horus_api_alertes"),
    path("mines/", api.api_mines, name="horus_api_mines"),
]
