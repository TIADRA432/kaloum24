"""Collecteur HORUS — Références mondiales Niveau 1 (FAO FFPI & World Bank Pink Sheet).

Toutes les observations créées sont strictement isolées :
- `pays = WLD` (Marchés internationaux)
- `niveau_prix = "international"`
- Jamais mélangées aux séries nationales de détail (`detail`) ou de gros (`gros`).
"""
import csv
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import io

from django.core.management.base import BaseCommand, CommandError

from kaloum24_v2.prix.mines import collecter_pink_sheet_en_ligne, importer_pink_sheet_xlsx
from kaloum24_v2.prix.models import Lieu, Observation, Pays, Produit, SourceDonnee

PRODUITS_FFPI = {
    "Food Price Index": ("ffpi_global", "Indice alimentaire mondial (FAO)", "indice"),
    "Meat": ("ffpi_meat", "Indice viandes mondial (FAO)", "indice"),
    "Dairy": ("ffpi_dairy", "Indice produits laitiers mondial (FAO)", "indice"),
    "Cereals": ("ffpi_cereals", "Indice céréales mondial (FAO)", "indice"),
    "Oils": ("ffpi_oils", "Indice huiles végétales mondial (FAO)", "indice"),
    "Sugar": ("ffpi_sugar", "Indice sucre mondial (FAO)", "indice"),
}

# Colonnes CSV normalisées World Bank Pink Sheet -> (code_horus, nom, unite_canonique, categorie, diviseur_vers_canonique, est_volume)
PRODUITS_PINK_SHEET = {
    "rice_thai_5": ("wb_rice_thai_5", "Riz mondial Thaï 5 % brisures (WB)", "kg", "alimentation", Decimal("1000"), True),
    "wheat_us_hrw": ("wb_wheat_us_hrw", "Blé mondial US HRW (WB)", "kg", "alimentation", Decimal("1000"), True),
    "sugar_world": ("wb_sugar_world", "Sucre mondial (WB)", "kg", "alimentation", Decimal("1"), False),
    "crude_brent": ("wb_crude_brent", "Pétrole brut Brent (WB)", "baril", "energie", Decimal("1"), False),
    "urea": ("wb_urea", "Engrais urée mondial (WB)", "kg", "agriculture", Decimal("1000"), True),
}


def _parse_mois(brut):
    brut = (brut or "").strip()
    for fmt in ("%Y-%m-%d", "%Y-%m", "%YM%m", "%m/%Y"):
        try:
            d = datetime.strptime(brut, fmt).date()
            return d.replace(day=1)
        except ValueError:
            continue
    return None


def _to_dec(brut):
    if brut in (None, "", "..", "-", "N/A"):
        return None
    try:
        return Decimal(str(brut).strip().replace(",", "."))
    except InvalidOperation:
        return None


def importer_ffpi_csv(contenu):
    """Importe le CSV mensuel officiel FAO Food Price Index (base 2014–2016 = 100)."""
    wld = Pays.objects.get(iso3="WLD")
    src = SourceDonnee.objects.get(code="fao_ffpi")
    lieu, _ = Lieu.objects.get_or_create(
        pays=wld,
        nom="Marchés mondiaux (FAO)",
        defaults={"region": "International", "type_marche": "international"},
    )
    produits = {}
    for col, (code, nom, unite) in PRODUITS_FFPI.items():
        p, _ = Produit.objects.get_or_create(
            code=code,
            defaults={
                "nom": nom,
                "unite": unite,
                "categorie": "alimentation",
                "niveau_defaut": "international",
                "ordre": 90,
            },
        )
        produits[col] = p

    a_creer = []
    auj = date.today()
    for ligne in csv.DictReader(io.StringIO(contenu)):
        d = _parse_mois(ligne.get("Date") or ligne.get("date"))
        if not d:
            continue
        for col, prod in produits.items():
            val = _to_dec(ligne.get(col))
            if val is None or val <= 0:
                continue
            a_creer.append(
                Observation(
                    produit=prod,
                    lieu=lieu,
                    pays=wld,
                    source_donnee=src,
                    source=src.attribution,
                    niveau_prix="international",
                    date=d,
                    date_collecte=auj,
                    prix=val.quantize(Decimal("0.01")),
                    devise="IDX",
                    devise_brute="IDX",
                    prix_brut=val,
                    unite_brute="indice",
                    facteur_conversion=Decimal("1"),
                    est_conversion_volume=False,
                    niveau_confiance=src.fiabilite_defaut,
                )
            )
    avant = Observation.objects.filter(pays=wld, source_donnee=src, niveau_prix="international").count()
    Observation.objects.bulk_create(a_creer, batch_size=1000, ignore_conflicts=True)
    apres = Observation.objects.filter(pays=wld, source_donnee=src, niveau_prix="international").count()
    return apres - avant


def importer_pink_sheet_csv(contenu):
    """Importe un CSV normalisé issu du World Bank Pink Sheet (colonnes : date, code_serie, prix, unite_brute)."""
    wld = Pays.objects.get(iso3="WLD")
    src = SourceDonnee.objects.get(code="wb_pink_sheet")
    lieu, _ = Lieu.objects.get_or_create(
        pays=wld,
        nom="Marchés mondiaux (Banque mondiale)",
        defaults={"region": "International", "type_marche": "international"},
    )
    a_creer = []
    auj = date.today()
    for ligne in csv.DictReader(io.StringIO(contenu)):
        d = _parse_mois(ligne.get("date"))
        serie = (ligne.get("code_serie") or "").strip().lower()
        val = _to_dec(ligne.get("prix"))
        if not d or serie not in PRODUITS_PINK_SHEET or val is None or val <= 0:
            continue
        code, nom, unite_canon, cat, diviseur, est_vol = PRODUITS_PINK_SHEET[serie]
        prod, _ = Produit.objects.get_or_create(
            code=code,
            defaults={
                "nom": nom,
                "unite": unite_canon,
                "categorie": cat,
                "niveau_defaut": "international",
                "ordre": 95,
            },
        )
        prix_norm = (val / diviseur).quantize(Decimal("0.01"))
        a_creer.append(
            Observation(
                produit=prod,
                lieu=lieu,
                pays=wld,
                source_donnee=src,
                source=src.attribution,
                niveau_prix="international",
                date=d,
                date_collecte=auj,
                prix=prix_norm,
                devise="USD",
                devise_brute="USD",
                prix_brut=val,
                unite_brute=(ligne.get("unite_brute") or "").strip()[:30],
                facteur_conversion=diviseur.quantize(Decimal("0.000001")),
                est_conversion_volume=est_vol,
                niveau_confiance=src.fiabilite_defaut,
            )
        )
    avant = Observation.objects.filter(pays=wld, source_donnee=src, niveau_prix="international").count()
    Observation.objects.bulk_create(a_creer, batch_size=1000, ignore_conflicts=True)
    apres = Observation.objects.filter(pays=wld, source_donnee=src, niveau_prix="international").count()
    return apres - avant


class Command(BaseCommand):
    help = "HORUS H1 — Importe les séries mondiales Niveau 1 (FAO FFPI / World Bank Pink Sheet CSV)."

    def add_arguments(self, parser):
        parser.add_argument("--source", choices=["ffpi", "pink_sheet", "pink_sheet_xlsx"], required=True)
        parser.add_argument("--fichier", required=False, help="Chemin local vérifié (requis pour ffpi/pink_sheet CSV).")
        parser.add_argument("--depuis", type=int, default=2022, help="Année minimale pour pink_sheet_xlsx (défaut : 2022).")

    def handle(self, *args, **opts):
        if opts["source"] == "pink_sheet_xlsx":
            if opts.get("fichier"):
                with open(opts["fichier"], "rb") as fh:
                    n = importer_pink_sheet_xlsx(fh.read(), depuis_annee=opts["depuis"])
                self.stdout.write(f"HORUS Mines/Mondial [pink_sheet_xlsx] : {n} nouveau(x) relevé(s) Niveau 1.")
            else:
                res = collecter_pink_sheet_en_ligne(depuis_annee=opts["depuis"])
                self.stdout.write(
                    f"HORUS Mines/Mondial [pink_sheet_xlsx] : {res['ajoutes']} nouveau(x) relevé(s) Niveau 1 ({res['octets']} octets)."
                )
            return

        if not opts.get("fichier"):
            raise CommandError(f"--fichier est requis pour --source {opts['source']}.")
        with open(opts["fichier"], encoding="utf-8") as fh:
            contenu = fh.read()
        if opts["source"] == "ffpi":
            n = importer_ffpi_csv(contenu)
        else:
            n = importer_pink_sheet_csv(contenu)
        self.stdout.write(f"HORUS Mondial [{opts['source']}] : {n} nouveau(x) relevé(s) Niveau 1.")
