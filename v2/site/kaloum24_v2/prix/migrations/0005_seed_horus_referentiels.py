"""Migration de données idempotente : référentiels pays & sources vérifiées HORUS (H1)."""
from django.db import migrations

PAYS_SEED = [
    # 5 pays pilotes Vague 1
    ("GIN", "GN", "Guinée", "GNF", "CEDEAO_HORS_UEMOA", 1, True),
    ("SEN", "SN", "Sénégal", "XOF", "UEMOA", 1, True),
    ("MLI", "ML", "Mali", "XOF", "UEMOA", 1, True),
    ("CIV", "CI", "Côte d'Ivoire", "XOF", "UEMOA", 1, True),
    ("SLE", "SL", "Sierra Leone", "SLE", "CEDEAO_HORS_UEMOA", 1, True),
    # Référence internationale (Niveau 1)
    ("WLD", "", "Marchés internationaux", "USD", "INTERNATIONAL", 1, True),
    # 11 pays d'extension Afrique de l'Ouest (inactifs jusqu'à H5)
    ("BFA", "BF", "Burkina Faso", "XOF", "UEMOA", 2, False),
    ("GMB", "GM", "Gambie", "GMD", "CEDEAO_HORS_UEMOA", 2, False),
    ("GNB", "GW", "Guinée-Bissau", "XOF", "UEMOA", 2, False),
    ("NER", "NE", "Niger", "XOF", "UEMOA", 2, False),
    ("LBR", "LR", "Liberia", "LRD", "CEDEAO_HORS_UEMOA", 3, False),
    ("GHA", "GH", "Ghana", "GHS", "CEDEAO_HORS_UEMOA", 3, False),
    ("BEN", "BJ", "Bénin", "XOF", "UEMOA", 3, False),
    ("TGO", "TG", "Togo", "XOF", "UEMOA", 3, False),
    ("NGA", "NG", "Nigeria", "NGN", "CEDEAO_HORS_UEMOA", 3, False),
    ("MRT", "MR", "Mauritanie", "MRU", "SAHEL_HORS_CEDEAO", 3, False),
    ("CPV", "CV", "Cap-Vert", "CVE", "CEDEAO_HORS_UEMOA", 3, False),
]

SOURCES_SEED = [
    {
        "code": "wfp_hdx",
        "nom": "WFP Food Prices (via HDX / HAPI v2)",
        "organisme": "Programme alimentaire mondial (PAM) / OCHA HDX",
        "nature": "institutionnelle",
        "url": "https://data.humdata.org/dataset/global-wfp-food-prices",
        "licence": "CC BY-IGO",
        "attribution": "Programme alimentaire mondial (PAM), via HDX — CC BY-IGO",
        "frequence": "Mensuelle",
        "fiabilite_defaut": 90,
    },
    {
        "code": "wb_pink_sheet",
        "nom": "World Bank Commodity Markets (Pink Sheet)",
        "organisme": "Banque mondiale",
        "nature": "institutionnelle",
        "url": "https://www.worldbank.org/en/research/commodity-markets",
        "licence": "CC BY 4.0",
        "attribution": "Banque mondiale — Commodity Markets (Pink Sheet), CC BY 4.0",
        "frequence": "Mensuelle",
        "fiabilite_defaut": 95,
    },
    {
        "code": "fao_ffpi",
        "nom": "FAO Food Price Index (FFPI)",
        "organisme": "Organisation des Nations unies pour l'alimentation et l'agriculture (FAO)",
        "nature": "institutionnelle",
        "url": "https://www.fao.org/worldfoodsituation/foodpricesindex/en/",
        "licence": "Open Data FAO",
        "attribution": "FAO — Indice des prix des produits alimentaires (base 2014–2016 = 100)",
        "frequence": "Mensuelle",
        "fiabilite_defaut": 95,
    },
    {
        "code": "imf_pcps",
        "nom": "IMF Primary Commodity Prices",
        "organisme": "Fonds monétaire international (FMI)",
        "nature": "institutionnelle",
        "url": "https://www.imf.org/en/Research/commodity-prices",
        "licence": "Open Data FMI",
        "attribution": "FMI — Primary Commodity Prices",
        "frequence": "Mensuelle",
        "fiabilite_defaut": 95,
    },
    {
        "code": "fews_net",
        "nom": "FEWS NET Data Warehouse (FDW)",
        "organisme": "FEWS NET",
        "nature": "institutionnelle",
        "url": "https://fdw.fews.net/api/marketpricefacts/",
        "licence": "Usage public avec attribution",
        "attribution": "FEWS NET Data Warehouse",
        "frequence": "Mensuelle / Hebdomadaire",
        "fiabilite_defaut": 90,
    },
    {
        "code": "bcrg",
        "nom": "Cours de référence BCRG (GNF)",
        "organisme": "Banque Centrale de la République de Guinée",
        "nature": "officielle",
        "url": "https://www.bcrg-guinee.org",
        "licence": "Donnée publique officielle",
        "attribution": "Banque Centrale de la République de Guinée (BCRG)",
        "frequence": "Quotidienne (jours ouvrés)",
        "fiabilite_defaut": 98,
    },
    {
        "code": "bceao",
        "nom": "BCEAO — Parité fixe EUR/XOF et IHPC",
        "organisme": "Banque Centrale des États de l'Afrique de l'Ouest",
        "nature": "officielle",
        "url": "https://www.bceao.int",
        "licence": "Donnée publique officielle",
        "attribution": "BCEAO (parité légale 1 EUR = 655,957 XOF)",
        "frequence": "Fixe (parité) / Mensuelle (IHPC)",
        "fiabilite_defaut": 99,
    },
    {
        "code": "bsl",
        "nom": "Bank of Sierra Leone Exchange Rates (SLE)",
        "organisme": "Bank of Sierra Leone",
        "nature": "officielle",
        "url": "https://www.bsl.gov.sl",
        "licence": "Donnée publique officielle",
        "attribution": "Bank of Sierra Leone (BSL)",
        "frequence": "Quotidienne (jours ouvrés)",
        "fiabilite_defaut": 97,
    },
    {
        "code": "sonap",
        "nom": "SONAP — Prix officiels carburants Guinée",
        "organisme": "Société Nationale des Pétroles (Guinée)",
        "nature": "officielle",
        "url": "https://www.sonapguinee.com",
        "licence": "Communiqué officiel",
        "attribution": "SONAP Guinée",
        "frequence": "À chaque révision",
        "fiabilite_defaut": 95,
    },
    {
        "code": "cnh_sen",
        "nom": "CNH — Prix officiels carburants Sénégal",
        "organisme": "Comité National des Hydrocarbures (Sénégal)",
        "nature": "officielle",
        "url": "https://www.primature.sn",
        "licence": "Arrêté officiel",
        "attribution": "CNH Sénégal",
        "frequence": "À chaque révision",
        "fiabilite_defaut": 95,
    },
    {
        "code": "onap_mli",
        "nom": "ONAP — Prix plafonds carburants Mali",
        "organisme": "Office National des Produits Pétroliers (Mali)",
        "nature": "officielle",
        "url": "",
        "licence": "Communiqué officiel",
        "attribution": "ONAP Mali",
        "frequence": "Mensuelle",
        "fiabilite_defaut": 92,
    },
    {
        "code": "dgh_civ",
        "nom": "DGH — Prix officiels carburants Côte d'Ivoire",
        "organisme": "Direction Générale des Hydrocarbures (Côte d'Ivoire)",
        "nature": "officielle",
        "url": "https://www.commerce.gouv.ci",
        "licence": "Communiqué officiel",
        "attribution": "DGH Côte d'Ivoire",
        "frequence": "Mensuelle",
        "fiabilite_defaut": 95,
    },
    {
        "code": "npra_sle",
        "nom": "NPRA — Prix officiels carburants Sierra Leone",
        "organisme": "National Petroleum Regulatory Authority (Sierra Leone)",
        "nature": "officielle",
        "url": "https://www.pra.gov.sl",
        "licence": "Communiqué officiel",
        "attribution": "NPRA Sierra Leone",
        "frequence": "À chaque révision",
        "fiabilite_defaut": 95,
    },
    {
        "code": "citoyen_horus",
        "nom": "Baromètre participatif Kaloum24 / HORUS",
        "organisme": "Contributeurs citoyens (agrégé & modéré)",
        "nature": "participative",
        "url": "",
        "licence": "CC BY 4.0 (agrégats anonymisés)",
        "attribution": "Baromètre citoyen Kaloum24 / HORUS",
        "frequence": "Continue",
        "fiabilite_defaut": 60,
    },
]


def seed_referentiels(apps, schema_editor):
    Pays = apps.get_model("prix", "Pays")
    SourceDonnee = apps.get_model("prix", "SourceDonnee")
    Lieu = apps.get_model("prix", "Lieu")
    Observation = apps.get_model("prix", "Observation")
    TauxChange = apps.get_model("prix", "TauxChange")

    pays_map = {}
    for iso3, iso2, nom, devise, zone, vague, actif in PAYS_SEED:
        obj, _ = Pays.objects.get_or_create(
            iso3=iso3,
            defaults={
                "iso2": iso2,
                "nom": nom,
                "devise_defaut": devise,
                "zone_economique": zone,
                "vague": vague,
                "actif": actif,
            },
        )
        pays_map[iso3] = obj

    src_map = {}
    for data in SOURCES_SEED:
        code = data["code"]
        defaults = {k: v for k, v in data.items() if k != "code"}
        obj, _ = SourceDonnee.objects.get_or_create(code=code, defaults=defaults)
        src_map[code] = obj

    # Rattacher les données guinéennes préexistantes (rétrocompatibilité)
    gin = pays_map["GIN"]
    wfp = src_map["wfp_hdx"]
    bcrg = src_map["bcrg"]
    Lieu.objects.filter(pays__isnull=True).update(pays=gin)
    Observation.objects.filter(pays__isnull=True).update(pays=gin)
    Observation.objects.filter(source_donnee__isnull=True).update(source_donnee=wfp)
    TauxChange.objects.filter(devise_base="GNF", source_donnee__isnull=True).update(source_donnee=bcrg)


def unseed_referentiels(apps, schema_editor):
    # Opération non destructive au rollback de données.
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("prix", "0004_horus_socle_regional"),
    ]

    operations = [
        migrations.RunPython(seed_referentiels, unseed_referentiels),
    ]
