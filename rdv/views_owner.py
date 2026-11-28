"""Espace du commerçant : compte, fiche, services, horaires, fermetures, tableau de bord."""

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import CommerceForm, FermetureForm, HorairesForm, InscriptionForm, ServiceForm
from .models import STATUT_CONFIRME, Commerce, Fermeture, Horaire, RendezVous, Service
from .services import annuler

PROTECTION_SERVICE_AVEC_RDV = 'Ce service a des rendez-vous : annulez-les avant de le supprimer.'


def _commerce_connecte(request) -> Commerce:
    """Le commerçant ne voit que son propre commerce : sinon 404."""
    try:
        return request.user.commerce
    except Commerce.DoesNotExist as erreur:
        raise Http404('Aucun commerce associé à ce compte.') from erreur


def inscription(request):
    if request.method == 'POST':
        formulaire_compte = InscriptionForm(request.POST)
        formulaire_commerce = CommerceForm(request.POST)
        if formulaire_compte.is_valid() and formulaire_commerce.is_valid():
            with transaction.atomic():
                utilisateur = formulaire_compte.save()
                commerce = formulaire_commerce.save(commit=False)
                commerce.proprietaire = utilisateur
                commerce.save()
            login(request, utilisateur)
            messages.success(request, 'Bienvenue ! Ajoutez vos services et vos horaires.')
            return redirect('tableau_de_bord')
    else:
        formulaire_compte = InscriptionForm()
        formulaire_commerce = CommerceForm()
    return render(request, 'comptes/inscription.html', {
        'formulaire_compte': formulaire_compte,
        'formulaire_commerce': formulaire_commerce,
    })


@login_required
def tableau_de_bord(request):
    commerce = _commerce_connecte(request)
    maintenant = timezone.localtime(timezone.now())
    debut_aujourdhui = maintenant.replace(hour=0, minute=0, second=0, microsecond=0)
    rendez_vous = (
        RendezVous.objects.filter(
            commerce=commerce, statut=STATUT_CONFIRME, debut__gte=debut_aujourdhui
        )
        .select_related('service')
        .order_by('debut')
    )
    return render(request, 'comptes/tableau_de_bord.html', {
        'commerce': commerce,
        'rendez_vous': rendez_vous,
    })


@login_required
def annuler_rendez_vous(request, pk: int):
    commerce = _commerce_connecte(request)
    rendez_vous = get_object_or_404(RendezVous, pk=pk, commerce=commerce)
    if request.method == 'POST':
        annuler(rendez_vous)
        messages.success(request, 'Rendez-vous annulé. Le créneau est de nouveau libre.')
    return redirect('tableau_de_bord')


@login_required
def modifier_commerce(request):
    commerce = _commerce_connecte(request)
    formulaire = CommerceForm(request.POST or None, instance=commerce)
    if request.method == 'POST' and formulaire.is_valid():
        formulaire.save()
        messages.success(request, 'Fiche du commerce enregistrée.')
        return redirect('tableau_de_bord')
    return render(request, 'comptes/commerce.html', {'formulaire': formulaire})


@login_required
def liste_services(request):
    commerce = _commerce_connecte(request)
    return render(request, 'comptes/services.html', {
        'commerce': commerce,
        'services': commerce.services.all(),
    })


@login_required
def ajouter_service(request):
    commerce = _commerce_connecte(request)
    formulaire = ServiceForm(request.POST or None)
    if request.method == 'POST' and formulaire.is_valid():
        service = formulaire.save(commit=False)
        service.commerce = commerce
        service.save()
        messages.success(request, 'Service ajouté.')
        return redirect('services')
    return render(request, 'comptes/service_formulaire.html', {'formulaire': formulaire})


@login_required
def modifier_service(request, pk: int):
    commerce = _commerce_connecte(request)
    service = get_object_or_404(Service, pk=pk, commerce=commerce)
    formulaire = ServiceForm(request.POST or None, instance=service)
    if request.method == 'POST' and formulaire.is_valid():
        formulaire.save()
        messages.success(request, 'Service modifié.')
        return redirect('services')
    return render(request, 'comptes/service_formulaire.html', {
        'formulaire': formulaire, 'service': service,
    })


@login_required
def supprimer_service(request, pk: int):
    commerce = _commerce_connecte(request)
    service = get_object_or_404(Service, pk=pk, commerce=commerce)
    if request.method == 'POST':
        if service.rendez_vous.exists():
            messages.error(request, PROTECTION_SERVICE_AVEC_RDV)
        else:
            service.delete()
            messages.success(request, 'Service supprimé.')
    return redirect('services')


@login_required
def modifier_horaires(request):
    commerce = _commerce_connecte(request)
    existants = Horaire.objects.filter(commerce=commerce)
    formulaire = HorairesForm(request.POST or None, horaires_existants=existants)
    if request.method == 'POST' and formulaire.is_valid():
        _enregistrer_horaires(commerce, formulaire.horaires_saisis())
        messages.success(request, 'Horaires enregistrés.')
        return redirect('horaires')
    return render(request, 'comptes/horaires.html', {'formulaire': formulaire})


def _enregistrer_horaires(commerce: Commerce, horaires_par_jour: dict) -> None:
    with transaction.atomic():
        Horaire.objects.filter(commerce=commerce).delete()
        Horaire.objects.bulk_create(
            Horaire(commerce=commerce, jour=jour, ouverture=ouverture, fermeture=fermeture)
            for jour, (ouverture, fermeture) in horaires_par_jour.items()
        )


@login_required
def liste_fermetures(request):
    commerce = _commerce_connecte(request)
    return render(request, 'comptes/fermetures.html', {
        'commerce': commerce,
        'fermetures': commerce.fermetures.all(),
        'formulaire': FermetureForm(),
    })


@login_required
def ajouter_fermeture(request):
    commerce = _commerce_connecte(request)
    formulaire = FermetureForm(request.POST or None)
    if request.method == 'POST' and formulaire.is_valid():
        fermeture = formulaire.save(commit=False)
        fermeture.commerce = commerce
        fermeture.save()
        messages.success(request, 'Fermeture ajoutée.')
        return redirect('fermetures')
    return render(request, 'comptes/fermetures.html', {
        'commerce': commerce,
        'fermetures': commerce.fermetures.all(),
        'formulaire': formulaire,
    })


@login_required
def supprimer_fermeture(request, pk: int):
    commerce = _commerce_connecte(request)
    fermeture = get_object_or_404(Fermeture, pk=pk, commerce=commerce)
    if request.method == 'POST':
        fermeture.delete()
        messages.success(request, 'Fermeture supprimée.')
    return redirect('fermetures')
