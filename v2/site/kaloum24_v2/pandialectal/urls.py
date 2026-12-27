from django.urls import path

from . import views

app_name = "pandialectal"

urlpatterns = [
    path("", views.dashboard_view, name="dashboard"),
    path("lecon/<slug:slug>/", views.lesson_detail_view, name="lesson_detail"),
    path("comparer/", views.compare_view, name="comparer"),
    path("culture/", views.culture_view, name="culture"),
    path("api/v1/manifest/", views.manifest_view, name="manifest"),
    path("api/v1/curriculum/", views.curriculum_api_view, name="curriculum"),
    path("api/v1/evaluate/", views.evaluate_orthography_view, name="evaluate_orthography"),
    path("api/v1/sync/push/", views.sync_push_view, name="sync_push"),
    path("api/v1/sync/pull/", views.sync_pull_view, name="sync_pull"),
    path("api/v1/telemetry/", views.telemetry_ingest_view, name="telemetry_ingest"),
]
