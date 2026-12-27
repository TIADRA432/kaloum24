"""Envoi sécurisé d'un résumé e-mail (lettre d'information) via Django / Brevo HTTPS.

Règles :
- Plafond strict par lot (MAX_ENVOIS_PAR_LOT = 250) pour garder une marge sur l'offre
  gratuite Brevo (300 e-mails/jour).
- Un message individuel par abonné (jamais de CC/BCC exposant les autres adresses).
- Lien de désinscription / suppression en un clic dans chaque message (L/2016/035/AN).
"""
import html
import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.urls import reverse

from .models import AbonneLecteur, EnvoiResume

MAX_ENVOIS_PAR_LOT = 250
journal = logging.getLogger(__name__)


def abonnes_cibles(rubrique=""):
    """Abonnés actifs avec e-mail, filtrés optionnellement par rubrique (vide = toutes)."""
    qs = AbonneLecteur.objects.filter(actif=True).exclude(email="").order_by("id")
    if not rubrique:
        return list(qs[:MAX_ENVOIS_PAR_LOT])
    cibles = []
    for a in qs.iterator():
        rubs = a.rubriques or []
        if not rubs or rubrique in rubs:
            cibles.append(a)
            if len(cibles) >= MAX_ENVOIS_PAR_LOT:
                break
    return cibles


def construire_contenu(sujet, intro, articles, base_url, lien_quitter=""):
    """Construit les versions texte brut et HTML sobres du résumé."""
    racine = base_url.rstrip("/")
    lignes_txt = [sujet, "=" * min(len(sujet), 60), ""]
    if intro:
        lignes_txt.extend([intro.strip(), ""])

    blocs_html = [
        f'<div style="font-family:Georgia,serif;max-width:600px;margin:0 auto;color:#14171f;line-height:1.55;">',
        f'<h1 style="color:#1e2b63;font-size:22px;margin:0 0 12px;">{html.escape(sujet)}</h1>',
    ]
    if intro:
        blocs_html.append(f'<p style="margin:0 0 18px;">{html.escape(intro.strip()).replace(chr(10), "<br>")}</p>')

    if articles:
        blocs_html.append('<ul style="padding-left:18px;margin:0 0 20px;">')
        for a in articles:
            titre = a.get("titre", "")
            url = a.get("url", "/")
            if url.startswith("/"):
                url = racine + url
            chapeau = (a.get("chapeau") or "").strip()
            lignes_txt.append(f"- {titre}\n  {url}")
            if chapeau:
                lignes_txt.append(f"  {chapeau}")
            item = f'<li style="margin-bottom:12px;"><a href="{html.escape(url)}" style="color:#1e2b63;font-weight:700;">{html.escape(titre)}</a>'
            if chapeau:
                item += f'<br><span style="font-size:14px;color:#444;">{html.escape(chapeau)}</span>'
            item += "</li>"
            blocs_html.append(item)
        blocs_html.append("</ul>")
        lignes_txt.append("")

    pied_txt = f"Kaloum24 — {racine}"
    pied_html = f'<hr style="border:none;border-top:1px solid #d8d2c2;margin:20px 0;"><p style="font-size:13px;color:#555;">Kaloum24 · <a href="{html.escape(racine)}">{html.escape(racine)}</a>'
    if lien_quitter:
        url_q = racine + lien_quitter if lien_quitter.startswith("/") else lien_quitter
        pied_txt += f"\nSe désinscrire ou supprimer mes données : {url_q}"
        pied_html += f' · <a href="{html.escape(url_q)}">Se désinscrire / supprimer mes données</a>'
    pied_html += "</p></div>"

    lignes_txt.append(pied_txt)
    blocs_html.append(pied_html)
    return "\n".join(lignes_txt), "".join(blocs_html)


def _envoyer_un(destinataire, sujet, texte, contenu_html):
    msg = EmailMultiAlternatives(
        subject=f"[Kaloum24] {' '.join(sujet.split())}",
        body=texte,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[destinataire],
    )
    msg.attach_alternative(contenu_html, "text/html")
    return msg.send(fail_silently=False)


def envoyer_test(sujet, intro, articles, base_url, destinataire):
    """Envoie un seul aperçu de test à l'adresse fournie (n'enregistre aucun lot)."""
    texte, contenu_html = construire_contenu(sujet, intro, articles, base_url, lien_quitter="/s-inscrire/")
    try:
        return bool(_envoyer_un(destinataire, f"[TEST] {sujet}", texte, contenu_html))
    except Exception:
        journal.exception("Échec d'envoi du résumé test")
        return False


def envoyer_resume(sujet, intro, articles, base_url, auteur=None, rubrique=""):
    """Envoie un résumé individuel aux abonnés ciblés (plafond MAX_ENVOIS_PAR_LOT)."""
    cibles = abonnes_cibles(rubrique=rubrique)
    reussis = 0
    echecs = 0
    for abonne in cibles:
        lien_q = reverse("audience:desinscrire", args=[abonne.jeton_desinscription])
        texte, contenu_html = construire_contenu(sujet, intro, articles, base_url, lien_quitter=lien_q)
        try:
            if _envoyer_un(abonne.email, sujet, texte, contenu_html):
                reussis += 1
            else:
                echecs += 1
        except Exception:
            echecs += 1
            journal.exception("Échec d'envoi résumé vers abonné #%s", abonne.pk)

    return EnvoiResume.objects.create(
        sujet=sujet[:160],
        intro=(intro or "")[:1500],
        rubrique=(rubrique or "")[:80],
        articles=articles,
        auteur=auteur,
        destinataires=len(cibles),
        reussis=reussis,
        echecs=echecs,
    )
