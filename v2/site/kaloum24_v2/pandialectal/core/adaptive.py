"""Moteur adaptatif de session (Livrable 3 — §4.7, §4.8 et §4.10).

Sépare strictement :
1. EngineConfig : seuils paramétrables ;
2. AttemptObservation / UserAdaptiveState : signaux pédagogiques observés (isolés des XP) ;
3. Les 8 fonctions de décision obligatoires avec protection Cold-Start (N < 15).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from statistics import median
from typing import Any

from .fsrs import FsrsCardState, initialize_card_with_transfer, retrievability, review_card


@dataclass(frozen=True)
class EngineConfig:
    cold_start_min_samples: int = 15
    outlier_max_latency_ms: int = 45_000
    target_retrievability: float = 0.90

    # Accélération pédagogique
    accel_min_accuracy: float = 0.90
    accel_min_sessions: int = 3
    accel_min_session_gap_hours: float = 4.0
    accel_max_latency_ratio: float = 1.00
    accel_test_pass_score: float = 0.85

    # Fatigue / difficulté
    fatigue_window_size: int = 6
    fatigue_latency_ratio: float = 1.40
    concept_consecutive_fails: int = 3
    format_max_abandons_in_session: int = 2
    long_session_minutes: float = 22.0
    long_session_min_accuracy: float = 0.65
    recovery_consecutive_successes: int = 3

    # Mode défi
    challenge_window_size: int = 20
    challenge_unlock_accuracy: float = 0.85
    challenge_exit_consecutive_fails: int = 2

    # Transfert inter-variétés
    transfer_tau_identical: float = 0.35
    transfer_tau_regular_shift: float = 0.15
    transfer_max_initial_stability_days: float = 7.0


@dataclass(frozen=True)
class AttemptObservation:
    item_id: str
    unit_id: str
    session_id: str
    timestamp_utc: float
    variety_code: str
    exercise_type: str
    primary_concept_id: str
    outcome: str  # EXACT | ORTHO_VARIANT | NEAR_MISS_RETRY_OK | WRONG | ABANDONED
    is_free_recall: bool = True
    is_core_concept: bool = True
    total_ms: int = 3000
    audio_play_ms: int = 0
    attempt_number: int = 1


@dataclass
class CompletedUnitSessionSummary:
    session_id: str
    unit_id: str
    ended_at_utc: float
    accuracy: float
    core_concept_failures: int
    attempts: list[tuple[AttemptObservation, dict[str, Any]]] = field(default_factory=list)


@dataclass
class SessionTracker:
    session_id: str
    started_at_utc: float
    mode: str = "NORMAL"  # NORMAL | SUPPORT_FATIGUE | CHALLENGE
    at_lesson_boundary: bool = False
    consecutive_errors: int = 0
    consecutive_unassisted_successes: int = 0
    last_concept_id: str | None = None
    last_card: FsrsCardState | None = None
    abandons_by_type: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    recorded: list[tuple[AttemptObservation, dict[str, Any]]] = field(default_factory=list)
    review_items_count: int = 0

    def record(self, attempt: AttemptObservation, perf: dict[str, Any], card: FsrsCardState, is_review: bool = False) -> None:
        self.recorded.append((attempt, perf))
        self.last_concept_id = attempt.primary_concept_id
        self.last_card = card
        if is_review:
            self.review_items_count += 1

        if attempt.outcome == "ABANDONED":
            self.abandons_by_type[attempt.exercise_type] += 1
            self.consecutive_unassisted_successes = 0
            return

        if perf["is_correct"]:
            self.consecutive_errors = 0
            if attempt.attempt_number == 1 and attempt.outcome in ("EXACT", "ORTHO_VARIANT"):
                self.consecutive_unassisted_successes += 1
            else:
                self.consecutive_unassisted_successes = 0
        else:
            self.consecutive_errors += 1
            self.consecutive_unassisted_successes = 0

    def duration_minutes(self, now_utc: float) -> float:
        return max(0.0, (now_utc - self.started_at_utc) / 60.0)

    @property
    def review_ratio(self) -> float:
        if not self.recorded:
            return 0.0
        return self.review_items_count / len(self.recorded)

    def last_valid_attempts(self, n: int) -> list[tuple[AttemptObservation, dict[str, Any]]]:
        valids = [(a, p) for (a, p) in self.recorded if not p["is_outlier"]]
        return valids[-n:]

    def rolling_accuracy(self, n: int) -> float:
        recent = [p["is_correct"] for (a, p) in self.recorded if a.outcome != "ABANDONED"][-n:]
        if not recent:
            return 1.0
        return sum(1.0 for ok in recent if ok) / len(recent)


@dataclass
class UserAdaptiveState:
    active_variety: str = "fuc"
    cards: dict[tuple[str, str], FsrsCardState] = field(default_factory=dict)
    latency_history: dict[str, list[int]] = field(default_factory=lambda: defaultdict(list))
    dialect_relations: dict[tuple[str, str, str], str] = field(default_factory=dict)
    unit_sessions: dict[str, list[CompletedUnitSessionSummary]] = field(default_factory=lambda: defaultdict(list))
    recent_outcomes: list[float] = field(default_factory=list)
    accel_cooldown_lessons: int = 0
    current_session: SessionTracker = field(default_factory=lambda: SessionTracker("init", 0.0))

    def get_distinct_sessions(self, unit_id: str, min_gap_h: float) -> list[CompletedUnitSessionSummary]:
        raw = sorted(self.unit_sessions.get(unit_id, []), key=lambda s: s.ended_at_utc)
        distinct: list[CompletedUnitSessionSummary] = []
        for s in raw:
            if not distinct or (s.ended_at_utc - distinct[-1].ended_at_utc) >= min_gap_h * 3600.0:
                distinct.append(s)
        return distinct


def compute_performance(attempt: AttemptObservation, cfg: EngineConfig = EngineConfig()) -> dict[str, Any]:
    """(1) Calcule la performance normalisée d'une tentative (hors XP de gamification)."""
    net_ms = max(250, int(attempt.total_ms) - int(attempt.audio_play_ms))
    is_outlier = (net_ms > cfg.outlier_max_latency_ms) or (attempt.outcome == "ABANDONED")

    if attempt.outcome in ("EXACT", "ORTHO_VARIANT"):
        pedagogical_score = 1.0
        fsrs_grade = 4 if (attempt.is_free_recall and attempt.attempt_number == 1) else 3
    elif attempt.outcome == "NEAR_MISS_RETRY_OK":
        pedagogical_score = 0.75
        fsrs_grade = 2
    else:
        pedagogical_score = 0.0
        fsrs_grade = 1

    return {
        "pedagogical_score": pedagogical_score,
        "fsrs_grade": fsrs_grade,
        "net_ms": net_ms,
        "is_outlier": is_outlier,
        "is_correct": pedagogical_score >= 0.75,
    }


def has_sufficient_latency_data(
    user_state: UserAdaptiveState,
    exercise_type: str,
    cfg: EngineConfig = EngineConfig(),
) -> bool:
    """(8) Vérifie si l'échantillon personnel est suffisant (garde-fou Cold-Start)."""
    return len(user_state.latency_history.get(exercise_type, ())) >= cfg.cold_start_min_samples


def update_individual_indicators(
    user_state: UserAdaptiveState,
    attempt: AttemptObservation,
    perf: dict[str, Any],
    cfg: EngineConfig = EngineConfig(),
    is_review: bool = False,
) -> FsrsCardState:
    """(2) Met à jour les médianes de latence personnelles, les cartes FSRS et la session."""
    if not perf["is_outlier"]:
        hist = user_state.latency_history[attempt.exercise_type]
        hist.append(perf["net_ms"])
        if len(hist) > 60:
            del hist[:-60]

    card_key = (attempt.primary_concept_id, attempt.variety_code)
    card = user_state.cards.get(card_key)
    if card is None:
        ref_s = None
        rel = None
        if attempt.variety_code != "fuc":
            ref_card = user_state.cards.get((attempt.primary_concept_id, "fuc"))
            ref_s = ref_card.stability_days if ref_card else None
            rel = user_state.dialect_relations.get((attempt.primary_concept_id, "fuc", attempt.variety_code))
        card = initialize_card_with_transfer(
            ref_stability_days=ref_s,
            relation_type=rel,
            tau_identical=cfg.transfer_tau_identical,
            tau_regular_shift=cfg.transfer_tau_regular_shift,
            max_initial_stability_days=cfg.transfer_max_initial_stability_days,
        )
        user_state.cards[card_key] = card

    if attempt.outcome != "ABANDONED":
        review_card(
            card=card,
            grade=perf["fsrs_grade"],
            is_free_recall=attempt.is_free_recall,
            occurred_at_utc=attempt.timestamp_utc,
            session_id=attempt.session_id,
        )
        user_state.recent_outcomes.append(1.0 if perf["is_correct"] else 0.0)
        if len(user_state.recent_outcomes) > cfg.challenge_window_size:
            del user_state.recent_outcomes[:-cfg.challenge_window_size]

    user_state.current_session.record(attempt, perf, card, is_review=is_review)
    return card


def detect_stable_mastery(
    user_state: UserAdaptiveState,
    unit_id: str,
    cfg: EngineConfig = EngineConfig(),
) -> dict[str, Any]:
    """(3) Détecte une maîtrise stable confirmée sur au moins 3 sessions distinctes."""
    sessions = user_state.get_distinct_sessions(unit_id, min_gap_h=cfg.accel_min_session_gap_hours)
    if len(sessions) < cfg.accel_min_sessions:
        return {"mastered": False, "reason": "INSUFFICIENT_DISTINCT_SESSIONS"}

    recent = sessions[-cfg.accel_min_sessions:]
    for s in recent:
        if s.accuracy < cfg.accel_min_accuracy:
            return {"mastered": False, "reason": "ACCURACY_BELOW_THRESHOLD"}
        if s.core_concept_failures > 0:
            return {"mastered": False, "reason": "CORE_CONCEPT_UNSTABLE"}

    ratios: list[float] = []
    for s in recent:
        for att, perf in s.attempts:
            if not perf["is_outlier"] and has_sufficient_latency_data(user_state, att.exercise_type, cfg):
                med = float(median(user_state.latency_history[att.exercise_type]))
                if med > 0:
                    ratios.append(perf["net_ms"] / med)

    if not ratios:
        return {"mastered": False, "reason": "INSUFFICIENT_LATENCY_BASELINE"}
    if float(median(ratios)) > cfg.accel_max_latency_ratio:
        return {"mastered": False, "reason": "FLUENCY_NOT_CONSOLIDATED"}

    return {"mastered": True, "reason": "STABLE_HIGH_ACCURACY_AND_FLUENCY"}


def detect_probable_fatigue_or_struggle(
    user_state: UserAdaptiveState,
    now_utc: float,
    cfg: EngineConfig = EngineConfig(),
) -> dict[str, Any]:
    """(4) Identifie une fatigue probable ou un blocage conceptuel/format."""
    sess = user_state.current_session

    if sess.last_card and sess.last_card.consecutive_fails >= cfg.concept_consecutive_fails:
        return {"triggered": True, "cause": "CONCEPT_BLOCK", "concept_id": sess.last_concept_id}

    for ex_type, abandons in sess.abandons_by_type.items():
        if abandons >= cfg.format_max_abandons_in_session:
            return {"triggered": True, "cause": "FORMAT_FRICTION", "exercise_type": ex_type}

    if (
        sess.duration_minutes(now_utc) >= cfg.long_session_minutes
        and sess.rolling_accuracy(8) < cfg.long_session_min_accuracy
    ):
        return {"triggered": True, "cause": "SESSION_OVERLOAD"}

    window = sess.last_valid_attempts(cfg.fatigue_window_size)
    if len(window) == cfg.fatigue_window_size and sum(1 for (_, p) in window if not p["is_correct"]) >= 1:
        ratios: list[float] = []
        for att, perf in window:
            if has_sufficient_latency_data(user_state, att.exercise_type, cfg):
                med = float(median(user_state.latency_history[att.exercise_type]))
                if med > 0:
                    ratios.append(perf["net_ms"] / med)
        if len(ratios) >= 4 and float(median(ratios)) >= cfg.fatigue_latency_ratio:
            return {"triggered": True, "cause": "LATENCY_DRIFT_FATIGUE"}

    return {"triggered": False, "cause": None}


def get_due_spaced_reviews(
    user_state: UserAdaptiveState,
    now_utc: float,
    variety_code: str | None = None,
    cfg: EngineConfig = EngineConfig(),
) -> list[str]:
    """(5) Retourne les concepts arrivés à échéance FSRS pour la variété demandée."""
    target_variety = variety_code or user_state.active_variety
    due: list[tuple[float, str]] = []
    for (concept_id, v_code), card in user_state.cards.items():
        if v_code != target_variety or card.last_review_utc is None:
            continue
        elapsed_days = max(0.0, (now_utc - card.last_review_utc) / 86_400.0)
        r_now = retrievability(elapsed_days, card.stability_days)
        if r_now <= cfg.target_retrievability:
            due.append((r_now, concept_id))
    due.sort(key=lambda item: (item[0], item[1]))
    return [concept_id for (_, concept_id) in due]


def should_offer_acceleration_test(
    user_state: UserAdaptiveState,
    unit_id: str,
    cfg: EngineConfig = EngineConfig(),
) -> bool:
    """(6) Détermine s'il faut proposer (sans jamais imposer) un test d'accélération."""
    if user_state.accel_cooldown_lessons > 0:
        return False
    return bool(detect_stable_mastery(user_state, unit_id, cfg)["mastered"])


def select_next_activity(
    user_state: UserAdaptiveState,
    unit_id: str,
    now_utc: float,
    cfg: EngineConfig = EngineConfig(),
) -> dict[str, Any]:
    """(7) Adapte la prochaine activité et fournit la clé d'explication transparente."""
    sess = user_state.current_session

    if (
        sess.mode == "SUPPORT_FATIGUE"
        and sess.consecutive_unassisted_successes >= cfg.recovery_consecutive_successes
    ):
        sess.mode = "NORMAL"

    if sess.mode == "CHALLENGE" and sess.consecutive_errors >= cfg.challenge_exit_consecutive_fails:
        sess.mode = "NORMAL"
        return {
            "decision": "EXIT_CHALLENGE_GRACEFULLY",
            "mode": sess.mode,
            "user_explanation_key": "adapt.challenge_pause_no_penalty",
            "target_concept_id": sess.last_concept_id,
            "challenge_opt_in_available": False,
        }

    struggle = detect_probable_fatigue_or_struggle(user_state, now_utc, cfg)
    if struggle["triggered"]:
        sess.mode = "SUPPORT_FATIGUE"
        if struggle["cause"] == "CONCEPT_BLOCK":
            return {
                "decision": "CONCEPT_SCAFFOLDING",
                "mode": sess.mode,
                "user_explanation_key": "adapt.concept_explained_differently",
                "target_concept_id": struggle["concept_id"],
                "challenge_opt_in_available": False,
            }
        if struggle["cause"] == "FORMAT_FRICTION":
            return {
                "decision": "SWITCH_EXERCISE_FORMAT",
                "mode": sess.mode,
                "user_explanation_key": "adapt.switched_exercise_format",
                "excluded_exercise_type": struggle["exercise_type"],
                "target_concept_id": sess.last_concept_id,
                "challenge_opt_in_available": False,
            }
        return {
            "decision": "OFFER_LIGHT_REVIEW_OR_BREAK",
            "mode": sess.mode,
            "user_explanation_key": "adapt.fatigue_light_audio_or_pause",
            "target_concept_id": sess.last_concept_id,
            "challenge_opt_in_available": False,
        }

    if sess.at_lesson_boundary and should_offer_acceleration_test(user_state, unit_id, cfg):
        return {
            "decision": "PROPOSE_ACCELERATION_TEST",
            "mode": sess.mode,
            "user_explanation_key": "adapt.offer_acceleration_probe",
            "unit_id": unit_id,
            "challenge_opt_in_available": False,
        }

    due_concepts = get_due_spaced_reviews(user_state, now_utc, user_state.active_variety, cfg)
    if due_concepts and sess.review_ratio < 0.30:
        return {
            "decision": "SPACED_REPETITION_REVIEW",
            "mode": sess.mode,
            "user_explanation_key": "adapt.spaced_memory_refresh",
            "target_concept_id": due_concepts[0],
            "challenge_opt_in_available": False,
        }

    challenge_ready = (
        sess.mode == "NORMAL"
        and len(user_state.recent_outcomes) == cfg.challenge_window_size
        and (sum(user_state.recent_outcomes) / cfg.challenge_window_size) >= cfg.challenge_unlock_accuracy
    )
    return {
        "decision": "CONTINUE_PROGRESSION",
        "mode": sess.mode,
        "user_explanation_key": None,
        "target_concept_id": None,
        "challenge_opt_in_available": challenge_ready,
    }
