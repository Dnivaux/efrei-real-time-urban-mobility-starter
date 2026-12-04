import type { ReactNode } from 'react';
import { StationIcon } from '../lib/bikeIcon';
import { RESTRICTED_CATEGORIES, SPEED_CATEGORIES, STATION_COLOR, ZONE_STYLES } from '../lib/reference';
import { formatInt } from '../lib/format';
import type { MapLayers, StationCollection, ZoneCategory, ZoneCollection } from '../types';
import { Icon } from './Icon';

interface LayersPanelProps {
  layers: MapLayers;
  onToggle: (layer: keyof MapLayers) => void;
  stations?: StationCollection;
  zones?: ZoneCollection;
  loading: boolean;
  shifted: boolean;
  onClose: () => void;
}

function zoneCount(zones: ZoneCollection | undefined, categories: ZoneCategory[]) {
  return zones?.features.filter((f) => categories.includes(f.properties.category)).length;
}

function Swatches({ categories }: { categories: ZoneCategory[] }) {
  return (
    <ul className="layers__swatches">
      {categories.map((c) => (
        <li key={c}>
          <span
            className={`layers__swatch ${c === 'station_only' ? 'is-dashed' : ''}`}
            style={{ borderColor: ZONE_STYLES[c].color, background: `${ZONE_STYLES[c].color}55` }}
          />
          {ZONE_STYLES[c].label}
        </li>
      ))}
    </ul>
  );
}

export function LayersPanel({ layers, onToggle, stations, zones, loading, shifted, onClose }: LayersPanelProps) {
  const rows: { key: keyof MapLayers; title: string; count?: number; detail: ReactNode }[] = [
    {
      key: 'stations',
      title: 'Places de stationnement',
      count: stations?.count,
      detail: (
        <p className="muted small">
          <StationIcon className="layers__icon" style={{ color: STATION_COLOR }} aria-hidden /> Places Dott, visibles à
          partir du zoom quartier
        </p>
      ),
    },
    {
      key: 'speedZones',
      title: 'Zones de vitesse',
      count: zoneCount(zones, SPEED_CATEGORIES),
      detail: <Swatches categories={SPEED_CATEGORIES} />,
    },
    {
      key: 'restrictedZones',
      title: 'Zones réglementées',
      count: zoneCount(zones, RESTRICTED_CATEGORIES),
      detail: <Swatches categories={RESTRICTED_CATEGORIES} />,
    },
  ];
  return (
    <section className={`panel layers ${shifted ? 'layers--shifted' : ''}`} aria-label="Calques de la carte">
      <header className="layers__header">
        <p className="eyebrow">Calques Dott</p>
        <button type="button" className="icon-btn" onClick={onClose} aria-label="Fermer les calques">
          <Icon name="close" size={16} />
        </button>
      </header>
      {rows.map((row) => (
        <div key={row.key} className="layers__row">
          <label className="layers__toggle">
            <input type="checkbox" checked={layers[row.key]} onChange={() => onToggle(row.key)} />
            <span className="layers__title">{row.title}</span>
            <span className="muted mono small">
              {layers[row.key] && row.count === undefined && loading ? '…' : formatInt(row.count ?? null)}
            </span>
          </label>
          {layers[row.key] && row.detail}
        </div>
      ))}
      <p className="muted small layers__source">Source : flux GBFS Dott (rafraîchi toutes les heures)</p>
    </section>
  );
}
