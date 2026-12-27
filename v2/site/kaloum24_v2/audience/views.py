import hashlib
import json
import re
from urllib.parse import urlencode, urlsplit

from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_http_methods

from kaloum24_v2.utils.models import ArticleTopic

from .collecte import TYPES_EVENEMENT, chemin_valide, enregistrer_evenement
from .models import CODES_AGE, CODES_LANGUE, LANGUES_CHOIX, TRANCHES_AGE, AbonneLecteur

MESURES_PAR_HEURE_IP = 240
MESURES_PAR_HEURE_GLOBAL = 10000
INSCRIPTIONS_PAR_HEURE_IP = 10
INSCRIPTIONS_PAR_HEURE_GLOBAL = 200

RE_WHATSAPP = re.compile(r"^[+0-9 ()\-.]{7,40}$")


def _ip_hash(request):
    ip = (
        request.META.get("HTTP_X_FORWARDED_FOR")
        or request.META.get("REMOTE_ADDR")
        or ""
    ).split(",")[0].strip()
    return hashlib.sha256(ip.encode("utf-8")).hexdigest()[:24]


def _compter(cle):
    cache.add(cle, 0, 3600)
    try:
        return cache.incr(cle)
    except ValueError:
        return 1


def _lire_json_meme_origine(request, max_bytes=1000):
    origine = request.headers.get("origin")
    if not origine or urlsplit(origine).netloc != request.get_host():
        return None
    if len(request.body) > max_bytes:
        return None
    try:
        donnees = json.loads(request.body)
    except ValueError:
        return None
    return donnees if isinstance(donnees, dict) else None


def _normaliser_whatsapp(brut):
    propre = " ".join((brut or "").split())[:40]
    if not propre:
        return ""
    if not RE_WHATSAPP.match(propre):
        return None
    chiffres = re.sub(r"\D+", "", propre)
    if len(chiffres) < 7 or len(chiffres) > 16:
        return None
    return propre


# csrf_exempt : appel JSON / sendBeacon léger sans authentification ; Origin vérifié.
@csrf_exempt
@require_POST
def mesure(request):
    donnees = _lire_json_meme_origine(request)
    if donnees is None:
        return JsonResponse({"ok": False}, status=400)

    type_evt = donnees.get("type")
    chemin = chemin_valide(donnees.get("chemin"))
    if not chemin or type_evt not in TYPES_EVENEMENT:
        return JsonResponse({"ok": False}, status=400)

    if getattr(request.user, "is_authenticated", False) and getattr(request.user, "is_staff", False):
        return JsonResponse({"ok": True, "ignore": True})

    cle_ip = f"k24-aud-ip:{_ip_hash(request)}"
    if (
        _compter(cle_ip) > MESURES_PAR_HEURE_IP
        or _compter("k24-aud-global") > MESURES_PAR_HEURE_GLOBAL
    ):
        return JsonResponse({"ok": False}, status=429)

    ok = enregistrer_evenement(
        chemin=chemin,
        type_evt=type_evt,
        titre=donnees.get("titre", ""),
        rubrique=donnees.get("rubrique", ""),
        duree_s=donnees.get("duree", 0),
    )
    return JsonResponse({"ok": ok}, status=200 if ok else 400)


def _rubriques_disponibles():
    return list(ArticleTopic.objects.order_by("title").values_list("slug", "title"))


@require_http_methods(["GET", "POST"])
def s_inscrire(request):
    """Inscription volontaire first-party (e-mail et/ou WhatsApp + profil facultatif)."""
    rubriques_dispo = _rubriques_disponibles()
    slugs_rubriques = {slug for slug, _ in rubriques_dispo}

    valeurs = {
        "email": "",
        "whatsapp": "",
        "nom": "",
        "ville": "",
        "pays": "",
        "langues": [],
        "rubriques": [],
        "tranche_age": "",
        "secteur": "",
        "origine_inscription": (request.GET.get("origine") or "page_dediee")[:80],
        "accord_contact": False,
    }

    if request.method == "POST":
        if request.POST.get("site_web"):  # piège à robots
            return redirect("/")

        email_brut = (request.POST.get("email") or "").strip().lower()[:254]
        whatsapp_brut = request.POST.get("whatsapp") or ""
        whatsapp_norm = _normaliser_whatsapp(whatsapp_brut)
        age = (request.POST.get("tranche_age") or "").strip()
        if age not in CODES_AGE:
            age = ""

        langues = sorted({x for x in request.POST.getlist("langues") if x in CODES_LANGUE})
        rubriques = sorted({x for x in request.POST.getlist("rubriques") if x in slugs_rubriques})

        valeurs = {
            "email": email_brut,
            "whatsapp": " ".join(whatsapp_brut.split())[:40],
            "nom": " ".join((request.POST.get("nom") or "").split())[:120],
            "ville": " ".join((request.POST.get("ville") or "").split())[:100],
            "pays": " ".join((request.POST.get("pays") or "").split())[:80],
            "langues": langues,
            "rubriques": rubriques,
            "tranche_age": age,
            "secteur": " ".join((request.POST.get("secteur") or "").split())[:80],
            "origine_inscription": " ".join((request.POST.get("origine_inscription") or "page_dediee").split())[:80],
            "accord_contact": bool(request.POST.get("accord_contact")),
        }

        erreur = ""
        cle_ip = f"k24-inscr-ip:{_ip_hash(request)}"
        if (
            cache.get(cle_ip, 0) >= INSCRIPTIONS_PAR_HEURE_IP
            or cache.get("k24-inscr-global", 0) >= INSCRIPTIONS_PAR_HEURE_GLOBAL
        ):
            erreur = "Trop de tentatives en peu de temps. Réessaie dans une heure."
        elif not email_brut and not valeurs["whatsapp"]:
            erreur = "Renseigne au moins une adresse e-mail ou un numéro WhatsApp."
        elif whatsapp_norm is None:
            erreur = "Le numéro WhatsApp semble invalide (ex. +224 620 00 00 00)."
        elif not valeurs["accord_contact"]:
            erreur = "Coche la case d'accord pour confirmer ton inscription."
        elif email_brut:
            try:
                validate_email(email_brut)
            except ValidationError:
                erreur = "L'adresse e-mail n'est pas valide."

        if erreur:
            return render(request, "audience/s_inscrire.html", {
                "valeurs": valeurs,
                "rubriques_dispo": rubriques_dispo,
                "langues_choix": LANGUES_CHOIX,
                "tranches_age": TRANCHES_AGE,
                "erreur": erreur,
                "inscrit": False,
                "lien_desinscription": "",
            }, status=400)

        # Dédoublonnage par e-mail ou numéro WhatsApp existant
        existant = None
        if email_brut:
            existant = AbonneLecteur.objects.filter(email__iexact=email_brut).first()
        if not existant and whatsapp_norm:
            existant = AbonneLecteur.objects.filter(whatsapp=whatsapp_norm).first()

        if existant:
            for champ in ("email", "nom", "ville", "pays", "tranche_age", "secteur"):
                if valeurs[champ]:
                    setattr(existant, champ, valeurs[champ])
            if whatsapp_norm:
                existant.whatsapp = whatsapp_norm
            if langues:
                existant.langues = langues
            if rubriques:
                existant.rubriques = rubriques
            existant.accord_contact = True
            existant.accord_horodate = timezone.now()
            existant.actif = True
            existant.save()
            abonne = existant
        else:
            abonne = AbonneLecteur.objects.create(
                email=email_brut,
                whatsapp=whatsapp_norm or "",
                nom=valeurs["nom"],
                ville=valeurs["ville"],
                pays=valeurs["pays"],
                langues=langues,
                rubriques=rubriques,
                tranche_age=age,
                secteur=valeurs["secteur"],
                origine_inscription=valeurs["origine_inscription"],
                accord_contact=True,
                accord_horodate=timezone.now(),
                actif=True,
            )

        _compter(cle_ip)
        _compter("k24-inscr-global")
        params = urlencode({"inscrit": "1", "j": abonne.jeton_desinscription})
        return redirect(f"{reverse('s_inscrire')}?{params}")

    jeton = (request.GET.get("j") or "").strip()[:64]
    lien_desinscription = ""
    if request.GET.get("inscrit") == "1" and jeton:
        if AbonneLecteur.objects.filter(jeton_desinscription=jeton).exists():
            lien_desinscription = reverse("audience:desinscrire", args=[jeton])

    return render(request, "audience/s_inscrire.html", {
        "valeurs": valeurs,
        "rubriques_dispo": rubriques_dispo,
        "langues_choix": LANGUES_CHOIX,
        "tranches_age": TRANCHES_AGE,
        "erreur": "",
        "inscrit": request.GET.get("inscrit") == "1",
        "lien_desinscription": lien_desinscription,
    })


@require_http_methods(["GET", "POST"])
def desinscrire(request, jeton):
    """Désinscription ou suppression définitive en un geste (droit d'effacement)."""
    abonne = get_object_or_404(AbonneLecteur, jeton_desinscription=jeton)
    if request.method == "POST":
        if request.POST.get("supprimer") == "1":
            abonne.delete()
            return render(request, "audience/desinscrire.html", {"etat": "supprime"})
        abonne.actif = False
        abonne.save(update_fields=["actif", "modifie_le"])
        return render(request, "audience/desinscrire.html", {"etat": "desinscrit", "abonne": abonne})

    return render(request, "audience/desinscrire.html", {"etat": "confirmation", "abonne": abonne})
