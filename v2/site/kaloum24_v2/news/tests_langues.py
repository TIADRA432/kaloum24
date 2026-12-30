"""Tests S6 Lot 1 : langue des articles, liens de traduction, hreflang et garde Web Speech."""
import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from wagtail.documents.models import Document
from wagtail.models import PageLogEntry

from kaloum24_v2.compte.models import ProfilMembre
from kaloum24_v2.home.models import HomePage
from kaloum24_v2.news.management.commands import publier_articles
from kaloum24_v2.news.models import ArticlePage, NewsListingPage
from kaloum24_v2.utils.models import ArticleTopic, AuthorSnippet


class _TextBuffer:
    def __init__(self):
        self.parts = []

    def write(self, s):
        self.parts.append(str(s))

    def getvalue(self):
        return "".join(self.parts)


class LanguesArticlesTests(TestCase):
    def setUp(self):
        self.home = HomePage.objects.first()
        self.listing = NewsListingPage(title="Actualités", slug="actualites-s6", introduction="Test")
        self.home.add_child(instance=self.listing)
        self.listing.save_revision().publish()

        self.auteur = AuthorSnippet.objects.create(title="Rédaction Kaloum24")
        self.topic_pulaar = ArticleTopic.objects.create(title="Pulaar", slug="pulaar")
        self.topic_eco = ArticleTopic.objects.create(title="Économie", slug="economie")
        self.topic_opinions = ArticleTopic.objects.create(
            title="Opinions & Tribunes", slug="opinions-tribunes"
        )

    def _creer_article(self, titre, slug, *, langue="fr", groupe="", topic=None, live=True, audio=None):
        page = ArticlePage(
            title=titre,
            slug=slug,
            introduction=f"Intro {langue}.",
            body=[("paragraph", f"<p>Corps en {langue}.</p>")],
            author=self.auteur,
            topic=topic or self.topic_pulaar,
            langue=langue,
            groupe_traduction=groupe,
            audio=audio,
            live=live,
        )
        self.listing.add_child(instance=page)
        rev = page.save_revision()
        if live:
            rev.publish()
        return page

    def test_ecouter_garde_web_speech_selon_langue(self):
        art_fr = self._creer_article("Article FR", "art-fr", langue="fr")
        art_en = self._creer_article("Article EN", "art-en", langue="en")
        art_ff = self._creer_article("Winndannde FF", "art-ff", langue="ff")

        # Français : barre Web Speech FR active
        r_fr = self.client.get(art_fr.url)
        self.assertContains(r_fr, 'data-ecouter-lang="fr"')
        self.assertContains(r_fr, "en français.")
        self.assertContains(r_fr, "ecouter.js")

        # Anglais : barre Web Speech EN active
        r_en = self.client.get(art_en.url)
        self.assertContains(r_en, 'data-ecouter-lang="en"')
        self.assertContains(r_en, "en anglais.")
        self.assertContains(r_en, "ecouter.js")

        # Pulaar sans audio humain : jamais de Web Speech ni ecouter.js
        r_ff = self.client.get(art_ff.url)
        self.assertNotContains(r_ff, "data-ecouter-lire")
        self.assertNotContains(r_ff, "ecouter.js")
        self.assertNotContains(r_ff, "<audio")

        # Pulaar avec audio humain : lecteur natif présent
        doc = Document.objects.create(title="Voix pulaar", file=ContentFile(b"ID3", name="ff.mp3"))
        art_ff_audio = self._creer_article("Winndannde Audio", "art-ff-audio", langue="ff", audio=doc)
        r_ff_audio = self.client.get(art_ff_audio.url)
        self.assertContains(r_ff_audio, "<audio")
        self.assertContains(r_ff_audio, "Version audio")
        self.assertNotContains(r_ff_audio, "data-ecouter-lire")
        self.assertNotContains(r_ff_audio, "ecouter.js")

    def test_selecteur_traductions_hreflang_jsonld_et_brouillon_exclu(self):
        groupe = "pulaar-infra-test"
        art_fr = self._creer_article("Au-delà du dictionnaire", "fr-infra", langue="fr", groupe=groupe)
        art_ff = self._creer_article("Ko ɓuri saggitorde", "ff-infra", langue="ff", groupe=groupe)
        art_en_draft = self._creer_article(
            "Beyond the dictionary (draft)", "en-infra-draft", langue="en", groupe=groupe, live=False
        )

        r_ff = self.client.get(art_ff.url)
        html = r_ff.content.decode("utf-8")

        self.assertIn('<meta property="og:locale" content="ff_GN">', html)
        self.assertIn('<header class="k24-arthead" lang="ff">', html)
        self.assertIn('<div id="art-corps" lang="ff"', html)
        self.assertIn('"inLanguage":"ff"', html)
        self.assertIn("Lire cet article en :", html)
        self.assertIn(f'href="{art_fr.url}"', html)
        self.assertIn('hreflang="fr"', html)
        self.assertIn('hreflang="ff"', html)
        # Le brouillon ne doit apparaître ni dans le sélecteur ni dans hreflang
        self.assertNotIn(art_en_draft.slug, html)
        self.assertNotIn('hreflang="en"', html)

    def test_listing_filtre_langue_et_badges_cartes(self):
        self._creer_article("Article Éco FR", "eco-fr", langue="fr", topic=self.topic_eco)
        self._creer_article("Article Pulaar EN", "pulaar-en", langue="en", topic=self.topic_pulaar)
        self._creer_article("Winndannde Pulaar FF", "pulaar-ff", langue="ff", topic=self.topic_pulaar)

        def _main(resp):
            texte = resp.content.decode("utf-8")
            return texte.split("<main", 1)[1].split("</main>", 1)[0]

        r_all = self.client.get(self.listing.url)
        main_all = _main(r_all)
        self.assertIn("Filtrer par langue", main_all)
        self.assertIn("Article Éco FR", main_all)
        self.assertIn("Article Pulaar EN", main_all)
        self.assertIn("Winndannde Pulaar FF", main_all)

        r_ff = self.client.get(f"{self.listing.url}?langue=ff")
        main_ff = _main(r_ff)
        self.assertIn("Winndannde Pulaar FF", main_ff)
        self.assertNotIn("Article Éco FR", main_ff)
        self.assertNotIn("Article Pulaar EN", main_ff)
        self.assertIn('lang="ff"', main_ff)

        # Filtre combiné rubrique + langue
        r_mix = self.client.get(f"{self.listing.url}?topic=pulaar&langue=en")
        main_mix = _main(r_mix)
        self.assertIn("Article Pulaar EN", main_mix)
        self.assertNotIn("Winndannde Pulaar FF", main_mix)
        self.assertNotIn("Article Éco FR", main_mix)

    def test_edition_synchronise_langue_et_groupe_traduction(self):
        User = get_user_model()
        user = User.objects.create_user(
            username="redacteur_s6", email="s6@example.org", password="secret-s6-password"
        )
        ProfilMembre.objects.create(
            user=user,
            nom_public="Rédacteur S6",
            email_verifie=True,
            role="editeur",
        )
        self.assertFalse(user.is_staff)
        self.client.force_login(user)

        resp = self.client.post(
            reverse("edition:nouvel_article"),
            {
                "titre": "Winndannde hesere e pulaar",
                "topic_id": str(self.topic_pulaar.pk),
                "dateline": "Labé",
                "langue": "ff",
                "groupe_traduction": "Dossier Éducation 2026",
                "introduction": "Chapô en pulaar.",
                "blocs_json": json.dumps([{"type": "paragraph", "text": "Loowdi winndannde."}]),
                "action": "publier",
            },
        )
        self.assertEqual(resp.status_code, 302)

        article = ArticlePage.objects.get(title="Winndannde hesere e pulaar")
        self.assertEqual(article.langue, "ff")
        self.assertEqual(article.groupe_traduction, "dossier-education-2026")
        self.assertEqual(article.editorial.langue, "ff")

    def test_publier_articles_applique_et_complete_langue_et_groupe(self):
        # Créer d'abord un article « déjà importé » sans langue ni groupe
        existant = self._creer_article(
            "Ko ɓuri saggitorde : waɗde pulaar tuugnorde diiwaan",
            "ko-buri-saggitorde-pulaar-tuugnorde-diiwaan",
            langue="fr",
            groupe="",
        )
        existant.save_revision(log_action=publier_articles.ACTION).publish()
        corps_initial = list(existant.body.raw_data)

        stdout = _TextBuffer()
        call_command("publier_articles", stdout=stdout)

        # L'article déjà importé doit recevoir langue=ff et groupe_traduction sans perdre son corps
        existant.refresh_from_db()
        self.assertEqual(existant.langue, "ff")
        self.assertEqual(existant.groupe_traduction, "pulaar-infrastructure-regionale")
        self.assertEqual(list(existant.body.raw_data), corps_initial)

        # Les autres articles créés à l'import reçoivent directement leurs métadonnées
        art_fr = ArticlePage.objects.get(slug="au-dela-du-dictionnaire-pulaar-infrastructure-regionale")
        art_en = ArticlePage.objects.get(slug="beyond-the-dictionary-pulaar-regional-infrastructure")
        art_alkule = ArticlePage.objects.get(slug="alkule-latin-potndinaade-no-pular-winndirtee")
        self.assertEqual(art_fr.langue, "fr")
        self.assertEqual(art_fr.groupe_traduction, "pulaar-infrastructure-regionale")
        self.assertEqual(art_en.langue, "en")
        self.assertEqual(art_en.groupe_traduction, "pulaar-infrastructure-regionale")
        self.assertEqual(art_alkule.langue, "ff")

        # Idempotence : second passage ne signale plus de backfill sur existant
        stdout2 = _TextBuffer()
        call_command("publier_articles", stdout=stdout2)
        self.assertIn("déjà importé, rien à faire.", stdout2.getvalue())
