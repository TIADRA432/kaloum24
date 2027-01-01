"""Référentiel géographique des communes et villes de Guinée pour les signalements terrain (P4)."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

GUINEE_LAT_MIN = Decimal("7.0")
GUINEE_LAT_MAX = Decimal("12.8")
GUINEE_LNG_MIN = Decimal("-15.5")
GUINEE_LNG_MAX = Decimal("-7.5")

# (code, libelle, region, latitude, longitude)
ZONES_GUINEE = [
    # Grand Conakry
    ("kaloum", "Kaloum (Conakry)", "Conakry", Decimal("9.509"), Decimal("-13.712")),
    ("dixinn", "Dixinn (Conakry)", "Conakry", Decimal("9.546"), Decimal("-13.679")),
    ("matam", "Matam (Conakry)", "Conakry", Decimal("9.542"), Decimal("-13.649")),
    ("ratoma", "Ratoma (Conakry)", "Conakry", Decimal("9.589"), Decimal("-13.643")),
    ("matoto", "Matoto (Conakry)", "Conakry", Decimal("9.607"), Decimal("-13.599")),
    ("lambanyi", "Lambanyi (Conakry)", "Conakry", Decimal("9.631"), Decimal("-13.612")),
    ("sonfonia", "Sonfonia (Conakry)", "Conakry", Decimal("9.654"), Decimal("-13.578")),
    ("kagbelen", "Kagbelen (Conakry)", "Conakry", Decimal("9.693"), Decimal("-13.524")),
    ("coyah", "Coyah", "Kindia", Decimal("9.706"), Decimal("-13.385")),
    ("dubreka", "Dubréka", "Kindia", Decimal("9.791"), Decimal("-13.523")),
    # Villes de l'intérieur
    ("kindia", "Kindia", "Kindia", Decimal("10.056"), Decimal("-12.866")),
    ("mamou", "Mamou", "Mamou", Decimal("10.375"), Decimal("-12.091")),
    ("labe", "Labé", "Labé", Decimal("11.318"), Decimal("-12.283")),
    ("dalaba", "Dalaba", "Mamou", Decimal("10.692"), Decimal("-12.250")),
    ("pita", "Pita", "Mamou", Decimal("11.059"), Decimal("-12.395")),
    ("boke", "Boké", "Boké", Decimal("10.932"), Decimal("-14.291")),
    ("kamsar", "Kamsar", "Boké", Decimal("10.667"), Decimal("-14.600")),
    ("fria", "Fria", "Boké", Decimal("10.367"), Decimal("-13.583")),
    ("kankan", "Kankan", "Kankan", Decimal("10.385"), Decimal("-9.306")),
    ("siguiri", "Siguiri", "Kankan", Decimal("11.423"), Decimal("-9.169")),
    ("faranah", "Faranah", "Faranah", Decimal("10.040"), Decimal("-10.743")),
    ("kissidougou", "Kissidougou", "Faranah", Decimal("9.185"), Decimal("-10.100")),
    ("nzerekore", "Nzérékoré", "Nzérékoré", Decimal("7.756"), Decimal("-8.818")),
]

CHOIX_ZONES = [(code, libelle) for code, libelle, _, _, _ in ZONES_GUINEE]
CODES_ZONE = {code for code, _, _, _, _ in ZONES_GUINEE}
ZONES_PAR_CODE = {code: (code, libelle, region, lat, lng) for code, libelle, region, lat, lng in ZONES_GUINEE}

PRECISION_3_DECIMALES = Decimal("0.001")


def arrondir_coord(valeur: Decimal) -> Decimal:
    """Arrondit une coordonnée à 3 décimales (~110 m) pour éviter tout ciblage privé."""
    return valeur.quantize(PRECISION_3_DECIMALES, rounding=ROUND_HALF_UP)


def coordonnees_zone(code: str) -> tuple[Decimal, Decimal]:
    zone = ZONES_PAR_CODE.get(code)
    if zone is None:
        zone = ZONES_PAR_CODE["kaloum"]
    return arrondir_coord(zone[3]), arrondir_coord(zone[4])


def valider_coordonnees_guinee(lat_brut, lng_brut) -> tuple[Decimal, Decimal] | None:
    """Convertit et valide un couple (lat, lng) strictement dans les bornes de la Guinée."""
    try:
        lat = Decimal(str(lat_brut).strip().replace(",", "."))
        lng = Decimal(str(lng_brut).strip().replace(",", "."))
    except (InvalidOperation, ValueError, TypeError):
        return None
    if not (lat.is_finite() and lng.is_finite()):
        return None
    if not (GUINEE_LAT_MIN <= lat <= GUINEE_LAT_MAX and GUINEE_LNG_MIN <= lng <= GUINEE_LNG_MAX):
        return None
    return arrondir_coord(lat), arrondir_coord(lng)


def zones_coords_json() -> dict[str, dict[str, float | str]]:
    """Dictionnaire prêt à être sérialisé via json_script pour le centrage de la mini-carte."""
    return {
        code: {"libelle": libelle, "lat": float(lat), "lng": float(lng)}
        for code, libelle, _, lat, lng in ZONES_GUINEE
    }
