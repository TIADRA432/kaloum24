"""Calculs des prix affichés. Médiane des marchés (jamais la moyenne) ; aucune valeur sans effectif affiché."""
from datetime import timedelta
from decimal import Decimal
from statistics import median

from django.db import transaction
from django.utils import timezone

from .models import Observation, ReleveCitoyen

SEUIL_RECOUPEMENT = 3
FACTEUR_ABERRANT_MIN = Decimal("0.35")
FACTEUR_ABERRANT_MAX = Decimal("3.0")
PRIX_MAX_GNF = Decimal("1000000000")


def mois_recent(produit, pays_iso3=None, niveau_prix="detail"):
    qs = Observation.objects.filter(produit=produit, niveau_prix=niveau_prix)
    if pays_iso3:
        qs = qs.filter(pays__iso3=pays_iso3.upper())
    o = qs.order_by("-date").first()
    return o.date if o else None


def serie_nationale(produit, nb_mois=24, pays_iso3=None, niveau_prix="detail"):
    """[(date, médiane, nb_marchés)] par mois, isolé par niveau de prix et optionnellement par pays."""
    qs = Observation.objects.filter(produit=produit, niveau_prix=niveau_prix)
    if pays_iso3:
        qs = qs.filter(pays__iso3=pays_iso3.upper())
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
    qs = Observation.objects.filter(produit=produit, date=mois, niveau_prix=niveau_prix)
    if pays_iso3:
        qs = qs.filter(pays__iso3=pays_iso3.upper())
    return list(qs.select_related("lieu", "pays").order_by("prix"))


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


def donnees_ouvertes(produit_id=None):
    """Construit le jeu de données ouvertes agrégé (aucune donnée personnelle ni commerçant)."""
    from .models import Produit

    qs = Produit.objects.all()
    if produit_id is not None:
        qs = qs.filter(pk=produit_id)

    lignes = []
    for p in qs:
        r = resume(p)
        if r:
            for mois_d, val, nb in r["serie"]:
                lignes.append({
                    "produit_id": p.pk,
                    "produit": p.nom,
                    "unite": p.unite,
                    "type_source": "officiel_pam",
                    "periode": mois_d.isoformat(),
                    "prix_median_gnf": round(float(val), 2),
                    "prix_min_gnf": None,
                    "prix_max_gnf": None,
                    "nb_releves": nb,
                    "confiance": "officiel",
                    "source": "Programme alimentaire mondial (PAM), via HDX — CC BY-IGO",
                })
        cit = resume_citoyen(p)
        if cit and cit.get("nb_releves"):
            lignes.append({
                "produit_id": p.pk,
                "produit": p.nom,
                "unite": p.unite,
                "type_source": "citoyen_recoupe",
                "periode": cit["date"].isoformat(),
                "prix_median_gnf": round(float(cit["prix"]), 2),
                "prix_min_gnf": round(float(cit["min"]), 2),
                "prix_max_gnf": round(float(cit["max"]), 2),
                "nb_releves": cit["nb_releves"],
                "confiance": cit["confiance"],
                "source": "Relevés citoyens Kaloum24 (agrégés par marché/commune)",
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
