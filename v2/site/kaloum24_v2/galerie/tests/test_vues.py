"""Page carte + galerie, données GeoJSON, contribution publique et import de la rédaction."""
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings

from kaloum24_v2.galerie.models import GaleriePage, PhotoGeo
from kaloum24_v2.galerie.tests.outils import MEDIA, photo
from kaloum24_v2.galerie.traitement import creer_photo

AJAX = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}


def formulaire(**autres):
    donnees = {"titre": "Pirogues au port", "nom_lieu": "Boulbinet, Kaloum", "credit": "Awa", "licence": "cc-by-4.0",
               "precision": "approx", "droits": "on", "mots_cles": "pêche, port, pêche", "site_web": ""}
    donnees.update(autres)
    return donnees


@override_settings(MEDIA_ROOT=MEDIA, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class GalerieTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("init_kaloum24", verbosity=0)
        call_command("init_galerie", verbosity=0)
        call_command("init_galerie", verbosity=0)  # idempotent

    def setUp(self):
        cache.clear()

    def publier(self, titre, **kw):
        p = creer_photo(photo(couleur=(len(titre) * 7 % 255, 90, 30), **kw), origine=PhotoGeo.REDACTION,
                        titre=titre, credit="Rédaction")
        p.statut = PhotoGeo.PUBLIEE
        p.save()
        return p

    def test_une_seule_page(self):
        self.assertEqual(GaleriePage.objects.count(), 1)
        self.assertEqual(GaleriePage.objects.get().url, "/galerie/")

    def test_page_vide(self):
        r = self.client.get("/galerie/")
        self.assertContains(r, "Aucune photo publiée pour l'instant")
        self.assertContains(r, "/galerie/contribuer/")

    def test_seules_les_photos_publiees_sont_visibles(self):
        visible = self.publier("Marché Madina", gps=(9.55, -13.66), date="2026:12:12 10:00:00")
        sans_position = self.publier("Cascade de la Sala")
        creer_photo(photo(couleur=(1, 2, 3)), origine=PhotoGeo.REDACTION, titre="Brouillon secret")

        r = self.client.get("/galerie/")
        self.assertContains(r, "Marché Madina")
        self.assertContains(r, "Position non renseignée")
        self.assertNotContains(r, "Brouillon secret")
        self.assertContains(r, "dont 1 sur la carte")
        self.assertContains(r, 'loading="lazy"')

        d = self.client.get("/galerie/geojson/").json()
        self.assertEqual({f["id"] for f in d["features"]}, {visible.pk, sans_position.pk})
        f = next(f for f in d["features"] if f["id"] == visible.pk)
        self.assertEqual(f["geometry"], {"type": "Point", "coordinates": [-13.66, 9.55]})
        self.assertEqual(f["properties"]["date"], "12 décembre 2026")
        self.assertTrue(f["properties"]["vignette"]["url"].endswith(".webp"))
        self.assertIsNone(next(f for f in d["features"] if f["id"] == sans_position.pk)["geometry"])

    def test_geojson_suit_les_modifications(self):
        p = self.publier("Avant", gps=(9.5, -13.6))
        self.assertEqual(self.client.get("/galerie/geojson/").json()["features"][0]["properties"]["titre"], "Avant")
        p.titre = "Après"
        p.save()
        self.assertEqual(self.client.get("/galerie/geojson/").json()["features"][0]["properties"]["titre"], "Après")
        p.statut = PhotoGeo.REJETEE
        p.save()
        self.assertEqual(self.client.get("/galerie/geojson/").json()["features"], [])

    # ---- contribution -----------------------------------------------------------
    def envoyer(self, contenu=None, ajax=True, **champs):
        fichier = SimpleUploadedFile("IMG_1.jpg", contenu or photo(gps=(9.6, -13.6)), content_type="image/jpeg")
        return self.client.post("/galerie/contribuer/", {**formulaire(**champs), "photo": fichier}, **(AJAX if ajax else {}))

    def test_formulaire_affiche(self):
        r = self.client.get("/galerie/contribuer/")
        self.assertContains(r, "Proposer une photo")
        self.assertContains(r, 'name="droits"')
        self.assertContains(r, "csrfmiddlewaretoken")

    def test_contribution_avec_position_du_navigateur(self):
        r = self.envoyer(latitude="9.6532281", longitude="-13.5768579", source_position="exif",
                         prise_le="2026-12-12T14:35:01+00:00")
        self.assertEqual(r.status_code, 200, r.content)
        data = r.json()
        self.assertTrue(data["ok"])
        p = PhotoGeo.objects.get()
        self.assertEqual((p.statut, p.origine, p.source_position), (PhotoGeo.PUBLIEE, PhotoGeo.CONTRIBUTION, "exif"))
        self.assertTrue(p.code_suivi.startswith("K24-"))
        self.assertEqual(data["code_suivi"], p.code_suivi)
        self.assertTrue(p.position_approx)
        self.assertEqual(str(p.latitude), "9.653000")
        self.assertEqual(sorted(p.tags.names()), ["port", "pêche"])
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/admin/snippets/galerie/photogeo/edit/", mail.outbox[0].body)
        # U2 : publication directe sur la carte sans validation admin préalable
        self.assertEqual(len(self.client.get("/galerie/geojson/").json()["features"]), 1)

    def test_contribution_sans_javascript_lit_les_metadonnees(self):
        r = self.envoyer(contenu=photo(gps=(9.61, -13.62)), ajax=False, precision="exacte")
        p = PhotoGeo.objects.get()
        self.assertEqual(r.status_code, 302)
        self.assertIn("envoi=ok", r["Location"])
        self.assertIn(p.code_suivi, r["Location"])
        self.assertEqual(p.source_position, PhotoGeo.SOURCE_EXIF)
        self.assertEqual(str(p.latitude), "9.610000")
        r_merci = self.client.get(r["Location"])
        self.assertContains(r_merci, "Merci")
        self.assertContains(r_merci, p.code_suivi)

    def test_refus_droits_robot_et_fichier(self):
        self.assertEqual(self.envoyer(droits="").status_code, 400)
        self.assertEqual(self.envoyer(site_web="http://spam.example").status_code, 400)
        r = self.envoyer(contenu=b"pas une image")
        self.assertEqual(r.status_code, 400)
        self.assertIn("pas une photo lisible", r.json()["message"])
        self.assertEqual(PhotoGeo.objects.count(), 0)

    def test_limite_d_envois(self):
        from kaloum24_v2.galerie import vues

        with mock.patch.object(vues, "ENVOIS_PAR_HEURE", 2):
            self.assertEqual(self.envoyer(contenu=photo(couleur=(1, 1, 1))).status_code, 200)
            self.assertEqual(self.envoyer(contenu=photo(couleur=(2, 2, 2))).status_code, 200)
            r = self.envoyer(contenu=photo(couleur=(3, 3, 3)))
            self.assertEqual(r.status_code, 429)
            self.assertIn("Trop d'envois", r.json()["message"])

    # ---- admin --------------------------------------------------------------------
    def test_admin_import_liste_et_fiche(self):
        admin = get_user_model().objects.create_superuser("chef", "chef@example.com", "x")
        self.client.force_login(admin)
        self.assertEqual(self.client.get("/admin/galerie/importer/").status_code, 200)
        fichier = SimpleUploadedFile("IMG_0316.jpg", photo(), content_type="image/jpeg")
        r = self.client.post("/admin/galerie/importer/", {
            "photo": fichier, "credit": "Rédaction Kaloum24", "licence": "kaloum24", "nom_lieu": "Conakry",
            "latitude": "9.653228", "longitude": "-13.576858", "precision_m": "3.25",
            "prise_le": "2026-12-12T14:35:01+00:00", "source_position": "exif",
        }, **AJAX)
        self.assertTrue(r.json()["ok"], r.content)
        p = PhotoGeo.objects.get()
        self.assertEqual((p.origine, p.licence, p.nom_lieu, p.position_approx), ("redaction", "kaloum24", "Conakry", False))
        self.assertEqual(str(p.longitude), "-13.576858")
        liste = self.client.get("/admin/snippets/galerie/photogeo/")
        self.assertContains(liste, "Photo n°")
        fiche = self.client.get(f"/admin/snippets/galerie/photogeo/edit/{p.pk}/")
        self.assertContains(fiche, "leaflet-field")

    def test_import_refuse_sans_droit(self):
        lecteur = get_user_model().objects.create_user("lecteur", "l@example.com", "x")
        self.client.force_login(lecteur)
        self.assertIn(self.client.get("/admin/galerie/importer/").status_code, (302, 403))
