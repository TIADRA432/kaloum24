"""Crée la page /vitrines/ et, si aucun métier n'existe, une liste de départ de métiers et de caractéristiques.

La liste de départ est une PROPOSITION de vocabulaire, à valider par le propriétaire ou des gens du
métier ; elle se modifie dans l'admin (menu « Vitrine des métiers »). Aucun artisan n'est créé.
Idempotent : ne touche plus à rien une fois la page et des métiers présents.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from kaloum24_v2.home.models import HomePage
from kaloum24_v2.vitrine.models import Caracteristique, Domaine, Metier, Valeur, VitrinesPage

OCCASIONS = ["Quotidien", "Mariage", "Baptême", "Fête religieuse", "Soirée", "Travail"]
POUR = ["Femme", "Homme", "Enfant"]
DEPART = {
    "Mode et beauté": {
        "Couture": [
            ("Pour", True, POUR),
            ("Type de tenue", True, ["Grand boubou", "Complet", "Robe", "Ensemble pagne", "Tenue de mariage"]),
            ("Tissu", True, ["Wax", "Bazin", "Lépi", "Soie", "Dentelle", "Autre"]),
            ("Occasion", True, OCCASIONS),
        ],
        "Coiffure": [
            ("Pour", True, POUR),
            ("Type", True, ["Tresses", "Nattes collées", "Vanilles", "Tissage", "Perruque", "Coupe", "Soins"]),
            ("Occasion", True, OCCASIONS),
        ],
        "Maquillage": [
            ("Style", True, ["Naturel", "Mariée", "Soirée", "Séance photo"]),
            ("Occasion", True, OCCASIONS),
        ],
    }
}

INTRODUCTION = ("Des artisans et professionnels de Guinée montrent leur travail. Choisissez un métier, "
                "filtrez par style ou par quartier, puis contactez directement la personne.")


class Command(BaseCommand):
    help = "Crée la page /vitrines/ et une liste de départ de métiers (idempotent)."

    @transaction.atomic
    def handle(self, *args, **options):
        if not VitrinesPage.objects.exists():
            home = HomePage.objects.first()
            if home is None:
                self.stderr.write("Aucune HomePage : lancer d'abord init_kaloum24.")
                return
            page = VitrinesPage(title="Vitrine des métiers", slug="vitrines", introduction=INTRODUCTION)
            home.add_child(instance=page)
            page.save_revision().publish()
            self.stdout.write(f"Page vitrine créée : {page.get_url() or page.url_path}")
        if Metier.objects.exists():
            self.stdout.write("Métiers déjà présents : liste de départ non appliquée.")
            return
        for i, (nom_domaine, metiers) in enumerate(DEPART.items()):
            domaine = Domaine.objects.create(nom=nom_domaine, ordre=i)
            for j, (nom_metier, caracs) in enumerate(metiers.items()):
                metier = Metier.objects.create(domaine=domaine, nom=nom_metier, ordre=j)
                for k, (libelle, multiple, valeurs) in enumerate(caracs):
                    carac = Caracteristique.objects.create(metier=metier, libelle=libelle, choix_multiple=multiple, ordre=k)
                    for n, v in enumerate(valeurs):
                        Valeur.objects.create(caracteristique=carac, libelle=v, sort_order=n)
        self.stdout.write(self.style.SUCCESS("Liste de départ créée (à valider dans l'admin)."))
