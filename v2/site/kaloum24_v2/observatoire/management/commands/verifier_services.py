"""Commande CLI exécutant les sondes réelles des composants Kaloum24 Winndere (Lot O2)."""
from django.core.management.base import BaseCommand

from kaloum24_v2.observatoire.sondes import executer_sondes, initialiser_composants


class Command(BaseCommand):
    help = "Exécute les sondes réelles sur les composants de l'Observatoire."

    def add_arguments(self, parser):
        parser.add_argument(
            "--composant",
            action="append",
            default=[],
            help="Slug(s) de composant à sonder (répétable ou séparés par des virgules).",
        )
        parser.add_argument(
            "--inclure-externes",
            action="store_true",
            help="Inclut la vérification des données externes (cache météo, TauxChange) et S3.",
        )

    def handle(self, *args, **options):
        slugs = []
        for brut in options["composant"]:
            slugs.extend([s.strip() for s in brut.split(",") if s.strip()])

        initialiser_composants()
        resultats = executer_sondes(
            slugs=slugs or None,
            inclure_externes=bool(options["inclure_externes"]),
        )
        for r in resultats:
            lat = f" ({r['latence_ms']} ms)" if r["latence_ms"] is not None else ""
            self.stdout.write(f"[{r['statut']}] {r['slug']}{lat} — {r['message']}")
        self.stdout.write(f"Terminé : {len(resultats)} composant(s) vérifié(s).")
