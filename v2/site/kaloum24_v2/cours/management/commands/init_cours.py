"""Crée les leçons du cours, en brouillon, une seule fois. Un fichier par lot dans data/ (pilote, niveau1…).

Une leçon déjà présente n'est JAMAIS modifiée : les corrections faites dans l'admin ou le Studio priment.
Un mot déjà présent est réutilisé tel quel. Rien n'est publié ni validé par cette commande."""
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from kaloum24_v2.cours.droits import accorder_droits
from kaloum24_v2.cours.models import Exercice, Lecon, Module, Mot
from kaloum24_v2.pulaar.models import PulaarSource

DONNEES = Path(__file__).resolve().parents[2] / "data"
LOTS = ["pilote.json", "niveau1.json", "niveau2.json", "niveau3.json"]


class Command(BaseCommand):
    help = "Crée les leçons du cours de pulaar qui n'existent pas encore (brouillon)."

    @transaction.atomic
    def handle(self, *args, **options):
        creees = presentes = 0
        for nom in LOTS:
            d = json.loads((DONNEES / nom).read_text(encoding="utf-8"))
            a_creer = [x for x in d["lecons"] if not Lecon.objects.filter(slug=x["slug"]).exists()]
            if a_creer:
                self._creer(d, a_creer)
            creees, presentes = creees + len(a_creer), presentes + len(d["lecons"]) - len(a_creer)
        accorder_droits()
        self.stdout.write(f"Cours : {creees} leçon(s) créée(s), {presentes} déjà présente(s).")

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
                f, deja = fiches.get(forme), Mot.objects.filter(forme=forme)
                if f is None:  # mot d'un lot précédent
                    mots[forme] = deja.first()
                    if mots[forme] is None:
                        raise CommandError(f"« {forme} » est cité par une leçon mais n'a pas de fiche.")
                else:
                    mots[forme] = deja.first() or Mot.objects.create(
                        nature=f.get("nature", Mot.MOT), forme=forme, marque=f.get("marque", ""), sens_fr=f["sens"],
                        source=sources[f["source"]], page=f["page"])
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
            elif b["type"] == "dialogue":
                v["repliques"] = [{"qui": qui, "phrase": mot(f).pk} for qui, f in b["repliques"]]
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
                              faux_1=mot(e.get("faux_1")), faux_2=mot(e.get("faux_2")),
                              choix=e.get("choix", ""), explication=e.get("explication", ""))
                ex.full_clean(exclude=["lecon"])
                ex.save()
