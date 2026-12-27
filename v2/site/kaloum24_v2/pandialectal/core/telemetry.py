"""Validation stricte des événements de télémétrie pseudonymisée (Livrable 3 — §4.11).

Garantit :
- Conformité au contrat LearningTelemetryEventV1 ;
- Interdiction absolue d'ingérer un événement si pedagogical_telemetry != "granted" ;
- Interdiction de tout champ PII non autorisé (email, nom, ip, audio brut, user_id).
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Any

ALLOWED_TOP_KEYS = frozenset({
    "event_id",
    "session_pseudo_id",
    "event_type",
    "occurred_at_utc",
    "content_id",
    "content_version",
    "variety_code",
    "pedagogical_concept_id",
    "exercise_modality",
    "outcome",
    "duration_net_ms",
    "measurement_quality",
    "algorithm_version",
    "consent_status",
})

REQUIRED_TOP_KEYS = ALLOWED_TOP_KEYS - {"exercise_modality"}

VALID_EVENT_TYPES = frozenset({
    "exercise_attempt",
    "spaced_review_attempt",
    "comparison_listen_check",
    "acceleration_probe_result",
    "adaptive_intervention_shown",
    "cultural_node_unlocked",
})

VALID_MODALITIES = frozenset({
    "recognition_qcm",
    "audio_minimal_pair",
    "guided_morphology",
    "free_written_recall",
    "oral_self_compare",
})

VALID_RESULTS = frozenset({
    "exact",
    "orthographic_variant",
    "near_miss_corrected",
    "incorrect",
    "abandoned",
    "completed",
})

VALID_ERROR_CATEGORIES = frozenset({
    None,
    "hooked_consonant",
    "vowel_length",
    "gemination",
    "noun_class_agreement",
    "initial_mutation",
    "verbal_extension",
    "lexical_confusion",
})

_SESSION_RE = re.compile(r"^sess_[a-f0-9]{24}$")
_ID_RE = re.compile(r"^[a-z0-9_.:-]{4,80}$")
_SEMVER_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
_ISO3_RE = re.compile(r"^[a-z]{3}$")
_ALGO_RE = re.compile(r"^fsrs5-pulaar-[0-9]+\.[0-9]+\.[0-9]+$")


class TelemetryValidationError(ValueError):
    """Erreur levée lorsqu'un événement viole le contrat de confidentialité ou le schéma."""


def valider_evenement_telemetrie(payload: dict[str, Any]) -> dict[str, Any]:
    """Valide un dictionnaire d'événement conformément au JSON Schema LearningTelemetryEventV1."""
    if not isinstance(payload, dict):
        raise TelemetryValidationError("L'événement doit être un objet JSON.")

    extra = set(payload.keys()) - ALLOWED_TOP_KEYS
    if extra:
        raise TelemetryValidationError(f"Champs non autorisés détectés (protection PII) : {sorted(extra)}")

    missing = REQUIRED_TOP_KEYS - set(payload.keys())
    if missing:
        raise TelemetryValidationError(f"Champs obligatoires manquants : {sorted(missing)}")

    # Consentement explicite obligatoire avant toute autre inspection
    consent = payload["consent_status"]
    if not isinstance(consent, dict):
        raise TelemetryValidationError("consent_status invalide.")
    if consent.get("pedagogical_telemetry") != "granted":
        raise TelemetryValidationError("Collecte refusée : pedagogical_telemetry n'est pas 'granted'.")
    if consent.get("voice_research_donation") not in ("granted", "denied"):
        raise TelemetryValidationError("voice_research_donation doit valoir 'granted' ou 'denied'.")
    if not isinstance(consent.get("essential_progress_sync"), bool):
        raise TelemetryValidationError("essential_progress_sync doit être un booléen.")
    if not isinstance(consent.get("policy_version"), str) or not consent["policy_version"].strip():
        raise TelemetryValidationError("policy_version obligatoire.")

    try:
        uuid.UUID(str(payload["event_id"]))
    except ValueError as exc:
        raise TelemetryValidationError("event_id doit être un UUID valide.") from exc

    if not _SESSION_RE.fullmatch(str(payload["session_pseudo_id"])):
        raise TelemetryValidationError("session_pseudo_id non conforme au format pseudonyme sess_<24hex>.")

    if payload["event_type"] not in VALID_EVENT_TYPES:
        raise TelemetryValidationError(f"event_type inconnu : {payload['event_type']}")

    try:
        datetime.fromisoformat(str(payload["occurred_at_utc"]).replace("Z", "+00:00"))
    except ValueError as exc:
        raise TelemetryValidationError("occurred_at_utc doit être une date ISO-8601 valide.") from exc

    if not _ID_RE.fullmatch(str(payload["content_id"])):
        raise TelemetryValidationError("content_id invalide.")
    if not _SEMVER_RE.fullmatch(str(payload["content_version"])):
        raise TelemetryValidationError("content_version doit suivre SemVer X.Y.Z.")
    if not _ISO3_RE.fullmatch(str(payload["variety_code"])):
        raise TelemetryValidationError("variety_code doit être un code ISO 639-3 à 3 lettres.")
    if not _ID_RE.fullmatch(str(payload["pedagogical_concept_id"])):
        raise TelemetryValidationError("pedagogical_concept_id invalide.")

    if "exercise_modality" in payload and payload["exercise_modality"] not in VALID_MODALITIES:
        raise TelemetryValidationError("exercise_modality invalide.")

    dur = payload["duration_net_ms"]
    if not isinstance(dur, int) or isinstance(dur, bool) or not (0 <= dur <= 300_000):
        raise TelemetryValidationError("duration_net_ms doit être un entier entre 0 et 300000.")

    outcome = payload["outcome"]
    if not isinstance(outcome, dict) or outcome.get("result") not in VALID_RESULTS:
        raise TelemetryValidationError("outcome.result invalide.")
    score = outcome.get("score_normalized")
    if not isinstance(score, (int, float)) or isinstance(score, bool) or not (0.0 <= float(score) <= 1.0):
        raise TelemetryValidationError("outcome.score_normalized doit être compris entre 0.0 et 1.0.")
    att_num = outcome.get("attempt_number")
    if not isinstance(att_num, int) or isinstance(att_num, bool) or not (1 <= att_num <= 5):
        raise TelemetryValidationError("outcome.attempt_number doit être entre 1 et 5.")
    if outcome.get("error_category") not in VALID_ERROR_CATEGORIES:
        raise TelemetryValidationError("outcome.error_category invalide.")

    mq = payload["measurement_quality"]
    if not isinstance(mq, dict):
        raise TelemetryValidationError("measurement_quality invalide.")
    if mq.get("latency_confidence") not in ("high", "low_cold_start", "excluded_idle_outlier"):
        raise TelemetryValidationError("latency_confidence invalide.")
    if not isinstance(mq.get("is_offline_queued"), bool):
        raise TelemetryValidationError("is_offline_queued doit être un booléen.")
    if mq.get("self_reported_confidence") not in (None, "confident", "hesitant"):
        raise TelemetryValidationError("self_reported_confidence invalide.")

    if not _ALGO_RE.fullmatch(str(payload["algorithm_version"])):
        raise TelemetryValidationError("algorithm_version invalide.")

    return payload
