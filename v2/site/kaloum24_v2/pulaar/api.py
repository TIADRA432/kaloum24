"""API publique JSON v1 en lecture seule — Saggitorde Pulaar (/api/v1/pulaar/).

Règles strictes :
- Seules les sources de statut `public_domain` ou `open_license` sont exposées
  (jamais `permission_granted`, `permission_pending`, `to_check` ni `restricted`,
  même pour un administrateur connecté).
- Les entrées `draft` sont toujours exclues ; les `redirect` redirigent en 301
  vers leur cible ouverte (ou 404 si la cible n'est pas ouverte).
- Attribution obligatoire et limitation de débit (rate-limiting) par IP hachée et globale.
"""
import hashlib

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, Q
from django.http import HttpResponsePermanentRedirect, JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET

from .models import (
    PulaarDomain,
    PulaarEntry,
    PulaarRoot,
    PulaarSenseDomain,
    PulaarSource,
)
from .recherche import PORTEES, RAISONS, chercher

API_VERSION = "1.0"
API_DROITS_OUVERTS = (PulaarSource.PUBLIC, PulaarSource.LIBRE)
API_PULAAR_LIMITE_PAR_MIN = 120
API_PULAAR_LIMITE_GLOBALE_PAR_MIN = 2000


def _ip_hash(request) -> str:
    ip = (
        request.META.get("HTTP_X_FORWARDED_FOR")
        or request.META.get("REMOTE_ADDR")
        or ""
    ).split(",")[0].strip()
    return hashlib.sha256(ip.encode("utf-8")).hexdigest()[:24]


def _compter_minute(cle: str) -> int:
    cache.add(cle, 0, 60)
    try:
        return cache.incr(cle)
    except ValueError:
        return 1


def _verifier_quota(request) -> tuple[bool, int, int]:
    limite = int(getattr(settings, "API_PULAAR_LIMITE_PAR_MIN", API_PULAAR_LIMITE_PAR_MIN))
    limite_globale = int(
        getattr(settings, "API_PULAAR_LIMITE_GLOBALE_PAR_MIN", API_PULAAR_LIMITE_GLOBALE_PAR_MIN)
    )
    n_ip = _compter_minute(f"k24-api-pulaar-ip:{_ip_hash(request)}")
    n_global = _compter_minute("k24-api-pulaar-global")
    if n_ip > limite or n_global > limite_globale:
        return False, 0, limite
    return True, max(0, limite - n_ip), limite


def _reponse_quota_depasse(limite: int) -> JsonResponse:
    resp = JsonResponse(
        {
            "erreur": "Trop de requêtes. Réessaie dans une minute.",
            "limite_par_minute": limite,
        },
        status=429,
        json_dumps_params={"ensure_ascii": False},
    )
    resp["Retry-After"] = "60"
    resp["X-API-Version"] = API_VERSION
    resp["X-RateLimit-Limit"] = str(limite)
    resp["X-RateLimit-Remaining"] = "0"
    resp["Access-Control-Allow-Origin"] = "*"
    return resp


def _json_api(payload: dict, request, restant: int, limite: int, status: int = 200) -> JsonResponse:
    resp = JsonResponse(payload, status=status, json_dumps_params={"ensure_ascii": False})
    resp["Access-Control-Allow-Origin"] = "*"
    resp["X-API-Version"] = API_VERSION
    resp["X-RateLimit-Limit"] = str(limite)
    resp["X-RateLimit-Remaining"] = str(restant)
    if status == 200:
        resp["Cache-Control"] = "public, max-age=300"
    return resp


def _int_param(request, nom: str, defaut: int, mini: int, maxi: int) -> int:
    brut = (request.GET.get(nom) or "").strip()
    if not brut.isdigit():
        return defaut
    return max(mini, min(maxi, int(brut)))


def _attribution(request) -> dict:
    return {
        "site": "Kaloum24 — Saggitorde Pulaar",
        "url": request.build_absolute_uri(reverse("pulaar:accueil")),
        "regle": "Attribution obligatoire à Kaloum24 et à la source d'origine mentionnée sur chaque fiche.",
        "licences_autorisees": list(API_DROITS_OUVERTS),
    }


def _source_ouverte(source) -> bool:
    return source is not None and source.rights_status in API_DROITS_OUVERTS


def _queryset_ouvert():
    return PulaarEntry.objects.filter(
        source__rights_status__in=API_DROITS_OUVERTS
    ).exclude(status__in=(PulaarEntry.BROUILLON, PulaarEntry.RENVOI))


def _comptes_domaines_ouverts() -> dict[int, int]:
    """Renvoie {domain_id: nb_entrees_ouvertes} en 2 requêtes légères sans produit cartésien."""
    ouvertes = _queryset_ouvert()
    paires: set[tuple[int, int]] = set(
        ouvertes.exclude(domain_id__isnull=True).values_list("domain_id", "id")
    )
    paires.update(
        PulaarSenseDomain.objects.filter(
            sense__entry__source__rights_status__in=API_DROITS_OUVERTS
        )
        .exclude(sense__entry__status__in=(PulaarEntry.BROUILLON, PulaarEntry.RENVOI))
        .values_list("domain_id", "sense__entry_id")
    )
    comptes: dict[int, int] = {}
    for dom_id, _ in paires:
        comptes[dom_id] = comptes.get(dom_id, 0) + 1
    return comptes


def _ser_source(s) -> dict:
    return {
        "id": s.pk,
        "name": s.name,
        "license": s.license,
        "rights_status": s.rights_status,
        "url": s.url,
    }


def _ser_entree_resume(e, request, match_reason: str | None = None) -> dict:
    premier_sens = None
    for s in e.senses.all():
        if _source_ouverte(s.effective_source) and (s.text or "").strip():
            premier_sens = s.text
            break

    data = {
        "id": e.pk,
        "lemma": e.lemma,
        "slug": e.slug,
        "url_api": request.build_absolute_uri(reverse("pulaar_api_terme_detail", args=[e.slug])),
        "url_web": request.build_absolute_uri(reverse("pulaar:terme", args=[e.slug])),
        "status": e.status,
        "dialect": {"code": e.dialect.code, "name": e.dialect.name},
        "pos": {"code": e.pos.code, "name_fr": e.pos.name_fr, "name_ff": e.pos.name_ff},
        "noun_class": e.noun_class.marker if e.noun_class_id else None,
        "domain": {"slug": e.domain.slug, "name": e.domain.name} if e.domain_id else None,
        "premier_sens": premier_sens,
        "source": _ser_source(e.source),
        "updated_at": e.updated_at.isoformat() if e.updated_at else None,
    }
    if match_reason is not None:
        data["match_reason"] = match_reason
    return data


def _ser_entree_detail(e, request) -> dict:
    data = _ser_entree_resume(e, request)
    data["homonym_index"] = e.homonym_index
    data["origin"] = e.origin
    data["origin_language"] = e.origin_language
    data["etymology"] = e.etymology
    data["usage_note"] = e.usage_note

    if e.root_id and (e.root.source_id is None or _source_ouverte(e.root.source)):
        data["root"] = {"id": e.root.pk, "form": e.root.form, "slug": e.root.slug}
    else:
        data["root"] = None

    if e.voice_id:
        data["voice"] = {
            "code": e.voice.code,
            "name_fr": e.voice.name_fr,
            "name_ff": e.voice.name_ff,
        }
    else:
        data["voice"] = None

    data["extensions"] = [
        {"marker": ext.marker, "name_fr": ext.name_fr, "name_ff": ext.name_ff}
        for ext in e.extensions.all()
    ]

    data["senses"] = [
        {
            "id": s.pk,
            "text": s.text,
            "source": _ser_source(s.effective_source),
            "source_locator": s.source_locator,
            "domains": [{"slug": d.slug, "name": d.name} for d in s.domains.all()],
        }
        for s in e.senses.all()
        if _source_ouverte(s.effective_source)
    ]

    data["variants"] = [
        {
            "form": v.form,
            "kind": v.kind,
            "noun_class": v.noun_class.marker if v.noun_class_id else None,
            "note": v.note,
        }
        for v in e.variants.all()
    ]

    data["pronunciations"] = [
        {
            "ipa": p.ipa,
            "dialect": p.dialect.code if p.dialect_id else None,
            "note": p.note,
        }
        for p in e.pronunciations.all()
    ]

    data["examples"] = [
        {
            "sense_number": ex.sense_number,
            "text": ex.text,
            "translation": ex.translation,
            "source": _ser_source(ex.source or e.source),
            "source_locator": ex.source_locator,
        }
        for ex in e.examples.all()
        if ex.source_id is None or _source_ouverte(ex.source)
    ]

    data["translations"] = [
        {
            "sense_number": tr.sense_number,
            "language_code": tr.language_code,
            "term": tr.term,
            "is_validated": tr.is_validated,
            "source": _ser_source(tr.source or e.source),
        }
        for tr in e.translations.all()
        if tr.source_id is None or _source_ouverte(tr.source)
    ]

    data["relations"] = [
        {
            "kind": rel.kind,
            "target_slug": rel.target.slug,
            "target_lemma": rel.target.lemma,
            "note": rel.note,
        }
        for rel in e.relations.all()
        if rel.target.status not in (PulaarEntry.BROUILLON, PulaarEntry.RENVOI)
        and _source_ouverte(rel.target.source)
    ]

    data["audios"] = [
        {
            "speaker": a.speaker,
            "dialect": a.dialect.code if a.dialect_id else None,
            "url": request.build_absolute_uri(a.audio.url),
        }
        for a in e.audios.all()
        if a.consent_given and (a.source_id is None or _source_ouverte(a.source))
    ]
    return data


@require_GET
def api_index(request):
    """Index auto-documenté de l'API publique ouverte Pulaar v1."""
    ok, restant, limite = _verifier_quota(request)
    if not ok:
        return _reponse_quota_depasse(limite)

    def _abs(name):
        return request.build_absolute_uri(reverse(name))

    ouvertes = _queryset_ouvert()
    nb_entrees = ouvertes.count()
    nb_sources = PulaarSource.objects.filter(rights_status__in=API_DROITS_OUVERTS).count()
    nb_domaines = len(_comptes_domaines_ouverts())
    nb_racines = (
        PulaarRoot.objects.filter(entries__in=ouvertes)
        .filter(Q(source__isnull=True) | Q(source__rights_status__in=API_DROITS_OUVERTS))
        .distinct()
        .count()
    )

    limite_globale = int(
        getattr(settings, "API_PULAAR_LIMITE_GLOBALE_PAR_MIN", API_PULAAR_LIMITE_GLOBALE_PAR_MIN)
    )
    return _json_api(
        {
            "service": "Kaloum24 — API ouverte Saggitorde Pulaar",
            "version": API_VERSION,
            "genere_le": timezone.now().isoformat(),
            "attribution": _attribution(request),
            "rate_limit": {"par_minute": limite, "global_par_minute": limite_globale},
            "statistiques": {
                "entrees": nb_entrees,
                "sources": nb_sources,
                "domaines": nb_domaines,
                "racines": nb_racines,
            },
            "endpoints": {
                "termes": {
                    "url": _abs("pulaar_api_termes"),
                    "params": [
                        "q",
                        "portee (tout|lemme)",
                        "dialecte",
                        "pos",
                        "classe",
                        "domaine",
                        "racine",
                        "source",
                        "statut (documented|validated)",
                        "limit (<=100)",
                        "offset",
                    ],
                },
                "terme_detail": {
                    "url": request.build_absolute_uri("/api/v1/pulaar/termes/<slug>/"),
                    "params": [],
                },
                "sources": {"url": _abs("pulaar_api_sources"), "params": []},
                "domaines": {"url": _abs("pulaar_api_domaines"), "params": []},
                "racines": {
                    "url": _abs("pulaar_api_racines"),
                    "params": ["q", "limit (<=100)", "offset"],
                },
            },
        },
        request,
        restant,
        limite,
    )


@require_GET
def api_termes(request):
    """Recherche et parcours filtré des entrées sous licence ouverte."""
    ok, restant, limite = _verifier_quota(request)
    if not ok:
        return _reponse_quota_depasse(limite)

    base = _queryset_ouvert()

    dialecte = (request.GET.get("dialecte") or "").strip()
    if dialecte:
        base = base.filter(dialect__code=dialecte)

    pos = (request.GET.get("pos") or "").strip()
    if pos:
        base = base.filter(pos__code=pos)

    classe = (request.GET.get("classe") or "").strip()
    if classe:
        base = base.filter(noun_class__marker=classe)

    domaine = (request.GET.get("domaine") or "").strip()
    if domaine:
        base = base.filter(Q(domain__slug=domaine) | Q(senses__domains__slug=domaine)).distinct()

    racine_p = (request.GET.get("racine") or "").strip()
    if racine_p.isdigit():
        base = base.filter(root_id=int(racine_p))

    source_p = (request.GET.get("source") or "").strip()
    if source_p.isdigit():
        base = base.filter(source_id=int(source_p))

    statut = (request.GET.get("statut") or "").strip()
    if statut in (PulaarEntry.DOCUMENTE, PulaarEntry.VALIDE):
        base = base.filter(status=statut)

    limit = _int_param(request, "limit", 25, 1, 100)
    offset = _int_param(request, "offset", 0, 0, 100000)

    q = (request.GET.get("q") or "").strip()
    portee = (request.GET.get("portee") or "tout").strip()
    if portee not in PORTEES:
        portee = "tout"

    if q:
        trouves = chercher(base, q, portee=portee)
        total = len(trouves)
        tranche = trouves[offset:offset + limit]
        ids = [i for i, _ in tranche]
        rangs = dict(tranche)
        par_id = {
            e.pk: e
            for e in PulaarEntry.objects.filter(pk__in=ids)
            .select_related("dialect", "pos", "noun_class", "domain", "source")
            .prefetch_related("senses__source")
        }
        results = [
            _ser_entree_resume(par_id[i], request, match_reason=RAISONS.get(rangs[i]))
            for i in ids
            if i in par_id
        ]
    else:
        qs_trie = base.order_by("lemma", "homonym_index")
        total = qs_trie.count()
        entrees = list(
            qs_trie.select_related("dialect", "pos", "noun_class", "domain", "source")
            .prefetch_related("senses__source")[offset:offset + limit]
        )
        results = [_ser_entree_resume(e, request) for e in entrees]

    return _json_api(
        {
            "attribution": _attribution(request),
            "count": total,
            "limit": limit,
            "offset": offset,
            "results": results,
        },
        request,
        restant,
        limite,
    )


@require_GET
def api_terme_detail(request, slug: str):
    """Fiche complète d'une entrée ouverte (sous-éléments filtrés selon leurs propres droits)."""
    ok, restant, limite = _verifier_quota(request)
    if not ok:
        return _reponse_quota_depasse(limite)

    entree = (
        PulaarEntry.objects.select_related(
            "dialect",
            "pos",
            "noun_class",
            "domain",
            "source",
            "root__source",
            "voice",
            "redirect_to__source",
        )
        .prefetch_related(
            "extensions",
            "senses__source",
            "senses__domains",
            "variants__noun_class",
            "pronunciations__dialect",
            "examples__source",
            "translations__source",
            "relations__target__source",
            "audios__dialect",
            "audios__source",
            "audios__audio",
        )
        .filter(slug=slug)
        .first()
    )

    if entree is None or entree.status == PulaarEntry.BROUILLON or not _source_ouverte(entree.source):
        return _json_api(
            {"erreur": "Terme introuvable ou non disponible via l'API ouverte."},
            request,
            restant,
            limite,
            status=404,
        )

    if entree.status == PulaarEntry.RENVOI:
        cible = entree.redirect_to
        if (
            cible is not None
            and cible.status not in (PulaarEntry.BROUILLON, PulaarEntry.RENVOI)
            and _source_ouverte(cible.source)
        ):
            return HttpResponsePermanentRedirect(
                reverse("pulaar_api_terme_detail", args=[cible.slug])
            )
        return _json_api(
            {"erreur": "Terme introuvable ou non disponible via l'API ouverte."},
            request,
            restant,
            limite,
            status=404,
        )

    return _json_api(
        {
            "attribution": _attribution(request),
            "terme": _ser_entree_detail(entree, request),
        },
        request,
        restant,
        limite,
    )


@require_GET
def api_sources(request):
    """Liste des sources ouvertes (public_domain / open_license) avec effectif exposé."""
    ok, restant, limite = _verifier_quota(request)
    if not ok:
        return _reponse_quota_depasse(limite)

    sources = (
        PulaarSource.objects.filter(rights_status__in=API_DROITS_OUVERTS)
        .annotate(
            nb_entrees=Count(
                "entries",
                filter=~Q(entries__status__in=(PulaarEntry.BROUILLON, PulaarEntry.RENVOI)),
            )
        )
        .order_by("name")
    )
    results = [
        {**_ser_source(s), "nb_entrees": s.nb_entrees}
        for s in sources
    ]
    return _json_api(
        {"attribution": _attribution(request), "count": len(results), "results": results},
        request,
        restant,
        limite,
    )


@require_GET
def api_domaines(request):
    """Domaines thématiques disposant d'au moins une entrée ouverte."""
    ok, restant, limite = _verifier_quota(request)
    if not ok:
        return _reponse_quota_depasse(limite)

    comptes = _comptes_domaines_ouverts()
    domaines = PulaarDomain.objects.filter(pk__in=comptes.keys()).order_by("name")
    results = [
        {
            "slug": d.slug,
            "name": d.name,
            "nb_entrees": comptes[d.pk],
        }
        for d in domaines
    ]
    return _json_api(
        {"attribution": _attribution(request), "count": len(results), "results": results},
        request,
        restant,
        limite,
    )


@require_GET
def api_racines(request):
    """Racines morphologiques rattachées à au moins une entrée ouverte."""
    ok, restant, limite = _verifier_quota(request)
    if not ok:
        return _reponse_quota_depasse(limite)

    ouvertes = _queryset_ouvert()
    qs = (
        PulaarRoot.objects.filter(entries__in=ouvertes)
        .filter(Q(source__isnull=True) | Q(source__rights_status__in=API_DROITS_OUVERTS))
        .select_related("source", "dialect")
        .distinct()
        .order_by("form")
    )
    q = (request.GET.get("q") or "").strip()
    if q:
        qs = qs.filter(form__icontains=q)

    limit = _int_param(request, "limit", 50, 1, 100)
    offset = _int_param(request, "offset", 0, 0, 100000)
    total = qs.count()

    results = [
        {
            "id": r.pk,
            "form": r.form,
            "slug": r.slug,
            "dialect": {"code": r.dialect.code, "name": r.dialect.name} if r.dialect_id else None,
            "source": _ser_source(r.source) if r.source_id else None,
            "nb_entrees": ouvertes.filter(root=r).count(),
        }
        for r in qs[offset:offset + limit]
    ]
    return _json_api(
        {
            "attribution": _attribution(request),
            "count": total,
            "limit": limit,
            "offset": offset,
            "results": results,
        },
        request,
        restant,
        limite,
    )
