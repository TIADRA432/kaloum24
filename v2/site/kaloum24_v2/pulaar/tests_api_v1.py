"""Tests de l'API publique ouverte Pulaar lecture seule (/api/v1/pulaar/)."""
import json

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import (
    PulaarDialect,
    PulaarDomain,
    PulaarEntry,
    PulaarEntryVariant,
    PulaarExample,
    PulaarNounClass,
    PulaarPos,
    PulaarRelation,
    PulaarRoot,
    PulaarSense,
    PulaarSource,
    PulaarTranslation,
)


class PulaarApiV1Tests(TestCase):
    def setUp(self):
        cache.clear()
        self.dial, _ = PulaarDialect.objects.get_or_create(code="fuf", defaults={"name": "Pular"})
        self.pos_n, _ = PulaarPos.objects.get_or_create(code="noun", defaults={"name_fr": "Nom"})
        self.pos_v, _ = PulaarPos.objects.get_or_create(
            code="verb", defaults={"name_fr": "Verbe", "is_verbal": True}
        )
        self.cl_dam, _ = PulaarNounClass.objects.get_or_create(dialect=self.dial, marker="ɗam")
        self.dom_eau, _ = PulaarDomain.objects.get_or_create(name="NatureApi")
        self.dom_prive, _ = PulaarDomain.objects.get_or_create(name="PriveApi")

        self.src_public = PulaarSource.objects.create(
            name="Source Domaine Public",
            method="manuel",
            license="PD",
            rights_status=PulaarSource.PUBLIC,
        )
        self.src_libre = PulaarSource.objects.create(
            name="Source Licence Libre",
            method="manuel",
            license="CC BY-SA 4.0",
            rights_status=PulaarSource.LIBRE,
        )
        self.src_accord = PulaarSource.objects.create(
            name="Source Autorisation Accordee",
            method="manuel",
            license="Permission",
            rights_status=PulaarSource.ACCORD,
        )
        self.src_verif = PulaarSource.objects.create(
            name="Source A Verifier",
            method="manuel",
            rights_status=PulaarSource.A_VERIFIER,
        )
        self.src_restreint = PulaarSource.objects.create(
            name="Source Restreinte",
            method="manuel",
            rights_status=PulaarSource.RESTREINT,
        )

        self.root_ok = PulaarRoot.objects.create(
            form="ndiy", dialect=self.dial, source=self.src_libre
        )
        self.root_prive = PulaarRoot.objects.create(
            form="priv", dialect=self.dial, source=self.src_restreint
        )

        self.e_public = PulaarEntry.objects.create(
            lemma="Ndiyam",
            dialect=self.dial,
            pos=self.pos_n,
            noun_class=self.cl_dam,
            domain=self.dom_eau,
            root=self.root_ok,
            source=self.src_public,
            status=PulaarEntry.DOCUMENTE,
        )
        PulaarSense.objects.create(entry=self.e_public, text="Ko yarde tagaande", source=self.src_public)
        PulaarSense.objects.create(entry=self.e_public, text="Sens non ouvert", source=self.src_verif)
        PulaarEntryVariant.objects.create(entry=self.e_public, form="Ndiyan", kind=PulaarEntryVariant.VARIANTE)
        PulaarExample.objects.create(entry=self.e_public, text="Mi yarii ndiyam", source=self.src_public)
        PulaarExample.objects.create(entry=self.e_public, text="Exemple restreint", source=self.src_accord)
        PulaarTranslation.objects.create(
            entry=self.e_public, language_code="fra", term="eau", source=self.src_public
        )
        PulaarTranslation.objects.create(
            entry=self.e_public, language_code="eng", term="water-private", source=self.src_verif
        )

        self.e_libre = PulaarEntry.objects.create(
            lemma="Ɗemngal",
            dialect=self.dial,
            pos=self.pos_n,
            source=self.src_libre,
            status=PulaarEntry.DOCUMENTE,
        )
        PulaarSense.objects.create(entry=self.e_libre, text="Ko neɗɗo haalirta", source=self.src_libre)
        self.e_libre.status = PulaarEntry.VALIDE
        self.e_libre.save()

        self.e_accord = PulaarEntry.objects.create(
            lemma="MotAccord", dialect=self.dial, pos=self.pos_n, source=self.src_accord
        )
        self.e_verif = PulaarEntry.objects.create(
            lemma="MotAVerifier", dialect=self.dial, pos=self.pos_n, source=self.src_verif
        )
        self.e_restreint = PulaarEntry.objects.create(
            lemma="MotRestreint",
            dialect=self.dial,
            pos=self.pos_n,
            domain=self.dom_prive,
            root=self.root_prive,
            source=self.src_restreint,
        )
        self.e_draft = PulaarEntry.objects.create(
            lemma="MotBrouillon",
            dialect=self.dial,
            pos=self.pos_v,
            source=self.src_libre,
            status=PulaarEntry.BROUILLON,
        )

        # Relations : une ouverte, une vers restreint
        PulaarRelation.objects.create(entry=self.e_public, kind=PulaarRelation.VOIR, target=self.e_libre)
        PulaarRelation.objects.create(entry=self.e_public, kind=PulaarRelation.VOIR, target=self.e_restreint)

        # Renvois
        self.e_renvoi_ok = PulaarEntry.objects.create(
            lemma="NdiyamRenvoi",
            dialect=self.dial,
            pos=self.pos_n,
            source=self.src_public,
            status=PulaarEntry.RENVOI,
            redirect_to=self.e_public,
        )
        self.e_renvoi_priv = PulaarEntry.objects.create(
            lemma="RenvoiVersPrive",
            dialect=self.dial,
            pos=self.pos_n,
            source=self.src_public,
            status=PulaarEntry.RENVOI,
            redirect_to=self.e_restreint,
        )

    def test_etancheite_droits_y_compris_pour_admin(self):
        User = get_user_model()
        admin = User.objects.create_superuser("adm_api", "adm@example.org", "MotDePasseRobuste2026!")
        self.client.force_login(admin)

        r_idx = self.client.get(reverse("pulaar_api_index"))
        self.assertEqual(r_idx.status_code, 200)
        idx = json.loads(r_idx.content)
        self.assertEqual(idx["statistiques"]["entrees"], 2)
        self.assertEqual(idx["statistiques"]["sources"], 2)
        self.assertEqual(idx["statistiques"]["domaines"], 1)
        self.assertEqual(idx["statistiques"]["racines"], 1)

        r_list = self.client.get(reverse("pulaar_api_termes"))
        data = json.loads(r_list.content)
        lemmes = {x["lemma"] for x in data["results"]}
        self.assertEqual(lemmes, {"Ndiyam", "Ɗemngal"})

        for prive in (self.e_accord, self.e_verif, self.e_restreint, self.e_draft):
            r = self.client.get(reverse("pulaar_api_terme_detail", args=[prive.slug]))
            self.assertEqual(r.status_code, 404, prive.lemma)

        r_src = json.loads(self.client.get(reverse("pulaar_api_sources")).content)
        self.assertEqual(
            {s["rights_status"] for s in r_src["results"]},
            {PulaarSource.PUBLIC, PulaarSource.LIBRE},
        )
        r_dom = json.loads(self.client.get(reverse("pulaar_api_domaines")).content)
        self.assertEqual({d["name"] for d in r_dom["results"]}, {"NatureApi"})
        r_rac = json.loads(self.client.get(reverse("pulaar_api_racines")).content)
        self.assertEqual({rt["form"] for rt in r_rac["results"]}, {"ndiy"})

    def test_filtrage_sous_elements_mixtes_sur_fiche_ouverte(self):
        r = self.client.get(reverse("pulaar_api_terme_detail", args=[self.e_public.slug]))
        self.assertEqual(r.status_code, 200)
        terme = json.loads(r.content)["terme"]

        self.assertEqual([s["text"] for s in terme["senses"]], ["Ko yarde tagaande"])
        self.assertEqual([ex["text"] for ex in terme["examples"]], ["Mi yarii ndiyam"])
        self.assertEqual([tr["term"] for tr in terme["translations"]], ["eau"])
        self.assertEqual([rel["target_lemma"] for rel in terme["relations"]], ["Ɗemngal"])

    def test_renvois_301_ouvert_et_404_prive(self):
        r_ok = self.client.get(reverse("pulaar_api_terme_detail", args=[self.e_renvoi_ok.slug]))
        self.assertEqual(r_ok.status_code, 301)
        self.assertEqual(r_ok["Location"], reverse("pulaar_api_terme_detail", args=[self.e_public.slug]))

        r_priv = self.client.get(reverse("pulaar_api_terme_detail", args=[self.e_renvoi_priv.slug]))
        self.assertEqual(r_priv.status_code, 404)

    def test_recherche_classement_filtres_et_pagination(self):
        r_var = json.loads(self.client.get(reverse("pulaar_api_termes") + "?q=ndiyan").content)
        self.assertEqual(r_var["count"], 1)
        self.assertEqual(r_var["results"][0]["lemma"], "Ndiyam")
        self.assertIn("match_reason", r_var["results"][0])

        # Tolérance clavier d -> ɗ
        r_clavier = json.loads(self.client.get(reverse("pulaar_api_termes") + "?q=demngal").content)
        self.assertEqual(r_clavier["results"][0]["lemma"], "Ɗemngal")

        # Portée lemme exclut une traduction française
        r_trad_tout = json.loads(self.client.get(reverse("pulaar_api_termes") + "?q=eau&portee=tout").content)
        self.assertEqual(r_trad_tout["count"], 1)
        r_trad_lemme = json.loads(self.client.get(reverse("pulaar_api_termes") + "?q=eau&portee=lemme").content)
        self.assertEqual(r_trad_lemme["count"], 0)

        # Filtres combinés
        r_f = json.loads(
            self.client.get(
                reverse("pulaar_api_termes")
                + f"?dialecte=fuf&pos=noun&classe=ɗam&domaine={self.dom_eau.slug}&racine={self.root_ok.pk}&source={self.src_public.pk}&statut=documented"
            ).content
        )
        self.assertEqual(r_f["count"], 1)

        r_lim = json.loads(self.client.get(reverse("pulaar_api_termes") + "?limit=500&offset=0").content)
        self.assertEqual(r_lim["limit"], 100)

    def test_entetes_cors_cache_et_attribution(self):
        for url in [
            reverse("pulaar_api_index"),
            reverse("pulaar_api_termes"),
            reverse("pulaar_api_terme_detail", args=[self.e_public.slug]),
            reverse("pulaar_api_sources"),
            reverse("pulaar_api_domaines"),
            reverse("pulaar_api_racines"),
        ]:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
            self.assertEqual(r["Cache-Control"], "public, max-age=300", url)
            self.assertEqual(r["Access-Control-Allow-Origin"], "*", url)
            self.assertEqual(r["X-API-Version"], "1.0", url)
            data = json.loads(r.content)
            self.assertIn("attribution", data, url)
            self.assertEqual(data["attribution"]["licences_autorisees"], ["public_domain", "open_license"])

    @override_settings(API_PULAAR_LIMITE_PAR_MIN=3)
    def test_rate_limiting_par_ip(self):
        url = reverse("pulaar_api_termes")
        for i in range(3):
            r = self.client.get(url, REMOTE_ADDR="10.9.0.1")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r["X-RateLimit-Limit"], "3")
            self.assertEqual(r["X-RateLimit-Remaining"], str(2 - i))

        r4 = self.client.get(url, REMOTE_ADDR="10.9.0.1")
        self.assertEqual(r4.status_code, 429)
        self.assertEqual(r4["Retry-After"], "60")
        self.assertEqual(r4["X-RateLimit-Remaining"], "0")
        self.assertEqual(r4["Access-Control-Allow-Origin"], "*")
