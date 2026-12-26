"""Retire les métadonnées (position GPS, appareil) d'une image avant publication."""
from io import BytesIO

from PIL import Image, ImageOps


def sans_metadonnees(octets):
    """Réenregistre l'image dans son format, orientation appliquée, sans EXIF ni XMP."""
    with Image.open(BytesIO(octets)) as source:
        format_image = source.format
        image = ImageOps.exif_transpose(source)
        image.info = {cle: v for cle, v in image.info.items() if cle == "transparency"}
        sortie = BytesIO()
        image.save(sortie, format=format_image, **({"quality": 90} if format_image in ("JPEG", "WEBP") else {}))
    return sortie.getvalue()
