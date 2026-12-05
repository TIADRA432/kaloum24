"""Fiche singulier/pluriel, renvoi des pluriels, formulaire de contribution complet (2026-12-05)."""
import importlib
import shutil
import tempfile

from django.apps import apps as django_apps
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import (PulaarAudio, PulaarDialect, PulaarEntry, PulaarEntryVariant, PulaarExample, PulaarImage,
                     PulaarPos, PulaarProposal, PulaarRelation, PulaarSense, PulaarSource, PulaarTranslation)

MEDIA = tempfile.mkdtemp()


class PlurielTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_pulaar", verbosity=0)
        cls.src = PulaarSource.objects.create(name="Libre", rights_status="open_license")
        d, nom = PulaarDialect.objects.get(code="fuf"), PulaarPos.objects.get(code="nom")
        cls.gorko = PulaarEntry.objects.create(lemma="gorko", dialect=d, pos=nom, source=cls.src)
        PulaarSense.objects.create(entry=cls.gorko, text="Neɗɗo worɗo")
        cls.worbe = PulaarEntry.objects.create(lemma="worɓe", dialect=d, pos=nom, source=cls.src)
        PulaarSense.objects.create(entry=cls.worbe, text="innde keewal gorko")
        PulaarRelation.objects.create(entry=cls.gorko, kind="plural", target=cls.worbe)

    def convertir(self):
        mig = importlib.import_module("kaloum24_v2.pulaar.migrations.0009_pluriels_en_renvoi")
        mig.convertir(django_apps, None)
        self.worbe.refresh_from_db()

    def test_conversion_en_renvoi_sans_suppression(self):
        self.convertir()
        self.assertEqual(self.worbe.status, PulaarEntry.RENVOI)
        self.assertEqual(self.worbe.redirect_to, self.gorko)
        self.assertEqual(self.worbe.senses.count(), 1)  # rien de supprimé
        v = self.gorko.variants.get(form="worɓe")
        self.assertEqual(v.kind, PulaarEntryVariant.PLURIEL)
        self.convertir()  # idempotent
        self.assertEqual(self.gorko.variants.count(), 1)

    def test_annulation(self):
        self.convertir()
        mig = importlib.import_module("kaloum24_v2.pulaar.migrations.0009_pluriels_en_renvoi")
        mig.annuler(django_apps, None)
        self.worbe.refresh_from_db()
        self.assertEqual(self.worbe.status, PulaarEntry.DOCUMENTE)
        self.assertFalse(self.gorko.variants.exists())

    def test_fiche_du_pluriel_redirige_vers_le_singulier(self):
        self.convertir()
        r = self.client.get(reverse("pulaar:terme", args=[self.worbe.slug]))
        self.assertEqual(r.status_code, 301)
        self.assertIn(reverse("pulaar:terme", args=[self.gorko.slug]), r["Location"])
        r = self.client.get(r["Location"])
        self.assertContains(r, "est le pluriel de")

    def test_fiche_du_singulier_montre_le_pluriel_sans_boucle(self):
        self.convertir()
        r = self.client.get(reverse("pulaar:terme", args=[self.gorko.slug]))
        self.assertContains(r, "Pluriel")
        self.assertContains(r, "worɓe")
        self.assertNotContains(r, reverse("pulaar:terme", args=[self.worbe.slug]))
        self.assertNotContains(r, "Autres formes")  # le pluriel n'est pas une « variante »

    def test_chercher_le_pluriel_mene_au_singulier(self):
        self.convertir()
        for saisie in ("worɓe", "worbe"):
            r = self.client.get(reverse("pulaar:accueil"), {"q": saisie})
            self.assertEqual(r.status_code, 302, saisie)
            self.assertIn(self.gorko.slug, r["Location"])

    def test_le_renvoi_n_apparait_pas_dans_les_listes(self):
        self.convertir()
        r = self.client.get(reverse("pulaar:accueil"))
        self.assertNotContains(r, reverse("pulaar:terme", args=[self.worbe.slug]))

    def test_renvoi_sans_cible_refuse(self):
        e = PulaarEntry(lemma="x", dialect=self.gorko.dialect, pos=self.gorko.pos, source=self.src,
                        status=PulaarEntry.RENVOI)
        with self.assertRaises(Exception):
            e.save()


@override_settings(MEDIA_ROOT=MEDIA, STORAGES={
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
class ContributionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_pulaar", verbosity=0)
        cls.fuf, cls.nom = PulaarDialect.objects.get(code="fuf"), PulaarPos.objects.get(code="nom")
        cls.verbe = PulaarPos.objects.get(code="verbe")

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()

    def donnees(self, **extra):
        d = {"term_lemma": "nagge", "dialect": self.fuf.pk, "pos": self.nom.pk, "plural_form": "na'i",
             "sens_definition": ["Kulle ɗe ngalli", "Sens deux"], "sens_exemple": ["Nagge am", ""],
             "sens_exemple_trad": ["Ma vache", ""], "tr_langue": ["fra", "autre"], "tr_code": ["", "wol"],
             "tr_mot": ["vache", "nag"], "forme": ["naggel"], "forme_type": ["variant"],
             "etymologie": "Mot hérité", "synonymes": "", "contributor_name": "Samba"}
        d.update(extra)
        return d

    def envoyer(self, **extra):
        return self.client.post(reverse("pulaar:proposer"), self.donnees(**extra))

    def test_formulaire_propose_tous_les_blocs(self):
        r = self.client.get(reverse("pulaar:proposer"))
        for texte in ("Pluriel", "Traductions", "Autres formes", "Prononciation", "Origine du mot",
                      "Mots liés", "Image", "Ajouter un sens"):
            self.assertContains(r, texte)

    def test_proposition_complete_enregistree(self):
        r = self.envoyer()
        self.assertEqual(r.status_code, 302)
        p = PulaarProposal.objects.get()
        self.assertEqual(p.plural_form, "na'i")
        self.assertEqual(len(p.contenu["sens"]), 2)
        self.assertEqual(p.translation_fr, "vache")
        self.assertEqual(p.contenu["traductions"][1]["langue"], "wol")

    def test_pluriel_obligatoire_pour_un_nom(self):
        r = self.envoyer(plural_form="")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "le pluriel est obligatoire")
        self.assertFalse(PulaarProposal.objects.exists())

    def test_pluriel_facultatif_pour_un_verbe(self):
        self.assertEqual(self.envoyer(pos=self.verbe.pk, plural_form="").status_code, 302)

    def test_definition_obligatoire(self):
        r = self.envoyer(sens_definition=["", ""])
        self.assertContains(r, "au moins une définition")

    def test_audio_exige_contact_et_consentement(self):
        audio = SimpleUploadedFile("nagge.mp3", b"ID3fake", content_type="audio/mpeg")
        r = self.client.post(reverse("pulaar:proposer"), self.donnees(audio_file=audio))
        self.assertContains(r, "contact est obligatoire")
        self.assertContains(r, "accord de la personne")

    def test_format_de_fichier_refuse(self):
        f = SimpleUploadedFile("x.exe", b"MZ", content_type="application/octet-stream")
        r = self.client.post(reverse("pulaar:proposer"), self.donnees(image_file=f, droits_image="on",
                                                                     contributor_contact="620000000"))
        self.assertContains(r, "Format image")

    def test_texte_anonyme_accepte(self):
        self.assertEqual(self.envoyer(contributor_name="", contributor_contact="").status_code, 302)

    def test_validation_publie_toute_la_fiche(self):
        audio = SimpleUploadedFile("nagge.mp3", b"ID3fake", content_type="audio/mpeg")
        self.client.post(reverse("pulaar:proposer"), self.donnees(
            audio_file=audio, consentement_audio="on", contributor_contact="620000000", locuteur="Samba",
            api="[nag.ge]", show_name="on"))
        p = PulaarProposal.objects.get()
        p.status = PulaarProposal.VALIDE
        p.save()
        e = p.published_term
        self.assertEqual(e.status, PulaarEntry.DOCUMENTE)
        self.assertEqual(e.senses.count(), 2)
        self.assertEqual(e.senses.first().source_locator, "Contribution de Samba")
        self.assertTrue(e.variants.filter(form="na'i", kind="plural").exists())
        self.assertTrue(e.variants.filter(form="naggel", kind="variant").exists())
        self.assertEqual(PulaarExample.objects.get(entry=e).sense_number, 1)
        self.assertEqual(set(PulaarTranslation.objects.filter(entry=e).values_list("language_code", flat=True)),
                         {"fra", "wol"})
        self.assertEqual(e.etymology, "Mot hérité")
        self.assertTrue(PulaarAudio.objects.get(entry=e).consent_given)
        self.assertEqual(e.pronunciations.get().ipa, "[nag.ge]")
        # chercher le pluriel mène à la nouvelle fiche
        r = self.client.get(reverse("pulaar:accueil"), {"q": "na'i"})
        self.assertIn(e.slug, r["Location"])

    def test_anonyme_par_defaut(self):
        self.envoyer()  # nom donné mais case non cochée
        p = PulaarProposal.objects.get()
        self.assertEqual(p.credit(), "Contribution anonyme")

    def test_image_jamais_publique_avant_verification(self):
        img = SimpleUploadedFile("v.png", _png(), content_type="image/png")
        self.client.post(reverse("pulaar:proposer"), self.donnees(image_file=img, droits_image="on",
                                                                 contributor_contact="x@y.gn"))
        p = PulaarProposal.objects.get()
        p.status = PulaarProposal.VALIDE
        p.save()
        self.assertFalse(PulaarImage.objects.get(entry=p.published_term).rights_ok)

    def test_doublon_enrichit_l_entree_existante(self):
        src = PulaarSource.objects.create(name="Libre", rights_status="open_license")
        e = PulaarEntry.objects.create(lemma="nagge", dialect=self.fuf, pos=self.nom, source=src)
        self.envoyer()
        p = PulaarProposal.objects.get()
        p.status = PulaarProposal.VALIDE
        p.save()
        self.assertEqual(p.published_term, e)
        self.assertEqual(PulaarEntry.objects.filter(lemma="nagge").count(), 1)


def _png():
    import base64
    return base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


class AdminPropositionTests(TestCase):
    def test_apercu_dans_l_admin(self):
        from django.contrib.auth import get_user_model
        call_command("seed_pulaar", verbosity=0)
        u = get_user_model().objects.create_superuser("adm", "a@b.c", "x")
        self.client.force_login(u)
        p = PulaarProposal.objects.create(term_lemma="nagge", plural_form="na'i", definition_ff="Kulle",
                                          contenu={"sens": [{"definition": "Kulle", "exemple": "Nagge am"}],
                                                   "traductions": [{"langue": "fra", "mot": "vache"}]})
        r = self.client.get(reverse("wagtailsnippets_pulaar_pulaarproposal:edit", args=[p.pk]))
        self.assertContains(r, "Fiche proposée")
        self.assertContains(r, "Nagge am")
        self.assertContains(r, "Contribution anonyme")


class IllustrationModeleTests(TestCase):
    def test_illustration_utilise_la_mediatheque_du_site(self):
        from wagtail.images import get_image_model
        self.assertIs(PulaarImage._meta.get_field("image").related_model, get_image_model())
