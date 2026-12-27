"""Envoi des e-mails transactionnels de compte via Django / Brevo HTTPS."""
import html
import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.urls import reverse

from .models import JetonEmail

journal = logging.getLogger(__name__)


def _envoyer(destinataire, sujet, texte, contenu_html):
    msg = EmailMultiAlternatives(
        subject=f"[Kaloum24] {sujet}",
        body=texte,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[destinataire],
    )
    msg.attach_alternative(contenu_html, "text/html")
    try:
        return bool(msg.send(fail_silently=False))
    except Exception:
        journal.exception("Échec d'envoi e-mail compte (%s)", sujet)
        return False


def envoyer_verification_email(request, user):
    brut = JetonEmail.creer(user, usage="verification", heures=24)
    lien = request.build_absolute_uri(reverse("compte:verifier", args=[brut]))
    nom = getattr(getattr(user, "profil_membre", None), "nom_public", "") or "lecteur"
    texte = (
        f"Bonjour {nom},\n\n"
        f"Pour activer ton compte Kaloum24, ouvre ce lien (valable 24 heures) :\n{lien}\n\n"
        "Si tu n'es pas à l'origine de cette inscription, ignore simplement ce message.\n"
    )
    contenu_html = (
        '<div style="font-family:Georgia,serif;max-width:560px;margin:0 auto;color:#14171f;line-height:1.55;">'
        f'<h1 style="color:#1e2b63;font-size:20px;">Confirmer ton adresse e-mail</h1>'
        f'<p>Bonjour {html.escape(nom)},</p>'
        '<p>Clique sur le bouton ci-dessous pour activer ton compte Kaloum24 (lien valable 24 heures) :</p>'
        f'<p><a href="{html.escape(lien)}" style="display:inline-block;padding:10px 18px;background:#d19f5e;color:#1b1b2f;font-weight:700;text-decoration:none;border:2px solid #1e2b63;">Activer mon compte</a></p>'
        f'<p style="font-size:13px;color:#555;">Ou copie ce lien : {html.escape(lien)}</p>'
        '<p style="font-size:13px;color:#555;">Si tu n’es pas à l’origine de cette inscription, ignore ce message.</p>'
        "</div>"
    )
    return _envoyer(user.email, "Active ton compte", texte, contenu_html)


def envoyer_reinitialisation_mdp(request, user):
    brut = JetonEmail.creer(user, usage="reinit", heures=2)
    lien = request.build_absolute_uri(reverse("compte:mdp_reinit", args=[brut]))
    texte = (
        "Bonjour,\n\n"
        f"Tu as demandé à réinitialiser le mot de passe de ton compte Kaloum24.\n"
        f"Ouvre ce lien (valable 2 heures) :\n{lien}\n\n"
        "Si tu n'es pas à l'origine de cette demande, ignore ce message.\n"
    )
    contenu_html = (
        '<div style="font-family:Georgia,serif;max-width:560px;margin:0 auto;color:#14171f;line-height:1.55;">'
        '<h1 style="color:#1e2b63;font-size:20px;">Réinitialiser ton mot de passe</h1>'
        '<p>Clique ci-dessous pour choisir un nouveau mot de passe (lien valable 2 heures) :</p>'
        f'<p><a href="{html.escape(lien)}" style="display:inline-block;padding:10px 18px;background:#d19f5e;color:#1b1b2f;font-weight:700;text-decoration:none;border:2px solid #1e2b63;">Choisir un nouveau mot de passe</a></p>'
        f'<p style="font-size:13px;color:#555;">Ou copie ce lien : {html.escape(lien)}</p>'
        '<p style="font-size:13px;color:#555;">Si tu n’as rien demandé, ignore simplement ce message.</p>'
        "</div>"
    )
    return _envoyer(user.email, "Réinitialisation de ton mot de passe", texte, contenu_html)
