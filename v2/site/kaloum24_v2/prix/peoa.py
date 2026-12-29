"""Moteur HORUS H4 — Calcul PEOA-S / PEOA-N & Détection d'alertes de marché.

Règles non négociables :
- Complétude < 80 % : non classé (`cout_local = None`, statut `"insuffisant"`).
- Report borné strictement à 2 mois maximum, toujours tracé (`reporte=True`, `mois_obs`).
- Aucun SMIG inventé : `ratio_smig_pct` calculé uniquement si `pays.smig_mensuel_local` est renseigné.
- Alertes : séparation explicite `faits_mesures` / `facteurs_verifies` / `hypotheses`.
"""
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from statistics import median

from django.utils import timezone

from . import services
from .models import (
    AlerteMarche,
    CompositionPanierPEOA,
    IndicePEOA,
    Observation,
    Pays,
    Produit,
    TauxChange,
)
from .normalisation import convertir_historique

# Panier standardisé régional (PEOA-S) — ménage de référence 5 personnes / mois.
COMPOSITION_PEOA_STANDARD = [
    ("Rice (imported)", Decimal("35"), "kg", 1),
    ("Rice (local)", Decimal("15"), "kg", 2),
    ("Oil (vegetable)", Decimal("5"), "litre", 3),
    ("Sugar", Decimal("5"), "kg", 4),
    ("Onions (imported)", Decimal("6"), "kg", 5),
    ("Tomatoes", Decimal("5"), "kg", 6),
    ("Beans (niebe, white)", Decimal("5"), "kg", 7),
    ("Meat (beef)", Decimal("3"), "kg", 8),
    ("Fish", Decimal("4"), "kg", 9),
    ("Salt", Decimal("1"), "kg", 10),
]

# Paniers nationaux représentatifs (PEOA-N) — adaptations aux habitudes alimentaires locales.
COMPOSITION_PEOA_NATIONAL = {
    "GIN": [
        ("Rice (imported)", Decimal("30"), "kg", 1),
        ("Rice (local)", Decimal("20"), "kg", 2),
        ("Oil (palm)", Decimal("4"), "litre", 3),
        ("Oil (vegetable)", Decimal("3"), "litre", 4),
        ("Fonio", Decimal("3"), "kg", 5),
        ("Cassava meal (gari)", Decimal("5"), "kg", 6),
        ("Fish", Decimal("6"), "kg", 7),
        ("Onions (imported)", Decimal("5"), "kg", 8),
        ("Sugar", Decimal("4"), "kg", 9),
        ("Salt", Decimal("1"), "kg", 10),
    ],
    "SEN": [
        ("Rice (imported)", Decimal("35"), "kg", 1),
        ("Millet", Decimal("10"), "kg", 2),
        ("Oil (vegetable)", Decimal("5"), "litre", 3),
        ("Groundnuts (shelled)", Decimal("4"), "kg", 4),
        ("Fish", Decimal("7"), "kg", 5),
        ("Onions", Decimal("6"), "kg", 6),
        ("Tomatoes", Decimal("4"), "kg", 7),
        ("Sugar", Decimal("5"), "kg", 8),
        ("Salt", Decimal("1"), "kg", 9),
    ],
    "MLI": [
        ("Rice (local)", Decimal("25"), "kg", 1),
        ("Millet", Decimal("15"), "kg", 2),
        ("Sorghum", Decimal("10"), "kg", 3),
        ("Maize", Decimal("8"), "kg", 4),
        ("Beans (niebe)", Decimal("5"), "kg", 5),
        ("Oil (vegetable)", Decimal("4"), "litre", 6),
        ("Meat (beef)", Decimal("5"), "kg", 7),
        ("Sugar", Decimal("5"), "kg", 8),
        ("Salt", Decimal("1"), "kg", 9),
    ],
    "CIV": [
        ("Rice (imported)", Decimal("30"), "kg", 1),
        ("Cassava meal (gari)", Decimal("8"), "kg", 2),
        ("Oil (palm)", Decimal("5"), "litre", 3),
        ("Fish", Decimal("6"), "kg", 4),
        ("Tomatoes", Decimal("5"), "kg", 5),
        ("Onions", Decimal("5"), "kg", 6),
        ("Sugar", Decimal("4"), "kg", 7),
        ("Salt", Decimal("1"), "kg", 8),
    ],
    "SLE": [
        ("Rice (imported)", Decimal("35"), "kg", 1),
        ("Rice (local)", Decimal("15"), "kg", 2),
        ("Cassava meal (gari)", Decimal("6"), "kg", 3),
        ("Oil (palm)", Decimal("5"), "litre", 4),
        ("Fish", Decimal("6"), "kg", 5),
        ("Onions", Decimal("4"), "kg", 6),
        ("Sugar", Decimal("4"), "kg", 7),
        ("Salt", Decimal("1"), "kg", 8),
    ],
}

SEUIL_COMPLETUDE_MIN = 80
REPORT_MAX_MOIS = 2
SEUIL_VARIATION_PCT = 12.0
SEUIL_ZSCORE_MAD = 2.5
SEUIL_RATIO_ECART_PAYS = 1.45
SEUIL_CHOC_CHANGE_PCT = 5.0


def _moins_mois(d, n):
    a, m = divmod(d.year * 12 + d.month - 1 - n, 12)
    return date(a, m + 1, 1)


def initialiser_compositions_peoa():
    """Crée de façon idempotente les postes PEOA-S et PEOA-N pour les produits présents en base."""
    crees = 0
    for code, qte, unite, ordre in COMPOSITION_PEOA_STANDARD:
        prod = Produit.objects.filter(code=code).first()
        if not prod:
            continue
        _, c = CompositionPanierPEOA.objects.get_or_create(
            type_panier="standard",
            pays=None,
            produit=prod,
            defaults={"quantite_mensuelle": qte, "unite": unite, "ordre": ordre, "actif": True},
        )
        crees += int(c)

    for iso3, postes in COMPOSITION_PEOA_NATIONAL.items():
        pays = Pays.objects.filter(iso3=iso3).first()
        if not pays:
            continue
        for code, qte, unite, ordre in postes:
            prod = Produit.objects.filter(code=code).first()
            if not prod:
                continue
            _, c = CompositionPanierPEOA.objects.get_or_create(
                type_panier="national",
                pays=pays,
                produit=prod,
                defaults={"quantite_mensuelle": qte, "unite": unite, "ordre": ordre, "actif": True},
            )
            crees += int(c)
    return crees


def _mediane_mois_detail(produit, pays_iso3, mois_cible):
    qs = services._filtre_pays_obs(
        Observation.objects.filter(produit=produit, niveau_prix="detail", date=mois_cible),
        pays_iso3,
    )
    vals = [Decimal(str(p)) for p in qs.values_list("prix", flat=True)]
    if not vals:
        return None, 0
    return Decimal(str(median(float(v) for v in vals))).quantize(Decimal("0.01")), len(vals)


def calculer_peoa_pays(pays, mois, type_panier="standard"):
    """Calcule et enregistre `IndicePEOA` pour un pays, un mois et un type de panier."""
    mois_ref = mois.replace(day=1)
    if type_panier == "standard":
        postes = list(
            CompositionPanierPEOA.objects.filter(type_panier="standard", pays__isnull=True, actif=True)
            .select_related("produit")
            .order_by("ordre")
        )
    else:
        postes = list(
            CompositionPanierPEOA.objects.filter(type_panier="national", pays=pays, actif=True)
            .select_related("produit")
            .order_by("ordre")
        )

    if not postes:
        return None

    nb_total = len(postes)
    nb_act = 0
    nb_rep = 0
    cout_local = Decimal("0")
    details = []

    for poste in postes:
        prix_u, nb_m = _mediane_mois_detail(poste.produit, pays.iso3, mois_ref)
        mois_obs = mois_ref
        reporte = False
        if prix_u is None:
            for decalage in range(1, REPORT_MAX_MOIS + 1):
                m_alt = _moins_mois(mois_ref, decalage)
                p_alt, nb_alt = _mediane_mois_detail(poste.produit, pays.iso3, m_alt)
                if p_alt is not None:
                    prix_u, nb_m, mois_obs, reporte = p_alt, nb_alt, m_alt, True
                    break

        if prix_u is None:
            details.append({
                "produit_id": poste.produit_id,
                "produit": poste.produit.nom,
                "quantite": float(poste.quantite_mensuelle),
                "unite": poste.unite,
                "prix_unitaire": None,
                "sous_total": None,
                "mois_obs": None,
                "nb_marches": 0,
                "reporte": False,
                "manquant": True,
            })
            continue

        sous_total = (prix_u * poste.quantite_mensuelle).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        cout_local += sous_total
        if reporte:
            nb_rep += 1
        else:
            nb_act += 1
        details.append({
            "produit_id": poste.produit_id,
            "produit": poste.produit.nom,
            "quantite": float(poste.quantite_mensuelle),
            "unite": poste.unite,
            "prix_unitaire": float(prix_u),
            "sous_total": float(sous_total),
            "mois_obs": mois_obs.isoformat(),
            "nb_marches": nb_m,
            "reporte": reporte,
            "manquant": False,
        })

    completude_pct = round(100 * (nb_act + nb_rep) / nb_total)
    defaults = {
        "devise": pays.devise_defaut,
        "completude_pct": completude_pct,
        "nb_postes_total": nb_total,
        "nb_postes_actualises": nb_act,
        "nb_postes_reportes": nb_rep,
        "detail_json": details,
        "cout_local": None,
        "cout_usd": None,
        "cout_xof": None,
        "indice_base_100": None,
        "variation_1m_pct": None,
        "variation_12m_pct": None,
        "ratio_smig_pct": None,
    }

    if completude_pct < SEUIL_COMPLETUDE_MIN:
        defaults["statut_completude"] = "insuffisant"
    else:
        defaults["statut_completude"] = "complet" if nb_act == nb_total else "partiel"
        cout_q = cout_local.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        defaults["cout_local"] = cout_q

        conv_usd = convertir_historique(cout_q, pays.devise_defaut, "USD", mois_ref)
        conv_xof = convertir_historique(cout_q, pays.devise_defaut, "XOF", mois_ref)
        defaults["cout_usd"] = conv_usd[0] if conv_usd else None
        defaults["cout_xof"] = conv_xof[0] if conv_xof else None

        # Base 100 : premier IndicePEOA valide chronologique pour ce (type_panier, pays)
        premier = (
            IndicePEOA.objects.filter(type_panier=type_panier, pays=pays, cout_local__isnull=False)
            .exclude(mois=mois_ref)
            .order_by("mois")
            .first()
        )
        if premier and premier.mois < mois_ref and premier.cout_local > 0:
            defaults["indice_base_100"] = (cout_q / premier.cout_local * Decimal("100")).quantize(Decimal("0.01"))
        else:
            defaults["indice_base_100"] = Decimal("100.00")

        for champ, dec in (("variation_1m_pct", 1), ("variation_12m_pct", 12)):
            ref_idx = IndicePEOA.objects.filter(
                type_panier=type_panier,
                pays=pays,
                mois=_moins_mois(mois_ref, dec),
                cout_local__isnull=False,
            ).first()
            if ref_idx and ref_idx.cout_local > 0:
                var = ((cout_q - ref_idx.cout_local) / ref_idx.cout_local * Decimal("100")).quantize(Decimal("0.01"))
                defaults[champ] = var

        if pays.smig_mensuel_local and pays.smig_mensuel_local > 0:
            defaults["ratio_smig_pct"] = (
                cout_q / pays.smig_mensuel_local * Decimal("100")
            ).quantize(Decimal("0.01"))

    obj, _ = IndicePEOA.objects.update_or_create(
        type_panier=type_panier,
        pays=pays,
        mois=mois_ref,
        defaults=defaults,
    )
    return obj


def _creer_alerte_si_nouvelle(*, cle_dedup, statut_initial, **champs):
    _, cree = AlerteMarche.objects.get_or_create(
        cle_dedup=cle_dedup[:120],
        defaults={"statut": statut_initial, **champs},
    )
    return 1 if cree else 0


def detecter_alertes(date_ref=None, publier_auto=False):
    """Détecte de façon idempotente les alertes économiques HORUS (4 règles objectives)."""
    ref_date = date_ref or timezone.localdate()
    statut_init = "publiee" if publier_auto else "detectee"
    nb_nouvelles = 0

    pays_actifs = list(Pays.objects.filter(actif=True).exclude(iso3="WLD"))
    produits_detail = list(Produit.objects.exclude(niveau_defaut="international"))

    # Règle 1 : Hausse / baisse inhabituelle (|ΔM| >= 12 % ou z-score robuste MAD >= 2.5, n >= 3 marchés)
    for pays in pays_actifs:
        for prod in produits_detail:
            r = services.resume(prod, pays_iso3=pays.iso3, niveau_prix="detail")
            if not r or r["marches"] < 3:
                continue
            v1 = r["v1"]
            zscore = None
            serie_12 = [v for _, v, _ in r["serie"][-12:]]
            if len(serie_12) >= 4:
                med = median(serie_12)
                mad = median([abs(x - med) for x in serie_12])
                if mad > 0:
                    zscore = round((r["prix"] - med) / (1.4826 * mad), 2)

            declenche_v1 = v1 is not None and abs(v1) >= SEUIL_VARIATION_PCT
            declenche_z = zscore is not None and abs(zscore) >= SEUIL_ZSCORE_MAD
            if not (declenche_v1 or declenche_z):
                continue

            est_hausse = (v1 if declenche_v1 else zscore) > 0
            type_a = "hausse" if est_hausse else "baisse"
            sev = "elevee" if (v1 is not None and abs(v1) >= 20) else "moderee"
            sens_lbl = "Hausse" if est_hausse else "Baisse"
            var_txt = f"{'+' if (v1 or 0) > 0 else ''}{v1} % sur 1 mois" if v1 is not None else f"z-score MAD = {zscore}"
            nb_nouvelles += _creer_alerte_si_nouvelle(
                cle_dedup=f"{type_a}:{pays.iso3}:{prod.pk}:{r['date'].isoformat()}",
                statut_initial=statut_init,
                type_alerte=type_a,
                severite=sev,
                pays=pays,
                produit=prod,
                date_reference=r["date"],
                titre=f"{sens_lbl} inhabituelle : {prod.nom} ({pays.nom})",
                faits_mesures=(
                    f"Médiane nationale de détail à {r['prix']:.0f} {pays.devise_defaut}/{prod.unite} "
                    f"sur {r['marches']} marchés en {r['date']:%m/%Y} ({var_txt})."
                ),
                facteurs_verifies="À compléter par vérification des arrêtés officiels, cours mondiaux et change.",
                hypotheses=(
                    "Hypothèse analytique : tension saisonnière, variation du coût logistique/carburant "
                    "ou effet de change sur un produit importé."
                ),
                metrique_json={"prix": r["prix"], "v1": v1, "zscore_mad": zscore, "marches": r["marches"]},
            )

    # Règle 2 : Écart anormal inter-pays (ratio max/min >= 1.45, dates non décalées <= 60 j)
    for prod in produits_detail:
        cmp_res = services.comparer_pays(prod, devise_cible="USD", niveau_prix="detail")
        if cmp_res["alerte_dates_decalees"]:
            continue
        valides = [l for l in cmp_res["lignes"] if l["prix_converti"] and l["prix_converti"] > 0]
        if len(valides) < 2:
            continue
        lo, hi = valides[0], valides[-1]
        ratio = hi["prix_converti"] / lo["prix_converti"]
        if ratio >= SEUIL_RATIO_ECART_PAYS:
            nb_nouvelles += _creer_alerte_si_nouvelle(
                cle_dedup=f"ecart:{prod.pk}:{hi['pays']}:{lo['pays']}:{hi['date_reference'].isoformat()}",
                statut_initial=statut_init,
                type_alerte="ecart_pays",
                severite="moderee",
                produit=prod,
                date_reference=hi["date_reference"],
                titre=f"Écart régional {ratio:.2f}× sur {prod.nom} ({lo['pays']} vs {hi['pays']})",
                faits_mesures=(
                    f"{lo['nom_pays']} : {lo['prix_converti']:.2f} USD/{prod.unite} ({lo['date_reference']:%m/%Y}) ; "
                    f"{hi['nom_pays']} : {hi['prix_converti']:.2f} USD/{prod.unite} ({hi['date_reference']:%m/%Y})."
                ),
                facteurs_verifies="Comparaison effectuée à taux historiques (dates écartées de ≤ 60 jours).",
                hypotheses=(
                    "Hypothèse analytique : différences de fiscalité douanière, subventions/prix plafonnés, "
                    "coûts portuaires ou enclavement logistique."
                ),
                metrique_json={"ratio": round(ratio, 2), "min_pays": lo["pays"], "max_pays": hi["pays"]},
            )

    # Règle 3 : Tension / rupture locale ou nationale (issue du Baromètre H3)
    for pays in pays_actifs:
        for prod in produits_detail:
            disp = services.resume_disponibilite(prod, pays_iso3=pays.iso3)
            for z in disp["zones_en_tension"]:
                nb_nouvelles += _creer_alerte_si_nouvelle(
                    cle_dedup=f"rupture:{pays.iso3}:{prod.pk}:{z['zone'].lower()[:24]}:{ref_date.isoformat()}",
                    statut_initial=statut_init,
                    type_alerte="rupture",
                    severite="elevee" if disp["portee"] == "nationale" else "moderee",
                    pays=pays,
                    produit=prod,
                    zone=z["zone"],
                    date_reference=ref_date,
                    titre=f"Tension d’approvisionnement ({disp['portee']}) : {prod.nom} — {z['zone']}",
                    faits_mesures=(
                        f"{z['nb_contributeurs_tension']} contributeurs indépendants signalent une "
                        f"{z['statut']} à {z['zone']} ({pays.nom}). Portée établie : {disp['portee']}."
                    ),
                    facteurs_verifies="Signalements citoyens filtrés et agrégés (hors valeurs aberrantes/rejetées).",
                    hypotheses=(
                        "Hypothèse analytique : perturbation ponctuelle d’approvisionnement ou retard logistique local."
                    ),
                    metrique_json={"portee": disp["portee"], "zone": z["zone"], "nb_tension": z["nb_contributeurs_tension"]},
                )

    # Règle 4 : Choc monétaire (>= ±5 % sur ~30 jours)
    for base, dev in (("GNF", "USD"), ("GNF", "EUR"), ("SLE", "USD"), ("SLE", "EUR")):
        dernier = TauxChange.objects.filter(devise_base=base, devise=dev).order_by("-date").first()
        if not dernier or dernier.cours <= 0:
            continue
        precedent = (
            TauxChange.objects.filter(
                devise_base=base,
                devise=dev,
                date__lte=dernier.date - timedelta(days=20),
                date__gte=dernier.date - timedelta(days=40),
            )
            .order_by("-date")
            .first()
        )
        if not precedent or precedent.cours <= 0:
            continue
        var_pct = float((dernier.cours - precedent.cours) / precedent.cours * Decimal("100"))
        if abs(var_pct) >= SEUIL_CHOC_CHANGE_PCT:
            nb_nouvelles += _creer_alerte_si_nouvelle(
                cle_dedup=f"change:{dev}:{base}:{dernier.date.isoformat()}",
                statut_initial=statut_init,
                type_alerte="change",
                severite="elevee" if abs(var_pct) >= 8 else "moderee",
                date_reference=dernier.date,
                titre=f"Variation monétaire marquée : {dev}/{base} ({var_pct:+.1f} %)",
                faits_mesures=(
                    f"Cours {dev}/{base} passé de {precedent.cours} ({precedent.date:%d/%m/%Y}) "
                    f"à {dernier.cours} ({dernier.date:%d/%m/%Y}), soit {var_pct:+.1f} %."
                ),
                facteurs_verifies="Cours de référence enregistrés dans la base des taux historiques HORUS.",
                hypotheses=(
                    "Hypothèse analytique : impact différé possible sur le prix de détail des produits importés "
                    "(riz, sucre, huile, farine, carburant)."
                ),
                metrique_json={"devise": dev, "base": base, "var_pct": round(var_pct, 2)},
            )

    return nb_nouvelles
