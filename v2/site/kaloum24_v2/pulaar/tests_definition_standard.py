"""Définition standard (pan-dialectale) au-dessus de celle du livre : affichage, rang, droits, contrôle."""
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from wagtail.test.utils.form_data import querydict_from_html

from .models import PulaarDialect, PulaarEntry, PulaarExample, PulaarPos, PulaarSense, PulaarSource


class DefinitionStandardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_pulaar", verbosity=0)
        cls.libre = PulaarSource.objects.create(name="Rédaction libre", rights_status="open_license")
        cls.livre = PulaarSource.objects.create(name="Le livre", rights_status="to_check")
        cls.d, cls.nom = PulaarDialect.objects.get(code="fuf"), PulaarPos.objects.get(code="nom")
        cls.mot = PulaarEntry.objects.create(lemma="Hoddu", dialect=cls.d, pos=cls.nom, source=cls.libre)
        s = lambda n, texte, src, origine=None: PulaarSense.objects.create(
            entry=cls.mot, sort_order=n, text=texte, source=src, origine=origine)
        cls.l1 = s(1, "livre un", cls.livre)
        cls.l2 = s(2, "livre deux", cls.livre)
        cls.std2 = s(3, "standard deux", cls.libre, cls.l2)
        cls.neuf = s(4, "sens neuf", cls.libre)
        PulaarExample.objects.create(entry=cls.mot, sense_number=2, text="exemple du deux")
        PulaarExample.objects.create(entry=cls.mot, sense_number=3, text="exemple du neuf")
        cls.equipe = get_user_model().objects.create_superuser("adm", "a@b.c", "x")

    def fiche(self):
        return self.client.get(reverse("pulaar:terme", args=[self.mot.slug]))

    def test_la_definition_standard_prend_la_place_et_le_numero_du_livre(self):
        r = self.fiche()
        self.assertEqual([(b["sens"].text, [e.text for e in b["exemples"]]) for b in r.context["sens"]],
                         [("livre un", []), ("standard deux", ["exemple du deux"]), ("sens neuf", ["exemple du neuf"])])
        self.assertEqual(r.context["exemples"], [])

    def test_le_texte_du_livre_est_dessous_pour_l_equipe_seulement_si_droits_non_etablis(self):
        self.assertNotContains(self.fiche(), "livre deux")
        self.client.force_login(self.equipe)
        r = self.fiche()
        self.assertContains(r, "livre deux")
        self.assertContains(r, "Dans le livre — Le livre")
        html = r.content.decode()
        self.assertLess(html.index("standard deux"), html.index("livre deux"))

    def test_le_public_voit_le_livre_quand_les_droits_sont_etablis(self):
        PulaarSource.objects.filter(pk=self.livre.pk).update(rights_status="permission_granted")
        self.assertContains(self.fiche(), "livre deux")

    def test_les_listes_montrent_la_definition_standard(self):
        self.assertEqual(self.mot.premier_sens.text, "livre un")
        PulaarSense.objects.create(entry=self.mot, sort_order=5, text="standard un", source=self.libre, origine=self.l1)
        mot = PulaarEntry.objects.get(pk=self.mot.pk)
        self.assertEqual(mot.premier_sens.text, "standard un")
        self.assertContains(self.client.get(reverse("pulaar:accueil"), {"q": "hoddu"}), "standard un")
        self.assertIn("standard un", self.fiche().context["seo"]["description"])

    def test_rien_n_est_cache_en_cas_de_seconde_reprise_ou_de_livre_supprime(self):
        PulaarSense.objects.create(entry=self.mot, sort_order=5, text="autre reprise", source=self.libre, origine=self.l2)
        mot = PulaarEntry.objects.get(pk=self.mot.pk)
        self.assertIn("autre reprise", [s.text for s, _ in mot.sens_de_fiche()])
        self.l2.delete()
        mot = PulaarEntry.objects.get(pk=self.mot.pk)
        self.assertEqual({s.text for s, _ in mot.sens_de_fiche()}, {"livre un", "standard deux", "sens neuf", "autre reprise"})

    def test_un_mot_sans_reprise_s_affiche_comme_avant(self):
        mot = PulaarEntry.objects.create(lemma="Naange", dialect=self.d, pos=self.nom, source=self.libre)
        self.assertIsNone(mot.premier_sens)
        for n in (1, 2):
            PulaarSense.objects.create(entry=mot, sort_order=n, text=f"sens {n}")
        self.assertEqual([(s.text, l) for s, l in PulaarEntry.objects.get(pk=mot.pk).sens_de_fiche()],
                         [("sens 1", None), ("sens 2", None)])

    def test_le_controle_signale_une_reprise_rattachee_a_un_autre_mot(self):
        def sortie():
            s = StringIO()
            try:
                call_command("verifier_dictionnaire", stdout=s, stderr=s)
            except SystemExit:
                pass
            return s.getvalue()
        self.assertNotIn("sens d'un autre mot", sortie())
        autre = PulaarEntry.objects.create(lemma="Naange", dialect=self.d, pos=self.nom, source=self.libre)
        PulaarSense.objects.create(entry=autre, text="def", source=self.libre, origine=self.l1)
        self.assertIn("sens d'un autre mot", sortie())

    def test_enregistrer_la_fiche_dans_l_admin_garde_le_lien_avec_le_livre(self):
        """Le champ n'est pas dans le formulaire : corriger une définition dans l'admin ne l'efface pas."""
        self.client.force_login(self.equipe)
        url = reverse("wagtailsnippets_pulaar_pulaarentry:edit", args=[self.mot.pk])
        donnees = querydict_from_html(self.client.get(url).content.decode(), form_index=self._formulaire(url))
        champ = next(k for k, v in donnees.items() if v.strip() == "standard deux")
        donnees[champ] = "standard deux corrigé"
        r = self.client.post(url, donnees)
        self.assertEqual(r.status_code, 302)
        self.std2.refresh_from_db()
        self.assertEqual((self.std2.text, self.std2.origine_id), ("standard deux corrigé", self.l2.pk))

    def _formulaire(self, url):
        html = self.client.get(url).content.decode()
        return next(i for i in range(10) if "senses-TOTAL_FORMS" in querydict_from_html(html, form_index=i))
