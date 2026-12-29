"""Calculs des prix affichés. Médiane des marchés (jamais la moyenne) ; aucune valeur sans effectif affiché."""
from datetime import timedelta
from decimal import Decimal
from statistics import median

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from html import escape

from .models import Observation, ReleveCitoyen

SEUIL_RECOUPEMENT = 3
FACTEUR_ABERRANT_MIN = Decimal("0.35")
FACTEUR_ABERRANT_MAX = Decimal("3.0")
PRIX_MAX_GNF = Decimal("1000000000")


def _filtre_pays_obs(qs, pays_iso3):
    """Filtre rétrocompatible : pour GIN, inclut aussi les observations historiques sans pays."""
    if not pays_iso3:
        return qs
    code = pays_iso3.upper()
    if code == "GIN":
        return qs.filter(Q(pays__iso3="GIN") | Q(pays__isnull=True))
    return qs.filter(pays__iso3=code)


def mois_recent(produit, pays_iso3=None, niveau_prix="detail"):
    qs = _filtre_pays_obs(Observation.objects.filter(produit=produit, niveau_prix=niveau_prix), pays_iso3)
    o = qs.order_by("-date").first()
    return o.date if o else None


def serie_nationale(produit, nb_mois=24, pays_iso3=None, niveau_prix="detail"):
    """[(date, médiane, nb_marchés)] par mois, isolé par niveau de prix et optionnellement par pays."""
    qs = _filtre_pays_obs(Observation.objects.filter(produit=produit, niveau_prix=niveau_prix), pays_iso3)
    par_mois = {}
    for d, p in qs.values_list("date", "prix"):
        par_mois.setdefault(d, []).append(float(p))
    mois = sorted(par_mois)[-nb_mois:]
    return [(m, median(par_mois[m]), len(par_mois[m])) for m in mois]


def resume(produit, pays_iso3=None, niveau_prix="detail"):
    """Dernier prix médian, effectif, variation sur 1 et 12 mois (en %), ou None si pas de données."""
    s = serie_nationale(produit, 24, pays_iso3=pays_iso3, niveau_prix=niveau_prix)
    if not s:
        return None
    dernier = s[-1]
    d = dict(date=dernier[0], prix=dernier[1], marches=dernier[2], serie=s, v1=None, v12=None)
    index = {m: p for m, p, _ in s}
    for cle, decalage in (("v1", 1), ("v12", 12)):
        mois_ref = _moins_mois(dernier[0], decalage)
        ref = index.get(mois_ref)
        if ref:
            d[cle] = round((dernier[1] - ref) / ref * 100, 1)
    return d


def _moins_mois(d, n):
    a, m = divmod(d.year * 12 + d.month - 1 - n, 12)
    return d.replace(year=a, month=m + 1, day=d.day)


def par_marche(produit, pays_iso3=None, niveau_prix="detail"):
    """Dernier relevé de chaque marché pour le mois le plus récent, isolé par niveau de prix."""
    mois = mois_recent(produit, pays_iso3=pays_iso3, niveau_prix=niveau_prix)
    if not mois:
        return []
    qs = _filtre_pays_obs(
        Observation.objects.filter(produit=produit, date=mois, niveau_prix=niveau_prix),
        pays_iso3,
    )
    return list(qs.select_related("lieu", "pays", "source_donnee").order_by("prix"))


def _classe_fraicheur(date_obs, reference=None):
    ref = reference or timezone.localdate()
    age = (ref - date_obs).days
    if age <= 45:
        return "frais"
    if age <= 90:
        return "anterieur"
    return "perime"


def comparer_pays(produit, pays_iso3_list=None, devise_cible="USD", niveau_prix="detail"):
    """Compare un produit entre pays actifs (conversion historique uniquement, alerte si dates décalées > 60 j)."""
    from .models import Pays
    from .normalisation import convertir_historique

    qs_pays = Pays.objects.filter(actif=True).exclude(iso3="WLD").order_by("vague", "nom")
    if pays_iso3_list:
        codes = [c.upper() for c in pays_iso3_list]
        qs_pays = qs_pays.filter(iso3__in=codes)

    lignes = []
    manquants = []
    dates_obs = []
    aujourd_hui = timezone.localdate()

    for pays in qs_pays:
        r = resume(produit, pays_iso3=pays.iso3, niveau_prix=niveau_prix)
        if not r:
            manquants.append(pays.iso3)
            continue
        date_ref = r["date"]
        dates_obs.append(date_ref)
        conv = convertir_historique(r["prix"], pays.devise_defaut, devise_cible, date_ref)
        lignes.append({
            "pays": pays.iso3,
            "nom_pays": pays.nom,
            "devise_locale": pays.devise_defaut,
            "prix_local": round(float(r["prix"]), 2),
            "marches": r["marches"],
            "date_reference": date_ref,
            "fraicheur": _classe_fraicheur(date_ref, aujourd_hui),
            "v1": r["v1"],
            "v12": r["v12"],
            "devise_cible": devise_cible.upper(),
            "prix_converti": float(conv[0]) if conv else None,
            "taux_utilise": float(conv[1]) if conv else None,
            "date_taux": conv[2] if conv else None,
            "source_taux": conv[3] if conv else "",
        })

    lignes.sort(key=lambda x: (x["prix_converti"] is None, x["prix_converti"] or 0))
    ecart_jours = (max(dates_obs) - min(dates_obs)).days if len(dates_obs) >= 2 else 0
    return {
        "produit": produit,
        "niveau_prix": niveau_prix,
        "devise_cible": devise_cible.upper(),
        "lignes": lignes,
        "pays_manquants": manquants,
        "ecart_dates_jours": ecart_jours,
        "alerte_dates_decalees": ecart_jours > 60,
    }


def enregistrer_correction(objet, champ, ancienne_valeur, nouvelle_valeur, motif, auteur=None):
    """Enregistre une entrée immuable dans JournalCorrection."""
    from .models import JournalCorrection

    return JournalCorrection.objects.create(
        objet_type=objet.__class__.__name__,
        objet_id=objet.pk,
        champ=champ,
        ancienne_valeur="" if ancienne_valeur is None else str(ancienne_valeur),
        nouvelle_valeur="" if nouvelle_valeur is None else str(nouvelle_valeur),
        motif=motif[:240],
        auteur=auteur,
    )


def tableau_bord_horus(pays_iso3="GIN", devise_cible=None, niveau_prix="detail", categorie=None):
    """Agrège les données du Dashboard HORUS sans jamais mélanger les niveaux ni les relevés citoyens."""
    from .models import Pays, Produit
    from .normalisation import convertir_historique

    niveau = niveau_prix if niveau_prix in ("detail", "gros", "international") else "detail"
    code_pays = "WLD" if niveau == "international" else (pays_iso3 or "GIN").upper()
    pays = Pays.objects.filter(iso3=code_pays).first()
    devise_pays = pays.devise_defaut if pays else ("USD" if code_pays == "WLD" else "GNF")
    conv_active = bool(devise_cible and devise_cible.upper() not in ("", "LOCALE"))
    devise_demandee = devise_cible.upper() if conv_active else devise_pays

    qs_prod = Produit.objects.all()
    if categorie:
        qs_prod = qs_prod.filter(categorie=categorie)

    lignes = []
    lignes_citoyens = []
    aujourd_hui = timezone.localdate()
    dates_obs = []
    nb_frais = 0

    for p in qs_prod:
        r = resume(p, pays_iso3=code_pays, niveau_prix=niveau)
        cit = resume_citoyen(p, pays_iso3=code_pays) if (code_pays != "WLD" and niveau == "detail") else None
        if r:
            last_obs = (
                _filtre_pays_obs(
                    Observation.objects.filter(produit=p, niveau_prix=niveau, date=r["date"]),
                    code_pays,
                )
                .select_related("source_donnee")
                .first()
            )
            devise_obs = last_obs.devise if last_obs else devise_pays
            fraicheur = _classe_fraicheur(r["date"], aujourd_hui)
            if fraicheur == "frais":
                nb_frais += 1
            dates_obs.append(r["date"])

            prix_converti, date_taux, source_taux = None, None, ""
            if conv_active and devise_demandee != devise_obs and devise_obs != "IDX":
                conv = convertir_historique(r["prix"], devise_obs, devise_demandee, r["date"])
                if conv:
                    prix_converti, _, date_taux, source_taux = float(conv[0]), conv[1], conv[2], conv[3]

            lignes.append({
                "produit": p,
                **r,
                "devise": devise_obs,
                "prix_converti": prix_converti,
                "devise_cible": devise_demandee,
                "date_taux": date_taux,
                "source_taux": source_taux,
                "fraicheur": fraicheur,
                "source_nom": last_obs.source_donnee.nom if (last_obs and last_obs.source_donnee_id) else (last_obs.source if last_obs else ""),
                "source_nature": last_obs.source_donnee.nature if (last_obs and last_obs.source_donnee_id) else "institutionnelle",
                "est_conversion_volume": bool(last_obs and last_obs.est_conversion_volume),
                "regime_prix": last_obs.regime_prix if last_obs else "libre",
                "citoyen": cit,
            })
        elif cit and cit.get("nb_releves"):
            lignes_citoyens.append({"produit": p, **cit})

    def _var_tri(item):
        if item["v1"] is not None:
            return item["v1"], "1 mois"
        if item["v12"] is not None:
            return item["v12"], "1 an"
        return None, ""

    avec_var = []
    for item in lignes:
        v, periode_lbl = _var_tri(item)
        if v is not None:
            avec_var.append({**item, "var_active": v, "var_label": periode_lbl})

    top_hausses = sorted([x for x in avec_var if x["var_active"] > 0], key=lambda x: x["var_active"], reverse=True)[:3]
    top_baisses = sorted([x for x in avec_var if x["var_active"] < 0], key=lambda x: x["var_active"])[:3]

    nb_marches = (
        _filtre_pays_obs(Observation.objects.filter(niveau_prix=niveau), code_pays)
        .values("lieu_id")
        .distinct()
        .count()
    )
    nb_pays_actifs = Pays.objects.filter(actif=True).exclude(iso3="WLD").count()

    # Références mondiales Niveau 1 (aperçu rapide sur les vues nationales)
    references_mondiales = []
    if niveau != "international":
        for p_wld in Produit.objects.filter(niveau_defaut="international")[:6]:
            rw = resume(p_wld, pays_iso3="WLD", niveau_prix="international")
            if rw:
                ow = Observation.objects.filter(produit=p_wld, niveau_prix="international", date=rw["date"]).first()
                references_mondiales.append({
                    "produit": p_wld,
                    **rw,
                    "devise": ow.devise if ow else "USD",
                })

    return {
        "pays": pays,
        "pays_iso3": code_pays,
        "devise_pays": devise_pays,
        "devise_demandee": devise_demandee,
        "conversion_active": conv_active,
        "niveau_prix": niveau,
        "lignes": lignes,
        "lignes_citoyens": lignes_citoyens,
        "mois": max(dates_obs) if dates_obs else None,
        "top_hausses": top_hausses,
        "top_baisses": top_baisses,
        "references_mondiales": references_mondiales,
        "stats": {
            "nb_produits": len(lignes),
            "nb_marches_actifs": nb_marches,
            "nb_pays_actifs": nb_pays_actifs,
            "pct_fraiches": round(100 * nb_frais / len(lignes)) if lignes else 0,
            "dernier_mois": max(dates_obs) if dates_obs else None,
        },
    }


def courbe_multi_svg(series_par_pays, largeur=680, hauteur=240):
    """Courbe multi-séries SVG serveur (zéro JS). Chaque série : {'code', 'nom', 'couleur', 'points': [(date, val)]}."""
    dates = sorted({d for s in series_par_pays for d, _ in s.get("points", [])})
    if len(dates) < 2:
        return ""
    valeurs = [v for s in series_par_pays for _, v in s.get("points", [])]
    if not valeurs:
        return ""
    lo, hi = min(valeurs), max(valeurs)
    if lo == hi:
        lo = lo * 0.9 if lo else 0
        hi = hi * 1.1 if hi else 1
    m_gauche, m_droite, m_haut, m_bas = 56, 20, 18, 30
    w_plot = largeur - m_gauche - m_droite
    h_plot = hauteur - m_haut - m_bas
    x_idx = {d: i for i, d in enumerate(dates)}

    morceaux = [
        f'<svg viewBox="0 0 {largeur} {hauteur}" role="img" '
        f'aria-label="Évolution comparative sur {len(dates)} périodes" class="horus-multicourbe">'
    ]
    # Grille horizontale légère (min, médian, max)
    for frac, val in ((0.0, hi), (0.5, (lo + hi) / 2), (1.0, lo)):
        y = m_haut + frac * h_plot
        morceaux.append(
            f'<line x1="{m_gauche}" y1="{y:.1f}" x2="{largeur - m_droite}" y2="{y:.1f}" '
            f'stroke="currentColor" stroke-opacity="0.14" stroke-dasharray="3,3"/>'
        )
        lbl = f"{val:.2f}" if hi < 10 else f"{val:,.0f}".replace(",", " ")
        morceaux.append(
            f'<text x="{m_gauche - 8}" y="{y + 4:.1f}" text-anchor="end" '
            f'fill="currentColor" fill-opacity="0.7" font-size="11">{escape(lbl)}</text>'
        )

    # Dates extrêmes
    morceaux.append(
        f'<text x="{m_gauche}" y="{hauteur - 8}" text-anchor="start" '
        f'fill="currentColor" fill-opacity="0.7" font-size="11">{dates[0]:%m/%Y}</text>'
    )
    morceaux.append(
        f'<text x="{largeur - m_droite}" y="{hauteur - 8}" text-anchor="end" '
        f'fill="currentColor" fill-opacity="0.7" font-size="11">{dates[-1]:%m/%Y}</text>'
    )

    for serie in series_par_pays:
        pts_data = sorted(serie.get("points", []), key=lambda x: x[0])
        if not pts_data:
            continue
        couleur = escape(serie.get("couleur", "#1E2B63"))
        coords = []
        for d, v in pts_data:
            x = m_gauche + x_idx[d] * w_plot / max(len(dates) - 1, 1)
            y = m_haut + (hi - v) / (hi - lo) * h_plot
            coords.append((x, y))
        if len(coords) >= 2:
            poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
            morceaux.append(
                f'<polyline points="{poly}" fill="none" stroke="{couleur}" '
                f'stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"/>'
            )
        cx, cy = coords[-1]
        morceaux.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4.5" fill="{couleur}"/>')
        morceaux.append(f'<title>{escape(serie.get("nom", ""))}</title>')

    morceaux.append("</svg>")
    return "".join(morceaux)


# Polygones schématiques légers (projection lon [-18..16], lat [4..27] vers 640x340)
_CARTE_AO_PAYS = [
    ("MRT", "Mauritanie", "42,18 242,18 246,162 118,162 46,154", (145, 96), "Nouakchott"),
    ("GMB", "Gambie", "34,193 80,193 80,201 34,201", (57, 199), "Banjul"),
    ("GNB", "Guinée-Bissau", "40,213 94,213 94,232 50,236", (69, 224), "Bissau"),
    ("BFA", "Burkina Faso", "232,202 278,198 348,184 372,216 332,240 232,240", (302, 218), "Ouagadougou"),
    ("LBR", "Liberia", "126,288 152,274 196,280 196,318 150,305", (166, 297), "Monrovia"),
    ("GHA", "Ghana", "285,240 348,240 352,306 290,310", (319, 276), "Accra"),
    ("TGO", "Togo", "348,240 366,240 366,304 352,306", (358, 276), "Lomé"),
    ("BEN", "Bénin", "366,232 398,225 396,302 366,304", (382, 270), "Porto-Novo"),
    ("NER", "Niger", "348,184 360,92 485,62 590,118 570,192 442,200 372,216", (468, 146), "Niamey"),
    ("NGA", "Nigeria", "398,225 442,200 570,192 592,235 545,305 465,318 396,302", (492, 256), "Abuja"),
    ("SEN", "Sénégal", "28,168 128,158 136,210 42,212 28,186", (82, 184), "Dakar"),
    ("MLI", "Mali", "128,158 245,158 245,42 360,92 402,155 355,205 278,200 220,232 175,230 136,210", (245, 165), "Bamako"),
    ("GIN", "Guinée", "62,232 95,214 175,216 200,248 198,278 152,272 115,256 72,250", (134, 242), "Conakry"),
    ("SLE", "Sierra Leone", "95,252 145,254 152,274 126,288 100,270", (124, 268), "Freetown"),
    ("CIV", "Côte d'Ivoire", "198,242 285,240 290,310 250,320 196,318 196,278", (243, 282), "Abidjan"),
]


def _couleur_rampe_horus(valeur, lo, hi):
    if valeur is None:
        return "#D9DEE7"
    if hi <= lo:
        return "#B8862D"
    t = max(0.0, min(1.0, (valeur - lo) / (hi - lo)))
    if t < 0.33:
        return "#2E7D5B"  # bas (détente)
    if t < 0.66:
        return "#D19A36"  # intermédiaire (or d'Horus)
    return "#B9382C"  # élevé (tension)


def carte_afrique_ouest_svg(valeurs_par_iso3, devise="", unite="", url_base="/prix/", pays_actifs_iso3=None):
    """Carte SVG dynamique Afrique de l'Ouest : pays actifs cliquables + extensions planifiées."""
    from .models import Pays

    if pays_actifs_iso3 is None:
        actifs = set(Pays.objects.filter(actif=True).exclude(iso3="WLD").values_list("iso3", flat=True))
    else:
        actifs = {c.upper() for c in pays_actifs_iso3}

    vals = [v for k, v in valeurs_par_iso3.items() if k in actifs and v is not None]
    lo = min(vals) if vals else 0
    hi = max(vals) if vals else 0

    parts = [
        '<svg viewBox="0 0 640 340" role="img" '
        'aria-label="Carte schématique des prix en Afrique de l\'Ouest" class="horus-carte-svg">'
        '<rect x="0" y="0" width="640" height="340" fill="none"/>'
    ]

    # Cap-Vert (îles)
    cpv_actif = "CPV" in actifs
    cpv_fill = _couleur_rampe_horus(valeurs_par_iso3.get("CPV"), lo, hi) if cpv_actif else "#CBD2DC"
    cpv_title = "CPV — Cap-Vert (actif)" if cpv_actif else "CPV — Cap-Vert (couverture planifiée)"
    parts.append(
        '<g class="horus-carte-planifie">'
        f'<circle cx="16" cy="128" r="3.5" fill="{cpv_fill}" stroke="#0E1A2B" stroke-width="0.9"/>'
        f'<circle cx="24" cy="134" r="3" fill="{cpv_fill}" stroke="#0E1A2B" stroke-width="0.9"/>'
        f'<title>{escape(cpv_title)}</title>'
        '</g>'
    )

    for iso3, nom, pts, centre, capitale in _CARTE_AO_PAYS:
        if iso3 not in actifs:
            parts.append(
                f'<polygon points="{pts}" fill="#E6E9EF" fill-opacity="0.7" '
                f'stroke="#9AA4B2" stroke-width="1" stroke-linejoin="round">'
                f'<title>{escape(iso3)} — {escape(nom)} (couverture planifiée)</title>'
                f'</polygon>'
            )
            continue

        val = valeurs_par_iso3.get(iso3)
        fill = _couleur_rampe_horus(val, lo, hi)
        if val is not None:
            val_txt = f"{val:.2f}" if hi < 20 else f"{val:,.0f}".replace(",", " ")
            label_title = f"{iso3} — {nom} ({capitale}) : {val_txt} {devise}" + (f"/{unite}" if unite else "")
        else:
            val_txt = "—"
            label_title = f"{iso3} — {nom} ({capitale}) : donnée manquante"

        cx, cy = centre
        lien = f"{escape(url_base)}?pays={escape(iso3)}"
        parts.append(
            f'<a href="{lien}" aria-label="{escape(label_title)}">'
            f'<polygon points="{pts}" fill="{fill}" stroke="#0E1A2B" stroke-width="1.6" stroke-linejoin="round" class="horus-carte-actif">'
            f'<title>{escape(label_title)}</title>'
            f'</polygon>'
            f'<text x="{cx}" y="{cy - 2}" text-anchor="middle" fill="#FFFFFF" font-size="11" font-weight="700" '
            f'style="paint-order:stroke;stroke:#0E1A2B;stroke-width:2.5px;">{escape(iso3)}</text>'
            f'<text x="{cx}" y="{cy + 12}" text-anchor="middle" fill="#FFFFFF" font-size="10" font-weight="600" '
            f'style="paint-order:stroke;stroke:#0E1A2B;stroke-width:2px;">{escape(val_txt)}</text>'
            f'</a>'
        )

    parts.append("</svg>")
    return "".join(parts)


def courbe_svg(serie, largeur=640, hauteur=200):
    """Courbe SVG légère (aucun JavaScript). `serie` = [(date, valeur, n)]."""
    if len(serie) < 2:
        return ""
    vals = [v for _, v, _ in serie]
    lo, hi = min(vals), max(vals)
    marge = 14
    ecart = (hi - lo) or 1
    pts = []
    for i, v in enumerate(vals):
        x = marge + i * (largeur - 2 * marge) / (len(vals) - 1)
        y = hauteur - marge - (v - lo) / ecart * (hauteur - 2 * marge)
        pts.append(f"{x:.1f},{y:.1f}")
    return (f'<svg viewBox="0 0 {largeur} {hauteur}" role="img" aria-label="Courbe du prix sur {len(serie)} mois" class="px-courbe">'
            f'<polyline points="{" ".join(pts)}" fill="none" stroke="currentColor" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>'
            f'<circle cx="{pts[-1].split(",")[0]}" cy="{pts[-1].split(",")[1]}" r="5" fill="currentColor"/></svg>')


# ---- P2 / H3 : Baromètre citoyen (multi-pays, photo WebP, confiance, disponibilité) --------

def _filtre_pays_citoyen(qs, pays_iso3):
    """Filtre rétrocompatible : pour GIN (ou None), inclut aussi les relevés historiques sans pays."""
    if not pays_iso3 or pays_iso3.upper() == "GIN":
        return qs.filter(Q(pays__iso3="GIN") | Q(pays__isnull=True))
    return qs.filter(pays__iso3=pays_iso3.upper())


def traiter_photo_citoyen(fichier):
    """Valide et convertit une photo justificative en WebP sans EXIF/GPS (via galerie.traitement)."""
    import secrets

    from django.core.files.base import ContentFile

    from kaloum24_v2.galerie.traitement import PhotoRefusee, normaliser, ouvrir

    donnees = fichier.read()
    try:
        im = ouvrir(donnees)
        webp, _ = normaliser(im)
    except PhotoRefusee as exc:
        raise ValueError(str(exc)) from exc
    return f"horus-cit-{secrets.token_hex(6)}.webp", ContentFile(webp)


def calculer_score_confiance(*, nb_contributeurs, prix, ref, a_photo, age_jours, est_aberrant=False):
    """Score de confiance citoyen borné [0, 100] (indépendance + référence + photo + fraîcheur)."""
    score = min(40, max(0, int(nb_contributeurs)) * 14)
    if not est_aberrant and ref and ref > 0 and prix is not None:
        if ref * Decimal("0.75") <= prix <= ref * Decimal("1.35"):
            score += 25
        elif ref * FACTEUR_ABERRANT_MIN <= prix <= ref * FACTEUR_ABERRANT_MAX:
            score += 10
    if a_photo:
        score += 20
    if age_jours <= 7:
        score += 15
    elif age_jours <= 30:
        score += 10
    else:
        score += 5
    return max(0, min(100, score))


def prix_reference_produit(produit, pays_iso3="GIN"):
    """Prix de référence du même pays/devise pour détecter les valeurs aberrantes."""
    code_pays = (pays_iso3 or "GIN").upper()
    r = resume(produit, pays_iso3=code_pays)
    if r and r["prix"]:
        return Decimal(str(r["prix"]))
    depuis = timezone.localdate() - timedelta(days=90)
    qs = _filtre_pays_citoyen(
        ReleveCitoyen.objects.filter(produit=produit, statut="publie", date_releve__gte=depuis),
        code_pays,
    )
    vals = [float(p) for p in qs.values_list("prix", flat=True)]
    if len(vals) >= SEUIL_RECOUPEMENT:
        return Decimal(str(median(vals)))
    return None


def _cle_contributeur(releve):
    if releve.auteur_id:
        return f"u:{releve.auteur_id}"
    return f"ip:{releve.ip_hash or releve.pk}"


def enregistrer_releve_citoyen(
    *,
    produit,
    prix,
    lieu=None,
    lieu_libre="",
    date_releve=None,
    type_prix="paye",
    etat_produit="standard",
    auteur=None,
    ip_hash="",
    code_suivi="",
    pays=None,
    devise=None,
    unite_saisie="",
    statut_disponibilite="disponible",
    photo_fichier=None,
):
    """Contrôle qualité H3 + normalisation unité + photo WebP sans EXIF + recoupement par pays."""
    from .models import Pays, STATUTS_DISPONIBILITE
    from .normalisation import normaliser_unite

    if prix is None or prix <= 0 or prix > PRIX_MAX_GNF:
        raise ValueError("Indique un prix valide (strictement positif).")

    date_val = date_releve or timezone.localdate()
    aujourd_hui = timezone.localdate()
    if date_val > aujourd_hui or date_val < aujourd_hui - timedelta(days=30):
        raise ValueError("La date du relevé doit se situer dans les 30 derniers jours.")

    codes_dispo = {c for c, _ in STATUTS_DISPONIBILITE}
    if statut_disponibilite not in codes_dispo:
        statut_disponibilite = "disponible"

    pays_obj = pays
    if pays_obj is None and lieu is not None and lieu.pays_id:
        pays_obj = lieu.pays
    if pays_obj is None:
        pays_obj = Pays.objects.filter(iso3="GIN").first()
    pays_iso3 = pays_obj.iso3 if pays_obj else "GIN"
    devise_code = (devise or (pays_obj.devise_defaut if pays_obj else "GNF")).upper()

    # Normalisation éventuelle de l'unité saisie vers l'unité canonique du produit
    prix_brut = Decimal(str(prix)).quantize(Decimal("0.01"))
    unite_clean = (unite_saisie or "").strip()
    if unite_clean and unite_clean.lower() != (produit.unite or "").strip().lower():
        prix_norm, _, _ = normaliser_unite(prix_brut, unite_clean, produit.unite)
    else:
        prix_norm = prix_brut
        unite_clean = ""

    # Traitement optionnel de la photo justificative (WebP sans EXIF/GPS)
    photo_tuple = None
    if photo_fichier is not None:
        photo_tuple = traiter_photo_citoyen(photo_fichier)

    # Détection des répétitions identiques par le même contributeur sur 7 jours (même produit & pays)
    fenetre_rep = timezone.now() - timedelta(days=7)
    rep_qs = _filtre_pays_citoyen(
        ReleveCitoyen.objects.filter(produit=produit, prix=prix_norm, cree_le__gte=fenetre_rep),
        pays_iso3,
    )
    if auteur is not None:
        rep_qs = rep_qs.filter(auteur=auteur)
    elif ip_hash:
        rep_qs = rep_qs.filter(ip_hash=ip_hash)
    else:
        rep_qs = rep_qs.none()
    if rep_qs.exists():
        raise ValueError("Tu as déjà envoyé ce même prix pour ce produit ces 7 derniers jours.")

    statut = "a_confirmer"
    motif = ""
    ref = prix_reference_produit(produit, pays_iso3=pays_iso3)
    if ref and ref > 0:
        if prix_norm < ref * FACTEUR_ABERRANT_MIN or prix_norm > ref * FACTEUR_ABERRANT_MAX:
            statut = "aberrant"
            motif = f"Écart trop fort par rapport à la référence ({int(ref)} {devise_code})."

    if statut == "a_confirmer" and type_prix == "demande":
        motif = "Prix demandé (non payé) : en attente de confirmation."

    age_jours = max(0, (aujourd_hui - date_val).days)
    score_initial = calculer_score_confiance(
        nb_contributeurs=1,
        prix=prix_norm,
        ref=ref,
        a_photo=photo_tuple is not None,
        age_jours=age_jours,
        est_aberrant=(statut == "aberrant"),
    )

    with transaction.atomic():
        releve = ReleveCitoyen(
            produit=produit,
            lieu=lieu,
            lieu_libre=lieu_libre,
            pays=pays_obj,
            devise=devise_code,
            unite_saisie=unite_clean[:30],
            prix_brut=prix_brut,
            date_releve=date_val,
            prix=prix_norm,
            statut_disponibilite=statut_disponibilite,
            score_confiance=score_initial,
            type_prix=type_prix,
            etat_produit=etat_produit,
            statut=statut,
            motif_controle=motif,
            auteur=auteur,
            ip_hash=ip_hash,
            code_suivi=code_suivi or None,
        )
        if photo_tuple is not None:
            nom_photo, contenu_photo = photo_tuple
            releve.photo.save(nom_photo, contenu_photo, save=False)
        releve.save()

        # Recoupement automatique : au moins 3 contributeurs indépendants sur le même (produit, pays).
        if releve.statut == "a_confirmer" and releve.type_prix == "paye":
            depuis = aujourd_hui - timedelta(days=30)
            candidats = list(
                _filtre_pays_citoyen(
                    ReleveCitoyen.objects.filter(
                        produit=produit,
                        type_prix="paye",
                        statut__in=("a_confirmer", "publie"),
                        date_releve__gte=depuis,
                    ),
                    pays_iso3,
                ).only("id", "prix", "statut", "auteur_id", "ip_hash", "photo", "date_releve")
            )
            med_groupe = Decimal(str(median(float(c.prix) for c in candidats)))
            coherents = [
                c for c in candidats
                if med_groupe * FACTEUR_ABERRANT_MIN <= c.prix <= med_groupe * FACTEUR_ABERRANT_MAX
            ]
            contributeurs_distincts = {_cle_contributeur(c) for c in coherents}
            nb_c = len(contributeurs_distincts)
            if nb_c >= SEUIL_RECOUPEMENT:
                for c in coherents:
                    nouv_score = calculer_score_confiance(
                        nb_contributeurs=nb_c,
                        prix=c.prix,
                        ref=ref or med_groupe,
                        a_photo=bool(c.photo),
                        age_jours=max(0, (aujourd_hui - c.date_releve).days),
                    )
                    if c.statut == "a_confirmer":
                        ReleveCitoyen.objects.filter(pk=c.pk).update(
                            statut="publie",
                            motif_controle="Confirmé par recoupement de contributeurs indépendants.",
                            score_confiance=nouv_score,
                        )
                    else:
                        ReleveCitoyen.objects.filter(pk=c.pk).update(score_confiance=nouv_score)
                releve.refresh_from_db(fields=["statut", "motif_controle", "score_confiance"])

    return releve


def resume_citoyen(produit, jours=30, pays_iso3="GIN"):
    """Indicateur citoyen agrégé par pays : médiane, fourchette, effectif, confiance, score."""
    code_pays = (pays_iso3 or "GIN").upper()
    aujourd_hui = timezone.localdate()
    depuis = aujourd_hui - timedelta(days=jours)
    qs_pub = _filtre_pays_citoyen(
        ReleveCitoyen.objects.filter(produit=produit, statut="publie", date_releve__gte=depuis),
        code_pays,
    )
    releves = list(qs_pub.only("id", "prix", "date_releve", "auteur_id", "ip_hash", "devise", "score_confiance"))
    if not releves:
        depuis_90 = aujourd_hui - timedelta(days=90)
        releves = list(
            _filtre_pays_citoyen(
                ReleveCitoyen.objects.filter(produit=produit, statut="publie", date_releve__gte=depuis_90),
                code_pays,
            ).only("id", "prix", "date_releve", "auteur_id", "ip_hash", "devise", "score_confiance")
        )
        fenetre = 90
    else:
        fenetre = jours

    nb_a_confirmer = _filtre_pays_citoyen(
        ReleveCitoyen.objects.filter(
            produit=produit, statut="a_confirmer", date_releve__gte=aujourd_hui - timedelta(days=30)
        ),
        code_pays,
    ).count()

    if not releves:
        return {"nb_releves": 0, "nb_a_confirmer": nb_a_confirmer} if nb_a_confirmer else None

    valeurs = [float(r.prix) for r in releves]
    nb_contrib = len({_cle_contributeur(r) for r in releves})
    n = len(valeurs)
    if n >= 6 and nb_contrib >= 3:
        confiance, lib_confiance = "elevee", "Confiance élevée"
    elif n >= 3 and nb_contrib >= 2:
        confiance, lib_confiance = "moyenne", "Confiance moyenne"
    else:
        confiance, lib_confiance = "faible", "Faible confiance"

    score_moy = round(sum(r.score_confiance for r in releves) / n)
    return {
        "prix": median(valeurs),
        "min": min(valeurs),
        "max": max(valeurs),
        "devise": releves[0].devise or "GNF",
        "score_confiance": score_moy,
        "nb_releves": n,
        "nb_contributeurs": nb_contrib,
        "date": max(r.date_releve for r in releves),
        "fenetre_jours": fenetre,
        "confiance": confiance,
        "libelle_confiance": lib_confiance,
        "nb_a_confirmer": nb_a_confirmer,
    }


def par_marche_citoyen(produit, jours=90, pays_iso3="GIN"):
    """Médiane citoyenne agrégée par marché / commune pour un pays donné."""
    depuis = timezone.localdate() - timedelta(days=jours)
    qs = _filtre_pays_citoyen(
        ReleveCitoyen.objects.filter(produit=produit, statut="publie", date_releve__gte=depuis),
        pays_iso3,
    ).select_related("lieu")
    groupes = {}
    for r in qs:
        nom = r.nom_lieu
        groupes.setdefault(nom, []).append(float(r.prix))
    lignes = [
        {"lieu": nom, "prix": median(vals), "nb": len(vals)}
        for nom, vals in groupes.items()
    ]
    lignes.sort(key=lambda x: x["prix"])
    return lignes


def resume_disponibilite(produit, pays_iso3="GIN", jours=14):
    """Agrège les signalements de disponibilité avec garde-fou strict : local != national."""
    code_pays = (pays_iso3 or "GIN").upper()
    aujourd_hui = timezone.localdate()
    depuis = aujourd_hui - timedelta(days=jours)
    depuis_tension = aujourd_hui - timedelta(days=7)

    qs = (
        _filtre_pays_citoyen(
            ReleveCitoyen.objects.filter(produit=produit, date_releve__gte=depuis)
            .exclude(statut__in=("rejete", "aberrant"))
            .exclude(statut_disponibilite="non_verifie"),
            code_pays,
        )
        .select_related("lieu")
    )
    observations = list(qs)
    if not observations:
        return {
            "statut_global": "non_verifie",
            "portee": "aucune",
            "nb_observations": 0,
            "zones": [],
            "zones_en_tension": [],
            "avertissement_portee": "",
        }

    groupes = {}
    for r in observations:
        cle_zone = r.nom_lieu.strip().lower()
        z = groupes.setdefault(cle_zone, {
            "zone": r.nom_lieu,
            "nb_total": 0,
            "nb_rupture": 0,
            "nb_limitee": 0,
            "nb_disponible": 0,
            "contrib_tension": set(),
        })
        z["nb_total"] += 1
        if r.statut_disponibilite == "rupture":
            z["nb_rupture"] += 1
            if r.date_releve >= depuis_tension:
                z["contrib_tension"].add(_cle_contributeur(r))
        elif r.statut_disponibilite == "limitee":
            z["nb_limitee"] += 1
            if r.date_releve >= depuis_tension:
                z["contrib_tension"].add(_cle_contributeur(r))
        elif r.statut_disponibilite == "disponible":
            z["nb_disponible"] += 1

    zones = []
    zones_en_tension = []
    for z in groupes.values():
        nb_ct = len(z["contrib_tension"])
        en_tension = nb_ct >= SEUIL_RECOUPEMENT
        if en_tension:
            statut_z = "rupture" if z["nb_rupture"] >= z["nb_limitee"] else "limitee"
        elif z["nb_rupture"] or z["nb_limitee"]:
            statut_z = "a_verifier"
        else:
            statut_z = "disponible"
        entree = {
            "zone": z["zone"],
            "nb_total": z["nb_total"],
            "nb_rupture": z["nb_rupture"],
            "nb_limitee": z["nb_limitee"],
            "nb_disponible": z["nb_disponible"],
            "nb_contributeurs_tension": nb_ct,
            "en_tension": en_tension,
            "statut": statut_z,
        }
        zones.append(entree)
        if en_tension:
            zones_en_tension.append(entree)

    zones.sort(key=lambda x: (not x["en_tension"], -x["nb_contributeurs_tension"], x["zone"]))

    avertissement = ""
    if len(zones_en_tension) >= 3:
        portee = "nationale"
        nb_z_rupture = sum(1 for z in zones_en_tension if z["statut"] == "rupture")
        statut_global = "rupture" if nb_z_rupture >= 2 else "limitee"
    elif len(zones_en_tension) >= 1:
        portee = "locale"
        statut_global = zones_en_tension[0]["statut"]
        avertissement = (
            "Observation locale : une tension signalée sur 1 ou 2 marchés ne constitue pas "
            "une conclusion nationale."
        )
    else:
        portee = "locale"
        statut_global = "disponible"

    return {
        "statut_global": statut_global,
        "portee": portee,
        "nb_observations": len(observations),
        "zones": zones,
        "zones_en_tension": zones_en_tension,
        "avertissement_portee": avertissement,
    }


# ---- P3 : Données ouvertes (CSV/JSON) & brouillon « Panier de la ménagère » ----------------

ATTRIBUTION_OUVERTE = (
    "Kaloum24 — Baromètre des prix (sources : Programme alimentaire mondial via HDX, CC BY-IGO, "
    "et relevés citoyens agrégés par marché/commune). Indicateurs non contractuels."
)


def donnees_ouvertes(produit_id=None, pays_iso3=None, niveau_prix="detail"):
    """Construit le jeu de données ouvertes agrégé (aucune donnée personnelle ni commerçant)."""
    from .models import Produit

    niveau = niveau_prix if niveau_prix in ("detail", "gros", "international") else "detail"
    code_pays = "WLD" if niveau == "international" else (pays_iso3.upper() if pays_iso3 else "GIN")

    qs = Produit.objects.all()
    if produit_id is not None:
        qs = qs.filter(pk=produit_id)

    lignes = []
    for p in qs:
        r = resume(p, pays_iso3=code_pays, niveau_prix=niveau)
        if r:
            obs_last = _filtre_pays_obs(
                Observation.objects.filter(produit=p, niveau_prix=niveau, date=r["date"]),
                code_pays,
            ).first()
            devise = obs_last.devise if obs_last else ("USD" if code_pays == "WLD" else "GNF")
            src_txt = obs_last.source if obs_last else "Programme alimentaire mondial (PAM), via HDX — CC BY-IGO"
            for mois_d, val, nb in r["serie"]:
                val_r = round(float(val), 2)
                lignes.append({
                    "produit_id": p.pk,
                    "produit": p.nom,
                    "unite": p.unite,
                    "type_source": "officiel_pam",
                    "periode": mois_d.isoformat(),
                    "prix_median_gnf": val_r if devise == "GNF" else None,
                    "prix_min_gnf": None,
                    "prix_max_gnf": None,
                    "nb_releves": nb,
                    "confiance": "officiel",
                    "source": src_txt,
                    "pays": code_pays,
                    "devise": devise,
                    "niveau_prix": niveau,
                    "prix_median": val_r,
                })
        if code_pays == "GIN" and niveau == "detail":
            cit = resume_citoyen(p)
            if cit and cit.get("nb_releves"):
                val_c = round(float(cit["prix"]), 2)
                lignes.append({
                    "produit_id": p.pk,
                    "produit": p.nom,
                    "unite": p.unite,
                    "type_source": "citoyen_recoupe",
                    "periode": cit["date"].isoformat(),
                    "prix_median_gnf": val_c,
                    "prix_min_gnf": round(float(cit["min"]), 2),
                    "prix_max_gnf": round(float(cit["max"]), 2),
                    "nb_releves": cit["nb_releves"],
                    "confiance": cit["confiance"],
                    "source": "Relevés citoyens Kaloum24 (agrégés par marché/commune)",
                    "pays": "GIN",
                    "devise": "GNF",
                    "niveau_prix": "detail",
                    "prix_median": val_c,
                })
    return lignes


def construire_brouillon_panier():
    """Construit les champs factuels d'un brouillon « Panier de la ménagère » (toujours relu par un humain)."""
    from .models import Produit

    aujourd_hui = timezone.localdate()
    officiels = []
    citoyens = []
    for p in Produit.objects.all():
        r = resume(p)
        if r:
            officiels.append((p, r))
        cit = resume_citoyen(p)
        if cit and cit.get("nb_releves"):
            citoyens.append((p, cit))

    if not officiels and not citoyens:
        raise ValueError("Aucune donnée de prix disponible pour générer le brouillon du Panier de la ménagère.")

    titre = f"Panier de la ménagère — point des prix au {aujourd_hui:%d/%m/%Y}"
    intro = (
        f"Synthèse factuelle des derniers prix relevés sur les marchés guinéens au {aujourd_hui:%d/%m/%Y} "
        "(données PAM et relevés citoyens recoupés). Brouillon généré automatiquement à relire et enrichir avant publication."
    )

    blocs = []
    if officiels:
        blocs.append({"type": "subheading", "text": "Tendances des denrées suivies (données PAM)"})
        lignes_txt = []
        for p, r in officiels[:12]:
            var = ""
            if r["v12"] is not None:
                signe = "+" if r["v12"] > 0 else ""
                var = f" ({signe}{r['v12']} % sur un an)"
            elif r["v1"] is not None:
                signe = "+" if r["v1"] > 0 else ""
                var = f" ({signe}{r['v1']} % sur un mois)"
            lignes_txt.append(
                f"• {p.nom} : {int(round(r['prix']))} GNF / {p.unite} "
                f"(médiane de {r['marches']} marché(s), {r['date']:%m/%Y}){var}."
            )
        blocs.append({"type": "paragraph", "text": "\n".join(lignes_txt)})

        # Insérer jusqu'à 3 blocs graphiques pour les produits qui disposent d'une courbe
        nb_graph = 0
        for p, r in officiels:
            if len(r["serie"]) >= 2:
                blocs.append({
                    "type": "price_chart",
                    "produit_id": p.pk,
                    "titre": f"Évolution du prix — {p.nom}",
                    "nb_mois": 12,
                })
                nb_graph += 1
                if nb_graph >= 3:
                    break

    if citoyens:
        blocs.append({"type": "subheading", "text": "Prix constatés sur le terrain (baromètre citoyen)"})
        lignes_cit = []
        for p, cit in citoyens[:12]:
            lignes_cit.append(
                f"• {p.nom} : médiane citoyenne à {int(round(cit['prix']))} GNF / {p.unite} "
                f"(fourchette {int(round(cit['min']))} – {int(round(cit['max']))} GNF, "
                f"{cit['nb_releves']} relevé(s), {cit['libelle_confiance'].lower()})."
            )
        blocs.append({"type": "paragraph", "text": "\n".join(lignes_cit)})

    blocs.append({
        "type": "box",
        "title": "Méthode et avertissement",
        "text": (
            "Chaque chiffre correspond à une médiane (jamais une moyenne). "
            "Les relevés citoyens sont agrégés par marché ou commune sans nommer de commerçant. "
            "Ces données sont indicatives et non contractuelles."
        ),
    })

    sources = (
        "Programme alimentaire mondial (PAM), jeu de données « Guinea – Food Prices » via HDX (CC BY-IGO)\n"
        "Baromètre citoyen des prix Kaloum24 (relevés recoupés et agrégés)"
    )
    return {
        "titre": titre,
        "introduction": intro,
        "blocs": blocs,
        "sources_brut": sources,
        "etiquettes": "prix, panier de la ménagère, économie, marchés",
        "dateline": "Conakry",
    }
