from django.apps import AppConfig
from django.db.models.signals import post_migrate


class GalerieConfig(AppConfig):
    default_auto_field = "django.db.models.AutoField"
    name = "kaloum24_v2.galerie"
    label = "galerie"
    verbose_name = "Galerie photos"

    def ready(self):
        # Lecture des HEIC d'iPhone par Pillow (et donc par Willow/Wagtail).
        try:
            from pillow_heif import register_heif_opener
        except ImportError:  # pragma: no cover — dépendance déclarée dans requirements.txt
            pass
        else:
            register_heif_opener()

        from .droits import accorder_droits

        post_migrate.connect(accorder_droits, sender=self)
