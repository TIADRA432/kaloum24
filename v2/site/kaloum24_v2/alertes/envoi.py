"""Envoi Web Push (clés VAPID), et les garde-fous qui l'entourent."""
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import requests
from django.conf import settings
from django.db import close_old_connections, connection
from django.utils import timezone
from pywebpush import WebPushException, webpush

from .models import Abonnement, Alerte

journal = logging.getLogger(__name__)
CONAKRY = ZoneInfo("Africa/Conakry")

# Le serveur écrit à l'adresse fournie par le navigateur : on n'accepte que les services
# de notification connus, pour qu'on ne puisse pas lui faire appeler n'importe quoi.
SERVICES = ("fcm.googleapis.com", "push.services.mozilla.com", "push.apple.com", "notify.windows.com")


def actif():
    return bool(settings.VAPID_PUBLIC_KEY and settings.VAPID_PRIVATE_KEY and settings.VAPID_CONTACT)


def adresse_permise(endpoint):
    try:
        url = urlsplit(endpoint)
        hote, port = url.hostname or "", url.port
    except ValueError:
        return False
    if url.scheme != "https" or port not in (None, 443) or url.username or "\\" in endpoint:
        return False
    return any(hote == s or hote.endswith("." + s) for s in SERVICES)


def refus(urgente, maintenant=None):
    """Motif pour ne pas envoyer maintenant, ou None. L'urgence passe outre."""
    if urgente:
        return None
    maintenant = (maintenant or timezone.now()).astimezone(CONAKRY)
    if maintenant.hour >= 21 or maintenant.hour < 7:
        return "Heures calmes (21 h à 7 h, heure de Conakry)."
    debut = maintenant.replace(hour=0, minute=0, second=0, microsecond=0)
    if Alerte.objects.filter(cree_le__gte=debut).count() >= settings.ALERTES_PAR_JOUR:
        return "Le nombre d'alertes du jour est atteint."
    return None


def abonnes(rubrique, urgente=False):
    """Filtre en Python : portable (SQLite et PostgreSQL), suffisant à notre échelle."""
    return [a for a in Abonnement.objects.all().iterator()
            if urgente or not a.rubriques or rubrique in a.rubriques]


class _SansRedirection(requests.Session):
    def request(self, *args, **kwargs):
        kwargs["allow_redirects"] = False
        return super().request(*args, **kwargs)


def _pousser(abonnement, charge):
    """Renvoie (abonnement, "ok" | "disparu" | "echec")."""
    try:
        if not adresse_permise(abonnement.endpoint):
            return abonnement, "disparu"
        reponse = webpush(
            subscription_info={"endpoint": abonnement.endpoint,
                               "keys": {"p256dh": abonnement.p256dh, "auth": abonnement.auth}},
            data=charge, vapid_private_key=settings.VAPID_PRIVATE_KEY,
            vapid_claims={"sub": settings.VAPID_CONTACT}, ttl=86400, timeout=10,
            requests_session=_SansRedirection(),
        )
        return abonnement, "ok" if reponse.status_code < 300 else "echec"
    except WebPushException as erreur:
        code = getattr(erreur.response, "status_code", None)
        if code in (404, 410):  # désabonné côté navigateur
            return abonnement, "disparu"
        journal.warning("Alerte non remise (code %s)", code)
    except Exception as erreur:  # une clé abîmée ne doit pas arrêter les autres envois
        journal.warning("Alerte non remise : %s", type(erreur).__name__)
    return abonnement, "echec"


def envoyer(alerte_id):
    alerte = Alerte.objects.select_related("page").get(pk=alerte_id)
    page = alerte.page.specific
    rubrique = page.topic.slug if getattr(page, "topic_id", None) else ""
    liste = abonnes(rubrique, alerte.urgente)
    charge = json.dumps({"titre": alerte.titre, "texte": alerte.texte, "url": page.url or "/"})
    with ThreadPoolExecutor(max_workers=8) as groupe:
        resultats = list(groupe.map(lambda a: _pousser(a, charge), liste))
    disparus = [a.pk for a, etat in resultats if etat == "disparu"]
    Abonnement.objects.filter(pk__in=disparus).delete()
    Alerte.objects.filter(pk=alerte_id).update(
        destinataires=len(liste),
        reussis=sum(etat == "ok" for _, etat in resultats),
        echecs=sum(etat == "echec" for _, etat in resultats),
        terminee=True,
    )


def _en_fond(alerte_id):
    close_old_connections()
    try:
        envoyer(alerte_id)
    except Exception:
        journal.exception("Envoi de l'alerte %s interrompu", alerte_id)
    finally:
        connection.close()


def lancer(alerte_id):
    """La page d'administration n'attend pas la fin des envois."""
    if settings.ALERTES_EN_ARRIERE_PLAN:
        threading.Thread(target=_en_fond, args=(alerte_id,), daemon=True).start()
    else:
        envoyer(alerte_id)
