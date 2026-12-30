"""Importe et publie les articles décrits dans news/data/articles/*.json.

Idempotent et respectueux du travail de l'équipe : un article n'est écrit qu'UNE
fois (repéré par une entrée d'historique « Import d'un article »). Si la page existe
déjà (même adresse, ou « ancien_slug »), son contenu est remplacé par une nouvelle
version — les versions précédentes restent dans l'historique — mais sa signature,
sa rubrique et ses réglages sont conservés. Une page absente est créée.
"""
import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q
from wagtail.images import get_image_model
from wagtail.contrib.redirects.models import Redirect
from wagtail.log_actions import log
from wagtail.models import PageLogEntry, Site

from kaloum24_v2.news.models import ArticlePage, CODES_LANGUE_ARTICLE, NewsListingPage
from kaloum24_v2.utils.models import ArticleTopic, AuthorSnippet

DOSSIER = Path(__file__).resolve().parents[2] / "data" / "articles"
ACTION = "kaloum24.import"
MAJ = "kaloum24.import.maj"


class Command(BaseCommand):
    help = "Importe et publie les articles du dossier news/data/articles (une seule fois chacun)."

    def handle(self, *args, **options):
        listing = NewsListingPage.objects.first()
        if listing is None:
            self.stderr.write("Pas de page « Actualités » : lancer init_kaloum24 d'abord.")
            return
        for fichier in sorted(DOSSIER.glob("*.json")):
            doc = json.loads(fichier.read_text(encoding="utf-8"))
            with transaction.atomic():
                self._importer(listing, doc)

    def _images(self, doc):
        """Remplace chaque nom d'image du JSON par l'identifiant de l'image de la médiathèque
        (titre = nom du fichier envoyé, avec ou sans extension). Renvoie (image, corps, manquantes)."""
        Image = get_image_model()
        trouvees, manquantes = {}, []

        def ident(nom):
            if nom not in trouvees:
                img = Image.objects.filter(
                    Q(title__iexact=nom) | Q(title__iexact=nom + ".jpeg") | Q(title__iexact=nom + ".jpg")
                    | Q(title__iexact=nom + ".png")).first()
                trouvees[nom] = img.pk if img else None
                if img is None:
                    manquantes.append(nom)
            return trouvees[nom]

        def conv(bloc):
            v = bloc.get("value")
            if bloc["type"] == "image" and isinstance(v, dict) and isinstance(v.get("image"), str):
                return {**bloc, "value": {**v, "image": ident(v["image"])}}
            return bloc

        return [conv(b) for b in doc.get("image", [])], [conv(b) for b in doc["body"]], manquantes

    def _langue(self, doc):
        code = (doc.get("langue") or "").strip()
        return code if code in CODES_LANGUE_ARTICLE else None

    def _importer(self, listing, doc):
        lang_doc = self._langue(doc)
        groupe_doc = (doc.get("groupe_traduction") or "").strip()[:100]
        page = (ArticlePage.objects.filter(slug=doc["slug"]).first()
                or ArticlePage.objects.filter(slug=doc.get("ancien_slug", "")).first())
        if page and PageLogEntry.objects.filter(page=page, action=ACTION).exists():
            # Compléter proprement langue/groupe_traduction si l'article existant n'en avait pas encore.
            champs_meta = []
            if lang_doc and lang_doc != "fr" and page.langue == "fr":
                page.langue = lang_doc
                champs_meta.append("langue")
            if groupe_doc and not page.groupe_traduction:
                page.groupe_traduction = groupe_doc
                champs_meta.append("groupe_traduction")
            # Une nouvelle « version » du fichier remplace introduction, corps et sources
            # (historique conservé) ; signature, rubrique et réglages ne bougent pas.
            majs = list(PageLogEntry.objects.filter(page=page, action=MAJ).order_by("id"))
            deja = max([1] + [(e.data or {}).get("version", 1) for e in majs])
            sans_images = bool(majs) and (majs[-1].data or {}).get("sans_images")
            if doc.get("version", 1) <= deja and not sans_images:
                if champs_meta:
                    if page.live and not page.has_unpublished_changes:
                        page.save_revision().publish()
                    else:
                        page.save(update_fields=champs_meta)
                    self.stdout.write(
                        f"« {doc['title']} » : métadonnées multilingues complétées ({', '.join(champs_meta)})."
                    )
                    return
                self.stdout.write(f"« {doc['title']} » : déjà importé, rien à faire.")
                return
            image, corps, manquantes = self._images(doc)
            if manquantes:
                if champs_meta:
                    if page.live and not page.has_unpublished_changes:
                        page.save_revision().publish()
                    else:
                        page.save(update_fields=champs_meta)
                self.stdout.write(f"« {doc['title']} » : images absentes de la médiathèque ({', '.join(manquantes)}), mise à jour reportée.")
                return
            page.introduction, page.body = doc["introduction"], json.dumps(corps)
            if image:
                page.image = json.dumps(image)
            if doc.get("sources"):
                page.sources = doc["sources"]
            page.save()
            page.save_revision().publish()
            log(page, MAJ, data={"version": doc["version"]})
            self.stdout.write(f"« {doc['title']} » mis à jour (version {doc['version']}).")
            return

        ancienne_adresse = None
        manquantes = []
        if page is None:
            page = ArticlePage(
                title=doc["title"], slug=doc["slug"],
                topic=ArticleTopic.objects.get(title=doc["rubrique"]),
                author=AuthorSnippet.objects.get(title=doc["signature"]),
                langue=lang_doc or "fr",
                groupe_traduction=groupe_doc,
            )
            image, corps, manquantes = self._images(doc)
            if manquantes:
                corps = [b for b in corps if not (b["type"] == "image" and b["value"].get("image") is None)]
                image = [b for b in image if b["value"].get("image") is not None]
            page.introduction, page.body = doc["introduction"], json.dumps(corps)
            if image:
                page.image = json.dumps(image)
            listing.add_child(instance=page)
        else:
            ancienne_adresse = page.url_path
            page.title, page.slug, page.introduction = doc["title"], doc["slug"], doc["introduction"]
            if lang_doc:
                page.langue = lang_doc
            if groupe_doc:
                page.groupe_traduction = groupe_doc
            image, corps, manquantes = self._images(doc)
            if manquantes:
                corps = [b for b in corps if not (b["type"] == "image" and b["value"].get("image") is None)]
                image = [b for b in image if b["value"].get("image") is not None]
            page.body = json.dumps(corps)
            if image:
                page.image = json.dumps(image)
            page.save()

        if doc.get("sources"):
            page.sources = doc["sources"]
        revision = page.save_revision(log_action=ACTION)
        revision.publish()
        if ancienne_adresse and not ancienne_adresse.endswith(f"/{doc['slug']}/"):
            self._rediriger(page, ancienne_adresse)
        if manquantes:
            log(page, MAJ, data={"version": doc.get("version", 1), "sans_images": True})
            self.stdout.write(f"  images absentes ({', '.join(manquantes)}) : elles seront ajoutées au prochain build.")
        self.stdout.write(f"« {doc['title']} » publié ({page.url_path}).")

    def _rediriger(self, page, ancienne_url_path):
        site = Site.objects.filter(is_default_site=True).first()
        racine = site.root_page.url_path if site else "/"
        relative = "/" + ancienne_url_path[len(racine):] if ancienne_url_path.startswith(racine) else ancienne_url_path
        Redirect.objects.get_or_create(
            old_path=Redirect.normalise_path(relative), site=site,
            defaults={"redirect_page": page, "is_permanent": True},
        )
