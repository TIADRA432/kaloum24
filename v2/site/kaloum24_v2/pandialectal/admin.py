"""Enregistrement Django Admin de gouvernance pour Pulaar Pandialectal."""
from django.contrib import admin

from .models import (
    PdlAudioRecording,
    PdlContributor,
    PdlCourse,
    PdlCrossVarietyAlignment,
    PdlCulturalNode,
    PdlDocumentarySource,
    PdlExercise,
    PdlFpicConsent,
    PdlLesson,
    PdlLevel,
    PdlLexicalForm,
    PdlLicense,
    PdlMorphologicalRule,
    PdlNounClass,
    PdlOfflinePack,
    PdlOrthographicVariant,
    PdlPedagogicalConcept,
    PdlRegion,
    PdlSpeaker,
    PdlUnit,
    PdlValidationReview,
    PdlVariety,
    PdlWithdrawalTombstone,
)


@admin.register(PdlVariety)
class PdlVarietyAdmin(admin.ModelAdmin):
    list_display = ("code", "name_fr", "orthography_standard_code", "is_reference_track", "is_comparison_enabled")
    search_fields = ("code", "name_fr", "autonym")


@admin.register(PdlNounClass)
class PdlNounClassAdmin(admin.ModelAdmin):
    list_display = ("marker", "variety", "canonical_initial_grade", "definite_determiner", "pedagogical_wave")
    list_filter = ("variety", "pedagogical_wave", "canonical_initial_grade")
    search_fields = ("marker", "semantic_category_fr")


@admin.register(PdlMorphologicalRule)
class PdlMorphologicalRuleAdmin(admin.ModelAdmin):
    list_display = ("code", "variety", "rule_family", "grade_continuant", "grade_occlusive", "grade_prenasalized")
    list_filter = ("variety", "rule_family")


@admin.register(PdlFpicConsent)
class PdlFpicConsentAdmin(admin.ModelAdmin):
    list_display = (
        "reference_code",
        "contributor",
        "variety_code",
        "compensation_agreed_beforehand",
        "app_distribution_granted",
        "tts_cloning_granted",
        "revoked_at_utc",
    )
    list_filter = ("variety_code", "app_distribution_granted", "tts_cloning_granted")


@admin.register(PdlLexicalForm)
class PdlLexicalFormAdmin(admin.ModelAdmin):
    list_display = ("canonical_form", "variety", "pos_code", "noun_class", "linguistic_validation_status", "semver")
    list_filter = ("variety", "pos_code", "linguistic_validation_status")
    search_fields = ("canonical_form", "tolerant_search_key")


admin.site.register(
    [
        PdlLicense,
        PdlDocumentarySource,
        PdlContributor,
        PdlValidationReview,
        PdlWithdrawalTombstone,
        PdlRegion,
        PdlOrthographicVariant,
        PdlCrossVarietyAlignment,
        PdlSpeaker,
        PdlAudioRecording,
        PdlOfflinePack,
        PdlCourse,
        PdlLevel,
        PdlUnit,
        PdlPedagogicalConcept,
        PdlLesson,
        PdlExercise,
        PdlCulturalNode,
    ]
)
