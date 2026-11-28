from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.utils.crypto import get_random_string

DUREES_SERVICE = [(30, '30 minutes'), (60, '1 heure'), (90, '1 h 30'), (120, '2 heures')]
JOURS_SEMAINE = [
    (0, 'Lundi'), (1, 'Mardi'), (2, 'Mercredi'), (3, 'Jeudi'),
    (4, 'Vendredi'), (5, 'Samedi'), (6, 'Dimanche'),
]
STATUT_CONFIRME = 'confirme'
STATUT_ANNULE = 'annule'
STATUTS_RDV = [(STATUT_CONFIRME, 'Confirmé'), (STATUT_ANNULE, 'Annulé')]

telephone_validator = RegexValidator(
    regex=r'^\+?\d{8,15}$',
    message='Entrez un numéro de 8 à 15 chiffres, avec ou sans « + ».',
)


def generer_jeton() -> str:
    return get_random_string(48)


class Commerce(models.Model):
    proprietaire = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='commerce'
    )
    nom = models.CharField('nom du commerce', max_length=120)
    adresse = models.CharField('adresse', max_length=200, blank=True)
    whatsapp = models.CharField(
        'numéro WhatsApp (format international)',
        max_length=20,
        validators=[telephone_validator],
        help_text='Ex. : +22997000000',
    )
    adresse_publique = models.SlugField(
        'adresse publique', max_length=80, unique=True,
        help_text='Ex. : salon-aicha, pour la page /c/salon-aicha/',
    )

    class Meta:
        ordering = ['nom']

    def __str__(self) -> str:
        return self.nom


class Service(models.Model):
    commerce = models.ForeignKey(Commerce, on_delete=models.CASCADE, related_name='services')
    nom = models.CharField('nom du service', max_length=120)
    duree_minutes = models.PositiveSmallIntegerField('durée', choices=DUREES_SERVICE)
    prix_fcfa = models.PositiveIntegerField('prix (FCFA)', null=True, blank=True)

    class Meta:
        ordering = ['nom']

    def __str__(self) -> str:
        return self.nom


class Horaire(models.Model):
    commerce = models.ForeignKey(Commerce, on_delete=models.CASCADE, related_name='horaires')
    jour = models.PositiveSmallIntegerField(
        choices=JOURS_SEMAINE,
        validators=[MinValueValidator(0), MaxValueValidator(6)],
    )
    ouverture = models.TimeField('ouverture')
    fermeture = models.TimeField('fermeture')

    class Meta:
        ordering = ['jour']
        constraints = [
            models.UniqueConstraint(fields=['commerce', 'jour'], name='un_horaire_par_jour'),
            models.CheckConstraint(
                condition=models.Q(fermeture__gt=models.F('ouverture')),
                name='fermeture_apres_ouverture',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.get_jour_display()} {self.ouverture:%H:%M}–{self.fermeture:%H:%M}'


class Fermeture(models.Model):
    commerce = models.ForeignKey(Commerce, on_delete=models.CASCADE, related_name='fermetures')
    date = models.DateField('date')
    motif = models.CharField('motif', max_length=120, blank=True)

    class Meta:
        ordering = ['date']
        constraints = [
            models.UniqueConstraint(fields=['commerce', 'date'], name='une_fermeture_par_date'),
        ]

    def __str__(self) -> str:
        return f'{self.date:%d/%m/%Y} {self.motif}'.strip()


class RendezVous(models.Model):
    commerce = models.ForeignKey(Commerce, on_delete=models.CASCADE, related_name='rendez_vous')
    service = models.ForeignKey(Service, on_delete=models.PROTECT, related_name='rendez_vous')
    debut = models.DateTimeField('début')
    fin = models.DateTimeField('fin')
    client_nom = models.CharField('nom du client', max_length=120)
    client_telephone = models.CharField(
        'téléphone du client', max_length=20, validators=[telephone_validator]
    )
    statut = models.CharField(max_length=10, choices=STATUTS_RDV, default=STATUT_CONFIRME)
    jeton_annulation = models.CharField(
        max_length=64, unique=True, default=generer_jeton, editable=False
    )
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['debut']

    def __str__(self) -> str:
        return f'{self.client_nom} – {self.debut:%d/%m/%Y %H:%M}'


class CaseOccupee(models.Model):
    """Une case de 30 minutes réservée. (commerce, debut) est unique : la base
    refuse ainsi deux réservations sur le même créneau, même en cas de course."""

    commerce = models.ForeignKey(Commerce, on_delete=models.CASCADE, related_name='cases')
    debut = models.DateTimeField('début de la case')
    rendez_vous = models.ForeignKey(
        RendezVous, on_delete=models.CASCADE, related_name='cases'
    )

    class Meta:
        ordering = ['debut']
        constraints = [
            models.UniqueConstraint(fields=['commerce', 'debut'], name='case_unique_par_commerce'),
        ]

    def __str__(self) -> str:
        return f'{self.debut:%d/%m/%Y %H:%M}'
