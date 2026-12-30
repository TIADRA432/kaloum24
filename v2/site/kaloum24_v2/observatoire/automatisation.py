"""Automatisation prudente (brouillons Git) & export Markdown Confluence (Lot O4).

Règle absolue : aucune fonction de ce module ne publie jamais une version ou un
changement en visibilité 'public'. Toute proposition reste en 'brouillon' jusqu'à
validation humaine explicite dans /edition/observatoire/.
"""
import re
import subprocess
from collections import defaultdict

from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import (
    CATEGORIES_CHANGEMENT,
    SEMVER_VALIDATOR,
    EntreeChangement,
    VersionPlateforme,
)

PREFIXES_CATEGORIES = [
    ("feat", "fonctionnalites"),
    ("fix", "corrections"),
    ("perf", "performance"),
    ("sec", "securite"),
    ("security", "securite"),
    ("seo", "seo"),
    ("ci", "automatisations"),
    ("build", "automatisations"),
    ("ops", "automatisations"),
    ("infra", "infrastructure"),
    ("deploy", "infrastructure"),
    ("style", "ux_ui"),
    ("ux", "ux_ui"),
    ("ui", "ux_ui"),
    ("design", "ux_ui"),
    ("integr", "integrations"),
]


def categoriser_commit(sujet: str) -> str:
    """Associe un sujet Conventional Commit à l'une des 10 catégories officielles."""
    txt = (sujet or "").strip().lower()
    m = re.match(r"^([a-z]+)(?:\([^)]+\))?!?:", txt)
    if m:
        prefixe = m.group(1)
        for cle, cat in PREFIXES_CATEGORIES:
            if prefixe == cle or prefixe.startswith(cle):
                return cat
    return "maintenance"


def extraire_ticket_ref(sujet: str) -> str:
    """Extrait une référence PR / issue / changement si présente dans le sujet."""
    txt = sujet or ""
    m_k24 = re.search(r"(K24-CHANGE-\d+|CIVICOM-CHANGE-\d+)", txt, flags=re.IGNORECASE)
    if m_k24:
        return m_k24.group(1).upper()
    m_pr = re.search(r"\bPR\s*#\s*(\d+)\b", txt, flags=re.IGNORECASE)
    if m_pr:
        return f"PR #{m_pr.group(1)}"
    m_hash = re.search(r"#(\d+)", txt)
    if m_hash:
        return f"#{m_hash.group(1)}"
    return ""


def collecter_commits_git(depuis_ref: str = "", jusqua_ref: str = "HEAD", limite: int = 50) -> list[dict]:
    """Lit les commits Git sans shell (retourne [] proprement si indisponible)."""
    plage = f"{depuis_ref}..{jusqua_ref}" if depuis_ref else jusqua_ref
    cmd = [
        "git",
        "log",
        plage,
        "--no-merges",
        f"-n{max(1, min(limite, 200))}",
        "--pretty=format:%H%x1f%cs%x1f%s",
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if proc.returncode != 0 or not proc.stdout.strip():
        return []

    commits = []
    for ligne in proc.stdout.splitlines():
        parts = ligne.split("\x1f", 2)
        if len(parts) == 3:
            commits.append(
                {
                    "sha": parts[0].strip(),
                    "date": parts[1].strip(),
                    "sujet": parts[2].strip(),
                }
            )
    return commits


def generer_markdown_brouillon(numero: str, titre: str, propositions: list[dict]) -> str:
    """Produit une note de version Markdown en brouillon (jamais publiée directement)."""
    libelles = dict(CATEGORIES_CHANGEMENT)
    par_cat = defaultdict(list)
    for prop in propositions:
        par_cat[prop["categorie"]].append(prop)

    lignes = [
        f"# Brouillon de release — v{numero} : {titre}",
        "",
        "> **BROUILLON — VALIDATION HUMAINE OBLIGATOIRE AVANT PUBLICATION.**",
        "> Relire chaque ligne dans `/edition/observatoire/` et retirer tout détail interne avant passage en `public`.",
        "",
        f"- **Version proposée :** `{numero}`",
        f"- **Date de génération :** `{timezone.localdate().isoformat()}`",
        f"- **Commits analysés :** {len(propositions)}",
        "",
    ]
    if not propositions:
        lignes.append("_Aucun commit détecté sur la plage demandée._")
        return "\n".join(lignes) + "\n"

    for code, lib in CATEGORIES_CHANGEMENT:
        items = par_cat.get(code)
        if not items:
            continue
        lignes.append(f"## {lib} ({len(items)})")
        for it in items:
            ref = f" ({it['ticket_ref']})" if it.get("ticket_ref") else ""
            sha = f"`{it['sha'][:7]}` " if it.get("sha") else ""
            lignes.append(f"- {sha}{it['description_courte']}{ref}")
        lignes.append("")
    # Sécurité si une catégorie personnalisée échappe à la boucle
    codes_connus = set(libelles.keys())
    for code, items in par_cat.items():
        if code in codes_connus:
            continue
        lignes.append(f"## {code} ({len(items)})")
        for it in items:
            lignes.append(f"- {it['description_courte']}")
        lignes.append("")
    return "\n".join(lignes).rstrip() + "\n"


def proposer_brouillon_depuis_commits(
    numero: str,
    titre: str,
    commits: list[dict],
    dry_run: bool = False,
) -> dict:
    """Crée un brouillon VersionPlateforme + EntreeChangement (jamais en 'public')."""
    numero_propre = (numero or "").strip()
    SEMVER_VALIDATOR(numero_propre)
    titre_propre = (titre or f"Mise à jour v{numero_propre}").strip()[:180]

    propositions = []
    for c in commits:
        sujet = " ".join((c.get("sujet") or "").split())[:240]
        if not sujet:
            continue
        propositions.append(
            {
                "sha": (c.get("sha") or "").strip(),
                "date": (c.get("date") or timezone.localdate().isoformat()).strip(),
                "description_courte": sujet,
                "categorie": categoriser_commit(sujet),
                "ticket_ref": extraire_ticket_ref(sujet),
            }
        )

    markdown = generer_markdown_brouillon(numero_propre, titre_propre, propositions)
    version_creee = False
    nb_changements_crees = 0

    if not dry_run:
        commit_tete = propositions[0]["sha"] if propositions else ""
        version, version_creee = VersionPlateforme.objects.get_or_create(
            numero=numero_propre,
            defaults={
                "titre": titre_propre,
                "date_publication": timezone.localdate(),
                "statut_deploiement": "brouillon",
                "visibilite": "brouillon",
                "commit_sha": commit_tete,
                "resume_public": "",
                "notes_techniques_privees": "Brouillon proposé automatiquement depuis Git. Validation humaine requise.",
            },
        )
        for prop in propositions:
            existe = EntreeChangement.objects.filter(
                version=version,
                description_courte=prop["description_courte"],
            ).exists()
            if existe:
                continue
            date_ch = timezone.localdate()
            try:
                if re.match(r"^\d{4}-\d{2}-\d{2}$", prop["date"]):
                    date_ch = prop["date"]
            except ValidationError:
                date_ch = timezone.localdate()
            EntreeChangement.objects.create(
                version=version,
                categorie=prop["categorie"],
                statut="propose",
                visibilite="brouillon",
                responsable="Proposition automatique Git",
                date_changement=date_ch,
                description_courte=prop["description_courte"],
                ticket_ref=prop["ticket_ref"],
            )
            nb_changements_crees += 1

    return {
        "numero": numero_propre,
        "version_creee": version_creee,
        "nb_changements_crees": nb_changements_crees,
        "propositions": propositions,
        "markdown": markdown,
    }


def exporter_fiche_confluence_md(changement: EntreeChangement) -> str:
    """Exporte la fiche technique interne Module H en Markdown prêt pour Confluence."""
    version_txt = f"v{changement.version.numero}" if changement.version else "Non rattachée"
    return "\n".join(
        [
            f"# {changement.code} — {changement.description_courte}",
            "",
            "> **DOCUMENTATION INTERNE (Confluence)** — Ne pas publier tel quel dans l'espace public.",
            "",
            "## Fiche d'identification",
            f"- **Identifiant :** `{changement.code}`",
            f"- **Version concernée :** {version_txt}",
            f"- **Date :** {changement.date_changement.isoformat()}",
            f"- **Catégorie :** {changement.get_categorie_display()}",
            f"- **Statut :** {changement.get_statut_display()}",
            f"- **Visibilité actuelle :** {changement.get_visibilite_display()}",
            f"- **Responsable :** {changement.responsable or 'Non précisé'}",
            f"- **Référence ticket / PR :** {changement.ticket_ref or '—'}",
            f"- **Lien Confluence :** {changement.url_confluence or '—'}",
            "",
            "## Objectif & Problème initial",
            changement.probleme_initial or "_Non renseigné._",
            "",
            "## Sauvegarde préalable (Cloudflare R2)",
            changement.sauvegarde_ref or "_Non renseigné._",
            "",
            "## Plan d'intervention",
            changement.plan_intervention or "_Non renseigné._",
            "",
            "## Modifications effectuées / Solution",
            changement.solution_apportee or "_Non renseigné._",
            "",
            "## Résultat attendu",
            changement.resultat_attendu or "_Non renseigné._",
            "",
            "## Résultat constaté & Tests",
            changement.resultat_constate or "_Non renseigné._",
            "",
            "## Procédure de rollback",
            changement.procedure_rollback or "_Non renseigné._",
            "",
        ]
    )
