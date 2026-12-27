"""Tests complets du CMS frontend /edition/ (U3)."""
import io
import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from kaloum24_v2.audience.collecte import chemin_valide
from kaloum24_v2.compte.models import ProfilMembre
from kaloum24_v2.home.models import HomePage
from kaloum24_v2.news.models import ArticlePage, NewsListingPage
from kaloum24_v2.utils.models import ArticleTopic

from .models import ArticleEditorial, HistoriqueEditorial, SignalementArticle


def _image_jpeg(nom="photo.jpg", taille=(600, 400), couleur=(40, 90, 140)):
    buf = io.BytesIO()
    Image.new("RGB", taille, couleur).save(buf, format="JPEG", quality=85)
    return SimpleUploadedFile(nom, buf.getvalue(), content_type="image/jpeg")


def _creer_compte(username, email, nom_public, role="membre", email_verifie=True):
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
        role=role,
        email_verifie=email_verifie,
        email_verifie_le=timezone.now() if email_verifie else None,
        profil_public=True,
    )
    return user, profil


class EditionU3Tests(TestCase):
    def setUp(self):
        cache.clear()
        accueil = HomePage.objects.first()
        self.listing = NewsListingPage.objects.first()
        if not self.listing:
            self.listing = NewsListingPage(title="Actualités", slug="actualites", introduction="Actus")
            accueil.add_child(instance=self.listing)
            self.listing.save_revision().publish()
        self.rubrique, _ = ArticleTopic.objects.get_or_create(slug="societe", defaults={"title": "Société"})

        self.membre, self.profil_membre = _creer_compte("u_membre", "membre@example.org", "Moussa Membre", "membre")
        self.contrib_a, self.profil_a = _creer_compte("u_contrib_a", "a@example.org", "Aïssatou Barry", "contributeur")
        self.contrib_b, self.profil_b = _creer_compte("u_contrib_b", "b@example.org", "Ibrahima Diallo", "contributeur")
        self.contrib_non_verifie, _ = _creer_compte(
            "u_nonverif", "nv@example.org", "Non Vérifié", "contributeur", email_verifie=False
        )
        self.editeur, self.profil_ed = _creer_compte("u_editeur", "ed@example.org", "Mamadou Éditeur", "editeur")

    def test_controle_acces_et_isolation_admin(self):
        # Anonyme redirigé vers /compte/connexion/
        r = self.client.get(reverse("edition:tableau_bord"))
        self.assertEqual(r.status_code, 302)
        self.assertIn("/compte/connexion/", r["Location"])

        # Membre simple refusé (403)
        self.client.force_login(self.membre)
        r = self.client.get(reverse("edition:tableau_bord"))
        self.assertEqual(r.status_code, 403)
        self.assertContains(r, "/compte/", status_code=403)

        # Contributeur non vérifié refusé (403)
        self.client.force_login(self.contrib_non_verifie)
        self.assertEqual(self.client.get(reverse("edition:tableau_bord")).status_code, 403)

        # Contributeur vérifié : accès /edition/ OK, mais bloqué sur /admin/ et /django-admin/
        self.client.force_login(self.contrib_a)
        r = self.client.get(reverse("edition:tableau_bord"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Espace éditorial")
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        self.assertEqual(self.client.get("/django-admin/").status_code, 302)

        # Rubriques & signalements réservés aux éditeurs
        self.assertEqual(self.client.get(reverse("edition:rubriques")).status_code, 403)
        self.assertEqual(self.client.get(reverse("edition:signalements")).status_code, 403)

        # Éditeur (is_staff=False) accède aux rubriques et signalements, jamais à /admin/
        self.client.force_login(self.editeur)
        self.assertEqual(self.client.get(reverse("edition:rubriques")).status_code, 200)
        self.assertEqual(self.client.get(reverse("edition:signalements")).status_code, 200)
        self.assertEqual(self.client.get("/admin/").status_code, 302)

    @patch("kaloum24_v2.edition.views.avertir_equipe")
    def test_cycle_complet_brouillon_apercu_publication_directe_historique_et_isolation_objet(self, mock_avis):
        self.client.force_login(self.contrib_a)

        blocs = [
            {"type": "paragraph", "text": "Premier paragraphe avec <script>alert(1)</script> échappé."},
            {"type": "subheading", "text": "Un point sur le terrain"},
            {"type": "quote", "quote": "Nous voulons une information fiable.", "attribution": "Habitante de Kaloum"},
            {"type": "box", "title": "À retenir", "text": "Chiffres vérifiés à Conakry."},
        ]
        # 1. Enregistrement en brouillon avec upload d'image principale
        r = self.client.post(reverse("edition:nouvel_article"), {
            "titre": "Rentrée scolaire à Conakry : état des lieux",
            "topic_id": str(self.rubrique.pk),
            "dateline": "Conakry",
            "langue": "fr",
            "etiquettes": "éducation, Conakry, école",
            "introduction": "Les établissements publics préparent la rentrée.",
            "blocs_json": json.dumps(blocs),
            "sources_brut": "Ministère de l'Éducation\nTémoignages parents",
            "seo_title": "Rentrée scolaire Conakry",
            "search_description": "Point complet sur la rentrée à Conakry.",
            "nouvelle_image": _image_jpeg("rentree.jpg"),
            "image_alt": "Cour d'école à Conakry",
            "image_legende": "Une école primaire à Kaloum.",
            "image_credit": "Photo Aïssatou Barry",
            "action": "brouillon",
        })
        self.assertEqual(r.status_code, 302)
        ed = ArticleEditorial.objects.select_related("article").get()
        article = ed.article
        self.assertFalse(article.live)
        self.assertEqual(ed.auteur_compte, self.contrib_a)
        self.assertIsNotNone(article.listing_image)
        self.assertEqual(article.author.title, "Aïssatou Barry")
        mock_avis.assert_not_called()

        # 2. Aperçu avant publication : accessible à l'auteur, pas au public
        r_ap = self.client.get(reverse("edition:apercu_article", args=[article.pk]))
        self.assertEqual(r_ap.status_code, 200)
        self.assertContains(r_ap, "Aperçu éditorial")
        self.assertContains(r_ap, "noindex, nofollow")
        self.assertContains(r_ap, "&lt;script&gt;alert(1)&lt;/script&gt;")
        self.assertNotContains(r_ap, "<script>alert(1)</script>")

        # 3. Un autre contributeur ne peut ni modifier, ni prévisualiser, ni dépublier cet article
        self.client.force_login(self.contrib_b)
        self.assertEqual(self.client.get(reverse("edition:editer_article", args=[article.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("edition:apercu_article", args=[article.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("edition:historique_article", args=[article.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("edition:depublier_article", args=[article.pk])).status_code, 403)

        # 4. Publication directe par l'auteur (sans validation admin)
        self.client.force_login(self.contrib_a)
        r_pub = self.client.post(reverse("edition:editer_article", args=[article.pk]), {
            "titre": "Rentrée scolaire à Conakry : état des lieux complet",
            "topic_id": str(self.rubrique.pk),
            "dateline": "Conakry",
            "langue": "fr",
            "etiquettes": "éducation, Conakry",
            "introduction": "Les établissements publics préparent la rentrée.",
            "blocs_json": json.dumps(blocs),
            "sources_brut": "Ministère de l'Éducation",
            "image_principale_id": str(ed.image_principale_id),
            "image_alt": "Cour d'école à Conakry",
            "action": "publier",
        })
        self.assertEqual(r_pub.status_code, 302)
        article.refresh_from_db()
        self.assertTrue(article.live)
        mock_avis.assert_called_once()

        # Visible publiquement sur l'URL de l'article, sur /actualites/ et sur /compte/membres/<slug>/
        self.client.logout()
        r_live = self.client.get(article.url)
        self.assertEqual(r_live.status_code, 200)
        self.assertContains(r_live, "Rentrée scolaire à Conakry : état des lieux complet")
        self.assertContains(r_live, "Un point sur le terrain")
        self.assertContains(r_live, "Signaler un contenu abusif")

        r_liste = self.client.get(self.listing.url)
        self.assertEqual(r_liste.status_code, 200)
        self.assertContains(r_liste, "Rentrée scolaire à Conakry : état des lieux complet")

        r_profil = self.client.get(reverse("compte:profil_public", args=[self.profil_a.slug]))
        self.assertEqual(r_profil.status_code, 200)
        self.assertContains(r_profil, "Rentrée scolaire à Conakry : état des lieux complet")

        # 5. Historique tracé & dépublication autonome
        self.client.force_login(self.contrib_a)
        r_hist = self.client.get(reverse("edition:historique_article", args=[article.pk]))
        self.assertEqual(r_hist.status_code, 200)
        actions = list(HistoriqueEditorial.objects.filter(article=article).values_list("action", flat=True))
        self.assertIn("creation", actions)
        self.assertIn("modification", actions)
        self.assertIn("publication", actions)

        r_depub = self.client.post(reverse("edition:depublier_article", args=[article.pk]))
        self.assertEqual(r_depub.status_code, 302)
        article.refresh_from_db()
        self.assertFalse(article.live)
        self.assertTrue(HistoriqueEditorial.objects.filter(article=article, action="depublication").exists())

    def test_mediatheque_isolation_et_validation(self):
        self.client.force_login(self.contrib_a)
        # Fichier invalide refusé
        mauvais = SimpleUploadedFile("test.txt", b"pas une image", content_type="text/plain")
        r_bad = self.client.post(reverse("edition:mediatheque"), {"titre": "Bad", "image": mauvais})
        self.assertEqual(r_bad.status_code, 400)

        # Upload valide
        r_ok = self.client.post(reverse("edition:mediatheque"), {
            "titre": "Port de Conakry",
            "image": _image_jpeg("port.jpg"),
        })
        self.assertEqual(r_ok.status_code, 302)
        r_list = self.client.get(reverse("edition:mediatheque"))
        self.assertContains(r_list, "Port de Conakry")

        # Un autre contributeur ne voit pas les médias du premier
        self.client.force_login(self.contrib_b)
        r_b = self.client.get(reverse("edition:mediatheque"))
        self.assertNotContains(r_b, "Port de Conakry")

    @patch("kaloum24_v2.edition.views.avertir_equipe")
    def test_editeur_rubriques_signalement_et_retrait_posteriori(self, _mock_avis):
        # L'éditeur crée une rubrique hors /admin/
        self.client.force_login(self.editeur)
        r_rub = self.client.post(reverse("edition:rubriques"), {"title": "Culture guinéenne"})
        self.assertEqual(r_rub.status_code, 302)
        rub = ArticleTopic.objects.get(title="Culture guinéenne")

        # Le contributeur publie un article dans cette rubrique
        self.client.force_login(self.contrib_a)
        self.client.post(reverse("edition:nouvel_article"), {
            "titre": "Festival de musique à Kindia",
            "topic_id": str(rub.pk),
            "corps_simple": "Un texte complet sans JavaScript pour le repli progressif.",
            "action": "publier",
        })
        article = ArticlePage.objects.get(title="Festival de musique à Kindia")
        self.assertTrue(article.live)

        # Un lecteur anonyme signale l'article (1 fois/IP/24h)
        self.client.logout()
        r_sig = self.client.post(reverse("edition:signaler_article", args=[article.pk]), {
            "motif": "erreur",
            "details": "Date inexacte dans le premier paragraphe.",
        })
        self.assertEqual(r_sig.status_code, 302)
        self.assertEqual(SignalementArticle.objects.filter(article=article, statut="ouvert").count(), 1)
        # Doublon même IP ignoré
        self.client.post(reverse("edition:signaler_article", args=[article.pk]), {"motif": "spam"})
        self.assertEqual(SignalementArticle.objects.filter(article=article).count(), 1)

        # L'éditeur examine et dépublie l'article depuis /edition/signalements/
        sig = SignalementArticle.objects.get(article=article)
        self.client.force_login(self.editeur)
        r_traite = self.client.post(reverse("edition:signalements"), {
            "signalement_id": str(sig.pk),
            "decision": "retirer",
        })
        self.assertEqual(r_traite.status_code, 302)
        article.refresh_from_db()
        sig.refresh_from_db()
        self.assertFalse(article.live)
        self.assertEqual(sig.statut, "traite")
        self.assertEqual(sig.traite_par, self.editeur)
        self.assertTrue(HistoriqueEditorial.objects.filter(article=article, action="retrait_signalement").exists())

    def test_exclusions_sw_et_audience(self):
        r_sw = self.client.get(reverse("sw"))
        self.assertEqual(r_sw.status_code, 200)
        self.assertContains(r_sw, r"\/edition\/")
        self.assertEqual(chemin_valide("/edition/"), "")
        self.assertEqual(chemin_valide("/edition/articles/nouveau/"), "")
