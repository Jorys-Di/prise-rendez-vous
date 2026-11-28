"""Règles métier : calcul des créneaux libres, réservation et annulation.

Une réservation occupe des cases de 30 minutes. La base (contrainte d'unicité
sur CaseOccupee) garantit qu'une même case ne peut pas être prise deux fois.
"""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import (
    STATUT_ANNULE,
    STATUT_CONFIRME,
    CaseOccupee,
    Commerce,
    Fermeture,
    Horaire,
    RendezVous,
    Service,
)

FUSEAU = ZoneInfo(settings.TIME_ZONE)


class ReservationImpossible(Exception):
    """Réservation refusée pour une raison métier (message lisible pour le client)."""


class CreneauIndisponible(ReservationImpossible):
    """Le créneau n'est plus libre (déjà pris ou hors règles)."""


def _debut_de_jour(jour: date) -> datetime:
    return datetime.combine(jour, time.min, tzinfo=FUSEAU)


def _datetime_local(jour: date, heure: time) -> datetime:
    return datetime.combine(jour, heure, tzinfo=FUSEAU)


def _horaire_du_jour(commerce: Commerce, jour: date) -> Horaire | None:
    return Horaire.objects.filter(commerce=commerce, jour=jour.weekday()).first()


def _est_fermeture(commerce: Commerce, jour: date) -> bool:
    return Fermeture.objects.filter(commerce=commerce, date=jour).exists()


def _cases_occupees_du_jour(commerce: Commerce, jour: date) -> set[datetime]:
    debut_jour = _debut_de_jour(jour)
    fin_jour = debut_jour + timedelta(days=1)
    return set(
        CaseOccupee.objects.filter(
            commerce=commerce, debut__gte=debut_jour, debut__lt=fin_jour
        ).values_list('debut', flat=True)
    )


def _cases_necessaires(debut: datetime, duree_minutes: int) -> list[datetime]:
    pas = timedelta(minutes=settings.DUREE_CASE_MINUTES)
    nombre = duree_minutes // settings.DUREE_CASE_MINUTES
    return [debut + pas * index for index in range(nombre)]


def creneaux_libres(
    commerce: Commerce, service: Service, jour: date, maintenant: datetime | None = None
) -> list[datetime]:
    """Renvoie les débuts de créneaux libres pour un service à une date donnée."""
    maintenant = maintenant or timezone.now()
    horaire = _horaire_du_jour(commerce, jour)
    if horaire is None or _est_fermeture(commerce, jour):
        return []

    ouverture = _datetime_local(jour, horaire.ouverture)
    fermeture = _datetime_local(jour, horaire.fermeture)
    prise = _cases_occupees_du_jour(commerce, jour)
    plus_tot_possible = maintenant + timedelta(minutes=settings.DELAI_MINIMUM_RESERVATION)
    pas = timedelta(minutes=settings.DUREE_CASE_MINUTES)

    libres = []
    debut = ouverture
    while debut + timedelta(minutes=service.duree_minutes) <= fermeture:
        cases = _cases_necessaires(debut, service.duree_minutes)
        if debut >= plus_tot_possible and not prise.intersection(cases):
            libres.append(debut)
        debut += pas
    return libres


def jours_reservables(
    commerce: Commerce, maintenant: datetime | None = None
) -> list[date]:
    """Dates proposées au client : aujourd'hui jusqu'à HORIZON jours plus tard,
    en ne gardant que les jours où le commerce est ouvert."""
    maintenant = maintenant or timezone.now()
    aujourdhui = maintenant.astimezone(FUSEAU).date()
    dates = [
        aujourdhui + timedelta(days=decalage)
        for decalage in range(settings.HORIZON_RESERVATION_JOURS + 1)
    ]
    return [
        jour
        for jour in dates
        if _horaire_du_jour(commerce, jour) is not None
        and not _est_fermeture(commerce, jour)
    ]


def _verifier_horizon(debut: datetime, maintenant: datetime) -> None:
    if debut < maintenant + timedelta(minutes=settings.DELAI_MINIMUM_RESERVATION):
        raise CreneauIndisponible(
            'Ce créneau n\'est plus réservable : il faut réserver au moins 1 heure à l\'avance.'
        )
    limite = maintenant + timedelta(days=settings.HORIZON_RESERVATION_JOURS)
    if debut > limite:
        raise ReservationImpossible(
            f'Vous ne pouvez pas réserver à plus de {settings.HORIZON_RESERVATION_JOURS} jours.'
        )


def reserver(
    commerce: Commerce,
    service: Service,
    debut: datetime,
    client_nom: str,
    client_telephone: str,
    maintenant: datetime | None = None,
) -> RendezVous:
    """Crée le rendez-vous et ses cases dans une même transaction.

    Lève CreneauIndisponible si le créneau est déjà pris (IntegrityError)
    ou ne fait pas partie des créneaux libres calculés."""
    maintenant = maintenant or timezone.now()
    debut = debut.astimezone(FUSEAU)
    _verifier_horizon(debut, maintenant)
    if debut not in creneaux_libres(commerce, service, debut.date(), maintenant):
        raise CreneauIndisponible("Ce créneau vient d'être pris. Choisissez-en un autre.")

    fin = debut + timedelta(minutes=service.duree_minutes)
    try:
        with transaction.atomic():
            rendez_vous = RendezVous.objects.create(
                commerce=commerce,
                service=service,
                debut=debut,
                fin=fin,
                client_nom=client_nom,
                client_telephone=client_telephone,
            )
            CaseOccupee.objects.bulk_create(
                CaseOccupee(commerce=commerce, debut=case, rendez_vous=rendez_vous)
                for case in _cases_necessaires(debut, service.duree_minutes)
            )
    except IntegrityError as erreur:
        raise CreneauIndisponible("Ce créneau vient d'être pris. Choisissez-en un autre.") from erreur
    return rendez_vous


def annuler(rendez_vous: RendezVous) -> RendezVous:
    """Annule un rendez-vous et libère ses cases."""
    if rendez_vous.statut == STATUT_ANNULE:
        return rendez_vous
    with transaction.atomic():
        CaseOccupee.objects.filter(rendez_vous=rendez_vous).delete()
        rendez_vous.statut = STATUT_ANNULE
        rendez_vous.save(update_fields=['statut'])
    return rendez_vous


def annulation_client_possible(rendez_vous: RendezVous, maintenant: datetime | None = None) -> bool:
    """Le client peut annuler jusqu'à DELAI_ANNULATION_CLIENT minutes avant le rendez-vous."""
    maintenant = maintenant or timezone.now()
    if rendez_vous.statut != STATUT_CONFIRME:
        return False
    limite = rendez_vous.debut - timedelta(minutes=settings.DELAI_ANNULATION_CLIENT)
    return maintenant <= limite


def lien_whatsapp(commerce: Commerce, rendez_vous: RendezVous) -> str:
    """Lien wa.me avec un message prérempli pour prévenir le commerçant."""
    from urllib.parse import quote

    numero = ''.join(caractere for caractere in commerce.whatsapp if caractere.isdigit())
    message = (
        f'Bonjour, je viens de réserver « {rendez_vous.service.nom} » le '
        f'{rendez_vous.debut:%d/%m/%Y} à {rendez_vous.debut:%H:%M} '
        f'(réservation au nom de {rendez_vous.client_nom}).'
    )
    return f'https://wa.me/{numero}?text={quote(message)}'
