"""Cours de pulaar (pular du Fuuta Jaloo). Voir docs/PLAN_COURS_PULAAR.md.

Deux règles tiennent dans le code :
1. Chaque mot a une source et une page : on cite où il est attesté.
2. Une leçon n'est publique que si TOUS ses mots ont été validés par une personne.
"""
import re
import unicodedata
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape
from django.utils.safestring import mark_safe
from modelcluster.fields import ParentalKey
from modelcluster.models import ClusterableModel
from wagtail.fields import StreamField
from wagtail.models import Orderable

from kaloum24_v2.pulaar.models import PulaarSource

from .blocs import CorpsLecon, mots_du_bloc

APOSTROPHES = str.maketrans({"’": "'", "ʼ": "'", "‘": "'", "`": "'"})


def normaliser(texte):
    return unicodedata.normalize("NFC", (texte or "").strip()).translate(APOSTROPHES)


class Mot(models.Model):
    A_VALIDER, VALIDE, A_CORRIGER = "a_valider", "valide", "a_corriger"
    STATUTS = [(A_VALIDER, "À valider"), (VALIDE, "Validé"), (A_CORRIGER, "À corriger")]

    forme = models.CharField("mot", max_length=120)
    marque = models.CharField("mot avec le son étudié entre crochets", max_length=140, blank=True,
                              help_text="Ex. « [aa]mugol » : le son entre crochets est souligné dans la leçon.")
    sens_fr = models.CharField("sens en français", max_length=200)
    source = models.ForeignKey(PulaarSource, on_delete=models.PROTECT, related_name="mots_cours",
                               help_text="Ouvrage où le mot est attesté.")
    page = models.CharField("page", max_length=60)
    statut = models.CharField(max_length=20, choices=STATUTS, default=A_VALIDER)
    remarque = models.TextField("remarque du relecteur", blank=True)
    valide_par = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="validé par", null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name="+")
    valide_le = models.DateTimeField("validé le", null=True, blank=True)

    class Meta:
        ordering = ["forme"]
        verbose_name = "mot du cours"
        verbose_name_plural = "mots du cours"
        constraints = [models.UniqueConstraint(fields=["forme", "sens_fr"], name="uq_cours_mot_forme_sens")]

    def __str__(self):
        return f"{self.forme} ({self.sens_fr})"

    def clean(self):
        self.forme, self.marque = normaliser(self.forme), normaliser(self.marque)
        if self.marque and re.sub(r"[\[\]]", "", self.marque) != self.forme:
            raise ValidationError({"marque": "Sans les crochets, ce texte doit être exactement le mot."})
        if self.marque and not re.fullmatch(r"[^\[\]]*\[[^\[\]]+\][^\[\]]*", self.marque):
            raise ValidationError({"marque": "Mets un seul son entre crochets, par exemple « [aa]mugol »."})

    def save(self, *args, **kwargs):
        self.forme, self.marque = normaliser(self.forme), normaliser(self.marque)
        super().save(*args, **kwargs)

    @property
    def est_valide(self):
        return self.statut == self.VALIDE

    @property
    def forme_html(self):
        texte = escape(self.marque or self.forme)
        return mark_safe(texte.replace("[", '<mark class="co-son">').replace("]", "</mark>"))

    @property
    def trou_html(self):
        texte = escape(self.marque or self.forme)
        return mark_safe(re.sub(r"\[.*?\]", '<span class="co-trou" aria-label="son à trouver">&nbsp;</span>', texte))

    @property
    def son_etudie(self):
        m = re.search(r"\[(.*?)\]", self.marque or "")
        return m.group(1) if m else ""

    @property
    def enregistrement(self):
        """Enregistrement en service, avec l'accord du locuteur (préchargé par les vues)."""
        return next((e for e in self.enregistrements.all() if e.actif and e.consentement), None)

    @property
    def son_url(self):
        e = self.enregistrement
        return e.fichier.url if e else ""

    def valider(self, utilisateur):
        self.statut, self.valide_par, self.valide_le = self.VALIDE, utilisateur, timezone.now()
        self.save(update_fields=["statut", "valide_par", "valide_le"])

    def depublier_lecons(self):
        """Un mot contesté ne reste pas en ligne : ses leçons repassent en brouillon. Renvoie leurs titres."""
        touchees = [x for x in Lecon.objects.publiees() if any(m.pk == self.pk for m in x.mots())]
        Lecon.objects.filter(pk__in=[x.pk for x in touchees]).update(statut=Lecon.BROUILLON)
        return [x.titre_fr for x in touchees]

    def en_json(self):
        return {"id": self.pk, "forme": self.forme, "html": str(self.forme_html), "sens": self.sens_fr,
                "son": self.son_url}


def chemin_audio(instance, nom):
    return f"cours/audio/{uuid.uuid4().hex}.wav"


class Enregistrement(models.Model):
    """Voix d'un locuteur pour un mot. Un seul en service ; les anciens sont gardés, inactifs."""

    mot = models.ForeignKey(Mot, on_delete=models.CASCADE, related_name="enregistrements")
    fichier = models.FileField(upload_to=chemin_audio)
    duree_ms = models.PositiveIntegerField("durée (ms)", default=0)
    locuteur = models.CharField(max_length=120)
    consentement = models.BooleanField("accord du locuteur pour la diffusion", default=False)
    actif = models.BooleanField("en service", default=True)
    cree_par = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="+")
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-cree_le"]
        verbose_name = "enregistrement"
        constraints = [models.UniqueConstraint(fields=["mot"], condition=models.Q(actif=True),
                                               name="uq_cours_enregistrement_actif")]

    def __str__(self):
        return f"{self.mot.forme} par {self.locuteur}"


class Module(models.Model):
    ordre = models.PositiveSmallIntegerField(default=0)
    slug = models.SlugField(unique=True)
    titre_fr = models.CharField("titre", max_length=120)
    description = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ["ordre"]

    def __str__(self):
        return self.titre_fr


class LeconQuerySet(models.QuerySet):
    def publiees(self):
        return self.filter(statut=Lecon.PUBLIEE)

    def visibles_pour(self, utilisateur):
        return self if peut_editer(utilisateur) else self.publiees()


def peut_editer(utilisateur):
    return bool(utilisateur and utilisateur.is_authenticated and utilisateur.has_perm("cours.change_mot"))


class Lecon(ClusterableModel):
    BROUILLON, PUBLIEE = "brouillon", "publiee"
    STATUTS = [(BROUILLON, "Brouillon (équipe seulement)"), (PUBLIEE, "Publiée")]

    module = models.ForeignKey(Module, on_delete=models.PROTECT, related_name="lecons")
    ordre = models.PositiveSmallIntegerField(default=0)
    slug = models.SlugField(unique=True)
    titre_fr = models.CharField("titre", max_length=120)
    titre_ff = models.CharField("titre en pulaar", max_length=120, blank=True,
                                help_text="Seulement un terme attesté ou donné par un locuteur.")
    objectif = models.CharField("à la fin, tu sauras…", max_length=200)
    minutes = models.PositiveSmallIntegerField("durée indicative (minutes)", default=5)
    corps = StreamField(CorpsLecon(), blank=True)
    statut = models.CharField(max_length=20, choices=STATUTS, default=BROUILLON)

    objects = LeconQuerySet.as_manager()

    class Meta:
        ordering = ["module__ordre", "ordre"]
        verbose_name = "leçon"

    def __str__(self):
        return self.titre_fr

    def get_absolute_url(self):
        return reverse("cours:lecon", args=[self.slug])

    def mots(self):
        """Tous les mots de la leçon (corps et exercices), sans doublon, dans l'ordre."""
        vus = {}
        for bloc in self.corps:
            for mot in mots_du_bloc(bloc):
                vus.setdefault(mot.pk, mot)
        for ex in self.exercices.select_related("mot", "autre"):
            for mot in (ex.mot, ex.autre):
                if mot:
                    vus.setdefault(mot.pk, mot)
        return list(vus.values())

    def mots_non_valides(self):
        return [m for m in self.mots() if not m.est_valide]

    def clean(self):
        if self.statut == self.PUBLIEE:
            reste = self.mots_non_valides()
            if reste:
                noms = ", ".join(m.forme for m in reste[:8]) + ("…" if len(reste) > 8 else "")
                raise ValidationError({"statut": f"{len(reste)} mot(s) à valider avant de publier : {noms}."})


class Exercice(Orderable):
    SENS, MOT, TROU, ECRIRE, OREILLE = "sens", "mot", "trou", "ecrire", "oreille"
    TYPES = [
        (SENS, "Le mot est donné, trouver le sens"),
        (MOT, "Le sens est donné, trouver le mot"),
        (TROU, "Compléter le mot (son entre crochets)"),
        (ECRIRE, "Écrire le mot"),
        (OREILLE, "Écouter et reconnaître (masqué sans enregistrement)"),
    ]
    CONSIGNES = {SENS: "Que veut dire ce mot\u00a0?", MOT: "Quel mot correspond à ce sens\u00a0?", TROU: "Complète le mot.",
                 ECRIRE: "Écris le mot en pular.", OREILLE: "Quel mot entends-tu\u00a0?"}

    lecon = ParentalKey(Lecon, on_delete=models.CASCADE, related_name="exercices")
    type = models.CharField(max_length=10, choices=TYPES)
    mot = models.ForeignKey(Mot, on_delete=models.PROTECT, related_name="+", verbose_name="mot attendu")
    autre = models.ForeignKey(Mot, on_delete=models.PROTECT, related_name="+", null=True, blank=True,
                              verbose_name="mot à ne pas confondre")
    choix = models.CharField("choix pour « compléter »", max_length=60, blank=True, help_text="Ex. « a|aa » ou « y|ƴ ».")
    explication = models.CharField(max_length=250, blank=True, help_text="Vide : les deux mots et leur sens.")

    class Meta(Orderable.Meta):
        verbose_name = "exercice"

    def clean(self):
        if self.type == self.TROU and self.mot_id:
            if not self.mot.son_etudie:
                raise ValidationError({"mot": "Ce mot n'a pas de son entre crochets."})
            if self.mot.son_etudie not in self.liste_choix():
                raise ValidationError({"choix": f"La bonne réponse « {self.mot.son_etudie} » n'est pas dans les choix."})
        if self.type == self.OREILLE and not self.autre_id:
            raise ValidationError({"autre": "Indique le mot à ne pas confondre."})

    def liste_choix(self):
        return [c.strip() for c in normaliser(self.choix).split("|") if c.strip()]

    def jouable(self):
        return self.type != self.OREILLE or bool(self.mot.son_url and self.autre and self.autre.son_url)

    def en_json(self, mots):
        """Exercice prêt à jouer. `mots` : mots de la leçon, où l'on prend les autres réponses proposées."""
        m, a = self.mot, self.autre
        d = {"id": self.pk, "type": self.type, "consigne": self.CONSIGNES[self.type], "mot": m.en_json(),
             "explication": self.explication or " ".join(f"{x.forme}\u00a0: {x.sens_fr}." for x in (m, a) if x)}
        if self.type == self.TROU:
            d.update(trou=str(self.mot.trou_html), choix=[{"v": c, "t": c} for c in self.liste_choix()], juste=m.son_etudie)
        elif self.type in (self.SENS, self.MOT, self.OREILLE):
            groupe = [m] + ([a] if a else [])
            if self.type != self.OREILLE:  # complète à quatre réponses, sens tous différents
                i = next((n for n, x in enumerate(mots) if x.pk == m.pk), 0)
                for x in mots[i + 1:] + mots[:i]:  # départ décalé : pas toujours les mêmes réponses
                    if len(groupe) >= 4:
                        break
                    if x.pk not in {g.pk for g in groupe} and x.sens_fr not in {g.sens_fr for g in groupe}:
                        groupe.append(x)
            d.update(choix=[{"v": str(x.pk), "t": x.sens_fr if self.type == self.SENS else x.forme,
                             "ff": self.type != self.SENS} for x in groupe], juste=str(m.pk))
        else:
            d.update(juste=m.forme)
        return d
