from django.urls import path

from . import views

app_name = "interaction"

urlpatterns = [
    path("reactions/<int:page_id>/", views.reactions_etat, name="reactions_etat"),
    path("reactions/<int:page_id>/voter/", views.reagir, name="reagir"),
    path("sondage/<int:sondage_id>/voter/", views.voter_sondage, name="voter_sondage"),
]
