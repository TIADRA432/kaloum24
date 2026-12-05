"""Formulaire public « Proposer un mot » : tout ce qu'une fiche peut contenir est proposé,
seuls quelques champs sont obligatoires (spécification SPEC_FICHE_ET_CONTRIBUTION_PULAAR, 2026-12-05).

Obligatoires : mot, variété, classe grammaticale, au moins une définition en pulaar et, pour un nom,
le pluriel (sans échappatoire). Audio et image : contact obligatoire (+ consentement / droits).
Les blocs répétables (sens, traductions, autres formes) arrivent en listes de même longueur."""
import os

from django import forms
from django.core.exceptions import ValidationError

from .models import PulaarDialect, PulaarDomain, PulaarEntry, PulaarEntryVariant, PulaarNounClass, PulaarPos

TAILLE_MAX = 10 * 1024 * 1024  # même limite que le stockage des médias
EXT_AUDIO = (".mp3", ".m4a", ".aac", ".ogg", ".wav", ".webm", ".flac")
EXT_IMAGE = (".jpg", ".jpeg", ".png", ".webp")
MAX_SENS, MAX_TRADUCTIONS, MAX_FORMES = 10, 20, 20
LANGUES = [("fra", "français"), ("eng", "anglais"), ("wol", "wolof"), ("man", "mandingue"),
           ("sus", "soussou"), ("ara", "arabe"), ("autre", "autre (code ISO à 3 lettres)")]


def _fichier(f, extensions, quoi):
    if not f:
        return f
    if f.size > TAILLE_MAX:
        raise ValidationError(f"Fichier {quoi} trop lourd (10 Mo au plus).")
    if os.path.splitext(f.name.lower())[1] not in extensions:
        raise ValidationError(f"Format {quoi} accepté : " + ", ".join(e.lstrip(".") for e in extensions) + ".")
    return f


class ProposalForm(forms.Form):
    # — Le mot (obligatoire) —
    term_lemma = forms.CharField(label="Mot en pulaar", max_length=200)
    # Toujours pré-remplis (Pular de Guinée, « À préciser ») : jamais vides une fois envoyés.
    dialect = forms.ModelChoiceField(label="Variété du pulaar", queryset=PulaarDialect.objects.all(),
                                     empty_label=None, required=False)
    pos = forms.ModelChoiceField(label="Classe grammaticale", queryset=PulaarPos.objects.all(), empty_label=None,
                                 required=False, help_text="« À préciser » si tu ne sais pas.")
    plural_form = forms.CharField(label="Pluriel", max_length=200, required=False,
                                  help_text="Obligatoire pour un nom.")
    classe_singulier = forms.ModelChoiceField(label="Classe nominale du singulier", required=False,
                                              queryset=PulaarNounClass.objects.all(), empty_label="— Je ne sais pas —")
    classe_pluriel = forms.ModelChoiceField(label="Classe nominale du pluriel", required=False,
                                            queryset=PulaarNounClass.objects.all(), empty_label="— Je ne sais pas —")
    # — Prononciation —
    api = forms.CharField(label="Prononciation (alphabet phonétique)", max_length=200, required=False)
    audio_file = forms.FileField(label="Enregistrement audio", required=False)
    locuteur = forms.CharField(label="Qui parle ? (nom ou pseudonyme)", max_length=120, required=False)
    consentement_audio = forms.BooleanField(label="La personne enregistrée accepte que sa voix soit publiée.",
                                            required=False)
    # — Origine —
    origine = forms.ChoiceField(label="Origine du mot", required=False,
                                choices=[("", "— Je ne sais pas —"), *PulaarEntry.ORIGINES])
    langue_origine = forms.CharField(label="Langue d'origine (si emprunt)", max_length=80, required=False)
    etymologie = forms.CharField(label="Étymologie", required=False, widget=forms.Textarea)
    # — Mots liés, usage —
    synonymes = forms.CharField(label="Synonymes (séparés par des virgules)", max_length=500, required=False)
    contraires = forms.CharField(label="Contraires", max_length=500, required=False)
    famille = forms.CharField(label="Mots de la même famille", max_length=500, required=False)
    domain = forms.ModelChoiceField(label="Domaine", queryset=PulaarDomain.objects.all(), required=False,
                                    empty_label="— Aucun —")
    note_usage = forms.CharField(label="Note d'usage (registre, région, emploi)", required=False, widget=forms.Textarea)
    # — Image —
    image_file = forms.FileField(label="Image", required=False)
    credit_image = forms.CharField(label="Auteur de l'image / licence", max_length=300, required=False)
    droits_image = forms.BooleanField(label="J'ai le droit de partager cette image.", required=False)
    # — Provenance et contributeur —
    justification = forms.CharField(label="D'où vient ce mot ?", required=False, widget=forms.Textarea)
    contributor_name = forms.CharField(label="Ton nom", required=False, max_length=120)
    show_name = forms.BooleanField(label="Afficher mon nom comme contributeur", required=False)
    contributor_contact = forms.CharField(label="Contact (téléphone ou e-mail, jamais publié)", required=False,
                                          max_length=200)
    # Piège à robots : un humain ne voit pas ce champ, un robot le remplit.
    site_web = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["dialect"].initial = PulaarDialect.objects.filter(code="fuf").first()
        self.fields["pos"].initial = PulaarPos.objects.filter(code="a-preciser").first()
        donnees = self.data if self.is_bound else None
        self.sens = self._groupes(donnees, ("sens_definition", "sens_exemple", "sens_exemple_trad"), MAX_SENS)
        self.traductions = self._groupes(donnees, ("tr_langue", "tr_code", "tr_mot"), MAX_TRADUCTIONS)
        self.autres_formes = self._groupes(donnees, ("forme", "forme_type"), MAX_FORMES)
        if donnees is not None and not self.sens and (donnees.get("definition_ff") or "").strip():
            # ancien formulaire (un seul champ) : encore accepté
            self.sens = [{"sens_definition": donnees["definition_ff"].strip()[:2000], "sens_exemple": "",
                          "sens_exemple_trad": ""}]
        if donnees is not None and not self.traductions and (donnees.get("translation_fr") or "").strip():
            self.traductions = [{"tr_langue": "fra", "tr_code": "", "tr_mot": donnees["translation_fr"].strip()[:300]}]

    @staticmethod
    def _groupes(donnees, cles, plafond):
        if donnees is None:
            return []
        listes = [donnees.getlist(k) for k in cles]
        n = min(max((len(x) for x in listes), default=0), plafond)
        return [{k: (listes[j][i] if i < len(listes[j]) else "").strip()[:2000] for j, k in enumerate(cles)}
                for i in range(n)]

    def clean_audio_file(self):
        return _fichier(self.cleaned_data.get("audio_file"), EXT_AUDIO, "audio")

    def clean_image_file(self):
        return _fichier(self.cleaned_data.get("image_file"), EXT_IMAGE, "image")

    def clean(self):
        d = super().clean()
        d["dialect"] = d.get("dialect") or self.fields["dialect"].initial
        d["pos"] = d.get("pos") or self.fields["pos"].initial
        if not [s for s in self.sens if len(s["sens_definition"]) >= 5]:
            self.add_error(None, "Écris au moins une définition en pulaar (5 caractères au moins).")
        pos = d.get("pos")
        if pos is not None and pos.code == "nom" and not (d.get("plural_form") or "").strip():
            self.add_error("plural_form", "Pour un nom, le pluriel est obligatoire.")
        contact = (d.get("contributor_contact") or "").strip()
        if d.get("audio_file"):
            if not d.get("consentement_audio"):
                self.add_error("consentement_audio", "Sans l'accord de la personne enregistrée, on ne peut pas garder l'audio.")
            if not contact:
                self.add_error("contributor_contact", "Un contact est obligatoire quand tu envoies un audio ou une image.")
        if d.get("image_file"):
            if not d.get("droits_image"):
                self.add_error("droits_image", "Confirme que tu as le droit de partager cette image.")
            if not contact and "contributor_contact" not in self.errors:
                self.add_error("contributor_contact", "Un contact est obligatoire quand tu envoies un audio ou une image.")
        for t in self.traductions:
            code = t["tr_code"].lower() if t["tr_langue"] == "autre" else t["tr_langue"]
            if t["tr_mot"] and not (len(code) == 3 and code.isalpha()):
                self.add_error(None, f"Traduction « {t['tr_mot'][:40]} » : langue inconnue (code ISO à 3 lettres).")
        return d

    def contenu(self):
        """Ce qui va dans PulaarProposal.contenu."""
        d = self.cleaned_data
        types = dict(PulaarEntryVariant.TYPES)
        c = {
            "sens": [{"definition": s["sens_definition"], "exemple": s["sens_exemple"],
                      "exemple_trad": s["sens_exemple_trad"]} for s in self.sens if s["sens_definition"]],
            "traductions": [{"langue": (t["tr_code"] if t["tr_langue"] == "autre" else t["tr_langue"]).lower(),
                             "mot": t["tr_mot"][:300]} for t in self.traductions if t["tr_mot"]],
            "autres_formes": [{"forme": f["forme"][:200], "type": f["forme_type"] if f["forme_type"] in types else "variant"}
                              for f in self.autres_formes if f["forme"]],
            "classe_singulier": d["classe_singulier"].marker if d.get("classe_singulier") else "",
            "classe_pluriel": d["classe_pluriel"].marker if d.get("classe_pluriel") else "",
        }
        for cle in ("api", "locuteur", "origine", "langue_origine", "etymologie", "synonymes", "contraires",
                    "famille", "note_usage", "credit_image"):
            c[cle] = (d.get(cle) or "").strip()
        c["consentement_audio"] = bool(d.get("consentement_audio") and d.get("audio_file"))
        c["droits_image"] = bool(d.get("droits_image") and d.get("image_file"))
        return {k: v for k, v in c.items() if v not in ("", [], False)}
