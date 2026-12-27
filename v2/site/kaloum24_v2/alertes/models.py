from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone


class Abonnement(models.Model):
    """Un navigateur qui a accepté les notifications. Aucun nom, aucun contact, aucune IP."""

    endpoint = models.URLField(max_length=1000, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    rubriques = models.JSONField(default=list, blank=True)  # vide = toutes
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)


class Alerte(models.Model):
    """Une alerte envoyée. Au plus une par article : un double clic n'envoie pas deux fois."""

    page = models.OneToOneField("wagtailcore.Page", on_delete=models.CASCADE, related_name="+")
    titre = models.CharField(max_length=120)
    texte = models.CharField(max_length=200, blank=True)
    urgente = models.BooleanField(default=False)
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    cree_le = models.DateTimeField(auto_now_add=True)
    destinataires = models.PositiveIntegerField(default=0)
    reussis = models.PositiveIntegerField(default=0)
    echecs = models.PositiveIntegerField(default=0)
    terminee = models.BooleanField(default=False)
    lancee_le = models.DateTimeField(default=timezone.now)

    def a_relancer(self):
        """Envoi interrompu (redémarrage du serveur) ou qui n'a touché personne."""
        if not self.terminee:
            return timezone.now() - self.lancee_le > timedelta(minutes=10)
        return self.echecs > 0 and self.reussis == 0

    class Meta:
        ordering = ["-cree_le"]
