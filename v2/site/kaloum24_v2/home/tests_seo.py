"""Préparation SEO (2026-12-06) : descriptions, canonical, noindex, sitemap, données structurées."""
import json
import re

from django.core.management import call_command
from django.test import TestCase, override_settings

from kaloum24_v2.pulaar.models import (PulaarDialect, PulaarEntry, PulaarPos, PulaarSense, PulaarSource,
                                       PulaarTranslation)


def jsonld(html):
    """Objets JSON-LD de la page (un bloc peut contenir une liste d'objets)."""
    objets = []
    for bloc in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        d = json.loads(bloc)
        objets += d if isinstance(d, list) else [d]
    return objets


class DictionnaireSeoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_pulaar", verbosity=0)
        src = PulaarSource.objects.create(name="Libre", rights_status="open_license")
        d, nom = PulaarDialect.objects.get(code="fuf"), PulaarPos.objects.get(code="nom")
        cls.nagge = PulaarEntry.objects.create(lemma="nagge", dialect=d, pos=nom, source=src)
        PulaarSense.objects.create(entry=cls.nagge, text="Kulle ɗe ngalli </script> e wuro")
        PulaarTranslation.objects.create(entry=cls.nagge, language_code="fra", term="vache")
        cls.vide = PulaarEntry.objects.create(lemma="sansdef", dialect=d, pos=nom, source=src)

    def test_fiche_canonical_description_et_jsonld(self):
        r = self.client.get(f"/pulaar/terme/{self.nagge.slug}/?lang=ff&depuis=q%3Dx")
        html = r.content.decode()
        self.assertIn(f'<link rel="canonical" href="http://testserver/pulaar/terme/{self.nagge.slug}/">', html)
        self.assertIn('<meta name="description" content="nagge (nom) : Kulle', html)
        self.assertIn("en français : vache", html)
        self.assertIn('<meta name="robots" content="index, follow, max-image-preview:large">', html)
        self.assertNotIn("noindex", html)
        donnees = jsonld(html)  # le « </script> » du texte ne casse pas le JSON
        self.assertEqual(donnees[0]["@type"], "DefinedTerm")
        self.assertEqual(donnees[0]["name"], "nagge")
        self.assertIn("</script>", donnees[0]["description"])
        self.assertEqual(donnees[1]["@type"], "BreadcrumbList")
        self.assertIn("<title>nagge : définition en pulaar", html)

    def test_fiche_sans_definition_noindex(self):
        html = self.client.get(f"/pulaar/terme/{self.vide.slug}/").content.decode()
        self.assertIn('<meta name="robots" content="noindex, follow">', html)

    def test_recherche_et_filtres_noindex_index_alphabetique_indexable(self):
        for url in ("/pulaar/?q=nagge", "/pulaar/?cn=ngal", "/pulaar/?page=2"):
            self.assertIn('content="noindex, follow"', self.client.get(url).content.decode(), url)
        html = self.client.get("/pulaar/?lettre=N&lang=ff").content.decode()
        self.assertIn('<meta name="robots" content="index, follow, max-image-preview:large">', html)
        self.assertNotIn("noindex", html)
        self.assertIn('rel="canonical" href="http://testserver/pulaar/?lettre=N"', html)
        self.assertIn('rel="canonical" href="http://testserver/pulaar/"', self.client.get("/pulaar/?lang=ff").content.decode())

    def test_proposer_noindex(self):
        self.assertContains(self.client.get("/pulaar/proposer/"), 'content="noindex, follow"')

    def test_sitemap(self):
        xml = self.client.get("/sitemap.xml").content.decode()
        self.assertIn(f"/pulaar/terme/{self.nagge.slug}/</loc><lastmod>", xml)
        self.assertNotIn("sansdef", xml)
        for chemin in ("/revue-de-presse/", "/prix/", "/meteo/", "/convertisseur/"):
            self.assertIn(chemin, xml)

    @override_settings(GOOGLE_SITE_VERIFICATION="abc123", BING_SITE_VERIFICATION="def456")
    def test_codes_de_verification(self):
        for url in ("/", "/pulaar/"):
            html = self.client.get(url).content.decode()
            self.assertIn('name="google-site-verification" content="abc123"', html)
            self.assertIn('name="msvalidate.01" content="def456"', html)


class PagesWagtailSeoTests(TestCase):
    def test_accueil_sans_titre_en_double_et_avec_description(self):
        call_command("init_kaloum24", verbosity=0)  # accueil « Kaloum24 », site « Kaloum24 »
        html = self.client.get("/").content.decode()
        titre = re.search(r"<title>(.*?)</title>", html, re.S).group(1)
        self.assertNotIn("- Kaloum24", " ".join(titre.split()))
        self.assertIn('<meta name="description" content="Kaloum24 : l\'actualité en Guinée', html)

    def test_article_description_du_chapo_et_newsarticle(self):
        from kaloum24_v2.home.models import HomePage
        from kaloum24_v2.news.models import ArticlePage, NewsListingPage
        from kaloum24_v2.utils.models import ArticleTopic, AuthorSnippet

        liste = NewsListingPage(title="Actus", slug="actus-seo", introduction="x")
        HomePage.objects.first().add_child(instance=liste)
        liste.save_revision().publish()
        art = ArticlePage(title="Un titre", slug="un-titre-seo", introduction="Le chapô de l'article.", body=[],
                          author=AuthorSnippet.objects.create(title="Rédaction Kaloum24"),
                          topic=ArticleTopic.objects.create(title="Société", slug="societe-seo"))
        liste.add_child(instance=art)
        art.save_revision().publish()
        html = self.client.get(art.url).content.decode()
        self.assertIn('<meta name="description" content="Le chapô de l&#x27;article." />', html)
        donnees = jsonld(html)
        article = next(d for d in donnees if d["@type"] == "NewsArticle")
        self.assertEqual(article["headline"], "Un titre")
        self.assertNotIn("inLanguage", article)  # langue de l'article non connue de la page
        self.assertEqual(article["author"]["@type"], "Organization")
        self.assertIn("datePublished", article)
        self.assertTrue(article["image"][0].startswith("http"))
        fil = next(d for d in donnees if d["@type"] == "BreadcrumbList")
        self.assertEqual(fil["itemListElement"][-1]["name"], "Un titre")
