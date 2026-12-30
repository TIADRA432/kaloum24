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


class RefonteServicesR3Tests(TestCase):
    def setUp(self):
        from kaloum24_v2.galerie.models import GaleriePage
        from kaloum24_v2.home.models import HomePage
        from kaloum24_v2.news.models import ArticlePage, NewsListingPage
        from kaloum24_v2.utils.models import ArticleTopic, AuthorSnippet

        self.accueil = HomePage.objects.first()
        self.listing = NewsListingPage.objects.first()
        if not self.listing:
            self.listing = NewsListingPage(title="Actualités", slug="actualites-r3", introduction="Actus")
            self.accueil.add_child(instance=self.listing)
            self.listing.save_revision().publish()
        self.rubrique, _ = ArticleTopic.objects.get_or_create(slug="societe-r3", defaults={"title": "Société"})
        self.auteur, _ = AuthorSnippet.objects.get_or_create(title="Rédaction Kaloum24")
        self.article = ArticlePage(
            title="Article R3 test harmonisation",
            slug="article-r3-harmonisation",
            dateline="Conakry",
            introduction="Chapô R3.",
            body=[],
            author=self.auteur,
            topic=self.rubrique,
            live=True,
        )
        self.listing.add_child(instance=self.article)
        self.article.save_revision().publish()

        self.galerie = GaleriePage.objects.first()
        if not self.galerie:
            self.galerie = GaleriePage(title="Guinée sur la carte", slug="galerie-r3", introduction="Photos citoyennes.")
            self.accueil.add_child(instance=self.galerie)
            self.galerie.save_revision().publish()

        User = get_user_model()
        self.editeur = User.objects.create_user(
            username="r3_editeur",
            email="r3_editeur@example.org",
            password="MotDePasseTresRobuste2026!",
            is_staff=False,
            is_superuser=False,
        )
        self.profil = ProfilMembre.objects.create(
            user=self.editeur,
            nom_public="Mamadou R3",
            role="editeur",
            profil_public=True,
            email_verifie=True,
            email_verifie_le=timezone.now(),
        )

    def test_article_commentaires_et_signalement_sans_inline_style(self):
        r = self.client.get(self.article.url)
        self.assertEqual(r.status_code, 200)
        html = r.content.decode("utf-8")
        self.assertIn("k24-report", html)
        self.assertIn("k24-comm", html)
        comm_part = html.split('id="commentaires"', 1)[1].split("</section>", 1)[0]
        self.assertNotIn('style="', comm_part)

    def test_contributeurs_suivi_et_compte_harmonises(self):
        r_contrib = self.client.get(reverse("liste_contributeurs"))
        self.assertEqual(r_contrib.status_code, 200)
        self.assertContains(r_contrib, "k24-uhead--nuit")
        self.assertContains(r_contrib, "k24-cpt-card")
        self.assertContains(r_contrib, "Mamadou R3")

        r_suivi = self.client.get(reverse("compte:suivi"))
        self.assertEqual(r_suivi.status_code, 200)
        self.assertContains(r_suivi, "k24-cpt-wrap")

        self.client.force_login(self.editeur)
        r_compte = self.client.get(reverse("compte:tableau"))
        self.assertEqual(r_compte.status_code, 200)
        self.assertContains(r_compte, "k24-cpt-wrap")
        self.assertContains(r_compte, "k24-cpt-field-label")

    def test_edition_non_staff_tableaux_responsives(self):
        self.client.force_login(self.editeur)
        r_tb = self.client.get(reverse("edition:tableau_bord"))
        self.assertEqual(r_tb.status_code, 200)
        self.assertContains(r_tb, "k24-table-wrap")
        self.assertContains(r_tb, "k24-ed-table")

        r_prix = self.client.get(reverse("edition:prix_moderation"))
        self.assertEqual(r_prix.status_code, 200)
        self.assertContains(r_prix, "k24-ed-wrap")

    def test_galerie_et_prix_signaler_harmonises(self):
        r_gal = self.client.get(self.galerie.url)
        self.assertEqual(r_gal.status_code, 200)
        self.assertContains(r_gal, "k24-uhead--fouta")

        r_contrib = self.client.get(f"{self.galerie.url}contribuer/")
        self.assertEqual(r_contrib.status_code, 200)
        self.assertContains(r_contrib, "k24-uhead--fouta")
        self.assertContains(r_contrib, "gal-libelle")

        r_sign = self.client.get(reverse("prix_signaler"))
        self.assertEqual(r_sign.status_code, 200)
        self.assertContains(r_sign, "k24-cpt-wrap--flush")
        html = r_sign.content.decode("utf-8")
        shell = html.split("horus-shell", 1)[1].split("</main>", 1)[0]
        self.assertNotIn('style="', shell)


class RefonteA11yPwaR4Tests(TestCase):
    def test_skip_link_et_ancre_main_content(self):
        r = self.client.get(reverse("prix"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'class="k24-skip" href="#main-content"')
        self.assertContains(r, 'id="main-content"')

    def test_sw_precache_r4_et_exclusion_api(self):
        r_sw = self.client.get(reverse("sw"))
        self.assertEqual(r_sw.status_code, 200)
        self.assertContains(r_sw, "k24-ds.css")
        self.assertContains(r_sw, "inter-400.woff2")
        self.assertContains(r_sw, "inter-600.woff2")
        self.assertContains(r_sw, "horus.css")
        self.assertContains(r_sw, r"/^\/api\//")

    def test_css_accessibilite_et_budget_poids(self):
        from pathlib import Path
        from django.conf import settings

        base = Path(settings.BASE_DIR) / "kaloum24_v2"
        ds = base / "home" / "static" / "home" / "k24-ds.css"
        k24 = base / "home" / "static" / "home" / "k24.css"
        horus = base / "prix" / "static" / "prix" / "horus.css"
        ds_txt = ds.read_text(encoding="utf-8")
        self.assertIn(".k24-skip", ds_txt)
        self.assertIn(":focus-visible", ds_txt)
        self.assertIn("prefers-reduced-motion: reduce", ds_txt)
        self.assertLessEqual(ds.stat().st_size, 45 * 1024)
        self.assertLessEqual(k24.stat().st_size, 30 * 1024)
        self.assertLessEqual(horus.stat().st_size, 20 * 1024)

    def test_isolation_pulaar_sans_k24_ds(self):
        r = self.client.get("/pulaar/")
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, "home/k24-ds.css")
