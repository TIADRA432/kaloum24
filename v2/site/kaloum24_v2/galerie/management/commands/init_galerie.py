from django.core.management.base import BaseCommand
from django.db import transaction

from kaloum24_v2.galerie.models import GaleriePage
from kaloum24_v2.home.models import HomePage

INTRODUCTION = (
    "Des photos de Guinée placées sur la carte. Touchez un point ou un groupe de points pour voir les photos "
    "prises à cet endroit ; touchez « Voir sur la carte » sous une photo pour retrouver où elle a été prise."
)


class Command(BaseCommand):
    help = "Crée la page « Carte et galerie photos » (/galerie/) si elle n'existe pas (idempotent)."

    @transaction.atomic
    def handle(self, *args, **options):
        if GaleriePage.objects.exists():
            self.stdout.write("Page galerie déjà présente.")
            return
        home = HomePage.objects.first()
        if home is None:
            self.stderr.write("Aucune HomePage : lancer d'abord init_kaloum24.")
            return
        page = GaleriePage(title="Carte et galerie photos", slug="galerie", introduction=INTRODUCTION)
        home.add_child(instance=page)
        page.save_revision().publish()
        self.stdout.write(self.style.SUCCESS(f"Page galerie créée : {page.get_url() or page.url_path}"))
