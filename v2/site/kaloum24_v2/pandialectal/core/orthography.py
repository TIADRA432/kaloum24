"""Orthographe, normalisation Unicode NFC et diagnostic à 4 niveaux pour les langues peules.

Respecte strictement la spécification §3.2 et Livrable 4.E :
1. Conservation intégrale de la graphie originale en base.
2. Normalisation technique Unicode NFC + unification de l'apostrophe glottale (').
3. Recherche tolérante aux variantes de clavier sans jamais écraser la forme canonique.
4. Distinction entre exactitude canonique, variante orthographique documentée,
   quasi-réussite au 1er essai (omission de crochet/longueur/géminée hors paire minimale ciblée)
   et erreur linguistique caractérisée.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

HOOKED_LETTERS = ("ɓ", "ɗ", "ŋ", "ñ", "ƴ", "Ɓ", "Ɗ", "Ŋ", "Ñ", "Ƴ")

_APOSTROPHES_TABLE = str.maketrans({
    "’": "'",
    "‘": "'",
    "ʼ": "'",
    "`": "'",
    "ˈ": "'",
    "´": "'",
})

_HOOK_FOLD_TABLE = str.maketrans({
    "ɓ": "b",
    "ɗ": "d",
    "ƴ": "y",
    "ŋ": "ng",
    "ñ": "ny",
})

_TERMINAL_PUNCT_RE = re.compile(r"[.!?…]+$")
_MULTI_SPACE_RE = re.compile(r"\s+")
_SEARCH_STRIP_RE = re.compile(r"[^a-z0-9 ]+")
_DOUBLE_VOWEL_RE = re.compile(r"([aeiou])\1+", flags=re.IGNORECASE)
_GEMINATE_CONS_RE = re.compile(r"([bcdfghjklmnpqrstvwxyzɓɗŋñƴ])\1+", flags=re.IGNORECASE)


def normaliser_pulaar(texte: str | None) -> str:
    """Normalise techniquement une chaîne Pulaar en Unicode NFC sans altérer aucun phonème."""
    if not texte:
        return ""
    nfc = unicodedata.normalize("NFC", str(texte)).translate(_APOSTROPHES_TABLE)
    return _MULTI_SPACE_RE.sub(" ", nfc).strip()


def _forme_comparable(texte: str) -> str:
    """Normalise pour la comparaison pédagogique (casse et ponctuation finale neutres,
    apostrophe glottale interne et crochets intégralement préservés)."""
    propre = normaliser_pulaar(texte)
    propre = _TERMINAL_PUNCT_RE.sub("", propre).strip()
    return propre.lower()


def cle_recherche_tolerante(texte: str | None) -> str:
    """Clé d'indexation tolérante aux claviers dépourvus de crochets ou d'accents.
    Ne remplace JAMAIS la forme canonique stockée."""
    base = _forme_comparable(texte or "").translate(_HOOK_FOLD_TABLE)
    nfd = unicodedata.normalize("NFD", base)
    sans_diacritiques = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    sans_ponct = _SEARCH_STRIP_RE.sub(" ", sans_diacritiques.replace("'", ""))
    return _MULTI_SPACE_RE.sub(" ", sans_ponct).strip()


def _replier_crochets(texte_cmp: str) -> str:
    return texte_cmp.translate(_HOOK_FOLD_TABLE)


def _replier_longueurs_vocaliques(texte_cmp: str) -> str:
    return _DOUBLE_VOWEL_RE.sub(r"\1", texte_cmp)


def _replier_geminees(texte_cmp: str) -> str:
    return _GEMINATE_CONS_RE.sub(r"\1", texte_cmp)


def evaluer_saisie_pulaar(
    saisie: str,
    attendu: str,
    variantes: list[dict[str, Any]] | None = None,
    cible_phonologique: str | None = None,
    numero_essai: int = 1,
) -> dict[str, Any]:
    """Évalue une saisie écrite selon l'algorithme à 4 niveaux :
    - EXACT : graphie canonique exacte de la variété étudiée
    - ORTHO_VARIANT : variante orthographique documentée acceptée sans pénalité
    - NEAR_MISS : quasi-réussite au 1er essai (invite d'autocorrection immédiate)
    - LINGUISTIC_ERROR : erreur linguistique ou confusion de paire minimale ciblée
    """
    saisie_norm = normaliser_pulaar(saisie)
    attendu_norm = normaliser_pulaar(attendu)
    s_cmp = _forme_comparable(saisie_norm)
    a_cmp = _forme_comparable(attendu_norm)

    if not s_cmp:
        return {
            "outcome": "LINGUISTIC_ERROR",
            "is_accepted": False,
            "score": 0.0,
            "normalized_input": saisie_norm,
            "expected_canonical": attendu_norm,
            "error_category": "lexical_confusion",
            "variant_kind": None,
            "guidance": "Saisie vide.",
        }

    # Niveau A — Correspondance canonique exacte
    if s_cmp == a_cmp:
        return {
            "outcome": "EXACT",
            "is_accepted": True,
            "score": 1.0,
            "normalized_input": saisie_norm,
            "expected_canonical": attendu_norm,
            "error_category": None,
            "variant_kind": None,
            "guidance": "",
        }

    # Niveau B — Variante orthographique ou dialectale documentée
    for var in variantes or ():
        v_cmp = _forme_comparable(var.get("form", ""))
        if v_cmp and s_cmp == v_cmp:
            acceptee = bool(var.get("accept_without_penalty", True))
            note = var.get("guidance") or (
                f"Variante reconnue ; la graphie canonique ici est « {attendu_norm} »."
            )
            if acceptee:
                return {
                    "outcome": "ORTHO_VARIANT",
                    "is_accepted": True,
                    "score": 1.0,
                    "normalized_input": saisie_norm,
                    "expected_canonical": attendu_norm,
                    "error_category": None,
                    "variant_kind": var.get("kind", "documented_variant"),
                    "guidance": note,
                }
            # Variante d'un autre dialecte non acceptée comme graphie cible (ex. ndiyan en fuc)
            if numero_essai == 1 and cible_phonologique != "dialect_contrast":
                return {
                    "outcome": "NEAR_MISS",
                    "is_accepted": False,
                    "score": 0.0,
                    "normalized_input": saisie_norm,
                    "expected_canonical": attendu_norm,
                    "error_category": "lexical_confusion",
                    "variant_kind": var.get("kind", "cross_dialect_cognate"),
                    "guidance": note,
                }
            return {
                "outcome": "LINGUISTIC_ERROR",
                "is_accepted": False,
                "score": 0.0,
                "normalized_input": saisie_norm,
                "expected_canonical": attendu_norm,
                "error_category": "lexical_confusion",
                "variant_kind": var.get("kind", "cross_dialect_cognate"),
                "guidance": note,
            }

    # Niveau C / D — Diagnostic phonologique et morphologique fin
    if _replier_crochets(s_cmp) == _replier_crochets(a_cmp):
        if numero_essai == 1 and cible_phonologique != "hooked_consonant":
            return {
                "outcome": "NEAR_MISS",
                "is_accepted": False,
                "score": 0.0,
                "normalized_input": saisie_norm,
                "expected_canonical": attendu_norm,
                "error_category": "hooked_consonant",
                "variant_kind": None,
                "guidance": "Presque ! Vérifie les consonnes spécifiques du Pulaar (ɓ, ɗ, ŋ, ñ, ƴ).",
            }
        return {
            "outcome": "LINGUISTIC_ERROR",
            "is_accepted": False,
            "score": 0.0,
            "normalized_input": saisie_norm,
            "expected_canonical": attendu_norm,
            "error_category": "hooked_consonant",
            "variant_kind": None,
            "guidance": f"Attention à la distinction des consonnes à crochet : « {attendu_norm} ».",
        }

    if _replier_longueurs_vocaliques(s_cmp) == _replier_longueurs_vocaliques(a_cmp):
        if numero_essai == 1 and cible_phonologique != "vowel_length":
            return {
                "outcome": "NEAR_MISS",
                "is_accepted": False,
                "score": 0.0,
                "normalized_input": saisie_norm,
                "expected_canonical": attendu_norm,
                "error_category": "vowel_length",
                "variant_kind": None,
                "guidance": "Presque ! Vérifie la longueur des voyelles (brève vs double : aa, ee, ii, oo, uu).",
            }
        return {
            "outcome": "LINGUISTIC_ERROR",
            "is_accepted": False,
            "score": 0.0,
            "normalized_input": saisie_norm,
            "expected_canonical": attendu_norm,
            "error_category": "vowel_length",
            "variant_kind": None,
            "guidance": f"En Pulaar, la longueur vocalique change le sens : « {attendu_norm} ».",
        }

    if _replier_geminees(s_cmp) == _replier_geminees(a_cmp):
        if numero_essai == 1 and cible_phonologique != "gemination":
            return {
                "outcome": "NEAR_MISS",
                "is_accepted": False,
                "score": 0.0,
                "normalized_input": saisie_norm,
                "expected_canonical": attendu_norm,
                "error_category": "gemination",
                "variant_kind": None,
                "guidance": "Presque ! Vérifie la consonne géminée (doublée).",
            }
        return {
            "outcome": "LINGUISTIC_ERROR",
            "is_accepted": False,
            "score": 0.0,
            "normalized_input": saisie_norm,
            "expected_canonical": attendu_norm,
            "error_category": "gemination",
            "variant_kind": None,
            "guidance": f"Attention à la gémination consonantique : « {attendu_norm} ».",
        }

    # Niveau D — Erreur morphosyntaxique ou lexicale
    s_tokens = s_cmp.split(" ")
    a_tokens = a_cmp.split(" ")
    error_cat = "lexical_confusion"
    if len(s_tokens) == len(a_tokens) and len(a_tokens) >= 2:
        if s_tokens[0] == a_tokens[0] and s_tokens[1:] != a_tokens[1:]:
            error_cat = "noun_class_agreement"
        elif s_tokens[1:] == a_tokens[1:] and s_tokens[0][:2] != a_tokens[0][:2]:
            error_cat = "initial_mutation"

    return {
        "outcome": "LINGUISTIC_ERROR",
        "is_accepted": False,
        "score": 0.0,
        "normalized_input": saisie_norm,
        "expected_canonical": attendu_norm,
        "error_category": error_cat,
        "variant_kind": None,
        "guidance": f"Forme attendue : « {attendu_norm} ».",
    }
