from django.contrib import messages
from django.urls import reverse
from wagtail import hooks
from wagtail.admin.menu import MenuItem
from wagtail.admin.panels import FieldPanel, InlinePanel, MultiFieldPanel
from wagtail.snippets.models import register_snippet
from wagtail.snippets.views.snippets import SnippetViewSet, SnippetViewSetGroup

from .models import Lecon, Module, Mot, peut_editer


class LeconViewSet(SnippetViewSet):
    model = Lecon
    icon = "doc-full"
    menu_label = "Leçons"
    list_display = ["titre_fr", "module", "ordre", "statut"]
    list_filter = ["statut", "module"]
    panels = [
        FieldPanel("statut", help_text="Une leçon ne peut être publiée que si tous ses mots sont validés (page Studio)."),
        MultiFieldPanel([FieldPanel("titre_fr"), FieldPanel("titre_ff"), FieldPanel("objectif"), FieldPanel("minutes"),
                         FieldPanel("module"), FieldPanel("ordre"), FieldPanel("slug")], heading="Présentation"),
        FieldPanel("corps"),
        InlinePanel("exercices", label="Exercice", panels=[
            FieldPanel("type"), FieldPanel("mot"), FieldPanel("autre"), FieldPanel("faux_1"), FieldPanel("faux_2"),
            FieldPanel("choix"), FieldPanel("explication")]),
    ]


class MotViewSet(SnippetViewSet):
    model = Mot
    icon = "list-ul"
    menu_label = "Mots du cours"
    list_display = ["forme", "sens_fr", "nature", "source", "page", "statut"]
    list_filter = ["nature", "statut", "source"]
    search_fields = ["forme", "sens_fr"]
    panels = [FieldPanel("nature"), FieldPanel("forme"), FieldPanel("marque"), FieldPanel("sens_fr"),
              MultiFieldPanel([FieldPanel("source"), FieldPanel("page")], heading="Où le mot est attesté"),
              FieldPanel("statut"), FieldPanel("remarque")]


class ModuleViewSet(SnippetViewSet):
    model = Module
    icon = "folder-open-inverse"
    menu_label = "Modules"
    list_display = ["titre_fr", "ordre"]
    panels = [FieldPanel("titre_fr"), FieldPanel("description"), FieldPanel("ordre"), FieldPanel("slug")]


class CoursGroup(SnippetViewSetGroup):
    items = [LeconViewSet, MotViewSet, ModuleViewSet]
    menu_icon = "openquote"
    menu_label = "Cours de pulaar"
    menu_name = "cours"
    menu_order = 301


register_snippet(CoursGroup)


class StudioMenuItem(MenuItem):
    def is_shown(self, request):
        return peut_editer(request.user)


@hooks.register("register_admin_menu_item")
def menu_studio():
    return StudioMenuItem("Studio du cours (voix)", reverse("cours:studio"), icon_name="media", order=302)


@hooks.register("after_create_snippet")
@hooks.register("after_edit_snippet")
def apres_modification_mot(request, instance):
    """Même effet que le Studio : on sait qui a validé, et un mot contesté retire ses leçons du public."""
    if not isinstance(instance, Mot):
        return
    if instance.est_valide and instance.valide_par_id is None:
        instance.valider(request.user)
    elif not instance.est_valide:
        retirees = instance.depublier_lecons()
        if retirees:
            messages.warning(request, f"« {instance.forme} » n'est plus validé : leçon(s) repassée(s) en brouillon : "
                                      f"{', '.join(retirees)}.")
