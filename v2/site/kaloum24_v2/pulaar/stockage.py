"""Stockage des fichiers joints aux propositions (audio, image) : jamais publics.

En production : bucket privé (STORAGES["propositions"], S3 Supabase, public=false).
Sur disque (développement, tests) : sous-dossier de MEDIA_ROOT lu au moment de l'accès,
mais jamais par une adresse : l'admin lit le fichier à travers Django (vue
`pulaar_proposition_fichier`, droit de modifier les propositions requis)."""
import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage, default_storage, storages
from django.core.files.storage.handler import InvalidStorageError
from django.utils.functional import cached_property


class StockagePropositionsLocal(FileSystemStorage):
    @cached_property
    def base_location(self):
        return os.path.join(settings.MEDIA_ROOT, "propositions-privees")

    def url(self, name):  # aucune adresse publique : lire par la vue d'admin
        raise ValueError("Fichier de proposition privé : utiliser la vue d'admin.")


def stockage_propositions():
    try:
        return storages["propositions"]
    except InvalidStorageError:
        return default_storage
