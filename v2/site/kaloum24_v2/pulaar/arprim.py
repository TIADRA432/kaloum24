"""Conversion et pré-mappage du dictionnaire ARPRIM (CC BY 4.0) vers le format d'import v7.

Aucune donnée ARPRIM n'est stockée dans ce module ; il lit un flux JSONL fourni
à la demande (fichier local ou URL Hugging Face), respecte D1/D2 (traductions
françaises/anglaises/arabes dans `translations`, jamais dans `senses`), utilise
`cle_recherche()` du dépôt pour le rapprochement, et rattache chaque entrée à
l'un des domaines canoniques existants via les 16 catégories d'ARPRIM.
"""
from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter, defaultdict

from .slug import cle_recherche

ARPRIM_URL_DEFAUT = (
    "https://huggingface.co/datasets/ARPRIM/Pulaar_Dictionary/resolve/main/"
    "ARPRIM_dictionnaire_2026-12-15.jsonl"
)

ARPRIM_SOURCE_DEFAUT = {
    "name": "ARPRIM — Dictionnaire terminologique français ⇄ pulaar (Hugging Face)",
    "url": "https://huggingface.co/datasets/ARPRIM/Pulaar_Dictionary",
    "license": "CC BY 4.0 — attribution obligatoire (confirmé par l'ARPRIM)",
    "method": "reference",
    "rights_note": "ARPRIM Saggitorde (CC BY 4.0) — attribution obligatoire.",
}

# Correspondance explicite des 16 slugs ARPRIM vers les domaines canoniques
# (`pulaar_pulaardomain`). Les catégories fourre-tout restent à None (NULL).
ARPRIM_VERS_DOMAINE: dict[str, str | None] = {
    "informatique": "Ordinateer",
    "biologie_sante": "Cellal",
    "mathematiques": "Hiisa",
    "politique_droit": "Laamu",
    "electricite_physique": "Ganndal",
    "banque_finances": "Faggudu",
    "histoire_geographie": "Taariika",
    "elevage_nature": "Ngaynaaka",
    "associations_organisations": "Renndo",
    "securite_defense": "Hare",
    "adjectifs_etats_emotions": "Ɓernde",
    "pedagogie": "Jannde",
    "couleurs_nature": "Mbaadi",
    "sante_mentale_psychiatrie": "Hakkille",
    "general_encyclopedique": None,
    "autres": None,
}

# Affinements ciblés à l'intérieur de catégories mixtes ARPRIM (sur gloses fr/en).
SOUS_REGLES_ARPRIM: dict[str, list[tuple[re.Pattern[str], str]]] = {
    "politique_droit": [
        (re.compile(r"\b(droit|loi|lois|justice|tribunal|juge|juridique|constitution|contrat|peine|amende|law|court)\b", re.I), "Sariya"),
    ],
    "biologie_sante": [
        (re.compile(r"\b(maladie|fièvre|infection|virus|bactérie|symptôme|épidémie|diabète|cancer|paludisme|toux|douleur|disease|illness)\b", re.I), "Ñawu"),
        (re.compile(r"\b(anatomie|organe|cerveau|cœur|poumon|foie|rein|os|muscle|sang|peau|corps|body)\b", re.I), "Ɓanndu"),
    ],
    "elevage_nature": [
        (re.compile(r"\b(arbre|plante|fleur|herbe|forêt|feuille|racine|graine|botanique|savane|tree|plant|forest)\b", re.I), "Leɗɗe"),
    ],
    "banque_finances": [
        (re.compile(r"\b(commerce|marché|vente|achat|prix|client|facture|négoce|boutique|market|trade|price)\b", re.I), "Njulaagu"),
    ],
    "histoire_geographie": [
        (re.compile(r"\b(géographie|pays|ville|région|fleuve|rivière|montagne|carte|continent|océan|mer|climat|sol|geography|river|country)\b", re.I), "Leydi"),
    ],
}

_LANGUES_CHAMPS = (
    ("fra", ("fr", "francais")),
    ("eng", ("en", "anglais")),
    ("ara", ("ar", "arabe")),
)


def _texte(valeur) -> str:
    if valeur is None:
        return ""
    return unicodedata.normalize("NFC", str(valeur)).strip()


def mapper_domaine_arprim(domaine_arprim: str, texte_glose: str = "") -> str | None:
    """Retourne le nom canonique `PulaarDomain` pour un slug ARPRIM, ou None."""
    cle = _texte(domaine_arprim).casefold()
    if not cle or cle not in ARPRIM_VERS_DOMAINE:
        return None
    for motif, cible in SOUS_REGLES_ARPRIM.get(cle, ()):
        if motif.search(texte_glose):
            return cible
    return ARPRIM_VERS_DOMAINE[cle]


def extraire_formes_pu(valeur) -> list[str]:
    """Découpe les formes multiples séparées par `/`, `,` ou `;` hors parenthèses.

    Ne découpe jamais à l'intérieur des parenthèses ni des fractions numériques (`1/1000`).
    """
    brut = _texte(valeur)
    if not brut:
        return []
    morceaux: list[str] = []
    courant: list[str] = []
    profondeur = 0
    n = len(brut)
    for i, ch in enumerate(brut):
        if ch == "(":
            profondeur += 1
        elif ch == ")" and profondeur > 0:
            profondeur -= 1
        if profondeur == 0 and ch in (",", ";", "/"):
            precedent = brut[i - 1] if i > 0 else ""
            suivant = brut[i + 1] if i + 1 < n else ""
            if ch == "/" and precedent.isdigit() and suivant.isdigit():
                courant.append(ch)
                continue
            morceau = "".join(courant).strip(" \t/")
            if morceau:
                morceaux.append(morceau)
            courant = []
            continue
        courant.append(ch)
    dernier = "".join(courant).strip(" \t/")
    if dernier:
        morceaux.append(dernier)
    return list(dict.fromkeys(morceaux))


def convertir_lignes_arprim(
    lignes,
    dialect_code: str = "fuc",
    pos_code: str = "a-preciser",
    source_meta: dict | None = None,
) -> tuple[dict, dict]:
    """Convertit des lignes JSONL (ou dicts) ARPRIM en lot JSON compatible `importer.py`.

    Fusionne les doublons exacts sur `lemme.casefold()` pour éviter la création
    de faux homonymes quand un même mot apparaît dans plusieurs domaines ou gloses.
    Retourne `(lot_data, rapport)`.
    """
    groupes: dict[str, dict] = {}
    stats = {
        "lignes_total": 0,
        "lignes_ignorees": 0,
        "coercitions_non_str": 0,
        "arprim_domaines": Counter(),
        "domaines_mappes": Counter(),
        "sans_domaine": 0,
        "entrees_uniques": 0,
        "entrees_multi_domaines": 0,
    }

    for idx, ligne in enumerate(lignes, 1):
        if isinstance(ligne, str):
            if not ligne.strip():
                continue
            row = json.loads(ligne)
        elif isinstance(ligne, dict):
            row = ligne
        else:
            raise ValueError(f"Ligne {idx} inattendue : {type(ligne).__name__}")

        stats["lignes_total"] += 1
        for k in ("pu", "puAlt", "pulaar", "pulaar_alt", "fr", "francais", "en", "anglais", "ar", "arabe"):
            if row.get(k) is not None and not isinstance(row.get(k), str):
                stats["coercitions_non_str"] += 1

        formes_pu = extraire_formes_pu(row.get("pu") if row.get("pu") is not None else row.get("pulaar"))
        if not formes_pu:
            stats["lignes_ignorees"] += 1
            continue

        traductions_ligne: list[tuple[str, str]] = []
        gloses_pour_domaine: list[str] = []
        for iso3, cles in _LANGUES_CHAMPS:
            for c in cles:
                val = _texte(row.get(c))
                if val:
                    traductions_ligne.append((iso3, val[:300]))
                    gloses_pour_domaine.append(val)
                    break

        if not traductions_ligne:
            stats["lignes_ignorees"] += 1
            continue

        lemme_principal = formes_pu[0][:200]
        cle_fusion = lemme_principal.casefold()
        variantes_ligne = formes_pu[1:] + extraire_formes_pu(
            row.get("puAlt") if row.get("puAlt") is not None else row.get("pulaar_alt")
        )

        dom_brut = _texte(row.get("domaine"))
        stats["arprim_domaines"][dom_brut or "(vide)"] += 1
        dom_canon = mapper_domaine_arprim(dom_brut, " ".join(gloses_pour_domaine))

        g = groupes.get(cle_fusion)
        if g is None:
            g = {
                "lemma": lemme_principal,
                "variantes": [],
                "variantes_vues": set(),
                "traductions": [],
                "traductions_vues": set(),
                "domaines": Counter(),
                "ids": [],
            }
            groupes[cle_fusion] = g
        elif lemme_principal.islower() and not g["lemma"].islower():
            # Préfère la forme en minuscules lorsqu'ARPRIM mélange majuscule/minuscule.
            g["lemma"] = lemme_principal

        arprim_id = _texte(row.get("id"))
        if arprim_id and arprim_id not in g["ids"]:
            g["ids"].append(arprim_id)

        for v in variantes_ligne:
            v_clean = v[:200]
            if v_clean and v_clean.casefold() != g["lemma"].casefold() and v_clean.casefold() not in g["variantes_vues"]:
                g["variantes_vues"].add(v_clean.casefold())
                g["variantes"].append(v_clean)

        for lang, term in traductions_ligne:
            cle_t = (lang, term.casefold())
            if cle_t not in g["traductions_vues"]:
                g["traductions_vues"].add(cle_t)
                g["traductions"].append({"language_code": lang, "term": term, "sense_number": 1})

        if dom_canon:
            g["domaines"][dom_canon] += 1

    entries: list[dict] = []
    for ref_idx, g in enumerate(groupes.values(), 1):
        dom_principal = None
        domaines_ordonnes: list[str] = []
        if g["domaines"]:
            domaines_ordonnes = [nom for nom, _ in g["domaines"].most_common()]
            dom_principal = domaines_ordonnes[0]
            stats["domaines_mappes"][dom_principal] += 1
            if len(domaines_ordonnes) > 1:
                stats["entrees_multi_domaines"] += 1
        else:
            stats["sans_domaine"] += 1

        note_usage = f"ID ARPRIM : {', '.join(g['ids'][:5])}" if g["ids"] else ""
        entree = {
            "ref": ref_idx,
            "lemma": g["lemma"],
            "dialect_code": dialect_code,
            "pos_code": pos_code,
            "homonym_index": 1,
            "senses": [],  # D1/D2 : aucune définition française dans PulaarSense
            "translations": g["traductions"],
            "forms": [{"form": v, "kind": "variant"} for v in g["variantes"]],
            "usage_note": note_usage,
        }
        if dom_principal:
            entree["domain"] = dom_principal
            entree["domains"] = domaines_ordonnes
        entries.append(entree)

    stats["entrees_uniques"] = len(entries)
    lot_data = {
        "source": dict(source_meta or ARPRIM_SOURCE_DEFAUT),
        "entries": entries,
    }
    return lot_data, stats


def analyser_correspondances(lot_data: dict) -> dict:
    """Compare en lecture seule un lot ARPRIM aux entrées et domaines déjà en base."""
    from .models import PulaarDomain, PulaarEntry

    existantes_strict: set[tuple[str, str]] = set()
    cles_recherche: defaultdict[str, set[str]] = defaultdict(set)
    for dialect_code, lemma, search_key in PulaarEntry.objects.values_list(
        "dialect__code", "lemma", "search_key"
    ):
        existantes_strict.add((dialect_code, lemma.casefold()))
        cles_recherche[search_key or cle_recherche(lemma)].add(lemma)

    domaines_db = {d.casefold() for d in PulaarDomain.objects.values_list("name", flat=True)}
    domaines_requis = {e["domain"] for e in lot_data.get("entries", []) if e.get("domain")}

    matches_strict = 0
    matches_cle_recherche = 0
    nouvelles = 0
    for e in lot_data.get("entries", []):
        lem = e["lemma"]
        if (e["dialect_code"], lem.casefold()) in existantes_strict:
            matches_strict += 1
        elif cle_recherche(lem) in cles_recherche:
            matches_cle_recherche += 1
        else:
            nouvelles += 1

    return {
        "entrees_lot": len(lot_data.get("entries", [])),
        "matches_strict_meme_dialecte": matches_strict,
        "matches_cle_recherche_tous_dialectes": matches_cle_recherche,
        "nouvelles_entrees": nouvelles,
        "domaines_presents_db": sorted(d for d in domaines_requis if d.casefold() in domaines_db),
        "domaines_absents_db": sorted(d for d in domaines_requis if d.casefold() not in domaines_db),
    }
