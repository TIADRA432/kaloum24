"""Galerie photos géolocalisées : une photo (image Wagtail) + sa position, son lieu, sa modération.

La position est stockée deux fois : `position` (texte « SRID=4326;POINT(lng lat) », lu et écrit
par la carte de l'admin) et `latitude`/`longitude` (colonnes numériques pour la carte publique),
recalculées à chaque enregistrement.
"""
import re
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.html import format_html
from modelcluster.contrib.taggit import ClusterTaggableManager
from modelcluster.fields import ParentalKey
from modelcluster.models import ClusterableModel
from taggit.models import TaggedItemBase
from wagtail.admin.panels import FieldPanel, MultiFieldPanel
from wagtail.contrib.routable_page.models import RoutablePageMixin, path
from wagtail.images import get_image_model_string
from wagtail.models import Page
from wagtailgeowidget.panels import LeafletPanel

POINT = re.compile(r"^SRID=4326;POINT\s?\((-?[0-9.]+(?:[eE][-+]?[0-9]+)?)\s(-?[0-9.]+(?:[eE][-+]?[0-9]+)?)\)$")


def texte_position(lat, lng):
    return f"SRID=4326;POINT({lng} {lat})" if lat is not None and lng is not None else ""


def lire_position(texte):
    """Texte du widget → (lat, lng) en Decimal, ou (None, None)."""
    m = POINT.match((texte or "").strip())
    if not m:
        return None, None
    lng, lat = float(m.group(1)), float(m.group(2))
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return None, None
    return _dec(lat, 6), _dec(lng, 6)


def _dec(valeur, chiffres):
    return Decimal(str(valeur)).quantize(Decimal(1).scaleb(-chiffres), rounding=ROUND_HALF_UP)


class PhotoGeoTag(TaggedItemBase):
    content_object = ParentalKey("galerie.PhotoGeo", related_name="tagged_items", on_delete=models.CASCADE)


class PhotoGeo(ClusterableModel):
    EN_ATTENTE, PUBLIEE, REJETEE = "en_attente", "publiee", "rejetee"
    STATUTS = [(EN_ATTENTE, "En attente de validation"), (PUBLIEE, "Publiée"), (REJETEE, "Rejetée")]

    REDACTION, CONTRIBUTION = "redaction", "contribution"
    ORIGINES = [(REDACTION, "Rédaction"), (CONTRIBUTION, "Contribution du public")]

    SOURCE_EXIF, SOURCE_CARTE, SOURCE_APPAREIL, SOURCE_REDACTION = "exif", "carte", "appareil", "redaction"
    SOURCES = [
        ("", "Aucune (à localiser)"),
        (SOURCE_EXIF, "Métadonnées de la photo (GPS)"),
        (SOURCE_CARTE, "Placée sur la carte par l'auteur"),
        (SOURCE_APPAREIL, "Position du téléphone au moment de l'envoi"),
        (SOURCE_REDACTION, "Placée ou corrigée par la rédaction"),
    ]

    LICENCES = [
        ("cc-by-4.0", "CC BY 4.0 (réutilisation libre avec crédit)"),
        ("cc-by-sa-4.0", "CC BY-SA 4.0 (réutilisation libre avec crédit, même licence)"),
        ("kaloum24", "Tous droits réservés : publication sur Kaloum24 uniquement"),
    ]
    LICENCES_COURTES = {"cc-by-4.0": "CC BY 4.0", "cc-by-sa-4.0": "CC BY-SA 4.0", "kaloum24": "Tous droits réservés"}

    image = models.OneToOneField(
        get_image_model_string(), on_delete=models.CASCADE, related_name="photo_geo", verbose_name="image"
    )
    titre = models.CharField("titre", max_length=140, blank=True, help_text="Obligatoire pour publier.")
    description = models.TextField("description courte", max_length=600, blank=True)
    nom_lieu = models.CharField("lieu", max_length=140, blank=True, help_text="Quartier, ville, lieu-dit.")
    tags = ClusterTaggableManager("mots-clés", through=PhotoGeoTag, blank=True)

    position = models.CharField(
        "position sur la carte", max_length=80, blank=True,
        help_text="Cliquer dans le champ pour ouvrir la carte, puis cliquer ou déplacer le repère.",
    )
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True, editable=False)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True, editable=False)
    position_approx = models.BooleanField(
        "position arrondie (~100 m)", default=False, editable=False,
        help_text="Demandé par l'auteur : la position exacte n'a pas été conservée.",
    )
    precision_m = models.FloatField("précision GPS (m)", null=True, blank=True, editable=False)
    source_position = models.CharField("origine de la position", max_length=12, choices=SOURCES, blank=True)
    prise_le = models.DateTimeField("prise le", null=True, blank=True)

    statut = models.CharField("statut", max_length=12, choices=STATUTS, default=EN_ATTENTE, db_index=True)
    origine = models.CharField("origine", max_length=12, choices=ORIGINES, default=REDACTION)
    credit = models.CharField("crédit", max_length=120, blank=True, help_text="Nom affiché sous la photo.")
    licence = models.CharField("licence", max_length=16, choices=LICENCES, default="cc-by-4.0")
    contact = models.EmailField("contact de l'auteur", blank=True, help_text="Jamais publié.")
    auteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="photos_galerie",
        editable=False,
    )
    code_suivi = models.CharField(
        "code de suivi",
        max_length=20,
        unique=True,
        null=True,
        blank=True,
        editable=False,
    )
    nb_signalements = models.PositiveIntegerField("signalements", default=0, editable=False)
    empreinte = models.CharField(max_length=64, null=True, blank=True, unique=True, editable=False)

    cree_le = models.DateTimeField("reçue le", auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    panels = [
        MultiFieldPanel(
            [FieldPanel("image"), FieldPanel("titre"), FieldPanel("description"), FieldPanel("tags")],
            heading="Photo",
        ),
        MultiFieldPanel(
            [FieldPanel("nom_lieu"), LeafletPanel("position", zoom=15), FieldPanel("prise_le")],
            heading="Lieu et date",
        ),
        MultiFieldPanel([FieldPanel("credit"), FieldPanel("licence")], heading="Droits"),
        MultiFieldPanel(
            [
                FieldPanel("statut"),
                FieldPanel("origine", read_only=True),
                FieldPanel("source_position", read_only=True),
                FieldPanel("contact", read_only=True),
            ],
            heading="Modération",
        ),
    ]

    class Meta:
        verbose_name = "photo géolocalisée"
        verbose_name_plural = "photos géolocalisées"
        ordering = ["-cree_le"]
        indexes = [models.Index(fields=["statut", "latitude", "longitude"], name="galerie_statut_pos_idx")]

    def __str__(self):
        return self.titre or f"Photo n° {self.pk} (sans titre)"

    # --- position -----------------------------------------------------------
    def definir_position(self, lat, lng, source, approx=False):
        """Pose la position depuis le code (import, contribution) sans la compter comme une correction."""
        if lat is None or lng is None:
            self.position, self.source_position = "", ""
        else:
            chiffres = 3 if approx else 6
            lat, lng = _dec(lat, chiffres), _dec(lng, chiffres)
            self.position, self.source_position, self.position_approx = texte_position(lat, lng), source, approx
        self._position_auto = True

    def save(self, *args, **kwargs):
        ancienne = (self.latitude, self.longitude)
        self.latitude, self.longitude = lire_position(self.position)
        if self.latitude is None:
            self.position = ""
            self.source_position = ""
        elif not getattr(self, "_position_auto", False) and ancienne != (self.latitude, self.longitude):
            # Point posé ou déplacé dans l'admin.
            self.source_position = self.SOURCE_REDACTION
            self.position_approx = False
        self._position_auto = False
        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = {*kwargs["update_fields"], "latitude", "longitude", "source_position",
                                       "position", "position_approx", "modifie_le"}
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        if self.statut == self.PUBLIEE and not self.titre.strip():
            raise ValidationError({"titre": "Ajoute un titre avant de publier la photo."})
        if self.statut == self.PUBLIEE and not self.credit.strip():
            raise ValidationError({"credit": "Indique le crédit (auteur) avant de publier la photo."})

    @property
    def a_position(self):
        return self.latitude is not None and self.longitude is not None

    @property
    def licence_courte(self):
        return self.LICENCES_COURTES.get(self.licence, self.licence)

    def apercu_admin(self):
        from .traitement import VIGNETTE

        try:
            r = self.image.get_rendition(VIGNETTE)
        except Exception:
            return "—"
        return format_html('<img src="{}" width="96" height="72" alt="" style="object-fit:cover;border-radius:3px">',
                           r.url)

    apercu_admin.short_description = "Photo"


class GaleriePage(RoutablePageMixin, Page):
    """Page publique unique : carte + galerie (/galerie/), données (geojson/), contribution."""

    introduction = models.TextField("introduction", blank=True, max_length=600)

    content_panels = Page.content_panels + [FieldPanel("introduction")]
    parent_page_types = ["home.HomePage"]
    subpage_types = []
    max_count = 1
    template = "galerie/galerie_page.html"

    class Meta:
        verbose_name = "page carte et galerie photos"

    @path("")
    def accueil(self, request):
        from . import vues

        return vues.accueil(self, request)

    @path("geojson/")
    def geojson(self, request):
        from . import vues

        return vues.geojson(self, request)

    @path("contribuer/")
    def contribuer(self, request):
        from . import vues

        return vues.contribuer(self, request)

    @path("signaler/<int:photo_id>/")
    def signaler(self, request, photo_id):
        from . import vues

        return vues.signaler(self, request, photo_id)
