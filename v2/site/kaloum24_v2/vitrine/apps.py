from django.apps import AppConfig
from django.db.models.signals import post_migrate


class VitrineConfig(AppConfig):
    default_auto_field = "django.db.models.AutoField"
    name = "kaloum24_v2.vitrine"
    label = "vitrine"
    verbose_name = "Vitrine des métiers"

    def ready(self):
        from .droits import accorder_droits

        post_migrate.connect(accorder_droits, sender=self)
