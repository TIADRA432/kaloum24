"""Cours de pulaar : rien de public sans validation humaine, rien d'écrasé, sons contrôlés."""
import io
import json
import math
import struct
import tempfile
import wave
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from kaloum24_v2.pulaar.models import PulaarSource

from .audio import AudioRefuse, verifier_wav
from .management.commands import init_cours
from .management.commands.init_cours import DONNEES
from .models import Enregistrement, Exercice, Lecon, Mot, mots_par_lecon

MEDIA = tempfile.mkdtemp(prefix="k24-cours-")
LOTS = {nom: json.loads((DONNEES / nom).read_text(encoding="utf-8")) for nom in init_cours.LOTS}
LECONS = [x for d in LOTS.values() for x in d["lecons"]]
FORMES = {m["forme"] for d in LOTS.values() for m in d["mots"]}


def wav(secondes=0.8, cadence=22050, canaux=1):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(canaux)
        w.setsampwidth(2)
        w.setframerate(cadence)
        n = int(secondes * cadence)
        w.writeframes(b"".join(struct.pack("<h", int(9000 * math.sin(i / 9))) * canaux for i in range(n)))
    return b.getvalue()


def fichier(octets):
    return SimpleUploadedFile("son.wav", octets, content_type="audio/wav")


@override_settings(MEDIA_ROOT=MEDIA)
class CoursBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        Group.objects.get_or_create(name="Lexicographes Pulaar")
        call_command("init_cours", verbosity=0, stdout=io.StringIO())
        U = get_user_model()
        cls.samba = U.objects.create_superuser("samba", "s@example.com", "x")
        cls.lecteur = U.objects.create_user("lecteur", "l@example.com", "x")
        cls.lecon = Lecon.objects.get(slug="voyelles-breves-et-longues")

    def publier(self, lecon=None):
        lecon = lecon or self.lecon
        for m in lecon.mots():
            m.valider(self.samba)
        lecon = Lecon.objects.get(pk=lecon.pk)
        lecon.statut = Lecon.PUBLIEE
        lecon.full_clean()
        lecon.save()
        return lecon


class ContenuTests(CoursBase):
    def test_lecons_en_brouillon_tous_les_mots_sources(self):
        self.assertEqual(Lecon.objects.count(), len(LECONS))
        self.assertFalse(Lecon.objects.publiees().exists())
        self.assertEqual(Mot.objects.count(), len(FORMES))
        self.assertFalse(Mot.objects.filter(page="").exists())
        self.assertFalse(Mot.objects.exclude(statut=Mot.A_VALIDER).exists())

    def test_contenu_coherent(self):
        for m in Mot.objects.all():
            m.full_clean()
        for lecon in Lecon.objects.all():
            lecon.full_clean()
            for ex in lecon.exercices.all():
                ex.full_clean()

    def test_source_existante_reutilisee(self):
        self.assertEqual(PulaarSource.objects.filter(name__icontains="Oumar Bah").count(), 1)
        self.assertEqual(PulaarSource.objects.get(name__icontains="Oumar Bah").rights_status, "to_check")

    def test_relance_sans_ecraser_les_corrections(self):
        Lecon.objects.filter(pk=self.lecon.pk).update(titre_fr="Titre de Samba")
        Mot.objects.filter(forme="amugol").update(sens_fr="danser, faire la fête")
        call_command("init_cours", verbosity=0, stdout=io.StringIO())
        self.assertEqual(Lecon.objects.get(pk=self.lecon.pk).titre_fr, "Titre de Samba")
        self.assertEqual(Mot.objects.filter(forme="amugol").count(), 1)
        self.assertEqual(Lecon.objects.count(), len(LECONS))

    def test_phrases_signalees_comme_ecrites_pour_le_cours(self):
        """Une phrase n'est jamais attribuée à un livre : elle cite la tournure qui lui sert de modèle."""
        phrases = Mot.objects.filter(nature=Mot.PHRASE).select_related("source")
        self.assertTrue(phrases)
        for p in phrases:
            self.assertIn("Kaloum24", p.source.name, p.forme)
            self.assertTrue(p.page.startswith("modèle"), p.forme)
        for m in Mot.objects.filter(nature=Mot.MOT).select_related("source"):
            self.assertNotIn("Phrases du cours", m.source.name, m.forme)

    def test_pas_deux_mots_du_meme_sens_dans_une_lecon(self):
        """Sinon deux réponses justes peuvent s'afficher côte à côte."""
        for lecon in Lecon.objects.all():
            sens = [m.sens_fr for m in lecon.mots()]
            self.assertEqual(sorted(set(sens)), sorted(sens), lecon.titre_fr)

    def test_droits_des_lexicographes(self):
        g = Group.objects.get(name="Lexicographes Pulaar")
        self.assertTrue(g.permissions.filter(codename="change_mot").exists())
        self.assertFalse(g.permissions.filter(codename="delete_mot").exists())

    def test_son_entre_crochets(self):
        src = PulaarSource.objects.first()
        m = Mot(forme="amugol", marque="[aa]mugol", sens_fr="x", source=src, page="p. 1")
        with self.assertRaises(ValidationError):
            m.clean()
        m = Mot(forme="<b>a", marque="<b>[a]", sens_fr="x", source=src, page="p. 1")
        self.assertEqual(m.forme_html, '&lt;b&gt;<mark class="co-son">a</mark>')

    def test_apostrophes_et_nfc(self):
        m = Mot.objects.create(forme="yi’ugol", sens_fr="voir (essai)", source=PulaarSource.objects.first(), page="p. 1")
        self.assertEqual(m.forme, "yi'ugol")


class ExerciceTests(CoursBase):
    def test_reponses_toujours_jouables(self):
        for lecon in Lecon.objects.all():
            mots = lecon.mots()
            for ex in lecon.exercices.all():
                d = ex.en_json(mots)
                self.assertTrue(d["juste"])
                if "choix" in d:
                    valeurs, textes = [c["v"] for c in d["choix"]], [c["t"] for c in d["choix"]]
                    self.assertIn(d["juste"], valeurs)
                    self.assertEqual(len(set(textes)), len(textes), f"{ex.mot.forme} : deux réponses identiques")

    def test_remettre_dans_l_ordre(self):
        ex = Exercice.objects.filter(type=Exercice.ORDRE).first()
        d = ex.en_json(ex.lecon.mots())
        self.assertEqual(" ".join(d["jetons"]), d["juste"])
        self.assertNotRegex(d["juste"], r"[.,;:!?]")
        self.assertIn("ordre", d["consigne"])

    def test_bonne_reponse_a_une_phrase(self):
        ex = Exercice.objects.filter(type=Exercice.REPONSE).first()
        d = ex.en_json(ex.lecon.mots())
        self.assertEqual(d["entendu"]["forme"], ex.autre.forme)
        self.assertNotIn(str(ex.autre_id), [c["v"] for c in d["choix"]])
        with self.assertRaises(ValidationError):
            Exercice(lecon=ex.lecon, type=Exercice.REPONSE, mot=ex.mot).clean()

    def test_exercice_abime_par_une_correction_masque(self):
        ex = Exercice.objects.filter(type=Exercice.TROU, mot__nature=Mot.PHRASE).first()
        ex.mot.corriger("Jam tun fota", "autre sens", self.samba)
        self.client.force_login(self.samba)
        r = self.client.get(ex.lecon.get_absolute_url())
        self.assertNotIn(ex.pk, [e["id"] for e in r.context["exercices"]])

    def test_ecoute_masquee_sans_enregistrement(self):
        self.client.force_login(self.samba)
        r = self.client.get(self.lecon.get_absolute_url())
        self.assertNotIn("oreille", {e["type"] for e in r.context["exercices"]})
        for forme in ("amugol", "aamugol"):
            Enregistrement.objects.create(mot=Mot.objects.get(forme=forme), fichier="cours/audio/x.wav",
                                          locuteur="S", consentement=True)
        r = self.client.get(self.lecon.get_absolute_url())
        self.assertEqual([e["type"] for e in r.context["exercices"]].count("oreille"), 1)

    def test_son_sans_accord_jamais_diffuse(self):
        m = Mot.objects.get(forme="amugol")
        Enregistrement.objects.create(mot=m, fichier="cours/audio/x.wav", locuteur="S", consentement=False)
        self.assertEqual(Mot.objects.get(pk=m.pk).son_url, "")


class PublicTests(CoursBase):
    def test_brouillons_invisibles(self):
        for url in (reverse("cours:index"), self.lecon.get_absolute_url(), reverse("cours:reviser")):
            self.assertEqual(self.client.get(url).status_code, 404, url)
        self.assertNotContains(self.client.get(reverse("pulaar:accueil")), ">Cours</a>")
        self.client.force_login(self.lecteur)
        self.assertEqual(self.client.get(self.lecon.get_absolute_url()).status_code, 404)

    def test_publier_exige_tous_les_mots_valides(self):
        self.lecon.statut = Lecon.PUBLIEE
        with self.assertRaisesMessage(ValidationError, "à valider avant de publier"):
            self.lecon.full_clean()

    def test_lecon_publiee(self):
        lecon = self.publier()
        r = self.client.get(lecon.get_absolute_url())
        self.assertContains(r, '<mark class="co-son">aa</mark>mugol')
        self.assertContains(r, "p. 12")
        self.assertNotContains(r, "Vue de l'équipe")
        self.assertNotContains(r, "noindex")
        r = self.client.get(reverse("cours:index"))
        self.assertContains(r, "Voyelles brèves et longues")
        self.assertNotContains(r, "Les trois voix du verbe")
        self.assertContains(self.client.get(reverse("pulaar:accueil")), ">Cours</a>")
        self.assertContains(self.client.get("/sitemap.xml"), lecon.get_absolute_url())

    def test_lecon_ouverte_avec_mots_non_valides_est_signalee(self):
        lecon = Lecon.objects.get(slug="saluer-et-dire-son-nom")
        Lecon.objects.filter(pk=lecon.pk).update(statut=Lecon.PUBLIEE)  # ouverte malgré des mots à valider
        r = self.client.get(lecon.get_absolute_url())
        self.assertContains(r, "Leçon en cours de relecture")
        self.assertNotContains(r, "validées par un locuteur avant publication")
        self.assertNotContains(r, "Vue de l'équipe")

    def test_lecon_validee_sans_bandeau(self):
        r = self.client.get(self.publier().get_absolute_url())
        self.assertNotContains(r, "Leçon en cours de relecture")

    def test_dialogue(self):
        lecon = self.publier(Lecon.objects.get(slug="saluer-et-dire-son-nom"))
        r = self.client.get(lecon.get_absolute_url())
        self.assertContains(r, "Ibraahiima")
        self.assertContains(r, "Tanaa alaa ton?")
        self.assertContains(r, "écrites pour ce cours")
        self.assertNotContains(r, "modèle : Diallo")  # détail réservé à l'équipe
        self.assertNotContains(r, "data-suite-sons")  # aucun son : pas de bouton « Écouter tout »

    def test_le_dictionnaire_reste_a_sa_place(self):
        self.assertEqual(self.client.get("/pulaar/").status_code, 200)
        self.assertEqual(reverse("cours:index"), "/pulaar/cours/")


class StudioTests(CoursBase):
    def setUp(self):
        self.mot = Mot.objects.get(forme="amugol")
        self.son = reverse("cours:studio_enregistrer", args=[self.mot.pk])
        self.avis = reverse("cours:studio_avis", args=[self.mot.pk])

    def envoyer(self, octets=None, **p):
        d = {"locuteur": "Samba", "consentement": "oui", "son": fichier(wav() if octets is None else octets), **p}
        return self.client.post(self.son, d)

    def test_reserve_a_l_equipe(self):
        r = self.client.get(reverse("cours:studio"))
        self.assertRedirects(r, f"{reverse('wagtailadmin_login')}?next=%2Fpulaar%2Fcours%2Fstudio%2F", fetch_redirect_response=False)
        self.assertEqual(self.envoyer().status_code, 401)
        self.client.force_login(self.lecteur)
        self.assertEqual(self.client.get(reverse("cours:studio")).status_code, 403)
        self.assertEqual(self.envoyer().status_code, 403)
        self.assertEqual(Enregistrement.objects.count(), 0)

    def test_un_lexicographe_peut_travailler(self):
        self.lecteur.user_permissions.add(Permission.objects.get(codename="change_mot"))
        self.client.force_login(get_user_model().objects.get(pk=self.lecteur.pk))
        self.assertContains(self.client.get(reverse("cours:studio")), "mots-json")

    def test_enregistrer_valide_le_mot(self):
        self.client.force_login(self.samba)
        r = self.envoyer()
        self.assertEqual(r.status_code, 200, r.content)
        self.mot.refresh_from_db()
        self.assertEqual((self.mot.statut, self.mot.valide_par), (Mot.VALIDE, self.samba))
        e = self.mot.enregistrement
        self.assertEqual(r.json()["son"], e.fichier.url)
        self.assertAlmostEqual(e.duree_ms, 800, delta=2)
        self.assertTrue(e.fichier.name.startswith("cours/audio/"))

    def test_type_du_fichier_fixe(self):
        """Le bucket n'accepte que certains types : le nôtre est déclaré, jamais deviné d'après le serveur."""
        self.client.force_login(self.samba)
        with patch("django.core.files.storage.FileSystemStorage.save", return_value="cours/audio/x.wav") as save:
            self.assertEqual(self.envoyer().status_code, 200)
        self.assertEqual(save.call_args.args[1].content_type, "audio/wav")

    def test_nouvel_enregistrement_remplace_sans_supprimer(self):
        self.client.force_login(self.samba)
        self.envoyer()
        self.envoyer()
        self.assertEqual(self.mot.enregistrements.count(), 2)
        self.assertEqual(self.mot.enregistrements.filter(actif=True).count(), 1)

    def test_accord_et_nom_obligatoires(self):
        self.client.force_login(self.samba)
        self.assertContains(self.envoyer(consentement=""), "accord", status_code=400)
        self.assertContains(self.envoyer(locuteur=" "), "nom", status_code=400)
        self.assertEqual(Enregistrement.objects.count(), 0)

    def test_sons_refuses(self):
        self.client.force_login(self.samba)
        for octets in (b"pas un son", b"", wav(0.05), wav(7), wav(canaux=2), wav()[:500], b"<script>alert(1)</script>"):
            self.assertEqual(self.envoyer(octets).status_code, 400, octets[:20])
        with self.assertRaises(AudioRefuse):
            verifier_wav(None)
        self.mot.refresh_from_db()
        self.assertEqual(self.mot.statut, Mot.A_VALIDER)

    def test_erreur_signalee_retire_la_lecon_du_public(self):
        lecon = self.publier()
        self.client.force_login(self.samba)
        self.assertEqual(self.client.post(self.avis, {"avis": "a_corriger"}).status_code, 400)
        r = self.client.post(self.avis, {"avis": "a_corriger", "remarque": "On dit autrement"})
        self.assertEqual(r.json()["lecons_retirees"], [lecon.titre_fr])
        self.client.logout()
        self.assertEqual(self.client.get(lecon.get_absolute_url()).status_code, 404)

    def test_corriger_une_phrase_sur_place(self):
        phrase = Mot.objects.filter(nature=Mot.PHRASE).first()
        url = reverse("cours:studio_avis", args=[phrase.pk])
        Enregistrement.objects.create(mot=phrase, fichier="cours/audio/x.wav", locuteur="S", consentement=True)
        self.client.force_login(self.samba)
        r = self.client.post(url, {"avis": "corrige", "forme": "  On  jaaraama fota. ", "sens": "Merci beaucoup."})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.json()["statut"], r.json()["mot"]["forme"], r.json()["mot"]["son"]), ("valide", "On jaaraama fota.", ""))
        self.assertEqual(phrase.enregistrements.filter(actif=False).count(), 1)  # l'ancienne voix est gardée, hors service
        for vide in ({"forme": "", "sens": "x"}, {"forme": "x", "sens": ""}):
            self.assertEqual(self.client.post(url, {"avis": "corrige", **vide}).status_code, 400)
        phrase.refresh_from_db()
        self.assertEqual(phrase.forme, "On jaaraama fota.")

    def test_un_mot_source_ne_se_reecrit_pas_au_studio(self):
        self.client.force_login(self.samba)
        r = self.client.post(self.avis, {"avis": "corrige", "forme": "autre", "sens": "autre"})
        self.assertEqual(r.status_code, 400)
        self.mot.refresh_from_db()
        self.assertEqual(self.mot.forme, "amugol")

    def test_corriger_le_sens_d_un_mot(self):
        Enregistrement.objects.create(mot=self.mot, fichier="cours/audio/x.wav", locuteur="S", consentement=True)
        self.client.force_login(self.samba)
        r = self.client.post(self.avis, {"avis": "corrige", "forme": "amugol", "sens": "danser en groupe"})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["mot"]["sens"], "danser en groupe")
        self.assertTrue(r.json()["mot"]["son"])  # le mot n'a pas changé : sa voix reste

    def test_relire_une_lecon(self):
        lecon = Lecon.objects.get(slug="saluer-et-dire-son-nom")
        url, tout = reverse("cours:studio_relire", args=[lecon.slug]), reverse("cours:studio_valider_lecon", args=[lecon.slug])
        self.assertEqual(self.client.get(url).status_code, 302)
        self.assertEqual(self.client.post(tout).status_code, 401)
        self.client.force_login(self.lecteur)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(tout).status_code, 403)
        self.client.force_login(self.samba)
        r = self.client.get(url)
        self.assertEqual(len(r.context["mots_json"]), len(lecon.mots()))
        mots = lecon.mots()
        conteste, ailleurs = mots[0], Mot.objects.get(forme="amugol")
        Mot.objects.filter(pk=conteste.pk).update(statut=Mot.A_CORRIGER)
        r = self.client.post(tout, {"mots": [m.pk for m in mots[:5]] + [ailleurs.pk, "x"]})
        self.assertEqual(sorted(r.json()["valides"]), sorted(m.pk for m in mots[1:5]))
        self.assertEqual(Mot.objects.get(pk=conteste.pk).statut, Mot.A_CORRIGER)
        self.assertEqual(Mot.objects.get(pk=ailleurs.pk).statut, Mot.A_VALIDER)
        self.assertEqual(Mot.objects.get(pk=mots[1].pk).valide_par, self.samba)
        lecon.refresh_from_db()
        self.assertEqual(lecon.statut, Lecon.BROUILLON)  # valider n'est pas publier

    def test_une_phrase_peut_durer_plus_longtemps(self):
        phrase = Mot.objects.filter(nature=Mot.PHRASE).first()
        self.client.force_login(self.samba)
        url = reverse("cours:studio_enregistrer", args=[phrase.pk])
        for secondes, code in ((9, 200), (13, 400)):
            r = self.client.post(url, {"locuteur": "S", "consentement": "oui", "son": fichier(wav(secondes))})
            self.assertEqual(r.status_code, code, r.content)

    def test_csrf_exige(self):
        from django.test import Client
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.samba)
        self.assertEqual(c.post(self.avis, {"avis": "valide"}).status_code, 403)


class AdminTests(CoursBase):
    def setUp(self):
        self.client.force_login(self.samba)

    def test_ecrans(self):
        for modele, obj in ((Lecon, self.lecon), (Mot, Mot.objects.first())):
            vues = modele.snippet_viewset
            self.assertEqual(self.client.get(reverse(vues.get_url_name("list"))).status_code, 200)
            self.assertEqual(self.client.get(reverse(vues.get_url_name("edit"), args=[obj.pk])).status_code, 200)

    def test_valider_un_mot_dans_l_admin_note_qui(self):
        m = Mot.objects.get(forme="amugol")
        url = reverse(Mot.snippet_viewset.get_url_name("edit"), args=[m.pk])
        r = self.client.post(url, {"nature": m.nature, "forme": m.forme, "marque": m.marque, "sens_fr": m.sens_fr, "source": m.source_id,
                                   "page": m.page, "statut": "valide", "remarque": ""})
        self.assertEqual(r.status_code, 302)
        m.refresh_from_db()
        self.assertEqual(m.valide_par, self.samba)


class RequetesTests(CoursBase):
    def test_page_lecon_sans_requete_par_mot(self):
        for lecon in (self.lecon, Lecon.objects.get(slug="recevoir-quelqu-un")):
            with self.subTest(lecon.slug):
                self.compter(self.publier(lecon))

    def compter(self, lecon):
        self.client.get(lecon.get_absolute_url())
        with self.assertNumQueries(FuzzyInt(5, 14)):
            self.client.get(lecon.get_absolute_url())


    def test_numeros_bruts_identiques_aux_mots(self):
        """La lecture rapide doit donner exactement les mêmes mots, dans le même ordre, que la lecture complète,
        y compris après un enregistrement depuis l'admin (Wagtail réécrit alors le format des listes)."""
        for lecon in Lecon.objects.all():
            attendu = [m.pk for m in lecon.mots()]
            self.assertEqual(mots_par_lecon([lecon])[lecon.pk], attendu, lecon.slug)
            lecon.save()
            lecon = Lecon.objects.get(pk=lecon.pk)
            self.assertEqual(mots_par_lecon([lecon])[lecon.pk], attendu, lecon.slug)

    def test_pages_a_cout_constant(self):
        self.client.force_login(self.samba)
        for nom in ("cours:index", "cours:reviser", "cours:studio"):
            self.client.get(reverse(nom))
            with self.subTest(nom), self.assertNumQueries(FuzzyInt(4, 14)):
                self.client.get(reverse(nom))


class FuzzyInt(int):
    def __new__(cls, bas, haut):
        obj = super().__new__(cls, haut)
        obj.bas, obj.haut = bas, haut
        return obj

    def __eq__(self, autre):
        return self.bas <= autre <= self.haut

    __hash__ = int.__hash__

    def __repr__(self):
        return f"[{self.bas}..{self.haut}]"


class PontCoursDictionnaireTests(CoursBase):
    def test_lien_cours_vers_dictionnaire_et_retour(self):
        from kaloum24_v2.pulaar.models import PulaarDialect, PulaarEntry, PulaarPos, PulaarRoot, PulaarVoice

        self.publier()
        src_pub = PulaarSource.objects.create(name="Dico Libre", rights_status="open_license")
        src_priv = PulaarSource.objects.create(name="Dico Privé", rights_status="restricted")
        fuf = PulaarDialect.objects.get_or_create(code="fuf", defaults={"name": "Pular du Fuuta Jaloo"})[0]
        verbe = PulaarPos.objects.get_or_create(code="verbe", defaults={"name_fr": "Verbe"})[0]
        voix = PulaarVoice.objects.create(code="active", name_fr="Voix active")
        racine = PulaarRoot.objects.create(form="am", dialect=fuf, source=src_pub)

        mot = next(m for m in self.lecon.mots() if not m.est_phrase)
        entree_pub = PulaarEntry.objects.create(
            lemma=mot.forme, dialect=fuf, pos=verbe, source=src_pub, root=racine, voice=voix
        )
        PulaarEntry.objects.create(
            lemma="zprivmot", dialect=fuf, pos=verbe, source=src_priv
        )

        # Depuis la leçon : lien vers la fiche dictionnaire et vers la racine
        html_lecon = self.client.get(reverse("cours:lecon", args=[self.lecon.slug])).content.decode()
        self.assertIn(reverse("pulaar:terme", args=[entree_pub.slug]), html_lecon)
        self.assertIn(reverse("pulaar:racine", args=[racine.pk, racine.slug]), html_lecon)

        # Depuis la fiche dictionnaire : bloc retour « Dans le cours »
        html_terme = self.client.get(reverse("pulaar:terme", args=[entree_pub.slug])).content.decode()
        self.assertIn("Dans le cours", html_terme)
        self.assertIn(self.lecon.titre_fr, html_terme)
        self.assertIn(reverse("cours:lecon", args=[self.lecon.slug]), html_terme)

        # Si la leçon repasse en brouillon, un lecteur anonyme ne la voit plus sur la fiche terme
        self.lecon.statut = Lecon.BROUILLON
        self.lecon.save(update_fields=["statut"])
        html_anon = self.client.get(reverse("pulaar:terme", args=[entree_pub.slug])).content.decode()
        self.assertNotIn("Dans le cours", html_anon)


class EntrainerDictionnaireTests(CoursBase):
    def _peupler(self):
        from kaloum24_v2.pulaar.models import (
            PulaarDialect,
            PulaarDomain,
            PulaarEntry,
            PulaarPos,
            PulaarRoot,
            PulaarSense,
            PulaarSenseDomain,
            PulaarTranslation,
            PulaarVoice,
        )

        src_pub = PulaarSource.objects.create(name="Dico Libre", rights_status="open_license")
        src_priv = PulaarSource.objects.create(name="Dico Privé", rights_status="restricted")
        fuf = PulaarDialect.objects.get_or_create(code="fuf", defaults={"name": "Pular du Fuuta Jaloo"})[0]
        verbe = PulaarPos.objects.get_or_create(code="verbe", defaults={"name_fr": "Verbe"})[0]
        dom_sante = PulaarDomain.objects.create(name="Cellal")
        dom_agri = PulaarDomain.objects.create(name="Demal")
        voix = PulaarVoice.objects.create(code="active", name_fr="Voix active")
        racine = PulaarRoot.objects.create(form="am", dialect=fuf, source=src_pub)

        mots = [
            ("amugol", "danser", dom_sante, racine),
            ("amnaagol", "faire danser", None, racine),
            ("ñawde", "être malade", None, None),
            ("remugol", "cultiver", dom_agri, None),
            ("ndiyam", "eau", dom_agri, None),
        ]
        entrees = {}
        for lemme, fr, dom, rac in mots:
            e = PulaarEntry.objects.create(
                lemma=lemme, dialect=fuf, pos=verbe, source=src_pub, domain=dom, root=rac, voice=voix if rac else None
            )
            PulaarTranslation.objects.create(entry=e, language_code="fra", term=fr, source=src_pub)
            entrees[lemme] = e

        # Rattachement multi-domaines via PulaarSenseDomain pour ñawde → Cellal
        sens = PulaarSense.objects.create(entry=entrees["ñawde"], text="wonaa selli", source=src_pub)
        PulaarSenseDomain.objects.create(sense=sens, domain=dom_sante)

        # Entrées exclues : sans traduction française, brouillon, source restreinte
        PulaarEntry.objects.create(lemma="sansfr", dialect=fuf, pos=verbe, source=src_pub)
        e_brouillon = PulaarEntry.objects.create(
            lemma="brouillonmot", dialect=fuf, pos=verbe, source=src_pub, status=PulaarEntry.BROUILLON
        )
        PulaarTranslation.objects.create(entry=e_brouillon, language_code="fra", term="caché", source=src_pub)
        e_priv = PulaarEntry.objects.create(lemma="privemot", dialect=fuf, pos=verbe, source=src_priv)
        PulaarTranslation.objects.create(entry=e_priv, language_code="fra", term="restreint", source=src_priv)

        return dom_sante, dom_agri, racine, entrees

    def _lire_exercices(self, reponse):
        import json
        import re
        html = reponse.content.decode()
        m = re.search(r'<script id="exercices-dico-json" type="application/json">(.*?)</script>', html, re.S)
        self.assertIsNotNone(m, "Le bloc JSON exercices-dico-json doit être présent")
        return json.loads(m.group(1)), html

    def test_vide_sans_entrees(self):
        r = self.client.get(reverse("cours:entrainer"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Aucune entrée traduite en français")

    def test_filtre_visibilite_et_modes(self):
        self._peupler()
        r = self.client.get(reverse("cours:entrainer"), {"mode": "mix", "n": "5"})
        self.assertEqual(r.status_code, 200)
        exercices, _ = self._lire_exercices(r)
        self.assertEqual(len(exercices), 5)
        formes = {ex["mot"]["forme"] for ex in exercices}
        self.assertNotIn("sansfr", formes)
        self.assertNotIn("brouillonmot", formes)
        self.assertNotIn("privemot", formes)
        self.assertTrue(any(ex["type"] == "ecrire" for ex in exercices))
        for mode in ("sens", "mot", "ecrire"):
            rm = self.client.get(reverse("cours:entrainer"), {"mode": mode, "n": "5"})
            exs, _ = self._lire_exercices(rm)
            self.assertTrue(all(ex["type"] == mode for ex in exs))

    def test_filtre_domaine_inclut_sensedomain(self):
        dom_sante, _, _, _ = self._peupler()
        r = self.client.get(reverse("cours:entrainer"), {"domaine": dom_sante.slug, "mode": "sens", "n": "10"})
        exercices, _ = self._lire_exercices(r)
        formes = {ex["mot"]["forme"] for ex in exercices}
        self.assertEqual(formes, {"amugol", "ñawde"})
        # Les QCM complètent jusqu'à 4 choix via les autres entrées publiques
        for ex in exercices:
            self.assertEqual(len(ex["choix"]), 4)

    def test_filtre_racine_et_liens_navigation(self):
        _, _, racine, _ = self._peupler()
        self.publier()
        # Lien depuis l'accueil du cours
        html_index = self.client.get(reverse("cours:index")).content.decode()
        self.assertIn(reverse("cours:entrainer"), html_index)
        # Lien depuis la page racine du dictionnaire
        html_racine = self.client.get(reverse("pulaar:racine", args=[racine.pk, racine.slug])).content.decode()
        url_racine_train = f"{reverse('cours:entrainer')}?racine={racine.pk}-{racine.slug}"
        self.assertIn(url_racine_train, html_racine)
        # Exécution de l'entraînement sur cette racine
        r = self.client.get(reverse("cours:entrainer"), {"racine": f"{racine.pk}-{racine.slug}", "mode": "sens"})
        exercices, html = self._lire_exercices(r)
        self.assertEqual({ex["mot"]["forme"] for ex in exercices}, {"amugol", "amnaagol"})
        self.assertIn(f"√{racine.form}", html)
        self.assertIn(reverse("pulaar:racine", args=[racine.pk, racine.slug]), html)


class MementoTests(CoursBase):
    def test_page_memento_et_lien_accueil(self):
        self.publier()
        html_index = self.client.get(reverse("cours:index")).content.decode()
        self.assertIn(reverse("cours:memento"), html_index)
        r = self.client.get(reverse("cours:memento"))
        self.assertEqual(r.status_code, 200)
        for terme in ("miɗo", "fayannde", "-inkin-", "ñila", "teemedere"):
            self.assertContains(r, terme)
        self.assertNotContains(r, "ɲ")


class HorsLigneCoursTests(CoursBase):
    def _lire_manifeste(self, html):
        import re
        m = re.search(r'<script id="hors-ligne-json" type="application/json">(.*?)</script>', html, re.S)
        self.assertIsNotNone(m, "Le bloc JSON hors-ligne-json doit être présent")
        return json.loads(m.group(1))

    def test_hors_ligne_inclut_publiees_et_exclut_brouillons(self):
        self.publier(self.lecon)
        brouillon = Lecon.objects.exclude(pk=self.lecon.pk).first()

        # En lecteur anonyme : SW enregistré, index + memento + reviser + leçon publiée uniquement
        html = self.client.get(reverse("cours:index")).content.decode()
        self.assertIn("serviceWorker", html)
        self.assertIn("hors_ligne.js", html)
        manifeste = self._lire_manifeste(html)
        self.assertIn(reverse("cours:index"), manifeste["pages"])
        self.assertIn(reverse("cours:memento"), manifeste["pages"])
        self.assertIn(reverse("cours:reviser"), manifeste["pages"])
        self.assertIn(self.lecon.get_absolute_url(), manifeste["pages"])
        self.assertNotIn(brouillon.get_absolute_url(), manifeste["pages"])
        self.assertTrue(any("reviser.js" in s for s in manifeste["statiques"]))

        # Même pour l'équipe, aucune leçon brouillon n'est ajoutée au cache hors ligne
        self.client.force_login(self.samba)
        manifeste_eq = self._lire_manifeste(self.client.get(reverse("cours:index")).content.decode())
        self.assertNotIn(brouillon.get_absolute_url(), manifeste_eq["pages"])
        self.assertFalse(any("/studio/" in p for p in manifeste_eq["pages"]))


