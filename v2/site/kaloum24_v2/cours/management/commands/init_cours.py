"""Crée le cours pilote (3 leçons), en brouillon, une seule fois.

Une leçon déjà présente n'est JAMAIS modifiée : les corrections faites dans l'admin ou le Studio priment.
Un mot déjà présent est réutilisé tel quel. Rien n'est publié ni validé par cette commande."""
import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from kaloum24_v2.cours.droits import accorder_droits
from kaloum24_v2.cours.models import Exercice, Lecon, Module, Mot
from kaloum24_v2.pulaar.models import PulaarSource

DONNEES = Path(__file__).resolve().parents[2] / "data" / "pilote.json"


class Command(BaseCommand):
    help = "Crée les leçons pilotes du cours de pulaar si elles n'existent pas (brouillon)."

    @transaction.atomic
    def handle(self, *args, **options):
        d = json.loads(DONNEES.read_text(encoding="utf-8"))
        a_creer = [x for x in d["lecons"] if not Lecon.objects.filter(slug=x["slug"]).exists()]
        if a_creer:
            self._creer(d, a_creer)
        accorder_droits()
        self.stdout.write(f"Cours : {len(a_creer)} leçon(s) créée(s), {len(d['lecons']) - len(a_creer)} déjà présente(s).")

    def _creer(self, d, lecons):
        sources = {}
        for s in d["sources"]:
            sources[s["cle"]], _ = PulaarSource.objects.get_or_create(name=s["nom"], defaults={
                "url": s["url"], "license": s["licence"], "method": "reference", "rights_note": s["note"]})
        modules = {}
        for m in d["modules"]:
            modules[m["slug"]], _ = Module.objects.get_or_create(slug=m["slug"], defaults={
                "ordre": m["ordre"], "titre_fr": m["titre"], "description": m["description"]})
        fiches, mots = {m["forme"]: m for m in d["mots"]}, {}

        def mot(forme):
            if not forme:
                return None
            if forme not in mots:
                f = fiches[forme]
                mots[forme] = Mot.objects.filter(forme=forme).first() or Mot.objects.create(
                    forme=forme, marque=f["marque"], sens_fr=f["sens"], source=sources[f["source"]], page=f["page"])
            return mots[forme]

        def bloc(b):
            v = {"titre": b["titre"], "texte": b["texte"]}
            if b["type"] in ("comparer", "labo"):
                v["colonnes"] = b["colonnes"]
                v["lignes"] = [{"etiquette": x["etiquette"], **{
                    f"mot_{i + 1}": (mot(x["mots"][i]).pk if i < len(x["mots"]) and x["mots"][i] else None) for i in range(3)}}
                    for x in b["lignes"]]
            elif b["type"] == "mots":
                v["mots"] = [mot(f).pk for f in b["mots"]]
            else:
                v["linguiste"] = b["linguiste"]
            return {"type": b["type"], "value": v}

        for x in lecons:
            lecon = Lecon(module=modules[x["module"]], ordre=x["ordre"], slug=x["slug"], titre_fr=x["titre"],
                          titre_ff=x["titre_ff"], objectif=x["objectif"], minutes=x["minutes"],
                          corps=json.dumps([bloc(b) for b in x["corps"]]))
            lecon.save()
            for i, e in enumerate(x["exercices"]):
                ex = Exercice(lecon=lecon, sort_order=i, type=e["type"], mot=mot(e["mot"]), autre=mot(e.get("autre")),
                              choix=e.get("choix", ""), explication=e.get("explication", ""))
                ex.full_clean(exclude=["lecon"])
                ex.save()
