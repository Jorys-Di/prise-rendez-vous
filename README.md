# Country Dagbé — Prise de rendez-vous

**Démo en ligne : https://country-dagbe.onrender.com/c/salon-aicha/**
(page publique du salon de démo ; espace commerçant : https://country-dagbe.onrender.com/connexion/, compte `demo`)

> Hébergement gratuit Render : le premier chargement peut prendre une trentaine de secondes.

Application de réservation pour un petit commerce (salon, cabinet, atelier), réalisée selon le cahier des charges « Projet 4 — Prise de rendez-vous ».
Stack : Python 3 · Django · HTMX · SQLite. Fuseau horaire : `Africa/Porto-Novo` (UTC+1).

## Installation

```bash
uv venv .venv --python 3.14
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py charger_demo
.venv/bin/python manage.py runserver
```

- Page publique de démo : http://127.0.0.1:8000/c/salon-aicha/
- Compte de démo : `demo` / `demo-country-2027` (données entièrement inventées)
- Espace du commerçant : http://127.0.0.1:8000/espace/

## Tests

```bash
.venv/bin/python manage.py test rdv
```

40 tests : calcul des créneaux (cas limites), réservation et contrainte d'unicité, annulation, téléphone, pages publiques, fragment HTMX, isolation entre commerçants (404), commande de démo.

## Modèle de données

| Modèle | Rôle |
|---|---|
| `Commerce` | Propriétaire (un compte = un commerce), nom, adresse, WhatsApp, adresse publique (slug unique) |
| `Service` | Nom, durée (30, 60, 90 ou 120 min), prix FCFA optionnel |
| `Horaire` | Un par jour de la semaine (0 = lundi). Pas de ligne = fermé |
| `Fermeture` | Date bloquée + motif |
| `RendezVous` | Service, début, fin, client, statut (confirmé / annulé), jeton d'annulation |
| `CaseOccupee` | Une case de 30 min réservée. Contrainte `(commerce, debut)` unique |

## Règle des cases

La journée est découpée en cases de 30 minutes. Un rendez-vous de 90 minutes occupe 3 cases.

- **Réservation** : le rendez-vous et ses cases sont créés dans un même `transaction.atomic()`. Si une case est déjà prise, la base lève une `IntegrityError`, tout est annulé et le client voit « Ce créneau vient d'être pris ».
- **Créneaux libres** : pour une date et un service, aucun créneau si le jour est fermé ou en fermeture exceptionnelle. Sinon, chaque début toutes les 30 min depuis l'ouverture est proposé si `début + durée` ne dépasse pas la fermeture, si toutes ses cases sont libres et s'il est à au moins 1 heure de maintenant.
- **Annulation** : le rendez-vous passe en « annulé » et ses cases sont supprimées.

## Règles

- Réservation : pas dans le passé, pas à moins d'1 heure, pas à plus de 14 jours.
- Annulation par le client : jusqu'à 2 heures avant, via le lien secret de la page de confirmation.
- Téléphone : chiffres uniquement, « + » facultatif, 8 à 15 chiffres (les espaces sont retirés à la saisie).
- Le commerçant ne voit que son commerce (404 sinon).

## Limites connues

- F13 (vue semaine en grille) : non réalisée (« si le temps le permet »).
- Pas de test de charge sur des réservations simultanées : la garantie repose sur la contrainte d'unicité de la base.
- HTMX est chargé depuis un CDN (unpkg) ; la police vient de Google Fonts.
