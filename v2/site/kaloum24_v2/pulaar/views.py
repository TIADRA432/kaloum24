from django.contrib import messages
from django.core.paginator import Paginator
from django.core.cache import cache
from django.db.models import Q
from django.db.models.functions import Substr, Upper
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from urllib.parse import parse_qsl, urlencode
from django.views.decorators.http import require_http_methods

from .forms import ProposalForm
from .models import PulaarDialect, PulaarDomain, PulaarEntry, PulaarNounClass, PulaarPos, PulaarProposal, PulaarRelation
from .recherche import RAISONS, chercher
from .slug import cle_recherche, slugify_pulaar

PROPOSITIONS_PAR_HEURE = 5
PAR_PAGE = 100
RESULTATS_PAR_PAGE = 30


def _apercu(request):
    """Vrai si l'équipe connectée voit des entrées que le public ne voit pas."""
    u = request.user
    return bool(u.is_authenticated and u.is_staff)


def _langue(request):
    langue = request.GET.get("lang", "fr")
    return langue if langue in ("fr", "ff") else "fr"


def _ctx(request, **extra):
    return {"langue_ui": _langue(request), **extra}


def _termes(request=None, detail=False):
    """Entrées visibles : le public ne voit ni brouillon ni source aux droits non établis ;
    un compte d'équipe connecté voit tout (aperçu avant publication, bandeau « non public »)."""
    qs = PulaarEntry.objects.visibles_pour(getattr(request, "user", None))
    qs = (qs.select_related("domain", "source", "dialect", "pos", "noun_class")
          .prefetch_related("senses", "variants", "translations__external_dictionary"))
    if detail:  # fiche d'un mot : médias et liens (inutiles pour une liste de cartes)
        qs = qs.prefetch_related("pronunciations", "audios__audio", "images__image", "relations",
                                 "relations_entrantes")
    return qs


def _lettres(base):
    """Initiales présentes (A, B, Ɓ, C…), dans l'ordre alphabétique."""
    initiales = set(base.order_by().annotate(i=Upper(Substr("lemma", 1, 1))).values_list("i", flat=True).distinct())
    initiales.discard("")
    return sorted(initiales, key=lambda c: (cle_recherche(c) or c, c))


CLES_RETOUR = ("q", "dialecte", "classe", "cn", "lettre", "page", "lang")


def _retour(request):
    """Paramètres de la liste d'où l'on vient (liste blanche), pour le lien « Retour aux résultats »."""
    brut = request.GET.get("depuis", "")[:300]
    pr = {k: v[:100] for k, v in parse_qsl(brut) if k in CLES_RETOUR and v}
    return urlencode(pr)


def _voisins(base, t):
    """Mots précédent et suivant dans l'ordre alphabétique des entrées visibles."""
    qs = base.order_by()
    avant = (qs.filter(Q(lemma__lt=t.lemma) | Q(lemma=t.lemma, homonym_index__lt=t.homonym_index))
             .order_by("-lemma", "-homonym_index").only("lemma", "slug", "homonym_index").first())
    apres = (qs.filter(Q(lemma__gt=t.lemma) | Q(lemma=t.lemma, homonym_index__gt=t.homonym_index))
             .order_by("lemma", "homonym_index").only("lemma", "slug", "homonym_index").first())
    return avant, apres


def _qs(request, **sauf):
    """Paramètres de la requête à conserver dans les liens (sans « page »)."""
    pr = {k: v for k, v in request.GET.items() if v and k != "page"}
    pr.update({k: v for k, v in sauf.items() if v})
    return urlencode(pr)


def _pluriels(request, entrees):
    """Pour une liste d'entrées : {id: [pluriels visibles]} (un seul passage en base)."""
    ids = [e.pk for e in entrees]
    if not ids:
        return {}
    visibles = _termes(request)
    rel = (PulaarRelation.objects.filter(entry_id__in=ids, kind="plural")
           .filter(target__in=visibles.values("pk")).select_related("target"))
    res = {}
    for r in rel:
        res.setdefault(r.entry_id, []).append(r.target)
    return res


def accueil(request):
    q = request.GET.get("q", "").strip()[:100]
    code_dialecte = request.GET.get("dialecte", "").strip()[:10]
    code_classe = request.GET.get("classe", "").strip()[:30]
    lettre = request.GET.get("lettre", "").strip()[:2]
    code_cn = request.GET.get("cn", "").strip()[:30]
    base = _termes(request)
    if code_cn:
        base = base.filter(noun_class__marker=code_cn)
    if code_dialecte:
        base = base.filter(dialect__code=code_dialecte)
    if code_classe:
        base = base.filter(pos__code=code_classe)
    total = base.count()
    monolingues = base.filter(senses__isnull=False).distinct().count()
    lettres = _lettres(base)
    page = None
    resultats, nb_resultats = [], 0
    if q:
        # Résultats classés (mot exact d'abord), paginés, avec la raison du résultat.
        trouves = chercher(base, q)
        nb_resultats = len(trouves)
        page = Paginator(trouves, RESULTATS_PAR_PAGE).get_page(request.GET.get("page"))
        rangs = dict(page.object_list)
        par_id = {e.pk: e for e in base.filter(pk__in=rangs)}
        for pk, rang in page.object_list:
            e = par_id.get(pk)
            if e:
                e.raison = RAISONS[rang]
                resultats.append(e)
    else:
        liste = base.filter(lemma__istartswith=lettre) if lettre else base
        page = Paginator(liste.order_by("lemma", "homonym_index"), PAR_PAGE).get_page(request.GET.get("page"))
        resultats = list(page)
        nb_resultats = page.paginator.count
    pl = _pluriels(request, resultats)
    for e in resultats:
        e.pluriels = pl.get(e.pk, [])
    classes_presentes = sorted(
        PulaarNounClass.objects.filter(entries__in=_termes(request).values("pk")).distinct(),
        key=lambda c: (cle_recherche(c.marker) or c.marker, c.marker))
    return render(request, "pulaar/accueil.html", _ctx(
        request, q=q, resultats=resultats, classes_nominales=classes_presentes, cn=code_cn, domaines=PulaarDomain.objects.all(),
        dialectes=PulaarDialect.objects.filter(entries__isnull=False).distinct(), dialecte=code_dialecte,
        classes=PulaarPos.objects.filter(entries__isnull=False).distinct(), classe=code_classe,
        lettres=lettres, lettre=lettre, nb_resultats=nb_resultats,
        total_termes=total, termes_monolingues=monolingues, page=page,
        qs=_qs(request), qs_lettre=_qs(request, lettre=""), depuis=urlencode({k: v for k, v in request.GET.items() if k in CLES_RETOUR and v}),
        apercu_equipe=_apercu(request),
    ))


# Sens du lien vu depuis l'entrée liée : « A a pour pluriel B » → sur B on lit « singulier : A ».
LIEN_INVERSE = {"synonym": "synonym", "antonym": "antonym", "family": "family", "see_also": "see_also",
                "plural": "singular", "singular": "plural", "derived": "base"}
ETIQUETTES_LIENS = dict(PulaarRelation.TYPES, base="mot de base")
ORDRE_LIENS = ["synonym", "antonym", "plural", "singular", "derived", "base", "family", "see_also"]


def _liens(request, t, sans=()):
    """Liens vers d'autres entrées visibles, dans les deux sens, regroupés par type."""
    bruts = [(r.kind, r.target_id) for r in t.relations.all()]
    bruts += [(LIEN_INVERSE[r.kind], r.entry_id) for r in t.relations_entrantes.all()]
    visibles = {e.pk: e for e in _termes(request).filter(pk__in={pk for _, pk in bruts})}
    groupes = {}
    for kind, pk in bruts:
        e = visibles.get(pk)
        if e and e not in groupes.setdefault(kind, []):
            groupes[kind].append(e)
    return groupes if sans is None else [(ETIQUETTES_LIENS[k], groupes[k]) for k in ORDRE_LIENS if k in groupes and k not in sans]


def terme(request, slug):
    t = get_object_or_404(_termes(request, detail=True), slug=slug)
    traductions = {}
    for tr in t.translations.all():
        traductions.setdefault(tr.language_code, []).append(tr)
    non_public = not (t.status != t.BROUILLON and t.source.is_publishable)
    equipe = _apercu(request)
    # Média : public seulement avec consentement / droits vérifiés ; l'équipe voit tout, marqué.
    audios = [a for a in t.audios.all() if equipe or a.public]
    images = [i for i in t.images.all() if equipe or i.public]
    avant, apres = _voisins(PulaarEntry.objects.visibles_pour(request.user), t)
    groupes = _liens(request, t, sans=None)
    pluriels, singuliers = groupes.get("plural", []), groupes.get("singular", [])
    return render(request, "pulaar/terme.html", _ctx(
        request, retour=_retour(request), mot_avant=avant, mot_apres=apres, terme=t, traductions=traductions, non_public=non_public, audios=audios, images=images,
        prononciations=list(t.pronunciations.all()), liens=_liens(request, t, sans=("plural", "singular")),
        pluriels=pluriels, singuliers=singuliers))


def domaine(request, slug):
    d = get_object_or_404(PulaarDomain, slug=slug)
    termes = _termes(request).filter(domain=d).order_by("lemma")
    return render(request, "pulaar/domaine.html", _ctx(request, domaine=d, termes=termes))


def _ip(request):
    return request.META.get("HTTP_X_FORWARDED_FOR", request.META.get("REMOTE_ADDR", "")).split(",")[0].strip()


@require_http_methods(["GET", "POST"])
def proposer(request):
    form = ProposalForm(request.POST or None)
    if request.method == "POST":
        if request.POST.get("site_web"):  # robot : on fait semblant de réussir
            return redirect(reverse("pulaar:accueil"))
        cle = f"pulaar-prop-{_ip(request)}"
        if cache.get(cle, 0) >= PROPOSITIONS_PAR_HEURE:
            messages.error(request, "Trop de propositions en peu de temps. Réessaie dans une heure.")
        elif form.is_valid():
            d = form.cleaned_data
            PulaarProposal.objects.create(
                term_lemma=d["term_lemma"].strip(),
                definition_ff=d["definition_ff"].strip(),
                translation_fr=d["translation_fr"].strip(),
                dialect=d["dialect"],
                domain=d["domain"],
                justification=d["justification"].strip(),
                contributor_name=d["contributor_name"].strip(),
                contributor_contact=d["contributor_contact"].strip(),
                proposed_by=request.user if request.user.is_authenticated else None,
            )
            cache.set(cle, cache.get(cle, 0) + 1, 3600)
            messages.success(request, "Merci — ta proposition part en relecture avant toute publication.")
            return redirect(reverse("pulaar:accueil"))
    return render(request, "pulaar/proposer.html", _ctx(request, form=form))
