import csv
from collections import Counter
from datetime import timedelta

from django.core.exceptions import PermissionDenied
from django.db.models import Count, Sum
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from .models import AbonneLecteur, JournalRecherche, MesurePageJour

PREFIXES_FORMULE_CSV = ("=", "+", "-", "@", "\t", "\r")


def acces_audience(user):
    """Accès restreint : super-utilisateur ou groupe Relecteurs."""
    if not getattr(user, "is_authenticated", False):
        return False
    return user.is_superuser or user.groups.filter(name="Relecteurs").exists()


def _cellule_csv(val):
    texte = str(val if val is not None else "")
    if texte.startswith(PREFIXES_FORMULE_CSV):
        return "'" + texte
    return texte


@never_cache
def tableau(request):
    if not acces_audience(request.user):
        raise PermissionDenied

    try:
        jours = int(request.GET.get("jours", "30"))
    except ValueError:
        jours = 30
    if jours not in (7, 30, 90):
        jours = 30

    depuis = timezone.localdate() - timedelta(days=jours - 1)
    qs_mesures = MesurePageJour.objects.filter(jour__gte=depuis)

    totaux = qs_mesures.aggregate(
        vues=Sum("vues"),
        lus_50=Sum("lus_50"),
        lus_100=Sum("lus_100"),
        partages=Sum("partages"),
        temps_total=Sum("temps_total_s"),
        temps_mesures=Sum("temps_mesures"),
    )
    vues = totaux["vues"] or 0
    lus_100 = totaux["lus_100"] or 0
    temps_mesures = totaux["temps_mesures"] or 0
    taux_lecture = round((lus_100 / vues) * 100, 1) if vues else 0
    temps_moyen_s = round((totaux["temps_total"] or 0) / temps_mesures) if temps_mesures else 0

    top_pages = list(
        qs_mesures.values("chemin")
        .annotate(
            vues=Sum("vues"),
            lus_50=Sum("lus_50"),
            lus_100=Sum("lus_100"),
            partages=Sum("partages"),
            temps_total=Sum("temps_total_s"),
            temps_mesures=Sum("temps_mesures"),
        )
        .order_by("-vues")[:15]
    )
    for p in top_pages:
        p["temps_moyen_s"] = round(p["temps_total"] / p["temps_mesures"]) if p["temps_mesures"] else 0

    top_recherches = list(JournalRecherche.objects.order_by("-nb_recherches", "-derniere_le")[:20])
    recherches_vides = list(
        JournalRecherche.objects.filter(sans_resultat_total__gt=0)
        .order_by("-sans_resultat_total", "-derniere_le")[:20]
    )

    abonnes_actifs = AbonneLecteur.objects.filter(actif=True)
    nb_abonnes = abonnes_actifs.count()
    nb_email = abonnes_actifs.exclude(email="").count()
    nb_whatsapp = abonnes_actifs.exclude(whatsapp="").count()
    nb_avec_ville = abonnes_actifs.exclude(ville="").count()

    villes_top = list(
        abonnes_actifs.exclude(ville="")
        .values("ville")
        .annotate(total=Count("id"))
        .order_by("-total")[:10]
    )
    pays_top = list(
        abonnes_actifs.exclude(pays="")
        .values("pays")
        .annotate(total=Count("id"))
        .order_by("-total")[:10]
    )

    compteur_rubriques = Counter()
    compteur_langues = Counter()
    for row in abonnes_actifs.values("rubriques", "langues"):
        for r in (row["rubriques"] or []):
            compteur_rubriques[r] += 1
        for lg in (row["langues"] or []):
            compteur_langues[lg] += 1

    return render(request, "audience/admin_tableau.html", {
        "jours": jours,
        "vues": vues,
        "lus_50": totaux["lus_50"] or 0,
        "lus_100": lus_100,
        "partages": totaux["partages"] or 0,
        "taux_lecture": taux_lecture,
        "temps_moyen_s": temps_moyen_s,
        "top_pages": top_pages,
        "top_recherches": top_recherches,
        "recherches_vides": recherches_vides,
        "nb_abonnes": nb_abonnes,
        "nb_email": nb_email,
        "nb_whatsapp": nb_whatsapp,
        "nb_avec_ville": nb_avec_ville,
        "villes_top": villes_top,
        "pays_top": pays_top,
        "rubriques_top": compteur_rubriques.most_common(10),
        "langues_top": compteur_langues.most_common(10),
        "derniers_abonnes": list(abonnes_actifs[:20]),
    })


@never_cache
def export_abonnes_csv(request):
    if not acces_audience(request.user):
        raise PermissionDenied

    reponse = HttpResponse(content_type="text/csv; charset=utf-8")
    reponse["Content-Disposition"] = 'attachment; filename="kaloum24-abonnes.csv"'
    reponse.write("\ufeff")
    writer = csv.writer(reponse)
    writer.writerow([
        "id", "actif", "cree_le", "email", "whatsapp", "nom",
        "ville", "pays", "langues", "rubriques", "tranche_age",
        "secteur", "origine_inscription", "accord_horodate",
    ])
    for a in AbonneLecteur.objects.all().iterator():
        writer.writerow([
            a.pk,
            "oui" if a.actif else "non",
            a.cree_le.isoformat(),
            _cellule_csv(a.email),
            _cellule_csv(a.whatsapp),
            _cellule_csv(a.nom),
            _cellule_csv(a.ville),
            _cellule_csv(a.pays),
            _cellule_csv(", ".join(a.langues or [])),
            _cellule_csv(", ".join(a.rubriques or [])),
            _cellule_csv(a.tranche_age),
            _cellule_csv(a.secteur),
            _cellule_csv(a.origine_inscription),
            a.accord_horodate.isoformat(),
        ])
    return reponse


@never_cache
def export_recherches_csv(request):
    if not acces_audience(request.user):
        raise PermissionDenied

    reponse = HttpResponse(content_type="text/csv; charset=utf-8")
    reponse["Content-Disposition"] = 'attachment; filename="kaloum24-recherches.csv"'
    reponse.write("\ufeff")
    writer = csv.writer(reponse)
    writer.writerow([
        "source", "requete", "nb_recherches", "sans_resultat_total",
        "dernier_nb_resultats", "derniere_le",
    ])
    for r in JournalRecherche.objects.all().iterator():
        writer.writerow([
            r.source,
            _cellule_csv(r.requete_affiche),
            r.nb_recherches,
            r.sans_resultat_total,
            r.dernier_nb_resultats,
            r.derniere_le.isoformat(),
        ])
    return reponse
