"""Collecteurs des sources officielles d'appels d'offres et marchés publics (Guinée).

Sources vérifiées (2027-01-01) :
- DGCMP Guinée : API REST WordPress publique (https://dgcmp.gov.gn/wp-json/wp/v2/posts)
- Banque Mondiale : Procurement Notices API v2 (project_ctry_code=GN)
- ARMP Guinée : portail institutionnel officiel (aucune API d'avis structurée vérifiée ;
  saisie éditoriale manuelle avec lien officiel)
- Rédaction Kaloum24 : saisie éditoriale vérifiée dans /edition/marches/
"""
from datetime import date, datetime
import html
import json
import logging
import urllib.parse
import urllib.request

from django.utils import timezone
from django.utils.html import strip_tags

from .models import AvisMarche, SourceMarche

log = logging.getLogger(__name__)

USER_AGENT = "Kaloum24/1.7 (+https://kaloum24.onrender.com)"

DGCMP_BASE = "https://dgcmp.gov.gn"
DGCMP_API_URL = (
    "https://dgcmp.gov.gn/wp-json/wp/v2/posts"
    "?categories=1,83,126,127,128,119,120,121"
    "&per_page=40&_fields=id,date,link,title,excerpt,categories"
)

WORLDBANK_API_BASE = "https://search.worldbank.org/api/v2/procnotices"
WORLDBANK_DETAIL_BASE = "https://projects.worldbank.org/en/projects-operations/procurement-detail/"

SOURCES_INITIALES = [
    {
        "code": "dgcmp-guinee",
        "nom": "DGCMP Guinée",
        "type_source": "institution_nationale",
        "url_site": "https://dgcmp.gov.gn",
        "url_api": DGCMP_API_URL,
        "pays": "GIN",
        "actif": True,
        "note_licence": "Direction Générale du Contrôle des Marchés Publics (API WordPress publique). Titre, extrait court et lien vers l'avis officiel.",
    },
    {
        "code": "worldbank-gn",
        "nom": "Banque Mondiale (Guinée)",
        "type_source": "bailleur_international",
        "url_site": "https://projects.worldbank.org/en/projects-operations/procurement",
        "url_api": f"{WORLDBANK_API_BASE}?format=json&project_ctry_code=GN&rows=40&srt=noticedate%20desc",
        "pays": "GIN",
        "actif": True,
        "note_licence": "World Bank Procurement Notices API v2 (données ouvertes). Lien direct vers la fiche officielle.",
    },
    {
        "code": "armp-guinee",
        "nom": "ARMP Guinée",
        "type_source": "institution_nationale",
        "url_site": "https://armpguinee.org",
        "url_api": "",
        "pays": "GIN",
        "actif": True,
        "note_licence": "Autorité de Régulation des Marchés Publics. Portail officiel sans API d'avis structurée vérifiée ; saisie éditoriale manuelle.",
    },
    {
        "code": "redaction-kaloum24",
        "nom": "Rédaction Kaloum24",
        "type_source": "redaction",
        "url_site": "https://kaloum24.onrender.com/marches/",
        "url_api": "",
        "pays": "GIN",
        "actif": True,
        "note_licence": "Avis officiels relayés et vérifiés manuellement par la rédaction avec lien vers la source.",
    },
]

_WB_GROUPES = {
    "CW": "travaux",
    "GO": "fournitures",
    "CS": "consultants",
    "NC": "services",
}


def initialiser_sources_marches() -> dict[str, SourceMarche]:
    """Crée ou récupère de façon idempotente les 4 sources officielles."""
    sources = {}
    for spec in SOURCES_INITIALES:
        obj, _ = SourceMarche.objects.get_or_create(
            code=spec["code"],
            defaults={k: v for k, v in spec.items() if k != "code"},
        )
        sources[obj.code] = obj
    return sources


def _nettoyer_texte(brut: str, max_len: int = 400) -> str:
    if not brut:
        return ""
    propre = html.unescape(strip_tags(str(brut)))
    propre = " ".join(propre.split())
    if max_len and len(propre) > max_len:
        return propre[: max_len - 1].rstrip() + "…"
    return propre


def _fetch_json(url: str, timeout: int = 20):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _mapper_type_dgcmp(categories) -> str:
    cats = set(categories or [])
    if 128 in cats:
        return "aao_intl"
    if 127 in cats:
        return "aao_restreint"
    if 126 in cats:
        return "ami"
    if 119 in cats or 120 in cats:
        return "attribution"
    if 121 in cats:
        return "plan_passation"
    if 1 in cats or 83 in cats:
        return "aao"
    return "autre"


def importer_depuis_dgcmp_json(donnees, source: SourceMarche) -> tuple[int, int]:
    """Importe une liste d'articles WordPress DGCMP (fonction pure, sans réseau)."""
    if not isinstance(donnees, list):
        raise ValueError("Réponse DGCMP inattendue (liste attendue).")
    crees = 0
    mis_a_jour = 0
    for item in donnees:
        if not isinstance(item, dict):
            continue
        post_id = item.get("id")
        lien = (item.get("link") or "").strip()
        if not post_id or not lien.startswith(f"{DGCMP_BASE}/"):
            continue

        titre_brut = item.get("title", {})
        if isinstance(titre_brut, dict):
            titre_brut = titre_brut.get("rendered", "")
        titre = _nettoyer_texte(titre_brut, 350)
        if not titre:
            continue

        extrait_brut = item.get("excerpt", {})
        if isinstance(extrait_brut, dict):
            extrait_brut = extrait_brut.get("rendered", "")
        resume = _nettoyer_texte(extrait_brut, 600)

        date_str = str(item.get("date") or "")[:10]
        try:
            date_pub = date.fromisoformat(date_str)
        except ValueError:
            date_pub = timezone.localdate()

        type_avis = _mapper_type_dgcmp(item.get("categories"))
        _, cree = AvisMarche.objects.update_or_create(
            source=source,
            identifiant_externe=f"dgcmp-{post_id}",
            defaults={
                "titre": titre,
                "resume": resume,
                "type_avis": type_avis,
                "categorie_marche": "non_precise",
                "autorite_contractante": "DGCMP Guinée",
                "pays": "GIN",
                "date_publication": date_pub,
                "url_officielle": lien[:600],
                "langue": "fr",
            },
        )
        if cree:
            crees += 1
        else:
            mis_a_jour += 1
    return crees, mis_a_jour


def _mapper_type_worldbank(notice_type: str) -> str:
    txt = (notice_type or "").strip().lower()
    if "contract award" in txt:
        return "attribution"
    if "expression of interest" in txt:
        return "ami"
    if "invitation for bids" in txt:
        return "aao_intl"
    if "general procurement notice" in txt:
        return "plan_passation"
    if "request for" in txt:
        return "aao"
    return "autre"


def _parser_date_wb(valeur: str | None) -> date | None:
    if not valeur:
        return None
    s = str(valeur).strip()
    if not s:
        return None
    for fmt in ("%d-%b-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:11] if fmt == "%d-%b-%Y" else s[:10], fmt).date()
        except ValueError:
            continue
    return None


def importer_depuis_worldbank_json(payload, source: SourceMarche) -> tuple[int, int]:
    """Importe une réponse Procurement Notices API v2 de la Banque Mondiale (sans réseau)."""
    if not isinstance(payload, dict) or not isinstance(payload.get("procnotices"), list):
        raise ValueError("Réponse Banque Mondiale inattendue ('procnotices' manquant).")
    crees = 0
    mis_a_jour = 0
    for item in payload["procnotices"]:
        if not isinstance(item, dict):
            continue
        notice_id = (item.get("id") or "").strip()
        if not notice_id:
            continue

        type_avis = _mapper_type_worldbank(item.get("notice_type") or "")
        desc = _nettoyer_texte(item.get("bid_description") or "", 350)
        projet = _nettoyer_texte(item.get("project_name") or "", 220)
        titre = desc or projet or f"Avis Banque Mondiale {notice_id}"

        ref = _nettoyer_texte(item.get("bid_reference_no") or "", 160)
        methode = _nettoyer_texte(
            item.get("procurement_method_name") or item.get("procurement_method_code") or "", 80
        )
        groupe = str(item.get("procurement_group") or "").strip().upper()
        categorie = _WB_GROUPES.get(groupe, "non_precise")

        date_pub = (
            _parser_date_wb(item.get("noticedate"))
            or _parser_date_wb(item.get("submission_date"))
            or timezone.localdate()
        )
        date_cloture = None
        if type_avis != "attribution":
            date_cloture = _parser_date_wb(item.get("submission_date"))

        lang_raw = (item.get("notice_lang_name") or "").strip().lower()
        langue = "en" if "english" in lang_raw else "fr"

        resume_parts = []
        if projet:
            resume_parts.append(f"Projet : {projet}")
        if item.get("notice_type"):
            resume_parts.append(f"Type : {_nettoyer_texte(item['notice_type'], 80)}")
        resume = " · ".join(resume_parts)

        url_off = f"{WORLDBANK_DETAIL_BASE}{urllib.parse.quote(notice_id, safe='')}"
        _, cree = AvisMarche.objects.update_or_create(
            source=source,
            identifiant_externe=notice_id,
            defaults={
                "reference": ref,
                "titre": titre,
                "resume": resume,
                "type_avis": type_avis,
                "categorie_marche": categorie,
                "autorite_contractante": projet,
                "pays": "GIN",
                "methode": methode,
                "date_publication": date_pub,
                "date_cloture": date_cloture,
                "url_officielle": url_off,
                "langue": langue,
            },
        )
        if cree:
            crees += 1
        else:
            mis_a_jour += 1
    return crees, mis_a_jour


def collecter_dgcmp(limite: int = 40) -> tuple[int, int]:
    source = initialiser_sources_marches()["dgcmp-guinee"]
    if not source.actif:
        return 0, 0
    lim = max(1, min(100, int(limite)))
    url = (
        f"{DGCMP_BASE}/wp-json/wp/v2/posts"
        f"?categories=1,83,126,127,128,119,120,121"
        f"&per_page={lim}&_fields=id,date,link,title,excerpt,categories"
    )
    donnees = _fetch_json(url)
    return importer_depuis_dgcmp_json(donnees, source)


def collecter_banque_mondiale(pays: str = "GN", limite: int = 40) -> tuple[int, int]:
    source = initialiser_sources_marches()["worldbank-gn"]
    if not source.actif:
        return 0, 0
    lim = max(1, min(100, int(limite)))
    params = urllib.parse.urlencode(
        {
            "format": "json",
            "project_ctry_code": pays,
            "rows": lim,
            "srt": "noticedate desc",
        }
    )
    payload = _fetch_json(f"{WORLDBANK_API_BASE}?{params}")
    return importer_depuis_worldbank_json(payload, source)


def collecter_tout(source_filtre: str = "toutes", limite: int = 40) -> dict:
    """Exécute les collecteurs actifs sans jamais lever d'exception fatale."""
    sources = initialiser_sources_marches()
    collecteurs = []
    if source_filtre in ("toutes", "dgcmp"):
        collecteurs.append(("dgcmp-guinee", lambda: collecter_dgcmp(limite=limite)))
    if source_filtre in ("toutes", "worldbank"):
        collecteurs.append(("worldbank-gn", lambda: collecter_banque_mondiale(pays="GN", limite=limite)))

    bilan = {"crees": 0, "mis_a_jour": 0, "sources": {}, "erreurs": {}}
    maintenant = timezone.now()
    for code, fn in collecteurs:
        src = sources[code]
        if not src.actif:
            bilan["sources"][code] = {"statut": "inactive", "crees": 0, "mis_a_jour": 0}
            continue
        try:
            crees, maj = fn()
            src.derniere_collecte = maintenant
            src.derniere_erreur = ""
            src.save(update_fields=["derniere_collecte", "derniere_erreur"])
            bilan["crees"] += crees
            bilan["mis_a_jour"] += maj
            bilan["sources"][code] = {"statut": "ok", "crees": crees, "mis_a_jour": maj}
        except Exception as exc:
            msg = str(exc)[:235]
            log.warning("marches.collecteurs : échec sur %s : %s", code, msg)
            src.derniere_collecte = maintenant
            src.derniere_erreur = msg
            src.save(update_fields=["derniere_collecte", "derniere_erreur"])
            bilan["erreurs"][code] = msg
            bilan["sources"][code] = {"statut": "erreur", "erreur": msg}
    return bilan
