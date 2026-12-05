"""Les pluriels liés à leur singulier (relations « pluriel », extraites le 2026-12-04 des formules
« innde keewal X » de la source) deviennent des formes de l'entrée singulier, et l'entrée plurielle
passe en « renvoi » vers le singulier. Décision du propriétaire du 2026-12-05.

Rien n'est supprimé : l'entrée plurielle garde sa définition, ses exemples et la relation ;
le retour arrière remet le statut d'origine (noté dans la forme créée) et retire ces formes.
Ne touche qu'aux cas sûrs : un seul singulier, même variété, le pluriel n'est lui-même le
singulier d'aucun mot, et l'entrée plurielle n'est ni « validée » ni déjà un renvoi."""
from django.db import migrations

NOTE = "pluriel rattaché (renvoi) ; statut d'origine : "


def _cle(texte):
    from kaloum24_v2.pulaar.slug import cle_recherche
    return cle_recherche(texte)


def convertir(apps, schema_editor):
    Relation = apps.get_model("pulaar", "PulaarRelation")
    Entry = apps.get_model("pulaar", "PulaarEntry")
    Variant = apps.get_model("pulaar", "PulaarEntryVariant")
    rels = list(Relation.objects.filter(kind="plural").select_related("entry", "target"))
    par_pluriel = {}
    for r in rels:
        par_pluriel.setdefault(r.target_id, []).append(r)
    singuliers = {r.entry_id for r in rels}
    for pl_id, liste in par_pluriel.items():
        if len(liste) != 1 or pl_id in singuliers:
            continue
        r = liste[0]
        sg, pl = r.entry, r.target
        if sg.dialect_id != pl.dialect_id or pl.status in ("validated", "redirect") or sg.status == "redirect":
            continue
        v = Variant.objects.filter(entry=sg, form=pl.lemma).first()
        if v is None:
            ordre = (Variant.objects.filter(entry=sg).order_by("-sort_order").values_list("sort_order", flat=True)
                     .first() or 0) + 1
            Variant.objects.create(entry=sg, form=pl.lemma, kind="plural", noun_class_id=pl.noun_class_id,
                                   note=NOTE + pl.status, search_key=_cle(pl.lemma), sort_order=ordre)
        elif v.kind == "variant":
            v.kind, v.noun_class_id = "plural", v.noun_class_id or pl.noun_class_id
            v.note = (v.note + " · " if v.note else "") + NOTE + pl.status
            v.save()
        Entry.objects.filter(pk=pl.pk).update(status="redirect", redirect_to_id=sg.pk)


def annuler(apps, schema_editor):
    Entry = apps.get_model("pulaar", "PulaarEntry")
    Variant = apps.get_model("pulaar", "PulaarEntryVariant")
    for v in Variant.objects.filter(kind="plural", note__contains=NOTE):
        avant = v.note.split(NOTE, 1)[1].split()[0] if NOTE in v.note else "documented"
        Entry.objects.filter(status="redirect", redirect_to_id=v.entry_id, lemma=v.form).update(
            status=avant, redirect_to=None)
        if v.note.startswith(NOTE):
            v.delete()
        else:
            v.kind, v.note = "variant", v.note.split(" · " + NOTE)[0]
            v.save()


class Migration(migrations.Migration):
    dependencies = [("pulaar", "0008_fiche_formes_renvoi_contribution")]
    operations = [migrations.RunPython(convertir, annuler)]
