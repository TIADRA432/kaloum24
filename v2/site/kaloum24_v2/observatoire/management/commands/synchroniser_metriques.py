"""Commande CLI synchronisant les métriques réelles locales (audience + sondes)."""
from django.core.management.base import BaseCommand

from kaloum24_v2.observatoire.metriques import synchroniser_metriques_locales


class Command(BaseCommand):
    help = "Agrège les mesures réelles (audience first-party et sondes) dans SnapshotMetrique."

    def add_arguments(self, parser):
        parser.add_argument(
            "--jours",
            type=int,
            default=30,
            help="Nombre de jours à synchroniser (défaut : 30).",
        )

    def handle(self, *args, **options):
        res = synchroniser_metriques_locales(jours=options["jours"])
        self.stdout.write(
            f"Métriques synchronisées : {res['audience']} audience, {res['dispo']} disponibilité, {res['perf']} latence serveur."
        )
