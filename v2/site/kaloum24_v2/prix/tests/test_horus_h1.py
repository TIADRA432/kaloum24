"""Tests complets — HORUS Incrément H1 (socle multi-pays, normalisation, collecteurs & garde-fous)."""
from datetime import date, timedelta
from decimal import Decimal
import tempfile

from django.core.management import call_command
from django.test import TestCase

from kaloum24_v2.prix import change, services
from kaloum24_v2.prix.management.commands.importer_change_regional import (
    enregistrer_parite_bceao,
    importer_bsl_contenu,
)
from kaloum24_v2.prix.management.commands.importer_horus_mondial import (
    importer_ffpi_csv,
    importer_pink_sheet_csv,
)
from kaloum24_v2.prix.management.commands.importer_horus_wfp import importer_csv
from kaloum24_v2.prix.models import (
    JournalCorrection,
    Lieu,
    Observation,
    Pays,
    Produit,
    SourceDonnee,
    TauxChange,
)
from kaloum24_v2.prix.normalisation import (
    PARITE_XOF_PAR_EUR,
    convertir_historique,
    normaliser_devise_historique,
    normaliser_unite,
    taux_historique,
)

WFP_HEADER = "date,admin1,admin2,market,market_id,latitude,longitude,category,commodity,commodity_id,unit,priceflag,pricetype,currency,price,usdprice\n"


class ReferentielsSeedTests(TestCase):
    def test_pays_et_sources_seed(self):
        actifs = set(Pays.objects.filter(actif=True).values_list("iso3", flat=True))
        self.assertEqual(actifs, {"GIN", "SEN", "MLI", "CIV", "SLE", "WLD"})
        inactifs = Pays.objects.filter(actif=False).count()
        self.assertEqual(inactifs, 11)
        for code in ("wfp_hdx", "wb_pink_sheet", "fao_ffpi", "imf_pcps", "fews_net", "bcrg", "bceao", "bsl"):
            self.assertTrue(SourceDonnee.objects.filter(code=code).exists(), code)


class NormalisationTests(TestCase):
    def test_normalisation_unites_exactes(self):
        p, f, vol = normaliser_unite("12000", "KG", "kg")
        self.assertEqual((p, f, vol), (Decimal("12000.00"), Decimal("1.000000"), False))

        p, f, vol = normaliser_unite("450000", "50 KG", "kg")
        self.assertEqual((p, f, vol), (Decimal("9000.00"), Decimal("50.000000"), True))

        p, f, vol = normaliser_unite("6000", "500 G", "kg")
        self.assertEqual((p, f, vol), (Decimal("12000.00"), Decimal("0.500000"), False))

        p, f, vol = normaliser_unite("550", "MT", "kg")
        self.assertEqual((p, f, vol), (Decimal("0.55"), Decimal("1000.000000"), True))

        p, f, vol = normaliser_unite("300000", "20 L", "litre")
        self.assertEqual((p, f, vol), (Decimal("15000.00"), Decimal("20.000000"), True))

    def test_refus_conversion_unite_non_etalonnee(self):
        with self.assertRaises(ValueError):
            normaliser_unite("5000", "Unit", "kg")
        with self.assertRaises(ValueError):
            normaliser_unite("2000", "Bowl", "litre")
        with self.assertRaises(ValueError):
            normaliser_unite("1000", "KG", "litre")

    def test_redenomination_sll_vers_sle(self):
        p, dev, est_r = normaliser_devise_historique("15000", "SLL", date(2022, 5, 1))
        self.assertEqual((p, dev, est_r), (Decimal("15.00"), "SLE", True))
        p2, dev2, est_r2 = normaliser_devise_historique("18.5", "SLE", date(2026, 1, 1))
        self.assertEqual((p2, dev2, est_r2), (Decimal("18.5"), "SLE", False))

    def test_conversions_monetaires_historiques(self):
        # Parité fixe BCEAO à toute date
        taux, _, src = taux_historique("EUR", "XOF", date(2024, 3, 1))
        self.assertEqual(taux, PARITE_XOF_PAR_EUR)
        self.assertIn("BCEAO", src)

        # Pivot GNF -> USD avec cours à la date <= date_obs
        d_taux = date(2026, 10, 15)
        TauxChange.objects.create(date=d_taux, devise_base="GNF", devise="USD", cours=Decimal("8800.0000"))
        conv = convertir_historique(Decimal("17600"), "GNF", "USD", date(2026, 10, 20))
        self.assertIsNotNone(conv)
        self.assertEqual(conv[0], Decimal("2.00"))
        self.assertEqual(conv[2], d_taux)

        # Hors fenêtre (aucun taux historique disponible) -> None (jamais le taux d'aujourd'hui)
        self.assertIsNone(convertir_historique(Decimal("17600"), "GNF", "USD", date(2024, 1, 1)))


class CollecteursHorusTests(TestCase):
    def test_import_wfp_multi_pays_niveaux_et_redenomination(self):
        auj = date.today().replace(day=1)
        csv_gin = (
            WFP_HEADER
            + f"{auj},Conakry,Conakry,Madina,1,9.537,-13.678,cereals,Rice (imported),71,KG,actual,Retail,GNF,11500,1.3\n"
            + f"{auj},Conakry,Conakry,Madina,1,9.537,-13.678,cereals,Rice (imported),71,50 KG,actual,Wholesale,GNF,450000,51\n"
            + f"{auj},Conakry,Conakry,Madina,1,9.537,-13.678,cereals,Rice (imported),71,Unit,actual,Retail,GNF,5000,0.5\n"
        )
        s1 = importer_csv(csv_gin, "GIN")
        self.assertEqual(s1["ajoutes"], 2)
        self.assertEqual(s1["ignores_unite"], 1)
        # Idempotence
        s2 = importer_csv(csv_gin, "GIN")
        self.assertEqual(s2["ajoutes"], 0)

        # Séparation stricte Retail vs Wholesale dans les services
        riz = Produit.objects.get(code="Rice (imported)")
        self.assertEqual(services.resume(riz, pays_iso3="GIN", niveau_prix="detail")["prix"], 11500.0)
        self.assertEqual(services.resume(riz, pays_iso3="GIN", niveau_prix="gros")["prix"], 9000.0)

        # Sierra Leone avec redénomination SLL -> SLE tracée
        csv_sle = (
            WFP_HEADER
            + f"{auj},Western Area,Freetown,Kroo Bay,9,8.48,-13.23,cereals,Rice (imported),71,KG,actual,Retail,SLL,25000,1.1\n"
        )
        s_sle = importer_csv(csv_sle, "SLE")
        self.assertEqual(s_sle["ajoutes"], 1)
        self.assertEqual(s_sle["redenomines_sle"], 1)
        obs = Observation.objects.get(pays__iso3="SLE", produit=riz)
        self.assertEqual(obs.prix, Decimal("25.00"))
        self.assertEqual(obs.devise, "SLE")
        self.assertEqual(obs.devise_brute, "SLL")
        self.assertEqual(obs.prix_brut, Decimal("25000.0000"))

        # Coordonnées enregistrées sur Lieu
        self.assertIsNotNone(obs.lieu.latitude)
        self.assertIsNotNone(obs.lieu.longitude)

    def test_import_mondial_ffpi_et_pink_sheet_isoles(self):
        ffpi = "Date,Food Price Index,Meat,Dairy,Cereals,Oils,Sugar\n2026-10,127.4,120.1,139.2,114.4,152.7,129.6\n"
        self.assertEqual(importer_ffpi_csv(ffpi), 6)
        self.assertEqual(importer_ffpi_csv(ffpi), 0)  # idempotent
        self.assertEqual(
            Observation.objects.filter(pays__iso3="WLD", niveau_prix="international").count(), 6
        )

        pink = (
            "date,code_serie,prix,unite_brute\n"
            "2026-10,rice_thai_5,520,USD/mt\n"
            "2026-10,crude_brent,75.4,USD/bbl\n"
            "2026-10,urea,360,USD/mt\n"
        )
        self.assertEqual(importer_pink_sheet_csv(pink), 3)
        self.assertEqual(importer_pink_sheet_csv(pink), 0)
        riz_wb = Produit.objects.get(code="wb_rice_thai_5")
        self.assertIsNone(services.resume(riz_wb, niveau_prix="detail"))
        self.assertEqual(services.resume(riz_wb, pays_iso3="WLD", niveau_prix="international")["prix"], 0.52)

    def test_import_change_regional_et_isolation_convertisseur_gnf(self):
        d = date(2026, 11, 1)
        self.assertEqual(enregistrer_parite_bceao(d), 1)
        self.assertEqual(enregistrer_parite_bceao(d), 0)
        self.assertEqual(importer_bsl_contenu("date,devise,cours\n2026-11-01,USD,22.50\n"), 1)
        TauxChange.objects.create(date=d, devise_base="GNF", devise="USD", cours=Decimal("8800.0000"))

        # Le convertisseur GNF existant ne doit pas mélanger les cours XOF/SLE
        jour, cours_gnf, _ = change.derniers_cours()
        self.assertEqual(jour, d)
        self.assertEqual(cours_gnf, {"USD": Decimal("8800.0000")})

        # Commande CLI avec --fichier-sle
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as tmp:
            tmp.write("date,devise,cours\n2026-11-02,EUR,24.80\n")
            chemin = tmp.name
        call_command("importer_change_regional", "--skip-bcrg", "--date", "2026-11-02", "--fichier-sle", chemin)
        self.assertTrue(TauxChange.objects.filter(date=date(2026, 11, 2), devise_base="SLE", devise="EUR").exists())


class ComparaisonEtGouvernanceTests(TestCase):
    def test_comparer_pays_dates_decalees_et_manquants(self):
        prod = Produit.objects.create(code="sugar_cmp", nom="Sucre test", unite="kg")
        gin = Pays.objects.get(iso3="GIN")
        sen = Pays.objects.get(iso3="SEN")
        l_gin = Lieu.objects.create(nom="Madina CMP", pays=gin)
        l_sen = Lieu.objects.create(nom="Sandaga CMP", pays=sen)

        d_recent = date.today().replace(day=1)
        d_ancien = d_recent - timedelta(days=95)
        Observation.objects.create(produit=prod, lieu=l_gin, pays=gin, date=d_recent, prix=Decimal("10000"), devise="GNF")
        Observation.objects.create(produit=prod, lieu=l_sen, pays=sen, date=d_ancien, prix=Decimal("655.957"), devise="XOF")

        TauxChange.objects.create(date=d_recent, devise_base="GNF", devise="USD", cours=Decimal("8800"))
        TauxChange.objects.create(date=d_ancien, devise_base="GNF", devise="EUR", cours=Decimal("9500"))
        TauxChange.objects.create(date=d_ancien, devise_base="GNF", devise="USD", cours=Decimal("8700"))

        res = services.comparer_pays(prod, devise_cible="USD")
        self.assertTrue(res["alerte_dates_decalees"])
        self.assertGreater(res["ecart_dates_jours"], 60)
        self.assertEqual(set(res["pays_manquants"]), {"MLI", "CIV", "SLE"})
        self.assertEqual(len(res["lignes"]), 2)

    def test_journal_correction(self):
        prod = Produit.objects.create(code="j_corr", nom="Huile test", unite="litre")
        entree = services.enregistrer_correction(
            prod, "nom", "Huile tst", "Huile test", "Correction typographique"
        )
        self.assertEqual(JournalCorrection.objects.count(), 1)
        self.assertEqual(entree.objet_type, "Produit")
        self.assertEqual(entree.nouvelle_valeur, "Huile test")
