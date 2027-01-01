import hashlib
import secrets

from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from kaloum24_v2.edition.models import ArticleEditorial
from kaloum24_v2.galerie.models import PhotoGeo
from kaloum24_v2.interaction.models import CommentaireArticle, InformationLecteur
from kaloum24_v2.prix.models import ReleveCitoyen
from kaloum24_v2.pulaar.models import PulaarProposal
from kaloum24_v2.terrain.models import SignalementTerrain
from kaloum24_v2.utils.avis import avertir_equipe

from .emails import envoyer_reinitialisation_mdp, envoyer_verification_email
from .models import (
    CODES_LANGUE_MEMBRE,
    LANGUES_MEMBRE,
    JetonEmail,
    ProfilMembre,
    generer_slug_membre,
)

INSCRIPTIONS_PAR_HEURE_IP = 5
INSCRIPTIONS_PAR_HEURE_GLOBAL = 100
CONNEXIONS_PAR_HEURE_IP = 15
RENVOIS_PAR_HEURE_IP = 5
REINITS_PAR_HEURE_IP = 5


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


def _next_sur(request, brut):
    cible = (brut or "").strip()[:300]
    if cible and url_has_allowed_host_and_scheme(cible, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return cible
    return reverse("compte:tableau")


def _username_unique(nom_public):
    User = get_user_model()
    base = generer_slug_membre(nom_public)[:30]
    for _ in range(10):
        cand = f"m_{base}_{secrets.token_hex(3)}"
        if not User.objects.filter(username=cand).exists():
            return cand
    return f"m_{secrets.token_hex(8)}"


def _profil_de(user):
    """Assure l'existence d'un ProfilMembre pour tout utilisateur connecté accédant à /compte/."""
    profil = getattr(user, "profil_membre", None)
    if profil is not None:
        return profil
    nom = user.get_full_name().strip() or user.username
    return ProfilMembre.objects.create(
        user=user,
        nom_public=nom[:80],
        email_verifie=True,
        email_verifie_le=timezone.now(),
        role="editeur" if (user.is_superuser or user.is_staff) else "membre",
    )


@never_cache
@require_http_methods(["GET", "POST"])
def inscription(request):
    if request.user.is_authenticated:
        return redirect("compte:tableau")

    valeurs = {"nom_public": "", "email": "", "ville": "", "pays": "", "accord_cgu": False}
    if request.method == "POST":
        if request.POST.get("site_web"):  # piège à robots
            return redirect("/")

        valeurs = {
            "nom_public": " ".join((request.POST.get("nom_public") or "").split())[:80],
            "email": (request.POST.get("email") or "").strip().lower()[:254],
            "ville": " ".join((request.POST.get("ville") or "").split())[:100],
            "pays": " ".join((request.POST.get("pays") or "").split())[:80],
            "accord_cgu": bool(request.POST.get("accord_cgu")),
        }
        mdp1 = request.POST.get("password1") or ""
        mdp2 = request.POST.get("password2") or ""

        erreur = ""
        cle_ip = f"k24-c-inscr:{_ip_hash(request)}"
        if (
            cache.get(cle_ip, 0) >= INSCRIPTIONS_PAR_HEURE_IP
            or cache.get("k24-c-inscr-global", 0) >= INSCRIPTIONS_PAR_HEURE_GLOBAL
        ):
            erreur = "Trop de tentatives d'inscription. Réessaie dans une heure."
        elif len(valeurs["nom_public"]) < 2:
            erreur = "Indique un nom public (2 caractères au moins)."
        elif not valeurs["accord_cgu"]:
            erreur = "Coche la case d'accord pour créer ton compte."
        elif len(mdp1) < 10:
            erreur = "Choisis un mot de passe d'au moins 10 caractères."
        elif mdp1 != mdp2:
            erreur = "Les deux mots de passe ne correspondent pas."
        else:
            try:
                validate_email(valeurs["email"])
            except ValidationError:
                erreur = "L'adresse e-mail n'est pas valide."

        User = get_user_model()
        if not erreur:
            temp_user = User(username=valeurs["nom_public"], email=valeurs["email"])
            try:
                validate_password(mdp1, user=temp_user)
            except ValidationError as exc:
                erreur = " ".join(exc.messages)

        if erreur:
            return render(request, "compte/inscription.html", {
                "valeurs": valeurs,
                "erreur": erreur,
                "envoye": False,
            }, status=400)

        _compter(cle_ip)
        _compter("k24-c-inscr-global")

        # Anti-énumération : si l'adresse existe déjà, on renvoie le même écran neutre
        # (et si le compte existant n'est pas vérifié, on lui renvoie un lien).
        existant = User.objects.filter(email__iexact=valeurs["email"]).first()
        if existant:
            profil_ex = getattr(existant, "profil_membre", None)
            if profil_ex and not profil_ex.email_verifie:
                envoyer_verification_email(request, existant)
            return redirect(f"{reverse('compte:inscription')}?envoye=1")

        with transaction.atomic():
            user = User.objects.create_user(
                username=_username_unique(valeurs["nom_public"]),
                email=valeurs["email"],
                password=mdp1,
                is_staff=False,
                is_superuser=False,
                is_active=True,
            )
            ProfilMembre.objects.create(
                user=user,
                nom_public=valeurs["nom_public"],
                ville=valeurs["ville"],
                pays=valeurs["pays"],
                email_verifie=False,
                role="membre",
                accord_cgu_horodate=timezone.now(),
            )

        envoyer_verification_email(request, user)
        return redirect(f"{reverse('compte:inscription')}?envoye=1")

    return render(request, "compte/inscription.html", {
        "valeurs": valeurs,
        "erreur": "",
        "envoye": request.GET.get("envoye") == "1",
    })


@never_cache
@require_GET
def verifier(request, jeton):
    obj = JetonEmail.valider(jeton, usage="verification")
    if obj is None:
        return render(request, "compte/verifier.html", {"valide": False}, status=400)

    maintenant = timezone.now()
    obj.utilise_le = maintenant
    obj.save(update_fields=["utilise_le"])

    profil = _profil_de(obj.user)
    profil.email_verifie = True
    profil.email_verifie_le = maintenant
    profil.save(update_fields=["email_verifie", "email_verifie_le", "modifie_le"])

    login(request, obj.user, backend="django.contrib.auth.backends.ModelBackend")
    messages.success(request, "Ton adresse e-mail est confirmée. Bienvenue sur ton espace Kaloum24.")
    return redirect("compte:tableau")


@never_cache
@require_http_methods(["GET", "POST"])
def renvoyer_verification(request):
    envoye = request.GET.get("envoye") == "1"
    erreur = ""
    if request.method == "POST":
        cle_ip = f"k24-c-renvoi:{_ip_hash(request)}"
        if _compter(cle_ip) > RENVOIS_PAR_HEURE_IP:
            erreur = "Trop de demandes. Réessaie dans une heure."
            return render(request, "compte/renvoyer_verification.html", {"erreur": erreur, "envoye": False}, status=429)
        email = (request.POST.get("email") or "").strip().lower()[:254]
        User = get_user_model()
        user = User.objects.filter(email__iexact=email).first()
        if user:
            profil = getattr(user, "profil_membre", None)
            if profil and not profil.email_verifie:
                envoyer_verification_email(request, user)
        return redirect(f"{reverse('compte:renvoyer_verification')}?envoye=1")

    return render(request, "compte/renvoyer_verification.html", {"erreur": erreur, "envoye": envoye})


@never_cache
@require_http_methods(["GET", "POST"])
def connexion(request):
    if request.user.is_authenticated:
        return redirect("compte:tableau")

    suivant = request.GET.get("next") or request.POST.get("next") or ""
    erreur = ""
    non_verifie = False
    email = ""

    if request.method == "POST":
        cle_ip = f"k24-c-login:{_ip_hash(request)}"
        if cache.get(cle_ip, 0) >= CONNEXIONS_PAR_HEURE_IP:
            return render(request, "compte/connexion.html", {
                "email": "",
                "erreur": "Trop de tentatives de connexion. Réessaie dans une heure.",
                "non_verifie": False,
                "next": suivant,
            }, status=429)

        email = (request.POST.get("email") or "").strip().lower()[:254]
        mdp = request.POST.get("password") or ""
        User = get_user_model()
        user = User.objects.filter(email__iexact=email, is_active=True).first() if email else None

        if user and user.check_password(mdp):
            profil = getattr(user, "profil_membre", None)
            if profil is not None and not profil.email_verifie:
                non_verifie = True
                erreur = "Confirme d'abord ton adresse e-mail via le lien reçu pour activer ton compte."
            else:
                login(request, user, backend="django.contrib.auth.backends.ModelBackend")
                return redirect(_next_sur(request, suivant))
        else:
            _compter(cle_ip)
            erreur = "Adresse e-mail ou mot de passe incorrect."

    return render(request, "compte/connexion.html", {
        "email": email,
        "erreur": erreur,
        "non_verifie": non_verifie,
        "next": suivant,
    }, status=400 if erreur else 200)


@never_cache
@require_POST
def deconnexion(request):
    logout(request)
    return redirect("/")


@never_cache
@require_http_methods(["GET", "POST"])
def mdp_oublie(request):
    envoye = request.GET.get("envoye") == "1"
    if request.method == "POST":
        cle_ip = f"k24-c-reinit:{_ip_hash(request)}"
        if _compter(cle_ip) > REINITS_PAR_HEURE_IP:
            return render(request, "compte/mdp_oublie.html", {
                "erreur": "Trop de demandes. Réessaie dans une heure.",
                "envoye": False,
            }, status=429)
        email = (request.POST.get("email") or "").strip().lower()[:254]
        User = get_user_model()
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user and not user.is_superuser:
            envoyer_reinitialisation_mdp(request, user)
        return redirect(f"{reverse('compte:mdp_oublie')}?envoye=1")

    return render(request, "compte/mdp_oublie.html", {"erreur": "", "envoye": envoye})


@never_cache
@require_http_methods(["GET", "POST"])
def mdp_reinit(request, jeton):
    obj = JetonEmail.valider(jeton, usage="reinit")
    if obj is None:
        return render(request, "compte/mdp_reinit.html", {"invalide": True, "erreur": ""}, status=400)

    erreur = ""
    if request.method == "POST":
        mdp1 = request.POST.get("password1") or ""
        mdp2 = request.POST.get("password2") or ""
        if len(mdp1) < 10:
            erreur = "Choisis un mot de passe d'au moins 10 caractères."
        elif mdp1 != mdp2:
            erreur = "Les deux mots de passe ne correspondent pas."
        else:
            try:
                validate_password(mdp1, user=obj.user)
            except ValidationError as exc:
                erreur = " ".join(exc.messages)

        if not erreur:
            obj.user.set_password(mdp1)
            obj.user.save(update_fields=["password"])
            obj.utilise_le = timezone.now()
            obj.save(update_fields=["utilise_le"])
            messages.success(request, "Mot de passe mis à jour. Tu peux maintenant te connecter.")
            return redirect("compte:connexion")

    return render(request, "compte/mdp_reinit.html", {
        "invalide": False,
        "erreur": erreur,
    }, status=400 if erreur else 200)


@never_cache
@login_required(login_url="compte:connexion")
@require_http_methods(["GET", "POST"])
def tableau(request):
    profil = _profil_de(request.user)
    erreur = ""

    if request.method == "POST":
        action = request.POST.get("action") or "profil"
        if action == "profil":
            nom_public = " ".join((request.POST.get("nom_public") or "").split())[:80]
            if len(nom_public) < 2:
                erreur = "Le nom public doit contenir au moins 2 caractères."
            else:
                profil.nom_public = nom_public
                profil.bio = (request.POST.get("bio") or "").strip()[:500]
                profil.ville = " ".join((request.POST.get("ville") or "").split())[:100]
                profil.pays = " ".join((request.POST.get("pays") or "").split())[:80]
                profil.langues = sorted({
                    lg for lg in request.POST.getlist("langues") if lg in CODES_LANGUE_MEMBRE
                })
                profil.profil_public = bool(request.POST.get("profil_public"))
                profil.save()
                messages.success(request, "Profil enregistré.")
                return redirect("compte:tableau")
        elif action == "demander_contributeur":
            if profil.role == "membre" and profil.email_verifie:
                motivation = (request.POST.get("motivation") or "").strip()[:800]
                if len(motivation) < 20:
                    erreur = "Explique brièvement les sujets que tu souhaites couvrir (20 caractères au moins)."
                else:
                    profil.demande_contributeur = True
                    profil.motivation_contributeur = motivation
                    profil.demande_contributeur_le = timezone.now()
                    profil.save(update_fields=[
                        "demande_contributeur",
                        "motivation_contributeur",
                        "demande_contributeur_le",
                        "modifie_le",
                    ])
                    avertir_equipe(
                        f"Demande contributeur : {profil.nom_public}",
                        "\n".join([
                            f"Membre : {profil.nom_public} (slug : {profil.slug})",
                            f"Ville : {profil.ville or '(non précisée)'}",
                            f"Administration : {request.build_absolute_uri(reverse('compte_admin_membres'))}",
                        ]),
                    )
                    messages.success(request, "Ta demande d'accès Contributeur autorisé a été transmise.")
                    return redirect("compte:tableau")
        elif action == "retirer_photo":
            photo = PhotoGeo.objects.filter(pk=request.POST.get("photo_id"), auteur=request.user).first()
            if photo and photo.statut == PhotoGeo.PUBLIEE:
                photo.statut = PhotoGeo.REJETEE
                photo.save(update_fields=["statut"])
                messages.success(request, f"La photo « {photo.titre} » a été retirée de la carte.")
            return redirect("compte:tableau")

    mes_articles = list(
        ArticleEditorial.objects.filter(auteur_compte=request.user)
        .select_related("article", "article__topic")
        .order_by("-modifie_le")[:25]
    )
    mes_photos = list(PhotoGeo.objects.filter(auteur=request.user).order_by("-cree_le")[:25])
    mes_propositions = list(
        PulaarProposal.objects.filter(proposed_by=request.user)
        .select_related("published_term")
        .order_by("-created_at")[:25]
    )
    mes_infos = list(InformationLecteur.objects.filter(auteur=request.user).order_by("-cree_le")[:25])
    mes_commentaires = list(
        CommentaireArticle.objects.filter(auteur=request.user)
        .select_related("article")
        .order_by("-cree_le")[:25]
    )
    mes_releves_prix = list(
        ReleveCitoyen.objects.filter(auteur=request.user)
        .select_related("produit", "lieu")
        .order_by("-cree_le")[:25]
    )

    return render(request, "compte/tableau.html", {
        "profil": profil,
        "langues_choix": LANGUES_MEMBRE,
        "erreur": erreur,
        "mes_articles": mes_articles,
        "mes_photos": mes_photos,
        "mes_propositions": mes_propositions,
        "mes_infos": mes_infos,
        "mes_commentaires": mes_commentaires,
        "mes_releves_prix": mes_releves_prix,
    }, status=400 if erreur else 200)


@never_cache
@login_required(login_url="compte:connexion")
@require_http_methods(["GET", "POST"])
def supprimer(request):
    erreur = ""
    if request.user.is_staff or request.user.is_superuser:
        return render(request, "compte/supprimer.html", {
            "compte_equipe": True,
            "erreur": "",
        })

    if request.method == "POST":
        mdp = request.POST.get("password") or ""
        if not request.POST.get("confirme"):
            erreur = "Coche la case de confirmation pour supprimer définitivement ton compte."
        elif not request.user.check_password(mdp):
            erreur = "Mot de passe incorrect."
        else:
            user = request.user
            logout(request)
            user.delete()
            return render(request, "compte/supprimer.html", {"supprime": True, "erreur": ""})

    return render(request, "compte/supprimer.html", {
        "compte_equipe": False,
        "supprime": False,
        "erreur": erreur,
    }, status=400 if erreur else 200)


@require_GET
def profil_public(request, slug):
    profil = get_object_or_404(ProfilMembre, slug=slug, profil_public=True, email_verifie=True)
    if not profil.user.is_active:
        raise Http404
    etiquettes_langues = dict(LANGUES_MEMBRE)
    langues_affichees = [etiquettes_langues[c] for c in (profil.langues or []) if c in etiquettes_langues]
    articles_publies = list(
        ArticleEditorial.objects.filter(auteur_compte=profil.user, article__live=True)
        .select_related("article", "article__topic")
        .order_by("-article__first_published_at")[:15]
    )
    photos_publiees = list(
        PhotoGeo.objects.filter(auteur=profil.user, statut=PhotoGeo.PUBLIEE).order_by("-cree_le")[:12]
    )
    commentaires_publics = list(
        CommentaireArticle.objects.filter(auteur=profil.user, mode="identite", statut="publie")
        .select_related("article")
        .order_by("-cree_le")[:10]
    )
    return render(request, "compte/profil_public.html", {
        "profil": profil,
        "langues_affichees": langues_affichees,
        "articles_publies": articles_publies,
        "photos_publiees": photos_publiees,
        "commentaires_publics": commentaires_publics,
    })


@require_GET
def liste_contributeurs(request):
    """Annuaire public des contributeurs vérifiés et éditeurs (/contributeurs/)."""
    profils = list(
        ProfilMembre.objects.filter(
            profil_public=True,
            email_verifie=True,
            role__in=("contributeur", "editeur"),
            user__is_active=True,
        )
        .select_related("user")
        .order_by("nom_public")[:100]
    )
    items = []
    for p in profils:
        nb_articles = ArticleEditorial.objects.filter(auteur_compte=p.user, article__live=True).count()
        nb_photos = PhotoGeo.objects.filter(auteur=p.user, statut=PhotoGeo.PUBLIEE).count()
        items.append({"profil": p, "nb_articles": nb_articles, "nb_photos": nb_photos})
    return render(request, "compte/contributeurs.html", {"contributeurs": items})


def _chercher_par_code(code):
    propre = (code or "").strip().upper()[:20]
    if not propre.startswith("K24-") or len(propre) < 8:
        return None

    photo = PhotoGeo.objects.filter(code_suivi=propre).first()
    if photo:
        return {
            "code": propre,
            "type": "Photo sur la carte",
            "titre": photo.titre or f"Photo #{photo.pk}",
            "date": photo.cree_le,
            "statut": photo.get_statut_display(),
            "lien_public": f"/galerie/#photo-{photo.pk}" if photo.statut == PhotoGeo.PUBLIEE else "",
        }

    prop = PulaarProposal.objects.select_related("published_term").filter(code_suivi=propre).first()
    if prop:
        lien = ""
        if prop.published_term_id:
            lien = reverse("pulaar:terme", args=[prop.published_term.slug])
        return {
            "code": propre,
            "type": "Proposition dictionnaire pulaar",
            "titre": prop.term_lemma,
            "date": prop.created_at,
            "statut": prop.get_status_display(),
            "lien_public": lien,
        }

    info = InformationLecteur.objects.filter(code_suivi=propre).first()
    if info:
        return {
            "code": propre,
            "type": "Information envoyée à la rédaction",
            "titre": info.sujet,
            "date": info.cree_le,
            "statut": info.get_statut_display(),
            "lien_public": "",
        }

    releve = ReleveCitoyen.objects.select_related("produit", "lieu").filter(code_suivi=propre).first()
    if releve:
        return {
            "code": propre,
            "type": "Relevé de prix citoyen",
            "titre": f"{releve.produit.nom} — {int(releve.prix)} GNF ({releve.nom_lieu})",
            "date": releve.cree_le,
            "statut": releve.get_statut_display(),
            "lien_public": reverse("prix_produit", args=[releve.produit_id]) if releve.statut == "publie" else "",
        }

    sig = SignalementTerrain.objects.filter(code_suivi=propre).first()
    if sig:
        return {
            "code": propre,
            "type": "Signalement terrain",
            "titre": f"{sig.get_categorie_display()} — {sig.repere} ({sig.nom_zone})",
            "date": sig.cree_le,
            "statut": sig.statut_public_suivi,
            "lien_public": reverse("terrain:carte") if sig.est_visible_public else "",
        }
    return None


@never_cache
@require_GET
def suivi(request, code=""):
    """Suivi anonyme d'une contribution à partir de son code K24-XXXXXXXX (aucune donnée privée)."""
    brut = (code or request.GET.get("code") or "").strip().upper()[:20]
    resultat = _chercher_par_code(brut) if brut else None
    introuvable = bool(brut and resultat is None)
    return render(request, "compte/suivi.html", {
        "code": brut,
        "resultat": resultat,
        "introuvable": introuvable,
    }, status=404 if introuvable else 200)
