"""Pages publiques : sans compte, côté client."""

from datetime import date, datetime
from urllib.parse import urlencode

from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from .forms import ReservationForm
from .models import Commerce, RendezVous, Service
from .services import (
    FUSEAU,
    ReservationImpossible,
    annuler,
    annulation_client_possible,
    creneaux_libres,
    jours_reservables,
    lien_whatsapp,
    reserver,
)


def _commerce_public(slug: str) -> Commerce:
    return get_object_or_404(Commerce, adresse_publique=slug)


def _service_public(commerce: Commerce, pk: int) -> Service:
    return get_object_or_404(Service, pk=pk, commerce=commerce)


def _date_demandee(valeur: str | None, jours: list[date]) -> date | None:
    if not valeur:
        return jours[0] if jours else None
    jour = parse_date(valeur)
    return jour if jour in jours else None


def page_commerce(request, slug: str):
    commerce = _commerce_public(slug)
    return render(request, 'rdv/commerce.html', {
        'commerce': commerce,
        'services': commerce.services.all(),
    })


def page_service(request, slug: str, pk: int):
    commerce = _commerce_public(slug)
    service = _service_public(commerce, pk)
    jours = jours_reservables(commerce)
    jour = _date_demandee(request.GET.get('date'), jours)
    return render(request, 'rdv/service.html', {
        'commerce': commerce,
        'service': service,
        'jours': jours,
        'jour': jour,
        'creneaux': _creneaux_pour(commerce, service, jour),
    })


def _creneaux_pour(commerce: Commerce, service: Service, jour: date | None) -> list[datetime]:
    if jour is None:
        return []
    return creneaux_libres(commerce, service, jour)


def creneaux_partiel(request, slug: str, pk: int):
    """Fragment HTML (HTMX) : la liste des créneaux libres pour une date."""
    commerce = _commerce_public(slug)
    service = _service_public(commerce, pk)
    jours = jours_reservables(commerce)
    jour = _date_demandee(request.GET.get('date'), jours)
    return render(request, 'rdv/_creneaux.html', {
        'commerce': commerce,
        'service': service,
        'jour': jour,
        'creneaux': _creneaux_pour(commerce, service, jour),
    })


def _url_service(commerce: Commerce, service: Service, jour: date) -> str:
    base = reverse('service_public', args=[commerce.adresse_publique, service.pk])
    return f'{base}?{urlencode({"date": jour.isoformat()})}'


def reserver_creneau(request, slug: str, pk: int):
    commerce = _commerce_public(slug)
    service = _service_public(commerce, pk)
    debut = _lire_debut(request.GET.get('debut') or request.POST.get('debut'))
    if debut is None:
        raise Http404('Créneau invalide.')

    if request.method == 'POST':
        formulaire = ReservationForm(request.POST)
        if formulaire.is_valid():
            return _valider_reservation(request, commerce, service, debut, formulaire)
    else:
        formulaire = ReservationForm()
    return render(request, 'rdv/reservation.html', {
        'commerce': commerce,
        'service': service,
        'debut': debut,
        'formulaire': formulaire,
    })


def _valider_reservation(request, commerce, service, debut, formulaire):
    try:
        rendez_vous = reserver(
            commerce, service, debut,
            client_nom=formulaire.cleaned_data['client_nom'],
            client_telephone=formulaire.cleaned_data['client_telephone'],
        )
    except ReservationImpossible as erreur:
        messages.error(request, str(erreur))
        return redirect(_url_service(commerce, service, debut.date()))
    return redirect('confirmation', jeton=rendez_vous.jeton_annulation)


def _lire_debut(valeur: str | None) -> datetime | None:
    if not valeur:
        return None
    moment = parse_datetime(valeur)
    if moment is None or moment.tzinfo is None:
        return None
    return moment.astimezone(FUSEAU)


def _rendez_vous_par_jeton(jeton: str) -> RendezVous:
    return get_object_or_404(
        RendezVous.objects.select_related('commerce', 'service'),
        jeton_annulation=jeton,
    )


def confirmation(request, jeton: str):
    rendez_vous = _rendez_vous_par_jeton(jeton)
    return render(request, 'rdv/confirmation.html', {
        'rendez_vous': rendez_vous,
        'commerce': rendez_vous.commerce,
        'peut_annuler': annulation_client_possible(rendez_vous, timezone.now()),
        'lien_whatsapp': lien_whatsapp(rendez_vous.commerce, rendez_vous),
    })


def annuler_par_client(request, jeton: str):
    rendez_vous = _rendez_vous_par_jeton(jeton)
    if request.method == 'POST':
        if annulation_client_possible(rendez_vous, timezone.now()):
            annuler(rendez_vous)
            messages.success(request, 'Votre rendez-vous a bien été annulé.')
        else:
            messages.error(
                request,
                "L'annulation n'est plus possible : elle doit se faire au moins 2 heures avant le rendez-vous.",
            )
    return redirect('confirmation', jeton=jeton)

