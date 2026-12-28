"""Tests complets de U4 — Communauté (/contributeurs/<slug>/) et commentaires d'articles (C1)."""
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from kaloum24_v2.compte.models import ProfilMembre
from kaloum24_v2.edition.models import ArticleEditorial
from kaloum24_v2.home.models import HomePage
from kaloum24_v2.news.models import ArticlePage, NewsListingPage
from kaloum24_v2.utils.models import ArticleTopic, AuthorSnippet

from .models import CommentaireArticle
from .views import COMMENTAIRES_PAR_HEURE_IP, FENETRE_EDITION_MINUTES


def _creer_compte(username, email, nom_public, role="membre", profil_public=True):
    User = get_user_model()
    user = User.objects.create_user(
        username=username,
        email=email,
        password="MotDePasseTresRobuste2026!",
        is_staff=False,
        is_superuser=False,
        is_active=True,
    )
    profil = ProfilMembre.objects.create(
        user=user,
        nom_public=nom_public,
        bio="Journaliste et observateur local à Conakry.",
        ville="Conakry",
        pays="Guinée",
        role=role,
        email_verifie=True,
        email_verifie_le=timezone.now(),
        profil_public=profil_public,
    )
    return user, profil


class CommentairesEtCommunauteU4Tests(TestCase):
    def setUp(self):
        cache.clear()
        accueil = HomePage.objects.first()
        self.listing = NewsListingPage.objects.first()
        if not self.listing:
            self.listing = NewsListingPage(title="Actualités", slug="actualites-u4", introduction="Actus")
            accueil.add_child(instance=self.listing)
            self.listing.save_revision().publish()
        self.rubrique, _ = ArticleTopic.objects.get_or_create(slug="societe-u4", defaults={"title": "Société"})

        self.contrib, self.profil_contrib = _creer_compte(
            "u4_contrib", "secret-contrib@example.org", "Fatoumata Camara", role="contributeur"
        )
        self.membre, self.profil_membre = _creer_compte(
            "u4_membre", "secret-membre@example.org", "Sékou Touré Lecteur", role="membre", profil_public=False
        )
        self.editeur, self.profil_ed = _creer_compte(
            "u4_editeur", "secret-ed@example.org", "Oumar Éditeur", role="editeur"
        )

        auteur_snip, _ = AuthorSnippet.objects.get_or_create(title=self.profil_contrib.nom_public)
        self.article = ArticlePage(
            title="Marché de Madina : nouveaux aménagements",
            slug="marche-madina-u4",
            introduction="Les travaux démarrent cette semaine.",
            body=[],
            author=auteur_snip,
            topic=self.rubrique,
            live=True,
        )
        self.listing.add_child(instance=self.article)
        self.article.save_revision().publish()
        self.ed = ArticleEditorial.objects.create(article=self.article, auteur_compte=self.contrib)

    def test_trois_modes_de_commentaire_et_reponses_un_niveau(self):
        url_pub = reverse("interaction:publier_commentaire", args=[self.article.pk])

        # 1. Mode pseudonyme (invité sans compte)
        r1 = self.client.post(url_pub, {
            "pseudo": "Invité Conakry",
            "contenu": "Très utile, merci pour ce reportage sur Madina !",
        })
        self.assertEqual(r1.status_code, 302)
        c_guest = CommentaireArticle.objects.get(nom_affiche="Invité Conakry")
        self.assertEqual(c_guest.mode, "pseudo")
        self.assertIsNone(c_guest.auteur)

        # 2. Mode compte connecté (profil privé → forcé en mode "compte")
        self.client.force_login(self.membre)
        self.client.post(url_pub, {
            "mode": "identite",
            "contenu": "J'espère que la circulation va s'améliorer.",
        })
        c_compte = CommentaireArticle.objects.get(auteur=self.membre)
        self.assertEqual(c_compte.mode, "compte")

        # 3. Mode identité publique (contributeur vérifié + réponse à une réponse → rattachée au parent racine)
        self.client.force_login(self.contrib)
        self.client.post(url_pub, {
            "mode": "identite",
            "parent_id": str(c_guest.pk),
            "contenu": "Merci pour ton retour !",
        })
        c_rep1 = CommentaireArticle.objects.get(auteur=self.contrib)
        self.assertEqual(c_rep1.mode, "identite")
        self.assertEqual(c_rep1.parent_id, c_guest.pk)

        # Répondre à la réponse c_rep1 reste sur un seul niveau (parent = c_guest)
        self.client.post(url_pub, {
            "mode": "identite",
            "parent_id": str(c_rep1.pk),
            "contenu": "Précision complémentaire sur les horaires.",
        })
        c_rep2 = CommentaireArticle.objects.get(contenu__startswith="Précision complémentaire")
        self.assertEqual(c_rep2.parent_id, c_guest.pk)

        # Rendu public sur l'article : badge Contributeur vérifié + lien /contributeurs/<slug>/
        self.client.logout()
        r_page = self.client.get(self.article.url)
        self.assertEqual(r_page.status_code, 200)
        self.assertContains(r_page, "Invité Conakry")
        self.assertContains(r_page, reverse("contributeur_public", args=[self.profil_contrib.slug]))
        self.assertContains(r_page, "Contributeur vérifié")
        self.assertNotContains(r_page, "secret-contrib@example.org")

    def test_edition_fenetre_15_min_suppression_et_isolation(self):
        self.client.force_login(self.contrib)
        self.client.post(reverse("interaction:publier_commentaire", args=[self.article.pk]), {
            "mode": "identite",
            "contenu": "Texte initial à corriger.",
        })
        c = CommentaireArticle.objects.get(auteur=self.contrib)

        # Un autre utilisateur ne peut ni modifier ni supprimer (403)
        self.client.force_login(self.membre)
        self.assertEqual(
            self.client.post(reverse("interaction:modifier_commentaire", args=[c.pk]), {"contenu": "Piraté"}).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(reverse("interaction:supprimer_commentaire", args=[c.pk])).status_code,
            403,
        )

        # L'auteur modifie dans les 15 minutes
        self.client.force_login(self.contrib)
        r_mod = self.client.post(
            reverse("interaction:modifier_commentaire", args=[c.pk]),
            {"contenu": "Texte corrigé proprement."},
        )
        self.assertEqual(r_mod.status_code, 302)
        c.refresh_from_db()
        self.assertEqual(c.contenu, "Texte corrigé proprement.")
        self.assertTrue(c.edite)

        # Après 15 minutes, la modification est refusée
        CommentaireArticle.objects.filter(pk=c.pk).update(
            cree_le=timezone.now() - timedelta(minutes=FENETRE_EDITION_MINUTES + 5)
        )
        self.client.post(
            reverse("interaction:modifier_commentaire", args=[c.pk]),
            {"contenu": "Trop tard"},
        )
        c.refresh_from_db()
        self.assertEqual(c.contenu, "Texte corrigé proprement.")

        # Suppression autonome toujours autorisée
        r_sup = self.client.post(reverse("interaction:supprimer_commentaire", args=[c.pk]))
        self.assertEqual(r_sup.status_code, 302)
        self.assertFalse(CommentaireArticle.objects.filter(pk=c.pk).exists())

    @override_settings(COMMENTAIRES_MOTS_BLOQUES=("arnaque-totale",))
    def test_antispam_fermeture_et_limite_frequence(self):
        url_pub = reverse("interaction:publier_commentaire", args=[self.article.pk])

        # Honeypot ignoré silencieusement
        self.client.post(url_pub, {"pseudo": "Bot", "contenu": "Bonjour le bot", "site_web": "http://spam.tld"})
        self.assertEqual(CommentaireArticle.objects.count(), 0)

        # Trop de liens refusé
        self.client.post(url_pub, {
            "pseudo": "Spam",
            "contenu": "Voir https://a.tld https://b.tld et https://c.tld maintenant",
        })
        self.assertEqual(CommentaireArticle.objects.count(), 0)

        # Mot bloqué refusé
        self.client.post(url_pub, {"pseudo": "Troll", "contenu": "C'est une arnaque-totale ici"})
        self.assertEqual(CommentaireArticle.objects.count(), 0)

        # Quota IP anonyme
        for i in range(COMMENTAIRES_PAR_HEURE_IP + 1):
            self.client.post(url_pub, {"pseudo": f"Lecteur{i}", "contenu": f"Commentaire valide numéro {i}."})
        self.assertEqual(CommentaireArticle.objects.count(), COMMENTAIRES_PAR_HEURE_IP)

        # Fermeture des commentaires sur l'article
        self.ed.commentaires_fermes = True
        self.ed.save(update_fields=["commentaires_fermes"])
        self.client.force_login(self.contrib)
        self.client.post(url_pub, {"mode": "identite", "contenu": "Commentaire après fermeture."})
        self.assertEqual(CommentaireArticle.objects.count(), COMMENTAIRES_PAR_HEURE_IP)

    @patch("kaloum24_v2.interaction.views.avertir_equipe")
    def test_signalement_seuil_auto_et_moderation_edition(self, _mock_avis):
        c = CommentaireArticle.objects.create(
            article=self.article,
            mode="pseudo",
            nom_affiche="Anonyme",
            contenu="Propos douteux à examiner.",
            statut="publie",
        )
        url_sig = reverse("interaction:signaler_commentaire", args=[c.pk])
        for ip in ("10.0.0.1", "10.0.0.2", "10.0.0.3"):
            self.client.post(url_sig, REMOTE_ADDR=ip)
        c.refresh_from_db()
        self.assertEqual(c.nb_signalements, 3)
        self.assertEqual(c.statut, "en_attente")

        # Disparu de la page publique
        self.assertNotContains(self.client.get(self.article.url), "Propos douteux à examiner.")

        # Contributeur simple refusé sur /edition/commentaires/ (403)
        self.client.force_login(self.contrib)
        self.assertEqual(self.client.get(reverse("edition:commentaires")).status_code, 403)

        # Éditeur (is_staff=False) modère depuis /edition/commentaires/
        self.client.force_login(self.editeur)
        r_mod = self.client.get(reverse("edition:commentaires"))
        self.assertEqual(r_mod.status_code, 200)
        self.assertContains(r_mod, "Propos douteux à examiner.")

        self.client.post(reverse("edition:commentaires"), {"commentaire_id": str(c.pk), "decision": "retablir"})
        c.refresh_from_db()
        self.assertEqual(c.statut, "publie")

        self.client.post(reverse("edition:commentaires"), {"commentaire_id": str(c.pk), "decision": "masquer"})
        c.refresh_from_db()
        self.assertEqual(c.statut, "masque")

    def test_annuaire_et_fiche_contributeur_sans_email(self):
        CommentaireArticle.objects.create(
            article=self.article,
            auteur=self.contrib,
            mode="identite",
            nom_affiche=self.profil_contrib.nom_public,
            contenu="Analyse complémentaire sur le terrain.",
            statut="publie",
        )
        r_dir = self.client.get(reverse("liste_contributeurs"))
        self.assertEqual(r_dir.status_code, 200)
        self.assertContains(r_dir, "Fatoumata Camara")
        self.assertContains(r_dir, "Contributeur vérifié")
        self.assertNotContains(r_dir, "Sékou Touré Lecteur")  # profil privé + rôle membre
        self.assertNotContains(r_dir, "secret-contrib@example.org")

        r_fiche = self.client.get(reverse("contributeur_public", args=[self.profil_contrib.slug]))
        self.assertEqual(r_fiche.status_code, 200)
        self.assertContains(r_fiche, "Fatoumata Camara")
        self.assertContains(r_fiche, "Contributeur vérifié")
        self.assertContains(r_fiche, "Marché de Madina : nouveaux aménagements")
        self.assertContains(r_fiche, "Analyse complémentaire sur le terrain.")
        self.assertNotContains(r_fiche, "secret-contrib@example.org")
