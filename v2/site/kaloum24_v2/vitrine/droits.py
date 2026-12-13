"""Droits par défaut sur la vitrine pour les groupes éditoriaux (posés une seule fois, jamais réécrits)."""
from django.apps import apps
from django.contrib.auth.management import create_permissions
from django.contrib.auth.models import Group, Permission

TOUS = ["domaine", "metier", "caracteristique", "vitrine", "realisation"]
DROITS = {
    # Relecteurs : tout, y compris les métiers et caractéristiques (le vocabulaire commun).
    "Relecteurs": {m: ["add", "change", "delete", "view"] for m in TOUS},
    # Rédacteurs : inscrivent les artisans et leurs réalisations.
    "Rédacteurs": {"vitrine": ["add", "change", "view"], "realisation": ["add", "change", "view"],
                   "metier": ["view"], "caracteristique": ["view"], "domaine": ["view"]},
}


def accorder_droits(sender=None, **kwargs):
    # Au premier migrate, ce signal passe avant la création des permissions de l'app : on les crée d'abord.
    create_permissions(apps.get_app_config("vitrine"), verbosity=0)
    for nom, par_modele in DROITS.items():
        groupe = Group.objects.filter(name=nom).first()
        if groupe is None or groupe.permissions.filter(content_type__app_label="vitrine").exists():
            continue
        codes = [f"{action}_{modele}" for modele, actions in par_modele.items() for action in actions]
        groupe.permissions.add(*Permission.objects.filter(content_type__app_label="vitrine", codename__in=codes))
