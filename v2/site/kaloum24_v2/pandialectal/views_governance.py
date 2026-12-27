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
    PdlContributor,
    PdlCrossVarietyAlignment,
    PdlCulturalNode,
    PdlFpicConsent,
    PdlLesson,
    PdlValidationReview,
    PdlVariety,
    PdlWithdrawalTombstone,
    ValidationStatus,
)

TARGET_MODELS = {
    "lesson": PdlLesson,
    "cross_variety_alignment": PdlCrossVarietyAlignment,
    "cultural_node": PdlCulturalNode,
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
