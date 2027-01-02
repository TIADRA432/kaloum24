from django.urls import path

from . import api

urlpatterns = [
    path("", api.api_index, name="pulaar_api_index"),
    path("termes/", api.api_termes, name="pulaar_api_termes"),
    path("termes/<slug:slug>/", api.api_terme_detail, name="pulaar_api_terme_detail"),
    path("sources/", api.api_sources, name="pulaar_api_sources"),
    path("domaines/", api.api_domaines, name="pulaar_api_domaines"),
    path("racines/", api.api_racines, name="pulaar_api_racines"),
]
