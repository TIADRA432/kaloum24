"""Tests du Sprint S6 Lot 2 — Interface bilingue FR / EN."""
from django.test import TestCase
from django.urls import reverse

from kaloum24_v2.home.models import HomePage
from kaloum24_v2.news.models import ArticlePage, NewsListingPage
from kaloum24_v2.utils.i18n_site import COOKIE_LANGUE
from kaloum24_v2.utils.models import ArticleTopic, AuthorSnippet


class InterfaceBilingueS6Lot2Tests(TestCase):
    def test_francais_par_defaut_et_bascule_en_par_cookie(self):
        r_fr = self.client.get(reverse("prix"))
        self.assertEqual(r_fr.status_code, 200)
        self.assertContains(r_fr, '<html lang="fr">')
        self.assertContains(r_fr, "Prix &amp; Services")
        self.assertContains(r_fr, "S&#x27;inscrire aux nouveautés")

        r_switch = self.client.get(reverse("changer_langue_site", args=["en"]) + f"?next={reverse('prix')}")
        self.assertEqual(r_switch.status_code, 302)
        self.assertEqual(r_switch["Location"], reverse("prix"))
        self.assertEqual(r_switch.cookies[COOKIE_LANGUE].value, "en")

        r_en = self.client.get(reverse("prix"))
        self.assertEqual(r_en.status_code, 200)
        self.assertContains(r_en, '<html lang="en">')
        self.assertContains(r_en, "Prices &amp; Services")
        self.assertContains(r_en, "Subscribe to updates")
        self.assertContains(r_en, 'og:locale" content="en_US"')

    def test_anti_open_redirect_et_code_invalide(self):
        r_ext = self.client.get(
            reverse("changer_langue_site", args=["en"]) + "?next=https://evil.example/phish"
        )
        self.assertEqual(r_ext.status_code, 302)
        self.assertEqual(r_ext["Location"], "/")
        self.assertEqual(r_ext.cookies[COOKIE_LANGUE].value, "en")

        r_inv = self.client.get(reverse("changer_langue_site", args=["zz"]) + "?next=/meteo/")
        self.assertEqual(r_inv.status_code, 302)
        self.assertEqual(r_inv["Location"], "/meteo/")
        self.assertEqual(r_inv.cookies[COOKIE_LANGUE].value, "fr")

    def test_editorial_en_et_isolation_pulaar_et_sw(self):
        accueil = HomePage.objects.first()
        listing = NewsListingPage.objects.first()
        if not listing:
            listing = NewsListingPage(title="Actualités", slug="actualites-s6l2", introduction="Actus")
            accueil.add_child(instance=listing)
            listing.save_revision().publish()
        rubrique, _ = ArticleTopic.objects.get_or_create(slug="societe-s6l2", defaults={"title": "Société"})
        auteur, _ = AuthorSnippet.objects.get_or_create(title="Rédaction Kaloum24")

        art_fr = ArticlePage(
            title="Article FR S6L2",
            slug="article-fr-s6l2",
            body=[],
            author=auteur,
            topic=rubrique,
            langue="fr",
            groupe_traduction="grp-s6l2",
            live=True,
        )
        listing.add_child(instance=art_fr)
        art_fr.save_revision().publish()

        art_en = ArticlePage(
            title="Article EN S6L2",
            slug="article-en-s6l2",
            body=[],
            author=auteur,
            topic=rubrique,
            langue="en",
            groupe_traduction="grp-s6l2",
            live=True,
        )
        listing.add_child(instance=art_en)
        art_en.save_revision().publish()

        r_list = self.client.get(listing.url + "?ui_lang=en")
        self.assertEqual(r_list.status_code, 200)
        self.assertContains(r_list, "All languages")

        r_art = self.client.get(art_en.url + "?ui_lang=en")
        self.assertEqual(r_art.status_code, 200)
        self.assertContains(r_art, "Read this article in:")
        self.assertContains(r_art, "min read")

        # Isolation /pulaar/ (pas de k24-ds.css même avec cookie EN)
        self.client.cookies[COOKIE_LANGUE] = "en"
        r_pul = self.client.get(reverse("pulaar:accueil"))
        self.assertEqual(r_pul.status_code, 200)
        self.assertNotContains(r_pul, "home/k24-ds.css")

        # Service worker exclut /langue/
        r_sw = self.client.get(reverse("sw"))
        self.assertEqual(r_sw.status_code, 200)
        self.assertContains(r_sw, r"\/langue\/")
