"""
Django settings for kaloum24_v2 project.

For more information on this file, see
https://docs.djangoproject.com/en/stable/topics/settings/

For the full list of settings and their values, see
https://docs.djangoproject.com/en/stable/ref/settings/
"""

# Build paths inside the project like this: os.path.join(BASE_DIR, ...)
import os
import dj_database_url

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_DIR = os.path.dirname(PROJECT_DIR)

if "SECRET_KEY" in os.environ:
    SECRET_KEY = os.environ["SECRET_KEY"]

ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "*").split(",")
SEO_NOINDEX = os.environ.get("SEO_NOINDEX", "False").lower() == "true"
# Préfixe des identifiants de changements de l'Observatoire (ex. K24-CHANGE-001).
OBSERVATOIRE_CHANGE_PREFIX = os.environ.get("OBSERVATOIRE_CHANGE_PREFIX", "K24-CHANGE").strip() or "K24-CHANGE"
# Codes de vérification Search Console / Bing Webmaster (balise meta) : non secrets, posés sur Render.
GOOGLE_SITE_VERIFICATION = os.environ.get("GOOGLE_SITE_VERIFICATION", "")
BING_SITE_VERIFICATION = os.environ.get("BING_SITE_VERIFICATION", "")
# Google Tag Manager / GA4 (identifiants publics, surchargeables par l'environnement).
GTM_CONTAINER_ID = os.environ.get("GTM_CONTAINER_ID", "GTM-NP7PTBF4").strip()
GA_MEASUREMENT_ID = os.environ.get("GA_MEASUREMENT_ID", "").strip()

if "CSRF_TRUSTED_ORIGINS" in os.environ:
    CSRF_TRUSTED_ORIGINS = os.environ["CSRF_TRUSTED_ORIGINS"].split(",")

# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/stable/howto/deployment/checklist/


# Application definition

INSTALLED_APPS = [
    "kaloum24_v2.alertes",
    "kaloum24_v2.audience",
    "kaloum24_v2.compte",
    "kaloum24_v2.cours",
    "kaloum24_v2.edition",
    "kaloum24_v2.forms",
    "kaloum24_v2.galerie",
    "kaloum24_v2.home",
    "kaloum24_v2.images",
    "kaloum24_v2.interaction",
    "kaloum24_v2.marches",
    "kaloum24_v2.navigation",
    "kaloum24_v2.news",
    "kaloum24_v2.observatoire",
    "kaloum24_v2.pandialectal",
    "kaloum24_v2.pulaar",
    "kaloum24_v2.prix",
    "kaloum24_v2.search",
    "kaloum24_v2.standardpages",
    "kaloum24_v2.terrain",
    "kaloum24_v2.users",
    "kaloum24_v2.utils",
    "wagtail.contrib.settings",
    "wagtail.contrib.forms",
    "wagtail.contrib.redirects",
    "wagtail.contrib.sitemaps",
    "wagtail.contrib.table_block",
    "wagtail.contrib.routable_page",
    "wagtailgeowidget",
    "wagtail.embeds",
    "django.contrib.sitemaps",
    "wagtail.sites",
    "wagtail.users",
    "wagtail.snippets",
    "wagtail.documents",
    "wagtail.images",
    "wagtail.search",
    "wagtail.admin",
    "wagtail.contrib.search_promotions",
    "wagtail",
    "modelcluster",
    "taggit",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "wagtail.contrib.redirects.middleware.RedirectMiddleware",
]


ROOT_URLCONF = "kaloum24_v2.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            os.path.join(BASE_DIR, "templates"),
        ],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "wagtail.contrib.settings.context_processors.settings",
                "kaloum24_v2.utils.context_processors.global_vars",
            ],
        },
    },
]

WSGI_APPLICATION = "kaloum24_v2.wsgi.application"


# Database
# https://docs.djangoproject.com/en/stable/ref/settings/#databases

DATABASES = {
    "default": dj_database_url.config(
        default="sqlite:///" + os.path.join(BASE_DIR, "db.sqlite3"),
        conn_max_age=600,
        conn_health_checks=True,
    )
}


# Password validation
# https://docs.djangoproject.com/en/stable/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization
# https://docs.djangoproject.com/en/stable/topics/i18n/

LANGUAGE_CODE = "fr"

TIME_ZONE = "Africa/Conakry"

USE_I18N = True

USE_TZ = True

AUTH_USER_MODEL = "users.User"

# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/stable/howto/static-files/

STATICFILES_FINDERS = [
    "django.contrib.staticfiles.finders.FileSystemFinder",
    "django.contrib.staticfiles.finders.AppDirectoriesFinder",
]

STATICFILES_DIRS = [
    os.path.join(BASE_DIR, "static_compiled"),
]

STATIC_ROOT = os.path.join(BASE_DIR, "static")
STATIC_URL = "/static/"

MEDIA_ROOT = os.environ.get("MEDIA_ROOT", os.path.join(BASE_DIR, "media"))
MEDIA_URL = "/media/"

# Default storage settings, with the staticfiles storage updated.
# See https://docs.djangoproject.com/en/stable/ref/settings/#std-setting-STORAGES
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    # ManifestStaticFilesStorage is recommended in production, to prevent
    # outdated JavaScript / CSS assets being served from cache
    # (e.g. after a Wagtail upgrade).
    # See https://docs.djangoproject.com/en/stable/ref/contrib/staticfiles/#manifeststaticfilesstorage
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.ManifestStaticFilesStorage",
    },
    # Fichiers joints aux propositions du dictionnaire (audio, image) : jamais publics.
    # Sur disque : hors de MEDIA_ROOT servi ; en production : bucket privé (voir plus bas).
    "propositions": {
        "BACKEND": "kaloum24_v2.pulaar.stockage.StockagePropositionsLocal",
    },
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "database_cache",
    }
}


def get_first_env(*keys, default=None):
    """
    Return the first set environment variable (with a truthy value)
    """

    for key in keys:
        if val := os.getenv(key):
            return val

    return default


# Check for either DEFAULT_* (Divio) or AWS_* environment variables

# AWS_STORAGE_BUCKET_NAME: The name of the S3 bucket to use for storage.
AWS_STORAGE_BUCKET_NAME = get_first_env(
    "AWS_STORAGE_BUCKET_NAME", "DEFAULT_STORAGE_BUCKET"
)

# Only proceed if AWS_STORAGE_BUCKET_NAME is set
if AWS_STORAGE_BUCKET_NAME:
    # Add django-storages to the installed apps
    INSTALLED_APPS = INSTALLED_APPS + ["storages", "wagtail_storages"]

    # https://docs.djangoproject.com/en/stable/ref/settings/#std-setting-STORAGES
    STORAGES["default"]["BACKEND"] = "storages.backends.s3boto3.S3Boto3Storage"

    # AWS_ACCESS_KEY_ID: The access key ID for authenticating with AWS S3.
    AWS_ACCESS_KEY_ID = get_first_env(
        "AWS_ACCESS_KEY_ID", "DEFAULT_STORAGE_ACCESS_KEY_ID"
    )

    # AWS_SECRET_ACCESS_KEY: The secret access key for authenticating with AWS S3.
    AWS_SECRET_ACCESS_KEY = get_first_env(
        "AWS_SECRET_ACCESS_KEY", "DEFAULT_STORAGE_SECRET_ACCESS_KEY"
    )

    # We generally use this setting in the production to put the S3 bucket
    # behind a CDN using a custom domain, e.g. media.llamasavers.com.
    # https://django-storages.readthedocs.io/en/latest/backends/amazon-S3.html#cloudfront
    if custom_domain := get_first_env(
        "AWS_S3_CUSTOM_DOMAIN", "DEFAULT_STORAGE_CUSTOM_DOMAIN"
    ):
        AWS_S3_CUSTOM_DOMAIN = custom_domain

    # When signing URLs is facilitated, the region must be set, because the
    # global S3 endpoint does not seem to support that. Set this only if
    # necessary.
    if region_name := get_first_env("AWS_S3_REGION_NAME", "DEFAULT_STORAGE_REGION"):
        AWS_S3_REGION_NAME = region_name

    # Customize the endpoint, for non-AWS environments
    if endpoint_url := os.environ.get("AWS_S3_ENDPOINT_URL", None):
        AWS_S3_ENDPOINT_URL = endpoint_url

    # This settings lets you force using http or https protocol when generating
    # the URLs to the files. Set https as default.
    # https://github.com/jschneier/django-storages/blob/10d1929de5e0318dbd63d715db4bebc9a42257b5/storages/backends/s3boto3.py#L217
    AWS_S3_URL_PROTOCOL = os.environ.get("AWS_S3_URL_PROTOCOL", "https:")

    # Disables signing of the S3 objects' URLs. When set to True it
    # will append authorization querystring to each URL.
    AWS_QUERYSTRING_AUTH = False

    # Do not allow overriding files on S3 as per Wagtail docs recommendation:
    # https://docs.wagtail.io/en/stable/advanced_topics/deploying.html#cloud-storage
    # Not having this setting may have consequences in losing files.
    AWS_S3_FILE_OVERWRITE = False

    # Make uploaded files public. If this is not desirable, this should be changed to
    # "private" and protected using a bucket policy or wagtail-storages.
    AWS_DEFAULT_ACL = "public-read"

    # Limit how large a file can be spooled into memory before it's written to disk.
    AWS_S3_MAX_MEMORY_SIZE = 2 * 1024 * 1024  # 2MB

    # Propositions du dictionnaire : bucket PRIVÉ (Supabase, public=false), sans domaine public.
    # Les fichiers ne sont lus que par l'admin, à travers Django (aucune adresse publique).
    STORAGES["propositions"] = {
        "BACKEND": "storages.backends.s3boto3.S3Boto3Storage",
        "OPTIONS": {
            "bucket_name": os.environ.get("AWS_PROPOSITIONS_BUCKET", "propositions"),
            "custom_domain": None,
            "default_acl": None,
            "querystring_auth": True,
            "file_overwrite": False,
        },
    }

# Django sets a maximum of 1000 fields per form by default, but particularly complex page models
# can exceed this limit within Wagtail's page editor.
DATA_UPLOAD_MAX_NUMBER_FIELDS = 10_000


# Wagtail settings

WAGTAIL_SITE_NAME = "Kaloum24"

# Search
# https://docs.wagtail.org/en/stable/topics/search/backends.html
WAGTAILSEARCH_BACKENDS = {
    "default": {
        "BACKEND": "wagtail.search.backends.database",
    }
}

# Base URL to use when referring to full URLs within the Wagtail admin backend -
# e.g. in notification emails. Don't include '/admin' or a trailing slash
WAGTAILADMIN_BASE_URL = "http://example.com"
WAGTAILADMIN_NOTIFICATION_INCLUDE_SUPERUSERS = False

# Custom image model
# https://docs.wagtail.org/en/stable/advanced_topics/images/custom_image_model.html
WAGTAILIMAGES_IMAGE_MODEL = "images.CustomImage"
WAGTAILIMAGES_FEATURE_DETECTION_ENABLED = False

# Pagination
DEFAULT_PER_PAGE = 8

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        # Send logs with at least INFO level to the console.
        "console": {
            "level": "INFO",
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
    },
    "formatters": {
        "verbose": {
            "format": "[%(asctime)s][%(process)d][%(levelname)s][%(name)s] %(message)s"
        }
    },
    "loggers": {
        "kaloum24_v2": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        "wagtail": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        "django.request": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
        "django.security": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
    },
}

CACHE_CONTROL_S_MAXAGE = int(os.environ.get("CACHE_CONTROL_S_MAXAGE", 600))

CACHE_CONTROL_STALE_WHILE_REVALIDATE = int(
    os.environ.get("CACHE_CONTROL_STALE_WHILE_REVALIDATE", 30)
)

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")


# Galerie photos géolocalisées (app `galerie`)
# Tuiles OpenStreetMap : attribution visible, Referer envoyé, ni préchargement ni hors-ligne
# (https://operations.osmfoundation.org/policies/tiles/). À remplacer par un fournisseur
# dédié si le trafic grossit.
GALERIE_TUILES_URL = os.environ.get("GALERIE_TUILES_URL", "https://tile.openstreetmap.org/{z}/{x}/{y}.png")
GALERIE_TUILES_ATTRIBUTION = os.environ.get(
    "GALERIE_TUILES_ATTRIBUTION",
    '&copy; <a href="https://www.openstreetmap.org/copyright">contributeurs OpenStreetMap</a>',
)
GALERIE_CENTRE = {"lat": 9.5370, "lng": -13.6773}  # Conakry
# Carte de l'admin (wagtail-geo-widget) : centrée sur Conakry ; sans position, la carte reste
# fermée tant qu'on ne clique pas dans le champ (sinon le widget poserait Conakry par défaut).
GEO_WIDGET_DEFAULT_LOCATION = GALERIE_CENTRE
GEO_WIDGET_ZOOM = 13
GEO_WIDGET_EMPTY_LOCATION = True

# ---- Alertes aux lecteurs (Web Push) ----------------------------------------
# Sans les trois variables, rien n'est proposé aux lecteurs.
VAPID_PUBLIC_KEY = os.environ.get("VAPID_PUBLIC_KEY", "").strip()
VAPID_PRIVATE_KEY = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
VAPID_CONTACT = os.environ.get("VAPID_CONTACT", "").strip()  # « mailto:… »
ALERTES_PAR_JOUR = 1
ALERTES_EN_ARRIERE_PLAN = True

# ---- Chaîne WhatsApp (lien public officiel, facultatif) ----------------------
# Exemple : https://whatsapp.com/channel/<identifiant>
WHATSAPP_CHAINE_URL = os.environ.get("WHATSAPP_CHAINE_URL", "").strip()
