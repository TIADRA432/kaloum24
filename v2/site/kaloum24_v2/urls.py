"""Wagtail routes with a database-free liveness endpoint."""
from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from kaloum24_v2.audience import views as audience_views
from kaloum24_v2.compte import views as compte_views
from kaloum24_v2.cours.sitemaps import CoursSitemap
from kaloum24_v2.home import views as home_views
from kaloum24_v2.interaction import views as interaction_views
from kaloum24_v2.news import views_presse as presse_views
from kaloum24_v2.prix import views as prix_views

from wagtail.admin import urls as wagtailadmin_urls
from wagtail import urls as wagtail_urls
from wagtail.contrib.sitemaps.views import sitemap
from wagtail.documents import urls as wagtaildocs_urls

from kaloum24_v2.news.feeds import LatestArticlesFeed, TopicArticlesFeed
from kaloum24_v2.public.views import (
    google_site_verification,
    health,
    llms_txt,
    news_sitemap,
    robots,
)
from kaloum24_v2.pulaar.sitemaps import PagesFixesSitemap, PulaarSitemap
from wagtail.contrib.sitemaps import Sitemap as WagtailSitemap
from kaloum24_v2.search import views as search_views

urlpatterns = [
    path("healthz", health, name="kaloum24_health"),
    path("healthz/", health),
    path("google36c9496e8947125d.html", google_site_verification),
    path("robots.txt", robots),
    path("llms.txt", llms_txt),
    path("news-sitemap.xml", news_sitemap),
    path("sitemap.xml", sitemap, {"sitemaps": {"pages": WagtailSitemap, "fixes": PagesFixesSitemap, "pulaar": PulaarSitemap, "cours": CoursSitemap}}),
    path("django-admin/", admin.site.urls),
    path("admin/", include(wagtailadmin_urls)),
    path("documents/", include(wagtaildocs_urls)),
    path("pulaar/pandialectal/", include("kaloum24_v2.pandialectal.urls")),
    path("pulaar/cours/", include("kaloum24_v2.cours.urls")),  # avant le dictionnaire
    path("pulaar/", include("kaloum24_v2.pulaar.urls")),
    path("credits-images/", home_views.credits_images, name="credits_images"),
    path("manifest.webmanifest", home_views.manifeste, name="manifeste"),
    path("sw.js", home_views.service_worker, name="sw"),
    path("hors-ligne/", home_views.hors_ligne, name="hors_ligne"),
    path("signaler-erreur/", home_views.signaler_erreur, name="signaler_erreur"),
    path("j-ai-une-info/", interaction_views.j_ai_une_info, name="j_ai_une_info"),
    path("interaction/", include("kaloum24_v2.interaction.urls")),
    path("s-inscrire/", audience_views.s_inscrire, name="s_inscrire"),
    path("audience/", include("kaloum24_v2.audience.urls")),
    path("compte/", include("kaloum24_v2.compte.urls")),
    path("contributeurs/", compte_views.liste_contributeurs, name="liste_contributeurs"),
    path("contributeurs/<slug:slug>/", compte_views.profil_public, name="contributeur_public"),
    path("edition/", include("kaloum24_v2.edition.urls")),
    path("evolutions/", include("kaloum24_v2.observatoire.urls")),
    path("meteo/", home_views.meteo_page, name="meteo"),
    path("horaires-priere/", home_views.priere_page, name="horaires_priere"),
    path("horaires-priere/export.json", home_views.priere_json, name="horaires_priere_json"),
    path("langue/<str:code>/", home_views.changer_langue_site, name="changer_langue_site"),
    path("convertisseur/", prix_views.convertisseur, name="convertisseur"),
    path("api/horus/v1/", include("kaloum24_v2.prix.api_urls")),
    path("api/v1/pulaar/", include("kaloum24_v2.pulaar.api_urls")),
    path("horus/", prix_views.rediriger_horus, name="horus_alias"),
    path("prix/", include("kaloum24_v2.prix.urls")),
    path("marches/", include("kaloum24_v2.marches.urls")),
    path("terrain/", include("kaloum24_v2.terrain.urls")),
    path("revue-de-presse/", presse_views.revue, name="revue_de_presse"),
    path("alertes/", include("kaloum24_v2.alertes.urls")),
    path("search/", search_views.search, name="search"),
    path("news/feed/", LatestArticlesFeed(), name="news_feed"),
    path("news/feed/<str:slug>/", TopicArticlesFeed(), name="news_feed_topic"),
    path("flux-rss/", home_views.flux_rss, name="flux_rss"),
]

if settings.DEBUG:
    from django.conf.urls.static import static
    from django.contrib.staticfiles.urls import staticfiles_urlpatterns
    urlpatterns += staticfiles_urlpatterns()
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

urlpatterns += [path("", include(wagtail_urls))]
