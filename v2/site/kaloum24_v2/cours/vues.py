import random
import re
from functools import wraps
from urllib.parse import urlencode

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Exists, OuterRef, Prefetch, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.utils.html import escape
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from kaloum24_v2.pulaar.models import (
    PulaarAudio,
    PulaarDomain,
    PulaarEntry,
    PulaarRoot,
    PulaarSenseDomain,
    PulaarTranslation,
)
from kaloum24_v2.pulaar.slug import cle_recherche
from kaloum24_v2.pulaar.views import _ctx, _seo

from .audio import AudioRefuse, verifier_wav
from .models import Enregistrement, Lecon, Mot, mots_par_lecon, normaliser, peut_editer

SONS = Prefetch("enregistrements", queryset=Enregistrement.objects.filter(actif=True, consentement=True))


def _charger(lecon):
    """Mots de la leçon en une requête (les blocs et les exercices partagent les mêmes objets)."""
    mots = lecon.mots()
    frais = {m.pk: m for m in Mot.objects.filter(pk__in=[m.pk for m in mots]).select_related("source").prefetch_related(SONS)}
    return [frais[m.pk] for m in mots], frais


def _attacher_dictionnaire(mots, utilisateur):
    """Relie en une requête chaque mot (hors phrase) à sa fiche visible du dictionnaire pulaar."""
    cles = {cle_recherche(m.forme) for m in mots if not m.est_phrase and cle_recherche(m.forme)}
    for m in mots:
        m.dico_slug = ""
        m.dico_root_pk = None
        m.dico_root_slug = ""
        m.dico_root_form = ""
    if not cles:
        return 0
    par_cle = {}
    entrees = (
        PulaarEntry.objects.visibles_pour(utilisateur).sans_renvois()
        .filter(search_key__in=cles)
        .select_related("root", "voice")
        .order_by("homonym_index", "id")
    )
    for e in entrees:
        actuel = par_cle.get(e.search_key)
        score = (1 if e.root_id else 0) + (1 if e.voice_id else 0)
        if actuel is None or score > actuel[0]:
            par_cle[e.search_key] = (score, e)
    lies = 0
    for m in mots:
        if m.est_phrase:
            continue
        paire = par_cle.get(cle_recherche(m.forme))
        if not paire:
            continue
        e = paire[1]
        m.dico_slug = e.slug
        if e.root_id:
            m.dico_root_pk = e.root_id
            m.dico_root_slug = e.root.slug
            m.dico_root_form = e.root.form
        lies += 1
    return lies


def _lignes(bloc, frais):
    """Tableau d'un bloc « comparer » ou « labo » : lignes de mots rechargés avec leur son."""
    colonnes = list(bloc.value["colonnes"])
    lignes = []
    for ligne in bloc.value["lignes"]:
        cases = [ligne[f"mot_{i}"] for i in range(1, len(colonnes) + 1)]
        lignes.append({"etiquette": ligne["etiquette"], "cases": [
            {"colonne": c, "mot": frais.get(m.pk) if m else None} for c, m in zip(colonnes, cases)]})
    return colonnes, lignes


def _etapes(lecon, frais):
    etapes = []
    for n, bloc in enumerate(lecon.corps):
        e = {"type": bloc.block_type, "id": f"etape-{n + 1}", "titre": bloc.value["titre"], "texte": bloc.value["texte"]}
        if bloc.block_type in ("comparer", "labo"):
            e["colonnes"], e["lignes"] = _lignes(bloc, frais)
            if bloc.block_type == "labo":
                e["donnees"] = {"colonnes": e["colonnes"], "lignes": [
                    {"etiquette": x["etiquette"], "mots": [c["mot"].en_json() if c["mot"] else None for c in x["cases"]]}
                    for x in e["lignes"]]}
                e["donnees_id"] = f"donnees-{n + 1}"
        elif bloc.block_type == "mots":
            e["mots"] = [frais[m.pk] for m in bloc.value["mots"] if m and m.pk in frais]
        elif bloc.block_type == "dialogue":
            e["repliques"] = [{"qui": r["qui"], "mot": frais[r["phrase"].pk]} for r in bloc.value["repliques"]
                              if r["phrase"] and r["phrase"].pk in frais]
            e["sonore"] = bool(e["repliques"]) and all(r["mot"].son_url for r in e["repliques"])
        else:
            e["linguiste"] = bloc.value["linguiste"]
        etapes.append(e)
    return etapes


@require_GET
def index(request):
    lecons = list(Lecon.objects.visibles_pour(request.user).select_related("module"))
    equipe = peut_editer(request.user)
    if not lecons and not equipe:
        raise Http404("Aucune leçon publiée")
    modules = []
    for rang, lecon in enumerate(lecons, 1):
        lecon.rang = rang
        if not modules or modules[-1]["module"].pk != lecon.module_id:
            modules.append({"module": lecon.module, "lecons": []})
        modules[-1]["lecons"].append(lecon)
    publiees = [x for x in lecons if x.statut == Lecon.PUBLIEE]
    pages_hors_ligne = [reverse("cours:index"), reverse("cours:memento")]
    if publiees:
        pages_hors_ligne.append(reverse("cours:reviser"))
        pages_hors_ligne.extend(x.get_absolute_url() for x in publiees)
    statiques_hors_ligne = [
        static(p) for p in (
            "pulaar/css/pulaar.css",
            "pulaar/js/ecoute.js",
            "pulaar/js/liens.js",
            "pulaar/img/tiadra/tiadra-symbol-color.svg",
            "cours/css/cours.css",
            "cours/js/progres.js",
            "cours/js/jeu.js",
            "cours/js/reviser.js",
            "cours/js/lecon.js",
            "cours/js/accueil.js",
            "cours/js/hors_ligne.js",
        )
    ]
    ctx = {"modules": modules, "equipe": equipe, "section": "cours",
           "hors_ligne": {"pages": pages_hors_ligne, "statiques": statiques_hors_ligne},
           "seo": _seo(request, "Cours de pulaar", reverse("cours:index"),
                       "Apprendre le pular du Fuuta Jaloo : saluer, acheter, compter, puis lire et écrire. Leçons courtes, gratuites, sans compte.",
                       noindex=not bool(publiees))}
    if equipe:
        ids = mots_par_lecon(lecons)
        valides = set(Mot.objects.filter(statut=Mot.VALIDE).values_list("pk", flat=True))
        for lecon in lecons:
            lecon.a_relire = len(set(ids[lecon.pk]) - valides)
        ctx["a_enregistrer"] = Mot.objects.exclude(
            pk__in=Enregistrement.objects.filter(actif=True).values("mot_id")).count()
        ctx["a_valider"] = Mot.objects.exclude(statut=Mot.VALIDE).count()
    return render(request, "cours/index.html", _ctx(request, **ctx))


@require_GET
def lecon(request, slug):
    obj = get_object_or_404(Lecon.objects.visibles_pour(request.user).select_related("module"), slug=slug)
    mots, frais = _charger(obj)
    nb_mots_dico = _attacher_dictionnaire(mots, request.user)
    exercices = list(obj.exercices.select_related("mot", "autre", "faux_1", "faux_2"))
    for ex in exercices:
        ex.mot, ex.autre = frais[ex.mot_id], frais.get(ex.autre_id)
        ex.faux_1, ex.faux_2 = frais.get(ex.faux_1_id), frais.get(ex.faux_2_id)
    suite = list(Lecon.objects.visibles_pour(request.user).select_related("module"))
    rang = next(i for i, x in enumerate(suite) if x.pk == obj.pk)
    sources = {}
    for m in mots:
        if not m.est_phrase:
            sources.setdefault(m.source, []).append(m)
    return render(request, "cours/lecon.html", _ctx(
        request, lecon=obj, etapes=_etapes(obj, frais), section="cours",
        exercices=[ex.en_json(mots) for ex in exercices if ex.jouable()],
        mots_json=[m.en_json() for m in mots], suivante=suite[rang + 1] if rang + 1 < len(suite) else None,
        nb_mots_dico=nb_mots_dico,
        sources=sources.items(), phrases=[m for m in mots if m.est_phrase], rang=rang + 1, equipe=peut_editer(request.user), restants=[m for m in mots if not m.est_valide],
        sans_son=[m for m in mots if not m.son_url],
        seo=_seo(request, f"{obj.titre_fr} — cours de pulaar", obj.get_absolute_url(), f"À la fin, tu sauras {obj.objectif}.",
                 noindex=obj.statut != Lecon.PUBLIEE)))


@require_GET
def memento(request):
    """Mémento grammatical synthétique (tableaux de référence, Feccere 6)."""
    pronoms = [
        ("1re sg", "mi", "miɗo", "lan", "min", "an / am"),
        ("2e sg", "a", "hiɗa", "ma", "an", "maa"),
        ("3e sg", "o", "himo", "mo", "kanko", "makko"),
        ("1re pl excl.", "men", "meɗen", "men", "menen", "amen"),
        ("1re pl incl.", "en", "hiɗen", "en", "enen", "me'en"),
        ("2e pl", "on", "hiɗon", "on", "onon", "mon"),
        ("3e pl", "ɓe", "hiɓe", "ɓe", "kamɓe", "maɓɓe"),
    ]
    alternances = [
        ("f", "p", "—", "fayannde → payanɗe (marmite)"),
        ("s", "c", "—", "sonndu → colli (oiseau)"),
        ("h", "k", "—", "horde → kore (calebasse)"),
        ("w", "b", "mb", "warugol → ɓe ngarii (venir)"),
        ("r", "d", "nd", "rawandu → dawaaɗi (chien)"),
        ("y", "j", "nj", "yahugol → ɓe njahii (aller)"),
    ]
    extensions = [
        ("-an-", "Bénéfactif (gollanande)", "faire pour quelqu'un", "winndangol"),
        ("-it- / -t-", "Répétitif / réversif (fillitagol)", "refaire ou inverser", "udditugol"),
        ("-in-", "Causatif (waɗingol)", "faire faire", "janngingol"),
        ("-ir-", "Instrumental / manière", "faire avec", "taƴirgol"),
        ("-id- / -d-", "Associatif", "faire ensemble", "golldugol"),
        ("-ndir-", "Réciproque", "l'un l'autre", "pottindirgol"),
        ("-inkin-", "Simulation (nannkikinaagol)", "faire semblant", "nawninkinaagol"),
        ("-or-", "Modal moyen", "se servir de", "huutorgol"),
        ("-oy-", "Allatif", "aller faire ailleurs", "soodoygol"),
    ]
    ideophones = [
        ("cer", "parfaitement propre, pur", "laaɓi cer"),
        ("tal", "blanc éclatant", "dani tal"),
        ("kik", "noir comme du charbon", "ɓawli kik"),
        ("coy", "rouge vif", "woɗi coy"),
        ("tep", "plein à ras bord", "heewi tep"),
        ("kor", "tout sec", "yoori kor"),
        ("foyen", "très léger", "hoyfi foyen"),
        ("pos", "éclaté net", "fusi pos"),
        ("ñila", "très mince", "sewi ñila"),
        ("ter", "exactement égal", "foti ter"),
        ("pet", "exactement, un seul tout pile", "gooto pet"),
    ]
    nombres = [
        ("100", "teemedere"),
        ("200", "teemeɗɗe ɗiɗi"),
        ("1 000", "wuluure (ujunere)"),
        ("10 000", "guluuji sappo"),
        ("20 000", "guluuji noogay"),
        ("100 000", "guluuji teemedere"),
        ("1 000 000", "miliyon"),
        ("1 000 000 000", "miliyar"),
    ]
    return render(
        request,
        "cours/memento.html",
        _ctx(
            request,
            section="cours",
            pronoms=pronoms,
            alternances=alternances,
            extensions=extensions,
            ideophones=ideophones,
            nombres=nombres,
            seo=_seo(
                request,
                "Mémento grammatical — cours de pulaar",
                reverse("cours:memento"),
                "Tableaux de référence du pular du Fuuta Jaloo : pronoms personnels, alternance consonantique, extensions verbales, idéophones et grands nombres.",
            ),
        ),
    )


@require_GET
def reviser(request):
    """Les mots dus sont choisis dans le navigateur : aucun suivi n'est envoyé au site."""
    ids = {i for liste in mots_par_lecon(Lecon.objects.visibles_pour(request.user)).values() for i in liste}
    if not ids:
        raise Http404("Aucune leçon publiée")
    mots = Mot.objects.filter(pk__in=ids).prefetch_related(SONS)
    return render(request, "cours/reviser.html", _ctx(
        request, mots_json=[m.en_json() for m in mots], section="cours",
        seo=_seo(request, "Réviser — cours de pulaar", reverse("cours:reviser"), noindex=True)))


MODES_ENTRAINEMENT = [
    ("mix", "Mélange"),
    ("sens", "Pulaar → Français"),
    ("mot", "Français → Pulaar"),
    ("ecrire", "Écrire en pulaar"),
]
LONGUEURS_ENTRAINEMENT = [5, 10, 15]


def _mot_dico_json(entree):
    """Convertit une entrée du dictionnaire (avec traductions fra préchargées) au format K24Jeu."""
    trads = [t.term.strip() for t in entree.translations.all() if t.language_code == "fra" and t.term.strip()]
    if not trads:
        return None
    audios = list(entree.audios.all())
    son = audios[0].audio.file.url if audios and audios[0].audio_id else ""
    infos = []
    if entree.pos_id:
        infos.append(entree.pos.name_fr)
    if entree.voice_id:
        infos.append(entree.voice.name_fr)
    if entree.root_id:
        infos.append(f"√{entree.root.form}")
    return {
        "id": entree.pk,
        "nature": "mot",
        "forme": entree.lemma,
        "html": escape(entree.lemma),
        "sens": trads[0],
        "son": son,
        "explication": f"{entree.lemma}\u00a0: {trads[0]}." + (f" ({', '.join(infos)})" if infos else ""),
    }


def _construire_exercices_dico(candidats, mode, nombre, distracteurs=None):
    """Génère une série d'exercices dynamiques compatibles avec K24Jeu.lancer."""
    if not candidats:
        return []
    tire = random.sample(candidats, min(nombre, len(candidats)))
    pool = list(candidats)
    vus = {m["id"] for m in pool}
    for d in (distracteurs or []):
        if d["id"] not in vus:
            pool.append(d)
            vus.add(d["id"])
    exercices = []
    for i, m in enumerate(tire):
        if mode == "mix":
            t = "ecrire" if (i % 4 == 3) else ("sens" if i % 2 == 0 else "mot")
        else:
            t = mode
        if t in ("sens", "mot"):
            autres = [x for x in pool if x["id"] != m["id"] and cle_recherche(x["sens"]) != cle_recherche(m["sens"])]
            if len(autres) < 1:
                t = "ecrire"
        ex = {
            "id": f"d{m['id']}-{t}",
            "type": t,
            "mot": m,
            "explication": m["explication"],
        }
        if t == "sens":
            choisis = random.sample(autres, min(3, len(autres)))
            ex["consigne"] = "Que veut dire ce mot\u00a0?"
            ex["juste"] = str(m["id"])
            ex["choix"] = [{"v": str(x["id"]), "t": x["sens"], "ff": False} for x in [m] + choisis]
        elif t == "mot":
            choisis = random.sample(autres, min(3, len(autres)))
            ex["consigne"] = "Quel mot correspond à ce sens\u00a0?"
            ex["juste"] = str(m["id"])
            ex["choix"] = [{"v": str(x["id"]), "t": x["forme"], "ff": True} for x in [m] + choisis]
        else:
            ex["consigne"] = "Écris ce mot en pulaar."
            ex["juste"] = m["forme"]
        exercices.append(ex)
    return exercices


@never_cache
@require_GET
def entrainer(request):
    """Exercices dynamiques tirés du dictionnaire pulaar (domaine, racine ou ensemble du lexique)."""
    a_trad_fr = Exists(PulaarTranslation.objects.filter(entry_id=OuterRef("pk"), language_code="fra"))
    base = (
        PulaarEntry.objects.visibles_pour(request.user)
        .sans_renvois()
        .filter(a_trad_fr)
    )
    dom_ids = set(base.exclude(domain_id=None).values_list("domain_id", flat=True).distinct())
    dom_ids.update(
        PulaarSenseDomain.objects.filter(sense__entry__in=base)
        .values_list("domain_id", flat=True)
        .distinct()
    )
    domaines = list(PulaarDomain.objects.filter(pk__in=dom_ids).order_by("name"))

    domaine_slug = (request.GET.get("domaine") or "").strip()
    domaine_obj = next((d for d in domaines if d.slug == domaine_slug), None) if domaine_slug else None

    racine_param = (request.GET.get("racine") or "").strip()
    racine_obj = None
    if racine_param:
        m_pk = re.match(r"^(\d+)(?:-|$)", racine_param)
        if m_pk:
            racine_obj = PulaarRoot.objects.filter(pk=int(m_pk.group(1))).first()

    mode = (request.GET.get("mode") or "mix").strip()
    if mode not in {k for k, _ in MODES_ENTRAINEMENT}:
        mode = "mix"
    try:
        nombre = int(request.GET.get("n") or 10)
    except ValueError:
        nombre = 10
    if nombre not in LONGUEURS_ENTRAINEMENT:
        nombre = 10

    pref_trads = Prefetch(
        "translations",
        queryset=PulaarTranslation.objects.filter(language_code="fra").order_by("sort_order", "id"),
    )
    pref_audios = Prefetch(
        "audios",
        queryset=PulaarAudio.objects.filter(consent_given=True).select_related("audio").order_by("sort_order", "id"),
    )
    qs = base.select_related("pos", "voice", "root").prefetch_related(pref_trads, pref_audios)
    if racine_obj is not None:
        qs = qs.filter(root=racine_obj)
    elif domaine_obj is not None:
        sense_entry_ids = PulaarSenseDomain.objects.filter(domain=domaine_obj).values("sense__entry_id")
        qs = qs.filter(Q(domain=domaine_obj) | Q(pk__in=sense_entry_ids))

    candidats = [m for e in qs.order_by("?")[:200] if (m := _mot_dico_json(e))]
    distracteurs = []
    if 0 < len(candidats) < 8:
        ids_exclus = [m["id"] for m in candidats]
        sup_qs = (
            base.exclude(pk__in=ids_exclus)
            .select_related("pos", "voice", "root")
            .prefetch_related(pref_trads, pref_audios)
            .order_by("?")[:30]
        )
        distracteurs = [m for e in sup_qs if (m := _mot_dico_json(e))]

    exercices = _construire_exercices_dico(candidats, mode, nombre, distracteurs=distracteurs)
    return render(
        request,
        "cours/entrainer.html",
        _ctx(
            request,
            section="cours",
            domaines=domaines,
            domaine_actif=domaine_obj,
            racine_active=racine_obj,
            modes=MODES_ENTRAINEMENT,
            mode_actif=mode,
            longueurs=LONGUEURS_ENTRAINEMENT,
            nombre_actif=nombre,
            nb_disponibles=len(candidats),
            exercices_json=exercices,
            seo=_seo(
                request,
                "S'entraîner avec le dictionnaire — cours de pulaar",
                reverse("cours:entrainer"),
                "Exercices dynamiques tirés du dictionnaire pulaar : QCM pulaar-français, français-pulaar et écriture.",
                noindex=True,
            ),
        ),
    )


# --- Studio : validation et enregistrement des mots, réservés à l'équipe -----------------------------

def equipe_seulement(vue):
    @wraps(vue)
    def enveloppe(request, *args, **kwargs):
        if not request.user.is_authenticated:
            if request.method == "POST":
                return JsonResponse({"erreur": "Ta session a expiré. Reconnecte-toi, puis reprends à ce mot."}, status=401)
            return redirect(f"{reverse('wagtailadmin_login')}?{urlencode({'next': request.get_full_path()})}")
        if not peut_editer(request.user):
            raise PermissionDenied
        return vue(request, *args, **kwargs)
    return never_cache(enveloppe)


def _ordre_studio():
    """Mots dans l'ordre des leçons, puis ceux qui ne servent à aucune."""
    ordre, lecons = {}, {}
    toutes = list(Lecon.objects.select_related("module"))
    ids = mots_par_lecon(toutes)
    for obj in toutes:
        for i in ids[obj.pk]:
            ordre.setdefault(i, len(ordre))
            lecons.setdefault(i, obj.titre_fr)
    mots = list(Mot.objects.select_related("source").prefetch_related(SONS))
    mots.sort(key=lambda m: (ordre.get(m.pk, 10 ** 6), m.forme))
    return [(m, lecons.get(m.pk, "Hors leçon")) for m in mots]


@equipe_seulement
@require_GET
def studio(request):
    donnees = [{**m.en_json(), "statut": m.statut, "remarque": m.remarque, "source": m.source.name, "page": m.page,
                "lecon": titre} for m, titre in _ordre_studio()]
    return render(request, "cours/studio.html", _ctx(
        request, mots_json=donnees, section="cours", locuteur=request.user.get_full_name() or "",
        seo=_seo(request, "Studio — cours de pulaar", reverse("cours:studio"), noindex=True)))


def _provenance(mot):
    """Courte, pour tenir sur une ligne au téléphone : « Oumar Bah, p. 12 » ou « Modèle : Diallo p. 7 »."""
    if mot.est_phrase:
        return mot.page[:1].upper() + mot.page[1:]
    auteur = re.search(r"\(([^()]+)\)\s*$", mot.source.name)
    return f"{auteur.group(1) if auteur else mot.source.name}, {mot.page}"


@equipe_seulement
@require_GET
def studio_relire(request, slug):
    """Tous les mots et toutes les phrases d'une leçon sur une page, pour les relire d'un trait."""
    obj = get_object_or_404(Lecon, slug=slug)
    mots, _ = _charger(obj)
    suite = list(Lecon.objects.select_related("module"))
    rang = next(i for i, x in enumerate(suite) if x.pk == obj.pk)
    return render(request, "cours/relire.html", _ctx(
        request, lecon=obj, section="cours", suivante=suite[rang + 1] if rang + 1 < len(suite) else None,
        mots_json=[{**m.en_json(), "statut": m.statut, "remarque": m.remarque, "page": _provenance(m)} for m in mots],
        admin_url=reverse(Lecon.snippet_viewset.get_url_name("edit"), args=[obj.pk]) if request.user.has_perm("cours.change_lecon") else "",
        seo=_seo(request, f"Relire : {obj.titre_fr}", reverse("cours:studio_relire", args=[slug]), noindex=True)))


@equipe_seulement
@require_POST
def studio_valider_lecon(request, slug):
    """« Tout le reste est juste » : seules les fiches affichées, encore à valider et de cette leçon."""
    obj = get_object_or_404(Lecon, slug=slug)
    vues = {int(x) for x in request.POST.getlist("mots") if x.isdigit()}
    valides = []
    with transaction.atomic():
        for mot in obj.mots():
            if mot.pk in vues and mot.statut == Mot.A_VALIDER:
                mot.valider(request.user)
                valides.append(mot.pk)
    return JsonResponse({"valides": valides})


@equipe_seulement
@require_POST
def studio_avis(request, pk):
    """« Ce mot est juste » ou « Il y a une erreur » (avec une remarque)."""
    mot = get_object_or_404(Mot, pk=pk)
    avis, retirees = request.POST.get("avis"), []
    if avis == Mot.VALIDE:
        mot.remarque = ""
        mot.save(update_fields=["remarque"])
        mot.valider(request.user)
    elif avis == Mot.A_CORRIGER:
        remarque = request.POST.get("remarque", "").strip()[:500]
        if not remarque:
            return JsonResponse({"erreur": "Écris ce qui ne va pas, même en deux mots."}, status=400)
        mot.statut, mot.remarque, mot.valide_par, mot.valide_le = Mot.A_CORRIGER, remarque, None, None
        mot.save(update_fields=["statut", "remarque", "valide_par", "valide_le"])
        retirees = mot.depublier_lecons()
    elif avis == "corrige":
        # Une phrase du cours se réécrit sur place. La forme d'un mot cite la page d'un livre : seul son sens se corrige ici.
        if not mot.est_phrase and normaliser(request.POST.get("forme", "")) != mot.forme:
            return JsonResponse({"erreur": "Pour un mot, signale l'erreur : sa page dans le livre est à revoir aussi."}, status=400)
        try:
            mot.corriger(request.POST.get("forme", ""), request.POST.get("sens", ""), request.user)
        except ValidationError as e:
            return JsonResponse({"erreur": " ".join(e.messages)}, status=400)
        mot = Mot.objects.prefetch_related(SONS).get(pk=mot.pk)
    else:
        return JsonResponse({"erreur": "Réponse inconnue."}, status=400)
    return JsonResponse({"statut": mot.statut, "remarque": mot.remarque, "lecons_retirees": retirees,
                         **({"mot": mot.en_json()} if avis == "corrige" else {})})


@equipe_seulement
@require_POST
def studio_enregistrer(request, pk):
    """Garder un enregistrement : la personne confirme en même temps que le mot et son sens sont justes."""
    mot = get_object_or_404(Mot, pk=pk)
    locuteur = request.POST.get("locuteur", "").strip()[:120]
    if not locuteur:
        return JsonResponse({"erreur": "Indique le nom de la personne qui parle."}, status=400)
    if request.POST.get("consentement") != "oui":
        return JsonResponse({"erreur": "Il faut l'accord de la personne qui parle pour diffuser sa voix."}, status=400)
    try:
        octets, duree = verifier_wav(request.FILES.get("son"), phrase=mot.est_phrase)
    except AudioRefuse as e:
        return JsonResponse({"erreur": str(e)}, status=400)
    with transaction.atomic():
        Mot.objects.select_for_update().get(pk=mot.pk)
        mot.enregistrements.filter(actif=True).update(actif=False)
        e = Enregistrement(mot=mot, duree_ms=duree, locuteur=locuteur, consentement=True, cree_par=request.user)
        fichier = ContentFile(octets)
        fichier.content_type = "audio/wav"  # le bucket refuse tout type hors de sa liste : ne pas le laisser deviner
        e.fichier.save("son.wav", fichier, save=False)
        e.save()
        mot.remarque = ""
        mot.save(update_fields=["remarque"])
        mot.valider(request.user)
    return JsonResponse({"statut": mot.statut, "son": e.fichier.url})


