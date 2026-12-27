import csv
from collections import Counter
from datetime import timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Sum
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache

from kaloum24_v2.news.models import ArticlePage
from kaloum24_v2.utils.models import ArticleTopic

from . import lettre
from .models import AbonneLecteur, EnvoiResume, JournalRecherche, MesurePageJour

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


@never_cache
def lettre_admin(request):
    """Préparation, test et envoi d'un résumé e-mail aux abonnés (super-utilisateur seul)."""
    if not getattr(request.user, "is_authenticated", False) or not request.user.is_superuser:
        raise PermissionDenied

    articles_recents = list(
        ArticlePage.objects.live().public()
        .select_related("topic")
        .order_by("-first_published_at")[:15]
    )
    rubriques = list(ArticleTopic.objects.order_by("title").values_list("slug", "title"))
    nb_cibles_total = len(lettre.abonnes_cibles())

    if request.method == "POST":
        action = request.POST.get("action") or ""
        sujet = " ".join((request.POST.get("sujet") or "").split())[:160]
        intro = (request.POST.get("intro") or "").strip()[:1500]
        rubrique = (request.POST.get("rubrique") or "").strip()[:80]
        ids_bruts = request.POST.getlist("articles")[:8]
        ids = [int(i) for i in ids_bruts if str(i).isdigit()]
        choisis = list(ArticlePage.objects.live().public().filter(pk__in=ids))
        par_id = {a.pk: a for a in choisis}
        articles_json = [
            {
                "titre": par_id[i].listing_title or par_id[i].title,
                "url": par_id[i].url,
                "chapeau": (par_id[i].listing_summary or par_id[i].plain_introduction or "")[:240],
            }
            for i in ids
            if i in par_id
        ]
        base_url = request.build_absolute_uri("/").rstrip("/")

        if len(sujet) < 5:
            messages.error(request, "Indique un sujet de résumé (5 caractères au moins).")
        elif not intro and not articles_json:
            messages.error(request, "Ajoute une introduction ou sélectionne au moins un article.")
        elif action == "tester":
            cible_test = (request.POST.get("email_test") or request.user.email or "").strip()
            if not cible_test:
                messages.error(request, "Indique une adresse e-mail pour l'envoi de test.")
            elif lettre.envoyer_test(sujet, intro, articles_json, base_url, cible_test):
                messages.success(request, f"Résumé test envoyé à {cible_test}.")
            else:
                messages.error(request, "L'envoi test a échoué (vérifie la configuration Brevo).")
        elif action == "envoyer":
            if not request.POST.get("confirme"):
                messages.error(request, "Coche la case de confirmation avant d'envoyer aux abonnés.")
            else:
                lot = lettre.envoyer_resume(
                    sujet=sujet,
                    intro=intro,
                    articles=articles_json,
                    base_url=base_url,
                    auteur=request.user,
                    rubrique=rubrique,
                )
                messages.success(
                    request,
                    f"Résumé envoyé : {lot.reussis} réussi(s), {lot.echecs} échec(s) sur {lot.destinataires} abonné(s).",
                )
        return redirect(reverse("audience_lettre"))

    return render(request, "audience/admin_lettre.html", {
        "articles_recents": articles_recents,
        "rubriques": rubriques,
        "nb_cibles_total": nb_cibles_total,
        "max_par_lot": lettre.MAX_ENVOIS_PAR_LOT,
        "historique": list(EnvoiResume.objects.all()[:20]),
        "email_defaut": request.user.email or "",
    })
