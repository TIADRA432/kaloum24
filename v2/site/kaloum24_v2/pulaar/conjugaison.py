"""Mise en forme des conjugaisons attestées sur la fiche d'un verbe."""
from __future__ import annotations

LIBELLES_TEMPS: dict[str, str] = {
    "accompli_general": "Accompli général",
    "accompli_negatif": "Accompli négatif",
    "accompli_relatif": "Accompli relatif",
    "inaccompli_general": "Inaccompli général",
    "inaccompli_negatif": "Inaccompli négatif",
    "inaccompli_progressif": "Inaccompli progressif",
    "subjonctif": "Subjonctif",
    "imperatif": "Impératif",
    "preterit_accompli": "Prétérit accompli",
    "participe": "Participe",
}

ORDRE_TEMPS: dict[str, int] = {code: idx for idx, code in enumerate(LIBELLES_TEMPS)}
ORDRE_DIALECTES: dict[str, int] = {"fuc": 0, "fuf": 1, "fuh": 2}
ORDRE_VOIX: dict[str, int] = {"active": 0, "middle": 1, "passive": 2}


def libelle_temps(tense: str) -> str:
    """Retourne le libellé lisible d'un code de temps/aspect, ou le texte source inchangé."""
    cle = (tense or "").strip()
    return LIBELLES_TEMPS.get(cle, cle)


def _detail_source(source_nom: str, locator: str, masquer_source: bool) -> str:
    morceaux = []
    if source_nom and not masquer_source:
        morceaux.append(source_nom)
    if locator:
        morceaux.append(locator)
    return ", ".join(morceaux)


def grouper_conjugaisons(conjugations, entry_dialect_id: int | None = None) -> list[dict]:
    """Regroupe les formes conjuguées par parler puis par voix, avec libellés lisibles."""
    lignes = list(conjugations)
    if not lignes:
        return []

    par_dialecte: dict[int | None, dict] = {}
    for idx, c in enumerate(lignes):
        d = c.dialect
        cle_d = d.pk if d else None
        bloc = par_dialecte.get(cle_d)
        if bloc is None:
            bloc = {
                "dialect": d,
                "code": d.code if d else "non-precise",
                "nom": d.name if d else "Parler non précisé",
                "est_nomme": d is not None,
                "items": [],
            }
            par_dialecte[cle_d] = bloc
        bloc["items"].append((idx, c))

    def _tri_dialecte(item):
        cle_d, bloc = item
        d = bloc["dialect"]
        if d is None:
            return (2, 999, "")
        est_entree = 0 if (entry_dialect_id is not None and cle_d == entry_dialect_id) else 1
        return (est_entree, ORDRE_DIALECTES.get(d.code, 50), d.name.casefold())

    groupes_dialectes = sorted(par_dialecte.items(), key=_tri_dialecte)
    resultat: list[dict] = []
    for pos_d, (cle_d, bloc) in enumerate(groupes_dialectes):
        par_voix: dict[int | None, dict] = {}
        for idx, c in bloc["items"]:
            v = c.voice
            cle_v = v.pk if v else None
            vg = par_voix.get(cle_v)
            if vg is None:
                vg = {
                    "voice": v,
                    "voix": v.name_fr if v else "",
                    "voix_ff": v.name_ff if v else "",
                    "items": [],
                }
                par_voix[cle_v] = vg
            vg["items"].append((idx, c))

        def _tri_voix(item):
            _, vg = item
            v = vg["voice"]
            if v is None:
                return (1, 999, "")
            return (0, ORDRE_VOIX.get(v.code, 50), v.name_fr.casefold())

        voix_groupes = []
        for _, vg in sorted(par_voix.items(), key=_tri_voix):
            items_tries = sorted(
                vg["items"],
                key=lambda x: (ORDRE_TEMPS.get((x[1].tense or "").strip(), len(ORDRE_TEMPS)), x[0]),
            )
            sources = list(dict.fromkeys(
                c.source.name for _, c in items_tries if c.source_id and c.source.name
            ))
            source_unique = sources[0] if len(sources) == 1 else ""
            lignes_table = []
            for _, c in items_tries:
                src_nom = c.source.name if c.source_id else ""
                lignes_table.append({
                    "temps": libelle_temps(c.tense),
                    "person": c.person,
                    "form": c.form,
                    "note": c.note,
                    "source_detail": _detail_source(src_nom, c.source_locator, bool(source_unique)),
                })
            voix_groupes.append({
                "voix": vg["voix"],
                "voix_ff": vg["voix_ff"],
                "source_unique": source_unique,
                "lignes": lignes_table,
            })

        resultat.append({
            "code": bloc["code"],
            "nom": bloc["nom"],
            "est_nomme": bloc["est_nomme"],
            "est_defaut": pos_d == 0,
            "voix_groupes": voix_groupes,
        })
    return resultat
