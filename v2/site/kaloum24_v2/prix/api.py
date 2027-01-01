"""API publique JSON v1 — HORUS : L'Œil des Marchés (/api/horus/v1/).

Lecture seule, cache HTTP 5 min, attribution/licence systématiques, aucune donnée personnelle
ni alerte non publiée exposée.
"""
from django.http import JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET

from . import services
from .models import AlerteMarche, IndicePEOA, Pays, Produit, SourceDonnee

API_VERSION = "1.0"
API_LICENCE = "CC BY-IGO (PAM/HDX) ; CC BY 4.0 (Banque mondiale Pink Sheet & agrégats citoyens Kaloum24)"
DEVISES_OK = {"USD", "EUR", "XOF", "GNF", "SLE", "GMD", "LRD", "GHS", "NGN", "MRU", "CVE"}


def _json_public(payload, status=200):
    resp = JsonResponse(payload, status=status, json_dumps_params={"ensure_ascii": False})
    resp["Cache-Control"] = "public, max-age=300"
    return resp


def _int_param(request, nom, defaut, mini, maxi):
    brut = (request.GET.get(nom) or "").strip()
    if not brut.isdigit():
        return defaut
    return max(mini, min(maxi, int(brut)))


@require_GET
def api_index(request):
    """Index auto-documenté de l'API publique HORUS v1."""
    def _abs(name):
        return request.build_absolute_uri(reverse(name))

    return _json_public({
        "service": "HORUS — L'Œil des Marchés (Kaloum24)",
        "version": API_VERSION,
        "genere_le": timezone.now().isoformat(),
        "attribution": services.ATTRIBUTION_OUVERTE,
        "licence": API_LICENCE,
        "endpoints": {
            "pays": {"url": _abs("horus_api_pays"), "params": ["actif (1|0)", "vague (1|2|3)"]},
            "sources": {"url": _abs("horus_api_sources"), "params": []},
            "prix": {"url": _abs("horus_api_prix"), "params": ["pays", "produit", "niveau", "limit (<=500)", "offset"]},
            "comparer": {"url": _abs("horus_api_comparer"), "params": ["produit (requis)", "devise", "niveau", "pays"]},
            "peoa": {"url": _abs("horus_api_peoa"), "params": ["type (standard|national)", "pays"]},
            "alertes": {"url": _abs("horus_api_alertes"), "params": ["type", "pays"]},
            "mines": {"url": _abs("horus_api_mines"), "params": []},
        },
    })


@require_GET
def api_pays(request):
    qs = Pays.objects.all().order_by("vague", "nom")
    actif_p = (request.GET.get("actif") or "").strip()
    if actif_p == "1":
        qs = qs.filter(actif=True)
    elif actif_p == "0":
        qs = qs.filter(actif=False)
    vague_p = (request.GET.get("vague") or "").strip()
    if vague_p.isdigit():
        qs = qs.filter(vague=int(vague_p))
    results = [
        {
            "iso3": p.iso3,
            "iso2": p.iso2,
            "nom": p.nom,
            "devise_defaut": p.devise_defaut,
            "zone_economique": p.zone_economique,
            "vague": p.vague,
            "actif": p.actif,
        }
        for p in qs
    ]
    return _json_public({"count": len(results), "results": results})


@require_GET
def api_sources(request):
    results = [
        {
            "code": s.code,
            "nom": s.nom,
            "organisme": s.organisme,
            "nature": s.nature,
            "url": s.url,
            "licence": s.licence,
            "attribution": s.attribution,
            "frequence": s.frequence,
            "fiabilite_defaut": s.fiabilite_defaut,
        }
        for s in SourceDonnee.objects.all().order_by("nature", "nom")
    ]
    return _json_public({"count": len(results), "results": results})


@require_GET
def api_prix(request):
    pid_brut = (request.GET.get("produit") or "").strip()
    pid = int(pid_brut) if pid_brut.isdigit() else None
    pays_code = (request.GET.get("pays") or "").strip().upper() or None
    niveau = (request.GET.get("niveau") or "detail").strip().lower()
    if niveau not in ("detail", "gros", "international"):
        niveau = "detail"
    limit = _int_param(request, "limit", 100, 1, 500)
    offset = _int_param(request, "offset", 0, 0, 100000)

    toutes = services.donnees_ouvertes(produit_id=pid, pays_iso3=pays_code, niveau_prix=niveau)
    page = toutes[offset : offset + limit]
    return _json_public({
        "attribution": services.ATTRIBUTION_OUVERTE,
        "licence": API_LICENCE,
        "count": len(toutes),
        "limit": limit,
        "offset": offset,
        "results": page,
    })


@require_GET
def api_comparer(request):
    pid_brut = (request.GET.get("produit") or "").strip()
    if not pid_brut.isdigit():
        return _json_public({"error": "Paramètre 'produit' (identifiant numérique) requis."}, status=400)
    prod = Produit.objects.filter(pk=int(pid_brut)).first()
    if not prod:
        return _json_public({"error": "Produit introuvable."}, status=404)

    devise = (request.GET.get("devise") or "USD").strip().upper()
    if devise not in DEVISES_OK:
        devise = "USD"
    niveau = (request.GET.get("niveau") or "detail").strip().lower()
    if niveau not in ("detail", "gros"):
        niveau = "detail"
    pays_brut = (request.GET.get("pays") or "").strip()
    pays_liste = [c.strip().upper() for c in pays_brut.split(",") if c.strip()] or None

    res = services.comparer_pays(prod, pays_iso3_list=pays_liste, devise_cible=devise, niveau_prix=niveau)
    lignes = [
        {
            **l,
            "date_reference": l["date_reference"].isoformat() if l["date_reference"] else None,
            "date_taux": l["date_taux"].isoformat() if l["date_taux"] else None,
        }
        for l in res["lignes"]
    ]
    return _json_public({
        "produit": {"id": prod.pk, "nom": prod.nom, "unite": prod.unite},
        "niveau_prix": res["niveau_prix"],
        "devise_cible": res["devise_cible"],
        "ecart_dates_jours": res["ecart_dates_jours"],
        "alerte_dates_decalees": res["alerte_dates_decalees"],
        "pays_manquants": res["pays_manquants"],
        "avertissement": "La conversion nominale au taux historique ne mesure pas directement le pouvoir d'achat local.",
        "results": lignes,
    })


@require_GET
def api_peoa(request):
    type_p = (request.GET.get("type") or "standard").strip().lower()
    if type_p not in ("standard", "national"):
        type_p = "standard"
    pays_code = (request.GET.get("pays") or "").strip().upper()

    qs_pays = Pays.objects.filter(actif=True).exclude(iso3="WLD").order_by("vague", "nom")
    if pays_code:
        qs_pays = qs_pays.filter(iso3=pays_code)

    classables = []
    insuffisants = []
    for p in qs_pays:
        idx = IndicePEOA.objects.filter(type_panier=type_p, pays=p).order_by("-mois").first()
        if not idx:
            continue
        item = {
            "type_panier": idx.type_panier,
            "pays": p.iso3,
            "nom_pays": p.nom,
            "mois": idx.mois.isoformat(),
            "devise": idx.devise,
            "cout_local": float(idx.cout_local) if idx.cout_local is not None else None,
            "cout_usd": float(idx.cout_usd) if idx.cout_usd is not None else None,
            "cout_xof": float(idx.cout_xof) if idx.cout_xof is not None else None,
            "indice_base_100": float(idx.indice_base_100) if idx.indice_base_100 is not None else None,
            "variation_1m_pct": float(idx.variation_1m_pct) if idx.variation_1m_pct is not None else None,
            "ratio_smig_pct": float(idx.ratio_smig_pct) if idx.ratio_smig_pct is not None else None,
            "completude_pct": idx.completude_pct,
            "statut_completude": idx.statut_completude,
            "nb_postes_total": idx.nb_postes_total,
            "nb_postes_actualises": idx.nb_postes_actualises,
            "nb_postes_reportes": idx.nb_postes_reportes,
        }
        if idx.cout_local is not None:
            classables.append(item)
        else:
            insuffisants.append(item)

    return _json_public({
        "type_panier": type_p,
        "attribution": services.ATTRIBUTION_OUVERTE,
        "classables": classables,
        "insuffisants": insuffisants,
    })


@require_GET
def api_alertes(request):
    """Alertes économiques publiées/validées uniquement (jamais `detectee` ni `ecartee`)."""
    qs = AlerteMarche.objects.filter(statut__in=("publiee", "validee")).select_related("pays", "produit")
    type_p = (request.GET.get("type") or "").strip().lower()
    if type_p:
        qs = qs.filter(type_alerte=type_p)
    pays_code = (request.GET.get("pays") or "").strip().upper()
    if pays_code:
        qs = qs.filter(pays__iso3=pays_code)

    results = [
        {
            "id": a.pk,
            "type_alerte": a.type_alerte,
            "severite": a.severite,
            "pays": a.pays.iso3 if a.pays_id else None,
            "produit": a.produit.nom if a.produit_id else None,
            "zone": a.zone,
            "date_reference": a.date_reference.isoformat(),
            "titre": a.titre,
            "faits_mesures": a.faits_mesures,
            "facteurs_verifies": a.facteurs_verifies,
            "hypotheses": a.hypotheses,
            "metriques": a.metrique_json,
        }
        for a in qs[:100]
    ]
    return _json_public({"count": len(results), "results": results})


@require_GET
def api_mines(request):
    """Cours mondiaux des matières premières minières (Niveau 1 — World Bank Pink Sheet)."""
    from .mines import construire_tableau_mines

    tableau = construire_tableau_mines(nb_mois=24)
    series = [
        {
            "code": l["code"],
            "nom": l["nom"],
            "niveau_prix": "international",
            "pays": "WLD",
            "devise": "USD",
            "unite": l["unite"],
            "unite_brute": l["unite_brute"],
            "date_reference": l["date_reference"].isoformat(),
            "prix_usd": float(l["prix_usd"]),
            "equiv_gnf": float(l["equiv_gnf"]) if l["equiv_gnf"] is not None else None,
            "variation_mm_pct": float(l["var_mm"]) if l["var_mm"] is not None else None,
            "variation_aa_pct": float(l["var_aa"]) if l["var_aa"] is not None else None,
            "min_12m_usd": float(l["min_12m"]) if l["min_12m"] is not None else None,
            "max_12m_usd": float(l["max_12m"]) if l["max_12m"] is not None else None,
            "note_guinee": l["note_guinee"],
            "points": l["series_points"],
        }
        for l in tableau["lignes"]
    ]
    return _json_public({
        "niveau_prix": "international",
        "source": tableau["source"].attribution if tableau["source"] else "World Bank Commodity Price Data (The Pink Sheet) — CC BY 4.0",
        "licence": "CC BY 4.0",
        "derniere_date": tableau["derniere_date"].isoformat() if tableau["derniere_date"] else None,
        "taux_usd_gnf": float(tableau["taux_usd_gnf"]) if tableau["taux_usd_gnf"] is not None else None,
        "date_taux_usd_gnf": tableau["date_taux"].isoformat() if tableau["date_taux"] else None,
        "avertissement_methodologique": tableau["avertissement_bauxite"],
        "count": len(series),
        "results": series,
    })
