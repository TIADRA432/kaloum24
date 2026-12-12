"""Fabrique de photos de test avec métadonnées (GPS, date, orientation, modèle de téléphone)."""
import io
import tempfile

from PIL import ExifTags, Image
from PIL.TiffImagePlugin import IFDRational

MEDIA = tempfile.mkdtemp(prefix="k24-galerie-test-")


def _dms(valeur):
    valeur = abs(valeur)
    d = int(valeur)
    m = int((valeur - d) * 60)
    s = round(((valeur - d) * 60 - m) * 60, 4)
    return (IFDRational(d), IFDRational(m), IFDRational(int(s * 10000), 10000))


def photo(taille=(1200, 900), gps=None, date=None, decalage="+00:00", orientation=None, fmt="JPEG",
          couleur=(200, 120, 40), precision=None):
    im = Image.new("RGB", taille, couleur)
    # Un repère dans le coin haut gauche pour vérifier la rotation EXIF.
    im.paste((10, 20, 200), (0, 0, taille[0] // 4, taille[1] // 4))
    exif = Image.Exif()
    exif[271], exif[272] = "Apple", "iPhone 15 Pro Max"
    if orientation:
        exif[274] = orientation
    if gps:
        lat, lng = gps
        bloc = {1: "N" if lat >= 0 else "S", 2: _dms(lat), 3: "E" if lng >= 0 else "W", 4: _dms(lng)}
        if precision is not None:
            bloc[31] = IFDRational(int(precision * 100), 100)
        exif[ExifTags.IFD.GPSInfo] = bloc
    if date:
        detail = exif.get_ifd(ExifTags.IFD.Exif)
        detail[36867] = date
        if decalage:
            detail[36881] = decalage
    sortie = io.BytesIO()
    if fmt == "HEIF":
        from pillow_heif import register_heif_opener

        register_heif_opener()
    im.save(sortie, fmt, exif=exif.tobytes(), quality=90)
    return sortie.getvalue()
