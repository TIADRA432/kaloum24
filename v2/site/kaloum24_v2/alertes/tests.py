import base64
import json
import os
from datetime import datetime, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from wagtail.models import Page

from . import envoi
from .admin_views import nouvelles_cles
from .models import Abonnement, Alerte

CLES = nouvelles_cles()
ACTIF = override_settings(VAPID_PUBLIC_KEY=CLES["VAPID_PUBLIC_KEY"], VAPID_PRIVATE_KEY=CLES["VAPID_PRIVATE_KEY"],
                          VAPID_CONTACT="mailto:test@example.org", ALERTES_EN_ARRIERE_PLAN=False)
ENDPOINT = "https://fcm.googleapis.com/fcm/send/abc"


def b64(octets):
    return base64.urlsafe_b64encode(octets).rstrip(b"=").decode()


def cles_navigateur():
    publique = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return {"p256dh": b64(publique), "auth": b64(os.urandom(16))}


@ACTIF
class AbonnementTests(TestCase):
    def setUp(self):
        cache.clear()

    def envoyer(self, nom="abonner", origine="http://testserver", **corps):
        corps = {"endpoint": ENDPOINT, "keys": cles_navigateur(), **corps}
        return self.client.post(reverse(f"alertes:{nom}"), json.dumps(corps),
                                content_type="application/json", HTTP_ORIGIN=origine)

    def test_abonnement_puis_retrait(self):
        self.assertEqual(self.envoyer(rubriques=["inconnue"]).status_code, 200)
        self.assertEqual(Abonnement.objects.get().rubriques, [])
        self.assertEqual(self.envoyer("desabonner").status_code, 200)
        self.assertFalse(Abonnement.objects.exists())

    def test_renvoi_sans_rubriques_garde_le_choix(self):
        self.envoyer()
        Abonnement.objects.update(rubriques=["sport"])
        self.assertEqual(self.envoyer().json()["rubriques"], ["sport"])

    def test_refus_autre_origine_adresse_et_cles(self):
        self.assertEqual(self.envoyer(origine="https://ailleurs.example").status_code, 400)
        for adresse in ("http://fcm.googleapis.com/x", "https://127.0.0.1/x", "https://fcm.googleapis.com.example.org/x",
                        "https://fcm.googleapis.com:8443/x", "https://a@fcm.googleapis.com/x",
                        "https://example.org\\@fcm.googleapis.com/x"):
            self.assertEqual(self.envoyer(endpoint=adresse).status_code, 400, adresse)
        self.assertEqual(self.envoyer(keys={"p256dh": "x", "auth": "y"}).status_code, 400)
        self.assertFalse(Abonnement.objects.exists())


class EteintTests(TestCase):
    @override_settings(VAPID_PUBLIC_KEY="", VAPID_PRIVATE_KEY="", VAPID_CONTACT="")
    def test_rien_sans_cles(self):
        self.assertEqual(self.client.get("/alertes/").status_code, 404)
        self.assertEqual(self.client.post("/alertes/abonner/").status_code, 404)


@ACTIF
class EnvoiTests(TestCase):
    def abonner(self, fin, rubriques=()):
        return Abonnement.objects.create(endpoint=ENDPOINT + fin, rubriques=list(rubriques), **cles_navigateur())

    def alerte(self, **champs):
        page = Page.objects.get(depth=1).add_child(instance=Page(title="Titre", slug="titre"))
        return Alerte.objects.create(page=page, titre="Titre", **champs)

    def test_envoi_chiffre_et_menage(self):
        self.abonner("1")
        parti = self.abonner("2")
        self.abonner("3", ["autre"])
        alerte = self.alerte()

        def reponse(session, url, **kwargs):
            self.assertNotIn(b"Titre", kwargs["data"])  # chiffré de bout en bout
            return mock.Mock(status_code=410 if url.endswith("2") else 201, reason="", text="")

        with mock.patch("requests.Session.post", autospec=True, side_effect=reponse):
            envoi.envoyer(alerte.pk)
        alerte.refresh_from_db()
        self.assertEqual((alerte.destinataires, alerte.reussis, alerte.echecs), (2, 1, 0))
        self.assertFalse(Abonnement.objects.filter(pk=parti.pk).exists())

    def test_urgence_vise_tout_le_monde(self):
        self.abonner("1", ["autre"])
        self.assertEqual(len(envoi.abonnes("sport")), 0)
        self.assertEqual(len(envoi.abonnes("sport", urgente=True)), 1)

    def test_heures_calmes_et_quota(self):
        fuseau = ZoneInfo("Africa/Conakry")
        self.assertIn("calmes", envoi.refus(False, datetime(2030, 1, 1, 22, tzinfo=fuseau)))
        self.assertIsNone(envoi.refus(True, datetime(2030, 1, 1, 22, tzinfo=fuseau)))
        alerte = self.alerte()
        midi = alerte.cree_le.astimezone(fuseau).replace(hour=12)
        self.assertIn("atteint", envoi.refus(False, midi))


@ACTIF
class AdminTests(TestCase):
    def test_reserve_au_super_utilisateur(self):
        User = get_user_model()
        self.client.force_login(User.objects.create_user("relecteur", password="x", is_staff=True))
        self.assertNotEqual(self.client.get(reverse("alertes_tableau")).status_code, 200)
        self.client.force_login(User.objects.create_superuser("chef", "c@example.org", "x"))
        self.assertContains(self.client.get(reverse("alertes_tableau")), "Envoyer une alerte")

    @override_settings(VAPID_PUBLIC_KEY="", VAPID_PRIVATE_KEY="")
    def test_creation_des_cles(self):
        self.client.force_login(get_user_model().objects.create_superuser("chef", "c@example.org", "x"))
        r = self.client.post(reverse("alertes_tableau"), {"action": "cles"})
        self.assertContains(r, "VAPID_PRIVATE_KEY")
        self.assertIn("no-store", r["Cache-Control"])


@ACTIF
class RepriseTests(TestCase):
    def test_envoi_interrompu_relancable_une_fois(self):
        page = Page.objects.get(depth=1).add_child(instance=Page(title="T", slug="t"))
        alerte = Alerte.objects.create(page=page, titre="T")
        self.assertFalse(alerte.a_relancer())  # peut-être encore en cours
        Alerte.objects.update(lancee_le=alerte.lancee_le - timedelta(minutes=11))
        self.client.force_login(get_user_model().objects.create_superuser("chef", "c@example.org", "x"))
        self.client.post(reverse("alertes_tableau"), {"action": "relancer", "alerte": alerte.pk})
        alerte.refresh_from_db()
        self.assertTrue(alerte.terminee)
        self.assertFalse(alerte.a_relancer())


@ACTIF
class LimitesTests(TestCase):
    def setUp(self):
        cache.clear()

    def poster(self, fin, ip, nom="abonner"):
        return self.client.post(
            reverse(f"alertes:{nom}"), json.dumps({"endpoint": ENDPOINT + fin, "keys": cles_navigateur()}),
            content_type="application/json", HTTP_ORIGIN="http://testserver", HTTP_X_FORWARDED_FOR=ip)

    def test_plafond_global_malgre_ip_changeante_et_renouvellement_libre(self):
        with mock.patch("kaloum24_v2.alertes.views.NOUVEAUX_PAR_HEURE", 2):
            codes = [self.poster(str(i), f"10.0.0.{i}").status_code for i in range(3)]
            self.assertEqual(codes, [200, 200, 429])
            self.assertEqual(self.poster("0", "10.0.0.9").status_code, 200)

    def test_caracteres_invalides_refuses(self):
        for fin in ("\ud800", "\x00"):
            self.assertEqual(self.poster(fin, "10.0.0.1", "desabonner").status_code, 400)
