"""Commande HORUS H5 — Active les pays d'extension CEDEAO/Sahel et initialise le catalogue Vague 2."""
from django.core.management.base import BaseCommand

from kaloum24_v2.prix.models import Pays, Produit

CATALOGUE_VAGUE2 = [
    ("horus_gaz_butane", "Gaz domestique (butane)", "kg", "energie", 50),
    ("horus_charbon", "Charbon de bois", "kg", "energie", 51),
    ("horus_ciment_50kg", "Ciment (sac 50 kg ramené au kg)", "kg", "construction", 60),
    ("horus_fer_beton", "Fer à béton", "unite", "construction", 61),
    ("horus_transport_urbain", "Transport urbain (tronçon)", "unite", "transport", 70),
    ("horus_savon", "Savon courant", "unite", "ppn", 80),
    ("horus_eau_potable", "Eau potable", "litre", "ppn", 81),
]


class Command(BaseCommand):
    help = "HORUS H5 — Active progressivement les 11 pays d'extension et/ou crée le catalogue Vague 2."

    def add_arguments(self, parser):
        parser.add_argument("--pays", help="Codes ISO-3 séparés par des virgules (ex. BFA,GMB,GNB,NER).")
        parser.add_argument("--vague", type=int, choices=[2, 3], help="Active tous les pays de la vague 2 ou 3.")
        parser.add_argument("--tous", action="store_true", help="Active les 16 pays d'Afrique de l'Ouest.")
        parser.add_argument("--init-vague2", action="store_true", help="Crée les produits Vague 2 (idempotent).")

    def handle(self, *args, **opts):
        qs = Pays.objects.none()
        if opts["tous"]:
            qs = Pays.objects.exclude(iso3="WLD").filter(actif=False)
        elif opts["vague"]:
            qs = Pays.objects.filter(vague=opts["vague"], actif=False)
        elif opts["pays"]:
            codes = [c.strip().upper() for c in opts["pays"].split(",") if c.strip()]
            qs = Pays.objects.filter(iso3__in=codes).exclude(iso3="WLD")

        actives = list(qs.values_list("iso3", flat=True))
        if actives:
            qs.update(actif=True)
            self.stdout.write(f"Pays activés ({len(actives)}) : {', '.join(sorted(actives))}")
        else:
            self.stdout.write("Aucun nouveau pays activé.")

        if opts["init_vague2"]:
            crees = 0
            for code, nom, unite, cat, ordre in CATALOGUE_VAGUE2:
                _, c = Produit.objects.get_or_create(
                    code=code,
                    defaults={
                        "nom": nom,
                        "unite": unite,
                        "categorie": cat,
                        "vague": 2,
                        "ordre": ordre,
                        "a_la_une": False,
                    },
                )
                crees += int(c)
            self.stdout.write(f"Catalogue Vague 2 initialisé : {crees} nouveau(x) produit(s).")
