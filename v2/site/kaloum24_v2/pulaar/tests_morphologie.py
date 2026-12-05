"""Parité Livio : exemples et traductions sous leur sens, conjugaison et morphologie (structure seule)."""
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import (PulaarConjugation, PulaarDialect, PulaarEntry, PulaarExample, PulaarPos, PulaarRoot,
                     PulaarSense, PulaarSource, PulaarTranslation, PulaarVerbalExtension, PulaarVoice)


class FicheParSensTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_pulaar", verbosity=0)
        src = PulaarSource.objects.create(name="Libre", rights_status="open_license")
        d = PulaarDialect.objects.get(code="fuf")
        cls.verbe = PulaarPos.objects.get(code="verbe")
        cls.e = PulaarEntry.objects.create(lemma="yahde", dialect=d, pos=cls.verbe, source=src)
        PulaarSense.objects.create(entry=cls.e, text="Sens premier yahde", sort_order=0)
        PulaarSense.objects.create(entry=cls.e, text="Sens deuxième yahde", sort_order=1)
        PulaarExample.objects.create(entry=cls.e, sense_number=2, text="Exemple du deux")
        PulaarExample.objects.create(entry=cls.e, text="Exemple sans numéro")
        PulaarTranslation.objects.create(entry=cls.e, sense_number=1, language_code="fra", term="aller")
        PulaarTranslation.objects.create(entry=cls.e, language_code="eng", term="go")

    def page(self):
        return self.client.get(reverse("pulaar:terme", args=[self.e.slug])).content.decode()

    def test_exemple_et_traduction_sous_leur_sens(self):
        html = self.page()
        self.assertLess(html.index("Sens deuxième yahde"), html.index("Exemple du deux"))
        self.assertLess(html.index("aller"), html.index("Sens deuxième yahde"))  # traduction du sens 1
        self.assertLess(html.index("Sens deuxième yahde"), html.index("Exemple sans numéro"))  # bloc général
        self.assertIn("<h2>Traductions</h2>", html)  # « go » sans numéro de sens

    def test_blocs_vides_masques(self):
        html = self.page()
        self.assertNotIn("Conjugaison", html)
        self.assertNotIn("Racine :", html)
        self.assertNotIn("Extensions :", html)

    def test_conjugaison_et_morphologie_affichees_si_remplies(self):
        voix = PulaarVoice.objects.create(code="v1", name_fr="Voix test")
        src = PulaarSource.objects.create(name="Grammaire citée", rights_status="open_license")
        PulaarConjugation.objects.create(entry=self.e, tense="Temps A", voice=voix, person="1sg", form="mi yahii",
                                         source=src, source_locator="p. 12")
        r = PulaarRoot.objects.create(form="yah", source=src)
        x = PulaarVerbalExtension.objects.create(marker="ir", name_fr="valeur test")
        self.e.root = r
        self.e.extensions.add(x)  # ParentalManyToManyField : écrit en base au save()
        self.e.save()
        html = self.page()
        self.assertIn("Conjugaison", html)
        self.assertIn("mi yahii", html)
        self.assertIn("Temps A", html)
        self.assertIn("Racine :", html)
        self.assertIn("-ir-", html)

    def test_aucune_donnee_inventee_au_semis(self):
        for m in (PulaarVoice, PulaarVerbalExtension, PulaarRoot, PulaarConjugation):
            self.assertEqual(m.objects.count(), 0, m.__name__)

    def test_edition_admin_avec_les_nouveaux_blocs(self):
        u = get_user_model().objects.create_superuser("adm", "a@b.c", "x")
        self.client.force_login(u)
        r = self.client.get(reverse("wagtailsnippets_pulaar_pulaarentry:edit", args=[self.e.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Forme conjuguée")
        self.assertContains(r, "Morphologie")
        for nom in ("pulaarvoice", "pulaarverbalextension", "pulaarroot"):
            self.assertEqual(self.client.get(reverse(f"wagtailsnippets_pulaar_{nom}:list")).status_code, 200)
