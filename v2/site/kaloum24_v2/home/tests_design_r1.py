"""Tests du Lot R1 (S0b+) : Design System k24-ds.css, nouvelle navigation 6 univers et pied de page."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from kaloum24_v2.compte.models import ProfilMembre


class RefonteFrontR1Tests(TestCase):
    def test_en_tete_pied_et_design_system_visiteur_anonyme(self):
        r = self.client.get(reverse("prix"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "home/k24-ds.css")
        self.assertContains(r, "k24-hdr")
        self.assertContains(r, "k24-ribbon")
        self.assertContains(r, "data-mobile-menu-toggle")
        self.assertContains(r, "data-mobile-menu-content")
        self.assertContains(r, "data-toggle-search-panel")
        # 5 univers principaux + liens communautaires
        self.assertContains(r, 'href="/actualites/"')
        self.assertContains(r, f'href="{reverse("prix")}"')
        self.assertContains(r, 'href="/galerie/"')
        self.assertContains(r, 'href="/pulaar/"')
        self.assertContains(r, f'href="{reverse("liste_contributeurs")}"')
        # Visiteur anonyme : Connexion, jamais /edition/
        self.assertContains(r, reverse("compte:connexion"))
        self.assertNotContains(r, reverse("edition:tableau_bord"))
        # Pied de page 4 colonnes & données ouvertes
        self.assertContains(r, "k24-ftr")
        self.assertContains(r, "TIADRA Consortium")
        self.assertContains(r, reverse("prix_export_json"))
        self.assertContains(r, reverse("prix_export_csv"))
        self.assertContains(r, reverse("compte:suivi"))

    def test_en_tete_contextuel_contributeur_verifie(self):
        User = get_user_model()
        user = User.objects.create_user(
            username="r1_contrib",
            email="r1@example.org",
            password="MotDePasseTresRobuste2026!",
            is_staff=False,
            is_superuser=False,
        )
        ProfilMembre.objects.create(
            user=user,
            nom_public="Aïssatou R1",
            role="contributeur",
            email_verifie=True,
            email_verifie_le=timezone.now(),
        )
        self.client.force_login(user)
        r = self.client.get(reverse("prix"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, reverse("edition:tableau_bord"))
        self.assertContains(r, reverse("compte:tableau"))

    def test_sw_precache_inclut_k24_ds_et_inter(self):
        r_sw = self.client.get(reverse("sw"))
        self.assertEqual(r_sw.status_code, 200)
        self.assertContains(r_sw, "k24-ds.css")
        self.assertContains(r_sw, "inter-400.woff2")


class RefontePresseR2Tests(TestCase):
    def setUp(self):
        from kaloum24_v2.home.models import HomePage
        from kaloum24_v2.news.models import ArticlePage, NewsListingPage
        from kaloum24_v2.utils.models import ArticleTopic, AuthorSnippet

        self.accueil = HomePage.objects.first()
        self.listing = NewsListingPage.objects.first()
        if not self.listing:
            self.listing = NewsListingPage(title="Actualités", slug="actualites-r2", introduction="Actus")
            self.accueil.add_child(instance=self.listing)
            self.listing.save_revision().publish()
        self.rubrique, _ = ArticleTopic.objects.get_or_create(slug="societe-r2", defaults={"title": "Société"})
        self.auteur, _ = AuthorSnippet.objects.get_or_create(title="Rédaction Kaloum24")
        self.article = ArticlePage(
            title="Conakry : nouvel aménagement portuaire",
            slug="conakry-amenagement-portuaire-r2",
            dateline="Conakry",
            introduction="Les travaux avancent sur la presqu'île de Kaloum.",
            body=[],
            author=self.auteur,
            topic=self.rubrique,
            live=True,
        )
        self.listing.add_child(instance=self.article)
        self.article.save_revision().publish()

    def test_une_immediate_sans_hero_bloquant_et_quatre_piliers(self):
        r = self.client.get(self.accueil.url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "k24-masthead")
        self.assertContains(r, "k24-piliers")
        self.assertContains(r, "k24-pulaar-band")
        self.assertContains(r, "Conakry : nouvel aménagement portuaire")
        self.assertNotContains(r, "immersif.js")
        self.assertNotContains(r, "Faites défiler")

    def test_listing_et_cartes_articles_refondus(self):
        r = self.client.get(self.listing.url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "k24-listing-head")
        self.assertContains(r, "k24-topic-pill")
        self.assertContains(r, "k24-artcard")
        self.assertContains(r, "Conakry : nouvel aménagement portuaire")
        self.assertNotContains(r, "bg-mackerel-300")

    def test_page_article_entete_editorial_propre(self):
        r = self.client.get(self.article.url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "k24-arthead")
        self.assertContains(r, "k24-arthead__title")
        self.assertContains(r, "Conakry : nouvel aménagement portuaire")
        self.assertContains(r, 'id="art-corps"')
        self.assertContains(r, 'id="commentaires"')
        self.assertNotContains(r, "bg-mackerel-300")
