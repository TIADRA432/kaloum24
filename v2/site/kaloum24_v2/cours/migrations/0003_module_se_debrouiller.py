"""Le cours suit maintenant la progression « vie courante » (docs/PLAN_COURS_PULAAR.md, §13). La leçon pilote sur
les trois voix du verbe y prend la huitième place, si personne ne l'a déjà déplacée."""
from django.db import migrations


def ranger(apps, schema_editor):
    Module, Lecon = apps.get_model("cours", "Module"), apps.get_model("cours", "Lecon")
    lecon = Lecon.objects.filter(slug="les-trois-voix-du-verbe", module__slug="verbe-simple", ordre=1).first()
    if lecon is None:
        return  # base neuve (init_cours la range au bon endroit) ou leçon déjà déplacée à la main
    ancien = lecon.module
    lecon.module, _ = Module.objects.get_or_create(slug="se-debrouiller", defaults={
        "ordre": 1, "titre_fr": "Se débrouiller", "description": "Saluer, acheter, compter, raconter : le pular de tous les jours."})
    lecon.ordre = 85
    lecon.save(update_fields=["module", "ordre"])
    if not Lecon.objects.filter(module=ancien).exists():
        ancien.delete()


class Migration(migrations.Migration):
    dependencies = [("cours", "0002_phrases_et_dialogues")]
    operations = [migrations.RunPython(ranger, migrations.RunPython.noop)]
