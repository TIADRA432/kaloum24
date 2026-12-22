import json

from django.core.management import call_command
from django.test import TestCase

from kaloum24_v2.news.management.commands.publier_articles import DOSSIER
from kaloum24_v2.news.models import ArticlePage, NewsListingPage
from kaloum24_v2.utils.models import ArticleTopic, AuthorSnippet

FICHIER = DOSSIER / "alkule-latin-potndinaade.json"


class PublierArticlesTests(TestCase):
    def setUp(self):
        call_command("init_kaloum24", verbosity=0)
        self.doc = json.loads(FICHIER.read_text(encoding="utf-8"))

    def test_creation_et_publication(self):
        call_command("publier_articles", verbosity=0)
        page = ArticlePage.objects.get(slug=self.doc["slug"])
        self.assertTrue(page.live)
        self.assertEqual(page.topic.title, "Pulaar")
        r = self.client.get(page.url)
        self.assertEqual(r.status_code, 200)
        for attendu in ("Alkule laaɓɗe (Voyelles)", "<table", "baaba", "Batu Niamey (1978)", "min de lecture"):
            self.assertContains(r, attendu)
        # Rien du matériel de l'assistant ne doit se retrouver dans l'article.
        for interdit in ("Wagtail", "JSON / HTML", "Geɗe kuutorteeɗe", "Ɓanndu Winndannde"):
            self.assertNotContains(r, interdit)

    def test_page_existante_remplacee_avec_redirection(self):
        listing = NewsListingPage.objects.get()
        autre = AuthorSnippet.objects.create(title="Une autre signature")
        ancienne = ArticlePage(
            title=self.doc["title"], slug=self.doc["ancien_slug"], topic=ArticleTopic.objects.get(title="Société"),
            author=autre, introduction="brouillon", body=json.dumps([{"type": "paragraph", "value": "<p>vieux</p>"}]),
        )
        listing.add_child(instance=ancienne)
        ancienne.save_revision().publish()

        call_command("publier_articles", verbosity=0)
        self.assertEqual(ArticlePage.objects.filter(title=self.doc["title"]).count(), 1)  # pas de doublon
        page = ArticlePage.objects.get(title=self.doc["title"])
        self.assertEqual(page.pk, ancienne.pk)
        self.assertEqual(page.slug, self.doc["slug"])
        self.assertEqual(page.author, autre)  # signature et rubrique conservées
        self.assertEqual(page.topic.title, "Société")
        self.assertEqual(page.introduction, self.doc["introduction"])
        self.assertIn("table", [b.block_type for b in page.body])
        self.assertGreater(page.revisions.count(), 1)  # l'historique est conservé
        r = self.client.get(f"{listing.url}{self.doc['ancien_slug']}/")
        self.assertIn(r.status_code, (301, 302))
        self.assertEqual(self.client.get(page.url).status_code, 200)

    def test_import_unique_ne_reecrit_pas_le_travail_de_l_equipe(self):
        call_command("publier_articles", verbosity=0)
        page = ArticlePage.objects.get(slug=self.doc["slug"])
        page.introduction = "Corrigé par la rédaction"
        page.save_revision().publish()
        call_command("publier_articles", verbosity=0)
        page.refresh_from_db()
        self.assertEqual(page.introduction, "Corrigé par la rédaction")
        self.assertEqual(ArticlePage.objects.filter(title=self.doc["title"]).count(), 1)

    def test_nouvelle_version_met_a_jour_le_corps_seulement(self):
        import pathlib
        import tempfile

        from kaloum24_v2.news.management.commands import publier_articles as cmd

        call_command("publier_articles", verbosity=0)
        page = ArticlePage.objects.get(slug=self.doc["slug"])
        autre = AuthorSnippet.objects.create(title="Signature de l'équipe")
        page.author = autre
        page.introduction = "Corrigé par la rédaction"
        page.save_revision().publish()
        call_command("publier_articles", verbosity=0)  # même version : rien ne bouge
        page.refresh_from_db()
        self.assertEqual(page.introduction, "Corrigé par la rédaction")

        nouveau = {**self.doc, "version": 2, "introduction": "Nouvelle introduction"}
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "a.json").write_text(json.dumps(nouveau), encoding="utf-8")
            ancien, cmd.DOSSIER = cmd.DOSSIER, pathlib.Path(d)
            try:
                call_command("publier_articles", verbosity=0)
                page.introduction = "Encore corrigé"
                page.save_revision().publish()
                call_command("publier_articles", verbosity=0)  # idempotent
            finally:
                cmd.DOSSIER = ancien
        page.refresh_from_db()
        self.assertEqual(page.introduction, "Encore corrigé")
        self.assertEqual(page.author, autre)

    def test_version_avec_image_absente_est_reportee(self):
        import pathlib
        import tempfile

        from kaloum24_v2.news.management.commands import publier_articles as cmd

        call_command("publier_articles", verbosity=0)
        nouveau = {**self.doc, "version": 2, "introduction": "Ne doit pas s'appliquer",
                   "body": self.doc["body"] + [{"type": "image", "value": {"image": "IMG_0000", "caption": "x"}}]}
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "a.json").write_text(json.dumps(nouveau), encoding="utf-8")
            ancien, cmd.DOSSIER = cmd.DOSSIER, pathlib.Path(d)
            try:
                call_command("publier_articles", verbosity=0)
            finally:
                cmd.DOSSIER = ancien
        page = ArticlePage.objects.get(slug=self.doc["slug"])
        self.assertEqual(page.introduction, self.doc["introduction"])

    def _avec_dossier(self, doc):
        import pathlib
        import tempfile

        from kaloum24_v2.news.management.commands import publier_articles as cmd

        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "a.json").write_text(json.dumps(doc), encoding="utf-8")
            ancien, cmd.DOSSIER = cmd.DOSSIER, pathlib.Path(d)
            try:
                call_command("publier_articles", verbosity=0)
            finally:
                cmd.DOSSIER = ancien

    def test_creation_sans_image_puis_reprise_apres_envoi(self):
        from wagtail.images import get_image_model
        from wagtail.images.tests.utils import get_test_image_file

        doc = {**self.doc, "slug": "essai-images", "title": "Essai images", "version": 1}
        doc.pop("ancien_slug", None)
        doc["body"] = self.doc["body"] + [{"type": "image", "value": {"image": "IMG_0001", "caption": "x"}}]
        self._avec_dossier(doc)
        page = ArticlePage.objects.get(slug="essai-images")
        self.assertTrue(page.live)
        self.assertEqual(self.client.get(page.url).status_code, 200)
        self.assertNotIn("IMG_0001", json.dumps(list(page.body.raw_data)))
        # Toujours sans image : rien ne change, pas d'erreur.
        self._avec_dossier(doc)
        # L'image est envoyée dans l'admin : le build suivant la rattache.
        get_image_model().objects.create(title="IMG_0001", file=get_test_image_file())
        self._avec_dossier(doc)
        page = ArticlePage.objects.get(slug="essai-images")
        self.assertIn("image", [b["type"] for b in page.body.raw_data])
        self.assertEqual(self.client.get(page.url).status_code, 200)


class RubriquesTests(TestCase):
    def test_catalogue_cree_sans_doublon_et_rubriques_vides_masquees(self):
        from kaloum24_v2.utils.rubriques import RUBRIQUES

        call_command("init_kaloum24", verbosity=0)
        call_command("init_kaloum24", verbosity=0)
        self.assertGreaterEqual(ArticleTopic.objects.count(), 100)
        self.assertEqual(ArticleTopic.objects.filter(title__in=RUBRIQUES).count(), len(RUBRIQUES))
        # Aucune rubrique vide n'apparaît dans la liste des flux publics.
        r = self.client.get("/flux-rss/")
        if r.status_code == 200:
            self.assertNotContains(r, "Astronomie")
