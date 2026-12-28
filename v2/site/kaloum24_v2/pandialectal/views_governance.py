"""Vues de gouvernance linguistique, double relecture humaine et gestion FPIC (Lot 4).

Routes protégées (relecteurs habilités ou staff Django/Wagtail) :
- GET  /pulaar/pandialectal/relecture/               : file de relecture & historique des validations
- POST /pulaar/pandialectal/relecture/signer/        : signer un acte ou tenter la publication (double verrou)
- GET  /pulaar/pandialectal/fpic/                    : studio de gestion des consentements FPIC & tombstones
- POST /pulaar/pandialectal/fpic/enregistrer/        : créer un dossier FPIC vérifié
- POST /pulaar/pandialectal/fpic/revoquer/<int:pk>/  : révoquer un FPIC et émettre les tombstones hors-ligne
"""
from __future__ import annotations

import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from .core.orthography import cle_recherche_tolerante
from .models import (
    AttributionMode,
    CulturalValidationStatus,
    PdlAudioRecording,
    PdlContributor,
    PdlCrossVarietyAlignment,
    PdlCulturalNode,
    PdlDocumentarySource,
    PdlExercise,
    PdlFpicConsent,
    PdlLesson,
    PdlLicense,
    PdlSpeaker,
    PdlValidationReview,
    PdlVariety,
    PdlWithdrawalTombstone,
    TargetCompetency,
    UiLanguage,
    ValidationStatus,
)

TARGET_MODELS = {
    "lesson": PdlLesson,
    "cross_variety_alignment": PdlCrossVarietyAlignment,
    "cultural_node": PdlCulturalNode,
    "audio_recording": PdlAudioRecording,
}


def _ui_lang(request: HttpRequest) -> str:
    lang = (request.GET.get("lang") or "fr").strip().lower()
    return lang if lang in ("fr", "ff") else "fr"


def _resolve_reviewer(user) -> PdlContributor | None:
    contrib = PdlContributor.objects.filter(user=user, is_active=True).first()
    if contrib:
        return contrib
    if getattr(user, "is_staff", False):
        role = "linguist" if getattr(user, "is_superuser", False) else "native_reviewer"
        contrib, _ = PdlContributor.objects.get_or_create(
            code=f"staff-{user.pk}",
            defaults={
                "user": user,
                "display_name": user.get_full_name() or user.get_username(),
                "role": role,
                "qualified_varieties_json": ["fuc", "fuf"],
                "default_attribution_mode": AttributionMode.NAMED,
            },
        )
        return contrib
    return None


@login_required
@require_GET
def review_queue_view(request: HttpRequest) -> HttpResponse:
    """File de relecture native & comité avec piste d'audit des signatures."""
    reviewer = _resolve_reviewer(request.user)
    if reviewer is None:
        return HttpResponseForbidden("Accès réservé aux relecteurs habilités Pulaar Pandialectal.")

    kind = (request.GET.get("kind") or "lesson").strip().lower()
    if kind not in TARGET_MODELS:
        kind = "lesson"
    status_filter = (request.GET.get("status") or "all").strip().lower()
    query = (request.GET.get("q") or "").strip()
    page_num = request.GET.get("page") or 1

    model_cls = TARGET_MODELS[kind]
    qs = model_cls.objects.select_related("variety", "source", "license").order_by("id")
    if status_filter != "all":
        qs = qs.filter(linguistic_validation_status=status_filter)

    items = list(qs)
    if query:
        q_tol = cle_recherche_tolerante(query)
        q_low = query.lower()
        filtered = []
        for obj in items:
            haystack = " ".join(
                str(getattr(obj, f, "") or "")
                for f in ("title_fr", "title_fuc", "anchor_text", "target_text", "meaning_fr", "slug", "capsule_code")
            )
            if q_tol in cle_recherche_tolerante(haystack) or q_low in haystack.lower():
                filtered.append(obj)
        items = filtered

    page_obj = Paginator(items, 15).get_page(page_num)
    uuids = [obj.uuid for obj in page_obj.object_list]
    reviews_by_uuid: dict[uuid.UUID, list[PdlValidationReview]] = {}
    for rev in PdlValidationReview.objects.filter(
        target_type=kind, target_uuid__in=uuids
    ).select_related("reviewer"):
        reviews_by_uuid.setdefault(rev.target_uuid, []).append(rev)

    rows = [
        {"obj": obj, "reviews": reviews_by_uuid.get(obj.uuid, [])}
        for obj in page_obj.object_list
    ]

    counts = {
        "lesson": PdlLesson.objects.count(),
        "cross_variety_alignment": PdlCrossVarietyAlignment.objects.count(),
        "cultural_node": PdlCulturalNode.objects.count(),
        "published_total": (
            PdlLesson.objects.published().count()
            + PdlCrossVarietyAlignment.objects.published().count()
            + PdlCulturalNode.objects.published().count()
        ),
    }

    return render(
        request,
        "pandialectal/relecture.html",
        {
            "langue_ui": _ui_lang(request),
            "section": "pandialectal",
            "reviewer": reviewer,
            "kind": kind,
            "status_filter": status_filter,
            "query": query,
            "page_obj": page_obj,
            "rows": rows,
            "counts": counts,
            "statuses": ValidationStatus.choices,
        },
    )


@login_required
@require_POST
def submit_review_view(request: HttpRequest) -> HttpResponse:
    """Enregistre un acte de validation ou exécute la publication après double verrou humain."""
    reviewer = _resolve_reviewer(request.user)
    if reviewer is None:
        return HttpResponseForbidden("Accès réservé aux relecteurs habilités Pulaar Pandialectal.")

    target_type = (request.POST.get("target_type") or "").strip()
    target_uuid_raw = (request.POST.get("target_uuid") or "").strip()
    action = (request.POST.get("action") or "").strip()
    verdict = (request.POST.get("verdict") or "approved").strip()
    notes = (request.POST.get("notes") or "").strip()
    next_url = request.POST.get("next") or "/pulaar/pandialectal/relecture/"

    model_cls = TARGET_MODELS.get(target_type)
    if model_cls is None:
        messages.error(request, "Type de contenu inconnu.")
        return redirect(next_url)

    try:
        target_uuid = uuid.UUID(target_uuid_raw)
    except ValueError:
        messages.error(request, "Identifiant UUID invalide.")
        return redirect(next_url)

    target = get_object_or_404(model_cls.objects.select_related("variety", "license"), uuid=target_uuid)

    try:
        with transaction.atomic():
            if action == "publish":
                target.linguistic_validation_status = ValidationStatus.PUBLISHED
                target.full_clean()
                target.save(update_fields=["linguistic_validation_status", "updated_at_utc"])
                messages.success(request, "Contenu publié après vérification complète de la double validation humaine.")
                return redirect(next_url)

            if action not in (
                ValidationStatus.NATIVE_REVIEWED,
                ValidationStatus.COMMITTEE_VALIDATED,
                CulturalValidationStatus.ELDER_VALIDATED,
                "rejected",
            ):
                messages.error(request, "Action de validation non reconnue.")
                return redirect(next_url)

            if action == "rejected" and not notes:
                messages.error(request, "Une note explicative est obligatoire pour rejeter ou demander une correction.")
                return redirect(next_url)

            review = PdlValidationReview(
                target_type=target_type,
                target_uuid=target.uuid,
                semver_reviewed=target.semver,
                variety_code=target.variety.code,
                stage=action,
                verdict="rejected" if action == "rejected" else verdict,
                reviewer=reviewer,
                notes=notes,
            )
            review.full_clean()
            review.save()

            if action == "rejected":
                target.linguistic_validation_status = ValidationStatus.DRAFT
                target.save(update_fields=["linguistic_validation_status", "updated_at_utc"])
                messages.warning(request, "Correction demandée : le contenu repasse en brouillon.")
            elif action == CulturalValidationStatus.ELDER_VALIDATED:
                target.cultural_validation_status = CulturalValidationStatus.ELDER_VALIDATED
                target.save(update_fields=["cultural_validation_status", "updated_at_utc"])
                messages.success(request, "Validation culturelle (référent / ancien) enregistrée.")
            elif action == ValidationStatus.NATIVE_REVIEWED:
                if target.linguistic_validation_status in (ValidationStatus.DRAFT, ValidationStatus.IN_REVIEW):
                    target.linguistic_validation_status = ValidationStatus.NATIVE_REVIEWED
                    target.save(update_fields=["linguistic_validation_status", "updated_at_utc"])
                messages.success(request, "Relecture native signée et tracée dans le journal d'audit.")
            elif action == ValidationStatus.COMMITTEE_VALIDATED:
                target.linguistic_validation_status = ValidationStatus.COMMITTEE_VALIDATED
                target.save(update_fields=["linguistic_validation_status", "updated_at_utc"])
                messages.success(request, "Validation du comité linguistique signée.")
    except ValidationError as exc:
        messages.error(request, f"Validation bloquée : {'; '.join(exc.messages)}")

    return redirect(next_url)


@login_required
@require_GET
def fpic_studio_view(request: HttpRequest) -> HttpResponse:
    """Tableau de bord éthique FPIC : dossiers de consentement, preuves coffre privé et tombstones."""
    reviewer = _resolve_reviewer(request.user)
    if reviewer is None:
        return HttpResponseForbidden("Accès réservé aux membres habilités de la collecte FPIC.")

    consents = list(
        PdlFpicConsent.objects.select_related("contributor").order_by("-signed_at_utc")[:50]
    )
    tombstones = list(PdlWithdrawalTombstone.objects.order_by("-server_seq")[:30])
    contributors = list(PdlContributor.objects.filter(is_active=True).order_by("display_name"))
    varieties = list(PdlVariety.objects.all())

    return render(
        request,
        "pandialectal/fpic.html",
        {
            "langue_ui": _ui_lang(request),
            "section": "pandialectal",
            "reviewer": reviewer,
            "consents": consents,
            "tombstones": tombstones,
            "contributors": contributors,
            "varieties": varieties,
        },
    )


@login_required
@require_POST
def fpic_create_view(request: HttpRequest) -> HttpResponse:
    """Enregistre un nouveau dossier de consentement libre, éclairé et préalable (FPIC)."""
    reviewer = _resolve_reviewer(request.user)
    if reviewer is None:
        return HttpResponseForbidden("Accès réservé aux membres habilités de la collecte FPIC.")

    contributor_id = request.POST.get("contributor_id")
    contributor = get_object_or_404(PdlContributor, pk=contributor_id)
    consent = PdlFpicConsent(
        reference_code=(request.POST.get("reference_code") or "").strip()[:80],
        contributor=contributor,
        variety_code=(request.POST.get("variety_code") or "fuc").strip()[:3],
        informed_language_code=(request.POST.get("informed_language_code") or "fuc").strip()[:10],
        oral_consent_vault_key=(request.POST.get("oral_consent_vault_key") or "").strip()[:255],
        written_contract_vault_key=(request.POST.get("written_contract_vault_key") or "").strip()[:255],
        compensation_agreed_beforehand=request.POST.get("compensation_agreed_beforehand") == "on",
        app_distribution_granted=request.POST.get("app_distribution_granted") == "on",
        open_corpus_granted=request.POST.get("open_corpus_granted") == "on",
        asr_training_granted=request.POST.get("asr_training_granted") == "on",
        tts_cloning_granted=request.POST.get("tts_cloning_granted") == "on",
    )
    try:
        consent.full_clean()
        consent.save()
        messages.success(request, f"Dossier FPIC « {consent.reference_code} » enregistré.")
    except ValidationError as exc:
        messages.error(request, f"Dossier FPIC refusé : {'; '.join(exc.messages)}")
    return redirect("pandialectal:fpic_studio")


@login_required
@require_POST
def fpic_revoke_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Révoque un dossier FPIC, retire les enregistrements liés et émet les tombstones hors-ligne."""
    reviewer = _resolve_reviewer(request.user)
    if reviewer is None:
        return HttpResponseForbidden("Accès réservé aux membres habilités de la collecte FPIC.")

    consent = get_object_or_404(PdlFpicConsent, pk=pk)
    reason = (request.POST.get("reason") or "Retrait demandé par le contributeur").strip()[:250]
    withdrawn = consent.revoke(reason=reason)
    messages.warning(
        request,
        f"Consentement « {consent.reference_code} » révoqué : {withdrawn} enregistrement(s) retiré(s) et tombstone(s) émis.",
    )
    return redirect("pandialectal:fpic_studio")


# ==============================================================================
# LOT 8 — STUDIO AUDIO NATIF RELIÉ AU FPIC
# ==============================================================================

@login_required
@require_GET
def audio_studio_view(request: HttpRequest) -> HttpResponse:
    """Studio protégé de collecte audio native reliée obligatoirement à un dossier FPIC actif."""
    reviewer = _resolve_reviewer(request.user)
    if reviewer is None:
        return HttpResponseForbidden("Accès réservé aux membres habilités du studio audio natif.")

    speakers = list(PdlSpeaker.objects.select_related("contributor", "native_variety").order_by("code"))
    active_consents = [
        c for c in PdlFpicConsent.objects.select_related("contributor").order_by("-signed_at_utc")[:60]
        if c.is_valid_for_app_publication
    ]
    recordings = list(
        PdlAudioRecording.objects.select_related("speaker", "variety", "fpic_consent", "source")
        .order_by("-created_or_collected_at")[:40]
    )
    exercises = list(PdlExercise.objects.select_related("lesson").order_by("code")[:120])
    contributors = list(PdlContributor.objects.filter(is_active=True).order_by("display_name"))
    varieties = list(PdlVariety.objects.all())

    return render(
        request,
        "pandialectal/audio_studio.html",
        {
            "langue_ui": _ui_lang(request),
            "section": "pandialectal",
            "reviewer": reviewer,
            "speakers": speakers,
            "active_consents": active_consents,
            "recordings": recordings,
            "exercises": exercises,
            "contributors": contributors,
            "varieties": varieties,
        },
    )


@login_required
@require_POST
def speaker_create_view(request: HttpRequest) -> HttpResponse:
    """Enregistre un profil vocal locuteur (genre, tranche d'âge, variété native) pour l'équilibre corpus."""
    reviewer = _resolve_reviewer(request.user)
    if reviewer is None:
        return HttpResponseForbidden("Accès réservé aux membres habilités du studio audio natif.")

    contributor = get_object_or_404(PdlContributor, pk=request.POST.get("contributor_id"))
    variety = get_object_or_404(PdlVariety, code=(request.POST.get("variety_code") or "fuc").strip())
    code = (request.POST.get("code") or "").strip()[:50]
    speaker = PdlSpeaker(
        code=code,
        contributor=contributor,
        native_variety=variety,
        gender_group=(request.POST.get("gender_group") or "other_unspecified").strip(),
        age_bracket=(request.POST.get("age_bracket") or "35_50").strip(),
    )
    try:
        speaker.full_clean()
        speaker.save()
        messages.success(request, f"Profil locuteur « {speaker.code} » ({variety.code}) enregistré.")
    except ValidationError as exc:
        messages.error(request, f"Profil locuteur refusé : {'; '.join(exc.messages)}")
    return redirect("pandialectal:audio_studio")


@login_required
@require_POST
def audio_create_view(request: HttpRequest) -> HttpResponse:
    """Enregistre une piste audio native (Opus/M4A) avec contrôle strict d'un FPIC actif et rattachement."""
    reviewer = _resolve_reviewer(request.user)
    if reviewer is None:
        return HttpResponseForbidden("Accès réservé aux membres habilités du studio audio natif.")

    speaker = get_object_or_404(PdlSpeaker.objects.select_related("native_variety", "contributor"), pk=request.POST.get("speaker_id"))
    fpic = get_object_or_404(PdlFpicConsent, pk=request.POST.get("fpic_consent_id"))
    if not fpic.is_valid_for_app_publication:
        messages.error(
            request,
            f"Enregistrement refusé : le dossier FPIC « {fpic.reference_code} » n'est pas valide ou a été révoqué.",
        )
        return redirect("pandialectal:audio_studio")

    opus_url = (request.POST.get("opus_public_url") or "").strip()[:500]
    m4a_url = (request.POST.get("m4a_public_url") or "").strip()[:500]
    if not (opus_url or m4a_url):
        messages.error(request, "Veuillez fournir au moins une URL audio publique (Opus 24kbps ou M4A 32kbps).")
        return redirect("pandialectal:audio_studio")

    try:
        duration_ms = int(request.POST.get("duration_ms") or "2500")
    except ValueError:
        duration_ms = 0

    capsule_code = (request.POST.get("capsule_code") or "").strip()[:70]
    exercise_code = (request.POST.get("exercise_code") or "").strip()[:80]
    source_locator = f"capsule:{capsule_code}" if capsule_code else (f"exercise:{exercise_code}" if exercise_code else "studio-natif")

    variety = PdlVariety.objects.filter(code=(request.POST.get("variety_code") or speaker.native_variety.code).strip()).first() or speaker.native_variety
    lic = PdlLicense.objects.filter(code="CC-BY-SA-4.0").first() or PdlLicense.objects.first()
    src, _ = PdlDocumentarySource.objects.get_or_create(
        code="collecte-audio-native",
        defaults={
            "title": "Collecte audio native Pulaar Pandialectal (FPIC vérifié)",
            "authors": "Locuteurs contributeurs Pulaar Pandialectal",
            "variety_code": "fuc",
            "rights_status": "verified_open",
            "license": lic,
            "notes": "Enregistrements natifs soumis via le Studio Audio avec consentement FPIC.",
        },
    )

    rec = PdlAudioRecording(
        speaker=speaker,
        fpic_consent=fpic,
        variety=variety,
        duration_ms=duration_ms,
        opus_public_url=opus_url,
        m4a_public_url=m4a_url,
        ui_language_code=UiLanguage.FR,
        pedagogical_level_code="A1",
        target_competency=TargetCompetency.LISTENING,
        source=src,
        source_locator=source_locator,
        contributor=speaker.contributor,
        attribution_mode=speaker.contributor.default_attribution_mode,
        license=lic,
        linguistic_validation_status=ValidationStatus.IN_REVIEW,
    )
    try:
        with transaction.atomic():
            rec.full_clean()
            rec.save()
            if exercise_code:
                PdlExercise.objects.filter(code=exercise_code).update(audio=rec)
        messages.success(
            request,
            f"Piste audio native enregistrée ({variety.code}, {duration_ms} ms) — statut : En relecture native.",
        )
    except ValidationError as exc:
        messages.error(request, f"Piste audio refusée : {'; '.join(exc.messages)}")

    return redirect("pandialectal:audio_studio")
