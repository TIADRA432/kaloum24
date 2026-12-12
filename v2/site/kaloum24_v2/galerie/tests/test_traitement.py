"""Lecture EXIF, normalisation (aucune métadonnée publiée) et création d'une photo."""
import io
from datetime import datetime, timezone
from decimal import Decimal
from unittest import mock

from django.test import TestCase, override_settings
from PIL import Image

from kaloum24_v2.galerie import exif, traitement
from kaloum24_v2.galerie.models import PhotoGeo
from kaloum24_v2.galerie.tests.outils import MEDIA, photo

CONAKRY = (9.653228, -13.576858)


class ExifTests(TestCase):
    def test_gps_date_precision_jpeg_et_heic(self):
        for fmt in ("JPEG", "HEIF"):
            with self.subTest(fmt=fmt):
                m = exif.lire(Image.open(io.BytesIO(
                    photo(gps=CONAKRY, date="2026:12:12 14:35:01", precision=3.5, fmt=fmt))))
                self.assertAlmostEqual(m.latitude, CONAKRY[0], places=5)
                self.assertAlmostEqual(m.longitude, CONAKRY[1], places=5)
                self.assertEqual(m.precision_m, 3.5)
                self.assertEqual(m.prise_le, datetime(2026, 12, 12, 14, 35, 1, tzinfo=timezone.utc))

    def test_hemisphere_sud_et_est(self):
        m = exif.lire(Image.open(io.BytesIO(photo(gps=(-4.32, 15.31)))))
        self.assertAlmostEqual(m.latitude, -4.32, places=4)
        self.assertAlmostEqual(m.longitude, 15.31, places=4)

    def test_sans_metadonnees_et_zero_zero_ignores(self):
        self.assertFalse(exif.lire(Image.open(io.BytesIO(photo()))).a_position)
        self.assertFalse(exif.lire(Image.open(io.BytesIO(photo(gps=(0, 0))))).a_position)

    def test_date_sans_fuseau_prend_celui_du_site(self):
        d = exif.date_exif("2026:12:12 14:35:01")
        self.assertEqual(d.utcoffset().total_seconds(), 0)  # Africa/Conakry = UTC
        self.assertIsNone(exif.date_exif("0000:00:00 00:00:00"))
        self.assertIsNone(exif.date_exif("n'importe quoi"))


class NormalisationTests(TestCase):
    def test_webp_sans_aucune_metadonnee_et_reduit(self):
        brut = photo(taille=(4000, 3000), gps=CONAKRY, date="2026:12:12 14:35:01")
        webp, taille = traitement.normaliser(traitement.ouvrir(brut))
        sortie = Image.open(io.BytesIO(webp))
        self.assertEqual(sortie.format, "WEBP")
        self.assertEqual(max(taille), traitement.COTE_MAX)
        self.assertEqual(dict(sortie.getexif()), {})  # ni GPS, ni modèle de téléphone
        self.assertNotIn("xmp", sortie.info)

    def test_rotation_exif_appliquee(self):
        webp, taille = traitement.normaliser(traitement.ouvrir(photo(taille=(1200, 900), orientation=6)))
        self.assertEqual(taille, (900, 1200))

    def test_refus(self):
        with self.assertRaisesMessage(traitement.PhotoRefusee, "pas une photo lisible"):
            traitement.ouvrir(b"%PDF-1.4 pas une image")
        with self.assertRaisesMessage(traitement.PhotoRefusee, "trop petite"):
            traitement.ouvrir(photo(taille=(150, 150)))
        with self.assertRaisesMessage(traitement.PhotoRefusee, "trop lourd"):
            traitement.ouvrir(b"x" * (traitement.TAILLE_MAX + 1))
        with mock.patch.dict(traitement.PIXELS_MAX, {"HEIF": 1_000_000}):
            with self.assertRaisesMessage(traitement.PhotoRefusee, "HEIC trop grande"):
                traitement.ouvrir(photo(taille=(1200, 900), fmt="HEIF"))


@override_settings(MEDIA_ROOT=MEDIA)
class CreationTests(TestCase):
    def test_position_lue_dans_le_fichier_et_formats_prets(self):
        p = traitement.creer_photo(photo(gps=CONAKRY, date="2026:12:12 14:35:01", precision=4),
                                   nom_fichier="IMG_0316.HEIC", origine=PhotoGeo.REDACTION, credit="Rédaction")
        self.assertEqual(p.statut, PhotoGeo.EN_ATTENTE)
        self.assertEqual(p.source_position, PhotoGeo.SOURCE_EXIF)
        self.assertEqual(p.latitude, Decimal("9.653228"))
        self.assertEqual(p.precision_m, 4)
        self.assertTrue(p.image.file.name.endswith(".webp"))
        self.assertEqual(p.image.collection.name, traitement.COLLECTION)
        self.assertEqual(set(p.image.renditions.values_list("filter_spec", flat=True)),
                         {traitement.VIGNETTE, traitement.GRANDE})
        self.assertEqual(dict(Image.open(p.image.file.path).getexif()), {})

    def test_position_du_navigateur_arrondie_si_demande(self):
        p = traitement.creer_photo(photo(gps=(1, 1)), origine=PhotoGeo.CONTRIBUTION, position=CONAKRY,
                                   source_position=PhotoGeo.SOURCE_CARTE, approx=True, titre="Marché",
                                   credit="Awa", tags=["marché", "Kaloum"])
        self.assertEqual((p.latitude, p.longitude), (Decimal("9.653000"), Decimal("-13.577000")))
        self.assertTrue(p.position_approx)
        self.assertEqual(p.source_position, PhotoGeo.SOURCE_CARTE)
        self.assertEqual(sorted(p.tags.names()), ["Kaloum", "marché"])

    def test_doublon_refuse(self):
        brut = photo(gps=CONAKRY)
        traitement.creer_photo(brut, origine=PhotoGeo.REDACTION)
        with self.assertRaisesMessage(traitement.PhotoRefusee, "déjà été envoyée"):
            traitement.creer_photo(brut, origine=PhotoGeo.REDACTION)

    def test_sans_position(self):
        p = traitement.creer_photo(photo(), origine=PhotoGeo.REDACTION)
        self.assertFalse(p.a_position)
        self.assertEqual(p.source_position, "")
