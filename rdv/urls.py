from django.contrib.auth import views as auth_views
from django.views.generic import TemplateView
from django.urls import path

from . import views_owner as espace
from . import views_public as public

urlpatterns = [
    path('', TemplateView.as_view(template_name='accueil.html'), name='accueil'),
    path('inscription/', espace.inscription, name='inscription'),
    path('connexion/', auth_views.LoginView.as_view(template_name='comptes/connexion.html'), name='connexion'),
    path('deconnexion/', auth_views.LogoutView.as_view(), name='deconnexion'),
    path('espace/', espace.tableau_de_bord, name='tableau_de_bord'),
    path('espace/rendez-vous/<int:pk>/annuler/', espace.annuler_rendez_vous, name='annuler_rdv_commercant'),
    path('espace/fiche/', espace.modifier_commerce, name='fiche'),
    path('espace/services/', espace.liste_services, name='services'),
    path('espace/services/ajouter/', espace.ajouter_service, name='ajouter_service'),
    path('espace/services/<int:pk>/modifier/', espace.modifier_service, name='modifier_service'),
    path('espace/services/<int:pk>/supprimer/', espace.supprimer_service, name='supprimer_service'),
    path('espace/horaires/', espace.modifier_horaires, name='horaires'),
    path('espace/fermetures/', espace.liste_fermetures, name='fermetures'),
    path('espace/fermetures/ajouter/', espace.ajouter_fermeture, name='ajouter_fermeture'),
    path('espace/fermetures/<int:pk>/supprimer/', espace.supprimer_fermeture, name='supprimer_fermeture'),
    path('c/<slug:slug>/', public.page_commerce, name='commerce_public'),
    path('c/<slug:slug>/service/<int:pk>/', public.page_service, name='service_public'),
    path('c/<slug:slug>/service/<int:pk>/creneaux/', public.creneaux_partiel, name='creneaux_partiel'),
    path('c/<slug:slug>/service/<int:pk>/reserver/', public.reserver_creneau, name='reserver'),
    path('rdv/<str:jeton>/', public.confirmation, name='confirmation'),
    path('rdv/<str:jeton>/annuler/', public.annuler_par_client, name='annuler_client'),
]
