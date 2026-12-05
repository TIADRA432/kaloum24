"""Stockage privé des pièces jointes, contrôles étendus de verifier_dictionnaire, files de tri (2026-12-05)."""
import shutil
import tempfile
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from .management.commands.verifier_dictionnaire import verifier
from .models import (PulaarDialect, PulaarEntry, PulaarPos, PulaarProposal, PulaarSense, PulaarSource,
                     PulaarTranslation)
from .stockage import StockagePropositionsLocal

MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA)
class StockagePriveTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.p = PulaarProposal.objects.create(term_lemma="nagge", definition_ff="Kulle")
        self.p.audio_file.save("nagge.mp3", ContentFile(b"ID3audio"), save=True)

    def test_fichier_dans_le_stockage_prive_pas_dans_les_medias(self):
        self.assertIsInstance(self.p.audio_file.storage, StockagePropositionsLocal)
        self.assertNotEqual(self.p.audio_file.storage, default_storage)
        self.assertIn("propositions-privees", self.p.audio_file.path)
        with self.assertRaises(ValueError):  # aucune adresse publique
            self.p.audio_file.url

    def test_vue_reservee_a_l_equipe(self):
        url = reverse("pulaar_proposition_fichier", args=[self.p.pk, "audio"])
        r = self.client.get(url)
        self.assertNotEqual(r.status_code, 200)  # anonyme : redirigé vers la connexion
        u = get_user_model().objects.create_superuser("adm", "a@b.c", "x")
        self.client.force_login(u)
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b"".join(r.streaming_content), b"ID3audio")
        self.assertIn("no-store", r["Cache-Control"])

    def test_fichier_absent_ou_inconnu_404_jamais_500(self):
        u = get_user_model().objects.create_superuser("adm", "a@b.c", "x")
        self.client.force_login(u)
        self.assertEqual(self.client.get(reverse("pulaar_proposition_fichier", args=[self.p.pk, "image"])).status_code, 404)
        self.assertEqual(self.client.get(reverse("pulaar_proposition_fichier", args=[self.p.pk, "autre"])).status_code, 404)
        self.p.audio_file.storage.delete(self.p.audio_file.name)
        self.assertEqual(self.client.get(reverse("pulaar_proposition_fichier", args=[self.p.pk, "audio"])).status_code, 404)

    def test_apercu_admin_n_expose_pas_d_adresse_de_fichier(self):
        u = get_user_model().objects.create_superuser("adm", "a@b.c", "x")
        self.client.force_login(u)
        r = self.client.get(reverse("wagtailsnippets_pulaar_pulaarproposal:edit", args=[self.p.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, reverse("pulaar_proposition_fichier", args=[self.p.pk, "audio"]))
        self.assertNotContains(r, "propositions-privees")


class VerifierEtenduTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_pulaar", verbosity=0)
        cls.libre = PulaarSource.objects.create(name="Libre", rights_status="open_license")
        cls.a_verifier = PulaarSource.objects.create(name="À vérifier", rights_status="to_check")
        cls.d, cls.nom = PulaarDialect.objects.get(code="fuf"), PulaarPos.objects.get(code="nom")

    def entree(self, lemma, **kw):
        kw.setdefault("source", self.libre)
        return PulaarEntry.objects.create(lemma=lemma, dialect=self.d, pos=self.nom, **kw)

    def test_renvoi_sans_cible_ou_en_chaine(self):
        a = self.entree("gorko")
        b = self.entree("worɓe", status=PulaarEntry.RENVOI, redirect_to=a)
        PulaarEntry.objects.filter(pk=b.pk).update(redirect_to=None)  # cible perdue
        c = self.entree("x", status=PulaarEntry.RENVOI, redirect_to=a)
        PulaarEntry.objects.filter(pk=c.pk).update(redirect_to=b)  # renvoi → renvoi
        v, _ = verifier()
        self.assertTrue(any("sans cible" in m and str(b.pk) in m for m in v))
        self.assertTrue(any("vers un autre renvoi" in m for m in v))

    def test_renvoi_public_vers_entree_non_publique(self):
        cachee = self.entree("aga", source=self.a_verifier)
        self.entree("agaaji", status=PulaarEntry.RENVOI, redirect_to=cachee)
        v, _ = verifier()
        self.assertTrue(any("non publique" in m for m in v))

    def test_contenu_d_une_source_non_publiable_sur_une_entree_publique(self):
        e = self.entree("nagge")
        PulaarTranslation.objects.create(entry=e, language_code="fra", term="vache", source=self.a_verifier)
        v, _ = verifier()
        self.assertTrue(any("traduction(s) d'une source aux droits non établis" in m for m in v))

    def test_homographe_pluriel_signale_sans_etre_une_violation(self):
        s = self.entree("nagge")
        self.entree("nayi")  # « quatre »
        self.entree("nayi", homonym_index=2, status=PulaarEntry.RENVOI, redirect_to=s)
        v, infos = verifier()
        self.assertEqual(v, [])
        self.assertTrue(any("aussi le pluriel d'un autre mot" in m for m in infos))

    def test_conforme_et_commande_ok(self):
        self.entree("gorko")
        out = StringIO()
        call_command("verifier_dictionnaire", stdout=out)
        self.assertIn("conforme", out.getvalue())
        self.assertIn("proposition(s) en attente", out.getvalue())

    def test_un_controle_casse_ne_plante_pas(self):
        with mock.patch.object(PulaarProposal.objects, "filter", side_effect=RuntimeError("boum")):
            v, infos = verifier()
        self.assertTrue(any("impossible" in m for m in infos))


class FilesDeTriTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_pulaar", verbosity=0)
        src = PulaarSource.objects.create(name="Libre", rights_status="open_license")
        d, nom = PulaarDialect.objects.get(code="fuf"), PulaarPos.objects.get(code="nom")
        cls.nagge = PulaarEntry.objects.create(lemma="nagge", dialect=d, pos=nom, source=src)
        cls.nayi = PulaarEntry.objects.create(lemma="nayi", dialect=d, pos=nom, source=src)
        PulaarSense.objects.create(entry=cls.nayi, text="Limre nayaɓre")
        cls.renvoi = PulaarEntry.objects.create(lemma="nayi", homonym_index=2, dialect=d, pos=nom, source=src,
                                                status=PulaarEntry.RENVOI, redirect_to=cls.nagge)
        PulaarSense.objects.create(entry=cls.renvoi, text="innde keewal nagge")
        cls.u = get_user_model().objects.create_superuser("adm", "a@b.c", "x")

    def setUp(self):
        self.client.force_login(self.u)

    def test_tableau_affiche_le_controle_et_les_nouvelles_files(self):
        r = self.client.get(reverse("pulaar_tableau"))
        self.assertContains(r, "Contrôle des règles")
        self.assertContains(r, "aussi le pluriel d")
        r = self.client.get(reverse("pulaar_tableau"), {"manque": "homographe_pluriel"})
        self.assertContains(r, "nayi")
        self.assertNotContains(r, f"/{self.renvoi.pk}/")  # le renvoi n'est pas dans cette file

    def test_export_csv_avec_colonne_de_decision(self):
        r = self.client.get(reverse("pulaar_tableau_csv"), {"manque": "renvoi"})
        texte = r.content.decode("utf-8-sig")
        self.assertIn("decision_lexicographe", texte.splitlines()[0])
        self.assertIn("nagge (n° %d)" % self.nagge.pk, texte)
        r = self.client.get(reverse("pulaar_tableau_csv"), {"manque": "definition"})
        self.assertIn("nagge", r.content.decode("utf-8-sig"))
