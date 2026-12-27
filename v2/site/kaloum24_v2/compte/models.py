import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.text import slugify

ROLES_MEMBRE = [
    ("membre", "Membre"),
    ("contributeur", "Contributeur autorisé"),
    ("editeur", "Éditeur (hors admin)"),
]
CODES_ROLE_MEMBRE = {code for code, _ in ROLES_MEMBRE}

LANGUES_MEMBRE = [
    ("fr", "Français"),
    ("ff", "Pulaar / Fulfulde"),
    ("sus", "Soussou"),
    ("man", "Maninka"),
    ("en", "Anglais"),
    ("autre", "Autre"),
]
CODES_LANGUE_MEMBRE = {code for code, _ in LANGUES_MEMBRE}

USAGES_JETON = [
    ("verification", "Vérification d'e-mail"),
    ("reinit", "Réinitialisation de mot de passe"),
]


def generer_slug_membre(nom_public):
    base = slugify(nom_public or "")[:75] or "membre"
    candidat = base
    n = 2
    while ProfilMembre.objects.filter(slug=candidat).exists():
        candidat = f"{base[:70]}-{n}"
        n += 1
    return candidat


class ProfilMembre(models.Model):
    """Profil public d'un compte lecteur/contributeur (strictement isolé de /admin/)."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profil_membre",
    )
    nom_public = models.CharField(max_length=80)
    slug = models.SlugField(max_length=90, unique=True)
    bio = models.TextField(max_length=500, blank=True)
    ville = models.CharField(max_length=100, blank=True)
    pays = models.CharField(max_length=80, blank=True)
    langues = models.JSONField(default=list, blank=True)
    profil_public = models.BooleanField(default=True)

    email_verifie = models.BooleanField(default=False)
    email_verifie_le = models.DateTimeField(null=True, blank=True)

    role = models.CharField(max_length=20, choices=ROLES_MEMBRE, default="membre")
    demande_contributeur = models.BooleanField(default=False)
    motivation_contributeur = models.TextField(max_length=800, blank=True)
    demande_contributeur_le = models.DateTimeField(null=True, blank=True)

    accord_cgu_horodate = models.DateTimeField(default=timezone.now)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-cree_le"]
        verbose_name = "Profil membre"
        verbose_name_plural = "Profils membres"

    def __str__(self):
        return f"{self.nom_public} ({self.get_role_display()})"

    @property
    def est_contributeur(self):
        return self.email_verifie and self.role in ("contributeur", "editeur")

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = generer_slug_membre(self.nom_public)
        super().save(*args, **kwargs)


class JetonEmail(models.Model):
    """Jeton à usage unique (haché en SHA-256) pour vérification e-mail ou mot de passe."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="jetons_email",
    )
    usage = models.CharField(max_length=20, choices=USAGES_JETON)
    jeton_hash = models.CharField(max_length=64, unique=True)
    expire_le = models.DateTimeField()
    utilise_le = models.DateTimeField(null=True, blank=True)
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-cree_le"]

    @classmethod
    def hacher(cls, brut):
        return hashlib.sha256((brut or "").encode("utf-8")).hexdigest()

    @classmethod
    def creer(cls, user, usage, heures=24):
        # Invalide les jetons non utilisés précédents pour le même usage
        cls.objects.filter(user=user, usage=usage, utilise_le__isnull=True).update(
            utilise_le=timezone.now()
        )
        brut = secrets.token_urlsafe(32)
        cls.objects.create(
            user=user,
            usage=usage,
            jeton_hash=cls.hacher(brut),
            expire_le=timezone.now() + timedelta(hours=heures),
        )
        return brut

    @classmethod
    def valider(cls, brut, usage):
        if not brut or len(brut) > 120:
            return None
        jeton = (
            cls.objects.select_related("user")
            .filter(
                jeton_hash=cls.hacher(brut),
                usage=usage,
                utilise_le__isnull=True,
                expire_le__gt=timezone.now(),
            )
            .first()
        )
        return jeton
