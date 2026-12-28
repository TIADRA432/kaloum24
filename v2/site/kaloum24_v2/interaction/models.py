from django.conf import settings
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

MODES_COMMENTAIRE = [
    ("identite", "Identité publique"),
    ("compte", "Compte connecté"),
    ("pseudo", "Pseudonyme"),
]
CODES_MODE_COMMENTAIRE = {code for code, _ in MODES_COMMENTAIRE}

STATUTS_COMMENTAIRE = [
    ("publie", "Publié"),
    ("en_attente", "En examen"),
    ("masque", "Masqué"),
]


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
    auteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="informations_envoyees",
        editable=False,
    )
    code_suivi = models.CharField("code de suivi", max_length=20, unique=True, null=True, blank=True, editable=False)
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


class Sondage(models.Model):
    """Question de la semaine / sondage éditorial (toujours affiché « non représentatif »)."""

    question = models.CharField(max_length=200)
    contexte = models.CharField(max_length=300, blank=True)
    actif = models.BooleanField(default=True)
    clos = models.BooleanField(default=False)
    cree_le = models.DateTimeField(auto_now_add=True)
    ferme_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-cree_le"]
        verbose_name = "Sondage"
        verbose_name_plural = "Sondages"

    def __str__(self):
        return self.question

    def resultats(self):
        options = list(self.options.annotate(nb_votes=Count("votes")).order_by("ordre", "id"))
        total = sum(o.nb_votes for o in options)
        return {
            "total": total,
            "clos": self.clos,
            "options": [
                {
                    "id": o.pk,
                    "libelle": o.libelle,
                    "votes": o.nb_votes,
                    "pct": round((o.nb_votes / total) * 100) if total else 0,
                }
                for o in options
            ],
        }


class OptionSondage(models.Model):
    sondage = models.ForeignKey(Sondage, on_delete=models.CASCADE, related_name="options")
    libelle = models.CharField(max_length=120)
    ordre = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["ordre", "id"]

    def __str__(self):
        return self.libelle


class VoteSondage(models.Model):
    """Un vote par appareil (jeton local haché en SHA-256) et par sondage."""

    sondage = models.ForeignKey(Sondage, on_delete=models.CASCADE, related_name="votes")
    option = models.ForeignKey(OptionSondage, on_delete=models.CASCADE, related_name="votes")
    jeton_hash = models.CharField(max_length=64)
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["sondage", "jeton_hash"],
                name="interaction_vote_sondage_unique",
            ),
        ]


class CommentaireArticle(models.Model):
    """Commentaire sur un article (U4 / C1) : connecté, identité publique ou pseudonyme."""

    article = models.ForeignKey(
        "news.ArticlePage",
        on_delete=models.CASCADE,
        related_name="commentaires",
    )
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="reponses",
    )
    auteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="commentaires_articles",
    )
    mode = models.CharField(max_length=16, choices=MODES_COMMENTAIRE, default="pseudo")
    nom_affiche = models.CharField(max_length=80)
    contenu = models.TextField(max_length=1500)
    statut = models.CharField(max_length=16, choices=STATUTS_COMMENTAIRE, default="publie", db_index=True)
    nb_signalements = models.PositiveIntegerField(default=0)
    ip_hash = models.CharField(max_length=32, blank=True)
    edite = models.BooleanField(default=False)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["cree_le"]
        verbose_name = "Commentaire d'article"
        verbose_name_plural = "Commentaires d'articles"
        indexes = [
            models.Index(fields=["article", "statut", "cree_le"], name="inter_comm_art_stat_idx"),
        ]

    def __str__(self):
        return f"{self.nom_affiche} sur {self.article.title[:40]}"

    @property
    def profil_public_auteur(self):
        if self.mode != "identite" or not self.auteur_id:
            return None
        profil = getattr(self.auteur, "profil_membre", None)
        if profil and profil.profil_public and profil.email_verifie and self.auteur.is_active:
            return profil
        return None
