from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

TYPES_PRIX_CITOYEN = [
    ("paye", "Prix réellement payé"),
    ("demande", "Prix demandé / affiché"),
]
CODES_TYPE_PRIX = {code for code, _ in TYPES_PRIX_CITOYEN}

ETATS_PRODUIT_CITOYEN = [
    ("standard", "Standard / courant"),
    ("neuf", "Neuf"),
    ("occasion", "Occasion"),
]
CODES_ETAT_PRODUIT = {code for code, _ in ETATS_PRODUIT_CITOYEN}

STATUTS_RELEVE_CITOYEN = [
    ("a_confirmer", "À confirmer"),
    ("publie", "Confirmé / publié"),
    ("rejete", "Rejeté"),
    ("aberrant", "Écarté (valeur aberrante)"),
]

# ---- HORUS (P2 régional) : taxonomies normalisées -----------------------------------------

NIVEAUX_PRIX = [
    ("international", "Niveau 1 — Prix international"),
    ("gros", "Niveau 2 — Prix de gros"),
    ("detail", "Niveau 3 — Prix de détail"),
]
CODES_NIVEAU_PRIX = {code for code, _ in NIVEAUX_PRIX}

NATURES_SOURCE = [
    ("officielle", "Donnée officielle"),
    ("institutionnelle", "Donnée institutionnelle"),
    ("commerciale", "Donnée commerciale"),
    ("participative", "Donnée participative"),
    ("estimation", "Estimation"),
]

CATEGORIES_PRODUIT = [
    ("alimentation", "Alimentation"),
    ("energie", "Énergie"),
    ("construction", "Construction et logement"),
    ("transport", "Transport"),
    ("agriculture", "Agriculture"),
    ("mines", "Matières premières minières"),
    ("ppn", "Produits de première nécessité"),
]

ORIGINES_PRODUIT = [
    ("indiff", "Non précisé"),
    ("local", "Local"),
    ("importe", "Importé"),
]

STATUTS_DISPONIBILITE = [
    ("non_verifie", "Non vérifié"),
    ("disponible", "Disponible"),
    ("limitee", "Disponibilité limitée"),
    ("rupture", "Rupture de stock"),
]

REGIMES_PRIX = [
    ("libre", "Marché libre"),
    ("plafonne", "Prix plafonné / homologué"),
    ("subventionne", "Prix subventionné"),
]

TYPES_MARCHE = [
    ("capitale", "Capitale"),
    ("urbain", "Marché urbain"),
    ("rural", "Marché rural"),
    ("frontalier", "Marché frontalier"),
    ("national", "Référence nationale"),
    ("international", "Marché international"),
]


class Pays(models.Model):
    """Pays suivi par HORUS (5 pilotes Vague 1, 11 extensions, et WLD pour les marchés mondiaux)."""

    iso3 = models.CharField("code ISO-3", max_length=3, unique=True)
    iso2 = models.CharField("code ISO-2", max_length=2, blank=True)
    nom = models.CharField("nom du pays", max_length=80)
    devise_defaut = models.CharField("devise principale", max_length=5)
    zone_economique = models.CharField("zone économique", max_length=40, blank=True)
    vague = models.PositiveSmallIntegerField("vague de déploiement", default=1)
    actif = models.BooleanField("actif", default=False)
    smig_mensuel_local = models.DecimalField(
        "SMIG mensuel (devise locale)", max_digits=14, decimal_places=2, null=True, blank=True
    )
    smig_date_ref = models.DateField("date de référence SMIG", null=True, blank=True)
    smig_source = models.CharField("source SMIG", max_length=200, blank=True)

    class Meta:
        ordering = ["vague", "nom"]
        verbose_name = "pays"
        verbose_name_plural = "pays"

    def __str__(self):
        return f"{self.nom} ({self.iso3})"


class SourceDonnee(models.Model):
    """Source documentée et tracée : toute série HORUS pointe vers une source identifiable."""

    code = models.SlugField("code", max_length=40, unique=True)
    nom = models.CharField("nom", max_length=140)
    organisme = models.CharField("organisme responsable", max_length=140)
    nature = models.CharField("nature", max_length=20, choices=NATURES_SOURCE)
    url = models.URLField("URL officielle", max_length=300, blank=True)
    licence = models.CharField("licence / conditions", max_length=120, blank=True)
    attribution = models.CharField("mention d'attribution", max_length=240, blank=True)
    frequence = models.CharField("fréquence de publication", max_length=40, blank=True)
    fiabilite_defaut = models.PositiveSmallIntegerField("fiabilité par défaut (0-100)", default=80)

    class Meta:
        ordering = ["nom"]
        verbose_name = "source de données"
        verbose_name_plural = "sources de données"

    def __str__(self):
        return f"{self.nom} ({self.get_nature_display()})"


class Produit(models.Model):
    """Produit suivi. `code` = nom exact dans le jeu de données d'origine (clé d'import)."""

    code = models.CharField("code d'origine", max_length=80, unique=True)
    nom = models.CharField("nom", max_length=80)
    unite = models.CharField("unité", max_length=20, help_text="kg, litre, pièce…")
    ordre = models.PositiveSmallIntegerField("ordre d'affichage", default=100)
    a_la_une = models.BooleanField("sur l'accueil", default=False)
    categorie = models.CharField("catégorie", max_length=20, choices=CATEGORIES_PRODUIT, default="alimentation")
    origine = models.CharField("origine", max_length=10, choices=ORIGINES_PRODUIT, default="indiff")
    vague = models.PositiveSmallIntegerField("vague", default=1)
    est_peoa_standard = models.BooleanField("PEOA standardisé", default=False)
    niveau_defaut = models.CharField("niveau par défaut", max_length=16, choices=NIVEAUX_PRIX, default="detail")

    class Meta:
        ordering = ["ordre", "nom"]
        verbose_name = "produit"

    def __str__(self):
        return self.nom


class MappingSourceProduit(models.Model):
    """Correspondance entre le code d'une source externe (WFP, WB, FEWS NET…) et un produit HORUS."""

    source = models.ForeignKey(SourceDonnee, on_delete=models.CASCADE, related_name="mappings_produits")
    code_externe = models.CharField("code externe", max_length=120)
    produit = models.ForeignKey(Produit, on_delete=models.CASCADE, related_name="mappings_sources")
    unite_externe = models.CharField("unité externe", max_length=30, blank=True)
    facteur_vers_canonique = models.DecimalField(
        "facteur vers l'unité canonique", max_digits=12, decimal_places=6, default=Decimal("1")
    )
    est_conversion_volume = models.BooleanField("conversion de conditionnement/volume", default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["source", "code_externe"], name="prix_map_src_code_uniq"),
        ]
        verbose_name = "mapping source-produit"
        verbose_name_plural = "mappings source-produit"

    def __str__(self):
        return f"{self.source.code}:{self.code_externe} → {self.produit.nom}"


class Lieu(models.Model):
    nom = models.CharField("marché", max_length=120)
    region = models.CharField("région", max_length=80, blank=True)
    pays = models.ForeignKey(
        Pays,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="marches",
        verbose_name="pays",
    )
    type_marche = models.CharField("type de marché", max_length=16, choices=TYPES_MARCHE, default="urbain")
    latitude = models.DecimalField("latitude", max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField("longitude", max_digits=9, decimal_places=6, null=True, blank=True)

    class Meta:
        ordering = ["nom"]
        verbose_name = "marché"
        verbose_name_plural = "marchés"
        constraints = [
            models.UniqueConstraint(fields=["pays", "nom"], name="prix_lieu_pays_nom_uniq"),
        ]

    def __str__(self):
        return self.nom


class Observation(models.Model):
    """Un prix relevé : un produit, un marché, un mois, un niveau. Toujours rattaché à sa source."""

    produit = models.ForeignKey(Produit, on_delete=models.CASCADE, related_name="observations")
    lieu = models.ForeignKey(Lieu, on_delete=models.CASCADE, related_name="observations")
    date = models.DateField("mois du relevé")
    prix = models.DecimalField("prix normalisé", max_digits=14, decimal_places=2)
    source = models.CharField("source", max_length=160, default="Programme alimentaire mondial (PAM), via HDX — CC BY-IGO")
    pays = models.ForeignKey(
        Pays,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="observations",
        verbose_name="pays",
    )
    source_donnee = models.ForeignKey(
        SourceDonnee,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="observations",
        verbose_name="source structurée",
    )
    niveau_prix = models.CharField("niveau de prix", max_length=16, choices=NIVEAUX_PRIX, default="detail", db_index=True)
    devise = models.CharField("devise normalisée", max_length=5, default="GNF", db_index=True)
    devise_brute = models.CharField("devise brute", max_length=5, blank=True, default="")
    prix_brut = models.DecimalField("prix brut d'origine", max_digits=14, decimal_places=4, null=True, blank=True)
    unite_brute = models.CharField("unité brute d'origine", max_length=30, blank=True, default="")
    facteur_conversion = models.DecimalField(
        "facteur de conversion appliqué", max_digits=12, decimal_places=6, default=Decimal("1")
    )
    est_conversion_volume = models.BooleanField("issu d'un conditionnement / volume", default=False)
    statut_disponibilite = models.CharField(
        "disponibilité", max_length=16, choices=STATUTS_DISPONIBILITE, default="non_verifie"
    )
    regime_prix = models.CharField("régime de prix", max_length=16, choices=REGIMES_PRIX, default="libre")
    niveau_confiance = models.PositiveSmallIntegerField("niveau de confiance (0-100)", default=85)
    est_estimation = models.BooleanField("estimation", default=False)
    date_collecte = models.DateField("date de collecte", null=True, blank=True)

    class Meta:
        ordering = ["-date"]
        verbose_name = "relevé de prix"
        verbose_name_plural = "relevés de prix"
        constraints = [
            models.UniqueConstraint(
                fields=["produit", "lieu", "date", "niveau_prix"],
                name="prix_unique_releve",
            ),
        ]
        indexes = [
            models.Index(fields=["produit", "-date"]),
            models.Index(fields=["pays", "produit", "niveau_prix", "-date"], name="prix_obs_pays_prod_niv_idx"),
        ]

    def __str__(self):
        return f"{self.produit} · {self.lieu} · {self.date:%m/%Y}: {self.prix} {self.devise}"


class TauxChange(models.Model):
    """Cours de référence : combien de `devise_base` pour 1 unité de `devise`, à une date donnée."""

    date = models.DateField("date du cours")
    devise_base = models.CharField("devise de base", max_length=5, default="GNF")
    devise = models.CharField("code devise", max_length=5, help_text="USD, EUR, XOF…")
    cours = models.DecimalField("unités de base pour 1 unité", max_digits=14, decimal_places=4)
    source_url = models.URLField("document source", max_length=300, blank=True)
    source_donnee = models.ForeignKey(
        SourceDonnee,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="taux_change",
        verbose_name="source structurée",
    )

    class Meta:
        ordering = ["-date", "devise_base", "devise"]
        constraints = [
            models.UniqueConstraint(fields=["date", "devise_base", "devise"], name="prix_taux_base_devise_uniq"),
        ]
        verbose_name = "cours de change"
        verbose_name_plural = "cours de change"

    def __str__(self):
        return f"{self.devise}/{self.devise_base} {self.date} : {self.cours}"


class JournalCorrection(models.Model):
    """Journal immuable des modifications et corrections apportées aux données HORUS."""

    objet_type = models.CharField("type d'objet", max_length=40)
    objet_id = models.PositiveIntegerField("identifiant d'objet")
    champ = models.CharField("champ modifié", max_length=60)
    ancienne_valeur = models.TextField("ancienne valeur", blank=True)
    nouvelle_valeur = models.TextField("nouvelle valeur", blank=True)
    motif = models.CharField("motif de correction", max_length=240)
    auteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="corrections_horus",
    )
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-cree_le"]
        verbose_name = "correction HORUS"
        verbose_name_plural = "journal des corrections HORUS"
        indexes = [
            models.Index(fields=["objet_type", "objet_id", "-cree_le"], name="prix_corr_obj_idx"),
        ]

    def __str__(self):
        return f"{self.objet_type}#{self.objet_id}.{self.champ} ({self.cree_le:%Y-%m-%d})"


class ReleveCitoyen(models.Model):
    """Relevé de prix soumis par un lecteur (P2) : contrôle qualité, recoupement et modération."""

    produit = models.ForeignKey(Produit, on_delete=models.CASCADE, related_name="releves_citoyens")
    lieu = models.ForeignKey(
        Lieu,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="releves_citoyens",
        verbose_name="marché référencé",
    )
    lieu_libre = models.CharField(
        "marché ou commune",
        max_length=120,
        blank=True,
        help_text="Agrégé par marché ou commune (jamais de nom de commerçant ni de boutique).",
    )
    date_releve = models.DateField("date du relevé", default=timezone.localdate)
    prix = models.DecimalField("prix normalisé", max_digits=14, decimal_places=2)
    pays = models.ForeignKey(
        Pays,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="releves_citoyens",
        verbose_name="pays",
    )
    devise = models.CharField("devise", max_length=5, default="GNF")
    unite_saisie = models.CharField("unité saisie", max_length=30, blank=True, default="")
    prix_brut = models.DecimalField("prix brut saisi", max_digits=14, decimal_places=2, null=True, blank=True)
    statut_disponibilite = models.CharField(
        "disponibilité constatée",
        max_length=16,
        choices=STATUTS_DISPONIBILITE,
        default="disponible",
        db_index=True,
    )
    photo = models.FileField(
        "photo justificative (WebP)",
        upload_to="horus/citoyens/%Y/%m/",
        null=True,
        blank=True,
    )
    score_confiance = models.PositiveSmallIntegerField("score de confiance (0-100)", default=40)
    type_prix = models.CharField("type de prix", max_length=12, choices=TYPES_PRIX_CITOYEN, default="paye")
    etat_produit = models.CharField("état", max_length=12, choices=ETATS_PRODUIT_CITOYEN, default="standard")
    statut = models.CharField(
        "statut",
        max_length=16,
        choices=STATUTS_RELEVE_CITOYEN,
        default="a_confirmer",
        db_index=True,
    )
    motif_controle = models.CharField("contrôle qualité", max_length=200, blank=True)
    auteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="releves_prix",
        editable=False,
    )
    modere_par = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="releves_prix_moderes",
        editable=False,
    )
    modere_le = models.DateTimeField("modéré le", null=True, blank=True, editable=False)
    code_suivi = models.CharField("code de suivi", max_length=20, unique=True, null=True, blank=True, editable=False)
    ip_hash = models.CharField(max_length=32, blank=True, editable=False)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-cree_le"]
        verbose_name = "relevé citoyen"
        verbose_name_plural = "relevés citoyens"
        indexes = [
            models.Index(fields=["produit", "statut", "-date_releve"], name="prix_cit_prod_stat_idx"),
        ]

    @property
    def nom_lieu(self):
        if self.lieu_id:
            return self.lieu.nom
        return self.lieu_libre or "Lieu non précisé"

    def __str__(self):
        return f"{self.produit} · {self.nom_lieu} · {self.prix} {self.devise} ({self.get_statut_display()})"


# ---- HORUS H4 : Indicateur PEOA (Standardisé & National) + Alertes de marché ---------------

TYPES_PANIER_PEOA = [
    ("standard", "PEOA-S — Panier Standardisé Régional"),
    ("national", "PEOA-N — Panier National Représentatif"),
]

STATUTS_COMPLETUDE_PEOA = [
    ("complet", "Complet (100 %)"),
    ("partiel", "Partiel (80–99 %)"),
    ("insuffisant", "Données insuffisantes (< 80 %)"),
]

TYPES_ALERTE_MARCHE = [
    ("hausse", "Hausse inhabituelle"),
    ("baisse", "Baisse importante"),
    ("ecart_pays", "Écart anormal entre pays"),
    ("rupture", "Tension / rupture d’approvisionnement"),
    ("change", "Variation monétaire importante"),
]

SEVERITES_ALERTE = [
    ("info", "Information"),
    ("moderee", "Modérée"),
    ("elevee", "Élevée"),
]

STATUTS_ALERTE = [
    ("detectee", "Détectée"),
    ("validee", "Validée"),
    ("publiee", "Publiée"),
    ("ecartee", "Écartée"),
]


class CompositionPanierPEOA(models.Model):
    """Poste de composition du Panier Essentiel Ouest-Africain (standardisé ou national)."""

    type_panier = models.CharField("type de panier", max_length=12, choices=TYPES_PANIER_PEOA)
    pays = models.ForeignKey(
        Pays,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="compositions_peoa",
        verbose_name="pays (vide pour PEOA-S commun)",
    )
    produit = models.ForeignKey(Produit, on_delete=models.CASCADE, related_name="postes_peoa")
    quantite_mensuelle = models.DecimalField("quantité mensuelle (ménage 5 pers.)", max_digits=10, decimal_places=3)
    unite = models.CharField("unité", max_length=20)
    ordre = models.PositiveSmallIntegerField("ordre", default=10)
    actif = models.BooleanField("actif", default=True)

    class Meta:
        ordering = ["type_panier", "ordre", "produit"]
        verbose_name = "poste PEOA"
        verbose_name_plural = "compositions PEOA"
        constraints = [
            models.UniqueConstraint(
                fields=["type_panier", "pays", "produit"],
                condition=models.Q(pays__isnull=False),
                name="prix_peoa_compo_pays_uniq",
            ),
            models.UniqueConstraint(
                fields=["type_panier", "produit"],
                condition=models.Q(pays__isnull=True),
                name="prix_peoa_compo_std_uniq",
            ),
        ]

    def __str__(self):
        cible = self.pays.iso3 if self.pays_id else "STD"
        return f"{self.type_panier}:{cible} · {self.produit.nom} ({self.quantite_mensuelle} {self.unite})"


class IndicePEOA(models.Model):
    """Valeur mensuelle pré-calculée et auditable du Panier Essentiel Ouest-Africain."""

    type_panier = models.CharField("type de panier", max_length=12, choices=TYPES_PANIER_PEOA)
    pays = models.ForeignKey(Pays, on_delete=models.CASCADE, related_name="indices_peoa")
    mois = models.DateField("mois de référence")
    devise = models.CharField("devise locale", max_length=5)
    cout_local = models.DecimalField("coût mensuel local", max_digits=14, decimal_places=2, null=True, blank=True)
    cout_usd = models.DecimalField("coût mensuel USD", max_digits=12, decimal_places=2, null=True, blank=True)
    cout_xof = models.DecimalField("coût mensuel XOF", max_digits=14, decimal_places=2, null=True, blank=True)
    indice_base_100 = models.DecimalField("indice base 100", max_digits=8, decimal_places=2, null=True, blank=True)
    variation_1m_pct = models.DecimalField("variation 1 mois (%)", max_digits=7, decimal_places=2, null=True, blank=True)
    variation_12m_pct = models.DecimalField("variation 12 mois (%)", max_digits=7, decimal_places=2, null=True, blank=True)
    completude_pct = models.PositiveSmallIntegerField("complétude (%)", default=0)
    statut_completude = models.CharField(
        "statut de complétude", max_length=16, choices=STATUTS_COMPLETUDE_PEOA, default="insuffisant"
    )
    nb_postes_total = models.PositiveSmallIntegerField("postes total", default=0)
    nb_postes_actualises = models.PositiveSmallIntegerField("postes actualisés", default=0)
    nb_postes_reportes = models.PositiveSmallIntegerField("postes reportés (≤ 2 mois)", default=0)
    ratio_smig_pct = models.DecimalField("ratio PEOA / SMIG (%)", max_digits=8, decimal_places=2, null=True, blank=True)
    detail_json = models.JSONField("détail poste par poste", default=list, blank=True)
    calcule_le = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-mois", "type_panier", "pays"]
        verbose_name = "indice PEOA"
        verbose_name_plural = "indices PEOA"
        constraints = [
            models.UniqueConstraint(fields=["type_panier", "pays", "mois"], name="prix_peoa_indice_uniq"),
        ]

    def __str__(self):
        return f"PEOA-{self.type_panier[0].upper()} · {self.pays.iso3} · {self.mois:%m/%Y} ({self.completude_pct} %)"


class AlerteMarche(models.Model):
    """Alerte économique détectée automatiquement (séparation stricte faits / facteurs / hypothèses)."""

    type_alerte = models.CharField("type d'alerte", max_length=16, choices=TYPES_ALERTE_MARCHE, db_index=True)
    severite = models.CharField("sévérité", max_length=10, choices=SEVERITES_ALERTE, default="moderee")
    pays = models.ForeignKey(Pays, null=True, blank=True, on_delete=models.SET_NULL, related_name="alertes_marche")
    produit = models.ForeignKey(Produit, null=True, blank=True, on_delete=models.SET_NULL, related_name="alertes_marche")
    zone = models.CharField("zone / marché", max_length=120, blank=True)
    date_reference = models.DateField("date de référence")
    titre = models.CharField("titre", max_length=180)
    faits_mesures = models.TextField("faits mesurés")
    facteurs_verifies = models.TextField("facteurs vérifiés", blank=True)
    hypotheses = models.TextField("hypothèses analytiques", blank=True)
    metrique_json = models.JSONField("métriques", default=dict, blank=True)
    statut = models.CharField("statut", max_length=16, choices=STATUTS_ALERTE, default="detectee", db_index=True)
    cle_dedup = models.CharField("clé de déduplication", max_length=120, unique=True)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date_reference", "-cree_le"]
        verbose_name = "alerte de marché"
        verbose_name_plural = "alertes de marché"

    def __str__(self):
        return f"[{self.get_type_alerte_display()}] {self.titre}"
