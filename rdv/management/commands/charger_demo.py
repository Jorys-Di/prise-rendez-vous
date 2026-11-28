"""Crée un commerce de démonstration inventé (aucune vraie donnée client)."""

from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from rdv.models import Commerce, Horaire, Service
from rdv.services import ReservationImpossible, reserver

COMPTE_DEMO = 'demo'
MOT_DE_PASSE_DEMO = 'demo-country-2027'
CLIENTS_INVENTES = [
    ('Mariam D.', '22997010101'),
    ('Serge A.', '22966020202'),
    ('Fatou K.', '22961030303'),
]


class Command(BaseCommand):
    help = 'Crée le commerce de démonstration « Salon Aicha » avec services et rendez-vous inventés.'

    def handle(self, *args, **options):
        utilisateur_model = get_user_model()
        if utilisateur_model.objects.filter(username=COMPTE_DEMO).exists():
            self.stdout.write('Le compte de démonstration existe déjà.')
            return
        with transaction.atomic():
            commerce = self._creer_commerce(utilisateur_model)
            services = self._creer_services(commerce)
            self._creer_horaires(commerce)
            self._creer_rendez_vous(commerce, services)
        self.stdout.write(self.style.SUCCESS(
            f'Démo prête : compte « {COMPTE_DEMO} », mot de passe « {MOT_DE_PASSE_DEMO} », '
            f'page publique /c/salon-aicha/'
        ))

    def _creer_commerce(self, utilisateur_model) -> Commerce:
        utilisateur = utilisateur_model.objects.create_user(COMPTE_DEMO, password=MOT_DE_PASSE_DEMO)
        return Commerce.objects.create(
            proprietaire=utilisateur,
            nom='Salon Aicha',
            adresse='Cotonou, Bénin',
            whatsapp='+22997000000',
            adresse_publique='salon-aicha',
        )

    def _creer_services(self, commerce: Commerce) -> list[Service]:
        donnees = [
            ('Coupe femme', 60, 3000),
            ('Tresses', 120, 8000),
            ('Coupe homme', 30, 1500),
            ('Soin du visage', 90, 6000),
        ]
        return [
            Service.objects.create(commerce=commerce, nom=nom, duree_minutes=duree, prix_fcfa=prix)
            for nom, duree, prix in donnees
        ]

    def _creer_horaires(self, commerce: Commerce) -> None:
        for jour in range(6):  # lundi à samedi
            Horaire.objects.create(
                commerce=commerce, jour=jour, ouverture=time(8, 30), fermeture=time(18, 30),
            )

    def _creer_rendez_vous(self, commerce: Commerce, services: list[Service]) -> None:
        maintenant = timezone.now()
        aujourdhui = timezone.localtime(maintenant).date()
        decalages_jours = [1, 2, 4]
        for (nom, telephone), decalage, service in zip(
            CLIENTS_INVENTES, decalages_jours, services
        ):
            debut = timezone.make_aware(
                datetime.combine(aujourdhui + timedelta(days=decalage), time(10, 0))
            )
            try:
                reserver(commerce, service, debut, nom, telephone, maintenant=maintenant)
            except ReservationImpossible:
                # Jour fermé ou créneau indisponible : on passe au suivant.
                continue
