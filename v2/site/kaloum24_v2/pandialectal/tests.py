"""Suite de tests unitaires et d'intégration — Pulaar Pandialectal (`kaloum24_v2.pandialectal`)."""
from __future__ import annotations

import json
import uuid
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .core import (
    AttemptObservation,
    EngineConfig,
    FsrsCardState,
    ReviewEventRecord,
    SessionTracker,
    UserAdaptiveState,
    cle_recherche_tolerante,
    compute_performance,
    detect_probable_fatigue_or_struggle,
    detect_stable_mastery,
    evaluer_saisie_pulaar,
    has_sufficient_latency_data,
    initialize_card_with_transfer,
    normaliser_pulaar,
    replay_review_events,
    retrievability,
    review_card,
    select_next_activity,
    update_individual_indicators,
)
from .core.adaptive import CompletedUnitSessionSummary
from .models import (
    CulturalValidationStatus,
    PedagogicalLevelCode,
    PdlAnonymousTelemetryEvent,
    PdlAudioRecording,
    PdlContributor,
    PdlCulturalNode,
    PdlDocumentarySource,
    PdlFpicConsent,
    PdlLevel,
    PdlLexicalForm,
    PdlLicense,
    PdlNounClass,
    PdlPedagogicalConcept,
    PdlSpeaker,
    PdlValidationReview,
    PdlVariety,
    PdlWithdrawalTombstone,
    ValidationStatus,
)


class OrthographyAndUnicodeTests(TestCase):
    def test_nfc_and_glottal_apostrophe_preserved(self):
        # Combinaison NFD + apostrophe typographique -> NFC propre, crochets intacts
        raw = "  ko\u2019e   ɗe   e   ñalawma\u00a0moƴƴo  "
        self.assertEqual(normaliser_pulaar(raw), "ko'e ɗe e ñalawma moƴƴo")
        self.assertEqual(cle_recherche_tolerante("Ndiyam ɗam ina ɓuuɓi!"), "ndiyam dam ina buubi")

    def test_four_tier_orthography_evaluation(self):
        # 1. Exact
        r_exact = evaluer_saisie_pulaar("Ndiyam ɗam ina ɓuuɓi", "Ndiyam ɗam ina ɓuuɓi.")
        self.assertEqual(r_exact["outcome"], "EXACT")
        self.assertTrue(r_exact["is_accepted"])

        # 2. Variante orthographique documentée (acceptée sans pénalité)
        variants = [
            {
                "form": "nyalawma",
                "kind": "pre_2005_ny",
                "accept_without_penalty": True,
                "guidance": "En norme SN-2005, écris ñalawma.",
            },
            {
                "form": "ndiyan",
                "kind": "cross_dialect_cognate",
                "accept_without_penalty": False,
                "guidance": "Graphie du Fuuta Jaloo (-n) ; au Fuuta Tooro : ndiyam (-m).",
            },
        ]
        r_var = evaluer_saisie_pulaar("nyalawma", "ñalawma", variantes=variants)
        self.assertEqual(r_var["outcome"], "ORTHO_VARIANT")
        self.assertTrue(r_var["is_accepted"])
        self.assertEqual(r_var["score"], 1.0)

        # Variante d'un autre dialecte non acceptée comme graphie cible -> NEAR_MISS au 1er essai
        r_dial = evaluer_saisie_pulaar("ndiyan", "ndiyam", variantes=variants, numero_essai=1)
        self.assertEqual(r_dial["outcome"], "NEAR_MISS")
        self.assertFalse(r_dial["is_accepted"])

        # 3. Omission de crochet au 1er essai hors paire minimale -> NEAR_MISS
        r_hook1 = evaluer_saisie_pulaar("dadol", "ɗaɗol", numero_essai=1)
        self.assertEqual(r_hook1["outcome"], "NEAR_MISS")
        self.assertEqual(r_hook1["error_category"], "hooked_consonant")

        # Mais si la paire minimale porte précisément sur le crochet -> LINGUISTIC_ERROR immédiat
        r_pair = evaluer_saisie_pulaar("buri", "ɓuri", cible_phonologique="hooked_consonant", numero_essai=1)
        self.assertEqual(r_pair["outcome"], "LINGUISTIC_ERROR")
        self.assertFalse(r_pair["is_accepted"])

        # 4. Erreur d'accord de classe nominale
        r_agr = evaluer_saisie_pulaar("laawol nde", "laawol ngol")
        self.assertEqual(r_agr["outcome"], "LINGUISTIC_ERROR")
        self.assertEqual(r_agr["error_category"], "noun_class_agreement")


class FsrsAndCrossVarietyTransferTests(TestCase):
    def test_power_forgetting_curve_and_modality_weight(self):
        self.assertAlmostEqual(retrievability(0.0, 10.0), 1.0, places=9)
        self.assertAlmostEqual(retrievability(10.0, 10.0), 0.90, places=9)

        c_free = FsrsCardState()
        c_qcm = FsrsCardState()
        review_card(c_free, grade=3, is_free_recall=True, occurred_at_utc=1_700_000_000.0)
        review_card(c_qcm, grade=3, is_free_recall=False, occurred_at_utc=1_700_000_000.0)
        self.assertGreater(c_free.stability_days, c_qcm.stability_days)

    def test_single_lapse_penalty_per_session_and_offline_replay_commutativity(self):
        e1 = ReviewEventRecord("0001", 1_700_000_000.0, 4, True, "sessA")
        e2 = ReviewEventRecord("0002", 1_700_086_400.0, 1, True, "sessB")
        e3 = ReviewEventRecord("0003", 1_700_086_450.0, 1, True, "sessB")  # Même session : zéro double pénalité
        e_err = ReviewEventRecord("0004", 1_700_172_800.0, 1, True, "sessC", invalidated_by_erratum=True)

        state_ab = replay_review_events([e1, e2, e3, e_err])
        state_ba = replay_review_events([e_err, e3, e1, e2, e1])  # Désordre + doublon
        self.assertEqual(state_ab.stability_days, state_ba.stability_days)
        self.assertEqual(state_ab.difficulty, state_ba.difficulty)
        self.assertEqual(state_ab.lapses, 1)

    def test_asymmetric_dialect_transfer_from_fuc_to_fuf(self):
        c_ident = initialize_card_with_transfer(30.0, "IDENTICAL")
        c_shift = initialize_card_with_transfer(30.0, "REGULAR_SHIFT")
        c_div = initialize_card_with_transfer(30.0, "STRUCTURAL_DIVERGENCE")
        self.assertGreater(c_ident.stability_days, c_shift.stability_days)
        self.assertEqual(c_div.stability_days, 1.0)
        self.assertEqual(c_div.difficulty, 6.5)


class AdaptiveEngineTests(TestCase):
    def test_cold_start_blocks_latency_false_positives_and_outliers_ignored(self):
        cfg = EngineConfig()
        st = UserAdaptiveState(current_session=SessionTracker("s1", 1_000_000.0))

        # Seulement 6 essais lents (< 15 échantillons) : cold-start actif, pas de fausse alerte latence
        for i in range(6):
            att = AttemptObservation(
                item_id=f"it{i}",
                unit_id="u1",
                session_id="s1",
                timestamp_utc=1_000_000.0 + i * 10,
                variety_code="fuc",
                exercise_type="free_written_recall",
                primary_concept_id=f"c{i}",
                outcome="WRONG" if i == 5 else "EXACT",
                total_ms=12_000,
            )
            perf = compute_performance(att, cfg)
            update_individual_indicators(st, att, perf, cfg)

        self.assertFalse(has_sufficient_latency_data(st, "free_written_recall", cfg))
        struggle = detect_probable_fatigue_or_struggle(st, 1_000_100.0, cfg)
        self.assertFalse(struggle["triggered"])

        # Une fois la baseline établie (>= 15 échantillons à 3000 ms), une dérive +50 % avec erreur déclenche la fatigue
        st.latency_history["free_written_recall"] = [3000] * 16
        st.current_session = SessionTracker("s2", 2_000_000.0)
        for i in range(6):
            att = AttemptObservation(
                item_id=f"slow{i}",
                unit_id="u1",
                session_id="s2",
                timestamp_utc=2_000_000.0 + i * 10,
                variety_code="fuc",
                exercise_type="free_written_recall",
                primary_concept_id=f"k{i}",
                outcome="WRONG" if i == 3 else "EXACT",
                total_ms=4800,  # Ratio 1.60 >= 1.40
            )
            perf = compute_performance(att, cfg)
            update_individual_indicators(st, att, perf, cfg)

        decision = select_next_activity(st, "u1", 2_000_100.0, cfg)
        self.assertEqual(decision["decision"], "OFFER_LIGHT_REVIEW_OR_BREAK")
        self.assertEqual(decision["user_explanation_key"], "adapt.fatigue_light_audio_or_pause")

    def test_concept_block_and_acceleration_probe_rules(self):
        cfg = EngineConfig()
        st = UserAdaptiveState(current_session=SessionTracker("s_err", 1_000.0))
        for i in range(3):
            att = AttemptObservation(
                item_id=f"m{i}",
                unit_id="u1",
                session_id="s_err",
                timestamp_utc=1_000.0 + i * 5,
                variety_code="fuc",
                exercise_type="guided_morphology",
                primary_concept_id="morph.fuc.mut_y_nj",
                outcome="WRONG",
            )
            update_individual_indicators(st, att, compute_performance(att, cfg), cfg)

        dec = select_next_activity(st, "u1", 1_020.0, cfg)
        self.assertEqual(dec["decision"], "CONCEPT_SCAFFOLDING")

        # Accélération : exige 3 sessions distinctes espacées d'au moins 4 h + baseline latence suffisante
        st_acc = UserAdaptiveState(current_session=SessionTracker("s_acc", 500_000.0, at_lesson_boundary=True))
        st_acc.latency_history["free_written_recall"] = [3000] * 18
        sample_att = AttemptObservation(
            "a1", "u2", "sx", 100.0, "fuc", "free_written_recall", "c1", "EXACT", total_ms=2600
        )
        sample_pair = (sample_att, compute_performance(sample_att, cfg))
        for idx in range(3):
            st_acc.unit_sessions["u2"].append(
                CompletedUnitSessionSummary(
                    session_id=f"sess_{idx}",
                    unit_id="u2",
                    ended_at_utc=100_000.0 + idx * 20_000.0,  # > 4h entre chaque session
                    accuracy=0.95,
                    core_concept_failures=0,
                    attempts=[sample_pair] * 6,
                )
            )
        self.assertTrue(detect_stable_mastery(st_acc, "u2", cfg)["mastered"])
        dec_acc = select_next_activity(st_acc, "u2", 500_010.0, cfg)
        self.assertEqual(dec_acc["decision"], "PROPOSE_ACCELERATION_TEST")


class GovernanceModelsAndApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("init_pandialectal")

    def test_init_pandialectal_idempotent_and_reference_data_complete(self):
        # Un second appel ne crée aucun doublon
        call_command("init_pandialectal")
        fuc = PdlVariety.objects.get(code="fuc")
        fuf = PdlVariety.objects.get(code="fuf")
        self.assertTrue(fuc.is_reference_track)
        self.assertTrue(fuc.has_plural_verb_initial_mutation)
        self.assertFalse(fuf.has_plural_verb_initial_mutation)
        self.assertEqual(PdlNounClass.objects.filter(variety=fuc).count(), 22)

        pre_a1 = PdlLevel.objects.get(code=PedagogicalLevelCode.PRE_A1)
        b1_plus = PdlLevel.objects.get(code=PedagogicalLevelCode.B1_PLUS)
        a1 = PdlLevel.objects.get(code=PedagogicalLevelCode.A1)
        self.assertFalse(pre_a1.is_cefr_official_level)
        self.assertFalse(b1_plus.is_cefr_official_level)
        self.assertTrue(a1.is_cefr_official_level)

    def test_publication_gates_fpic_revocation_and_cultural_unlock(self):
        fuc = PdlVariety.objects.get(code="fuc")
        lic_pub = PdlLicense.objects.get(code="CC-BY-SA-4.0")
        lic_tocheck = PdlLicense.objects.get(code="TO-CHECK")
        src = PdlDocumentarySource.objects.get(code="decret-sn-2005-988")
        cl_dam = PdlNounClass.objects.get(variety=fuc, marker="ɗam")

        native_rev = PdlContributor.objects.create(
            code="nat-podor-1",
            display_name="Aissata B.",
            role="native_reviewer",
            qualified_varieties_json=["fuc"],
        )
        linguist_rev = PdlContributor.objects.create(
            code="ling-dakar-1",
            display_name="Pr. Sylla Réf.",
            role="linguist",
            qualified_varieties_json=["fuc"],
        )
        elder_rev = PdlContributor.objects.create(
            code="elder-podor-1",
            display_name="Mamadou S.",
            role="elder_cultural_reviewer",
            qualified_varieties_json=["fuc"],
        )

        lex = PdlLexicalForm.objects.create(
            variety=fuc,
            source=src,
            contributor=native_rev,
            license=lic_tocheck,
            canonical_form="ndiyam",
            pos_code="noun",
            noun_class=cl_dam,
            definite_phrase="ndiyam ɗam",
        )

        # Interdit de publier sans validations ni licence publiable
        lex.linguistic_validation_status = ValidationStatus.PUBLISHED
        with self.assertRaises(ValidationError):
            lex.full_clean()

        # Ajout des deux validations distinctes + licence publiable -> publication autorisée
        lex.license = lic_pub
        PdlValidationReview.objects.create(
            target_type="lexical_form",
            target_uuid=lex.uuid,
            semver_reviewed=lex.semver,
            variety_code="fuc",
            stage=ValidationStatus.NATIVE_REVIEWED,
            verdict="approved",
            reviewer=native_rev,
        )
        PdlValidationReview.objects.create(
            target_type="lexical_form",
            target_uuid=lex.uuid,
            semver_reviewed=lex.semver,
            variety_code="fuc",
            stage=ValidationStatus.COMMITTEE_VALIDATED,
            verdict="approved",
            reviewer=linguist_rev,
        )
        lex.full_clean()
        lex.save()
        self.assertEqual(PdlLexicalForm.objects.published().count(), 1)

        # Verrou FPIC Audio + retrait automatique avec émission de tombstone
        spk = PdlSpeaker.objects.create(
            code="spk-fuc-01",
            contributor=native_rev,
            native_variety=fuc,
            gender_group="female",
            age_bracket="35_50",
        )
        fpic = PdlFpicConsent.objects.create(
            reference_code="FPIC-2026-001",
            contributor=native_rev,
            variety_code="fuc",
            oral_consent_vault_key="vault/fpic/2026-001.opus",
            compensation_agreed_beforehand=True,
            app_distribution_granted=True,
            tts_cloning_granted=False,
        )
        audio = PdlAudioRecording.objects.create(
            variety=fuc,
            source=src,
            contributor=native_rev,
            license=lic_pub,
            speaker=spk,
            fpic_consent=fpic,
            lexical_form=lex,
            duration_ms=1300,
            loudness_lufs=-16.0,
            true_peak_dbtp=-1.5,
            pre_attack_margin_ms=120,
        )
        for stage, rev in (
            (ValidationStatus.NATIVE_REVIEWED, native_rev),
            (ValidationStatus.COMMITTEE_VALIDATED, linguist_rev),
        ):
            PdlValidationReview.objects.create(
                target_type="audio_recording",
                target_uuid=audio.uuid,
                semver_reviewed=audio.semver,
                variety_code="fuc",
                stage=stage,
                verdict="approved",
                reviewer=rev,
            )
        audio.linguistic_validation_status = ValidationStatus.PUBLISHED
        audio.full_clean()
        audio.save()

        # Révocation du consentement FPIC -> retrait immédiat + tombstone hors ligne
        count_withdrawn = fpic.revoke("Retrait contractuel demandé")
        self.assertEqual(count_withdrawn, 1)
        audio.refresh_from_db()
        self.assertEqual(audio.linguistic_validation_status, ValidationStatus.ARCHIVED_OR_WITHDRAWN)
        self.assertTrue(PdlWithdrawalTombstone.objects.filter(target_uuid=audio.uuid).exists())

        # Verrou culturel : exige elder_validated + maîtrise linguistique réelle (jamais XP)
        c_node = PdlCulturalNode.objects.create(
            variety=fuc,
            source=src,
            contributor=elder_rev,
            license=lic_pub,
            slug="ciftol-ndiyam",
            genre="cifti",
            title_fr="Devinette de l'eau",
            required_concept_codes_json=["gram.fuc.class_dam"],
            contextual_note_fr="Devinette fluviale du Waalo.",
        )
        for stage, rev in (
            (ValidationStatus.NATIVE_REVIEWED, native_rev),
            (ValidationStatus.COMMITTEE_VALIDATED, linguist_rev),
        ):
            PdlValidationReview.objects.create(
                target_type="cultural_node",
                target_uuid=c_node.uuid,
                semver_reviewed=c_node.semver,
                variety_code="fuc",
                stage=stage,
                verdict="approved",
                reviewer=rev,
            )
        c_node.linguistic_validation_status = ValidationStatus.PUBLISHED
        # Échoue tant que elder_validated n'est pas posé
        with self.assertRaises(ValidationError):
            c_node.full_clean()

        c_node.cultural_validation_status = CulturalValidationStatus.ELDER_VALIDATED
        c_node.full_clean()
        c_node.save()

        self.assertFalse(c_node.is_unlocked_for_cards({"gram.fuc.class_dam": (0.95, 1.2)}))  # Stabilité < 3 j
        self.assertTrue(c_node.is_unlocked_for_cards({"gram.fuc.class_dam": (0.88, 4.5)}))

    def test_offline_sync_idempotence_and_telemetry_privacy_gate(self):
        fuc = PdlVariety.objects.get(code="fuc")
        concept = PdlPedagogicalConcept.objects.create(
            code="gram.fuc.class_ngol",
            variety=fuc,
            granularity="NOUN_CLASS",
            level_code=PedagogicalLevelCode.A1,
            title_fr="Accord de la classe ngol",
        )
        learner_uuid = str(uuid.uuid4())
        ev1 = str(uuid.uuid4())
        ev2 = str(uuid.uuid4())
        t0 = (timezone.now() - timedelta(days=2)).isoformat()
        t1 = timezone.now().isoformat()

        push_payload = {
            "pseudo_learner_uuid": learner_uuid,
            "events": [
                {
                    "event_id": ev2,
                    "concept_code": concept.code,
                    "variety_code": "fuc",
                    "fsrs_grade": 4,
                    "is_free_recall": True,
                    "occurred_at_utc": t1,
                    "session_id": "s2",
                },
                {
                    "event_id": ev1,
                    "concept_code": concept.code,
                    "variety_code": "fuc",
                    "fsrs_grade": 3,
                    "is_free_recall": True,
                    "occurred_at_utc": t0,
                    "session_id": "s1",
                },
            ],
        }
        r1 = self.client.post(
            reverse("pandialectal:sync_push"),
            data=json.dumps(push_payload),
            content_type="application/json",
        )
        self.assertEqual(r1.status_code, 200)
        s_after_first = r1.json()["updated_cards"][0]["stability_days"]

        # Rejeu du même lot hors ligne (doublon réseau) : idempotent, reps reste à 2
        r2 = self.client.post(
            reverse("pandialectal:sync_push"),
            data=json.dumps(push_payload),
            content_type="application/json",
        )
        self.assertEqual(r2.status_code, 200)
        pull = self.client.get(
            reverse("pandialectal:sync_pull"),
            {"pseudo_learner_uuid": learner_uuid, "since_seq": 0},
        ).json()
        self.assertEqual(len(pull["cards"]), 1)
        self.assertEqual(pull["cards"][0]["reps"], 2)
        self.assertEqual(pull["cards"][0]["stability_days"], s_after_first)

        # Télémétrie : rejet si consentement denied ou champ PII clandestin
        base_telem = {
            "event_id": str(uuid.uuid4()),
            "session_pseudo_id": "sess_4a90c18e22b7f0139d5c8812",
            "event_type": "exercise_attempt",
            "occurred_at_utc": "2026-12-27T11:00:00Z",
            "content_id": "ex.fuc.a1.ngol.01",
            "content_version": "1.0.0",
            "variety_code": "fuc",
            "pedagogical_concept_id": "gram.fuc.class_ngol",
            "exercise_modality": "free_written_recall",
            "outcome": {"result": "exact", "score_normalized": 1.0, "attempt_number": 1, "error_category": None},
            "duration_net_ms": 3800,
            "measurement_quality": {
                "latency_confidence": "high",
                "is_offline_queued": True,
                "self_reported_confidence": None,
            },
            "algorithm_version": "fsrs5-pulaar-1.0.0",
            "consent_status": {
                "essential_progress_sync": True,
                "pedagogical_telemetry": "denied",
                "voice_research_donation": "denied",
                "policy_version": "2026-12",
            },
        }
        res_denied = self.client.post(
            reverse("pandialectal:telemetry_ingest"),
            data=json.dumps(base_telem),
            content_type="application/json",
        )
        self.assertEqual(res_denied.status_code, 400)
        self.assertEqual(PdlAnonymousTelemetryEvent.objects.count(), 0)

        # Accord explicite -> 201 Created, puis rejet si un champ PII 'email' est injecté
        base_telem["consent_status"]["pedagogical_telemetry"] = "granted"
        res_ok = self.client.post(
            reverse("pandialectal:telemetry_ingest"),
            data=json.dumps(base_telem),
            content_type="application/json",
        )
        self.assertEqual(res_ok.status_code, 201)
        self.assertEqual(PdlAnonymousTelemetryEvent.objects.count(), 1)

        pii_telem = {**base_telem, "event_id": str(uuid.uuid4()), "email": "leak@example.com"}
        res_pii = self.client.post(
            reverse("pandialectal:telemetry_ingest"),
            data=json.dumps(pii_telem),
            content_type="application/json",
        )
        self.assertEqual(res_pii.status_code, 400)


class Lot2SeederAndViewsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("init_pandialectal")
        call_command("seed_pandialectal_lot2")

    def test_seed_lot2_is_idempotent_and_keeps_under_review_status(self):
        from .models import PdlCrossVarietyAlignment, PdlExercise, PdlLesson, PdlUnit

        call_command("seed_pandialectal_lot2")
        self.assertEqual(PdlUnit.objects.count(), 4)
        self.assertEqual(PdlLesson.objects.count(), 8)
        self.assertEqual(PdlExercise.objects.count(), 25)
        self.assertEqual(PdlCrossVarietyAlignment.objects.count(), 18)
        self.assertEqual(PdlCulturalNode.objects.count(), 3)
        # Règle absolue : aucun contenu seedé n'est publié sans double validation humaine
        self.assertFalse(PdlLesson.objects.filter(linguistic_validation_status=ValidationStatus.PUBLISHED).exists())
        self.assertFalse(
            PdlCrossVarietyAlignment.objects.filter(linguistic_validation_status=ValidationStatus.PUBLISHED).exists()
        )

    def test_curriculum_api_and_ui_routes(self):
        res_api = self.client.get(reverse("pandialectal:curriculum"))
        self.assertEqual(res_api.status_code, 200)
        payload = res_api.json()
        self.assertEqual(payload["schema_version"], "pandialectal-curriculum-v1")
        self.assertEqual(len(payload["levels"]), 5)
        self.assertEqual(len(payload["comparisons"]), 18)
        self.assertEqual(len(payload["cultural_nodes"]), 3)
        tokoraaje_items = [c for c in payload["comparisons"] if c["is_tokoraaje"]]
        self.assertEqual(len(tokoraaje_items), 6)

        for url in [
            reverse("pandialectal:dashboard"),
            reverse("pandialectal:lesson_detail", kwargs={"slug": "pre-a1-l1-alphabet-crochets"}),
            reverse("pandialectal:comparer"),
            f"{reverse('pandialectal:comparer')}?mode=tokoraaje",
            reverse("pandialectal:culture"),
        ]:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f"Échec route {url}")


class Lot3EnrichmentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("init_pandialectal")
        call_command("seed_pandialectal_lot2")
        call_command("seed_pandialectal_lot3")

    def test_lot3_idempotent_classes_fuf_and_corpus_counts(self):
        from .models import PdlCrossVarietyAlignment, PdlLesson, PdlUnit

        call_command("seed_pandialectal_lot3")
        self.assertEqual(PdlNounClass.objects.filter(variety__code="fuc").count(), 22)
        self.assertEqual(PdlNounClass.objects.filter(variety__code="fuf").count(), 24)
        self.assertGreaterEqual(PdlCrossVarietyAlignment.objects.count(), 580)
        self.assertTrue(PdlUnit.objects.filter(slug="a2-u5-phonologie-extensions-comparatifs").exists())
        self.assertTrue(PdlLesson.objects.filter(slug="a2-l9-paires-minimales-crochets").exists())
        self.assertEqual(PdlCulturalNode.objects.count(), 5)
        self.assertFalse(
            PdlCrossVarietyAlignment.objects.filter(linguistic_validation_status=ValidationStatus.PUBLISHED).exists()
        )

    def test_comparer_nfc_tolerant_search_pagination_and_classes_mode(self):
        r_search = self.client.get(f"{reverse('pandialectal:comparer')}?mode=tokoraaje&q=dudal")
        self.assertEqual(r_search.status_code, 200)
        self.assertContains(r_search, "Duɗal")

        r_classes = self.client.get(f"{reverse('pandialectal:comparer')}?mode=classes")
        self.assertEqual(r_classes.status_code, 200)
        self.assertContains(r_classes, "22 classes")
        self.assertContains(r_classes, "24 classes")

        r_a2 = self.client.get(
            reverse("pandialectal:lesson_detail", kwargs={"slug": "a2-l9-paires-minimales-crochets"})
        )
        self.assertEqual(r_a2.status_code, 200)


class Lot4GovernanceAndFpicTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("init_pandialectal")
        call_command("seed_pandialectal_lot2")

    def test_review_queue_access_and_two_human_publication_workflow(self):
        from django.contrib.auth import get_user_model
        from .models import PdlLesson

        User = get_user_model()
        plain = User.objects.create_user(username="reader_plain", password="pw")
        u_nat = User.objects.create_user(username="rev_nat", password="pw")
        u_ling = User.objects.create_user(username="rev_ling", password="pw")

        PdlContributor.objects.create(
            user=u_nat, code="nat-lot4", display_name="Natif 1", role="native_reviewer", qualified_varieties_json=["fuc"]
        )
        PdlContributor.objects.create(
            user=u_ling, code="ling-lot4", display_name="Linguiste 1", role="linguist", qualified_varieties_json=["fuc"]
        )

        # Non connecté -> redirection login ; connecté sans habilitation -> 403
        self.assertEqual(self.client.get(reverse("pandialectal:relecture")).status_code, 302)
        self.client.force_login(plain)
        self.assertEqual(self.client.get(reverse("pandialectal:relecture")).status_code, 403)

        lesson = PdlLesson.objects.get(slug="pre-a1-l1-alphabet-crochets")

        # 1. Relecteur natif signe native_reviewed, puis tente de publier seul -> bloqué
        self.client.force_login(u_nat)
        self.assertEqual(self.client.get(reverse("pandialectal:relecture")).status_code, 200)
        self.client.post(
            reverse("pandialectal:submit_review"),
            {"target_type": "lesson", "target_uuid": str(lesson.uuid), "action": "native_reviewed", "notes": "OK fuc"},
        )
        lesson.refresh_from_db()
        self.assertEqual(lesson.linguistic_validation_status, ValidationStatus.NATIVE_REVIEWED)

        self.client.post(
            reverse("pandialectal:submit_review"),
            {"target_type": "lesson", "target_uuid": str(lesson.uuid), "action": "publish"},
        )
        lesson.refresh_from_db()
        self.assertNotEqual(lesson.linguistic_validation_status, ValidationStatus.PUBLISHED)

        # 2. Second humain distinct (linguiste) valide comité -> publication réussit
        self.client.force_login(u_ling)
        self.client.post(
            reverse("pandialectal:submit_review"),
            {"target_type": "lesson", "target_uuid": str(lesson.uuid), "action": "committee_validated", "notes": "SN-2005 OK"},
        )
        self.client.post(
            reverse("pandialectal:submit_review"),
            {"target_type": "lesson", "target_uuid": str(lesson.uuid), "action": "publish"},
        )
        lesson.refresh_from_db()
        self.assertEqual(lesson.linguistic_validation_status, ValidationStatus.PUBLISHED)

    def test_fpic_studio_create_and_revoke_emits_tombstone(self):
        from django.contrib.auth import get_user_model
        from .models import PdlAudioRecording, PdlFpicConsent, PdlSpeaker, PdlWithdrawalTombstone

        User = get_user_model()
        staff = User.objects.create_user(username="staff_fpic", password="pw", is_staff=True)
        self.client.force_login(staff)

        self.assertEqual(self.client.get(reverse("pandialectal:fpic_studio")).status_code, 200)
        contrib = PdlContributor.objects.get(code="equipe-editorial-kaloum24")

        # Création sans preuve coffre privé avec app_distribution_granted=on -> refusée
        self.client.post(
            reverse("pandialectal:fpic_create"),
            {
                "reference_code": "FPIC-BAD-001",
                "contributor_id": contrib.pk,
                "variety_code": "fuc",
                "app_distribution_granted": "on",
            },
        )
        self.assertFalse(PdlFpicConsent.objects.filter(reference_code="FPIC-BAD-001").exists())

        # Création valide avec preuve coffre privé -> acceptée
        self.client.post(
            reverse("pandialectal:fpic_create"),
            {
                "reference_code": "FPIC-OK-001",
                "contributor_id": contrib.pk,
                "variety_code": "fuc",
                "oral_consent_vault_key": "vault/fpic/001.wav",
                "compensation_agreed_beforehand": "on",
                "app_distribution_granted": "on",
            },
        )
        consent = PdlFpicConsent.objects.get(reference_code="FPIC-OK-001")
        self.assertTrue(consent.is_valid_for_app_publication)

        # Lier un audio et révoquer -> retrait + tombstone
        fuc = PdlVariety.objects.get(code="fuc")
        spk = PdlSpeaker.objects.create(
            code="spk-test-1", contributor=contrib, native_variety=fuc, gender_group="female", age_bracket="35_50"
        )
        src = PdlDocumentarySource.objects.get(code="pc-mr-pulaar")
        rec = PdlAudioRecording.objects.create(
            variety=fuc,
            source=src,
            contributor=contrib,
            license=src.license,
            speaker=spk,
            fpic_consent=consent,
            duration_ms=2400,
        )
        self.client.post(reverse("pandialectal:fpic_revoke", kwargs={"pk": consent.pk}), {"reason": "Retrait test"})
        rec.refresh_from_db()
        self.assertEqual(rec.linguistic_validation_status, ValidationStatus.ARCHIVED_OR_WITHDRAWN)
        self.assertTrue(PdlWithdrawalTombstone.objects.filter(target_uuid=rec.uuid).exists())


class Lot5MultiVarietyAndB1Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("init_pandialectal")
        call_command("seed_pandialectal_lot2")
        call_command("seed_pandialectal_lot3")
        call_command("seed_pandialectal_lot5")

    def test_lot5_idempotent_all_five_levels_and_four_varieties(self):
        from .models import PdlCrossVarietyAlignment, PdlLesson, PdlUnit

        call_command("seed_pandialectal_lot5")

        ffm = PdlVariety.objects.get(code="ffm")
        fub = PdlVariety.objects.get(code="fub")
        self.assertTrue(ffm.is_comparison_enabled)
        self.assertTrue(fub.is_comparison_enabled)

        # Les 5 niveaux (Pré-A1 -> B1+) disposent chacun d'au moins une unité et une leçon
        for lvl_code in (
            PedagogicalLevelCode.PRE_A1,
            PedagogicalLevelCode.A1,
            PedagogicalLevelCode.A2,
            PedagogicalLevelCode.B1,
            PedagogicalLevelCode.B1_PLUS,
        ):
            self.assertTrue(
                PdlUnit.objects.filter(level__code=lvl_code).exists(),
                f"Aucune unité pour le niveau {lvl_code}",
            )
            self.assertTrue(
                PdlLesson.objects.filter(unit__level__code=lvl_code).exists(),
                f"Aucune leçon pour le niveau {lvl_code}",
            )

        self.assertGreaterEqual(PdlCrossVarietyAlignment.objects.count(), 1190)
        self.assertGreaterEqual(PdlCrossVarietyAlignment.objects.filter(variety__code="ffm").count(), 230)
        self.assertGreaterEqual(PdlCrossVarietyAlignment.objects.filter(variety__code="fub").count(), 370)
        self.assertEqual(PdlCulturalNode.objects.count(), 7)
        self.assertFalse(
            PdlCrossVarietyAlignment.objects.filter(linguistic_validation_status=ValidationStatus.PUBLISHED).exists()
        )
        self.assertFalse(
            PdlLesson.objects.filter(linguistic_validation_status=ValidationStatus.PUBLISHED).exists()
        )

    def test_comparer_variety_filters_and_b1_b1plus_lesson_routes(self):
        r_ffm = self.client.get(f"{reverse('pandialectal:comparer')}?variety=ffm")
        self.assertEqual(r_ffm.status_code, 200)
        self.assertContains(r_ffm, "Maasina")
        self.assertContains(r_ffm, "ffm")

        r_fub = self.client.get(f"{reverse('pandialectal:comparer')}?variety=fub")
        self.assertEqual(r_fub.status_code, 200)
        self.assertContains(r_fub, "Adamawa")
        self.assertContains(r_fub, "fub")

        for slug in ("b1-l11-passe-anterieur-participes", "b1plus-l13-lecture-puddirka-maasina"):
            resp = self.client.get(reverse("pandialectal:lesson_detail", kwargs={"slug": slug}))
            self.assertEqual(resp.status_code, 200, f"Échec route leçon {slug}")


class Lot6MassiveCurriculumTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("init_pandialectal")
        call_command("seed_pandialectal_lot2")
        call_command("seed_pandialectal_lot3")
        call_command("seed_pandialectal_lot5")
        call_command("seed_pandialectal_lot6")

    def test_lot6_idempotent_counts_and_governance(self):
        from .models import PdlExercise, PdlLesson, PdlUnit

        call_command("seed_pandialectal_lot6")
        self.assertEqual(PdlUnit.objects.count(), 20)
        self.assertEqual(PdlLesson.objects.count(), 40)
        self.assertEqual(PdlExercise.objects.count(), 179)
        self.assertEqual(PdlCulturalNode.objects.count(), 12)
        self.assertTrue(PdlDocumentarySource.objects.filter(code="diallo-1992-suffixation").exists())

        # Chaque niveau dispose d'au moins 6 leçons
        for lvl_code in (
            PedagogicalLevelCode.PRE_A1,
            PedagogicalLevelCode.A1,
            PedagogicalLevelCode.A2,
            PedagogicalLevelCode.B1,
            PedagogicalLevelCode.B1_PLUS,
        ):
            self.assertGreaterEqual(
                PdlLesson.objects.filter(unit__level__code=lvl_code).count(),
                6,
                f"Moins de 6 leçons pour {lvl_code}",
            )

        # Gouvernance : aucun contenu seedé en published
        self.assertFalse(PdlLesson.objects.filter(linguistic_validation_status=ValidationStatus.PUBLISHED).exists())
        self.assertFalse(PdlExercise.objects.filter(linguistic_validation_status=ValidationStatus.PUBLISHED).exists())
        self.assertFalse(PdlCulturalNode.objects.filter(linguistic_validation_status=ValidationStatus.PUBLISHED).exists())

    def test_lot6_lesson_routes_and_dashboard(self):
        self.assertEqual(self.client.get(reverse("pandialectal:dashboard")).status_code, 200)
        for slug in (
            "pre-a1-l15-objets-maison-vetements",
            "a1-l19-voix-active-present-negation",
            "a2-l27-extensions-reversive-causative-associative",
            "b1-l33-trois-zones-du-verbe",
            "b1plus-l40-atelier-pandialectal-4-varietes",
        ):
            resp = self.client.get(reverse("pandialectal:lesson_detail", kwargs={"slug": slug}))
            self.assertEqual(resp.status_code, 200, f"Échec route leçon Lot 6 : {slug}")


class Lot7MultilingualUiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("init_pandialectal")
        call_command("seed_pandialectal_lot2")

    def test_four_ui_languages_fr_en_wo_ff_and_cookie_persistence(self):
        dash = reverse("pandialectal:dashboard")
        checks = {
            "fr": "Commencer la leçon",
            "en": "Start lesson",
            "wo": "Tàmbali njàng mi",
            "ff": "Fuɗɗo jaŋde ndee",
        }
        for code, marker in checks.items():
            r = self.client.get(f"{dash}?lang={code}")
            self.assertEqual(r.status_code, 200)
            self.assertContains(r, marker)
            self.assertEqual(r.cookies["pdl_ui_lang"].value, code)

        # Persistance via cookie sans ?lang= explicite (dernière langue = ff)
        r_cookie = self.client.get(reverse("pandialectal:culture"))
        self.assertEqual(r_cookie.status_code, 200)
        self.assertContains(r_cookie, "Lekki pinal")

        # Bascule EN sur Comparer et Leçon
        r_cmp = self.client.get(f"{reverse('pandialectal:comparer')}?lang=en")
        self.assertEqual(r_cmp.status_code, 200)
        self.assertContains(r_cmp, "All varieties")

        r_les = self.client.get(
            f"{reverse('pandialectal:lesson_detail', kwargs={'slug': 'pre-a1-l1-alphabet-crochets'})}?lang=wo"
        )
        self.assertEqual(r_les.status_code, 200)
        self.assertContains(r_les, "Gisug jàngkat bi")


class Lot8AudioStudioAndComparePlayerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("init_pandialectal")
        call_command("seed_pandialectal_lot2")

    def test_audio_studio_fpic_gate_compare_player_and_revocation_purge(self):
        from django.contrib.auth import get_user_model
        from .models import PdlCrossVarietyAlignment, PdlExercise

        User = get_user_model()
        staff = User.objects.create_user(username="staff_audio", password="pw", is_staff=True)
        self.client.force_login(staff)

        self.assertEqual(self.client.get(reverse("pandialectal:audio_studio")).status_code, 200)

        contrib = PdlContributor.objects.get(code="equipe-editorial-kaloum24")
        # 1. Créer un profil locuteur
        self.client.post(
            reverse("pandialectal:speaker_create"),
            {
                "code": "spk-fuc-lot8",
                "contributor_id": contrib.pk,
                "variety_code": "fuc",
                "gender_group": "female",
                "age_bracket": "35_50",
            },
        )
        speaker = PdlSpeaker.objects.get(code="spk-fuc-lot8")

        # 2. Créer un FPIC actif et un FPIC révoqué
        fpic_ok = PdlFpicConsent.objects.create(
            reference_code="FPIC-LOT8-OK",
            contributor=contrib,
            variety_code="fuc",
            oral_consent_vault_key="vault/fpic/lot8-ok.opus",
            compensation_agreed_beforehand=True,
            app_distribution_granted=True,
        )
        fpic_revoked = PdlFpicConsent.objects.create(
            reference_code="FPIC-LOT8-REV",
            contributor=contrib,
            variety_code="fuc",
            oral_consent_vault_key="vault/fpic/lot8-rev.opus",
            compensation_agreed_beforehand=True,
            app_distribution_granted=True,
        )
        fpic_revoked.revoke("Retrait avant enregistrement")

        capsule = PdlCrossVarietyAlignment.objects.order_by("capsule_code").first()
        ex_obj = PdlExercise.objects.order_by("code").first()

        # Tentative avec FPIC révoqué -> refusée
        self.client.post(
            reverse("pandialectal:audio_create"),
            {
                "speaker_id": speaker.pk,
                "fpic_consent_id": fpic_revoked.pk,
                "variety_code": "fuc",
                "duration_ms": 1800,
                "opus_public_url": "https://cdn.example.org/refused.opus",
                "capsule_code": capsule.capsule_code,
            },
        )
        self.assertEqual(PdlAudioRecording.objects.count(), 0)

        # Soumission valide rattachée à une capsule Comparer + un exercice
        audio_url = "https://cdn.example.org/fuc/jam-waali.opus"
        self.client.post(
            reverse("pandialectal:audio_create"),
            {
                "speaker_id": speaker.pk,
                "fpic_consent_id": fpic_ok.pk,
                "variety_code": "fuc",
                "duration_ms": 2100,
                "opus_public_url": audio_url,
                "capsule_code": capsule.capsule_code,
                "exercise_code": ex_obj.code,
            },
        )
        self.assertEqual(PdlAudioRecording.objects.count(), 1)
        ex_obj.refresh_from_db()
        self.assertIsNotNone(ex_obj.audio_id)

        # Visible dans /comparer/
        r_cmp = self.client.get(reverse("pandialectal:comparer"))
        self.assertEqual(r_cmp.status_code, 200)
        self.assertContains(r_cmp, audio_url)
        self.assertContains(r_cmp, "spk-fuc-lot8")

        # Révocation FPIC -> piste masquée immédiatement de /comparer/ + tombstone émis
        fpic_ok.revoke("Retrait demandé par la locutrice")
        r_cmp_after = self.client.get(reverse("pandialectal:comparer"))
        self.assertNotContains(r_cmp_after, audio_url)
        self.assertTrue(PdlWithdrawalTombstone.objects.filter(target_type="audio_recording").exists())


class Lot9PwaOfflineAndPacksTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("init_pandialectal")
        call_command("seed_pandialectal_lot2")

    def test_service_worker_pwa_manifest_and_level_selective_pack(self):
        r_sw = self.client.get(reverse("pandialectal:service_worker"))
        self.assertEqual(r_sw.status_code, 200)
        self.assertIn("application/javascript", r_sw["Content-Type"])
        self.assertEqual(r_sw["Service-Worker-Allowed"], "/pulaar/pandialectal/")
        self.assertContains(r_sw, "pandialectal-offline-v2")

        r_mf = self.client.get(reverse("pandialectal:pwa_manifest"))
        self.assertEqual(r_mf.status_code, 200)
        self.assertIn("application/manifest+json", r_mf["Content-Type"])
        mf = json.loads(r_mf.content.decode("utf-8"))
        self.assertEqual(mf["start_url"], "/pulaar/pandialectal/")
        self.assertEqual(mf["display"], "standalone")

        r_pack = self.client.get(f"{reverse('pandialectal:curriculum')}?level=A1")
        self.assertEqual(r_pack.status_code, 200)
        data = r_pack.json()
        self.assertEqual(data["level_filter"], "A1")
        self.assertEqual(len(data["levels"]), 1)
        self.assertEqual(data["levels"][0]["code"], "A1")
        self.assertGreaterEqual(len(data["lesson_urls"]), 4)
        self.assertGreaterEqual(data["estimated_kb"], 1)

        r_dash = self.client.get(reverse("pandialectal:dashboard"))
        self.assertEqual(r_dash.status_code, 200)
        self.assertContains(r_dash, 'data-pdl-pack-level="A1"')
        self.assertContains(r_dash, reverse("pandialectal:pwa_manifest"))








