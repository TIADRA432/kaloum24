"""Cœur algorithmique Pulaar Pandialectal (@pulaar/core — miroir Python).

Zéro dépendance externe hors bibliothèque standard Python 3.13 :
- Normalisation Unicode NFC & évaluation orthographique à 4 niveaux (orthography.py)
- Planificateur de répétition espacée FSRS v5 multi-variétés & rejeu hors ligne (fsrs.py)
- Automate adaptatif anti-frustration, cold-start, fatigue et accélération (adaptive.py)
- Validation stricte de la télémétrie pseudonymisée (telemetry.py)
"""
from .adaptive import (
    AttemptObservation,
    EngineConfig,
    SessionTracker,
    UserAdaptiveState,
    compute_performance,
    detect_probable_fatigue_or_struggle,
    detect_stable_mastery,
    get_due_spaced_reviews,
    has_sufficient_latency_data,
    select_next_activity,
    should_offer_acceleration_test,
    update_individual_indicators,
)
from .fsrs import (
    ALGORITHM_VERSION,
    FsrsCardState,
    ReviewEventRecord,
    initialize_card_with_transfer,
    next_interval_days,
    replay_review_events,
    retrievability,
    review_card,
)
from .orthography import (
    HOOKED_LETTERS,
    cle_recherche_tolerante,
    evaluer_saisie_pulaar,
    normaliser_pulaar,
)
from .telemetry import TelemetryValidationError, valider_evenement_telemetrie

__all__ = [
    "ALGORITHM_VERSION",
    "AttemptObservation",
    "EngineConfig",
    "FsrsCardState",
    "HOOKED_LETTERS",
    "ReviewEventRecord",
    "SessionTracker",
    "TelemetryValidationError",
    "UserAdaptiveState",
    "cle_recherche_tolerante",
    "compute_performance",
    "detect_probable_fatigue_or_struggle",
    "detect_stable_mastery",
    "evaluer_saisie_pulaar",
    "get_due_spaced_reviews",
    "has_sufficient_latency_data",
    "initialize_card_with_transfer",
    "next_interval_days",
    "normaliser_pulaar",
    "replay_review_events",
    "retrievability",
    "review_card",
    "select_next_activity",
    "should_offer_acceleration_test",
    "update_individual_indicators",
    "valider_evenement_telemetrie",
]
