"""Tests du module interaction (N1 : réactions, J'ai une information, Nouveau, WhatsApp)."""
import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from kaloum24_v2.home.models import HomePage
from kaloum24_v2.news.models import ArticlePage, NewsListingPage
from kaloum24_v2.utils.models import ArticleTopic, AuthorSnippet

from .models import InformationLecteur, OptionSondage, ReactionArticle, Sondage, VoteSondage
from .views import INFOS_PAR_HEURE_IP, REACTIONS_PAR_HEURE_IP


def _creer_article(slug="article-test", titre="Un article de test", publier=True):
    accueil = HomePage.objects.first()
    liste = NewsListingPage.objects.first()
    if not liste:
        liste = NewsListingPage(title="Actus", slug="actus-inter", introduction="x")
        accueil.add_child(instance=liste)
        liste.save_revision().publish()
    auteur, _ = AuthorSnippet.objects.get_or_create(title="Rédaction Test")
    rubrique, _ = ArticleTopic.objects.get_or_create(slug="societe-test", defaults={"title": "Société"})
    article = ArticlePage(
        title=titre,
        slug=slug,
        introduction="Chapô de test.",
        body=[],
        author=auteur,
        topic=rubrique,
        live=publier,
    )
    liste.add_child(instance=article)
    if publier:
        article.save_revision().publish()
    else:
        article.save_revision()
    return article


class ReactionArticleTests(TestCase):
    def setUp(self):
        cache.clear()
        self.article = _creer_article()
        self.url_etat = reverse("interaction:reactions_etat", args=[self.article.pk])
        self.url_voter = reverse("interaction:reagir", args=[self.article.pk])

    def _voter(self, kind="pertinent", jeton="a" * 32, origine="http://testserver"):
        kwargs = {"content_type": "application/json"}
        if origine is not None:
            kwargs["HTTP_ORIGIN"] = origine
        return self.client.post(
            self.url_voter,
            json.dumps({"type": kind, "jeton": jeton}),
            **kwargs,
        )

    def test_affichage_sur_article_et_etat_initial(self):
        r = self.client.get(self.article.url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "data-k24-react")
        self.assertContains(r, "Pertinent")
        self.assertContains(r, "Utile")
        self.assertContains(r, "À débattre")

        r_json = self.client.get(self.url_etat)
        self.assertEqual(r_json.status_code, 200)
        self.assertEqual(r_json.json()["counts"], {"pertinent": 0, "utile": 0, "debattre": 0})

    def test_bascule_reaction_et_multi_appareils(self):
        r1 = self._voter("utile", jeton="a" * 32)
        self.assertEqual(r1.status_code, 200)
        self.assertTrue(r1.json()["actif"])
        self.assertEqual(r1.json()["counts"]["utile"], 1)

        # Deuxième appareil sur le même type
        r2 = self._voter("utile", jeton="b" * 32)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["counts"]["utile"], 2)

        # Premier appareil clique à nouveau : retrait
        r3 = self._voter("utile", jeton="a" * 32)
        self.assertEqual(r3.status_code, 200)
        self.assertFalse(r3.json()["actif"])
        self.assertEqual(r3.json()["counts"]["utile"], 1)

        # Même appareil sur un autre type
        r4 = self._voter("debattre", jeton="a" * 32)
        self.assertEqual(r4.status_code, 200)
        self.assertEqual(r4.json()["counts"], {"pertinent": 0, "utile": 1, "debattre": 1})

    def test_refus_origine_invalide_et_payload_invalide(self):
        self.assertEqual(self._voter(origine=None).status_code, 400)
        self.assertEqual(self._voter(origine="https://evil.example").status_code, 400)
        self.assertEqual(self._voter(kind="inconnu").status_code, 400)
        self.assertEqual(self._voter(jeton="court").status_code, 400)
        self.assertEqual(ReactionArticle.objects.count(), 0)

    def test_brouillon_ou_inconnu_retourne_404(self):
        brouillon = _creer_article(slug="brouillon-test", publier=False)
        self.assertEqual(self.client.get(reverse("interaction:reactions_etat", args=[brouillon.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("interaction:reactions_etat", args=[999999])).status_code, 404)

    def test_limite_frequence_reactions(self):
        cache.set(f"k24-react-ip:{'0' * 24}", 0, 3600)
        for i in range(REACTIONS_PAR_HEURE_IP):
            r = self._voter("pertinent", jeton=f"device-{i:024d}")
            self.assertEqual(r.status_code, 200)
        r_block = self._voter("pertinent", jeton="device-overflow-00000000")
        self.assertEqual(r_block.status_code, 429)


class JAiUneInfoTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse("j_ai_une_info")

    def test_get_formulaire_et_avertissement(self):
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "noindex")
        self.assertContains(r, "ne garantit ni l'anonymat")
        self.assertNotContains(r, 'name="accord_recontact" checked')

    @patch("kaloum24_v2.interaction.views.avertir_equipe")
    def test_post_valide_enregistre_et_protege_source_dans_avis(self, mock_avis):
        r = self.client.post(self.url, {
            "sujet": "Travaux à l'arrêt sur la route nationale",
            "lieu": "Mamou",
            "rubrique": "Société",
            "message": "Le chantier est interrompu depuis trois semaines selon les riverains.",
            "nom": "Mamadou Secret",
            "contact": "+224 620 00 00 99",
            "accord_recontact": "on",
        })
        self.assertEqual(r.status_code, 302)
        self.assertIn("envoye=1", r["Location"])

        info = InformationLecteur.objects.get()
        self.assertEqual(info.lieu, "Mamou")
        self.assertEqual(info.nom, "Mamadou Secret")
        self.assertEqual(info.contact, "+224 620 00 00 99")
        self.assertTrue(info.accord_recontact)
        self.assertEqual(info.statut, "nouveau")

        # L'avis e-mail ne doit JAMAIS contenir le nom ni le contact de la source
        mock_avis.assert_called_once()
        sujet, corps = mock_avis.call_args[0]
        self.assertIn("Travaux", sujet)
        self.assertIn("Mamou", corps)
        self.assertNotIn("Mamadou Secret", corps)
        self.assertNotIn("620 00 00 99", corps)

        r_ok = self.client.get(r["Location"])
        self.assertContains(r_ok, "enregistré dans la file de la rédaction")

    @patch("kaloum24_v2.interaction.views.avertir_equipe")
    def test_honeypot_et_validations(self, mock_avis):
        r_bot = self.client.post(self.url, {
            "site_web": "spam.example",
            "sujet": "Un sujet long",
            "message": "Un message suffisamment long pour passer normalement.",
        })
        self.assertEqual(r_bot.status_code, 302)
        self.assertEqual(InformationLecteur.objects.count(), 0)
        mock_avis.assert_not_called()

        # Contact sans accord refusé
        r_accord = self.client.post(self.url, {
            "sujet": "Un sujet valide",
            "message": "Un message détaillé de plus de vingt caractères.",
            "contact": "lecteur@example.org",
        })
        self.assertEqual(r_accord.status_code, 400)
        self.assertContains(r_accord, "case d&#x27;accord", status_code=400)
        self.assertEqual(InformationLecteur.objects.count(), 0)

        # Message trop court
        r_court = self.client.post(self.url, {"sujet": "Sujet OK", "message": "trop court"})
        self.assertEqual(r_court.status_code, 400)
        self.assertEqual(InformationLecteur.objects.count(), 0)

    @patch("kaloum24_v2.interaction.views.avertir_equipe")
    def test_limite_frequence_infos(self, mock_avis):
        payload = {
            "sujet": "Fait local vérifiable",
            "message": "Voici les détails complets et vérifiables de la situation.",
        }
        for _ in range(INFOS_PAR_HEURE_IP):
            r = self.client.post(self.url, payload)
            self.assertEqual(r.status_code, 302)
        r_block = self.client.post(self.url, payload)
        self.assertEqual(r_block.status_code, 400)
        self.assertContains(r_block, "Trop d&#x27;envois", status_code=400)
        self.assertEqual(mock_avis.call_count, INFOS_PAR_HEURE_IP)


class AdminFileInfosTests(TestCase):
    def setUp(self):
        User = get_user_model()
        perm_admin = Permission.objects.get(codename="access_admin")
        self.redacteur = User.objects.create_user(username="redac", password="x" * 12, is_staff=True)
        self.redacteur.user_permissions.add(perm_admin)
        self.relecteur = User.objects.create_user(username="relec", password="x" * 12, is_staff=True)
        self.relecteur.user_permissions.add(perm_admin)
        grp, _ = Group.objects.get_or_create(name="Relecteurs")
        self.relecteur.groups.add(grp)
        self.admin = User.objects.create_superuser(username="boss", password="x" * 12, email="b@example.org")
        self.info = InformationLecteur.objects.create(
            sujet="Piste importante",
            message="Détails vérifiables fournis par un lecteur.",
            nom="Source Interne",
            contact="source@example.org",
            accord_recontact=True,
        )
        self.url = reverse("interaction_infos_file")

    def test_acces_restreint_relecteurs_et_superuser(self):
        # Utilisateur staff simple sans groupe Relecteurs : refusé (Wagtail redirige sur PermissionDenied)
        self.client.force_login(self.redacteur)
        r_refus = self.client.get(self.url)
        self.assertIn(r_refus.status_code, (302, 403))
        self.assertNotIn(b"source@example.org", r_refus.content)

        # Relecteur : autorisé (jamais mis en cache)
        self.client.force_login(self.relecteur)
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertIn("no-store", r["Cache-Control"])
        self.assertContains(r, "Piste importante")
        self.assertContains(r, "source@example.org")

        # Mise à jour statut + note
        r_post = self.client.post(self.url, {
            "info_id": self.info.pk,
            "statut": "en_cours",
            "note_equipe": "Vérification en cours auprès de la mairie.",
        })
        self.assertEqual(r_post.status_code, 302)
        self.info.refresh_from_db()
        self.assertEqual(self.info.statut, "en_cours")
        self.assertIsNotNone(self.info.traite_le)
        self.assertIn("mairie", self.info.note_equipe)


class NouveauWhatsappSwTests(TestCase):
    def test_bandeau_nouveau_sur_accueil(self):
        _creer_article(slug="actu-nouveau", titre="Nouvelle actu de Conakry")
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "data-k24-nouveau")
        self.assertContains(r, "k24-recents-data")
        self.assertContains(r, "Nouvelle actu de Conakry")

    @override_settings(WHATSAPP_CHAINE_URL="https://whatsapp.com/channel/0029VaTestChannel")
    def test_lien_whatsapp_valide_affiche(self):
        article = _creer_article(slug="actu-wa")
        r = self.client.get(article.url)
        self.assertContains(r, "https://whatsapp.com/channel/0029VaTestChannel")
        self.assertContains(r, "Chaîne WhatsApp")

    @override_settings(WHATSAPP_CHAINE_URL="https://evil.example/fake")
    def test_lien_whatsapp_invalide_filtre(self):
        article = _creer_article(slug="actu-wa-bad")
        r = self.client.get(article.url)
        self.assertNotContains(r, "evil.example")

    def test_sw_exclut_routes_interaction(self):
        r = self.client.get("/sw.js")
        self.assertContains(r, "j-ai-une-info")
        self.assertContains(r, "interaction")


class SondageTests(TestCase):
    def setUp(self):
        cache.clear()
        self.sondage = Sondage.objects.create(
            question="Quel dossier voulez-vous lire cette semaine ?",
            contexte="Question test",
            actif=True,
        )
        self.opt1 = OptionSondage.objects.create(sondage=self.sondage, libelle="Énergie", ordre=1)
        self.opt2 = OptionSondage.objects.create(sondage=self.sondage, libelle="Éducation", ordre=2)
        self.url_voter = reverse("interaction:voter_sondage", args=[self.sondage.pk])

    def _voter(self, option_id, jeton="a" * 32, origine="http://testserver"):
        kwargs = {"content_type": "application/json"}
        if origine is not None:
            kwargs["HTTP_ORIGIN"] = origine
        return self.client.post(
            self.url_voter,
            json.dumps({"option_id": option_id, "jeton": jeton}),
            **kwargs,
        )

    def test_sondage_affiche_sur_accueil_avec_mention_non_representatif(self):
        _creer_article(slug="actu-sondage")
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Quel dossier voulez-vous lire cette semaine ?")
        self.assertContains(r, "Sondage non représentatif")
        self.assertContains(r, "Énergie")

    def test_vote_unique_puis_doublon_409_et_cloture(self):
        r1 = self._voter(self.opt1.pk, jeton="a" * 32)
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()["total"], 1)

        # Même appareil : refus 409 avec résultats
        r_dup = self._voter(self.opt2.pk, jeton="a" * 32)
        self.assertEqual(r_dup.status_code, 409)
        self.assertTrue(r_dup.json()["deja_vote"])
        self.assertEqual(VoteSondage.objects.count(), 1)

        # Deuxième appareil : 50 % / 50 %
        r2 = self._voter(self.opt2.pk, jeton="b" * 32)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["total"], 2)
        self.assertEqual([o["pct"] for o in r2.json()["options"]], [50, 50])

        # Origine invalide refusée
        self.assertEqual(self._voter(self.opt1.pk, jeton="c" * 32, origine="https://evil.example").status_code, 400)

        # Sondage clos : vote refusé
        self.sondage.clos = True
        self.sondage.save()
        self.assertEqual(self._voter(self.opt1.pk, jeton="c" * 32).status_code, 400)

    def test_admin_sondages_creation_et_cloture(self):
        User = get_user_model()
        perm = Permission.objects.get(codename="access_admin")
        relecteur = User.objects.create_user(username="relec_s", password="x" * 12, is_staff=True)
        relecteur.user_permissions.add(perm)
        grp, _ = Group.objects.get_or_create(name="Relecteurs")
        relecteur.groups.add(grp)
        self.client.force_login(relecteur)

        url = reverse("interaction_sondages")
        self.assertEqual(self.client.get(url).status_code, 200)
        r = self.client.post(url, {
            "action": "creer",
            "question": "Nouvelle question hebdomadaire test ?",
            "option_1": "Oui",
            "option_2": "Non",
        })
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Sondage.objects.filter(question__startswith="Nouvelle question").count(), 1)
        self.sondage.refresh_from_db()
        self.assertFalse(self.sondage.actif)
