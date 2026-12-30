"""Services métier du CMS frontend /edition/ : médias sûrs, compilation StreamField, publication ArticlePage."""
import secrets
from html import escape

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils.text import slugify
from wagtail.actions.unpublish import UnpublishAction
from wagtail.images import get_image_model
from wagtail.models import Collection, Page
from wagtail.rich_text import RichText

from kaloum24_v2.galerie.traitement import PhotoRefusee, normaliser, ouvrir
from kaloum24_v2.news.models import ArticlePage, NewsListingPage
from kaloum24_v2.utils.models import AuthorSnippet

from .models import ArticleEditorial, HistoriqueEditorial

COLLECTION_EDITION = "Contributions éditoriales"
TYPES_BLOC = {"paragraph", "subheading", "quote", "box", "image", "price_chart"}


def nom_public_utilisateur(user):
    profil = getattr(user, "profil_membre", None)
    if profil and profil.nom_public:
        return profil.nom_public
    return (user.get_full_name().strip() or user.username)[:80]


def est_editeur(user):
    if not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser:
        return True
    profil = getattr(user, "profil_membre", None)
    return bool(profil and profil.email_verifie and profil.role == "editeur")


def est_contributeur_editorial(user):
    if not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser:
        return True
    profil = getattr(user, "profil_membre", None)
    return bool(profil and profil.est_contributeur)


def peut_gerer_article(user, article):
    if est_editeur(user):
        return True
    if not est_contributeur_editorial(user):
        return False
    ed = getattr(article, "editorial", None)
    return bool(ed and ed.auteur_compte_id == user.pk)


def signature_pour_utilisateur(user):
    nom = nom_public_utilisateur(user)
    snippet = AuthorSnippet.objects.filter(title__iexact=nom).first()
    if snippet:
        return snippet
    return AuthorSnippet.objects.create(title=nom)


def collection_edition():
    racine = Collection.get_first_root_node()
    existante = racine.get_children().filter(name=COLLECTION_EDITION).first()
    return existante or racine.add_child(name=COLLECTION_EDITION)


def televerser_media(fichier, user, titre=""):
    """Valide MIME/dimensions, supprime EXIF/XMP/ICC via Pillow WebP et crée une CustomImage Wagtail."""
    donnees = fichier.read()
    im = ouvrir(donnees)
    webp, (largeur, hauteur) = normaliser(im)
    del im

    nom_brut = (titre or "").strip() or (getattr(fichier, "name", "image").rsplit(".", 1)[0])
    nom_propre = " ".join(nom_brut.split())[:200] or "Image éditoriale"
    base = slugify(nom_propre)[:40] or "media"

    ImageModel = get_image_model()
    with transaction.atomic():
        image = ImageModel(
            title=nom_propre,
            collection=collection_edition(),
            uploaded_by_user=user,
        )
        image.file.save(f"edition-{base}-{secrets.token_hex(4)}.webp", ContentFile(webp), save=False)
        image.width, image.height = largeur, hauteur
        image._set_image_file_metadata()
        image.save()
    return image


def medias_accessibles(user):
    ImageModel = get_image_model()
    qs = ImageModel.objects.filter(collection=collection_edition()).order_by("-created_at")
    if est_editeur(user):
        return qs
    return qs.filter(uploaded_by_user=user)


def texte_en_richtext_html(brut):
    """Convertit un texte brut multi-paragraphes en HTML sûr (<p>...</p>) sans jamais injecter de balises."""
    lignes = [p.strip() for p in (brut or "").replace("\r\n", "\n").split("\n\n") if p.strip()]
    if not lignes:
        return ""
    morceaux = []
    for p in lignes:
        morceaux.append("<p>" + escape(p).replace("\n", "<br/>") + "</p>")
    return "".join(morceaux)


def sources_en_richtext_html(brut):
    """Convertit une liste de sources (une par ligne) en liste HTML <ul><li> échappée."""
    lignes = [l.strip() for l in (brut or "").replace("\r\n", "\n").splitlines() if l.strip()]
    if not lignes:
        return ""
    items = "".join(f"<li>{escape(l)}</li>" for l in lignes[:30])
    return f"<ul>{items}</ul>"


def normaliser_etiquettes(brut):
    vues, propres = set(), []
    for morceau in (brut or "").split(","):
        tag = " ".join(morceau.split())[:40]
        cle = tag.lower()
        if tag and cle not in vues:
            vues.add(cle)
            propres.append(tag)
        if len(propres) >= 10:
            break
    return ", ".join(propres)


def compiler_blocs(blocs_bruts, user):
    """Valide et compile la liste de blocs éditoriaux → (blocs_propres_json, donnees_streamfield)."""
    ImageModel = get_image_model()
    qs_images = medias_accessibles(user)
    blocs_propres = []
    stream_data = []

    for brut in (blocs_bruts or [])[:60]:
        if not isinstance(brut, dict):
            continue
        btype = (brut.get("type") or "").strip()
        if btype not in TYPES_BLOC:
            continue

        if btype == "paragraph":
            texte = (brut.get("text") or "").strip()[:8000]
            if not texte:
                continue
            blocs_propres.append({"type": "paragraph", "text": texte})
            stream_data.append(("paragraph", RichText(texte_en_richtext_html(texte))))

        elif btype == "subheading":
            texte = " ".join((brut.get("text") or "").split())[:200]
            if not texte:
                continue
            blocs_propres.append({"type": "subheading", "text": texte})
            stream_data.append(("subheading", texte))

        elif btype == "quote":
            citation = (brut.get("quote") or "").strip()[:1500]
            auteur = " ".join((brut.get("attribution") or "").split())[:160]
            if not citation:
                continue
            blocs_propres.append({"type": "quote", "quote": citation, "attribution": auteur})
            stream_data.append(("quote", {"quote": citation, "attribution": auteur}))

        elif btype == "box":
            titre = " ".join((brut.get("title") or "").split())[:160]
            texte = (brut.get("text") or "").strip()[:4000]
            if not titre or not texte:
                continue
            blocs_propres.append({"type": "box", "title": titre, "text": texte})
            stream_data.append(("box", {"title": titre, "text": RichText(texte_en_richtext_html(texte))}))

        elif btype == "image":
            try:
                img_id = int(brut.get("image_id") or 0)
            except (TypeError, ValueError):
                continue
            image = qs_images.filter(pk=img_id).first()
            if image is None and est_editeur(user):
                image = ImageModel.objects.filter(pk=img_id).first()
            if image is None:
                continue
            alt = " ".join((brut.get("alt") or "").split())[:200]
            caption = " ".join((brut.get("caption") or "").split())[:255]
            credit = " ".join((brut.get("credit") or "").split())[:160]
            blocs_propres.append({
                "type": "image",
                "image_id": image.pk,
                "alt": alt,
                "caption": caption,
                "credit": credit,
            })
            stream_data.append((
                "image",
                {
                    "image": image,
                    "image_alt_text": alt,
                    "caption": caption,
                    "credit": credit,
                },
            ))

        elif btype == "price_chart":
            from kaloum24_v2.prix.models import Produit

            try:
                prod_id = int(brut.get("produit_id") or 0)
            except (TypeError, ValueError):
                continue
            if not Produit.objects.filter(pk=prod_id).exists():
                continue
            titre = " ".join((brut.get("titre") or "").split())[:160]
            try:
                nb_mois = max(3, min(24, int(brut.get("nb_mois") or 12)))
            except (TypeError, ValueError):
                nb_mois = 12
            blocs_propres.append({
                "type": "price_chart",
                "produit_id": prod_id,
                "titre": titre,
                "nb_mois": nb_mois,
            })
            stream_data.append((
                "price_chart",
                {"produit_id": prod_id, "titre": titre, "nb_mois": nb_mois},
            ))

    return blocs_propres, stream_data


def extraire_blocs_depuis_article(article):
    """Fallback si un ArticlePage existant n'a pas encore de blocs_json."""
    from django.utils.html import strip_tags

    ed = getattr(article, "editorial", None)
    if ed and ed.blocs_json:
        return list(ed.blocs_json)

    blocs = []
    for bloc in article.body:
        if bloc.block_type == "paragraph":
            blocs.append({"type": "paragraph", "text": strip_tags(str(bloc.value)).strip()})
        elif bloc.block_type == "subheading":
            blocs.append({"type": "subheading", "text": str(bloc.value).strip()})
        elif bloc.block_type == "quote":
            blocs.append({
                "type": "quote",
                "quote": str(bloc.value.get("quote", "")).strip(),
                "attribution": str(bloc.value.get("attribution", "")).strip(),
            })
        elif bloc.block_type == "box":
            blocs.append({
                "type": "box",
                "title": str(bloc.value.get("title", "")).strip(),
                "text": strip_tags(str(bloc.value.get("text", ""))).strip(),
            })
        elif bloc.block_type == "image" and bloc.value.get("image"):
            blocs.append({
                "type": "image",
                "image_id": bloc.value["image"].pk,
                "alt": str(bloc.value.get("image_alt_text", "")),
                "caption": str(bloc.value.get("caption", "")),
                "credit": str(bloc.value.get("credit", "")),
            })
        elif bloc.block_type == "price_chart" and bloc.value.get("produit_id"):
            blocs.append({
                "type": "price_chart",
                "produit_id": int(bloc.value["produit_id"]),
                "titre": str(bloc.value.get("titre", "")),
                "nb_mois": int(bloc.value.get("nb_mois") or 12),
            })
    return blocs or [{"type": "paragraph", "text": ""}]


def slug_article_unique(parent, titre, exclure_pk=None):
    base = slugify(titre or "")[:80] or "article"
    cand = base
    n = 2
    while True:
        qs = Page.objects.child_of(parent).filter(slug=cand)
        if exclure_pk:
            qs = qs.exclude(pk=exclure_pk)
        if not qs.exists():
            return cand
        cand = f"{base[:74]}-{n}"
        n += 1


def parent_actualites():
    return NewsListingPage.objects.live().first() or NewsListingPage.objects.first()


def depublier_article_wagtail(article, user):
    """Dépublie une ArticlePage hors /admin/ (permissions déjà vérifiées par /edition/)."""
    UnpublishAction(article, user=user).execute(skip_permission_checks=True)


def journaliser(article, user, action, resume=""):
    HistoriqueEditorial.objects.create(
        article=article,
        acteur=user if (user and getattr(user, "is_authenticated", False)) else None,
        acteur_nom=nom_public_utilisateur(user) if (user and getattr(user, "is_authenticated", False)) else "Système",
        action=action,
        resume=(resume or article.title)[:280],
    )


def enregistrer_article(
    *,
    user,
    article=None,
    titre,
    topic,
    dateline="",
    introduction="",
    blocs_bruts=None,
    sources_brut="",
    langue="fr",
    groupe_traduction="",
    etiquettes="",
    seo_title="",
    search_description="",
    image_principale=None,
    image_alt="",
    image_legende="",
    image_credit="",
    commentaires_fermes=False,
    author_snippet=None,
    publier=False,
):
    """Crée ou met à jour un ArticlePage Wagtail et sa fiche ArticleEditorial, avec publication directe optionnelle."""
    blocs_propres, stream_data = compiler_blocs(blocs_bruts, user)
    if not stream_data:
        raise ValueError("Ajoute au moins un paragraphe ou un bloc de contenu avant d'enregistrer.")

    sources_html = sources_en_richtext_html(sources_brut)
    etiquettes_propres = normaliser_etiquettes(etiquettes)
    groupe_propre = slugify(groupe_traduction or "")[:100]
    image_stream = []
    if image_principale is not None:
        image_stream = [(
            "image",
            {
                "image": image_principale,
                "image_alt_text": image_alt[:200],
                "caption": image_legende[:255],
                "credit": image_credit[:160],
            },
        )]

    creation = article is None
    with transaction.atomic():
        if creation:
            parent = parent_actualites()
            if parent is None:
                raise RuntimeError("Aucune page Actualités (NewsListingPage) n'est disponible sur le site.")
            signature = author_snippet or signature_pour_utilisateur(user)
            article = ArticlePage(
                title=titre,
                slug=slug_article_unique(parent, titre),
                author=signature,
                topic=topic,
                langue=langue,
                groupe_traduction=groupe_propre,
                dateline=dateline,
                introduction=introduction,
                image=image_stream,
                body=stream_data,
                sources=sources_html,
                seo_title=seo_title[:255],
                search_description=search_description[:300],
                listing_image=image_principale,
                social_image=image_principale,
                live=False,
                owner=user,
            )
            parent.add_child(instance=article)
        else:
            article.title = titre
            article.topic = topic
            article.langue = langue
            article.groupe_traduction = groupe_propre
            if author_snippet is not None and est_editeur(user):
                article.author = author_snippet
            article.dateline = dateline
            article.introduction = introduction
            article.image = image_stream
            article.body = stream_data
            article.sources = sources_html
            article.seo_title = seo_title[:255]
            article.search_description = search_description[:300]
            article.listing_image = image_principale
            article.social_image = image_principale

        revision = article.save_revision(user=user)
        if publier:
            # Les droits applicatifs sont déjà vérifiés par /edition/ (is_staff=False volontaire).
            revision.publish(user=user, skip_permission_checks=True)
            article.refresh_from_db()
        else:
            if not article.live:
                # Garde l'objet ArticlePage synchronisé pour le tableau de bord et l'aperçu brouillon.
                article.save()

        ed, _ = ArticleEditorial.objects.get_or_create(
            article=article,
            defaults={"auteur_compte": user},
        )
        if ed.auteur_compte_id is None and creation:
            ed.auteur_compte = user
        ed.langue = langue
        ed.etiquettes = etiquettes_propres
        ed.blocs_json = blocs_propres
        ed.sources_brut = (sources_brut or "").strip()[:4000]
        ed.image_principale_id = image_principale.pk if image_principale else None
        ed.image_alt = image_alt[:200]
        ed.image_legende = image_legende[:255]
        ed.image_credit = image_credit[:160]
        ed.commentaires_fermes = bool(commentaires_fermes)
        ed.save()

        if creation:
            journaliser(article, user, "creation", f"Créé ({topic.title}) — {titre}")
        else:
            journaliser(article, user, "modification", f"Modifié ({topic.title}) — {titre}")
        if publier:
            journaliser(article, user, "publication", f"Publié directement — {titre}")

    return article, ed
