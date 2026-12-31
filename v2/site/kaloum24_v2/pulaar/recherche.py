"""Recherche du dictionnaire : résultats classés, tolérants au clavier.

Ordre (le premier rang où un mot est trouvé est conservé) :
1 mot exact (lemme) · 2 forme variante exacte · 3 traduction exacte (français, anglais…) ·
4 mot qui commence par la saisie · 5 mot qui la contient ·
6 forme variante partielle · 7 traduction contenant la saisie ·
8 texte d'une définition · 9 texte ou traduction d'un exemple.
Quand `portee="lemme"`, seuls les rangs liés au mot vedette et ses formes (1, 2, 4, 5, 6)
sont fouillés.
"""
from django.db.models import Q

from .slug import cle_recherche, cle_traduction

PORTEES = ("tout", "lemme")
RAISONS = {
    1: "mot exact",
    2: "autre forme exacte (pluriel, variante…)",
    3: "traduction exacte",
    4: "commence par",
    5: "contient",
    6: "autre forme (pluriel, variante…)",
    7: "dans une traduction",
    8: "dans une définition",
    9: "dans un exemple",
}
PLAFOND_TEXTE = 300  # au plus 300 entrées par rang de recherche plein texte


def chercher(base, q, portee="tout"):
    """Renvoie [(id, rang)] sans doublon, dans l'ordre d'affichage. `base` : queryset d'entrées visibles."""
    q_propre = (q or "").strip()
    k = cle_recherche(q_propre)
    kt = cle_traduction(q_propre)  # « tete » trouve « tête », « oeil » trouve « œil »
    if not k:
        return []
    inclure_contenu = portee != "lemme"
    vus, ordre = set(), []

    def ajouter(qs, rang, plafond=None, tri="search_key"):
        ids = qs.order_by(tri, "homonym_index").values_list("id", flat=True).distinct()
        for i in (ids[:plafond] if plafond else ids):
            if i not in vus:
                vus.add(i)
                ordre.append((i, rang))

    ajouter(base.filter(search_key=k), 1)
    ajouter(base.filter(variants__search_key=k), 2)
    if inclure_contenu and len(q_propre) >= 2:
        ajouter(base.filter(translations__term_key=kt), 3, PLAFOND_TEXTE)
    ajouter(base.filter(search_key__startswith=k).exclude(search_key=k), 4)
    if len(k) >= 2:
        ajouter(base.filter(search_key__contains=k), 5)
        ajouter(base.filter(variants__search_key__contains=k), 6)
    if inclure_contenu and len(kt) >= 2:
        ajouter(base.filter(translations__term_key__contains=kt), 7, PLAFOND_TEXTE)
    if inclure_contenu and len(k) >= 3:
        ajouter(base.filter(senses__text_key__contains=k), 8, PLAFOND_TEXTE)
        ajouter(
            base.filter(Q(examples__text__icontains=q_propre) | Q(examples__translation__icontains=q_propre)),
            9,
            PLAFOND_TEXTE,
        )
    ordre.sort(key=lambda t: t[1])  # tri stable : l'ordre alphabétique de chaque rang est conservé
    return ordre
