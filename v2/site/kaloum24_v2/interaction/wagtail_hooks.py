from django.urls import path, reverse
from wagtail import hooks
from wagtail.admin.menu import MenuItem

from . import admin_views


class InfosLecteursMenuItem(MenuItem):
    def is_shown(self, request):
        return admin_views.acces_infos(request.user)


@hooks.register("register_admin_urls")
def urls_interaction():
    return [path("infos-lecteurs/", admin_views.file_infos, name="interaction_infos_file")]


@hooks.register("register_admin_menu_item")
def menu_interaction():
    return InfosLecteursMenuItem("Infos lecteurs", reverse("interaction_infos_file"), icon_name="comment", order=325)
