"""Tests de préparation et d'import ARPRIM (données synthétiques uniquement)."""
import io
import json
import tempfile
from pathlib import Path

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from .arprim import (
    ARPRIM_SOURCE_DEFAUT,
    ARPRIM_VERS_DOMAINE,
    analyser_correspondances,
    convertir_lignes_arprim,
    extraire_formes_pu,
    mapper_domaine_arprim,
)
from .importer import importer
from .models import PulaarDialect, PulaarDomain, PulaarEntry, PulaarPos, PulaarSense, PulaarSenseDomain, PulaarSource


class ArprimConversionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_pulaar", verbosity=0)
        for nom in ("Ordinateer", "Cellal", "Ñawu", "Laamu", "Sariya", "Faggudu", "Njulaagu", "Jannde", "Mbaadi"):
            PulaarDomain.objects.get_or_create(name=nom)

    def test_tous_les_16_slugs_arprim_sont_references(self):
        attendus = {
            "informatique", "biologie_sante", "mathematiques", "politique_droit",
            "electricite_physique", "banque_finances", "histoire_geographie",
            "elevage_nature", "associations_organisations", "securite_defense",
            "adjectifs_etats_emotions", "pedagogie", "couleurs_nature",
            "sante_mentale_psychiatrie", "general_encyclopedique", "autres",
        }
        self.assertEqual(set(ARPRIM_VERS_DOMAINE), attendus)
        self.assertIsNone(mapper_domaine_arprim("general_encyclopedique", "abonne"))
        self.assertIsNone(mapper_domaine_arprim("Autres", "divers"))
        self.assertEqual(mapper_domaine_arprim("politique_droit", "Droit pénal"), "Sariya")
        self.assertEqual(mapper_domaine_arprim("politique_droit", "Gouvernement"), "Laamu")
        self.assertEqual(mapper_domaine_arprim("biologie_sante", "Paludisme (maladie)"), "Ñawu")

    def test_decoupage_slash_epargne_fractions_et_parentheses(self):
        self.assertEqual(extraire_formes_pu("softi / hurmi"), ["softi", "hurmi"])
        self.assertEqual(extraire_formes_pu("njogitaari, njogitaaje"), ["njogitaari", "njogitaaje"])
        self.assertEqual(extraire_formes_pu("ujunereɓel (1/1000)"), ["ujunereɓel (1/1000)"])
        self.assertEqual(extraire_formes_pu("Jolnal (laylayti/keɓe)"), ["Jolnal (laylayti/keɓe)"])
        self.assertEqual(extraire_formes_pu(50000), ["50000"])

    def test_fusion_doublons_coercition_int_et_regles_d1_d2(self):
        lignes = [
            json.dumps({"id": "A1", "domaine": "informatique", "fr": "Entrée", "pu": "Naatirde", "en": "Login"}),
            json.dumps({"id": "A2", "domaine": "pedagogie", "fr": "Introduction", "pu": "naatirde", "puAlt": 50000}),
            json.dumps({"id": "A3", "domaine": "general_encyclopedique", "fr": "Sans pu", "pu": ""}),
        ]
        lot_data, stats = convertir_lignes_arprim(lignes, dialect_code="fuc")
        self.assertEqual(stats["lignes_total"], 3)
        self.assertEqual(stats["lignes_ignorees"], 1)
        self.assertEqual(stats["coercitions_non_str"], 1)
        self.assertEqual(stats["entrees_uniques"], 1)
        self.assertEqual(stats["entrees_multi_domaines"], 1)

        entree = lot_data["entries"][0]
        self.assertEqual(entree["lemma"], "naatirde")
        self.assertEqual(entree["senses"], [])
        self.assertEqual(entree["domain"], "Ordinateer")
        self.assertEqual([f["form"] for f in entree["forms"]], ["50000"])
        self.assertEqual(
            {(t["language_code"], t["term"]) for t in entree["translations"]},
            {("fra", "Entrée"), ("eng", "Login"), ("fra", "Introduction")},
        )

    def test_importer_resout_domaine_et_commande_dry_run_puis_import(self):
        src = PulaarSource.objects.create(name="TestSrc", method="manual", rights_status="open_license")
        fuc = PulaarDialect.objects.get(code="fuc")
        nom = PulaarPos.objects.get(code="nom")
        PulaarEntry.objects.create(lemma="ŋari", dialect=fuc, pos=nom, source=src)

        lignes = [
            json.dumps({"id": "A1", "domaine": "informatique", "fr": "beauté", "pu": "ngari"}),
            json.dumps({"id": "A2", "domaine": "informatique", "fr": "clavier", "pu": "tappirde", "puAlt": "tappugal"}),
        ]
        lot_data, _ = convertir_lignes_arprim(lignes, dialect_code="fuc")
        corresp = analyser_correspondances(lot_data)
        self.assertEqual(corresp["matches_cle_recherche_tous_dialectes"], 1)  # ŋari <-> ngari via cle_recherche
        self.assertEqual(corresp["nouvelles_entrees"], 1)
        self.assertEqual(corresp["domaines_absents_db"], [])

        with tempfile.TemporaryDirectory() as tmp:
            p_in = Path(tmp) / "arprim_test.jsonl"
            p_out = Path(tmp) / "arprim_lot.json"
            p_in.write_text("\n".join(lignes), encoding="utf-8")

            buf = io.StringIO()
            call_command("preparer_arprim", fichier=str(p_in), dry_run=True, stdout=buf)
            self.assertIn("2 entrées uniques", buf.getvalue())
            self.assertEqual(PulaarEntry.objects.filter(lemma="tappirde").count(), 0)

            call_command("preparer_arprim", fichier=str(p_in), sortie=str(p_out), importer=True, stdout=buf)
            self.assertTrue(p_out.is_file())
            e = PulaarEntry.objects.get(lemma="tappirde")
            self.assertEqual(e.domain.name, "Ordinateer")
            self.assertEqual(e.senses.count(), 0)
            self.assertEqual(e.translations.get(language_code="fra").term, "clavier")
            self.assertEqual(e.variants.get().form, "tappugal")
            self.assertEqual(e.source.rights_status, "to_check")

    def test_importer_ignore_domaine_inconnu_sans_le_creer(self):
        n_dom = PulaarDomain.objects.count()
        data = {
            "source": {"name": "SrcDom", "method": "import"},
            "entries": [{
                "lemma": "mot-dom",
                "dialect_code": "fuc",
                "pos_code": "nom",
                "domain": "DomaineInexistant",
                "senses": [],
                "translations": [{"language_code": "fra", "term": "mot"}],
            }],
        }
        importer(data, json.dumps(data).encode(), "dom.json")
        self.assertEqual(PulaarDomain.objects.count(), n_dom)
        self.assertIsNone(PulaarEntry.objects.get(lemma="mot-dom").domain)

    def test_pulaarsensedomain_unicite_et_vue_domaine(self):
        src = PulaarSource.objects.create(name="SrcSenseDom", method="manual", rights_status="open_license")
        fuc = PulaarDialect.objects.get(code="fuc")
        nom = PulaarPos.objects.get(code="nom")
        e = PulaarEntry.objects.create(lemma="naatirde-sens", dialect=fuc, pos=nom, source=src)
        sens = PulaarSense.objects.create(entry=e, text="firo pulaar", source=src)
        ord_dom = PulaarDomain.objects.get(name="Ordinateer")
        jan_dom = PulaarDomain.objects.get(name="Jannde")

        PulaarSenseDomain.objects.create(sense=sens, domain=ord_dom, sort_order=1, is_primary=True)
        PulaarSenseDomain.objects.create(sense=sens, domain=jan_dom, sort_order=2, is_primary=False)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                PulaarSenseDomain.objects.create(sense=sens, domain=ord_dom, sort_order=3, is_primary=False)

        self.assertEqual(list(sens.domains.order_by("sense_domains__sort_order")), [ord_dom, jan_dom])
        r = self.client.get(reverse("pulaar:domaine", args=[jan_dom.slug]))
        self.assertContains(r, "naatirde-sens")

    def test_importer_cree_sensedomains_et_reutilise_source_arprim(self):
        arprim_src = PulaarSource.objects.create(
            name=ARPRIM_SOURCE_DEFAUT["name"],
            license=ARPRIM_SOURCE_DEFAUT["license"],
            method="reference",
            rights_status="open_license",
        )
        data = {
            "source": dict(ARPRIM_SOURCE_DEFAUT),
            "entries": [{
                "lemma": "mot-multi-dom",
                "dialect_code": "fuc",
                "pos_code": "nom",
                "domain": "Ordinateer",
                "domains": ["Ordinateer", "Jannde"],
                "senses": [{"sort_order": 1, "text": "firo e pulaar"}],
                "translations": [{"language_code": "fra", "term": "mot"}],
            }],
        }
        lot = importer(data, json.dumps(data).encode(), "multi.json")
        self.assertEqual(lot.source_id, arprim_src.pk)
        self.assertEqual(lot.source.rights_status, "open_license")
        e = PulaarEntry.objects.get(lemma="mot-multi-dom")
        sd = list(e.senses.get().sense_domains.order_by("sort_order"))
        self.assertEqual([(x.domain.name, x.is_primary) for x in sd], [("Ordinateer", True), ("Jannde", False)])

    def test_migration_0016_idempotente_si_table_deja_presente(self):
        import importlib
        from types import SimpleNamespace
        from django.apps import apps
        from django.db import connection

        mig = importlib.import_module("kaloum24_v2.pulaar.migrations.0016_pulaarsensedomain")
        editor = SimpleNamespace(
            connection=connection,
            create_model=lambda _modele: self.fail("La table existante ne doit pas être recréée."),
        )
        mig.creer_table_si_absente(apps, editor)
        self.assertIn("pulaar_pulaarsensedomain", connection.introspection.table_names())
