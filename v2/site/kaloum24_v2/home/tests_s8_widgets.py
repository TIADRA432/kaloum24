"""Tests du Sprint S8 — Horaires de prière (8 chefs-lieux Guinée) et Repères du jour sourcés."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
import re

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from kaloum24_v2.home.models import HomePage
from kaloum24_v2.home.priere import (
    VILLES_PRIERE,
    horaires_semaine,
    horaires_ville,
)
from kaloum24_v2.home.templatetags.vie_site import reperes_du_jour
from kaloum24_v2.marches.models import AvisMarche, SourceMarche
from kaloum24_v2.prix.models import Lieu, Observation, Pays, Produit, TauxChange

HEURE_RE = re.compile(r"^\d{2}:\d{2}$")


def _en_minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


class PriereAstronomieTests(TestCase):
    def test_ordre_strict_et_bornes_conakry_quatre_saisons(self):
        dates_test = [
            date(2027, 1, 1),
            date(2027, 3, 21),
            date(2027, 6, 21),
            date(2027, 9, 22),
        ]
        cles = ("fajr", "chourouk", "dhuhr", "asr", "maghrib", "isha")
        for d in dates_test:
            for code, _, _, _, _ in VILLES_PRIERE:
                res = horaires_ville(code, d)
                h = res["horaires"]
                vals = []
                for c in cles:
                    self.assertRegex(h[c], HEURE_RE, f"{code} {d} {c}={h[c]}")
                    vals.append(_en_minutes(h[c]))
                self.assertEqual(vals, sorted(vals), f"Ordre invalide pour {code} {d}: {h}")
                self.assertEqual(len(set(vals)), 6, f"Doublon pour {code} {d}: {h}")

            ck = horaires_ville("conakry", d)["horaires"]
            self.assertTrue(_en_minutes("06:25") <= _en_minutes(ck["chourouk"]) <= _en_minutes("07:15"))
            self.assertTrue(_en_minutes("12:40") <= _en_minutes(ck["dhuhr"]) <= _en_minutes("13:15"))
            self.assertTrue(_en_minutes("18:20") <= _en_minutes(ck["maghrib"]) <= _en_minutes("19:20"))

    def test_decalage_est_ouest_nzerekore_vs_conakry(self):
        d = date(2027, 3, 21)
        d_ck = _en_minutes(horaires_ville("conakry", d)["horaires"]["dhuhr"])
        d_nz = _en_minutes(horaires_ville("nzerekore", d)["horaires"]["dhuhr"])
        ecart = d_ck - d_nz
        self.assertTrue(17 <= ecart <= 22, f"Écart est-ouest inattendu : {ecart} min")

    def test_prochaine_priere_et_semaine(self):
        d = date(2027, 6, 15)
        res_matin = horaires_ville("conakry", d, datetime(2027, 6, 15, 10, 0, tzinfo=timezone.utc))
        self.assertIsNotNone(res_matin["prochaine"])
        self.assertEqual(res_matin["prochaine"]["cle"], "dhuhr")

        res_nuit = horaires_ville("conakry", d, datetime(2027, 6, 15, 22, 0, tzinfo=timezone.utc))
        self.assertIsNone(res_nuit["prochaine"])

        sem = horaires_semaine("labe", d, 7)
        self.assertEqual(len(sem), 7)
        self.assertEqual(sem[0]["date"], d)
        self.assertEqual(sem[-1]["date"], d + timedelta(days=6))


class WidgetsS8VuesTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_page_horaires_priere_defaut_parametres_et_repli(self):
        r = self.client.get(reverse("horaires_priere"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Conakry")
        self.assertContains(r, "Muslim World League")
        self.assertContains(r, "Secrétariat général aux Affaires religieuses")
        self.assertEqual(len(r.context["regions"]), 8)
        self.assertEqual(len(r.context["semaine"]), 7)

        r_labe = self.client.get(reverse("horaires_priere") + "?ville=labe&date=2027-03-21")
        self.assertEqual(r_labe.status_code, 200)
        self.assertContains(r_labe, "Labé")
        self.assertEqual(r_labe.context["date_iso"], "2027-03-21")

        r_repli = self.client.get(reverse("horaires_priere") + "?ville=inconnue&date=invalide")
        self.assertEqual(r_repli.status_code, 200)
        self.assertEqual(r_repli.context["ville_code"], "conakry")

    def test_export_json_priere(self):
        r = self.client.get(reverse("horaires_priere_json") + "?ville=kankan&date=2027-01-01")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Cache-Control"], "public, max-age=3600")
        data = json.loads(r.content)
        self.assertEqual(data["ville"]["code"], "kankan")
        self.assertEqual(data["date"], "2027-01-01")
        self.assertEqual(len(data["horaires"]), 6)
        self.assertEqual(len(data["semaine"]), 7)

    def test_reperes_du_jour_zero_invention_puis_donnees_reelles(self):
        vide = reperes_du_jour()
        etiquettes_vide = [x["etiquette"] for x in vide]
        self.assertNotIn("Dollar US (BCRG)", etiquettes_vide)
        self.assertNotIn("Or mondial", etiquettes_vide)
        self.assertNotIn("Marchés publics", etiquettes_vide)

        cache.clear()
        TauxChange.objects.create(
            date=date(2027, 1, 1),
            devise_base="GNF",
            devise="USD",
            cours=Decimal("8971.25"),
        )
        pays_wld, _ = Pays.objects.get_or_create(
            iso3="WLD",
            defaults={"nom": "Marchés mondiaux", "devise_defaut": "USD", "actif": True},
        )
        lieu_wld, _ = Lieu.objects.get_or_create(
            nom="World Bank Pink Sheet",
            pays=pays_wld,
            defaults={"type_marche": "international"},
        )
        prod_or, _ = Produit.objects.get_or_create(
            code="wb_gold",
            defaults={
                "nom": "Or (LBMA)",
                "unite": "once troy",
                "categorie": "mines",
                "niveau_defaut": "international",
            },
        )
        Observation.objects.create(
            produit=prod_or,
            lieu=lieu_wld,
            date=date(2026, 11, 1),
            prix=Decimal("3821.00"),
            pays=pays_wld,
            niveau_prix="international",
            devise="USD",
        )
        src = SourceMarche.objects.create(
            code="dgcmp-guinee",
            nom="DGCMP Guinée",
            type_source="institution_nationale",
            url_site="https://dgcmp.gov.gn",
        )
        AvisMarche.objects.create(
            source=src,
            identifiant_externe="t-1",
            titre="Avis test",
            date_publication=date(2027, 1, 1),
            url_officielle="https://dgcmp.gov.gn/avis-1",
            visible=True,
        )

        rempli = {x["etiquette"]: x for x in reperes_du_jour()}
        self.assertEqual(rempli["Dollar US (BCRG)"]["valeur"], "8 971 GNF")
        self.assertEqual(rempli["Or mondial"]["valeur"], "3 821 $/oz")
        self.assertEqual(rempli["Marchés publics"]["valeur"], "1 avis")

    def test_accueil_affiche_priere_conakry_et_sitemap(self):
        accueil = HomePage.objects.first()
        r = self.client.get(accueil.url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Horaires de prière — Conakry")
        self.assertContains(r, reverse("horaires_priere"))

        r_sm = self.client.get("/sitemap.xml")
        self.assertEqual(r_sm.status_code, 200)
        self.assertContains(r_sm, reverse("horaires_priere"))
