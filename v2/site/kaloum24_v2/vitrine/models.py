"""Vitrine des métiers : des professionnels (couture, coiffure, maquillage…) montrent leurs réalisations.

Modèle « orienté objet » piloté par les données : une seule classe Réalisation ; chaque Métier
déclare dans l'admin ses Caractéristiques et leurs Valeurs (listes fermées). Ajouter un métier
ne demande ni code ni déploiement. Voir docs/PLAN_VITRINE.md.
"""
import re
from urllib.parse import quote

from django import forms
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Count, Prefetch
from django.utils.text import slugify
from modelcluster.fields import ParentalKey, ParentalManyToManyField
from modelcluster.models import ClusterableModel
from wagtail.admin.forms import WagtailAdminModelForm
from wagtail.admin.panels import FieldPanel, FieldRowPanel, HelpPanel, InlinePanel, MultiFieldPanel
from wagtail.contrib.routable_page.models import RoutablePageMixin, path
from wagtail.images import get_image_model_string
from wagtail.models import Orderable, Page

SLUGS_RESERVES = {"pro", "realisation", "recherche", "admin"}


def _slug_unique(modele, base, pk=None, longueur=60):
    racine = (slugify(base) or "vitrine")[:longueur].strip("-")
    candidat, n = racine, 2
    while modele.objects.filter(slug=candidat).exclude(pk=pk).exists() or candidat in SLUGS_RESERVES:
        candidat, n = f"{racine}-{n}", n + 1
    return candidat


class Domaine(models.Model):
    nom = models.CharField("nom", max_length=80, unique=True)
    ordre = models.PositiveSmallIntegerField("ordre", default=0)

    panels = [FieldPanel("nom"), FieldPanel("ordre")]

    class Meta:
        ordering = ["ordre", "nom"]
        verbose_name = "domaine"

    def __str__(self):
        return self.nom


class Metier(models.Model):
    domaine = models.ForeignKey(Domaine, on_delete=models.PROTECT, related_name="metiers", verbose_name="domaine")
    nom = models.CharField("nom", max_length=80, unique=True)
    slug = models.SlugField("adresse", max_length=80, unique=True, blank=True,
                            help_text="Laisser vide : rempli à partir du nom.")
    description = models.TextField("description", blank=True, max_length=400)
    ordre = models.PositiveSmallIntegerField("ordre", default=0)
    actif = models.BooleanField("visible sur le site", default=True)

    panels = [FieldPanel("domaine"), FieldPanel("nom"), FieldPanel("slug"), FieldPanel("description"),
              FieldRowPanel([FieldPanel("ordre"), FieldPanel("actif")])]

    class Meta:
        ordering = ["domaine__ordre", "ordre", "nom"]
        verbose_name = "métier"

    def __str__(self):
        return self.nom

    def clean(self):
        if self.slug in SLUGS_RESERVES:
            raise ValidationError({"slug": "Cette adresse est réservée."})

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _slug_unique(Metier, self.nom, self.pk)
        super().save(*args, **kwargs)


class Caracteristique(ClusterableModel):
    metier = models.ForeignKey(Metier, on_delete=models.CASCADE, related_name="caracteristiques",
                               verbose_name="métier")
    libelle = models.CharField("libellé", max_length=80, help_text="Ex. : Tissu, Type de tenue, Occasion.")
    choix_multiple = models.BooleanField("plusieurs valeurs possibles", default=True)
    ordre = models.PositiveSmallIntegerField("ordre", default=0)

    panels = [FieldPanel("metier"), FieldPanel("libelle"),
              FieldRowPanel([FieldPanel("choix_multiple"), FieldPanel("ordre")]),
              InlinePanel("valeurs", heading="Valeurs possibles", label="valeur")]

    class Meta:
        ordering = ["metier__ordre", "ordre", "libelle"]
        verbose_name = "caractéristique"
        constraints = [models.UniqueConstraint(fields=["metier", "libelle"], name="vitrine_carac_unique")]

    def __str__(self):
        return f"{self.metier} › {self.libelle}"


class Valeur(Orderable):
    caracteristique = ParentalKey(Caracteristique, on_delete=models.CASCADE, related_name="valeurs")
    libelle = models.CharField("valeur", max_length=80)

    panels = [FieldPanel("libelle")]

    class Meta(Orderable.Meta):
        verbose_name = "valeur"

    def __str__(self):
        return f"{self.caracteristique} : {self.libelle}"


def numero_whatsapp(texte):
    """« 621 00 00 00 », « +224 621… », « 00224… » → « 224621000000 » (format wa.me), ou « »."""
    chiffres = re.sub(r"\D", "", texte or "")
    if chiffres.startswith("00"):
        chiffres = chiffres[2:]
    if len(chiffres) == 9 and chiffres.startswith("6"):  # mobile guinéen sans indicatif
        chiffres = "224" + chiffres
    return chiffres if 10 <= len(chiffres) <= 15 else ""


class Vitrine(ClusterableModel):
    nom = models.CharField("nom commercial", max_length=120)
    slug = models.SlugField("adresse", max_length=80, unique=True, blank=True,
                            help_text="Laisser vide : rempli à partir du nom.")
    metiers = ParentalManyToManyField(Metier, related_name="vitrines", verbose_name="métiers")
    presentation = models.TextField("présentation", max_length=1200, blank=True)
    quartier = models.CharField("quartier", max_length=80, help_text="Ex. : Kipé, Madina, Hamdallaye.")
    ville = models.CharField("ville", max_length=80, default="Conakry")
    atelier = models.BooleanField("reçoit dans un atelier ou un salon", default=False)
    a_domicile = models.BooleanField("reçoit à domicile", default=False)
    se_deplace = models.BooleanField("se déplace chez le client", default=False)
    horaires = models.CharField("horaires", max_length=120, blank=True)
    langues = models.CharField("langues parlées", max_length=120, blank=True, help_text="Ex. : pular, soussou, français.")
    whatsapp = models.CharField("WhatsApp", max_length=30, blank=True)
    telephone = models.CharField("téléphone", max_length=30, blank=True)
    consentement_contact = models.BooleanField(
        "accord pour publier le contact", default=False,
        help_text="Sans cette case, ni le WhatsApp ni le téléphone ne sont affichés.")
    verifiee = models.BooleanField("vérifiée par la rédaction", default=False,
                                   help_text="Cocher seulement après avoir rencontré la personne ou vu son activité.")
    verifiee_le = models.DateField("vérifiée le", null=True, blank=True)
    publiee = models.BooleanField("publiée", default=False)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    panels = [
        MultiFieldPanel([FieldPanel("nom"), FieldPanel("slug"), FieldPanel("metiers", widget=forms.CheckboxSelectMultiple), FieldPanel("presentation")],
            heading="Activité"),
        MultiFieldPanel([FieldRowPanel([FieldPanel("quartier"), FieldPanel("ville")]),
                         FieldRowPanel([FieldPanel("atelier"), FieldPanel("a_domicile"), FieldPanel("se_deplace")]),
                         FieldPanel("horaires"), FieldPanel("langues")], heading="Où et quand"),
        MultiFieldPanel([FieldRowPanel([FieldPanel("whatsapp"), FieldPanel("telephone")]),
                         FieldPanel("consentement_contact")], heading="Contact"),
        InlinePanel("catalogues", heading="Catalogues (facultatif)", label="catalogue"),
        MultiFieldPanel([FieldRowPanel([FieldPanel("verifiee"), FieldPanel("verifiee_le")]), FieldPanel("publiee")],
                        heading="Publication"),
    ]

    class Meta:
        ordering = ["nom"]
        verbose_name = "vitrine"

    def __str__(self):
        return self.nom

    def clean(self):
        if self.whatsapp and not numero_whatsapp(self.whatsapp):
            raise ValidationError({"whatsapp": "Numéro non reconnu : écrire par exemple 621 00 00 00 ou +224 621 00 00 00."})
        if self.verifiee and not self.verifiee_le:
            raise ValidationError({"verifiee_le": "Indiquer la date de vérification."})

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _slug_unique(Vitrine, self.nom, self.pk)
        super().save(*args, **kwargs)

    @property
    def contact_public(self):
        return self.consentement_contact and bool(numero_whatsapp(self.whatsapp) or self.telephone)

    def lien_whatsapp(self, message=""):
        numero = numero_whatsapp(self.whatsapp)
        if not (self.consentement_contact and numero):
            return ""
        return f"https://wa.me/{numero}" + (f"?text={quote(message)}" if message else "")

    @property
    def lieu(self):
        return ", ".join(x for x in (self.quartier, self.ville) if x)

    @property
    def accueil(self):
        modes = [m for m, actif in (("atelier ou salon", self.atelier), ("à domicile", self.a_domicile),
                                    ("se déplace", self.se_deplace)) if actif]
        return " · ".join(modes)


class Catalogue(Orderable):
    vitrine = ParentalKey(Vitrine, on_delete=models.CASCADE, related_name="catalogues")
    titre = models.CharField("titre", max_length=120, help_text="Ex. : Collection Tabaski, Mariages.")
    description = models.CharField("description", max_length=300, blank=True)

    panels = [FieldPanel("titre"), FieldPanel("description")]

    class Meta(Orderable.Meta):
        verbose_name = "catalogue"

    def __str__(self):
        return f"{self.vitrine} — {self.titre}"


class RealisationQuerySet(models.QuerySet):
    def visibles(self):
        """Publiée, vitrine publiée, métier actif, au moins une photo."""
        return (self.filter(publiee=True, vitrine__publiee=True, metier__actif=True)
                .annotate(nb_photos=Count("photos")).filter(nb_photos__gt=0))

    def avec_photos(self, *specs):
        from wagtail.images import get_image_model

        images = get_image_model().objects.prefetch_renditions(*specs)
        photos = RealisationPhoto.objects.order_by("sort_order").prefetch_related(Prefetch("image", queryset=images))
        return self.select_related("vitrine", "metier").prefetch_related(Prefetch("photos", queryset=photos))


class RealisationForm(WagtailAdminModelForm):
    """Valeurs présentées « Métier › Caractéristique : valeur » et contrôlées par rapport au métier."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        champ = self.fields.get("valeurs")
        if champ is not None:
            qs = Valeur.objects.select_related("caracteristique__metier").order_by(
                "caracteristique__metier__ordre", "caracteristique__metier__nom", "caracteristique__ordre",
                "caracteristique__libelle", "sort_order")
            if self.instance.pk and self.instance.metier_id:
                qs = qs.filter(caracteristique__metier_id=self.instance.metier_id)
            champ.queryset = qs
            champ.label_from_instance = lambda v: f"{v.caracteristique.metier.nom} › {v.caracteristique.libelle} : {v.libelle}"

    def clean(self):
        donnees = super().clean()
        metier, valeurs = donnees.get("metier"), donnees.get("valeurs") or []
        if metier is not None:
            etrangeres = [v for v in valeurs if v.caracteristique.metier_id != metier.pk]
            if etrangeres:
                self.add_error("valeurs", "Valeurs d'un autre métier : " + ", ".join(v.libelle for v in etrangeres) + ".")
        par_carac = {}
        for v in valeurs:
            par_carac.setdefault(v.caracteristique, []).append(v)
        for carac, choisies in par_carac.items():
            if not carac.choix_multiple and len(choisies) > 1:
                self.add_error("valeurs", f"« {carac.libelle} » n'accepte qu'une seule valeur.")
        return donnees


class Realisation(ClusterableModel):
    vitrine = models.ForeignKey(Vitrine, on_delete=models.CASCADE, related_name="realisations", verbose_name="vitrine")
    metier = models.ForeignKey(Metier, on_delete=models.PROTECT, related_name="realisations", verbose_name="métier")
    catalogue = models.ForeignKey(Catalogue, on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name="realisations", verbose_name="catalogue")
    titre = models.CharField("titre", max_length=140)
    description = models.TextField("description", max_length=1000, blank=True)
    valeurs = ParentalManyToManyField(Valeur, blank=True, related_name="realisations", verbose_name="caractéristiques")
    prix_min = models.PositiveIntegerField("prix à partir de (GNF)", null=True, blank=True)
    prix_max = models.PositiveIntegerField("prix jusqu'à (GNF)", null=True, blank=True)
    accord_personnes = models.BooleanField(
        "les personnes reconnaissables sur les photos sont d'accord", default=False,
        help_text="Obligatoire pour publier (clientes coiffées, maquillées, habillées…).")
    publiee = models.BooleanField("publiée", default=False)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    objects = RealisationQuerySet.as_manager()
    base_form_class = RealisationForm

    panels = [
        MultiFieldPanel([FieldPanel("vitrine"), FieldPanel("metier"), FieldPanel("catalogue"),
                         FieldPanel("titre"), FieldPanel("description")], heading="Réalisation"),
        FieldPanel("valeurs", widget=forms.CheckboxSelectMultiple,
                   help_text="Ne cocher que des valeurs du métier choisi (les autres sont refusées)."),
        FieldRowPanel([FieldPanel("prix_min"), FieldPanel("prix_max")], heading="Prix indicatif"),
        HelpPanel(template="vitrine/admin/panneau_photos.html", heading="Photos"),
        InlinePanel("photos", heading="Ordre des photos", label="photo"),
        MultiFieldPanel([FieldPanel("accord_personnes"), FieldPanel("publiee")], heading="Publication"),
    ]

    class Meta:
        ordering = ["-cree_le"]
        verbose_name = "réalisation"

    def __str__(self):
        return self.titre

    def clean(self):
        erreurs = {}
        if self.vitrine_id and self.metier_id and not any(m.pk == self.metier_id for m in self.vitrine.metiers.all()):
            erreurs["metier"] = "Ce métier n'est pas coché dans la vitrine."
        if self.catalogue_id and self.vitrine_id and self.catalogue.vitrine_id != self.vitrine_id:
            erreurs["catalogue"] = "Ce catalogue appartient à une autre vitrine."
        if self.prix_min and self.prix_max and self.prix_min > self.prix_max:
            erreurs["prix_max"] = "Le prix maximum est plus petit que le minimum."
        if self.publiee and not self.accord_personnes:
            erreurs["accord_personnes"] = "Accord des personnes photographiées requis pour publier."
        if erreurs:
            raise ValidationError(erreurs)

    @property
    def prix_affiche(self):
        f = lambda n: f"{n:,}".replace(",", "\u00a0") + "\u00a0GNF"  # espaces insécables : pas de coupure
        if self.prix_min and self.prix_max and self.prix_min != self.prix_max:
            return f"de {f(self.prix_min)} à {f(self.prix_max)}"
        if self.prix_min:
            return f"à partir de {f(self.prix_min)}"
        if self.prix_max:
            return f"jusqu'à {f(self.prix_max)}"
        return ""

    def caracteristiques_affichees(self):
        """[(libellé, [valeurs])] dans l'ordre du métier."""
        groupes = {}
        for v in sorted(self.valeurs.all(), key=lambda v: (v.caracteristique.ordre, v.caracteristique.libelle, v.sort_order or 0)):
            groupes.setdefault(v.caracteristique.libelle, []).append(v.libelle)
        return list(groupes.items())


class RealisationPhoto(Orderable):
    realisation = ParentalKey(Realisation, on_delete=models.CASCADE, related_name="photos")
    image = models.ForeignKey(get_image_model_string(), on_delete=models.CASCADE, related_name="+")

    panels = [FieldPanel("image", read_only=True)]

    class Meta(Orderable.Meta):
        verbose_name = "photo"


class VitrinesPage(RoutablePageMixin, Page):
    """Page publique unique : /vitrines/ et ses sous-adresses (métier, vitrine, réalisation)."""

    introduction = models.TextField("introduction", blank=True, max_length=600)
    contact_artisans = models.TextField(
        "message aux artisans", blank=True, max_length=400,
        help_text="Affiché en bas de page : comment demander une vitrine (ex. contact de la rédaction).")

    content_panels = Page.content_panels + [FieldPanel("introduction"), FieldPanel("contact_artisans")]
    parent_page_types = ["home.HomePage"]
    subpage_types = []
    max_count = 1
    template = "vitrine/accueil.html"

    class Meta:
        verbose_name = "page vitrine des métiers"

    @path("")
    def accueil(self, request):
        from . import vues

        return vues.accueil(self, request)

    @path("pro/<slug:slug>/")
    def vitrine(self, request, slug):
        from . import vues

        return vues.vitrine(self, request, slug)

    @path("realisation/<int:pk>/")
    def realisation(self, request, pk):
        from . import vues

        return vues.realisation(self, request, pk)

    @path("<slug:slug>/")
    def metier(self, request, slug):
        from . import vues

        return vues.metier(self, request, slug)

    def get_sitemap_urls(self, request=None):
        urls = super().get_sitemap_urls(request)
        if not self.live:
            return urls
        base = self.get_full_url(request)
        if not base:
            return urls
        visibles = Realisation.objects.visibles()
        for m in Metier.objects.filter(actif=True, realisations__in=visibles).distinct():
            urls.append({"location": f"{base}{m.slug}/"})
        for v in Vitrine.objects.filter(publiee=True, realisations__in=visibles).distinct():
            urls.append({"location": f"{base}pro/{v.slug}/", "lastmod": v.modifie_le})
        for r in visibles.only("pk", "modifie_le"):
            urls.append({"location": f"{base}realisation/{r.pk}/", "lastmod": r.modifie_le})
        return urls
