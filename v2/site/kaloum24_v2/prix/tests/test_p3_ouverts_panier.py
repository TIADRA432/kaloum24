"""Tests complets de P3 — Données ouvertes (CSV/JSON), bloc Graphique de prix et brouillon Panier de la ménagère."""
from datetime import date
from decimal import Decimal
import json

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from kaloum24_v2.compte.models import ProfilMembre
from kaloum24_v2.edition.models import ArticleEditorial, HistoriqueEditorial
from kaloum24_v2.home.models import HomePage
from kaloum24_v2.news.models import ArticlePage, NewsListingPage
from kaloum24_v2.prix.models import Lieu, Observation, Produit, ReleveCitoyen
from kaloum24_v2.utils.models import ArticleTopic


def _creer_compte(username, email, nom_public, role="contributeur"):
    User = get_user_model()
    user = User.objects.create_user(
        username=username,
        email=email,
        password="MotDePasseTresRobuste2026!",
        is_staff=False,
        is_superuser=False,
        is_active=True,
    )
    ProfilMembre.objects.create(
        user=user,
        nom_public=nom_public,
        role=role,
        email_verifie=True,
        email_verifie_le=timezone.now(),
        profil_public=True,
    )
    return user


class PrixP3Tests(TestCase):
    def setUp(self):
        cache.clear()
        accueil = HomePage.objects.first()
        self.listing = NewsListingPage.objects.first()
        if not self.listing:
            self.listing = NewsListingPage(title="Actualités", slug="actualites-p3", introduction="Actus")
            accueil.add_child(instance=self.listing)
            self.listing.save_revision().publish()
        self.rubrique, _ = ArticleTopic.objects.get_or_create(slug="economie", defaults={"title": "Économie"})

        self.riz = Produit.objects.create(code="rice_p3", nom="Riz étuvé", unite="kg", ordre=1)
        self.huile = Produit.objects.create(code="oil_p3", nom="=Huile formule", unite="litre", ordre=2)
        self.madina = Lieu.objects.create(nom="Madina", region="Conakry")
        Observation.objects.create(produit=self.riz, lieu=self.madina, date=date(2026, 10, 1), prix=Decimal("10000"))
        Observation.objects.create(produit=self.riz, lieu=self.madina, date=date(2026, 11, 1), prix=Decimal("11000"))
        Observation.objects.create(produit=self.huile, lieu=self.madina, date=date(2026, 11, 1), prix=Decimal("22000"))

        # Un relevé citoyen confirmé + un relevé non confirmé (jamais exporté)
        ReleveCitoyen.objects.create(
            produit=self.riz,
            lieu=self.madina,
            date_releve=timezone.localdate(),
            prix=Decimal("11500"),
            statut="publie",
            ip_hash="secret_hash_never_exported",
        )
        ReleveCitoyen.objects.create(
            produit=self.riz,
            lieu=self.madina,
            date_releve=timezone.localdate(),
            prix=Decimal("99999"),
            statut="aberrant",
            ip_hash="other_hash",
        )

        self.contrib = _creer_compte("p3_contrib", "c3@example.org", "Aïssatou Contrib", role="contributeur")
        self.editeur = _creer_compte("p3_editeur", "e3@example.org", "Samba Éditeur", role="editeur")

    def test_exports_ouverts_json_et_csv_avec_attribution_et_securite(self):
        # JSON complet
        r_json = self.client.get(reverse("prix_export_json"))
        self.assertEqual(r_json.status_code, 200)
        data = r_json.json()
        self.assertIn("Kaloum24", data["attribution"])
        self.assertIn("CC BY-IGO", data["licence"])
        types = {d["type_source"] for d in data["donnees"]}
        self.assertEqual(types, {"officiel_pam", "citoyen_recoupe"})
        brut = r_json.content.decode("utf-8")
        self.assertNotIn("secret_hash_never_exported", brut)
        self.assertNotIn("99999", brut)

        # JSON filtré par produit
        r_filt = self.client.get(reverse("prix_export_json") + f"?produit={self.riz.pk}")
        self.assertEqual(r_filt.status_code, 200)
        self.assertTrue(all(d["produit_id"] == self.riz.pk for d in r_filt.json()["donnees"]))

        # CSV UTF-8 BOM + neutralisation injection de formules Excel
        r_csv = self.client.get(reverse("prix_export_csv"))
        self.assertEqual(r_csv.status_code, 200)
        self.assertIn("text/csv", r_csv["Content-Type"])
        texte = r_csv.content.decode("utf-8-sig")
        self.assertIn("produit_id,produit,unite", texte)
        self.assertIn("'=Huile formule", texte)
        self.assertNotIn("secret_hash_never_exported", texte)

    def test_bloc_graphique_prix_dans_article_via_edition(self):
        self.client.force_login(self.contrib)
        blocs = [
            {"type": "paragraph", "text": "Analyse du prix du riz à Conakry."},
            {"type": "price_chart", "produit_id": self.riz.pk, "titre": "Courbe du riz étuvé", "nb_mois": 12},
        ]
        r = self.client.post(reverse("edition:nouvel_article"), {
            "titre": "Les prix du riz à la loupe",
            "topic_id": str(self.rubrique.pk),
            "dateline": "Conakry",
            "blocs_json": json.dumps(blocs),
            "action": "publier",
        })
        self.assertEqual(r.status_code, 302)
        article = ArticlePage.objects.get(title="Les prix du riz à la loupe")
        self.assertTrue(article.live)

        self.client.logout()
        r_pub = self.client.get(article.url)
        self.assertEqual(r_pub.status_code, 200)
        self.assertContains(r_pub, "Courbe du riz étuvé")
        self.assertContains(r_pub, "<svg")
        self.assertContains(r_pub, "Baromètre citoyen")
        self.assertContains(r_pub, reverse("prix_produit", args=[self.riz.pk]))

    def test_generateur_brouillon_panier_menagere_humain_requis(self):
        # Refusé pour un simple contributeur
        self.client.force_login(self.contrib)
        self.assertEqual(self.client.post(reverse("edition:generer_panier")).status_code, 403)

        # Autorisé pour un éditeur (is_staff=False) : crée un BROUILLON (live=False)
        self.client.force_login(self.editeur)
        r = self.client.post(reverse("edition:generer_panier"))
        self.assertEqual(r.status_code, 302)
        ed = ArticleEditorial.objects.select_related("article").get()
        article = ed.article
        self.assertFalse(article.live)  # jamais publié automatiquement !
        self.assertIn("Panier de la ménagère", article.title)
        self.assertTrue(any(b.get("type") == "price_chart" for b in ed.blocs_json))
        self.assertTrue(HistoriqueEditorial.objects.filter(article=article, action="creation").exists())

        # L'aperçu du brouillon rend bien les chiffres et le graphique SVG
        r_ap = self.client.get(reverse("edition:apercu_article", args=[article.pk]))
        self.assertEqual(r_ap.status_code, 200)
        self.assertContains(r_ap, "Riz étuvé")
        self.assertContains(r_ap, "<svg")
