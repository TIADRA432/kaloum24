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


class Produit(models.Model):
    """Produit suivi. `code` = nom exact dans le jeu de données d'origine (clé d'import)."""

    code = models.CharField("code d'origine", max_length=80, unique=True)
    nom = models.CharField("nom", max_length=80)
    unite = models.CharField("unité", max_length=20, help_text="kg, litre, pièce…")
    ordre = models.PositiveSmallIntegerField("ordre d'affichage", default=100)
    a_la_une = models.BooleanField("sur l'accueil", default=False)

    class Meta:
        ordering = ["ordre", "nom"]
        verbose_name = "produit"

    def __str__(self):
        return self.nom


class Lieu(models.Model):
    nom = models.CharField("marché", max_length=120, unique=True)
    region = models.CharField("région", max_length=80, blank=True)

    class Meta:
        ordering = ["nom"]
        verbose_name = "marché"
        verbose_name_plural = "marchés"

    def __str__(self):
        return self.nom


class Observation(models.Model):
    """Un prix relevé : un produit, un marché, un mois. Toujours rattaché à sa source."""

    produit = models.ForeignKey(Produit, on_delete=models.CASCADE, related_name="observations")
    lieu = models.ForeignKey(Lieu, on_delete=models.CASCADE, related_name="observations")
    date = models.DateField("mois du relevé")
    prix = models.DecimalField("prix (GNF)", max_digits=12, decimal_places=2)
    source = models.CharField("source", max_length=160, default="Programme alimentaire mondial (PAM), via HDX — CC BY-IGO")

    class Meta:
        ordering = ["-date"]
        verbose_name = "relevé de prix"
        verbose_name_plural = "relevés de prix"
        constraints = [models.UniqueConstraint(fields=["produit", "lieu", "date"], name="prix_unique_releve")]
        indexes = [models.Index(fields=["produit", "-date"])]

    def __str__(self):
        return f"{self.produit} · {self.lieu} · {self.date:%m/%Y}: {self.prix} GNF"


class TauxChange(models.Model):
    """Cours de référence de la BCRG : combien de GNF pour 1 unité de la devise, à une date donnée."""

    date = models.DateField("date du cours")
    devise = models.CharField("code devise", max_length=5, help_text="USD, EUR, XOF…")
    cours = models.DecimalField("GNF pour 1 unité", max_digits=14, decimal_places=4)
    source_url = models.URLField("document source", max_length=300, blank=True)

    class Meta:
        ordering = ["-date", "devise"]
        unique_together = [("date", "devise")]
        verbose_name = "cours de change (BCRG)"
        verbose_name_plural = "cours de change (BCRG)"

    def __str__(self):
        return f"{self.devise} {self.date} : {self.cours}"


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
    prix = models.DecimalField("prix (GNF)", max_digits=12, decimal_places=2)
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
        return f"{self.produit} · {self.nom_lieu} · {self.prix} GNF ({self.get_statut_display()})"
