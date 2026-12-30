"""Nettoyage automatique des métadonnées sensibles (EXIF, GPS, XMP, IPTC) des images Wagtail.

Objectif confidentialité :
- supprimer toute donnée de géolocalisation GPS, modèle d'appareil, auteur, logiciel ou XMP
  des originaux stockés dans ``images.CustomImage`` (et donc de tous les rendus Wagtail) ;
- **conserver le format JPEG** pour les originaux/rendus JPEG afin de préserver les aperçus
  ``og:image`` sur WhatsApp et les réseaux sociaux ;
- appliquer la transposition d'orientation EXIF (``ImageOps.exif_transpose``) avant purge
  pour ne pas faire pivoter les photos de téléphone ;
- ignorer proprement les SVG, les GIF et les images animées (APNG/WebP animé).
"""
from io import BytesIO
import logging

from PIL import Image, ImageOps, UnidentifiedImageError

log = logging.getLogger(__name__)

FORMATS_NETTOYABLES = {"JPEG", "MPO", "PNG", "WEBP"}

CLES_INFO_SENSIBLES = {
    "exif",
    "xmp",
    "xml:com.adobe.xmp",
    "photoshop",
    "comment",
    "iptc",
    "app1",
    "app13",
}

CLES_TEXTE_PNG_SUSPECTES = {
    "software",
    "comment",
    "author",
    "artist",
    "copyright",
    "description",
    "creation time",
    "make",
    "model",
    "gps",
    "source",
    "raw profile type exif",
    "raw profile type iptc",
    "raw profile type xmp",
}

MAX_PIXELS = {
    "JPEG": 50_000_000,
    "MPO": 50_000_000,
    "PNG": 16_000_000,
    "WEBP": 16_000_000,
}

QUALITE_JPEG = 90
QUALITE_WEBP = 85


def _est_svg(octets: bytes) -> bool:
    entete = octets.lstrip()[:256].lower()
    return entete.startswith(b"<svg") or (entete.startswith(b"<?xml") and b"<svg" in entete)


def _est_animee(im: Image.Image) -> bool:
    # Les photos MPO d'iPhone embarquent une 2e image (carte de profondeur) :
    # on ne doit PAS les ignorer, justement pour purger la trame secondaire.
    if im.format == "MPO":
        return False
    return bool(getattr(im, "is_animated", False)) or int(getattr(im, "n_frames", 1)) > 1


def contient_metadonnees_sensibles(octets: bytes) -> bool:
    """Retourne True si l'image contient des métadonnées EXIF/GPS/XMP/IPTC/texte suspect ou est MPO."""
    if not octets or _est_svg(octets):
        return False
    try:
        with Image.open(BytesIO(octets)) as im:
            fmt = (im.format or "").upper()
            if fmt not in FORMATS_NETTOYABLES or _est_animee(im):
                return False
            if fmt == "MPO":
                return True
            try:
                if len(im.getexif()) > 0:
                    return True
            except Exception:
                return True
            for cle in im.info:
                cle_min = str(cle).lower()
                if cle_min in CLES_INFO_SENSIBLES:
                    return True
                if fmt == "PNG" and cle_min in CLES_TEXTE_PNG_SUSPECTES:
                    return True
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return False
    return False


def nettoyer_metadonnees(octets: bytes) -> tuple[bytes, int, int] | None:
    """Purge EXIF/GPS/XMP/IPTC/commentaires et applique l'orientation EXIF.

    Retourne ``(octets_propres, largeur, hauteur)``, ou ``None`` si l'image ne doit pas
    être réencodée (SVG, GIF, image animée, format non pris en charge, trop grande ou illisible).
    """
    if not octets or _est_svg(octets):
        return None
    try:
        with Image.open(BytesIO(octets)) as im:
            fmt = (im.format or "").upper()
            if fmt not in FORMATS_NETTOYABLES:
                return None
            if _est_animee(im):
                return None
            largeur, hauteur = im.size
            if largeur * hauteur > MAX_PIXELS[fmt]:
                log.warning(
                    "images.nettoyage : image %s ignorée (%d×%d > limite %d px)",
                    fmt,
                    largeur,
                    hauteur,
                    MAX_PIXELS[fmt],
                )
                return None
            if fmt == "MPO":
                im.seek(0)
            im = ImageOps.exif_transpose(im)
            format_sortie = "JPEG" if fmt == "MPO" else fmt

            # Conserver uniquement la transparence PNG ; tout le reste (exif, xmp, comment,
            # photoshop, iptc, icc_profile, pnginfo) est écarté explicitement.
            transparence = im.info.get("transparency") if format_sortie == "PNG" else None
            im.info = {"transparency": transparence} if transparence is not None else {}

            options: dict = {}
            if format_sortie == "JPEG":
                if im.mode not in ("RGB", "L"):
                    im = im.convert("RGB")
                options = {"quality": QUALITE_JPEG, "optimize": True, "progressive": True}
            elif format_sortie == "PNG":
                options = {"optimize": True}
            elif format_sortie == "WEBP":
                if im.mode not in ("RGB", "RGBA", "L"):
                    im = im.convert("RGBA" if "A" in im.getbands() or im.mode == "P" else "RGB")
                options = {"quality": QUALITE_WEBP}

            sortie = BytesIO()
            im.save(sortie, format=format_sortie, **options)
            return sortie.getvalue(), im.width, im.height
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        log.warning("images.nettoyage : fichier illisible, conservé tel quel", exc_info=True)
        return None
