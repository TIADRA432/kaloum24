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
        cit = resume_citoyen(p) if (code_pays == "GIN" and niveau == "detail") else None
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
    # 11 pays d'extension (fond neutre, couverture planifiée)
    ("MRT", "Mauritanie", False, "42,18 242,18 246,162 118,162 46,154", None, ""),
    ("GMB", "Gambie", False, "34,193 80,193 80,201 34,201", None, ""),
    ("GNB", "Guinée-Bissau", False, "40,213 94,213 94,232 50,236", None, ""),
    ("BFA", "Burkina Faso", False, "232,202 278,198 348,184 372,216 332,240 232,240", None, ""),
    ("LBR", "Liberia", False, "126,288 152,274 196,280 196,318 150,305", None, ""),
    ("GHA", "Ghana", False, "285,240 348,240 352,306 290,310", None, ""),
    ("TGO", "Togo", False, "348,240 366,240 366,304 352,306", None, ""),
    ("BEN", "Bénin", False, "366,232 398,225 396,302 366,304", None, ""),
    ("NER", "Niger", False, "348,184 360,92 485,62 590,118 570,192 442,200 372,216", None, ""),
    ("NGA", "Nigeria", False, "398,225 442,200 570,192 592,235 545,305 465,318 396,302", None, ""),
    # 5 pays pilotes actifs (couleurs data + capitales)
    ("SEN", "Sénégal", True, "28,168 128,158 136,210 42,212 28,186", (82, 184), "Dakar"),
    ("MLI", "Mali", True, "128,158 245,158 245,42 360,92 402,155 355,205 278,200 220,232 175,230 136,210", (245, 165), "Bamako"),
    ("GIN", "Guinée", True, "62,232 95,214 175,216 200,248 198,278 152,272 115,256 72,250", (134, 242), "Conakry"),
    ("SLE", "Sierra Leone", True, "95,252 145,254 152,274 126,288 100,270", (124, 268), "Freetown"),
    ("CIV", "Côte d'Ivoire", True, "198,242 285,240 290,310 250,320 196,318 196,278", (243, 282), "Abidjan"),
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


def carte_afrique_ouest_svg(valeurs_par_iso3, devise="", unite="", url_base="/prix/"):
    """Carte SVG légère Afrique de l'Ouest : 5 pays pilotes actifs + 11 extensions planifiées."""
    vals = [v for v in valeurs_par_iso3.values() if v is not None]
    lo = min(vals) if vals else 0
    hi = max(vals) if vals else 0

    parts = [
        '<svg viewBox="0 0 640 340" role="img" '
        'aria-label="Carte schématique des prix en Afrique de l\'Ouest" class="horus-carte-svg">'
        '<rect x="0" y="0" width="640" height="340" fill="none"/>'
    ]

    # Cap-Vert (îles)
    parts.append(
        '<g class="horus-carte-planifie">'
        '<circle cx="16" cy="128" r="3" fill="#CBD2DC" stroke="#8C97A8" stroke-width="0.8"/>'
        '<circle cx="24" cy="134" r="2.5" fill="#CBD2DC" stroke="#8C97A8" stroke-width="0.8"/>'
        '<title>CPV — Cap-Vert (couverture planifiée)</title>'
        '</g>'
    )

    for iso3, nom, actif, pts, centre, capitale in _CARTE_AO_PAYS:
        if not actif:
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


# ---- P2 : Baromètre citoyen (contrôle qualité, recoupement, confiance) ---------------------

def prix_reference_produit(produit):
    """Prix de référence pour détecter les valeurs aberrantes (médiane PAM, sinon médiane citoyenne publiée)."""
    r = resume(produit)
    if r and r["prix"]:
        return Decimal(str(r["prix"]))
    depuis = timezone.localdate() - timedelta(days=90)
    vals = [
        float(p)
        for p in ReleveCitoyen.objects.filter(
            produit=produit, statut="publie", date_releve__gte=depuis
        ).values_list("prix", flat=True)
    ]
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
):
    """Contrôle qualité (§6) + enregistrement + recoupement automatique à partir de 3 contributeurs distincts."""
    if prix is None or prix <= 0 or prix > PRIX_MAX_GNF:
        raise ValueError("Indique un prix valide en GNF (strictement positif).")

    date_val = date_releve or timezone.localdate()
    aujourd_hui = timezone.localdate()
    if date_val > aujourd_hui or date_val < aujourd_hui - timedelta(days=30):
        raise ValueError("La date du relevé doit se situer dans les 30 derniers jours.")

    # Détection des répétitions identiques par le même contributeur sur 7 jours (§6.3).
    fenetre_rep = timezone.now() - timedelta(days=7)
    rep_qs = ReleveCitoyen.objects.filter(produit=produit, prix=prix, cree_le__gte=fenetre_rep)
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
    ref = prix_reference_produit(produit)
    if ref and ref > 0:
        if prix < ref * FACTEUR_ABERRANT_MIN or prix > ref * FACTEUR_ABERRANT_MAX:
            statut = "aberrant"
            motif = f"Écart trop fort par rapport à la référence ({int(ref)} GNF)."

    if statut == "a_confirmer" and type_prix == "demande":
        motif = "Prix demandé (non payé) : en attente de confirmation."

    with transaction.atomic():
        releve = ReleveCitoyen.objects.create(
            produit=produit,
            lieu=lieu,
            lieu_libre=lieu_libre,
            date_releve=date_val,
            prix=prix,
            type_prix=type_prix,
            etat_produit=etat_produit,
            statut=statut,
            motif_controle=motif,
            auteur=auteur,
            ip_hash=ip_hash,
            code_suivi=code_suivi or None,
        )

        # Recoupement automatique : au moins 3 contributeurs indépendants sur 30 jours avec prix payés cohérents.
        if releve.statut == "a_confirmer" and releve.type_prix == "paye":
            depuis = aujourd_hui - timedelta(days=30)
            candidats = list(
                ReleveCitoyen.objects.filter(
                    produit=produit,
                    type_prix="paye",
                    statut__in=("a_confirmer", "publie"),
                    date_releve__gte=depuis,
                ).only("id", "prix", "statut", "auteur_id", "ip_hash")
            )
            med_groupe = Decimal(str(median(float(c.prix) for c in candidats)))
            coherents = [
                c for c in candidats
                if med_groupe * FACTEUR_ABERRANT_MIN <= c.prix <= med_groupe * FACTEUR_ABERRANT_MAX
            ]
            contributeurs_distincts = {_cle_contributeur(c) for c in coherents}
            if len(contributeurs_distincts) >= SEUIL_RECOUPEMENT:
                ids_a_publier = [c.pk for c in coherents if c.statut == "a_confirmer"]
                if ids_a_publier:
                    ReleveCitoyen.objects.filter(pk__in=ids_a_publier).update(
                        statut="publie",
                        motif_controle="Confirmé par recoupement de contributeurs indépendants.",
                    )
                    releve.refresh_from_db(fields=["statut", "motif_controle"])

    return releve


def resume_citoyen(produit, jours=30):
    """Indicateur citoyen agrégé : médiane, fourchette, effectif, confiance (jamais de moyenne)."""
    aujourd_hui = timezone.localdate()
    depuis = aujourd_hui - timedelta(days=jours)
    qs_pub = ReleveCitoyen.objects.filter(produit=produit, statut="publie", date_releve__gte=depuis)
    releves = list(qs_pub.only("id", "prix", "date_releve", "auteur_id", "ip_hash"))
    if not releves:
        # Repli sur 90 jours si aucun relevé dans les 30 derniers jours
        depuis_90 = aujourd_hui - timedelta(days=90)
        releves = list(
            ReleveCitoyen.objects.filter(produit=produit, statut="publie", date_releve__gte=depuis_90)
            .only("id", "prix", "date_releve", "auteur_id", "ip_hash")
        )
        fenetre = 90
    else:
        fenetre = jours

    nb_a_confirmer = ReleveCitoyen.objects.filter(
        produit=produit, statut="a_confirmer", date_releve__gte=aujourd_hui - timedelta(days=30)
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

    return {
        "prix": median(valeurs),
        "min": min(valeurs),
        "max": max(valeurs),
        "nb_releves": n,
        "nb_contributeurs": nb_contrib,
        "date": max(r.date_releve for r in releves),
        "fenetre_jours": fenetre,
        "confiance": confiance,
        "libelle_confiance": lib_confiance,
        "nb_a_confirmer": nb_a_confirmer,
    }


def par_marche_citoyen(produit, jours=90):
    """Médiane citoyenne agrégée par marché / commune (jamais par commerçant)."""
    depuis = timezone.localdate() - timedelta(days=jours)
    qs = (
        ReleveCitoyen.objects.filter(produit=produit, statut="publie", date_releve__gte=depuis)
        .select_related("lieu")
    )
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
