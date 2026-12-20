"""Rattache voix, extensions verbales et racines attestées aux verbes du dictionnaire."""
from django.core.management.base import BaseCommand

from kaloum24_v2.pulaar.morphologie import rattacher_morphologie_verbes


class Command(BaseCommand):
    help = "Rattache voix, extensions et racines aux verbes existants (dry-run par défaut)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--appliquer",
            action="store_true",
            help="Enregistre les rattachements en base (sinon simulation sans écriture).",
        )

    def handle(self, *args, **options):
        appliquer = options["appliquer"]
        stats = rattacher_morphologie_verbes(dry_run=not appliquer)
        mode = "APPLIQUÉ" if appliquer else "SIMULATION (dry-run)"
        self.stdout.write(
            f"[{mode}] {stats['verbes_total']} verbes analysés — "
            f"voix liées : {stats['voix_liees']}, "
            f"extensions : {stats['extensions_liees']} sur {stats['verbes_avec_extension']} verbe(s), "
            f"racines : {stats['racines_liees']} verbe(s) ({stats['racines_creees']} racine(s) créée(s))."
        )
