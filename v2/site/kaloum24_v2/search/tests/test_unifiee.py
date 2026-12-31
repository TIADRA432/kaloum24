"""Recherche du site : articles + dictionnaire + revue de presse. Données factices."""
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from wagtail.models import Site

from kaloum24_v2.news.models import ArticlePresse, SourcePresse
from kaloum24_v2.pulaar.models import PulaarDialect, PulaarEntry, PulaarPos, PulaarSense, PulaarSource
from kaloum24_v2.standardpages.models import StandardPage


class RechercheUnifieeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        site = Site.objects.get(is_default_site=True)
        site.hostname = "testserver"
        site.save()
        call_command("seed_pulaar", verbosity=0)
        d, nom = PulaarDialect.objects.get(code="fuf"), PulaarPos.objects.get(code="nom")
        libre = PulaarSource.objects.create(name="Libre", rights_status="open_license")
        verifier = PulaarSource.objects.create(name="À vérifier", rights_status="to_check")
        cls.pub = PulaarEntry.objects.create(lemma="Ɗemngal", dialect=d, pos=nom, source=libre)
        PulaarSense.objects.create(entry=cls.pub, text="ɗemngal makko")
        cls.prive = PulaarEntry.objects.create(lemma="Ɗemngalpriv", dialect=d, pos=nom, source=verifier)
        src = SourcePresse.objects.create(nom="Média test", site="https://exemple.test", flux="https://exemple.test/rss")
        ArticlePresse.objects.create(source=src, titre="Économie : le prix du riz baisse",
                                     lien="https://exemple.test/a", publie_le=timezone.now())
        cls.url = reverse("search")

    def test_dictionnaire_public_trouve_sans_lettres_speciales(self):
        r = self.client.get(self.url, {"query": "demngal"})
        self.assertContains(r, "Dictionnaire pulaar")
        self.assertContains(r, "Ɗemngal")

    def test_entree_non_publique_cachee_au_public_visible_pour_l_equipe(self):
        r = self.client.get(self.url, {"query": "demngalpriv"})
        self.assertNotContains(r, "Ɗemngalpriv")
        self.assertContains(r, "Aucun résultat")
        staff = get_user_model().objects.create_user("eq", "e@e.test", "x", is_staff=True)
        self.client.force_login(staff)
        r = self.client.get(self.url, {"query": "demngalpriv"})
        self.assertContains(r, "Ɗemngalpriv")
        self.assertContains(r, "non public")

    def test_revue_de_presse_sans_accents(self):
        r = self.client.get(self.url, {"query": "economie"})
        self.assertContains(r, "Revue de presse")
        self.assertContains(r, "le prix du riz baisse")

    def test_requete_vide_et_sans_resultat(self):
        self.assertContains(self.client.get(self.url), "Rechercher")
        self.assertContains(self.client.get(self.url, {"query": "zzzqqq"}), "Aucun résultat")

    def test_corps_des_pages_sans_accents(self):
        racine = Site.objects.get(is_default_site=True).root_page
        page = racine.add_child(instance=StandardPage(
            title="Scrutin", introduction="Les élections à Labé : l'œil des observateurs.", slug="scrutin"))
        page.save_revision().publish()
        brouillon = racine.add_child(instance=StandardPage(
            title="Caché", introduction="élections secrètes", slug="cache", live=False))
        for saisie in ("elections", "labe oeil", "ÉLECTIONS"):
            r = self.client.get(self.url, {"query": saisie})
            self.assertEqual([p.pk for p in r.context["search_results"]], [page.pk], saisie)
        self.assertNotIn(brouillon.pk, [p.pk for p in r.context["search_results"]])
        self.assertEqual(list(self.client.get(self.url, {"query": "elections mamou"}).context["search_results"]), [])

    def test_compteur_total(self):
        r = self.client.get(self.url, {"query": "demngal"})
        self.assertEqual(r.context["total_resultats"], 1)
