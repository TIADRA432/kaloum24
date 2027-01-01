"""Collecteur et agrégateur M2 — Cours mondiaux des matières premières minières (World Bank Pink Sheet).

Source officielle vérifiée (2027-01-01) :
- Page : https://www.worldbank.org/en/research/commodity-markets
- Classeur : https://thedocs.worldbank.org/.../CMO-Historical-Data-Monthly.xlsx

Règles méthodologiques strictes :
- Toutes les observations sont strictement Niveau 1 (``pays=WLD``, ``niveau_prix="international"``).
- Lecture XLSX en Python pur (``zipfile`` + ``xml.etree.ElementTree``), zéro nouvelle dépendance.
- La Banque mondiale publie l'aluminium métal (LME), indicateur aval de la filière bauxite/alumine
  — jamais présenté comme prix FOB de la bauxite brute guinéenne.
"""
from datetime import date
from decimal import Decimal, InvalidOperation
import io
import logging
import re
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

from django.db.models import Max

from .models import Lieu, Observation, Pays, Produit, SourceDonnee, TauxChange

log = logging.getLogger(__name__)

USER_AGENT = "Kaloum24/1.8 (+https://kaloum24.onrender.com)"
WB_COMMODITY_PAGE = "https://www.worldbank.org/en/research/commodity-markets"
WB_SOURCE_URL_PREFIX = "https://thedocs.worldbank.org/"
_RE_PINK_SHEET_URL = re.compile(
    r"https://thedocs\.worldbank\.org/[^\s\"'<>]+CMO-Historical-Data-Monthly\.xlsx"
)
_RE_MOIS_WB = re.compile(r"^(\d{4})M(\d{2})$")
_RE_COL_REF = re.compile(r"^([A-Z]+)")

NS_SS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
NS_REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
NS_PKG_REL = {"r": "http://schemas.openxmlformats.org/package/2006/relationships"}

AVERTISSEMENT_BAUXITE = (
    "Avertissement méthodologique : la Banque mondiale publie le cours mondial de "
    "l'aluminium métal (LME), repère aval de la filière bauxite/alumine — et non le "
    "prix FOB de la bauxite brute exportée par la Guinée. Les cours ci-dessous sont "
    "des références internationales (Niveau 1), distinctes des contrats miniers et des prix locaux."
)

SERIES_MINIERES_WB = [
    {
        "header": "Gold",
        "code": "wb_gold",
        "nom": "Or (LBMA / Banque mondiale)",
        "unite": "once troy",
        "unite_brute": "$/troy oz",
        "categorie": "mines",
        "ordre": 10,
        "note_guinee": "Premier export aurifère artisanal et industriel (Siguiri, Kouroussa, Léro).",
    },
    {
        "header": "Iron ore, cfr spot",
        "code": "wb_iron_ore",
        "nom": "Minerai de fer CFR spot (Banque mondiale)",
        "unite": "dmtu",
        "unite_brute": "$/dmtu",
        "categorie": "mines",
        "ordre": 20,
        "note_guinee": "Cotation de référence du minerai de fer (enjeu stratégique de Simandou).",
    },
    {
        "header": "Aluminum",
        "code": "wb_aluminum",
        "nom": "Aluminium LME (repère aval bauxite/alumine)",
        "unite": "tonne",
        "unite_brute": "$/mt",
        "categorie": "mines",
        "ordre": 30,
        "note_guinee": "Repère mondial aval de la filière bauxite/alumine (métal LME, distinct du prix FOB bauxite brute).",
    },
    {
        "header": "Copper",
        "code": "wb_copper",
        "nom": "Cuivre (LME / Banque mondiale)",
        "unite": "tonne",
        "unite_brute": "$/mt",
        "categorie": "mines",
        "ordre": 40,
        "note_guinee": "Métal industriel clé de la transition énergétique.",
    },
    {
        "header": "Nickel",
        "code": "wb_nickel",
        "nom": "Nickel (LME / Banque mondiale)",
        "unite": "tonne",
        "unite_brute": "$/mt",
        "categorie": "mines",
        "ordre": 50,
        "note_guinee": "Métal stratégique utilisé dans l'acier inoxydable et les batteries.",
    },
    {
        "header": "Zinc",
        "code": "wb_zinc",
        "nom": "Zinc (LME / Banque mondiale)",
        "unite": "tonne",
        "unite_brute": "$/mt",
        "categorie": "mines",
        "ordre": 60,
        "note_guinee": "Métal industriel de base.",
    },
    {
        "header": "Silver",
        "code": "wb_silver",
        "nom": "Argent (Banque mondiale)",
        "unite": "once troy",
        "unite_brute": "$/troy oz",
        "categorie": "mines",
        "ordre": 70,
        "note_guinee": "Métal précieux coté au comptant international.",
    },
    {
        "header": "Crude oil, Brent",
        "code": "wb_crude_brent",
        "nom": "Pétrole brut Brent (WB)",
        "unite": "baril",
        "unite_brute": "$/bbl",
        "categorie": "energie",
        "ordre": 95,
        "note_guinee": "Repère énergétique mondial.",
    },
]

_NOTES_PAR_CODE = {s["code"]: s["note_guinee"] for s in SERIES_MINIERES_WB}
_SPECS_PAR_HEADER = {s["header"]: s for s in SERIES_MINIERES_WB}


def extraire_url_pink_sheet(html: str) -> str | None:
    """Extrait l'URL officielle Pink Sheet sur ``thedocs.worldbank.org`` uniquement."""
    if not html:
        return None
    m = _RE_PINK_SHEET_URL.search(html)
    if not m:
        return None
    url = m.group(0)
    if not url.startswith(WB_SOURCE_URL_PREFIX):
        return None
    return url


def _lire_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    strings = []
    for si in root.findall("m:si", NS_SS):
        strings.append("".join((t.text or "") for t in si.findall(".//m:t", NS_SS)))
    return strings


def _chemin_feuille_monthly_prices(zf: zipfile.ZipFile) -> str:
    """Résout le chemin XML de la feuille nommée 'Monthly Prices' (fallback sheet2.xml)."""
    if "xl/workbook.xml" in zf.namelist() and "xl/_rels/workbook.xml.rels" in zf.namelist():
        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        targets = {}
        for rel in rels_root.findall("r:Relationship", NS_PKG_REL):
            rid = rel.attrib.get("Id")
            target = (rel.attrib.get("Target") or "").lstrip("/")
            if rid and target:
                if not target.startswith("xl/"):
                    target = f"xl/{target}"
                targets[rid] = target
        for sheet in wb_root.findall(".//m:sheet", NS_SS):
            if (sheet.attrib.get("name") or "").strip().lower() == "monthly prices":
                rid = sheet.attrib.get(NS_REL_ID)
                path = targets.get(rid or "")
                if path and path in zf.namelist():
                    return path
    return "xl/worksheets/sheet2.xml"


def _valeurs_ligne(row_elem: ET.Element, shared_strings: list[str]) -> dict[str, str]:
    vals = {}
    for cell in row_elem.findall("m:c", NS_SS):
        ref = cell.attrib.get("r") or ""
        m = _RE_COL_REF.match(ref)
        if not m:
            continue
        col = m.group(1)
        ctype = cell.attrib.get("t")
        if ctype == "inlineStr":
            is_el = cell.find("m:is", NS_SS)
            if is_el is not None:
                vals[col] = "".join((t.text or "") for t in is_el.findall(".//m:t", NS_SS)).strip()
            continue
        v_el = cell.find("m:v", NS_SS)
        if v_el is None or v_el.text is None:
            continue
        raw = v_el.text.strip()
        if ctype == "s":
            try:
                vals[col] = shared_strings[int(raw)].strip()
            except (ValueError, IndexError):
                continue
        else:
            vals[col] = raw
    return vals


def parser_pink_sheet_xlsx(octets: bytes, *, depuis_annee: int = 2020) -> list[dict]:
    """Parse le classeur officiel World Bank Pink Sheet (.xlsx) sans dépendance externe."""
    enregistrements = []
    with zipfile.ZipFile(io.BytesIO(octets)) as zf:
        shared_strings = _lire_shared_strings(zf)
        sheet_path = _chemin_feuille_monthly_prices(zf)
        root = ET.fromstring(zf.read(sheet_path))
        rows = root.findall(".//m:sheetData/m:row", NS_SS)

        colonnes_map: dict[str, dict] = {}
        header_idx = None
        for idx, row_elem in enumerate(rows[:20]):
            rv = _valeurs_ligne(row_elem, shared_strings)
            valeurs_set = {v.strip() for v in rv.values() if v}
            if "Gold" in valeurs_set and "Aluminum" in valeurs_set:
                header_idx = idx
                for col, nom_col in rv.items():
                    spec = _SPECS_PAR_HEADER.get(nom_col.strip())
                    if spec is not None:
                        colonnes_map[col] = spec
                break

        if header_idx is None or not colonnes_map:
            raise ValueError("En-têtes 'Gold'/'Aluminum' introuvables dans la feuille Monthly Prices.")

        for row_elem in rows[header_idx + 1 :]:
            rv = _valeurs_ligne(row_elem, shared_strings)
            date_cell = rv.get("A", "")
            m_date = _RE_MOIS_WB.match(date_cell)
            if not m_date:
                continue
            annee, mois = int(m_date.group(1)), int(m_date.group(2))
            if annee < depuis_annee or not (1 <= mois <= 12):
                continue
            d_obs = date(annee, mois, 1)
            for col, spec in colonnes_map.items():
                brut = rv.get(col)
                if brut in (None, "", "..", "-", "…"):
                    continue
                try:
                    val = Decimal(brut)
                except InvalidOperation:
                    continue
                if val <= 0:
                    continue
                enregistrements.append(
                    {
                        "date": d_obs,
                        "code": spec["code"],
                        "nom": spec["nom"],
                        "unite": spec["unite"],
                        "unite_brute": spec["unite_brute"],
                        "categorie": spec["categorie"],
                        "ordre": spec["ordre"],
                        "prix": val,
                    }
                )
    return enregistrements


def _assurer_referentiels_wb():
    wld, _ = Pays.objects.get_or_create(
        iso3="WLD",
        defaults={
            "iso2": "",
            "nom": "Marchés mondiaux",
            "devise_defaut": "USD",
            "zone_economique": "International",
            "vague": 0,
            "actif": False,
        },
    )
    src, _ = SourceDonnee.objects.get_or_create(
        code="wb_pink_sheet",
        defaults={
            "nom": "Banque mondiale — Commodity Markets (The Pink Sheet)",
            "organisme": "Banque mondiale",
            "nature": "institutionnelle",
            "url": WB_COMMODITY_PAGE,
            "licence": "CC BY 4.0",
            "attribution": "World Bank Commodity Price Data (The Pink Sheet) — CC BY 4.0",
            "frequence": "Mensuelle",
            "fiabilite_defaut": 95,
        },
    )
    lieu, _ = Lieu.objects.get_or_create(
        pays=wld,
        nom="Marchés mondiaux (Banque mondiale)",
        defaults={"region": "International", "type_marche": "international"},
    )
    return wld, src, lieu


def importer_pink_sheet_xlsx(octets: bytes, *, depuis_annee: int = 2020) -> int:
    """Parse et insère de façon idempotente les séries minières/Brent Niveau 1 en base."""
    items = parser_pink_sheet_xlsx(octets, depuis_annee=depuis_annee)
    if not items:
        return 0
    wld, src, lieu = _assurer_referentiels_wb()
    produits_cache: dict[str, Produit] = {}
    a_creer = []
    auj = date.today()

    for it in items:
        code = it["code"]
        prod = produits_cache.get(code)
        if prod is None:
            prod, _ = Produit.objects.get_or_create(
                code=code,
                defaults={
                    "nom": it["nom"],
                    "unite": it["unite"],
                    "categorie": it["categorie"],
                    "niveau_defaut": "international",
                    "ordre": it["ordre"],
                },
            )
            produits_cache[code] = prod

        val_brute = it["prix"]
        a_creer.append(
            Observation(
                produit=prod,
                lieu=lieu,
                pays=wld,
                source_donnee=src,
                source=src.attribution,
                niveau_prix="international",
                date=it["date"],
                date_collecte=auj,
                prix=val_brute.quantize(Decimal("0.01")),
                devise="USD",
                devise_brute="USD",
                prix_brut=val_brute.quantize(Decimal("0.0001")),
                unite_brute=it["unite_brute"],
                facteur_conversion=Decimal("1"),
                est_conversion_volume=False,
                niveau_confiance=src.fiabilite_defaut,
            )
        )

    avant = Observation.objects.filter(pays=wld, source_donnee=src, niveau_prix="international").count()
    Observation.objects.bulk_create(a_creer, batch_size=1000, ignore_conflicts=True)
    apres = Observation.objects.filter(pays=wld, source_donnee=src, niveau_prix="international").count()
    return apres - avant


def _telecharger(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def collecter_pink_sheet_en_ligne(depuis_annee: int = 2022) -> dict:
    """Télécharge le classeur Pink Sheet officiel depuis worldbank.org et l'importe."""
    html = _telecharger(WB_COMMODITY_PAGE, timeout=20).decode("utf-8", errors="replace")
    url_xlsx = extraire_url_pink_sheet(html)
    if not url_xlsx:
        raise ValueError("URL CMO-Historical-Data-Monthly.xlsx introuvable sur la page Banque mondiale.")
    octets = _telecharger(url_xlsx, timeout=45)
    ajoutes = importer_pink_sheet_xlsx(octets, depuis_annee=depuis_annee)
    return {"url": url_xlsx, "ajoutes": ajoutes, "octets": len(octets)}


def courbe_svg_serie(points: list[tuple[date, Decimal]], largeur: int = 320, hauteur: int = 84) -> dict | None:
    """Construit un tracé SVG pur ``<polyline>`` uniquement si au moins 2 points réels existent."""
    if not points or len(points) < 2:
        return None
    valeurs = [float(v) for _, v in points]
    vmin, vmax = min(valeurs), max(valeurs)
    marge_x, marge_y = 6.0, 8.0
    utile_w = largeur - 2 * marge_x
    utile_h = hauteur - 2 * marge_y
    n = len(valeurs)
    coords = []
    for i, val in enumerate(valeurs):
        x = marge_x + (utile_w * i / (n - 1))
        if vmax == vmin:
            y = hauteur / 2.0
        else:
            y = marge_y + utile_h * (1.0 - (val - vmin) / (vmax - vmin))
        coords.append(f"{x:.1f},{y:.1f}")
    return {
        "largeur": largeur,
        "hauteur": hauteur,
        "polyline": " ".join(coords),
        "debut": points[0][0].strftime("%m/%Y"),
        "fin": points[-1][0].strftime("%m/%Y"),
        "min": min(v for _, v in points),
        "max": max(v for _, v in points),
    }


def _variation_pct(actuel: Decimal, reference: Decimal | None) -> Decimal | None:
    if reference is None or reference <= 0:
        return None
    return ((actuel - reference) / reference * Decimal("100")).quantize(Decimal("0.1"))


def _dernier_taux_usd_gnf() -> tuple[Decimal | None, date | None]:
    taux = (
        TauxChange.objects.filter(devise_base="GNF", devise="USD")
        .order_by("-date")
        .first()
    )
    if taux and taux.cours > 0:
        return taux.cours, taux.date
    return None, None


def construire_tableau_mines(nb_mois: int = 24) -> dict:
    """Agrège les 7 séries minières Niveau 1 (aucune donnée inventée)."""
    src = SourceDonnee.objects.filter(code="wb_pink_sheet").first()
    taux_usd_gnf, date_taux = _dernier_taux_usd_gnf()

    codes_mines = [s["code"] for s in SERIES_MINIERES_WB if s["categorie"] == "mines"]
    produits = list(
        Produit.objects.filter(code__in=codes_mines, niveau_defaut="international").order_by("ordre", "nom")
    )

    lignes = []
    derniere_date_globale = None
    for prod in produits:
        obs_desc = list(
            Observation.objects.filter(
                produit=prod,
                niveau_prix="international",
                devise="USD",
            ).order_by("-date")[: max(nb_mois, 13)]
        )
        if not obs_desc:
            continue
        derniere = obs_desc[0]
        if derniere_date_globale is None or derniere.date > derniere_date_globale:
            derniere_date_globale = derniere.date

        obs_precedente = obs_desc[1] if len(obs_desc) >= 2 else None
        # Point 12 mois plus tôt exact (ou introuvable -> None)
        cible_aa = date(derniere.date.year - 1, derniere.date.month, 1)
        obs_aa = next((o for o in obs_desc if o.date == cible_aa), None)

        douze_mois = [o.prix for o in obs_desc[:12]]
        points_asc = [(o.date, o.prix) for o in reversed(obs_desc[:nb_mois])]

        equiv_gnf = None
        if taux_usd_gnf is not None:
            equiv_gnf = (derniere.prix * taux_usd_gnf).quantize(Decimal("1"))

        lignes.append(
            {
                "produit": prod,
                "code": prod.code,
                "nom": prod.nom,
                "unite": prod.unite,
                "unite_brute": derniere.unite_brute,
                "date_reference": derniere.date,
                "prix_usd": derniere.prix,
                "equiv_gnf": equiv_gnf,
                "var_mm": _variation_pct(derniere.prix, obs_precedente.prix if obs_precedente else None),
                "var_aa": _variation_pct(derniere.prix, obs_aa.prix if obs_aa else None),
                "min_12m": min(douze_mois) if douze_mois else None,
                "max_12m": max(douze_mois) if douze_mois else None,
                "nb_points": len(points_asc),
                "courbe": courbe_svg_serie(points_asc),
                "note_guinee": _NOTES_PAR_CODE.get(prod.code, ""),
                "series_points": [
                    {"date": d.isoformat(), "prix_usd": float(p)} for d, p in points_asc
                ],
            }
        )

    if derniere_date_globale is None:
        derniere_date_globale = Observation.objects.filter(
            produit__categorie="mines", niveau_prix="international"
        ).aggregate(m=Max("date"))["m"]

    return {
        "source": src,
        "derniere_date": derniere_date_globale,
        "taux_usd_gnf": taux_usd_gnf,
        "date_taux": date_taux,
        "avertissement_bauxite": AVERTISSEMENT_BAUXITE,
        "lignes": lignes,
    }
