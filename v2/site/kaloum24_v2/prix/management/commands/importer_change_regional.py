"""Collecteur HORUS — Taux de change régionaux (BCRG GNF, BCEAO EUR/XOF fixe, BSL SLE).

Règles :
- La parité légale BCEAO (1 EUR = 655,957 XOF) est enregistrée explicitement avec source `bceao`.
- Les cours Sierra Leone (`SLE`) s'importent depuis un fichier vérifié (`date,devise,cours`, `devise_base="SLE"`),
  sans jamais inventer de taux en cas d'indisponibilité.
"""
import csv
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import io
import json

from django.core.management.base import BaseCommand

from kaloum24_v2.prix import change
from kaloum24_v2.prix.models import SourceDonnee, TauxChange
from kaloum24_v2.prix.normalisation import PARITE_XOF_PAR_EUR


def enregistrer_parite_bceao(jour=None):
    jour = jour or date.today()
    src = SourceDonnee.objects.filter(code="bceao").first()
    _, cree = TauxChange.objects.get_or_create(
        date=jour,
        devise_base="XOF",
        devise="EUR",
        defaults={
            "cours": PARITE_XOF_PAR_EUR,
            "source_url": "https://www.bceao.int",
            "source_donnee": src,
        },
    )
    return 1 if cree else 0


def importer_bsl_contenu(contenu, est_json=False):
    """Importe des cours Bank of Sierra Leone (base `SLE` : combien de SLE pour 1 unité de `devise`)."""
    src = SourceDonnee.objects.filter(code="bsl").first()
    if est_json:
        lignes = json.loads(contenu)
    else:
        lignes = list(csv.DictReader(io.StringIO(contenu)))

    ajoutes = 0
    for row in lignes:
        date_brut = (row.get("date") or "").strip()[:10]
        devise = (row.get("devise") or "").strip().upper()
        cours_brut = str(row.get("cours") or "").strip().replace(",", ".")
        if not date_brut or not devise or not cours_brut:
            continue
        try:
            jour = datetime.strptime(date_brut, "%Y-%m-%d").date()
            cours = Decimal(cours_brut)
        except (ValueError, InvalidOperation):
            continue
        if cours <= 0:
            continue
        _, cree = TauxChange.objects.get_or_create(
            date=jour,
            devise_base="SLE",
            devise=devise,
            defaults={
                "cours": cours.quantize(Decimal("0.0001")),
                "source_url": "https://www.bsl.gov.sl",
                "source_donnee": src,
            },
        )
        ajoutes += 1 if cree else 0
    return ajoutes


class Command(BaseCommand):
    help = "HORUS H1 — Synchronise les taux de change régionaux (BCRG, BCEAO fixe, BSL SLE)."

    def add_arguments(self, parser):
        parser.add_argument("--skip-bcrg", action="store_true", help="Ne pas interroger le site BCRG.")
        parser.add_argument("--date", help="Date ISO (YYYY-MM-DD) pour la parité BCEAO.")
        parser.add_argument("--fichier-sle", help="CSV ou JSON vérifié des cours Bank of Sierra Leone.")

    def handle(self, *args, **opts):
        jour = date.fromisoformat(opts["date"]) if opts["date"] else date.today()
        total = 0
        if not opts["skip_bcrg"]:
            n_bcrg = change.importer()
            self.stdout.write(f"BCRG (GNF) : {n_bcrg} nouveau(x) cours.")
            total += n_bcrg

        n_bceao = enregistrer_parite_bceao(jour)
        self.stdout.write(f"BCEAO (EUR/XOF) : {n_bceao} nouveau(x) cours.")
        total += n_bceao

        if opts["fichier_sle"]:
            with open(opts["fichier_sle"], encoding="utf-8") as fh:
                contenu = fh.read()
            est_json = opts["fichier_sle"].lower().endswith(".json")
            n_bsl = importer_bsl_contenu(contenu, est_json=est_json)
            self.stdout.write(f"BSL (SLE) : {n_bsl} nouveau(x) cours.")
            total += n_bsl

        self.stdout.write(f"Total change régional ajouté : {total}.")
