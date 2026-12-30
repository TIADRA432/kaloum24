import gzip
from django.contrib import messages
from django.core.paginator import Paginator
from django.core.cache import cache
from django.db.models import Count, Max, Q
from django.db.models.functions import Substr, Upper
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.utils.text import Truncator
from types import SimpleNamespace
from urllib.parse import parse_qsl, urlencode
from django.views.decorators.http import require_GET, require_http_methods

from . import hors_ligne as export_hors_ligne
from . import liens
from .conjugaison import grouper_conjugaisons
from ..audience.collecte import enregistrer_recherche
from ..utils.avis import avertir_equipe
from ..utils.suivi import nouveau_code_suivi
from .forms import ProposalForm
from .models import (PulaarDialect, PulaarDomain, PulaarEntry, PulaarEntryVariant, PulaarNounClass, PulaarPos,
                     PulaarProposal, PulaarRelation, PulaarRoot, PulaarVerbalExtension, PulaarVoice)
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


DESCRIPTION_DICTIONNAIRE = ("Dictionnaire monolingue pulaar (fulfulde) de Kaloum24 : définitions en pulaar, "
                            "exemples, traductions en français et en anglais. Chaque mot garde sa source.")


def _seo(request, titre, chemin, description="", noindex=False, jsonld=None, image=None):
    """Balises de tête du dictionnaire. L'URL canonique ne garde aucun paramètre d'interface
    (?lang=, ?depuis=, ?forme=) : la langue ne change que l'interface, pas le contenu."""
    racine = request.build_absolute_uri("/").rstrip("/")
    return {
        "titre": titre,
        "canonical": racine + chemin,
        "description": Truncator(" ".join((description or "").split())).chars(158),
        "noindex": noindex,
        "image": image or racine + static("pulaar/img/tiadra/favicon-512.png"),
        "jsonld": jsonld,
    }


def _termes(request=None, detail=False):
    """Entrées visibles : le public ne voit ni brouillon ni source aux droits non établis ;
    un compte d'équipe connecté voit tout (aperçu avant publication, bandeau « non public »)."""
    qs = PulaarEntry.objects.visibles_pour(getattr(request, "user", None))
    qs = (qs.select_related("domain", "source", "dialect", "pos", "noun_class")
          .prefetch_related("senses", "variants", "translations__external_dictionary"))
    if detail:  # fiche d'un mot : médias et liens (inutiles pour une liste de cartes)
        qs = qs.prefetch_related("pronunciations", "audios__audio", "images__image", "relations",
                                 "relations_entrantes", "examples", "conjugations__voice",
                                 "conjugations__dialect", "conjugations__source", "extensions")
        qs = qs.select_related("root", "voice")
    return qs


def _lettres(base):
    """Initiales présentes (A, B, Ɓ, C…), dans l'ordre alphabétique."""
    initiales = set(base.order_by().annotate(i=Upper(Substr("lemma", 1, 1))).values_list("i", flat=True).distinct())
    initiales.discard("")
    return sorted(initiales, key=lambda c: (cle_recherche(c) or c, c))


CLES_RETOUR = ("q", "portee", "dialecte", "classe", "cn", "voix", "ext", "conj", "audio", "lettre", "page", "lang")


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


def _forme(lemma, slug=None, noun_class=None):
    """Forme affichée dans le bloc singulier/pluriel : lien seulement si elle a sa propre fiche."""
    return SimpleNamespace(lemma=lemma, slug=slug, noun_class=noun_class)


def _ajouter_forme(liste, forme):
    if all(f.lemma.lower() != forme.lemma.lower() for f in liste):
        liste.append(forme)


def _pluriels(request, entrees):
    """Pour une liste d'entrées : {id: [pluriels]} — formes « pluriel » de l'entrée, puis entrées
    liées par une relation « pluriel » (un renvoi n'a pas de fiche propre : pas de lien)."""
    ids = [e.pk for e in entrees]
    if not ids:
        return {}
    res = {}
    for v in (PulaarEntryVariant.objects.filter(entry_id__in=ids, kind=PulaarEntryVariant.PLURIEL)
              .select_related("noun_class").order_by("sort_order")):
        _ajouter_forme(res.setdefault(v.entry_id, []), _forme(v.form, None, v.noun_class))
    visibles = _termes(request)
    rel = (PulaarRelation.objects.filter(entry_id__in=ids, kind="plural")
           .filter(target__in=visibles.values("pk")).select_related("target", "target__noun_class"))
    for r in rel:
        t = r.target
        _ajouter_forme(res.setdefault(r.entry_id, []),
                       _forme(t.lemma, None if t.status == PulaarEntry.RENVOI else t.slug, t.noun_class))
    return res


def _singulier_du_pluriel(base, q):
    """Si la saisie est exactement le pluriel d'un seul mot (et pas un mot vedette), renvoie ce mot."""
    k = cle_recherche(q)
    if not k or base.filter(search_key=k).exists():
        return None
    ids = set(base.filter(variants__kind=PulaarEntryVariant.PLURIEL, variants__search_key=k).values_list("pk", flat=True))
    ids |= set(base.filter(renvois__search_key=k, renvois__status=PulaarEntry.RENVOI).values_list("pk", flat=True))
    if len(ids) != 1:
        return None
    return base.filter(pk__in=ids).first()


def accueil(request):
    q = request.GET.get("q", "").strip()[:100]
    portee = "lemme" if request.GET.get("portee", "").strip() == "lemme" else "tout"
    code_dialecte = request.GET.get("dialecte", "").strip()[:10]
    code_classe = request.GET.get("classe", "").strip()[:30]
    code_voix = request.GET.get("voix", "").strip()[:30]
    code_ext = request.GET.get("ext", "").strip()[:30].strip("-")
    avec_conj = request.GET.get("conj", "") in ("1", "on", "true")
    avec_audio = request.GET.get("audio", "") in ("1", "on", "true")
    lettre = request.GET.get("lettre", "").strip()[:2]
    code_cn = request.GET.get("cn", "").strip()[:30]
    base = _termes(request).sans_renvois()
    if q and not request.GET.get("page"):
        cible = _singulier_du_pluriel(base, q)
        if cible is not None:  # « worɓe » → fiche de « gorko »
            return redirect(reverse("pulaar:terme", args=[cible.slug]) + "?" + urlencode(
                {"forme": q, "lang": _langue(request), "depuis": urlencode({"q": q})}))
    if code_cn:
        base = base.filter(noun_class__marker=code_cn)
    if code_dialecte:
        base = base.filter(dialect__code=code_dialecte)
    if code_classe:
        base = base.filter(pos__code=code_classe)
    if code_voix:
        base = base.filter(voice__code=code_voix)
    if code_ext:
        base = base.filter(
            extensions__marker__in=[code_ext, f"-{code_ext}-", f"-{code_ext}", f"{code_ext}-"]
        ).distinct()
    if avec_conj:
        base = base.filter(conjugations__isnull=False).distinct()
    if avec_audio:
        base = base.filter(audios__isnull=False).distinct()
    a_filtres = bool(code_cn or code_dialecte or code_classe or code_voix or code_ext or avec_conj or avec_audio)
    facettes = _facettes_accueil(request)
    if a_filtres:
        total = base.count()
        monolingues = base.filter(senses__isnull=False).distinct().count()
        lettres = _lettres(base)
    else:
        total = facettes["total"]
        monolingues = facettes["monolingues"]
        lettres = facettes["lettres"]
    page = None
    resultats, nb_resultats = [], 0
    if q:
        # Résultats classés (mot exact et traduction exacte d'abord), paginés, avec la raison du résultat.
        trouves = chercher(base, q, portee=portee)
        nb_resultats = len(trouves)
        if request.GET.get("page", "1") in ("", "1"):
            enregistrer_recherche("pulaar", q, nb_resultats, request=request)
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
    # Recherche, filtres et pages suivantes : « noindex, follow » (le robot suit les liens vers
    # les fiches sans indexer des listes en double). L'index alphabétique reste indexable.
    filtre = bool(q or a_filtres or portee == "lemme" or request.GET.get("page", "1") not in ("", "1"))
    chemin = reverse("pulaar:accueil") + (f"?{urlencode({'lettre': lettre})}" if lettre and not filtre else "")
    seo = _seo(request, "Dictionnaire pulaar" + (f" — lettre {lettre}" if lettre else ""), chemin,
               DESCRIPTION_DICTIONNAIRE, noindex=filtre)
    return render(request, "pulaar/accueil.html", _ctx(
        request, seo=seo, q=q, portee=portee, resultats=resultats,
        classes_nominales=facettes["classes_presentes"], cn=code_cn,
        domaines=facettes["domaines"],
        dialectes=facettes["dialectes"], dialecte=code_dialecte,
        classes=facettes["classes"], classe=code_classe,
        voix_liste=facettes["voix_liste"], voix=code_voix,
        extensions_liste=facettes["extensions_liste"], ext=code_ext,
        nb_racines=facettes["nb_racines"],
        conj=avec_conj, audio=avec_audio, a_filtres=a_filtres,
        lettres=lettres, lettre=lettre, nb_resultats=nb_resultats,
        total_termes=total, termes_monolingues=monolingues, page=page,
        qs=_qs(request), qs_lettre=_qs(request, lettre=""),
        depuis=urlencode({k: v for k, v in request.GET.items() if k in CLES_RETOUR and v}),
        apercu_equipe=_apercu(request),
    ))


CACHE_FACETTES_TTL = 300


def _facettes_accueil(request):
    """Cache léger des compteurs et listes de filtres d'accueil, invalidé automatiquement
    dès que le nombre ou le dernier ID d'entrées change (et séparé public / équipe)."""
    meta = PulaarEntry.objects.aggregate(n=Count("id"), m=Max("id"))
    role = "staff" if _apercu(request) else "pub"
    cle = f"pulaar:facettes:v1:{role}:{meta['n'] or 0}:{meta['m'] or 0}"
    data = cache.get(cle)
    if data is not None:
        return data
    visibles = _termes(request).sans_renvois()
    pks = visibles.values("pk")
    voix_ids = visibles.exclude(voice_id__isnull=True).values_list("voice_id", flat=True).distinct()
    ext_ids = visibles.exclude(extensions__isnull=True).values_list("extensions__id", flat=True).distinct()
    data = {
        "total": visibles.count(),
        "monolingues": visibles.filter(senses__isnull=False).distinct().count(),
        "lettres": _lettres(visibles),
        "classes_presentes": sorted(
            PulaarNounClass.objects.filter(entries__in=pks).distinct(),
            key=lambda c: (cle_recherche(c.marker) or c.marker, c.marker),
        ),
        "voix_liste": list(PulaarVoice.objects.filter(pk__in=voix_ids).order_by("name_fr")),
        "extensions_liste": sorted(
            PulaarVerbalExtension.objects.filter(pk__in=ext_ids),
            key=lambda x: (cle_recherche(x.marqueur_propre) or x.marqueur_propre, x.marqueur_propre),
        ),
        "dialectes": list(PulaarDialect.objects.filter(entries__isnull=False).distinct()),
        "classes": list(PulaarPos.objects.filter(entries__isnull=False).distinct()),
        "domaines": list(PulaarDomain.objects.all()),
        "nb_racines": visibles.exclude(root_id__isnull=True).values("root_id").distinct().count(),
    }
    cache.set(cle, data, CACHE_FACETTES_TTL)
    return data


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
    if t.status == PulaarEntry.RENVOI:
        # Un pluriel rattaché n'a pas de fiche propre : on va au singulier (s'il est visible).
        cible = get_object_or_404(_termes(request), pk=t.redirect_to_id)
        return redirect(reverse("pulaar:terme", args=[cible.slug]) + "?" + urlencode(
            {"forme": t.lemma, "lang": _langue(request)}), permanent=True)
    # Comme un dictionnaire de référence : exemples et traductions sous le sens qu'ils illustrent
    # (`sense_number` = rang du sens affiché) ; sans numéro, ou numéro hors limites, ils restent groupés à part.
    # Définition standard d'abord, celle du livre dessous (PulaarEntry.sens_de_fiche) ; le public ne voit
    # celle du livre que si les droits de sa source sont établis.
    equipe = _apercu(request)
    paires = [(s, livre if livre and (equipe or livre.effective_source.is_publishable) else None)
              for s, livre in t.sens_de_fiche()]
    # Un mot n'est lié qu'à sa première occurrence sur la fiche (voir liens.premiere_occurrence).
    ordre = [s for paire in paires for s in paire if s]
    rendus = {s.pk: r for s, r in zip(ordre, liens.premiere_occurrence(ordre))}
    sens = [{"sens": s, "rendu": rendus[s.pk], "livre": livre, "rendu_livre": rendus[livre.pk] if livre else "",
             "exemples": [], "traductions": {}} for s, livre in paires]
    senses = [s for s, _ in paires]
    exemples, traductions = [], {}
    for ex in t.examples.all():
        n = ex.sense_number
        (sens[n - 1]["exemples"] if n and 1 <= n <= len(sens) else exemples).append(ex)
    for tr in t.translations.all():
        n = tr.sense_number
        cible = sens[n - 1]["traductions"] if n and 1 <= n <= len(sens) else traductions
        cible.setdefault(tr.language_code, []).append(tr)
    conjugaison_groupes = grouper_conjugaisons(t.conjugations.all(), t.dialect_id)
    non_public = not (t.status != t.BROUILLON and t.source.is_publishable)
    # Média : public seulement avec consentement / droits vérifiés ; l'équipe voit tout, marqué.
    audios = [a for a in t.audios.all() if equipe or a.public]
    images = [i for i in t.images.all() if equipe or i.public]
    avant, apres = _voisins(PulaarEntry.objects.visibles_pour(request.user).sans_renvois(), t)
    groupes = _liens(request, t, sans=None)
    pluriels = _pluriels(request, [t]).get(t.pk, [])
    singuliers = [_forme(e.lemma, e.slug, e.noun_class) for e in groupes.get("singular", [])
                  if e.status != PulaarEntry.RENVOI]
    variantes = [v for v in t.variants.all() if v.kind != PulaarEntryVariant.PLURIEL]
    forme = request.GET.get("forme", "").strip()[:200]
    forme_de = None  # bandeau « worɓe est le pluriel de gorko »
    if forme and cle_recherche(forme) != t.search_key:
        if any(cle_recherche(p.lemma) == cle_recherche(forme) for p in pluriels):
            forme_de = (forme, "le pluriel")
        elif any(v.search_key == cle_recherche(forme) for v in variantes):
            forme_de = (forme, "une autre forme")
    seo = _seo_fiche(request, t, senses)
    famille_racine, nb_famille_racine = [], 0
    if t.root_id:
        qs_fam = (PulaarEntry.objects.visibles_pour(request.user).sans_renvois()
                  .filter(root_id=t.root_id).exclude(pk=t.pk)
                  .select_related("voice").prefetch_related("extensions")
                  .order_by("voice__name_fr", "lemma", "homonym_index"))
        nb_famille_racine = qs_fam.count()
        famille_racine = list(qs_fam[:24])
    lecons_cours = _lecons_pour_terme(request.user, t)
    return render(request, "pulaar/terme.html", _ctx(
        request, seo=seo, retour=_retour(request), mot_avant=avant, mot_apres=apres, terme=t, traductions=traductions,
        sens=sens, exemples=exemples, conjugaison_groupes=conjugaison_groupes,
        extensions=list(t.extensions.all()), non_public=non_public, audios=audios, images=images,
        prononciations=list(t.pronunciations.all()), liens=_liens(request, t, sans=("plural", "singular")),
        pluriels=pluriels, singuliers=singuliers, variantes=variantes, forme_de=forme_de,
        famille_racine=famille_racine, nb_famille_racine=nb_famille_racine, lecons_cours=lecons_cours))


def _lecons_pour_terme(user, t):
    """Leçons visibles dans lesquelles le mot apparaît (hors phrases)."""
    if not t.search_key:
        return []
    from kaloum24_v2.cours.models import Lecon, Mot, mots_par_lecon

    mot_ids = {
        m_id for m_id, forme in Mot.objects.filter(nature=Mot.MOT).values_list("id", "forme")
        if cle_recherche(forme) == t.search_key
    }
    if not mot_ids:
        return []
    lecons = list(Lecon.objects.visibles_pour(user).select_related("module"))
    if not lecons:
        return []
    par_lecon = mots_par_lecon(lecons)
    return [lec for lec in lecons if mot_ids.intersection(par_lecon.get(lec.pk, ()))][:3]


def _seo_fiche(request, t, senses):
    """Description = mot, classe, 1er sens en pulaar et équivalent français s'il existe.
    Une fiche sans définition en pulaar n'est pas indexée (page trop mince)."""
    chemin = reverse("pulaar:terme", args=[t.slug])
    fra = next((tr.term for tr in t.translations.all() if tr.language_code == "fra"), "")
    texte = f"{t.lemma} ({t.pos.name_fr.lower()}) : {senses[0].text if senses else ''}"
    if fra:
        texte += f" — en français : {fra}"
    url = request.build_absolute_uri(chemin)
    racine = request.build_absolute_uri("/").rstrip("/")
    accueil = racine + reverse("pulaar:accueil")
    terme = {
        "@context": "https://schema.org",
        "@type": "DefinedTerm",
        "name": t.lemma,
        "inLanguage": "ff",
        "url": url,
        "inDefinedTermSet": {"@type": "DefinedTermSet", "name": "Dictionnaire pulaar Kaloum24", "url": accueil},
    }
    if senses:
        terme["description"] = senses[0].text[:500]
    if t.dialect_id:
        terme["termCode"] = t.dialect.code
    fil = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Kaloum24", "item": racine + "/"},
        {"@type": "ListItem", "position": 2, "name": "Dictionnaire pulaar", "item": accueil},
        {"@type": "ListItem", "position": 3, "name": t.lemma, "item": url},
    ]}
    return _seo(request, f"{t.lemma} : définition en pulaar", chemin, texte,
                noindex=not senses or t.status == PulaarEntry.BROUILLON or not t.source.is_publishable,
                jsonld=[terme, fil])


ORDRE_VOIX_RACINE = {"active": 0, "middle": 1, "passive": 2}


def racines(request):
    q = request.GET.get("q", "").strip()[:80]
    code_dialecte = request.GET.get("dialecte", "").strip()[:10]
    visibles = _termes(request).sans_renvois().exclude(root_id__isnull=True)
    if code_dialecte:
        visibles = visibles.filter(root__dialect__code=code_dialecte)
    comptes = {
        row["root_id"]: row["n"]
        for row in visibles.values("root_id").annotate(n=Count("id"))
    }
    liste = list(PulaarRoot.objects.filter(pk__in=comptes).select_related("dialect"))
    if q:
        k = cle_recherche(q)
        liste = [
            r for r in liste
            if (k and k in cle_recherche(r.form)) or q.lower() in r.form.lower()
        ]
    liste.sort(key=lambda r: (cle_recherche(r.form) or r.form, r.form, r.dialect.code if r.dialect_id else ""))
    for r in liste:
        r.nb_termes = comptes.get(r.pk, 0)
    page = Paginator(liste, PAR_PAGE).get_page(request.GET.get("page"))
    dialectes = list(
        PulaarDialect.objects.filter(
            pk__in=PulaarRoot.objects.exclude(dialect_id__isnull=True).values_list("dialect_id", flat=True).distinct()
        ).order_by("name")
    )
    filtre = bool(q or code_dialecte or page.number > 1)
    seo = _seo(
        request,
        "Racines verbales — dictionnaire pulaar",
        reverse("pulaar:racines"),
        "Index des racines pulaar et de leurs familles morphologiques (voix active, moyenne, passive et extensions).",
        noindex=filtre,
    )
    return render(request, "pulaar/racines.html", _ctx(
        request, seo=seo, q=q, dialecte=code_dialecte, dialectes=dialectes,
        page=page, total=len(liste), qs=_qs(request),
    ))


def racine(request, pk, slug):
    r = get_object_or_404(PulaarRoot.objects.select_related("dialect", "source"), pk=pk)
    if slug != r.slug:
        return redirect(reverse("pulaar:racine", args=[r.pk, r.slug]), permanent=True)
    termes = list(
        _termes(request).sans_renvois().filter(root=r)
        .select_related("voice").prefetch_related("extensions")
        .order_by("lemma", "homonym_index")
    )
    pl = _pluriels(request, termes)
    for e in termes:
        e.pluriels = pl.get(e.pk, [])
    par_voix = {}
    for e in termes:
        if e.voice_id:
            cle = (ORDRE_VOIX_RACINE.get(e.voice.code, 10), e.voice.name_fr, e.voice.code, e.voice.name_ff)
        else:
            cle = (99, "Sans voix précisée", "sans-voix", "")
        par_voix.setdefault(cle, []).append(e)
    groupes = [
        {"code": code, "nom": nom, "nom_ff": nom_ff, "termes": liste}
        for (_, nom, code, nom_ff), liste in sorted(par_voix.items(), key=lambda kv: (kv[0][0], kv[0][1]))
    ]
    chemin = reverse("pulaar:racine", args=[r.pk, r.slug])
    url = request.build_absolute_uri(chemin)
    base_url = request.build_absolute_uri("/").rstrip("/")
    fil = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Kaloum24", "item": base_url + "/"},
        {"@type": "ListItem", "position": 2, "name": "Dictionnaire pulaar", "item": base_url + reverse("pulaar:accueil")},
        {"@type": "ListItem", "position": 3, "name": f"Racine √{r.form}", "item": url},
    ]}
    desc = f"Famille morphologique de la racine pulaar √{r.form} ({len(termes)} terme{'s' if len(termes) > 1 else ''})."
    seo = _seo(request, f"Racine √{r.form} — dictionnaire pulaar", chemin, desc, noindex=not termes, jsonld=[fil])
    return render(request, "pulaar/racine.html", _ctx(
        request, seo=seo, racine=r, groupes=groupes, total=len(termes), apercu_equipe=_apercu(request),
    ))


def suggest(request):
    """Autocomplétion JSON légère utilisant le même classement que la recherche."""
    q = request.GET.get("q", "").strip()[:80]
    portee = "lemme" if request.GET.get("portee", "").strip() == "lemme" else "tout"
    if len(q) < 2:
        return JsonResponse({"results": []})
    base = _termes(request).sans_renvois()
    trouves = chercher(base, q, portee=portee)[:8]
    if not trouves:
        return JsonResponse({"results": []})
    rangs = dict(trouves)
    par_id = {
        e.pk: e
        for e in base.filter(pk__in=rangs)
        .select_related("pos", "voice")
        .prefetch_related("translations")
    }
    lang = _langue(request)
    items = []
    for pk, rang in trouves:
        e = par_id.get(pk)
        if not e:
            continue
        fra = next((tr.term for tr in e.translations.all() if tr.language_code == "fra"), "")
        items.append({
            "lemma": e.lemma,
            "slug": e.slug,
            "url": f"{reverse('pulaar:terme', args=[e.slug])}?lang={lang}",
            "raison": RAISONS[rang],
            "pos": e.pos.name_fr.lower() if e.pos_id else "",
            "voice": e.voice.name_fr.lower() if e.voice_id else "",
            "translation": fra,
        })
    resp = JsonResponse({"results": items})
    resp["Cache-Control"] = "no-store" if _apercu(request) else "public, max-age=60"
    return resp


def domaine(request, slug):
    d = get_object_or_404(PulaarDomain, slug=slug)
    termes = _termes(request).sans_renvois().filter(Q(domain=d) | Q(senses__domains=d)).distinct().order_by("lemma")
    seo = _seo(request, f"{d.name} — dictionnaire pulaar", reverse("pulaar:domaine", args=[d.slug]),
               f"Mots pulaar du domaine « {d.name} », avec leur définition en pulaar et leurs traductions.")
    return render(request, "pulaar/domaine.html", _ctx(request, seo=seo, domaine=d, termes=termes))


def _ip(request):
    return request.META.get("HTTP_X_FORWARDED_FOR", request.META.get("REMOTE_ADDR", "")).split(",")[0].strip()


def _terme_pour_proposition(request):
    slug = request.GET.get("terme", "").strip()[:220]
    if not slug:
        return None
    return (
        _termes(request)
        .sans_renvois()
        .filter(slug=slug)
        .prefetch_related("variants", "relations__target")
        .first()
    )


def _initial_pour_terme(entree):
    pluriel = next(
        (v.form for v in entree.variants.all() if v.kind == PulaarEntryVariant.PLURIEL and v.form.strip()),
        "",
    )
    if not pluriel:
        rel = next((r for r in entree.relations.all() if r.kind == PulaarRelation.PLURIEL), None)
        if rel:
            pluriel = rel.target.lemma
    return {
        "term_lemma": entree.lemma,
        "dialect": entree.dialect_id,
        "pos": entree.pos_id,
        "domain": entree.domain_id,
        "plural_form": pluriel,
        "classe_singulier": entree.noun_class_id,
        "origine": entree.origin,
        "langue_origine": entree.origin_language,
    }


@require_http_methods(["GET", "POST"])
def proposer(request):
    terme_existant = _terme_pour_proposition(request)
    initial = _initial_pour_terme(terme_existant) if (terme_existant and request.method == "GET") else None
    form = ProposalForm(request.POST or None, request.FILES or None, initial=initial)
    if request.method == "POST":
        if request.POST.get("site_web"):  # robot : on fait semblant de réussir
            return redirect(reverse("pulaar:accueil"))
        cle = f"pulaar-prop-{_ip(request)}"
        if cache.get(cle, 0) >= PROPOSITIONS_PAR_HEURE:
            messages.error(request, "Trop de propositions en peu de temps. Réessaie dans une heure.")
        elif form.is_valid():
            d = form.cleaned_data
            contenu = form.contenu()
            sens = contenu.get("sens", [])
            fra = next((t["mot"] for t in contenu.get("traductions", []) if t["langue"] == "fra"), "")
            proposition = PulaarProposal.objects.create(
                term_lemma=d["term_lemma"].strip(),
                definition_ff=sens[0]["definition"] if sens else "",
                plural_form=d["plural_form"].strip(),
                translation_fr=fra,
                dialect=d["dialect"],
                pos=d["pos"],
                domain=d["domain"],
                justification=d["justification"].strip(),
                contenu=contenu,
                audio_file=d.get("audio_file") or "",
                image_file=d.get("image_file") or "",
                contributor_name=d["contributor_name"].strip(),
                contributor_contact=d["contributor_contact"].strip(),
                show_name=d["show_name"],
                proposed_by=request.user if request.user.is_authenticated else None,
                code_suivi=nouveau_code_suivi(),
            )
            cache.set(cle, cache.get(cle, 0) + 1, 3600)
            lien = request.build_absolute_uri(
                reverse("wagtailsnippets_pulaar_pulaarproposal:edit", args=[proposition.pk]))
            avertir_equipe(f"Mot à relire : {proposition.term_lemma}",
                           f"Un mot a été proposé pour le dictionnaire.\n\nÀ relire ici : {lien}\n")
            messages.success(
                request,
                f"Merci — ta proposition part en relecture avant toute publication. Code de suivi : {proposition.code_suivi}",
            )
            return redirect(reverse("pulaar:accueil"))
    from .forms import LANGUES
    return render(request, "pulaar/proposer.html", _ctx(
        request, seo=_seo(request, "Proposer un mot", reverse("pulaar:proposer"), noindex=True), form=form,
        terme_existant=terme_existant, langues=LANGUES,
        types_formes=[t for t in PulaarEntryVariant.TYPES if t[0] != "plural"],
        sens=form.sens or [{}], traductions=form.traductions or [{}], autres_formes=form.autres_formes))


POLICES_HORS_LIGNE = [f"pulaar/fonts/charis/charis-{v}.woff2" for v in ("400", "ext-400", "700", "ext-700")]


@require_GET
def hors_ligne(request):
    """Page de téléchargement et de recherche sans réseau (le téléphone garde cette page)."""
    seo = _seo(request, "Dictionnaire pulaar hors ligne", reverse("pulaar:hors_ligne"),
               "Télécharger le dictionnaire pulaar sur son téléphone et chercher sans connexion.", noindex=True)
    return render(request, "pulaar/hors_ligne.html", _ctx(
        request, seo=seo, polices=[static(p) for p in POLICES_HORS_LIGNE]))


@require_GET
def hors_ligne_version(request):
    reponse = JsonResponse({"version": export_hors_ligne.version(),
                            "entrees": PulaarEntry.objects.publiques().sans_renvois().count()})
    reponse["Cache-Control"] = "no-cache"
    return reponse


@require_GET
def hors_ligne_donnees(request):
    contenu = export_hors_ligne.paquet(export_hors_ligne.version())
    if "gzip" in request.headers.get("Accept-Encoding", ""):
        reponse = HttpResponse(contenu, content_type="application/json; charset=utf-8")
        reponse["Content-Encoding"] = "gzip"
    else:
        reponse = HttpResponse(gzip.decompress(contenu), content_type="application/json; charset=utf-8")
    reponse["Vary"] = "Accept-Encoding"
    reponse["Cache-Control"] = "no-cache"
    reponse["X-Robots-Tag"] = "noindex"
    return reponse
