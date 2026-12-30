"""Modèles du Lot O1 : versions SemVer, journal des changements et roadmap.

Règles strictes :
- Aucune donnée privée (sauvegarde, rollback, plan d'intervention, URL Confluence, notes
  techniques privées) n'est jamais exposée dans les vues publiques.
- Les changements sont identifiés par `OBSERVATOIRE_CHANGE_PREFIX` (défaut : `K24-CHANGE`).
"""
import re

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.urls import reverse

VISIBILITES = [
    ("brouillon", "Brouillon"),
    ("interne", "Interne uniquement"),
    ("public", "Public"),
]

STATUTS_DEPLOIEMENT = [
    ("brouillon", "Brouillon"),
    ("pre_prod", "Pré-production"),
    ("deploye", "Déployé"),
    ("rollback", "Annulé / Rollback"),
]

CATEGORIES_CHANGEMENT = [
    ("fonctionnalites", "Fonctionnalités"),
    ("ux_ui", "Interface & UX"),
    ("performance", "Performance"),
    ("securite", "Sécurité"),
    ("seo", "SEO"),
    ("infrastructure", "Infrastructure"),
    ("maintenance", "Maintenance"),
    ("corrections", "Corrections"),
    ("automatisations", "Automatisations"),
    ("integrations", "Intégrations"),
]

CATEGORIES_AMELIORATIONS = (
    "ux_ui",
    "performance",
    "seo",
    "infrastructure",
    "automatisations",
    "integrations",
    "maintenance",
    "securite",
)

STATUTS_CHANGEMENT = [
    ("propose", "Proposé"),
    ("en_cours", "En cours"),
    ("valide", "Validé"),
    ("deploye", "Déployé"),
    ("annule", "Annulé"),
]

STATUTS_ROADMAP = [
    ("idee", "Idée"),
    ("a_etudier", "À étudier"),
    ("planifie", "Planifié"),
    ("en_developpement", "En développement"),
    ("en_test", "En test"),
    ("pret_publication", "Prêt pour publication"),
    ("deploye", "Déployé"),
    ("reporte", "Reporté"),
]

PRIORITES_ROADMAP = [
    ("haute", "Haute"),
    ("moyenne", "Moyenne"),
    ("basse", "Basse"),
]

SEMVER_VALIDATOR = RegexValidator(
    regex=r"^\d+\.\d+\.\d+$",
    message="Utiliser le format sémantique MAJOR.MINOR.PATCH (ex. 1.5.0).",
)


def cle_semver(numero: str) -> tuple[int, int, int]:
    """Clé numérique permettant de trier correctement 1.10.0 > 1.2.0."""
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)$", (numero or "").strip())
    if not m:
        return (0, 0, 0)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def prochain_code_changement() -> str:
    """Génère le prochain code séquentiel unique (<PREFIX>-001, <PREFIX>-002…)."""
    prefixe = (getattr(settings, "OBSERVATOIRE_CHANGE_PREFIX", "K24-CHANGE") or "K24-CHANGE").strip()
    motif = re.compile(rf"^{re.escape(prefixe)}-(\d+)$")
    max_num = 0
    for existant in EntreeChangement.objects.filter(code__startswith=f"{prefixe}-").values_list("code", flat=True):
        m = motif.match(existant or "")
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f"{prefixe}-{max_num + 1:03d}"


class VersionPlateforme(models.Model):
    """Version sémantique (MAJOR.MINOR.PATCH) de Kaloum24 Winndere."""

    numero = models.CharField(
        "Numéro SemVer",
        max_length=32,
        unique=True,
        validators=[SEMVER_VALIDATOR],
    )
    titre = models.CharField("Titre de la mise à jour", max_length=180)
    date_publication = models.DateField("Date de publication")
    statut_deploiement = models.CharField(
        "Statut du déploiement",
        max_length=20,
        choices=STATUTS_DEPLOIEMENT,
        default="brouillon",
    )
    visibilite = models.CharField(
        "Visibilité",
        max_length=20,
        choices=VISIBILITES,
        default="brouillon",
    )
    commit_sha = models.CharField("Commit Git", max_length=64, blank=True)
    resume_public = models.TextField("Résumé public", blank=True)
    impact_utilisateur = models.TextField("Impact utilisateur", blank=True)
    notes_techniques_privees = models.TextField("Notes techniques privées", blank=True)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Version de la plateforme"
        verbose_name_plural = "Versions de la plateforme"
        ordering = ["-date_publication", "-id"]

    def __str__(self) -> str:
        return f"v{self.numero} — {self.titre}"

    def cle_semver(self) -> tuple[int, int, int]:
        return cle_semver(self.numero)

    def get_absolute_url(self) -> str:
        return reverse("observatoire:version_detail", kwargs={"numero": self.numero})

    @property
    def commit_court(self) -> str:
        return (self.commit_sha or "")[:7]


class EntreeChangement(models.Model):
    """Entrée unitaire du journal des modifications (K24-CHANGE-XXX)."""

    code = models.CharField("Identifiant", max_length=32, unique=True, blank=True)
    version = models.ForeignKey(
        VersionPlateforme,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="changements",
        verbose_name="Version concernée",
    )
    categorie = models.CharField(
        "Catégorie",
        max_length=24,
        choices=CATEGORIES_CHANGEMENT,
        default="fonctionnalites",
    )
    statut = models.CharField(
        "Statut",
        max_length=20,
        choices=STATUTS_CHANGEMENT,
        default="propose",
    )
    visibilite = models.CharField(
        "Visibilité",
        max_length=20,
        choices=VISIBILITES,
        default="brouillon",
    )
    responsable = models.CharField("Responsable", max_length=120, blank=True)
    date_changement = models.DateField("Date")
    description_courte = models.CharField("Description courte", max_length=240)
    probleme_initial = models.TextField("Problème initial", blank=True)
    solution_apportee = models.TextField("Solution apportée", blank=True)
    resultat_attendu = models.TextField("Résultat attendu", blank=True)
    resultat_constate = models.TextField("Résultat constaté", blank=True)
    # Champs de traçabilité strictement privés (jamais affichés dans les vues publiques)
    sauvegarde_ref = models.CharField("Référence sauvegarde (privé)", max_length=200, blank=True)
    plan_intervention = models.TextField("Plan d'intervention (privé)", blank=True)
    procedure_rollback = models.TextField("Procédure de rollback (privé)", blank=True)
    url_confluence = models.URLField("Documentation Confluence (privé)", blank=True)
    ticket_ref = models.CharField("Référence ticket / PR", max_length=80, blank=True)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Entrée de changement"
        verbose_name_plural = "Journal des changements"
        ordering = ["-date_changement", "-id"]

    def __str__(self) -> str:
        return f"{self.code} — {self.description_courte}"

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = prochain_code_changement()
        super().save(*args, **kwargs)


class ElementRoadmap(models.Model):
    """Élément de feuille de route (ne jamais présenter un élément planifié comme disponible)."""

    slug = models.SlugField(max_length=120, unique=True)
    titre = models.CharField("Titre", max_length=180)
    description = models.TextField("Description", blank=True)
    statut = models.CharField(
        "Statut",
        max_length=24,
        choices=STATUTS_ROADMAP,
        default="idee",
    )
    priorite = models.CharField(
        "Priorité",
        max_length=16,
        choices=PRIORITES_ROADMAP,
        default="moyenne",
    )
    categorie = models.CharField(
        "Catégorie",
        max_length=24,
        choices=CATEGORIES_CHANGEMENT,
        default="fonctionnalites",
    )
    version_cible = models.ForeignKey(
        VersionPlateforme,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="elements_roadmap",
        verbose_name="Version cible",
    )
    visibilite = models.CharField(
        "Visibilité",
        max_length=20,
        choices=VISIBILITES,
        default="interne",
    )
    ordre = models.PositiveIntegerField("Ordre d'affichage", default=100)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Élément de roadmap"
        verbose_name_plural = "Roadmap"
        ordering = ["ordre", "id"]

    def __str__(self) -> str:
        return f"{self.titre} ({self.get_statut_display()})"
