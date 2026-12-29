"""Commande HORUS H4 — Recalcul mensuel PEOA-S / PEOA-N & détection d'alertes."""
from datetime import date

from django.core.management.base import BaseCommand

from kaloum24_v2.prix import peoa
from kaloum24_v2.prix.models import Pays


class Command(BaseCommand):
    help = "HORUS H4 — Calcule les indices PEOA-S / PEOA-N et détecte les alertes de marché."

    def add_arguments(self, parser):
        parser.add_argument("--mois", help="Mois cible YYYY-MM (défaut : mois courant).")
        parser.add_argument("--init-compositions", action="store_true", help="Initialise les paniers PEOA.")
        parser.add_argument("--sans-alertes", action="store_true", help="Ne pas lancer la détection d'alertes.")
        parser.add_argument("--publier-alertes", action="store_true", help="Publier directement les alertes détectées.")

    def handle(self, *args, **opts):
        if opts["init_compositions"]:
            n_init = peoa.initialiser_compositions_peoa()
            self.stdout.write(f"Compositions PEOA initialisées : {n_init} nouveau(x) poste(s).")

        if opts["mois"]:
            annee, mois_num = opts["mois"].split("-", 1)
            mois_ref = date(int(annee), int(mois_num), 1)
        else:
            mois_ref = date.today().replace(day=1)

        nb_indices = 0
        for pays in Pays.objects.filter(actif=True).exclude(iso3="WLD").order_by("nom"):
            for tp in ("standard", "national"):
                res = peoa.calculer_peoa_pays(pays, mois_ref, type_panier=tp)
                if res:
                    nb_indices += 1
                    self.stdout.write(
                        f"PEOA-{tp[0].upper()} [{pays.iso3} {mois_ref:%Y-%m}] : "
                        f"{res.statut_completude} ({res.completude_pct} %)"
                    )

        nb_alertes = 0
        if not opts["sans_alertes"]:
            nb_alertes = peoa.detecter_alertes(publier_auto=opts["publier_alertes"])
        self.stdout.write(f"Terminé : {nb_indices} indice(s) PEOA calculé(s), {nb_alertes} nouvelle(s) alerte(s).")
