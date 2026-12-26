"""Avis à l'équipe quand un lecteur envoie quelque chose à relire."""
import logging

from django.conf import settings
from django.core.mail import send_mail

journal = logging.getLogger(__name__)


def destinataires():
    return getattr(settings, "EMAILS_EQUIPE", None) or [settings.DEFAULT_FROM_EMAIL]


def avertir_equipe(sujet, texte):
    """N'échoue jamais : la contribution est déjà enregistrée. Ne pas y mettre
    le nom ni le contact du contributeur (ils restent dans l'administration)."""
    try:
        send_mail(f"[Kaloum24] {' '.join(sujet.split())}", texte, settings.DEFAULT_FROM_EMAIL,
                  destinataires())
    except Exception:
        journal.exception("Avis à l'équipe non envoyé")
