"""Vitrine des métiers : modèle, validation, visibilité, filtres, contact, photos, plan du site, droits."""
import io

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from PIL import Image

from kaloum24_v2.galerie.tests.outils import MEDIA, photo
from kaloum24_v2.vitrine.admin_views import ajouter_photo
from kaloum24_v2.vitrine.droits import accorder_droits
from kaloum24_v2.vitrine.formats import GRANDE, GRILLE
from kaloum24_v2.vitrine.models import (Metier, Realisation, RealisationForm, Valeur, Vitrine, VitrinesPage,
                                        numero_whatsapp)


def valeur(metier, carac, libelle):
    return Valeur.objects.get(caracteristique__metier__nom=metier, caracteristique__libelle=carac, libelle=libelle)


@override_settings(MEDIA_ROOT=MEDIA)
class VitrineTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("init_kaloum24", verbosity=0)
        call_command("init_vitrine", verbosity=0)
        call_command("init_vitrine", verbosity=0)  # idempotent
        cls.couture = Metier.objects.get(nom="Couture")
        cls.coiffure = Metier.objects.get(nom="Coiffure")

    def creer(self, nom="Atelier Test", quartier="Kipé", publiee=True, verifiee=False, contact=True,
              titre="Grand boubou bazin", valeurs=(), metier=None, nb_photos=1, publier_real=True):
        metier = metier or self.couture
        v = Vitrine.objects.create(nom=nom, quartier=quartier, whatsapp="621 00 00 00", telephone="621 00 00 00",
                                   consentement_contact=contact, publiee=publiee, verifiee=verifiee)
        v.metiers.add(metier)
        r = Realisation.objects.create(vitrine=v, metier=metier, titre=titre, accord_personnes=True,
                                       publiee=publier_real, prix_min=150000, prix_max=300000)
        r.valeurs.set(valeurs)
        r.save()  # ParentalManyToManyField : écrit au save()
        for i in range(nb_photos):
            ajouter_photo(r, photo(couleur=(len(titre) * 9 % 255, i * 40, 60)))
        return v, r

    # ---- modèle --------------------------------------------------------------------------
    def test_liste_de_depart_et_page(self):
        self.assertEqual(VitrinesPage.objects.get().url, "/vitrines/")
        self.assertEqual(list(Metier.objects.values_list("nom", flat=True)), ["Couture", "Coiffure", "Maquillage"])
        self.assertTrue(valeur("Couture", "Tissu", "Bazin"))

    def test_numero_whatsapp(self):
        self.assertEqual(numero_whatsapp("621 00 00 00"), "224621000000")
        self.assertEqual(numero_whatsapp("+224 621-00-00-00"), "224621000000")
        self.assertEqual(numero_whatsapp("00224621000000"), "224621000000")
        self.assertEqual(numero_whatsapp("12"), "")

    def test_formulaire_refuse_valeurs_d_un_autre_metier_et_choix_unique(self):
        v, r = self.creer()
        from wagtail.admin.panels import get_edit_handler

        Form = get_edit_handler(Realisation).get_form_class()
        self.assertTrue(issubclass(Form, RealisationForm))
        donnees = {"vitrine": v.pk, "metier": self.couture.pk, "titre": "X", "valeurs": [valeur("Coiffure", "Type", "Tresses").pk],
                   "photos-TOTAL_FORMS": "0", "photos-INITIAL_FORMS": "0", "photos-MIN_NUM_FORMS": "0", "photos-MAX_NUM_FORMS": "1000"}
        form = Form(donnees, instance=Realisation())
        self.assertFalse(form.is_valid())
        self.assertIn("autre métier", str(form.errors["valeurs"]))
        tissu = self.couture.caracteristiques.get(libelle="Tissu")
        tissu.choix_multiple = False
        tissu.save()
        donnees["valeurs"] = [valeur("Couture", "Tissu", "Bazin").pk, valeur("Couture", "Tissu", "Wax").pk]
        form = Form(donnees, instance=Realisation())
        self.assertFalse(form.is_valid())
        self.assertIn("une seule valeur", str(form.errors["valeurs"]))

    def test_regles_du_modele(self):
        v, r = self.creer()
        r.metier = self.coiffure
        with self.assertRaisesMessage(Exception, "pas coché"):
            r.full_clean()
        r.metier, r.accord_personnes = self.couture, False
        with self.assertRaisesMessage(Exception, "Accord des personnes"):
            r.full_clean()

    # ---- pages publiques ---------------------------------------------------------------------
    def test_accueil_vide(self):
        r = self.client.get("/vitrines/")
        self.assertContains(r, "Aucune réalisation publiée")
        self.assertContains(r, "bientôt")

    def test_seul_le_contenu_publie_et_illustre_est_visible(self):
        visible = self.creer(titre="Robe wax")[1]
        self.creer(nom="Cachée", titre="Vitrine non publiée", publiee=False)
        self.creer(nom="Brouillon", titre="Réalisation brouillon", publier_real=False)
        self.creer(nom="Sans photo", titre="Réalisation sans photo", nb_photos=0)
        page = self.client.get("/vitrines/")
        self.assertContains(page, "Robe wax")
        for cache in ("Vitrine non publiée", "Réalisation brouillon", "Réalisation sans photo"):
            self.assertNotContains(page, cache)
        self.assertContains(page, 'href="/vitrines/couture/"')
        self.assertEqual(self.client.get("/vitrines/pro/cachee/").status_code, 404)
        brouillon = Realisation.objects.get(titre="Réalisation brouillon")
        self.assertEqual(self.client.get(f"/vitrines/realisation/{brouillon.pk}/").status_code, 404)
        self.assertEqual(self.client.get(f"/vitrines/realisation/{visible.pk}/").status_code, 200)

    def test_filtres_et_recherche(self):
        bazin, wax, femme = (valeur("Couture", "Tissu", "Bazin"), valeur("Couture", "Tissu", "Wax"),
                             valeur("Couture", "Pour", "Femme"))
        self.creer(nom="A", quartier="Kipé", titre="Boubou bazin femme", valeurs=[bazin, femme], verifiee=True)
        self.creer(nom="B", quartier="Madina", titre="Complet wax", valeurs=[wax])
        self.creer(nom="C", quartier="Madina", titre="Tresses fines", metier=self.coiffure)
        url = "/vitrines/couture/"
        self.assertContains(self.client.get(url), "2 réalisations")
        r = self.client.get(url, {"v": [bazin.pk, wax.pk]})  # OU dans une caractéristique
        self.assertContains(r, "2 réalisations")
        r = self.client.get(url, {"v": [wax.pk, femme.pk]})  # ET entre caractéristiques
        self.assertContains(r, "0 réalisation")
        r = self.client.get(url, {"quartier": "madina"})
        self.assertContains(r, "Complet wax")
        self.assertNotContains(r, "Boubou bazin femme")
        r = self.client.get(url, {"verifiees": "1"})
        self.assertContains(r, "Boubou bazin femme")
        self.assertNotContains(r, "Complet wax")
        self.assertContains(r, '<link rel="canonical" href="http://localhost/vitrines/couture/">')
        self.assertContains(self.client.get("/vitrines/", {"q": "bazin"}), "Boubou bazin femme")
        self.assertNotContains(self.client.get("/vitrines/", {"q": "bazin"}), "Tresses fines")
        self.assertEqual(self.client.get("/vitrines/inconnu/").status_code, 404)

    def test_contact_seulement_avec_accord(self):
        v, r = self.creer(nom="Couture Aïssatou", titre="Tenue de mariage")
        page = self.client.get(f"/vitrines/pro/{v.slug}/")
        self.assertContains(page, "https://wa.me/224621000000?text=")
        self.assertContains(page, "Écrire sur WhatsApp")
        fiche = self.client.get(f"/vitrines/realisation/{r.pk}/")
        self.assertContains(fiche, "Tenue%20de%20mariage")
        self.assertContains(fiche, "de 150\u00a0000\u00a0GNF à 300\u00a0000\u00a0GNF")
        self.assertContains(fiche, f'<link rel="canonical" href="http://localhost/vitrines/realisation/{r.pk}/">')
        self.assertRegex(fiche.content.decode(), r'og:image" content="[^"]+\.jpg"')
        v.consentement_contact = False
        v.save()
        self.assertNotContains(self.client.get(f"/vitrines/pro/{v.slug}/"), "wa.me")
        self.assertNotContains(self.client.get(f"/vitrines/realisation/{r.pk}/"), "tel:")

    def test_plan_du_site(self):
        v, r = self.creer()
        xml = self.client.get("/sitemap.xml").content.decode()
        self.assertIn(f"/vitrines/realisation/{r.pk}/", xml)
        self.assertIn(f"/vitrines/pro/{v.slug}/", xml)
        self.assertIn("/vitrines/couture/", xml)

    # ---- photos et admin -----------------------------------------------------------------------
    def test_photo_sans_metadonnees_et_formats_prets(self):
        v, r = self.creer(nb_photos=0)
        p = ajouter_photo(r, photo(gps=(9.6, -13.6), date="2026:12:12 10:00:00"))
        self.assertTrue(p.image.file.name.endswith(".webp"))
        self.assertEqual(dict(Image.open(p.image.file.path).getexif()), {})
        self.assertEqual(set(p.image.renditions.values_list("filter_spec", flat=True)), {GRILLE, GRANDE})

    def test_admin_ajout_de_photos_et_limite(self):
        admin = get_user_model().objects.create_superuser("chef", "chef@example.com", "x")
        self.client.force_login(admin)
        v, r = self.creer(nb_photos=0)
        url = f"/admin/vitrine/realisation/{r.pk}/photos/"
        self.assertContains(self.client.get(url), "Photos de la réalisation")
        envoi = self.client.post(url, {"photo": SimpleUploadedFile("a.jpg", photo(), "image/jpeg")},
                                 HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertTrue(envoi.json()["ok"])
        self.assertEqual(r.photos.count(), 1)
        for i in range(9):
            ajouter_photo(r, photo(couleur=(i, i, i)))
        refus = self.client.post(url, {"photo": SimpleUploadedFile("b.jpg", photo(couleur=(9, 9, 9)), "image/jpeg")})
        self.assertEqual(refus.status_code, 400)
        self.assertIn("10 photos au maximum", refus.json()["message"])
        for liste in ("/admin/snippets/vitrine/vitrine/", "/admin/snippets/vitrine/realisation/",
                      f"/admin/snippets/vitrine/realisation/edit/{r.pk}/", "/admin/snippets/vitrine/caracteristique/"):
            self.assertEqual(self.client.get(liste).status_code, 200, liste)

    def test_droits_des_groupes(self):
        relecteurs = Group.objects.get_or_create(name="Relecteurs")[0]
        redacteurs = Group.objects.get_or_create(name="Rédacteurs")[0]
        relecteurs.permissions.filter(content_type__app_label="vitrine").delete()
        redacteurs.permissions.filter(content_type__app_label="vitrine").delete()
        relecteurs.permissions.clear()
        redacteurs.permissions.clear()
        accorder_droits()
        self.assertTrue(relecteurs.permissions.filter(codename="change_metier").exists())
        self.assertTrue(redacteurs.permissions.filter(codename="add_realisation").exists())
        self.assertFalse(redacteurs.permissions.filter(codename="change_metier").exists())
