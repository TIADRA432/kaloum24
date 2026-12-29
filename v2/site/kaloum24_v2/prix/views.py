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
    CODES_ETAT_PRODUIT,
    CODES_TYPE_PRIX,
    ETATS_PRODUIT_CITOYEN,
    TYPES_PRIX_CITOYEN,
    Lieu,
    Produit,
    ReleveCitoyen,
)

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


def accueil(request):
    lignes = []
    lignes_citoyens = []
    for p in Produit.objects.all():
        r = services.resume(p)
        cit = services.resume_citoyen(p)
        if r:
            lignes.append({"produit": p, **r, "citoyen": cit})
        elif cit and cit.get("nb_releves"):
            lignes_citoyens.append({"produit": p, **cit})
    return render(request, "pages/prix.html", {
        "lignes": lignes,
        "lignes_citoyens": lignes_citoyens,
        "mois": lignes[0]["date"] if lignes else None,
    })


def produit(request, pk):
    try:
        p = Produit.objects.get(pk=pk)
    except Produit.DoesNotExist:
        raise Http404
    r = services.resume(p)
    cit = services.resume_citoyen(p)
    if not r and not cit:
        raise Http404
    return render(request, "pages/prix_produit.html", {
        "produit": p,
        "r": r,
        "courbe": services.courbe_svg(r["serie"]) if r else "",
        "marches": services.par_marche(p) if r else [],
        "citoyen": cit,
        "marches_citoyens": services.par_marche_citoyen(p) if (cit and cit.get("nb_releves")) else [],
    })


@never_cache
@require_http_methods(["GET", "POST"])
def signaler(request):
    """Formulaire rapide « Signaler un prix » (P2) : contrôle qualité automatique + code de suivi K24-."""
    produits = list(Produit.objects.order_by("ordre", "nom"))
    lieux = list(Lieu.objects.order_by("nom"))
    aujourd_hui = timezone.localdate()

    valeurs = {
        "produit_id": (request.GET.get("produit") or "").strip(),
        "lieu_id": "",
        "lieu_libre": "",
        "prix": "",
        "type_prix": "paye",
        "etat_produit": "standard",
        "date_releve": aujourd_hui.isoformat(),
    }
    erreur = ""

    if request.method == "POST":
        if request.POST.get("site_web"):  # piège à robots
            return redirect("prix")

        valeurs = {
            "produit_id": (request.POST.get("produit_id") or "").strip(),
            "lieu_id": (request.POST.get("lieu_id") or "").strip(),
            "lieu_libre": " ".join((request.POST.get("lieu_libre") or "").split())[:120],
            "prix": (request.POST.get("prix") or "").strip(),
            "type_prix": (request.POST.get("type_prix") or "paye").strip(),
            "etat_produit": (request.POST.get("etat_produit") or "standard").strip(),
            "date_releve": (request.POST.get("date_releve") or aujourd_hui.isoformat()).strip(),
        }
        if valeurs["type_prix"] not in CODES_TYPE_PRIX:
            valeurs["type_prix"] = "paye"
        if valeurs["etat_produit"] not in CODES_ETAT_PRODUIT:
            valeurs["etat_produit"] = "standard"

        h = _ip_hash(request)
        cle_quota = f"k24-prix-u:{request.user.pk}" if request.user.is_authenticated else f"k24-prix-ip:{h}"
        prod = Produit.objects.filter(pk=valeurs["produit_id"]).first() if valeurs["produit_id"].isdigit() else None
        lieu_obj = Lieu.objects.filter(pk=valeurs["lieu_id"]).first() if valeurs["lieu_id"].isdigit() else None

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
            erreur = "Indique un prix en GNF (ex. 12000 ou 325000)."
        elif date_val is None:
            erreur = "Date invalide."

        if not erreur:
            try:
                releve = services.enregistrer_releve_citoyen(
                    produit=prod,
                    prix=prix_dec,
                    lieu=lieu_obj,
                    lieu_libre="" if lieu_obj else valeurs["lieu_libre"],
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
                        f"Produit : {prod.nom} ({prod.unite})",
                        f"Lieu : {releve.nom_lieu}",
                        f"Prix : {int(releve.prix)} GNF ({releve.get_type_prix_display()})",
                        f"Statut : {releve.get_statut_display()}",
                        f"Code de suivi : {releve.code_suivi}",
                        f"Modération /edition/prix/ : {request.build_absolute_uri(reverse('edition:prix_moderation'))}",
                    ]),
                )
                params = urlencode({"envoye": "1", "code": releve.code_suivi, "statut": releve.statut})
                return redirect(f"{reverse('prix_signaler')}?{params}")

    code_recu = (request.GET.get("code") or "").strip()[:20]
    statut_recu = (request.GET.get("statut") or "").strip()[:20]
    releve_recu = ReleveCitoyen.objects.select_related("produit").filter(code_suivi=code_recu).first() if code_recu else None

    return render(request, "pages/prix_signaler.html", {
        "produits": produits,
        "lieux": lieux,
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
    lignes = services.donnees_ouvertes(produit_id=pid)
    payload = {
        "attribution": services.ATTRIBUTION_OUVERTE,
        "genere_le": timezone.now().isoformat(),
        "licence": "CC BY-IGO (PAM/HDX) ; CC BY 4.0 (agrégats citoyens Kaloum24)",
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
    lignes = services.donnees_ouvertes(produit_id=pid)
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
