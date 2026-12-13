"""Formats d'image de la vitrine (WebP, sans métadonnées : les originaux sont normalisés à l'envoi)."""
from kaloum24_v2.galerie.traitement import GRANDE

GRILLE = "width-480|format-webp|webpquality-72"  # garde les proportions : grille « Pinterest »
COLLECTION = "Vitrine des métiers"
PHOTOS_MAX = 10

__all__ = ["GRILLE", "GRANDE", "COLLECTION", "PHOTOS_MAX"]
