import html

from django.core.cache import cache
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db.models import F
from django.template.response import TemplateResponse
from django.utils.html import strip_tags

from wagtail.models import Page

from kaloum24_v2.audience.collecte import enregistrer_recherche
from kaloum24_v2.news.models import ArticlePresse
from kaloum24_v2.pulaar.models import PulaarEntry
from kaloum24_v2.pulaar.recherche import RAISONS, chercher
from kaloum24_v2.pulaar.slug import cle_recherche, cle_traduction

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


def _texte_plie(page):
    """Titre, chapô et corps d'une page, sans accents. Gardé en mémoire jusqu'à la prochaine publication."""
    morceaux = [page.title, getattr(page, "introduction", "") or ""]
    corps = getattr(page, "body", None)
    if corps is not None and hasattr(corps, "stream_block"):
        morceaux += corps.stream_block.get_searchable_content(corps)
    return cle_traduction(html.unescape(strip_tags(" ".join(str(m) for m in morceaux))))


def _pages_sans_accents(q):
    """Identifiants des pages publiques où tous les mots de la saisie figurent, accents ignorés
    (« election » trouve « élection » dans le corps d'un article, ce que le moteur ne fait pas)."""
    mots = set(cle_traduction(q).split())
    if not mots:
        return []
    fiches = list(Page.objects.live().public().filter(depth__gt=1)
                  .order_by(F("first_published_at").desc(nulls_last=True), "-pk")
                  .values_list("pk", "last_published_at"))
    cles = {pk: f"recherche-texte-{pk}-{date.timestamp() if date else 0}" for pk, date in fiches}
    textes = cache.get_many(cles.values())
    manquants = [pk for pk, cle in cles.items() if cle not in textes]
    if manquants:
        nouveaux = {cles[p.pk]: _texte_plie(p) for p in Page.objects.filter(pk__in=manquants).specific()}
        cache.set_many(nouveaux, 3600)
        textes.update(nouveaux)
    return [pk for pk, cle in cles.items() if mots <= set(textes.get(cle, "").split())]


def _pages(q):
    """Articles et pages : d'abord le moteur de Wagtail (son classement), puis les pages qu'il a
    manquées à cause des accents."""
    trouves = list(Page.objects.live().search(q))
    deja = {p.pk for p in trouves}
    ids = [pk for pk in _pages_sans_accents(q) if pk not in deja]
    par_id = Page.objects.in_bulk(ids)
    return trouves + [par_id[pk] for pk in ids]


def search(request):
    search_query = (request.GET.get("query") or "").strip()[:200]
    page = request.GET.get("page", 1)

    entrees, nb_entrees, titres_presse, nb_presse = [], 0, [], 0
    if search_query:
        search_results = _pages(search_query)
        entrees, nb_entrees = _dictionnaire(request, search_query)
        titres_presse, nb_presse = _presse(search_query)
    else:
        search_results = []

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
