"""Tests du Lot O1 : Changelog & Observatoire Kaloum24 Winndere."""
from datetime import date, timedelta
from io import StringIO

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import (
    ComposantService,
    ElementRoadmap,
    EntreeChangement,
    IncidentService,
    MediaEvolution,
    SnapshotMetrique,
    SondeService,
    VersionPlateforme,
    cle_semver,
)
from .services import versions_publiques
from .sondes import initialiser_composants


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
        self.assertEqual(VersionPlateforme.objects.count(), 13)
        self.assertEqual(EntreeChangement.objects.count(), 24)
        self.assertEqual(ElementRoadmap.objects.count(), 16)

        out2 = StringIO()
        call_command("initialiser_observatoire", stdout=out2)
        self.assertEqual(VersionPlateforme.objects.count(), 13)
        self.assertEqual(EntreeChangement.objects.count(), 24)
        self.assertEqual(ElementRoadmap.objects.count(), 16)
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
        self.assertContains(r, "Aucun composant n&#x27;est encore surveillé par une sonde récente.")
        self.assertNotContains(r, "Tous les services sont opérationnels")
        self.assertContains(r, "v1.11.0")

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


class ObservatoireO2Tests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from kaloum24_v2.compte.models import ProfilMembre

        User = get_user_model()
        self.contrib = User.objects.create_user(
            username="o2_contrib",
            email="o2_contrib@example.org",
            password="MotDePasseTresRobuste2026!",
            is_staff=False,
            is_superuser=False,
        )
        ProfilMembre.objects.create(
            user=self.contrib,
            nom_public="Contributeur O2",
            role="contributeur",
            email_verifie=True,
            email_verifie_le=timezone.now(),
        )
        self.editeur = User.objects.create_user(
            username="o2_editeur",
            email="o2_editeur@example.org",
            password="MotDePasseTresRobuste2026!",
            is_staff=False,
            is_superuser=False,
        )
        ProfilMembre.objects.create(
            user=self.editeur,
            nom_public="Éditeur O2",
            role="editeur",
            email_verifie=True,
            email_verifie_le=timezone.now(),
        )

    def test_statut_honnete_sans_sonde_et_sonde_perimee(self):
        initialiser_composants()
        self.assertEqual(ComposantService.objects.count(), 9)
        comp = ComposantService.objects.get(slug="base-donnees")
        self.assertEqual(comp.statut_effectif(), "non_surveille")

        # Sonde périmée (> 24h) => retombe honnêtement à non_surveille
        comp.statut_courant = "operationnel"
        comp.est_surveille = True
        comp.derniere_sonde_le = timezone.now() - timedelta(hours=30)
        comp.save()
        self.assertEqual(comp.statut_effectif(), "non_surveille")

        # Sonde récente => operationnel
        comp.derniere_sonde_le = timezone.now() - timedelta(minutes=5)
        comp.save()
        self.assertEqual(comp.statut_effectif(), "operationnel")

    def test_commande_verifier_services_reelle_et_maintenance(self):
        initialiser_composants()
        comp_maint = ComposantService.objects.get(slug="recherche")
        comp_maint.statut_courant = "maintenance"
        comp_maint.est_surveille = True
        comp_maint.save()

        out = StringIO()
        call_command("verifier_services", stdout=out)

        bdd = ComposantService.objects.get(slug="base-donnees")
        self.assertEqual(bdd.statut_courant, "operationnel")
        self.assertTrue(bdd.est_surveille)
        self.assertIsNotNone(bdd.derniere_latence_ms)
        self.assertTrue(SondeService.objects.filter(composant=bdd).exists())

        ext = ComposantService.objects.get(slug="services-externes")
        self.assertEqual(ext.statut_courant, "non_surveille")

        comp_maint.refresh_from_db()
        self.assertEqual(comp_maint.statut_courant, "maintenance")

    def test_page_publique_statut_et_etancheite_incidents(self):
        initialiser_composants()
        bdd = ComposantService.objects.get(slug="base-donnees")
        IncidentService.objects.create(
            composant=bdd,
            titre="Incident public test",
            gravite="mineur",
            statut="en_cours",
            visibilite="public",
            resume_public="Ralentissement ponctuel constaté.",
            postmortem_prive="SENTINELLE_POSTMORTEM_999",
        )
        IncidentService.objects.create(
            composant=bdd,
            titre="SENTINELLE_INCIDENT_INTERNE_888",
            gravite="critique",
            statut="en_cours",
            visibilite="interne",
        )

        r = self.client.get(reverse("observatoire:statut"))
        self.assertEqual(r.status_code, 200)
        self.assertIn("no-cache", r.get("Cache-Control", ""))
        self.assertContains(r, "Incident public test")
        self.assertContains(r, "Ralentissement ponctuel constaté.")
        self.assertNotContains(r, "SENTINELLE_POSTMORTEM_999")
        self.assertNotContains(r, "SENTINELLE_INCIDENT_INTERNE_888")
        html = r.content.decode("utf-8")
        main_part = html.split("<main", 1)[1].split("</main>", 1)[0]
        self.assertNotIn('style="', main_part)

    def test_cockpit_prive_permissions_et_actions(self):
        url = reverse("edition:observatoire")
        # Anonyme -> redirection connexion
        r_anon = self.client.get(url)
        self.assertEqual(r_anon.status_code, 302)
        self.assertIn("/compte/", r_anon["Location"])

        # Contributeur simple non-éditeur -> 403
        self.client.force_login(self.contrib)
        self.assertEqual(self.client.get(url).status_code, 403)

        # Éditeur is_staff=False -> 200, noindex, no-cache
        self.client.force_login(self.editeur)
        r_ed = self.client.get(url)
        self.assertEqual(r_ed.status_code, 200)
        self.assertContains(r_ed, 'noindex, nofollow')
        self.assertIn("no-cache", r_ed.get("Cache-Control", ""))

        # Lancer les sondes réelles depuis le cockpit
        r_s = self.client.post(reverse("edition:observatoire_sonder"), follow=True)
        self.assertEqual(r_s.status_code, 200)
        self.assertEqual(ComposantService.objects.get(slug="base-donnees").statut_courant, "operationnel")

        # Basculer maintenance
        comp = ComposantService.objects.get(slug="publication")
        self.client.post(
            reverse("edition:observatoire_maintenance"),
            {"composant_id": comp.pk, "action": "activer"},
        )
        comp.refresh_from_db()
        self.assertEqual(comp.statut_courant, "maintenance")

        # Créer & résoudre un incident
        self.client.post(
            reverse("edition:observatoire_incident"),
            {
                "action": "creer",
                "titre": "Test incident cockpit",
                "composant_id": comp.pk,
                "gravite": "mineur",
                "statut": "en_cours",
                "visibilite": "interne",
                "postmortem_prive": "Trace privée cockpit",
            },
        )
        inc = IncidentService.objects.get(titre="Test incident cockpit")
        self.client.post(
            reverse("edition:observatoire_incident"),
            {"action": "statut", "incident_id": inc.pk, "statut": "resolu"},
        )
        inc.refresh_from_db()
        self.assertEqual(inc.statut, "resolu")
        self.assertIsNotNone(inc.resolu_le)

        # Créer un changement K24-CHANGE-XXX
        self.client.post(
            reverse("edition:observatoire_changement"),
            {
                "action": "creer",
                "description_courte": "Changement créé depuis cockpit",
                "categorie": "maintenance",
                "statut": "propose",
                "visibilite": "interne",
            },
        )
        self.assertTrue(EntreeChangement.objects.filter(description_courte="Changement créé depuis cockpit", code__startswith="K24-CHANGE-").exists())

    def test_sw_exclut_evolutions_statut(self):
        r_sw = self.client.get(reverse("sw"))
        self.assertEqual(r_sw.status_code, 200)
        self.assertContains(r_sw, r"/^\/evolutions\/statut\//")


class ObservatoireO3Tests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from kaloum24_v2.compte.models import ProfilMembre

        User = get_user_model()
        self.contrib = User.objects.create_user(
            username="o3_contrib",
            email="o3_contrib@example.org",
            password="MotDePasseTresRobuste2026!",
            is_staff=False,
            is_superuser=False,
        )
        ProfilMembre.objects.create(
            user=self.contrib,
            nom_public="Contributeur O3",
            role="contributeur",
            email_verifie=True,
            email_verifie_le=timezone.now(),
        )
        self.editeur = User.objects.create_user(
            username="o3_editeur",
            email="o3_editeur@example.org",
            password="MotDePasseTresRobuste2026!",
            is_staff=False,
            is_superuser=False,
        )
        ProfilMembre.objects.create(
            user=self.editeur,
            nom_public="Éditeur O3",
            role="editeur",
            email_verifie=True,
            email_verifie_le=timezone.now(),
        )

    def test_performances_zero_donnee_inventee(self):
        r = self.client.get(reverse("observatoire:performances"))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode("utf-8")
        main_part = html.split("<main", 1)[1].split("</main>", 1)[0]
        self.assertIn("Indisponible", main_part)
        self.assertNotIn("<svg", main_part)
        self.assertNotIn('style="', main_part)

    def test_performances_donnees_reelles_audience_et_cwv(self):
        from kaloum24_v2.audience.models import MesurePageJour

        auj = timezone.localdate()
        for delta, vues in ((2, 12), (1, 18), (0, 25)):
            MesurePageJour.objects.create(
                jour=auj - timedelta(days=delta),
                chemin="/actualites/test-o3/",
                titre="Article O3",
                vues=vues,
                lus_100=5,
                partages=2,
            )
        SnapshotMetrique.objects.create(
            jour=auj,
            famille="perf",
            cle="lcp_ms",
            libelle="LCP",
            valeur=1420.0,
            unite="ms",
            source="lighthouse",
            fiabilite="mesure",
            visibilite="public",
        )
        SnapshotMetrique.objects.create(
            jour=auj,
            famille="seo",
            cle="clics",
            libelle="Clics privés",
            valeur=876543.0,
            source="gsc",
            fiabilite="mesure",
            visibilite="interne",
        )
        out = StringIO()
        call_command("synchroniser_metriques", stdout=out)
        self.assertIn("3 audience", out.getvalue())

        r = self.client.get(reverse("observatoire:performances"), {"periode": "30"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "1420 ms")
        self.assertContains(r, "55")
        self.assertContains(r, "Article O3")
        self.assertContains(r, "<svg")
        main_part = r.content.decode("utf-8").split("<main", 1)[1].split("</main>", 1)[0]
        self.assertNotIn("876543", main_part)
        self.assertContains(r, "Source non connectée")

    def test_galerie_evolutions_webp_sans_exif_et_etancheite(self):
        import io
        import tempfile
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MEDIA_ROOT=tmpdir):
                img = Image.new("RGB", (400, 300), color=(30, 43, 99))
                exif = img.getexif()
                exif[271] = "TestPhoneEXIF"  # Tag Make
                buf = io.BytesIO()
                img.save(buf, format="JPEG", exif=exif)
                fichier = SimpleUploadedFile("avant.jpg", buf.getvalue(), content_type="image/jpeg")

                self.client.force_login(self.editeur)
                r = self.client.post(
                    reverse("edition:observatoire_media"),
                    {
                        "action": "creer",
                        "titre": "Refonte header O3",
                        "type_media": "capture",
                        "fichier_apres": fichier,
                        "legende": "Nouvelle barre",
                    },
                    follow=True,
                )
                self.assertEqual(r.status_code, 200)
                media = MediaEvolution.objects.get(titre="Refonte header O3")
                self.assertEqual(media.visibilite, "interne")
                self.assertTrue(media.fichier_apres.name.endswith(".webp"))

                with Image.open(media.fichier_apres.path) as out_im:
                    self.assertEqual(out_im.format, "WEBP")
                    self.assertEqual(len(out_im.getexif()), 0)

                # Invisible tant que interne
                r_gal_priv = self.client.get(reverse("observatoire:galerie"))
                self.assertNotContains(r_gal_priv, "Refonte header O3")

                # Passage en public -> visible sans style inline
                self.client.post(
                    reverse("edition:observatoire_media"),
                    {"action": "visibilite", "media_id": media.pk, "visibilite": "public"},
                )
                r_gal_pub = self.client.get(reverse("observatoire:galerie"))
                self.assertEqual(r_gal_pub.status_code, 200)
                self.assertContains(r_gal_pub, "Refonte header O3")
                html = r_gal_pub.content.decode("utf-8")
                main_part = html.split("<main", 1)[1].split("</main>", 1)[0]
                self.assertNotIn('style="', main_part)

    def test_cockpit_metriques_permissions_et_actions(self):
        url = reverse("edition:observatoire_metriques")
        self.assertEqual(self.client.post(url, {"action": "synchroniser"}).status_code, 302)

        self.client.force_login(self.contrib)
        self.assertEqual(self.client.post(url, {"action": "synchroniser"}).status_code, 403)

        self.client.force_login(self.editeur)
        r = self.client.post(
            url,
            {
                "action": "enregistrer",
                "jour": timezone.localdate().isoformat(),
                "famille": "seo",
                "cle": "pages_indexees",
                "valeur": "124",
                "unite": "",
                "source": "gsc",
                "visibilite": "public",
            },
            follow=True,
        )
        self.assertEqual(r.status_code, 200)
        self.assertTrue(
            SnapshotMetrique.objects.filter(cle="pages_indexees", valeur=124.0, source="gsc").exists()
        )


class ObservatoireO4Tests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from kaloum24_v2.compte.models import ProfilMembre

        User = get_user_model()
        self.contrib = User.objects.create_user(
            username="o4_contrib",
            email="o4_contrib@example.org",
            password="MotDePasseTresRobuste2026!",
            is_staff=False,
            is_superuser=False,
        )
        ProfilMembre.objects.create(
            user=self.contrib,
            nom_public="Contributeur O4",
            role="contributeur",
            email_verifie=True,
            email_verifie_le=timezone.now(),
        )
        self.editeur = User.objects.create_user(
            username="o4_editeur",
            email="o4_editeur@example.org",
            password="MotDePasseTresRobuste2026!",
            is_staff=False,
            is_superuser=False,
        )
        ProfilMembre.objects.create(
            user=self.editeur,
            nom_public="Éditeur O4",
            role="editeur",
            email_verifie=True,
            email_verifie_le=timezone.now(),
        )

    def test_categorisation_commits_et_ticket_ref(self):
        from .automatisation import categoriser_commit, extraire_ticket_ref

        self.assertEqual(categoriser_commit("feat(prix): ajout filtre"), "fonctionnalites")
        self.assertEqual(categoriser_commit("fix: correction bug date"), "corrections")
        self.assertEqual(categoriser_commit("perf(home): cache requêtes"), "performance")
        self.assertEqual(categoriser_commit("sec: durcissement entêtes"), "securite")
        self.assertEqual(categoriser_commit("ci(actions): job lint"), "automatisations")
        self.assertEqual(categoriser_commit("design(ds): contraste AA"), "ux_ui")
        self.assertEqual(categoriser_commit("chore: nettoyage"), "maintenance")

        self.assertEqual(extraire_ticket_ref("feat: module PR #88"), "PR #88")
        self.assertEqual(extraire_ticket_ref("fix: K24-CHANGE-042 corrige"), "K24-CHANGE-042")

    def test_proposer_brouillon_release_jamais_public(self):
        from .automatisation import proposer_brouillon_depuis_commits

        commits = [
            {"sha": "abcdef1234567", "date": "2026-12-30", "sujet": "feat(obs): nouveau widget PR #99"},
            {"sha": "1234567abcdef", "date": "2026-12-30", "sujet": "fix(obs): correction fuseau horaire"},
        ]
        # dry_run ne crée rien en base
        res_dry = proposer_brouillon_depuis_commits("1.7.0", "Release test", commits, dry_run=True)
        self.assertEqual(VersionPlateforme.objects.filter(numero="1.7.0").count(), 0)
        self.assertIn("VALIDATION HUMAINE OBLIGATOIRE", res_dry["markdown"])

        # Exécution réelle : strictement en brouillon, jamais public
        res1 = proposer_brouillon_depuis_commits("1.7.0", "Release test", commits, dry_run=False)
        self.assertTrue(res1["version_creee"])
        self.assertEqual(res1["nb_changements_crees"], 2)
        v = VersionPlateforme.objects.get(numero="1.7.0")
        self.assertEqual(v.visibilite, "brouillon")
        self.assertTrue(all(c.visibilite == "brouillon" for c in v.changements.all()))

        # Idempotent au second appel
        res2 = proposer_brouillon_depuis_commits("1.7.0", "Release test", commits, dry_run=False)
        self.assertFalse(res2["version_creee"])
        self.assertEqual(res2["nb_changements_crees"], 0)

        # Totalement invisible publiquement
        self.assertNotContains(self.client.get(reverse("observatoire:accueil")), "1.7.0")
        self.assertNotContains(self.client.get(reverse("observatoire:journal")), "nouveau widget")

    def test_export_confluence_permissions_et_contenu(self):
        ch = EntreeChangement.objects.create(
            code="K24-CHANGE-777",
            date_changement=date(2026, 12, 30),
            description_courte="Intervention technique test",
            sauvegarde_ref="R2 archive 2026-12-30",
            procedure_rollback="python manage.py migrate observatoire zero",
            url_confluence="https://confluence.example.org/k24-change-777",
            visibilite="interne",
        )
        url = reverse("edition:observatoire_confluence", kwargs={"changement_id": ch.pk})
        self.assertEqual(self.client.get(url).status_code, 302)

        self.client.force_login(self.contrib)
        self.assertEqual(self.client.get(url).status_code, 403)

        self.client.force_login(self.editeur)
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/markdown", r["Content-Type"])
        self.assertIn("no-cache", r.get("Cache-Control", ""))
        txt = r.content.decode("utf-8")
        self.assertIn("K24-CHANGE-777", txt)
        self.assertIn("R2 archive 2026-12-30", txt)
        self.assertIn("migrate observatoire zero", txt)
        self.assertIn("https://confluence.example.org/k24-change-777", txt)

    def test_lien_discret_evolutions_dans_footer(self):
        r = self.client.get(reverse("prix"))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode("utf-8")
        footer = html.split("<footer", 1)[1].split("</footer>", 1)[0]
        header_nav = html.split('aria-label="Navigation principale"', 1)[1].split("</nav>", 1)[0]
        self.assertIn('href="/evolutions/"', footer)
        self.assertIn("Évolutions du site", footer)
        self.assertNotIn("/evolutions/", header_nav)
