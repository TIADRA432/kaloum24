"""Seeder idempotent Lot 6 — Peuplement massif des cours (Pré-A1 → B1+).

Charge de façon rapide et idempotente depuis `pandialectal/data/lot6_curriculum.json` :
1. Enregistre la source académique `diallo-1992-suffixation` (Thèse Mamadou Saliou Diallo, 1992).
2. Crée 13 unités supplémentaires, 26 leçons et 130 exercices 100 % sourcés sur les 5 niveaux
   (portant le parcours complet à 20 unités, 40 leçons, 179 exercices).
3. Ajoute 5 nœuds culturels (un par niveau) verrouillés par maîtrise FSRS réelle.

Aucun contenu n'est marqué `published` par script (`in_review` / `pending` par défaut).
"""
from __future__ import annotations

import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from kaloum24_v2.pandialectal.models import (
    AttributionMode,
    CulturalValidationStatus,
    PdlContributor,
    PdlCourse,
    PdlCulturalNode,
    PdlDocumentarySource,
    PdlExercise,
    PdlLesson,
    PdlLevel,
    PdlLicense,
    PdlPedagogicalConcept,
    PdlUnit,
    PdlVariety,
    TargetCompetency,
    UiLanguage,
    ValidationStatus,
)


class Command(BaseCommand):
    help = "Peuple massivement les cours Pandialectal (Lot 6 : +13 unités, +26 leçons, +130 exercices, +5 nœuds culturels)."

    @transaction.atomic
    def handle(self, *args, **options):
        course = PdlCourse.objects.get(slug="pulaar-fuuta-tooro-reference")
        varieties_map = {v.code: v for v in PdlVariety.objects.all()}
        fuc = varieties_map["fuc"]
        contributor = PdlContributor.objects.get(code="equipe-editorial-kaloum24")
        lic_tocheck = PdlLicense.objects.get(code="TO-CHECK")

        # 1. Enregistrer la thèse de Mamadou Saliou Diallo (1992)
        PdlDocumentarySource.objects.update_or_create(
            code="diallo-1992-suffixation",
            defaults={
                "title": "La suffixation verbale en pulaar (peul) : morphologie et phonologie des suffixes verbaux",
                "authors": "Mamadou Saliou Diallo (dir. Pr. Ahmed Boukous, Univ. Mohammed V Rabat)",
                "publication_year": 1992,
                "variety_code": "fuf",
                "rights_status": "to_check",
                "license": lic_tocheck,
                "url": "",
                "notes": "Thèse de doctorat 3e cycle (366 p., corpus local vérifié). Modèle à 3 zones A/B/C et contraintes d'ordonnancement des affixes (C.O.A.).",
            },
        )
        sources_map = {s.code: s for s in PdlDocumentarySource.objects.select_related("license")}

        data_path = Path(__file__).resolve().parents[2] / "data" / "lot6_curriculum.json"
        payload = json.loads(data_path.read_text(encoding="utf-8"))

        units_n = lessons_n = exercises_n = 0
        for u_data in payload["units"]:
            level = PdlLevel.objects.get(course=course, code=u_data["level"])
            unit, _ = PdlUnit.objects.update_or_create(
                slug=u_data["slug"],
                defaults={
                    "level": level,
                    "order": u_data["order"],
                    "title_fr": u_data["title_fr"],
                    "title_en": u_data["title_en"],
                    "theme_summary_fr": u_data["theme_summary_fr"],
                },
            )
            units_n += 1
            for l_data in u_data["lessons"]:
                src = sources_map[l_data["source_code"]]
                lesson, _ = PdlLesson.objects.update_or_create(
                    slug=l_data["slug"],
                    defaults={
                        "unit": unit,
                        "order": l_data["order"],
                        "title_fr": l_data["title_fr"],
                        "title_en": l_data["title_en"],
                        "title_fuc": l_data["title_fuc"],
                        "objective_fr": l_data["objective_fr"],
                        "estimated_minutes": l_data["estimated_minutes"],
                        "max_new_lexemes": l_data["max_new_lexemes"],
                        "learner_grammar_card_fr": l_data["learner_grammar_card_fr"],
                        "linguist_grammar_card_fr": l_data["linguist_grammar_card_fr"],
                        "variety": fuc,
                        "ui_language_code": UiLanguage.FR,
                        "pedagogical_level_code": u_data["level"],
                        "target_competency": l_data["competency"],
                        "source": src,
                        "source_locator": l_data["source_locator"],
                        "contributor": contributor,
                        "attribution_mode": AttributionMode.COMMUNITY_COLLECTIVE,
                        "license": src.license,
                        "linguistic_validation_status": ValidationStatus.IN_REVIEW,
                    },
                )
                lessons_n += 1
                for ex_data in l_data["exercises"]:
                    concept, _ = PdlPedagogicalConcept.objects.update_or_create(
                        code=ex_data["concept_code"],
                        defaults={
                            "variety": fuc,
                            "granularity": ex_data["concept_granularity"],
                            "level_code": u_data["level"],
                            "title_fr": ex_data["concept_title"],
                            "is_core_concept": True,
                        },
                    )
                    PdlExercise.objects.update_or_create(
                        code=ex_data["code"],
                        defaults={
                            "lesson": lesson,
                            "order": ex_data["order"],
                            "primary_concept": concept,
                            "modality": ex_data["modality"],
                            "phonological_focus": ex_data["phonological_focus"],
                            "prompt_fr": ex_data["prompt_fr"],
                            "expected_canonical": ex_data["expected_canonical"],
                            "distractors_or_payload_json": ex_data["payload"],
                            "explanation_fr": ex_data["explanation_fr"],
                            "variety": fuc,
                            "ui_language_code": UiLanguage.FR,
                            "pedagogical_level_code": u_data["level"],
                            "target_competency": l_data["competency"],
                            "source": src,
                            "source_locator": l_data["source_locator"],
                            "contributor": contributor,
                            "attribution_mode": AttributionMode.COMMUNITY_COLLECTIVE,
                            "license": src.license,
                            "linguistic_validation_status": ValidationStatus.IN_REVIEW,
                        },
                    )
                    exercises_n += 1

        nodes_n = 0
        for n_data in payload["cultural_nodes"]:
            src = sources_map[n_data["source_code"]]
            v_obj = varieties_map.get(n_data.get("variety_code", "fuc"), fuc)
            PdlCulturalNode.objects.update_or_create(
                slug=n_data["slug"],
                defaults={
                    "genre": n_data["genre"],
                    "title_fr": n_data["title_fr"],
                    "title_fuc": n_data["title_fuc"],
                    "required_concept_codes_json": n_data["required_concepts"],
                    "min_retrievability_required": n_data["min_r"],
                    "min_stability_days_required": n_data["min_s"],
                    "contextual_note_fr": n_data["contextual_note_fr"],
                    "variety": v_obj,
                    "ui_language_code": UiLanguage.FR,
                    "pedagogical_level_code": n_data["level"],
                    "target_competency": TargetCompetency.CULTURAL_PRAGMATICS,
                    "source": src,
                    "source_locator": n_data["source_locator"],
                    "contributor": contributor,
                    "attribution_mode": AttributionMode.COMMUNITY_COLLECTIVE,
                    "license": src.license,
                    "linguistic_validation_status": ValidationStatus.IN_REVIEW,
                    "cultural_validation_status": CulturalValidationStatus.PENDING,
                },
            )
            nodes_n += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Lot 6 Pandialectal initialisé : +{units_n} unités (total={PdlUnit.objects.count()}), "
                f"+{lessons_n} leçons (total={PdlLesson.objects.count()}), "
                f"+{exercises_n} exercices (total={PdlExercise.objects.count()}), "
                f"+{nodes_n} nœuds culturels (total={PdlCulturalNode.objects.count()})."
            )
        )
