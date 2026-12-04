import { StationIcon } from '../lib/bikeIcon';
import { STATION_COLOR, ZONE_STYLES, countNearby } from '../lib/reference';
import { formatInt } from '../lib/format';
import type { PlaceSelection, VehicleCollection } from '../types';
import { Icon } from './Icon';

interface PlaceCardProps {
  place: PlaceSelection;
  vehicles: VehicleCollection | undefined;
  onClose: () => void;
}

const yesNo = (value: boolean) => (value ? 'Autorisé' : 'Interdit');

export function PlaceCard({ place, vehicles, onClose }: PlaceCardProps) {
  const isStation = place.kind === 'station';
  const color = isStation ? STATION_COLOR : ZONE_STYLES[place.zone.category].color;
  return (
    <aside className="panel vehicle-card place-card" aria-label={isStation ? 'Place de stationnement' : 'Zone réglementée'}>
      <header className="vehicle-card__header">
        <div>
          <p className="eyebrow">{isStation ? 'Place de stationnement Dott' : 'Zone réglementée Dott'}</p>
          <h2 className="place-card__title">
            <span className="place-card__badge" style={{ background: color }}>
              {isStation ? <StationIcon size={13} aria-hidden /> : <Icon name="layers" size={14} />}
            </span>
            {isStation ? (place.station.name ?? 'Place Dott') : place.zone.label}
          </h2>
        </div>
        <button type="button" className="icon-btn" onClick={onClose} aria-label="Fermer la fiche">
          <Icon name="close" />
        </button>
      </header>
      {place.kind === 'station' ? (
        <dl className="facts">
          <div>
            <dt>Capacité</dt>
            <dd>{place.station.capacity === null ? '—' : `${formatInt(place.station.capacity)} vélos`}</dd>
          </div>
          <div>
            <dt>Vélos à moins de 30 m</dt>
            <dd>{formatInt(countNearby(vehicles, place.lon, place.lat))}</dd>
          </div>
          <div>
            <dt>Coordonnées</dt>
            <dd className="mono small">
              {place.lat.toFixed(5)}, {place.lon.toFixed(5)}
            </dd>
          </div>
        </dl>
      ) : (
        <dl className="facts">
          <div>
            <dt>Vitesse maximale</dt>
            <dd>{place.zone.max_speed_kph === null ? 'Non limitée' : `${formatInt(place.zone.max_speed_kph)} km/h`}</dd>
          </div>
          <div>
            <dt>Traversée</dt>
            <dd>{yesNo(place.zone.ride_through_allowed)}</dd>
          </div>
          <div>
            <dt>Début / fin de trajet</dt>
            <dd>{yesNo(place.zone.ride_allowed)}</dd>
          </div>
          <div>
            <dt>Stationnement</dt>
            <dd>{place.zone.station_parking ? 'En station uniquement' : 'Libre (hors interdictions)'}</dd>
          </div>
        </dl>
      )}
    </aside>
  );
}
