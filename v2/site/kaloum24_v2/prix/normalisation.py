"""Moteur pur de normalisation HORUS (unités, redénomination SLL→SLE, conversions historiques).

Règles non négociables :
- Jamais de conversion d'une unité locale non étalonnée (bol, tas, unité sans poids) vers kg/litre.
- Toute observation Sierra Leone en ancien Leone (SLL) est convertie en SLE via / 1000 et tracée.
- Une conversion monétaire utilise uniquement le taux historique dans la fenêtre précédant la date
  d'observation (jamais le taux du jour appliqué à une donnée ancienne).
"""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re

from .models import TauxChange

DATE_REDENOMINATION_SLE = date(2022, 7, 1)
FACTEUR_SLL_VERS_SLE = Decimal("0.001")
PARITE_XOF_PAR_EUR = Decimal("655.957")  # parité fixe légale BCEAO
PARITE_CVE_PAR_EUR = Decimal("110.265")  # parité fixe légale Escudo cap-verdien / EUR

_RE_QTE_UNITE = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*([a-zA-Zéèê_]+)\s*$")

# Alias normalisés en minuscule vers une famille canonique et un facteur en unité de base.
_SYNONYMES_CANONIQUES = {
    "kg": "kg",
    "kilogramme": "kg",
    "l": "litre",
    "litre": "litre",
    "liter": "litre",
    "unite": "unite",
    "unit": "unite",
    "piece": "unite",
    "pièce": "unite",
    "indice": "indice",
    "index": "indice",
    "m2": "m2",
    "mois": "mois",
}

# Conversions exactes exprimées en : (unité_brute_norm) -> (famille_canonique, diviseur_quantite, est_volume)
_CONVERSIONS_EXACTES = {
    # Masse -> kg
    "kg": ("kg", Decimal("1"), False),
    "1kg": ("kg", Decimal("1"), False),
    "g": ("kg", Decimal("0.001"), False),
    "gr": ("kg", Decimal("0.001"), False),
    "t": ("kg", Decimal("1000"), True),
    "mt": ("kg", Decimal("1000"), True),
    "tonne": ("kg", Decimal("1000"), True),
    "metricton": ("kg", Decimal("1000"), True),
    "sac_25kg": ("kg", Decimal("25"), True),
    "sac_50kg": ("kg", Decimal("50"), True),
    "sac_100kg": ("kg", Decimal("100"), True),
    # Volume -> litre
    "l": ("litre", Decimal("1"), False),
    "1l": ("litre", Decimal("1"), False),
    "litre": ("litre", Decimal("1"), False),
    "liter": ("litre", Decimal("1"), False),
    "ml": ("litre", Decimal("0.001"), False),
    "bidon_20l": ("litre", Decimal("20"), True),
    "bouteille_1l": ("litre", Decimal("1"), False),
    # Autres familles non convertibles en masse/volume
    "unit": ("unite", Decimal("1"), False),
    "unite": ("unite", Decimal("1"), False),
    "piece": ("unite", Decimal("1"), False),
    "pièce": ("unite", Decimal("1"), False),
    "loaf": ("unite", Decimal("1"), False),
    "indice": ("indice", Decimal("1"), False),
    "index": ("indice", Decimal("1"), False),
    "m2": ("m2", Decimal("1"), False),
    "mois": ("mois", Decimal("1"), False),
}

# Unités locales explicitement non étalonnées vers kg/litre.
_UNITES_NON_ETALONNEES = {"unit", "unite", "piece", "pièce", "loaf", "bowl", "bunch", "heap", "cup", "tin", "carton"}


def _to_decimal(valeur):
    if isinstance(valeur, Decimal):
        return valeur
    try:
        return Decimal(str(valeur).strip().replace(" ", "").replace(",", "."))
    except (InvalidOperation, ValueError, AttributeError) as exc:
        raise ValueError(f"Montant numérique invalide : {valeur!r}") from exc


def normaliser_devise_historique(prix, devise_brute, date_obs=None):
    """Normalise la devise (redénomination Sierra Leone SLL → SLE via / 1000).

    Retourne `(prix_normalise, devise_normalisee, est_redenomination)`.
    """
    montant = _to_decimal(prix)
    code = (devise_brute or "").strip().upper()
    if code == "SLL":
        prix_norm = (montant * FACTEUR_SLL_VERS_SLE).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return prix_norm, "SLE", True
    if not code:
        raise ValueError("Code devise manquant.")
    return montant, code, False


def normaliser_unite(prix_brut, unite_brute, unite_canonique):
    """Convertit un prix brut vers l'unité canonique demandée.

    Retourne `(prix_normalise, facteur_diviseur, est_conversion_volume)`.
    Lève `ValueError` si l'unité brute est incompatible ou non étalonnée (zéro conversion inventée).
    """
    prix = _to_decimal(prix_brut)
    brut = (unite_brute or "").strip().lower().replace("\u00a0", " ")
    cible = _SYNONYMES_CANONIQUES.get((unite_canonique or "").strip().lower(), (unite_canonique or "").strip().lower())

    cle_plate = re.sub(r"\s+", "", brut)
    if brut in _CONVERSIONS_EXACTES:
        famille, facteur, est_volume = _CONVERSIONS_EXACTES[brut]
    elif cle_plate in _CONVERSIONS_EXACTES:
        famille, facteur, est_volume = _CONVERSIONS_EXACTES[cle_plate]
    else:
        m = _RE_QTE_UNITE.match(brut)
        if m:
            qte = _to_decimal(m.group(1))
            suf = m.group(2).lower()
            if qte <= 0:
                raise ValueError(f"Quantité d'unité invalide : {unite_brute!r}")
            if suf in ("kg", "kgs", "kilogramme"):
                famille, facteur, est_volume = "kg", qte, qte >= Decimal("5")
            elif suf in ("g", "gr", "gram", "grams"):
                famille, facteur, est_volume = "kg", qte / Decimal("1000"), False
            elif suf in ("t", "mt", "tonne", "tonnes"):
                famille, facteur, est_volume = "kg", qte * Decimal("1000"), True
            elif suf in ("l", "lt", "litre", "litres", "liter", "liters"):
                famille, facteur, est_volume = "litre", qte, qte >= Decimal("5")
            elif suf in ("ml",):
                famille, facteur, est_volume = "litre", qte / Decimal("1000"), False
            else:
                raise ValueError(f"Unité brute non reconnue : {unite_brute!r}")
        elif cle_plate in _UNITES_NON_ETALONNEES and cible in ("kg", "litre"):
            raise ValueError(f"Refus de conversion non étalonnée : {unite_brute!r} → {unite_canonique!r}")
        else:
            raise ValueError(f"Unité brute non reconnue : {unite_brute!r}")

    if famille != cible:
        raise ValueError(f"Incompatibilité d'unité : {unite_brute!r} ({famille}) → {unite_canonique!r} ({cible})")

    prix_norm = (prix / facteur).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return prix_norm, facteur.quantize(Decimal("0.000001")), est_volume


def _taux_direct_ou_inverse(devise_source, devise_cible, date_obs, fenetre_jours):
    """Cherche un taux direct ou inverse dans TauxChange à date <= date_obs (dans la fenêtre)."""
    src = devise_source.upper()
    dst = devise_cible.upper()
    if src == dst:
        return Decimal("1"), date_obs, "identite"
    if src == "EUR" and dst == "XOF":
        return PARITE_XOF_PAR_EUR, date_obs, "BCEAO (parité fixe légale)"
    if src == "XOF" and dst == "EUR":
        return (Decimal("1") / PARITE_XOF_PAR_EUR), date_obs, "BCEAO (parité fixe légale)"
    if src == "EUR" and dst == "CVE":
        return PARITE_CVE_PAR_EUR, date_obs, "Parité fixe légale CVE/EUR"
    if src == "CVE" and dst == "EUR":
        return (Decimal("1") / PARITE_CVE_PAR_EUR), date_obs, "Parité fixe légale CVE/EUR"

    date_min = date_obs - timedelta(days=fenetre_jours)
    # Stockage TauxChange : `cours` unités de `devise_base` pour 1 unité de `devise`.
    direct = (
        TauxChange.objects.filter(
            devise_base=dst, devise=src, date__lte=date_obs, date__gte=date_min
        )
        .order_by("-date")
        .first()
    )
    if direct and direct.cours > 0:
        return direct.cours, direct.date, direct.source_url or direct.devise_base

    inverse = (
        TauxChange.objects.filter(
            devise_base=src, devise=dst, date__lte=date_obs, date__gte=date_min
        )
        .order_by("-date")
        .first()
    )
    if inverse and inverse.cours > 0:
        return (Decimal("1") / inverse.cours), inverse.date, inverse.source_url or inverse.devise_base

    return None


def taux_historique(devise_source, devise_cible, date_obs, fenetre_jours=45):
    """Retourne `(taux, date_taux, source_ref)` pour convertir 1 `devise_source` en `devise_cible` à `date_obs`.

    Gère les chemins directs puis les pivots historiques (jusqu'à 2 pivots : ex. `XOF → EUR → GNF → USD`).
    Retourne `None` si aucun taux n'est disponible dans la fenêtre historique (jamais le taux du jour).
    """
    src = (devise_source or "").upper()
    dst = (devise_cible or "").upper()
    if not src or not dst:
        return None
    if src == dst:
        return Decimal("1"), date_obs, "identite"

    direct = _taux_direct_ou_inverse(src, dst, date_obs, fenetre_jours)
    if direct:
        return direct

    pivots = ("GNF", "EUR", "USD", "XOF")
    # 1 pivot : src -> p -> dst
    for pivot in pivots:
        if pivot in (src, dst):
            continue
        etape1 = _taux_direct_ou_inverse(src, pivot, date_obs, fenetre_jours)
        etape2 = _taux_direct_ou_inverse(pivot, dst, date_obs, fenetre_jours)
        if etape1 and etape2:
            taux = etape1[0] * etape2[0]
            date_ref = min(etape1[1], etape2[1])
            src_ref = f"pivot {pivot} ({etape1[2]} ; {etape2[2]})"
            return taux, date_ref, src_ref

    # 2 pivots : src -> p1 -> p2 -> dst (ex. XOF -> EUR -> GNF -> USD)
    for p1 in pivots:
        if p1 in (src, dst):
            continue
        e1 = _taux_direct_ou_inverse(src, p1, date_obs, fenetre_jours)
        if not e1:
            continue
        for p2 in pivots:
            if p2 in (src, dst, p1):
                continue
            e2 = _taux_direct_ou_inverse(p1, p2, date_obs, fenetre_jours)
            e3 = _taux_direct_ou_inverse(p2, dst, date_obs, fenetre_jours)
            if e2 and e3:
                taux = e1[0] * e2[0] * e3[0]
                date_ref = min(e1[1], e2[1], e3[1])
                src_ref = f"pivots {p1}→{p2} ({e1[2]} ; {e2[2]} ; {e3[2]})"
                return taux, date_ref, src_ref

    return None


def convertir_historique(montant, devise_source, devise_cible, date_obs, fenetre_jours=45):
    """Convertit `montant` au taux historique de `date_obs`.

    Retourne `(montant_converti, taux, date_taux, source_ref)` ou `None` si taux indisponible.
    """
    res = taux_historique(devise_source, devise_cible, date_obs, fenetre_jours=fenetre_jours)
    if res is None:
        return None
    taux, date_taux, src_ref = res
    valeur = (_to_decimal(montant) * taux).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return valeur, taux, date_taux, src_ref
