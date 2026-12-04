import { useState } from 'react';
import { DEFAULT_FILTERS, countActiveFilters } from '../api/client';
import { LEVEL_COLORS, LEVEL_LABELS } from '../lib/battery';
import type { Availability, BatteryLevel, Filters, Period, VehicleType } from '../types';
import { Icon } from './Icon';

interface FiltersPanelProps {
  filters: Filters;
  onChange: (filters: Filters) => void;
  period: Period;
  onPeriodChange: (period: Period) => void;
  vehicleTypes: VehicleType[];
}

const AVAILABILITY: { value: Availability; label: string }[] = [
  { value: 'all', label: 'Tous' },
  { value: 'available', label: 'Disponibles' },
  { value: 'unavailable', label: 'Indisponibles' },
];
const LEVELS: BatteryLevel[] = ['critical', 'low', 'ok'];
export const PERIODS: { value: Period; label: string }[] = [
  { value: 1, label: '1 h' },
  { value: 6, label: '6 h' },
  { value: 24, label: '24 h' },
  { value: 168, label: '7 j' },
];

export function FiltersPanel({ filters, onChange, period, onPeriodChange, vehicleTypes }: FiltersPanelProps) {
  const [open, setOpen] = useState(false);
  const active = countActiveFilters(filters);
  const set = <K extends keyof Filters>(key: K, value: Filters[K]) => onChange({ ...filters, [key]: value });

  const toggleLevel = (level: BatteryLevel) =>
    set(
      'levels',
      filters.levels.includes(level) ? filters.levels.filter((l) => l !== level) : [...filters.levels, level],
    );

  return (
    <div className="filters">
      <button
        type="button"
        className="row-button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-controls="filters-body"
      >
        <Icon name="sliders" size={16} />
        <span className="row-button__label">Filtres</span>
        <span className="muted">{active ? `${active} actif${active > 1 ? 's' : ''}` : 'aucun'}</span>
        <span className={`chevron ${open ? 'is-open' : ''}`}>
          <Icon name="chevron" size={16} />
        </span>
      </button>

      {open && (
        <div id="filters-body" className="filters__body">
          <fieldset className="field">
            <legend>
              Batterie <span className="mono muted">{filters.batteryMin}–{filters.batteryMax} %</span>
            </legend>
            <div className="dual-range">
              <input
                type="range"
                min={0}
                max={100}
                step={5}
                value={filters.batteryMin}
                aria-label="Batterie minimale"
                onChange={(e) => set('batteryMin', Math.min(Number(e.target.value), filters.batteryMax))}
              />
              <input
                type="range"
                min={0}
                max={100}
                step={5}
                value={filters.batteryMax}
                aria-label="Batterie maximale"
                onChange={(e) => set('batteryMax', Math.max(Number(e.target.value), filters.batteryMin))}
              />
            </div>
          </fieldset>

          <fieldset className="field">
            <legend>
              Autonomie minimale <span className="mono muted">{filters.rangeMin} km</span>
            </legend>
            <input
              type="range"
              min={0}
              max={80}
              step={5}
              value={filters.rangeMin}
              aria-label="Autonomie minimale"
              onChange={(e) => set('rangeMin', Number(e.target.value))}
            />
          </fieldset>

          <fieldset className="field">
            <legend>Disponibilité</legend>
            <div className="segmented" role="radiogroup" aria-label="Disponibilité">
              {AVAILABILITY.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  role="radio"
                  aria-checked={filters.availability === option.value}
                  className={filters.availability === option.value ? 'is-active' : ''}
                  onClick={() => set('availability', option.value)}
                >
                  {option.label}
                </button>
              ))}
            </div>
          </fieldset>

          <fieldset className="field">
            <legend>Niveau de batterie</legend>
            <div className="chips">
              {LEVELS.map((level) => (
                <button
                  key={level}
                  type="button"
                  className={`chip ${filters.levels.includes(level) ? 'is-active' : ''}`}
                  aria-pressed={filters.levels.includes(level)}
                  onClick={() => toggleLevel(level)}
                >
                  <span className="dot" style={{ background: LEVEL_COLORS[level] }} />
                  {LEVEL_LABELS[level]}
                </button>
              ))}
            </div>
          </fieldset>

          <div className="field-grid">
            <label className="field">
              <span className="legend">Type de véhicule</span>
              <select value={filters.vehicleType} onChange={(e) => set('vehicleType', e.target.value)}>
                <option value="">Tous les types</option>
                {vehicleTypes.map((t) => (
                  <option key={t.vehicle_type_id} value={t.vehicle_type_id}>
                    {t.vehicle_type_id} ({t.count})
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="legend">Période (historique)</span>
              <select value={period} onChange={(e) => onPeriodChange(Number(e.target.value) as Period)}>
                {PERIODS.map((p) => (
                  <option key={p.value} value={p.value}>
                    {p.label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <button
            type="button"
            className="btn-ghost"
            onClick={() => onChange({ ...DEFAULT_FILTERS, search: filters.search })}
            disabled={!active}
          >
            Réinitialiser les filtres
          </button>
        </div>
      )}
    </div>
  );
}
