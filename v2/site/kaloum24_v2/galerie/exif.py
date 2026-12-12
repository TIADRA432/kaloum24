"""Lecture des métadonnées utiles à la galerie : position GPS, précision, date de prise de vue.

Fonctionne sur tout ce que Pillow ouvre (JPEG, PNG, WebP, et HEIC grâce à pillow-heif).
Les métadonnées ne sont jamais recopiées dans les fichiers publiés : seules les valeurs
extraites ici sont gardées, en base.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from django.utils import timezone as dj_timezone
from PIL import ExifTags

# Étiquettes EXIF (numéros normalisés)
GPS_LAT_REF, GPS_LAT, GPS_LON_REF, GPS_LON, GPS_PRECISION = 1, 2, 3, 4, 31
DATE_ORIGINALE, DATE_IMAGE = 36867, 306
DECALAGE_ORIGINAL, DECALAGE = 36881, 36880


@dataclass
class Meta:
    latitude: float | None = None
    longitude: float | None = None
    precision_m: float | None = None
    prise_le: datetime | None = None

    @property
    def a_position(self):
        return self.latitude is not None and self.longitude is not None


def _nombre(valeur):
    try:
        if isinstance(valeur, tuple) and len(valeur) == 2:
            return float(valeur[0]) / float(valeur[1])
        return float(valeur)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _texte(valeur):
    if isinstance(valeur, bytes):
        valeur = valeur.decode("ascii", "ignore")
    return (valeur or "").strip("\x00 ").upper()


def degres(valeurs, reference):
    """(degrés, minutes, secondes) + référence N/S/E/W → degrés décimaux signés, ou None."""
    if not valeurs or len(valeurs) != 3:
        return None
    d, m, s = (_nombre(v) for v in valeurs)
    if None in (d, m, s) or not (0 <= m < 60 and 0 <= s < 60):
        return None
    resultat = d + m / 60 + s / 3600
    return -resultat if _texte(reference) in ("S", "W") else resultat


def _decalage(texte):
    """« +01:00 » → timezone, sinon None."""
    texte = _texte(texte)
    if len(texte) == 6 and texte[0] in "+-" and texte[3] == ":":
        try:
            minutes = int(texte[1:3]) * 60 + int(texte[4:6])
        except ValueError:
            return None
        return timezone(timedelta(minutes=minutes if texte[0] == "+" else -minutes))
    return None


def date_exif(texte, decalage=None):
    """« 2026:12:12 14:35:01 » → datetime avec fuseau (celui de la photo, sinon celui du site)."""
    texte = _texte(texte)
    if not texte:
        return None
    try:
        brut = datetime.strptime(texte[:19], "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None
    if not (1990 <= brut.year <= 2100):
        return None
    fuseau = _decalage(decalage)
    return brut.replace(tzinfo=fuseau) if fuseau else dj_timezone.make_aware(brut)


def lire(image):
    """Image Pillow ouverte → Meta (champs vides si absents ou incohérents)."""
    meta = Meta()
    try:
        exif = image.getexif()
    except Exception:  # fichier aux métadonnées corrompues : on ignore, la photo reste utilisable
        return meta
    try:
        gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
    except Exception:
        gps = {}
    try:
        detail = exif.get_ifd(ExifTags.IFD.Exif)
    except Exception:
        detail = {}

    lat = degres(gps.get(GPS_LAT), gps.get(GPS_LAT_REF))
    lon = degres(gps.get(GPS_LON), gps.get(GPS_LON_REF))
    # (0, 0) = puce GPS sans signal, pas une photo prise dans le golfe de Guinée.
    if lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180 and (lat, lon) != (0, 0):
        meta.latitude, meta.longitude = round(lat, 6), round(lon, 6)
        precision = _nombre(gps.get(GPS_PRECISION))
        if precision is not None and 0 <= precision < 100_000:
            meta.precision_m = round(precision, 1)

    meta.prise_le = date_exif(
        detail.get(DATE_ORIGINALE) or exif.get(DATE_IMAGE),
        detail.get(DECALAGE_ORIGINAL) or detail.get(DECALAGE),
    )
    return meta
