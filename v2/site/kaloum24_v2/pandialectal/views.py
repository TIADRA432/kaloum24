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

from django.core.paginator import Paginator
from django.db import transaction
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .core.fsrs import ALGORITHM_VERSION, ReviewEventRecord, replay_review_events, retrievability
from .core.orthography import cle_recherche_tolerante, evaluer_saisie_pulaar
from .core.telemetry import TelemetryValidationError
from .i18n import SUPPORTED_UI_LANGS, UI_LANGUAGES, get_ui_strings
from .models import (
    PdlAnonymousTelemetryEvent,
    PdlAudioRecording,
    PdlCourse,
    PdlCrossVarietyAlignment,
    PdlCulturalNode,
    PdlExercise,
    PdlFsrsCard,
    PdlLearnerProfile,
    PdlLesson,
    PdlLevel,
    PdlNounClass,
    PdlOfflinePack,
    PdlPedagogicalConcept,
    PdlSyncReviewLog,
    PdlUnit,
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


# ==============================================================================
# LOT 2 — API CURRICULUM HORS LIGNE & VUES INTERACTIVES MOBILE-FIRST
# ==============================================================================

def _ui_lang(request: HttpRequest) -> str:
    raw = (request.GET.get("lang") or request.COOKIES.get("pdl_ui_lang") or "fr").strip().lower()
    return raw if raw in SUPPORTED_UI_LANGS else "fr"


def _render_pdl(request: HttpRequest, template_name: str, context: dict) -> HttpResponse:
    lang = _ui_lang(request)
    ctx = {
        **context,
        "langue_ui": lang,
        "ui": get_ui_strings(lang),
        "ui_languages": UI_LANGUAGES,
        "section": "pandialectal",
    }
    resp = render(request, template_name, ctx)
    explicit = (request.GET.get("lang") or "").strip().lower()
    if explicit in SUPPORTED_UI_LANGS:
        resp.set_cookie("pdl_ui_lang", explicit, max_age=86400 * 90, samesite="Lax")
    return resp


def _capsule_audio_index() -> dict[tuple[str, str], dict[str, str]]:
    """Indexe les pistes audio natives actives (FPIC non révoqué) par (capsule_code, variety_code)."""
    idx: dict[tuple[str, str], dict[str, str]] = {}
    qs = (
        PdlAudioRecording.objects.filter(
            source_locator__startswith="capsule:",
            fpic_consent__revoked_at_utc__isnull=True,
        )
        .exclude(linguistic_validation_status="archived_or_withdrawn")
        .select_related("variety", "speaker")
        .order_by("-created_or_collected_at")
    )
    for rec in qs:
        cap_code = rec.source_locator[len("capsule:"):].strip()
        url = rec.opus_public_url or rec.m4a_public_url
        if cap_code and url:
            key = (cap_code, rec.variety.code)
            if key not in idx:
                idx[key] = {
                    "opus_url": rec.opus_public_url,
                    "m4a_url": rec.m4a_public_url,
                    "url": url,
                    "speaker_code": rec.speaker.code,
                }
    return idx


def _serialize_exercise(ex: PdlExercise) -> dict:
    payload = ex.distractors_or_payload_json or {}
    audio_url = ""
    if (
        ex.audio_id
        and ex.audio
        and ex.audio.linguistic_validation_status != "archived_or_withdrawn"
        and ex.audio.fpic_consent.revoked_at_utc is None
    ):
        audio_url = ex.audio.opus_public_url or ex.audio.m4a_public_url or ""
    return {
        "code": ex.code,
        "order": ex.order,
        "concept_code": ex.primary_concept.code,
        "concept_title": ex.primary_concept.title_fr,
        "modality": ex.modality,
        "phonological_focus": ex.phonological_focus or None,
        "prompt_fr": ex.prompt_fr,
        "expected_canonical": ex.expected_canonical,
        "choices": payload.get("choices", []),
        "variants": payload.get("variants", []),
        "hint": payload.get("hint", ""),
        "explanation_fr": ex.explanation_fr,
        "audio_url": audio_url,
        "validation_status": ex.linguistic_validation_status,
        "source_code": ex.source.code,
        "source_locator": ex.source_locator,
    }


@require_GET
def curriculum_api_view(request: HttpRequest) -> JsonResponse:
    """Export JSON du parcours (complet ou filtré par ?level=PRE_A1|A1|A2|B1|B1_PLUS) pour mise en cache hors-ligne."""
    level_filter = (request.GET.get("level") or "").strip().upper()
    course = PdlCourse.objects.filter(is_active=True).select_related("reference_variety").first()
    levels_out = []
    lesson_urls: list[str] = []
    audio_urls: list[str] = []

    if course:
        levels_qs = (
            PdlLevel.objects.filter(course=course)
            .prefetch_related(
                "units__lessons__exercises__primary_concept",
                "units__lessons__exercises__audio__fpic_consent",
                "units__lessons__source",
                "units__lessons__exercises__source",
            )
            .order_by("order")
        )
        if level_filter:
            levels_qs = levels_qs.filter(code=level_filter)

        for lvl in levels_qs:
            units_out = []
            for unit in lvl.units.all():
                lessons_out = []
                for lesson in unit.lessons.all():
                    lesson_urls.append(reverse("pandialectal:lesson_detail", kwargs={"slug": lesson.slug}))
                    serialized_ex = [_serialize_exercise(ex) for ex in lesson.exercises.all()]
                    for ex_item in serialized_ex:
                        if ex_item["audio_url"]:
                            audio_urls.append(ex_item["audio_url"])
                    lessons_out.append(
                        {
                            "slug": lesson.slug,
                            "order": lesson.order,
                            "title_fr": lesson.title_fr,
                            "title_fuc": lesson.title_fuc,
                            "objective_fr": lesson.objective_fr,
                            "estimated_minutes": lesson.estimated_minutes,
                            "validation_status": lesson.linguistic_validation_status,
                            "source_title": lesson.source.title,
                            "source_locator": lesson.source_locator,
                            "learner_grammar_card_fr": lesson.learner_grammar_card_fr,
                            "linguist_grammar_card_fr": lesson.linguist_grammar_card_fr,
                            "exercises": serialized_ex,
                        }
                    )
                units_out.append(
                    {
                        "slug": unit.slug,
                        "order": unit.order,
                        "title_fr": unit.title_fr,
                        "theme_summary_fr": unit.theme_summary_fr,
                        "lessons": lessons_out,
                    }
                )
            levels_out.append(
                {
                    "code": lvl.code,
                    "title_fr": lvl.title_fr,
                    "is_cefr_official_level": lvl.is_cefr_official_level,
                    "units": units_out,
                }
            )

    comparisons_qs = PdlCrossVarietyAlignment.objects.select_related("anchor_variety", "variety", "source").order_by("capsule_code")
    if level_filter:
        comparisons_qs = comparisons_qs.filter(pedagogical_level_code=level_filter)
    comparisons = [
        {
            "capsule_code": c.capsule_code,
            "anchor_variety": c.anchor_variety.code,
            "target_variety": c.variety.code,
            "anchor_text": c.anchor_text,
            "target_text": c.target_text,
            "meaning_fr": c.meaning_fr,
            "relation_type": c.relation_type,
            "is_tokoraaje": c.capsule_code.startswith("tokoraaje-"),
            "common_vs_varying_note_fr": c.common_vs_varying_note_fr,
            "transfer_tau": c.transfer_tau,
            "validation_status": c.linguistic_validation_status,
            "source_code": c.source.code,
            "source_locator": c.source_locator,
        }
        for c in comparisons_qs
    ]

    nodes_qs = PdlCulturalNode.objects.select_related("source").order_by("pedagogical_level_code", "slug")
    if level_filter:
        nodes_qs = nodes_qs.filter(pedagogical_level_code=level_filter)
    cultural_nodes = [
        {
            "slug": n.slug,
            "genre": n.genre,
            "level": n.pedagogical_level_code,
            "title_fr": n.title_fr,
            "title_fuc": n.title_fuc,
            "required_concepts": n.required_concept_codes_json,
            "min_retrievability_required": n.min_retrievability_required,
            "min_stability_days_required": n.min_stability_days_required,
            "contextual_note_fr": n.contextual_note_fr,
            "validation_status": n.linguistic_validation_status,
            "cultural_validation_status": n.cultural_validation_status,
            "source_code": n.source.code,
            "source_locator": n.source_locator,
        }
        for n in nodes_qs
    ]

    payload = {
        "schema_version": "pandialectal-curriculum-v1",
        "algorithm_version": ALGORITHM_VERSION,
        "generated_at_utc": datetime.now(dt_tz.utc).isoformat(),
        "course_slug": course.slug if course else None,
        "level_filter": level_filter or "ALL",
        "levels": levels_out,
        "lesson_urls": lesson_urls,
        "audio_urls": sorted(set(audio_urls)),
        "comparisons": comparisons,
        "cultural_nodes": cultural_nodes,
    }
    encoded_size = len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    payload["estimated_kb"] = max(1, round(encoded_size / 1024))
    return JsonResponse(payload)


SERVICE_WORKER_JS = """/* Service Worker PWA — Pulaar Pandialectal (Lot 9) */
const CACHE_NAME = "pandialectal-offline-v2";

self.addEventListener("install", (event) => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k.startsWith("pandialectal-offline-") && k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("message", (event) => {
  const data = event.data || {};
  if (data.type === "PURGE_URLS" && Array.isArray(data.urls)) {
    event.waitUntil(
      caches.open(CACHE_NAME).then((cache) => Promise.all(data.urls.map((u) => cache.delete(u))))
    );
  }
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Cache-first pour les ressources statiques Pandialectal
  if (url.pathname.startsWith("/static/pandialectal/")) {
    event.respondWith(
      caches.match(req).then((cached) => cached || fetch(req).then((resp) => {
        if (resp.ok) {
          const copy = resp.clone();
          caches.open(CACHE_NAME).then((c) => c.put(req, copy));
        }
        return resp;
      }))
    );
    return;
  }

  // Network-first avec fallback cache pour les pages et API Pandialectal
  if (url.pathname.startsWith("/pulaar/pandialectal/")) {
    event.respondWith(
      fetch(req)
        .then((resp) => {
          if (resp.ok) {
            const copy = resp.clone();
            caches.open(CACHE_NAME).then((c) => c.put(req, copy));
          }
          return resp;
        })
        .catch(() => caches.match(req))
    );
  }
});
"""


@require_GET
def service_worker_view(request: HttpRequest) -> HttpResponse:
    """Sert le Service Worker PWA avec portée `/pulaar/pandialectal/`."""
    resp = HttpResponse(SERVICE_WORKER_JS, content_type="application/javascript; charset=utf-8")
    resp["Service-Worker-Allowed"] = "/pulaar/pandialectal/"
    resp["Cache-Control"] = "no-cache"
    return resp


@require_GET
def pwa_manifest_view(request: HttpRequest) -> HttpResponse:
    """Manifeste Web App (PWA) installable sur mobile d'entrée de gamme."""
    manifest = {
        "name": "Pulaar Pandialectal — Kaloum24",
        "short_name": "Pulaar Pdl",
        "description": "Apprentissage du Pulaar du Fuuta Tooro et comparatisme Fuuta Jaloo, Maasina & Adamawa, hors-ligne.",
        "start_url": "/pulaar/pandialectal/",
        "scope": "/pulaar/pandialectal/",
        "display": "standalone",
        "background_color": "#FAF8F4",
        "theme_color": "#1A365D",
        "lang": _ui_lang(request),
    }
    return HttpResponse(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        content_type="application/manifest+json; charset=utf-8",
    )


@require_GET
def dashboard_view(request: HttpRequest) -> HttpResponse:
    """Écran A — Tableau de bord Pulaar Pandialectal (mobile-first, hors-ligne prêt)."""
    course = PdlCourse.objects.filter(is_active=True).select_related("reference_variety").first()
    varieties = list(PdlVariety.objects.all())
    levels = []
    lesson_count = 0
    if course:
        levels = list(
            PdlLevel.objects.filter(course=course)
            .prefetch_related("units__lessons__exercises")
            .order_by("order")
        )
        for lvl in levels:
            for u in lvl.units.all():
                lesson_count += u.lessons.count()

    comparison_count = PdlCrossVarietyAlignment.objects.count()
    tokoraaje_count = PdlCrossVarietyAlignment.objects.filter(capsule_code__startswith="tokoraaje-").count()
    culture_count = PdlCulturalNode.objects.count()

    return _render_pdl(
        request,
        "pandialectal/dashboard.html",
        {
            "course": course,
            "varieties": varieties,
            "levels": levels,
            "lesson_count": lesson_count,
            "comparison_count": comparison_count,
            "tokoraaje_count": tokoraaje_count,
            "culture_count": culture_count,
        },
    )


@require_GET
def lesson_detail_view(request: HttpRequest, slug: str) -> HttpResponse:
    """Écran B — Leçon interactive, carte grammaticale Apprenant/Linguiste, clavier Pulaar & FSRS."""
    lesson = get_object_or_404(
        PdlLesson.objects.select_related("unit__level", "variety", "source", "license"),
        slug=slug,
    )
    exercises = list(
        lesson.exercises.select_related("primary_concept", "source", "audio").order_by("order")
    )
    exercises_payload = [_serialize_exercise(ex) for ex in exercises]
    sibling_lessons = list(PdlLesson.objects.filter(unit=lesson.unit).order_by("order"))
    next_lesson = None
    for idx, item in enumerate(sibling_lessons):
        if item.pk == lesson.pk and idx + 1 < len(sibling_lessons):
            next_lesson = sibling_lessons[idx + 1]
            break

    return _render_pdl(
        request,
        "pandialectal/lesson.html",
        {
            "lesson": lesson,
            "exercises": exercises,
            "exercises_json": json.dumps(exercises_payload, ensure_ascii=False),
            "next_lesson": next_lesson,
        },
    )


@require_GET
def compare_view(request: HttpRequest) -> HttpResponse:
    """Écran C — Module Comparer multi-variétés (fuc ↔ fuf / ffm / fub), Pièges Tokoraaje et Classes."""
    mode = (request.GET.get("mode") or "all").strip().lower()
    variety_filter = (request.GET.get("variety") or "all").strip().lower()
    if variety_filter not in ("all", "fuf", "ffm", "fub"):
        variety_filter = "all"
    query = (request.GET.get("q") or "").strip()
    page_num = request.GET.get("page") or 1

    all_capsules = list(
        PdlCrossVarietyAlignment.objects.select_related("anchor_variety", "variety", "source").order_by("capsule_code")
    )
    total_count = len(all_capsules)
    tokoraaje_count = sum(1 for c in all_capsules if c.capsule_code.startswith("tokoraaje-"))
    variety_counts = {
        "fuf": sum(1 for c in all_capsules if c.variety.code == "fuf"),
        "ffm": sum(1 for c in all_capsules if c.variety.code == "ffm"),
        "fub": sum(1 for c in all_capsules if c.variety.code == "fub"),
    }
    fuc_classes = list(PdlNounClass.objects.filter(variety__code="fuc").order_by("class_number", "marker"))
    fuf_classes = list(PdlNounClass.objects.filter(variety__code="fuf").order_by("class_number", "marker"))

    if mode == "classes":
        page_obj = None
        filtered_count = len(fuc_classes) + len(fuf_classes)
        page_capsules = []
    else:
        if mode == "tokoraaje":
            capsules = [c for c in all_capsules if c.capsule_code.startswith("tokoraaje-")]
        elif mode == "regular":
            capsules = [c for c in all_capsules if not c.capsule_code.startswith("tokoraaje-")]
        else:
            capsules = all_capsules

        if variety_filter != "all":
            capsules = [c for c in capsules if c.variety.code == variety_filter]

        if query:
            q_tol = cle_recherche_tolerante(query)
            q_low = query.lower()
            capsules = [
                c for c in capsules
                if q_tol in cle_recherche_tolerante(c.anchor_text)
                or q_tol in cle_recherche_tolerante(c.target_text)
                or q_low in c.meaning_fr.lower()
                or q_low in c.common_vs_varying_note_fr.lower()
            ]
        filtered_count = len(capsules)
        page_obj = Paginator(capsules, 24).get_page(page_num)
        audio_idx = _capsule_audio_index()
        page_capsules = list(page_obj.object_list)
        for c in page_capsules:
            c.anchor_audio = audio_idx.get((c.capsule_code, c.anchor_variety.code))
            c.target_audio = audio_idx.get((c.capsule_code, c.variety.code))

    return _render_pdl(
        request,
        "pandialectal/comparer.html",
        {
            "mode": mode,
            "variety_filter": variety_filter,
            "variety_counts": variety_counts,
            "query": query,
            "page_obj": page_obj,
            "capsules": page_capsules,
            "filtered_count": filtered_count,
            "total_count": total_count,
            "tokoraaje_count": tokoraaje_count,
            "fuc_classes": fuc_classes,
            "fuf_classes": fuf_classes,
        },
    )


@require_GET
def culture_view(request: HttpRequest) -> HttpResponse:
    """Écran D — Arbre culturel débloqué exclusivement par maîtrise linguistique réelle (FSRS)."""
    nodes = list(
        PdlCulturalNode.objects.select_related("variety", "source", "license").order_by("pedagogical_level_code", "slug")
    )
    nodes_payload = [
        {
            "slug": n.slug,
            "required_concepts": n.required_concept_codes_json,
            "min_r": n.min_retrievability_required,
            "min_s": n.min_stability_days_required,
        }
        for n in nodes
    ]
    return _render_pdl(
        request,
        "pandialectal/culture.html",
        {
            "nodes": nodes,
            "nodes_json": json.dumps(nodes_payload, ensure_ascii=False),
        },
    )
