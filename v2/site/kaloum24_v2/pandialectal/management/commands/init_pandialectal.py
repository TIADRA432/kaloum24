"""Commande idempotente `init_pandialectal` : sème uniquement la structure linguistique et de gouvernance sourcée.

Respecte strictement les règles non négociables de Kaloum24 et de la spécification :
- Zéro phrase inventée, zéro contenu non validé publié comme leçon publique ;
- Seules les métadonnées référentielles vérifiées (licences, sources scientifiques,
  variétés ISO 639-3, 5 niveaux opérationnels/CECRL, 22 classes nominales attestées du Fuuta Tooro
  et 8 séries de mutation consonantique initiale + contraste verbal Fuuta Jaloo) sont initialisées ;
- `get_or_create` exclusivement : ne réécrit jamais une modification humaine faite en base.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from kaloum24_v2.pandialectal.models import (
    PedagogicalLevelCode,
    PdlCourse,
    PdlDocumentarySource,
    PdlLevel,
    PdlLicense,
    PdlMorphologicalRule,
    PdlNounClass,
    PdlRegion,
    PdlVariety,
)

LICENSES = [
    ("CC0-1.0", "Creative Commons Zero v1.0 Universal", True, True, True, True, False),
    ("CC-BY-4.0", "Creative Commons Attribution 4.0 International", True, True, True, True, False),
    ("CC-BY-SA-4.0", "Creative Commons Attribution-ShareAlike 4.0", True, True, True, False, False),
    ("CC-BY-NC-SA-4.0", "Creative Commons Attribution-NonCommercial-ShareAlike 4.0", True, True, False, False, False),
    ("APP-EDU-RESTRICTED-1.0", "Diffusion pédagogique restreinte Pulaar Pandialectal (sans IA/redistribution)", True, True, False, False, False),
    ("REFERENCE-ONLY", "Consultation scientifique uniquement — non publiable tel quel", False, False, False, False, False),
    ("TO-CHECK", "Droits à vérifier — bloqué à la publication publique", False, False, False, False, False),
]

SOURCES = [
    (
        "decret-sn-2005-988",
        "Décret n° 2005-988 du 21 octobre 2005 relatif à l'orthographe et la séparation des mots en pulaar (JO Sénégal n° 6280)",
        "République du Sénégal",
        2005,
        "fuc",
        "public_domain",
        "CC0-1.0",
    ),
    (
        "sylla-1982-grammaire",
        "Grammaire moderne du pulaar",
        "Yéro Sylla",
        1982,
        "fuc",
        "reference_only",
        "REFERENCE-ONLY",
    ),
    (
        "paradis-1992-nominal-classes",
        "Lexical Phonology and Morphology: The Nominal Classes in Fula",
        "Carole Paradis",
        1992,
        "fuc",
        "reference_only",
        "REFERENCE-ONLY",
    ),
    (
        "diallo-a-2015-precis-fj",
        "Précis de grammaire et de lexique du peul du Fouta Djallon",
        "Abdourahmane Diallo",
        2015,
        "fuf",
        "reference_only",
        "REFERENCE-ONLY",
    ),
    (
        "diallo-ms-1992-suffixation",
        "La suffixation verbale en pular (peul du Fouta-Djallon)",
        "Mamadou Saliou Diallo",
        1992,
        "fuf",
        "reference_only",
        "REFERENCE-ONLY",
    ),
    (
        "breedveld-1995-maasinankoore",
        "Form and Meaning in Fulfulde: A Morphophonemic Study of Maasinankoore",
        "Janneke O. Breedveld",
        1995,
        "ffm",
        "reference_only",
        "REFERENCE-ONLY",
    ),
    (
        "arnott-1970-fula",
        "The Nominal and Verbal Systems of Fula",
        "D. W. Arnott",
        1970,
        "fuv",
        "reference_only",
        "REFERENCE-ONLY",
    ),
    (
        "seydou-1998-pluridialectal",
        "Dictionnaire pluridialectal des racines verbales du peul : peul-français-anglais",
        "Christiane Seydou (dir.)",
        1998,
        "fuc",
        "reference_only",
        "REFERENCE-ONLY",
    ),
]

VARIETIES = [
    (
        "fuc",
        "Pulaar du Fuuta Tooro",
        "Pulaar (Fuuta Tooro)",
        "Pulaar (Fuutankoore)",
        "pula1263",
        "Sénégal, Mauritanie (Vallée du fleuve Sénégal, Jeeri), Gambie, Mali occidental",
        "SN-2005",
        True,
        "-de / -ude / -aade / -eede",
        True,
        True,
        1,
    ),
    (
        "fuf",
        "Pular du Fuuta Jaloo",
        "Pular (Fuuta Jallon)",
        "Pular (Fuuta Jaloo)",
        "pula1262",
        "Guinée, Guinée-Bissau, Sierra Leone, Sénégal méridional",
        "GN-POST-1989",
        False,
        "-ugol / -agol / -egol",
        False,
        True,
        2,
    ),
    (
        "ffm",
        "Fulfulde du Maasina",
        "Maasina Fulfulde",
        "Fulfulde Maasinankoore",
        "maas1239",
        "Mali central (Delta intérieur du Niger : Mopti, Djenné, Ténenkou)",
        "ML-DNAFLA",
        True,
        "-de / -ude",
        False,
        True,
        3,
    ),
    (
        "fub",
        "Fulfulde de l'Adamawa",
        "Adamawa Fulfulde",
        "Fulfulde Adamawa",
        "adam1253",
        "Cameroun septentrional (Maroua, Garoua, Ngaoundéré), Nigéria oriental, Tchad",
        "CM-BAMAKO",
        True,
        "-go / -ugo",
        False,
        True,
        4,
    ),
    (
        "fuh",
        "Fulfulde du Niger occidental",
        "Western Niger Fulfulde",
        "Fulfulde Gorgal / Niiser",
        "west2454",
        "Niger occidental et Burkina Faso oriental",
        "NE-NIAMEY-1978",
        True,
        "-de / -ude",
        False,
        False,
        5,
    ),
]

# Les 22 classes attestées pour le référentiel Fuuta Tooro (fuc) — Sylla 1982, Paradis 1992, Décret 2005-988
FUC_NOUN_CLASSES = [
    (1, "o", "O", "o", ["ɓe"], ["-o", "-jo", "-ɗo", "-∅"], "Humains au singulier et accueil d'emprunts singuliers", 1, "circle"),
    (2, "ɓe", "C", "ɓe", [], ["-ɓe", "-'en"], "Humains au pluriel (pluriel régulier de la classe o)", 1, "double-circle"),
    (3, "nde", "C", "nde", ["ɗe"], ["-re", "-de", "-nde", "-e"], "Objets globulaires/sphériques, fruits, lieux, unités de temps, écrits", 2, "round-rect"),
    (4, "ndi", "P", "ndi", ["ɗi"], ["-ri", "-di", "-ndi", "-i"], "Mâles reproducteurs, céréales et masses grenues, métaux, terres", 3, "hex"),
    (5, "ndu", "C", "ndu", ["ɗi"], ["-ru", "-du", "-ndu", "-u"], "Contenants creux, instruments circulaires, astres, certains animaux", 2, "bowl"),
    (6, "nge", "C", "nge", ["ɗi"], ["-ge", "-nge", "-e"], "Vache/bovins, soleil (naange), feu (yiite), faim (heege)", 3, "horn"),
    (7, "ngo", "C", "ngo", ["ɗe"], ["-go", "-ngo", "-o"], "Parties du corps articulées, habitat (wuro), fleuve (maayo), actes vocaux", 3, "arch"),
    (8, "ngu", "P", "ngu", ["ɗi"], ["-gu", "-ngu", "-u"], "Équidés, poissons, insectes, collectifs et abstraits de statut (pulaagu)", 3, "shield"),
    (9, "ngal", "O", "ngal", ["ɗe"], ["-gal", "-al", "-ngal"], "Oiseaux/volailles, grands objets en bois, membres, augmentatif singulier en fuc", 2, "beam"),
    (10, "ngol", "O", "ngol", ["ɗi", "ɗe"], ["-gol", "-ol", "-wol"], "Objets longs/filiformes (laawol, ɓoggol) et noms d'action verbale (-gol)", 2, "line"),
    (11, "ka", "P", "ka", ["ɗe", "ɗi"], ["-a", "-ka", "-ha"], "Cavités, embarcations (laana), abstraits et emprunts intégrés", 3, "hollow"),
    (12, "ki", "O", "ki", ["ɗe"], ["-ki", "-hi", "-i"], "Arbres (lekki), objets droits ou tranchants (laɓi), qualités d'état", 2, "stem"),
    (13, "ko", "C", "ko", ["ɗe"], ["-ko", "-ho", "-o"], "Herbes (huɗo), feuillages/sauces feuilles (haako), bouche (hunduko)", 3, "leaf"),
    (14, "kol", "O", "kol", ["ɗi"], ["-hol", "-kol"], "Jeune bovidé femelle (ñalahol kol — classe résiduelle fermée)", 4, "calf-tag"),
    (15, "ba", "P", "ba", ["ɗi"], ["-wa", "-ba", "-mba", "-a"], "Quadrupèdes moyens et grands hors bovins/équidés (mbeewa ba, mbabba ba)", 4, "quad"),
    (16, "ɗam", "P", "ɗam", [], ["-am", "-ɗam", "-jam"], "Liquides, fluides et masses non dénombrables (ndiyam, kosam, nebbam)", 1, "wave"),
    (17, "ɗum", "O", "ɗum", [], ["-ɗum", "-um"], "Classe neutre pronominale, impersonnelle et déverbale instrumentale", 4, "dot-ring"),
    (18, "ngel", "O", "ngel", ["kon"], ["-el", "-gel", "-ngel", "-wel"], "Diminutif singulier dénombrable productif (cukalel ngel)", 3, "diamond-sm"),
    (19, "kal", "O", "kal", [], ["-hal", "-kal", "-al"], "Diminutif partitif de masse / petite quantité (ndiyahal kal)", 3, "drop-sm"),
    (20, "kon", "P", "kon", [], ["-on", "-kon", "-hon"], "Diminutif pluriel dénombrable (cukalon kon — déclenche grade P en fuc)", 3, "diamonds"),
    (21, "ɗe", "O", "ɗe", [], ["-e", "-ɗe", "-je", "-le"], "Pluriel non-humain (majoritairement objets inanimés, arbres, membres)", 2, "stack-e"),
    (22, "ɗi", "O", "ɗi", [], ["-i", "-ɗi", "-ji", "-li"], "Pluriel non-humain (majoritairement animés non-humains, contenants, emprunts)", 2, "stack-i"),
]

FUC_MUTATION_SERIES = [
    ("mut-f-p", "f", "p", "p", "Devant toutes voyelles", "f alterne avec p (ex. Pullo -> Fulɓe ; o fiyii -> ɓe piyii)."),
    ("mut-s-c", "s", "c", "c", "Devant toutes voyelles", "s alterne avec c [tʃ] (ex. suudu -> cuuɗi ; o soodii -> ɓe coodii)."),
    ("mut-h-k", "h", "k", "k", "Devant toutes voyelles", "h alterne avec k (ex. hoore -> ko'e ; o haalii -> ɓe kaalii)."),
    ("mut-w-b-mb", "w", "b", "mb", "Racines historiques *b devant toutes voyelles", "w -> b -> mb (ex. waandu -> baaɗi -> mbaaɗon ; o waɗii -> ɓe mbaɗii)."),
    ("mut-w-g-ng", "w", "g", "ng", "Racines historiques *g devant a, o, u", "w -> g -> ng devant a, o, u (ex. wuro -> gure ; worɓe <- gorko)."),
    ("mut-y-g-ng", "y", "g", "ng", "Racines historiques *g devant e, i", "y -> g -> ng devant e, i (ex. yiitere -> gite ; o yimii -> ɓe ngimii)."),
    ("mut-r-d-nd", "r", "d", "nd", "Devant toutes voyelles", "r -> d -> nd (ex. rawandu -> dawaaɗi -> ndawakon ; o remii -> ɓe ndemii)."),
    ("mut-y-j-nj", "y", "j", "nj", "Racines historiques *j devant toutes voyelles", "y -> j -> nj (ex. yaare -> jahe ; o yahii -> ɓe njahii)."),
]


class Command(BaseCommand):
    help = "Initialise de façon idempotente les référentiels sourcés de Pulaar Pandialectal."

    @transaction.atomic
    def handle(self, *args, **options):
        lic_map = {}
        for code, name, pub, off, corp, asr, tts in LICENSES:
            lic, _ = PdlLicense.objects.get_or_create(
                code=code,
                defaults={
                    "name": name,
                    "is_publishable": pub,
                    "allows_offline_caching": off,
                    "allows_open_corpus_export": corp,
                    "allows_asr_training": asr,
                    "allows_tts_cloning": tts,
                },
            )
            lic_map[code] = lic

        src_map = {}
        for code, title, authors, year, v_code, r_status, lic_code in SOURCES:
            src, _ = PdlDocumentarySource.objects.get_or_create(
                code=code,
                defaults={
                    "title": title,
                    "authors": authors,
                    "publication_year": year,
                    "variety_code": v_code,
                    "rights_status": r_status,
                    "license": lic_map[lic_code],
                },
            )
            src_map[code] = src

        var_map = {}
        for code, n_fr, n_en, auto, glotto, area, ortho, mut_pl, inf, is_ref, is_cmp, order in VARIETIES:
            var, _ = PdlVariety.objects.get_or_create(
                code=code,
                defaults={
                    "name_fr": n_fr,
                    "name_en": n_en,
                    "autonym": auto,
                    "glottocode": glotto,
                    "geographic_area_fr": area,
                    "orthography_standard_code": ortho,
                    "has_plural_verb_initial_mutation": mut_pl,
                    "infinitive_active_ending": inf,
                    "is_reference_track": is_ref,
                    "is_comparison_enabled": is_cmp,
                    "display_order": order,
                },
            )
            var_map[code] = var

        regions_seed = [
            ("sn-ft-podor", "fuc", "Fuuta Tooro — Podor / Lawa-Bossea", "SN"),
            ("sn-ft-matam", "fuc", "Fuuta Tooro — Matam / Damga", "SN"),
            ("mr-ft-gorgol", "fuc", "Fuuta Tooro — Rive mauritanienne (Brakna / Gorgol)", "MR"),
            ("gn-fj-labe", "fuf", "Fuuta Jaloo — Labé", "GN"),
            ("gn-fj-dalaba", "fuf", "Fuuta Jaloo — Dalaba / Timbo", "GN"),
            ("ml-maasina-mopti", "ffm", "Maasina — Mopti / Delta intérieur", "ML"),
            ("cm-adamawa-maroua", "fub", "Adamawa — Maroua / Garoua", "CM"),
        ]
        for r_code, v_code, r_name, iso2 in regions_seed:
            PdlRegion.objects.get_or_create(
                code=r_code,
                defaults={"variety": var_map[v_code], "name_fr": r_name, "country_iso2": iso2},
            )

        fuc = var_map["fuc"]
        fuf = var_map["fuf"]
        sylla_src = src_map["sylla-1982-grammaire"]
        diallo_src = src_map["diallo-a-2015-precis-fj"]

        created_classes = 0
        for num, marker, grade, det, pls, allos, sem, wave, shape in FUC_NOUN_CLASSES:
            _, created = PdlNounClass.objects.get_or_create(
                variety=fuc,
                marker=marker,
                defaults={
                    "class_number": num,
                    "canonical_initial_grade": grade,
                    "definite_determiner": det,
                    "plural_markers_json": pls,
                    "allomorphs_json": allos,
                    "semantic_category_fr": sem,
                    "pedagogical_wave": wave,
                    "visual_shape_token": shape,
                    "source": sylla_src,
                    "source_locator": "Sylla (1982) & Décret SN 2005-988",
                },
            )
            created_classes += int(created)

        for code, gc, go, gp, cond, expl in FUC_MUTATION_SERIES:
            PdlMorphologicalRule.objects.get_or_create(
                variety=fuc,
                code=code,
                defaults={
                    "rule_family": "initial_mutation",
                    "grade_continuant": gc,
                    "grade_occlusive": go,
                    "grade_prenasalized": gp,
                    "phonological_condition_fr": cond,
                    "learner_explanation_fr": expl,
                    "dialectal_contrast_fr": "En Pular du Fuuta Jaloo (fuf), le verbe conjugué ne mute pas au pluriel.",
                    "source": sylla_src,
                    "source_locator": "Sylla (1982), chap. Alternances consonantiques",
                },
            )

        PdlMorphologicalRule.objects.get_or_create(
            variety=fuf,
            code="fuf-verb-plural-invariance",
            defaults={
                "rule_family": "initial_mutation",
                "phonological_condition_fr": "Verbe conjugué aux personnes du pluriel et en inversion",
                "learner_explanation_fr": "En Pular du Fuuta Jaloo, l'initiale du verbe reste stable au pluriel (o yahii / ɓe yahii).",
                "dialectal_contrast_fr": "Contraste majeur avec le Fuuta Tooro (fuc : o yahii / ɓe njahii).",
                "source": diallo_src,
                "source_locator": "A. Diallo (2015)",
            },
        )

        course, _ = PdlCourse.objects.get_or_create(
            slug="pulaar-fuuta-tooro-reference",
            defaults={
                "reference_variety": fuc,
                "title_fr": "Pulaar Pandialectal — Parcours Fuuta Tooro & Intercompréhension",
                "title_en": "Pan-Dialectal Pulaar — Fuuta Tooro Reference & Cross-Variety Track",
            },
        )

        levels_seed = [
            (PedagogicalLevelCode.PRE_A1, 1, False, "Niveau 1 : Pré-A1 / Initiation", "Level 1: Pre-A1 / Initiation"),
            (PedagogicalLevelCode.A1, 2, True, "Niveau 2 : A1 — Découverte", "Level 2: A1 — Breakthrough"),
            (PedagogicalLevelCode.A2, 3, True, "Niveau 3 : A2 — Survie sociale", "Level 3: A2 — Waystage"),
            (PedagogicalLevelCode.B1, 4, True, "Niveau 4 : B1 — Seuil d'autonomie", "Level 4: B1 — Threshold"),
            (PedagogicalLevelCode.B1_PLUS, 5, False, "Niveau 5 : B1+ / Approfondissement", "Level 5: B1+ / Advanced Bridge"),
        ]
        for l_code, order, is_cefr, t_fr, t_en in levels_seed:
            PdlLevel.objects.get_or_create(
                course=course,
                code=l_code,
                defaults={
                    "order": order,
                    "is_cefr_official_level": is_cefr,
                    "title_fr": t_fr,
                    "title_en": t_en,
                },
            )

        self.stdout.write(
            f"Pulaar Pandialectal initialisé : {len(VARIETIES)} variétés, "
            f"{PdlNounClass.objects.filter(variety=fuc).count()} classes fuc ({created_classes} créées)."
        )
