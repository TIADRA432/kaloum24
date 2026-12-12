from django.core.management.base import BaseCommand

from kaloum24_v2.galerie.models import PhotoGeo
from kaloum24_v2.galerie.traitement import GRANDE, VIGNETTE, preparer_formats


class Command(BaseCommand):
    help = "Génère les vignettes et grands formats manquants de la galerie (au build, hors délai des requêtes)."

    def handle(self, *args, **options):
        faites = 0
        for photo in PhotoGeo.objects.exclude(statut=PhotoGeo.REJETEE).select_related("image"):
            existants = set(photo.image.renditions.filter(filter_spec__in=[VIGNETTE, GRANDE])
                            .values_list("filter_spec", flat=True))
            if existants != {VIGNETTE, GRANDE}:
                preparer_formats(photo)
                faites += 1
        self.stdout.write(f"Galerie : {faites} photo(s) complétée(s).")
