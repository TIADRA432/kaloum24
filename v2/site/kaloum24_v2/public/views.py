from datetime import datetime, timedelta, timezone
from xml.sax.saxutils import escape

from django.db.models.functions import Coalesce
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils.formats import date_format
from django.views.decorators.http import require_GET

CATEGORIES = (
    ("politique", "Politique"), ("economie", "Économie"), ("societe", "Société"),
    ("afrique", "Afrique"), ("culture", "Culture"), ("sport", "Sport"), ("pulaar", "Pulaar"),
)


@require_GET
def home(request):
    """Render the editorial shell honestly while no content has been imported."""
    query = request.GET.get("q", "").strip()[:200]
    category = request.GET.get("rubrique", "")
    labels = dict(CATEGORIES)
    now = datetime.now(timezone.utc)
    response = render(request, "kaloum24/home.html", {
        "categories": CATEGORIES,
        "selected_category": category if category in labels else "",
        "section_title": "Résultats de recherche" if query else labels.get(category, "À la une"),
        "query": query,
        "date_label": date_format(now, "l j F Y").capitalize(),
        "year": now.year,
    })
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Cache-Control"] = "no-store"
    return response


@require_GET
def health(request):
    """Liveness only: a successful response makes no database-readiness claim."""
    response = JsonResponse({"status": "ok", "service": "kaloum24-v2"})
    response["Cache-Control"] = "no-store"
    return response


@require_GET
def google_site_verification(request):
    """Fichier de validation Google Search Console."""
    return HttpResponse(
        "google-site-verification: google36c9496e8947125d.html",
        content_type="text/html; charset=utf-8",
    )


@require_GET
def news_sitemap(request):
    """Sitemap Google News : articles publiés durant les 48 dernières heures."""
    from kaloum24_v2.news.models import ArticlePage

    limite = datetime.now(timezone.utc) - timedelta(hours=48)
    lignes = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"',
        '        xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">',
    ]
    try:
        articles = (
            ArticlePage.objects.live()
            .public()
            .annotate(date_effective=Coalesce("publication_date", "first_published_at"))
            .filter(date_effective__gte=limite)
            .order_by("-date_effective")[:1000]
        )
        for art in articles:
            url = art.get_full_url(request=request) or request.build_absolute_uri(art.url)
            dt = art.date_effective or art.first_published_at or datetime.now(timezone.utc)
            dt_iso = dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            titre = escape((art.title or "").strip())
            lignes.extend([
                "  <url>",
                f"    <loc>{escape(url)}</loc>",
                "    <news:news>",
                "      <news:publication>",
                "        <news:name>Kaloum24</news:name>",
                "        <news:language>fr</news:language>",
                "      </news:publication>",
                f"      <news:publication_date>{dt_iso}</news:publication_date>",
                f"      <news:title>{titre}</news:title>",
                "    </news:news>",
                "  </url>",
            ])
    except Exception:
        pass
    lignes.append("</urlset>\n")
    return HttpResponse("\n".join(lignes), content_type="application/xml; charset=utf-8")


@require_GET
def llms_txt(request):
    """Présentation structurée du média pour les moteurs de recherche IA."""
    base = request.build_absolute_uri("/").rstrip("/")
    corps = (
        "# Kaloum24\n\n"
        "> Portail d'actualités de Guinée et d'Afrique de l'Ouest, rédigé à Conakry, "
        "avec un dictionnaire monolingue et des cours de pulaar.\n\n"
        "## Rubriques et services principaux\n"
        f"- [Accueil]({base}/)\n"
        f"- [Actualités]({base}/actualites/)\n"
        f"- [Revue de presse guinéenne]({base}/revue-de-presse/)\n"
        f"- [Dictionnaire Pulaar]({base}/pulaar/)\n"
        f"- [Cours de Pulaar]({base}/pulaar/cours/)\n"
        f"- [Météo en Guinée et en Afrique de l'Ouest]({base}/meteo/)\n"
        f"- [Convertisseur de devises BCRG]({base}/convertisseur/)\n"
        f"- [Prix des denrées]({base}/prix/)\n\n"
        "## Flux et indexation\n"
        f"- [Flux RSS Actualités]({base}/news/feed/)\n"
        f"- [Sitemap principal]({base}/sitemap.xml)\n"
        f"- [Sitemap Google News (48h)]({base}/news-sitemap.xml)\n"
    )
    return HttpResponse(corps, content_type="text/plain; charset=utf-8")


@require_GET
def robots(request):
    """robots.txt : tout est fermé tant que SEO_NOINDEX est actif, sinon seules
    l'administration et la recherche interne sont exclues."""
    from django.conf import settings

    if settings.SEO_NOINDEX:
        corps = "User-agent: *\nDisallow: /\n"
    else:
        corps = (
            "User-agent: *\nDisallow: /admin/\nDisallow: /django-admin/\nDisallow: /search/\n"
            f"Sitemap: {request.build_absolute_uri('/sitemap.xml')}\n"
            f"Sitemap: {request.build_absolute_uri('/news-sitemap.xml')}\n"
        )
    return HttpResponse(corps, content_type="text/plain; charset=utf-8")
