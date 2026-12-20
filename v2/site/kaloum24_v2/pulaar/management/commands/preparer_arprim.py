"""Prépare (dry-run, export lot JSON ou import contrôlé) le dictionnaire ARPRIM (CC BY 4.0)."""
import json
import urllib.request
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db.utils import OperationalError, ProgrammingError

from kaloum24_v2.pulaar.arprim import (
    ARPRIM_URL_DEFAUT,
    analyser_correspondances,
    convertir_lignes_arprim,
)
from kaloum24_v2.pulaar.importer import ImportInvalide, importer


class Command(BaseCommand):
    help = "Analyse ou convertit un export JSONL ARPRIM (Hugging Face ou fichier local) en lot Kaloum24."

    def add_arguments(self, parser):
        parser.add_argument("--fichier", help="Chemin d'un fichier JSONL ARPRIM local.")
        parser.add_argument("--url", default=ARPRIM_URL_DEFAUT, help="URL distante JSONL (si --fichier est omis).")
        parser.add_argument("--dialecte", default="fuc", help="Code ISO 639-3 du dialecte cible (défaut : fuc).")
        parser.add_argument("--pos", default="a-preciser", help="Code classe grammaticale par défaut.")
        parser.add_argument("--sortie", help="Chemin de sortie du lot JSON v7 prêt pour /admin/dictionnaire-pulaar/import/.")
        parser.add_argument("--importer", action="store_true", help="Importe directement le lot converti en base (idempotent).")
        parser.add_argument("--dry-run", action="store_true", help="Lecture seule (défaut si ni --sortie ni --importer).")

    def handle(self, *args, **options):
        fichier = options.get("fichier")
        if fichier:
            chemin = Path(fichier)
            if not chemin.is_file():
                raise CommandError(f"Fichier introuvable : {chemin}")
            contenu_jsonl = chemin.read_text(encoding="utf-8")
            nom_source = chemin.name
        else:
            url = options["url"]
            if not url.startswith("https://"):
                raise CommandError("L'URL distante doit utiliser https://.")
            req = urllib.request.Request(url, headers={"User-Agent": "kaloum24-preparer-arprim/1.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                contenu_jsonl = resp.read().decode("utf-8")
            nom_source = url.rsplit("/", 1)[-1] or "arprim.jsonl"

        try:
            lot_data, stats = convertir_lignes_arprim(
                contenu_jsonl.splitlines(),
                dialect_code=options["dialecte"],
                pos_code=options["pos"],
            )
        except (ValueError, json.JSONDecodeError) as exc:
            raise CommandError(f"JSONL ARPRIM invalide : {exc}") from exc

        try:
            corresp = analyser_correspondances(lot_data)
        except (OperationalError, ProgrammingError):
            if options.get("importer"):
                raise
            corresp = None

        self.stdout.write(
            f"ARPRIM ({nom_source}) : {stats['lignes_total']} lignes -> "
            f"{stats['entrees_uniques']} entrées uniques "
            f"(ignorées : {stats['lignes_ignorees']}, coercitions non-str : {stats['coercitions_non_str']}, "
            f"multi-domaines : {stats['entrees_multi_domaines']}, sans domaine : {stats['sans_domaine']})."
        )
        if corresp is not None:
            self.stdout.write(
                f"Base actuelle : {corresp['matches_strict_meme_dialecte']} correspondance(s) stricte(s) ({options['dialecte']}), "
                f"{corresp['matches_cle_recherche_tous_dialectes']} par clé de recherche, "
                f"{corresp['nouvelles_entrees']} nouvelle(s) entrée(s)."
            )
            if corresp["domaines_absents_db"]:
                self.stdout.write(
                    self.style.WARNING(
                        "Domaines canoniques absents en base : " + ", ".join(corresp["domaines_absents_db"])
                    )
                )
        else:
            self.stdout.write("Base locale non initialisée : rapprochement SQL ignoré (export JSON seul).")
        for dom, n in stats["domaines_mappes"].most_common():
            self.stdout.write(f"  - {dom} : {n}")

        sortie = options.get("sortie")
        if sortie and not options.get("dry_run"):
            brut = json.dumps(lot_data, ensure_ascii=False, indent=2).encode("utf-8")
            Path(sortie).write_bytes(brut)
            self.stdout.write(self.style.SUCCESS(f"Lot JSON écrit : {sortie} ({len(brut)} octets)."))

        if options.get("importer") and not options.get("dry_run"):
            brut = json.dumps(lot_data, ensure_ascii=False).encode("utf-8")
            try:
                lot = importer(lot_data, brut, nom_source)
            except ImportInvalide as exc:
                raise CommandError(str(exc)) from exc
            self.stdout.write(
                self.style.SUCCESS(
                    f"Import terminé (lot #{lot.pk}) : {lot.entries_created} créées, {lot.entries_skipped} ignorées."
                )
            )
