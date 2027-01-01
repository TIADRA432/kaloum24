import csv
from datetime import date as date_cls
from decimal import Decimal, InvalidOperation
import hashlib
import io
from urllib.parse import urlencode

from django.core.cache import cache
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from kaloum24_v2.utils.avis import avertir_equipe
from kaloum24_v2.utils.suivi import nouveau_code_suivi

from . import change, services
from .models import (
    AlerteMarche,
    CATEGORIES_PRODUIT,
    CODES_ETAT_PRODUIT,
    CODES_NIVEAU_PRIX,
    CODES_TYPE_PRIX,
    ETATS_PRODUIT_CITOYEN,
    IndicePEOA,
    NIVEAUX_PRIX,
    STATUTS_DISPONIBILITE,
    TYPES_ALERTE_MARCHE,
    TYPES_PANIER_PEOA,
    TYPES_PRIX_CITOYEN,
    Lieu,
    Observation,
    Pays,
    Produit,
    ReleveCitoyen,
    SourceDonnee,
)
from .normalisation import convertir_historique

DEVISES_COMPARAISON = ("USD", "EUR", "XOF", "GNF", "SLE")
COULEURS_COURBES = ("#1E2B63", "#B8862D", "#1F7A54", "#B9382C", "#6B4C9A")

RELEVES_PAR_JOUR = 10
RELEVES_PAR_JOUR_GLOBAL = 500


def _ip_hash(request):
    ip = (
        request.META.get("HTTP_X_FORWARDED_FOR")
        or request.META.get("REMOTE_ADDR")
        or ""
    ).split(",")[0].strip()
    return hashlib.sha256(ip.encode("utf-8")).hexdigest()[:24]


def _compter_jour(cle):
    cache.add(cle, 0, 86400)
    try:
        return cache.incr(cle)
    except ValueError:
        return 1


def rediriger_horus(request):
    """Alias /horus/ -> /prix/ pour préserver le SEO et les liens existants."""
    return redirect("prix")


def _niveau_param(request, defaut="detail"):
    n = (request.GET.get("niveau") or defaut).strip().lower()
    return n if n in CODES_NIVEAU_PRIX else defaut


def _devise_param(request, defaut="USD", autoriser_locale=False):
    d = (request.GET.get("devise") or defaut).strip().upper()
    if autoriser_locale and d == "LOCALE":
        return "LOCALE"
    return d if d in DEVISES_COMPARAISON else defaut


def accueil(request):
    pays_code = (request.GET.get("pays") or "GIN").strip().upper()
    niveau = _niveau_param(request, defaut="detail")
    devise = _devise_param(request, defaut="LOCALE", autoriser_locale=True)
    categorie = (request.GET.get("categorie") or "").strip().lower()
    categories_codes = {c for c, _ in CATEGORIES_PRODUIT}
    if categorie not in categories_codes:
        categorie = ""

    pays_actifs = list(Pays.objects.filter(actif=True).exclude(iso3="WLD").order_by("vague", "nom"))
    codes_actifs = {p.iso3 for p in pays_actifs}
    if niveau != "international" and pays_code not in codes_actifs:
        pays_code = "GIN"

    tb = services.tableau_bord_horus(
        pays_iso3=pays_code,
        devise_cible=devise,
        niveau_prix=niveau,
        categorie=categorie or None,
    )
    peoa_apercu = []
    for p_act in pays_actifs:
        idx = (
            IndicePEOA.objects.filter(type_panier="standard", pays=p_act, cout_local__isnull=False)
            .order_by("-mois")
            .first()
        )
        if idx:
            peoa_apercu.append(idx)
    alertes_recentes = list(
        AlerteMarche.objects.filter(statut__in=("publiee", "validee"))
        .select_related("pays", "produit")[:4]
    )
    return render(request, "pages/prix.html", {
        **tb,
        "onglet_horus": "dashboard",
        "pays_actifs": pays_actifs,
        "categories": CATEGORIES_PRODUIT,
        "categorie_active": categorie,
        "niveaux": NIVEAUX_PRIX,
        "devises_dispo": DEVISES_COMPARAISON,
        "devise_sel": devise,
        "peoa_apercu": peoa_apercu,
        "alertes_recentes": alertes_recentes,
    })


def produit(request, pk):
    try:
        p = Produit.objects.get(pk=pk)
    except Produit.DoesNotExist:
        raise Http404

    pays_actifs = list(Pays.objects.filter(actif=True).exclude(iso3="WLD").order_by("vague", "nom"))
    codes_actifs = [x.iso3 for x in pays_actifs]
    pays_demande = (request.GET.get("pays") or "").strip().upper()
    niveau_demande = _niveau_param(request, defaut=p.niveau_defaut or "detail")
    devise = _devise_param(request, defaut="USD")

    if niveau_demande == "international" or p.niveau_defaut == "international":
        pays_code = "WLD"
        niveau = "international"
    else:
        niveau = niveau_demande
        if pays_demande in codes_actifs:
            pays_code = pays_demande
        else:
            pays_code = next(
                (c for c in ["GIN", *codes_actifs] if services.resume(p, pays_iso3=c, niveau_prix=niveau)),
                "GIN",
            )

    r = services.resume(p, pays_iso3=pays_code, niveau_prix=niveau)
    cit = services.resume_citoyen(p, pays_iso3=pays_code) if (pays_code != "WLD" and niveau == "detail") else None

    # Si aucun relevé sur le couple pays/niveau demandé, tenter l'autre niveau national
    if not r and niveau != "international":
        autre = "gros" if niveau == "detail" else "detail"
        r_autre = services.resume(p, pays_iso3=pays_code, niveau_prix=autre)
        if r_autre:
            niveau = autre
            r = r_autre

    if not r and not cit:
        raise Http404

    pays_obj = Pays.objects.filter(iso3=pays_code).first()
    obs_last = None
    devise_obs = pays_obj.devise_defaut if pays_obj else ("USD" if pays_code == "WLD" else "GNF")
    if r:
        obs_last = (
            services._filtre_pays_obs(
                Observation.objects.filter(produit=p, niveau_prix=niveau, date=r["date"]),
                pays_code,
            )
            .select_related("source_donnee")
            .first()
        )
        if obs_last:
            devise_obs = obs_last.devise

    niveaux_dispo = [
        niv for niv in ("detail", "gros", "international")
        if services.mois_recent(p, pays_iso3="WLD" if niv == "international" else pays_code, niveau_prix=niv)
    ]
    pays_dispo = [
        x for x in pays_actifs
        if services.mois_recent(p, pays_iso3=x.iso3, niveau_prix="detail")
        or services.mois_recent(p, pays_iso3=x.iso3, niveau_prix="gros")
    ]
    comparaison = None
    if niveau != "international":
        comparaison = services.comparer_pays(p, devise_cible=devise, niveau_prix=niveau)

    disponibilite = None
    if niveau != "international":
        disponibilite = services.resume_disponibilite(p, pays_iso3=pays_code)

    return render(request, "pages/prix_produit.html", {
        "onglet_horus": "dashboard",
        "produit": p,
        "pays": pays_obj,
        "pays_iso3": pays_code,
        "niveau_prix": niveau,
        "niveaux_dispo": niveaux_dispo,
        "pays_dispo": pays_dispo,
        "devise_obs": devise_obs,
        "devise_sel": devise,
        "devises_dispo": DEVISES_COMPARAISON,
        "obs_last": obs_last,
        "fraicheur": services._classe_fraicheur(r["date"]) if r else "",
        "r": r,
        "courbe": services.courbe_svg(r["serie"]) if r else "",
        "marches": services.par_marche(p, pays_iso3=pays_code, niveau_prix=niveau) if r else [],
        "comparaison": comparaison,
        "disponibilite": disponibilite,
        "citoyen": cit,
        "marches_citoyens": services.par_marche_citoyen(p, pays_iso3=pays_code) if (cit and cit.get("nb_releves")) else [],
    })


def comparateur(request):
    """Comparateur régional multi-pays, multi-devises (conversions historiques) et multi-courbes SVG."""
    pays_actifs = list(Pays.objects.filter(actif=True).exclude(iso3="WLD").order_by("vague", "nom"))
    codes_actifs = [p.iso3 for p in pays_actifs]
    produits_comp = list(
        Produit.objects.exclude(niveau_defaut="international").order_by("ordre", "nom")
    )
    prod_id = _produit_id_filtre(request)
    prod = next((x for x in produits_comp if x.pk == prod_id), None)
    if not prod:
        prod = next(
            (x for x in produits_comp if Observation.objects.filter(produit=x).exclude(niveau_prix="international").exists()),
            produits_comp[0] if produits_comp else None,
        )

    niveau = _niveau_param(request, defaut="detail")
    if niveau == "international":
        niveau = "detail"
    devise = _devise_param(request, defaut="USD")
    pays_sel = [c.upper() for c in request.GET.getlist("pays") if c.upper() in codes_actifs]
    if not pays_sel:
        pays_sel = codes_actifs

    comparaison = None
    courbe_multi = ""
    legende_courbes = []
    min_converti = None
    if prod:
        comparaison = services.comparer_pays(prod, pays_iso3_list=pays_sel, devise_cible=devise, niveau_prix=niveau)
        convertis = [l["prix_converti"] for l in comparaison["lignes"] if l["prix_converti"] is not None]
        if convertis:
            min_converti = min(convertis)
        for l in comparaison["lignes"]:
            if min_converti and l["prix_converti"] is not None and min_converti > 0:
                l["ecart_pct"] = round((l["prix_converti"] - min_converti) / min_converti * 100, 1)
            else:
                l["ecart_pct"] = None

        series = []
        for idx, code in enumerate(pays_sel):
            pays_obj = next((x for x in pays_actifs if x.iso3 == code), None)
            if not pays_obj:
                continue
            brut_serie = services.serie_nationale(prod, nb_mois=18, pays_iso3=code, niveau_prix=niveau)
            pts = []
            for d_mois, val, _ in brut_serie:
                if pays_obj.devise_defaut == devise:
                    pts.append((d_mois, float(val)))
                else:
                    conv = convertir_historique(val, pays_obj.devise_defaut, devise, d_mois)
                    if conv:
                        pts.append((d_mois, float(conv[0])))
            if pts:
                couleur = COULEURS_COURBES[idx % len(COULEURS_COURBES)]
                series.append({"code": code, "nom": pays_obj.nom, "couleur": couleur, "points": pts})
                legende_courbes.append({"code": code, "nom": pays_obj.nom, "couleur": couleur})
        courbe_multi = services.courbe_multi_svg(series)

    return render(request, "pages/prix_comparateur.html", {
        "onglet_horus": "comparateur",
        "produits": produits_comp,
        "produit_sel": prod,
        "pays_actifs": pays_actifs,
        "pays_sel": pays_sel,
        "niveau_prix": niveau,
        "devise_sel": devise,
        "devises_dispo": DEVISES_COMPARAISON,
        "comparaison": comparaison,
        "courbe_multi": courbe_multi,
        "legende_courbes": legende_courbes,
        "min_converti": min_converti,
    })


def carte_regionale(request):
    """Carte interactive SVG Afrique de l'Ouest : 5 pays pilotes actifs + 11 extensions planifiées."""
    produits_comp = list(
        Produit.objects.exclude(niveau_defaut="international").order_by("ordre", "nom")
    )
    prod_id = _produit_id_filtre(request)
    prod = next((x for x in produits_comp if x.pk == prod_id), None)
    if not prod:
        prod = next(
            (x for x in produits_comp if Observation.objects.filter(produit=x).exclude(niveau_prix="international").exists()),
            produits_comp[0] if produits_comp else None,
        )
    devise = _devise_param(request, defaut="USD")
    comparaison = services.comparer_pays(prod, devise_cible=devise, niveau_prix="detail") if prod else None
    valeurs = {}
    if comparaison:
        for l in comparaison["lignes"]:
            valeurs[l["pays"]] = l["prix_converti"]
    carte_svg = services.carte_afrique_ouest_svg(
        valeurs,
        devise=devise,
        unite=prod.unite if prod else "",
        url_base=reverse("prix"),
    )
    pays_extension = list(Pays.objects.filter(actif=False).order_by("vague", "nom"))
    return render(request, "pages/prix_carte.html", {
        "onglet_horus": "carte",
        "produits": produits_comp,
        "produit_sel": prod,
        "devise_sel": devise,
        "devises_dispo": DEVISES_COMPARAISON,
        "comparaison": comparaison,
        "carte_svg": carte_svg,
        "pays_extension": pays_extension,
    })


def peoa_observatoire(request):
    """Observatoire du Panier Essentiel Ouest-Africain (PEOA-S standardisé & PEOA-N national)."""
    type_panier = (request.GET.get("type") or "standard").strip().lower()
    if type_panier not in ("standard", "national"):
        type_panier = "standard"
    devise_sel = (request.GET.get("devise") or "USD").strip().upper()
    if devise_sel not in ("USD", "XOF", "LOCALE"):
        devise_sel = "USD"
    pays_actifs = list(Pays.objects.filter(actif=True).exclude(iso3="WLD").order_by("vague", "nom"))
    pays_focus_code = (request.GET.get("pays") or "GIN").strip().upper()
    if pays_focus_code not in {p.iso3 for p in pays_actifs}:
        pays_focus_code = pays_actifs[0].iso3 if pays_actifs else "GIN"

    classables = []
    insuffisants = []
    series_indice = []
    legende = []
    detail_focus = None

    for i, p_act in enumerate(pays_actifs):
        dernier = IndicePEOA.objects.filter(type_panier=type_panier, pays=p_act).order_by("-mois").first()
        if not dernier:
            continue
        if dernier.cout_local is not None:
            classables.append(dernier)
        else:
            insuffisants.append(dernier)
        if p_act.iso3 == pays_focus_code:
            detail_focus = dernier

        hist = list(
            IndicePEOA.objects.filter(type_panier=type_panier, pays=p_act, indice_base_100__isnull=False)
            .order_by("mois")
        )[-18:]
        if hist:
            couleur = COULEURS_COURBES[i % len(COULEURS_COURBES)]
            series_indice.append({
                "code": p_act.iso3,
                "nom": p_act.nom,
                "couleur": couleur,
                "points": [(x.mois, float(x.indice_base_100)) for x in hist],
            })
            legende.append({"code": p_act.iso3, "nom": p_act.nom, "couleur": couleur})

    if devise_sel == "XOF":
        classables.sort(key=lambda x: (x.cout_xof is None, x.cout_xof or 0))
    else:
        classables.sort(key=lambda x: (x.cout_usd is None, x.cout_usd or 0))

    courbe_peoa = services.courbe_multi_svg(series_indice)
    return render(request, "pages/prix_peoa.html", {
        "onglet_horus": "peoa",
        "types_panier": TYPES_PANIER_PEOA,
        "type_panier": type_panier,
        "devise_sel": devise_sel,
        "pays_actifs": pays_actifs,
        "pays_focus_code": pays_focus_code,
        "classables": classables,
        "insuffisants": insuffisants,
        "detail_focus": detail_focus,
        "courbe_peoa": courbe_peoa,
        "legende": legende,
    })


def analyses_alertes(request):
    """Alertes économiques publiées/validées (séparation faits mesurés / facteurs / hypothèses)."""
    type_filtre = (request.GET.get("type") or "").strip().lower()
    pays_filtre = (request.GET.get("pays") or "").strip().upper()
    qs = AlerteMarche.objects.filter(statut__in=("publiee", "validee")).select_related("pays", "produit")
    if type_filtre in {c for c, _ in TYPES_ALERTE_MARCHE}:
        qs = qs.filter(type_alerte=type_filtre)
    else:
        type_filtre = ""
    if pays_filtre:
        qs = qs.filter(pays__iso3=pays_filtre)
    pays_actifs = list(Pays.objects.filter(actif=True).exclude(iso3="WLD").order_by("vague", "nom"))
    return render(request, "pages/prix_analyses.html", {
        "onglet_horus": "analyses",
        "alertes": list(qs[:50]),
        "types_alerte": TYPES_ALERTE_MARCHE,
        "type_filtre": type_filtre,
        "pays_actifs": pays_actifs,
        "pays_filtre": pays_filtre,
    })


def methodologie(request):
    """Transparence méthodologique HORUS : sources, licences, 3 niveaux, unités et limites."""
    sources = list(SourceDonnee.objects.all().order_by("nature", "nom"))
    pays_actifs = list(Pays.objects.filter(actif=True).order_by("vague", "nom"))
    pays_extension = list(Pays.objects.filter(actif=False).order_by("vague", "nom"))
    return render(request, "pages/prix_methodologie.html", {
        "onglet_horus": "methodologie",
        "sources": sources,
        "pays_actifs": pays_actifs,
        "pays_extension": pays_extension,
    })


UNITES_SAISIE_CITOYEN = [
    ("", "Unité par défaut du produit"),
    ("kg", "Kilogramme (kg)"),
    ("sac_25kg", "Sac de 25 kg"),
    ("sac_50kg", "Sac de 50 kg"),
    ("litre", "Litre (L)"),
    ("bidon_20l", "Bidon de 20 L"),
]


@never_cache
@require_http_methods(["GET", "POST"])
def signaler(request):
    """Formulaire rapide « Signaler un prix » (HORUS H3) : multi-pays, disponibilité, photo WebP, code K24-."""
    produits = list(Produit.objects.exclude(niveau_defaut="international").order_by("ordre", "nom"))
    pays_actifs = list(Pays.objects.filter(actif=True).exclude(iso3="WLD").order_by("vague", "nom"))
    lieux = list(Lieu.objects.select_related("pays").exclude(pays__iso3="WLD").order_by("nom"))
    codes_dispo = {c for c, _ in STATUTS_DISPONIBILITE}
    aujourd_hui = timezone.localdate()

    valeurs = {
        "pays_iso3": (request.GET.get("pays") or "GIN").strip().upper(),
        "produit_id": (request.GET.get("produit") or "").strip(),
        "lieu_id": "",
        "lieu_libre": "",
        "prix": "",
        "unite_saisie": "",
        "statut_disponibilite": "disponible",
        "type_prix": "paye",
        "etat_produit": "standard",
        "date_releve": aujourd_hui.isoformat(),
    }
    erreur = ""

    if request.method == "POST":
        if request.POST.get("site_web"):  # piège à robots
            return redirect("prix")

        valeurs = {
            "pays_iso3": (request.POST.get("pays_iso3") or "GIN").strip().upper(),
            "produit_id": (request.POST.get("produit_id") or "").strip(),
            "lieu_id": (request.POST.get("lieu_id") or "").strip(),
            "lieu_libre": " ".join((request.POST.get("lieu_libre") or "").split())[:120],
            "prix": (request.POST.get("prix") or "").strip(),
            "unite_saisie": (request.POST.get("unite_saisie") or "").strip(),
            "statut_disponibilite": (request.POST.get("statut_disponibilite") or "disponible").strip(),
            "type_prix": (request.POST.get("type_prix") or "paye").strip(),
            "etat_produit": (request.POST.get("etat_produit") or "standard").strip(),
            "date_releve": (request.POST.get("date_releve") or aujourd_hui.isoformat()).strip(),
        }
        if valeurs["type_prix"] not in CODES_TYPE_PRIX:
            valeurs["type_prix"] = "paye"
        if valeurs["etat_produit"] not in CODES_ETAT_PRODUIT:
            valeurs["etat_produit"] = "standard"
        if valeurs["statut_disponibilite"] not in codes_dispo:
            valeurs["statut_disponibilite"] = "disponible"

        h = _ip_hash(request)
        cle_quota = f"k24-prix-u:{request.user.pk}" if request.user.is_authenticated else f"k24-prix-ip:{h}"
        prod = Produit.objects.filter(pk=valeurs["produit_id"]).first() if valeurs["produit_id"].isdigit() else None
        lieu_obj = Lieu.objects.filter(pk=valeurs["lieu_id"]).first() if valeurs["lieu_id"].isdigit() else None
        pays_obj = Pays.objects.filter(iso3=valeurs["pays_iso3"], actif=True).exclude(iso3="WLD").first()
        if pays_obj is None:
            pays_obj = (lieu_obj.pays if (lieu_obj and lieu_obj.pays_id) else Pays.objects.filter(iso3="GIN").first())
        photo_fichier = request.FILES.get("photo")

        prix_dec = None
        brut_prix = valeurs["prix"].replace(" ", "").replace("\u00a0", "").replace(",", ".")
        try:
            prix_dec = Decimal(brut_prix)
        except InvalidOperation:
            prix_dec = None

        date_val = None
        try:
            date_val = date_cls.fromisoformat(valeurs["date_releve"])
        except ValueError:
            date_val = None

        if (
            cache.get(cle_quota, 0) >= RELEVES_PAR_JOUR
            or cache.get("k24-prix-global", 0) >= RELEVES_PAR_JOUR_GLOBAL
        ):
            erreur = "Tu as atteint la limite de relevés pour aujourd'hui. Réessaie demain."
        elif prod is None:
            erreur = "Choisis un produit dans la liste."
        elif lieu_obj is None and len(valeurs["lieu_libre"]) < 2:
            erreur = "Choisis un marché ou indique ta commune / ton marché (sans nommer de commerçant)."
        elif prix_dec is None or prix_dec <= 0:
            erreur = "Indique un prix valide (ex. 12000 ou 650)."
        elif date_val is None:
            erreur = "Date invalide."

        if not erreur:
            try:
                releve = services.enregistrer_releve_citoyen(
                    produit=prod,
                    prix=prix_dec,
                    lieu=lieu_obj,
                    lieu_libre="" if lieu_obj else valeurs["lieu_libre"],
                    pays=pays_obj,
                    unite_saisie=valeurs["unite_saisie"],
                    statut_disponibilite=valeurs["statut_disponibilite"],
                    photo_fichier=photo_fichier,
                    date_releve=date_val,
                    type_prix=valeurs["type_prix"],
                    etat_produit=valeurs["etat_produit"],
                    auteur=request.user if request.user.is_authenticated else None,
                    ip_hash=h,
                    code_suivi=nouveau_code_suivi(),
                )
            except ValueError as exc:
                erreur = str(exc)
            else:
                _compter_jour(cle_quota)
                _compter_jour("k24-prix-global")
                avertir_equipe(
                    f"Relevé prix citoyen ({releve.get_statut_display()}) : {prod.nom}",
                    "\n".join([
                        f"Pays : {pays_obj.nom if pays_obj else 'Guinée'}",
                        f"Produit : {prod.nom} ({prod.unite})",
                        f"Lieu : {releve.nom_lieu}",
                        f"Prix : {int(releve.prix)} {releve.devise} ({releve.get_type_prix_display()})",
                        f"Disponibilité : {releve.get_statut_disponibilite_display()}",
                        f"Confiance : {releve.score_confiance}/100",
                        f"Statut : {releve.get_statut_display()}",
                        f"Code de suivi : {releve.code_suivi}",
                        f"Modération /edition/horus/ : {request.build_absolute_uri(reverse('edition:prix_moderation'))}",
                    ]),
                )
                params = urlencode({"envoye": "1", "code": releve.code_suivi, "statut": releve.statut})
                return redirect(f"{reverse('prix_signaler')}?{params}")

    code_recu = (request.GET.get("code") or "").strip()[:20]
    statut_recu = (request.GET.get("statut") or "").strip()[:20]
    releve_recu = ReleveCitoyen.objects.select_related("produit", "pays").filter(code_suivi=code_recu).first() if code_recu else None

    return render(request, "pages/prix_signaler.html", {
        "onglet_horus": "signaler",
        "pays_actifs": pays_actifs,
        "produits": produits,
        "lieux": lieux,
        "unites_saisie": UNITES_SAISIE_CITOYEN,
        "statuts_disponibilite": [s for s in STATUTS_DISPONIBILITE if s[0] != "non_verifie"],
        "types_prix": TYPES_PRIX_CITOYEN,
        "etats_produit": ETATS_PRODUIT_CITOYEN,
        "valeurs": valeurs,
        "erreur": erreur,
        "envoye": request.GET.get("envoye") == "1",
        "code_recu": code_recu,
        "statut_recu": statut_recu,
        "releve_recu": releve_recu,
    }, status=400 if erreur else 200)


def _cellule_csv_sure(val):
    s = "" if val is None else str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def _produit_id_filtre(request):
    brut = (request.GET.get("produit") or "").strip()
    return int(brut) if brut.isdigit() else None


@require_GET
def export_json(request):
    """Export ouvert JSON des prix agrégés (PAM + relevés citoyens confirmés, avec attribution)."""
    pid = _produit_id_filtre(request)
    pays_code = (request.GET.get("pays") or "").strip().upper() or None
    niveau = _niveau_param(request, defaut="detail")
    lignes = services.donnees_ouvertes(produit_id=pid, pays_iso3=pays_code, niveau_prix=niveau)
    payload = {
        "attribution": services.ATTRIBUTION_OUVERTE,
        "genere_le": timezone.now().isoformat(),
        "licence": "CC BY-IGO (PAM/HDX) ; CC BY 4.0 (agrégats citoyens Kaloum24)",
        "pays": pays_code or "GIN",
        "niveau_prix": niveau,
        "nb_lignes": len(lignes),
        "donnees": lignes,
    }
    resp = JsonResponse(payload, json_dumps_params={"ensure_ascii": False})
    resp["Content-Disposition"] = 'inline; filename="kaloum24-prix.json"'
    return resp


@require_GET
def export_csv(request):
    """Export ouvert CSV (UTF-8 BOM) des prix agrégés, protégé contre l'injection de formules."""
    pid = _produit_id_filtre(request)
    pays_code = (request.GET.get("pays") or "").strip().upper() or None
    niveau = _niveau_param(request, defaut="detail")
    lignes = services.donnees_ouvertes(produit_id=pid, pays_iso3=pays_code, niveau_prix=niveau)
    colonnes = [
        "produit_id",
        "produit",
        "unite",
        "type_source",
        "periode",
        "prix_median_gnf",
        "prix_min_gnf",
        "prix_max_gnf",
        "nb_releves",
        "confiance",
        "source",
        "pays",
        "devise",
        "niveau_prix",
        "prix_median",
    ]
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf)
    writer.writerow(colonnes)
    for row in lignes:
        writer.writerow([_cellule_csv_sure(row.get(c)) for c in colonnes])
    resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="kaloum24-prix.csv"'
    return resp


def mines(request):
    """Observatoire M2 — Cours mondiaux des matières premières minières (Niveau 1)."""
    from .mines import construire_tableau_mines

    tableau = construire_tableau_mines(nb_mois=24)
    return render(
        request,
        "prix/mines.html",
        {
            "onglet_horus": "mines",
            **tableau,
        },
    )


def convertisseur(request):
    """Convertisseur GNF / devises au cours de référence de la BCRG (date et source affichées)."""
    change.rafraichir_si_perime()
    jour, cours, source = change.derniers_cours()
    noms = {"GNF": "Franc guinéen (GNF)", **{c: change.DEVISES[c] for c in cours}}
    de, vers = request.GET.get("de", "EUR"), request.GET.get("vers", "GNF")
    brut = request.GET.get("montant", "1").replace(" ", "").replace("\u00a0", "").replace(",", ".")
    resultat, erreur = None, ""
    try:
        montant = Decimal(brut)
        if montant < 0 or montant > Decimal("1e12"):
            raise InvalidOperation
        resultat = change.convertir(montant, de, vers, cours)
        if resultat is None and cours:
            erreur = "Devise inconnue."
    except InvalidOperation:
        montant, erreur = None, "Entrez un montant valide, par exemple 100 ou 2500,50."
    return render(request, "pages/convertisseur.html", {
        "jour": jour, "source": source, "devises": list(noms.items()), "de": de, "vers": vers,
        "montant": request.GET.get("montant", "1"), "resultat": resultat, "erreur": erreur,
        "pret": bool(cours), "montant_num": montant if not erreur else None,
        "taux_de": cours.get(de, Decimal(1)) if de != "GNF" else Decimal(1)})
