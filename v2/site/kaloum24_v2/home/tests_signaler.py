"""Formulaire minimal « Signaler une erreur » (sans donnée personnelle)."""
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from .views import SIGNALEMENTS_PAR_HEURE


class SignalerErreurTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse("signaler_erreur")

    def test_get_et_filtre_url_externe(self):
        r = self.client.get(self.url, {"url": "/actualites/mon-article/", "titre": "Mon article"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "noindex")
        self.assertContains(r, "Mon article")
        self.assertContains(r, 'value="/actualites/mon-article/"')

        r_ext = self.client.get(self.url, {"url": "https://evil.example/x", "titre": "Test"})
        self.assertNotContains(r_ext, "evil.example")
        r_proto = self.client.get(self.url, {"url": "//evil.example/x", "titre": "Test"})
        self.assertNotContains(r_proto, "evil.example")

    @patch("kaloum24_v2.home.views.avertir_equipe")
    def test_post_valide_envoie_avis_et_redirige(self, mock_avis):
        r = self.client.post(self.url, {
            "page_url": "/actualites/mon-article/",
            "page_titre": "Mon article",
            "passage": "2024",
            "message": "L'année indiquée est 2025, pas 2024.",
        })
        self.assertEqual(r.status_code, 302)
        self.assertIn("envoye=1", r["Location"])
        mock_avis.assert_called_once()
        sujet, corps = mock_avis.call_args[0]
        self.assertIn("Mon article", sujet)
        self.assertIn("/actualites/mon-article/", corps)
        self.assertIn("2025", corps)
        r_ok = self.client.get(r["Location"])
        self.assertContains(r_ok, "transmis à la rédaction")

    @patch("kaloum24_v2.home.views.avertir_equipe")
    def test_honeypot_et_validation(self, mock_avis):
        r_bot = self.client.post(self.url, {"site_web": "spam.example", "message": "Message assez long"})
        self.assertEqual(r_bot.status_code, 302)
        mock_avis.assert_not_called()

        r_court = self.client.post(self.url, {"message": "trop"})
        self.assertEqual(r_court.status_code, 400)
        self.assertContains(r_court, "10 caractères", status_code=400)
        mock_avis.assert_not_called()

    @patch("kaloum24_v2.home.views.avertir_equipe")
    def test_limite_frequence(self, mock_avis):
        for _ in range(SIGNALEMENTS_PAR_HEURE):
            r = self.client.post(self.url, {"message": "Erreur constatée sur cette page."})
            self.assertEqual(r.status_code, 302)
        r_block = self.client.post(self.url, {"message": "Encore une erreur constatée."})
        self.assertEqual(r_block.status_code, 400)
        self.assertContains(r_block, "Trop de signalements", status_code=400)
        self.assertEqual(mock_avis.call_count, SIGNALEMENTS_PAR_HEURE)

    def test_sw_exclut_signaler_erreur(self):
        r = self.client.get("/sw.js")
        self.assertContains(r, "signaler-erreur")
