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

from kaloum24_v2.news.models import ArticlePage, NewsListingPage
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

    def _importer(self, listing, doc):
        page = (ArticlePage.objects.filter(slug=doc["slug"]).first()
                or ArticlePage.objects.filter(slug=doc.get("ancien_slug", "")).first())
        if page and PageLogEntry.objects.filter(page=page, action=ACTION).exists():
            # Une nouvelle « version » du fichier remplace introduction, corps et sources
            # (historique conservé) ; signature, rubrique et réglages ne bougent pas.
            deja = max([1] + [(e.data or {}).get("version", 1) for e in PageLogEntry.objects.filter(page=page, action=MAJ)])
            if doc.get("version", 1) <= deja:
                self.stdout.write(f"« {doc['title']} » : déjà importé, rien à faire.")
                return
            image, corps, manquantes = self._images(doc)
            if manquantes:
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
        if page is None:
            page = ArticlePage(
                title=doc["title"], slug=doc["slug"],
                topic=ArticleTopic.objects.get(title=doc["rubrique"]),
                author=AuthorSnippet.objects.get(title=doc["signature"]),
            )
            page.introduction, page.body = doc["introduction"], json.dumps(doc["body"])
            listing.add_child(instance=page)
        else:
            ancienne_adresse = page.url_path
            page.title, page.slug, page.introduction = doc["title"], doc["slug"], doc["introduction"]
            page.body = json.dumps(doc["body"])
            page.save()

        if doc.get("sources"):
            page.sources = doc["sources"]
        revision = page.save_revision(log_action=ACTION)
        revision.publish()
        if ancienne_adresse and not ancienne_adresse.endswith(f"/{doc['slug']}/"):
            self._rediriger(page, ancienne_adresse)
        self.stdout.write(f"« {doc['title']} » publié ({page.url_path}).")

    def _rediriger(self, page, ancienne_url_path):
        site = Site.objects.filter(is_default_site=True).first()
        racine = site.root_page.url_path if site else "/"
        relative = "/" + ancienne_url_path[len(racine):] if ancienne_url_path.startswith(racine) else ancienne_url_path
        Redirect.objects.get_or_create(
            old_path=Redirect.normalise_path(relative), site=site,
            defaults={"redirect_page": page, "is_permanent": True},
        )
