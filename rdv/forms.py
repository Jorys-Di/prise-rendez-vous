from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import JOURS_SEMAINE, Commerce, Fermeture, Horaire, RendezVous, Service


def _sans_espaces(valeur: str) -> str:
    return ''.join(valeur.split())


class InscriptionForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        fields = ('username',)


class CommerceForm(forms.ModelForm):
    class Meta:
        model = Commerce
        fields = ('nom', 'adresse', 'whatsapp', 'adresse_publique')

    def clean_whatsapp(self) -> str:
        return _sans_espaces(self.cleaned_data['whatsapp'])


class ServiceForm(forms.ModelForm):
    class Meta:
        model = Service
        fields = ('nom', 'duree_minutes', 'prix_fcfa')
        labels = {'prix_fcfa': 'Prix en FCFA (optionnel)'}


class FermetureForm(forms.ModelForm):
    date = forms.DateField(label='date', widget=forms.DateInput(attrs={'type': 'date'}))

    class Meta:
        model = Fermeture
        fields = ('date', 'motif')


class ReservationForm(forms.ModelForm):
    class Meta:
        model = RendezVous
        fields = ('client_nom', 'client_telephone')
        labels = {'client_nom': 'Votre nom', 'client_telephone': 'Votre téléphone'}

    def clean_client_telephone(self) -> str:
        return _sans_espaces(self.cleaned_data['client_telephone'])


class HorairesForm(forms.Form):
    """Un bloc ouvert/ouverture/fermeture par jour de la semaine."""

    def __init__(self, *args, horaires_existants=(), **kwargs):
        super().__init__(*args, **kwargs)
        par_jour = {horaire.jour: horaire for horaire in horaires_existants}
        for numero, libelle in JOURS_SEMAINE:
            horaire = par_jour.get(numero)
            self.fields[f'ouvert_{numero}'] = forms.BooleanField(
                label=libelle, required=False, initial=horaire is not None
            )
            self.fields[f'ouverture_{numero}'] = forms.TimeField(
                label='ouverture', required=False,
                initial=horaire.ouverture if horaire else None,
                widget=forms.TimeInput(attrs={'type': 'time'}),
            )
            self.fields[f'fermeture_{numero}'] = forms.TimeField(
                label='fermeture', required=False,
                initial=horaire.fermeture if horaire else None,
                widget=forms.TimeInput(attrs={'type': 'time'}),
            )

    @property
    def lignes(self):
        """Une ligne par jour, prête à être affichée dans le gabarit."""
        return [
            (libelle, self[f'ouvert_{numero}'], self[f'ouverture_{numero}'], self[f'fermeture_{numero}'])
            for numero, libelle in JOURS_SEMAINE
        ]

    def clean(self):
        donnees = super().clean()
        for numero, libelle in JOURS_SEMAINE:
            if not donnees.get(f'ouvert_{numero}'):
                continue
            ouverture = donnees.get(f'ouverture_{numero}')
            fermeture = donnees.get(f'fermeture_{numero}')
            if ouverture is None or fermeture is None:
                self.add_error(None, f'{libelle} : indiquez les heures d\'ouverture et de fermeture.')
            elif fermeture <= ouverture:
                self.add_error(None, f'{libelle} : la fermeture doit être après l\'ouverture.')
        return donnees

    def horaires_saisis(self) -> dict[int, tuple]:
        """Renvoie {jour: (ouverture, fermeture)} pour les jours ouverts."""
        donnees = self.cleaned_data
        return {
            numero: (donnees[f'ouverture_{numero}'], donnees[f'fermeture_{numero}'])
            for numero, _ in JOURS_SEMAINE
            if donnees.get(f'ouvert_{numero}')
        }
