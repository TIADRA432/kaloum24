"""Réception d'une photo : contrôle, normalisation, création de l'image Wagtail et de sa fiche.

Règles (Render gratuit : 512 Mo, deux workers) :
- le navigateur réduit normalement la photo avant l'envoi (≤ 2048 px) ; le serveur accepte quand
  même un original, dans des limites de pixels qui tiennent en mémoire ;
- le fichier stocké est un WebP ≤ 2048 px SANS métadonnées (ni GPS, ni modèle de téléphone) :
  il devient l'« original » Wagtail, et toutes les vignettes en dérivent ;
- les deux formats affichés sont générés tout de suite (sinon le premier visiteur les paierait).
"""
import hashlib
import io
import logging
import secrets

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils.text import slugify
from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError
from wagtail.images import get_image_model
from wagtail.models import Collection

from . import exif
from .models import PhotoGeo

log = logging.getLogger(__name__)

TAILLE_MAX = 10 * 1024 * 1024  # limite du bucket « media » de Supabase
COTE_MAX = 2048
QUALITE = 82
# Pixels acceptés par format reçu. Le JPEG est décodé directement en taille réduite (draft) ;
# les autres sont décodés en entier : un HEIC de 24 Mpx demande ~320 Mo, trop pour Render.
PIXELS_MAX = {"JPEG": 50_000_000, "MPO": 50_000_000, "PNG": 16_000_000, "WEBP": 16_000_000, "HEIF": 12_600_000}
NOMS_FORMATS = {"HEIF": "HEIC"}

VIGNETTE = "fill-480x360|format-webp|webpquality-72"
GRANDE = "max-1600x1600|format-webp|webpquality-80"
COLLECTION = "Galerie photos"


class PhotoRefusee(Exception):
    """Message destiné à la personne qui envoie (en français, sans détail technique)."""


def ouvrir(donnees):
    if len(donnees) > TAILLE_MAX:
        raise PhotoRefusee("Fichier trop lourd (10 Mo au maximum).")
    try:
        im = Image.open(io.BytesIO(donnees))
    except (UnidentifiedImageError, OSError, ValueError):
        raise PhotoRefusee("Ce fichier n'est pas une photo lisible (formats acceptés : JPEG, PNG, WebP, HEIC).")
    fmt = im.format
    if fmt not in PIXELS_MAX:
        raise PhotoRefusee("Format non accepté (formats acceptés : JPEG, PNG, WebP, HEIC).")
    largeur, hauteur = im.size
    if largeur * hauteur > PIXELS_MAX[fmt]:
        nom = NOMS_FORMATS.get(fmt, fmt)
        raise PhotoRefusee(
            f"Photo {nom} trop grande ({largeur * hauteur / 1e6:.0f} millions de pixels). "
            "Envoie-la depuis un téléphone ou un navigateur récent (elle sera réduite avant l'envoi), "
            "ou convertis-la en JPEG."
        )
    if min(largeur, hauteur) < 200:
        raise PhotoRefusee("Photo trop petite (200 pixels de côté au minimum).")
    return im


def _en_srgb(im):
    """Convertit vers sRGB si la photo porte un profil couleur (Display P3 des iPhone)."""
    icc = im.info.get("icc_profile")
    if not icc:
        return im
    try:
        source = ImageCms.ImageCmsProfile(io.BytesIO(icc))
        cible = ImageCms.createProfile("sRGB")
        return ImageCms.profileToProfile(im, source, cible, outputMode=im.mode)
    except Exception:  # profil illisible : on garde les couleurs telles quelles
        return im


def normaliser(im):
    """Image Pillow ouverte → (octets WebP sans métadonnées, (largeur, hauteur))."""
    if im.format in ("JPEG", "MPO"):
        im.draft("RGB", (COTE_MAX, COTE_MAX))
    im = ImageOps.exif_transpose(im)
    if im.mode not in ("RGB", "RGBA"):
        im = im.convert("RGBA" if "A" in im.getbands() or im.mode == "P" else "RGB")
    im = _en_srgb(im)
    im.thumbnail((COTE_MAX, COTE_MAX), Image.Resampling.LANCZOS, reducing_gap=3.0)
    sortie = io.BytesIO()
    # Ni exif, ni xmp, ni icc_profile passés : le WebP n'emporte aucune métadonnée.
    im.save(sortie, "WEBP", quality=QUALITE, method=4)
    return sortie.getvalue(), im.size


def empreinte(donnees):
    return hashlib.sha256(donnees).hexdigest()


def _collection(nom=COLLECTION):
    racine = Collection.get_first_root_node()
    existante = racine.get_children().filter(name=nom).first()
    return existante or racine.add_child(name=nom)


def enregistrer_image(webp, taille, *, titre, prefixe, collection=COLLECTION, utilisateur=None):
    """WebP déjà normalisé → image Wagtail (à appeler dans une transaction). Réutilisé par la vitrine."""
    base = slugify(titre)[:40] or "photo"
    image = get_image_model()(title=(titre or "Photo")[:255], collection=_collection(collection),
                              uploaded_by_user=utilisateur)
    image.file.save(f"{prefixe}-{base}-{secrets.token_hex(4)}.webp", ContentFile(webp), save=False)
    # Après file.save : Django relit les dimensions du fichier et n'y arrive pas toujours pour le WebP.
    image.width, image.height = taille
    image._set_image_file_metadata()
    image.save()
    return image


def creer_photo(donnees, *, nom_fichier="photo", origine, utilisateur=None, position=None, source_position="",
                approx=False, prise_le=None, precision_m=None, **champs):
    """Octets reçus → PhotoGeo (statut « en attente »).

    `position` = (lat, lng) fournis par le navigateur (EXIF lu avant compression, carte ou GPS du
    téléphone). À défaut, on lit les métadonnées du fichier reçu.
    """
    cle = empreinte(donnees)
    if PhotoGeo.objects.filter(empreinte=cle).exists():
        raise PhotoRefusee("Cette photo a déjà été envoyée.")
    im = ouvrir(donnees)
    meta = exif.lire(im)
    webp, (largeur, hauteur) = normaliser(im)
    del im

    if position is None and meta.a_position:
        position, source_position, precision_m = (meta.latitude, meta.longitude), PhotoGeo.SOURCE_EXIF, meta.precision_m
    prise_le = prise_le or meta.prise_le

    tags = champs.pop("tags", None) or []
    photo = PhotoGeo(origine=origine, empreinte=cle, prise_le=prise_le, precision_m=precision_m, **champs)
    if position is not None:
        photo.definir_position(position[0], position[1], source_position or PhotoGeo.SOURCE_CARTE, approx=approx)
    # Contrôle AVANT d'écrire le fichier dans le stockage (sinon il resterait orphelin).
    try:
        photo.full_clean(exclude=["image", "tags", "empreinte"])
    except ValidationError as e:
        raise PhotoRefusee(" ".join(m for msgs in e.message_dict.values() for m in msgs))

    with transaction.atomic():
        photo.image = enregistrer_image(
            webp, (largeur, hauteur), titre=champs.get("titre") or nom_fichier.rsplit(".", 1)[0],
            prefixe="galerie", utilisateur=utilisateur,
        )
        if tags:
            photo.tags.add(*tags)  # gardés en mémoire par modelcluster, écrits au save()
        photo.save()
    preparer_formats(photo)
    return photo


def preparer_formats(photo):
    """Génère vignette + grand format. En cas d'échec, Wagtail les refera à la première demande."""
    try:
        photo.image.get_renditions(VIGNETTE, GRANDE)
    except Exception:  # stockage indisponible, etc. : la fiche existe, on n'échoue pas l'envoi
        log.exception("galerie : formats non générés pour la photo %s", photo.pk)
