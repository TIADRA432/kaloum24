"""Contrôle des règles du dictionnaire. Code de sortie 1 s'il y a une violation.

Lancée à chaque déploiement (build.sh, non bloquante), aux tests, et affichée au tableau de bord
de l'admin. Ne lève jamais d'exception : un contrôle qui échoue devient une ligne « info »."""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import Count, Exists, F, OuterRef, Q
from django.utils import timezone

from kaloum24_v2.pulaar.models import (
    PulaarEntry, PulaarExample, PulaarExternalDictionary, PulaarProposal, PulaarRelation, PulaarSense,
    PulaarSource, PulaarTranslation,
)

ANCIEN = timedelta(days=30)
MAX_LISTE = 20  # au-delà, on donne le nombre et les premiers numéros


def _ids(qs):
    ids = list(qs.values_list("pk", flat=True)[:MAX_LISTE + 1])
    suite = "…" if len(ids) > MAX_LISTE else ""
    return ", ".join(str(i) for i in ids[:MAX_LISTE]) + suite


def _regles():
    """(nom, fonction) ; chaque fonction renvoie (violations, infos)."""

    def validees_sans_sens():
        v = [f"Entrée validée sans définition en pulaar : {e.lemma} (n° {e.pk})"
             for e in PulaarEntry.objects.filter(status=PulaarEntry.VALIDE).exclude(
                 Exists(PulaarSense.objects.filter(entry=OuterRef("pk")).exclude(text="")))]
        return v, []

    def liens_externes():
        return [f"Dictionnaire externe au modèle non sûr : {d.code}"
                for d in PulaarExternalDictionary.objects.all() if d.url_for("x") is None], []

    def sens_vides():
        return [f"Sens vide sur l'entrée n° {s.entry_id}" for s in PulaarSense.objects.filter(text="")], []

    def definitions_standard():
        """Une définition standard reprend un sens du même mot, une seule fois, et jamais une autre reprise."""
        r = PulaarSense.objects.filter(origine__isnull=False)
        v = []
        ailleurs = r.exclude(entry_id=F("origine__entry_id"))
        if ailleurs.exists():
            v.append(f"{ailleurs.count()} définition(s) standard rattachée(s) au sens d'un autre mot : sens n° {_ids(ailleurs)}")
        chaine = r.filter(origine__origine__isnull=False)
        if chaine.exists():
            v.append(f"{chaine.count()} définition(s) standard qui en reprend(nent) une autre : sens n° {_ids(chaine)}")
        doubles = PulaarSense.objects.annotate(n=Count("reprises")).filter(n__gt=1)
        if doubles.exists():
            v.append(f"{doubles.count()} sens repris par plusieurs définitions standard : sens n° {_ids(doubles)}")
        return v, [f"{r.count()} définition(s) standard reprenant le sens d'un livre."] if r.exists() else []

    def renvois():
        v = []
        r = PulaarEntry.objects.filter(status=PulaarEntry.RENVOI)
        orphelins = r.filter(redirect_to__isnull=True)
        if orphelins.exists():
            v.append(f"{orphelins.count()} renvoi(s) sans cible : n° {_ids(orphelins)}")
        en_chaine = r.filter(redirect_to__status=PulaarEntry.RENVOI)
        if en_chaine.exists():
            v.append(f"{en_chaine.count()} renvoi(s) vers un autre renvoi : n° {_ids(en_chaine)}")
        vers_soi = [e.pk for e in r.only("pk", "redirect_to_id") if e.redirect_to_id == e.pk]
        if vers_soi:
            v.append(f"Renvoi vers lui-même : n° {', '.join(map(str, vers_soi[:MAX_LISTE]))}")
        caches = r.filter(pk__in=PulaarEntry.objects.publiques().values("pk")).exclude(
            redirect_to__in=PulaarEntry.objects.publiques().values("pk")).exclude(redirect_to__isnull=True)
        infos = [f"{r.count()} renvoi(s) (pluriels rattachés à leur singulier)."]
        if caches.exists():
            v.append(f"{caches.count()} renvoi(s) public(s) vers une entrée non publique (le lecteur aurait une "
                     f"page 404) : n° {_ids(caches)}")
        return v, infos

    def contenu_non_publiable_en_public():
        """Sens, exemples ou traductions d'une source aux droits non établis, affichés sur une entrée publique."""
        pub = PulaarEntry.objects.publiques().values("pk")
        non_pub = ~Q(source__rights_status__in=PulaarSource.PUBLIABLES) & Q(source__isnull=False)
        v = []
        for modele, nom in ((PulaarSense, "sens"), (PulaarExample, "exemple(s)"), (PulaarTranslation, "traduction(s)")):
            qs = modele.objects.filter(non_pub, entry__in=pub)
            n = qs.count()
            if n:
                entrees = sorted(set(qs.values_list("entry_id", flat=True)[:MAX_LISTE]))
                v.append(f"{n} {nom} d'une source aux droits non établis sur des entrées publiques "
                         f"(entrées n° {', '.join(map(str, entrees))}{'…' if n > MAX_LISTE else ''})")
        return v, []

    def a_preciser():
        vieux = timezone.now() - ANCIEN
        n = PulaarEntry.objects.sans_renvois().filter(pos__code="a-preciser").count()
        n_vieux_sans_cn = (PulaarEntry.objects.sans_renvois()
                           .filter(pos__code="a-preciser", noun_class__isnull=True, created_at__lt=vieux).count())
        return [], [f"{n} entrée(s) en classe grammaticale « à préciser », dont {n_vieux_sans_cn} sans classe "
                    f"nominale depuis plus de {ANCIEN.days} jours."]

    def homographes_pluriels():
        """Mot vedette qui est aussi le pluriel (renvoi) d'un autre mot : à trier par un lexicographe."""
        renvoi_meme_mot = PulaarEntry.objects.filter(status=PulaarEntry.RENVOI, dialect=OuterRef("dialect"),
                                                     lemma=OuterRef("lemma")).exclude(pk=OuterRef("pk"))
        qs = PulaarEntry.objects.sans_renvois().filter(Exists(renvoi_meme_mot))
        plusieurs = (PulaarEntry.objects.sans_renvois()
                     .annotate(n=Count("senses", filter=Q(senses__text__icontains="innde keewal")))
                     .filter(n__gt=1))
        infos = []
        if qs.exists():
            infos.append(f"{qs.count()} mot(s) qui sont aussi le pluriel d'un autre mot (homographes à vérifier) : "
                         f"n° {_ids(qs)}")
        if plusieurs.exists():
            infos.append(f"{plusieurs.count()} entrée(s) pluriel de plusieurs mots (« innde keewal » répété) : "
                         f"n° {_ids(plusieurs)}")
        return [], infos

    def relations_vers_renvoi():
        qs = PulaarRelation.objects.filter(target__status=PulaarEntry.RENVOI).exclude(kind="plural")
        return [], ([f"{qs.count()} lien(s) entre mots qui pointent vers un renvoi (à rediriger vers le singulier)."]
                    if qs.exists() else [])

    def propositions():
        attente = PulaarProposal.objects.filter(status=PulaarProposal.EN_ATTENTE)
        vieilles = attente.filter(created_at__lt=timezone.now() - ANCIEN).count()
        return [], [f"{attente.count()} proposition(s) en attente de relecture, dont {vieilles} depuis plus de "
                    f"{ANCIEN.days} jours."]

    def comptes():
        cachees = PulaarEntry.objects.exclude(source__rights_status__in=PulaarSource.PUBLIABLES).count()
        sans_sens = PulaarEntry.objects.sans_renvois().filter(senses__isnull=True).count()
        infos = [f"{sans_sens} entrée(s) sans définition en pulaar (à définir).",
                 f"{PulaarTranslation.objects.filter(is_validated=False).count()} traduction(s) non vérifiée(s)."]
        if cachees:
            infos.insert(0, f"{cachees} entrée(s) non affichées au public (droits de la source non établis).")
        return [], infos

    return [
        ("validées sans définition", validees_sans_sens), ("liens externes", liens_externes),
        ("sens vides", sens_vides), ("définitions standard", definitions_standard), ("renvois", renvois),
        ("contenu non publiable en public", contenu_non_publiable_en_public),
        ("à préciser", a_preciser), ("homographes pluriels", homographes_pluriels),
        ("liens vers un renvoi", relations_vers_renvoi), ("propositions", propositions), ("comptes", comptes),
    ]


def verifier():
    """Renvoie (violations, infos) : listes de messages. Ne lève jamais d'exception."""
    violations, infos = [], []
    for nom, regle in _regles():
        try:
            v, i = regle()
        except Exception as exc:  # un contrôle cassé ne doit ni planter le build ni l'admin
            infos.append(f"Contrôle « {nom} » impossible : {type(exc).__name__}")
            continue
        violations += v
        infos += i
    return violations, infos


class Command(BaseCommand):
    help = "Vérifie les règles du dictionnaire (validé ⇒ définition pulaar, renvois, droits, liens externes…)."

    def handle(self, *args, **options):
        violations, infos = verifier()
        for m in infos:
            self.stdout.write(f"info : {m}")
        for m in violations:
            self.stderr.write(f"VIOLATION : {m}")
        if violations:
            raise SystemExit(1)
        self.stdout.write("Dictionnaire conforme.")
