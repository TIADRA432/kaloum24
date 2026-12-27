from django.db import models
from django.db.models import Count

TYPES_REACTION = [
    ("pertinent", "Pertinent"),
    ("utile", "Utile"),
    ("debattre", "À débattre"),
]
CODES_REACTION = {code for code, _ in TYPES_REACTION}

STATUTS_INFO = [
    ("nouveau", "Nouveau"),
    ("en_cours", "En vérification"),
    ("verifie", "Vérifié / retenu"),
    ("classe", "Classé sans suite"),
]
CODES_STATUT_INFO = {code for code, _ in STATUTS_INFO}


class ReactionArticle(models.Model):
    """Réaction d'un lecteur sur un article : 1 par appareil et par type (jeton haché)."""

    page = models.ForeignKey("wagtailcore.Page", on_delete=models.CASCADE, related_name="+")
    type = models.CharField(max_length=20, choices=TYPES_REACTION)
    jeton_hash = models.CharField(max_length=64)
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["page", "type", "jeton_hash"],
                name="interaction_reaction_unique",
            ),
        ]
        indexes = [
            models.Index(fields=["page", "type"], name="interaction_page_type_idx"),
        ]

    @classmethod
    def compteurs(cls, page_id):
        base = {code: 0 for code, _ in TYPES_REACTION}
        rows = (
            cls.objects.filter(page_id=page_id)
            .values("type")
            .annotate(total=Count("id"))
        )
        for row in rows:
            if row["type"] in base:
                base[row["type"]] = row["total"]
        return base


class InformationLecteur(models.Model):
    """Information envoyée à la rédaction (« J'ai une information »). Accès restreint à l'équipe."""

    sujet = models.CharField(max_length=160)
    message = models.TextField(max_length=4000)
    lieu = models.CharField(max_length=120, blank=True)
    rubrique = models.CharField(max_length=80, blank=True)
    nom = models.CharField(max_length=120, blank=True)
    contact = models.CharField(max_length=160, blank=True)
    accord_recontact = models.BooleanField(default=False)
    statut = models.CharField(max_length=20, choices=STATUTS_INFO, default="nouveau")
    note_equipe = models.TextField(blank=True)
    cree_le = models.DateTimeField(auto_now_add=True)
    traite_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-cree_le"]
        verbose_name = "Information lecteur"
        verbose_name_plural = "Informations lecteurs"

    def __str__(self):
        return f"{self.sujet} ({self.get_statut_display()})"
