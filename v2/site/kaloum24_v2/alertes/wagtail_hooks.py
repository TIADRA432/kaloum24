from django.urls import path, reverse
from wagtail import hooks
from wagtail.admin.menu import MenuItem

from . import admin_views


class AlertesMenuItem(MenuItem):
    def is_shown(self, request):
        return request.user.is_superuser


@hooks.register("register_admin_urls")
def urls_alertes():
    return [path("alertes/", admin_views.tableau, name="alertes_tableau")]


@hooks.register("register_admin_menu_item")
def menu_alertes():
    return AlertesMenuItem("Alertes aux lecteurs", reverse("alertes_tableau"), icon_name="mail", order=320)
