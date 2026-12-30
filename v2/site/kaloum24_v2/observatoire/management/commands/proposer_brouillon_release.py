"""Commande CLI proposant un brouillon de note de version depuis Git (jamais auto-publié)."""
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from kaloum24_v2.observatoire.automatisation import (
    collecter_commits_git,
    proposer_brouillon_depuis_commits,
)


class Command(BaseCommand):
    help = "Génère un brouillon de version et d'entrées de changement depuis Git (visibilité 'brouillon' uniquement)."

    def add_arguments(self, parser):
        parser.add_argument("--version", required=True, help="Numéro SemVer cible (ex. 1.7.0).")
        parser.add_argument("--titre", default="", help="Titre de la mise à jour.")
        parser.add_argument("--depuis", default="", help="Référence Git de départ (tag ou commit).")
        parser.add_argument("--jusqua", default="HEAD", help="Référence Git de fin (défaut : HEAD).")
        parser.add_argument("--limite", type=int, default=50, help="Nombre maximal de commits.")
        parser.add_argument("--dry-run", action="store_true", help="N'écrit rien en base de données.")
        parser.add_argument("--sortie-md", default="", help="Chemin du fichier Markdown à écrire.")

    def handle(self, *args, **options):
        commits = collecter_commits_git(
            depuis_ref=options["depuis"],
            jusqua_ref=options["jusqua"],
            limite=options["limite"],
        )
        try:
            res = proposer_brouillon_depuis_commits(
                numero=options["version"],
                titre=options["titre"],
                commits=commits,
                dry_run=bool(options["dry_run"]),
            )
        except ValidationError as exc:
            raise CommandError(f"Numéro de version invalide : {exc}") from exc

        if options["sortie_md"]:
            cible = Path(options["sortie_md"])
            cible.write_text(res["markdown"], encoding="utf-8")
            self.stdout.write(f"Brouillon Markdown écrit : {cible}")

        if options["dry_run"]:
            self.stdout.write(
                f"[DRY-RUN] v{res['numero']} : {len(res['propositions'])} commit(s) analysé(s), aucune écriture en base."
            )
        else:
            etat = "créée" if res["version_creee"] else "existante"
            self.stdout.write(
                f"Brouillon v{res['numero']} ({etat}) : {res['nb_changements_crees']} entrée(s) créée(s) en 'brouillon'."
            )
