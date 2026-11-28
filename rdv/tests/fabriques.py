"""Fabriques de données de test (pas de vraies données client)."""

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model

from rdv.models import Commerce, Fermeture, Horaire, Service

FUSEAU = ZoneInfo('Africa/Porto-Novo')

# Lundi 11 janvier 2027 (weekday 0), à 8 h, heure du Bénin.
LUNDI = date(2027, 1, 11)
MAINTENANT = datetime(2027, 1, 11, 8, 0, tzinfo=FUSEAU)


def heure_locale(jour: date, heure: str) -> datetime:
    horaires = time.fromisoformat(heure)
    return datetime.combine(jour, horaires, tzinfo=FUSEAU)


def creer_commerce(slug: str = 'salon-test') -> Commerce:
    utilisateur = get_user_model().objects.create_user(
        username=f'user-{slug}', password='mot-de-passe-test-123'
    )
    return Commerce.objects.create(
        proprietaire=utilisateur,
        nom='Salon Test',
        adresse='Cotonou',
        whatsapp='+22997000000',
        adresse_publique=slug,
    )


def ouvrir_lundi(commerce: Commerce, ouverture: str = '09:00', fermeture: str = '18:00') -> None:
    Horaire.objects.create(
        commerce=commerce,
        jour=0,
        ouverture=time.fromisoformat(ouverture),
        fermeture=time.fromisoformat(fermeture),
    )


def creer_service(commerce: Commerce, duree: int = 60, nom: str = 'Coupe') -> Service:
    return Service.objects.create(commerce=commerce, nom=nom, duree_minutes=duree)


def fermer_jour(commerce: Commerce, jour: date = LUNDI) -> None:
    Fermeture.objects.create(commerce=commerce, date=jour, motif='Test')
