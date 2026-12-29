"""Tests complets — HORUS Incrément H5 (Extension 16 pays, CVE, Vague 2, API publique JSON v1)."""
from datetime import date
from decimal import Decimal

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from kaloum24_v2.prix.management.commands.importer_horus_wfp import importer_csv
from kaloum24_v2.prix.models import (
    AlerteMarche,
    IndicePEOA,
    Lieu,
    Observation,
    Pays,
    Produit,
    TauxChange,
)
from kaloum24_v2.prix.normalisation import PARITE_CVE_PAR_EUR, convertir_historique, taux_historique

WFP_HEADER = "date,admin1,admin2,market,market_id,latitude,longitude,category,commodity,commodity_id,unit,priceflag,pricetype,currency,price,usdprice\n"


class HorusH5ExtensionEtApiTests(TestCase):
    def setUp(self):
        self.gin = Pays.objects.get(iso3="GIN")
        self.sen = Pays.objects.get(iso3="SEN")
        self.riz = Produit.objects.create(code="riz_h5", nom="Riz H5", unite="kg", ordre=1)
        self.m_gin = Lieu.objects.create(nom="Madina H5", pays=self.gin)
        self.m_sen = Lieu.objects.create(nom="Sandaga H5", pays=self.sen)
        self.d_mois = date.today().replace(day=1)

        Observation.objects.create(produit=self.riz, lieu=self.m_gin, pays=self.gin, date=self.d_mois, prix=Decimal("10000"), devise="GNF")
        Observation.objects.create(produit=self.riz, lieu=self.m_sen, pays=self.sen, date=self.d_mois, prix=Decimal("655.957"), devise="XOF")
        TauxChange.objects.create(date=self.d_mois, devise_base="GNF", devise="USD", cours=Decimal("8800"))
        TauxChange.objects.create(date=self.d_mois, devise_base="GNF", devise="EUR", cours=Decimal("9600"))

        IndicePEOA.objects.create(
            type_panier="standard", pays=self.gin, mois=self.d_mois, devise="GNF",
            cout_local=Decimal("500000"), cout_usd=Decimal("56.82"), completude_pct=100,
            statut_completude="complet", nb_postes_total=10, nb_postes_actualises=10,
        )
        IndicePEOA.objects.create(
            type_panier="standard", pays=self.sen, mois=self.d_mois, devise="XOF",
            cout_local=None, completude_pct=40, statut_completude="insuffisant",
            nb_postes_total=10, nb_postes_actualises=4,
        )
        self.alerte_pub = AlerteMarche.objects.create(
            type_alerte="hausse", severite="moderee", pays=self.gin, produit=self.riz,
            date_reference=self.d_mois, titre="Alerte publiée H5",
            faits_mesures="Faits mesurés.", facteurs_verifies="Facteurs.", hypotheses="Hypothèses.",
            statut="publiee", cle_dedup="h5:pub:1",
        )
        self.alerte_det = AlerteMarche.objects.create(
            type_alerte="hausse", severite="moderee", pays=self.gin, produit=self.riz,
            date_reference=self.d_mois, titre="Alerte brouillon secrète",
            faits_mesures="Non publiée.", statut="detectee", cle_dedup="h5:det:1",
        )

    def test_parite_cve_et_conversion_multi_devises(self):
        taux, _, src = taux_historique("EUR", "CVE", self.d_mois)
        self.assertEqual(taux, PARITE_CVE_PAR_EUR)
        self.assertIn("CVE", src)

        # Conversion GHS -> USD via pivot historique
        TauxChange.objects.create(date=self.d_mois, devise_base="GHS", devise="USD", cours=Decimal("15.00"))
        conv = convertir_historique(Decimal("30"), "GHS", "USD", self.d_mois)
        self.assertIsNotNone(conv)
        self.assertEqual(conv[0], Decimal("2.00"))

    def test_activation_pays_vague2_wfp_et_carte_dynamique(self):
        call_command("activer_pays_horus", "--pays", "BFA,GHA", "--init-vague2")
        self.assertTrue(Pays.objects.get(iso3="BFA").actif)
        self.assertTrue(Pays.objects.get(iso3="GHA").actif)
        self.assertTrue(Produit.objects.filter(code="horus_ciment_50kg").exists())

        # Un produit Vague 2 sans observation n'apparaît pas vide sur le Dashboard
        r_dash = self.client.get(reverse("prix"))
        self.assertNotContains(r_dash, "Ciment (sac 50 kg ramené au kg)")

        # Import WFP hors ligne sur BFA (XOF) et GHA (GHS)
        csv_bfa = WFP_HEADER + f"{self.d_mois},Centre,Kadiogo,Ouagadougou,1,12.37,-1.52,cereals,Rice (imported),71,KG,actual,Retail,XOF,550,0.9\n"
        csv_gha = WFP_HEADER + f"{self.d_mois},Greater Accra,Accra,Makola,2,5.55,-0.21,cereals,Rice (imported),71,KG,actual,Retail,GHS,25,1.6\n"
        self.assertEqual(importer_csv(csv_bfa, "BFA")["ajoutes"], 1)
        self.assertEqual(importer_csv(csv_gha, "GHA")["ajoutes"], 1)

        # Carte SVG dynamique : BFA et GHA deviennent actifs
        r_carte = self.client.get(reverse("prix_carte"))
        self.assertEqual(r_carte.status_code, 200)
        self.assertContains(r_carte, "?pays=BFA")
        self.assertContains(r_carte, "?pays=GHA")

    def test_api_publique_horus_v1_tous_endpoints(self):
        # 1. Index
        r_idx = self.client.get(reverse("horus_api_index"))
        self.assertEqual(r_idx.status_code, 200)
        self.assertIn("max-age=300", r_idx["Cache-Control"])
        self.assertEqual(r_idx.json()["version"], "1.0")

        # 2. Pays
        r_pays = self.client.get(reverse("horus_api_pays"), {"actif": "1"})
        self.assertEqual(r_pays.status_code, 200)
        self.assertGreaterEqual(r_pays.json()["count"], 5)

        # 3. Sources
        r_src = self.client.get(reverse("horus_api_sources"))
        self.assertEqual(r_src.status_code, 200)
        self.assertGreaterEqual(r_src.json()["count"], 14)

        # 4. Prix + pagination
        r_prix = self.client.get(reverse("horus_api_prix"), {"pays": "GIN", "limit": 1, "offset": 0})
        self.assertEqual(r_prix.status_code, 200)
        data_prix = r_prix.json()
        self.assertEqual(data_prix["limit"], 1)
        self.assertEqual(len(data_prix["results"]), 1)
        self.assertIn("attribution", data_prix)

        # 5. Comparer (400 sans produit, 404 inconnu, 200 valide)
        self.assertEqual(self.client.get(reverse("horus_api_comparer")).status_code, 400)
        self.assertEqual(self.client.get(reverse("horus_api_comparer"), {"produit": 999999}).status_code, 404)
        r_cmp = self.client.get(reverse("horus_api_comparer"), {"produit": self.riz.pk, "devise": "USD"})
        self.assertEqual(r_cmp.status_code, 200)
        self.assertIn("pouvoir d'achat", r_cmp.json()["avertissement"])

        # 6. PEOA (séparation classables / insuffisants)
        r_peoa = self.client.get(reverse("horus_api_peoa"))
        self.assertEqual(r_peoa.status_code, 200)
        d_peoa = r_peoa.json()
        self.assertEqual([x["pays"] for x in d_peoa["classables"]], ["GIN"])
        self.assertEqual([x["pays"] for x in d_peoa["insuffisants"]], ["SEN"])

        # 7. Alertes (seule la publiée est exposée)
        r_al = self.client.get(reverse("horus_api_alertes"))
        self.assertEqual(r_al.status_code, 200)
        titres = [a["titre"] for a in r_al.json()["results"]]
        self.assertIn("Alerte publiée H5", titres)
        self.assertNotIn("Alerte brouillon secrète", titres)

        # Documentation méthodologie mentionne l'API
        r_meth = self.client.get(reverse("prix_methodologie"))
        self.assertContains(r_meth, "/api/horus/v1/")
