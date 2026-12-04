# Dashboard métier

Application React servie par nginx — http://localhost:8080 en local, `http://<serveur>/` sur K3s.
Inspiration visuelle : cartes temps réel parisiennes (carte plein écran sombre, panneaux « verre » flottants,
accent jaune, codes couleur immédiats).

## Indicateurs (KPIs)

| KPI | Définition |
|---|---|
| Véhicules | Nombre de véhicules du périmètre filtré |
| Disponibles | Ni désactivés ni réservés (+ taux de disponibilité) |
| Batterie moyenne | Moyenne des batteries connues (%) |
| Critiques | Batterie < 20 % |
| Faibles | Batterie entre 20 et 40 % |
| Désactivés | `is_disabled` |
| Réservés | `is_reserved` |
| Autonomie moyenne | Moyenne des autonomies (km) |

Tous les KPIs et graphiques **suivent les filtres actifs**.

## Graphiques

| Graphique | Source |
|---|---|
| Répartition des niveaux de batterie (tranches de 10 %) | PostgreSQL |
| Distribution des autonomies (tranches de 10 km) | PostgreSQL |
| Répartition des statuts | PostgreSQL |
| Niveaux de charge (critique / faible / correct) | PostgreSQL |
| Évolution de la batterie moyenne | Cassandra (repli PostgreSQL) |
| Évolution des véhicules critiques | Cassandra (repli PostgreSQL) |
| Météo et disponibilité (température, précipitations, disponibles) | PostgreSQL |

## Carte

- Rendu WebGL MapLibre de tous les véhicules (~5 000), fonds OpenFreeMap sombre / clair (sans clé API).
- **Couleur selon la batterie** : 🔴 < 20 % · 🟠 20–40 % · 🟢 ≥ 40 % · gris = inconnue.
- **Icône vélo** (`MdOutlinePedalBike`, react-icons) dessinée une fois par niveau dans un canvas puis
  enregistrée comme image MapLibre (`map.addImage`, rendu Retina ×2) : une couche `symbol` WebGL garde la
  fluidité avec ~5 000 icônes. Taille progressive selon le zoom, véhicules critiques dessinés au-dessus,
  icône atténuée si la donnée est périmée, halo contrasté selon le thème ([`bikeIcon.ts`](../frontend/src/lib/bikeIcon.ts)).
- Clic sur un véhicule → **fiche** : identifiant, type, batterie, autonomie, statut, dernière remontée,
  coordonnées, mini-courbe de batterie sur 24 h (historique Cassandra).
- Outils : zoom, recentrage sur Paris, bâtiments 3D, thème clair/sombre, **calques**.

### Calques Dott (bouton « Calques » de la barre d'outils)

| Calque | Contenu | Clic |
|---|---|---|
| Places de stationnement | ~13 200 places Dott (icône éclair bleue `BsFillLightningChargeFill`), affichées à partir du zoom quartier | Fiche : capacité, vélos à moins de 30 m, coordonnées |
| Zones de vitesse | Zones lentes ≤ 10 km/h (indigo), ≤ 16 km/h (bleu), > 16 km/h (bleu clair) | Fiche : vitesse max., traversée, début / fin de trajet, stationnement |
| Zones réglementées | Circulation interdite (rouge), périmètre « stationnement en station uniquement » (contour pointillé violet) | Idem ; la zone la plus précise l'emporte sur le grand périmètre |

Les calques sont chargés **à la première activation** (pas de coût au démarrage) puis conservés ; le panneau
sert aussi de légende (couleurs et nombre d'éléments). La fiche véhicule affiche le **tarif Dott**
(déverrouillage + prix à la minute), une estimation pour un trajet de 15 min et l'autonomie maximale du type.

## Filtres

| Filtre | Valeurs |
|---|---|
| Batterie | curseurs minimum / maximum (%) |
| Autonomie | minimum (km) |
| Disponibilité | tous / disponibles / indisponibles |
| Niveau de charge | critique, faible, correct (pastilles cumulables) |
| Type de véhicule | référentiel GBFS (vélo, trottinette…) |
| Période (historique) | 1 h, 6 h, 24 h, 7 j — pilote les courbes de tendance |
| Recherche | préfixe d'identifiant de véhicule |

Un compteur indique le nombre de filtres actifs ; « Réinitialiser » restaure l'état initial.

## Cas d'usage : véhicules à recharger (< 20 %)

1. Cliquer **« Critiques < 20 % »** (barre d'outils ou onglet *Critiques*).
2. La carte ne montre plus que les véhicules rouges ; les KPIs et graphiques se recalculent.
3. L'onglet *Critiques* liste les véhicules triés par batterie croissante ; un clic centre la carte et ouvre la fiche.

Côté API : `GET /api/vehicles?battery_max=20&sort=battery_asc`.

## Fraîcheur des données

- Rafraîchissement automatique **toutes les 60 s** (bouton manuel disponible).
- Date de la **dernière ingestion** et indicateur de fraîcheur : vert jusqu'à 2 intervalles ETL (10 min), orange jusqu'à 6 (30 min), rouge au-delà.
- Statut du dernier run ETL (`success` / `partial` / `failed`).
