from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from rdv.forms import ReservationForm
from rdv.models import STATUT_ANNULE, CaseOccupee, RendezVous
from rdv.services import (
    CreneauIndisponible,
    ReservationImpossible,
    annuler,
    annulation_client_possible,
    lien_whatsapp,
    reserver,
)
from rdv.tests.fabriques import (
    LUNDI,
    MAINTENANT,
    creer_commerce,
    creer_service,
    heure_locale,
    ouvrir_lundi,
)


class ReservationTests(TestCase):
    def setUp(self):
        self.commerce = creer_commerce()
        ouvrir_lundi(self.commerce)
        self.service = creer_service(self.commerce, duree=60)

    def reserver_a(self, heure, maintenant=MAINTENANT):
        return reserver(self.commerce, self.service, heure_locale(LUNDI, heure),
                        'Aïcha', '22997000001', maintenant=maintenant)

    def test_cree_le_rendez_vous_et_une_case_par_tranche_de_30_minutes(self):
        rendez_vous = self.reserver_a('10:00')

        cases = CaseOccupee.objects.filter(rendez_vous=rendez_vous).count()

        self.assertEqual(cases, 2)

    def test_double_reservation_du_meme_creneau_est_refusee(self):
        self.reserver_a('10:00')

        with self.assertRaises(CreneauIndisponible):
            self.reserver_a('10:00')

    def test_reservation_qui_chevauche_une_case_prise_est_refusee(self):
        self.reserver_a('10:00')

        with self.assertRaises(CreneauIndisponible):
            self.reserver_a('09:30')

    def test_reservation_dans_le_passe_est_refusee(self):
        with self.assertRaises(CreneauIndisponible):
            self.reserver_a('07:00')

    def test_reservation_a_moins_d_une_heure_est_refusee(self):
        with self.assertRaises(CreneauIndisponible):
            self.reserver_a('08:30')

    def test_reservation_au_dela_de_14_jours_est_refusee(self):
        loin = MAINTENANT + timedelta(days=15)
        service = self.service
        with self.assertRaises(ReservationImpossible):
            reserver(self.commerce, service, heure_locale(loin.date(), '10:00'),
                     'Aïcha', '22997000001', maintenant=MAINTENANT)

    def test_base_refuse_deux_cases_identiques(self):
        rendez_vous = self.reserver_a('10:00')

        with self.assertRaises(IntegrityError), transaction.atomic():
            CaseOccupee.objects.create(
                commerce=self.commerce,
                debut=rendez_vous.debut,
                rendez_vous=rendez_vous,
            )

    def test_echec_en_cours_de_reservation_n_enregistre_rien(self):
        self.reserver_a('10:00')
        nombre_avant = RendezVous.objects.count()

        with self.assertRaises(CreneauIndisponible):
            self.reserver_a('10:00')

        self.assertEqual(RendezVous.objects.count(), nombre_avant)

    def test_annulation_libere_les_cases_et_marque_le_rendez_vous(self):
        rendez_vous = self.reserver_a('10:00')

        annuler(rendez_vous)
        rendez_vous.refresh_from_db()

        self.assertEqual(rendez_vous.statut, STATUT_ANNULE)
        self.assertFalse(CaseOccupee.objects.filter(rendez_vous=rendez_vous).exists())
        self.reserver_a('10:00')

    def test_client_peut_annuler_plus_de_deux_heures_avant(self):
        rendez_vous = self.reserver_a('10:00')
        maintenant = heure_locale(LUNDI, '07:00')

        self.assertTrue(annulation_client_possible(rendez_vous, maintenant))

    def test_client_ne_peut_pas_annuler_moins_de_deux_heures_avant(self):
        rendez_vous = self.reserver_a('10:00')
        maintenant = heure_locale(LUNDI, '08:30')

        self.assertFalse(annulation_client_possible(rendez_vous, maintenant))

    def test_lien_whatsapp_contient_numero_en_chiffres_et_message(self):
        rendez_vous = self.reserver_a('10:00')

        lien = lien_whatsapp(self.commerce, rendez_vous)

        self.assertTrue(lien.startswith('https://wa.me/22997000000?text='))
        self.assertIn('Aïcha'.replace('ï', '%C3%AF'), lien)


class TelephoneTests(TestCase):
    def valider(self, numero):
        formulaire = ReservationForm(data={'client_nom': 'Aïcha', 'client_telephone': numero})
        return formulaire.is_valid(), formulaire

    def test_accepte_un_numero_de_8_a_15_chiffres_avec_ou_sans_plus(self):
        self.assertTrue(self.valider('+22997000000')[0])
        self.assertTrue(self.valider('97 00 00 00')[0])

    def test_refuse_lettres_et_numeros_trop_courts_ou_trop_longs(self):
        self.assertFalse(self.valider('22997ab000')[0])
        self.assertFalse(self.valider('1234567')[0])
        self.assertFalse(self.valider('1234567890123456')[0])

    def test_model_validator_rejette_un_numero_invalide(self):
        from rdv.models import telephone_validator

        with self.assertRaises(ValidationError):
            telephone_validator('12-34')
