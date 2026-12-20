"""Rattachement sûr et explicable de la morphologie verbale (voix, extensions, racines).

Principes :
- Ne devine jamais sans appui attesté : la voix s'appuie sur la source citée ou les
  terminaisons infinitives canoniques ; les extensions et racines s'appuient soit sur une
  citation explicite (`ɗaɗol`, `racine`, `ɓeyditte`, notation `/…-…/`), soit sur une
  décomposition vers un radical verbal déjà attesté dans le dictionnaire.
- Aucun champ déjà renseigné manuellement (`voice`, `root`, `extensions` existants) n'est
  écrasé.
- Chaque `PulaarRoot` créée reçoit obligatoirement une `source` citée.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from django.db import transaction

_VOYELLES = set("aeiou")
_CONSONNES = set("bcdfghjklmnpqrstvwxyzɓɗƴŋñ'")
_TERMINAISONS_INFINITIF = (
    ("aade", "middle"),
    ("aagol", "middle"),
    ("agol", "middle"),
    ("eede", "passive"),
    ("eegol", "passive"),
    ("egol", "passive"),
    ("ugol", "active"),
    ("ude", "active"),
    ("gol", "active"),
    ("de", "active"),
)
_VOIX_PAR_MOT = {
    "baɗoowal": "active",
    "baɗotoowal": "middle",
    "baɗeteewal": "passive",
}
_ALLOMORPHES_EXT = (
    ("ondir", "ondir"),
    ("indir", "ondir"),
    ("ikin", "kin"),
    ("kin", "kin"),
    ("law", "law"),
    ("oy", "oy"),
    ("an", "an"),
    ("ir", "ir"),
    ("or", "ir"),
    ("id", "id"),
    ("it", "t"),
    ("in", "in"),
    ("iɗ", "ɗ"),
    ("t", "t"),
    ("ɗ", "ɗ"),
    ("d", "id"),
    ("n", "in"),
)
_ALLOMORPHES_MAP = dict(_ALLOMORPHES_EXT)

RE_VOIX_EXPLICITE = re.compile(
    r"\b(?:ko\s+baɗal|daande|joofnirde)\s+(baɗoowal|baɗotoowal|baɗeteewal)\b",
    re.I,
)
RE_SLASH_MORPHO = re.compile(r"/([a-zɓɗƴŋñ']{2,}(?:-[a-zɓɗƴŋñ']+){1,5})/", re.I)
RE_RACINE_CITEE = re.compile(
    r"\b(?:ɗaɗol|racine)\s+(?:ɓooyngol\s+|pular\s+)?([a-zɓɗƴŋñ']{2,})-",
    re.I,
)
RE_EXT_CITEE = re.compile(
    r"(?:ɓeyditte|sabaabinoowal|ruttoowal|nafnoowal|kuutorowal|kawtoowal|"
    r"lomtondiroowal|woɗɗinoowal|ñemmboowal|wayloowal|jaawnoowal|\+\s*)"
    r"[^.;\n]{0,35}?-([a-zɗ]+)-",
    re.I,
)
RE_EXT_FINALE_CITEE = re.compile(r"\+\s*-([a-zɗ]+)-(?:gol|agol|egol|de|aade|eede)\b", re.I)
RE_SENS_NOMINAL = re.compile(r"^(?:innde\s+ngonka|nokku\s+ɗo)\b", re.I)
_MOTS_EXCLUS_RACINE = {"aarabuure", "farayseere", "engeleere", "pulaar", "pular", "fulfulde"}


def est_radical_valide(stem: str) -> bool:
    """Vérifie qu'un radical contient au moins 2 lettres, une voyelle et une consonne."""
    return (
        len(stem) >= 2
        and any(c in _VOYELLES for c in stem)
        and any(c in _CONSONNES for c in stem)
    )


def extraire_stem_infinitif(lemma: str, mot_unique_seulement: bool = True) -> tuple[str | None, str | None]:
    """Extrait `(radical_brut, code_voix)` d'un infinitif pulaar, ou `(None, None)`."""
    brut = (lemma or "").strip()
    if not brut:
        return None, None
    if mot_unique_seulement and any(ch.isspace() for ch in brut):
        return None, None
    tete = brut.split()[0].casefold()
    for term, voix in _TERMINAISONS_INFINITIF:
        if tete.endswith(term):
            stem = tete[: -len(term)]
            if est_radical_valide(stem):
                return stem, voix
    return None, None


def deduire_voix_verbe(
    lemma: str,
    etymology: str = "",
    usage_note: str = "",
    a_sens_nominal: bool = False,
    has_noun_class: bool = False,
) -> str | None:
    """Retourne le code de voix (`active`/`middle`/`passive`) ou `None` si incertain."""
    if has_noun_class or a_sens_nominal:
        return None
    for champ in (usage_note, etymology):
        m = RE_VOIX_EXPLICITE.search(champ or "")
        if m:
            return _VOIX_PAR_MOT[m.group(1).casefold()]
    _, voix = extraire_stem_infinitif(lemma, mot_unique_seulement=False)
    return voix


def extraire_citation_morpho(etymology: str = "", usage_note: str = "", stem: str = "") -> tuple[str | None, list[str]]:
    """Extrait `(racine_citee, [marqueurs_extensions])` depuis les notes et l'étymologie."""
    racine = None
    exts: list[str] = []
    textes = (etymology or "", usage_note or "")

    for txt in textes:
        m = RE_SLASH_MORPHO.search(txt)
        if m:
            morceaux = [p.casefold() for p in m.group(1).split("-") if p]
            if len(morceaux) >= 2 and est_radical_valide(morceaux[0]) and morceaux[0] not in _MOTS_EXCLUS_RACINE:
                racine = racine or morceaux[0]
                for seg in morceaux[1:-1]:
                    canon = _ALLOMORPHES_MAP.get(seg)
                    if canon and canon not in exts:
                        exts.append(canon)
        m_rac = RE_RACINE_CITEE.search(txt)
        if m_rac and not racine:
            cand = m_rac.group(1).casefold()
            if est_radical_valide(cand) and cand not in _MOTS_EXCLUS_RACINE:
                racine = cand

    for txt in textes:
        for pat in (RE_EXT_CITEE, RE_EXT_FINALE_CITEE):
            for m in pat.finditer(txt):
                seg = m.group(1).casefold()
                canon = _ALLOMORPHES_MAP.get(seg)
                if not canon:
                    continue
                if stem and seg not in stem and canon not in stem:
                    # Évite d'attribuer une extension mentionnée à titre de comparaison (ex. « boygira » sur « boygugol »).
                    continue
                if canon not in exts:
                    exts.append(canon)

    return racine, exts


def decomposer_extensions_sur_bases(
    stem: str,
    base_stems: set[str],
    is_loan: bool = False,
    profondeur_max: int = 3,
) -> tuple[str | None, list[str]]:
    """Décompose `stem` vers un radical existant dans `base_stems` via 1..3 extensions."""
    if not stem or is_loan:
        return None, []

    meilleur: tuple[str, list[str]] | None = None

    def _explorer(courant: str, chaine: list[str], profondeur: int):
        nonlocal meilleur
        if profondeur > profondeur_max:
            return
        for suf, canon in _ALLOMORPHES_EXT:
            if not courant.endswith(suf):
                continue
            reste = courant[: -len(suf)]
            if not est_radical_valide(reste):
                continue
            if len(suf) == 1 and (reste[-1] == suf or (suf == "d" and reste.endswith("nd"))):
                continue
            nouvelle_chaine = [canon] + chaine
            if reste in base_stems and reste != stem:
                if meilleur is None or (len(reste), -len(nouvelle_chaine)) < (len(meilleur[0]), -len(meilleur[1])):
                    meilleur = (reste, nouvelle_chaine)
            _explorer(reste, nouvelle_chaine, profondeur + 1)

    _explorer(stem, [], 1)
    if meilleur is None:
        return None, []
    dedup = list(dict.fromkeys(meilleur[1]))
    return meilleur[0], dedup


def analyser_entree_verbe(
    *,
    lemma: str,
    etymology: str = "",
    usage_note: str = "",
    a_sens_nominal: bool = False,
    has_noun_class: bool = False,
    is_loan: bool = False,
    base_stems: set[str] | None = None,
) -> dict:
    """Analyse morphologique d'une entrée verbale (lecture seule, sans écriture en base)."""
    voix = deduire_voix_verbe(
        lemma=lemma,
        etymology=etymology,
        usage_note=usage_note,
        a_sens_nominal=a_sens_nominal,
        has_noun_class=has_noun_class,
    )
    if a_sens_nominal or has_noun_class:
        return {"voice_code": None, "root_form": None, "root_cited": False, "extensions": []}

    stem, _ = extraire_stem_infinitif(lemma, mot_unique_seulement=True)
    racine_citee, exts_citees = extraire_citation_morpho(etymology=etymology, usage_note=usage_note, stem=stem or "")

    racine_decomp, exts_decomp = (None, [])
    if stem and base_stems:
        racine_decomp, exts_decomp = decomposer_extensions_sur_bases(stem, base_stems, is_loan=is_loan)

    racine = racine_citee or racine_decomp or stem
    racine_est_citee = bool(racine_citee)
    extensions = list(dict.fromkeys(exts_citees + exts_decomp))

    return {
        "voice_code": voix,
        "root_form": racine,
        "root_cited": racine_est_citee,
        "extensions": extensions,
    }


def rattacher_morphologie_verbes(dry_run: bool = True) -> dict:
    """Rattache `voice`, `extensions` et `root` aux entrées verbales existantes sans écrasement."""
    from .models import PulaarEntry, PulaarRoot, PulaarVerbalExtension, PulaarVoice

    voix_par_code = {v.code: v for v in PulaarVoice.objects.all()}
    ext_par_code = {x.marqueur_propre: x for x in PulaarVerbalExtension.objects.all()}

    verbes = list(
        PulaarEntry.objects.filter(pos__code="verbe")
        .select_related("dialect", "source", "voice", "root")
        .prefetch_related("extensions", "senses")
    )

    base_stems: set[str] = set()
    sens_nominaux_ids: set[int] = set()
    for e in verbes:
        a_nom = any(RE_SENS_NOMINAL.match((s.text or "").strip()) for s in e.senses.all())
        if a_nom:
            sens_nominaux_ids.add(e.pk)
            continue
        stem, _ = extraire_stem_infinitif(e.lemma, mot_unique_seulement=True)
        if stem:
            base_stems.add(stem)

    analyses: dict[int, dict] = {}
    taille_famille = Counter()
    source_racine: dict[tuple[int | None, str], int] = {}

    for e in verbes:
        a_nom = e.pk in sens_nominaux_ids
        est_emprunt = (e.origin == "loan") or ("ñamlaaɗo" in (e.etymology or "").casefold()) or ("emprunt" in (e.etymology or "").casefold())
        res = analyser_entree_verbe(
            lemma=e.lemma,
            etymology=e.etymology,
            usage_note=e.usage_note,
            a_sens_nominal=a_nom,
            has_noun_class=bool(e.noun_class_id),
            is_loan=est_emprunt,
            base_stems=base_stems,
        )
        analyses[e.pk] = res
        rad = res["root_form"]
        if rad:
            taille_famille[rad] += 1
            cle_src = (e.dialect_id, rad)
            if cle_src not in source_racine and e.source_id:
                source_racine[cle_src] = e.source_id

    # Privilégie la source du verbe simple pour les racines créées par famille.
    for e in verbes:
        stem, _ = extraire_stem_infinitif(e.lemma, mot_unique_seulement=True)
        if stem and e.source_id and analyses[e.pk]["root_form"] == stem:
            source_racine[(e.dialect_id, stem)] = e.source_id

    stats = {
        "verbes_total": len(verbes),
        "voix_liees": 0,
        "extensions_liees": 0,
        "verbes_avec_extension": 0,
        "racines_creees": 0,
        "racines_liees": 0,
    }

    racines_existantes = {
        (r.dialect_id, r.form): r for r in PulaarRoot.objects.all()
    }
    a_sauver: list[PulaarEntry] = []
    liens_extensions = []
    Through = PulaarEntry.extensions.through

    for e in verbes:
        res = analyses[e.pk]
        modifie = False

        if e.voice_id is None and res["voice_code"] in voix_par_code:
            e.voice = voix_par_code[res["voice_code"]]
            stats["voix_liees"] += 1
            modifie = True

        rad = res["root_form"]
        if e.root_id is None and rad and (res["root_cited"] or taille_famille[rad] >= 2):
            cle_r = (e.dialect_id, rad)
            r_obj = racines_existantes.get(cle_r)
            if r_obj is None:
                src_id = source_racine.get(cle_r) or e.source_id
                note = (
                    "Racine citée par la source."
                    if res["root_cited"]
                    else "Radical commun attesté par la famille verbale du dictionnaire."
                )
                r_obj = PulaarRoot(
                    form=rad,
                    dialect_id=e.dialect_id,
                    source_id=src_id,
                    note=note,
                )
                if not dry_run:
                    r_obj.save()
                racines_existantes[cle_r] = r_obj
                stats["racines_creees"] += 1
            e.root = r_obj
            stats["racines_liees"] += 1
            modifie = True

        if modifie:
            a_sauver.append(e)

        exts_existantes = {x.marqueur_propre for x in e.extensions.all()}
        ajouts_ext = [
            ext_par_code[m] for m in res["extensions"]
            if m in ext_par_code and m not in exts_existantes
        ]
        if ajouts_ext:
            stats["verbes_avec_extension"] += 1
            stats["extensions_liees"] += len(ajouts_ext)
            for ext_obj in ajouts_ext:
                liens_extensions.append(Through(pulaarentry_id=e.pk, pulaarverbalextension_id=ext_obj.pk))

    if not dry_run:
        with transaction.atomic():
            if a_sauver:
                PulaarEntry.objects.bulk_update(a_sauver, ["voice", "root"], batch_size=500)
            if liens_extensions:
                Through.objects.bulk_create(liens_extensions, ignore_conflicts=True, batch_size=500)

    return stats
