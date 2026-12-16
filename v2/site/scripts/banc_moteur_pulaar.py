#!/usr/bin/env python3
"""Banc d'essai du moteur pulaar (cours Kaloum24), sans Django ni base.

Usage : python3 banc_moteur_pulaar.py seed_diallo_1992.json

Compare deux versions des règles aux formes citées par le dossier et par le seed :
  - « lettre »  : §4.3 du dossier, appliqué tel qu'il est écrit ;
  - « amendé »  : les mêmes règles + 3 conditions (A2 et A3 À VÉRIFIER dans la thèse, chap. IV.3 et V) :
      A1  la voyelle qui suit immédiatement la racine ne tombe pas. CONFIRMÉ chez Oumar Bah :
          arata, ɓurata, welataa ; mais battintaa, teddintaa, winndirtee après un suffixe. Le causatif
          est -in- après ɓil- et -n- après wel- : à noter racine par racine ;
      A2  la négation aa s'abrège devant noo (ɓil-aa-noo-i -> ɓilanooki) ;
      A3  ordre : attraction consonantique d'abord, abrègement des voix et u externe ensuite.
Choix du banc, absent du dossier : i est inséré si la base finit par deux consonnes, ou si la
contrainte de sonorité (thèse, p. 9) est violée.
"""
import json
import re
import sys

SON = {v: 8 for v in "aeiou"} | {"w": 7, "y": 6, "r": 5, "l": 4} | {c: 3 for c in "mnñŋ"} \
    | {c: 2 for c in "fsh"} | {c: 1 for c in "pbtdkgcjɓɗƴ'"}
V = set("aeiou")


def epenthese(base, suf):
    if base[-1] in V or suf[0] in V:
        return base + suf
    deux_c = len(base) > 1 and base[-2] not in V
    return base + ("i" if deux_c or SON[base[-1]] <= SON[suf[0]] else "") + suf


def rac(s, protege=-1):
    i = 1
    while i < len(s) - 1:
        a, v, b = s[i - 1], s[i], s[i + 1]
        if i != protege and v in V and a not in V and b not in V and SON[a] > SON[b]:
            avant = s[i - 2] if i >= 2 else None
            apres = s[i + 2] if i + 2 < len(s) else None
            if avant in V and (apres is None or apres in V):      # ni *CCC ni attaque branchante
                s = s[:i] + s[i + 1:]
                continue
        i += 1
    return s


def coda_pg(s):
    return re.sub(r"(?<=[aeiou])t$", "y", s)


def intercale(s, voix):
    c = "l" if voix == "A" else "k"
    return re.sub(r"(aa|oo|ee)\|([aeiou])(?![aeiou])", lambda m: m[1] + c + m[2], s).replace("|", "")


def flechir(racine, ders, flex, voix, amende):
    s = racine
    for d in ders:
        s = epenthese(s, d)
    for f in flex:
        s += ("|" if s[-1] in V and f[0] in V else "") + f
    s = intercale(s, voix)
    if amende:
        s = s.replace("aanoo", "anoo")
    return coda_pg(rac(s, len(racine) if amende else -1))


DOSSIER = [  # forme du dossier, racine, dérivatifs, flexion, voix
    ("ɓiltirta", "ɓil", ["t", "r"], ["at", "a"], "A"), ("welnata", "wel", ["n"], ["at", "a"], "A"),
    ("ɓilintaa", "ɓil", ["in"], ["at", "aa"], "A"), ("fuɗɗitoto", "fuɗɗ", ["t"], ["ot", "o"], "M"),
    ("ɓilay", "ɓil", [], ["at"], "A"), ("ɓilataa", "ɓil", [], ["at", "aa"], "A"),
    ("ɓilotaako", "ɓil", [], ["ot", "aa", "o"], "M"), ("ɓiletaake", "ɓil", [], ["et", "aa", "e"], "P"),
    ("ɓilotono", "ɓil", [], ["ot", "o", "no"], "M"), ("ɓiletenoo", "ɓil", [], ["et", "e", "noo"], "P"),
    ("ɓilaali", "ɓil", [], ["aa", "i"], "A"), ("ɓilaaki", "ɓil", [], ["aa", "i"], "M"),
    ("ɓilaaka", "ɓil", [], ["aa", "a"], "P"), ("ɓilaano", "ɓil", [], ["aa", "no"], "A"),
    ("ɓilanooki", "ɓil", [], ["aa", "noo", "i"], "M"), ("ɓilotanooko", "ɓil", [], ["ot", "aa", "noo", "o"], "M"),
]


def causatif(racine, strategie):
    court = re.sub(r"([aeiou])\1", r"\1", racine)
    return {"EPENTHESIS_I": racine + "in", "GEMIN_SHORTEN": court + court[-1] + "in",
            "HARDEN_GEMIN": court[:-1] + "bbin", "ASSIM_TOTAL": court[:-1] + "nn",
            "ASSIM_BIDIR": court[:-1] + "ññ", "SONORANT_SHORTEN": court + "n"}.get(strategie)


def infinitif(tige, voyelle):
    """A3 : la voyelle de voix est encore longue (ou u pas encore inséré) quand RAC s'applique."""
    return re.sub(r"([aeu])\1gol$", r"\1gol", rac(tige + voyelle * 2 + "gol"))


def cas(seed, amende):
    for e, r, d, f, v in DOSSIER:
        yield "dossier", e, flechir(r, d, f, v, amende)
    par = seed["aspect_paradigm"]
    for p in par.values():
        if p["surface_pg"]:
            yield "paradigme ɓil-", "ɓil" + p["surface_pg"], \
                flechir("ɓil", [], [p.get("underlying", p.get("underlying_pg"))], p["voice"], amende)
    for p in seed["phonemes"]:
        w = p["example_pg"]
        tige, fin = re.fullmatch(r"(.+?)([uae]?gol)", w).groups()
        yield "infinitifs PG", w, infinitif(tige, fin[:-3]) if amende else rac(w)
    racines = {r["root"]: r for r in seed["verb_roots"]}
    aff = {a["code"]: a["morpheme"] for a in seed["derivative_affixes"]}
    for t in seed["test_vectors"]["valid_derivations"]:
        s, ders = t["root"], list(t["derivations"])
        if ders[0] == "CAUS" and (c := causatif(s, racines[s].get("pgpr_strategy"))):
            s, ders = c, ders[1:]
        for d in ders:
            s = epenthese(s, aff[d])
        a = t.get("aspect")
        if a is None:
            fin = {"A": "", "M": "a", "P": "e"}[t["voice"]]
            o = infinitif(s, fin) if amende else rac(s + fin + "gol")
        elif par[a]["underlying"].startswith("("):
            o = rac(s) + ("u" if s[-1] not in V and s[-2] not in V else "")
        else:
            o = coda_pg(rac(s + par[a]["underlying"]))
        yield "vecteurs du seed", t.get("expected_pg", t.get("expected")), o


if __name__ == "__main__":
    seed = json.load(open(sys.argv[1], encoding="utf-8"))
    for nom, am in (("À LA LETTRE", False), ("AMENDÉ (A1+A2+A3)", True)):
        print(f"\n== {nom}")
        bilan = {}
        for groupe, attendu, obtenu in cas(seed, am):
            b = bilan.setdefault(groupe, [0, 0, []])
            b[1] += 1
            b[0] += attendu == obtenu
            if attendu != obtenu:
                b[2].append(f"{attendu} -> {obtenu}")
        for g, (ok, n, ko) in bilan.items():
            print(f"{g:18}{ok:3}/{n:<3}", "; ".join(ko))
        print("total", sum(b[0] for b in bilan.values()), "/", sum(b[1] for b in bilan.values()))
