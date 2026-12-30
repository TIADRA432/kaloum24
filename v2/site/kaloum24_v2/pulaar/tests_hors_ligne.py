import json

from django.core.cache import cache
from django.test import TestCase

from .models import (PulaarDialect, PulaarEntry, PulaarEntryVariant, PulaarPos, PulaarSense, PulaarSource,
                     PulaarTranslation)


class HorsLigneTests(TestCase):
    def setUp(self):
        cache.clear()
        self.dialecte, _ = PulaarDialect.objects.get_or_create(code="fuf")
        self.pos, _ = PulaarPos.objects.get_or_create(code="nom", defaults={"name_fr": "nom"})
        self.libre = PulaarSource.objects.create(name="Libre", method="x", license="CC BY 4.0",
                                                 rights_status=PulaarSource.LIBRE)
        self.ferme = PulaarSource.objects.create(name="Fermée", method="x", rights_status=PulaarSource.A_VERIFIER)

    def entree(self, lemme, source=None, sens="", **champs):
        e = PulaarEntry.objects.create(lemma=lemme, dialect=self.dialecte, pos=self.pos,
                                       source=source or self.libre, **champs)
        if sens:
            PulaarSense.objects.create(entry=e, text=sens)
        return e

    def donnees(self):
        r = self.client.get("/pulaar/api/hors-ligne/dictionnaire/")
        self.assertEqual(r.status_code, 200)
        return json.loads(r.content)

    def test_seules_les_fiches_publiques_meme_pour_l_equipe(self):
        self.entree("ɗemngal", sens="terɗe nder hunduko")
        self.entree("secret", source=self.ferme, sens="ne doit pas sortir")
        self.entree("brouillon", status=PulaarEntry.BROUILLON)
        from django.contrib.auth import get_user_model
        self.client.force_login(get_user_model().objects.create_superuser("e", "e@x.gn", "x"))
        d = self.donnees()
        self.assertEqual([e[1] for e in d["entrees"]], ["ɗemngal"])
        self.assertNotIn("ne doit pas sortir", json.dumps(d))
        self.assertEqual(d["sources"][str(self.libre.pk)][:2], ["Libre", "CC BY 4.0"])

    def test_formes_renvois_et_droits_des_elements(self):
        gorko = self.entree("gorko", sens="neɗɗo")
        PulaarEntryVariant.objects.create(entry=gorko, form="gorkoo")
        self.entree("worɓe", status=PulaarEntry.RENVOI, redirect_to=gorko)
        PulaarTranslation.objects.create(entry=gorko, language_code="fra", term="homme")
        PulaarTranslation.objects.create(entry=gorko, language_code="eng", term="man", source=self.ferme)
        PulaarSense.objects.create(entry=gorko, text="sens fermé", source=self.ferme)
        d = self.donnees()
        self.assertEqual(len(d["entrees"]), 1)
        e = d["entrees"][0]
        self.assertEqual(e[5], ["neɗɗo"])
        self.assertEqual([f[0] for f in e[6]], ["gorkoo", "worɓe"])
        self.assertEqual(e[7], [["fra", "homme"]])

    def test_version_suit_les_changements(self):
        e = self.entree("a")
        v1 = self.client.get("/pulaar/api/hors-ligne/version/").json()
        self.assertEqual(v1["entrees"], 1)
        PulaarSense.objects.create(entry=e, text="b")
        v2 = self.client.get("/pulaar/api/hors-ligne/version/").json()
        self.assertNotEqual(v1["version"], v2["version"])
        self.assertEqual(self.donnees()["version"], v2["version"])

    def test_page_et_service_worker(self):
        r = self.client.get("/pulaar/hors-ligne/")
        self.assertContains(r, "Télécharger le dictionnaire")
        self.assertContains(r, "dico_hors_ligne")
        sw = self.client.get("/sw.js").content.decode()
        self.assertIn("k24-dico-v1", sw)
