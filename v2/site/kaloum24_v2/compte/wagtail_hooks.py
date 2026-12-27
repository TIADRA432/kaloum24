from django.urls import path, reverse
from wagtail import hooks
from wagtail.admin.menu import MenuItem

from . import admin_views


class MembresMenuItem(MenuItem):
    def is_shown(self, request):
        return request.user.is_superuser


@hooks.register("register_admin_urls")
def urls_compte():
    return [path("membres/", admin_views.membres_admin, name="compte_admin_membres")]


@hooks.register("register_admin_menu_item")
def menu_compte():
    return MembresMenuItem("Membres & Demandes", reverse("compte_admin_membres"), icon_name="user", order=335)
