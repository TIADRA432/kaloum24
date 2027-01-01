"""Modèles des signalements citoyens sur carte (Sprint P4).

Garde-fous intégrés :
- Catégories strictement utilitaires (carburant, électricité EDG, circulation, eau SEG).
- Expiration automatique courte selon la catégorie (3 h à 12 h).
- Coordonnées arrondies à 3 décimales (~110 m) pour éviter tout ciblage individuel ou commercial.
- Recoupement citoyen (2 témoins) et auto-masquage sur résolutions/abus (3 retours).
"""
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from kaloum24_v2.utils.suivi import nouveau_code_suivi

from .zones import CHOIX_ZONES, ZONES_PAR_CODE, arrondir_coord

CATEGORIES_TERRAIN = [
    ("carburant", "Carburant / Station"),
    ("electricite", "Électricité (EDG)"),
    ("circulation", "Circulation / Route"),
    ("eau", "Eau courante (SEG)"),
]
CODES_CATEGORIE = {code for code, _ in CATEGORIES_TERRAIN}

DUREES_HEURES = {
    "carburant": 4,
    "electricite": 8,
    "circulation": 3,
    "eau": 12,
}

SOUS_ETATS_PAR_CATEGORIE = {
    "carburant": [
        ("file_attente", "File d'attente longue"),
        ("penurie", "Station sans carburant / fermée"),
        ("disponible", "Carburant disponible sans attente"),
    ],
    "electricite": [
        ("coupure", "Coupure EDG en cours"),
        ("delestage", "Tension instable / délestage"),
        ("retabli", "Courant rétabli"),
    ],
    "circulation": [
        ("embouteillage", "Embouteillage dense"),
        ("route_bloquee", "Route coupée / inondée / travaux"),
        ("fluide", "Trafic redevenu fluide"),
    ],
    "eau": [
        ("coupure_eau", "Coupure d'eau SEG"),
        ("faible_pression", "Faible pression"),
        ("eau_retablie", "Eau rétablie"),
    ],
}

SOUS_ETATS_TERRAIN = [
    item for items in SOUS_ETATS_PAR_CATEGORIE.values() for item in items
]
CODES_SOUS_ETAT_PAR_CATEGORIE = {
    cat: {code for code, _ in items}
    for cat, items in SOUS_ETATS_PAR_CATEGORIE.items()
}

CODES_ICONE_CATEGORIE = {
    "carburant": "C",
    "electricite": "E",
    "circulation": "T",
    "eau": "O",
}

STATUTS_SIGNALEMENT = [
    ("actif", "Actif"),
    ("resolu", "Résolu"),
    ("en_examen", "En examen (modération)"),
    ("rejete", "Rejeté"),
]

TYPES_VOTE = [
    ("confirmer", "Confirmer"),
    ("resolu", "Résolu"),
    ("abus", "Signaler un abus"),
]

SEUIL_RECOUPEMENT = 2
SEUIL_RESOLUTION_AUTO = 3
SEUIL_ABUS_AUTO = 3


class SignalementTerrainQuerySet(models.QuerySet):
    def visibles_en_cours(self, maintenant=None):
        ref = maintenant or timezone.now()
        return self.filter(statut="actif", expire_le__gt=ref)

    def expires(self, maintenant=None):
        ref = maintenant or timezone.now()
        return self.filter(statut="actif", expire_le__lte=ref)


class SignalementTerrain(models.Model):
    """Signalement utilitaire citoyen à durée de vie courte."""

    categorie = models.CharField("catégorie", max_length=20, choices=CATEGORIES_TERRAIN, db_index=True)
    sous_etat = models.CharField("situation", max_length=30, choices=SOUS_ETATS_TERRAIN)
    zone = models.CharField("commune / ville", max_length=40, choices=CHOIX_ZONES, db_index=True)
    repere = models.CharField("repère / quartier / axe", max_length=120)
    details = models.CharField("précision factuelle", max_length=240, blank=True)

    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)

    statut = models.CharField(
        "statut",
        max_length=16,
        choices=STATUTS_SIGNALEMENT,
        default="actif",
        db_index=True,
    )
    nb_confirmations = models.PositiveIntegerField("confirmations", default=1)
    nb_resolutions = models.PositiveIntegerField("retours résolu", default=0)
    nb_abus = models.PositiveIntegerField("signalements d'abus", default=0)

    auteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="signalements_terrain",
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
    ip_hash = models.CharField(max_length=32, blank=True, editable=False)
    note_moderation = models.CharField("note de modération", max_length=240, blank=True)

    cree_le = models.DateTimeField("signalé le", auto_now_add=True, db_index=True)
    expire_le = models.DateTimeField("expire le", db_index=True)
    modifie_le = models.DateTimeField("modifié le", auto_now=True)

    objects = SignalementTerrainQuerySet.as_manager()

    class Meta:
        verbose_name = "signalement terrain"
        verbose_name_plural = "signalements terrain"
        ordering = ["-cree_le"]
        indexes = [
            models.Index(fields=["statut", "expire_le"], name="terrain_statut_expire_idx"),
            models.Index(fields=["categorie", "statut", "expire_le"], name="terrain_cat_statut_exp_idx"),
        ]

    def __str__(self):
        return f"{self.get_categorie_display()} — {self.repere} ({self.nom_zone})"

    def save(self, *args, **kwargs):
        if self.latitude is not None:
            self.latitude = arrondir_coord(Decimal(str(self.latitude)))
        if self.longitude is not None:
            self.longitude = arrondir_coord(Decimal(str(self.longitude)))
        if self.expire_le is None:
            base = self.cree_le or timezone.now()
            heures = DUREES_HEURES.get(self.categorie, 4)
            self.expire_le = base + timedelta(hours=heures)
        if not self.code_suivi:
            self.code_suivi = nouveau_code_suivi()
        super().save(*args, **kwargs)

    @property
    def est_expire(self) -> bool:
        return timezone.now() >= self.expire_le

    @property
    def est_visible_public(self) -> bool:
        return self.statut == "actif" and not self.est_expire

    @property
    def est_recoupe(self) -> bool:
        return self.nb_confirmations >= SEUIL_RECOUPEMENT

    @property
    def libelle_confiance(self) -> str:
        if self.est_recoupe:
            return f"Recoupé ({self.nb_confirmations} témoins)"
        return "Isolé (1 témoin)"

    @property
    def statut_public_suivi(self) -> str:
        if self.statut == "actif" and self.est_expire:
            return "Expiré"
        return self.get_statut_display()

    @property
    def minutes_restantes(self) -> int:
        delta = (self.expire_le - timezone.now()).total_seconds()
        return max(0, int(delta // 60))

    @property
    def libelle_expiration(self) -> str:
        minutes = self.minutes_restantes
        if minutes <= 0:
            return "Expiré"
        heures, reste = divmod(minutes, 60)
        if heures and reste:
            return f"Expire dans {heures} h {reste:02d}"
        if heures:
            return f"Expire dans {heures} h"
        return f"Expire dans {reste} min"

    @property
    def nom_zone(self) -> str:
        zone = ZONES_PAR_CODE.get(self.zone)
        return zone[1] if zone else self.zone

    @property
    def code_icone(self) -> str:
        return CODES_ICONE_CATEGORIE.get(self.categorie, "S")

    def vers_feature_geojson(self) -> dict:
        """Sérialisation publique strictement dépourvue de données personnelles."""
        return {
            "type": "Feature",
            "id": self.pk,
            "geometry": {
                "type": "Point",
                "coordinates": [float(self.longitude), float(self.latitude)],
            },
            "properties": {
                "categorie": self.categorie,
                "categorie_libelle": self.get_categorie_display(),
                "code_icone": self.code_icone,
                "sous_etat": self.sous_etat,
                "sous_etat_libelle": self.get_sous_etat_display(),
                "zone": self.zone,
                "nom_zone": self.nom_zone,
                "repere": self.repere,
                "details": self.details,
                "nb_confirmations": self.nb_confirmations,
                "est_recoupe": self.est_recoupe,
                "libelle_confiance": self.libelle_confiance,
                "cree_le": self.cree_le.isoformat() if self.cree_le else "",
                "expire_le": self.expire_le.isoformat() if self.expire_le else "",
                "minutes_restantes": self.minutes_restantes,
                "libelle_expiration": self.libelle_expiration,
            },
        }


class VoteSignalementTerrain(models.Model):
    """Retour citoyen (confirmation, résolution ou abus) limité à 1 par IP et par type."""

    signalement = models.ForeignKey(
        SignalementTerrain,
        on_delete=models.CASCADE,
        related_name="votes",
    )
    type_vote = models.CharField("type", max_length=16, choices=TYPES_VOTE)
    ip_hash = models.CharField(max_length=32)
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "retour sur signalement terrain"
        verbose_name_plural = "retours sur signalements terrain"
        constraints = [
            models.UniqueConstraint(
                fields=["signalement", "type_vote", "ip_hash"],
                name="terrain_vote_unique",
            ),
        ]

    def __str__(self):
        return f"{self.get_type_vote_display()} #{self.signalement_id}"
