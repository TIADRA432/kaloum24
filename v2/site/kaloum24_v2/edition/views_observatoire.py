"""Cockpit privé de l'Observatoire dans /edition/observatoire/ (Lots O2 & O3).

Accès strictement réservé aux éditeurs vérifiés (is_staff=False autorisé) et superusers
via `@editeur_requis` et `@never_cache`. Aucune exposition publique des champs internes.
"""
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from kaloum24_v2.galerie.traitement import PhotoRefusee
from kaloum24_v2.observatoire.automatisation import exporter_fiche_confluence_md
from kaloum24_v2.observatoire.metriques import (
    synchroniser_metriques_locales,
    traiter_capture_webp,
)
from kaloum24_v2.observatoire.models import (
    CATEGORIES_CHANGEMENT,
    FAMILLES_METRIQUE,
    GRAVITES_INCIDENT,
    SOURCES_METRIQUE,
    STATUTS_CHANGEMENT,
    STATUTS_DEPLOIEMENT,
    STATUTS_INCIDENT,
    TYPES_MEDIA_EVOLUTION,
    VISIBILITES,
    ComposantService,
    ElementRoadmap,
    EntreeChangement,
    IncidentService,
    MediaEvolution,
    SnapshotMetrique,
    SondeService,
    VersionPlateforme,
)
from kaloum24_v2.observatoire.services import versions_publiques
from kaloum24_v2.observatoire.sondes import executer_sondes, initialiser_composants

from .views import editeur_requis


@never_cache
@editeur_requis
@require_GET
def cockpit_observatoire(request):
    initialiser_composants()
    composants = list(ComposantService.objects.all().order_by("ordre", "id"))
    for c in composants:
        c.statut_eff = c.statut_effectif()
        c.libelle_eff = c.libelle_statut_effectif()

    contexte = {
        "est_editeur": True,
        "composants": composants,
        "dernieres_sondes": SondeService.objects.select_related("composant").order_by("-verifie_le", "-id")[:20],
        "incidents": IncidentService.objects.select_related("composant").order_by("-debut_le", "-id")[:30],
        "versions": VersionPlateforme.objects.all().order_by("-date_publication", "-id"),
        "changements": EntreeChangement.objects.select_related("version").order_by("-date_changement", "-id")[:40],
        "roadmap": ElementRoadmap.objects.select_related("version_cible").order_by("ordre", "id"),
        "versions_pub": versions_publiques(),
        "medias": MediaEvolution.objects.select_related("version", "changement").order_by("ordre", "-cree_le")[:30],
        "snapshots": SnapshotMetrique.objects.all().order_by("-jour", "famille", "cle")[:40],
        "familles_metrique": FAMILLES_METRIQUE,
        "sources_metrique": SOURCES_METRIQUE,
        "types_media": TYPES_MEDIA_EVOLUTION,
        "categories": CATEGORIES_CHANGEMENT,
        "statuts_changement": STATUTS_CHANGEMENT,
        "statuts_deploiement": STATUTS_DEPLOIEMENT,
        "statuts_incident": STATUTS_INCIDENT,
        "gravites": GRAVITES_INCIDENT,
        "visibilites": VISIBILITES,
        "date_defaut": timezone.localdate().isoformat(),
    }
    return render(request, "edition/observatoire.html", contexte)


@never_cache
@editeur_requis
@require_POST
def lancer_sondes(request):
    inclure_externes = request.POST.get("inclure_externes") == "1"
    resultats = executer_sondes(inclure_externes=inclure_externes)
    nb_ok = sum(1 for r in resultats if r["statut"] == "operationnel")
    nb_ns = sum(1 for r in resultats if r["statut"] == "non_surveille")
    messages.success(
        request,
        f"Sondes exécutées : {nb_ok} opérationnel(s), {nb_ns} non surveillé(s) sur {len(resultats)} composant(s).",
    )
    return redirect("edition:observatoire")


@never_cache
@editeur_requis
@require_POST
def basculer_maintenance(request):
    composant = get_object_or_404(ComposantService, pk=request.POST.get("composant_id"))
    action = (request.POST.get("action") or "").strip()
    if action == "activer":
        composant.statut_courant = "maintenance"
        composant.est_surveille = True
        messages.success(request, f"« {composant.nom} » placé en maintenance.")
    elif action == "desactiver":
        composant.statut_courant = "non_surveille"
        composant.est_surveille = False
        messages.success(request, f"« {composant.nom} » retiré de maintenance (à re-sonder pour confirmer son état).")
    else:
        messages.error(request, "Action de maintenance invalide.")
        return redirect("edition:observatoire")
    composant.save(update_fields=["statut_courant", "est_surveille", "modifie_le"])
    return redirect("edition:observatoire")


@never_cache
@editeur_requis
@require_POST
def gerer_incident(request):
    action = (request.POST.get("action") or "creer").strip()
    if action == "creer":
        titre = " ".join((request.POST.get("titre") or "").split())[:180]
        if not titre:
            messages.error(request, "Le titre de l'incident est obligatoire.")
            return redirect("edition:observatoire")
        comp = None
        comp_id = (request.POST.get("composant_id") or "").strip()
        if comp_id.isdigit():
            comp = ComposantService.objects.filter(pk=int(comp_id)).first()
        gravite = request.POST.get("gravite") or "mineur"
        if gravite not in {k for k, _ in GRAVITES_INCIDENT}:
            gravite = "mineur"
        statut = request.POST.get("statut") or "en_cours"
        if statut not in {k for k, _ in STATUTS_INCIDENT}:
            statut = "en_cours"
        visibilite = request.POST.get("visibilite") or "interne"
        if visibilite not in {k for k, _ in VISIBILITES}:
            visibilite = "interne"
        IncidentService.objects.create(
            composant=comp,
            titre=titre,
            gravite=gravite,
            statut=statut,
            visibilite=visibilite,
            debut_le=timezone.now(),
            resolu_le=timezone.now() if statut == "resolu" else None,
            resume_public=(request.POST.get("resume_public") or "").strip()[:2000],
            postmortem_prive=(request.POST.get("postmortem_prive") or "").strip()[:4000],
        )
        messages.success(request, f"Incident « {titre} » enregistré ({visibilite}).")
    elif action == "statut":
        inc = get_object_or_404(IncidentService, pk=request.POST.get("incident_id"))
        nouveau = (request.POST.get("statut") or "").strip()
        if nouveau in {k for k, _ in STATUTS_INCIDENT}:
            inc.statut = nouveau
            if nouveau == "resolu" and inc.resolu_le is None:
                inc.resolu_le = timezone.now()
            elif nouveau != "resolu":
                inc.resolu_le = None
            inc.save(update_fields=["statut", "resolu_le", "modifie_le"])
            messages.success(request, f"Incident mis à jour : {inc.get_statut_display()}.")
    elif action == "visibilite":
        inc = get_object_or_404(IncidentService, pk=request.POST.get("incident_id"))
        nouvelle = (request.POST.get("visibilite") or "").strip()
        if nouvelle in {k for k, _ in VISIBILITES}:
            inc.visibilite = nouvelle
            inc.save(update_fields=["visibilite", "modifie_le"])
            messages.success(request, f"Visibilité de l'incident passée à : {inc.get_visibilite_display()}.")
    return redirect("edition:observatoire")


@never_cache
@editeur_requis
@require_POST
def gerer_changement(request):
    action = (request.POST.get("action") or "creer").strip()
    if action == "creer":
        description = " ".join((request.POST.get("description_courte") or "").split())[:240]
        if not description:
            messages.error(request, "La description du changement est obligatoire.")
            return redirect("edition:observatoire")
        version = None
        v_id = (request.POST.get("version_id") or "").strip()
        if v_id.isdigit():
            version = VersionPlateforme.objects.filter(pk=int(v_id)).first()
        categorie = request.POST.get("categorie") or "fonctionnalites"
        if categorie not in {k for k, _ in CATEGORIES_CHANGEMENT}:
            categorie = "fonctionnalites"
        statut = request.POST.get("statut") or "propose"
        if statut not in {k for k, _ in STATUTS_CHANGEMENT}:
            statut = "propose"
        visibilite = request.POST.get("visibilite") or "brouillon"
        if visibilite not in {k for k, _ in VISIBILITES}:
            visibilite = "brouillon"
        ch = EntreeChangement.objects.create(
            version=version,
            categorie=categorie,
            statut=statut,
            visibilite=visibilite,
            responsable=(request.POST.get("responsable") or "").strip()[:120],
            date_changement=request.POST.get("date_changement") or timezone.localdate(),
            description_courte=description,
            probleme_initial=(request.POST.get("probleme_initial") or "").strip()[:2000],
            solution_apportee=(request.POST.get("solution_apportee") or "").strip()[:2000],
            sauvegarde_ref=(request.POST.get("sauvegarde_ref") or "").strip()[:200],
            plan_intervention=(request.POST.get("plan_intervention") or "").strip()[:3000],
            procedure_rollback=(request.POST.get("procedure_rollback") or "").strip()[:3000],
            url_confluence=(request.POST.get("url_confluence") or "").strip()[:300],
        )
        messages.success(request, f"Changement {ch.code} créé ({ch.get_visibilite_display()}).")
    elif action == "visibilite":
        ch = get_object_or_404(EntreeChangement, pk=request.POST.get("changement_id"))
        nouvelle = (request.POST.get("visibilite") or "").strip()
        if nouvelle in {k for k, _ in VISIBILITES}:
            ch.visibilite = nouvelle
            ch.save(update_fields=["visibilite", "modifie_le"])
            messages.success(request, f"{ch.code} → {ch.get_visibilite_display()}.")
    return redirect("edition:observatoire")


@never_cache
@editeur_requis
@require_POST
def basculer_visibilite_version(request):
    version = get_object_or_404(VersionPlateforme, pk=request.POST.get("version_id"))
    nouvelle = (request.POST.get("visibilite") or "").strip()
    if nouvelle in {k for k, _ in VISIBILITES}:
        version.visibilite = nouvelle
        version.save(update_fields=["visibilite", "modifie_le"])
        messages.success(request, f"Version v{version.numero} → {version.get_visibilite_display()}.")
    return redirect("edition:observatoire")


@never_cache
@editeur_requis
@require_POST
def gerer_metriques(request):
    action = (request.POST.get("action") or "synchroniser").strip()
    if action == "synchroniser":
        res = synchroniser_metriques_locales(jours=30)
        messages.success(
            request,
            f"Métriques synchronisées : {res['audience']} audience, {res['dispo']} disponibilité, {res['perf']} latence serveur.",
        )
    elif action == "enregistrer":
        cle = (request.POST.get("cle") or "").strip()[:48]
        famille = (request.POST.get("famille") or "perf").strip()
        source = (request.POST.get("source") or "manuel").strip()
        visibilite = (request.POST.get("visibilite") or "public").strip()
        if not cle:
            messages.error(request, "La clé technique de la métrique est obligatoire.")
            return redirect("edition:observatoire")
        if famille not in {k for k, _ in FAMILLES_METRIQUE}:
            famille = "perf"
        if source not in {k for k, _ in SOURCES_METRIQUE}:
            source = "manuel"
        if visibilite not in {k for k, _ in VISIBILITES}:
            visibilite = "public"
        brut = (request.POST.get("valeur") or "").strip().replace(",", ".")
        try:
            valeur = float(brut) if brut else None
        except ValueError:
            messages.error(request, "Valeur numérique invalide.")
            return redirect("edition:observatoire")
        jour = request.POST.get("jour") or timezone.localdate()
        SnapshotMetrique.objects.update_or_create(
            jour=jour,
            famille=famille,
            cle=cle,
            source=source,
            defaults={
                "libelle": (request.POST.get("libelle") or "").strip()[:120],
                "valeur": valeur,
                "unite": (request.POST.get("unite") or "").strip()[:24],
                "fiabilite": "mesure" if valeur is not None else "indisponible",
                "visibilite": visibilite,
            },
        )
        messages.success(request, f"Relevé {cle} ({jour}) enregistré.")
    return redirect("edition:observatoire")


@never_cache
@editeur_requis
@require_POST
def gerer_media(request):
    action = (request.POST.get("action") or "creer").strip()
    if action == "creer":
        titre = " ".join((request.POST.get("titre") or "").split())[:180]
        if not titre:
            messages.error(request, "Le titre du média est obligatoire.")
            return redirect("edition:observatoire")
        type_media = (request.POST.get("type_media") or "capture").strip()
        if type_media not in {k for k, _ in TYPES_MEDIA_EVOLUTION}:
            type_media = "capture"
        version = None
        v_id = (request.POST.get("version_id") or "").strip()
        if v_id.isdigit():
            version = VersionPlateforme.objects.filter(pk=int(v_id)).first()
        changement = None
        c_id = (request.POST.get("changement_id") or "").strip()
        if c_id.isdigit():
            changement = EntreeChangement.objects.filter(pk=int(c_id)).first()
        try:
            f_avant = (
                traiter_capture_webp(request.FILES["fichier_avant"], "avant")
                if request.FILES.get("fichier_avant")
                else None
            )
            f_apres = (
                traiter_capture_webp(request.FILES["fichier_apres"], "apres")
                if request.FILES.get("fichier_apres")
                else None
            )
        except PhotoRefusee as exc:
            messages.error(request, str(exc))
            return redirect("edition:observatoire")

        media = MediaEvolution(
            version=version,
            changement=changement,
            titre=titre,
            type_media=type_media,
            url_video=(request.POST.get("url_video") or "").strip()[:300],
            legende=(request.POST.get("legende") or "").strip()[:1000],
            alt_avant=(request.POST.get("alt_avant") or "").strip()[:200],
            alt_apres=(request.POST.get("alt_apres") or "").strip()[:200],
            visibilite="interne",
        )
        if f_avant:
            media.fichier_avant = f_avant
        if f_apres:
            media.fichier_apres = f_apres
        media.save()
        messages.success(request, f"Média « {titre} » enregistré en interne (WebP sans EXIF).")
    elif action == "visibilite":
        media = get_object_or_404(MediaEvolution, pk=request.POST.get("media_id"))
        nouvelle = (request.POST.get("visibilite") or "").strip()
        if nouvelle in {k for k, _ in VISIBILITES}:
            media.visibilite = nouvelle
            media.save(update_fields=["visibilite", "modifie_le"])
            messages.success(request, f"Média « {media.titre} » → {media.get_visibilite_display()}.")
    return redirect("edition:observatoire")


@never_cache
@editeur_requis
@require_GET
def exporter_confluence(request, changement_id: int):
    changement = get_object_or_404(EntreeChangement.objects.select_related("version"), pk=changement_id)
    md = exporter_fiche_confluence_md(changement)
    nom = "".join(c for c in changement.code if c.isalnum() or c in "-_") or "changement"
    rep = HttpResponse(md, content_type="text/markdown; charset=utf-8")
    rep["Content-Disposition"] = f'inline; filename="{nom}.md"'
    return rep
