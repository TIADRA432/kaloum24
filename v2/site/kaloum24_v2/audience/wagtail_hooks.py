from django.urls import path, reverse
from wagtail import hooks
from wagtail.admin.menu import MenuItem

from . import admin_views


class AudienceMenuItem(MenuItem):
    def is_shown(self, request):
        return admin_views.acces_audience(request.user)


@hooks.register("register_admin_urls")
def urls_audience():
    return [
        path("audience/", admin_views.tableau, name="audience_tableau"),
        path("audience/lettre/", admin_views.lettre_admin, name="audience_lettre"),
        path("audience/export-abonnes.csv", admin_views.export_abonnes_csv, name="audience_export_abonnes"),
        path("audience/export-recherches.csv", admin_views.export_recherches_csv, name="audience_export_recherches"),
    ]


@hooks.register("register_admin_menu_item")
def menu_audience():
    return AudienceMenuItem("Audience & Abonnés", reverse("audience_tableau"), icon_name="group", order=330)
