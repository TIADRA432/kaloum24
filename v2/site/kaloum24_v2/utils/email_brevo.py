"""Envoi d'e-mail par l'API HTTPS de Brevo.

L'offre gratuite de Render bloque les ports SMTP : on passe par HTTPS (port 443).
La clé est lue dans ``BREVO_API_KEY`` (variable d'environnement, jamais dans le dépôt).
"""
import json
import logging
import urllib.error
import urllib.request
from email.utils import parseaddr

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

URL = "https://api.brevo.com/v3/smtp/email"
DELAI = 10  # secondes : un avis ne doit pas bloquer longtemps une page
journal = logging.getLogger(__name__)


class EnvoiRefuse(Exception):
    pass


def _adresse(valeur):
    nom, email = parseaddr(valeur)
    return {"email": email, "name": nom} if nom else {"email": email}


def _charge(message):
    charge = {
        "sender": _adresse(message.from_email),
        "to": [_adresse(a) for a in message.to],
        "subject": message.subject,
    }
    for champ, cle in (("cc", "cc"), ("bcc", "bcc")):
        if getattr(message, champ):
            charge[cle] = [_adresse(a) for a in getattr(message, champ)]
    if message.reply_to:
        charge["replyTo"] = _adresse(message.reply_to[0])
    charge["htmlContent" if message.content_subtype == "html" else "textContent"] = message.body
    for contenu, type_mime in getattr(message, "alternatives", None) or []:
        if type_mime == "text/html":
            charge["htmlContent"] = contenu
    return charge


class BrevoBackend(BaseEmailBackend):
    """Les pièces jointes ne sont pas prises en charge (aucun envoi du site n'en a)."""

    def send_messages(self, email_messages):
        envoyes = 0
        for message in email_messages:
            if not message.recipients():
                continue
            try:
                self._envoyer(message)
                envoyes += 1
            except Exception as erreur:
                # Journalisé même avec fail_silently, sinon une panne reste invisible.
                journal.error("E-mail non envoyé (%s) : %s", message.subject, erreur)
                if not self.fail_silently:
                    raise
        return envoyes

    def _envoyer(self, message):
        if message.attachments:
            raise EnvoiRefuse("pièces jointes non prises en charge")
        requete = urllib.request.Request(
            URL,
            data=json.dumps(_charge(message)).encode(),
            headers={"api-key": settings.BREVO_API_KEY, "content-type": "application/json",
                     "accept": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(requete, timeout=DELAI).close()
        except urllib.error.HTTPError as erreur:
            raise EnvoiRefuse(f"Brevo a répondu {erreur.code}") from erreur
