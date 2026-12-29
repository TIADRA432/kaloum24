import logging

from django.db import IntegrityError
from django.db.models import F
from django.utils import timezone

from .models import JournalRecherche, MesurePageJour

journal = logging.getLogger(__name__)

PREFIXES_EXCLUS = (
    "/admin/",
    "/django-admin/",
    "/static/",
    "/media/",
    "/audience/",
    "/compte/",
    "/edition/",
    "/prix/signaler/",
    "/interaction/",
    "/alertes/",
    "/healthz",
    "/sw.js",
    "/documents/",
)

TYPES_EVENEMENT = {"vue", "lecture_50", "lecture_100", "partage", "temps"}


def chemin_valide(brut):
    c = (brut or "").split("?", 1)[0].split("#", 1)[0].strip()[:255]
    if not c.startswith("/") or c.startswith("//") or "\n" in c or "\r" in c:
        return ""
    if any(c.startswith(p) for p in PREFIXES_EXCLUS):
        return ""
    return c


def enregistrer_evenement(chemin, type_evt, titre="", rubrique="", duree_s=0):
    """Met à jour l'agrégat journalier de manière atomique sans jamais lever d'erreur bloquante."""
    chemin_propre = chemin_valide(chemin)
    if not chemin_propre or type_evt not in TYPES_EVENEMENT:
        return False

    jour = timezone.localdate()
    titre_propre = " ".join((titre or "").split())[:180]
    rubrique_propre = " ".join((rubrique or "").split())[:80]

    try:
        try:
            obj, cree = MesurePageJour.objects.get_or_create(
                jour=jour,
                chemin=chemin_propre,
                defaults={"titre": titre_propre, "rubrique": rubrique_propre},
            )
        except IntegrityError:
            obj = MesurePageJour.objects.get(jour=jour, chemin=chemin_propre)
            cree = False

        maj = {}
        if type_evt == "vue":
            maj["vues"] = F("vues") + 1
        elif type_evt == "lecture_50":
            maj["lus_50"] = F("lus_50") + 1
        elif type_evt == "lecture_100":
            maj["lus_100"] = F("lus_100") + 1
        elif type_evt == "partage":
            maj["partages"] = F("partages") + 1
        elif type_evt == "temps":
            try:
                sec = int(duree_s)
            except (TypeError, ValueError):
                return False
            if sec < 1:
                return False
            sec = min(sec, 600)
            maj["temps_total_s"] = F("temps_total_s") + sec
            maj["temps_mesures"] = F("temps_mesures") + 1

        if not cree:
            if titre_propre and not obj.titre:
                maj["titre"] = titre_propre
            if rubrique_propre and not obj.rubrique:
                maj["rubrique"] = rubrique_propre

        MesurePageJour.objects.filter(pk=obj.pk).update(**maj)
        return True
    except Exception:
        journal.exception("Échec d'enregistrement de la mesure audience")
        return False


def enregistrer_recherche(source, requete, nb_resultats, request=None):
    """Enregistre une recherche interne agrégée (hors équipe connectée), sans jamais bloquer."""
    if source not in ("site", "pulaar"):
        return False
    if request is not None:
        user = getattr(request, "user", None)
        if getattr(user, "is_authenticated", False) and getattr(user, "is_staff", False):
            return False

    propre = " ".join((requete or "").split())[:120]
    norm = propre.lower()
    if len(norm) < 2:
        return False

    nb = max(0, int(nb_resultats or 0))
    sans_res = 1 if nb == 0 else 0
    maintenant = timezone.now()

    try:
        try:
            obj, cree = JournalRecherche.objects.get_or_create(
                source=source,
                requete_norm=norm,
                defaults={
                    "requete_affiche": propre,
                    "nb_recherches": 1,
                    "dernier_nb_resultats": nb,
                    "sans_resultat_total": sans_res,
                },
            )
        except IntegrityError:
            obj = JournalRecherche.objects.get(source=source, requete_norm=norm)
            cree = False

        if not cree:
            JournalRecherche.objects.filter(pk=obj.pk).update(
                nb_recherches=F("nb_recherches") + 1,
                dernier_nb_resultats=nb,
                sans_resultat_total=F("sans_resultat_total") + sans_res,
                derniere_le=maintenant,
            )
        return True
    except Exception:
        journal.exception("Échec d'enregistrement du journal de recherche")
        return False
