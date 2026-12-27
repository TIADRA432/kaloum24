"""Modèle de données multivariétés et gouvernance linguistique — Pulaar Pandialectal.

Architecture cloisonnée en 6 domaines logiques (compatibles SQLite en test et PostgreSQL 17 /
Supabase RLS en production via préfixes explicites de tables `pdl_<domaine>_*`) :
  1. `pdl_gov_*`   : Gouvernance, sources, licences, contributeurs, consentements FPIC,
                     validations à 7 statuts, historique SemVer et tombstones de retrait.
  2. `pdl_ling_*`  : Variétés ISO 639-3 dynamiques (zéro enum figé), régions, classes nominales,
                     règles morphologiques/mutations, formes lexicales, variantes orthographiques,
                     formes grammaticales, traductions et alignements inter-variétés.
  3. `pdl_media_*` : Locuteurs, enregistrements audio contrôlés (LUFS/FPIC), transcriptions
                     alignées mot à mot et packs hors ligne signés SHA-256.
  4. `pdl_ped_*`   : Parcours, 5 niveaux (Pré-A1 et B1+ marqués paliers opérationnels),
                     unités, concepts à 7 granularités, leçons, exercices et arbre culturel
                     verrouillé par maîtrise linguistique réelle (jamais par XP).
  5. `pdl_prog_*`  : Profils apprenants, cartes FSRS v5 cloisonnées par (concept, variété)
                     et journal idempotent de synchronisation hors ligne.
  6. `pdl_telem_*` : Événements analytiques pseudonymisés sans aucune clé vers l'identité civile.
"""
from __future__ import annotations

import re
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models, transaction
from django.utils import timezone

from .core.orthography import cle_recherche_tolerante, normaliser_pulaar
from .core.telemetry import TelemetryValidationError, valider_evenement_telemetrie

ISO3_VALIDATOR = RegexValidator(r"^[a-z]{3}$", "Code ISO 639-3 attendu (3 lettres minuscules : fuc, fuf, ffm, fub…).")
SEMVER_VALIDATOR = RegexValidator(r"^[0-9]+\.[0-9]+\.[0-9]+$", "Version SemVer attendue (ex. 1.0.0).")


class ValidationStatus(models.TextChoices):
    """Les 7 statuts réglementaires distincts exigés par la gouvernance (§3.3)."""

    DRAFT = "draft", "Brouillon"
    IN_REVIEW = "in_review", "En cours de vérification"
    NATIVE_REVIEWED = "native_reviewed", "Relu par un locuteur natif"
    COMMITTEE_VALIDATED = "committee_validated", "Validé par un comité linguistique"
    APPROVED_FOR_PUBLICATION = "approved_for_publication", "Validé pour publication"
    PUBLISHED = "published", "Publié"
    ARCHIVED_OR_WITHDRAWN = "archived_or_withdrawn", "Retiré ou archivé"


class CulturalValidationStatus(models.TextChoices):
    NOT_APPLICABLE = "not_applicable", "Non applicable"
    PENDING = "pending", "En attente de validation culturelle"
    ELDER_VALIDATED = "elder_validated", "Validé par un référent culturel / ancien"
    REJECTED = "rejected", "Refusé (contenu sensible ou inexact)"


class AttributionMode(models.TextChoices):
    NAMED = "named", "Attribution nominative"
    PSEUDONYM = "pseudonym", "Pseudonyme choisi"
    COMMUNITY_COLLECTIVE = "community_collective", "Attribution collective communautaire"
    ANONYMOUS_BY_REQUEST = "anonymous_by_request", "Anonyme à la demande du déposant"


class UiLanguage(models.TextChoices):
    FR = "fr", "Français"
    EN = "en", "English"
    WO = "wo", "Wolof"
    FUC = "fuc", "Pulaar"


class PedagogicalLevelCode(models.TextChoices):
    PRE_A1 = "PRE_A1", "Niveau 1 : Pré-A1 / initiation (palier opérationnel)"
    A1 = "A1", "Niveau 2 : A1 (CECRL)"
    A2 = "A2", "Niveau 3 : A2 (CECRL)"
    B1 = "B1", "Niveau 4 : B1 (CECRL)"
    B1_PLUS = "B1_PLUS", "Niveau 5 : B1+ / approfondissement (palier opérationnel)"


class TargetCompetency(models.TextChoices):
    LISTENING = "listening", "Compréhension orale"
    SPEAKING = "speaking", "Expression orale"
    READING = "reading", "Compréhension écrite"
    WRITING = "writing", "Expression écrite"
    GRAMMAR_MORPHOLOGY = "grammar_morphology", "Grammaire et morphologie"
    LEXICON = "lexicon", "Lexique"
    DIALECT_COMPARISON = "dialect_comparison", "Intercompréhension inter-dialectale"
    CULTURAL_PRAGMATICS = "cultural_pragmatics", "Culture et pragmatique orale"


# ==============================================================================
# DOMAINE 1 — GOUVERNANCE, PROVENANCE, DROITS & FPIC (`pdl_gov_*`)
# ==============================================================================

class PdlLicense(models.Model):
    code = models.CharField("code licence", max_length=40, unique=True)
    name = models.CharField("intitulé", max_length=160)
    url = models.URLField("texte de référence", max_length=400, blank=True)
    is_publishable = models.BooleanField("diffusion publique autorisée", default=False)
    allows_offline_caching = models.BooleanField("cache hors ligne autorisé", default=True)
    allows_open_corpus_export = models.BooleanField("export corpus ouvert autorisé", default=False)
    allows_asr_training = models.BooleanField("entraînement ASR autorisé", default=False)
    allows_tts_cloning = models.BooleanField("synthèse/clonage vocal TTS autorisé", default=False)

    class Meta:
        db_table = "pdl_gov_license"
        ordering = ["code"]
        verbose_name = "licence"
        verbose_name_plural = "licences"

    def __str__(self) -> str:
        return f"{self.code} ({'publiable' if self.is_publishable else 'restreinte'})"


class PdlDocumentarySource(models.Model):
    RIGHTS_CHOICES = [
        ("public_domain", "Domaine public"),
        ("open_license", "Licence ouverte vérifiée"),
        ("permission_granted", "Accord écrit obtenu"),
        ("reference_only", "Consultation scientifique uniquement (non reproductible)"),
        ("to_check", "Droits à vérifier"),
    ]

    code = models.SlugField("code", max_length=60, unique=True)
    title = models.CharField("titre exact", max_length=250)
    authors = models.CharField("auteur(s)", max_length=220, blank=True)
    publication_year = models.PositiveSmallIntegerField("année", null=True, blank=True)
    variety_code = models.CharField("variété principale (ISO 639-3)", max_length=10, blank=True)
    url = models.URLField("adresse", max_length=500, blank=True)
    rights_status = models.CharField("statut des droits", max_length=30, choices=RIGHTS_CHOICES, default="to_check")
    license = models.ForeignKey(PdlLicense, on_delete=models.PROTECT, related_name="sources")
    notes = models.TextField("audit qualité & limites", blank=True)

    class Meta:
        db_table = "pdl_gov_source"
        ordering = ["code"]
        verbose_name = "source documentaire"
        verbose_name_plural = "sources documentaires"

    @property
    def allows_direct_content_publication(self) -> bool:
        return (
            self.rights_status in ("public_domain", "open_license", "permission_granted")
            and self.license.is_publishable
        )

    def __str__(self) -> str:
        return self.title


class PdlContributor(models.Model):
    ROLE_CHOICES = [
        ("speaker", "Locuteur / Conteur"),
        ("collector", "Collecteur de terrain"),
        ("native_reviewer", "Relecteur locuteur natif"),
        ("elder_cultural_reviewer", "Ancien / Référent culturel"),
        ("teacher", "Enseignant / Pédagogue"),
        ("linguist", "Linguiste référent (comité)"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    code = models.SlugField("identifiant interne", max_length=60, unique=True)
    display_name = models.CharField("nom affiché autorisé", max_length=160)
    role = models.CharField("rôle principal", max_length=30, choices=ROLE_CHOICES)
    default_attribution_mode = models.CharField(
        "mode d'attribution par défaut",
        max_length=30,
        choices=AttributionMode.choices,
        default=AttributionMode.NAMED,
    )
    qualified_varieties_json = models.JSONField("variétés habilitées (codes ISO 639-3)", default=list, blank=True)
    subregion_note = models.CharField("sous-région / communauté", max_length=160, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "pdl_gov_contributor"
        ordering = ["code"]
        verbose_name = "contributeur / relecteur"
        verbose_name_plural = "contributeurs et relecteurs"

    def is_qualified_for(self, variety_code: str) -> bool:
        return not self.qualified_varieties_json or variety_code in self.qualified_varieties_json

    def __str__(self) -> str:
        return f"{self.display_name} [{self.role}]"


class PdlWithdrawalTombstone(models.Model):
    """Jeton d'invalidation poussé aux clients hors ligne pour purger un contenu retiré."""

    server_seq = models.BigAutoField(primary_key=True)
    target_type = models.CharField(max_length=60)
    target_uuid = models.UUIDField(db_index=True)
    reason = models.CharField(max_length=220)
    created_at_utc = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = "pdl_gov_tombstone"
        ordering = ["server_seq"]
        verbose_name = "jeton de retrait hors ligne (tombstone)"


class PdlFpicConsent(models.Model):
    """Preuve de consentement libre, éclairé, préalable et granulaire (FPIC — §4.6)."""

    reference_code = models.CharField("référence dossier FPIC", max_length=80, unique=True)
    contributor = models.ForeignKey(PdlContributor, on_delete=models.PROTECT, related_name="fpic_consents")
    variety_code = models.CharField("variété", max_length=3, validators=[ISO3_VALIDATOR])
    informed_language_code = models.CharField("langue d'information préalable", max_length=10, default="fuc")
    oral_consent_vault_key = models.CharField(
        "clé coffre privé audio consentement", max_length=255, blank=True,
        help_text="Chemin chiffré hors bucket public ; jamais servi par URL publique."
    )
    written_contract_vault_key = models.CharField("clé coffre privé contrat écrit", max_length=255, blank=True)
    compensation_agreed_beforehand = models.BooleanField("rémunération/compensation convenue à l'avance", default=False)
    attribution_mode = models.CharField(
        max_length=30, choices=AttributionMode.choices, default=AttributionMode.NAMED
    )
    app_distribution_granted = models.BooleanField("diffusion pédagogique app/hors-ligne autorisée", default=False)
    open_corpus_granted = models.BooleanField("publication corpus ouvert recherche autorisée", default=False)
    asr_training_granted = models.BooleanField("entraînement ASR autorisé", default=False)
    tts_cloning_granted = models.BooleanField("synthèse/clonage vocal TTS autorisé", default=False)
    signed_at_utc = models.DateTimeField("date du consentement", default=timezone.now)
    revoked_at_utc = models.DateTimeField("révoqué le", null=True, blank=True)
    revocation_reason = models.CharField("motif de retrait", max_length=250, blank=True)

    class Meta:
        db_table = "pdl_gov_fpic_consent"
        ordering = ["-signed_at_utc"]
        verbose_name = "consentement éthique FPIC"
        verbose_name_plural = "consentements éthiques FPIC"

    @property
    def is_valid_for_app_publication(self) -> bool:
        return (
            self.app_distribution_granted
            and self.revoked_at_utc is None
            and bool(self.oral_consent_vault_key or self.written_contract_vault_key)
        )

    def clean(self) -> None:
        if self.app_distribution_granted and not (self.oral_consent_vault_key or self.written_contract_vault_key):
            raise ValidationError(
                "Une preuve de consentement (enregistrement oral ou contrat écrit en coffre privé) est obligatoire."
            )

    @transaction.atomic
    def revoke(self, reason: str = "Retrait demandé par le contributeur") -> int:
        """Révoque le consentement, retire immédiatement les enregistrements liés et émet les tombstones."""
        self.revoked_at_utc = timezone.now()
        self.revocation_reason = reason[:250]
        self.save(update_fields=["revoked_at_utc", "revocation_reason"])
        withdrawn_count = 0
        for rec in self.audio_recordings.exclude(
            linguistic_validation_status=ValidationStatus.ARCHIVED_OR_WITHDRAWN
        ):
            rec.linguistic_validation_status = ValidationStatus.ARCHIVED_OR_WITHDRAWN
            rec.save(update_fields=["linguistic_validation_status", "updated_at_utc"])
            PdlWithdrawalTombstone.objects.create(
                target_type="audio_recording",
                target_uuid=rec.uuid,
                reason=self.revocation_reason,
            )
            withdrawn_count += 1
        return withdrawn_count

    def __str__(self) -> str:
        etat = "RÉVOQUÉ" if self.revoked_at_utc else ("ACTIF" if self.is_valid_for_app_publication else "INCOMPLET")
        return f"{self.reference_code} — {self.contributor.display_name} ({etat})"


class PdlValidationReview(models.Model):
    """Journal d'audit des relectures natives, linguistiques (comité) et culturelles (anciens)."""

    STAGE_CHOICES = [
        (ValidationStatus.NATIVE_REVIEWED, "Relecture locuteur natif"),
        (ValidationStatus.COMMITTEE_VALIDATED, "Validation comité linguistique"),
        (CulturalValidationStatus.ELDER_VALIDATED, "Validation culturelle (ancien / référent)"),
        ("rejected", "Rejet / Demande de correction"),
    ]
    VERDICT_CHOICES = [
        ("approved", "Valide et naturel"),
        ("regional_variant", "Variante sous-régionale légitime (à documenter)"),
        ("calque_or_unnatural", "Non naturel / calque"),
        ("rejected", "Erreur linguistique, orthographique ou culturelle"),
    ]

    target_type = models.CharField("type d'entité", max_length=60)
    target_uuid = models.UUIDField("identifiant universel du contenu", db_index=True)
    semver_reviewed = models.CharField("version relue", max_length=16, validators=[SEMVER_VALIDATOR])
    variety_code = models.CharField("variété", max_length=3, validators=[ISO3_VALIDATOR])
    stage = models.CharField("étape de validation", max_length=30, choices=STAGE_CHOICES)
    verdict = models.CharField("verdict", max_length=30, choices=VERDICT_CHOICES)
    reviewer = models.ForeignKey(PdlContributor, on_delete=models.PROTECT, related_name="reviews_given")
    notes = models.TextField("observations sourcées", blank=True)
    reviewed_at_utc = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "pdl_gov_validation_review"
        ordering = ["-reviewed_at_utc"]
        verbose_name = "acte de validation"
        verbose_name_plural = "actes de validation"

    def clean(self) -> None:
        if not self.reviewer.is_qualified_for(self.variety_code):
            raise ValidationError(
                {"reviewer": f"{self.reviewer} n'est pas habilité pour la variété « {self.variety_code} »."}
            )
        if self.stage == ValidationStatus.COMMITTEE_VALIDATED and self.reviewer.role != "linguist":
            raise ValidationError(
                {"reviewer": "Seul un linguiste référent peut signer l'étape 'committee_validated'."}
            )
        if self.stage == CulturalValidationStatus.ELDER_VALIDATED and self.reviewer.role not in (
            "elder_cultural_reviewer",
            "linguist",
        ):
            raise ValidationError(
                {"reviewer": "Seul un référent culturel / ancien habilité peut signer 'elder_validated'."}
            )


class PdlContentVersionHistory(models.Model):
    """Historique immuable des versions SemVer d'un contenu gouverné (§3.3)."""

    target_type = models.CharField(max_length=60)
    target_uuid = models.UUIDField(db_index=True)
    semver = models.CharField(max_length=16, validators=[SEMVER_VALIDATOR])
    snapshot_json = models.JSONField(default=dict)
    diff_summary = models.CharField(max_length=250)
    actor = models.ForeignKey(
        PdlContributor, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    recorded_at_utc = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "pdl_gov_version_history"
        ordering = ["-recorded_at_utc"]
        constraints = [
            models.UniqueConstraint(
                fields=["target_type", "target_uuid", "semver"],
                name="uq_pdl_gov_version_target_semver",
            )
        ]


# ==============================================================================
# DOMAINE 2 — LINGUISTIQUE MULTIVARIÉTÉS (`pdl_ling_*`)
# ==============================================================================

class PdlVariety(models.Model):
    """Variété peule enregistrée dynamiquement (aucune modification de schéma pour en ajouter)."""

    code = models.CharField("code ISO 639-3", max_length=3, unique=True, validators=[ISO3_VALIDATOR])
    name_fr = models.CharField("nom français", max_length=120)
    name_en = models.CharField("nom anglais", max_length=120)
    autonym = models.CharField("autonyme", max_length=120)
    glottocode = models.CharField("Glottocode", max_length=20, blank=True)
    geographic_area_fr = models.CharField("aire géographique", max_length=220)
    orthography_standard_code = models.CharField(
        "code norme orthographique", max_length=40, help_text="Ex. SN-2005, GN-POST-1989, ML-DNAFLA, CM-BAMAKO."
    )
    orthography_summary_fr = models.TextField("conventions orthographiques propres", blank=True)
    has_plural_verb_initial_mutation = models.BooleanField(
        "mutation consonantique initiale du verbe au pluriel",
        default=True,
        help_text="True au Fuuta Tooro (o yahii -> ɓe njahii) ; False au Fuuta Jaloo (o yahii -> ɓe yahii).",
    )
    infinitive_active_ending = models.CharField("terminaison infinitif actif", max_length=20, default="-de/-ude")
    is_reference_track = models.BooleanField("variété principale du parcours initial", default=False)
    is_comparison_enabled = models.BooleanField("ouverte dans le module Comparer", default=False)
    display_order = models.PositiveSmallIntegerField(default=10)

    class Meta:
        db_table = "pdl_ling_variety"
        ordering = ["display_order", "code"]
        verbose_name = "variété linguistique peule"
        verbose_name_plural = "variétés linguistiques peules"

    def __str__(self) -> str:
        return f"{self.name_fr} ({self.code})"


class PdlRegion(models.Model):
    code = models.SlugField("code région", max_length=40, unique=True)
    variety = models.ForeignKey(PdlVariety, on_delete=models.PROTECT, related_name="regions")
    name_fr = models.CharField("nom de la région / communauté", max_length=160)
    country_iso2 = models.CharField("pays (ISO 3166-1 alpha-2)", max_length=2)
    is_default_publishable = models.BooleanField("affichable publiquement par défaut", default=True)

    class Meta:
        db_table = "pdl_ling_region"
        ordering = ["variety", "name_fr"]
        verbose_name = "région linguistique"
        verbose_name_plural = "régions linguistiques"

    def __str__(self) -> str:
        return f"{self.name_fr} ({self.country_iso2})"


class GovernedContentQuerySet(models.QuerySet):
    def published(self):
        return self.filter(
            linguistic_validation_status=ValidationStatus.PUBLISHED,
            license__is_publishable=True,
        )


class GovernedContentMixin(models.Model):
    """Socle abstrait imposant les 14 métadonnées obligatoires (§3.3) et les verrous de publication."""

    GOVERNED_TARGET_TYPE = "content"
    REQUIRES_CULTURAL_VALIDATION = False

    uuid = models.UUIDField("identifiant unique universel", default=uuid.uuid4, unique=True, editable=False)
    variety = models.ForeignKey(PdlVariety, on_delete=models.PROTECT, related_name="%(class)s_items")
    region = models.ForeignKey(
        PdlRegion, null=True, blank=True, on_delete=models.PROTECT, related_name="%(class)s_items"
    )
    region_publishable = models.BooleanField("région publiable", default=True)
    ui_language_code = models.CharField(
        "langue de l'appareil explicatif", max_length=5, choices=UiLanguage.choices, default=UiLanguage.FR
    )
    pedagogical_level_code = models.CharField(
        "niveau pédagogique", max_length=12, choices=PedagogicalLevelCode.choices, default=PedagogicalLevelCode.PRE_A1
    )
    target_competency = models.CharField(
        "compétence travaillée",
        max_length=30,
        choices=TargetCompetency.choices,
        default=TargetCompetency.LEXICON,
    )
    source = models.ForeignKey(PdlDocumentarySource, on_delete=models.PROTECT, related_name="%(class)s_items")
    source_locator = models.CharField("référence précise (page, décret, minute)", max_length=120, blank=True)
    contributor = models.ForeignKey(PdlContributor, on_delete=models.PROTECT, related_name="%(class)s_items")
    attribution_mode = models.CharField(
        "mode d'attribution", max_length=30, choices=AttributionMode.choices, default=AttributionMode.NAMED
    )
    created_or_collected_at = models.DateTimeField("date de création ou collecte", default=timezone.now)
    license = models.ForeignKey(PdlLicense, on_delete=models.PROTECT, related_name="%(class)s_items")
    linguistic_validation_status = models.CharField(
        "statut de validation linguistique",
        max_length=30,
        choices=ValidationStatus.choices,
        default=ValidationStatus.DRAFT,
        db_index=True,
    )
    cultural_validation_status = models.CharField(
        "statut de validation culturelle",
        max_length=25,
        choices=CulturalValidationStatus.choices,
        default=CulturalValidationStatus.NOT_APPLICABLE,
    )
    semver = models.CharField("version du contenu", max_length=16, default="1.0.0", validators=[SEMVER_VALIDATOR])
    changelog_json = models.JSONField("historique des modifications", default=list, blank=True)
    updated_at_utc = models.DateTimeField(auto_now=True)

    objects = GovernedContentQuerySet.as_manager()

    class Meta:
        abstract = True

    def verify_publication_gates(self) -> None:
        """Empêche toute mise en ligne sans double validation humaine distincte et licence publiable."""
        if self.linguistic_validation_status not in (
            ValidationStatus.APPROVED_FOR_PUBLICATION,
            ValidationStatus.PUBLISHED,
        ):
            return

        if not self.license_id or not self.license.is_publishable:
            raise ValidationError({"license": "Impossible de publier un contenu dont la licence n'est pas publiable."})

        if self.cultural_validation_status == CulturalValidationStatus.REJECTED:
            raise ValidationError({"cultural_validation_status": "Contenu refusé lors de la revue culturelle."})

        if self.REQUIRES_CULTURAL_VALIDATION and self.cultural_validation_status != CulturalValidationStatus.ELDER_VALIDATED:
            raise ValidationError(
                {"cultural_validation_status": "Un contenu culturel exige la validation 'elder_validated' avant publication."}
            )

        reviews = list(
            PdlValidationReview.objects.filter(
                target_type=self.GOVERNED_TARGET_TYPE,
                target_uuid=self.uuid,
                semver_reviewed=self.semver,
                variety_code=self.variety.code,
                verdict__in=("approved", "regional_variant"),
            ).select_related("reviewer")
        )
        native_reviewers = {
            r.reviewer_id for r in reviews if r.stage == ValidationStatus.NATIVE_REVIEWED
        }
        committee_reviewers = {
            r.reviewer_id for r in reviews if r.stage == ValidationStatus.COMMITTEE_VALIDATED
        }
        if not native_reviewers:
            raise ValidationError(
                {"linguistic_validation_status": "Validation native ('native_reviewed') manquante pour cette version."}
            )
        if not committee_reviewers:
            raise ValidationError(
                {"linguistic_validation_status": "Validation du comité ('committee_validated') manquante pour cette version."}
            )
        if len(native_reviewers | committee_reviewers) < 2:
            raise ValidationError(
                {"linguistic_validation_status": "La relecture native et la validation comité doivent être signées par deux personnes distinctes."}
            )

    def clean(self) -> None:
        super().clean()
        if self.region_id and self.variety_id and self.region.variety_id != self.variety_id:
            raise ValidationError({"region": "Cette région n'appartient pas à la variété sélectionnée."})
        self.verify_publication_gates()


class PdlNounClass(models.Model):
    """Taxonomie attestée des classes nominales par variété (22 documentées en fuc, §4.1)."""

    GRADE_CHOICES = [
        ("C", "Grade I — Continu / Fricatif"),
        ("O", "Grade II — Occlusif"),
        ("P", "Grade III — Prénasalisé"),
        ("NONE", "Non spécifié / Neutre"),
    ]

    variety = models.ForeignKey(PdlVariety, on_delete=models.PROTECT, related_name="noun_classes")
    marker = models.CharField("marqueur de classe", max_length=20)
    class_number = models.PositiveSmallIntegerField("ordre descriptif", default=1)
    canonical_initial_grade = models.CharField("grade consonantique initial commandé", max_length=6, choices=GRADE_CHOICES)
    definite_determiner = models.CharField("déterminant défini postposé", max_length=20)
    plural_markers_json = models.JSONField("classes plurielles associées", default=list, blank=True)
    allomorphs_json = models.JSONField("allomorphes suffixaux attestés", default=list, blank=True)
    semantic_category_fr = models.CharField("catégorie sémantique et fonction", max_length=240)
    agreement_notes_fr = models.TextField("mécanismes d'accord et irrégularités", blank=True)
    cross_variety_notes_fr = models.TextField("correspondances dialectales attestées", blank=True)
    pedagogical_wave = models.PositiveSmallIntegerField(
        "vague pédagogique d'introduction (1=Pré-A1, 2=A1, 3=A2, 4=B1/B1+)", default=2
    )
    visual_shape_token = models.CharField("jeton géométrique accessible (WCAG)", max_length=30, default="capsule")
    source = models.ForeignKey(PdlDocumentarySource, on_delete=models.PROTECT, related_name="noun_classes")
    source_locator = models.CharField("page / référence", max_length=80, blank=True)

    class Meta:
        db_table = "pdl_ling_noun_class"
        ordering = ["variety", "class_number", "marker"]
        constraints = [
            models.UniqueConstraint(fields=["variety", "marker"], name="uq_pdl_noun_class_variety_marker"),
            models.CheckConstraint(
                condition=models.Q(pedagogical_wave__gte=1) & models.Q(pedagogical_wave__lte=4),
                name="chk_pdl_noun_class_wave_1_4",
            ),
        ]
        verbose_name = "classe nominale attestée"
        verbose_name_plural = "classes nominales attestées"

    def save(self, *args, **kwargs) -> None:
        self.marker = normaliser_pulaar(self.marker)
        self.definite_determiner = normaliser_pulaar(self.definite_determiner)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.marker} [{self.variety.code}]"


class PdlMorphologicalRule(models.Model):
    """Règles de mutation consonantique initiale, extensions verbales et morphophonologie (§4.3)."""

    RULE_FAMILIES = [
        ("initial_mutation", "Mutation consonantique initiale (alternance C / O / P)"),
        ("verbal_extension", "Extension dérivative verbale"),
        ("morphophonology", "Règle morphophonologique (syncope, assimilation, épenthèse)"),
        ("determination_syntax", "Marquage de la détermination et accord"),
    ]

    variety = models.ForeignKey(PdlVariety, on_delete=models.PROTECT, related_name="morphological_rules")
    code = models.SlugField("code règle", max_length=70)
    rule_family = models.CharField("famille", max_length=30, choices=RULE_FAMILIES)
    grade_continuant = models.CharField("grade continu (C)", max_length=10, blank=True)
    grade_occlusive = models.CharField("grade occlusif (O)", max_length=10, blank=True)
    grade_prenasalized = models.CharField("grade prénasalisé (P)", max_length=10, blank=True)
    phonological_condition_fr = models.CharField("contexte phonologique/grammatical", max_length=220, blank=True)
    learner_explanation_fr = models.TextField("explication vue Apprenant")
    linguist_explanation_fr = models.TextField("résumé formel vue Linguiste (avec page)", blank=True)
    exceptions_fr = models.TextField("exceptions attestées (emprunts, radicaux figés)", blank=True)
    dialectal_contrast_fr = models.TextField("différences avec les autres variétés", blank=True)
    validated_examples_json = models.JSONField("exemples validés avant/après", default=list, blank=True)
    source = models.ForeignKey(PdlDocumentarySource, on_delete=models.PROTECT, related_name="morphological_rules")
    source_locator = models.CharField("page / référence", max_length=80, blank=True)

    class Meta:
        db_table = "pdl_ling_morph_rule"
        ordering = ["variety", "rule_family", "code"]
        constraints = [
            models.UniqueConstraint(fields=["variety", "code"], name="uq_pdl_morph_rule_variety_code"),
        ]
        verbose_name = "règle morphologique"
        verbose_name_plural = "règles morphologiques"

    def __str__(self) -> str:
        return f"{self.code} [{self.variety.code}]"


class PdlLexicalForm(GovernedContentMixin):
    GOVERNED_TARGET_TYPE = "lexical_form"

    POS_CHOICES = [
        ("noun", "Nom"),
        ("verb", "Verbe"),
        ("adjective", "Adjectif"),
        ("pronoun", "Pronom"),
        ("determiner", "Déterminant"),
        ("expression", "Expression / Formule rituelle"),
        ("particle", "Particule / Connecteur"),
    ]

    canonical_form = models.CharField("forme canonique (NFC)", max_length=200)
    tolerant_search_key = models.CharField("clé de recherche tolérante", max_length=220, editable=False, db_index=True)
    ipa = models.CharField("transcription API", max_length=200, blank=True)
    pos_code = models.CharField("catégorie grammaticale", max_length=20, choices=POS_CHOICES)
    noun_class = models.ForeignKey(
        PdlNounClass, null=True, blank=True, on_delete=models.PROTECT, related_name="lexical_forms"
    )
    mutation_rule = models.ForeignKey(
        PdlMorphologicalRule, null=True, blank=True, on_delete=models.PROTECT, related_name="lexical_forms"
    )
    initial_grade = models.CharField("grade initial", max_length=6, blank=True)
    is_initial_invariant = models.BooleanField("consonne initiale invariante / figée", default=False)
    root_form = models.CharField("racine attestée", max_length=60, blank=True)
    definite_phrase = models.CharField("syntagme défini (ex. ndiyam ɗam)", max_length=220, blank=True)
    plural_form = models.CharField("forme plurielle attestée", max_length=200, blank=True)

    class Meta:
        db_table = "pdl_ling_lexical_form"
        ordering = ["variety", "canonical_form"]
        constraints = [
            models.UniqueConstraint(
                fields=["variety", "canonical_form", "pos_code", "semver"],
                name="uq_pdl_lexical_variety_form_pos_ver",
            ),
        ]
        verbose_name = "forme lexicale"
        verbose_name_plural = "formes lexicales"

    def clean(self) -> None:
        self.canonical_form = normaliser_pulaar(self.canonical_form)
        self.definite_phrase = normaliser_pulaar(self.definite_phrase)
        self.plural_form = normaliser_pulaar(self.plural_form)
        if self.noun_class_id and self.variety_id and self.noun_class.variety_id != self.variety_id:
            raise ValidationError({"noun_class": "La classe nominale doit appartenir à la même variété."})
        super().clean()

    def save(self, *args, **kwargs) -> None:
        self.canonical_form = normaliser_pulaar(self.canonical_form)
        self.definite_phrase = normaliser_pulaar(self.definite_phrase)
        self.plural_form = normaliser_pulaar(self.plural_form)
        self.tolerant_search_key = cle_recherche_tolerante(self.canonical_form)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.canonical_form} [{self.variety.code}]"


class PdlOrthographicVariant(models.Model):
    VARIANT_KINDS = [
        ("pre_2005_ny", "Graphie antérieure ny pour ñ"),
        ("historical_ascii_digraph", "Digraphe ASCII historique (bh, dh, yh, nh)"),
        ("subregional_variant", "Variante sous-régionale légitime"),
        ("cross_dialect_cognate", "Graphie standard d'une autre variété peule"),
    ]

    lexical_form = models.ForeignKey(
        PdlLexicalForm, on_delete=models.CASCADE, related_name="orthographic_variants"
    )
    variant_form = models.CharField("graphie variante (NFC)", max_length=200)
    tolerant_search_key = models.CharField(max_length=220, editable=False, db_index=True)
    variant_kind = models.CharField("nature de la variante", max_length=35, choices=VARIANT_KINDS)
    origin_variety_code = models.CharField("variété d'origine éventuelle", max_length=3, blank=True)
    accept_without_penalty = models.BooleanField(
        "accepter sans pénalité à l'écrit",
        default=True,
        help_text="False s'il s'agit d'une forme d'un autre dialecte à rediriger vers la norme cible.",
    )
    guidance_fr = models.CharField("message pédagogique (FR)", max_length=250)
    guidance_en = models.CharField("message pédagogique (EN)", max_length=250, blank=True)

    class Meta:
        db_table = "pdl_ling_orthographic_variant"
        constraints = [
            models.UniqueConstraint(
                fields=["lexical_form", "variant_form"],
                name="uq_pdl_ortho_variant_lexeme_form",
            )
        ]
        verbose_name = "variante orthographique documentée"
        verbose_name_plural = "variantes orthographiques documentées"

    def save(self, *args, **kwargs) -> None:
        self.variant_form = normaliser_pulaar(self.variant_form)
        self.tolerant_search_key = cle_recherche_tolerante(self.variant_form)
        super().save(*args, **kwargs)


class PdlGrammaticalForm(GovernedContentMixin):
    GOVERNED_TARGET_TYPE = "grammatical_form"

    lexical_form = models.ForeignKey(
        PdlLexicalForm, on_delete=models.PROTECT, related_name="grammatical_forms"
    )
    voice_code = models.CharField("voix", max_length=20, blank=True)  # active, middle, passive
    aspect_polarity_code = models.CharField("aspect / polarité", max_length=40)
    person_number_code = models.CharField("personne / classe sujet", max_length=20, blank=True)
    surface_form = models.CharField("forme fléchie attestée", max_length=220)
    morpheme_breakdown_json = models.JSONField("découpage morphémique vérifié", default=list, blank=True)

    class Meta:
        db_table = "pdl_ling_grammatical_form"
        ordering = ["lexical_form", "surface_form"]
        verbose_name = "forme grammaticale fléchie"
        verbose_name_plural = "formes grammaticales fléchies"

    def save(self, *args, **kwargs) -> None:
        self.surface_form = normaliser_pulaar(self.surface_form)
        super().save(*args, **kwargs)


class PdlTranslation(models.Model):
    lexical_form = models.ForeignKey(PdlLexicalForm, on_delete=models.CASCADE, related_name="translations")
    language_code = models.CharField("langue", max_length=5, choices=UiLanguage.choices)
    gloss = models.CharField("équivalent / traduction", max_length=240)
    usage_note = models.CharField("précision contextuelle", max_length=220, blank=True)

    class Meta:
        db_table = "pdl_ling_translation"
        constraints = [
            models.UniqueConstraint(
                fields=["lexical_form", "language_code", "gloss"],
                name="uq_pdl_translation_lex_lang_gloss",
            )
        ]


class PdlCrossVarietyAlignment(GovernedContentMixin):
    """Unité comparative entre la variété pivot (`fuc`) et une variété sœur (§4.4 Module Comparer)."""

    GOVERNED_TARGET_TYPE = "cross_variety_alignment"

    RELATION_TYPES = [
        ("identical", "Forme et structure identiques"),
        ("regular_shift", "Correspondance phonologique ou morphologique régulière"),
        ("structural_divergence", "Divergence grammaticale / syntaxique"),
        ("lexical_divergence", "Lexème différent"),
        ("no_direct_equivalent", "Tournure spécifique sans calque direct"),
    ]

    capsule_code = models.SlugField("code capsule Comparer", max_length=70)
    anchor_variety = models.ForeignKey(
        PdlVariety, on_delete=models.PROTECT, related_name="anchored_comparisons"
    )
    anchor_text = models.CharField("énoncé de référence (ex. Fuuta Tooro)", max_length=260)
    target_text = models.CharField(
        "énoncé dans la variété comparée (vide si aucun calque direct)", max_length=260, blank=True
    )
    meaning_fr = models.CharField("sens pragmatique (FR)", max_length=250)
    meaning_en = models.CharField("sens pragmatique (EN)", max_length=250, blank=True)
    relation_type = models.CharField("type de relation", max_length=30, choices=RELATION_TYPES)
    diffs_json = models.JSONField("segments différentiels annotés", default=list, blank=True)
    common_vs_varying_note_fr = models.TextField("ce qui est commun et ce qui varie")
    transfer_tau = models.FloatField("coefficient de transfert FSRS (0.0 à 0.35)", default=0.0)

    class Meta:
        db_table = "pdl_ling_cross_alignment"
        constraints = [
            models.UniqueConstraint(
                fields=["capsule_code", "variety", "semver"],
                name="uq_pdl_alignment_capsule_variety_ver",
            ),
            models.CheckConstraint(
                condition=models.Q(transfer_tau__gte=0.0) & models.Q(transfer_tau__lte=0.40),
                name="chk_pdl_alignment_tau_bounds",
            ),
        ]
        verbose_name = "alignement comparatif inter-variétés"
        verbose_name_plural = "alignements comparatifs inter-variétés"

    def clean(self) -> None:
        self.anchor_text = normaliser_pulaar(self.anchor_text)
        self.target_text = normaliser_pulaar(self.target_text)
        if self.relation_type != "no_direct_equivalent" and not self.target_text:
            raise ValidationError(
                {"target_text": "Indiquer l'énoncé attesté ou choisir 'no_direct_equivalent' (jamais d'équivalence inventée)."}
            )
        super().clean()


# ==============================================================================
# DOMAINE 3 — MÉDIAS AUDIO, TRANSCRIPTIONS ALIGNÉES & PACKS HORS LIGNE (`pdl_media_*`)
# ==============================================================================

class PdlSpeaker(models.Model):
    GENDER_CHOICES = [("female", "Femme"), ("male", "Homme"), ("other_unspecified", "Non précisé")]
    AGE_CHOICES = [("under_35", "Moins de 35 ans"), ("35_50", "35 à 50 ans"), ("over_50", "Plus de 50 ans")]

    code = models.SlugField("code locuteur", max_length=50, unique=True)
    contributor = models.ForeignKey(PdlContributor, on_delete=models.PROTECT, related_name="speaker_profiles")
    native_variety = models.ForeignKey(PdlVariety, on_delete=models.PROTECT, related_name="speakers")
    region = models.ForeignKey(PdlRegion, null=True, blank=True, on_delete=models.PROTECT, related_name="speakers")
    gender_group = models.CharField("genre (équilibre corpus)", max_length=20, choices=GENDER_CHOICES)
    age_bracket = models.CharField("tranche d'âge", max_length=15, choices=AGE_CHOICES)

    class Meta:
        db_table = "pdl_media_speaker"
        ordering = ["code"]
        verbose_name = "profil vocal locuteur"
        verbose_name_plural = "profils vocaux locuteurs"

    def __str__(self) -> str:
        return f"{self.code} ({self.native_variety.code})"


class PdlAudioRecording(GovernedContentMixin):
    GOVERNED_TARGET_TYPE = "audio_recording"

    speaker = models.ForeignKey(PdlSpeaker, on_delete=models.PROTECT, related_name="recordings")
    fpic_consent = models.ForeignKey(PdlFpicConsent, on_delete=models.PROTECT, related_name="audio_recordings")
    lexical_form = models.ForeignKey(
        PdlLexicalForm, null=True, blank=True, on_delete=models.SET_NULL, related_name="audio_recordings"
    )
    duration_ms = models.PositiveIntegerField("durée (ms)")
    loudness_lufs = models.FloatField("sonie intégrée (LUFS)", default=-16.0)
    true_peak_dbtp = models.FloatField("crête vraie (dBTP)", default=-1.5)
    pre_attack_margin_ms = models.PositiveSmallIntegerField(
        "marge pré-attaque consonnes faibles f/h/' (ms)", default=120
    )
    master_wav_vault_key = models.CharField("clé coffre privé master WAV 48kHz", max_length=255, blank=True)
    opus_public_url = models.URLField("URL CDN Opus 24kbps", max_length=500, blank=True)
    m4a_public_url = models.URLField("URL CDN AAC/M4A 32kbps", max_length=500, blank=True)
    sha256_opus = models.CharField("SHA-256 Opus", max_length=64, blank=True)
    sha256_m4a = models.CharField("SHA-256 M4A", max_length=64, blank=True)

    class Meta:
        db_table = "pdl_media_audio"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(duration_ms__gt=0) & models.Q(duration_ms__lte=600_000),
                name="chk_pdl_audio_duration_bounds",
            ),
        ]
        verbose_name = "enregistrement audio natif"
        verbose_name_plural = "enregistrements audio natifs"

    def clean(self) -> None:
        if self.linguistic_validation_status in (
            ValidationStatus.APPROVED_FOR_PUBLICATION,
            ValidationStatus.PUBLISHED,
        ):
            if not self.fpic_consent_id or not self.fpic_consent.is_valid_for_app_publication:
                raise ValidationError(
                    {"fpic_consent": "Publication bloquée : consentement FPIC absent, incomplet ou révoqué."}
                )
            if self.true_peak_dbtp > -0.3:
                raise ValidationError({"true_peak_dbtp": "Audio saturé (True Peak > -0.3 dBTP)."})
            if self.pre_attack_margin_ms < 80:
                raise ValidationError(
                    {"pre_attack_margin_ms": "Marge initiale < 80 ms : risque de coupe des consonnes faibles (f, h, ')."}
                )
        super().clean()


class PdlTranscription(models.Model):
    audio = models.OneToOneField(PdlAudioRecording, on_delete=models.CASCADE, related_name="transcription")
    text_nfc = models.TextField("texte transcrit exact (NFC)")
    ipa_text = models.TextField("transcription phonétique optionnelle", blank=True)
    word_timestamps_ms_json = models.JSONField(
        "alignement temporel mot à mot [[debut_ms, fin_ms], …]", default=list, blank=True
    )
    human_alignment_verified = models.BooleanField("alignement vérifié à l'oreille", default=False)

    class Meta:
        db_table = "pdl_media_transcription"
        verbose_name = "transcription alignée"

    def save(self, *args, **kwargs) -> None:
        self.text_nfc = normaliser_pulaar(self.text_nfc)
        super().save(*args, **kwargs)


class PdlOfflinePack(models.Model):
    CODEC_CHOICES = [("opus", "Opus 24 kbps (Android / Web)"), ("m4a", "AAC-LC 32 kbps (iOS / Safari)")]

    pack_code = models.SlugField("identifiant de pack", max_length=80)
    variety = models.ForeignKey(PdlVariety, on_delete=models.PROTECT, related_name="offline_packs")
    unit_slug = models.SlugField("slug unité", max_length=80)
    semver = models.CharField("version SemVer", max_length=16, validators=[SEMVER_VALIDATOR])
    codec = models.CharField("codec audio", max_length=10, choices=CODEC_CHOICES, default="opus")
    size_bytes = models.PositiveIntegerField("taille exacte (octets)")
    sha256_hex = models.CharField("empreinte SHA-256", max_length=64)
    download_url = models.URLField("adresse CDN (support HTTP Range)", max_length=500)
    manifest_json = models.JSONField("manifeste des fichiers inclus", default=dict)
    is_active = models.BooleanField(default=True)
    published_at_utc = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "pdl_media_offline_pack"
        ordering = ["variety", "unit_slug", "-published_at_utc"]
        constraints = [
            models.UniqueConstraint(
                fields=["pack_code", "semver", "codec"],
                name="uq_pdl_offline_pack_code_ver_codec",
            ),
            models.CheckConstraint(
                condition=models.Q(size_bytes__gt=0) & models.Q(size_bytes__lte=15_728_640),
                name="chk_pdl_offline_pack_max_15mb",
            ),
        ]


# ==============================================================================
# DOMAINE 4 — ARCHITECTURE PÉDAGOGIQUE & ARBRE CULTUREL (`pdl_ped_*`)
# ==============================================================================

class PdlCourse(models.Model):
    slug = models.SlugField(max_length=60, unique=True)
    reference_variety = models.ForeignKey(PdlVariety, on_delete=models.PROTECT, related_name="courses")
    title_fr = models.CharField(max_length=140)
    title_en = models.CharField(max_length=140)
    title_wo = models.CharField(max_length=140, blank=True)
    title_fuc = models.CharField(max_length=140, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "pdl_ped_course"
        ordering = ["slug"]

    def __str__(self) -> str:
        return self.title_fr


class PdlLevel(models.Model):
    course = models.ForeignKey(PdlCourse, on_delete=models.PROTECT, related_name="levels")
    code = models.CharField(max_length=12, choices=PedagogicalLevelCode.choices)
    order = models.PositiveSmallIntegerField()
    is_cefr_official_level = models.BooleanField(
        "niveau officiel CECRL (False pour Pré-A1 et B1+, paliers opérationnels plateforme)",
        default=True,
    )
    title_fr = models.CharField(max_length=140)
    title_en = models.CharField(max_length=140)
    min_certification_score = models.FloatField("seuil examen de validation (sans indice)", default=0.80)

    class Meta:
        db_table = "pdl_ped_level"
        ordering = ["course", "order"]
        constraints = [
            models.UniqueConstraint(fields=["course", "code"], name="uq_pdl_level_course_code"),
        ]

    def __str__(self) -> str:
        return f"{self.course.slug} · {self.code}"


class PdlUnit(models.Model):
    level = models.ForeignKey(PdlLevel, on_delete=models.PROTECT, related_name="units")
    slug = models.SlugField(max_length=80, unique=True)
    order = models.PositiveSmallIntegerField()
    title_fr = models.CharField(max_length=140)
    title_en = models.CharField(max_length=140, blank=True)
    theme_summary_fr = models.CharField(max_length=240, blank=True)

    class Meta:
        db_table = "pdl_ped_unit"
        ordering = ["level", "order"]


class PdlPedagogicalConcept(models.Model):
    """Nœud du graphe de connaissances aux 7 niveaux de granularité FSRS (§4.9.B)."""

    GRANULARITY_CHOICES = [
        ("LEXEME", "Mot ou expression"),
        ("UTTERANCE", "Phrase fonctionnelle"),
        ("GRAMMAR_RULE", "Point grammatical"),
        ("NOUN_CLASS", "Classe nominale et schème d'accord"),
        ("MORPH_RULE", "Règle morphologique / mutation / dérivation"),
        ("PHONOLOGY_CONCEPT", "Contraste phonologique / orthographique"),
        ("VARIETY_CORRESPONDENCE", "Correspondance inter-variétés (réceptif)"),
    ]

    code = models.CharField("identifiant concept", max_length=80, unique=True)
    variety = models.ForeignKey(PdlVariety, on_delete=models.PROTECT, related_name="concepts")
    granularity = models.CharField(max_length=25, choices=GRANULARITY_CHOICES)
    level_code = models.CharField(max_length=12, choices=PedagogicalLevelCode.choices)
    title_fr = models.CharField(max_length=160)
    is_core_concept = models.BooleanField("concept fondamental (bloquant pour accélération)", default=True)
    noun_class = models.ForeignKey(
        PdlNounClass, null=True, blank=True, on_delete=models.SET_NULL, related_name="concepts"
    )
    morph_rule = models.ForeignKey(
        PdlMorphologicalRule, null=True, blank=True, on_delete=models.SET_NULL, related_name="concepts"
    )
    prerequisite_codes_json = models.JSONField("codes des concepts prérequis", default=list, blank=True)

    class Meta:
        db_table = "pdl_ped_concept"
        ordering = ["code"]

    def __str__(self) -> str:
        return self.code


class PdlLesson(GovernedContentMixin):
    GOVERNED_TARGET_TYPE = "lesson"

    unit = models.ForeignKey(PdlUnit, on_delete=models.PROTECT, related_name="lessons")
    slug = models.SlugField(max_length=80, unique=True)
    order = models.PositiveSmallIntegerField(default=1)
    title_fr = models.CharField(max_length=160)
    title_en = models.CharField(max_length=160, blank=True)
    title_fuc = models.CharField("titre en Pulaar validé", max_length=160, blank=True)
    objective_fr = models.CharField(max_length=240)
    estimated_minutes = models.PositiveSmallIntegerField(default=6)
    max_new_lexemes = models.PositiveSmallIntegerField(default=7)
    learner_grammar_card_fr = models.TextField("carte grammaticale — Vue Apprenant", blank=True)
    linguist_grammar_card_fr = models.TextField("carte grammaticale — Vue Linguiste (sourcée)", blank=True)

    class Meta:
        db_table = "pdl_ped_lesson"
        ordering = ["unit", "order"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(max_new_lexemes__lte=7),
                name="chk_pdl_lesson_max_7_new_lexemes",
            ),
        ]


class PdlExercise(GovernedContentMixin):
    GOVERNED_TARGET_TYPE = "exercise"

    MODALITY_CHOICES = [
        ("recognition_qcm", "Reconnaissance QCM"),
        ("audio_minimal_pair", "Discrimination auditive de paire minimale"),
        ("guided_morphology", "Construction morphologique / Pont d'Accord"),
        ("free_written_recall", "Production écrite libre (ruban clavier Pulaar)"),
        ("oral_self_compare", "Production orale avec auto-comparaison A/B"),
    ]

    lesson = models.ForeignKey(PdlLesson, on_delete=models.PROTECT, related_name="exercises")
    code = models.CharField("code exercice", max_length=80, unique=True)
    order = models.PositiveSmallIntegerField(default=1)
    primary_concept = models.ForeignKey(
        PdlPedagogicalConcept, on_delete=models.PROTECT, related_name="primary_exercises"
    )
    secondary_concept_codes_json = models.JSONField(default=list, blank=True)
    modality = models.CharField(max_length=25, choices=MODALITY_CHOICES)
    phonological_focus = models.CharField(
        "contraste ciblé (hooked_consonant, vowel_length, gemination…)", max_length=30, blank=True
    )
    prompt_fr = models.TextField("consigne (FR)")
    prompt_en = models.TextField("consigne (EN)", blank=True)
    expected_canonical = models.CharField("réponse canonique NFC", max_length=260)
    distractors_or_payload_json = models.JSONField("choix, variantes ou indices", default=dict, blank=True)
    explanation_fr = models.TextField("explication affichée après erreur ou réussite")
    audio = models.ForeignKey(
        PdlAudioRecording, null=True, blank=True, on_delete=models.PROTECT, related_name="exercises"
    )

    class Meta:
        db_table = "pdl_ped_exercise"
        ordering = ["lesson", "order"]

    def save(self, *args, **kwargs) -> None:
        self.expected_canonical = normaliser_pulaar(self.expected_canonical)
        super().save(*args, **kwargs)


class PdlCulturalNode(GovernedContentMixin):
    """Contenu oral/culturel débloqué exclusivement par maîtrise linguistique réelle (§4.5)."""

    GOVERNED_TARGET_TYPE = "cultural_node"
    REQUIRES_CULTURAL_VALIDATION = True

    GENRE_CHOICES = [
        ("salminaango", "Salutations et pragmatique rituelle"),
        ("cifti", "Devinettes (Cifti)"),
        ("banndol", "Proverbes et maximes"),
        ("taali", "Contes et récits oraux"),
        ("dialogue_trad", "Dialogues traditionnels et hospitalité"),
        ("joute_eloquence", "Joutes verbales et art oratoire"),
        ("taariindi", "Récits historiques et patrimoines locaux"),
        ("pulaagu_etude", "Étude contextualisée et plurielle du Pulaagu / Pulaaku"),
    ]

    slug = models.SlugField(max_length=80, unique=True)
    genre = models.CharField(max_length=25, choices=GENRE_CHOICES)
    title_fr = models.CharField(max_length=160)
    title_fuc = models.CharField(max_length=160, blank=True)
    required_concept_codes_json = models.JSONField(
        "concepts linguistiques requis pour le déblocage", default=list
    )
    min_retrievability_required = models.FloatField(default=0.80)
    min_stability_days_required = models.FloatField(default=3.0)
    contextual_note_fr = models.TextField(
        "mise en contexte régional et communautaire (non essentialiste)"
    )
    audio = models.ForeignKey(
        PdlAudioRecording, null=True, blank=True, on_delete=models.PROTECT, related_name="cultural_nodes"
    )
    allow_raw_audio_export = models.BooleanField("téléchargement brut hors app autorisé", default=False)

    class Meta:
        db_table = "pdl_ped_cultural_node"
        ordering = ["pedagogical_level_code", "slug"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(min_retrievability_required__gte=0.50)
                & models.Q(min_retrievability_required__lte=0.99),
                name="chk_pdl_cultural_min_retrievability",
            ),
        ]

    def is_unlocked_for_cards(self, cards_by_concept_code: dict[str, tuple[float, float]]) -> bool:
        """Vérifie le déblocage sur la maîtrise réelle (retrievability, stability_days), JAMAIS sur les XP."""
        if not self.required_concept_codes_json:
            return True
        for code in self.required_concept_codes_json:
            state = cards_by_concept_code.get(code)
            if state is None:
                return False
            r_now, s_days = state
            if r_now < self.min_retrievability_required or s_days < self.min_stability_days_required:
                return False
        return True


# ==============================================================================
# DOMAINE 5 — PROFILS APPRENANTS, MÉMOIRE FSRS & SYNC HORS LIGNE (`pdl_prog_*`)
# ==============================================================================

class PdlLearnerProfile(models.Model):
    CONSENT_CHOICES = [("denied", "Non accordé (défaut)"), ("granted", "Accord explicite donné")]

    pseudo_learner_uuid = models.UUIDField("identifiant pseudonyme d'apprentissage", default=uuid.uuid4, unique=True)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="pdl_learner_profile"
    )
    active_variety = models.ForeignKey(PdlVariety, on_delete=models.PROTECT, related_name="+")
    compared_variety_codes_json = models.JSONField(default=list, blank=True)
    ui_language_code = models.CharField(max_length=5, choices=UiLanguage.choices, default=UiLanguage.FR)
    daily_goal_minutes = models.PositiveSmallIntegerField(default=10)
    xp_motivational_only = models.PositiveIntegerField(
        "points XP (indicateur motivationnel sans pouvoir de déblocage)", default=0
    )
    pedagogical_telemetry_consent = models.CharField(
        max_length=10, choices=CONSENT_CHOICES, default="denied"
    )
    voice_research_consent = models.CharField(
        max_length=10, choices=CONSENT_CHOICES, default="denied"
    )
    consent_policy_version = models.CharField(max_length=20, default="2026-12")
    consent_updated_at_utc = models.DateTimeField(default=timezone.now)
    created_at_utc = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "pdl_prog_learner_profile"
        verbose_name = "profil apprenant"


class PdlFsrsCard(models.Model):
    """État mémoriel FSRS v5 indépendant par concept et par variété (§4.9)."""

    learner = models.ForeignKey(PdlLearnerProfile, on_delete=models.CASCADE, related_name="fsrs_cards")
    concept = models.ForeignKey(PdlPedagogicalConcept, on_delete=models.PROTECT, related_name="learner_cards")
    variety = models.ForeignKey(PdlVariety, on_delete=models.PROTECT, related_name="+")
    stability_days = models.FloatField(default=1.0)
    difficulty = models.FloatField(default=5.0)
    last_review_utc = models.DateTimeField(null=True, blank=True)
    reps = models.PositiveIntegerField(default=0)
    lapses = models.PositiveIntegerField(default=0)
    consecutive_fails = models.PositiveSmallIntegerField(default=0)
    last_server_seq = models.BigIntegerField(default=0, db_index=True)

    class Meta:
        db_table = "pdl_prog_fsrs_card"
        constraints = [
            models.UniqueConstraint(
                fields=["learner", "concept", "variety"],
                name="uq_pdl_fsrs_learner_concept_variety",
            ),
            models.CheckConstraint(
                condition=models.Q(stability_days__gte=0.1) & models.Q(difficulty__gte=1.0) & models.Q(difficulty__lte=10.0),
                name="chk_pdl_fsrs_card_bounds",
            ),
        ]


class PdlSyncReviewLog(models.Model):
    """Journal append-only idempotent des révisions hors ligne multi-appareils (§4.13.C)."""

    server_seq = models.BigAutoField(primary_key=True)
    event_id = models.UUIDField("clé d'idempotence client", unique=True)
    learner = models.ForeignKey(PdlLearnerProfile, on_delete=models.CASCADE, related_name="sync_logs")
    concept = models.ForeignKey(PdlPedagogicalConcept, on_delete=models.PROTECT, related_name="+")
    variety = models.ForeignKey(PdlVariety, on_delete=models.PROTECT, related_name="+")
    content_uuid = models.UUIDField(null=True, blank=True)
    content_semver = models.CharField(max_length=16, default="1.0.0", validators=[SEMVER_VALIDATOR])
    session_key = models.CharField(max_length=64, blank=True)
    fsrs_grade = models.PositiveSmallIntegerField()
    is_free_recall = models.BooleanField(default=True)
    duration_net_ms = models.PositiveIntegerField(default=0)
    occurred_at_utc = models.DateTimeField()
    invalidated_by_erratum = models.BooleanField(default=False)
    received_at_utc = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "pdl_prog_sync_log"
        ordering = ["server_seq"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(fsrs_grade__gte=1) & models.Q(fsrs_grade__lte=4),
                name="chk_pdl_sync_fsrs_grade_1_4",
            ),
        ]


# ==============================================================================
# DOMAINE 6 — TÉLÉMÉTRIE ANALYTIQUE PSEUDONYMISÉE (`pdl_telem_*`)
# ==============================================================================

class PdlAnonymousTelemetryEvent(models.Model):
    """Silo analytique strictement séparé de toute identité utilisateur (aucune FK vers User/Learner)."""

    event_id = models.UUIDField(primary_key=True, editable=False)
    session_pseudo_id = models.CharField(max_length=32, db_index=True)
    event_type = models.CharField(max_length=40, db_index=True)
    occurred_at_utc = models.DateTimeField(db_index=True)
    content_id = models.CharField(max_length=80, db_index=True)
    content_version = models.CharField(max_length=16)
    variety_code = models.CharField(max_length=3, db_index=True)
    pedagogical_concept_id = models.CharField(max_length=80, db_index=True)
    exercise_modality = models.CharField(max_length=30, blank=True)
    outcome_json = models.JSONField()
    duration_net_ms = models.PositiveIntegerField()
    measurement_quality_json = models.JSONField()
    algorithm_version = models.CharField(max_length=40)
    consent_status_json = models.JSONField()
    ingested_at_utc = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "pdl_telem_event"
        ordering = ["-occurred_at_utc"]
        verbose_name = "événement télémétrique anonymisé"

    @classmethod
    def create_from_validated_payload(cls, payload: dict) -> tuple["PdlAnonymousTelemetryEvent", bool]:
        valid = valider_evenement_telemetrie(payload)
        dt = timezone.datetime.fromisoformat(str(valid["occurred_at_utc"]).replace("Z", "+00:00"))
        return cls.objects.get_or_create(
            event_id=uuid.UUID(str(valid["event_id"])),
            defaults={
                "session_pseudo_id": valid["session_pseudo_id"],
                "event_type": valid["event_type"],
                "occurred_at_utc": dt,
                "content_id": valid["content_id"],
                "content_version": valid["content_version"],
                "variety_code": valid["variety_code"],
                "pedagogical_concept_id": valid["pedagogical_concept_id"],
                "exercise_modality": valid.get("exercise_modality", ""),
                "outcome_json": valid["outcome"],
                "duration_net_ms": valid["duration_net_ms"],
                "measurement_quality_json": valid["measurement_quality"],
                "algorithm_version": valid["algorithm_version"],
                "consent_status_json": valid["consent_status"],
            },
        )

    def clean(self) -> None:
        if not isinstance(self.consent_status_json, dict) or self.consent_status_json.get("pedagogical_telemetry") != "granted":
            raise ValidationError(
                {"consent_status_json": TelemetryValidationError("Consentement pedagogical_telemetry='granted' obligatoire.")}
            )
        if not re.fullmatch(r"^sess_[a-f0-9]{24}$", self.session_pseudo_id or ""):
            raise ValidationError({"session_pseudo_id": "Format pseudonyme sess_<24hex> requis."})
