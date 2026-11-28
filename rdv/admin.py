from django.contrib import admin

from .models import Commerce, Fermeture, Horaire, RendezVous, Service

admin.site.register([Commerce, Service, Horaire, Fermeture, RendezVous])
