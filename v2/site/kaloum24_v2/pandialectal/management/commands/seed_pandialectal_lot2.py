"""Seeder idempotent Lot 2 — Contenus sourcés Pré-A1 / A1, Module Comparer, Tokoraaje et Arbre culturel.

Règles strictes respectées :
- Zéro forme Pulaar inventée : chaque énoncé est sourcé dans le corpus documentaire local
  (Peace Corps Mauritania P.DOT `fuc`, Caudill & Diallo 2000 `fuf`, Oumar Bah ↔ Abuu Sih
  `liste_gemini_etape_1.csv`, `TOKORAAJE.xlsx`, `Pulaareeje`).
- Aucun contenu n'est marqué `published` par script : tout démarre en `under_review`
  en attendant la double validation humaine (locuteur natif + comité linguistique).
- Idempotent : peut être exécuté à chaque déploiement dans `build.sh`.
"""
from __future__ import annotations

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
    PdlLicense,
    PdlPedagogicalConcept,
    PdlUnit,
    PdlVariety,
    PedagogicalLevelCode,
    TargetCompetency,
    UiLanguage,
    ValidationStatus,
)


SOURCES_LOT2 = [
    {
        "code": "pc-mr-pulaar",
        "title": "Introduction to Pulaar — Peace Corps Mauritania (P.DOT Lessons 1–10)",
        "authors": "Peace Corps Mauritania",
        "publication_year": 2015,
        "variety_code": "fuc",
        "rights_status": "public_domain",
        "url": "https://www.livelingua.com/courses/Pulaar",
        "license_code": "CC0-1.0",
        "notes": "Source vérifiée localement (MR_Pulaar_Language_Lessons.pdf, 16 p.). Graphie normalisée NFC SN-2005 à la saisie.",
    },
    {
        "code": "pc-gn-pular-2000",
        "title": "Learner's Guide to Pular (Fuuta Jallon) — 2nd Edition",
        "authors": "Herb Caudill & Ousmane Besseko Diallo (d'après Alfa Oumar Kona Baldé)",
        "publication_year": 2000,
        "variety_code": "fuf",
        "rights_status": "public_domain",
        "url": "https://ibamba.net/pular/",
        "license_code": "CC0-1.0",
        "notes": "Source vérifiée localement (peace-corps-pulaar-manuel-2015.pdf, 127 p., 9 compétences + 4 textes).",
    },
    {
        "code": "bah-sih-align",
        "title": "Alignement lexical Oumar Bah (Pular Fuuta Jaloo) ↔ Abuu Sih (Saggitorde Mawnde Fuuta Tooro)",
        "authors": "Oumar Bah ; Abuu Sih (alignement liste_gemini_etape_1.csv)",
        "publication_year": 2026,
        "variety_code": "fuc",
        "rights_status": "to_check",
        "url": "",
        "license_code": "TO-CHECK",
        "notes": "2 609 paires alignées dont 217 équivalents FT donnés par Oumar Bah et 1 097 correspondances verbales -gol/-de. Relecture native obligatoire avant publication.",
    },
    {
        "code": "tokoraaje-xlsx",
        "title": "Tokoraaje — Karfe pular : faux-amis et homonymes Fuuta Jaloo ↔ Fulfulde",
        "authors": "Compilation communautaire (TOKORAAJE.xlsx)",
        "publication_year": None,
        "variety_code": "fuf",
        "rights_status": "to_check",
        "url": "",
        "license_code": "TO-CHECK",
        "notes": "Environ 380 entrées comparant les sens divergents entre Fuuta Jaloo et Fulfulde. À relire par locuteurs natifs.",
    },
    {
        "code": "pulaareeje-2014",
        "title": "Pulaareeje — Les proverbes en langue peule (Bamako 2004 / Kayes 2014)",
        "authors": "Collectif Pulaareeje",
        "publication_year": 2014,
        "variety_code": "fuc",
        "rights_status": "to_check",
        "url": "",
        "license_code": "TO-CHECK",
        "notes": "Recueil vérifié localement (Pulaareeje.pdf, 29 p.). Usage pédagogique restreint en attente de vérification des droits et validation culturelle.",
    },
]


UNITS_AND_LESSONS = [
    {
        "level": PedagogicalLevelCode.PRE_A1,
        "slug": "pre-a1-u1-sons-salutations",
        "order": 1,
        "title_fr": "Unité 1 — Sons, lettres spéciales et salutations",
        "title_en": "Unit 1 — Sounds, special letters and greetings",
        "theme_summary_fr": "Apprivoiser ɓ, ɗ, ŋ, ñ, ƴ, les voyelles longues et les salutations selon le moment de la journée.",
        "lessons": [
            {
                "slug": "pre-a1-l1-alphabet-crochets",
                "order": 1,
                "title_fr": "L'alphabet pulaar et les 5 lettres spéciales",
                "title_en": "The Pulaar alphabet and the 5 special letters",
                "title_fuc": "Abajada Pulaar e alkule joy keertiiɗe",
                "objective_fr": "Reconnaître et saisir ɓ, ɗ, ŋ, ñ, ƴ et distinguer voyelles courtes et longues.",
                "estimated_minutes": 6,
                "max_new_lexemes": 6,
                "competency": TargetCompetency.READING,
                "source_code": "PC-MR-PULAAR",
                "source_locator": "Lesson 1, pp. 2–3",
                "learner_grammar_card_fr": (
                    "Le pulaar s'écrit comme il se prononce (1 lettre = 1 son). "
                    "Cinq lettres spéciales méritent votre attention dès le début : "
                    "ɓ (b implosif), ɗ (d implosif), ŋ (ng comme dans « parking »), "
                    "ñ (gn comme dans « montagne ») et ƴ (y glottalisé). "
                    "Doubler une voyelle (aa, ee, ii, oo, uu) change le sens du mot !"
                ),
                "linguist_grammar_card_fr": (
                    "Norme SN-2005 (Décret sénégalais 2005-988, UTF-8 NFC). "
                    "Implosives : ɓ [ɓ], ɗ [ɗ], ƴ [ʄ/ʔj] ; nasales : ñ [ɲ], ŋ [ŋ] ; "
                    "prénasalisées initiales : mb, nd, ng, nj. "
                    "Opposition phonémique de quantité vocalique (V vs VV) et gémination consonantique (C vs CC)."
                ),
                "exercises": [
                    {
                        "code": "pre-a1-l1-ex1",
                        "order": 1,
                        "concept_code": "fuc:phon:hooked-letters",
                        "concept_granularity": "PHONOLOGY_CONCEPT",
                        "concept_title": "Lettres spéciales ɓ, ɗ, ŋ, ñ, ƴ",
                        "modality": "recognition_qcm",
                        "phonological_focus": "hooked_consonant",
                        "prompt_fr": "Quelle lettre pulaar note le son « gn » (comme dans « montagne ») selon la norme SN-2005 ?",
                        "expected_canonical": "ñ",
                        "payload": {"choices": ["ñ", "ŋ", "ƴ", "ɗ"]},
                        "explanation_fr": "« ñ » note la nasale palatale [ɲ] (comme « ñalawma », le jour). « ny » est une variante ancienne acceptée en tolérance mais « ñ » est la forme canonique SN-2005.",
                    },
                    {
                        "code": "pre-a1-l1-ex2",
                        "order": 2,
                        "concept_code": "fuc:phon:vowel-length",
                        "concept_granularity": "PHONOLOGY_CONCEPT",
                        "concept_title": "Voyelles longues (aa, ee, ii, oo, uu)",
                        "modality": "recognition_qcm",
                        "phonological_focus": "vowel_length",
                        "prompt_fr": "En pulaar, pourquoi écrit-on deux voyelles dans « maayo » (fleuve) ou « ñaawoore » ?",
                        "expected_canonical": "Pour marquer une voyelle longue qui distingue le sens",
                        "payload": {
                            "choices": [
                                "Pour marquer une voyelle longue qui distingue le sens",
                                "Pour marquer l'accent tonique uniquement",
                                "C'est une décoration orthographique sans effet",
                                "Pour indiquer le pluriel",
                            ]
                        },
                        "explanation_fr": "La longueur vocalique est distinctive en pulaar : doubler une voyelle (aa, ee, ii, oo, uu) allonge réellement le son et peut changer complètement le mot.",
                    },
                    {
                        "code": "pre-a1-l1-ex3",
                        "order": 3,
                        "concept_code": "fuc:phon:hooked-letters",
                        "concept_granularity": "PHONOLOGY_CONCEPT",
                        "concept_title": "Lettres spéciales ɓ, ɗ, ŋ, ñ, ƴ",
                        "modality": "free_written_recall",
                        "phonological_focus": "hooked_consonant",
                        "prompt_fr": "Utilisez le ruban clavier ci-dessous pour écrire le mot pulaar pour « famille » : ɓesngu.",
                        "expected_canonical": "ɓesngu",
                        "payload": {"variants": ["bhesngu"], "hint": "Commence par le b implosif ɓ."},
                        "explanation_fr": "Bravo ! « ɓesngu » commence par « ɓ » (b implosif) et contient la prénasalisée « ng ».",
                    },
                ],
            },
            {
                "slug": "pre-a1-l2-salutations-journee",
                "order": 2,
                "title_fr": "Saluer selon le moment de la journée",
                "title_en": "Greeting by time of day",
                "title_fuc": "Calminaali ñalawma",
                "objective_fr": "Saluer le matin, l'après-midi et le soir, et répondre « Jam tan ».",
                "estimated_minutes": 7,
                "max_new_lexemes": 7,
                "competency": TargetCompetency.LISTENING,
                "source_code": "PC-MR-PULAAR",
                "source_locator": "Lesson 3, p. 6",
                "learner_grammar_card_fr": (
                    "En pulaar du Fuuta Tooro, la salutation commence souvent par « Assalaa Maaleykum » "
                    "(réponse : « Maaleykum Salaam »), suivie du souhait de paix selon le moment : "
                    "« Jam waali » (matin), « Jam ñalli » (après-midi), « Jam hiiri » (soir). "
                    "La réponse universelle aux questions de nouvelles est « Jam tan » (la paix seulement)."
                ),
                "linguist_grammar_card_fr": (
                    "Les verbes « waalde » (passer la nuit), « ñallude » (passer la journée) et « hiirde » "
                    "(passer la soirée) forment les salutations rituelles à l'accompli avec sujet « jam » (paix)."
                ),
                "exercises": [
                    {
                        "code": "pre-a1-l2-ex1",
                        "order": 1,
                        "concept_code": "fuc:utt:jam-waali",
                        "concept_granularity": "UTTERANCE",
                        "concept_title": "Salutation du matin : Jam waali",
                        "modality": "recognition_qcm",
                        "phonological_focus": "",
                        "prompt_fr": "Comment saluer quelqu'un le matin en pulaar du Fuuta Tooro ?",
                        "expected_canonical": "Jam waali",
                        "payload": {"choices": ["Jam waali", "Jam hiiri", "Haa janngo", "Mbaalen e jam"]},
                        "explanation_fr": "« Jam waali » signifie littéralement « la paix a passé la nuit » (Bonjour le matin).",
                    },
                    {
                        "code": "pre-a1-l2-ex2",
                        "order": 2,
                        "concept_code": "fuc:utt:jam-tan",
                        "concept_granularity": "UTTERANCE",
                        "concept_title": "Réponse rituelle : Jam tan",
                        "modality": "free_written_recall",
                        "phonological_focus": "",
                        "prompt_fr": "On vous demande « On ngoni e jam? » (Êtes-vous en paix ?). Répondez « La paix seulement » en pulaar.",
                        "expected_canonical": "Jam tan",
                        "payload": {"variants": ["Jam tun"], "hint": "Deux mots courts : Jam ..."},
                        "explanation_fr": "« Jam tan » est la réponse canonique au Fuuta Tooro (« Jam tun » au Fuuta Jaloo).",
                    },
                    {
                        "code": "pre-a1-l2-ex3",
                        "order": 3,
                        "concept_code": "fuc:utt:no-mbadaa",
                        "concept_granularity": "UTTERANCE",
                        "concept_title": "Demander des nouvelles : No mbaɗ-aa?",
                        "modality": "free_written_recall",
                        "phonological_focus": "hooked_consonant",
                        "prompt_fr": "Écrivez « Comment vas-tu ? » en pulaar du Fuuta Tooro (pensez au ɗ implosif).",
                        "expected_canonical": "No mbaɗ-aa?",
                        "payload": {"variants": ["No mbaɗaa?", "No mbaɗaa", "No mbaɗ-aa"], "hint": "No mba..."},
                        "explanation_fr": "« No mbaɗ-aa? » utilise le verbe « waɗde » (faire) avec mutation initiale w → mb devant le pronom inversé -aa.",
                    },
                    {
                        "code": "pre-a1-l2-ex4",
                        "order": 4,
                        "concept_code": "fuc:utt:jam-nalli",
                        "concept_granularity": "UTTERANCE",
                        "concept_title": "Salutation de l'après-midi : Jam ñalli",
                        "modality": "recognition_qcm",
                        "phonological_focus": "hooked_consonant",
                        "prompt_fr": "Vous rencontrez un voisin à 15h. Quelle salutation choisissez-vous ?",
                        "expected_canonical": "Jam ñalli",
                        "payload": {"choices": ["Jam ñalli", "Jam waali", "Jam hiiri", "Ngonen e jam"]},
                        "explanation_fr": "« Jam ñalli » s'emploie l'après-midi (du verbe « ñallude », passer la journée) ; « Jam hiiri » s'emploie le soir.",
                    },
                ],
            },
        ],
    },
    {
        "level": PedagogicalLevelCode.PRE_A1,
        "slug": "pre-a1-u2-presenter-conge",
        "order": 2,
        "title_fr": "Unité 2 — Se présenter et prendre congé",
        "title_en": "Unit 2 — Introducing yourself and taking leave",
        "theme_summary_fr": "Dire son prénom, son nom de famille (yettoode), son origine et souhaiter la paix en partant.",
        "lessons": [
            {
                "slug": "pre-a1-l3-se-presenter",
                "order": 1,
                "title_fr": "Dire son nom, son patronyme et son origine",
                "title_en": "Saying your name, surname and origin",
                "title_fuc": "Innde, yettoode e njeyaandi",
                "objective_fr": "Demander et donner son nom, son patronyme (yettoode) et son pays d'origine.",
                "estimated_minutes": 7,
                "max_new_lexemes": 6,
                "competency": TargetCompetency.WRITING,
                "source_code": "PC-MR-PULAAR",
                "source_locator": "Lesson 8, p. 12",
                "learner_grammar_card_fr": (
                    "Pour se présenter au Fuuta Tooro : « Mbiyetee-mi ko [Prénom] » (Je m'appelle…), "
                    "« Yettoode am ko [Nom] » (Mon nom de famille est…), "
                    "« Njeyaa-mi ko [Pays/Ville] » (Je suis originaire de…). "
                    "Pour poser la question : « Hol no mbiyete-ɗaa? » et « Holto njeye-ɗaa? »."
                ),
                "linguist_grammar_card_fr": (
                    "Focalisation par la particule « ko » + pronom sujet suffixé inversé (-mi, -ɗaa) "
                    "déclenchant la mutation au grade III prénasalisé : wiy- → mbiyetee-mi ; jey- → njeyaa-mi."
                ),
                "exercises": [
                    {
                        "code": "pre-a1-l3-ex1",
                        "order": 1,
                        "concept_code": "fuc:utt:mbiyetee-mi",
                        "concept_granularity": "UTTERANCE",
                        "concept_title": "Se présenter : Mbiyetee-mi ko…",
                        "modality": "recognition_qcm",
                        "phonological_focus": "",
                        "prompt_fr": "Comment demander « Comment t'appelles-tu ? » en pulaar du Fuuta Tooro ?",
                        "expected_canonical": "Hol no mbiyete-ɗaa?",
                        "payload": {
                            "choices": [
                                "Hol no mbiyete-ɗaa?",
                                "Holto paaɗaa?",
                                "Hol yettoode maa?",
                                "No ɓesngu maa waɗi?",
                            ]
                        },
                        "explanation_fr": "« Hol no mbiyete-ɗaa? » demande le prénom ; « Hol yettoode maa? » demande le nom de famille (patronyme).",
                    },
                    {
                        "code": "pre-a1-l3-ex2",
                        "order": 2,
                        "concept_code": "fuc:utt:yettoode-am",
                        "concept_granularity": "UTTERANCE",
                        "concept_title": "Donner son patronyme : Yettoode am ko…",
                        "modality": "free_written_recall",
                        "phonological_focus": "",
                        "prompt_fr": "Complétez pour dire « Mon nom de famille est Sall » : « ... Sall ».",
                        "expected_canonical": "Yettoode am ko Sall",
                        "payload": {"variants": ["Yettoode am ko Sall."], "hint": "Yettoode am ko ..."},
                        "explanation_fr": "« Yettoode » désigne le patronyme (ex. Sall, Ba, Diallo, Sy). « am » = mon/ma ; « ko » introduit l'information focalisée.",
                    },
                    {
                        "code": "pre-a1-l3-ex3",
                        "order": 3,
                        "concept_code": "fuc:utt:njeyaa-mi",
                        "concept_granularity": "UTTERANCE",
                        "concept_title": "Dire son origine : Njeyaa-mi ko…",
                        "modality": "recognition_qcm",
                        "phonological_focus": "",
                        "prompt_fr": "Que signifie « Alaa, mi jeyaaka Amerik » ?",
                        "expected_canonical": "Non, je ne suis pas d'Amérique",
                        "payload": {
                            "choices": [
                                "Non, je ne suis pas d'Amérique",
                                "Oui, je viens d'Amérique",
                                "Je vais en Amérique demain",
                                "Mon ami est d'Amérique",
                            ]
                        },
                        "explanation_fr": "« Alaa » = non ; « -aaka » est la marque du passif accompli négatif (« jeyaaka » = n'est pas originaire de).",
                    },
                ],
            },
            {
                "slug": "pre-a1-l4-prendre-conge",
                "order": 2,
                "title_fr": "Prendre congé et souhaiter la paix",
                "title_en": "Taking leave and wishing peace",
                "title_fuc": "Ceergal e duwaawu jam",
                "objective_fr": "Dire au revoir selon le moment et fixer un rendez-vous (demain, ce soir).",
                "estimated_minutes": 5,
                "max_new_lexemes": 6,
                "competency": TargetCompetency.SPEAKING,
                "source_code": "PC-MR-PULAAR",
                "source_locator": "Lesson 9, p. 13",
                "learner_grammar_card_fr": (
                    "Pour prendre congé, on utilise souvent l'impératif inclusif en « -en » (nous incluant l'interlocuteur) : "
                    "« Ngonen e jam! » (Restons en paix), « Njiiden e jam! » (Revoyons-nous en paix), "
                    "« Ñallen e jam » (Passons la journée en paix), « Mbaalen e jam » (Bonne nuit). "
                    "« Haa janngo » = À demain."
                ),
                "linguist_grammar_card_fr": (
                    "Cohorte impérative/subjonctive 1re personne pluriel inclusif (-en) déclenchant la mutation "
                    "au grade III prénasalisé en Fuuta Tooro : won- → ngonen, yiid- → njiiden, waal- → mbaalen."
                ),
                "exercises": [
                    {
                        "code": "pre-a1-l4-ex1",
                        "order": 1,
                        "concept_code": "fuc:utt:mbaalen-e-jam",
                        "concept_granularity": "UTTERANCE",
                        "concept_title": "Souhaiter bonne nuit : Mbaalen e jam",
                        "modality": "recognition_qcm",
                        "phonological_focus": "",
                        "prompt_fr": "Quelle formule emploie-t-on le soir pour souhaiter une bonne nuit en Fuuta Tooro ?",
                        "expected_canonical": "Mbaalen e jam",
                        "payload": {"choices": ["Mbaalen e jam", "Jam waali", "Haa kikiiɗe", "Ko mi jannginoowo"]},
                        "explanation_fr": "« Mbaalen e jam » (du verbe « waalde », passer la nuit, avec mutation w → mb au pluriel en Fuuta Tooro).",
                    },
                    {
                        "code": "pre-a1-l4-ex2",
                        "order": 2,
                        "concept_code": "fuc:utt:haa-janngo",
                        "concept_granularity": "UTTERANCE",
                        "concept_title": "Dire à demain : Haa janngo",
                        "modality": "free_written_recall",
                        "phonological_focus": "",
                        "prompt_fr": "Écrivez « À demain » en pulaar du Fuuta Tooro.",
                        "expected_canonical": "Haa janngo",
                        "payload": {"variants": ["Haa jaŋngo"], "hint": "Haa ..."},
                        "explanation_fr": "« Haa » = jusqu'à ; « janngo » = demain. On peut préciser « Haa janngo subaka » (À demain matin).",
                    },
                    {
                        "code": "pre-a1-l4-ex3",
                        "order": 3,
                        "concept_code": "fuc:utt:ngonen-e-jam",
                        "concept_granularity": "UTTERANCE",
                        "concept_title": "Au revoir : Ngonen e jam",
                        "modality": "free_written_recall",
                        "phonological_focus": "",
                        "prompt_fr": "Écrivez « Restons en paix ! » (Au revoir) en pulaar.",
                        "expected_canonical": "Ngonen e jam",
                        "payload": {"variants": ["Ngonen e jam!"], "hint": "Du verbe wonde → Ngonen ..."},
                        "explanation_fr": "« Ngonen e jam! » est l'une des formules d'au revoir les plus chaleureuses et fréquentes.",
                    },
                ],
            },
        ],
    },
    {
        "level": PedagogicalLevelCode.A1,
        "slug": "a1-u3-pronoms-famille-nombres",
        "order": 1,
        "title_fr": "Unité 3 — Pronoms, famille et nombres",
        "title_en": "Unit 3 — Pronouns, family and numbers",
        "theme_summary_fr": "Maîtriser les 7 pronoms sujets (dont en vs min), la famille et la première mutation singulier/pluriel.",
        "lessons": [
            {
                "slug": "a1-l5-pronoms-famille-mutation",
                "order": 1,
                "title_fr": "Pronoms sujets, famille et mutation au pluriel",
                "title_en": "Subject pronouns, family and plural mutation",
                "title_fuc": "Lomtindeeji e ɓesngu",
                "objective_fr": "Distinguer « en » (nous inclusif) et « min » (nous exclusif), et observer la mutation singulier → pluriel.",
                "estimated_minutes": 8,
                "max_new_lexemes": 7,
                "competency": TargetCompetency.GRAMMAR_MORPHOLOGY,
                "source_code": "PC-MR-PULAAR",
                "source_locator": "Lesson 2, pp. 4–5",
                "learner_grammar_card_fr": (
                    "Les 7 pronoms sujets simples : Mi (je), A (tu), O (il/elle), "
                    "En (nous — en t'incluant), Min (nous — sans toi), On (vous), Ɓe (ils/elles). "
                    "Regardez comment la première lettre change du singulier (classe o) au pluriel humain (classe ɓe) : "
                    "Debbo → Rewɓe (femme/femmes, d ↔ r), Gorko → Worɓe (homme/hommes, g ↔ w), Cukalel → Sukaaɓe (enfant/enfants, c ↔ s)."
                ),
                "linguist_grammar_card_fr": (
                    "Alternance consonantique initiale régie par la classe nominale : "
                    "classe o (grade II occlusif : debbo, gorko) vs classe ɓe (grade I continu : rewɓe, worɓe, sukaaɓe). "
                    "Distinction pronominale inclusive/exclusive (en vs min) attestée dans l'ensemble de l'aire peule."
                ),
                "exercises": [
                    {
                        "code": "a1-l5-ex1",
                        "order": 1,
                        "concept_code": "fuc:gram:en-vs-min",
                        "concept_granularity": "GRAMMAR_RULE",
                        "concept_title": "Nous inclusif (en) vs exclusif (min)",
                        "modality": "recognition_qcm",
                        "phonological_focus": "",
                        "prompt_fr": "Vous parlez à un ami et vous dites « Nous (toi et moi) allons manger ». Quel pronom utilisez-vous ?",
                        "expected_canonical": "En",
                        "payload": {"choices": ["En", "Min", "On", "Ɓe"]},
                        "explanation_fr": "« En » inclut la personne à qui l'on parle ; « Min » l'exclut (ex. moi et ma famille, sans toi).",
                    },
                    {
                        "code": "a1-l5-ex2",
                        "order": 2,
                        "concept_code": "fuc:morph:gorko-worbe",
                        "concept_granularity": "MORPH_RULE",
                        "concept_title": "Mutation humaine o → ɓe (gorko / worɓe, debbo / rewɓe)",
                        "modality": "guided_morphology",
                        "phonological_focus": "hooked_consonant",
                        "prompt_fr": "Au singulier on dit « debbo » (une femme). Quel est le pluriel (classe ɓe, avec mutation d → r) ?",
                        "expected_canonical": "rewɓe",
                        "payload": {"choices": ["rewɓe", "debɓe", "worɓe", "sukaaɓe"]},
                        "explanation_fr": "Debbo → Rewɓe (d → r et suffixe -ɓe). De même, Gorko → Worɓe (g → w et suffixe -ɓe) !",
                    },
                    {
                        "code": "a1-l5-ex3",
                        "order": 3,
                        "concept_code": "fuc:morph:gorko-worbe",
                        "concept_granularity": "MORPH_RULE",
                        "concept_title": "Mutation humaine o → ɓe (gorko / worɓe, debbo / rewɓe)",
                        "modality": "free_written_recall",
                        "phonological_focus": "hooked_consonant",
                        "prompt_fr": "Écrivez le pluriel de « gorko » (un homme) en utilisant le ruban clavier pour « ɓ ».",
                        "expected_canonical": "worɓe",
                        "payload": {"variants": ["worɓe", "worbhe"], "hint": "g devient w, puis suffixe -ɓe."},
                        "explanation_fr": "Parfait ! Gorko (grade occlusif g) devient Worɓe (grade continu w + classe humaine plurielle ɓe).",
                    },
                ],
            },
            {
                "slug": "a1-l6-nombres-jours",
                "order": 2,
                "title_fr": "Compter de 1 à 20 et les jours de la semaine",
                "title_en": "Counting 1 to 20 and days of the week",
                "title_fuc": "Limooje e ñalɗi yontere",
                "objective_fr": "Utiliser les nombres de 1 à 20 (base 5 + 10) et situer un jour de la semaine.",
                "estimated_minutes": 7,
                "max_new_lexemes": 7,
                "competency": TargetCompetency.LEXICON,
                "source_code": "PC-MR-PULAAR",
                "source_locator": "Lessons 4 & 7, pp. 7 & 11",
                "learner_grammar_card_fr": (
                    "De 1 à 5 : goo, ɗiɗi, tati, nayi, joyi. "
                    "De 6 à 9, le pulaar additionne à partir de 5 (jee-) : jeegom (6), jeeɗiɗi (7 = 5+2), "
                    "jeetati (8 = 5+3), jeenayi (9 = 5+4). 10 = sappo ; 20 = noogaas. "
                    "Jours de la semaine : Altine (lundi), Talaata, Alarba, Alkamisa, Aljumaa, Aset, Alet."
                ),
                "linguist_grammar_card_fr": (
                    "Système numéral quinaire-décimal (base 5 pour 6–9 : jee- + 1..4 ; base 10 : sappo e X). "
                    "Les noms de jours sont des emprunts anciens intégrés (arabe/wolof), invariables en début de syntagme temporel."
                ),
                "exercises": [
                    {
                        "code": "a1-l6-ex1",
                        "order": 1,
                        "concept_code": "fuc:lex:numbers-1-20",
                        "concept_granularity": "LEXEME",
                        "concept_title": "Nombres 1 à 20 (système quinaire-décimal)",
                        "modality": "recognition_qcm",
                        "phonological_focus": "hooked_consonant",
                        "prompt_fr": "Comment dit-on « sept (7) » en pulaar (5 + 2) ?",
                        "expected_canonical": "jeeɗiɗi",
                        "payload": {"choices": ["jeeɗiɗi", "jeetati", "jeegom", "jeenayi"]},
                        "explanation_fr": "« jee- » (5) + « ɗiɗi » (2) = « jeeɗiɗi » (7). « jeetati » = 8 (5+3), « jeenayi » = 9 (5+4).",
                    },
                    {
                        "code": "a1-l6-ex2",
                        "order": 2,
                        "concept_code": "fuc:lex:numbers-1-20",
                        "concept_granularity": "LEXEME",
                        "concept_title": "Nombres 1 à 20 (système quinaire-décimal)",
                        "modality": "free_written_recall",
                        "phonological_focus": "hooked_consonant",
                        "prompt_fr": "Écrivez « douze (12) » en pulaar (10 et 2).",
                        "expected_canonical": "sappo e ɗiɗi",
                        "payload": {"variants": ["sappo e didi", "sappo e dhidhi"], "hint": "sappo e ..."},
                        "explanation_fr": "« sappo e ɗiɗi » = 10 et 2 = 12 (avec ɗ implosif dans « ɗiɗi »).",
                    },
                    {
                        "code": "a1-l6-ex3",
                        "order": 3,
                        "concept_code": "fuc:lex:days-of-week",
                        "concept_granularity": "LEXEME",
                        "concept_title": "Jours de la semaine et fréquence (fof)",
                        "modality": "recognition_qcm",
                        "phonological_focus": "",
                        "prompt_fr": "Que signifie « Ñalawma fof » ?",
                        "expected_canonical": "Tous les jours",
                        "payload": {"choices": ["Tous les jours", "Vendredi prochain", "Une semaine", "Cette nuit"]},
                        "explanation_fr": "« Ñalawma » = jour ; « fof » = tout/chaque (au Fuuta Jaloo : « fow »). « Subaka fof » = tous les matins.",
                    },
                ],
            },
        ],
    },
    {
        "level": PedagogicalLevelCode.A1,
        "slug": "a1-u4-quotidien-classes-lieux",
        "order": 2,
        "title_fr": "Unité 4 — Objets, repas, classes fréquentes et lieux",
        "title_en": "Unit 4 — Objects, food, frequent noun classes and places",
        "theme_summary_fr": "Découvrir les liquides (classe ɗam), les objets usuels (nde, ngal) et exprimer ses besoins essentiels.",
        "lessons": [
            {
                "slug": "a1-l7-liquides-objets-classes",
                "order": 1,
                "title_fr": "Boissons, repas et premières classes nominales",
                "title_en": "Drinks, food and first noun classes",
                "title_fuc": "Ndiyam, kosam e kuutorɗe",
                "objective_fr": "Reconnaître la classe ɗam (liquides : ndiyam, kosam) et les objets fréquents (deftere, bindirgal).",
                "estimated_minutes": 7,
                "max_new_lexemes": 7,
                "competency": TargetCompetency.GRAMMAR_MORPHOLOGY,
                "source_code": "PC-MR-PULAAR",
                "source_locator": "Lesson 5, pp. 8–9",
                "learner_grammar_card_fr": (
                    "En pulaar, les noms appartiennent à des classes reconnaissables par leur fin de mot et leur déterminant placé après le nom : "
                    "les liquides sont dans la classe « ɗam » : ndiyam ɗam (l'eau), kosam ɗam (le lait), lamɗam ɗam (le sel). "
                    "Les objets longs ou en bois/outils sont souvent en « ngal » : bindirgal ngal (le stylo), pitirgal ngal (le balai). "
                    "Un livre se dit « deftere » (classe « nde » : deftere nde)."
                ),
                "linguist_grammar_card_fr": (
                    "Introduction progressive des classes nominales (vague 2, A1) : "
                    "classe ɗam (liquides et masses, grade III prénasalisé : ndiyam), "
                    "classe ngal (instruments dérivés en -ir-gal : bind-ir-gal), classe nde (deftere nde). "
                    "Le déterminant défini est postposé en Fuuta Tooro (ndiyam ɗam, deftere nde)."
                ),
                "exercises": [
                    {
                        "code": "a1-l7-ex1",
                        "order": 1,
                        "concept_code": "fuc:class:dam-liquids",
                        "concept_granularity": "NOUN_CLASS",
                        "concept_title": "Classe nominale ɗam (liquides : ndiyam, kosam)",
                        "modality": "guided_morphology",
                        "phonological_focus": "hooked_consonant",
                        "prompt_fr": "Quel déterminant défini postposé s'accorde avec « ndiyam » (l'eau) et « kosam » (le lait) ?",
                        "expected_canonical": "ɗam",
                        "payload": {"choices": ["ɗam", "nde", "ngal", "ɓe"]},
                        "explanation_fr": "« Ndiyam ɗam » (l'eau) et « Kosam ɗam » (le lait) appartiennent tous deux à la classe des liquides « ɗam » !",
                    },
                    {
                        "code": "a1-l7-ex2",
                        "order": 2,
                        "concept_code": "fuc:lex:deftere-bindirgal",
                        "concept_granularity": "LEXEME",
                        "concept_title": "Objets d'étude : deftere, bindirgal",
                        "modality": "recognition_qcm",
                        "phonological_focus": "",
                        "prompt_fr": "Que signifie « bindirgal » (construit sur la racine « winnd- », écrire, + -ir-gal) ?",
                        "expected_canonical": "Un stylo / instrument pour écrire",
                        "payload": {
                            "choices": [
                                "Un stylo / instrument pour écrire",
                                "Un livre",
                                "Une table",
                                "Une fenêtre",
                            ]
                        },
                        "explanation_fr": "En pulaar, le suffixe instrumental « -irgal » (classe ngal) sert à nommer un outil : bindirgal (stylo), pitirgal (balai).",
                    },
                    {
                        "code": "a1-l7-ex3",
                        "order": 3,
                        "concept_code": "fuc:class:dam-liquids",
                        "concept_granularity": "NOUN_CLASS",
                        "concept_title": "Classe nominale ɗam (liquides : ndiyam, kosam)",
                        "modality": "free_written_recall",
                        "phonological_focus": "hooked_consonant",
                        "prompt_fr": "Écrivez « l'eau » (nom + déterminant défini de classe ɗam) en pulaar.",
                        "expected_canonical": "ndiyam ɗam",
                        "payload": {"variants": ["ndiyam dham"], "hint": "ndiyam ..."},
                        "explanation_fr": "« ndiyam ɗam » — l'accord en classe nominale est le cœur de la grammaire pulaar !",
                    },
                ],
            },
            {
                "slug": "a1-l8-lieux-besoins-quotidiens",
                "order": 2,
                "title_fr": "Lieux et besoins essentiels du quotidien",
                "title_en": "Places and everyday needs",
                "title_fuc": "Nokkuuje e haajuuji ñalawma",
                "objective_fr": "Dire où l'on va et exprimer la faim, la soif, la fatigue et la météo.",
                "estimated_minutes": 7,
                "max_new_lexemes": 7,
                "competency": TargetCompetency.SPEAKING,
                "source_code": "PC-MR-PULAAR",
                "source_locator": "Lessons 6 & 10, pp. 10 & 14",
                "learner_grammar_card_fr": (
                    "Exprimer un état : « Mi heyi » (j'ai faim) / « Mi heyaani » (je n'ai pas faim), "
                    "« Mi omii » (j'ai soif) / « Mi omaani », « Mi tampii » (je suis fatigué·e). "
                    "Remarquez la négation de l'accompli actif en « -aani » ! "
                    "Demander la destination : « Holto paaɗaa? » → « Paa-mi ko galle » (Je vais à la maison)."
                ),
                "linguist_grammar_card_fr": (
                    "Opposition aspectuelle accompli affirmatif (-ii) vs accompli négatif (-aani) pour les verbes d'état "
                    "(heyi/heyaani, omii/omaani, wuli/wulaani, jaangi/jaangaani). "
                    "Verbe « faade » (se diriger vers) : mutation f → p au grade II avec pronom inversé (paaɗaa, paa-mi)."
                ),
                "exercises": [
                    {
                        "code": "a1-l8-ex1",
                        "order": 1,
                        "concept_code": "fuc:gram:negation-aani",
                        "concept_granularity": "GRAMMAR_RULE",
                        "concept_title": "Négation de l'accompli en -aani",
                        "modality": "guided_morphology",
                        "phonological_focus": "",
                        "prompt_fr": "« Mi omii » signifie « J'ai soif ». Comment dire « Je n'ai pas soif » ?",
                        "expected_canonical": "Mi omaani",
                        "payload": {"choices": ["Mi omaani", "Mi omii alaa", "Mi heyaani", "Ina wuli"]},
                        "explanation_fr": "À l'accompli actif, le suffixe affirmatif « -ii » devient « -aani » à la négation : Mi omii → Mi omaani ; Mi heyi → Mi heyaani.",
                    },
                    {
                        "code": "a1-l8-ex2",
                        "order": 2,
                        "concept_code": "fuc:utt:holto-paadaa",
                        "concept_granularity": "UTTERANCE",
                        "concept_title": "Demander/dire sa destination : Holto paaɗaa? / Paa-mi ko…",
                        "modality": "recognition_qcm",
                        "phonological_focus": "",
                        "prompt_fr": "On vous demande « Holto paaɗaa? ». Vous répondez « Paa-mi ko jeere ». Où allez-vous ?",
                        "expected_canonical": "Au marché",
                        "payload": {"choices": ["Au marché", "À l'école", "À la maison", "Au fleuve"]},
                        "explanation_fr": "« Jeere » = le marché ; « galle » = la maison/concession ; « ekkol » = l'école ; « maayo » = le fleuve.",
                    },
                    {
                        "code": "a1-l8-ex3",
                        "order": 3,
                        "concept_code": "fuc:utt:yaafo-mi",
                        "concept_granularity": "UTTERANCE",
                        "concept_title": "Politesse : Yaafo-mi / A yaafaama",
                        "modality": "free_written_recall",
                        "phonological_focus": "",
                        "prompt_fr": "Écrivez « Il fait chaud » en pulaar du Fuuta Tooro (« Ina ... »).",
                        "expected_canonical": "Ina wuli",
                        "payload": {"variants": ["Ina wuli."], "hint": "Ina w..."},
                        "explanation_fr": "« Ina wuli » = il fait chaud (négatif : « Wulaani »). « Ina jaangi » = il fait froid.",
                    },
                ],
            },
        ],
    },
]


# Capsules Comparer (fuc ↔ fuf) 100 % sourcées
COMPARISON_CAPSULES = [
    # --- Salutations & phrases (Peace Corps MR vs Caudill & Diallo GN) ---
    {
        "capsule_code": "cmp-jam-tan-tun",
        "anchor_text": "Jam tan",
        "target_text": "Jam tun",
        "meaning_fr": "La paix seulement (réponse rituelle aux salutations)",
        "meaning_en": "Peace only",
        "relation_type": "regular_shift",
        "diffs_json": [{"anchor": "tan", "target": "tun", "kind": "phonologique", "note": "Alternance régulière a / u dans la particule « seulement »"}],
        "common_vs_varying_note_fr": "Le mot « jam » (paix) est commun à toute l'aire peule. Seule la particule restrictive varie : « tan » au Fuuta Tooro, « tun » au Fuuta Jaloo.",
        "transfer_tau": 0.35,
        "source_code": "PC-GN-PULAR-2000",
        "source_locator": "Competence 1 p. 2 ↔ MR Lesson 3 p. 6",
        "level": PedagogicalLevelCode.PRE_A1,
    },
    {
        "capsule_code": "cmp-no-mbadaa-nowai",
        "anchor_text": "No mbaɗ-aa?",
        "target_text": "No wa'i?",
        "meaning_fr": "Comment vas-tu ? / Quoi de neuf ?",
        "meaning_en": "How are you? / What's up?",
        "relation_type": "structural_divergence",
        "diffs_json": [{"anchor": "mbaɗ-aa", "target": "wa'i", "kind": "morphosyntaxe", "note": "Construction personnelle (tu fais) vs impersonnelle (comment c'est)"}],
        "common_vs_varying_note_fr": "L'interrogatif « No » (comment) est identique. Le Fuuta Tooro conjugue « waɗde » à la 2e personne avec mutation (mbaɗ-aa), alors que le Fuuta Jaloo emploie la tournure impersonnelle « No wa'i? ».",
        "transfer_tau": 0.15,
        "source_code": "PC-GN-PULAR-2000",
        "source_locator": "Competence 1 p. 2 ↔ MR Lesson 3 p. 6",
        "level": PedagogicalLevelCode.PRE_A1,
    },
    {
        "capsule_code": "cmp-on-ngoni-hidon",
        "anchor_text": "On ngoni e jam?",
        "target_text": "Kori hiɗon e jam?",
        "meaning_fr": "Êtes-vous en paix ? (formule respectueuse)",
        "meaning_en": "Are you in peace? (respectful)",
        "relation_type": "structural_divergence",
        "diffs_json": [{"anchor": "On ngoni", "target": "hiɗon", "kind": "morphosyntaxe", "note": "Pronom simple + verbe wonde (muté ngoni) vs pronom présentatif hiɗon"}],
        "common_vs_varying_note_fr": "La fin « e jam » (en paix) est commune. Le Fuuta Jaloo emploie couramment la série pronominale présentative « hiɗa / hiɗon / hiɓe » là où le Fuuta Tooro utilise « on ngoni » ou « omo / eɓe ».",
        "transfer_tau": 0.20,
        "source_code": "PC-GN-PULAR-2000",
        "source_locator": "Competence 1 p. 2 ↔ MR Lesson 3 p. 6",
        "level": PedagogicalLevelCode.PRE_A1,
    },
    {
        "capsule_code": "cmp-mbaalen-waalen",
        "anchor_text": "Mbaalen e jam",
        "target_text": "Waalen e jam",
        "meaning_fr": "Passons la nuit en paix (Bonne nuit)",
        "meaning_en": "Let us sleep in peace",
        "relation_type": "structural_divergence",
        "diffs_json": [{"anchor": "Mbaalen (w → mb)", "target": "Waalen (w conservé)", "kind": "mutation_verbale", "note": "Mutation consonantique verbale au pluriel active en fuc, absente en fuf"}],
        "common_vs_varying_note_fr": "C'est l'un des marqueurs dialectaux les plus célèbres : au pluriel, le verbe « waalde » mute son initiale w → mb au Fuuta Tooro (Mbaalen), tandis qu'il reste invariant au Fuuta Jaloo (Waalen, ou forme de respect Ɓeloɗen).",
        "transfer_tau": 0.30,
        "source_code": "PC-GN-PULAR-2000",
        "source_locator": "Competence 1 p. 2 ↔ MR Lesson 9 p. 13",
        "level": PedagogicalLevelCode.PRE_A1,
    },
    {
        "capsule_code": "cmp-eey-hiihi",
        "anchor_text": "Eey / Alaa",
        "target_text": "Hii-hi (Eyyo) / O'o",
        "meaning_fr": "Oui / Non",
        "meaning_en": "Yes / No",
        "relation_type": "lexical_divergence",
        "diffs_json": [{"anchor": "Eey / Alaa", "target": "Hii-hi / O'o", "kind": "lexical", "note": "Particules d'acquiescement et de refus distinctes"}],
        "common_vs_varying_note_fr": "En Fuuta Jaloo, « alaa » sert à nier l'existence (Tanaa alaa? = Pas de mal ?), mais pour répondre « Non » on dit « O'o » ou « O'owooye », et « Hii-hi » (ou « Eyyo » au nord) pour « Oui ».",
        "transfer_tau": 0.10,
        "source_code": "PC-GN-PULAR-2000",
        "source_locator": "Competence 1 p. 2 ↔ MR Lesson 8 p. 12",
        "level": PedagogicalLevelCode.PRE_A1,
    },
    {
        "capsule_code": "cmp-haa-janngo-en-janngo",
        "anchor_text": "Haa janngo",
        "target_text": "En janngo",
        "meaning_fr": "À demain",
        "meaning_en": "See you tomorrow",
        "relation_type": "regular_shift",
        "diffs_json": [{"anchor": "Haa", "target": "En", "kind": "syntaxique", "note": "Préposition « jusqu'à » (Haa) vs pronom inclusif « Nous » (En)"}],
        "common_vs_varying_note_fr": "Le mot « janngo » (demain) est partagé. Le Fuuta Tooro utilise « Haa + moment » (Haa janngo, Haa kikiiɗe), le Fuuta Jaloo utilise « En + moment » (En janngo, En ontuma).",
        "transfer_tau": 0.30,
        "source_code": "PC-GN-PULAR-2000",
        "source_locator": "Competence 1 p. 2 ↔ MR Lesson 9 p. 13",
        "level": PedagogicalLevelCode.PRE_A1,
    },
    # --- Correspondances verbales régulières (-de vs -gol, liste_gemini_etape_1.csv) ---
    {
        "capsule_code": "cmp-verb-arde-arugol",
        "anchor_text": "Arde",
        "target_text": "Arugol",
        "meaning_fr": "Venir, arriver",
        "meaning_en": "To come",
        "relation_type": "regular_shift",
        "diffs_json": [{"anchor": "-de", "target": "-ugol", "kind": "morphologie_infinitif", "note": "Infinitif actif en -de (fuc) ↔ -ugol (fuf)"}],
        "common_vs_varying_note_fr": "Racine identique « ar- ». Au Fuuta Tooro l'infinitif actif prend le suffixe « -de/-ude » (classe nde), au Fuuta Jaloo il prend « -gol/-ugol » (classe ngol). Source : Oumar Bah p. 17 ↔ Saggitorde #364.",
        "transfer_tau": 0.35,
        "source_code": "BAH-SIH-ALIGN",
        "source_locator": "liste_gemini_etape_1.csv #54 (Bah p.17 ↔ Sih #364)",
        "level": PedagogicalLevelCode.A1,
    },
    {
        "capsule_code": "cmp-verb-addude-addugol",
        "anchor_text": "Addude",
        "target_text": "Addugol",
        "meaning_fr": "Apporter, amener",
        "meaning_en": "To bring",
        "relation_type": "regular_shift",
        "diffs_json": [{"anchor": "-ude", "target": "-ugol", "kind": "morphologie_infinitif", "note": "Correspondance régulière sur plus de 1 000 verbes"}],
        "common_vs_varying_note_fr": "Même radical « add- » (en Adamawa/Maasina : waddude/waddugo). Source : Oumar Bah p. 6 ↔ Saggitorde #186.",
        "transfer_tau": 0.35,
        "source_code": "BAH-SIH-ALIGN",
        "source_locator": "liste_gemini_etape_1.csv #18 (Bah p.6 ↔ Sih #186)",
        "level": PedagogicalLevelCode.A1,
    },
    {
        "capsule_code": "cmp-verb-anndude-anndugol",
        "anchor_text": "Anndude",
        "target_text": "Anndugol",
        "meaning_fr": "Connaître, savoir",
        "meaning_en": "To know",
        "relation_type": "regular_shift",
        "diffs_json": [{"anchor": "-ude", "target": "-ugol", "kind": "morphologie_infinitif", "note": "Radical annd- identique"}],
        "common_vs_varying_note_fr": "Radical pan-peul « annd- » (d'où « ganndal », la connaissance). Source : Oumar Bah p. 13 ↔ Saggitorde #340.",
        "transfer_tau": 0.35,
        "source_code": "BAH-SIH-ALIGN",
        "source_locator": "liste_gemini_etape_1.csv #46 (Bah p.13 ↔ Sih #340)",
        "level": PedagogicalLevelCode.A1,
    },
    # --- Équivalents lexicaux FT donnés par Oumar Bah ↔ Saggitorde ---
    {
        "capsule_code": "cmp-lex-mbaalu-baalii",
        "anchor_text": "Mbaalu",
        "target_text": "Baalii",
        "meaning_fr": "Mouton",
        "meaning_en": "Sheep",
        "relation_type": "regular_shift",
        "diffs_json": [{"anchor": "Mb- / -u", "target": "B- / -ii", "kind": "classe_nominale", "note": "Classe ndu (mbaalu) vs classe ndii (baalii)"}],
        "common_vs_varying_note_fr": "Même racine « baal- », pluriel identique « baali ». Le singulier change de classe nominale selon la variété. Source : Oumar Bah p. 23 ↔ Saggitorde #15464.",
        "transfer_tau": 0.30,
        "source_code": "BAH-SIH-ALIGN",
        "source_locator": "liste_gemini_etape_1.csv #76 (Bah p.23 ↔ Sih #15464)",
        "level": PedagogicalLevelCode.A1,
    },
    {
        "capsule_code": "cmp-lex-walabo-balawal",
        "anchor_text": "Walabo",
        "target_text": "Balawal",
        "meaning_fr": "Épaule",
        "meaning_en": "Shoulder",
        "relation_type": "regular_shift",
        "diffs_json": [{"anchor": "Walabo", "target": "Balawal", "kind": "classe_et_grade", "note": "Alternance w/b et classe ngo vs ngal"}],
        "common_vs_varying_note_fr": "Même étymon avec alternance initiale w/b et suffixation de classe différente. Source : Oumar Bah p. 26 ↔ Saggitorde #14114.",
        "transfer_tau": 0.25,
        "source_code": "BAH-SIH-ALIGN",
        "source_locator": "liste_gemini_etape_1.csv #88 (Bah p.26 ↔ Sih #14114)",
        "level": PedagogicalLevelCode.A1,
    },
    {
        "capsule_code": "cmp-lex-baayo-alyatiima",
        "anchor_text": "Baayo",
        "target_text": "Alyatiima",
        "meaning_fr": "Enfant orphelin",
        "meaning_en": "Orphan child",
        "relation_type": "lexical_divergence",
        "diffs_json": [{"anchor": "Baayo", "target": "Alyatiima", "kind": "lexical", "note": "Mot peul au Fuuta Tooro vs emprunt arabe usuel au Fuuta Jaloo"}],
        "common_vs_varying_note_fr": "« Alyatiimu » existe aussi au Fuuta Tooro, mais « Baayo » est le terme courant attesté dans Saggitorde #505. Source : Oumar Bah p. 11 ↔ Saggitorde #505.",
        "transfer_tau": 0.10,
        "source_code": "BAH-SIH-ALIGN",
        "source_locator": "liste_gemini_etape_1.csv #39 (Bah p.11 ↔ Sih #505)",
        "level": PedagogicalLevelCode.A1,
    },
    # --- Faux-amis Tokoraaje (TOKORAAJE.xlsx) — étiquetés `tokoraaje-*` ---
    {
        "capsule_code": "tokoraaje-danki",
        "anchor_text": "Danki (Fulfulde : hangar, abri contre le soleil)",
        "target_text": "Danki (Fuuta Jaloo : le lit)",
        "meaning_fr": "Faux-ami Tokoraaje : lit (Fuuta Jaloo) ≠ hangar / abri (Fulfulde)",
        "meaning_en": "False friend: bed (Fuuta Jaloo) vs shade shelter (Fulfulde)",
        "relation_type": "no_direct_equivalent",
        "diffs_json": [{"anchor": "hangar / abri", "target": "lit", "kind": "faux_ami_tokoraaje", "note": "Même forme, sens différent selon l'aire dialectale"}],
        "common_vs_varying_note_fr": "Attention au faux-ami ! Un même mot (« danki ») désigne le lit au Fuuta Jaloo, et un hangar ou abri contre le soleil dans d'autres aires fulfulde. Source : TOKORAAJE.xlsx, ligne 38.",
        "transfer_tau": 0.0,
        "source_code": "TOKORAAJE-XLSX",
        "source_locator": "Feuil1, ligne 38",
        "level": PedagogicalLevelCode.A1,
    },
    {
        "capsule_code": "tokoraaje-dudal",
        "anchor_text": "Duɗal (Fulfulde : feu pour se réchauffer / école)",
        "target_text": "Duɗal (Fuuta Jaloo : école coranique)",
        "meaning_fr": "Faux-ami Tokoraaje : école coranique (fuf) vs feu de veillée / école",
        "meaning_en": "False friend: Qur'anic school vs warming fire",
        "relation_type": "no_direct_equivalent",
        "diffs_json": [{"anchor": "feu de veillée", "target": "école coranique", "kind": "faux_ami_tokoraaje", "note": "Glissement métonymique historique (veillée autour du feu d'étude)"}],
        "common_vs_varying_note_fr": "Le lien historique vient de l'enseignement traditionnel autour du feu de veillée (« duɗal »). Au Fuuta Tooro et au Fuuta Jaloo, le sens d'« école » est aujourd'hui dominant. Source : TOKORAAJE.xlsx, ligne 47.",
        "transfer_tau": 0.0,
        "source_code": "TOKORAAJE-XLSX",
        "source_locator": "Feuil1, ligne 47",
        "level": PedagogicalLevelCode.A1,
    },
    {
        "capsule_code": "tokoraaje-feewude",
        "anchor_text": "Feewude (Fulfulde : être froid, être lent)",
        "target_text": "Feewude / Feewugol (Fuuta Jaloo : être droit, être correct)",
        "meaning_fr": "Faux-ami Tokoraaje : être droit/correct (fuf) ≠ être froid (Fulfulde)",
        "meaning_en": "False friend: to be straight/right vs to be cold",
        "relation_type": "no_direct_equivalent",
        "diffs_json": [{"anchor": "être froid", "target": "être droit / correct", "kind": "faux_ami_tokoraaje", "note": "Sens totalement distincts"}],
        "common_vs_varying_note_fr": "Piège classique entre voyageurs peuls ! « Feewude » signifie « être droit/juste » au Fuuta Jaloo, mais « être froid » dans l'aire fulfulde orientale. Source : TOKORAAJE.xlsx, ligne 67.",
        "transfer_tau": 0.0,
        "source_code": "TOKORAAJE-XLSX",
        "source_locator": "Feuil1, ligne 67",
        "level": PedagogicalLevelCode.A1,
    },
    {
        "capsule_code": "tokoraaje-fukkaade",
        "anchor_text": "Fukkaade (Fulfulde : se coucher, s'étendre)",
        "target_text": "Fukkaade / Fukkagol (Fuuta Jaloo : tomber et se renverser)",
        "meaning_fr": "Faux-ami Tokoraaje : tomber (fuf) ≠ se coucher (Fulfulde)",
        "meaning_en": "False friend: to fall over vs to lie down",
        "relation_type": "no_direct_equivalent",
        "diffs_json": [{"anchor": "se coucher", "target": "tomber / se renverser", "kind": "faux_ami_tokoraaje", "note": "Risque de quiproquo humoristique"}],
        "common_vs_varying_note_fr": "« Fukkaade » signifie « s'allonger/se coucher » dans plusieurs variétés fulfulde, mais « tomber/se renverser » au Fuuta Jaloo. Source : TOKORAAJE.xlsx, ligne 83.",
        "transfer_tau": 0.0,
        "source_code": "TOKORAAJE-XLSX",
        "source_locator": "Feuil1, ligne 83",
        "level": PedagogicalLevelCode.A1,
    },
    {
        "capsule_code": "tokoraaje-jayngol",
        "anchor_text": "Jayngol (Fulfulde : la lumière)",
        "target_text": "Jayngol (Fuuta Jaloo : le feu)",
        "meaning_fr": "Faux-ami Tokoraaje : le feu (fuf) ≠ la lumière (Fulfulde)",
        "meaning_en": "False friend: fire (fuf) vs light (Fulfulde)",
        "relation_type": "no_direct_equivalent",
        "diffs_json": [{"anchor": "la lumière", "target": "le feu", "kind": "faux_ami_tokoraaje", "note": "Glissement sémantique feu / lumière"}],
        "common_vs_varying_note_fr": "« Jayngol » désigne le feu au Fuuta Jaloo (là où le Fuuta Tooro dit « yiite ») et la lumière en Fulfulde. Source : TOKORAAJE.xlsx, ligne 168.",
        "transfer_tau": 0.0,
        "source_code": "TOKORAAJE-XLSX",
        "source_locator": "Feuil1, ligne 168",
        "level": PedagogicalLevelCode.A1,
    },
    {
        "capsule_code": "tokoraaje-saare",
        "anchor_text": "Saare (Fulfulde : lignage, généalogie / village selon aire)",
        "target_text": "Saare (Fuuta Jaloo : ville, cité, village)",
        "meaning_fr": "Faux-ami Tokoraaje : ville / village (fuf) vs lignage / concession",
        "meaning_en": "False friend: town/city vs lineage/compound",
        "relation_type": "no_direct_equivalent",
        "diffs_json": [{"anchor": "lignage / concession", "target": "ville / cité", "kind": "faux_ami_tokoraaje", "note": "Extension sémantique variable selon les régions"}],
        "common_vs_varying_note_fr": "Au Fuuta Jaloo, « saare » signifie la ville ou le village ; au Fuuta Tooro on dit plutôt « wuro » pour le village, et « saare » peut renvoyer à la famille/concession ou au lignage. Source : TOKORAAJE.xlsx, ligne 304.",
        "transfer_tau": 0.0,
        "source_code": "TOKORAAJE-XLSX",
        "source_locator": "Feuil1, ligne 304",
        "level": PedagogicalLevelCode.A1,
    },
]


CULTURAL_NODES = [
    {
        "slug": "salminaango-respect-aines",
        "genre": "salminaango",
        "level": PedagogicalLevelCode.PRE_A1,
        "title_fr": "L'art des salutations (Salminaango) et le respect des aînés",
        "title_fuc": "Salminaango e teddungal mawɓe",
        "required_concepts": ["fuc:utt:jam-waali", "fuc:utt:jam-tan"],
        "min_r": 0.75,
        "min_s": 1.0,
        "source_code": "PC-GN-PULAR-2000",
        "source_locator": "Competence 1, Cultural Notes pp. 2 & 4",
        "contextual_note_fr": (
            "Dans toutes les communautés peules (du Fuuta Tooro au Fuuta Jaloo et au Maasina), "
            "les salutations ne sont pas une simple formalité : elles vérifient la paix (« jam ») "
            "de la personne, de sa famille (« ɓesngu / ɓeyngure ») et de son travail. "
            "Le pluriel de politesse (« On ngoni e jam? », « On jaraama ») marque la déférence envers les aînés, "
            "les inconnus ou les personnes respectées. Les codes gestuels varient toutefois selon les régions et les générations."
        ),
    },
    {
        "slug": "pulaareeje-munyal-proverbes",
        "genre": "banndol",
        "level": PedagogicalLevelCode.A1,
        "title_fr": "Proverbes (Pulaareeje) et patience (Munyal)",
        "title_fuc": "Pulaareeje e munyal",
        "required_concepts": ["fuc:gram:en-vs-min", "fuc:morph:gorko-worbe"],
        "min_r": 0.80,
        "min_s": 2.0,
        "source_code": "PULAAREEJE-2014",
        "source_locator": "Pulaareeje p. 3 (#11) & Caudill 2000 p. 2",
        "contextual_note_fr": (
            "Deux maximes attestées éclairent la valeur du « munyal » (patience, endurance) sans la figer dans un stéréotype unique : "
            "« Ɓuri muñde e aduna ko leydi » (Ce qui a le plus de patience au monde, c'est la terre — Pulaareeje, Kayes 2014) "
            "et « Lekkun ɓee e ɗowkal mun » (Chaque petit arbre donne sa petite part d'ombre — Tindol du Fuuta Jaloo, Caudill 2000). "
            "Les valeurs associées au Pulaagu / Pulaaku (munyal, hakkiilo, semteende) s'interprètent diversement selon les régions, les âges et les contextes."
        ),
    },
    {
        "slug": "tokoraaje-conscience-pandialectale",
        "genre": "pulaagu_etude",
        "level": PedagogicalLevelCode.A1,
        "title_fr": "Comprendre les Tokoraaje : aucune variété n'est supérieure",
        "title_fuc": "Faamde tokoraaje hakkunde ɗemɗe fulɓe",
        "required_concepts": ["fuc:class:dam-liquids", "fuc:gram:negation-aani"],
        "min_r": 0.80,
        "min_s": 3.0,
        "source_code": "TOKORAAJE-XLSX",
        "source_locator": "Feuil1 (danki, feewude, fukkaade, jayngol)",
        "contextual_note_fr": (
            "Entre le Fuuta Tooro, le Fuuta Jaloo, le Maasina, l'Adamawa et le Niger, la langue peule forme un continuum vivant. "
            "Les « Tokoraaje » (mots identiques aux sens différents, comme « danki », « feewude » ou « fukkaade ») "
            "montrent qu'une variante dialectale n'est jamais une « faute » : c'est une richesse régionale à connaître pour dialoguer sans malentendu."
        ),
    },
]


class Command(BaseCommand):
    help = "Charge de manière idempotente les contenus sourcés Lot 2 (Pré-A1/A1, Comparer, Tokoraaje, Culture)."

    @transaction.atomic
    def handle(self, *args, **options) -> None:
        fuc = PdlVariety.objects.filter(code="fuc").first()
        fuf = PdlVariety.objects.filter(code="fuf").first()
        if not fuc or not fuf:
            self.stderr.write("Variétés fuc/fuf introuvables : exécutez d'abord `manage.py init_pandialectal`.")
            return

        course = PdlCourse.objects.filter(slug="pulaar-fuuta-tooro-reference").first()
        if not course:
            self.stderr.write("Parcours `pulaar-fuuta-tooro-reference` introuvable : exécutez d'abord `init_pandialectal`.")
            return

        contributor, _ = PdlContributor.objects.get_or_create(
            code="equipe-editorial-kaloum24",
            defaults={
                "display_name": "Équipe éditoriale Pulaar Pandialectal (en attente de relecture native)",
                "role": "teacher",
                "qualified_varieties_json": ["fuc", "fuf"],
                "default_attribution_mode": AttributionMode.COMMUNITY_COLLECTIVE,
            },
        )

        # 1. Sources documentaires Lot 2
        sources_map: dict[str, PdlDocumentarySource] = {}
        for s in SOURCES_LOT2:
            lic = PdlLicense.objects.get(code=s["license_code"])
            src, _ = PdlDocumentarySource.objects.update_or_create(
                code=s["code"],
                defaults={
                    "title": s["title"],
                    "authors": s["authors"],
                    "publication_year": s["publication_year"],
                    "variety_code": s["variety_code"],
                    "rights_status": s["rights_status"],
                    "url": s["url"],
                    "license": lic,
                    "notes": s["notes"],
                },
            )
            sources_map[s["code"]] = src
            sources_map[s["code"].upper()] = src

        # 2. Unités, Leçons, Concepts et Exercices (Pré-A1 & A1)
        units_n = lessons_n = exercises_n = 0
        for u_data in UNITS_AND_LESSONS:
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

        # 3. Capsules Comparer (fuc ↔ fuf) + Tokoraaje
        cmp_n = 0
        for c_data in COMPARISON_CAPSULES:
            src = sources_map[c_data["source_code"]]
            PdlCrossVarietyAlignment.objects.update_or_create(
                capsule_code=c_data["capsule_code"],
                variety=fuf,
                semver="1.0.0",
                defaults={
                    "anchor_variety": fuc,
                    "anchor_text": c_data["anchor_text"],
                    "target_text": c_data["target_text"],
                    "meaning_fr": c_data["meaning_fr"],
                    "meaning_en": c_data["meaning_en"],
                    "relation_type": c_data["relation_type"],
                    "diffs_json": c_data["diffs_json"],
                    "common_vs_varying_note_fr": c_data["common_vs_varying_note_fr"],
                    "transfer_tau": c_data["transfer_tau"],
                    "ui_language_code": UiLanguage.FR,
                    "pedagogical_level_code": c_data["level"],
                    "target_competency": TargetCompetency.DIALECT_COMPARISON,
                    "source": src,
                    "source_locator": c_data["source_locator"],
                    "contributor": contributor,
                    "attribution_mode": AttributionMode.COMMUNITY_COLLECTIVE,
                    "license": src.license,
                    "linguistic_validation_status": ValidationStatus.IN_REVIEW,
                },
            )
            cmp_n += 1

        # 4. Arbre Culturel (verrouillé par maîtrise linguistique réelle)
        cult_n = 0
        for n_data in CULTURAL_NODES:
            src = sources_map[n_data["source_code"]]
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
                    "source": src,
                    "source_locator": n_data["source_locator"],
                    "contributor": contributor,
                    "attribution_mode": AttributionMode.COMMUNITY_COLLECTIVE,
                    "license": src.license,
                    "linguistic_validation_status": ValidationStatus.IN_REVIEW,
                    "cultural_validation_status": CulturalValidationStatus.PENDING,
                },
            )
            cult_n += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Lot 2 Pandialectal initialisé : {len(SOURCES_LOT2)} sources, "
                f"{units_n} unités, {lessons_n} leçons, {exercises_n} exercices, "
                f"{cmp_n} capsules Comparer/Tokoraaje, {cult_n} nœuds culturels (statut: under_review)."
            )
        )
