from django.conf import settings
from django.db import models
from django.utils import timezone
from django.db.models.functions import Coalesce
from django.utils.formats import date_format
from django.core.paginator import Paginator, PageNotAnInteger, EmptyPage
from wagtail.admin.panels import FieldPanel, HelpPanel, InlinePanel, MultiFieldPanel
from wagtail.fields import RichTextField
from wagtail.search import index

from wagtail.fields import StreamField
from kaloum24_v2.utils.models import BasePage, ArticleTopic
from kaloum24_v2.utils.blocks import ArticleBody, ArticleImageBlock

LANGUES_ARTICLE = [
    ("fr", "Français"),
    ("ff", "Pulaar / Fulfulde"),
    ("en", "English"),
]
LIBELLES_LANGUES_COURTS = {"fr": "Français", "ff": "Pulaar", "en": "English"}
OG_LOCALES_LANGUES = {"fr": "fr_FR", "ff": "ff_GN", "en": "en_US"}
CODES_LANGUE_ARTICLE = {code for code, _ in LANGUES_ARTICLE}
ORDRE_LANGUES = {code: idx for idx, (code, _) in enumerate(LANGUES_ARTICLE)}


class ArticlePage(BasePage):
    template = "pages/article_page.html"
    parent_page_types = ["news.NewsListingPage"]

    author = models.ForeignKey(
        "utils.AuthorSnippet",
        blank=False,
        null=False,
        on_delete=models.deletion.PROTECT,
        related_name="+",
        verbose_name="Signature",
        help_text="Qui signe l'article (une personne ou « Rédaction Kaloum24 »).",
    )
    topic = models.ForeignKey(
        "utils.ArticleTopic",
        blank=False,
        null=False,
        on_delete=models.deletion.PROTECT,
        related_name="article_pages",
        verbose_name="Rubrique",
    )
    langue = models.CharField(
        max_length=8,
        choices=LANGUES_ARTICLE,
        default="fr",
        db_index=True,
        verbose_name="Langue",
        help_text="Langue principale de rédaction de l'article. Ne jamais traduire automatiquement un article en pulaar.",
    )
    groupe_traduction = models.SlugField(
        max_length=100,
        blank=True,
        db_index=True,
        verbose_name="Groupe de traduction",
        help_text="Identifiant commun (ex. pulaar-infrastructure-regionale) partagé par les versions traduites d'un même article pour relier les pages (« Lire en… » et hreflang).",
    )
    publication_date = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Date de publication affichée",
        help_text="À remplir seulement pour afficher une autre date que celle de la mise en ligne.",
    )
    dateline = models.CharField(
        max_length=80,
        blank=True,
        verbose_name="Lieu",
        help_text="Ville ou lieu d'où vient l'information, par exemple « Conakry » ou « Labé ».",
    )
    introduction = models.TextField(
        blank=True,
        verbose_name="Chapô",
        help_text="Deux ou trois phrases qui résument l'essentiel. Elles apparaissent sous le titre et dans les listes.",
    )
    image = StreamField(
        [("image", ArticleImageBlock())],
        blank=True,
        max_num=1,
        verbose_name="Image principale",
    )
    body = StreamField(ArticleBody(), verbose_name="Texte de l'article")
    audio = models.ForeignKey(
        "wagtaildocs.Document",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="Version audio",
        help_text="Fichier audio de l'article (mp3, m4a ou ogg), lu par une vraie voix. "
        "Sans fichier, le bouton « Écouter » lit le texte avec la voix du navigateur.",
    )
    sources = RichTextField(
        blank=True,
        features=["bold", "italic", "link", "ul"],
        verbose_name="Sources",
        help_text="D'où viennent les informations : documents, témoins, communiqués, liens. Affiché en bas de l'article.",
    )
    featured_section_title = models.TextField(
        blank=True,
        verbose_name="Titre de la section « À lire aussi »",
    )

    search_fields = BasePage.search_fields + [
        index.SearchField("introduction"),
        index.SearchField("body"),
        index.FilterField("topic"),
        index.FilterField("langue"),
    ]

    content_panels = BasePage.content_panels + [
        MultiFieldPanel(
            [
                FieldPanel("topic"),
                FieldPanel("author"),
                FieldPanel("dateline"),
                FieldPanel("publication_date"),
            ],
            heading="Rubrique, signature et lieu",
        ),
        MultiFieldPanel(
            [
                FieldPanel("langue"),
                FieldPanel("groupe_traduction"),
            ],
            heading="Langue et versions traduites",
        ),
        FieldPanel("introduction"),
        FieldPanel("image"),
        FieldPanel("body"),
        FieldPanel("audio"),
        FieldPanel("sources"),
        MultiFieldPanel(
            [
                FieldPanel("featured_section_title", heading="Titre"),
                InlinePanel(
                    "page_related_pages",
                    label="Article lié",
                    max_num=3,
                ),
            ],
            heading="À lire aussi",
            classname="collapsed",
        ),
    ]

    @property
    def code_bcp47(self):
        return self.langue or "fr"

    @property
    def libelle_langue(self):
        return LIBELLES_LANGUES_COURTS.get(self.code_bcp47, self.code_bcp47)

    @property
    def og_locale(self):
        return OG_LOCALES_LANGUES.get(self.code_bcp47, "fr_FR")

    @property
    def synthese_vocale_supportee(self):
        return self.code_bcp47 in ("fr", "en")

    def versions_traduites(self):
        if not self.groupe_traduction:
            return []
        qs = (
            ArticlePage.objects.live()
            .public()
            .filter(groupe_traduction=self.groupe_traduction)
        )
        if self.pk:
            qs = qs.exclude(pk=self.pk)
        return sorted(qs, key=lambda p: (ORDRE_LANGUES.get(p.code_bcp47, 99), p.pk))

    def get_context(self, request, *args, **kwargs):
        ctx = super().get_context(request, *args, **kwargs)
        try:  # les données structurées ne doivent jamais empêcher l'affichage de l'article
            ctx["donnees_structurees"] = self.donnees_structurees(request)
        except Exception:  # pragma: no cover - filet de sécurité
            ctx["donnees_structurees"] = None
        profil_auteur = None
        try:
            ed = getattr(self, "editorial", None)
            if ed and ed.auteur_compte_id and ed.auteur_compte.is_active:
                p = getattr(ed.auteur_compte, "profil_membre", None)
                if p and p.profil_public and p.email_verifie:
                    profil_auteur = p
        except Exception:  # pragma: no cover
            profil_auteur = None
        ctx["profil_auteur_editorial"] = profil_auteur
        versions = self.versions_traduites()
        ctx["versions_traduites"] = versions
        if versions:
            toutes = sorted([self, *versions], key=lambda p: (ORDRE_LANGUES.get(p.code_bcp47, 99), p.pk or 0))
            racine = request.build_absolute_uri("/").rstrip("/")
            hreflangs = []
            for p in toutes:
                url_abs = p.get_full_url(request) or (racine + p.url if p.url else "")
                if url_abs:
                    if url_abs.startswith("/"):
                        url_abs = racine + url_abs
                    hreflangs.append((p.code_bcp47, url_abs))
            ctx["versions_hreflang"] = hreflangs
        else:
            ctx["versions_hreflang"] = []
        return ctx

    def donnees_structurees(self, request):
        """JSON-LD « NewsArticle » + fil d'Ariane, à partir des champs réels de l'article."""
        from django.templatetags.static import static

        racine = request.build_absolute_uri("/").rstrip("/")
        url = self.get_full_url(request) or racine + self.url
        image = None
        for img in (self.social_image, self.listing_image):
            if img:
                image = img.get_rendition("fill-1200x630").full_url
                break
        if image is None:
            for bloc in self.image:
                if bloc.value and bloc.value.get("image"):
                    image = bloc.value["image"].get_rendition("fill-1200x630").full_url
                    break
        if image and image.startswith("/"):
            image = racine + image
        publie = self.publication_date or self.first_published_at
        article = {
            "@context": "https://schema.org",
            "@type": "NewsArticle",
            "headline": (self.seo_title or self.title)[:110],
            "mainEntityOfPage": url,
            "url": url,
            "inLanguage": self.code_bcp47,
            "image": [image or racine + static("home/partage.jpg")],
            "author": {"@type": "Person" if self.author and "Rédaction" not in self.author.title else "Organization",
                       "name": str(self.author) if self.author else "Rédaction Kaloum24"},
            "publisher": {"@type": "Organization", "name": "Kaloum24", "url": racine + "/",
                          "logo": {"@type": "ImageObject", "url": racine + static("home/icones/apple-touch-icon.png")}},
        }
        if publie:
            article["datePublished"] = publie.isoformat()
        if self.last_published_at:
            article["dateModified"] = self.last_published_at.isoformat()
        if self.introduction:
            from django.utils.html import strip_tags
            article["description"] = strip_tags(self.introduction)[:300]
        if self.topic_id:
            article["articleSection"] = str(self.topic)
        fil = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": []}
        for rang, p in enumerate([*self.get_ancestors().filter(depth__gt=1).specific(), self], start=1):
            fil["itemListElement"].append({"@type": "ListItem", "position": rang, "name": p.title,
                                           "item": p.get_full_url(request) or racine + p.url})
        return [article, fil]

    @property
    def display_date(self):
        if self.publication_date:
            return date_format(self.publication_date, "j F Y")
        elif self.first_published_at:
            return date_format(self.first_published_at, "j F Y")

    @property
    def reading_time(self):
        """Temps de lecture en minutes (200 mots par minute), au moins 1."""
        from django.utils.html import strip_tags

        mots = len(strip_tags(self.introduction or "").split())
        for bloc in self.body:
            if bloc.block_type in ("paragraph", "subheading"):
                mots += len(strip_tags(str(bloc.value)).split())
            elif bloc.block_type == "quote":
                mots += len(str(bloc.value.get("quote", "")).split())
            elif bloc.block_type == "box":
                mots += len(strip_tags(str(bloc.value.get("text", ""))).split())
        return max(1, round(mots / 200))


class NewsListingPage(BasePage):
    template = "pages/news_listing_page.html"
    subpage_types = ["news.ArticlePage"]
    max_count = 1  # Allow only one news listing page to keep article pages in one place

    introduction = RichTextField(blank=True, features=["bold", "italic", "link"])

    search_fields = BasePage.search_fields + [index.SearchField("introduction")]

    content_panels = BasePage.content_panels + [
        FieldPanel("introduction"),
        # FieldPanel("featured_card"),
        HelpPanel("Cette page affiche automatiquement tous les articles publiés qui se trouvent en dessous."),
    ]

    def paginate_queryset(self, queryset, request):
        """Paginate the queryset."""
        page_number = request.GET.get("page", 1)
        paginator = Paginator(queryset, settings.DEFAULT_PER_PAGE)
        try:
            page = paginator.page(page_number)
        except PageNotAnInteger:
            page = paginator.page(1)
        except EmptyPage:
            page = paginator.page(paginator.num_pages)
        return (paginator, page, page.object_list, page.has_other_pages())

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        queryset = (
            ArticlePage.objects.live()
            .public()
            .annotate(
                date=Coalesce("publication_date", "first_published_at"),
            )
            .select_related("listing_image", "author", "topic")
            .order_by("-date")
        )

        codes_presents = set(queryset.values_list("langue", flat=True).distinct())
        langues_disponibles = [
            {"code": c, "libelle": LIBELLES_LANGUES_COURTS[c]}
            for c, _ in LANGUES_ARTICLE
            if c in codes_presents
        ]
        matching_langue = False
        langue_param = (request.GET.get("langue") or "").strip()
        if langue_param in CODES_LANGUE_ARTICLE:
            matching_langue = langue_param
            queryset = queryset.filter(langue=langue_param)

        article_topics = (
            ArticleTopic.objects.filter(article_pages__isnull=False)
            .values("title", "slug")
            .distinct()
            .order_by("title")
        )
        matching_topic = False

        topic_query_param = request.GET.get("topic")
        if topic_query_param and topic_query_param in article_topics.values_list(
            "slug", flat=True
        ):
            matching_topic = topic_query_param
            queryset = queryset.filter(topic__slug=topic_query_param)

        # Paginate article pages
        paginator, page, _object_list, is_paginated = self.paginate_queryset(
            queryset, request
        )
        context["paginator"] = paginator
        context["paginator_page"] = page
        context["is_paginated"] = is_paginated

        # Topics & langues
        context["topics"] = article_topics
        context["matching_topic"] = matching_topic
        context["langues_disponibles"] = langues_disponibles
        context["matching_langue"] = matching_langue

        return context


class Breve(models.Model):
    """Flash info : 1 à 2 phrases horodatées, affichées sur l'accueil. Pas d'article complet."""

    texte = models.CharField("texte", max_length=280, help_text="Une ou deux phrases, 280 caractères au plus.")
    source = models.CharField("source", max_length=120, blank=True, help_text="Qui a fourni l'information.")
    lien = models.URLField("lien", blank=True, help_text="Lien vers la source ou l'article complet (facultatif).")
    publie_le = models.DateTimeField("publiée le", default=timezone.now)
    en_ligne = models.BooleanField("en ligne", default=True)

    class Meta:
        ordering = ["-publie_le"]
        verbose_name = "brève"
        verbose_name_plural = "brèves"

    def __str__(self):
        return self.texte[:60]


class SourcePresse(models.Model):
    """Un média dont on reprend les titres (extrait court + lien vers l'original)."""

    nom = models.CharField("nom", max_length=120)
    site = models.URLField("site", help_text="Adresse du site du média.")
    flux = models.URLField("flux RSS", help_text="Adresse du flux RSS public.")
    actif = models.BooleanField("actif", default=True, help_text="Décocher pour arrêter la reprise de cette source.")
    note = models.CharField("note", max_length=240, blank=True, help_text="Licence, accord, remarque interne.")
    langue = models.CharField("langue", max_length=5, default="fr", help_text="Code de langue des titres : fr, ff (fulfulde/pulaar)… Les titres ne sont jamais traduits automatiquement.")
    images = models.BooleanField("afficher les miniatures", default=True, help_text="Les images restent chez l'éditeur (lien direct, rien n'est copié). Décocher pour les masquer.")
    derniere_collecte = models.DateTimeField("dernière collecte", null=True, blank=True, editable=False)
    derniere_erreur = models.CharField("dernière erreur", max_length=240, blank=True, editable=False)

    class Meta:
        ordering = ["nom"]
        verbose_name = "source de presse"
        verbose_name_plural = "sources de presse"

    def __str__(self):
        return self.nom


class ArticlePresse(models.Model):
    """Titre repris d'un média : titre + extrait de 400 caractères au plus + lien d'origine. Jamais le texte complet."""

    source = models.ForeignKey(SourcePresse, on_delete=models.CASCADE, related_name="articles")
    titre = models.CharField("titre", max_length=300)
    extrait = models.CharField("extrait", max_length=420, blank=True)
    lien = models.URLField("lien d'origine", max_length=600, unique=True)
    image = models.URLField("image (lien chez l'éditeur)", max_length=600, blank=True)
    publie_le = models.DateTimeField("publié le")
    visible = models.BooleanField("visible", default=True, help_text="Décocher pour retirer un titre du site.")

    class Meta:
        ordering = ["-publie_le"]
        verbose_name = "titre de presse"
        verbose_name_plural = "titres de presse"
        indexes = [models.Index(fields=["-publie_le"])]

    def __str__(self):
        return self.titre[:80]
