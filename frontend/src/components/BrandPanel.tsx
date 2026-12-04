import type { ReactNode } from 'react';
import { useClock } from '../hooks/useClock';
import { formatClock, formatInt, freshness, relativeTime } from '../lib/format';
import type { Kpis } from '../types';
import { Icon } from './Icon';

interface BrandPanelProps {
  kpis: Kpis | undefined;
  loading: boolean;
  error: string | null;
  search: string;
  onSearch: (value: string) => void;
  criticalOnly: boolean;
  onToggleCritical: () => void;
  refreshInterval: number;
  children?: ReactNode;
}

const FRESHNESS_LABEL = {
  fresh: 'Flux à jour',
  late: 'Flux en retard',
  stale: 'Flux interrompu',
  unknown: 'En attente',
} as const;

export function BrandPanel({
  kpis,
  loading,
  error,
  search,
  onSearch,
  criticalOnly,
  onToggleCritical,
  refreshInterval,
  children,
}: BrandPanelProps) {
  const now = useClock();
  const state = error ? 'stale' : freshness(kpis?.data_age_seconds, refreshInterval);

  return (
    <section className="panel brand" aria-label="Paname Mobility">
      <header className="brand__header">
        <div>
          <h1 className="brand__title">PANAME MOBILITY</h1>
          <p className="brand__subtitle">DOTT · PARIS</p>
        </div>
        <div className="brand__status">
          <span className={`status-dot status-dot--${state}`} aria-hidden="true" />
          <span className="mono">{loading && !kpis ? 'Chargement' : FRESHNESS_LABEL[state]}</span>
          <time className="mono brand__clock">{formatClock(now)}</time>
        </div>
      </header>

      <div className="search-row">
        <label className="search">
          <Icon name="search" size={16} />
          <input
            type="search"
            placeholder="Identifiant de véhicule"
            value={search}
            onChange={(e) => onSearch(e.target.value)}
            aria-label="Rechercher un véhicule par identifiant"
          />
        </label>
        <button
          type="button"
          className={`btn-accent ${criticalOnly ? 'is-active' : ''}`}
          onClick={onToggleCritical}
          aria-pressed={criticalOnly}
          title="Afficher uniquement les véhicules dont la batterie est inférieure à 20 %"
        >
          <Icon name="bolt" size={16} />
          <span>&lt; 20 %</span>
        </button>
      </div>

      <p className="brand__counts">
        <strong>{formatInt(kpis?.total_vehicles)}</strong> véhicules ·{' '}
        <strong className="text-critical">{formatInt(kpis?.critical_vehicles)}</strong> critiques ·{' '}
        <strong>{formatInt(kpis?.available_vehicles)}</strong> disponibles
      </p>
      <p className="brand__meta">
        Dernière ingestion {relativeTime(kpis?.last_ingestion_at, now.getTime())}
      </p>
      {children}
    </section>
  );
}
