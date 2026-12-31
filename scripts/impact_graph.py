"""Rapport d'impact d'une PR à partir du graphe Graphify du code. Sans IA, sans dépendance."""
from __future__ import annotations

import argparse
import json
import subprocess
from collections import defaultdict
from pathlib import Path

# Relations « A dépend de B » (source → cible). « contains » et « method » ne sont que de la structure.
DEPENDANCES = {"calls", "indirect_call", "imports", "imports_from", "uses", "inherits", "references", "re_exports"}
MAX_LIGNES = 15


def est_test(chemin: str) -> bool:
    p = Path(chemin)
    return p.name.startswith("test") or "tests" in p.parts


def rapport(graphe: dict, modifies: list[str]) -> str:
    noeuds = {n["id"]: n for n in graphe["nodes"]}
    analyses = {n.get("source_file") for n in noeuds.values()}
    # fichier modifié → fichier dépendant → noms utilisés
    impact = {f: defaultdict(set) for f in modifies if f in analyses}
    for lien in graphe.get("links", graphe.get("edges", [])):
        if lien.get("relation") not in DEPENDANCES:
            continue
        source, cible = noeuds.get(lien["source"]), noeuds.get(lien["target"])
        if not source or not cible:
            continue
        de, vers = source.get("source_file"), cible.get("source_file")
        if vers in impact and de and de != vers:
            impact[vers][de].add(cible.get("label", ""))

    lignes = ["## Rapport d'impact (graphe du code)", ""]
    if not impact:
        lignes.append("Aucun fichier de code analysé n'est modifié.")
    for fichier, dependants in sorted(impact.items(), key=lambda x: -len(x[1])):
        code = sorted((f for f in dependants if not est_test(f)), key=lambda f: -len(dependants[f]))
        tests = sorted(f for f in dependants if est_test(f))
        if est_test(fichier) and not dependants:
            continue
        lignes += [f"### `{fichier}`", f"Utilisé par {len(code)} fichier(s) de code et {len(tests)} fichier(s) de test."]
        for f in code[:MAX_LIGNES]:
            lignes.append(f"- `{f}` : {', '.join(sorted(dependants[f])[:6])}")
        if len(code) > MAX_LIGNES:
            lignes.append(f"- … et {len(code) - MAX_LIGNES} autre(s)")
        if tests:
            lignes.append("Tests reliés : " + ", ".join(f"`{t}`" for t in tests[:MAX_LIGNES]))
        elif not est_test(fichier):
            lignes.append("⚠️ Aucun test relié dans le graphe.")
        lignes.append("")
    hors = [f for f in modifies if f not in analyses]
    if hors:
        lignes += ["", "Non analysés (migrations, statiques, documents, gabarits…) : " + ", ".join(f"`{f}`" for f in hors)]
    lignes += ["", "_Liens déduits du code sans l'exécuter : l'absence d'un lien ne prouve pas l'absence de dépendance._"]
    return "\n".join(lignes) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph", type=Path, required=True)
    parser.add_argument("--base", required=True, help="Commit de base de la PR")
    args = parser.parse_args()
    modifies = subprocess.check_output(["git", "diff", "--name-only", f"{args.base}...HEAD"], text=True).split("\n")
    print(rapport(json.loads(args.graph.read_text(encoding="utf-8")), [f for f in modifies if f]), end="")
