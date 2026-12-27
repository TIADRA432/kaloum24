"""Tests du module audience (N1 bis : télémétrie first-party, journal recherches, abonnés, admin CSV)."""
import json

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from kaloum24_v2.utils.models import ArticleTopic

from .models import AbonneLecteur, EnvoiResume, JournalRecherche, MesurePageJour
from .views import INSCRIPTIONS_PAR_HEURE_IP, MESURES_PAR_HEURE_IP


class MesureFirstPartyTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse("audience:mesure")

    def _poster(self, payload, origine="http://testserver"):
        kwargs = {"content_type": "application/json"}
        if origine is not None:
            kwargs["HTTP_ORIGIN"] = origine
        return self.client.post(self.url, json.dumps(payload), **kwargs)

    def test_enregistre_vue_lecture_partage_et_temps(self):
        r1 = self._poster({"type": "vue", "chemin": "/actualites/test/", "titre": "Test", "rubrique": "societe"})
        self.assertEqual(r1.status_code, 200)
        self._poster({"type": "lecture_50", "chemin": "/actualites/test/"})
        self._poster({"type": "lecture_100", "chemin": "/actualites/test/"})
        self._poster({"type": "partage", "chemin": "/actualites/test/"})
        self._poster({"type": "temps", "chemin": "/actualites/test/", "duree": 9999})  # plafonné à 600 s

        m = MesurePageJour.objects.get(chemin="/actualites/test/")
        self.assertEqual((m.vues, m.lus_50, m.lus_100, m.partages), (1, 1, 1, 1))
        self.assertEqual((m.temps_total_s, m.temps_mesures), (600, 1))
        self.assertEqual(m.rubrique, "societe")

    def test_refus_origine_chemin_exclu_et_type_inconnu(self):
        self.assertEqual(self._poster({"type": "vue", "chemin": "/"}, origine=None).status_code, 400)
        self.assertEqual(self._poster({"type": "vue", "chemin": "/"}, origine="https://evil.example").status_code, 400)
        self.assertEqual(self._poster({"type": "vue", "chemin": "/admin/secret/"}).status_code, 400)
        self.assertEqual(self._poster({"type": "vue", "chemin": "//evil.example/x"}).status_code, 400)
        self.assertEqual(self._poster({"type": "inconnu", "chemin": "/"}).status_code, 400)
        self.assertEqual(MesurePageJour.objects.count(), 0)

    def test_equipe_connectee_ignoree_dans_mesure(self):
        User = get_user_model()
        staff = User.objects.create_user(username="staffaud", password="x" * 12, is_staff=True)
        self.client.force_login(staff)
        r = self._poster({"type": "vue", "chemin": "/actualites/test/"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json().get("ignore"))
        self.assertEqual(MesurePageJour.objects.count(), 0)

    def test_limite_frequence_mesures(self):
        from unittest.mock import patch
        with patch("kaloum24_v2.audience.views.MESURES_PAR_HEURE_IP", 2):
            self.assertEqual(self._poster({"type": "vue", "chemin": "/a/"}).status_code, 200)
            self.assertEqual(self._poster({"type": "vue", "chemin": "/a/"}).status_code, 200)
            self.assertEqual(self._poster({"type": "vue", "chemin": "/a/"}).status_code, 429)


class JournalRechercheTests(TestCase):
    def test_recherche_site_et_pulaar_enregistrees(self):
        r1 = self.client.get(reverse("search"), {"query": "motintrouvablexyz"})
        self.assertEqual(r1.status_code, 200)
        j_site = JournalRecherche.objects.get(source="site", requete_norm="motintrouvablexyz")
        self.assertEqual(j_site.nb_recherches, 1)
        self.assertEqual(j_site.sans_resultat_total, 1)

        # Deuxième recherche identique en majuscules : agrégée
        self.client.get(reverse("search"), {"query": "MotIntrouvableXYZ"})
        j_site.refresh_from_db()
        self.assertEqual(j_site.nb_recherches, 2)
        self.assertEqual(j_site.sans_resultat_total, 2)

        # Dictionnaire pulaar
        r2 = self.client.get(reverse("pulaar:accueil"), {"q": "kelmeintrouvable"})
        self.assertEqual(r2.status_code, 200)
        j_pul = JournalRecherche.objects.get(source="pulaar", requete_norm="kelmeintrouvable")
        self.assertEqual(j_pul.nb_recherches, 1)
        self.assertEqual(j_pul.sans_resultat_total, 1)


class AbonneLecteurTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse("s_inscrire")
        ArticleTopic.objects.get_or_create(slug="economie", defaults={"title": "Économie"})

    def test_inscription_complete_puis_mise_a_jour_et_desinscription(self):
        r_get = self.client.get(self.url)
        self.assertEqual(r_get.status_code, 200)
        self.assertContains(r_get, "noindex")
        self.assertNotContains(r_get, 'name="accord_contact" required checked')

        r = self.client.post(self.url, {
            "email": "Lecteur@Example.ORG",
            "whatsapp": "+224 620 11 22 33",
            "nom": "Aissatou",
            "ville": "Labé",
            "pays": "Guinée",
            "langues": ["fr", "ff", "invalide"],
            "rubriques": ["economie", "fausse"],
            "tranche_age": "25-34",
            "secteur": "Santé",
            "origine_inscription": "article",
            "accord_contact": "on",
        })
        self.assertEqual(r.status_code, 302)
        self.assertIn("inscrit=1", r["Location"])

        ab = AbonneLecteur.objects.get()
        self.assertEqual(ab.email, "lecteur@example.org")
        self.assertEqual(ab.ville, "Labé")
        self.assertEqual(ab.langues, ["ff", "fr"])
        self.assertEqual(ab.rubriques, ["economie"])
        self.assertTrue(ab.actif)

        # Réinscription même e-mail : dédoublonnage + mise à jour
        r2 = self.client.post(self.url, {
            "email": "lecteur@example.org",
            "ville": "Conakry",
            "accord_contact": "on",
        })
        self.assertEqual(r2.status_code, 302)
        self.assertEqual(AbonneLecteur.objects.count(), 1)
        ab.refresh_from_db()
        self.assertEqual(ab.ville, "Conakry")

        # Désinscription puis suppression définitive
        url_quitter = reverse("audience:desinscrire", args=[ab.jeton_desinscription])
        self.assertEqual(self.client.get(url_quitter).status_code, 200)
        self.client.post(url_quitter)
        ab.refresh_from_db()
        self.assertFalse(ab.actif)
        self.client.post(url_quitter, {"supprimer": "1"})
        self.assertEqual(AbonneLecteur.objects.count(), 0)

    def test_validations_et_honeypot(self):
        # Honeypot
        r_bot = self.client.post(self.url, {"site_web": "spam.example", "email": "a@b.org", "accord_contact": "on"})
        self.assertEqual(r_bot.status_code, 302)
        self.assertEqual(AbonneLecteur.objects.count(), 0)

        # Sans contact
        self.assertEqual(self.client.post(self.url, {"accord_contact": "on"}).status_code, 400)
        # Sans accord
        self.assertEqual(self.client.post(self.url, {"email": "a@b.org"}).status_code, 400)
        # WhatsApp invalide
        self.assertEqual(self.client.post(self.url, {"whatsapp": "abc", "accord_contact": "on"}).status_code, 400)
        # E-mail invalide
        self.assertEqual(self.client.post(self.url, {"email": "pas-un-mail", "accord_contact": "on"}).status_code, 400)
        self.assertEqual(AbonneLecteur.objects.count(), 0)

    def test_limite_frequence_inscription(self):
        from unittest.mock import patch
        with patch("kaloum24_v2.audience.views.INSCRIPTIONS_PAR_HEURE_IP", 2):
            for i in range(2):
                r = self.client.post(self.url, {"email": f"u{i}@example.org", "accord_contact": "on"})
                self.assertEqual(r.status_code, 302)
            r_block = self.client.post(self.url, {"email": "u3@example.org", "accord_contact": "on"})
            self.assertEqual(r_block.status_code, 400)


class AdminAudienceTests(TestCase):
    def setUp(self):
        User = get_user_model()
        perm = Permission.objects.get(codename="access_admin")
        self.redacteur = User.objects.create_user(username="redac2", password="x" * 12, is_staff=True)
        self.redacteur.user_permissions.add(perm)
        self.relecteur = User.objects.create_user(username="relec2", password="x" * 12, is_staff=True)
        self.relecteur.user_permissions.add(perm)
        grp, _ = Group.objects.get_or_create(name="Relecteurs")
        self.relecteur.groups.add(grp)

        MesurePageJour.objects.create(chemin="/actualites/a/", vues=10, lus_50=7, lus_100=4, temps_total_s=240, temps_mesures=4)
        JournalRecherche.objects.create(source="pulaar", requete_norm="manquant", requete_affiche="manquant", nb_recherches=3, sans_resultat_total=3)
        AbonneLecteur.objects.create(email="ab@example.org", nom="=CMD()", ville="Conakry", pays="Guinée", accord_contact=True)

    def test_tableau_et_exports_csv_proteges(self):
        url_tab = reverse("audience_tableau")
        url_csv_ab = reverse("audience_export_abonnes")
        url_csv_rech = reverse("audience_export_recherches")

        # Staff non Relecteur : bloqué
        self.client.force_login(self.redacteur)
        for u in (url_tab, url_csv_ab, url_csv_rech):
            r_refus = self.client.get(u)
            self.assertIn(r_refus.status_code, (302, 403))
            self.assertNotIn(b"ab@example.org", r_refus.content)

        # Relecteur : accès OK + anti-injection CSV vérifiée
        self.client.force_login(self.relecteur)
        r_tab = self.client.get(url_tab)
        self.assertEqual(r_tab.status_code, 200)
        self.assertIn("no-store", r_tab["Cache-Control"])
        self.assertContains(r_tab, "/actualites/a/")
        self.assertContains(r_tab, "manquant")
        self.assertContains(r_tab, "Conakry")

        r_ab = self.client.get(url_csv_ab)
        self.assertEqual(r_ab.status_code, 200)
        csv_text = r_ab.content.decode("utf-8-sig")
        self.assertIn("ab@example.org", csv_text)
        self.assertIn("'=CMD()", csv_text)  # protégé contre injection de formule

        r_rech = self.client.get(url_csv_rech)
        self.assertEqual(r_rech.status_code, 200)
        self.assertIn("manquant", r_rech.content.decode("utf-8-sig"))

    def test_sw_exclut_routes_audience(self):
        r = self.client.get("/sw.js")
        self.assertContains(r, "s-inscrire")
        self.assertContains(r, "audience")


class LettreResumeTests(TestCase):
    def setUp(self):
        from django.core import mail

        mail.outbox.clear()
        User = get_user_model()
        perm = Permission.objects.get(codename="access_admin")
        self.relecteur = User.objects.create_user(username="relec_l", password="x" * 12, is_staff=True)
        self.relecteur.user_permissions.add(perm)
        grp, _ = Group.objects.get_or_create(name="Relecteurs")
        self.relecteur.groups.add(grp)
        self.admin = User.objects.create_superuser(username="boss_l", password="x" * 12, email="boss@example.org")

        self.ab_eco = AbonneLecteur.objects.create(
            email="eco@example.org", rubriques=["economie"], accord_contact=True, actif=True,
        )
        self.ab_tous = AbonneLecteur.objects.create(
            email="tous@example.org", rubriques=[], accord_contact=True, actif=True,
        )
        self.ab_sport = AbonneLecteur.objects.create(
            email="sport@example.org", rubriques=["sport"], accord_contact=True, actif=True,
        )
        self.ab_inactif = AbonneLecteur.objects.create(
            email="off@example.org", rubriques=[], accord_contact=True, actif=False,
        )
        self.ab_wa_seul = AbonneLecteur.objects.create(
            whatsapp="+224620000001", accord_contact=True, actif=True,
        )

    def test_lettre_reservee_au_superuser_et_envoi_individuel(self):
        from django.core import mail

        url = reverse("audience_lettre")

        # Relecteur (non superuser) : bloqué
        self.client.force_login(self.relecteur)
        self.assertIn(self.client.get(url).status_code, (302, 403))

        # Superuser : accès OK
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(url).status_code, 200)

        # Envoi test : 1 seul e-mail, aucun EnvoiResume créé
        r_test = self.client.post(url, {
            "action": "tester",
            "sujet": "Résumé de la semaine",
            "intro": "Voici les 3 sujets majeurs.",
            "email_test": "boss@example.org",
        })
        self.assertEqual(r_test.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("[TEST]", mail.outbox[0].subject)
        self.assertEqual(EnvoiResume.objects.count(), 0)

        # Sans case confirme : rien envoyé
        mail.outbox.clear()
        self.client.post(url, {
            "action": "envoyer",
            "sujet": "Résumé Économie",
            "intro": "Sélection économique.",
            "rubrique": "economie",
        })
        self.assertEqual(len(mail.outbox), 0)

        # Avec confirme et filtre rubrique=economie : touche eco@ et tous@ (jamais sport@, off@ ni WA seul)
        r_send = self.client.post(url, {
            "action": "envoyer",
            "sujet": "Résumé Économie",
            "intro": "Sélection économique.",
            "rubrique": "economie",
            "confirme": "1",
        })
        self.assertEqual(r_send.status_code, 302)
        self.assertEqual(len(mail.outbox), 2)
        dests = {m.to[0] for m in mail.outbox}
        self.assertEqual(dests, {"eco@example.org", "tous@example.org"})
        for m in mail.outbox:
            # 1 seul destinataire par e-mail (aucune fuite d'adresse) + lien de désinscription personnel
            self.assertEqual(len(m.to), 1)
            self.assertIn("/audience/quitter/", m.body)
            self.assertTrue(m.alternatives)

        lot = EnvoiResume.objects.get()
        self.assertEqual((lot.destinataires, lot.reussis, lot.echecs), (2, 2, 0))
