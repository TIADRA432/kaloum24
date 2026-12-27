"""API JSON légère (zéro dépendance DRF) pour le fonctionnement hors ligne et la gouvernance.

Routes :
- GET  /pulaar/pandialectal/api/v1/manifest/   : variétés actives, packs hors ligne publiés et tombstones
- POST /pulaar/pandialectal/api/v1/evaluate/   : diagnostic orthographique NFC à 4 niveaux
- POST /pulaar/pandialectal/api/v1/sync/push/  : ingestion idempotente d'événements hors ligne + rejeu FSRS v5
- GET  /pulaar/pandialectal/api/v1/sync/pull/  : delta de cartes FSRS et tombstones depuis `since_seq`
- POST /pulaar/pandialectal/api/v1/telemetry/  : collecte analytique pseudonymisée sur opt-in strict
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone as dt_tz

from django.db import transaction
from django.http import HttpRequest, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .core.fsrs import ALGORITHM_VERSION, ReviewEventRecord, replay_review_events, retrievability
from .core.orthography import evaluer_saisie_pulaar
from .core.telemetry import TelemetryValidationError
from .models import (
    PdlAnonymousTelemetryEvent,
    PdlCulturalNode,
    PdlFsrsCard,
    PdlLearnerProfile,
    PdlOfflinePack,
    PdlPedagogicalConcept,
    PdlSyncReviewLog,
    PdlVariety,
    PdlWithdrawalTombstone,
)


def _json_body(request: HttpRequest) -> tuple[dict | None, JsonResponse | None]:
    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, JsonResponse({"error": "JSON invalide."}, status=400)
    if not isinstance(data, dict):
        return None, JsonResponse({"error": "Objet JSON attendu."}, status=400)
    return data, None


@require_GET
def manifest_view(request: HttpRequest) -> JsonResponse:
    """Expose uniquement les ressources publiées et les tombstones de retrait hors ligne."""
    since_tombstone = max(0, int(request.GET.get("since_tombstone_seq", "0") or 0))
    varieties = [
        {
            "code": v.code,
            "name_fr": v.name_fr,
            "name_en": v.name_en,
            "autonym": v.autonym,
            "orthography_standard_code": v.orthography_standard_code,
            "has_plural_verb_initial_mutation": v.has_plural_verb_initial_mutation,
            "is_reference_track": v.is_reference_track,
            "is_comparison_enabled": v.is_comparison_enabled,
        }
        for v in PdlVariety.objects.all()
    ]
    packs = [
        {
            "pack_code": p.pack_code,
            "variety_code": p.variety.code,
            "unit_slug": p.unit_slug,
            "semver": p.semver,
            "codec": p.codec,
            "size_bytes": p.size_bytes,
            "sha256_hex": p.sha256_hex,
            "download_url": p.download_url,
        }
        for p in PdlOfflinePack.objects.filter(is_active=True).select_related("variety")
    ]
    tombstones = [
        {
            "server_seq": t.server_seq,
            "target_type": t.target_type,
            "target_uuid": str(t.target_uuid),
            "reason": t.reason,
        }
        for t in PdlWithdrawalTombstone.objects.filter(server_seq__gt=since_tombstone)[:500]
    ]
    return JsonResponse(
        {
            "algorithm_version": ALGORITHM_VERSION,
            "server_time_utc": datetime.now(dt_tz.utc).isoformat(),
            "varieties": varieties,
            "offline_packs": packs,
            "withdrawal_tombstones": tombstones,
        }
    )


@csrf_exempt
@require_POST
def evaluate_orthography_view(request: HttpRequest) -> JsonResponse:
    """Évalue une saisie Pulaar selon les 4 niveaux (EXACT, ORTHO_VARIANT, NEAR_MISS, LINGUISTIC_ERROR)."""
    data, err = _json_body(request)
    if err:
        return err
    result = evaluer_saisie_pulaar(
        saisie=str(data.get("input", "")),
        attendu=str(data.get("expected", "")),
        variantes=data.get("variants") if isinstance(data.get("variants"), list) else [],
        cible_phonologique=data.get("phonological_focus"),
        numero_essai=max(1, int(data.get("attempt_number", 1))),
    )
    return JsonResponse(result)


@csrf_exempt
@require_POST
def sync_push_view(request: HttpRequest) -> JsonResponse:
    """Ingestion idempotente d'un lot d'événements hors ligne et recalcul déterministe FSRS v5."""
    data, err = _json_body(request)
    if err:
        return err

    try:
        learner_uuid = uuid.UUID(str(data.get("pseudo_learner_uuid", "")))
    except ValueError:
        return JsonResponse({"error": "pseudo_learner_uuid invalide."}, status=400)

    events = data.get("events")
    if not isinstance(events, list) or len(events) > 100:
        return JsonResponse({"error": "Liste 'events' requise (1 à 100 événements max par lot)."}, status=400)

    ref_variety = PdlVariety.objects.filter(is_reference_track=True).first() or PdlVariety.objects.first()
    if ref_variety is None:
        return JsonResponse({"error": "Référentiel des variétés non initialisé."}, status=503)

    learner, _ = PdlLearnerProfile.objects.get_or_create(
        pseudo_learner_uuid=learner_uuid,
        defaults={"active_variety": ref_variety},
    )

    varieties_by_code = {v.code: v for v in PdlVariety.objects.all()}
    concept_codes = {str(ev.get("concept_code", "")) for ev in events if isinstance(ev, dict)}
    concepts_by_code = {
        c.code: c for c in PdlPedagogicalConcept.objects.filter(code__in=concept_codes)
    }

    acked_ids: list[str] = []
    touched_pairs: set[tuple[int, int]] = set()
    max_seq = 0

    with transaction.atomic():
        for raw in events:
            if not isinstance(raw, dict):
                continue
            try:
                ev_uuid = uuid.UUID(str(raw["event_id"]))
                grade = int(raw["fsrs_grade"])
                occ_dt = datetime.fromisoformat(str(raw["occurred_at_utc"]).replace("Z", "+00:00"))
            except (KeyError, ValueError, TypeError):
                return JsonResponse({"error": f"Événement mal formé : {raw}"}, status=400)

            if grade not in (1, 2, 3, 4):
                return JsonResponse({"error": "fsrs_grade doit être compris entre 1 et 4."}, status=400)

            concept = concepts_by_code.get(str(raw.get("concept_code", "")))
            variety = varieties_by_code.get(str(raw.get("variety_code", "")))
            if concept is None or variety is None:
                return JsonResponse({"error": "concept_code ou variety_code inconnu."}, status=400)

            log_obj, created = PdlSyncReviewLog.objects.get_or_create(
                event_id=ev_uuid,
                defaults={
                    "learner": learner,
                    "concept": concept,
                    "variety": variety,
                    "content_semver": str(raw.get("content_semver", "1.0.0"))[:16],
                    "session_key": str(raw.get("session_id", ""))[:64],
                    "fsrs_grade": grade,
                    "is_free_recall": bool(raw.get("is_free_recall", True)),
                    "duration_net_ms": max(0, int(raw.get("duration_net_ms", 0))),
                    "occurred_at_utc": occ_dt,
                    "invalidated_by_erratum": bool(raw.get("invalidated_by_erratum", False)),
                },
            )
            acked_ids.append(str(ev_uuid))
            max_seq = max(max_seq, log_obj.server_seq)
            if created:
                touched_pairs.add((concept.pk, variety.pk))

        # Rejeu FSRS v5 déterministe sur l'union complète des événements de chaque carte touchée
        updated_cards = []
        for concept_pk, variety_pk in touched_pairs:
            logs = list(
                PdlSyncReviewLog.objects.filter(
                    learner=learner, concept_id=concept_pk, variety_id=variety_pk
                ).order_by("occurred_at_utc", "event_id")
            )
            records = [
                ReviewEventRecord(
                    event_id=str(l.event_id),
                    occurred_at_utc=l.occurred_at_utc.timestamp(),
                    fsrs_grade=l.fsrs_grade,
                    is_free_recall=l.is_free_recall,
                    session_id=l.session_key,
                    invalidated_by_erratum=l.invalidated_by_erratum,
                )
                for l in logs
            ]
            replayed = replay_review_events(records)
            last_seq = max(l.server_seq for l in logs)
            last_dt = datetime.fromtimestamp(replayed.last_review_utc, tz=dt_tz.utc) if replayed.last_review_utc else None
            card_obj, _ = PdlFsrsCard.objects.update_or_create(
                learner=learner,
                concept_id=concept_pk,
                variety_id=variety_pk,
                defaults={
                    "stability_days": replayed.stability_days,
                    "difficulty": replayed.difficulty,
                    "last_review_utc": last_dt,
                    "reps": replayed.reps,
                    "lapses": replayed.lapses,
                    "consecutive_fails": replayed.consecutive_fails,
                    "last_server_seq": last_seq,
                },
            )
            updated_cards.append(
                {
                    "concept_code": card_obj.concept.code,
                    "variety_code": card_obj.variety.code,
                    "stability_days": card_obj.stability_days,
                    "difficulty": card_obj.difficulty,
                    "reps": card_obj.reps,
                    "lapses": card_obj.lapses,
                    "last_server_seq": card_obj.last_server_seq,
                }
            )

    return JsonResponse(
        {
            "acknowledged_event_ids": acked_ids,
            "server_seq_cursor": max_seq,
            "updated_cards": updated_cards,
        }
    )


@require_GET
def sync_pull_view(request: HttpRequest) -> JsonResponse:
    """Renvoie l'état delta des cartes FSRS et les portes culturelles débloquées par maîtrise réelle."""
    try:
        learner_uuid = uuid.UUID(str(request.GET.get("pseudo_learner_uuid", "")))
    except ValueError:
        return JsonResponse({"error": "pseudo_learner_uuid requis."}, status=400)

    since_seq = max(0, int(request.GET.get("since_seq", "0") or 0))
    learner = PdlLearnerProfile.objects.filter(pseudo_learner_uuid=learner_uuid).first()
    if learner is None:
        return JsonResponse({"cards": [], "unlocked_cultural_slugs": [], "server_seq_cursor": since_seq})

    now_ts = datetime.now(dt_tz.utc).timestamp()
    all_cards = list(
        PdlFsrsCard.objects.filter(learner=learner).select_related("concept", "variety")
    )
    delta_cards = [
        {
            "concept_code": c.concept.code,
            "variety_code": c.variety.code,
            "stability_days": c.stability_days,
            "difficulty": c.difficulty,
            "reps": c.reps,
            "lapses": c.lapses,
            "last_review_utc": c.last_review_utc.isoformat() if c.last_review_utc else None,
            "last_server_seq": c.last_server_seq,
        }
        for c in all_cards
        if c.last_server_seq > since_seq
    ]

    mastery_map: dict[str, tuple[float, float]] = {}
    for c in all_cards:
        if c.variety_id == learner.active_variety_id and c.last_review_utc:
            dt_days = max(0.0, (now_ts - c.last_review_utc.timestamp()) / 86_400.0)
            mastery_map[c.concept.code] = (retrievability(dt_days, c.stability_days), c.stability_days)

    unlocked_slugs = [
        node.slug
        for node in PdlCulturalNode.objects.published()
        if node.is_unlocked_for_cards(mastery_map)
    ]
    max_seq = max([since_seq] + [c.last_server_seq for c in all_cards])
    return JsonResponse(
        {
            "cards": delta_cards,
            "unlocked_cultural_slugs": unlocked_slugs,
            "server_seq_cursor": max_seq,
        }
    )


@csrf_exempt
@require_POST
def telemetry_ingest_view(request: HttpRequest) -> JsonResponse:
    """Ingère uniquement les événements conformes à LearningTelemetryEventV1 avec consentement accordé."""
    data, err = _json_body(request)
    if err:
        return err
    try:
        ev, created = PdlAnonymousTelemetryEvent.create_from_validated_payload(data)
    except TelemetryValidationError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    return JsonResponse({"event_id": str(ev.event_id), "created": created}, status=201 if created else 200)
