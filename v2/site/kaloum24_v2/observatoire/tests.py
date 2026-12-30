"""Tests du Lot O1 : Changelog & Observatoire Kaloum24 Winndere."""
from datetime import date, timedelta
from io import StringIO

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import (
    ElementRoadmap,
    EntreeChangement,
    VersionPlateforme,
    cle_semver,
)
from .services import versions_publiques


class ObservatoireO1Tests(TestCase):
    def test_semver_validation_et_tri(self):
        v_invalide = VersionPlateforme(
            numero="v1.0",
            titre="Format invalide",
            date_publication=date(2026, 12, 30),
        )
        with self.assertRaises(ValidationError):
            v_invalide.full_clean()

        self.assertGreater(cle_semver("1.10.0"), cle_semver("1.2.0"))
        VersionPlateforme.objects.create(
            numero="1.2.0",
            titre="Mineure 2",
            date_publication=date(2026, 12, 1),
            statut_deploiement="deploye",
            visibilite="public",
        )
        VersionPlateforme.objects.create(
            numero="1.10.0",
            titre="Mineure 10",
            date_publication=date(2026, 12, 1),
            statut_deploiement="deploye",
            visibilite="public",
        )
        numeros = [v.numero for v in versions_publiques()]
        self.assertEqual(numeros, ["1.10.0", "1.2.0"])

    def test_generation_code_changement_configurable(self):
        c1 = EntreeChangement.objects.create(
            date_changement=date(2026, 12, 30),
            description_courte="Premier changement",
        )
        c2 = EntreeChangement.objects.create(
            date_changement=date(2026, 12, 30),
            description_courte="Deuxième changement",
        )
        self.assertEqual(c1.code, "K24-CHANGE-001")
        self.assertEqual(c2.code, "K24-CHANGE-002")

        with override_settings(OBSERVATOIRE_CHANGE_PREFIX="CIVICOM-CHANGE"):
            c3 = EntreeChangement.objects.create(
                date_changement=date(2026, 12, 30),
                description_courte="Changement préfixe personnalisé",
            )
            self.assertEqual(c3.code, "CIVICOM-CHANGE-001")

    def test_commande_initialiser_observatoire_idempotente(self):
        out = StringIO()
        call_command("initialiser_observatoire", stdout=out)
        self.assertEqual(VersionPlateforme.objects.count(), 7)
        self.assertEqual(EntreeChangement.objects.count(), 12)
        self.assertEqual(ElementRoadmap.objects.count(), 10)

        out2 = StringIO()
        call_command("initialiser_observatoire", stdout=out2)
        self.assertEqual(VersionPlateforme.objects.count(), 7)
        self.assertEqual(EntreeChangement.objects.count(), 12)
        self.assertEqual(ElementRoadmap.objects.count(), 10)
        self.assertIn("0 version(s), 0 changement(s), 0 élément(s)", out2.getvalue())

    def test_vues_publiques_o1_statuts_et_zero_inline_style(self):
        call_command("initialiser_observatoire", stdout=StringIO())
        routes = [
            reverse("observatoire:accueil"),
            reverse("observatoire:versions"),
            reverse("observatoire:version_detail", kwargs={"numero": "1.5.0"}),
            reverse("observatoire:journal"),
            reverse("observatoire:roadmap"),
        ]
        for url in routes:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
            html = r.content.decode("utf-8")
            main_part = html.split("<main", 1)[1].split("</main>", 1)[0]
            self.assertNotIn('style="', main_part, url)
            self.assertNotContains(r, "home/k24-ds.css" if "/pulaar/" in url else "bg-mackerel-300")
            self.assertContains(r, "observatoire/observatoire.css")

    def test_aucune_fausse_mention_operationnel_sans_sonde(self):
        call_command("initialiser_observatoire", stdout=StringIO())
        r = self.client.get(reverse("observatoire:accueil"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Non surveillé (sondes prévues au Lot O2)")
        self.assertNotContains(r, "Tous les services sont opérationnels")
        self.assertContains(r, "v1.5.0")

    def test_etancheite_public_prive_stricte(self):
        v_pub = VersionPlateforme.objects.create(
            numero="2.0.0",
            titre="Version publique",
            date_publication=date(2026, 12, 30),
            statut_deploiement="deploye",
            visibilite="public",
            resume_public="Résumé public propre.",
            notes_techniques_privees="SENTINELLE_NOTES_PRIVEES_991",
        )
        VersionPlateforme.objects.create(
            numero="2.1.0",
            titre="Version interne confidentielle",
            date_publication=date(2026, 12, 30),
            statut_deploiement="pre_prod",
            visibilite="interne",
        )
        VersionPlateforme.objects.create(
            numero="2.2.0",
            titre="Version brouillon secrète",
            date_publication=date(2026, 12, 30),
            statut_deploiement="brouillon",
            visibilite="brouillon",
        )
        EntreeChangement.objects.create(
            code="K24-CHANGE-900",
            version=v_pub,
            categorie="fonctionnalites",
            statut="deploye",
            visibilite="public",
            date_changement=date(2026, 12, 30),
            description_courte="Ajout public contrôlé",
            sauvegarde_ref="SENTINELLE_BACKUP_R2_992",
            plan_intervention="SENTINELLE_PLAN_993",
            procedure_rollback="SENTINELLE_ROLLBACK_994",
            url_confluence="https://confluence.example.org/SENTINELLE_CONF_995",
        )
        EntreeChangement.objects.create(
            code="K24-CHANGE-901",
            version=v_pub,
            categorie="securite",
            statut="en_cours",
            visibilite="interne",
            date_changement=date(2026, 12, 30),
            description_courte="SENTINELLE_CHANGEMENT_INTERNE_996",
        )
        ElementRoadmap.objects.create(
            slug="roadmap-secrete-test",
            titre="SENTINELLE_ROADMAP_INTERNE_997",
            statut="planifie",
            visibilite="interne",
        )

        # La version interne renvoie 404 publiquement
        self.assertEqual(
            self.client.get(reverse("observatoire:version_detail", kwargs={"numero": "2.1.0"})).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse("observatoire:version_detail", kwargs={"numero": "2.2.0"})).status_code,
            404,
        )

        sentinelles = [
            "SENTINELLE_NOTES_PRIVEES_991",
            "SENTINELLE_BACKUP_R2_992",
            "SENTINELLE_PLAN_993",
            "SENTINELLE_ROLLBACK_994",
            "SENTINELLE_CONF_995",
            "SENTINELLE_CHANGEMENT_INTERNE_996",
            "SENTINELLE_ROADMAP_INTERNE_997",
            "Version interne confidentielle",
            "Version brouillon secrète",
        ]
        for url in (
            reverse("observatoire:accueil"),
            reverse("observatoire:versions"),
            reverse("observatoire:version_detail", kwargs={"numero": "2.0.0"}),
            reverse("observatoire:journal"),
            reverse("observatoire:roadmap"),
        ):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
            html = r.content.decode("utf-8")
            for s in sentinelles:
                self.assertNotIn(s, html, f"Fuite de {s} sur {url}")

    def test_filtres_journal_et_roadmap(self):
        v1 = VersionPlateforme.objects.create(
            numero="1.0.0",
            titre="Initiale",
            date_publication=timezone.localdate() - timedelta(days=5),
            statut_deploiement="deploye",
            visibilite="public",
        )
        v2 = VersionPlateforme.objects.create(
            numero="1.1.0",
            titre="Ancienne",
            date_publication=timezone.localdate() - timedelta(days=120),
            statut_deploiement="deploye",
            visibilite="public",
        )
        EntreeChangement.objects.create(
            code="K24-CHANGE-010",
            version=v1,
            categorie="corrections",
            statut="deploye",
            visibilite="public",
            date_changement=timezone.localdate() - timedelta(days=5),
            description_courte="Correctif récent test",
        )
        EntreeChangement.objects.create(
            code="K24-CHANGE-011",
            version=v2,
            categorie="seo",
            statut="valide",
            visibilite="public",
            date_changement=timezone.localdate() - timedelta(days=120),
            description_courte="Amélioration SEO ancienne",
        )

        r_cat = self.client.get(reverse("observatoire:journal"), {"categorie": "corrections"})
        self.assertContains(r_cat, "Correctif récent test")
        self.assertNotContains(r_cat, "Amélioration SEO ancienne")

        r_per = self.client.get(reverse("observatoire:journal"), {"periode": "30j"})
        self.assertContains(r_per, "Correctif récent test")
        self.assertNotContains(r_per, "Amélioration SEO ancienne")

        r_ver = self.client.get(reverse("observatoire:journal"), {"version": "1.1.0"})
        self.assertContains(r_ver, "Amélioration SEO ancienne")
        self.assertNotContains(r_ver, "Correctif récent test")

        ElementRoadmap.objects.create(
            slug="rm-planifie-test",
            titre="Fonction planifiée test",
            statut="planifie",
            categorie="performance",
            visibilite="public",
        )
        ElementRoadmap.objects.create(
            slug="rm-deploye-test",
            titre="Fonction déployée test",
            statut="deploye",
            categorie="ux_ui",
            visibilite="public",
        )
        r_rm = self.client.get(reverse("observatoire:roadmap"), {"statut": "planifie"})
        self.assertContains(r_rm, "Fonction planifiée test")
        self.assertNotContains(r_rm, "Fonction déployée test")
        self.assertContains(r_rm, "50 %")
