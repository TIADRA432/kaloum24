"""Tests du Sprint P4 — Signalements citoyens sur carte (kaloum24_v2.terrain)."""
from datetime import timedelta
from decimal import Decimal
import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from kaloum24_v2.compte.models import ProfilMembre

from .models import DUREES_HEURES, SignalementTerrain


class TerrainTests(TestCase):
    def setUp(self):
        cache.clear()

    def _creer_signalement(self, **kwargs):
        data = {
            "categorie": "carburant",
            "sous_etat": "file_attente",
            "zone": "kaloum",
            "repere": "Rond-point du port",
            "details": "File importante en fin de matinée.",
            "latitude": Decimal("9.5094"),
            "longitude": Decimal("-13.7126"),
            "ip_hash": "ip-initiale",
        }
        data.update(kwargs)
        return SignalementTerrain.objects.create(**data)

    def _donnees_form(self, **kwargs):
        data = {
            "categorie": "carburant",
            "sous_etat": "file_attente",
            "zone": "kaloum",
            "repere": "Station près du rond-point",
            "details": "Environ 15 voitures en attente.",
            "latitude": "",
            "longitude": "",
            "accord_charte": "1",
        }
        data.update(kwargs)
        return data

    def _creer_membre(self, username, email, role="membre", is_staff=False):
        User = get_user_model()
        user = User.objects.create_user(
            username=username,
            email=email,
            password="MotDePasseTresRobuste2026!",
            is_staff=is_staff,
            is_superuser=False,
        )
        ProfilMembre.objects.create(
            user=user,
            nom_public=f"Profil {username}",
            role=role,
            email_verifie=True,
            email_verifie_le=timezone.now(),
        )
        return user

    # 1. Durée de vie, arrondi et expiration automatique
    def test_durees_de_vie_et_arrondi_coordonnees(self):
        attendus = {
            "circulation": ("embouteillage", 3),
            "carburant": ("file_attente", 4),
            "electricite": ("coupure", 8),
            "eau": ("coupure_eau", 12),
        }
        for cat, (sous, heures) in attendus.items():
            sig = self._creer_signalement(
                categorie=cat,
                sous_etat=sous,
                latitude=Decimal("9.537891"),
                longitude=Decimal("-13.678412"),
            )
            delta_h = (sig.expire_le - sig.cree_le).total_seconds() / 3600
            self.assertAlmostEqual(delta_h, heures, delta=0.05)
            self.assertEqual(heures, DUREES_HEURES[cat])
            self.assertEqual(sig.latitude, Decimal("9.538"))
            self.assertEqual(sig.longitude, Decimal("-13.678"))
            self.assertTrue(sig.code_suivi.startswith("K24-"))

    def test_expiration_exclut_carte_geojson_et_actions(self):
        actif = self._creer_signalement(repere="Carrefour actif")
        expire = self._creer_signalement(repere="Carrefour expiré")
        SignalementTerrain.objects.filter(pk=expire.pk).update(
            expire_le=timezone.now() - timedelta(minutes=1)
        )
        expire.refresh_from_db()

        self.assertTrue(expire.est_expire)
        self.assertFalse(expire.est_visible_public)
        self.assertEqual(
            list(SignalementTerrain.objects.visibles_en_cours().values_list("pk", flat=True)),
            [actif.pk],
        )

        r_carte = self.client.get(reverse("terrain:carte"))
        self.assertEqual(r_carte.status_code, 200)
        self.assertContains(r_carte, "Carrefour actif")
        self.assertNotContains(r_carte, "Carrefour expiré")

        r_geo = self.client.get(reverse("terrain:geojson"))
        payload = json.loads(r_geo.content)
        self.assertEqual(len(payload["features"]), 1)
        self.assertEqual(payload["features"][0]["id"], actif.pk)

        r_act = self.client.post(
            reverse("terrain:action", args=[expire.pk]),
            {"action": "confirmer"},
            REMOTE_ADDR="10.0.0.5",
        )
        self.assertEqual(r_act.status_code, 302)
        expire.refresh_from_db()
        self.assertEqual(expire.nb_confirmations, 1)

    # 2. Formulaire /terrain/signaler/ & garde-fous
    def test_formulaire_valide_zone_et_coordonnees_guinee(self):
        r1 = self.client.post(reverse("terrain:signaler"), self._donnees_form(), REMOTE_ADDR="10.0.1.1")
        self.assertEqual(r1.status_code, 302)
        sig1 = SignalementTerrain.objects.get()
        self.assertIn(f"?ajoute={sig1.code_suivi}", r1["Location"])
        self.assertEqual(sig1.latitude, Decimal("9.509"))
        self.assertEqual(sig1.longitude, Decimal("-13.712"))

        r_suivi = self.client.get(r1["Location"])
        self.assertEqual(r_suivi.status_code, 200)
        self.assertContains(r_suivi, sig1.code_suivi)
        self.assertContains(r_suivi, "Station près du rond-point")

        r2 = self.client.post(
            reverse("terrain:signaler"),
            self._donnees_form(
                zone="ratoma",
                repere="Kipé Centre Émetteur",
                latitude="9.61289",
                longitude="-13.63541",
            ),
            REMOTE_ADDR="10.0.1.2",
        )
        self.assertEqual(r2.status_code, 302)
        sig2 = SignalementTerrain.objects.get(repere="Kipé Centre Émetteur")
        self.assertEqual(sig2.latitude, Decimal("9.613"))
        self.assertEqual(sig2.longitude, Decimal("-13.635"))

    def test_garde_fous_formulaire_refusent_entrees_invalides(self):
        cas = [
            {"categorie": "politique", "sous_etat": "file_attente"},
            {"categorie": "carburant", "sous_etat": "coupure"},  # incompatible
            {"accord_charte": ""},
            {"repere": "ab"},
            {"repere": "Voir https://spam.example/x"},
            {"details": "Plus d'info sur www.spam.example"},
            {"latitude": "48.8566", "longitude": "2.3522"},  # Paris (hors Guinée)
            {"latitude": "nan", "longitude": "-13.6"},
        ]
        for mod in cas:
            data = self._donnees_form(**mod)
            if "accord_charte" in mod and not mod["accord_charte"]:
                data.pop("accord_charte")
            r = self.client.post(reverse("terrain:signaler"), data, REMOTE_ADDR="10.0.2.1")
            self.assertEqual(r.status_code, 400, f"Échec pour {mod}")
        self.assertEqual(SignalementTerrain.objects.count(), 0)

    def test_pot_de_miel_et_quota_ip(self):
        r_hp = self.client.post(
            reverse("terrain:signaler"),
            self._donnees_form(site_web="https://bot.example"),
            REMOTE_ADDR="10.0.3.1",
        )
        self.assertEqual(r_hp.status_code, 302)
        self.assertEqual(r_hp["Location"], "/")
        self.assertEqual(SignalementTerrain.objects.count(), 0)

        for i in range(5):
            r = self.client.post(
                reverse("terrain:signaler"),
                self._donnees_form(repere=f"Carrefour test {i}"),
                REMOTE_ADDR="10.0.3.9",
            )
            self.assertEqual(r.status_code, 302)

        r_6 = self.client.post(
            reverse("terrain:signaler"),
            self._donnees_form(repere="Carrefour bloqué"),
            REMOTE_ADDR="10.0.3.9",
        )
        self.assertEqual(r_6.status_code, 429)
        self.assertEqual(SignalementTerrain.objects.count(), 5)

    # 3. Recoupement, résolution et auto-masquage abus
    def test_recoupement_dedup_et_auto_resolution(self):
        sig = self._creer_signalement(repere="Pont du 8 Novembre")
        url_act = reverse("terrain:action", args=[sig.pk])

        self.client.post(url_act, {"action": "confirmer"}, REMOTE_ADDR="10.1.0.1")
        sig.refresh_from_db()
        self.assertEqual(sig.nb_confirmations, 2)
        self.assertTrue(sig.est_recoupe)

        r_carte = self.client.get(reverse("terrain:carte"))
        self.assertContains(r_carte, "Recoupé (2 témoins)")

        # Double vote même IP ignoré
        self.client.post(url_act, {"action": "confirmer"}, REMOTE_ADDR="10.1.0.1")
        sig.refresh_from_db()
        self.assertEqual(sig.nb_confirmations, 2)

        # 3 résolutions par 3 IP distinctes -> statut resolu
        for ip in ("10.2.0.1", "10.2.0.2", "10.2.0.3"):
            self.client.post(url_act, {"action": "resolu"}, REMOTE_ADDR=ip)
        sig.refresh_from_db()
        self.assertEqual(sig.statut, "resolu")
        self.assertEqual(SignalementTerrain.objects.visibles_en_cours().count(), 0)

    def test_trois_abus_masquent_et_alertent_equipe(self):
        sig = self._creer_signalement(repere="Carrefour rumeur")
        url_act = reverse("terrain:action", args=[sig.pk])

        with patch("kaloum24_v2.terrain.views.avertir_equipe") as mock_avis:
            for ip in ("10.3.0.1", "10.3.0.2"):
                self.client.post(url_act, {"action": "abus"}, REMOTE_ADDR=ip)
            sig.refresh_from_db()
            self.assertEqual(sig.statut, "actif")
            mock_avis.assert_not_called()

            self.client.post(url_act, {"action": "abus"}, REMOTE_ADDR="10.3.0.3")
            sig.refresh_from_db()
            self.assertEqual(sig.statut, "en_examen")
            mock_avis.assert_called_once()

        r_geo = self.client.get(reverse("terrain:geojson"))
        self.assertEqual(len(json.loads(r_geo.content)["features"]), 0)

    # 4. Export GeoJSON sans données privées
    def test_export_geojson_filtres_et_confidentialite(self):
        auteur = self._creer_membre("auteur_tr", "auteur_tr@example.org")
        self._creer_signalement(
            categorie="electricite",
            sous_etat="coupure",
            zone="labe",
            repere="Centre Labé",
            auteur=auteur,
            ip_hash="secret-hash-xyz",
            note_moderation="note-interne-confidentielle",
        )
        self._creer_signalement(
            categorie="eau",
            sous_etat="coupure_eau",
            zone="ratoma",
            repere="Secteur Taouyah",
        )

        r = self.client.get(reverse("terrain:geojson") + "?categorie=electricite&zone=labe")
        self.assertEqual(r.status_code, 200)
        self.assertIn("application/geo+json", r["Content-Type"])
        self.assertEqual(r["Cache-Control"], "public, max-age=60")

        brut = r.content.decode("utf-8")
        self.assertNotIn("secret-hash-xyz", brut)
        self.assertNotIn("note-interne-confidentielle", brut)
        self.assertNotIn("ip_hash", brut)
        self.assertNotIn("auteur", brut)
        self.assertNotIn("code_suivi", brut)

        data = json.loads(brut)
        self.assertEqual(data["metadata"]["total"], 1)
        self.assertEqual(len(data["features"]), 1)
        self.assertEqual(data["features"][0]["properties"]["repere"], "Centre Labé")

    # 5. Suivi anonyme /compte/suivi/<code>/
    def test_suivi_anonyme_actif_et_expire(self):
        sig = self._creer_signalement(repere="Carrefour Enco 5")
        url_suivi = reverse("compte:suivi_code", args=[sig.code_suivi])

        r_actif = self.client.get(url_suivi)
        self.assertEqual(r_actif.status_code, 200)
        self.assertContains(r_actif, "Signalement terrain")
        self.assertContains(r_actif, "Actif")
        self.assertEqual(r_actif.context["resultat"]["lien_public"], reverse("terrain:carte"))

        SignalementTerrain.objects.filter(pk=sig.pk).update(
            expire_le=timezone.now() - timedelta(minutes=5)
        )
        r_exp = self.client.get(url_suivi)
        self.assertEqual(r_exp.status_code, 200)
        self.assertContains(r_exp, "Expiré")
        self.assertEqual(r_exp.context["resultat"]["lien_public"], "")

    # 6. Cockpit éditeurs /edition/terrain/ (is_staff=False)
    def test_cockpit_edition_permissions_et_moderation(self):
        sig = self._creer_signalement(repere="Axe Madina", statut="en_examen")
        url_cockpit = reverse("edition:terrain")
        url_mod = reverse("edition:terrain_moderer", args=[sig.pk])

        # Anonyme -> 302
        self.assertEqual(self.client.get(url_cockpit).status_code, 302)

        # Membre simple -> 403
        membre = self._creer_membre("membre_tr", "membre_tr@example.org", role="membre", is_staff=False)
        self.client.force_login(membre)
        self.assertEqual(self.client.get(url_cockpit).status_code, 403)
        self.assertEqual(self.client.post(url_mod, {"action": "valider"}).status_code, 403)

        # Éditeur (is_staff=False) -> 200 & actions OK
        editeur = self._creer_membre("editeur_tr", "editeur_tr@example.org", role="editeur", is_staff=False)
        self.client.force_login(editeur)
        r_get = self.client.get(url_cockpit)
        self.assertEqual(r_get.status_code, 200)
        self.assertContains(r_get, "Axe Madina")
        self.assertContains(r_get, "En examen (1)")

        for action, statut_attendu, note in [
            ("valider", "actif", "Vérifié par terrain"),
            ("resoudre", "resolu", "Circulation rétablie"),
            ("rejeter", "rejete", "Hors charte"),
        ]:
            r_post = self.client.post(url_mod, {"action": action, "note_moderation": note})
            self.assertEqual(r_post.status_code, 302)
            sig.refresh_from_db()
            self.assertEqual(sig.statut, statut_attendu)
            self.assertEqual(sig.note_moderation, note)

    # 7. Sitemap & Service Worker
    def test_sitemap_et_service_worker(self):
        r_sm = self.client.get("/sitemap.xml")
        self.assertEqual(r_sm.status_code, 200)
        self.assertContains(r_sm, reverse("terrain:carte"))

        r_sw = self.client.get(reverse("sw"))
        self.assertEqual(r_sw.status_code, 200)
        self.assertContains(r_sw, r"\/terrain\/signaler\/")
        self.assertContains(r_sw, r"\/terrain\/export\.geojson")
