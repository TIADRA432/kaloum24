from django.urls import path

from . import views, views_governance

app_name = "pandialectal"

urlpatterns = [
    path("", views.dashboard_view, name="dashboard"),
    path("lecon/<slug:slug>/", views.lesson_detail_view, name="lesson_detail"),
    path("comparer/", views.compare_view, name="comparer"),
    path("culture/", views.culture_view, name="culture"),
    path("relecture/", views_governance.review_queue_view, name="relecture"),
    path("relecture/signer/", views_governance.submit_review_view, name="submit_review"),
    path("fpic/", views_governance.fpic_studio_view, name="fpic_studio"),
    path("fpic/enregistrer/", views_governance.fpic_create_view, name="fpic_create"),
    path("fpic/revoquer/<int:pk>/", views_governance.fpic_revoke_view, name="fpic_revoke"),
    path("audio-studio/", views_governance.audio_studio_view, name="audio_studio"),
    path("audio-studio/locuteur/", views_governance.speaker_create_view, name="speaker_create"),
    path("audio-studio/piste/", views_governance.audio_create_view, name="audio_create"),
    path("sw.js", views.service_worker_view, name="service_worker"),
    path("manifest.webmanifest", views.pwa_manifest_view, name="pwa_manifest"),
    path("api/v1/manifest/", views.manifest_view, name="manifest"),
    path("api/v1/curriculum/", views.curriculum_api_view, name="curriculum"),
    path("api/v1/evaluate/", views.evaluate_orthography_view, name="evaluate_orthography"),
    path("api/v1/sync/push/", views.sync_push_view, name="sync_push"),
    path("api/v1/sync/pull/", views.sync_pull_view, name="sync_pull"),
    path("api/v1/telemetry/", views.telemetry_ingest_view, name="telemetry_ingest"),
]
