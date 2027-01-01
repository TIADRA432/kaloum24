"""Calcul astronomique des horaires de prière pour les 8 chefs-lieux de région de Guinée.

Implémentation pure Python stdlib (algorithme solaire USNO / PrayTimes) :
- Méthode : Muslim World League (MWL) — Fajr 18°, Isha 17°
- Asr : école standard (Maliki / Shafi'i / Hanbali — ombre = taille)
- Fuseau horaire : UTC+0 (Africa/Conakry, aucun changement d'heure)
"""
from datetime import date, datetime, timedelta, timezone
import math

METHODE_NOM = "Muslim World League (MWL)"
ASR_NOM = "Maliki / Shafi'i (standard)"
ANGLE_FAJR = 18.0
ANGLE_ISHA = 17.0
ANGLE_LEVER_COUCHER = 0.833
FUSEAU_LABEL = "UTC+0 (Africa/Conakry)"

# (code, nom, region, latitude, longitude)
VILLES_PRIERE = [
    ("conakry", "Conakry", "Conakry", 9.5370, -13.6785),
    ("kindia", "Kindia", "Kindia", 10.0569, -12.8658),
    ("boke", "Boké", "Boké", 10.9322, -14.2906),
    ("mamou", "Mamou", "Mamou", 10.3755, -12.0915),
    ("labe", "Labé", "Labé", 11.3182, -12.2833),
    ("faranah", "Faranah", "Faranah", 10.0404, -10.7434),
    ("kankan", "Kankan", "Kankan", 10.3854, -9.3063),
    ("nzerekore", "Nzérékoré", "Nzérékoré", 7.7562, -8.8179),
]

VILLES_PAR_CODE = {
    code: {"code": code, "nom": nom, "region": region, "lat": lat, "lng": lng}
    for code, nom, region, lat, lng in VILLES_PRIERE
}
CODES_VILLES = set(VILLES_PAR_CODE.keys())

ORDRE_MOMENTS = [
    ("fajr", "Fajr", True),
    ("chourouk", "Chourouk", False),
    ("dhuhr", "Dhuhr", True),
    ("asr", "Asr", True),
    ("maghrib", "Maghrib", True),
    ("isha", "Isha", True),
]


def _jour_julien(d: date) -> float:
    """Jour julien à 0 h UTC pour la date grégorienne donnée."""
    annee, mois, jour = d.year, d.month, d.day
    if mois <= 2:
        annee -= 1
        mois += 12
    a = annee // 100
    b = 2 - a + (a // 4)
    return math.floor(365.25 * (annee + 4716)) + math.floor(30.6001 * (mois + 1)) + jour + b - 1524.5


def _normaliser_deg(angle: float) -> float:
    return angle % 360.0


def _normaliser_heures(heures: float) -> float:
    return heures % 24.0


def _position_solaire(jd: float) -> tuple[float, float]:
    """Renvoie (déclinaison en degrés, équation du temps en heures)."""
    d = jd - 2451545.0
    g = math.radians(_normaliser_deg(357.529 + 0.98560028 * d))
    q = _normaliser_deg(280.459 + 0.98564736 * d)
    l_deg = _normaliser_deg(q + 1.915 * math.sin(g) + 0.020 * math.sin(2.0 * g))
    l_rad = math.radians(l_deg)
    e = math.radians(23.439 - 0.00000036 * d)

    ra_heures = math.degrees(math.atan2(math.cos(e) * math.sin(l_rad), math.cos(l_rad))) / 15.0
    ra_heures = _normaliser_heures(ra_heures)
    decl_deg = math.degrees(math.asin(max(-1.0, min(1.0, math.sin(e) * math.sin(l_rad)))))

    eq_t = q / 15.0 - ra_heures
    while eq_t > 12.0:
        eq_t -= 24.0
    while eq_t < -12.0:
        eq_t += 24.0
    return decl_deg, eq_t


def _angle_horaire(lat_deg: float, decl_deg: float, altitude_deg: float) -> float:
    """Demi-durée en heures entre le midi solaire et l'altitude solaire demandée."""
    lat = math.radians(lat_deg)
    decl = math.radians(decl_deg)
    alt = math.radians(altitude_deg)
    cos_h = (math.sin(alt) - math.sin(lat) * math.sin(decl)) / (math.cos(lat) * math.cos(decl))
    cos_h = max(-1.0, min(1.0, cos_h))
    return math.degrees(math.acos(cos_h)) / 15.0


def _calculer_heures_decimal(lat: float, lng: float, jour: date) -> dict[str, float]:
    jd = _jour_julien(jour) + 0.5 - (lng / 360.0)
    decl, eq_t = _position_solaire(jd)
    midi = 12.0 - eq_t - (lng / 15.0)

    t_lever = _angle_horaire(lat, decl, -ANGLE_LEVER_COUCHER)
    t_fajr = _angle_horaire(lat, decl, -ANGLE_FAJR)
    t_isha = _angle_horaire(lat, decl, -ANGLE_ISHA)
    alt_asr = math.degrees(math.atan(1.0 / (1.0 + math.tan(math.radians(abs(lat - decl))))))
    t_asr = _angle_horaire(lat, decl, alt_asr)

    return {
        "fajr": midi - t_fajr,
        "chourouk": midi - t_lever,
        "dhuhr": midi + (1.0 / 60.0),
        "asr": midi + t_asr,
        "maghrib": midi + t_lever,
        "isha": midi + t_isha,
    }


def _formater_heure(h_dec: float) -> tuple[str, int]:
    total_min = int(round(h_dec * 60.0)) % 1440
    heures, minutes = divmod(total_min, 60)
    return f"{heures:02d}:{minutes:02d}", total_min


def horaires_ville(
    code: str = "conakry",
    jour: date | None = None,
    maintenant_utc: datetime | None = None,
) -> dict:
    """Calcule les 6 moments solaires/prières d'une ville guinéenne pour une date donnée."""
    ville = VILLES_PAR_CODE.get(code) or VILLES_PAR_CODE["conakry"]
    ref_now = maintenant_utc or datetime.now(timezone.utc)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=timezone.utc)
    else:
        ref_now = ref_now.astimezone(timezone.utc)

    d = jour or ref_now.date()
    decimaux = _calculer_heures_decimal(ville["lat"], ville["lng"], d)

    horaires = {}
    minutes_map = {}
    for cle, _, _ in ORDRE_MOMENTS:
        txt, mins = _formater_heure(decimaux[cle])
        horaires[cle] = txt
        minutes_map[cle] = mins

    prochaine = None
    if d == ref_now.date():
        now_min = ref_now.hour * 60 + ref_now.minute
        for cle, libelle, est_priere in ORDRE_MOMENTS:
            if est_priere and minutes_map[cle] > now_min:
                prochaine = {"cle": cle, "libelle": libelle, "heure": horaires[cle]}
                break

    lignes = [
        {
            "cle": cle,
            "libelle": libelle,
            "heure": horaires[cle],
            "est_priere": est_priere,
            "est_prochaine": bool(prochaine and prochaine["cle"] == cle),
        }
        for cle, libelle, est_priere in ORDRE_MOMENTS
    ]

    return {
        "ville": dict(ville),
        "date": d,
        "date_iso": d.isoformat(),
        "methode": METHODE_NOM,
        "asr_ecole": ASR_NOM,
        "fuseau": FUSEAU_LABEL,
        "horaires": horaires,
        "lignes": lignes,
        "prochaine": prochaine,
    }


def horaires_semaine(
    code: str = "conakry",
    debut: date | None = None,
    nb_jours: int = 7,
) -> list[dict]:
    d0 = debut or datetime.now(timezone.utc).date()
    return [horaires_ville(code, d0 + timedelta(days=i)) for i in range(max(1, nb_jours))]


def horaires_toutes_villes(jour: date | None = None) -> list[dict]:
    d = jour or datetime.now(timezone.utc).date()
    return [horaires_ville(code, d) for code, _, _, _, _ in VILLES_PRIERE]
