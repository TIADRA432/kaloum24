"""Modèles du Lot O1 : versions SemVer, journal des changements et roadmap.

Règles strictes :
- Aucune donnée privée (sauvegarde, rollback, plan d'intervention, URL Confluence, notes
  techniques privées) n'est jamais exposée dans les vues publiques.
- Les changements sont identifiés par `OBSERVATOIRE_CHANGE_PREFIX` (défaut : `K24-CHANGE`).
"""
import re
from datetime import timedelta

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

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

STATUTS_SERVICE = [
    ("operationnel", "Opérationnel"),
    ("degrade", "Dégradé"),
    ("indisponible", "Indisponible"),
    ("maintenance", "Maintenance"),
    ("non_surveille", "Non surveillé"),
]

GRAVITES_INCIDENT = [
    ("mineur", "Mineur"),
    ("majeur", "Majeur"),
    ("critique", "Critique"),
]

STATUTS_INCIDENT = [
    ("en_cours", "En cours"),
    ("identifie", "Identifié"),
    ("surveille", "Sous surveillance"),
    ("resolu", "Résolu"),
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


class ComposantService(models.Model):
    """Composant surveillé de la plateforme (jamais 'Opérationnel' sans sonde réelle récente)."""

    slug = models.SlugField(max_length=64, unique=True)
    nom = models.CharField("Nom du composant", max_length=120)
    groupe = models.CharField("Groupe", max_length=64, blank=True)
    description = models.CharField("Description", max_length=240, blank=True)
    statut_courant = models.CharField(
        "Statut courant",
        max_length=20,
        choices=STATUTS_SERVICE,
        default="non_surveille",
    )
    est_surveille = models.BooleanField("Activement surveillé", default=False)
    visibilite_publique = models.BooleanField("Affiché publiquement", default=True)
    ordre = models.PositiveIntegerField("Ordre d'affichage", default=100)
    derniere_sonde_le = models.DateTimeField("Dernière vérification", null=True, blank=True)
    derniere_latence_ms = models.PositiveIntegerField("Dernière latence (ms)", null=True, blank=True)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Composant de service"
        verbose_name_plural = "Composants de service"
        ordering = ["ordre", "id"]

    def __str__(self) -> str:
        return f"{self.nom} ({self.libelle_statut_effectif()})"

    def statut_effectif(self, delai_max_heures: int = 24) -> str:
        if self.statut_courant == "maintenance":
            return "maintenance"
        if not self.est_surveille or self.derniere_sonde_le is None:
            return "non_surveille"
        if self.statut_courant == "operationnel":
            if (timezone.now() - self.derniere_sonde_le) > timedelta(hours=delai_max_heures):
                return "non_surveille"
        return self.statut_courant

    def libelle_statut_effectif(self) -> str:
        return dict(STATUTS_SERVICE).get(self.statut_effectif(), "Non surveillé")


class SondeService(models.Model):
    """Mesure unitaire réelle produite par verifier_services."""

    composant = models.ForeignKey(
        ComposantService,
        on_delete=models.CASCADE,
        related_name="sondes",
        verbose_name="Composant",
    )
    verifie_le = models.DateTimeField("Vérifié le", default=timezone.now, db_index=True)
    statut = models.CharField("Statut", max_length=20, choices=STATUTS_SERVICE)
    latence_ms = models.PositiveIntegerField("Latence (ms)", null=True, blank=True)
    code_http = models.PositiveSmallIntegerField("Code HTTP", null=True, blank=True)
    message_court = models.CharField("Message neutre", max_length=200, blank=True)

    class Meta:
        verbose_name = "Sonde de service"
        verbose_name_plural = "Sondes de service"
        ordering = ["-verifie_le", "-id"]

    def __str__(self) -> str:
        return f"{self.composant.slug} — {self.statut} ({self.verifie_le:%Y-%m-%d %H:%M})"


class IncidentService(models.Model):
    """Incident technique (postmortem_prive strictement confiné au cockpit interne)."""

    composant = models.ForeignKey(
        ComposantService,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="incidents",
        verbose_name="Composant concerné",
    )
    titre = models.CharField("Titre de l'incident", max_length=180)
    gravite = models.CharField("Gravité", max_length=16, choices=GRAVITES_INCIDENT, default="mineur")
    statut = models.CharField("Statut", max_length=20, choices=STATUTS_INCIDENT, default="en_cours")
    visibilite = models.CharField("Visibilité", max_length=20, choices=VISIBILITES, default="interne")
    debut_le = models.DateTimeField("Début", default=timezone.now)
    resolu_le = models.DateTimeField("Résolu le", null=True, blank=True)
    resume_public = models.TextField("Résumé public", blank=True)
    postmortem_prive = models.TextField("Post-mortem interne (privé)", blank=True)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Incident de service"
        verbose_name_plural = "Incidents de service"
        ordering = ["-debut_le", "-id"]

    def __str__(self) -> str:
        return f"[{self.get_statut_display()}] {self.titre}"

    @property
    def duree_minutes(self):
        if self.resolu_le and self.debut_le:
            return max(0, int((self.resolu_le - self.debut_le).total_seconds() // 60))
        return None
