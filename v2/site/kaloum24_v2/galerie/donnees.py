"""Données publiques de la galerie (GeoJSON) : photos publiées seulement, en cache court."""
from django.core.cache import cache
from django.db.models import Count, Max, Prefetch
from django.utils import formats
from wagtail.images import get_image_model

from .models import PhotoGeo
from .traitement import GRANDE, VIGNETTE

DUREE_CACHE = 600


def photos_publiees():
    images = get_image_model().objects.prefetch_renditions(VIGNETTE, GRANDE)
    return (
        PhotoGeo.objects.filter(statut=PhotoGeo.PUBLIEE)
        .prefetch_related(Prefetch("image", queryset=images), "tagged_items__tag")
        .order_by("-prise_le", "-pk")
    )


def _version():
    etat = PhotoGeo.objects.filter(statut=PhotoGeo.PUBLIEE).aggregate(n=Count("pk"), m=Max("modifie_le"))
    return f"{etat['n']}-{etat['m'].timestamp() if etat['m'] else 0}"


def _rendu(image, spec):
    r = image.get_rendition(spec)
    return {"url": r.url, "l": r.width, "h": r.height}


def entite(photo):
    """Une photo → Feature GeoJSON (géométrie nulle si la photo n'est pas encore située)."""
    geometrie = None
    if photo.a_position:
        geometrie = {"type": "Point", "coordinates": [float(photo.longitude), float(photo.latitude)]}
    return {
        "type": "Feature",
        "id": photo.pk,
        "geometry": geometrie,
        "properties": {
            "titre": photo.titre,
            "description": photo.description,
            "lieu": photo.nom_lieu,
            "date": formats.date_format(photo.prise_le, "j F Y") if photo.prise_le else "",
            "credit": photo.credit,
            "licence": photo.licence_courte,
            "approx": photo.position_approx,
            "tags": sorted(t.tag.name for t in photo.tagged_items.all()),
            "vignette": _rendu(photo.image, VIGNETTE),
            "grande": _rendu(photo.image, GRANDE),
        },
    }


def collection():
    cle = f"galerie:geojson:{_version()}"
    donnees = cache.get(cle)
    if donnees is None:
        donnees = {"type": "FeatureCollection", "features": [entite(p) for p in photos_publiees()]}
        cache.set(cle, donnees, DUREE_CACHE)
    return donnees
