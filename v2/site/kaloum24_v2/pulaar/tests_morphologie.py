"""Parité Livio : exemples et traductions sous leur sens, conjugaison et morphologie (structure seule)."""
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import (PulaarConjugation, PulaarDialect, PulaarEntry, PulaarExample, PulaarPos, PulaarRoot,
                     PulaarSense, PulaarSource, PulaarTranslation, PulaarVerbalExtension, PulaarVoice)


class FicheParSensTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_pulaar", verbosity=0)
        src = PulaarSource.objects.create(name="Libre", rights_status="open_license")
        d = PulaarDialect.objects.get(code="fuf")
        cls.verbe = PulaarPos.objects.get(code="verbe")
        cls.e = PulaarEntry.objects.create(lemma="yahde", dialect=d, pos=cls.verbe, source=src)
        PulaarSense.objects.create(entry=cls.e, text="Sens premier yahde", sort_order=0)
        PulaarSense.objects.create(entry=cls.e, text="Sens deuxième yahde", sort_order=1)
        PulaarExample.objects.create(entry=cls.e, sense_number=2, text="Exemple du deux")
        PulaarExample.objects.create(entry=cls.e, text="Exemple sans numéro")
        PulaarTranslation.objects.create(entry=cls.e, sense_number=1, language_code="fra", term="aller")
        PulaarTranslation.objects.create(entry=cls.e, language_code="eng", term="go")

    def page(self):
        return self.client.get(reverse("pulaar:terme", args=[self.e.slug])).content.decode()

    def test_exemple_et_traduction_sous_leur_sens(self):
        html = self.page()
        self.assertLess(html.index("Sens deuxième yahde"), html.index("Exemple du deux"))
        self.assertLess(html.index("aller"), html.index("Sens deuxième yahde"))  # traduction du sens 1
        self.assertLess(html.index("Sens deuxième yahde"), html.index("Exemple sans numéro"))  # bloc général
        self.assertIn("<h2>Traductions</h2>", html)  # « go » sans numéro de sens

    def test_blocs_vides_masques(self):
        html = self.page()
        self.assertNotIn("Conjugaison", html)
        self.assertNotIn("Racine :", html)
        self.assertNotIn("Extensions :", html)

    def test_conjugaison_et_morphologie_affichees_si_remplies(self):
        voix = PulaarVoice.objects.create(code="v1", name_fr="Voix test")
        src = PulaarSource.objects.create(name="Grammaire citée", rights_status="open_license")
        PulaarConjugation.objects.create(entry=self.e, tense="Temps A", voice=voix, person="1sg", form="mi yahii",
                                         source=src, source_locator="p. 12")
        r = PulaarRoot.objects.create(form="yah", source=src)
        x = PulaarVerbalExtension.objects.create(marker="ir", name_fr="valeur test")
        self.e.root = r
        self.e.extensions.add(x)  # ParentalManyToManyField : écrit en base au save()
        self.e.save()
        html = self.page()
        self.assertIn("Conjugaison", html)
        self.assertIn("mi yahii", html)
        self.assertIn("Temps A", html)
        self.assertIn("Grammaire citée", html)
        self.assertIn("p. 12", html)
        self.assertIn("Racine :", html)
        self.assertIn("-ir-", html)
        self.assertNotIn("data-conj-tabs", html)

    def test_extension_avec_tirets_sans_double_tiret(self):
        src = PulaarSource.objects.create(name="Grammaire", rights_status="open_license")
        x = PulaarVerbalExtension.objects.create(marker="-in-", name_fr="Causatif")
        self.e.extensions.add(x)
        self.e.root = PulaarRoot.objects.create(form="yah", source=src)
        self.e.save()
        html = self.page()
        self.assertIn("-in-", html)
        self.assertNotIn("--in--", html)

    def test_conjugaison_regroupee_par_parler_et_libelles_temps(self):
        voix = PulaarVoice.objects.create(code="active", name_fr="Voix active", name_ff="Baɗoowal")
        fuf = PulaarDialect.objects.get(code="fuf")
        fuc = PulaarDialect.objects.get(code="fuc")
        fuh = PulaarDialect.objects.get(code="fuh")
        s_fuf = PulaarSource.objects.create(name="Source Fuuta Jaloo", rights_status="open_license")
        s_fuc = PulaarSource.objects.create(name="Source Fuuta Tooro", rights_status="open_license")
        s_fuh = PulaarSource.objects.create(name="Source Niger", rights_status="open_license")
        # L'entrée est en fuf : l'onglet fuf doit être actif par défaut même si créé après.
        PulaarConjugation.objects.create(
            entry=self.e, dialect=fuc, voice=voix, tense="preterit_accompli",
            person="3sg / 3pl", form="o yahiino / ɓe njahiino", source=s_fuc,
        )
        PulaarConjugation.objects.create(
            entry=self.e, dialect=fuh, voice=voix, tense="inaccompli_progressif",
            person="3sg / 3pl", form="o na yaha", source=s_fuh,
        )
        PulaarConjugation.objects.create(
            entry=self.e, dialect=fuf, voice=voix, tense="accompli_general",
            person="3sg / 3pl", form="o yahii / ɓe yahii", source=s_fuf,
        )
        PulaarConjugation.objects.create(
            entry=self.e, dialect=fuf, voice=voix, tense="accompli_negatif",
            person="3sg / 3pl", form="o yahaali / ɓe yahaali", note="Négation -aali", source=s_fuf,
        )
        html = self.page()
        self.assertIn("data-conj-tabs", html)
        self.assertIn('data-conj-tab="fuf"', html)
        self.assertIn('class="tc-conj-onglet is-active" data-conj-tab="fuf"', html)
        self.assertIn("Accompli général", html)
        self.assertIn("Accompli négatif", html)
        self.assertIn("Prétérit accompli", html)
        self.assertIn("Inaccompli progressif", html)
        self.assertNotIn("accompli_general", html)
        self.assertIn("Baɗoowal", html)
        self.assertIn("Source Fuuta Jaloo", html)
        self.assertIn("Source Fuuta Tooro", html)
        self.assertIn("Source Niger", html)
        self.assertLess(html.index('id="conj-fuf"'), html.index('id="conj-fuc"'))
        self.assertLess(html.index('id="conj-fuc"'), html.index('id="conj-fuh"'))
        self.assertLess(html.index("Accompli général"), html.index("Accompli négatif"))

    def test_aucune_donnee_inventee_au_semis(self):
        for m in (PulaarVoice, PulaarVerbalExtension, PulaarRoot, PulaarConjugation):
            self.assertEqual(m.objects.count(), 0, m.__name__)

    def test_edition_admin_avec_les_nouveaux_blocs(self):
        u = get_user_model().objects.create_superuser("adm", "a@b.c", "x")
        self.client.force_login(u)
        r = self.client.get(reverse("wagtailsnippets_pulaar_pulaarentry:edit", args=[self.e.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Forme conjuguée")
        self.assertContains(r, "Morphologie")
        for nom in ("pulaarvoice", "pulaarverbalextension", "pulaarroot"):
            self.assertEqual(self.client.get(reverse(f"wagtailsnippets_pulaar_{nom}:list")).status_code, 200)


class MorphologieVerbesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_pulaar", verbosity=0)
        cls.src = PulaarSource.objects.create(name="Corpus test", rights_status="open_license")
        cls.fuc = PulaarDialect.objects.get(code="fuc")
        cls.fuf = PulaarDialect.objects.get(code="fuf")
        cls.verbe = PulaarPos.objects.get(code="verbe")
        cls.v_act = PulaarVoice.objects.create(code="active", name_fr="Voix active", name_ff="Baɗoowal")
        cls.v_mid = PulaarVoice.objects.create(code="middle", name_fr="Voix moyenne", name_ff="Baɗotoowal")
        cls.v_pas = PulaarVoice.objects.create(code="passive", name_fr="Voix passive", name_ff="Baɗeteewal")
        for m in ("-in-", "-t-", "-an-", "-ir-", "-id-", "-ondir-", "-oy-"):
            PulaarVerbalExtension.objects.create(marker=m, name_fr=m.strip("-"))

    def _cree(self, lemma, dialect=None, **kw):
        return PulaarEntry.objects.create(
            lemma=lemma, dialect=dialect or self.fuc, pos=self.verbe, source=self.src, **kw
        )

    def test_rattachement_famille_et_citations(self):
        aafde = self._cree("Aafde")
        aaftoyaade = self._cree("Aaftoyaade")
        aafeede = self._cree("Aafeede")
        barkinorgol = self._cree(
            "barkinorgol", dialect=self.fuf,
            etymology="Ko baɗal mahiraangal e ɗaɗol bark- e ɓeyditte sabaabinoowal -in- e kuutorowal -or- (-ir-).",
        )
        dogde = self._cree("Dogde")  # verbe isolé : ne doit pas créer de racine orpheline
        adde = self._cree("Adde")
        addude = self._cree("Addude")  # géminée dd : ne doit pas être décomposée en ad + -d-
        boygugol = self._cree(
            "boygugol", dialect=self.fuf,
            usage_note="Kuutorteengal e ɓeyditte kuutorowal -ir- so ina haalee koyngal (boygira).",
        )
        faux_nom = self._cree("Ruuftannde")
        PulaarSense.objects.create(entry=faux_nom, text="innde ngonka iwnde he gollal ruuftude.", sort_order=0)
        manuelle = self._cree("Suuɗde", voice=self.v_mid)  # choix manuel conservé

        # Dry-run : aucune écriture en base
        from io import StringIO
        out_sim = StringIO()
        call_command("rattacher_morphologie_verbes", stdout=out_sim)
        self.assertIn("SIMULATION", out_sim.getvalue())
        self.assertEqual(PulaarRoot.objects.count(), 0)
        aafde.refresh_from_db()
        self.assertIsNone(aafde.voice)

        # Application réelle
        out_app = StringIO()
        call_command("rattacher_morphologie_verbes", "--appliquer", stdout=out_app)
        self.assertIn("APPLIQUÉ", out_app.getvalue())

        for e in (aafde, aaftoyaade, aafeede, barkinorgol, dogde, adde, addude, boygugol, faux_nom, manuelle):
            e.refresh_from_db()

        self.assertEqual(aafde.voice_id, self.v_act.pk)
        self.assertEqual(aaftoyaade.voice_id, self.v_mid.pk)
        self.assertEqual(aafeede.voice_id, self.v_pas.pk)
        self.assertEqual(barkinorgol.voice_id, self.v_act.pk)
        self.assertIsNone(faux_nom.voice_id)
        self.assertEqual(manuelle.voice_id, self.v_mid.pk)  # jamais écrasé

        self.assertEqual(aafde.root.form, "aaf")
        self.assertEqual(aaftoyaade.root_id, aafde.root_id)
        self.assertEqual(aafeede.root_id, aafde.root_id)
        self.assertEqual(aafde.root.source_id, self.src.pk)
        self.assertEqual(barkinorgol.root.form, "bark")
        self.assertIsNone(dogde.root_id)

        self.assertEqual(sorted(x.marqueur_propre for x in aaftoyaade.extensions.all()), ["oy", "t"])
        self.assertEqual(sorted(x.marqueur_propre for x in barkinorgol.extensions.all()), ["in", "ir"])
        self.assertEqual(list(addude.extensions.all()), [])
        self.assertEqual(list(boygugol.extensions.all()), [])

        # Idempotence au second passage
        out_re = StringIO()
        call_command("rattacher_morphologie_verbes", "--appliquer", stdout=out_re)
        self.assertIn("voix liées : 0, extensions : 0 sur 0 verbe(s), racines : 0", out_re.getvalue())


class PageRacineTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_pulaar", verbosity=0)
        cls.src_pub = PulaarSource.objects.create(name="ARPRIM", rights_status="open_license")
        cls.src_priv = PulaarSource.objects.create(name="Privée", rights_status="restricted")
        cls.fuc = PulaarDialect.objects.get(code="fuc")
        cls.verbe = PulaarPos.objects.get(code="verbe")
        cls.v_act = PulaarVoice.objects.create(code="active", name_fr="Voix active", name_ff="Baɗoowal")
        cls.v_mid = PulaarVoice.objects.create(code="middle", name_fr="Voix moyenne")
        cls.v_pas = PulaarVoice.objects.create(code="passive", name_fr="Voix passive")
        cls.ext_t = PulaarVerbalExtension.objects.create(marker="-t-", name_fr="Réversif")
        cls.racine = PulaarRoot.objects.create(form="aaɓ", dialect=cls.fuc, source=cls.src_pub, note="Sens racine")

        cls.e1 = PulaarEntry.objects.create(
            lemma="aaɓde", dialect=cls.fuc, pos=cls.verbe, source=cls.src_pub,
            root=cls.racine, voice=cls.v_act,
        )
        cls.e2 = PulaarEntry.objects.create(
            lemma="aaɓtaade", dialect=cls.fuc, pos=cls.verbe, source=cls.src_pub,
            root=cls.racine, voice=cls.v_mid,
        )
        cls.e2.extensions.add(cls.ext_t)
        cls.e2.save()
        cls.e3 = PulaarEntry.objects.create(
            lemma="aaɓeede", dialect=cls.fuc, pos=cls.verbe, source=cls.src_pub,
            root=cls.racine, voice=cls.v_pas,
        )
        cls.e_brouillon = PulaarEntry.objects.create(
            lemma="aaɓnude", dialect=cls.fuc, pos=cls.verbe, source=cls.src_pub,
            root=cls.racine, voice=cls.v_act, status=PulaarEntry.BROUILLON,
        )
        cls.e_prive = PulaarEntry.objects.create(
            lemma="aaɓirde", dialect=cls.fuc, pos=cls.verbe, source=cls.src_priv,
            root=cls.racine, voice=cls.v_act,
        )

    def test_slug_translitere_lettres_africaines(self):
        self.assertEqual(self.racine.slug, "aab")

    def test_lien_racine_et_famille_sur_fiche_terme(self):
        html = self.client.get(reverse("pulaar:terme", args=[self.e1.slug])).content.decode()
        url_racine = reverse("pulaar:racine", args=[self.racine.pk, self.racine.slug])
        self.assertIn(f'href="{url_racine}"', html)
        self.assertIn("De la même racine", html)
        self.assertIn("aaɓtaade", html)
        self.assertIn("aaɓeede", html)
        self.assertIn("-t-", html)
        self.assertNotIn("aaɓnude", html)
        self.assertNotIn("aaɓirde", html)

    def test_page_racine_groupement_et_visibilite(self):
        url = reverse("pulaar:racine", args=[self.racine.pk, self.racine.slug])
        rep = self.client.get(url)
        self.assertEqual(rep.status_code, 200)
        html = rep.content.decode()
        self.assertIn("√aaɓ", html)
        self.assertIn("ARPRIM", html)
        self.assertIn("Sens racine", html)
        self.assertIn("aaɓde", html)
        self.assertIn("aaɓtaade", html)
        self.assertIn("aaɓeede", html)
        self.assertNotIn("aaɓnude", html)
        self.assertNotIn("aaɓirde", html)
        self.assertLess(html.index('id="voix-active"'), html.index('id="voix-middle"'))
        self.assertLess(html.index('id="voix-middle"'), html.index('id="voix-passive"'))

        # L'équipe voit aussi le brouillon et l'entrée privée
        admin = get_user_model().objects.create_superuser("adm_racine", "r@b.c", "x")
        self.client.force_login(admin)
        html_staff = self.client.get(url).content.decode()
        self.assertIn("aaɓnude", html_staff)
        self.assertIn("aaɓirde", html_staff)

    def test_redirection_slug_canonique(self):
        rep = self.client.get(reverse("pulaar:racine", args=[self.racine.pk, "mauvais-slug"]))
        self.assertRedirects(
            rep,
            reverse("pulaar:racine", args=[self.racine.pk, self.racine.slug]),
            status_code=301,
        )

    def test_index_racines_filtre_et_liens(self):
        url_idx = reverse("pulaar:racines")
        html = self.client.get(url_idx).content.decode()
        self.assertIn("√aaɓ", html)
        self.assertIn("3 termes", html)  # e1, e2, e3 visibles (pas brouillon ni privé)

        # Recherche tolérante aux lettres africaines (aab -> aaɓ)
        html_q = self.client.get(url_idx, {"q": "aab"}).content.decode()
        self.assertIn("√aaɓ", html_q)
        html_vide = self.client.get(url_idx, {"q": "zzzz"}).content.decode()
        self.assertIn("Aucune racine trouvée", html_vide)

        # Lien présent depuis l'accueil (compteur en cache) et depuis la fiche racine
        accueil = self.client.get(reverse("pulaar:accueil")).content.decode()
        self.assertIn(url_idx, accueil)
        page_r = self.client.get(reverse("pulaar:racine", args=[self.racine.pk, self.racine.slug])).content.decode()
        self.assertIn("Toutes les racines", page_r)
