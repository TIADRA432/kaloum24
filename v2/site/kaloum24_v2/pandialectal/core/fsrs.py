"""Planificateur FSRS v5 déterministe multi-variétés et résolution de conflits hors ligne.

Implémente exactement le Livrable 3 (§4.9 et §4.10) et le protocole de synchronisation (§4.13.C) :
- Courbe d'oubli puissance FSRS : R(dt, S) = (1 + (19/81) * (dt / S)) ** (-0.5)
- Cloisonnement strict par couple (concept_id, variety_code)
- Initialisation avec facteur de transfert typologique borné tau in {0.0, 0.15, 0.35}
- Protection anti-frustration : jamais deux pénalités de chute sur la même carte dans la même session
- Rejeu déterministe d'un journal fusionné multi-appareils (append-only review log)
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable

ALGORITHM_VERSION = "fsrs5-pulaar-1.0.0"

FSRS_FACTOR = 19.0 / 81.0
FSRS_DECAY = -0.5

MIN_STABILITY_DAYS = 0.1
MAX_STABILITY_DAYS = 3650.0
DEFAULT_INITIAL_STABILITY = 1.0
DEFAULT_INITIAL_DIFFICULTY = 5.0


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


@dataclass
class FsrsCardState:
    stability_days: float = DEFAULT_INITIAL_STABILITY
    difficulty: float = DEFAULT_INITIAL_DIFFICULTY
    last_review_utc: float | None = None
    reps: int = 0
    lapses: int = 0
    consecutive_fails: int = 0
    penalized_in_session_id: str | None = None


@dataclass(frozen=True)
class ReviewEventRecord:
    event_id: str
    occurred_at_utc: float
    fsrs_grade: int  # 1=Again, 2=Hard, 3=Good, 4=Easy
    is_free_recall: bool = True
    session_id: str = ""
    invalidated_by_erratum: bool = False


def retrievability(elapsed_days: float, stability_days: float) -> float:
    """Probabilité de rappel R(dt, S) selon la loi puissance FSRS."""
    s = max(MIN_STABILITY_DAYS, float(stability_days))
    dt = max(0.0, float(elapsed_days))
    return (1.0 + FSRS_FACTOR * (dt / s)) ** FSRS_DECAY


def next_interval_days(stability_days: float, target_retrievability: float = 0.90) -> float:
    """Intervalle optimal (en jours) pour atteindre la rétention cible R*."""
    s = max(MIN_STABILITY_DAYS, float(stability_days))
    r = _clamp(float(target_retrievability), 0.70, 0.99)
    if abs(r - 0.90) < 1e-9:
        return s
    return s * ((r ** (1.0 / FSRS_DECAY) - 1.0) / FSRS_FACTOR)


def initialize_card_with_transfer(
    ref_stability_days: float | None,
    relation_type: str | None = None,
    tau_identical: float = 0.35,
    tau_regular_shift: float = 0.15,
    max_initial_stability_days: float = 7.0,
) -> FsrsCardState:
    """Initialise une carte dans une variété comparative à partir de la maîtrise acquise en fuc."""
    s0 = DEFAULT_INITIAL_STABILITY
    d0 = DEFAULT_INITIAL_DIFFICULTY

    if ref_stability_days is not None and ref_stability_days >= 21.0 and relation_type:
        rel = relation_type.upper()
        if rel == "IDENTICAL":
            bonus = 1.0 + tau_identical * math.log(1.0 + ref_stability_days)
            s0 = min(max_initial_stability_days, s0 * bonus)
        elif rel == "REGULAR_SHIFT":
            bonus = 1.0 + tau_regular_shift * math.log(1.0 + ref_stability_days)
            s0 = min(3.5, s0 * bonus)
            d0 = _clamp(d0 + 1.0, 1.0, 10.0)
        elif rel in ("STRUCTURAL_DIVERGENCE", "LEXICAL_DIVERGENCE"):
            s0 = DEFAULT_INITIAL_STABILITY
            d0 = _clamp(d0 + 1.5, 1.0, 10.0)

    return FsrsCardState(stability_days=round(s0, 6), difficulty=round(d0, 6))


def _update_difficulty(current_d: float, grade: int) -> float:
    delta = -0.85 * (grade - 3.0)
    reverted = 0.90 * (current_d + delta) + 0.10 * DEFAULT_INITIAL_DIFFICULTY
    return _clamp(reverted, 1.0, 10.0)


def review_card(
    card: FsrsCardState,
    grade: int,
    is_free_recall: bool,
    occurred_at_utc: float,
    session_id: str | None = None,
) -> FsrsCardState:
    """Met à jour (S, D) de manière déterministe après une révision."""
    if grade not in (1, 2, 3, 4):
        raise ValueError(f"Grade FSRS invalide : {grade} (attendu 1..4).")

    elapsed_days = 0.0
    if card.last_review_utc is not None:
        elapsed_days = max(0.0, (occurred_at_utc - card.last_review_utc) / 86_400.0)

    r_now = 1.0 if card.last_review_utc is None else retrievability(elapsed_days, card.stability_days)
    new_d = _update_difficulty(card.difficulty, grade)

    if grade == 1:
        card.consecutive_fails += 1
        # Anti-frustration : une seule chute de stabilité par session pour la même carte
        if session_id and card.penalized_in_session_id == session_id:
            card.last_review_utc = occurred_at_utc
            return card

        card.lapses += 1
        new_s = 0.30 * (new_d ** (-0.25)) * (card.stability_days ** 0.70)
        card.stability_days = round(_clamp(new_s, 0.20, max(0.20, card.stability_days)), 6)
        card.difficulty = round(new_d, 6)
        card.last_review_utc = occurred_at_utc
        card.penalized_in_session_id = session_id
        return card

    # Réussite (grades 2=Hard, 3=Good, 4=Easy)
    card.consecutive_fails = 0
    card.reps += 1
    modality_weight = 1.0 if is_free_recall else 0.55
    grade_factor = 0.45 if grade == 2 else (1.30 if grade == 4 else 1.00)

    if card.last_review_utc is None:
        # Première exposition validée
        first_mult = {2: 0.85, 3: 1.60, 4: 2.60}[grade]
        effective_mult = 1.0 + (first_mult - 1.0) * modality_weight
        new_s = max(card.stability_days, card.stability_days * effective_mult)
    else:
        gain = (
            modality_weight
            * grade_factor
            * math.exp(0.95)
            * (11.0 - new_d)
            * (card.stability_days ** (-0.20))
            * (math.exp(0.80 * (1.0 - r_now)) - 1.0)
        )
        new_s = card.stability_days * (1.0 + max(0.05 * modality_weight, gain))

    card.stability_days = round(_clamp(new_s, MIN_STABILITY_DAYS, MAX_STABILITY_DAYS), 6)
    card.difficulty = round(new_d, 6)
    card.last_review_utc = occurred_at_utc
    return card


def replay_review_events(
    events: Iterable[ReviewEventRecord],
    initial_card: FsrsCardState | None = None,
) -> FsrsCardState:
    """Résout les conflits hors ligne multi-appareils en rejouant de façon déterministe
    l'union dédoublonnée et triée des événements de révision."""
    dedup: dict[str, ReviewEventRecord] = {}
    for ev in events:
        if ev.event_id not in dedup:
            dedup[ev.event_id] = ev

    ordered = sorted(dedup.values(), key=lambda e: (e.occurred_at_utc, e.event_id))
    card = FsrsCardState(
        stability_days=initial_card.stability_days if initial_card else DEFAULT_INITIAL_STABILITY,
        difficulty=initial_card.difficulty if initial_card else DEFAULT_INITIAL_DIFFICULTY,
    )
    for ev in ordered:
        if ev.invalidated_by_erratum and ev.fsrs_grade == 1:
            # Un échec causé par une ancienne version erronée du contenu ne pénalise jamais l'élève
            continue
        review_card(
            card=card,
            grade=ev.fsrs_grade,
            is_free_recall=ev.is_free_recall,
            occurred_at_utc=ev.occurred_at_utc,
            session_id=ev.session_id or None,
        )
    return card
