import json
from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.core.mail import send_mail
from django.test import TestCase, override_settings
from django.urls import reverse

from kaloum24_v2.utils.avis import avertir_equipe

BREVO = "kaloum24_v2.utils.email_brevo.BrevoBackend"
URLOPEN = "kaloum24_v2.utils.email_brevo.urllib.request.urlopen"


@override_settings(EMAIL_BACKEND=BREVO, BREVO_API_KEY="cle-de-test")
class BrevoTests(TestCase):
    def test_envoi_par_https(self):
        with mock.patch(URLOPEN) as ouvrir:
            n = send_mail("Sujet", "Texte", "Kaloum24 <site@example.org>", ["a@example.org"],
                          html_message="<p>Texte</p>")
        self.assertEqual(n, 1)
        requete = ouvrir.call_args[0][0]
        self.assertTrue(requete.full_url.startswith("https://api.brevo.com/"))
        self.assertEqual(requete.get_header("Api-key"), "cle-de-test")
        charge = json.loads(requete.data)
        self.assertEqual(charge["sender"], {"email": "site@example.org", "name": "Kaloum24"})
        self.assertEqual(charge["to"], [{"email": "a@example.org"}])
        self.assertEqual(charge["textContent"], "Texte")
        self.assertEqual(charge["htmlContent"], "<p>Texte</p>")

    def test_panne_journalisee_sans_bloquer(self):
        with mock.patch(URLOPEN, side_effect=OSError("réseau")), self.assertLogs("kaloum24_v2.utils.email_brevo", level="ERROR"):
            avertir_equipe("Sujet", "Texte")


@override_settings(EMAILS_EQUIPE=["equipe@example.org"])
class AvisPropositionTests(TestCase):
    def test_proposition_pulaar_avertit_sans_donnees_personnelles(self):
        cache.clear()
        with mock.patch("kaloum24_v2.pulaar.views.ProposalForm") as Form:
            form = Form.return_value
            form.is_valid.return_value = True
            form.contenu.return_value = {}
            form.cleaned_data = {
                "term_lemma": "mot-test", "plural_form": "", "dialect": None, "pos": None,
                "domain": None, "justification": "", "contributor_name": "Nom Privé",
                "contributor_contact": "620000000", "show_name": False,
            }
            r = self.client.post(reverse("pulaar:proposer"), {})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        avis = mail.outbox[0]
        self.assertEqual(avis.to, ["equipe@example.org"])
        self.assertIn("mot-test", avis.subject)
        self.assertNotIn("620000000", avis.body)
        self.assertNotIn("Nom Privé", avis.body)
