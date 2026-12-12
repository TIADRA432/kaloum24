"""Droits par défaut sur la galerie pour les groupes éditoriaux existants.

Accordés une seule fois : si un groupe a déjà au moins un droit sur la galerie (posé ici ou
ajusté ensuite par un administrateur), on n'y touche plus.
"""
from django.apps import apps
from django.contrib.auth.management import create_permissions
from django.contrib.auth.models import Group, Permission

DROITS = {
    # Relecteurs : modèrent (publient, rejettent, suppriment).
    "Relecteurs": ["add", "change", "delete", "view"],
    # Rédacteurs : importent et complètent, la modération finale reste aux relecteurs.
    "Rédacteurs": ["add", "change", "view"],
}


def accorder_droits(sender=None, **kwargs):
    # Au tout premier migrate, ce signal passe AVANT celui qui crée les permissions de l'app :
    # on les crée d'abord (opération idempotente).
    create_permissions(apps.get_app_config("galerie"), verbosity=0)
    perms = Permission.objects.filter(content_type__app_label="galerie", content_type__model="photogeo")
    if not perms.exists():
        return
    for nom, actions in DROITS.items():
        groupe = Group.objects.filter(name=nom).first()
        if groupe is None or groupe.permissions.filter(content_type__app_label="galerie").exists():
            continue
        groupe.permissions.add(*perms.filter(codename__in=[f"{a}_photogeo" for a in actions]))
