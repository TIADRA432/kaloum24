"""Import d'un lot du dictionnaire (format « v6 » : JSON avec `source`, `entries`…).

Garanties :
- Une source NOUVELLE est toujours créée avec les droits « à vérifier », quoi que dise le
  fichier : un fichier ne peut pas accorder des droits. Les entrées restent donc invisibles
  du public (visibles de l'équipe connectée, avec bandeau).
- Les entrées importées sont « documentées », jamais « validées ».
- Idempotent : une entrée déjà présente (dialecte, mot, classe, n° d'homonyme) est ignorée.
- Rien n'est supprimé ni réécrit dans le texte des définitions ; seuls des défauts
  d'extraction connus sont corrigés dans le MOT VEDETTE (voir `nettoyer`) et chaque
  correction est comptée dans les notes du lot.
- Dictionnaire bilingue (D1/D2) : un équivalent français va dans `translations`, jamais dans
  `senses`. Un mot sans définition en pulaar mais avec une traduction est importé « documenté »
  et rejoint la file « Sans définition en pulaar (à définir) ».

Clés facultatives d'une entrée, en plus du format v6 : `translations` (language_code, term,
sense_number), `forms` (form, kind « variant » ou « plural », note), `origin`, `origin_language`,
`usage_note`, `ref` (n° dans la source) et `relations` (kind, target_ref : n° d'un mot du même lot).
"""
import hashlib
import re

from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import CASCADE
from wagtail.models import ReferenceIndex
from wagtail.signal_handlers import disable_reference_index_auto_update

from . import liens
from .models import (
    PulaarDialect, PulaarDomain, PulaarEntry, PulaarEntryVariant, PulaarExample, PulaarImportBatch, PulaarNounClass,
    PulaarPos, PulaarRelation, PulaarSense, PulaarSenseDomain, PulaarSource, PulaarTranslation,
)
from .slug import cle_traduction, cle_recherche, slugify_pulaar

PARSER_VERSION = "v7-traductions-1"
TAILLE_LOT = 500
MARQUEURS_VERBE = {"gd", "gm", "gmj"}  # gollal deereral / muumal / muumal jondiniingal (préface p. 4)
SEPARATEURS = re.compile(r"\s*[:;,]\s*")
# « Baka » + « bakaare: (ndee) edda… » : forme voisine collée au début de la définition
RE_FORME_EN_TETE = re.compile(r"^(?P<forme>[^\s:;()]+)\s*:\s*\((?P<tag>[^)\s]+)\)\s*(?P<reste>.+)$", re.S)
# « Aawdi: ( » + « ndii) ko ko aawirtee » : la parenthèse a été coupée entre le mot et la définition
RE_LEMME_PAREN = re.compile(r"^(?P<mot>[^\s:;(),]+)\s*:\s*\(\s*\)?\s*$")
RE_TAG_EN_TETE = re.compile(r"^(?P<tag>[^\s()]+)\)\s*(?P<reste>.+)$", re.S)


class ImportInvalide(ValueError):
    pass


def _traductions(item):
    """Équivalents dans une autre langue : texte non vide, sans doublon (langue, mot)."""
    vus, res = set(), []
    for t in item.get("translations") or []:
        langue, mot = (t.get("language_code") or "").strip(), (t.get("term") or "").strip()[:300]
        if not mot or not re.fullmatch(r"[a-z]{3}", langue) or (langue, mot) in vus:
            continue
        vus.add((langue, mot))
        res.append({"language_code": langue, "term": mot, "sense_number": t.get("sense_number")})
    return res


def _formes(item):
    """Autres formes du mot : celles du nettoyage (variantes), puis celles que la source étiquette."""
    res = {v[:200]: ("variant", "") for v in item["variants"]}
    for f in item.get("forms") or []:
        forme = (f.get("form") or "").strip()[:200]
        genre = f.get("kind") if f.get("kind") in dict(PulaarEntryVariant.TYPES) else "variant"
        if forme and forme != item["lemma"]:
            res.setdefault(forme, (genre, (f.get("note") or "")[:200]))
    return [(forme, genre, note) for forme, (genre, note) in res.items()]


def _tag_vers_classe(tag, item, classes):
    """Applique une étiquette de la source : classe nominale connue, ou marqueur de verbe."""
    t = tag.strip()
    if t in classes and not item.get("noun_class_marker"):
        item["noun_class_marker"] = t
    elif t.lower() in MARQUEURS_VERBE and item.get("pos_code") in (None, "a-preciser"):
        item["pos_code"] = "verbe"


def nettoyer(item, classes, stats):
    """Corrige les défauts d'extraction connus du mot vedette. Renvoie une copie.

    - mot coupé par une parenthèse (« Aawdi: ( » + « ndii) … ») ;
    - forme collée au début de la définition (« bakaare: (ndee) … ») : variante, ou, si elle
      ne fait que 1 ou 2 lettres, fin du mot coupée par le saut de ligne (« Caytugo » + « l: ») ;
    - formes multiples dans le mot vedette (« Aamde: Aamude », « Alkama,Alkamaari ») :
      première forme = mot, les autres = variantes.
    Le texte des définitions n'est modifié que pour retirer ces fragments déplacés.
    """
    it = {**item, "senses": [dict(s) for s in item.get("senses", [])], "variants": []}
    lemme = it["lemma"].strip()

    m = RE_LEMME_PAREN.match(lemme)
    if m and it["senses"]:
        t = RE_TAG_EN_TETE.match(it["senses"][0]["text"])
        if t:
            _tag_vers_classe(t["tag"], it, classes)
            it["senses"][0]["text"] = t["reste"].strip()
            lemme = m["mot"]
            stats["parenthese_recollee"] += 1

    if it["senses"]:
        f = RE_FORME_EN_TETE.match(it["senses"][0]["text"])
        if f:
            forme = f["forme"]
            _tag_vers_classe(f["tag"], it, classes)
            it["senses"][0]["text"] = f["reste"].strip()
            if len(forme) <= 2:
                lemme = lemme + forme
                stats["mot_recolle"] += 1
            else:
                it["variants"].append(forme)
                stats["forme_en_tete"] += 1

    parts = [p for p in SEPARATEURS.split(lemme) if p.strip()]
    if len(parts) > 1:
        stats["formes_multiples"] += 1
    if parts:
        lemme = parts[0].strip()
        for p in parts[1:]:
            p = p.strip()
            if p and p != lemme and p not in it["variants"]:
                it["variants"].append(p)
    it["lemma"] = lemme
    return it


def importer(data, contenu_brut, nom_fichier, utilisateur=None):
    """Importe un lot. `data` = JSON décodé, `contenu_brut` = octets du fichier (empreinte)."""
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list) or not data.get("source", {}).get("name"):
        raise ImportInvalide("Fichier inattendu : il faut un objet JSON avec « source » (nom) et « entries ».")
    empreinte = hashlib.sha256(contenu_brut).hexdigest()
    src = data["source"]
    codes_dialectes = {e.get("dialect_code") for e in data["entries"]}
    dialectes = {d.code: d for d in PulaarDialect.objects.filter(code__in=codes_dialectes)}
    manquants = sorted(c for c in codes_dialectes if c not in dialectes)
    if manquants:
        raise ImportInvalide(f"Dialecte(s) inconnu(s) dans la base : {', '.join(map(str, manquants))}.")
    classes_grammaticales = {p.code: p for p in PulaarPos.objects.all()}
    defaut_pos = classes_grammaticales.get("a-preciser")
    if defaut_pos is None:
        raise ImportInvalide("Classe grammaticale « a-preciser » absente : lancer seed_pulaar.")

    stats = {"parenthese_recollee": 0, "mot_recolle": 0, "forme_en_tete": 0, "formes_multiples": 0}
    with transaction.atomic():
        source, cree = PulaarSource.objects.get_or_create(
            name=src["name"][:200],
            defaults={
                "url": src.get("url", "")[:500], "license": src.get("license", "")[:100],
                "method": (src.get("method") or "import")[:30],
                "rights_status": PulaarSource.A_VERIFIER,  # jamais celui du fichier
                "rights_note": (src.get("rights_note", "") + " Statut des droits fixé par le site : à vérifier.").strip(),
            },
        )
        classes_nominales = {(c.dialect_id, c.marker): c for c in PulaarNounClass.objects.all()}
        domaines_par_cle = {}
        for dom in PulaarDomain.objects.all():
            domaines_par_cle[dom.slug.casefold()] = dom
            domaines_par_cle[dom.name.casefold()] = dom
        marqueurs_connus = {m for (_, m) in classes_nominales} | ({
            (e.get("noun_class_marker") or "") for e in data["entries"]} - {""})
        cles_existantes = set(PulaarEntry.objects.values_list("dialect_id", "lemma", "pos_id", "homonym_index"))
        slugs = set(PulaarEntry.objects.values_list("slug", flat=True))

        lot = PulaarImportBatch.objects.create(
            source=source, file_name=nom_fichier[:255], file_sha256=empreinte, parser_version=PARSER_VERSION,
            imported_by=utilisateur if getattr(utilisateur, "is_authenticated", False) else None)
        vues_dans_fichier = set()
        crees = ignores = n_sens = n_ex = n_var = n_trad = n_liens = sans_def = 0
        par_ref, liens_a_creer = {}, []

        def vider(pile):
            nonlocal n_sens, n_ex, n_var, n_trad
            if not pile:
                return
            entrees = PulaarEntry.objects.bulk_create([p["entree"] for p in pile])
            sens, exemples, variantes, traductions, sens_domaines = [], [], [], [], []
            for e, p in zip(entrees, pile):
                if p["ref"] is not None:
                    par_ref[p["ref"]] = e.pk
                    liens_a_creer.extend((e.pk, r) for r in p["relations"])
                for i, s in enumerate(p["senses"], 1):
                    sens.append(PulaarSense(entry=e, sort_order=s.get("sort_order", i), text=s["text"].strip(),
                                            text_key=cle_recherche(s["text"].strip()), source=source, source_locator=(s.get("source_locator") or "")[:100]))
                for i, x in enumerate(p["examples"], 1):
                    exemples.append(PulaarExample(
                        entry=e, sort_order=x.get("sort_order", i), sense_number=x.get("sense_number"),
                        text=x["text"].strip(), translation=(x.get("translation") or "").strip(), source=source,
                        source_locator=(x.get("source_locator") or "")[:100]))
                for i, (forme, genre, note) in enumerate(p["formes"], 1):
                    variantes.append(PulaarEntryVariant(entry=e, sort_order=i, form=forme, kind=genre, note=note,
                                                        search_key=cle_recherche(forme)))
                for i, t in enumerate(p["translations"], 1):
                    traductions.append(PulaarTranslation(entry=e, sort_order=i, source=source,
                                                         term_key=cle_traduction(t["term"]), **t))
            sens_crees = PulaarSense.objects.bulk_create(sens)
            if sens_crees:
                idx_sens = 0
                for p in pile:
                    domaines_entree = p["sense_domains"]
                    for _ in p["senses"]:
                        s_obj = sens_crees[idx_sens]
                        idx_sens += 1
                        for ordre, dom_obj in enumerate(domaines_entree, 1):
                            sens_domaines.append(
                                PulaarSenseDomain(sense=s_obj, domain=dom_obj, sort_order=ordre, is_primary=(ordre == 1))
                            )
                if sens_domaines:
                    PulaarSenseDomain.objects.bulk_create(sens_domaines, ignore_conflicts=True)
            PulaarExample.objects.bulk_create(exemples)
            PulaarEntryVariant.objects.bulk_create(variantes)
            PulaarTranslation.objects.bulk_create(traductions)
            n_sens += len(sens)
            n_ex += len(exemples)
            n_var += len(variantes)
            n_trad += len(traductions)

        pile = []
        for brut in data["entries"]:
            it = nettoyer(brut, marqueurs_connus, stats)
            texte_sens = [s for s in it["senses"] if (s.get("text") or "").strip()]
            traductions = _traductions(it)
            if not it["lemma"] or not (texte_sens or traductions):
                ignores += 1
                continue
            dialecte = dialectes[it["dialect_code"]]
            pos = classes_grammaticales.get(it.get("pos_code"), defaut_pos)
            indice = int(it.get("homonym_index") or 1)
            cle = (dialecte.id, it["lemma"], pos.id, indice)
            if cle in vues_dans_fichier:  # deux mots de la source donnent le même mot vedette : n° suivant
                while (dialecte.id, it["lemma"], pos.id, indice) in vues_dans_fichier:
                    indice += 1
                cle = (dialecte.id, it["lemma"], pos.id, indice)
            vues_dans_fichier.add(cle)
            if cle in cles_existantes:
                ignores += 1
                continue
            cles_existantes.add(cle)

            classe = None
            marqueur = it.get("noun_class_marker")
            if marqueur:
                classe = classes_nominales.get((dialecte.id, marqueur))
                if classe is None:
                    classe, _ = PulaarNounClass.objects.get_or_create(
                        dialect=dialecte, marker=marqueur[:30],
                        defaults={"note": f"Classe nominale attestée dans « {source.name} »."})
                    classes_nominales[(dialecte.id, marqueur)] = classe

            base = slugify_pulaar(it["lemma"])[:200]
            slug, i = base, 2
            while slug in slugs:
                slug, i = f"{base}-{i}", i + 1
            slugs.add(slug)
            if not texte_sens:
                sans_def += 1

            origine = it.get("origin") if it.get("origin") in dict(PulaarEntry.ORIGINES) else ""
            domaines_resolus = []
            for brut_dom in [it.get("domain_slug") or it.get("domain")] + list(it.get("domains") or []):
                cle_d = (brut_dom or "").strip().casefold()
                dom_obj = domaines_par_cle.get(cle_d) if cle_d else None
                if dom_obj and dom_obj not in domaines_resolus:
                    domaines_resolus.append(dom_obj)
            domaine = domaines_resolus[0] if domaines_resolus else None
            pile.append({
                "entree": PulaarEntry(lemma=it["lemma"][:200], slug=slug, dialect=dialecte, pos=pos,
                                      homonym_index=indice, noun_class=classe, domain=domaine, source=source,
                                      search_key=cle_recherche(it["lemma"][:200]),
                                      origin=origine, origin_language=(it.get("origin_language") or "")[:80],
                                      usage_note=it.get("usage_note") or "",
                                      status=PulaarEntry.DOCUMENTE, import_batch=lot),
                "senses": texte_sens, "examples": it.get("examples", []),
                "formes": _formes(it), "translations": traductions,
                "sense_domains": domaines_resolus,
                "ref": it.get("ref"), "relations": it.get("relations") or [],
            })
            crees += 1
            if len(pile) >= TAILLE_LOT:
                vider(pile)
                pile = []
        vider(pile)

        # Liens entre mots du lot : seulement quand les deux mots viennent d'y être créés.
        types = dict(PulaarRelation.TYPES)
        relations, vus = [], set()
        for entree_id, r in liens_a_creer:
            cible, genre = par_ref.get(r.get("target_ref")), r.get("kind")
            if cible and cible != entree_id and genre in types and (entree_id, genre, cible) not in vus:
                vus.add((entree_id, genre, cible))
                relations.append(PulaarRelation(entry_id=entree_id, kind=genre, target_id=cible,
                                                sort_order=len(relations) + 1, note=f"Renvoi de la source : {source.name}"[:200]))
        PulaarRelation.objects.bulk_create(relations)
        n_liens = len(relations)

        lot.entries_created, lot.entries_skipped = crees, ignores
        lot.senses_created, lot.examples_created, lot.variants_created = n_sens, n_ex, n_var
        lot.notes = (
            f"Source créée : {'oui' if cree else 'non (déjà présente)'}. Droits : {source.get_rights_status_display()}. "
            f"Corrections du mot vedette : {stats['formes_multiples']} mot(s) à formes multiples séparés en mot + variantes ; "
            f"{stats['forme_en_tete']} forme(s) voisine(s) déplacée(s) en variante ; {stats['mot_recolle']} mot(s) "
            f"recollé(s) ; {stats['parenthese_recollee']} parenthèse(s) recollée(s). "
            "La classe grammaticale (nom / verbe / pronom) est déduite par le traitement d'extraction, pas indiquée "
            "telle quelle par la source : à relire."
        )
        if n_trad:
            lot.notes += (f" Traductions : {n_trad}. Liens entre mots du lot : {n_liens}. "
                          f"Mots sans définition en pulaar, à définir : {sans_def}.")
        if not n_sens:
            lot.notes += " Liens des autres définitions vers ces mots : recalculés au prochain déploiement."
        lot.save()
    # Les définitions du lot (et celles des lots précédents qui citent ses mots) reçoivent leurs liens.
    # Un lot sans définition n'a rien à relier lui-même : recalculer toute la base dans la requête
    # dépasserait le délai du serveur ; `hypertextualiser` le fait au déploiement (build.sh).
    if n_sens:
        liens.relier_en_retard()
    return lot


# Retrait : au-delà de ce nombre de définitions à relier, le calcul attend le prochain déploiement
# (Render gratuit : 0,15 processeur, requête coupée à 25 s).
MAX_SENS_RELIES_AU_RETRAIT = 1000


def _blocs(valeurs):
    for i in range(0, len(valeurs), TAILLE_LOT):
        yield valeurs[i:i + TAILLE_LOT]


def _oublier_references(ids):
    """Index des références de Wagtail : retire en groupe ce qui concerne ces entrées et tout ce qui
    est supprimé avec elles. Wagtail le fait seul, mais objet par objet (4 requêtes par sens, exemple,
    traduction…) : un lot de 4 600 mots dépassait le délai du serveur et le retrait était annulé."""
    supprimes = [(PulaarEntry, ids)]
    for lien in PulaarEntry._meta.get_fields(include_hidden=True):
        if lien.auto_created and not lien.concrete and getattr(lien, "on_delete", None) is CASCADE:
            modele, champ = lien.related_model, lien.field.name
            supprimes.append((modele, [pk for bloc in _blocs(ids) for pk in
                                       modele._base_manager.filter(**{f"{champ}__in": bloc}).values_list("pk", flat=True)]))
    for modele, pks in supprimes:
        type_ = ContentType.objects.get_for_model(modele)
        for bloc in _blocs([str(pk) for pk in pks]):
            ReferenceIndex.objects.filter(base_content_type=type_, object_id__in=bloc).delete()
            ReferenceIndex.objects.filter(to_content_type=type_, to_object_id__in=bloc).delete()


def retirer_lot(lot):
    """Supprime toutes les entrées d'un lot (sens, exemples, variantes, traductions, liens en cascade).

    Tout ou rien : les définitions des autres mots qui menaient vers un mot retiré repassent en texte
    simple dans la même transaction (jamais de lien mort), puis sont reliées aussitôt si elles sont peu
    nombreuses, sinon par `hypertextualiser` au prochain déploiement (build.sh)."""
    with liens.suspendre(), disable_reference_index_auto_update(), transaction.atomic():
        ids = list(PulaarEntry.objects.filter(import_batch=lot).values_list("pk", flat=True))
        _oublier_references(ids)
        n, _ = PulaarEntry.objects.filter(import_batch=lot).delete()
        touches = liens.sens_qui_citent(ids)
        for bloc in _blocs(touches):
            PulaarSense.objects.filter(pk__in=bloc).update(text_html="", liens_version="")
        differe = len(touches) > MAX_SENS_RELIES_AU_RETRAIT
        if differe:
            lot.notes += (f" Retrait : {len(touches)} définition(s) d'autres mots affichées sans liens "
                          "jusqu'au prochain déploiement.")
        lot.status = PulaarImportBatch.RETIRE
        lot.save(update_fields=["status", "notes"])
    if touches and not differe:
        liens.relier_sens(touches)
    return n
