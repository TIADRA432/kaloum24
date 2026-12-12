"""Droits par défaut sur la galerie pour les groupes éditoriaux existants.

Accordés une seule fois : si un groupe a déjà au moins un droit sur la galerie (posé ici ou
ajusté ensuite par un administrateur), on n'y touche plus.
"""
from django.contrib.auth.models import Group, Permission

DROITS = {
    # Relecteurs : modèrent (publient, rejettent, suppriment).
    "Relecteurs": ["add", "change", "delete", "view"],
    # Rédacteurs : importent et complètent, la modération finale reste aux relecteurs.
    "Rédacteurs": ["add", "change", "view"],
}


def accorder_droits(sender=None, **kwargs):
    perms = Permission.objects.filter(content_type__app_label="galerie", content_type__model="photogeo")
    if not perms.exists():
        return
    for nom, actions in DROITS.items():
        groupe = Group.objects.filter(name=nom).first()
        if groupe is None or groupe.permissions.filter(content_type__app_label="galerie").exists():
            continue
        groupe.permissions.add(*perms.filter(codename__in=[f"{a}_photogeo" for a in actions]))
