from django.conf import settings

from ..alertes.envoi import actif
from .i18n_site import langue_interface


def _whatsapp_chaine_url():
    url = getattr(settings, "WHATSAPP_CHAINE_URL", "").strip()
    if url.startswith(("https://whatsapp.com/channel/", "https://www.whatsapp.com/channel/")):
        return url
    return ""


def global_vars(request):
    return {
        "SEO_NOINDEX": settings.SEO_NOINDEX,
        "LANGUAGE_CODE": settings.LANGUAGE_CODE,
        "UI_LANG": langue_interface(request),
        "GOOGLE_SITE_VERIFICATION": settings.GOOGLE_SITE_VERIFICATION,
        "BING_SITE_VERIFICATION": settings.BING_SITE_VERIFICATION,
        "GTM_CONTAINER_ID": settings.GTM_CONTAINER_ID,
        "GA_MEASUREMENT_ID": settings.GA_MEASUREMENT_ID,
        # Vide tant que les alertes ne sont pas complètement configurées.
        "VAPID_PUBLIC_KEY": settings.VAPID_PUBLIC_KEY if actif() else "",
        "WHATSAPP_CHAINE_URL": _whatsapp_chaine_url(),
    }
