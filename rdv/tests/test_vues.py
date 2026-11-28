from unittest import mock
from urllib.parse import quote

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase

from rdv.models import STATUT_ANNULE, Commerce, RendezVous
from rdv.services import reserver
from rdv.tests.fabriques import (
    LUNDI,
    MAINTENANT,
    creer_commerce,
    creer_service,
    heure_locale,
    ouvrir_lundi,
)


class VuesTestCase(TestCase):
    def setUp(self):
        patcher = mock.patch('django.utils.timezone.now', return_value=MAINTENANT)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.commerce = creer_commerce(slug='salon-aicha')
        ouvrir_lundi(self.commerce)
        self.service = creer_service(self.commerce, duree=60)
        self.client = Client()

    def reserver_a(self, heure='10:00'):
        return reserver(self.commerce, self.service, heure_locale(LUNDI, heure),
                        'Aïcha', '22997000001', maintenant=MAINTENANT)

    def url_reserver(self, heure='10:00'):
        debut = quote(heure_locale(LUNDI, heure).isoformat())
        return f'/c/salon-aicha/service/{self.service.pk}/reserver/?debut={debut}'


class PagesPubliquesTests(VuesTestCase):
    def test_page_commerce_liste_les_services_sans_compte(self):
        reponse = self.client.get('/c/salon-aicha/')

        self.assertEqual(reponse.status_code, 200)
        self.assertContains(reponse, 'Coupe')

    def test_page_service_propose_les_dates_ouvertes(self):
        reponse = self.client.get(f'/c/salon-aicha/service/{self.service.pk}/?date=2027-01-11')

        self.assertEqual(reponse.status_code, 200)
        self.assertContains(reponse, 'creneau')

    def test_fragment_htmx_renvoie_les_creneaux_libres_sans_la_page_complete(self):
        self.reserver_a('10:00')

        reponse = self.client.get(
            f'/c/salon-aicha/service/{self.service.pk}/creneaux/?date=2027-01-11'
        )

        self.assertEqual(reponse.status_code, 200)
        self.assertNotContains(reponse, '<html')
        self.assertContains(reponse, 'creneau')

    def test_reservation_valide_redirige_vers_la_confirmation(self):
        reponse = self.client.post(self.url_reserver('11:00'), {
            'client_nom': 'Koffi', 'client_telephone': '+229 97 00 00 01',
        })

        rendez_vous = RendezVous.objects.get(client_nom='Koffi')
        self.assertEqual(rendez_vous.client_telephone, '+22997000001')
        self.assertRedirects(reponse, f'/rdv/{rendez_vous.jeton_annulation}/')

    def test_double_soumission_affiche_ce_creneau_vient_d_etre_pris(self):
        self.reserver_a('10:00')

        reponse = self.client.post(self.url_reserver('10:00'), {
            'client_nom': 'Koffi', 'client_telephone': '22997000001',
        }, follow=True)

        self.assertContains(reponse, "Ce créneau vient d&#x27;être pris")
        self.assertEqual(RendezVous.objects.filter(client_nom='Koffi').count(), 0)

    def test_confirmation_avec_mauvais_jeton_renvoie_404(self):
        reponse = self.client.get('/rdv/jeton-inconnu/')

        self.assertEqual(reponse.status_code, 404)

    def test_client_annule_avec_le_lien_secret_plus_de_deux_heures_avant(self):
        rendez_vous = self.reserver_a('10:00')

        self.client.post(f'/rdv/{rendez_vous.jeton_annulation}/annuler/')

        rendez_vous.refresh_from_db()
        self.assertEqual(rendez_vous.statut, STATUT_ANNULE)

    def test_client_ne_peut_pas_annuler_moins_de_deux_heures_avant(self):
        rendez_vous = self.reserver_a('10:00')
        a_neuf_heures = heure_locale(LUNDI, '08:30')
        with mock.patch('django.utils.timezone.now', return_value=a_neuf_heures):
            self.client.post(f'/rdv/{rendez_vous.jeton_annulation}/annuler/')

        rendez_vous.refresh_from_db()
        self.assertEqual(rendez_vous.statut, 'confirme')


class EspaceCommercantTests(VuesTestCase):
    def setUp(self):
        super().setUp()
        self.autre = creer_commerce(slug='autre')
        ouvrir_lundi(self.autre)
        self.service_autre = creer_service(self.autre, nom='Autre service')
        self.rdv_autre = reserver(
            self.autre, self.service_autre, heure_locale(LUNDI, '10:00'),
            'Client', '22997000009', maintenant=MAINTENANT,
        )

    def connecter(self):
        self.client.force_login(self.commerce.proprietaire)

    def test_espace_redirige_vers_connexion_si_anonyme(self):
        reponse = self.client.get('/espace/')

        self.assertEqual(reponse.status_code, 302)
        self.assertIn('/connexion/', reponse['Location'])

    def test_commercant_ne_peut_pas_modifier_le_service_d_un_autre(self):
        self.connecter()

        reponse = self.client.get(f'/espace/services/{self.service_autre.pk}/modifier/')

        self.assertEqual(reponse.status_code, 404)

    def test_commercant_ne_peut_pas_annuler_le_rendez_vous_d_un_autre(self):
        self.connecter()

        reponse = self.client.post(f'/espace/rendez-vous/{self.rdv_autre.pk}/annuler/')

        self.assertEqual(reponse.status_code, 404)
        self.rdv_autre.refresh_from_db()
        self.assertEqual(self.rdv_autre.statut, 'confirme')

    def test_commercant_annule_son_rendez_vous_et_libere_le_creneau(self):
        self.connecter()
        rendez_vous = self.reserver_a('10:00')

        self.client.post(f'/espace/rendez-vous/{rendez_vous.pk}/annuler/')

        rendez_vous.refresh_from_db()
        self.assertEqual(rendez_vous.statut, STATUT_ANNULE)

    def test_inscription_cree_le_compte_et_le_commerce(self):
        reponse = self.client.post('/inscription/', {
            'username': 'nouvelle', 'password1': 'un-mot-de-passe-solide-9',
            'password2': 'un-mot-de-passe-solide-9',
            'nom': 'Atelier Mina', 'adresse': 'Porto-Novo',
            'whatsapp': '+229 97 11 22 33', 'adresse_publique': 'atelier-mina',
        })

        self.assertRedirects(reponse, '/espace/')
        commerce = Commerce.objects.get(adresse_publique='atelier-mina')
        self.assertEqual(commerce.whatsapp, '+22997112233')
        self.assertTrue(get_user_model().objects.filter(username='nouvelle').exists())

    def test_horaires_refusent_une_fermeture_avant_l_ouverture(self):
        self.connecter()
        donnees = {f'ouvert_{jour}': '' for jour in range(7)}
        donnees.update({'ouvert_1': 'on', 'ouverture_1': '18:00', 'fermeture_1': '09:00'})

        reponse = self.client.post('/espace/horaires/', donnees)

        self.assertContains(reponse, 'la fermeture doit être après')


class CommandeDemoTests(TestCase):
    def test_charger_demo_cree_un_commerce_avec_services_et_rendez_vous_inventes(self):
        call_command('charger_demo')

        commerce = Commerce.objects.get(adresse_publique='salon-aicha')
        self.assertEqual(commerce.services.count(), 4)
        self.assertGreater(RendezVous.objects.filter(commerce=commerce).count(), 0)
