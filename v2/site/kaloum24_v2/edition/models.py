from django.conf import settings
from django.db import models

LANGUES_ARTICLE = [
    ("fr", "Français"),
    ("ff", "Pulaar / Fulfulde"),
    ("en", "Anglais"),
]
CODES_LANGUE_ARTICLE = {code for code, _ in LANGUES_ARTICLE}

ACTIONS_HISTORIQUES = [
    ("creation", "Création"),
    ("modification", "Modification"),
    ("publication", "Publication"),
    ("depublication", "Dépublication"),
    ("retrait_signalement", "Retrait après signalement"),
    ("signalement_ecarte", "Signalement écarté"),
]

MOTIFS_SIGNALEMENT = [
    ("erreur", "Erreur factuelle"),
    ("diffamation", "Atteinte ou diffamation"),
    ("spam", "Spam ou hors-sujet"),
    ("droits", "Droits d'auteur"),
    ("autre", "Autre"),
]
CODES_MOTIF_SIGNALEMENT = {code for code, _ in MOTIFS_SIGNALEMENT}

STATUTS_SIGNALEMENT = [
    ("ouvert", "À examiner"),
    ("traite", "Traité (article retiré)"),
    ("rejete", "Écarté"),
]


class ArticleEditorial(models.Model):
    """Métadonnées frontend liées à une ArticlePage Wagtail (propriété, blocs structurés, langue, tags)."""

    article = models.OneToOneField(
        "news.ArticlePage",
        on_delete=models.CASCADE,
        related_name="editorial",
    )
    auteur_compte = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="articles_editoriaux",
    )
    langue = models.CharField(max_length=8, choices=LANGUES_ARTICLE, default="fr")
    etiquettes = models.CharField(max_length=250, blank=True)
    blocs_json = models.JSONField(default=list, blank=True)
    sources_brut = models.TextField(blank=True)
    image_principale_id = models.PositiveIntegerField(null=True, blank=True)
    image_alt = models.CharField(max_length=200, blank=True)
    image_legende = models.CharField(max_length=255, blank=True)
    image_credit = models.CharField(max_length=160, blank=True)
    commentaires_fermes = models.BooleanField(default=False)
    nb_signalements = models.PositiveIntegerField(default=0)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-modifie_le"]
        verbose_name = "Fiche éditoriale"
        verbose_name_plural = "Fiches éditoriales"

    def __str__(self):
        return f"Édition : {self.article.title}"

    @property
    def liste_etiquettes(self):
        return [t.strip() for t in (self.etiquettes or "").split(",") if t.strip()]


class HistoriqueEditorial(models.Model):
    """Journal horodaté des créations, modifications, publications et retraits dans /edition/."""

    article = models.ForeignKey(
        "news.ArticlePage",
        on_delete=models.CASCADE,
        related_name="historique_editorial",
    )
    acteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    acteur_nom = models.CharField(max_length=120, blank=True)
    action = models.CharField(max_length=24, choices=ACTIONS_HISTORIQUES)
    resume = models.CharField(max_length=280, blank=True)
    horodate = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-horodate"]
        verbose_name = "Historique éditorial"
        verbose_name_plural = "Historiques éditoriaux"

    def __str__(self):
        return f"{self.get_action_display()} — {self.article.title}"


class SignalementArticle(models.Model):
    """Signalement a posteriori d'un article publié, traité par les éditeurs dans /edition/."""

    article = models.ForeignKey(
        "news.ArticlePage",
        on_delete=models.CASCADE,
        related_name="signalements_article",
    )
    motif = models.CharField(max_length=40, choices=MOTIFS_SIGNALEMENT, default="autre")
    details = models.TextField(max_length=600, blank=True)
    ip_hash = models.CharField(max_length=32, blank=True)
    statut = models.CharField(max_length=16, choices=STATUTS_SIGNALEMENT, default="ouvert")
    traite_par = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    cree_le = models.DateTimeField(auto_now_add=True)
    traite_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-cree_le"]
        verbose_name = "Signalement d'article"
        verbose_name_plural = "Signalements d'articles"

    def __str__(self):
        return f"Signalement ({self.get_motif_display()}) — {self.article.title}"
