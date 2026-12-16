"""Retrait d'un lot entier (données factices, comme dans `tests_import.py`)."""
from unittest import mock

from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from wagtail.models import ReferenceIndex

from . import liens
from .importer import retirer_lot
from .models import PulaarDialect, PulaarEntry, PulaarPos, PulaarRelation, PulaarSense, PulaarSource
from .tests_import import entree, envoyer, lot


class RetraitTests(TestCase):
    """Retrait d'un lot entier : il doit tenir dans une requête web, même pour des milliers de mots."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_pulaar", verbosity=0)
        cls.autre = PulaarEntry.objects.create(
            lemma="autremot", dialect=PulaarDialect.objects.get(code="fuc"), pos=PulaarPos.objects.get(code="nom"),
            source=PulaarSource.objects.create(name="Autre source", rights_status="to_check"))

    def definition(self, texte):
        s = PulaarSense.objects.create(entry=self.autre, text=texte, sort_order=self.autre.senses.count() + 1)
        liens.relier_sens([s.pk])
        s.refresh_from_db()
        return s

    def requetes(self, n):
        _, lot_ = envoyer(lot([entree(f"mot{n}x{i}", examples=[{"text": "ex"}]) for i in range(n)]))
        with CaptureQueriesContext(connection) as q:
            retirer_lot(lot_)
        return len(q)

    def test_le_nombre_de_requetes_ne_suit_pas_la_taille_du_lot(self):
        self.assertEqual(self.requetes(5), self.requetes(60))

    def test_index_des_references_nettoye_sans_toucher_aux_autres_mots(self):
        _, lot_ = envoyer(lot([entree("motunique")]))
        retire = PulaarEntry.objects.get(lemma="motunique")
        PulaarRelation.objects.create(entry=self.autre, target=retire, kind="synonym")
        self.autre = PulaarEntry.objects.get(pk=self.autre.pk)
        for e in (retire, self.autre):
            ReferenceIndex.create_or_update_for_object(e)
        type_ = ContentType.objects.get_for_model(PulaarEntry)
        sortantes = ReferenceIndex.objects.filter(base_content_type=type_)
        entrantes = ReferenceIndex.objects.filter(to_content_type=type_, to_object_id=str(retire.pk))
        self.assertTrue(sortantes.filter(object_id=str(retire.pk)).exists())
        self.assertTrue(entrantes.exists())
        retirer_lot(lot_)
        self.assertFalse(sortantes.filter(object_id=str(retire.pk)).exists())
        self.assertFalse(entrantes.exists())
        self.assertTrue(sortantes.filter(object_id=str(self.autre.pk)).exists())
        self.assertFalse(PulaarRelation.objects.filter(entry=self.autre).exists())

    def test_definitions_des_autres_mots_reliees_aussitot(self):
        _, lot_ = envoyer(lot([entree("motunique")]))
        garde = PulaarEntry.objects.create(lemma="motgarde", dialect=self.autre.dialect, pos=self.autre.pos, source=self.autre.source)
        s, intacte = self.definition("motunique e motgarde"), self.definition("motgarde tan")
        retire = PulaarEntry.objects.get(lemma="motunique").pk
        self.assertIn(f'data-entry-id="{retire}"', s.text_html)
        avant = intacte.liens_version
        retirer_lot(lot_)
        s.refresh_from_db()
        intacte.refresh_from_db()
        self.assertNotIn(f'data-entry-id="{retire}"', s.text_html)
        self.assertIn(f'data-entry-id="{garde.pk}"', s.text_html)
        self.assertEqual(intacte.liens_version, avant)  # pas recalculée pour rien

    def test_homonyme_propose_nest_plus_propose(self):
        garde = PulaarEntry.objects.create(lemma="motdouble", dialect=self.autre.dialect, pos=self.autre.pos, source=self.autre.source)
        _, lot_ = envoyer(lot([entree("motdouble", pos="verbe")]))
        s = self.definition("ko motdouble")
        self.assertIn("data-alternatives", s.text_html)
        retirer_lot(lot_)
        s.refresh_from_db()
        self.assertIn(f'data-entry-id="{garde.pk}"', s.text_html)
        self.assertNotIn("data-alternatives", s.text_html)

    def test_trop_de_definitions_texte_simple_jusquau_deploiement(self):
        _, lot_ = envoyer(lot([entree("motunique")]))
        s = self.definition("ko motunique")
        with mock.patch("kaloum24_v2.pulaar.importer.MAX_SENS_RELIES_AU_RETRAIT", 0):
            retirer_lot(lot_)
        s.refresh_from_db()
        lot_.refresh_from_db()
        self.assertEqual((s.text_html, s.liens_version), ("", ""))  # affichée en texte, jamais de lien mort
        self.assertIn("1 définition(s) d'autres mots affichées sans liens", lot_.notes)
        call_command("hypertextualiser", stdout=__import__("io").StringIO())
        s.refresh_from_db()
        self.assertNotEqual(s.liens_version, "")
