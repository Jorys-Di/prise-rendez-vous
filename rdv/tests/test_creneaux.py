from datetime import timedelta

from django.test import TestCase

from rdv.services import creneaux_libres, jours_reservables, reserver
from rdv.tests.fabriques import (
    LUNDI,
    MAINTENANT,
    creer_commerce,
    creer_service,
    fermer_jour,
    heure_locale,
    ouvrir_lundi,
)


class CreneauxLibresTests(TestCase):
    def setUp(self):
        self.commerce = creer_commerce()
        ouvrir_lundi(self.commerce)

    def heures(self, service, maintenant=MAINTENANT):
        libres = creneaux_libres(self.commerce, service, LUNDI, maintenant)
        return [debut.strftime('%H:%M') for debut in libres]

    def test_renvoie_tous_les_debuts_toutes_les_30_minutes(self):
        service = creer_service(self.commerce, duree=30)

        heures = self.heures(service)

        self.assertEqual(heures[0], '09:00')
        self.assertEqual(heures[-1], '17:30')
        self.assertEqual(len(heures), 18)

    def test_service_trop_long_pour_la_fin_de_journee_ne_propose_aucun_creneau_tardif(self):
        service = creer_service(self.commerce, duree=120)

        heures = self.heures(service)

        self.assertEqual(heures[-1], '16:00')
        self.assertNotIn('16:30', heures)

    def test_jour_ferme_ne_propose_aucun_creneau(self):
        commerce_ferme = creer_commerce(slug='ferme')
        service_ferme = creer_service(commerce_ferme, duree=60)

        libres = creneaux_libres(commerce_ferme, service_ferme, LUNDI, MAINTENANT)

        self.assertEqual(libres, [])

    def test_fermeture_exceptionnelle_bloque_toute_la_journee(self):
        service = creer_service(self.commerce, duree=60)
        fermer_jour(self.commerce)

        self.assertEqual(self.heures(service), [])

    def test_rendez_vous_de_60_minutes_bloque_ses_deux_cases(self):
        service = creer_service(self.commerce, duree=60)
        reserver(self.commerce, service, heure_locale(LUNDI, '10:00'),
                 'Aïcha', '22997000001', maintenant=MAINTENANT)

        heures = self.heures(service)

        self.assertNotIn('09:30', heures)
        self.assertNotIn('10:00', heures)
        self.assertNotIn('10:30', heures)
        self.assertIn('09:00', heures)
        self.assertIn('11:00', heures)

    def test_rendez_vous_qui_se_suivent_sont_acceptes(self):
        service = creer_service(self.commerce, duree=60)
        reserver(self.commerce, service, heure_locale(LUNDI, '10:00'),
                 'Aïcha', '22997000001', maintenant=MAINTENANT)

        reservation = reserver(self.commerce, service, heure_locale(LUNDI, '11:00'),
                               'Koffi', '22997000002', maintenant=MAINTENANT)

        self.assertEqual(reservation.fin.hour, 12)

    def test_creneau_a_moins_d_une_heure_n_est_pas_propose(self):
        service = creer_service(self.commerce, duree=30)
        maintenant = MAINTENANT.replace(hour=8, minute=30)

        heures = self.heures(service, maintenant=maintenant)

        self.assertNotIn('09:00', heures)
        self.assertIn('09:30', heures)

    def test_annulation_libere_les_cases(self):
        from rdv.services import annuler

        service = creer_service(self.commerce, duree=60)
        rendez_vous = reserver(self.commerce, service, heure_locale(LUNDI, '10:00'),
                               'Aïcha', '22997000001', maintenant=MAINTENANT)

        annuler(rendez_vous)

        self.assertIn('10:00', self.heures(service))
        self.assertIn('10:30', self.heures(service))


class JoursReservablesTests(TestCase):
    def test_exclut_les_jours_fermes_et_les_fermetures(self):
        commerce = creer_commerce()
        ouvrir_lundi(commerce)
        fermer_jour(commerce, LUNDI + timedelta(days=7))

        jours = jours_reservables(commerce, MAINTENANT)

        self.assertIn(LUNDI, jours)
        self.assertNotIn(LUNDI + timedelta(days=7), jours)
        self.assertTrue(all(jour.weekday() == 0 for jour in jours))

    def test_ne_propose_pas_au_dela_de_14_jours(self):
        commerce = creer_commerce()
        ouvrir_lundi(commerce)

        jours = jours_reservables(commerce, MAINTENANT)

        self.assertLessEqual(max(jours) - MAINTENANT.date(), timedelta(days=14))
