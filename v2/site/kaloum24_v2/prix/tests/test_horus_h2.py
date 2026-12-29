"""Tests complets — HORUS Incrément H2 (Dashboard, Comparateur, Fiches multi-niveaux, Carte SVG & Méthodologie)."""
from datetime import date, timedelta
from decimal import Decimal
import json

from django.test import TestCase
from django.urls import reverse

from kaloum24_v2.prix.models import Lieu, Observation, Pays, Produit, SourceDonnee, TauxChange


class HorusH2ViewsTests(TestCase):
    def setUp(self):
        self.gin = Pays.objects.get(iso3="GIN")
        self.sen = Pays.objects.get(iso3="SEN")
        self.wld = Pays.objects.get(iso3="WLD")
        self.src_wfp = SourceDonnee.objects.get(code="wfp_hdx")
        self.src_wb = SourceDonnee.objects.get(code="wb_pink_sheet")

        self.riz = Produit.objects.create(code="riz_h2", nom="Riz importé H2", unite="kg", ordre=1)
        self.riz_wld = Produit.objects.create(
            code="wb_riz_h2", nom="Riz mondial Thaï (WB)", unite="kg", niveau_defaut="international", ordre=95
        )
        self.m_gin = Lieu.objects.create(nom="Madina H2", pays=self.gin, region="Conakry")
        self.m_sen = Lieu.objects.create(nom="Sandaga H2", pays=self.sen, region="Dakar")
        self.m_wld = Lieu.objects.create(nom="Marchés mondiaux H2", pays=self.wld, type_marche="international")

        self.d_recent = date.today().replace(day=1)
        self.d_prev = (self.d_recent - timedelta(days=5)).replace(day=1)
        self.d_ancien = self.d_recent - timedelta(days=95)

        # Guinée : détail 2 mois + gros 1 mois
        Observation.objects.create(
            produit=self.riz, lieu=self.m_gin, pays=self.gin, source_donnee=self.src_wfp,
            niveau_prix="detail", date=self.d_prev, prix=Decimal("10000"), devise="GNF",
        )
        Observation.objects.create(
            produit=self.riz, lieu=self.m_gin, pays=self.gin, source_donnee=self.src_wfp,
            niveau_prix="detail", date=self.d_recent, prix=Decimal("11000"), devise="GNF",
        )
        Observation.objects.create(
            produit=self.riz, lieu=self.m_gin, pays=self.gin, source_donnee=self.src_wfp,
            niveau_prix="gros", date=self.d_recent, prix=Decimal("9000"), devise="GNF",
            est_conversion_volume=True, unite_brute="50 KG",
        )
        # Sénégal : date volontairement décalée (> 60 j)
        Observation.objects.create(
            produit=self.riz, lieu=self.m_sen, pays=self.sen, source_donnee=self.src_wfp,
            niveau_prix="detail", date=self.d_ancien, prix=Decimal("655.957"), devise="XOF",
        )
        # Référence mondiale Niveau 1
        Observation.objects.create(
            produit=self.riz_wld, lieu=self.m_wld, pays=self.wld, source_donnee=self.src_wb,
            niveau_prix="international", date=self.d_recent, prix=Decimal("0.52"), devise="USD",
        )

        # Taux historiques
        for d in (self.d_prev, self.d_recent, self.d_ancien):
            TauxChange.objects.create(date=d, devise_base="GNF", devise="USD", cours=Decimal("8800"))
            TauxChange.objects.create(date=d, devise_base="GNF", devise="EUR", cours=Decimal("9600"))

    def test_alias_horus_redirige_vers_prix(self):
        r = self.client.get("/horus/")
        self.assertRedirects(r, reverse("prix"))

    def test_dashboard_filtres_pays_niveau_devise_et_legacy(self):
        # Observation historique sans pays rattaché -> doit apparaître sous GIN
        legacy = Produit.objects.create(code="legacy_h2", nom="Sucre legacy", unite="kg", ordre=2)
        lieu_leg = Lieu.objects.create(nom="Kankan Legacy")
        Observation.objects.create(produit=legacy, lieu=lieu_leg, date=self.d_recent, prix=Decimal("12000"))

        r_gin = self.client.get(reverse("prix"))
        self.assertEqual(r_gin.status_code, 200)
        self.assertContains(r_gin, "HORUS")
        self.assertContains(r_gin, "Riz importé H2")
        self.assertContains(r_gin, "Sucre legacy")
        self.assertContains(r_gin, "CC BY-IGO")
        self.assertContains(r_gin, "Riz mondial Thaï (WB)")

        r_sen = self.client.get(reverse("prix"), {"pays": "SEN", "devise": "USD"})
        self.assertEqual(r_sen.status_code, 200)
        self.assertContains(r_sen, "Sénégal")
        self.assertNotContains(r_sen, "Sucre legacy")
        self.assertContains(r_sen, "pouvoir d’achat")

        r_gros = self.client.get(reverse("prix"), {"pays": "GIN", "niveau": "gros"})
        self.assertContains(r_gros, "9")  # 9 000 GNF
        self.assertContains(r_gros, "Niveau 2 · Gros")

        r_intl = self.client.get(reverse("prix"), {"niveau": "international"})
        self.assertContains(r_intl, "Riz mondial Thaï (WB)")
        self.assertContains(r_intl, "Niveau 1 · International")

    def test_fiche_produit_multi_niveaux_et_comparaison(self):
        r = self.client.get(reverse("prix_produit", args=[self.riz.pk]), {"pays": "GIN", "niveau": "detail"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Niveau 2 · Gros")
        self.assertContains(r, "Dates décalées")
        self.assertContains(r, "CC BY-IGO")

        r_gros = self.client.get(reverse("prix_produit", args=[self.riz.pk]), {"pays": "GIN", "niveau": "gros"})
        self.assertEqual(r_gros.status_code, 200)
        self.assertContains(r_gros, "Note de conditionnement")

        self.assertEqual(self.client.get(reverse("prix_produit", args=[999999])).status_code, 404)

    def test_comparateur_regional_multi_courbes_et_alertes(self):
        # Ajouter un point plus ancien pour le Sénégal (conserve d_ancien comme dernière réf. > 60 j)
        d_plus_ancien = (self.d_ancien - timedelta(days=35)).replace(day=1)
        TauxChange.objects.create(date=d_plus_ancien, devise_base="GNF", devise="USD", cours=Decimal("8750"))
        TauxChange.objects.create(date=d_plus_ancien, devise_base="GNF", devise="EUR", cours=Decimal("9550"))
        Observation.objects.create(
            produit=self.riz, lieu=self.m_sen, pays=self.sen, source_donnee=self.src_wfp,
            niveau_prix="detail", date=d_plus_ancien, prix=Decimal("640"), devise="XOF",
        )
        r = self.client.get(reverse("prix_comparateur"), {"produit": self.riz.pk, "devise": "USD"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "horus-multicourbe")
        self.assertContains(r, "Sénégal (SEN)")
        self.assertNotContains(r, "Taux indispo.")
        self.assertContains(r, "MLI")
        self.assertContains(r, "ne mesure pas le pouvoir d’achat")
        self.assertContains(r, "écart de")

    def test_carte_regionale_svg_5_pilotes_et_extensions(self):
        r = self.client.get(reverse("prix_carte"), {"produit": self.riz.pk, "devise": "USD"})
        self.assertEqual(r.status_code, 200)
        for iso3 in ("GIN", "SEN", "MLI", "CIV", "SLE"):
            self.assertContains(r, iso3)
        self.assertContains(r, "11 pays planifiés")
        self.assertContains(r, "Burkina Faso")

    def test_page_methodologie(self):
        r = self.client.get(reverse("prix_methodologie"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "SLL")
        self.assertContains(r, "SLE")
        self.assertContains(r, "655,957")
        self.assertContains(r, "WFP Food Prices")

    def test_exports_filtres_pays_et_retrocompatibilite(self):
        r_json = self.client.get(reverse("prix_export_json"), {"pays": "SEN", "produit": self.riz.pk})
        self.assertEqual(r_json.status_code, 200)
        data = json.loads(r_json.content.decode("utf-8"))
        self.assertEqual(data["pays"], "SEN")
        self.assertTrue(len(data["donnees"]) >= 1)
        self.assertEqual(data["donnees"][0]["devise"], "XOF")
        self.assertIsNone(data["donnees"][0]["prix_median_gnf"])

        r_csv = self.client.get(reverse("prix_export_csv"), {"pays": "SEN", "produit": self.riz.pk})
        self.assertEqual(r_csv.status_code, 200)
        entete = r_csv.content.decode("utf-8-sig").splitlines()[0]
        for col in ("produit_id", "prix_median_gnf", "pays", "devise", "niveau_prix", "prix_median"):
            self.assertIn(col, entete)
