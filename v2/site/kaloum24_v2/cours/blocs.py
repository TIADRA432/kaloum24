"""Blocs d'une leçon, modifiables dans l'admin. Les mots et les phrases viennent toujours de la table Mot :
un tableau, une liste ou un dialogue ne contient jamais de pulaar tapé à la main, donc jamais de mot sans source."""
from wagtail import blocks
from wagtail.snippets.blocks import SnippetChooserBlock

TEXTE = ["bold", "italic", "ul", "link"]


class LigneBloc(blocks.StructBlock):
    etiquette = blocks.CharBlock(label="Étiquette de la ligne", required=False, max_length=40,
                                 help_text="Ex. « voyelle a » ou la racine « ɓeyd- ».")
    mot_1 = SnippetChooserBlock("cours.Mot", label="1re colonne", required=False)
    mot_2 = SnippetChooserBlock("cours.Mot", label="2e colonne", required=False)
    mot_3 = SnippetChooserBlock("cours.Mot", label="3e colonne", required=False)


class _TableauBloc(blocks.StructBlock):
    titre = blocks.CharBlock(max_length=120)
    texte = blocks.RichTextBlock(features=TEXTE, required=False)
    colonnes = blocks.ListBlock(blocks.CharBlock(max_length=40), min_num=2, max_num=3, label="Noms des colonnes")
    lignes = blocks.ListBlock(LigneBloc(), min_num=1, label="Lignes")


class ComparerBloc(_TableauBloc):
    class Meta:
        icon = "table"
        label = "Comparer des mots"


class LaboBloc(_TableauBloc):
    class Meta:
        icon = "cogs"
        label = "Laboratoire (liste fermée)"
        help_text = ("Le lecteur combine une ligne et une colonne. Une case vide affiche « forme non attestée » : "
                     "rien n'est fabriqué.")


class MotsBloc(blocks.StructBlock):
    titre = blocks.CharBlock(max_length=120)
    texte = blocks.RichTextBlock(features=TEXTE, required=False)
    mots = blocks.ListBlock(SnippetChooserBlock("cours.Mot"), min_num=1)

    class Meta:
        icon = "list-ul"
        label = "Liste de mots"


class RepliqueBloc(blocks.StructBlock):
    qui = blocks.CharBlock(label="Qui parle", max_length=40)
    phrase = SnippetChooserBlock("cours.Mot", label="Phrase")


class DialogueBloc(blocks.StructBlock):
    titre = blocks.CharBlock(max_length=120)
    texte = blocks.RichTextBlock(features=TEXTE, required=False, label="La scène")
    repliques = blocks.ListBlock(RepliqueBloc(), min_num=2, label="Répliques")

    class Meta:
        icon = "openquote"
        label = "Dialogue"
        help_text = "Nos propres dialogues seulement : ne rien recopier d'un livre."


class RegleBloc(blocks.StructBlock):
    titre = blocks.CharBlock(max_length=120)
    texte = blocks.RichTextBlock(features=TEXTE)
    linguiste = blocks.RichTextBlock(features=TEXTE, required=False, label="Pour aller plus loin (linguiste)",
                                     help_text="Résumé avec nos mots et renvoi à la page. Ne pas recopier la source.")

    class Meta:
        icon = "info-circle"
        label = "Règle"


class CorpsLecon(blocks.StreamBlock):
    dialogue = DialogueBloc()
    comparer = ComparerBloc()
    mots = MotsBloc()
    regle = RegleBloc()
    labo = LaboBloc()


def mots_du_bloc(bloc):
    """Mots utilisés par un bloc de leçon, dans l'ordre d'affichage."""
    valeur = bloc.value
    if bloc.block_type in ("comparer", "labo"):
        for ligne in valeur["lignes"]:
            yield from (m for m in (ligne["mot_1"], ligne["mot_2"], ligne["mot_3"]) if m)
    elif bloc.block_type == "mots":
        yield from (m for m in valeur["mots"] if m)
    elif bloc.block_type == "dialogue":
        yield from (r["phrase"] for r in valeur["repliques"] if r["phrase"])


def ids_du_bloc(bloc):
    """Comme mots_du_bloc, mais sur la donnée brute : les numéros seulement, sans requête."""
    def elements(liste):  # Wagtail range chaque élément de liste dans {"type": "item", "value": …}
        return [x["value"] if isinstance(x, dict) and x.get("type") == "item" else x for x in liste or []]

    valeur = bloc["value"]
    if bloc["type"] in ("comparer", "labo"):
        ids = [ligne.get(f"mot_{i}") for ligne in elements(valeur["lignes"]) for i in (1, 2, 3)]
    elif bloc["type"] == "mots":
        ids = elements(valeur["mots"])
    elif bloc["type"] == "dialogue":
        ids = [x["phrase"] for x in elements(valeur["repliques"])]
    else:
        ids = []
    return [i for i in ids if i]
