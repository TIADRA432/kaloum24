from io import BytesIO

from django.test import SimpleTestCase
from PIL import Image

from .metadonnees import sans_metadonnees


class MetadonneesTests(SimpleTestCase):
    def test_gps_et_appareil_retires(self):
        exif = Image.Exif()
        exif[0x0110] = "Téléphone test"
        exif[0x8825] = {1: "N", 2: (9.0, 30.0, 0.0)}
        for format_image in ("JPEG", "PNG", "WEBP"):
            avec = BytesIO()
            Image.new("RGB", (8, 8)).save(avec, format=format_image, exif=exif)
            self.assertTrue(Image.open(BytesIO(avec.getvalue())).getexif(), format_image)
            sortie = Image.open(BytesIO(sans_metadonnees(avec.getvalue())))
            self.assertEqual(sortie.format, format_image)
            self.assertFalse(dict(sortie.getexif()), format_image)
