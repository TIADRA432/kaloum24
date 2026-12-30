"""Audite et purge les métadonnées EXIF/GPS/XMP des images Wagtail déjà en base."""
import logging
import os

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand

from kaloum24_v2.images.models import CustomImage
from kaloum24_v2.images.nettoyage import (
    contient_metadonnees_sensibles,
    nettoyer_metadonnees,
)

log = logging.getLogger(__name__)


class Command(BaseCommand):
    help = (
        "Audite et nettoie les métadonnées sensibles (EXIF/GPS/XMP/IPTC) des images "
        "Wagtail (images.CustomImage) et purge leurs anciens rendus."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Liste les images concernées sans rien modifier ni supprimer.",
        )
        parser.add_argument(
            "--limite",
            type=int,
            default=0,
            help="Nombre maximal d'images à inspecter (0 = toutes).",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        limite = options["limite"]

        qs = CustomImage.objects.order_by("pk")
        if limite and limite > 0:
            qs = qs[:limite]

        inspectees = 0
        propres = 0
        nettoyees = 0
        ignorees = 0
        erreurs = 0
        rendus_purges = 0

        for image in qs.iterator(chunk_size=100):
            inspectees += 1
            if not image.file or image.is_svg():
                ignorees += 1
                continue

            try:
                with image.file.open("rb") as fichier:
                    octets = fichier.read()
            except (OSError, ValueError) as exc:
                erreurs += 1
                self.stderr.write(f"[ERREUR] #{image.pk} {image.file.name} : lecture impossible ({exc})")
                continue

            if not contient_metadonnees_sensibles(octets):
                propres += 1
                continue

            if dry_run:
                nettoyees += 1
                self.stdout.write(f"[A NETTOYER] #{image.pk} {image.title!r} ({image.file.name})")
                continue

            resultat = nettoyer_metadonnees(octets)
            if resultat is None:
                ignorees += 1
                continue

            octets_propres, largeur, hauteur = resultat
            ancien_nom = image.file.name
            nom_base = os.path.basename(ancien_nom)
            racine, ext = os.path.splitext(nom_base)
            if ext.lower() == ".mpo":
                nom_base = f"{racine}.jpg"

            try:
                storage = image.file.storage
                image.file.save(nom_base, ContentFile(octets_propres), save=False)
                image.width = largeur
                image.height = hauteur
                image.file_size = len(octets_propres)
                image.file_hash = ""
                image._set_file_hash()
                image.save(update_fields=["file", "width", "height", "file_size", "file_hash"])
                # Fermer le flux pour libérer le descripteur (notamment sous Windows)
                image.file.close()

                nb_rendus = image.renditions.all().count()
                if nb_rendus:
                    image.renditions.all().delete()
                    rendus_purges += nb_rendus

                if ancien_nom and image.file.name != ancien_nom:
                    try:
                        storage.delete(ancien_nom)
                    except Exception as exc:
                        log.warning("Suppression de l'ancien original %s impossible : %s", ancien_nom, exc)
                        self.stderr.write(
                            f"[AVERTISSEMENT] #{image.pk} ancien fichier non supprimé : {ancien_nom} ({exc})"
                        )

                nettoyees += 1
                self.stdout.write(
                    f"[NETTOYÉE] #{image.pk} {image.file.name} "
                    f"({len(octets)} -> {len(octets_propres)} octets, {nb_rendus} rendu(s) purgé(s))"
                )
            except Exception as exc:
                erreurs += 1
                log.exception("Échec du nettoyage EXIF pour CustomImage #%s", image.pk)
                self.stderr.write(f"[ERREUR] #{image.pk} {ancien_nom} : {exc}")

        mode = "simulation (--dry-run)" if dry_run else "exécution"
        verbe = "à nettoyer" if dry_run else "nettoyée(s)"
        self.stdout.write(
            self.style.SUCCESS(
                f"Terminé ({mode}) : {inspectees} inspectée(s), {nettoyees} {verbe}, "
                f"{propres} déjà propre(s), {ignorees} ignorée(s), {erreurs} erreur(s), "
                f"{rendus_purges} rendu(s) purgé(s)."
            )
        )
