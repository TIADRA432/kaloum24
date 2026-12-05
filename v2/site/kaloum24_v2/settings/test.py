"""Tests locaux/CI : SQLite en mémoire, stockage statique sans manifeste."""
from .dev import *  # noqa: F403

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    "propositions": {"BACKEND": "kaloum24_v2.pulaar.stockage.StockagePropositionsLocal"},
}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
REVUE_PRESSE_AUTO = False
