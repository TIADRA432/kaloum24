"""Tests du nettoyage automatique des métadonnées EXIF/GPS/XMP des images Wagtail."""
from io import BytesIO
import tempfile
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from PIL import Image, PngImagePlugin

from .models import CustomImage
from .nettoyage import contient_metadonnees_sensibles, nettoyer_metadonnees


def _jpeg_avec_exif_gps(largeur=160, hauteur=100, orientation=6) -> bytes:
    """Fabrique un JPEG portant Make, Model, GPS IFD (34853) et Orientation."""
    im = Image.new("RGB", (largeur, hauteur), (20, 90, 140))
    exif = im.getexif()
    exif[0x010F] = "TestPhone"
    exif[0x0110] = "KaloumModel X"
    exif[0x0112] = orientation
    gps_ifd = exif.get_ifd(0x8825)
    gps_ifd[1] = "N"
    gps_ifd[2] = (9.0, 30.0, 33.0)
    gps_ifd[3] = "W"
    gps_ifd[4] = (13.0, 42.0, 44.0)
    sortie = BytesIO()
    im.save(sortie, format="JPEG", exif=exif.tobytes(), quality=92)
    return sortie.getvalue()


def _png_avec_metadonnees(largeur=64, hauteur=48) -> bytes:
    im = Image.new("RGBA", (largeur, hauteur), (10, 120, 200, 180))
    pnginfo = PngImagePlugin.PngInfo()
    pnginfo.add_text("Software", "SecretEditor 9.0")
    pnginfo.add_text("Author", "Photographe Privé")
    pnginfo.add_text("XML:com.adobe.xmp", "<x:xmpmeta>GPS Conakry</x:xmpmeta>")
    sortie = BytesIO()
    im.save(sortie, format="PNG", pnginfo=pnginfo)
    return sortie.getvalue()


def _webp_avec_exif(largeur=64, hauteur=48) -> bytes:
    im = Image.new("RGB", (largeur, hauteur), (180, 120, 40))
    exif = im.getexif()
    exif[0x010F] = "SecretCam"
    exif[0x0110] = "ModelZ"
    sortie = BytesIO()
    im.save(sortie, format="WEBP", exif=exif.tobytes(), quality=85)
    return sortie.getvalue()


def _gif_anime() -> bytes:
    frames = [
        Image.new("RGB", (32, 32), (220, 40, 40)),
        Image.new("RGB", (32, 32), (40, 80, 220)),
    ]
    sortie = BytesIO()
    frames[0].save(
        sortie,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=100,
        loop=0,
    )
    return sortie.getvalue()


def _svg_simple() -> bytes:
    return (
        b'<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40">'
        b'<rect width="40" height="40" fill="#1d3557"/></svg>'
    )


class NettoyageExifCustomImageTests(TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.override = override_settings(MEDIA_ROOT=self._tmpdir.name)
        self.override.enable()

    def tearDown(self):
        self.override.disable()
        self._tmpdir.cleanup()

    def _lire_octets(self, champ_fichier) -> bytes:
        with champ_fichier.open("rb") as f:
            return f.read()

    def test_custom_image_jpeg_purge_exif_gps_et_conserve_format_jpeg(self):
        brut = _jpeg_avec_exif_gps(largeur=160, hauteur=100, orientation=6)
        self.assertTrue(contient_metadonnees_sensibles(brut))

        fichier = SimpleUploadedFile("photo_gps.jpg", brut, content_type="image/jpeg")
        image = CustomImage.objects.create(title="Photo GPS", file=fichier)

        # Orientation 6 : 160x100 devient 100x160 après transposition
        self.assertEqual((image.width, image.height), (100, 160))

        octets_stockes = self._lire_octets(image.file)
        self.assertFalse(contient_metadonnees_sensibles(octets_stockes))
        with Image.open(BytesIO(octets_stockes)) as im:
            self.assertEqual(im.format, "JPEG")
            self.assertEqual(im.size, (100, 160))
            exif = im.getexif()
            self.assertEqual(len(exif), 0)
            self.assertNotIn(0x8825, exif)
            self.assertNotIn("exif", im.info)
        self.assertNotIn(b"TestPhone", octets_stockes)
        self.assertNotIn(b"KaloumModel X", octets_stockes)
        self.assertEqual(image.file_size, len(octets_stockes))

        # Rendu JPEG (format utilisé pour og:image WhatsApp)
        rendu = image.get_rendition("fill-1200x630|format-jpeg")
        octets_rendu = self._lire_octets(rendu.file)
        self.assertFalse(contient_metadonnees_sensibles(octets_rendu))
        with Image.open(BytesIO(octets_rendu)) as im_rendu:
            self.assertEqual(im_rendu.format, "JPEG")
            self.assertEqual(len(im_rendu.getexif()), 0)
        self.assertNotIn(b"TestPhone", octets_rendu)

    def test_custom_image_png_et_webp_purges_sans_casser_svg_ni_gif_anime(self):
        # PNG
        png_brut = _png_avec_metadonnees()
        self.assertTrue(contient_metadonnees_sensibles(png_brut))
        img_png = CustomImage.objects.create(
            title="PNG méta",
            file=SimpleUploadedFile("capture.png", png_brut, content_type="image/png"),
        )
        octets_png = self._lire_octets(img_png.file)
        self.assertFalse(contient_metadonnees_sensibles(octets_png))
        with Image.open(BytesIO(octets_png)) as im:
            self.assertEqual(im.format, "PNG")
            self.assertEqual(im.mode, "RGBA")
        self.assertNotIn(b"SecretEditor", octets_png)
        self.assertNotIn(b"GPS Conakry", octets_png)

        # WebP
        webp_brut = _webp_avec_exif()
        self.assertTrue(contient_metadonnees_sensibles(webp_brut))
        img_webp = CustomImage.objects.create(
            title="WebP méta",
            file=SimpleUploadedFile("visuel.webp", webp_brut, content_type="image/webp"),
        )
        octets_webp = self._lire_octets(img_webp.file)
        self.assertFalse(contient_metadonnees_sensibles(octets_webp))
        with Image.open(BytesIO(octets_webp)) as im:
            self.assertEqual(im.format, "WEBP")
            self.assertEqual(len(im.getexif()), 0)
        self.assertNotIn(b"SecretCam", octets_webp)

        # SVG conservé intact
        svg_brut = _svg_simple()
        img_svg = CustomImage.objects.create(
            title="Logo SVG",
            file=SimpleUploadedFile("logo.svg", svg_brut, content_type="image/svg+xml"),
        )
        self.assertEqual(self._lire_octets(img_svg.file), svg_brut)

        # GIF animé conservé intact (pas écrasé en image fixe)
        gif_brut = _gif_anime()
        self.assertIsNone(nettoyer_metadonnees(gif_brut))
        img_gif = CustomImage.objects.create(
            title="GIF animé",
            file=SimpleUploadedFile("anim.gif", gif_brut, content_type="image/gif"),
        )
        octets_gif = self._lire_octets(img_gif.file)
        with Image.open(BytesIO(octets_gif)) as im:
            self.assertEqual(im.format, "GIF")
            self.assertTrue(getattr(im, "is_animated", False))
            self.assertEqual(im.n_frames, 2)

    def test_resave_sans_nouveau_fichier_ne_reencode_pas(self):
        brut = _jpeg_avec_exif_gps()
        image = CustomImage.objects.create(
            title="Initial",
            file=SimpleUploadedFile("photo.jpg", brut, content_type="image/jpeg"),
        )
        with patch("kaloum24_v2.images.models.nettoyer_metadonnees") as mock_nettoyer:
            image.title = "Titre modifié"
            image.save()
            mock_nettoyer.assert_not_called()

    def test_commande_nettoyer_exif_images_dry_run_et_execution(self):
        # Créer une image « historique » contenant encore des EXIF en contournant save()
        brut = _jpeg_avec_exif_gps(largeur=120, hauteur=80, orientation=6)
        image = CustomImage(title="Ancienne photo GPS")
        image.file.save("historique_gps.jpg", ContentFile(brut), save=False)
        image.width, image.height = 120, 80
        image.file_size = len(brut)
        image.file_hash = ""
        image.save()  # _committed == True, donc conservée sale pour simuler l'existant
        ancien_nom = image.file.name

        # Créer aussi un rendu préalable contenant les métadonnées
        rendu_avant = image.get_rendition("fill-100x60|format-jpeg")
        self.assertTrue(contient_metadonnees_sensibles(self._lire_octets(image.file)))
        self.assertEqual(image.renditions.count(), 1)
        self.assertTrue(rendu_avant.pk)

        # 1) Simulation (--dry-run) : ne touche à rien
        stdout_dry = _TextBuffer()
        call_command("nettoyer_exif_images", "--dry-run", stdout=stdout_dry)
        self.assertIn("1 à nettoyer", stdout_dry.getvalue())
        image.refresh_from_db()
        self.assertTrue(contient_metadonnees_sensibles(self._lire_octets(image.file)))
        self.assertEqual(image.renditions.count(), 1)

        # 2) Exécution réelle : nettoie, met à jour les dimensions, purge l'ancien rendu
        stdout_run = _TextBuffer()
        call_command("nettoyer_exif_images", stdout=stdout_run)
        self.assertIn("1 nettoyée(s)", stdout_run.getvalue())
        self.assertIn("1 rendu(s) purgé(s)", stdout_run.getvalue())

        image.refresh_from_db()
        self.assertEqual((image.width, image.height), (80, 120))
        self.assertEqual(image.renditions.count(), 0)
        octets_apres = self._lire_octets(image.file)
        self.assertFalse(contient_metadonnees_sensibles(octets_apres))
        self.assertNotIn(b"TestPhone", octets_apres)
        self.assertEqual(image.file_size, len(octets_apres))
        if image.file.name != ancien_nom:
            self.assertFalse(image.file.storage.exists(ancien_nom))

        # 3) Idempotence : second passage = 0 à nettoyer
        stdout_idemp = _TextBuffer()
        call_command("nettoyer_exif_images", stdout=stdout_idemp)
        self.assertIn("0 nettoyée(s)", stdout_idemp.getvalue())
        self.assertIn("1 déjà propre(s)", stdout_idemp.getvalue())


class _TextBuffer:
    def __init__(self):
        self._parts = []

    def write(self, s):
        self._parts.append(str(s))

    def getvalue(self):
        return "".join(self._parts)
