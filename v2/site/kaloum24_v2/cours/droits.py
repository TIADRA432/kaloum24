"""Droits du groupe « Lexicographes Pulaar » sur le cours. Accordés une seule fois : les réglages
faits ensuite par un administrateur ne sont pas réécrits."""
from django.apps import apps
from django.contrib.auth.management import create_permissions
from django.contrib.auth.models import Group, Permission

DROITS = {"mot": ["add", "change", "view"], "lecon": ["add", "change", "view"], "module": ["view"],
          "enregistrement": ["view"]}


def accorder_droits():
    create_permissions(apps.get_app_config("cours"), verbosity=0)
    groupe = Group.objects.filter(name="Lexicographes Pulaar").first()
    if groupe is None or groupe.permissions.filter(content_type__app_label="cours").exists():
        return
    codes = [f"{action}_{modele}" for modele, actions in DROITS.items() for action in actions]
    groupe.permissions.add(*Permission.objects.filter(content_type__app_label="cours", codename__in=codes))
