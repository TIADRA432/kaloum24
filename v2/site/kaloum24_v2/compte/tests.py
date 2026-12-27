"""Tests de l'espace membre public /compte/ (U1 : auth, Brevo, isolation admin, profil, suppression)."""
import re
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from kaloum24_v2.audience.collecte import chemin_valide

from .models import JetonEmail, ProfilMembre


def _extraire_lien(corps, motif):
    m = re.search(motif, corps)
    assert m, f"Lien introuvable dans : {corps}"
    return m.group(0)


class ComptePublicTests(TestCase):
    def setUp(self):
        cache.clear()
        mail.outbox.clear()
        self.url_inscr = reverse("compte:inscription")
        self.url_login = reverse("compte:connexion")
        self.url_tableau = reverse("compte:tableau")

    def _inscrire(self, email="mariama@example.org", nom="Mariama Diallo", mdp="MotDePasseSolide!2026"):
        return self.client.post(self.url_inscr, {
            "nom_public": nom,
            "email": email,
            "password1": mdp,
            "password2": mdp,
            "ville": "Labé",
            "pays": "Guinée",
            "accord_cgu": "on",
        })

    def test_parcours_complet_inscription_verification_et_isolation_admin(self):
        r = self._inscrire()
        self.assertEqual(r.status_code, 302)
        self.assertIn("envoye=1", r["Location"])

        User = get_user_model()
        user = User.objects.get(email="mariama@example.org")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        profil = user.profil_membre
        self.assertFalse(profil.email_verifie)
        self.assertEqual(profil.role, "membre")

        # Avant vérification : profil public 404 et connexion bloquée
        self.assertEqual(self.client.get(reverse("compte:profil_public", args=[profil.slug])).status_code, 404)
        r_login_avant = self.client.post(self.url_login, {
            "email": "mariama@example.org",
            "password": "MotDePasseSolide!2026",
        })
        self.assertEqual(r_login_avant.status_code, 400)
        self.assertContains(r_login_avant, "Renvoyer le lien", status_code=400)

        # E-mail Brevo envoyé avec lien de vérification
        self.assertEqual(len(mail.outbox), 1)
        lien_verif = _extraire_lien(mail.outbox[0].body, r"/compte/verifier/[A-Za-z0-9_\-]+/")
        r_verif = self.client.get(lien_verif)
        self.assertEqual(r_verif.status_code, 302)
        self.assertEqual(r_verif["Location"], self.url_tableau)

        profil.refresh_from_db()
        self.assertTrue(profil.email_verifie)
        self.assertIsNotNone(profil.email_verifie_le)

        # Rejeu du jeton refusé
        self.assertEqual(self.client.get(lien_verif).status_code, 400)

        # Isolation stricte : un membre public est BLOQUÉ sur /admin/ et /django-admin/
        for chemin_admin in ("/admin/", "/django-admin/"):
            r_adm = self.client.get(chemin_admin)
            self.assertNotEqual(r_adm.status_code, 200, chemin_admin)

        # Profil public visible sans JAMAIS exposer l'adresse e-mail
        r_pub = self.client.get(reverse("compte:profil_public", args=[profil.slug]))
        self.assertEqual(r_pub.status_code, 200)
        self.assertContains(r_pub, "Mariama Diallo")
        self.assertContains(r_pub, "Labé")
        self.assertNotContains(r_pub, "mariama@example.org")

        # Édition du profil : masquage du profil public
        r_edit = self.client.post(self.url_tableau, {
            "action": "profil",
            "nom_public": "Mariama D.",
            "bio": "Correspondante locale",
            "ville": "Conakry",
            "pays": "Guinée",
            "langues": ["fr", "ff"],
        })
        self.assertEqual(r_edit.status_code, 302)
        profil.refresh_from_db()
        self.assertFalse(profil.profil_public)
        self.assertEqual(profil.langues, ["ff", "fr"])
        self.assertEqual(self.client.get(reverse("compte:profil_public", args=[profil.slug])).status_code, 404)

    def test_validations_honeypot_et_anti_enumeration(self):
        # Honeypot
        r_bot = self.client.post(self.url_inscr, {
            "site_web": "spam.example",
            "nom_public": "Bot",
            "email": "bot@example.org",
            "password1": "MotDePasseSolide!2026",
            "password2": "MotDePasseSolide!2026",
            "accord_cgu": "on",
        })
        self.assertEqual(r_bot.status_code, 302)
        self.assertEqual(ProfilMembre.objects.count(), 0)

        # Sans accord CGU
        r_cgu = self.client.post(self.url_inscr, {
            "nom_public": "Test",
            "email": "t@example.org",
            "password1": "MotDePasseSolide!2026",
            "password2": "MotDePasseSolide!2026",
        })
        self.assertEqual(r_cgu.status_code, 400)

        # Mot de passe trop court
        r_court = self.client.post(self.url_inscr, {
            "nom_public": "Test",
            "email": "t@example.org",
            "password1": "court",
            "password2": "court",
            "accord_cgu": "on",
        })
        self.assertEqual(r_court.status_code, 400)

        # Renvoi vérification sur adresse inconnue : même redirection neutre, 0 e-mail
        r_renvoi = self.client.post(reverse("compte:renvoyer_verification"), {"email": "inconnu@example.org"})
        self.assertEqual(r_renvoi.status_code, 302)
        self.assertEqual(len(mail.outbox), 0)

    @patch("kaloum24_v2.compte.views.avertir_equipe")
    def test_demande_contributeur_et_approbation_sans_staff(self, mock_avis):
        self._inscrire(email="ibrahima@example.org", nom="Ibrahima Sow")
        lien = _extraire_lien(mail.outbox[0].body, r"/compte/verifier/[A-Za-z0-9_\-]+/")
        self.client.get(lien)

        # Demande trop courte refusée
        r_court = self.client.post(self.url_tableau, {"action": "demander_contributeur", "motivation": "trop court"})
        self.assertEqual(r_court.status_code, 400)
        mock_avis.assert_not_called()

        # Demande valide : avis équipe sans e-mail privé
        r_ok = self.client.post(self.url_tableau, {
            "action": "demander_contributeur",
            "motivation": "Je souhaite couvrir l'actualité économique et culturelle de Kankan.",
        })
        self.assertEqual(r_ok.status_code, 302)
        mock_avis.assert_called_once()
        _, corps_avis = mock_avis.call_args[0]
        self.assertNotIn("ibrahima@example.org", corps_avis)

        profil = ProfilMembre.objects.get(nom_public="Ibrahima Sow")
        self.assertTrue(profil.demande_contributeur)

        # Approbation par le super-utilisateur dans /admin/membres/
        User = get_user_model()
        admin = User.objects.create_superuser(username="boss_u1", email="boss@example.org", password="x" * 12)
        self.client.force_login(admin)
        url_admin = reverse("compte_admin_membres")
        r_page = self.client.get(url_admin)
        self.assertEqual(r_page.status_code, 200)
        self.assertIn("no-store", r_page["Cache-Control"])
        self.assertContains(r_page, "Ibrahima Sow")

        self.client.post(url_admin, {"profil_id": profil.pk, "action": "approuver"})
        profil.refresh_from_db()
        profil.user.refresh_from_db()
        self.assertEqual(profil.role, "contributeur")
        self.assertTrue(profil.est_contributeur)
        self.assertFalse(profil.demande_contributeur)
        # Isolation toujours garantie après approbation !
        self.assertFalse(profil.user.is_staff)
        self.assertFalse(profil.user.is_superuser)

        self.client.force_login(profil.user)
        self.assertNotEqual(self.client.get("/admin/").status_code, 200)

    def test_reinitialisation_mdp_et_suppression_autonome(self):
        self._inscrire(email="fatou@example.org", nom="Fatou Barry")
        lien = _extraire_lien(mail.outbox[0].body, r"/compte/verifier/[A-Za-z0-9_\-]+/")
        self.client.get(lien)
        self.client.post(reverse("compte:deconnexion"))
        mail.outbox.clear()

        # Mot de passe oublié
        r_req = self.client.post(reverse("compte:mdp_oublie"), {"email": "fatou@example.org"})
        self.assertEqual(r_req.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        lien_reinit = _extraire_lien(mail.outbox[0].body, r"/compte/mot-de-passe/reinit/[A-Za-z0-9_\-]+/")

        r_set = self.client.post(lien_reinit, {
            "password1": "NouveauMotDePasse#2027",
            "password2": "NouveauMotDePasse#2027",
        })
        self.assertEqual(r_set.status_code, 302)
        self.assertEqual(r_set["Location"], self.url_login)

        # Connexion avec le nouveau mot de passe
        r_log = self.client.post(self.url_login, {
            "email": "fatou@example.org",
            "password": "NouveauMotDePasse#2027",
        })
        self.assertEqual(r_log.status_code, 302)

        # Suppression autonome : refus mauvais mot de passe
        url_suppr = reverse("compte:supprimer")
        self.assertEqual(self.client.post(url_suppr, {"password": "faux", "confirme": "1"}).status_code, 400)
        self.assertEqual(ProfilMembre.objects.count(), 1)

        # Suppression autonome valide
        r_del = self.client.post(url_suppr, {"password": "NouveauMotDePasse#2027", "confirme": "1"})
        self.assertEqual(r_del.status_code, 200)
        self.assertContains(r_del, "définitivement supprimés")
        self.assertEqual(ProfilMembre.objects.count(), 0)
        self.assertEqual(JetonEmail.objects.count(), 0)

    def test_sw_et_audience_excluent_compte(self):
        r = self.client.get("/sw.js")
        self.assertContains(r, r"\/compte\/")
        self.assertEqual(chemin_valide("/compte/verifier/secret/"), "")

    def test_u2_suivi_anonyme_rattachement_et_retrait_photo(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.core.management import call_command
        from django.test import override_settings

        from kaloum24_v2.galerie.models import PhotoGeo
        from kaloum24_v2.galerie.tests.outils import MEDIA, photo as make_photo
        from kaloum24_v2.interaction.models import InformationLecteur

        with override_settings(MEDIA_ROOT=MEDIA):
            call_command("init_kaloum24", verbosity=0)
            call_command("init_galerie", verbosity=0)

            # 1. Envoi anonyme « J'ai une info » → code de suivi consultable sans compte
            r_info = self.client.post(reverse("j_ai_une_info"), {
                "sujet": "Pont endommagé à Coyah",
                "message": "Le tablier du pont est fissuré depuis les fortes pluies.",
                "nom": "Anonyme Privé",
                "contact": "secret@example.org",
                "accord_recontact": "on",
            })
            self.assertEqual(r_info.status_code, 302)
            inf = InformationLecteur.objects.get()
            self.assertTrue(inf.code_suivi.startswith("K24-"))

            r_suivi_inf = self.client.get(reverse("compte:suivi_code", args=[inf.code_suivi]))
            self.assertEqual(r_suivi_inf.status_code, 200)
            self.assertContains(r_suivi_inf, "Pont endommagé à Coyah")
            self.assertNotContains(r_suivi_inf, "secret@example.org")
            self.assertEqual(self.client.get(reverse("compte:suivi_code", args=["K24-00000000"])).status_code, 404)

            # 2. Membre connecté publie directement une photo → rattachée + visible dans /compte/ et profil public
            self._inscrire(email="ousmane@example.org", nom="Ousmane Bah")
            lien = _extraire_lien(mail.outbox[-1].body, r"/compte/verifier/[A-Za-z0-9_\-]+/")
            self.client.get(lien)

            r_get_gal = self.client.get("/galerie/contribuer/")
            self.assertContains(r_get_gal, 'value="Ousmane Bah"')

            fichier = SimpleUploadedFile("port.jpg", make_photo(gps=(9.55, -13.66)), content_type="image/jpeg")
            r_up = self.client.post("/galerie/contribuer/", {
                "photo": fichier,
                "titre": "Port de Boulbinet",
                "nom_lieu": "Kaloum",
                "credit": "Ousmane Bah",
                "licence": "cc-by-4.0",
                "precision": "approx",
                "droits": "on",
                "site_web": "",
            }, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
            self.assertEqual(r_up.status_code, 200)
            ph = PhotoGeo.objects.get(titre="Port de Boulbinet")
            self.assertEqual(ph.statut, PhotoGeo.PUBLIEE)
            self.assertEqual(ph.auteur.email, "ousmane@example.org")

            # Suivi par code + espace /compte/ + profil public
            r_suivi_ph = self.client.get(reverse("compte:suivi_code", args=[ph.code_suivi]))
            self.assertContains(r_suivi_ph, "Port de Boulbinet")
            self.assertContains(r_suivi_ph, f"/galerie/#photo-{ph.pk}")
            self.assertContains(self.client.get(self.url_tableau), "Port de Boulbinet")
            self.assertContains(self.client.get(reverse("compte:profil_public", args=[ph.auteur.profil_membre.slug])), "Port de Boulbinet")

            # 3. Signalement a posteriori : 3 IP distinctes mettent automatiquement la photo en attente
            for ip in ("10.0.1.1", "10.0.1.2", "10.0.1.3"):
                self.client.post(f"/galerie/signaler/{ph.pk}/", HTTP_X_FORWARDED_FOR=ip)
            ph.refresh_from_db()
            self.assertEqual(ph.nb_signalements, 3)
            self.assertEqual(ph.statut, PhotoGeo.EN_ATTENTE)

            # 4. Republication puis retrait autonome par l'auteur depuis /compte/
            ph.statut = PhotoGeo.PUBLIEE
            ph.save(update_fields=["statut"])
            self.client.post(self.url_tableau, {"action": "retirer_photo", "photo_id": ph.pk})
            ph.refresh_from_db()
            self.assertEqual(ph.statut, PhotoGeo.REJETEE)
