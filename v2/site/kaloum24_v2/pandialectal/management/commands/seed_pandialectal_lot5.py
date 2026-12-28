"""Seeder idempotent Lot 5 — Parcours B1 & B1+, ouverture Maasina (ffm) & Adamawa (fub).

Charge de façon rapide et idempotente :
1. Active `is_comparison_enabled=True` pour `ffm` (Maasina) et `fub` (Adamawa).
2. Enregistre la source documentaire `puddirka-maasina` (*Puɗɗirka Maasina*, 106 p.).
3. Importe 614 alignements attestés (`ffm`: 236, `fub`: 378) depuis `pandialectal/data/lot5_multivariety.json`.
4. Crée les Unités 6 (B1) et 7 (B1+) : 4 leçons, 16 exercices sourcés, complétant les 5 niveaux (Pré-A1 → B1+).
5. Ajoute 2 nœuds culturels B1/B1+ verrouillés par maîtrise FSRS.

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
    PdlLicense,
    PdlPedagogicalConcept,
    PdlUnit,
    PdlVariety,
    PedagogicalLevelCode,
    TargetCompetency,
    UiLanguage,
    ValidationStatus,
)


UNITS_B1_B1PLUS = [
    {
        "level": PedagogicalLevelCode.B1,
        "slug": "b1-u6-passe-participes-subordination",
        "order": 1,
        "title_fr": "Unité 6 — Raconter au passé (-no-), participes et subordination",
        "title_en": "Unit 6 — Past tense (-no-), participles and subordination",
        "theme_summary_fr": "Maîtriser le marqueur d'antériorité -no-, les participes accordés en classe et les propositions relatives.",
        "lessons": [
            {
                "slug": "b1-l11-passe-anterieur-participes",
                "order": 1,
                "title_fr": "Le marqueur du passé (-no-) et les participes accordés en classe",
                "title_en": "The preterite marker (-no-) and class-agreed participles",
                "title_fuc": "Ñaawoore ɓennunde (-no-) e sifaaji innde",
                "objective_fr": "Former le passé antérieur/irréel avec -no- et accorder un participe selon la classe du nom.",
                "estimated_minutes": 8,
                "max_new_lexemes": 6,
                "competency": TargetCompetency.GRAMMAR_MORPHOLOGY,
                "source_code": "pc-gn-pular-2000",
                "source_locator": "Text 1 p. 90 & Text 2 p. 98 (prétérit -no- et participes)",
                "learner_grammar_card_fr": (
                    "En pulaar/pular, le morphème « -no- » ancre une action dans le passé révolu ou l'irréel : "
                    "« mi yahiino » (j'étais allé·e), « o yahaano » (il/elle n'était pas allé·e), "
                    "« si mi araano, mi yi'ataano ma » (si je n'étais pas venu·e, je ne t'aurais pas vu·e). "
                    "De même, la plupart des adjectifs sont en fait des participes verbaux accordés à la classe du nom : "
                    "« gorko juutuɗo » (homme grand, classe o), « gertogal hirsaangal » (poulet égorgé, classe ngal), "
                    "« paɗe kaanuɗe » (chaussures abîmées, classe ɗe)."
                ),
                "linguist_grammar_card_fr": (
                    "Morphème d'antériorité -no- (prétérit pan-peul : -iino actif, -inoo/inooke moyen, -anooma passif ; "
                    "négatif -aano/-anooki/-anooka). Participes déverbaux fléchis en voix, aspect et classe nominale "
                    "(ex. -uɗo/-oowo en classe o, -aangal/-eteengal en classe ngal ; Sylla 1982 ; Caudill & Diallo 2000 pp. 90, 98)."
                ),
                "exercises": [
                    {
                        "code": "b1-l11-ex1",
                        "order": 1,
                        "concept_code": "fuc:gram:preterite-no",
                        "concept_granularity": "GRAMMAR_RULE",
                        "concept_title": "Marqueur d'antériorité / irréel -no-",
                        "modality": "recognition_qcm",
                        "phonological_focus": "",
                        "prompt_fr": "Quel rôle joue le morphème « -no- » dans « Si mi araano, mi yi'ataano ma » ?",
                        "expected_canonical": "Il situe la condition et sa conséquence dans le passé irréel",
                        "payload": {
                            "choices": [
                                "Il situe la condition et sa conséquence dans le passé irréel",
                                "Il marque un ordre poli à l'impératif",
                                "Il indique le pluriel du sujet",
                                "Il remplace le pronom objet",
                            ]
                        },
                        "explanation_fr": "Le marqueur « -no- » indique l'antériorité ou l'irréel du passé : « si je n'étais pas venu(e), je ne t'aurais pas vu(e) ».",
                    },
                    {
                        "code": "b1-l11-ex2",
                        "order": 2,
                        "concept_code": "fuc:morph:participle-class-agreement",
                        "concept_granularity": "MORPH_RULE",
                        "concept_title": "Accord du participe en classe nominale",
                        "modality": "guided_morphology",
                        "phonological_focus": "",
                        "prompt_fr": "Avec « gertogal » (classe ngal), quelle forme du participe passif signifie « un poulet qui a été égorgé » ?",
                        "expected_canonical": "gertogal hirsaangal",
                        "payload": {
                            "choices": [
                                "gertogal hirsaangal",
                                "gertogal hirsaaɗo",
                                "gertogal hirsaandu",
                                "gertogal hirsaade",
                            ]
                        },
                        "explanation_fr": "Le participe porte la marque de classe du nom qu'il qualifie : « gertogal » (ngal) → « hirsaangal » (accompli) / « hirseteengal » (inaccompli).",
                    },
                    {
                        "code": "b1-l11-ex3",
                        "order": 3,
                        "concept_code": "fuc:morph:participle-class-agreement",
                        "concept_granularity": "MORPH_RULE",
                        "concept_title": "Accord du participe en classe nominale",
                        "modality": "recognition_qcm",
                        "phonological_focus": "",
                        "prompt_fr": "Beaucoup de noms de métiers sont des participes inaccomplis en « -oowo » (classe o). Que signifie « ño'oowo » (de « ño'ude », coudre) ?",
                        "expected_canonical": "Un tailleur / une couturière",
                        "payload": {
                            "choices": [
                                "Un tailleur / une couturière",
                                "Un commerçant",
                                "Un forgeron",
                                "Un cultivateur",
                            ]
                        },
                        "explanation_fr": "« ño'ude » (coudre) → « ño'oowo » (celui/celle qui coud = tailleur) ; « yeeyde » (vendre) → « yeeyoowo » (vendeur) ; « janngude » (lire/étudier) → « janngoowo » (élève).",
                    },
                    {
                        "code": "b1-l11-ex4",
                        "order": 4,
                        "concept_code": "fuc:gram:preterite-no",
                        "concept_granularity": "GRAMMAR_RULE",
                        "concept_title": "Marqueur d'antériorité / irréel -no-",
                        "modality": "free_written_recall",
                        "phonological_focus": "hooked_consonant",
                        "prompt_fr": "Écrivez « un homme grand » (gorko + participe accompli de juutde, classe o : juutu...).",
                        "expected_canonical": "gorko juutuɗo",
                        "payload": {"variants": ["gorko juutudho"], "hint": "gorko juutu..."},
                        "explanation_fr": "« gorko juutuɗo » (classe o → terminaison -ɗo avec ɗ implosif).",
                    },
                ],
            },
            {
                "slug": "b1-l12-subordination-pronoms-classe",
                "order": 2,
                "title_fr": "Propositions relatives, pronoms de classe et l'aliatif",
                "title_en": "Relative clauses, class pronouns and the aliative",
                "title_fuc": "Konngol jokkondirngol e lomtindeeji fedde",
                "objective_fr": "Construire une relative encadrée par le pronom de classe et reconnaître le pronom aliatif (« l'autre »).",
                "estimated_minutes": 8,
                "max_new_lexemes": 6,
                "competency": TargetCompetency.GRAMMAR_MORPHOLOGY,
                "source_code": "pc-gn-pular-2000",
                "source_locator": "Text 1 pp. 91–92 & Text 2 p. 99 (subordination & aliatif)",
                "learner_grammar_card_fr": (
                    "Pour dire « le livre que je t'ai donné » ou « la femme qui n'est pas venue », le pulaar encadre "
                    "la proposition relative avec le pronom de la classe du nom : "
                    "« debbo mo yahaali on » (la femme qui n'est pas partie, classe o/on), "
                    "« deftere nde mi jonni ma nden » (le livre que je t'ai donné, classe nde/nden). "
                    "Pour désigner « l'autre » parmi deux éléments, on utilise le pronom aliatif : « oya » (l'autre personne), « ngala » (l'autre [classe ngal]), « ɗuma » (ce truc / machin)."
                ),
                "linguist_grammar_card_fr": (
                    "Relativisation par pronom de classe antéposé (mo, nde, ndu, ngal, ko…) et déterminant de classe "
                    "postposé en clôture de syntagme défini (omission de la clôture si l'antécédent est indéfini : "
                    "« bareeru humaandu nagataa waandu »). Série aliative pan-peule en -ya/-a (oya, nduya, ngala, ɗuma)."
                ),
                "exercises": [
                    {
                        "code": "b1-l12-ex1",
                        "order": 1,
                        "concept_code": "fuc:gram:relative-clause-bracketing",
                        "concept_granularity": "GRAMMAR_RULE",
                        "concept_title": "Relative encadrée par le pronom de classe",
                        "modality": "guided_morphology",
                        "phonological_focus": "",
                        "prompt_fr": "Complétez la relative pour « le livre que je t'ai donné » (deftere = classe nde) : « deftere ... mi jonni ma nden ».",
                        "expected_canonical": "nde",
                        "payload": {"choices": ["nde", "mo", "ngal", "ɗam"]},
                        "explanation_fr": "Le pronom relatif s'accorde avec la classe de l'antécédent : « deftere » (nde) → « deftere nde… » ; « debbo » (o) → « debbo mo… ».",
                    },
                    {
                        "code": "b1-l12-ex2",
                        "order": 2,
                        "concept_code": "fuc:gram:relative-clause-bracketing",
                        "concept_granularity": "GRAMMAR_RULE",
                        "concept_title": "Relative encadrée par le pronom de classe",
                        "modality": "recognition_qcm",
                        "phonological_focus": "",
                        "prompt_fr": "Que signifie la formule proverbiale « Bareeru humaandu nanngataa waandu » (sans déterminant final) ?",
                        "expected_canonical": "Un chien attaché n'attrape pas de singe",
                        "payload": {
                            "choices": [
                                "Un chien attaché n'attrape pas de singe",
                                "Le singe a détaché le chien",
                                "Ce chien précis court après les singes",
                                "Deux chiens gardent le troupeau",
                            ]
                        },
                        "explanation_fr": "L'absence de déterminant final marque l'énoncé générique/indéfini : « un chien attaché (humaandu) n'attrape pas de singe (waandu) ».",
                    },
                    {
                        "code": "b1-l12-ex3",
                        "order": 3,
                        "concept_code": "fuc:gram:aliative-pronoun",
                        "concept_granularity": "GRAMMAR_RULE",
                        "concept_title": "Pronom aliatif (oya, ngala, ɗuma)",
                        "modality": "recognition_qcm",
                        "phonological_focus": "",
                        "prompt_fr": "Dans « Aliu no gaa kono oya araali taho », que désigne le pronom aliatif « oya » ?",
                        "expected_canonical": "L'autre personne (dont on parle)",
                        "payload": {
                            "choices": [
                                "L'autre personne (dont on parle)",
                                "Tout le monde",
                                "Moi-même",
                                "Le village voisin",
                            ]
                        },
                        "explanation_fr": "« oya » est le pronom aliatif de la classe humaine singulier : « Aliou est ici, mais l'autre n'est pas encore venu ».",
                    },
                    {
                        "code": "b1-l12-ex4",
                        "order": 4,
                        "concept_code": "fuc:gram:aliative-pronoun",
                        "concept_granularity": "GRAMMAR_RULE",
                        "concept_title": "Pronom aliatif (oya, ngala, ɗuma)",
                        "modality": "free_written_recall",
                        "phonological_focus": "hooked_consonant",
                        "prompt_fr": "Écrivez le pronom aliatif neutre (« ce truc / machin ») qui commence par ɗ.",
                        "expected_canonical": "ɗuma",
                        "payload": {"variants": ["dhuma"], "hint": "ɗu..."},
                        "explanation_fr": "« ɗuma » (classe neutre ɗum/ɗun) est si productif qu'il a même donné le verbe « ɗumanagol » (« machiner / faire le truc ») !",
                    },
                ],
            },
        ],
    },
    {
        "level": PedagogicalLevelCode.B1_PLUS,
        "slug": "b1plus-u7-textes-authentiques-pandialectal",
        "order": 1,
        "title_fr": "Unité 7 — Textes authentiques et synthèse pandialectale (4 variétés)",
        "title_en": "Unit 7 — Authentic texts and 4-variety pan-dialectal synthesis",
        "theme_summary_fr": "Lire un extrait authentique du Maasina (Puɗɗirka Maasina) et maîtriser les grandes correspondances fuc / fuf / ffm / fub.",
        "lessons": [
            {
                "slug": "b1plus-l13-lecture-puddirka-maasina",
                "order": 1,
                "title_fr": "Lire un texte authentique du Maasina (Gimmballa)",
                "title_en": "Reading an authentic Maasina Fulfulde text (Gimmballa)",
                "title_fuc": "Janngude binndol Maasina : Gimmballa",
                "objective_fr": "Comprendre un texte descriptif authentique en Fulfulde Maasinankoore (ffm) et identifier ses accords de classe.",
                "estimated_minutes": 9,
                "max_new_lexemes": 6,
                "competency": TargetCompetency.READING,
                "source_code": "puddirka-maasina",
                "source_locator": "Puɗɗirka Maasina, pp. 4–5 (Hoore haala : Gimmballa)",
                "learner_grammar_card_fr": (
                    "Extrait authentique de *Puɗɗirka Maasina* (p. 4) : "
                    "« Gimmballa ko leydi ndi ceene e kocceeje, ndi beeli e caatli. "
                    "Ilam ina naata ndi gila e lewru Suliyee ; ɗam ɓeeɓataa haa Sanwiyee maa Fewiriyee. » "
                    "(Le Gimmballa est une terre de dunes et de buttes, de mares et de marigots. "
                    "La crue y entre dès le mois de juillet ; elle [l'eau] ne tarit pas avant janvier ou février.) "
                    "Remarquez comment « ndi » reprend « leydi » (la terre, classe ndi) et « ɗam » reprend « ilam » (la crue/l'eau, classe ɗam) !"
                ),
                "linguist_grammar_card_fr": (
                    "Prose descriptive en Fulfulde Maasinankoore (ffm, Mali / Mopti) : "
                    "reprise anaphorique stricte par pronoms de classe (« leydi ndi… ina naata ndi » ; « ilam… ɗam ɓeeɓataa ») "
                    "et emploi de la particule prédicative « ina » partagée avec le Fuuta Tooro (fuc), contrairement au « no » du Fuuta Jaloo (fuf)."
                ),
                "exercises": [
                    {
                        "code": "b1plus-l13-ex1",
                        "order": 1,
                        "concept_code": "ffm:read:anaphora-leydi-ilam",
                        "concept_granularity": "NOUN_CLASS",
                        "concept_title": "Reprise anaphorique en texte authentique (leydi ndi / ilam ɗam)",
                        "modality": "recognition_qcm",
                        "phonological_focus": "",
                        "prompt_fr": "Dans « Ilam ina naata ndi gila e lewru Suliyee ; ɗam ɓeeɓataa haa Sanwiyee », à quel nom renvoie le pronom « ɗam » ?",
                        "expected_canonical": "Ilam (la crue / l'eau, classe ɗam)",
                        "payload": {
                            "choices": [
                                "Ilam (la crue / l'eau, classe ɗam)",
                                "Leydi (la terre, classe ndi)",
                                "Lewru (le mois, classe ndu)",
                                "Gimmballa (le nom propre)",
                            ]
                        },
                        "explanation_fr": "« ilam » (la crue / l'eau qui coule) appartient à la classe des liquides « ɗam » : le pronom « ɗam » le reprend sans aucune ambiguïté !",
                    },
                    {
                        "code": "b1plus-l13-ex2",
                        "order": 2,
                        "concept_code": "ffm:read:anaphora-leydi-ilam",
                        "concept_granularity": "NOUN_CLASS",
                        "concept_title": "Reprise anaphorique en texte authentique (leydi ndi / ilam ɗam)",
                        "modality": "recognition_qcm",
                        "phonological_focus": "",
                        "prompt_fr": "Dans « Gimmballa ko leydi ndi ceene… Ilam ina naata ndi », quel point grammatical rapproche ici le Maasina (ffm) du Fuuta Tooro (fuc) ?",
                        "expected_canonical": "L'emploi de la particule « ina » et de la classe « ɗam »",
                        "payload": {
                            "choices": [
                                "L'emploi de la particule « ina » et de la classe « ɗam »",
                                "L'infinitif verbal en -gol",
                                "L'absence totale de classes nominales",
                                "L'usage de la particule « no » devant le verbe",
                            ]
                        },
                        "explanation_fr": "Le Maasina (ffm) et le Fuuta Tooro (fuc) partagent « ina » et « ɗam », là où le Fuuta Jaloo (fuf) emploie « no » et « ɗan ».",
                    },
                    {
                        "code": "b1plus-l13-ex3",
                        "order": 3,
                        "concept_code": "ffm:read:gimmballa-lexicon",
                        "concept_granularity": "LEXEME",
                        "concept_title": "Lexique écologique du delta intérieur (ilam, leydi, beeli)",
                        "modality": "recognition_qcm",
                        "phonological_focus": "",
                        "prompt_fr": "Que signifie « ɗam ɓeeɓataa haa Sanwiyee » dans le texte sur Gimmballa ?",
                        "expected_canonical": "Elle (la crue) ne tarit pas avant janvier",
                        "payload": {
                            "choices": [
                                "Elle (la crue) ne tarit pas avant janvier",
                                "Il ne pleut jamais en janvier",
                                "Les troupeaux partent en juillet",
                                "Le village se trouve près de la montagne",
                            ]
                        },
                        "explanation_fr": "« ɓeeɓude » = tarir / s'assécher ; « -ataa » = inaccompli négatif ; « haa » = jusqu'à.",
                    },
                    {
                        "code": "b1plus-l13-ex4",
                        "order": 4,
                        "concept_code": "ffm:read:anaphora-leydi-ilam",
                        "concept_granularity": "NOUN_CLASS",
                        "concept_title": "Reprise anaphorique en texte authentique (leydi ndi / ilam ɗam)",
                        "modality": "free_written_recall",
                        "phonological_focus": "hooked_consonant",
                        "prompt_fr": "Écrivez le pronom de classe des liquides utilisé pour reprendre « ilam » en Maasina et au Fuuta Tooro.",
                        "expected_canonical": "ɗam",
                        "payload": {"variants": ["dham", "ɗan"], "hint": "Trois lettres commençant par ɗ"},
                        "explanation_fr": "« ɗam » (fuc / ffm) et « ɗan » (fuf) assurent la cohésion de tout un paragraphe !",
                    },
                ],
            },
            {
                "slug": "b1plus-l14-synthese-4-varietes",
                "order": 2,
                "title_fr": "Synthèse pandialectale : 4 variétés en miroir (fuc · fuf · ffm · fub)",
                "title_en": "Pan-dialectal synthesis: 4 varieties side by side",
                "title_fuc": "Yerondiral ɗemɗe fulɓe nay (fuc · fuf · ffm · fub)",
                "objective_fr": "Reconnaître instantanément les 4 grandes signatures dialectales (infinitif, w- initial, négation alaa/walaa, mutation verbale).",
                "estimated_minutes": 8,
                "max_new_lexemes": 6,
                "competency": TargetCompetency.DIALECT_COMPARISON,
                "source_code": "bah-sih-align",
                "source_locator": "liste_gemini_etape_1.csv (#18, #22, #23, #49, #53)",
                "learner_grammar_card_fr": (
                    "Quatre repères rapides pour comprendre un locuteur peul de l'Atlantique au Cameroun : "
                    "1. Infinitif actif : -de (Fuuta Tooro & Maasina : addude / waddude), -gol (Fuuta Jaloo : addugol), -go (Adamawa : waddugo). "
                    "2. Consonne initiale w- : souvent tombée à l'ouest devant a (arde, addude, añde, alaa), conservée au Maasina et en Adamawa (wartude, waddude, wañude, walaa). "
                    "3. Négation d'existence : « alaa » (fuc / fuf) ↔ « walaa » (ffm / fub). "
                    "4. Verbe au pluriel : mutation initiale active au Fuuta Tooro (ɓe njahii) mais invariante au Fuuta Jaloo (ɓe yahii)."
                ),
                "linguist_grammar_card_fr": (
                    "Isoglosses structurantes du continuum peul attestées dans Oumar Bah ↔ Abuu Sih (`liste_gemini_etape_1.csv`) : "
                    "classe d'infinitif (nde vs ngol vs ngo), aphérèse occidentale de w- initial (wadd- → add-, walaa → alaa), "
                    "et nivellement de l'alternance consonantique verbale plurielle en fuf (A. Diallo 2015 ; Breedveld 1995)."
                ),
                "exercises": [
                    {
                        "code": "b1plus-l14-ex1",
                        "order": 1,
                        "concept_code": "pan:comp:infinitive-de-gol-go",
                        "concept_granularity": "VARIETY_CORRESPONDENCE",
                        "concept_title": "Infinitifs pan-peuls (-de / -gol / -go)",
                        "modality": "recognition_qcm",
                        "phonological_focus": "",
                        "prompt_fr": "Vous entendez le verbe « waddugo » (apporter). Quelle variété peule reconnaissez-vous à la terminaison « -go » ?",
                        "expected_canonical": "Fulfulde de l'Adamawa (fub)",
                        "payload": {
                            "choices": [
                                "Fulfulde de l'Adamawa (fub)",
                                "Pular du Fuuta Jaloo (fuf)",
                                "Pulaar du Fuuta Tooro (fuc)",
                                "Wolof",
                            ]
                        },
                        "explanation_fr": "« addude » (fuc) · « addugol » (fuf) · « waddude » (ffm) · « waddugo » (fub) : même racine, trois suffixes d'infinitif réguliers !",
                    },
                    {
                        "code": "b1plus-l14-ex2",
                        "order": 2,
                        "concept_code": "pan:comp:alaa-walaa",
                        "concept_granularity": "VARIETY_CORRESPONDENCE",
                        "concept_title": "Aphérèse du w- initial (alaa / walaa, addude / waddude)",
                        "modality": "recognition_qcm",
                        "phonological_focus": "",
                        "prompt_fr": "Un interlocuteur du Mali (Maasina) ou du Cameroun (Adamawa) dit « Mi walaa kaalisi ». Quel est l'équivalent au Fuuta Tooro et au Fuuta Jaloo ?",
                        "expected_canonical": "Mi alaa kaalisi",
                        "payload": {
                            "choices": [
                                "Mi alaa kaalisi",
                                "Mi mari kaalisi",
                                "Ko kaalisi am",
                                "Mi soodii kaalisi",
                            ]
                        },
                        "explanation_fr": "« walaa » (ffm / fub) correspond exactement à « alaa » (fuc / fuf) : la chute du w- initial est l'une des correspondances les plus régulières entre l'Est et l'Ouest.",
                    },
                    {
                        "code": "b1plus-l14-ex3",
                        "order": 3,
                        "concept_code": "pan:comp:infinitive-de-gol-go",
                        "concept_granularity": "VARIETY_CORRESPONDENCE",
                        "concept_title": "Infinitifs pan-peuls (-de / -gol / -go)",
                        "modality": "recognition_qcm",
                        "phonological_focus": "",
                        "prompt_fr": "Quelle série associe correctement le verbe « revenir » dans les 4 variétés (fuc · fuf · ffm · fub) ?",
                        "expected_canonical": "artude · artugol · wartude · wartugo",
                        "payload": {
                            "choices": [
                                "artude · artugol · wartude · wartugo",
                                "artugo · artude · artugol · wartude",
                                "wartugol · artude · artugo · wartude",
                                "artude · wartugo · artugol · wartude",
                            ]
                        },
                        "explanation_fr": "Source Oumar Bah p. 17 ↔ Saggitorde #375 : fuc « artude », fuf « artugol », ffm « wartude », fub « wartugo ».",
                    },
                    {
                        "code": "b1plus-l14-ex4",
                        "order": 4,
                        "concept_code": "pan:comp:alaa-walaa",
                        "concept_granularity": "VARIETY_CORRESPONDENCE",
                        "concept_title": "Aphérèse du w- initial (alaa / walaa, addude / waddude)",
                        "modality": "free_written_recall",
                        "phonological_focus": "",
                        "prompt_fr": "Écrivez la forme Maasina / Adamawa correspondant à « alaa » (il n'y a pas).",
                        "expected_canonical": "walaa",
                        "payload": {"variants": ["wala"], "hint": "Ajoutez un w- devant alaa"},
                        "explanation_fr": "« walaa » ! Vous savez désormais décoder les 4 grandes variétés du continuum peul.",
                    },
                ],
            },
        ],
    },
]


CULTURAL_NODES_LOT5 = [
    {
        "slug": "taalol-fii-nafa-jeyeede",
        "genre": "taali",
        "level": PedagogicalLevelCode.B1,
        "title_fr": "Fable orale (Taalol) : Le lièvre et la vache (Fii nafa jeyeede)",
        "title_fuc": "Taalol : Sari e nagge",
        "required_concepts": ["fuc:gram:preterite-no", "fuc:gram:relative-clause-bracketing"],
        "min_r": 0.80,
        "min_s": 2.0,
        "source_code": "pc-gn-pular-2000",
        "source_locator": "Text 2 — Fable, p. 97 (d'après Sitta Nde Dawi Wowti Jannde, Labé 1992)",
        "contextual_note_fr": (
            "Le « taalol » (pl. taali) est un conte animalier traditionnel à visée morale ou satirique. "
            "Dans « Fii nafa jeyeede », le lièvre (sari) libre se moque de la vache (nagge) attachée au piquet — "
            "jusqu'à ce qu'un chasseur tire sur le lièvre sans protection. Ce récit illustre aussi comment la littérature orale "
            "reflète les débats historiques sur la liberté, la protection et les hiérarchies sociales : "
            "elle se lit avec son contexte historique, jamais comme un dogme."
        ),
    },
    {
        "slug": "gimmballa-maasina-patrimoine",
        "genre": "taariindi",
        "level": PedagogicalLevelCode.B1_PLUS,
        "title_fr": "Patrimoine du Maasina : Le Gimmballa et les saisons de la crue",
        "title_fuc": "Puɗɗirka Maasina : Gimmballa e ilam",
        "required_concepts": ["ffm:read:anaphora-leydi-ilam", "pan:comp:infinitive-de-gol-go"],
        "min_r": 0.80,
        "min_s": 3.0,
        "source_code": "puddirka-maasina",
        "source_locator": "Puɗɗirka Maasina, pp. 4–6",
        "contextual_note_fr": (
            "Au cœur du delta intérieur du Niger (région de Mopti, Mali), le Gimmballa et le terroir des Jaɓtooji "
            "vivent au rythme de la crue (« ilam ») entre juillet et janvier, qui nourrit le bourgou (« burgu ») et les pâturages. "
            "Lire des textes du Maasina aux côtés du Fuuta Tooro et du Fuuta Jaloo montre l'unité profonde de la culture pastorale et littéraire peule."
        ),
    },
]


class Command(BaseCommand):
    help = "Charge de manière idempotente le Lot 5 (B1/B1+, ouverture Maasina ffm & Adamawa fub, 614 alignements)."

    @transaction.atomic
    def handle(self, *args, **options) -> None:
        fuc = PdlVariety.objects.filter(code="fuc").first()
        ffm = PdlVariety.objects.filter(code="ffm").first()
        fub = PdlVariety.objects.filter(code="fub").first()
        course = PdlCourse.objects.filter(slug="pulaar-fuuta-tooro-reference").first()
        if not (fuc and ffm and fub and course):
            self.stderr.write("Prérequis manquants : exécutez d'abord `init_pandialectal` et `seed_pandialectal_lot2`.")
            return

        # 1. Ouvrir Maasina (ffm) et Adamawa (fub) dans le module Comparer
        PdlVariety.objects.filter(code__in=["ffm", "fub"]).update(is_comparison_enabled=True)

        lic_tocheck = PdlLicense.objects.get(code="TO-CHECK")
        src_maasina, _ = PdlDocumentarySource.objects.update_or_create(
            code="puddirka-maasina",
            defaults={
                "title": "Puɗɗirka Maasina — Textes culturels et géographie orale (Gimmballa / Jaɓtooji)",
                "authors": "Corpus Maasina (Puɗɗirk Maasina- Pulaar.doc.pdf)",
                "publication_year": None,
                "variety_code": "ffm",
                "rights_status": "to_check",
                "url": "",
                "license": lic_tocheck,
                "notes": "Vérifié localement (106 p., UTF-8 NFC propre : Dewgal, Ɓesngu, Taadorɗi, Gimmballa). En attente d'audit droits.",
            },
        )
        src_bah_sih = PdlDocumentarySource.objects.get(code="bah-sih-align")
        src_fuf_guide = PdlDocumentarySource.objects.get(code="pc-gn-pular-2000")
        contributor = PdlContributor.objects.get(code="equipe-editorial-kaloum24")
        sources_map = {
            "puddirka-maasina": src_maasina,
            "bah-sih-align": src_bah_sih,
            "pc-gn-pular-2000": src_fuf_guide,
        }

        # 2. Importer les 614 alignements ffm (236) et fub (378) via bulk_create
        data_file = Path(__file__).resolve().parents[2] / "data" / "lot5_multivariety.json"
        corpus = json.loads(data_file.read_text(encoding="utf-8"))
        varieties_map = {"ffm": ffm, "fub": fub}

        existing_pairs = set(
            PdlCrossVarietyAlignment.objects.filter(variety__code__in=["ffm", "fub"], semver="1.0.0").values_list(
                "capsule_code", "variety__code"
            )
        )
        to_create: list[PdlCrossVarietyAlignment] = []
        for v_code in ("ffm", "fub"):
            v_obj = varieties_map[v_code]
            for item in corpus.get(v_code, []):
                key = (item["capsule_code"], v_code)
                if key in existing_pairs:
                    continue
                existing_pairs.add(key)
                to_create.append(
                    PdlCrossVarietyAlignment(
                        capsule_code=item["capsule_code"],
                        anchor_variety=fuc,
                        variety=v_obj,
                        semver="1.0.0",
                        anchor_text=item["anchor_text"],
                        target_text=item["target_text"],
                        meaning_fr=item["meaning_fr"],
                        relation_type=item["relation_type"],
                        common_vs_varying_note_fr=item["note_fr"],
                        transfer_tau=item["transfer_tau"],
                        ui_language_code=UiLanguage.FR,
                        pedagogical_level_code=PedagogicalLevelCode.B1_PLUS,
                        target_competency=TargetCompetency.DIALECT_COMPARISON,
                        source=src_bah_sih,
                        source_locator=item["locator"],
                        contributor=contributor,
                        attribution_mode=AttributionMode.COMMUNITY_COLLECTIVE,
                        license=src_bah_sih.license,
                        linguistic_validation_status=ValidationStatus.IN_REVIEW,
                    )
                )

        if to_create:
            PdlCrossVarietyAlignment.objects.bulk_create(to_create, batch_size=200, ignore_conflicts=True)

        # 3. Unités B1 (Unité 6) & B1+ (Unité 7)
        lessons_n = exercises_n = 0
        for u_data in UNITS_B1_B1PLUS:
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

        # 4. Nœuds culturels B1 / B1+
        for n_data in CULTURAL_NODES_LOT5:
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

        self.stdout.write(
            self.style.SUCCESS(
                f"Lot 5 Pandialectal initialisé : ffm & fub activés, {len(to_create)} capsules ffm/fub ajoutées "
                f"(total={PdlCrossVarietyAlignment.objects.count()}), {lessons_n} leçons B1/B1+ ({exercises_n} exercices) "
                f"et {len(CULTURAL_NODES_LOT5)} nœuds culturels."
            )
        )
