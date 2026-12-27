"""Seeder idempotent Lot 3 — Enrichissement massif sourcé depuis le corpus local.

Charge de façon rapide et idempotente :
1. Les 24 classes nominales attestées du Pular du Fuuta Jaloo (`fuf`) d'après
   Caudill & Diallo (2000), *Miɗo Waawi Pular!*, Table 4 pp. 114–115.
2. Les 217 équivalents explicites Fuuta Tooro ↔ Fuuta Jaloo (Oumar Bah ↔ Abuu Sih
   *Saggitorde*, `liste_gemini_etape_1.csv`) et les 357 faux-amis *Tokoraaje*
   (`TOKORAAJE.xlsx`) depuis `pandialectal/data/lot3_corpus.json` via `bulk_create`.
3. L'Unité 5 (Niveau A2) : paires minimales phonologiques (`b/ɓ`, `d/ɗ`, `y/ƴ`,
   voyelles longues), extensions verbales (`-it-`, `-ir-`, `-oy-`, `-an-`, `-in-`),
   comparatifs et intensificateurs (`rawni pen`, `ɓawli kis`, `laaɓi poy`).
4. Deux nouveaux nœuds culturels (proverbes *Tinndi* et cérémonies *Dennaboo, Dewgal, Faatunde*).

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
    PdlCrossVarietyAlignment,
    PdlCulturalNode,
    PdlDocumentarySource,
    PdlExercise,
    PdlLesson,
    PdlLevel,
    PdlMorphologicalRule,
    PdlNounClass,
    PdlPedagogicalConcept,
    PdlUnit,
    PdlVariety,
    PedagogicalLevelCode,
    TargetCompetency,
    UiLanguage,
    ValidationStatus,
)

# 24 classes nominales du Pular du Fuuta Jaloo (Caudill & Diallo 2000, Table 4 pp. 114-115)
FUF_24_CLASSES = [
    (1, "on", "O", "on", ["ɓen"], ["-o", "-jo"], "Humains singulier, emprunts et formes génériques (gorko, maakiti, leemune)", 1, "circle"),
    (2, "ɓen", "C", "ɓen", [], ["-ɓe"], "Pluriel humain exclusif (worɓe, jannooɓe)", 1, "double-circle"),
    (3, "ɗen", "C", "ɗen", [], ["-e"], "Pluriel non humain en -e (leɗɗe, pelle, gertoɗe)", 1, "square"),
    (4, "ɗin", "C", "ɗin", [], ["-i", "-ji"], "Pluriel non humain en -i (karambi, cuuɗi, welooji)", 1, "double-square"),
    (5, "nden", "C", "nden", ["ɗen"], ["-re", "-nde", "-de"], "Mesures du temps, lieux, singuliers, abstraits (ñande, saare, deftere, hoodere)", 2, "diamond"),
    (6, "ndin", "P", "ndin", ["ɗin", "ɗen"], ["-ri", "-ndi", "-di"], "Animaux, attributs, nourriture, terre (ngayuuri, mboddi, ñiiri, leydi)", 2, "triangle"),
    (7, "ndun", "C", "ndun", ["ɗin"], ["-ru", "-ndu", "-du"], "Petits animaux, parties du corps, habitation (ñaariiru, hondu, reedu, suudu)", 2, "hexagon"),
    (8, "ngen", "C", "ngen", ["ɗin"], ["-e"], "Classe très restreinte (nagge, naange, heege, yiite)", 2, "star"),
    (9, "ngon", "C", "ngon", ["ɗen"], ["-o", "-ngo"], "Parties du corps, objets circulaires (yeeso, jungo, luumo, fello)", 2, "pentagon"),
    (10, "ngun", "P", "ngun", ["ɗin"], ["-u", "-ngu"], "Animaux, matières, notions abstraites (puccu, teewu, coggu, mokobaaku)", 3, "octagon"),
    (11, "ngal", "O", "ngal", ["ɗen"], ["-al", "-wal", "-gal"], "Augmentatifs, outils, parties du corps, abstraits (gertogal, koyngal, baafal, ganndal)", 2, "capsule"),
    (12, "ngel", "O", "ngel", ["koy"], ["-el", "-wel"], "Diminutif péjoratif en fuf (gorel, pellel, barehel)", 3, "pill"),
    (13, "ngin", "O", "ngin", ["ɗin"], ["-ii", "-wii"], "Augmentatif péjoratif, insectes, divers (sonsoliwii, baalii, gurii, lingii)", 3, "shield"),
    (14, "ngol", "O", "ngol", ["ɗin"], ["-ol", "-wol"], "Objets longs/linéaires, infinitifs verbaux en fuf (laawol, caangol, ɓoggol, yahugol)", 2, "bar"),
    (15, "mban", "P", "mban", ["ɗin", "ɗen"], ["-a", "-wa"], "Classe très restreinte (mbeewa, ngesa, tuuba, mawba)", 3, "badge"),
    (16, "kan", "P", "kan", ["ɗin"], ["-a"], "Classe restreinte (haala, diina, kaafa, ɗonka)", 3, "tag"),
    (17, "kin", "O", "kin", ["ɗen", "ɗin"], ["-i", "-ki", "-hi"], "Arbres, remèdes, objets tranchants (mangohi, lekki, laɓi, danki)", 2, "leaf"),
    (18, "kon", "O", "kon", ["ɗin"], ["-o", "-ko"], "Herbes/céréales, bouche, sauce (foññe, huɗo, maaro, hunduko, maafe)", 2, "drop"),
    (19, "kal", "O", "kal", [], ["-al"], "Diminutif de la classe des liquides ɗan (nebbal, di'al, lankal)", 4, "mini-drop"),
    (20, "kol", "O", "kol", ["ɗin"], ["-ol"], "Jeune bétail — classe très restreinte (boobotihol, dammol, ñalahol)", 4, "ribbon"),
    (21, "kun", "O", "kun", ["koy"], ["-un", "-hun"], "Diminutif usuel au Fuuta Jaloo (paykun, barehun, pootihun)", 2, "small-dot"),
    (22, "koy", "O", "koy", [], ["-oy", "-hoy"], "Pluriel des diminutifs kun (paykoy, barehoy, pootihoy)", 2, "dots"),
    (23, "ɗan", "P", "ɗan", [], ["-an", "-ɗan"], "Liquides et masses au Fuuta Jaloo (ndiyan, ɓiraaɗan, nebban, lanɗan)", 1, "wave"),
    (24, "ɗun", "O", "ɗun", [], ["-un"], "Classe neutre / anaphorique « cela » (ɗun, ɗuma)", 3, "neutral"),
]


A2_UNIT = {
    "slug": "a2-u5-phonologie-extensions-comparatifs",
    "order": 1,
    "title_fr": "Unité 5 — Paires minimales, extensions verbales et comparatifs",
    "title_en": "Unit 5 — Minimal pairs, verbal extensions and comparatives",
    "theme_summary_fr": "Affiner l'oreille (b/ɓ, d/ɗ, y/ƴ, voyelles longues), maîtriser les extensions verbales (-it-, -ir-, -oy-, -an-, -in-) et comparer avec ɓurde.",
    "lessons": [
        {
            "slug": "a2-l9-paires-minimales-crochets",
            "order": 1,
            "title_fr": "Atelier paires minimales : crochets, longueur et gémination",
            "title_en": "Minimal pairs workshop: hooked letters, length and gemination",
            "title_fuc": "Ceerndagol alkule e juuteendi masɗe",
            "objective_fr": "Distinguer des mots très proches qui ne diffèrent que par ɓ/b, ɗ/d, ƴ/y, une voyelle longue ou une consonne double.",
            "estimated_minutes": 7,
            "max_new_lexemes": 7,
            "competency": TargetCompetency.READING,
            "source_code": "pc-gn-pular-2000",
            "source_locator": "Competence 1, Ex. A p. 4 (adapté en comparaison fuc/fuf)",
            "learner_grammar_card_fr": (
                "En pulaar/pular, une seule lettre changée transforme complètement le sens : "
                "« yettude / yettugol » (remercier, saluer) ≠ « ƴettude / ƴettugol » (prendre) ; "
                "« wallude / wallugol » (aider) ≠ « waalde / waalugol » (passer la nuit) ; "
                "« finude / finugol » (se réveiller) ≠ « fiinude / fiinugol » (fleurir) ; "
                "« yaawde / yaawugol » (être rapide) ≠ « yawde / yawugol » (mépriser) ≠ « ƴawde / ƴawugol » (grimper)."
            ),
            "linguist_grammar_card_fr": (
                "Oppositions phonémiques pan-peules attestées (Caudill & Diallo 2000 p. 4 ; Sylla 1982) : "
                "implosives vs pulmoniques (b/ɓ, d/ɗ, y/ƴ), quantité vocalique (V/VV) et gémination (C/CC). "
                "Ces contrastes expliquent pourquoi notre évaluateur orthographique signale un 'NEAR_MISS' sans confondre variante et erreur phonologique."
            ),
            "exercises": [
                {
                    "code": "a2-l9-ex1",
                    "order": 1,
                    "concept_code": "fuc:phon:minimal-y-yhook",
                    "concept_granularity": "PHONOLOGY_CONCEPT",
                    "concept_title": "Paire minimale y / ƴ (yettude vs ƴettude)",
                    "modality": "recognition_qcm",
                    "phonological_focus": "hooked_consonant",
                    "prompt_fr": "Quelle est la différence de sens entre « yettude » (y) et « ƴettude » (ƴ) ?",
                    "expected_canonical": "yettude = remercier/saluer ; ƴettude = prendre",
                    "payload": {
                        "choices": [
                            "yettude = remercier/saluer ; ƴettude = prendre",
                            "yettude = prendre ; ƴettude = remercier/saluer",
                            "Ce sont deux orthographes du même verbe",
                            "yettude = dormir ; ƴettude = se réveiller",
                        ]
                    },
                    "explanation_fr": "La consonne glottalisée « ƴ » change entièrement la racine : « yettude » (remercier, d'où « yettoode ») ≠ « ƴettude » (prendre).",
                },
                {
                    "code": "a2-l9-ex2",
                    "order": 2,
                    "concept_code": "fuc:phon:minimal-v-vv",
                    "concept_granularity": "PHONOLOGY_CONCEPT",
                    "concept_title": "Paire minimale voyelle courte / longue (finude vs fiinude)",
                    "modality": "recognition_qcm",
                    "phonological_focus": "vowel_length",
                    "prompt_fr": "« finude » signifie « se réveiller ». Que signifie « fiinude » (avec « ii » long) ?",
                    "expected_canonical": "Fleurir",
                    "payload": {"choices": ["Fleurir", "Dormir profondément", "Courir vite", "Cuisiner"]},
                    "explanation_fr": "Doubler la voyelle i → ii oppose « finude » (se réveiller) et « fiinude » (fleurir), tout comme « wallude » (aider) vs « waalde » (passer la nuit).",
                },
                {
                    "code": "a2-l9-ex3",
                    "order": 3,
                    "concept_code": "fuc:phon:minimal-b-bhook",
                    "concept_granularity": "PHONOLOGY_CONCEPT",
                    "concept_title": "Paire minimale b / ɓ (jaabaade vs jaɓɓaade)",
                    "modality": "free_written_recall",
                    "phonological_focus": "hooked_consonant",
                    "prompt_fr": "« jaabaade » = répondre. Écrivez le verbe « accueillir » (avec double ɓ implosif : ja...aade).",
                    "expected_canonical": "jaɓɓaade",
                    "payload": {"variants": ["jaɓɓagol", "jabbhaade"], "hint": "Remplacez b par ɓɓ : ja...aade"},
                    "explanation_fr": "« jaɓɓaade » (fuc) / « jaɓɓagol » (fuf) = accueillir, recevoir un hôte ; « jaabaade » = répondre.",
                },
                {
                    "code": "a2-l9-ex4",
                    "order": 4,
                    "concept_code": "fuc:phon:minimal-y-yhook",
                    "concept_granularity": "PHONOLOGY_CONCEPT",
                    "concept_title": "Paire minimale y / ƴ (yettude vs ƴettude)",
                    "modality": "free_written_recall",
                    "phonological_focus": "hooked_consonant",
                    "prompt_fr": "Écrivez le verbe « prendre » en Fuuta Tooro (infinitif en -ude, commençant par ƴ).",
                    "expected_canonical": "ƴettude",
                    "payload": {"variants": ["ƴettugol", "yhettude"], "hint": "Commence par ƴ..."},
                    "explanation_fr": "Bravo ! « ƴettude » (fuc) ↔ « ƴettugol » (fuf) = prendre.",
                },
            ],
        },
        {
            "slug": "a2-l10-extensions-comparatifs-intensificateurs",
            "order": 2,
            "title_fr": "Extensions verbales (-it-, -ir-, -an-, -in-), comparatifs et intensificateurs",
            "title_en": "Verbal extensions, comparatives and intensifiers",
            "title_fuc": "Jokke gollal, yerondiral e tiiɗtinooje",
            "objective_fr": "Reconnaître les extensions verbales pan-peules, comparer avec ɓurde et utiliser les intensificateurs expressifs.",
            "estimated_minutes": 8,
            "max_new_lexemes": 7,
            "competency": TargetCompetency.GRAMMAR_MORPHOLOGY,
            "source_code": "pc-gn-pular-2000",
            "source_locator": "Competences 5, 8 & Text 1 (pp. 37, 69–71, 89–90)",
            "learner_grammar_card_fr": (
                "La richesse du verbe peul vient de ses extensions (infixes) insérées entre le radical et la terminaison : "
                "• -it- (répétitif / réversatif) : uddude (fermer) → udditde (ouvrir) ; anndude (savoir) → annditde (se souvenir). "
                "• -ir- (manière / instrument) : taƴude (couper) → taƴirde laɓi (couper avec un couteau). "
                "• -an- (bénéfactif, « pour quelqu'un ») : soodude (acheter) → soodande mo (acheter pour lui). "
                "• -in- (causatif, « faire faire ») : anndude (savoir) → anndinde (informer). "
                "Pour comparer : verbe « ɓurde » (dépasser). Pour intensifier : « laaɓi poy » (très propre), « rawni pen » (très blanc), « ɓawli kis » (très noir)."
            ),
            "linguist_grammar_card_fr": (
                "Système dérivationnel verbal pan-peul (M. S. Diallo 1992 ; Sylla 1982 ; Caudill & Diallo 2000 pp. 69–90) : "
                "extensions -it- (réversatif/itératif), -ir-/-or- (instrumental/modal), -oy- (distantif), -id-/-od- (associatif), "
                "-an- (bénéfactif), -in- (causatif). Les idéophones intensificateurs (poy, pen, kis, kat, jip) sont lexicalement sélectifs."
            ),
            "exercises": [
                {
                    "code": "a2-l10-ex1",
                    "order": 1,
                    "concept_code": "fuc:morph:ext-it-reversative",
                    "concept_granularity": "MORPH_RULE",
                    "concept_title": "Extension verbale -it- (réversatif / répétitif)",
                    "modality": "guided_morphology",
                    "phonological_focus": "",
                    "prompt_fr": "« uddude » signifie « fermer ». Quelle forme avec l'extension réversative -it- signifie « ouvrir » ?",
                    "expected_canonical": "udditde",
                    "payload": {"choices": ["udditde", "uddinde", "uddande", "uddoyde"]},
                    "explanation_fr": "L'extension -it- inverse ou répète l'action : uddude (fermer) → udditde (ouvrir) ; arde (venir) → artude (revenir).",
                },
                {
                    "code": "a2-l10-ex2",
                    "order": 2,
                    "concept_code": "fuc:morph:ext-in-causative",
                    "concept_granularity": "MORPH_RULE",
                    "concept_title": "Extension verbale -in- (causatif)",
                    "modality": "recognition_qcm",
                    "phonological_focus": "",
                    "prompt_fr": "À partir de « anndude » (savoir), que signifie « anndinde » (avec l'extension causative -in-) ?",
                    "expected_canonical": "Informer quelqu'un (faire savoir)",
                    "payload": {
                        "choices": [
                            "Informer quelqu'un (faire savoir)",
                            "Oublier complètement",
                            "Savoir à nouveau",
                            "Aller savoir au loin",
                        ]
                    },
                    "explanation_fr": "L'extension -in- crée un verbe causatif : anndude (savoir) → anndinde (informer) ; wulde (être chaud) → wulnude (chauffer).",
                },
                {
                    "code": "a2-l10-ex3",
                    "order": 3,
                    "concept_code": "fuc:lex:intensifiers",
                    "concept_granularity": "LEXEME",
                    "concept_title": "Intensificateurs expressifs (laaɓi poy, rawni pen, ɓawli kis)",
                    "modality": "recognition_qcm",
                    "phonological_focus": "hooked_consonant",
                    "prompt_fr": "Quel idéophone intensificateur accompagne « laaɓi » (être propre / clair) pour dire « d'une propreté éclatante » ?",
                    "expected_canonical": "poy",
                    "payload": {"choices": ["poy", "kis", "jip", "kat"]},
                    "explanation_fr": "« laaɓi poy » = très propre ; « ɓawli kis » = très noir ; « ɓuuɓi jip » = très froid ; « wuli kat » = très chaud !",
                },
                {
                    "code": "a2-l10-ex4",
                    "order": 4,
                    "concept_code": "fuc:morph:ext-it-reversative",
                    "concept_granularity": "MORPH_RULE",
                    "concept_title": "Extension verbale -it- (réversatif / répétitif)",
                    "modality": "free_written_recall",
                    "phonological_focus": "",
                    "prompt_fr": "Écrivez « très propre » en pulaar (laaɓi + son intensificateur).",
                    "expected_canonical": "laaɓi poy",
                    "payload": {"variants": ["laabhi poy"], "hint": "laaɓi ..."},
                    "explanation_fr": "« laaɓi poy » ! Employer ces intensificateurs au bon endroit rend votre pulaar immédiatement naturel.",
                },
            ],
        },
    ],
}


CULTURAL_NODES_LOT3 = [
    {
        "slug": "tinndi-sagesse-du-quotidien",
        "genre": "banndol",
        "level": PedagogicalLevelCode.A2,
        "title_fr": "Proverbes (Tinndi) du voyage et de la parole",
        "title_fuc": "Tinndi e pulaareeje laawol",
        "required_concepts": ["fuc:phon:minimal-y-yhook", "fuc:morph:ext-it-reversative"],
        "min_r": 0.80,
        "min_s": 2.0,
        "source_code": "pc-gn-pular-2000",
        "source_locator": "Competences 4, 7 & 8 (pp. 24, 27, 56, 68, 70)",
        "contextual_note_fr": (
            "Quatre proverbes attestés en Pular du Fuuta Jaloo (avec des variantes très proches au Fuuta Tooro) : "
            "1) « Jon hundukko majjataa » — Qui a une bouche ne se perd jamais (p. 68). "
            "2) « Ko yahoowo feggotoo » — Seul celui qui marche trébuche (p. 70). "
            "3) « Laɓi lesataa falawal mun » — Un couteau ne peut pas tailler son propre manche (p. 24). "
            "4) « Leggal, ko waalii ka ndiyan woo, wontataa noora » — Un tronc a beau rester dans l'eau, il ne devient pas caïman (p. 27)."
        ),
    },
    {
        "slug": "ceremonies-dennaboo-dewgal-faatunde",
        "genre": "dialogue_trad",
        "level": PedagogicalLevelCode.A2,
        "title_fr": "Vœux des grandes cérémonies (Baptême, Mariage, Condoléances)",
        "title_fuc": "Duwaawu innde, dewgal e faatunde",
        "required_concepts": ["fuc:morph:ext-in-causative", "fuc:lex:intensifiers"],
        "min_r": 0.80,
        "min_s": 3.0,
        "source_code": "pc-gn-pular-2000",
        "source_locator": "Text 1 — Ceremonies, pp. 87–89",
        "contextual_note_fr": (
            "Les bénédictions (duwaawu) commencent presque toujours par « Yo Alla… » et appellent la réponse « Aamiin / Amina » : "
            "• Naissance / Baptême (innde / dennaboo) : « Yo Alla wurnu boobo on barkina » (Que Dieu accorde longue vie et bénédiction au bébé). "
            "• Condoléances (faatunde) : « Yo Alla hinno mo yaafoo » (Que Dieu lui fasse miséricorde et lui pardonne), « Men torike on muññagol » (Courage / patience). "
            "Les usages précis et formules régionales varient selon les communautés (Fuuta Tooro, Fuuta Jaloo, Maasina)."
        ),
    },
]


class Command(BaseCommand):
    help = "Charge de manière idempotente l'enrichissement massif Lot 3 (24 classes fuf, 574 alignements/Tokoraaje, Unité A2)."

    @transaction.atomic
    def handle(self, *args, **options) -> None:
        fuc = PdlVariety.objects.filter(code="fuc").first()
        fuf = PdlVariety.objects.filter(code="fuf").first()
        course = PdlCourse.objects.filter(slug="pulaar-fuuta-tooro-reference").first()
        if not fuc or not fuf or not course:
            self.stderr.write("Prérequis manquants : exécutez d'abord `init_pandialectal` et `seed_pandialectal_lot2`.")
            return

        src_fuf_guide = PdlDocumentarySource.objects.filter(code="pc-gn-pular-2000").first()
        src_bah_sih = PdlDocumentarySource.objects.filter(code="bah-sih-align").first()
        src_toko = PdlDocumentarySource.objects.filter(code="tokoraaje-xlsx").first()
        contributor = PdlContributor.objects.filter(code="equipe-editorial-kaloum24").first()
        if not (src_fuf_guide and src_bah_sih and src_toko and contributor):
            self.stderr.write("Sources Lot 2 introuvables : exécutez d'abord `seed_pandialectal_lot2`.")
            return

        # 1. Les 24 classes nominales du Fuuta Jaloo (fuf)
        created_fuf_classes = 0
        for num, marker, grade, det, plurals, allos, sem, wave, shape in FUF_24_CLASSES:
            _, created = PdlNounClass.objects.get_or_create(
                variety=fuf,
                marker=marker,
                defaults={
                    "class_number": num,
                    "canonical_initial_grade": grade,
                    "definite_determiner": det,
                    "plural_markers_json": plurals,
                    "allomorphs_json": allos,
                    "semantic_category_fr": sem,
                    "cross_variety_notes_fr": "Taxonomie Fuuta Jaloo (24 classes, Caudill & Diallo 2000 Table 4) en miroir des 22 classes Fuuta Tooro.",
                    "pedagogical_wave": wave,
                    "visual_shape_token": shape,
                    "source": src_fuf_guide,
                    "source_locator": "Table 4, pp. 114–115",
                },
            )
            created_fuf_classes += int(created)

        # 2. Import massif filtré depuis lot3_corpus.json (bulk_create idempotent)
        data_file = Path(__file__).resolve().parents[2] / "data" / "lot3_corpus.json"
        corpus = json.loads(data_file.read_text(encoding="utf-8"))
        existing_codes = set(
            PdlCrossVarietyAlignment.objects.filter(variety=fuf, semver="1.0.0").values_list("capsule_code", flat=True)
        )

        to_create: list[PdlCrossVarietyAlignment] = []
        for item in corpus.get("equivalents_bah_sih", []):
            if item["capsule_code"] in existing_codes:
                continue
            existing_codes.add(item["capsule_code"])
            to_create.append(
                PdlCrossVarietyAlignment(
                    capsule_code=item["capsule_code"],
                    anchor_variety=fuc,
                    variety=fuf,
                    semver="1.0.0",
                    anchor_text=item["anchor_text"],
                    target_text=item["target_text"],
                    meaning_fr=item["meaning_fr"],
                    relation_type=item["relation_type"],
                    common_vs_varying_note_fr=item["note_fr"],
                    transfer_tau=item["transfer_tau"],
                    ui_language_code=UiLanguage.FR,
                    pedagogical_level_code=PedagogicalLevelCode.A2,
                    target_competency=TargetCompetency.DIALECT_COMPARISON,
                    source=src_bah_sih,
                    source_locator=item["locator"],
                    contributor=contributor,
                    attribution_mode=AttributionMode.COMMUNITY_COLLECTIVE,
                    license=src_bah_sih.license,
                    linguistic_validation_status=ValidationStatus.IN_REVIEW,
                )
            )

        for item in corpus.get("tokoraaje", []):
            if item["capsule_code"] in existing_codes:
                continue
            existing_codes.add(item["capsule_code"])
            to_create.append(
                PdlCrossVarietyAlignment(
                    capsule_code=item["capsule_code"],
                    anchor_variety=fuc,
                    variety=fuf,
                    semver="1.0.0",
                    anchor_text=item["anchor_text"],
                    target_text=item["target_text"],
                    meaning_fr=item["meaning_fr"],
                    relation_type="no_direct_equivalent",
                    common_vs_varying_note_fr=item["note_fr"],
                    transfer_tau=0.0,
                    ui_language_code=UiLanguage.FR,
                    pedagogical_level_code=PedagogicalLevelCode.A2,
                    target_competency=TargetCompetency.DIALECT_COMPARISON,
                    source=src_toko,
                    source_locator=item["locator"],
                    contributor=contributor,
                    attribution_mode=AttributionMode.COMMUNITY_COLLECTIVE,
                    license=src_toko.license,
                    linguistic_validation_status=ValidationStatus.IN_REVIEW,
                )
            )

        if to_create:
            PdlCrossVarietyAlignment.objects.bulk_create(to_create, batch_size=200, ignore_conflicts=True)

        # 3. Unité 5 (A2) — Paires minimales, extensions verbales & intensificateurs
        lvl_a2 = PdlLevel.objects.get(course=course, code=PedagogicalLevelCode.A2)
        unit_a2, _ = PdlUnit.objects.update_or_create(
            slug=A2_UNIT["slug"],
            defaults={
                "level": lvl_a2,
                "order": A2_UNIT["order"],
                "title_fr": A2_UNIT["title_fr"],
                "title_en": A2_UNIT["title_en"],
                "theme_summary_fr": A2_UNIT["theme_summary_fr"],
            },
        )
        ex_count = 0
        for l_data in A2_UNIT["lessons"]:
            lesson, _ = PdlLesson.objects.update_or_create(
                slug=l_data["slug"],
                defaults={
                    "unit": unit_a2,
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
                    "pedagogical_level_code": PedagogicalLevelCode.A2,
                    "target_competency": l_data["competency"],
                    "source": src_fuf_guide,
                    "source_locator": l_data["source_locator"],
                    "contributor": contributor,
                    "attribution_mode": AttributionMode.COMMUNITY_COLLECTIVE,
                    "license": src_fuf_guide.license,
                    "linguistic_validation_status": ValidationStatus.IN_REVIEW,
                },
            )
            for ex_data in l_data["exercises"]:
                concept, _ = PdlPedagogicalConcept.objects.update_or_create(
                    code=ex_data["concept_code"],
                    defaults={
                        "variety": fuc,
                        "granularity": ex_data["concept_granularity"],
                        "level_code": PedagogicalLevelCode.A2,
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
                        "pedagogical_level_code": PedagogicalLevelCode.A2,
                        "target_competency": l_data["competency"],
                        "source": src_fuf_guide,
                        "source_locator": l_data["source_locator"],
                        "contributor": contributor,
                        "attribution_mode": AttributionMode.COMMUNITY_COLLECTIVE,
                        "license": src_fuf_guide.license,
                        "linguistic_validation_status": ValidationStatus.IN_REVIEW,
                    },
                )
                ex_count += 1

        # 4. Nouveaux nœuds culturels A2
        for n_data in CULTURAL_NODES_LOT3:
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
                    "variety": fuc,
                    "ui_language_code": UiLanguage.FR,
                    "pedagogical_level_code": n_data["level"],
                    "target_competency": TargetCompetency.CULTURAL_PRAGMATICS,
                    "source": src_fuf_guide,
                    "source_locator": n_data["source_locator"],
                    "contributor": contributor,
                    "attribution_mode": AttributionMode.COMMUNITY_COLLECTIVE,
                    "license": src_fuf_guide.license,
                    "linguistic_validation_status": ValidationStatus.IN_REVIEW,
                    "cultural_validation_status": CulturalValidationStatus.PENDING,
                },
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Lot 3 Pandialectal initialisé : {created_fuf_classes} classes fuf créées "
                f"({PdlNounClass.objects.filter(variety=fuf).count()}/24), "
                f"{len(to_create)} capsules Comparer/Tokoraaje ajoutées "
                f"(total={PdlCrossVarietyAlignment.objects.count()}), "
                f"Unité A2 ({ex_count} exercices) et {len(CULTURAL_NODES_LOT3)} nœuds culturels."
            )
        )
