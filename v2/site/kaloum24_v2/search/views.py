from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.template.response import TemplateResponse

from wagtail.models import Page

from kaloum24_v2.audience.collecte import enregistrer_recherche
from kaloum24_v2.news.models import ArticlePresse
from kaloum24_v2.pulaar.models import PulaarEntry
from kaloum24_v2.pulaar.recherche import RAISONS, chercher
from kaloum24_v2.pulaar.slug import cle_recherche

MAX_DICTIONNAIRE = 8
MAX_PRESSE = 8
PRESSE_EXAMINEES = 400  # on ne regarde que les titres récents gardés en base


def _dictionnaire(request, q):
    """Entrées du dictionnaire visibles pour ce lecteur (le public ne voit que les sources aux droits
    établis ; l'équipe connectée voit tout, avec la mention « non public »). Même classement que /pulaar/."""
    base = PulaarEntry.objects.visibles_pour(request.user).sans_renvois().select_related("pos", "dialect", "source")
    trouves = chercher(base, q)
    rangs = dict(trouves[:MAX_DICTIONNAIRE])
    par_id = {e.pk: e for e in base.filter(pk__in=rangs).prefetch_related("senses")}
    entrees = []
    for pk, rang in trouves[:MAX_DICTIONNAIRE]:
        e = par_id.get(pk)
        if e:
            e.raison = RAISONS[rang]
            e.non_public = (not e.source.is_publishable) or e.status == e.BROUILLON
            entrees.append(e)
    return entrees, len(trouves)


def _presse(q):
    """Titres de la revue de presse. Comparaison sans accents ni majuscules (ɓ ɗ ŋ ƴ ramenés à b d ng y)."""
    k = cle_recherche(q)
    if len(k) < 2:
        return [], 0
    candidats = (
        ArticlePresse.objects.filter(visible=True, source__actif=True)
        .select_related("source")
        .order_by("-publie_le")[:PRESSE_EXAMINEES]
    )
    trouves = [a for a in candidats if k in cle_recherche(f"{a.titre} {a.extrait}")]
    return trouves[:MAX_PRESSE], len(trouves)


def _pages(q):
    """Articles et pages : moteur de Wagtail ; s'il ne trouve rien, repli sans accents sur les titres."""
    resultats = Page.objects.live().search(q)
    if resultats.count():
        return resultats
    k = cle_recherche(q)
    if not k:
        return Page.objects.none()
    ids = [p.pk for p in Page.objects.live().specific().only("id", "title") if k in cle_recherche(p.title)]
    return Page.objects.live().filter(pk__in=ids)


def search(request):
    search_query = (request.GET.get("query") or "").strip()[:200]
    page = request.GET.get("page", 1)

    entrees, nb_entrees, titres_presse, nb_presse = [], 0, [], 0
    if search_query:
        search_results = _pages(search_query)
        entrees, nb_entrees = _dictionnaire(request, search_query)
        titres_presse, nb_presse = _presse(search_query)
    else:
        search_results = Page.objects.none()

    paginator = Paginator(search_results, 10)
    try:
        search_results = paginator.page(page)
    except PageNotAnInteger:
        search_results = paginator.page(1)
    except EmptyPage:
        search_results = paginator.page(paginator.num_pages)

    total = paginator.count + nb_entrees + nb_presse
    if search_query and str(page) in ("", "1"):
        enregistrer_recherche("site", search_query, total, request=request)

    return TemplateResponse(
        request,
        "pages/search_view.html",
        {
            "search_query": search_query,
            "search_results": search_results,
            "entrees": entrees,
            "nb_entrees": nb_entrees,
            "titres_presse": titres_presse,
            "nb_presse": nb_presse,
            "total_resultats": total,
            "SEO_NOINDEX": bool(
                search_query
            ),  # prevent google from indexing illicit search queries
        },
    )
