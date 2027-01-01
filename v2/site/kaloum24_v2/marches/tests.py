"""Tests du Sprint M1 : appels d'offres et marchés publics (sans appel réseau réel)."""
from datetime import date, timedelta
import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from kaloum24_v2.compte.models import ProfilMembre

from .collecteurs import (
    collecter_tout,
    importer_depuis_dgcmp_json,
    importer_depuis_worldbank_json,
    initialiser_sources_marches,
)
from .models import AvisMarche, SourceMarche


class MarchesCollecteursTests(TestCase):
    def test_initialiser_sources_marches_idempotent(self):
        s1 = initialiser_sources_marches()
        self.assertEqual(len(s1), 4)
        self.assertEqual(SourceMarche.objects.count(), 4)
        s2 = initialiser_sources_marches()
        self.assertEqual(set(s1.keys()), set(s2.keys()))
        self.assertEqual(SourceMarche.objects.count(), 4)

    def test_importer_depuis_dgcmp_json_valide_filtre_et_deduplique(self):
        source = initialiser_sources_marches()["dgcmp-guinee"]
        donnees = [
            {
                "id": 15875,
                "date": "2026-12-18T23:57:42",
                "link": "https://dgcmp.gov.gn/avis-dattribution-test/",
                "title": {"rendered": "Avis d&rsquo;Attribution de contrat <b>ONCQ</b>"},
                "excerpt": {"rendered": "<p>Formation des cadres sur ISO&nbsp;17020.</p>"},
                "categories": [119],
            },
            {
                "id": 15865,
                "date": "2026-12-14T14:12:44",
                "link": "https://dgcmp.gov.gn/ami-ucep/",
                "title": {"rendered": "AMI Consultant firme UCEP"},
                "excerpt": {"rendered": "<p>Conception du dispositif opérationnel.</p>"},
                "categories": [126],
            },
            {
                "id": 99999,
                "date": "2026-12-10T10:00:00",
                "link": "https://site-externe-non-fiable.example/fake/",
                "title": {"rendered": "Lien hors domaine à rejeter"},
                "excerpt": {"rendered": ""},
                "categories": [1],
            },
        ]
        crees, maj = importer_depuis_dgcmp_json(donnees, source)
        self.assertEqual((crees, maj), (2, 0))
        self.assertEqual(AvisMarche.objects.count(), 2)

        attr = AvisMarche.objects.get(identifiant_externe="dgcmp-15875")
        self.assertEqual(attr.type_avis, "attribution")
        self.assertIn("ONCQ", attr.titre)
        self.assertNotIn("<b>", attr.titre)
        self.assertIn("’", attr.titre)

        ami = AvisMarche.objects.get(identifiant_externe="dgcmp-15865")
        self.assertEqual(ami.type_avis, "ami")

        # Déduplication au second passage
        crees2, maj2 = importer_depuis_dgcmp_json(donnees, source)
        self.assertEqual((crees2, maj2), (0, 2))
        self.assertEqual(AvisMarche.objects.count(), 2)

    def test_importer_depuis_worldbank_json_et_deduplique(self):
        source = initialiser_sources_marches()["worldbank-gn"]
        payload = {
            "procnotices": [
                {
                    "id": "OP00487695",
                    "notice_type": "Contract Award",
                    "noticedate": "15-Dec-2026",
                    "submission_date": "2026-12-15T00:00:00Z",
                    "notice_lang_name": "French",
                    "project_name": "Guinea Support to Local Governance Project 2",
                    "bid_reference_no": "GN-PAGL 2-563380-GO-RFQ",
                    "bid_description": "Acquisition de 388 équipements numériques",
                    "procurement_group": "GO",
                    "procurement_method_name": "Request for Quotations",
                },
                {
                    "id": "OP00500001",
                    "notice_type": "Request for Expression of Interest",
                    "noticedate": "20-Dec-2026",
                    "submission_date": "2027-02-15T00:00:00Z",
                    "notice_lang_name": "English",
                    "project_name": "Guinea Water Project",
                    "bid_reference_no": "GN-WATER-CS-01",
                    "bid_description": "Engineering consultancy services",
                    "procurement_group": "CS",
                    "procurement_method_name": "QCBS",
                },
            ]
        }
        crees, maj = importer_depuis_worldbank_json(payload, source)
        self.assertEqual((crees, maj), (2, 0))

        award = AvisMarche.objects.get(identifiant_externe="OP00487695")
        self.assertEqual(award.type_avis, "attribution")
        self.assertEqual(award.categorie_marche, "fournitures")
        self.assertIsNone(award.date_cloture)
        self.assertEqual(award.langue, "fr")
        self.assertTrue(award.url_officielle.endswith("/OP00487695"))

        ami = AvisMarche.objects.get(identifiant_externe="OP00500001")
        self.assertEqual(ami.type_avis, "ami")
        self.assertEqual(ami.categorie_marche, "consultants")
        self.assertEqual(ami.date_cloture, date(2027, 2, 15))
        self.assertEqual(ami.langue, "en")

        crees2, maj2 = importer_depuis_worldbank_json(payload, source)
        self.assertEqual((crees2, maj2), (0, 2))

    def test_collecter_tout_resilient_aux_erreurs_reseau(self):
        with patch("kaloum24_v2.marches.collecteurs._fetch_json", side_effect=OSError("timeout réseau")):
            bilan = collecter_tout(limite=10)
        self.assertEqual(bilan["crees"], 0)
        self.assertEqual(len(bilan["erreurs"]), 2)
        dgcmp = SourceMarche.objects.get(code="dgcmp-guinee")
        self.assertIn("timeout", dgcmp.derniere_erreur)
        self.assertIsNotNone(dgcmp.derniere_collecte)


class MarchesVuesEtCockpitTests(TestCase):
    def setUp(self):
        sources = initialiser_sources_marches()
        self.dgcmp = sources["dgcmp-guinee"]
        self.wb = sources["worldbank-gn"]
        aujourd_hui = timezone.localdate()

        self.avis_ouvert = AvisMarche.objects.create(
            source=self.dgcmp,
            identifiant_externe="dgcmp-1",
            reference="REF-ROUTE-01",
            titre="Réhabilitation voirie urbaine Kaloum",
            resume="Travaux d'assainissement et bitumage.",
            type_avis="aao",
            categorie_marche="travaux",
            autorite_contractante="Ministère des Infrastructures",
            date_publication=aujourd_hui,
            date_cloture=aujourd_hui + timedelta(days=20),
            url_officielle="https://dgcmp.gov.gn/voirie-kaloum/",
            visible=True,
        )
        self.avis_attribution = AvisMarche.objects.create(
            source=self.wb,
            identifiant_externe="OP-ATTR",
            reference="=HYPERLINK(\"http://evil\")",
            titre="Attribution fourniture équipements santé",
            resume="Contrat attribué.",
            type_avis="attribution",
            categorie_marche="fournitures",
            autorite_contractante="Guinea Health Project",
            date_publication=aujourd_hui - timedelta(days=5),
            url_officielle="https://projects.worldbank.org/en/projects-operations/procurement-detail/OP-ATTR",
            visible=True,
        )
        self.avis_masque = AvisMarche.objects.create(
            source=self.dgcmp,
            identifiant_externe="dgcmp-hidden",
            titre="Avis masqué confidentiel",
            type_avis="aao",
            categorie_marche="services",
            date_publication=aujourd_hui,
            url_officielle="https://dgcmp.gov.gn/hidden/",
            visible=False,
        )

        User = get_user_model()
        self.contrib = User.objects.create_user(
            username="contrib_m1", email="contrib@example.org", password="pw-contrib-m1"
        )
        ProfilMembre.objects.create(
            user=self.contrib, nom_public="Contrib M1", email_verifie=True, role="contributeur"
        )
        self.editeur = User.objects.create_user(
            username="editeur_m1", email="editeur@example.org", password="pw-editeur-m1"
        )
        ProfilMembre.objects.create(
            user=self.editeur, nom_public="Éditeur M1", email_verifie=True, role="editeur"
        )
        self.assertFalse(self.editeur.is_staff)

    def test_pages_publiques_filtres_et_zero_inline_style(self):
        r = self.client.get(reverse("marches:liste"))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode("utf-8")
        main_part = html.split("<main", 1)[1].split("</main>", 1)[0]
        self.assertNotIn('style="', main_part)
        self.assertIn("Réhabilitation voirie urbaine Kaloum", main_part)
        self.assertIn("Attribution fourniture équipements santé", main_part)
        self.assertNotIn("Avis masqué confidentiel", main_part)
        self.assertIn("marches/marches.css", html)

        # Filtre statut=ouverts
        r_ouv = self.client.get(reverse("marches:liste") + "?statut=ouverts")
        main_ouv = r_ouv.content.decode("utf-8").split("<main", 1)[1].split("</main>", 1)[0]
        self.assertIn("Réhabilitation voirie urbaine Kaloum", main_ouv)
        self.assertNotIn("Attribution fourniture équipements santé", main_ouv)

        # Filtre type + recherche
        r_q = self.client.get(reverse("marches:liste") + "?q=Kaloum&categorie=travaux&source=dgcmp-guinee")
        main_q = r_q.content.decode("utf-8").split("<main", 1)[1].split("</main>", 1)[0]
        self.assertIn("Réhabilitation voirie urbaine Kaloum", main_q)
        self.assertNotIn("Attribution fourniture équipements santé", main_q)

        # Fiche détail
        self.assertEqual(self.client.get(reverse("marches:detail", args=[self.avis_ouvert.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("marches:detail", args=[self.avis_masque.pk])).status_code, 404)

    def test_exports_csv_et_json_securises(self):
        r_csv = self.client.get(reverse("marches:export_csv"))
        self.assertEqual(r_csv.status_code, 200)
        self.assertIn("text/csv", r_csv["Content-Type"])
        corps_csv = r_csv.content.decode("utf-8")
        self.assertTrue(corps_csv.startswith("\ufeff"))
        # Injection de formule neutralisée par apostrophe
        self.assertIn("'=HYPERLINK", corps_csv)
        self.assertNotIn("Avis masqué confidentiel", corps_csv)

        r_json = self.client.get(reverse("marches:export_json"))
        self.assertEqual(r_json.status_code, 200)
        self.assertIn("max-age=300", r_json.get("Cache-Control", ""))
        data = json.loads(r_json.content.decode("utf-8"))
        self.assertEqual(data["total"], 2)
        titres = [a["titre"] for a in data["avis"]]
        self.assertNotIn("Avis masqué confidentiel", titres)

    def test_cockpit_edition_marches_permissions_et_actions(self):
        url = reverse("edition:marches")
        self.assertEqual(self.client.get(url).status_code, 302)

        self.client.force_login(self.contrib)
        self.assertEqual(self.client.get(url).status_code, 403)

        self.client.force_login(self.editeur)
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        main_part = r.content.decode("utf-8").split("<main", 1)[1].split("</main>", 1)[0]
        self.assertNotIn('style="', main_part)

        # Ajout manuel
        r_add = self.client.post(
            reverse("edition:marches_ajouter"),
            {
                "source_code": "armp-guinee",
                "type_avis": "aao",
                "categorie_marche": "services",
                "titre": "Audit des systèmes d'information publics",
                "reference": "ARMP-2027-01",
                "autorite_contractante": "ARMP",
                "url_officielle": "https://armpguinee.org/avis/audit-2027/",
                "date_publication": "2027-01-01",
                "resume": "Avis relayé manuellement.",
            },
        )
        self.assertEqual(r_add.status_code, 302)
        nouveau = AvisMarche.objects.get(reference="ARMP-2027-01")
        self.assertTrue(nouveau.visible)
        self.assertEqual(nouveau.source.code, "armp-guinee")

        # Bascule visibilité
        r_toggle = self.client.post(reverse("edition:marches_visibilite", args=[nouveau.pk]))
        self.assertEqual(r_toggle.status_code, 302)
        nouveau.refresh_from_db()
        self.assertFalse(nouveau.visible)
