"""Vues publiques et exports ouverts de l'observatoire des marchés publics (Sprint M1)."""
import csv
import io

from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db.models import Count, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_GET

from .models import (
    CATEGORIES_MARCHE,
    CODES_CATEGORIE_MARCHE,
    CODES_TYPE_AVIS,
    TYPES_AVIS,
    AvisMarche,
    SourceMarche,
)

PAR_PAGE = 20
_CARACTERES_FORMULE = ("=", "+", "-", "@", "\t", "\r")


def _cellule_csv_sure(valeur) -> str:
    texte = "" if valeur is None else str(valeur)
    if texte.startswith(_CARACTERES_FORMULE):
        return "'" + texte
    return texte


def _filtrer_avis(request):
    qs = AvisMarche.objects.filter(visible=True).select_related("source")
    q = (request.GET.get("q") or "").strip()[:120]
    type_avis = (request.GET.get("type") or "").strip()
    categorie = (request.GET.get("categorie") or "").strip()
    source_code = (request.GET.get("source") or "").strip()
    statut = (request.GET.get("statut") or "tous").strip().lower()

    if q:
        qs = qs.filter(
            Q(titre__icontains=q)
            | Q(resume__icontains=q)
            | Q(reference__icontains=q)
            | Q(autorite_contractante__icontains=q)
        )
    if type_avis in CODES_TYPE_AVIS:
        qs = qs.filter(type_avis=type_avis)
    else:
        type_avis = ""
    if categorie in CODES_CATEGORIE_MARCHE:
        qs = qs.filter(categorie_marche=categorie)
    else:
        categorie = ""
    if source_code:
        qs = qs.filter(source__code=source_code)
    if statut == "ouverts":
        aujourd_hui = timezone.localdate()
        qs = qs.exclude(type_avis__in=("attribution", "plan_passation")).filter(
            Q(date_cloture__isnull=True) | Q(date_cloture__gte=aujourd_hui)
        )
    else:
        statut = "tous"

    filtres = {
        "q": q,
        "type": type_avis,
        "categorie": categorie,
        "source": source_code,
        "statut": statut,
    }
    return qs, filtres


@require_GET
def liste_marches(request):
    qs, filtres = _filtrer_avis(request)
    base_pub = AvisMarche.objects.filter(visible=True)
    aujourd_hui = timezone.localdate()

    paginator = Paginator(qs, PAR_PAGE)
    page_num = request.GET.get("page", 1)
    try:
        page_obj = paginator.page(page_num)
    except PageNotAnInteger:
        page_obj = paginator.page(1)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages)

    sources = list(
        SourceMarche.objects.filter(actif=True)
        .annotate(nb_avis=Count("avis", filter=Q(avis__visible=True)))
        .order_by("nom")
    )

    kpis = {
        "total": base_pub.count(),
        "ouverts": base_pub.exclude(type_avis__in=("attribution", "plan_passation"))
        .filter(Q(date_cloture__isnull=True) | Q(date_cloture__gte=aujourd_hui))
        .count(),
        "attributions": base_pub.filter(type_avis="attribution").count(),
        "sources_actives": len(sources),
    }

    return render(
        request,
        "marches/liste.html",
        {
            "page_obj": page_obj,
            "filtres": filtres,
            "kpis": kpis,
            "sources": sources,
            "types_avis": TYPES_AVIS,
            "categories": CATEGORIES_MARCHE,
            "filtres_actifs": any(
                [filtres["q"], filtres["type"], filtres["categorie"], filtres["source"], filtres["statut"] == "ouverts"]
            ),
        },
    )


@require_GET
def detail_marche(request, pk: int):
    avis = get_object_or_404(
        AvisMarche.objects.select_related("source"),
        pk=pk,
        visible=True,
    )
    autres = list(
        AvisMarche.objects.filter(visible=True, source=avis.source)
        .exclude(pk=avis.pk)
        .select_related("source")[:5]
    )
    return render(
        request,
        "marches/detail.html",
        {
            "avis": avis,
            "autres": autres,
        },
    )


@require_GET
def export_csv(request):
    qs, _ = _filtrer_avis(request)
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(
        [
            "id",
            "reference",
            "titre",
            "type_avis",
            "categorie",
            "autorite_contractante",
            "pays",
            "methode",
            "date_publication",
            "date_cloture",
            "source",
            "url_officielle",
            "langue",
        ]
    )
    for avis in qs[:500]:
        writer.writerow(
            [
                _cellule_csv_sure(v)
                for v in [
                    avis.pk,
                    avis.reference,
                    avis.titre,
                    avis.get_type_avis_display(),
                    avis.get_categorie_marche_display(),
                    avis.autorite_contractante,
                    avis.pays,
                    avis.methode,
                    avis.date_publication.isoformat(),
                    avis.date_cloture.isoformat() if avis.date_cloture else "",
                    avis.source.nom,
                    avis.url_officielle,
                    avis.langue,
                ]
            ]
        )
    resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="kaloum24-marches-publics.csv"'
    resp["Cache-Control"] = "public, max-age=300"
    return resp


@require_GET
def export_json(request):
    qs, filtres = _filtrer_avis(request)
    items = [
        {
            "id": avis.pk,
            "reference": avis.reference,
            "titre": avis.titre,
            "resume": avis.resume,
            "type_avis": avis.type_avis,
            "type_avis_libelle": avis.get_type_avis_display(),
            "categorie_marche": avis.categorie_marche,
            "categorie_libelle": avis.get_categorie_marche_display(),
            "autorite_contractante": avis.autorite_contractante,
            "pays": avis.pays,
            "methode": avis.methode,
            "date_publication": avis.date_publication.isoformat(),
            "date_cloture": avis.date_cloture.isoformat() if avis.date_cloture else None,
            "ouvert": avis.est_ouvert,
            "source": {
                "code": avis.source.code,
                "nom": avis.source.nom,
                "type": avis.source.type_source,
            },
            "url_officielle": avis.url_officielle,
            "langue": avis.langue,
        }
        for avis in qs[:500]
    ]
    payload = {
        "attribution": "Kaloum24 — Observatoire des marchés publics (sources officielles citées)",
        "licence": "Réutilisation avec mention de la source officielle d'origine",
        "genere_le": timezone.now().isoformat(),
        "filtres": filtres,
        "total": len(items),
        "avis": items,
    }
    resp = JsonResponse(payload, json_dumps_params={"ensure_ascii": False})
    resp["Cache-Control"] = "public, max-age=300"
    return resp
