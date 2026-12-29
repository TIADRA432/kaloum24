"""Tests complets — HORUS Incrément H3 (Baromètre multi-pays, photo WebP, score, disponibilité & /edition/horus/)."""
from datetime import date
from decimal import Decimal
import io
import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from kaloum24_v2.compte.models import ProfilMembre
from kaloum24_v2.prix import services
from kaloum24_v2.prix.models import JournalCorrection, Lieu, Observation, Pays, Produit, ReleveCitoyen


def _creer_compte(username, email, nom_public, role="membre"):
    User = get_user_model()
    user = User.objects.create_user(
        username=username,
        email=email,
        password="MotDePasseTresRobuste2026!",
        is_staff=False,
        is_superuser=False,
        is_active=True,
    )
    ProfilMembre.objects.create(
        user=user,
        nom_public=nom_public,
        role=role,
        email_verifie=True,
        email_verifie_le=timezone.now(),
        profil_public=True,
    )
    return user


def _png_300x300():
    im = Image.new("RGB", (300, 300), color=(30, 60, 120))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


class HorusH3BarometreTests(TestCase):
    def setUp(self):
        cache.clear()
        self.gin = Pays.objects.get(iso3="GIN")
        self.sen = Pays.objects.get(iso3="SEN")
        self.riz = Produit.objects.create(code="riz_h3", nom="Riz brisé H3", unite="kg", ordre=1)
        self.essence = Produit.objects.create(code="essence_h3", nom="Essence H3", unite="litre", categorie="energie", ordre=2)
        self.madina = Lieu.objects.create(nom="Madina H3", pays=self.gin, region="Conakry")
        self.matam = Lieu.objects.create(nom="Matam H3", pays=self.gin, region="Conakry")
        self.labe = Lieu.objects.create(nom="Labé H3", pays=self.gin, region="Labé")
        self.sandaga = Lieu.objects.create(nom="Sandaga H3", pays=self.sen, region="Dakar")

        d_mois = date.today().replace(day=1)
        Observation.objects.create(produit=self.riz, lieu=self.madina, pays=self.gin, date=d_mois, prix=Decimal("10000"), devise="GNF")
        Observation.objects.create(produit=self.riz, lieu=self.sandaga, pays=self.sen, date=d_mois, prix=Decimal("600"), devise="XOF")

    @patch("kaloum24_v2.prix.views.avertir_equipe")
    def test_soumission_multi_pays_unite_et_isolation(self, _mock_avis):
        r = self.client.post(reverse("prix_signaler"), {
            "pays_iso3": "SEN",
            "produit_id": str(self.riz.pk),
            "lieu_id": str(self.sandaga.pk),
            "prix": "32500",
            "unite_saisie": "sac_50kg",
            "statut_disponibilite": "limitee",
            "type_prix": "paye",
            "etat_produit": "standard",
            "date_releve": timezone.localdate().isoformat(),
        }, REMOTE_ADDR="10.3.0.1")
        self.assertEqual(r.status_code, 302)
        rel = ReleveCitoyen.objects.get()
        self.assertEqual(rel.pays, self.sen)
        self.assertEqual(rel.devise, "XOF")
        self.assertEqual(rel.unite_saisie, "sac_50kg")
        self.assertEqual(rel.prix_brut, Decimal("32500.00"))
        self.assertEqual(rel.prix, Decimal("650.00"))
        self.assertEqual(rel.statut_disponibilite, "limitee")
        # Ne pollue pas la file GIN
        self.assertIsNone(services.resume_citoyen(self.riz, pays_iso3="GIN"))
        sen_cit = services.resume_citoyen(self.riz, pays_iso3="SEN")
        self.assertEqual(sen_cit["nb_a_confirmer"], 1)

    @patch("kaloum24_v2.prix.views.avertir_equipe")
    def test_upload_photo_webp_sans_exif_et_rejet_non_image(self, _mock_avis):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                photo_ok = SimpleUploadedFile("etiquette.png", _png_300x300(), content_type="image/png")
                r_ok = self.client.post(reverse("prix_signaler"), {
                    "pays_iso3": "GIN",
                    "produit_id": str(self.riz.pk),
                    "lieu_id": str(self.madina.pk),
                    "prix": "11000",
                    "statut_disponibilite": "disponible",
                    "type_prix": "paye",
                    "date_releve": timezone.localdate().isoformat(),
                    "photo": photo_ok,
                }, REMOTE_ADDR="10.3.0.2")
                self.assertEqual(r_ok.status_code, 302)
                rel = ReleveCitoyen.objects.get()
                self.assertTrue(rel.photo.name.endswith(".webp"))
                # Avec photo + référence proche + frais -> score >= 65
                self.assertGreaterEqual(rel.score_confiance, 65)

                # Fichier texte déguisé en image -> refusé proprement en 400
                mauvais = SimpleUploadedFile("fake.jpg", b"pas une image", content_type="image/jpeg")
                r_bad = self.client.post(reverse("prix_signaler"), {
                    "pays_iso3": "GIN",
                    "produit_id": str(self.riz.pk),
                    "lieu_id": str(self.madina.pk),
                    "prix": "11200",
                    "type_prix": "paye",
                    "date_releve": timezone.localdate().isoformat(),
                    "photo": mauvais,
                }, REMOTE_ADDR="10.3.0.3")
                self.assertEqual(r_bad.status_code, 400)

    def test_disponibilite_regle_local_vs_national(self):
        # 3 contributeurs indépendants signalent rupture sur 1 seul marché (Madina)
        for i in range(3):
            services.enregistrer_releve_citoyen(
                produit=self.riz,
                pays=self.gin,
                lieu=self.madina,
                prix=Decimal("10500") + i * 100,
                statut_disponibilite="rupture",
                ip_hash=f"mad-{i}",
            )
        d1 = services.resume_disponibilite(self.riz, pays_iso3="GIN")
        self.assertEqual(d1["portee"], "locale")
        self.assertEqual(d1["statut_global"], "rupture")
        self.assertEqual(len(d1["zones_en_tension"]), 1)
        self.assertIn("ne constitue pas une conclusion nationale", d1["avertissement_portee"])

        # Visible avec avertissement sur la fiche produit
        page = self.client.get(reverse("prix_produit", args=[self.riz.pk]), {"pays": "GIN"})
        self.assertContains(page, "ne constitue pas une conclusion nationale")
        self.assertContains(page, "Madina H3")

        # Ajouter 3 contributeurs indépendants en rupture sur 2 autres marchés -> portée nationale
        for lieu, pref in ((self.matam, "mat"), (self.labe, "lab")):
            for i in range(3):
                services.enregistrer_releve_citoyen(
                    produit=self.riz,
                    pays=self.gin,
                    lieu=lieu,
                    prix=Decimal("10800") + i * 100,
                    statut_disponibilite="rupture",
                    ip_hash=f"{pref}-{i}",
                )
        d2 = services.resume_disponibilite(self.riz, pays_iso3="GIN")
        self.assertEqual(d2["portee"], "nationale")
        self.assertEqual(d2["statut_global"], "rupture")
        self.assertEqual(len(d2["zones_en_tension"]), 3)

    def test_studio_edition_horus_moderation_et_arrete_officiel(self):
        contrib = _creer_compte("h3_contrib", "h3c@example.org", "Contrib H3", role="contributeur")
        editeur = _creer_compte("h3_editeur", "h3e@example.org", "Editeur H3", role="editeur")

        # Isolation : contributeur refusé sur /edition/horus/ et /edition/prix/officiel/
        self.client.force_login(contrib)
        self.assertEqual(self.client.get(reverse("edition:horus_moderation")).status_code, 403)
        self.assertEqual(self.client.post(reverse("edition:prix_officiel_saisir"), {}).status_code, 403)

        # Éditeur is_staff=False autorisé
        self.client.force_login(editeur)
        rel = services.enregistrer_releve_citoyen(
            produit=self.riz, pays=self.gin, lieu=self.madina, prix=Decimal("10900"), ip_hash="iso-1"
        )
        r_get = self.client.get(reverse("edition:horus_moderation"))
        self.assertEqual(r_get.status_code, 200)
        self.assertContains(r_get, "Supervision HORUS")
        self.assertContains(r_get, "Enregistrer un prix officiel")

        # Modération trace modere_par / modere_le + JournalCorrection
        self.client.post(reverse("edition:prix_moderation"), {"releve_id": rel.pk, "decision": "confirmer"})
        rel.refresh_from_db()
        self.assertEqual(rel.statut, "publie")
        self.assertEqual(rel.modere_par, editeur)
        self.assertIsNotNone(rel.modere_le)
        self.assertTrue(JournalCorrection.objects.filter(objet_type="ReleveCitoyen", objet_id=rel.pk).exists())

        # Saisie arrêté officiel carburant SONAP
        r_off = self.client.post(reverse("edition:prix_officiel_saisir"), {
            "pays_iso3": "GIN",
            "produit_id": str(self.essence.pk),
            "source_code": "sonap",
            "prix": "12000",
            "date_obs": date.today().isoformat(),
            "regime_prix": "plafonne",
            "reference": "Communiqué SONAP test",
        })
        self.assertEqual(r_off.status_code, 302)
        obs = Observation.objects.get(produit=self.essence, pays=self.gin, regime_prix="plafonne")
        self.assertEqual(obs.prix, Decimal("12000.00"))
        self.assertEqual(obs.source_donnee.code, "sonap")
        self.assertTrue(JournalCorrection.objects.filter(objet_type="Observation", objet_id=obs.pk).exists())
