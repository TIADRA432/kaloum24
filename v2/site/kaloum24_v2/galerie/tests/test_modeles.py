from decimal import Decimal

from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings

from kaloum24_v2.galerie.droits import accorder_droits
from kaloum24_v2.galerie.models import PhotoGeo, lire_position
from kaloum24_v2.galerie.tests.outils import MEDIA, photo
from kaloum24_v2.galerie.traitement import creer_photo


@override_settings(MEDIA_ROOT=MEDIA)
class PhotoGeoTests(TestCase):
    def test_lecture_du_texte_de_la_carte(self):
        self.assertEqual(lire_position("SRID=4326;POINT(-13.5768 9.6532)"), (Decimal("9.653200"), Decimal("-13.576800")))
        self.assertEqual(lire_position(""), (None, None))
        self.assertEqual(lire_position("SRID=4326;POINT(200 95)"), (None, None))

    def test_point_deplace_dans_l_admin_devient_redaction(self):
        p = creer_photo(photo(gps=(9.65, -13.57)), origine=PhotoGeo.REDACTION)
        self.assertEqual(p.source_position, PhotoGeo.SOURCE_EXIF)
        p.save()  # rien ne change : l'origine reste « EXIF »
        self.assertEqual(p.source_position, PhotoGeo.SOURCE_EXIF)
        p.position = "SRID=4326;POINT(-13.6 9.7)"
        p.save()
        p.refresh_from_db()
        self.assertEqual(p.source_position, PhotoGeo.SOURCE_REDACTION)
        self.assertEqual(p.latitude, Decimal("9.700000"))
        p.position = ""
        p.save()
        self.assertFalse(p.a_position)
        self.assertEqual(p.source_position, "")

    def test_publier_exige_titre_et_credit(self):
        p = creer_photo(photo(), origine=PhotoGeo.REDACTION)
        p.statut = PhotoGeo.PUBLIEE
        with self.assertRaises(ValidationError) as e:
            p.full_clean()
        self.assertIn("titre", e.exception.message_dict)
        p.titre, p.credit = "Pirogues à Boulbinet", "Rédaction"
        p.full_clean()


class DroitsTests(TestCase):
    def test_droits_accordes_une_seule_fois(self):
        relecteurs = Group.objects.create(name="Relecteurs")
        redacteurs = Group.objects.create(name="Rédacteurs")
        accorder_droits()
        self.assertEqual(sorted(relecteurs.permissions.values_list("codename", flat=True)),
                         ["add_photogeo", "change_photogeo", "delete_photogeo", "view_photogeo"])
        self.assertNotIn("delete_photogeo", redacteurs.permissions.values_list("codename", flat=True))
        relecteurs.permissions.remove(relecteurs.permissions.get(codename="delete_photogeo"))
        accorder_droits()  # un réglage d'administrateur n'est pas écrasé
        self.assertFalse(relecteurs.permissions.filter(codename="delete_photogeo").exists())

    def test_premier_migrate_permissions_pas_encore_creees(self):
        from django.contrib.auth.models import Permission

        Permission.objects.filter(content_type__app_label="galerie").delete()
        relecteurs = Group.objects.create(name="Relecteurs")
        accorder_droits()
        self.assertEqual(relecteurs.permissions.filter(content_type__app_label="galerie").count(), 4)
