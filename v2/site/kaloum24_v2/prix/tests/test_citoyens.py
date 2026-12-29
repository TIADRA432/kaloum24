"""Tests complets de P2 — Baromètre citoyen des prix (qualité, recoupement, modération, suivi)."""
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from kaloum24_v2.audience.collecte import chemin_valide
from kaloum24_v2.compte.models import ProfilMembre
from kaloum24_v2.prix.models import Lieu, Observation, Produit, ReleveCitoyen
from kaloum24_v2.prix.views import RELEVES_PAR_JOUR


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


class PrixCitoyensP2Tests(TestCase):
    def setUp(self):
        cache.clear()
        self.riz = Produit.objects.create(code="rice_imported_50", nom="Riz importé", unite="kg", ordre=1)
        self.moto = Produit.objects.create(code="tvs_hlx_125", nom="Moto TVS HLX 125", unite="pièce", ordre=2)
        self.madina = Lieu.objects.create(nom="Madina", region="Conakry")
        self.labe = Lieu.objects.create(nom="Labé", region="Labé")
        Observation.objects.create(
            produit=self.riz,
            lieu=self.madina,
            date=date(2026, 11, 1),
            prix=Decimal("10000"),
        )
        self.url_signaler = reverse("prix_signaler")

    @patch("kaloum24_v2.prix.views.avertir_equipe")
    def test_releve_isole_a_confirmer_suivi_puis_recoupement_3_contributeurs(self, _mock_avis):
        # 1er contributeur → à confirmer (ne publie pas encore)
        r1 = self.client.post(self.url_signaler, {
            "produit_id": str(self.riz.pk),
            "lieu_id": str(self.madina.pk),
            "prix": "11000",
            "type_prix": "paye",
            "etat_produit": "standard",
            "date_releve": timezone.localdate().isoformat(),
        }, REMOTE_ADDR="10.1.0.1")
        self.assertEqual(r1.status_code, 302)
        rel1 = ReleveCitoyen.objects.get()
        self.assertEqual(rel1.statut, "a_confirmer")
        self.assertTrue(rel1.code_suivi.startswith("K24-"))

        # Suivi anonyme fonctionne sur /compte/suivi/<code>/
        r_suivi = self.client.get(reverse("compte:suivi_code", args=[rel1.code_suivi]))
        self.assertEqual(r_suivi.status_code, 200)
        self.assertContains(r_suivi, "Relevé de prix citoyen")
        self.assertContains(r_suivi, "À confirmer")

        # Fiche produit affiche l'attente de recoupement sans déplacer la courbe citoyenne
        r_prod = self.client.get(reverse("prix_produit", args=[self.riz.pk]))
        self.assertContains(r_prod, "en attente de recoupement")

        # 2e contributeur → toujours à confirmer
        self.client.post(self.url_signaler, {
            "produit_id": str(self.riz.pk),
            "lieu_id": str(self.labe.pk),
            "prix": "12000",
            "type_prix": "paye",
            "date_releve": timezone.localdate().isoformat(),
        }, REMOTE_ADDR="10.1.0.2")
        self.assertEqual(ReleveCitoyen.objects.filter(statut="publie").count(), 0)

        # 3e contributeur indépendant → les 3 passent automatiquement en publié !
        self.client.post(self.url_signaler, {
            "produit_id": str(self.riz.pk),
            "lieu_libre": "Matam",
            "prix": "11500",
            "type_prix": "paye",
            "date_releve": timezone.localdate().isoformat(),
        }, REMOTE_ADDR="10.1.0.3")
        self.assertEqual(ReleveCitoyen.objects.filter(statut="publie").count(), 3)

        # Médiane (11 500), confiance moyenne, fourchette et marchés affichés sur la fiche produit
        r_prod2 = self.client.get(reverse("prix_produit", args=[self.riz.pk]))
        self.assertEqual(r_prod2.status_code, 200)
        self.assertContains(r_prod2, "Baromètre citoyen")
        self.assertContains(r_prod2, "3 relevés")
        self.assertContains(r_prod2, "Confiance moyenne")
        self.assertContains(r_prod2, "Matam")

    @patch("kaloum24_v2.prix.views.avertir_equipe")
    def test_valeur_aberrante_ecartee_doublon_prix_demande_et_honeypot(self, _mock_avis):
        # Honeypot ignoré silencieusement
        self.client.post(self.url_signaler, {
            "produit_id": str(self.riz.pk),
            "lieu_id": str(self.madina.pk),
            "prix": "11000",
            "site_web": "http://spam.tld",
            "date_releve": timezone.localdate().isoformat(),
        })
        self.assertEqual(ReleveCitoyen.objects.count(), 0)

        # Valeur aberrante (> 3x 10 000 = 50 000) automatiquement écartée
        r_ab = self.client.post(self.url_signaler, {
            "produit_id": str(self.riz.pk),
            "lieu_id": str(self.madina.pk),
            "prix": "50000",
            "type_prix": "paye",
            "date_releve": timezone.localdate().isoformat(),
        }, REMOTE_ADDR="10.2.0.1")
        self.assertEqual(r_ab.status_code, 302)
        ab = ReleveCitoyen.objects.get()
        self.assertEqual(ab.statut, "aberrant")

        # Prix demandé (jamais auto-publié même à 3 contributeurs)
        for i, ip in enumerate(("10.3.0.1", "10.3.0.2", "10.3.0.3")):
            self.client.post(self.url_signaler, {
                "produit_id": str(self.riz.pk),
                "lieu_id": str(self.madina.pk),
                "prix": str(10500 + i * 100),
                "type_prix": "demande",
                "date_releve": timezone.localdate().isoformat(),
            }, REMOTE_ADDR=ip)
        self.assertEqual(ReleveCitoyen.objects.filter(type_prix="demande", statut="publie").count(), 0)

        # Répétition du même prix par le même contributeur dans les 7 jours refusée (400)
        r_dup = self.client.post(self.url_signaler, {
            "produit_id": str(self.riz.pk),
            "lieu_id": str(self.madina.pk),
            "prix": "10500",
            "type_prix": "paye",
            "date_releve": timezone.localdate().isoformat(),
        }, REMOTE_ADDR="10.3.0.1")
        self.assertEqual(r_dup.status_code, 400)

    @patch("kaloum24_v2.prix.views.avertir_equipe")
    def test_produit_citoyen_sans_pam_moderation_edition_et_compte(self, _mock_avis):
        membre = _creer_compte("p2_membre", "m@example.org", "Mariama Membre", "membre")
        contrib = _creer_compte("p2_contrib", "c@example.org", "Mamadou Contrib", "contributeur")
        editeur = _creer_compte("p2_editeur", "e@example.org", "Ibrahima Éditeur", "editeur")

        # Un membre connecté signale une moto TVS (pas de données PAM)
        self.client.force_login(membre)
        self.client.post(self.url_signaler, {
            "produit_id": str(self.moto.pk),
            "lieu_libre": "Conakry (Concessionnaires)",
            "prix": "8500000",
            "type_prix": "paye",
            "etat_produit": "neuf",
            "date_releve": timezone.localdate().isoformat(),
        })
        rel = ReleveCitoyen.objects.get(produit=self.moto)
        self.assertEqual(rel.auteur, membre)
        self.assertEqual(rel.statut, "a_confirmer")

        # Visible dans /compte/ « Mes contributions »
        r_cpt = self.client.get(reverse("compte:tableau"))
        self.assertContains(r_cpt, "Moto TVS HLX 125")

        # Contributeur simple refusé sur /edition/prix/ (403)
        self.client.force_login(contrib)
        self.assertEqual(self.client.get(reverse("edition:prix_moderation")).status_code, 403)

        # Éditeur (is_staff=False) confirme le relevé depuis /edition/prix/
        self.client.force_login(editeur)
        r_mod = self.client.post(reverse("edition:prix_moderation"), {
            "releve_id": str(rel.pk),
            "decision": "confirmer",
        })
        self.assertEqual(r_mod.status_code, 302)
        rel.refresh_from_db()
        self.assertEqual(rel.statut, "publie")

        # La moto apparaît maintenant sur /prix/ (section baromètre citoyen) et /prix/<pk>/
        self.client.logout()
        r_acc = self.client.get(reverse("prix"))
        self.assertContains(r_acc, "Moto TVS HLX 125")
        self.assertContains(r_acc, "Faible confiance")
        r_moto = self.client.get(reverse("prix_produit", args=[self.moto.pk]))
        self.assertEqual(r_moto.status_code, 200)
        self.assertContains(r_moto, "Baromètre citoyen")

    @patch("kaloum24_v2.prix.views.avertir_equipe")
    def test_quota_journalier_et_exclusions_sw_audience(self, _mock_avis):
        for i in range(RELEVES_PAR_JOUR):
            r = self.client.post(self.url_signaler, {
                "produit_id": str(self.riz.pk),
                "lieu_id": str(self.madina.pk),
                "prix": str(10000 + i * 50),
                "date_releve": timezone.localdate().isoformat(),
            }, REMOTE_ADDR="10.9.9.9")
            self.assertEqual(r.status_code, 302)
        # Le 11e est bloqué (400)
        r_over = self.client.post(self.url_signaler, {
            "produit_id": str(self.riz.pk),
            "lieu_id": str(self.madina.pk),
            "prix": "12345",
            "date_releve": timezone.localdate().isoformat(),
        }, REMOTE_ADDR="10.9.9.9")
        self.assertEqual(r_over.status_code, 400)

        r_sw = self.client.get(reverse("sw"))
        self.assertContains(r_sw, r"\/prix\/signaler\/")
        self.assertEqual(chemin_valide("/prix/signaler/"), "")
