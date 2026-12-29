"""Tests complets — HORUS Incrément H4 (PEOA-S/N, garde-fou complétude, alertes économiques & modération)."""
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from kaloum24_v2.compte.models import ProfilMembre
from kaloum24_v2.prix import peoa, services
from kaloum24_v2.prix.models import (
    AlerteMarche,
    CompositionPanierPEOA,
    IndicePEOA,
    JournalCorrection,
    Lieu,
    Observation,
    Pays,
    Produit,
    TauxChange,
)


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


class HorusH4PeoaAlertesTests(TestCase):
    def setUp(self):
        self.gin = Pays.objects.get(iso3="GIN")
        self.sen = Pays.objects.get(iso3="SEN")
        self.gin.smig_mensuel_local = Decimal("550000")
        self.gin.save(update_fields=["smig_mensuel_local"])

        self.m1 = Lieu.objects.create(nom="Madina H4", pays=self.gin)
        self.m2 = Lieu.objects.create(nom="Matam H4", pays=self.gin)
        self.m3 = Lieu.objects.create(nom="Kankan H4", pays=self.gin)
        self.m_sen = Lieu.objects.create(nom="Sandaga H4", pays=self.sen)

        # 5 produits pour un panier standardisé compact
        self.prods = []
        for i in range(5):
            p = Produit.objects.create(code=f"peoa_p{i}", nom=f"Produit PEOA {i}", unite="kg", ordre=i + 1)
            self.prods.append(p)
            CompositionPanierPEOA.objects.create(
                type_panier="standard", pays=None, produit=p, quantite_mensuelle=Decimal("10"), unite="kg", ordre=i + 1
            )

        self.m_prev = date(2026, 10, 1)
        self.m_curr = date(2026, 11, 1)
        for d in (self.m_prev, self.m_curr):
            TauxChange.objects.create(date=d, devise_base="GNF", devise="USD", cours=Decimal("8800"))
            TauxChange.objects.create(date=d, devise_base="GNF", devise="EUR", cours=Decimal("9600"))

    def test_peoa_complet_partiel_insuffisant_et_variation(self):
        # Mois 1 : 5/5 postes présents pour GIN -> complet, base 100
        for p in self.prods:
            Observation.objects.create(
                produit=p, lieu=self.m1, pays=self.gin, date=self.m_prev, prix=Decimal("10000"), devise="GNF"
            )
        idx1 = peoa.calculer_peoa_pays(self.gin, self.m_prev, type_panier="standard")
        self.assertEqual(idx1.statut_completude, "complet")
        self.assertEqual(idx1.completude_pct, 100)
        self.assertEqual(idx1.cout_local, Decimal("500000.00"))
        self.assertEqual(idx1.indice_base_100, Decimal("100.00"))
        self.assertIsNotNone(idx1.cout_usd)
        self.assertIsNotNone(idx1.cout_xof)
        self.assertIsNotNone(idx1.ratio_smig_pct)

        # Mois 2 : 4/5 actualisés (+10%), 1 reporté de mois 1 -> partiel (100% mais 1 reporté)
        for p in self.prods[:4]:
            Observation.objects.create(
                produit=p, lieu=self.m1, pays=self.gin, date=self.m_curr, prix=Decimal("11000"), devise="GNF"
            )
        idx2 = peoa.calculer_peoa_pays(self.gin, self.m_curr, type_panier="standard")
        self.assertEqual(idx2.statut_completude, "partiel")
        self.assertEqual(idx2.nb_postes_actualises, 4)
        self.assertEqual(idx2.nb_postes_reportes, 1)
        self.assertEqual(idx2.cout_local, Decimal("540000.00"))
        self.assertEqual(idx2.variation_1m_pct, Decimal("8.00"))
        self.assertEqual(idx2.indice_base_100, Decimal("108.00"))

        # Sénégal : 2/5 postes (< 80 %) -> insuffisant, jamais classé
        for p in self.prods[:2]:
            Observation.objects.create(
                produit=p, lieu=self.m_curr and self.m_sen, pays=self.sen, date=self.m_curr, prix=Decimal("600"), devise="XOF"
            )
        idx_sen = peoa.calculer_peoa_pays(self.sen, self.m_curr, type_panier="standard")
        self.assertEqual(idx_sen.statut_completude, "insuffisant")
        self.assertEqual(idx_sen.completude_pct, 40)
        self.assertIsNone(idx_sen.cout_local)

        # Vue /prix/peoa/ : affiche GIN classable et SEN non classé
        r = self.client.get(reverse("prix_peoa"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Guinée (GIN)")
        self.assertContains(r, "non classés")
        self.assertContains(r, "Sénégal")
        self.assertContains(r, "horus-multicourbe")

    def test_detecter_alertes_4_regles_et_idempotence(self):
        p = self.prods[0]
        # 1) Hausse >= 12 % sur 3 marchés (10 000 -> 12 000 = +20 %)
        for m in (self.m1, self.m2, self.m3):
            Observation.objects.create(produit=p, lieu=m, pays=self.gin, date=self.m_prev, prix=Decimal("10000"), devise="GNF")
            Observation.objects.create(produit=p, lieu=m, pays=self.gin, date=self.m_curr, prix=Decimal("12000"), devise="GNF")

        # 2) Écart anormal inter-pays (GIN ~1.36 USD vs SEN ~2.20 USD -> > 1.45x)
        Observation.objects.create(produit=p, lieu=self.m_sen, pays=self.sen, date=self.m_curr, prix=Decimal("1350"), devise="XOF")

        # 3) Rupture locale (>= 3 contributeurs indépendants)
        for i in range(3):
            services.enregistrer_releve_citoyen(
                produit=p, pays=self.gin, lieu=self.m1, prix=Decimal("12000") + i * 50,
                statut_disponibilite="rupture", ip_hash=f"al-r-{i}",
            )

        # 4) Choc monétaire GNF/USD >= 5 % sur ~30 jours
        d_ch = date.today()
        TauxChange.objects.create(date=d_ch - timedelta(days=30), devise_base="GNF", devise="USD", cours=Decimal("8500"))
        TauxChange.objects.create(date=d_ch, devise_base="GNF", devise="USD", cours=Decimal("9100"))

        n1 = peoa.detecter_alertes(date_ref=d_ch)
        self.assertGreaterEqual(n1, 4)
        types_crees = set(AlerteMarche.objects.values_list("type_alerte", flat=True))
        self.assertTrue({"hausse", "ecart_pays", "rupture", "change"}.issubset(types_crees))
        # Idempotence
        self.assertEqual(peoa.detecter_alertes(date_ref=d_ch), 0)

    def test_moderation_alertes_et_vue_analyses_et_cli(self):
        p = self.prods[0]
        alerte = AlerteMarche.objects.create(
            type_alerte="hausse",
            severite="moderee",
            pays=self.gin,
            produit=p,
            date_reference=date.today(),
            titre="Test alerte hausse",
            faits_mesures="Médiane passée de 10 000 à 12 000 GNF.",
            facteurs_verifies="Panel constant de 3 marchés.",
            hypotheses="Tension logistique possible.",
            statut="detectee",
            cle_dedup="test:h4:1",
        )
        # Non visible publiquement tant que 'detectee'
        r_pub_avant = self.client.get(reverse("prix_analyses"))
        self.assertEqual(r_pub_avant.status_code, 200)
        self.assertNotContains(r_pub_avant, "Test alerte hausse")

        contrib = _creer_compte("h4_c", "h4c@example.org", "C4", role="contributeur")
        editeur = _creer_compte("h4_e", "h4e@example.org", "E4", role="editeur")

        self.client.force_login(contrib)
        self.assertEqual(self.client.post(reverse("edition:prix_alerte_moderer"), {"alerte_id": alerte.pk, "decision": "publier"}).status_code, 403)

        self.client.force_login(editeur)
        self.assertEqual(self.client.post(reverse("edition:prix_alerte_moderer"), {"alerte_id": alerte.pk, "decision": "publier"}).status_code, 302)
        alerte.refresh_from_db()
        self.assertEqual(alerte.statut, "publiee")
        self.assertTrue(JournalCorrection.objects.filter(objet_type="AlerteMarche", objet_id=alerte.pk).exists())

        # Visible publiquement avec séparation faits / facteurs / hypothèses
        r_pub_apres = self.client.get(reverse("prix_analyses"))
        self.assertContains(r_pub_apres, "Test alerte hausse")
        self.assertContains(r_pub_apres, "Données mesurées")
        self.assertContains(r_pub_apres, "Hypothèse analytique")

        # Commande CLI
        call_command("calculer_peoa_et_alertes", "--mois", "2026-11", "--init-compositions", "--sans-alertes")
        self.assertTrue(IndicePEOA.objects.filter(pays=self.gin, mois=date(2026, 11, 1)).exists())
