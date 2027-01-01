"""Commande idempotente d'initialisation et de collecte des marchés publics (M1)."""
from django.core.management.base import BaseCommand

from kaloum24_v2.marches.collecteurs import collecter_tout, initialiser_sources_marches


class Command(BaseCommand):
    help = "Initialise les sources officielles et collecte les avis de marchés publics (DGCMP, Banque Mondiale)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--source",
            choices=["toutes", "dgcmp", "worldbank"],
            default="toutes",
            help="Source à collecter (défaut : toutes).",
        )
        parser.add_argument(
            "--limite",
            type=int,
            default=40,
            help="Nombre maximal d'avis récupérés par source (défaut : 40).",
        )
        parser.add_argument(
            "--init-seulement",
            action="store_true",
            help="Crée uniquement les sources officielles sans appel réseau.",
        )

    def handle(self, *args, **options):
        if options["init_seulement"]:
            sources = initialiser_sources_marches()
            self.stdout.write(f"Sources de marchés publics initialisées ({len(sources)}).")
            return

        bilan = collecter_tout(source_filtre=options["source"], limite=options["limite"])
        for code, info in bilan["sources"].items():
            if info["statut"] == "ok":
                self.stdout.write(
                    f"[{code}] {info['crees']} créé(s), {info['mis_a_jour']} mis à jour."
                )
            elif info["statut"] == "inactive":
                self.stdout.write(f"[{code}] source inactive, ignorée.")
            else:
                self.stderr.write(f"[{code}] erreur : {info['erreur']}")

        self.stdout.write(
            self.style.SUCCESS(
                f"Collecte marchés terminée : {bilan['crees']} créé(s), "
                f"{bilan['mis_a_jour']} mis à jour, {len(bilan['erreurs'])} erreur(s)."
            )
        )
