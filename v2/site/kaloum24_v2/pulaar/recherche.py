"""Recherche du dictionnaire : résultats classés, tolérants au clavier.

Ordre (le premier rang où un mot est trouvé est conservé) :
1 mot exact (lemme) · 2 traduction exacte (français, anglais…) ·
3 mot qui commence par la saisie · 4 mot qui la contient ·
5 forme variante · 6 traduction contenant la saisie ·
7 texte d'une définition · 8 texte ou traduction d'un exemple.
Quand `portee="lemme"`, seuls les rangs liés au mot vedette et ses formes (1, 3, 4, 5)
sont fouillés.
"""
from django.db.models import Q

from .slug import cle_recherche

PORTEES = ("tout", "lemme")
RAISONS = {
    1: "mot exact",
    2: "traduction exacte",
    3: "commence par",
    4: "contient",
    5: "autre forme (pluriel, variante…)",
    6: "dans une traduction",
    7: "dans une définition",
    8: "dans un exemple",
}
PLAFOND_TEXTE = 300  # au plus 300 entrées par rang de recherche plein texte


def chercher(base, q, portee="tout"):
    """Renvoie [(id, rang)] sans doublon, dans l'ordre d'affichage. `base` : queryset d'entrées visibles."""
    q_propre = (q or "").strip()
    k = cle_recherche(q_propre)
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
    if inclure_contenu and len(q_propre) >= 2:
        ajouter(base.filter(translations__term__iexact=q_propre), 2, PLAFOND_TEXTE)
    ajouter(base.filter(search_key__startswith=k).exclude(search_key=k), 3)
    if len(k) >= 2:
        ajouter(base.filter(search_key__contains=k), 4)
        ajouter(base.filter(variants__search_key__contains=k), 5)
    if inclure_contenu and len(q_propre) >= 2:
        ajouter(base.filter(translations__term__icontains=q_propre), 6, PLAFOND_TEXTE)
    if inclure_contenu and len(k) >= 3:
        ajouter(base.filter(senses__text_key__contains=k), 7, PLAFOND_TEXTE)
        ajouter(
            base.filter(Q(examples__text__icontains=q_propre) | Q(examples__translation__icontains=q_propre)),
            8,
            PLAFOND_TEXTE,
        )
    ordre.sort(key=lambda t: t[1])  # tri stable : l'ordre alphabétique de chaque rang est conservé
    return ordre
