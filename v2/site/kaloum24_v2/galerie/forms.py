from django import forms

from .models import PhotoGeo


def mots_cles(texte):
    """« marché, Kaloum ,  pêche » → ['marché', 'Kaloum', 'pêche'] (10 au plus, 40 caractères chacun)."""
    vus, resultat = set(), []
    for brut in (texte or "").replace(";", ",").split(","):
        mot = " ".join(brut.split())[:40]
        if mot and mot.lower() not in vus:
            vus.add(mot.lower())
            resultat.append(mot)
    return resultat[:10]


class PositionMixin(forms.Form):
    """Champs remplis par le navigateur : EXIF lu avant compression, repère posé sur la carte, GPS."""

    latitude = forms.FloatField(required=False, min_value=-90, max_value=90, widget=forms.HiddenInput)
    longitude = forms.FloatField(required=False, min_value=-180, max_value=180, widget=forms.HiddenInput)
    source_position = forms.ChoiceField(
        required=False, widget=forms.HiddenInput,
        choices=[("", ""), (PhotoGeo.SOURCE_EXIF, ""), (PhotoGeo.SOURCE_CARTE, ""), (PhotoGeo.SOURCE_APPAREIL, "")],
    )
    precision_m = forms.FloatField(required=False, min_value=0, max_value=100_000, widget=forms.HiddenInput)
    prise_le = forms.DateTimeField(required=False, widget=forms.HiddenInput)

    def clean(self):
        donnees = super().clean()
        lat, lng = donnees.get("latitude"), donnees.get("longitude")
        if (lat is None) != (lng is None):
            raise forms.ValidationError("Position incomplète : replace le repère sur la carte.")
        if lat is not None and (lat, lng) == (0, 0):
            donnees["latitude"] = donnees["longitude"] = None
        return donnees

    def position(self):
        d = self.cleaned_data
        return None if d.get("latitude") is None else (d["latitude"], d["longitude"])


class ContributionForm(PositionMixin):
    photo = forms.FileField(label="Photo")
    titre = forms.CharField(label="Titre", max_length=140)
    nom_lieu = forms.CharField(label="Lieu", max_length=140, help_text="Quartier, ville ou lieu-dit.")
    description = forms.CharField(label="Description courte", max_length=600, required=False,
                                  widget=forms.Textarea(attrs={"rows": 3}))
    mots_cles = forms.CharField(label="Mots-clés", max_length=300, required=False,
                                help_text="Séparés par des virgules : marché, pêche, Kaloum…")
    credit = forms.CharField(label="Votre nom ou pseudonyme", max_length=120,
                             help_text="Affiché sous la photo comme crédit.")
    licence = forms.ChoiceField(label="Réutilisation", choices=PhotoGeo.LICENCES, initial="cc-by-4.0")
    precision = forms.ChoiceField(
        label="Position affichée", widget=forms.RadioSelect, initial="approx",
        choices=[("approx", "Approximative (environ 100 m), recommandé"), ("exacte", "Exacte")],
    )
    contact = forms.EmailField(label="E-mail", required=False,
                               help_text="Seulement pour vous prévenir de la publication. Jamais affiché.")
    droits = forms.BooleanField(
        label="J'ai pris cette photo (ou j'ai le droit de la publier) et les personnes reconnaissables sont d'accord.",
    )
    # Piège à robots : champ caché aux humains, qui doit rester vide.
    site_web = forms.CharField(required=False, label="Ne pas remplir", widget=forms.TextInput(
        attrs={"tabindex": "-1", "autocomplete": "off"}))

    def clean_site_web(self):
        if self.cleaned_data.get("site_web"):
            raise forms.ValidationError("Envoi refusé.")
        return ""


class ImportRedactionForm(PositionMixin):
    """Admin : une photo par requête (le navigateur envoie la liste photo par photo)."""

    photo = forms.FileField()
    credit = forms.CharField(max_length=120)
    licence = forms.ChoiceField(choices=PhotoGeo.LICENCES)
    nom_lieu = forms.CharField(max_length=140, required=False)
