import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone

SOURCES_RECHERCHE = [
    ("site", "Recherche site"),
    ("pulaar", "Dictionnaire pulaar"),
]

TRANCHES_AGE = [
    ("", "Non précisée"),
    ("18-24", "18–24 ans"),
    ("25-34", "25–34 ans"),
    ("35-44", "35–44 ans"),
    ("45-54", "45–54 ans"),
    ("55+", "55 ans et plus"),
]
CODES_AGE = {code for code, _ in TRANCHES_AGE}

LANGUES_CHOIX = [
    ("fr", "Français"),
    ("ff", "Pulaar / Fulfulde"),
    ("sus", "Soussou"),
    ("man", "Maninka"),
    ("en", "Anglais"),
    ("autre", "Autre"),
]
CODES_LANGUE = {code for code, _ in LANGUES_CHOIX}


def _nouveau_jeton():
    return secrets.token_urlsafe(24)


class MesurePageJour(models.Model):
    """Compteurs journaliers first-party par page (aucune donnée personnelle)."""

    jour = models.DateField(default=timezone.localdate)
    chemin = models.CharField(max_length=255)
    titre = models.CharField(max_length=180, blank=True)
    rubrique = models.CharField(max_length=80, blank=True)
    vues = models.PositiveIntegerField(default=0)
    lus_50 = models.PositiveIntegerField(default=0)
    lus_100 = models.PositiveIntegerField(default=0)
    partages = models.PositiveIntegerField(default=0)
    temps_total_s = models.PositiveIntegerField(default=0)
    temps_mesures = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["jour", "chemin"],
                name="audience_mesure_jour_chemin",
            ),
        ]
        indexes = [
            models.Index(fields=["-jour", "-vues"], name="audience_jour_vues_idx"),
        ]
        ordering = ["-jour", "-vues"]

    def __str__(self):
        return f"{self.jour} {self.chemin} ({self.vues})"


class JournalRecherche(models.Model):
    """Agrégat des requêtes internes (/search/ et /pulaar/), utile pour repérer les manques."""

    source = models.CharField(max_length=20, choices=SOURCES_RECHERCHE)
    requete_norm = models.CharField(max_length=120)
    requete_affiche = models.CharField(max_length=120)
    nb_recherches = models.PositiveIntegerField(default=1)
    dernier_nb_resultats = models.PositiveIntegerField(default=0)
    sans_resultat_total = models.PositiveIntegerField(default=0)
    premiere_le = models.DateTimeField(auto_now_add=True)
    derniere_le = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["source", "requete_norm"],
                name="audience_recherche_unique",
            ),
        ]
        indexes = [
            models.Index(fields=["source", "-nb_recherches"], name="audience_rech_top_idx"),
        ]
        ordering = ["-nb_recherches", "-derniere_le"]

    def __str__(self):
        return f"[{self.source}] {self.requete_affiche} ({self.nb_recherches})"


class AbonneLecteur(models.Model):
    """Profil volontaire d'un lecteur inscrit (lettre, WhatsApp, préférences)."""

    email = models.EmailField(max_length=254, blank=True)
    whatsapp = models.CharField(max_length=40, blank=True)
    nom = models.CharField(max_length=120, blank=True)
    ville = models.CharField(max_length=100, blank=True)
    pays = models.CharField(max_length=80, blank=True)
    langues = models.JSONField(default=list, blank=True)
    rubriques = models.JSONField(default=list, blank=True)
    tranche_age = models.CharField(max_length=20, blank=True, choices=TRANCHES_AGE)
    secteur = models.CharField(max_length=80, blank=True)
    origine_inscription = models.CharField(max_length=80, blank=True)
    accord_contact = models.BooleanField(default=False)
    accord_horodate = models.DateTimeField(default=timezone.now)
    jeton_desinscription = models.CharField(max_length=64, unique=True, default=_nouveau_jeton)
    actif = models.BooleanField(default=True)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-cree_le"]
        verbose_name = "Abonné lecteur"
        verbose_name_plural = "Abonnés lecteurs"

    def __str__(self):
        return self.email or self.whatsapp or f"Abonné #{self.pk}"


class EnvoiResume(models.Model):
    """Journal d'un résumé e-mail (lettre d'information) envoyé aux abonnés actifs."""

    sujet = models.CharField(max_length=160)
    intro = models.TextField(max_length=1500, blank=True)
    rubrique = models.CharField(max_length=80, blank=True)
    articles = models.JSONField(default=list, blank=True)
    auteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    destinataires = models.PositiveIntegerField(default=0)
    reussis = models.PositiveIntegerField(default=0)
    echecs = models.PositiveIntegerField(default=0)
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-cree_le"]
        verbose_name = "Envoi de résumé"
        verbose_name_plural = "Envois de résumés"

    def __str__(self):
        return f"{self.sujet} ({self.reussis}/{self.destinataires})"
