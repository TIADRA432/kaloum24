"""Recherche classée, tolérante au clavier, index alphabétique. Données factices."""
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import (PulaarConjugation, PulaarDialect, PulaarEntry, PulaarEntryVariant, PulaarExample, PulaarPos,
                     PulaarSense, PulaarSource, PulaarTranslation, PulaarVerbalExtension, PulaarVoice)
from .recherche import chercher
from .slug import cle_recherche


class CleTests(TestCase):
    def test_cle_recherche(self):
        self.assertEqual(cle_recherche("Ɗemngal"), "demngal")
        self.assertEqual(cle_recherche("ƴiiƴam"), "yiiyam")
        self.assertEqual(cle_recherche("  Ɓe-ɓe  "), "be be")
        self.assertEqual(cle_recherche("Ŋ"), "ng")
        self.assertEqual(cle_recherche("???"), "")


class RechercheTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_pulaar", verbosity=0)
        cls.src = PulaarSource.objects.create(name="Libre", rights_status="open_license")
        cls.d = PulaarDialect.objects.get(code="fuf")
        cls.nom = PulaarPos.objects.get(code="nom")
        cls.verbe = PulaarPos.objects.get(code="verbe")

        def e(lemma, sens="", pos=None, **kw):
            x = PulaarEntry.objects.create(lemma=lemma, dialect=cls.d, pos=pos or cls.nom, source=cls.src, **kw)
            if sens:
                PulaarSense.objects.create(entry=x, text=sens)
            return x

        cls.exact = e("Ɗemngal", "ɗemngal makko")
        cls.debut = e("Ɗemngalaaji")
        cls.dedans = e("Pulaar-ɗemngal")
        cls.variante_cible = e("Lawol")
        PulaarEntryVariant.objects.create(entry=cls.variante_cible, form="Ɗemɗal")
        cls.def_cible = e("Haala", "ko ɗemngal wiyetee noon")
        cls.trad = e("Koyɗol")
        PulaarTranslation.objects.create(entry=cls.trad, language_code="fra", term="langue parlée")
        cls.trad_exact = e("Haalde")
        PulaarTranslation.objects.create(entry=cls.trad_exact, language_code="fra", term="langue")
        cls.def_langue = e("Konngol", "ko langue woni e ɗemngal")
        cls.ex_langue = e("Winndude")
        PulaarExample.objects.create(entry=cls.ex_langue, text="Mi janngi", translation="J'ai appris la langue")
        cls.verbal = e("Ɓaylo", pos=cls.verbe)

    def rangs(self, q, portee="tout"):
        return {PulaarEntry.objects.get(pk=i).lemma: r for i, r in chercher(PulaarEntry.objects.all(), q, portee=portee)}

    def test_classement(self):
        r = self.rangs("demngal")  # tapé sans ɗ
        self.assertEqual(r["Ɗemngal"], 1)
        self.assertEqual(r["Ɗemngalaaji"], 4)
        self.assertEqual(r["Pulaar-ɗemngal"], 5)
        self.assertEqual(r["Haala"], 8)
        ordre = [PulaarEntry.objects.get(pk=i).lemma for i, _ in chercher(PulaarEntry.objects.all(), "demngal")]
        self.assertEqual(ordre[0], "Ɗemngal")  # le mot exact vient avant tout le reste

    def test_variante_traduction_sans_doublon(self):
        self.assertEqual(self.rangs("demdal")["Lawol"], 2)
        self.assertEqual(self.rangs("demda")["Lawol"], 6)
        self.assertEqual(self.rangs("langue")["Koyɗol"], 7)
        ids = [i for i, _ in chercher(PulaarEntry.objects.all(), "demngal")]
        self.assertEqual(len(ids), len(set(ids)))

    def test_traduction_sans_accents(self):
        for mot, terme in (("Hoore", "tête"), ("Yitere", "œil"), ("Ndiyam", "l’eau")):
            x = PulaarEntry.objects.create(lemma=mot, dialect=self.d, pos=self.nom, source=self.src)
            PulaarTranslation.objects.create(entry=x, language_code="fra", term=terme)
        self.assertEqual(self.rangs("tete")["Hoore"], 3)
        self.assertEqual(self.rangs("TÊTE")["Hoore"], 3)
        self.assertEqual(self.rangs("oeil")["Yitere"], 3)
        self.assertEqual(self.rangs("œil")["Yitere"], 3)
        self.assertEqual(self.rangs("l'eau")["Ndiyam"], 3)
        self.assertEqual(self.rangs("tet")["Hoore"], 7)

    def test_variante_exacte_avant_contient(self):
        e_contient = PulaarEntry.objects.create(lemma="jaayndiyanke", dialect=self.d, pos=self.nom, source=self.src)
        e_cible = PulaarEntry.objects.create(lemma="Ndiyam", dialect=self.d, pos=self.nom, source=self.src)
        PulaarEntryVariant.objects.create(entry=e_cible, form="ndiyan")
        res = [PulaarEntry.objects.get(pk=i).lemma for i, _ in chercher(PulaarEntry.objects.all(), "ndiyan")]
        self.assertLess(res.index("Ndiyam"), res.index(e_contient.lemma))
        data = self.client.get(reverse("pulaar:suggest"), {"q": "ndiyan"}).json()
        self.assertEqual(data["results"][0]["lemma"], "Ndiyam")

    def test_traduction_exacte_avant_definition_et_exemple(self):
        res = [PulaarEntry.objects.get(pk=i).lemma for i, _ in chercher(PulaarEntry.objects.all(), "langue")]
        self.assertEqual(res[0], "Haalde")  # traduction exacte
        self.assertLess(res.index("Haalde"), res.index("Koyɗol"))  # exacte avant partielle
        self.assertLess(res.index("Koyɗol"), res.index("Konngol"))  # traduction avant définition
        self.assertLess(res.index("Konngol"), res.index("Winndude"))  # définition avant exemple

    def test_portee_lemme_exclut_contenu(self):
        r_lemme = self.rangs("langue", portee="lemme")
        self.assertEqual(r_lemme, {})
        r_dem = self.rangs("demngal", portee="lemme")
        self.assertIn("Ɗemngal", r_dem)
        self.assertIn("Ɗemngalaaji", r_dem)
        self.assertNotIn("Haala", r_dem)  # présent seulement dans la définition

    def test_saisie_courte_ne_ramene_pas_les_textes(self):
        r = self.rangs("b")
        self.assertIn("Ɓaylo", r)  # tapé b : trouve Ɓ
        self.assertNotIn("Haala", r)
        self.assertEqual(chercher(PulaarEntry.objects.all(), "!!"), [])

    def test_cle_mise_a_jour_a_la_modification(self):
        self.exact.lemma = "Ɗemngal nguuruɗe"
        self.exact.save()
        self.exact.refresh_from_db()
        self.assertEqual(self.exact.search_key, "demngal nguurude")


class PageRechercheTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_pulaar", verbosity=0)
        src = PulaarSource.objects.create(name="Libre", rights_status="open_license")
        d = PulaarDialect.objects.get(code="fuf")
        nom = PulaarPos.objects.get(code="nom")
        for i in range(40):
            PulaarEntry.objects.create(lemma=f"Baaba{i:02d}", dialect=d, pos=nom, source=src)
        PulaarEntry.objects.create(lemma="Ɓaawo", dialect=d, pos=nom, source=src)
        PulaarEntry.objects.create(lemma="Ceede", dialect=d, pos=nom, source=src)

    def test_resultats_pagines_avec_compteur(self):
        r = self.client.get(reverse("pulaar:accueil"), {"q": "baaba"})
        self.assertContains(r, "(40)")
        self.assertContains(r, "Page 1 sur 2")
        self.assertContains(r, 'rel="next"')
        r2 = self.client.get(reverse("pulaar:accueil"), {"q": "baaba", "page": 2})
        self.assertContains(r2, "Baaba39")

    def test_tolerance_clavier_dans_la_page(self):
        self.assertContains(self.client.get(reverse("pulaar:accueil"), {"q": "baawo"}), "Ɓaawo")

    def test_alphabet_et_filtre_lettre(self):
        r = self.client.get(reverse("pulaar:accueil"))
        self.assertContains(r, "Index alphabétique")
        for lettre in ("B", "Ɓ", "C"):
            self.assertContains(r, f">{lettre}</a>")
        r = self.client.get(reverse("pulaar:accueil"), {"lettre": "C"})
        self.assertContains(r, "Ceede")
        self.assertNotContains(r, "Baaba00")
        self.assertContains(r, "Mots en « C »")

    def test_filtre_classe_et_aucun_resultat(self):
        r = self.client.get(reverse("pulaar:accueil"), {"q": "baaba", "classe": "verbe"})
        self.assertContains(r, "Aucun résultat")

    def test_la_pagination_conserve_les_filtres(self):
        r = self.client.get(reverse("pulaar:accueil"), {"q": "baaba", "dialecte": "fuf"})
        self.assertContains(r, "q=baaba")
        self.assertContains(r, "dialecte=fuf")

    def test_filtres_morphologiques_et_conjugaison(self):
        src = PulaarSource.objects.first()
        d = PulaarDialect.objects.get(code="fuf")
        verbe = PulaarPos.objects.get(code="verbe")
        v_act = PulaarVoice.objects.create(code="active", name_fr="Voix active")
        v_mid = PulaarVoice.objects.create(code="middle", name_fr="Voix moyenne")
        ext_in = PulaarVerbalExtension.objects.create(marker="-in-", name_fr="Causatif")
        e_act = PulaarEntry.objects.create(lemma="jannginde", dialect=d, pos=verbe, source=src, voice=v_act)
        e_act.extensions.add(ext_in)
        e_act.save()
        PulaarConjugation.objects.create(entry=e_act, tense="accompli_general", form="mi jannginii", source=src)
        PulaarEntry.objects.create(lemma="jooɗaade", dialect=d, pos=verbe, source=src, voice=v_mid)

        r_voix = self.client.get(reverse("pulaar:accueil"), {"voix": "active"})
        self.assertContains(r_voix, "jannginde")
        self.assertNotContains(r_voix, "jooɗaade")

        r_ext = self.client.get(reverse("pulaar:accueil"), {"ext": "in"})
        self.assertContains(r_ext, "jannginde")
        self.assertNotContains(r_ext, "jooɗaade")

        r_conj = self.client.get(reverse("pulaar:accueil"), {"conj": "1"})
        self.assertContains(r_conj, "jannginde")
        self.assertNotContains(r_conj, "jooɗaade")

        # Liens cliquables sur la fiche terme
        html_terme = self.client.get(reverse("pulaar:terme", args=[e_act.slug])).content.decode()
        self.assertIn("?voix=active", html_terme)
        self.assertIn("?ext=in", html_terme)

    def test_portee_lemme_dans_la_page(self):
        src = PulaarSource.objects.first()
        d = PulaarDialect.objects.get(code="fuf")
        nom = PulaarPos.objects.get(code="nom")
        e = PulaarEntry.objects.create(lemma="ndiyam", dialect=d, pos=nom, source=src)
        PulaarTranslation.objects.create(entry=e, language_code="fra", term="eau")

        r_tout = self.client.get(reverse("pulaar:accueil"), {"q": "eau", "portee": "tout"})
        self.assertContains(r_tout, "ndiyam")
        self.assertContains(r_tout, "traduction exacte")

        r_lemme = self.client.get(reverse("pulaar:accueil"), {"q": "eau", "portee": "lemme"})
        self.assertNotContains(r_lemme, "ndiyam")
        self.assertContains(r_lemme, "Aucun résultat")


class SuggestApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_pulaar", verbosity=0)
        src_pub = PulaarSource.objects.create(name="Libre", rights_status="open_license")
        src_priv = PulaarSource.objects.create(name="Privée", rights_status="restricted")
        d = PulaarDialect.objects.get(code="fuf")
        verbe = PulaarPos.objects.get(code="verbe")
        v_act = PulaarVoice.objects.create(code="active", name_fr="Voix active")
        cls.e = PulaarEntry.objects.create(lemma="anndude", dialect=d, pos=verbe, source=src_pub, voice=v_act)
        PulaarTranslation.objects.create(entry=cls.e, language_code="fra", term="savoir")
        cls.e_priv = PulaarEntry.objects.create(lemma="anndinde", dialect=d, pos=verbe, source=src_priv)
        cls.e_draft = PulaarEntry.objects.create(
            lemma="annditde", dialect=d, pos=verbe, source=src_pub, status=PulaarEntry.BROUILLON
        )

    def test_suggest_court_et_visibilite(self):
        url = reverse("pulaar:suggest")
        self.assertEqual(self.client.get(url, {"q": "a"}).json(), {"results": []})
        data = self.client.get(url, {"q": "annd"}).json()
        lemmas = [r["lemma"] for r in data["results"]]
        self.assertEqual(lemmas, ["anndude"])
        self.assertNotIn("anndinde", lemmas)
        self.assertNotIn("annditde", lemmas)

    def test_suggest_traduction_et_portee(self):
        url = reverse("pulaar:suggest")
        data = self.client.get(url, {"q": "savoir", "portee": "tout"}).json()
        self.assertEqual(data["results"][0]["lemma"], "anndude")
        self.assertEqual(data["results"][0]["raison"], "traduction exacte")
        self.assertEqual(data["results"][0]["translation"], "savoir")
        data_lemme = self.client.get(url, {"q": "savoir", "portee": "lemme"}).json()
        self.assertEqual(data_lemme["results"], [])
