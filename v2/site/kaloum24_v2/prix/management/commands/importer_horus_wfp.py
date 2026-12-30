"""Collecteur HORUS — WFP / PAM Food Prices (HDX CSV & HAPI v2) pour les 5 pays pilotes.

Pays pilotes : GIN (Guinée), SEN (Sénégal), MLI (Mali), CIV (Côte d'Ivoire), SLE (Sierra Leone).
Licence : CC BY-IGO (attribution PAM/WFP obligatoire).
Garanties :
- Séparation stricte Retail (`detail`) vs Wholesale (`gros`).
- Redénomination Sierra Leone `SLL → SLE` (`/ 1000`) avec conservation de `devise_brute` et `prix_brut`.
- Normalisation des unités exactes uniquement (jamais d'unité locale non étalonnée convertie).
- Idempotent.
"""
import csv
from datetime import date, datetime
from decimal import Decimal
import io
import json
import os
import urllib.parse
import urllib.request

from django.core.management.base import BaseCommand

from kaloum24_v2.prix.models import Lieu, Observation, Pays, Produit, SourceDonnee
from kaloum24_v2.prix.normalisation import normaliser_devise_historique, normaliser_unite

AGENT = {"User-Agent": "Kaloum24-HORUS/1.0 (+https://kaloum24.onrender.com)"}
HAPI_BASE = "https://hapi.humdata.org/api/v2/food-security-nutrition-poverty/food-prices-market-monitor"

PAQUETS_CKAN = {
    # 5 pays pilotes (Vague 1)
    "GIN": ("wfp-food-prices-for-guinea", "guinea - food prices"),
    "SEN": ("wfp-food-prices-for-senegal", "senegal - food prices"),
    "MLI": ("wfp-food-prices-for-mali", "mali - food prices"),
    "CIV": ("wfp-food-prices-for-cote-d-ivoire", "cote d'ivoire - food prices"),
    "SLE": ("wfp-food-prices-for-sierra-leone", "sierra leone - food prices"),
    # 11 pays d'extension Afrique de l'Ouest (Vagues 2–3)
    "BFA": ("wfp-food-prices-for-burkina-faso", "burkina faso - food prices"),
    "GMB": ("wfp-food-prices-for-gambia", "gambia - food prices"),
    "GNB": ("wfp-food-prices-for-guinea-bissau", "guinea-bissau - food prices"),
    "NER": ("wfp-food-prices-for-niger", "niger - food prices"),
    "LBR": ("wfp-food-prices-for-liberia", "liberia - food prices"),
    "GHA": ("wfp-food-prices-for-ghana", "ghana - food prices"),
    "BEN": ("wfp-food-prices-for-benin", "benin - food prices"),
    "TGO": ("wfp-food-prices-for-togo", "togo - food prices"),
    "NGA": ("wfp-food-prices-for-nigeria", "nigeria - food prices"),
    "MRT": ("wfp-food-prices-for-mauritania", "mauritania - food prices"),
    "CPV": ("wfp-food-prices-for-cabo-verde", "cabo verde - food prices"),
}

# Catalogue Vague 1 : code WFP -> (nom FR, unité canonique, catégorie, origine, ordre, a_la_une, est_peoa_standard)
PRODUITS_WFP = {
    "Rice (imported)": ("Riz importé", "kg", "alimentation", "importe", 1, True, True),
    "Rice (local)": ("Riz local", "kg", "alimentation", "local", 2, True, True),
    "Oil (vegetable)": ("Huile végétale", "litre", "alimentation", "indiff", 3, True, True),
    "Sugar": ("Sucre", "kg", "alimentation", "indiff", 4, True, True),
    "Oil (palm)": ("Huile de palme", "litre", "alimentation", "local", 5, False, False),
    "Onions (imported)": ("Oignons importés", "kg", "alimentation", "importe", 6, False, True),
    "Onions": ("Oignons", "kg", "alimentation", "indiff", 6, False, True),
    "Bread": ("Pain", "unite", "alimentation", "local", 7, False, False),
    "Maize": ("Maïs", "kg", "alimentation", "local", 8, False, False),
    "Millet": ("Mil", "kg", "alimentation", "local", 9, False, False),
    "Sorghum": ("Sorgho", "kg", "alimentation", "local", 10, False, False),
    "Cassava meal (gari)": ("Gari (farine de manioc)", "kg", "alimentation", "local", 11, False, False),
    "Fonio": ("Fonio", "kg", "alimentation", "local", 12, False, False),
    "Potatoes": ("Pommes de terre", "kg", "alimentation", "indiff", 13, False, False),
    "Tomatoes": ("Tomates", "kg", "alimentation", "local", 14, False, True),
    "Eggplants": ("Aubergines", "kg", "alimentation", "local", 15, False, False),
    "Beans (niebe, white)": ("Niébé (haricot blanc)", "kg", "alimentation", "local", 16, False, True),
    "Beans (niebe)": ("Niébé", "kg", "alimentation", "local", 16, False, True),
    "Groundnuts (shelled)": ("Arachides décortiquées", "kg", "alimentation", "local", 17, False, False),
    "Fish": ("Poisson frais", "kg", "alimentation", "local", 18, False, True),
    "Fish (dry)": ("Poisson séché", "kg", "alimentation", "local", 19, False, False),
    "Meat (beef)": ("Viande de bœuf", "kg", "alimentation", "local", 20, False, True),
    "Chili (red, dry raw)": ("Piment rouge sec", "kg", "alimentation", "local", 21, False, False),
    "Salt": ("Sel", "kg", "alimentation", "indiff", 22, True, True),
    "Fuel (petrol-gasoline)": ("Essence (station)", "litre", "energie", "importe", 30, False, True),
    "Fuel (diesel)": ("Gasoil (station)", "litre", "energie", "importe", 31, False, False),
    "Fuel (kerosene)": ("Pétrole lampant", "litre", "energie", "importe", 32, False, False),
    # Denrées complémentaires Vague 2
    "Charcoal": ("Charbon de bois", "kg", "energie", "local", 33, False, False),
    "Fuel (gas)": ("Gaz domestique", "kg", "energie", "importe", 34, False, False),
    "Meat (chicken)": ("Poulet", "kg", "alimentation", "indiff", 40, False, False),
    "Meat (mutton)": ("Viande de mouton", "kg", "alimentation", "local", 41, False, False),
    "Eggs": ("Œufs", "unite", "alimentation", "local", 42, False, False),
    "Milk (powder)": ("Lait en poudre", "kg", "alimentation", "importe", 43, False, False),
    "Plantains": ("Banane plantain", "kg", "alimentation", "local", 44, False, False),
    "Cassava": ("Manioc frais", "kg", "alimentation", "local", 45, False, False),
}

NIVEAUX_WFP = {
    "retail": "detail",
    "wholesale": "gros",
}

DEPUIS_MOIS = 36


def _to_coord(val):
    if val in (None, ""):
        return None
    try:
        return Decimal(str(val).strip()).quantize(Decimal("0.000001"))
    except Exception:
        return None


def _url_csv_ckan(iso3):
    pkg, prefixe = PAQUETS_CKAN[iso3]
    api_url = f"https://data.humdata.org/api/3/action/package_show?id={pkg}"
    with urllib.request.urlopen(urllib.request.Request(api_url, headers=AGENT), timeout=30) as r:  # noqa: S310
        res = json.load(r)["result"]["resources"]
    for item in res:
        nom = (item.get("name") or "").lower()
        if nom.startswith(prefixe) or (item.get("format") or "").upper() == "CSV":
            return item["url"]
    raise ValueError(f"Ressource CSV introuvable sur HDX pour {iso3} ({pkg}).")


def _telecharger_hapi_csv(iso3, app_identifier, limite_date):
    params = {
        "app_identifier": app_identifier,
        "location_code": iso3,
        "reference_period_start_min": limite_date.isoformat(),
        "output_format": "csv",
        "limit": 10000,
    }
    url = f"{HAPI_BASE}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as r:  # noqa: S310
        return r.read().decode("utf-8")


def _parse_date(brut):
    if not brut or brut.startswith("#"):
        return None
    brut = brut.strip()[:10]
    for fmt in ("%Y-%m-%d",):
        try:
            return datetime.strptime(brut, fmt).date().replace(day=1)
        except ValueError:
            pass
    return None


def importer_csv(contenu, pays_iso3, depuis_mois=DEPUIS_MOIS):
    """Importe un CSV WFP HDX ou HDX HAPI v2 pour `pays_iso3`. Retourne un dict de statistiques."""
    iso3 = pays_iso3.upper()
    pays = Pays.objects.get(iso3=iso3)
    src = SourceDonnee.objects.get(code="wfp_hdx")
    auj = date.today()
    annee_limite = auj.year - (depuis_mois // 12)
    mois_limite = auj.month - (depuis_mois % 12)
    if mois_limite <= 0:
        annee_limite -= 1
        mois_limite += 12
    limite = date(annee_limite, mois_limite, 1)

    produits = {}
    for code, (nom, unite, cat, orig, ordre, une, peoa) in PRODUITS_WFP.items():
        p, _ = Produit.objects.get_or_create(
            code=code,
            defaults={
                "nom": nom,
                "unite": unite,
                "categorie": cat,
                "origine": orig,
                "ordre": ordre,
                "a_la_une": une,
                "est_peoa_standard": peoa,
            },
        )
        produits[code] = p

    lieux_cache = {l.nom: l for l in Lieu.objects.filter(pays=pays)}
    existants = set(
        Observation.objects.filter(pays=pays, date__gte=limite).values_list(
            "produit_id", "lieu_id", "date", "niveau_prix"
        )
    )
    a_creer = {}
    stats = {"ajoutes": 0, "ignores_unite": 0, "ignores_hors_catalogue": 0, "redenomines_sle": 0}

    for ligne in csv.DictReader(io.StringIO(contenu)):
        date_brut = ligne.get("date") or ligne.get("reference_period_start") or ""
        d = _parse_date(date_brut)
        if not d or d < limite:
            continue

        comm = (ligne.get("commodity") or ligne.get("commodity_name") or "").strip()
        if comm not in produits:
            stats["ignores_hors_catalogue"] += 1
            continue

        type_brut = (ligne.get("pricetype") or ligne.get("price_type") or "").strip().lower()
        niveau = NIVEAUX_WFP.get(type_brut)
        if not niveau:
            continue

        unite_brute = (ligne.get("unit") or "").strip()
        prix_raw = (ligne.get("price") or "").strip()
        devise_brute = (ligne.get("currency") or ligne.get("currency_code") or "").strip().upper()
        if not prix_raw or not devise_brute:
            continue

        # Normalisation devise (SLL -> SLE avant juillet 2022)
        try:
            prix_dev, devise_norm, est_redenom = normaliser_devise_historique(prix_raw, devise_brute, d)
        except ValueError:
            continue

        prod = produits[comm]
        # Normalisation d'unité (refus strict des unités locales non étalonnées)
        try:
            prix_norm, facteur, est_vol = normaliser_unite(prix_dev, unite_brute, prod.unite)
        except ValueError:
            stats["ignores_unite"] += 1
            continue

        nom_marche = (ligne.get("market") or ligne.get("market_name") or "").strip()
        if not nom_marche:
            continue
        if nom_marche not in lieux_cache:
            lat = _to_coord(ligne.get("latitude") or ligne.get("lat"))
            lon = _to_coord(ligne.get("longitude") or ligne.get("lon"))
            region = (ligne.get("admin1") or ligne.get("admin1_name") or "").strip()[:80]
            lieu, _ = Lieu.objects.get_or_create(
                pays=pays,
                nom=nom_marche,
                defaults={"region": region, "latitude": lat, "longitude": lon},
            )
            lieux_cache[nom_marche] = lieu

        lieu_obj = lieux_cache[nom_marche]
        cle = (prod.pk, lieu_obj.pk, d, niveau)
        if cle in existants or cle in a_creer:
            continue

        if est_redenom:
            stats["redenomines_sle"] += 1

        a_creer[cle] = Observation(
            produit=prod,
            lieu=lieu_obj,
            pays=pays,
            source_donnee=src,
            source=src.attribution,
            niveau_prix=niveau,
            date=d,
            date_collecte=auj,
            prix=prix_norm,
            devise=devise_norm,
            devise_brute=devise_brute,
            prix_brut=Decimal(prix_raw.replace(",", ".")),
            unite_brute=unite_brute[:30],
            facteur_conversion=facteur,
            est_conversion_volume=est_vol,
            niveau_confiance=src.fiabilite_defaut,
        )

    if a_creer:
        Observation.objects.bulk_create(a_creer.values(), batch_size=1000, ignore_conflicts=True)
    stats["ajoutes"] = len(a_creer)
    return stats


class Command(BaseCommand):
    help = "HORUS H1 — Importe les prix PAM/WFP (Retail + Wholesale) pour GIN, SEN, MLI, CIV, SLE."

    def add_arguments(self, parser):
        parser.add_argument("--pays", default="GIN,SEN,MLI,CIV,SLE", help="Codes ISO-3 séparés par des virgules.")
        parser.add_argument("--fichier", help="Fichier CSV local (mode hors ligne pour un seul pays).")
        parser.add_argument("--hapi", action="store_true", help="Utilise HDX HAPI v2 (nécessite HDX_HAPI_APP_IDENTIFIER).")
        parser.add_argument("--mois", type=int, default=DEPUIS_MOIS, help="Profondeur historique en mois.")

    def handle(self, *args, **opts):
        codes = [c.strip().upper() for c in opts["pays"].split(",") if c.strip()]
        if opts["fichier"]:
            if len(codes) != 1:
                raise ValueError("Avec --fichier, précise exactement un seul code pays via --pays.")
            with open(opts["fichier"], encoding="utf-8") as fh:
                stats = importer_csv(fh.read(), codes[0], depuis_mois=opts["mois"])
            self.stdout.write(
                f"HORUS WFP [{codes[0]}] : {stats['ajoutes']} ajouté(s), "
                f"{stats['ignores_unite']} unité(s) non étalonnée(s) ignorée(s), "
                f"{stats['redenomines_sle']} redénominé(s) SLL→SLE."
            )
            return

        app_id = os.environ.get("HDX_HAPI_APP_IDENTIFIER", "").strip()
        auj = date.today()
        limite = date(auj.year - (opts["mois"] // 12), auj.month, 1)
        if opts["hapi"] and not app_id:
            raise ValueError("Variable HDX_HAPI_APP_IDENTIFIER manquante pour --hapi.")
        for iso3 in codes:
            if iso3 not in PAQUETS_CKAN:
                self.stderr.write(f"Pays non configuré sur WFP CKAN : {iso3}")
                continue
            try:
                if opts["hapi"]:
                    contenu = _telecharger_hapi_csv(iso3, app_id, limite)
                else:
                    url = _url_csv_ckan(iso3)
                    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as r:  # noqa: S310
                        contenu = r.read().decode("utf-8")
                stats = importer_csv(contenu, iso3, depuis_mois=opts["mois"])
                self.stdout.write(
                    f"HORUS WFP [{iso3}] : {stats['ajoutes']} ajouté(s), "
                    f"{stats['ignores_unite']} ignoré(s) unité, {stats['redenomines_sle']} SLL→SLE."
                )
            except (OSError, ValueError, KeyError) as exc:
                # Un pays en panne ne doit pas bloquer les suivants.
                self.stderr.write(f"HORUS WFP [{iso3}] : échec ({exc}).")
