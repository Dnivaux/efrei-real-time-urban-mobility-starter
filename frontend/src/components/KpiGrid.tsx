import { formatInt, formatKm, formatPct } from '../lib/format';
import type { Kpis } from '../types';

interface Kpi {
  label: string;
  value: string;
  hint?: string;
  tone?: 'critical' | 'low' | 'ok' | 'muted';
}

export function buildKpis(k: Kpis): Kpi[] {
  return [
    { label: 'Véhicules', value: formatInt(k.total_vehicles), hint: 'dans le périmètre filtré' },
    {
      label: 'Disponibles',
      value: formatInt(k.available_vehicles),
      hint: k.availability_rate_pct === null ? undefined : `${formatPct(k.availability_rate_pct, 1)} de la flotte`,
      tone: 'ok',
    },
    { label: 'Batterie moyenne', value: formatPct(k.average_battery_pct, 1) },
    { label: 'Critiques', value: formatInt(k.critical_vehicles), hint: 'batterie < 20 %', tone: 'critical' },
    { label: 'Faibles', value: formatInt(k.low_vehicles), hint: '20 – 40 %', tone: 'low' },
    { label: 'Désactivés', value: formatInt(k.disabled_vehicles), tone: 'muted' },
    { label: 'Réservés', value: formatInt(k.reserved_vehicles), tone: 'muted' },
    { label: 'Autonomie moyenne', value: formatKm(k.average_range_km) },
  ];
}

export function KpiGrid({ kpis }: { kpis: Kpis | undefined }) {
  if (!kpis) return <div className="kpi-grid kpi-grid--loading" aria-busy="true" />;
  return (
    <div className="kpi-grid">
      {buildKpis(kpis).map((kpi) => (
        <article key={kpi.label} className={`kpi ${kpi.tone ? `kpi--${kpi.tone}` : ''}`}>
          <p className="kpi__label">{kpi.label}</p>
          <p className="kpi__value mono">{kpi.value}</p>
          {kpi.hint && <p className="kpi__hint">{kpi.hint}</p>}
        </article>
      ))}
    </div>
  );
}
