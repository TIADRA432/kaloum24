import json
import os
from urllib.parse import urlencode

from django.core.cache import cache
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods

from kaloum24_v2.utils.avis import avertir_equipe

SIGNALEMENTS_PAR_HEURE = 5


def _chemin_local(brut):
    """N'accepte qu'un chemin relatif interne (jamais d'adresse externe ni //...)."""
    c = (brut or "").strip()[:300]
    if c.startswith("/") and not c.startswith("//") and "\n" not in c and "\r" not in c:
        return c
    return ""


def _ip_client(request):
    return request.META.get("HTTP_X_FORWARDED_FOR", request.META.get("REMOTE_ADDR", "")).split(",")[0].strip()


@require_http_methods(["GET", "POST"])
def signaler_erreur(request):
    """Formulaire minimal « Signaler une erreur » (sans donnée personnelle, avis via avertir_equipe)."""
    if request.method == "POST":
        if request.POST.get("site_web"):  # piège à robots
            return redirect("/")
        page_url = _chemin_local(request.POST.get("page_url"))
        page_titre = " ".join((request.POST.get("page_titre") or "").split())[:150]
        passage = (request.POST.get("passage") or "").strip()[:300]
        message = (request.POST.get("message") or "").strip()[:1000]
        erreur = ""
        cle = f"k24-signal-{_ip_client(request)}"
        if cache.get(cle, 0) >= SIGNALEMENTS_PAR_HEURE:
            erreur = "Trop de signalements en peu de temps. Réessaie dans une heure."
        elif len(message) < 10:
            erreur = "Décris brièvement l'erreur (10 caractères au moins)."
        if erreur:
            return render(request, "pages/signaler_erreur.html", {
                "page_url": page_url,
                "page_titre": page_titre,
                "passage": passage,
                "message": message,
                "erreur": erreur,
                "envoye": False,
            }, status=400)
        lien = request.build_absolute_uri(page_url) if page_url else "(page non précisée)"
        corps = [f"Page : {page_titre or '(sans titre)'}", f"Adresse : {lien}"]
        if passage:
            corps.append(f"Passage concerné : {passage}")
        corps.append(f"\nDescription :\n{message}\n")
        avertir_equipe(f"Erreur signalée : {page_titre or page_url or 'Kaloum24'}", "\n".join(corps))
        cache.set(cle, cache.get(cle, 0) + 1, 3600)
        params = {"envoye": "1"}
        if page_url:
            params["url"] = page_url
        return redirect(f"{reverse('signaler_erreur')}?{urlencode(params)}")

    return render(request, "pages/signaler_erreur.html", {
        "page_url": _chemin_local(request.GET.get("url")),
        "page_titre": " ".join((request.GET.get("titre") or "").split())[:150],
        "passage": "",
        "message": "",
        "erreur": "",
        "envoye": request.GET.get("envoye") == "1",
    })


def credits_images(request):
    return render(request, "pages/credits_images.html")


def meteo_page(request):
    """Météo de toutes les villes suivies, regroupées par pays (même service, même cache que l'accueil)."""
    from .meteo import meteo

    groupes = {}
    for v in meteo():
        groupes.setdefault(v.get("pays", ""), []).append(v)
    return render(request, "pages/meteo.html", {"groupes": groupes.items(), "vide": not groupes})


def flux_rss(request):
    """Liste des flux RSS : tous les articles, puis un flux par rubrique."""
    from kaloum24_v2.utils.models import ArticleTopic

    return render(request, "pages/flux_rss.html", {"rubriques": ArticleTopic.objects.filter(article_pages__isnull=False).distinct().order_by("title")})


@require_GET
def manifeste(request):
    """Manifeste d'application web : permet d'installer Kaloum24 sur l'écran d'accueil du téléphone."""
    donnees = {
        "name": "Kaloum24", "short_name": "Kaloum24", "lang": "fr", "dir": "ltr",
        "description": "L'actualité de Guinée et d'Afrique de l'Ouest, rédigée à Conakry.",
        "start_url": "/", "scope": "/", "display": "standalone",
        "background_color": "#FFFFFF", "theme_color": "#1E2B63",
        "icons": [
            {"src": static("home/icones/icone-192.png"), "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": static("home/icones/icone-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": static("home/icones/maskable-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }
    return HttpResponse(json.dumps(donnees, ensure_ascii=False), content_type="application/manifest+json")


@require_GET
def service_worker(request):
    """Service worker à la racine (portée « / ») : pages déjà vues lisibles sans réseau, page de secours."""
    version = (os.environ.get("RENDER_GIT_COMMIT") or "dev")[:8]
    precache = [static(p) for p in ("home/layers.css", "css/main.css", "home/k24.css", "home/k24-ds.css", "home/adlam.css", "home/vie.css", "home/accueil.css",
                                    "prix/horus.css", "home/fonts/unbounded-600.woff2", "home/fonts/charis-400.woff2",
                                    "home/fonts/inter-400.woff2", "home/fonts/inter-600.woff2")]
    reponse = render(request, "sw.js", {"version": version, "precache": json.dumps(precache),
                                        "icone": static("home/icones/icone-192.png")}, content_type="application/javascript")
    reponse["Cache-Control"] = "no-cache"
    return reponse


def hors_ligne(request):
    return render(request, "pages/hors_ligne.html")
