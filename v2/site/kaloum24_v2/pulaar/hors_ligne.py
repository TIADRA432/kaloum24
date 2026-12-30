"""Dictionnaire hors ligne : export compact des fiches PUBLIQUES (texte seul).

Toujours `publiques()`, jamais `visibles_pour()` : ce fichier est copié sur des téléphones,
un compte d'équipe n'y ajoute donc aucune entrée aux droits non établis."""
import gzip
import hashlib
import json
from collections import defaultdict

from django.core.cache import cache
from django.db.models import Count, Max

from .models import (PulaarEntry, PulaarEntryVariant, PulaarExample, PulaarSense, PulaarSource,
                     PulaarTranslation)

FORMAT = 1  # à augmenter si la structure du fichier change
LOT = 2000


def _fiches():
    return PulaarEntry.objects.publiques().sans_renvois()


def _publiable(qs):
    """Écarte un élément dont la source PROPRE n'a pas de droits établis (vide = celle de l'entrée)."""
    interdites = PulaarSource.objects.exclude(rights_status__in=PulaarSource.PUBLIABLES).values("pk")
    return qs.exclude(source__in=interdites)


def version():
    """Change dès qu'une fiche, un sens, une forme, une traduction, un exemple ou un droit change."""
    etat = [FORMAT, PulaarEntry.objects.publiques().aggregate(n=Count("pk"), m=Max("updated_at"))]
    for modele in (PulaarSense, PulaarEntryVariant, PulaarTranslation, PulaarExample):
        etat.append(modele.objects.aggregate(n=Count("pk"), m=Max("pk")))
    etat.append(list(PulaarSource.objects.order_by("pk").values_list("pk", "rights_status", "name", "license")))
    return hashlib.sha1(repr(etat).encode()).hexdigest()[:12]


def _par_entree(qs, *champs):
    groupes = defaultdict(list)
    lignes = qs.filter(entry__in=_fiches()).order_by("entry_id", "sort_order", "pk")
    for ligne in lignes.values_list("entry_id", *champs).iterator(chunk_size=LOT):
        groupes[ligne[0]].append(ligne[1:])
    return groupes


def _definitions(senses, publiables, source_entree):
    """Même ordre que la fiche (PulaarEntry.sens_de_fiche) : la définition standard prend la place
    de celle du livre qu'elle reprend ; le texte du livre suit."""
    par_id = {s[0]: s for s in senses}
    reprises, utilisees = {}, set()
    for pk, texte, origine, source in senses:
        livre = par_id.get(origine)
        if livre and livre[2] is None and origine not in reprises:
            reprises[origine] = (pk, texte)
            utilisees.add(pk)
    textes = []
    for pk, texte, _, source in senses:
        if pk in utilisees:
            continue
        droit = (source or source_entree) in publiables
        if pk in reprises:
            textes.append(reprises[pk][1])
            if droit:
                textes.append(texte)
        elif droit:
            textes.append(texte)
    return textes


def construire():
    sources = {s.pk: s for s in PulaarSource.objects.all()}
    publiables = {pk for pk, s in sources.items() if s.is_publishable}
    senses = _par_entree(PulaarSense.objects.all(), "pk", "text", "origine_id", "source_id")
    formes = _par_entree(PulaarEntryVariant.objects.all(), "form", "kind")
    traductions = _par_entree(_publiable(PulaarTranslation.objects.all()), "language_code", "term")
    exemples = _par_entree(_publiable(PulaarExample.objects.all()), "text", "translation")

    # Un « renvoi » (souvent un pluriel) n'a pas de fiche : il devient une forme de sa cible.
    renvois = (PulaarEntry.objects.publiques().filter(status=PulaarEntry.RENVOI, redirect_to__in=_fiches())
               .values_list("redirect_to_id", "lemma"))
    for cible, lemme in renvois.iterator(chunk_size=LOT):
        if all(f[0] != lemme for f in formes[cible]):
            formes[cible].append((lemme, ""))

    entrees, utilisees = [], set()
    champs = ("pk", "slug", "lemma", "pos__name_fr", "noun_class__marker", "source_id")
    for pk, slug, lemme, nature, classe, source in (_fiches().order_by("lemma", "pk")
                                                    .values_list(*champs).iterator(chunk_size=LOT)):
        utilisees.add(source)
        entrees.append([slug, lemme, nature or "", classe or "", source,
                        _definitions(senses.get(pk, []), publiables, source),
                        formes.get(pk, []), traductions.get(pk, []), exemples.get(pk, [])])
    return {
        "format": FORMAT,
        "sources": {str(pk): [sources[pk].name, sources[pk].license, sources[pk].url] for pk in sorted(utilisees)},
        "entrees": entrees,
    }


def paquet(v):
    """JSON compressé, gardé en mémoire tant que la version ne change pas."""
    cle = f"pulaar-hors-ligne-{v}"
    contenu = cache.get(cle)
    if contenu is None:
        donnees = {"version": v, **construire()}
        brut = json.dumps(donnees, ensure_ascii=False, separators=(",", ":")).encode()
        contenu = gzip.compress(brut, 6, mtime=0)
        cache.set(cle, contenu, 3600)
    return contenu
