"""Moteur de métriques réelles, courbes SVG pures et WebP sans EXIF (Lot O3).

Règles strictes :
- Zéro métrique inventée : chaque indicateur sans source réelle affiche `Indisponible`.
- Aucune courbe SVG n'est rendue avec moins de 2 mesures réelles.
- Toute capture téléversée est normalisée en WebP ≤ 2048 px sans EXIF/GPS/XMP.
"""
import secrets
from datetime import timedelta

from django.core.files.base import ContentFile
from django.db.models import Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from .models import (
    SOURCES_METRIQUE,
    IncidentService,
    MediaEvolution,
    SnapshotMetrique,
    SondeService,
)

SPECS_PERF = [
    ("lcp_ms", "LCP (Largest Contentful Paint)", "ms"),
    ("inp_ms", "INP (Interaction to Next Paint)", "ms"),
    ("cls", "CLS (Cumulative Layout Shift)", ""),
    ("ttfb_ms", "TTFB (Time To First Byte)", "ms"),
    ("poids_ko", "Poids moyen des pages", "Ko"),
    ("temps_serveur_ms", "Temps de réponse serveur", "ms"),
]

SPECS_SEO = [
    ("pages_indexees", "Pages indexées", ""),
    ("impressions", "Impressions (période)", ""),
    ("clics", "Clics organiques", ""),
    ("position_moy", "Position moyenne", ""),
]


def traiter_capture_webp(fichier, prefixe: str = "capture") -> ContentFile:
    """Valide une image et retourne un WebP ≤ 2048 px sans aucune métadonnée EXIF/GPS/XMP."""
    from kaloum24_v2.galerie.traitement import normaliser, ouvrir

    donnees = fichier.read()
    im = ouvrir(donnees)
    webp, _ = normaliser(im)
    del im
    nom = f"{prefixe}-{secrets.token_hex(6)}.webp"
    return ContentFile(webp, name=nom)


def synchroniser_metriques_locales(jours: int = 30) -> dict:
    """Synchronise les compteurs réels internes (audience first-party et sondes)."""
    from kaloum24_v2.audience.models import MesurePageJour

    depuis = timezone.localdate() - timedelta(days=max(1, jours) - 1)
    nb_audience = 0
    lignes_aud = (
        MesurePageJour.objects.filter(jour__gte=depuis)
        .values("jour")
        .annotate(total_vues=Sum("vues"))
        .order_by("jour")
    )
    for ligne in lignes_aud:
        SnapshotMetrique.objects.update_or_create(
            jour=ligne["jour"],
            famille="audience",
            cle="vues",
            source="audience_db",
            defaults={
                "libelle": "Pages vues (first-party)",
                "valeur": float(ligne["total_vues"] or 0),
                "unite": "vues",
                "fiabilite": "mesure",
                "visibilite": "public",
            },
        )
        nb_audience += 1

    nb_dispo = 0
    nb_perf = 0
    seuil_dt = timezone.now() - timedelta(days=max(1, jours))
    jours_sondes = (
        SondeService.objects.filter(verifie_le__gte=seuil_dt)
        .exclude(statut="non_surveille")
        .annotate(j=TruncDate("verifie_le"))
        .values_list("j", flat=True)
        .distinct()
    )
    for j in jours_sondes:
        if j is None:
            continue
        qs_j = SondeService.objects.filter(verifie_le__date=j).exclude(statut="non_surveille")
        total = qs_j.count()
        if total > 0:
            ok = qs_j.filter(statut__in=("operationnel", "maintenance")).count()
            pct = round((ok / total) * 100.0, 2)
            SnapshotMetrique.objects.update_or_create(
                jour=j,
                famille="dispo",
                cle="uptime_pct",
                source="sonde",
                defaults={
                    "libelle": "Disponibilité sondée",
                    "valeur": pct,
                    "unite": "%",
                    "fiabilite": "mesure",
                    "visibilite": "public",
                },
            )
            nb_dispo += 1

        latences = list(qs_j.filter(latence_ms__isnull=False).values_list("latence_ms", flat=True))
        if latences:
            moy = round(sum(latences) / len(latences), 1)
            SnapshotMetrique.objects.update_or_create(
                jour=j,
                famille="perf",
                cle="temps_serveur_ms",
                source="sonde",
                defaults={
                    "libelle": "Temps de réponse serveur",
                    "valeur": moy,
                    "unite": "ms",
                    "fiabilite": "mesure",
                    "visibilite": "public",
                },
            )
            nb_perf += 1

    return {
        "audience": nb_audience,
        "dispo": nb_dispo,
        "perf": nb_perf,
    }


def courbe_svg_serie(points: list[tuple[str, float]], unite: str = "") -> dict | None:
    """Construit une courbe SVG pure (retourne None si < 2 mesures réelles)."""
    if len(points) < 2:
        return None
    largeur, hauteur = 600, 180
    marge_x, marge_y = 32, 22
    utile_w = largeur - 2 * marge_x
    utile_h = hauteur - 2 * marge_y
    valeurs = [float(v) for _, v in points]
    v_min = min(valeurs)
    v_max = max(valeurs)
    etendue = (v_max - v_min) or 1.0

    coords = []
    n = len(points)
    for i, (label, val) in enumerate(points):
        x = round(marge_x + (utile_w * i) / (n - 1), 1)
        y = round(marge_y + utile_h * (1.0 - (float(val) - v_min) / etendue), 1)
        coords.append({"x": x, "y": y, "label": label, "valeur": round(float(val), 2)})

    polyline = " ".join(f"{p['x']},{p['y']}" for p in coords)
    return {
        "polyline": polyline,
        "points": coords,
        "min_val": round(v_min, 2),
        "max_val": round(v_max, 2),
        "dernier_val": round(valeurs[-1], 2),
        "premier_label": points[0][0],
        "dernier_label": points[-1][0],
        "unite": unite,
    }


def _cartes_snapshots(famille: str, specs: list[tuple[str, str, str]], depuis) -> list[dict]:
    libelles_src = dict(SOURCES_METRIQUE)
    cartes = []
    for cle, libelle, unite in specs:
        snap = (
            SnapshotMetrique.objects.filter(
                famille=famille,
                cle=cle,
                fiabilite="mesure",
                visibilite="public",
                jour__gte=depuis,
                valeur__isnull=False,
            )
            .order_by("-jour", "-id")
            .first()
        )
        if snap:
            val_fmt = int(snap.valeur) if snap.valeur == int(snap.valeur) else round(snap.valeur, 2)
            cartes.append(
                {
                    "cle": cle,
                    "libelle": libelle,
                    "disponible": True,
                    "valeur": val_fmt,
                    "unite": snap.unite or unite,
                    "jour": snap.jour,
                    "source": libelles_src.get(snap.source, snap.source),
                }
            )
        else:
            cartes.append(
                {
                    "cle": cle,
                    "libelle": libelle,
                    "disponible": False,
                    "valeur": None,
                    "unite": unite,
                    "jour": None,
                    "source": "Source non connectée",
                }
            )
    return cartes


def observatoire_performances_public(periode_jours: int = 30) -> dict:
    """Agrège les 4 familles réelles (Performance, Disponibilité, Audience, SEO)."""
    from kaloum24_v2.audience.models import MesurePageJour

    if periode_jours not in (7, 30, 90):
        periode_jours = 30
    depuis = timezone.localdate() - timedelta(days=periode_jours - 1)
    seuil_dt = timezone.now() - timedelta(days=periode_jours)

    # 1. Performance Web
    cartes_perf = _cartes_snapshots("perf", SPECS_PERF, depuis)
    pts_srv = [
        (s.jour.strftime("%d/%m"), s.valeur)
        for s in SnapshotMetrique.objects.filter(
            famille="perf",
            cle="temps_serveur_ms",
            fiabilite="mesure",
            visibilite="public",
            jour__gte=depuis,
            valeur__isnull=False,
        ).order_by("jour")
    ]
    courbe_serveur = courbe_svg_serie(pts_srv, "ms")

    # 2. Disponibilité
    sondes = SondeService.objects.filter(verifie_le__gte=seuil_dt).exclude(statut="non_surveille")
    total_sondes = sondes.count()
    uptime_pct = None
    if total_sondes > 0:
        ok = sondes.filter(statut__in=("operationnel", "maintenance")).count()
        uptime_pct = round((ok / total_sondes) * 100.0, 1)
    else:
        snap_up = (
            SnapshotMetrique.objects.filter(
                famille="dispo",
                cle="uptime_pct",
                fiabilite="mesure",
                visibilite="public",
                jour__gte=depuis,
                valeur__isnull=False,
            )
            .order_by("-jour")
            .first()
        )
        if snap_up:
            uptime_pct = round(snap_up.valeur, 1)

    incidents_pub = IncidentService.objects.filter(visibilite="public", debut_le__gte=seuil_dt)
    nb_incidents = incidents_pub.count()
    durees = [inc.duree_minutes for inc in incidents_pub.filter(statut="resolu") if inc.duree_minutes is not None]
    duree_moy_inc = round(sum(durees) / len(durees)) if durees else None

    # 3. Audience first-party (MesurePageJour)
    aud_qs = MesurePageJour.objects.filter(jour__gte=depuis)
    totaux_aud = aud_qs.aggregate(
        vues=Sum("vues"),
        lus_100=Sum("lus_100"),
        partages=Sum("partages"),
    )
    a_donnees_aud = any(v for v in totaux_aud.values() if v)
    pts_aud = [
        (l["jour"].strftime("%d/%m"), float(l["v"] or 0))
        for l in aud_qs.values("jour").annotate(v=Sum("vues")).order_by("jour")
    ]
    courbe_audience = courbe_svg_serie(pts_aud, "vues")
    top_pages = list(
        aud_qs.values("chemin", "titre")
        .annotate(total_vues=Sum("vues"), total_partages=Sum("partages"))
        .order_by("-total_vues")[:8]
    )

    # 4. SEO
    cartes_seo = _cartes_snapshots("seo", SPECS_SEO, depuis)

    return {
        "periode": periode_jours,
        "cartes_perf": cartes_perf,
        "courbe_serveur": courbe_serveur,
        "uptime_pct": uptime_pct,
        "total_sondes": total_sondes,
        "nb_incidents": nb_incidents,
        "duree_moy_inc": duree_moy_inc,
        "audience_disponible": a_donnees_aud,
        "audience_vues": totaux_aud["vues"] or 0,
        "audience_lus_100": totaux_aud["lus_100"] or 0,
        "audience_partages": totaux_aud["partages"] or 0,
        "courbe_audience": courbe_audience,
        "top_pages": top_pages,
        "cartes_seo": cartes_seo,
    }


def galerie_evolutions_publique(version: str = "", type_media: str = "") -> list[MediaEvolution]:
    qs = (
        MediaEvolution.objects.filter(visibilite="public")
        .select_related("version", "changement")
        .filter(Q(version__isnull=True) | Q(version__visibilite="public"))
    )
    if version:
        qs = qs.filter(version__numero=version)
    if type_media:
        qs = qs.filter(type_media=type_media)
    return list(qs.order_by("ordre", "-cree_le", "-id"))
