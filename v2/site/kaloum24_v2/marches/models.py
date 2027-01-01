"""Modèles de l'observatoire des appels d'offres et marchés publics (Sprint M1)."""
from django.db import models
from django.utils import timezone

TYPES_SOURCE = [
    ("institution_nationale", "Institution nationale"),
    ("bailleur_international", "Bailleur international"),
    ("redaction", "Saisie rédactionnelle"),
]

TYPES_AVIS = [
    ("aao", "Appel d'offres ouvert"),
    ("aao_intl", "Appel d'offres international"),
    ("aao_restreint", "Appel d'offres restreint"),
    ("ami", "Manifestation d'intérêt (AMI)"),
    ("attribution", "Attribution de marché"),
    ("plan_passation", "Plan de passation"),
    ("autre", "Autre avis"),
]

CATEGORIES_MARCHE = [
    ("travaux", "Travaux"),
    ("fournitures", "Fournitures"),
    ("services", "Services"),
    ("consultants", "Consultants"),
    ("non_precise", "Non précisé"),
]

CODES_TYPE_AVIS = {code for code, _ in TYPES_AVIS}
CODES_CATEGORIE_MARCHE = {code for code, _ in CATEGORIES_MARCHE}


class SourceMarche(models.Model):
    """Source officielle ou rédactionnelle d'avis de marchés publics."""

    code = models.SlugField("code", max_length=60, unique=True)
    nom = models.CharField("nom", max_length=180)
    type_source = models.CharField("type de source", max_length=32, choices=TYPES_SOURCE)
    url_site = models.URLField("site officiel")
    url_api = models.URLField("endpoint API public", blank=True)
    pays = models.CharField("pays (ISO 3)", max_length=8, default="GIN")
    actif = models.BooleanField("active", default=True)
    note_licence = models.CharField("note / provenance", max_length=300, blank=True)
    derniere_collecte = models.DateTimeField("dernière collecte", null=True, blank=True)
    derniere_erreur = models.CharField("dernière erreur", max_length=240, blank=True)

    class Meta:
        ordering = ["nom"]
        verbose_name = "source de marchés publics"
        verbose_name_plural = "sources de marchés publics"

    def __str__(self):
        return self.nom


class AvisMarche(models.Model):
    """Avis officiel d'appel d'offres, AMI, attribution ou plan de passation."""

    source = models.ForeignKey(
        SourceMarche,
        on_delete=models.PROTECT,
        related_name="avis",
        verbose_name="source",
    )
    identifiant_externe = models.CharField("identifiant externe", max_length=120, db_index=True)
    reference = models.CharField("référence", max_length=160, blank=True)
    titre = models.CharField("titre", max_length=350)
    resume = models.TextField("résumé", blank=True)
    type_avis = models.CharField(
        "type d'avis", max_length=24, choices=TYPES_AVIS, default="aao", db_index=True
    )
    categorie_marche = models.CharField(
        "catégorie", max_length=24, choices=CATEGORIES_MARCHE, default="non_precise", db_index=True
    )
    autorite_contractante = models.CharField("autorité / projet", max_length=220, blank=True)
    pays = models.CharField("pays (ISO 3)", max_length=8, default="GIN", db_index=True)
    methode = models.CharField("procédure / méthode", max_length=80, blank=True)
    date_publication = models.DateField("date de publication", db_index=True)
    date_cloture = models.DateField("date de clôture", null=True, blank=True, db_index=True)
    url_officielle = models.URLField("lien officiel", max_length=600)
    langue = models.CharField("langue", max_length=8, default="fr")
    visible = models.BooleanField("visible", default=True, db_index=True)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date_publication", "-pk"]
        unique_together = (("source", "identifiant_externe"),)
        verbose_name = "avis de marché public"
        verbose_name_plural = "avis de marchés publics"

    def __str__(self):
        return f"{self.titre[:90]} ({self.source.code})"

    @property
    def est_clos(self) -> bool:
        return bool(self.date_cloture and self.date_cloture < timezone.localdate())

    @property
    def est_ouvert(self) -> bool:
        return self.type_avis not in ("attribution", "plan_passation") and not self.est_clos
