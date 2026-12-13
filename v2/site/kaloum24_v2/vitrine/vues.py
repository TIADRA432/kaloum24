"""Pages publiques de la vitrine des métiers (routes de VitrinesPage)."""
from collections import Counter

from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404

from .formats import GRANDE, GRILLE
from .models import Metier, Realisation, Vitrine

PAR_PAGE = 24
PARTAGE = "fill-1200x630|format-jpeg|jpegquality-80"  # JPEG pour les aperçus WhatsApp ; source déjà sans métadonnées


def _rendu(image, spec):
    try:
        return image.get_rendition(spec)
    except Exception:
        return None


def carte(r):
    """Réalisation → données d'une vignette de grille."""
    photo = r.photos.all()[0]
    rendu = _rendu(photo.image, GRILLE)
    return {"r": r, "url": rendu.url if rendu else "", "l": rendu.width if rendu else 480,
            "h": rendu.height if rendu else 360, "nb_photos": len(r.photos.all())}


def _page(request, qs):
    paginator = Paginator(qs, PAR_PAGE)
    page = paginator.get_page(request.GET.get("page"))
    page.cartes = [carte(r) for r in page.object_list]
    return page


def _base(page, request):
    return page.get_full_url(request) or page.url


def _requete_sans_page(request):
    params = request.GET.copy()
    params.pop("page", None)
    return params.urlencode()


def accueil(page, request):
    q = (request.GET.get("q") or "").strip()[:80]
    visibles = Realisation.objects.visibles()
    compte = Counter(visibles.values_list("metier_id", flat=True))
    metiers = list(Metier.objects.filter(actif=True).select_related("domaine"))
    for m in metiers:
        m.nb = compte.get(m.pk, 0)
    qs = visibles.avec_photos(GRILLE).order_by("-cree_le")
    if q:
        qs = qs.filter(Q(titre__icontains=q) | Q(description__icontains=q) | Q(vitrine__nom__icontains=q)
                       | Q(vitrine__quartier__icontains=q) | Q(metier__nom__icontains=q)
                       | Q(valeurs__libelle__icontains=q)).distinct()
    return page.render(request, template="vitrine/accueil.html", context_overrides={
        "metiers": metiers, "q": q, "resultats": _page(request, qs), "total": sum(compte.values()),
        "base_url": page.url, "requete": _requete_sans_page(request),
    })


def metier(page, request, slug):
    m = get_object_or_404(Metier.objects.select_related("domaine"), slug=slug, actif=True)
    caracs = list(m.caracteristiques.prefetch_related("valeurs"))
    valeurs_metier = {v.pk: v for c in caracs for v in c.valeurs.all()}
    choisies = set()
    for brut in request.GET.getlist("v"):
        if brut.isdigit() and int(brut) in valeurs_metier:
            choisies.add(int(brut))
    quartier = (request.GET.get("quartier") or "").strip()[:80]
    verifiees = request.GET.get("verifiees") == "1"

    base = Realisation.objects.visibles().filter(metier=m)
    quartiers = sorted(set(base.values_list("vitrine__quartier", flat=True)) - {""})
    qs = base
    for c in caracs:  # ET entre caractéristiques, OU entre valeurs d'une même caractéristique
        groupe = [v.pk for v in c.valeurs.all() if v.pk in choisies]
        if groupe:
            qs = qs.filter(pk__in=Realisation.objects.filter(valeurs__in=groupe).values("pk"))
    if quartier:
        qs = qs.filter(vitrine__quartier__iexact=quartier)
    if verifiees:
        qs = qs.filter(vitrine__verifiee=True)
    qs = qs.avec_photos(GRILLE).order_by("-cree_le")
    return page.render(request, template="vitrine/metier.html", context_overrides={
        "metier": m, "caracs": caracs, "choisies": choisies, "quartier": quartier, "quartiers": quartiers,
        "verifiees": verifiees, "filtre": bool(choisies or quartier or verifiees), "resultats": _page(request, qs),
        "canonique": f"{_base(page, request)}{m.slug}/", "base_url": page.url, "requete": _requete_sans_page(request),
    })


def vitrine(page, request, slug):
    v = get_object_or_404(Vitrine.objects.prefetch_related("metiers", "catalogues"), slug=slug, publiee=True)
    reals = list(Realisation.objects.visibles().filter(vitrine=v).avec_photos(GRILLE, PARTAGE)
                 .order_by("catalogue__sort_order", "-cree_le"))
    sections = []
    for cat in v.catalogues.all():
        cartes = [carte(r) for r in reals if r.catalogue_id == cat.pk]
        if cartes:
            sections.append({"titre": cat.titre, "description": cat.description, "cartes": cartes})
    sans = [carte(r) for r in reals if r.catalogue_id is None]
    if sans:
        sections.append({"titre": "Réalisations" if not sections else "Autres réalisations", "cartes": sans})
    og = _rendu(reals[0].photos.all()[0].image, PARTAGE) if reals else None
    return page.render(request, template="vitrine/vitrine.html", context_overrides={
        "vitrine": v, "sections": sections, "nb": len(reals),
        "whatsapp": v.lien_whatsapp("Bonjour, j'ai vu votre vitrine sur Kaloum24."),
        "canonique": f"{_base(page, request)}pro/{v.slug}/", "og_photo": og, "base_url": page.url,
    })


def realisation(page, request, pk):
    try:
        r = (Realisation.objects.visibles().avec_photos(GRILLE, GRANDE, PARTAGE)
             .prefetch_related("valeurs__caracteristique", "vitrine__metiers").get(pk=pk))
    except Realisation.DoesNotExist:
        raise Http404
    photos = []
    for p in r.photos.all():
        grande, petite = _rendu(p.image, GRANDE), _rendu(p.image, GRILLE)
        if grande and petite:
            photos.append({"grande": grande, "petite": petite})
    canonique = f"{_base(page, request)}realisation/{r.pk}/"
    autres = (Realisation.objects.visibles().filter(vitrine=r.vitrine).exclude(pk=r.pk)
              .avec_photos(GRILLE).order_by("-cree_le")[:6])
    return page.render(request, template="vitrine/realisation.html", context_overrides={
        "realisation": r, "vitrine": r.vitrine, "photos": photos, "caracs": r.caracteristiques_affichees(),
        "autres": [carte(a) for a in autres],
        "whatsapp": r.vitrine.lien_whatsapp(f"Bonjour, j'ai vu votre réalisation « {r.titre} » sur Kaloum24 : {canonique}"),
        "canonique": canonique, "og_photo": _rendu(r.photos.all()[0].image, PARTAGE), "base_url": page.url,
    })
