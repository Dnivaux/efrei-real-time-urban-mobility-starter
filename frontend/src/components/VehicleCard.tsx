import { Line, LineChart, ResponsiveContainer, Tooltip, YAxis } from 'recharts';
import { api } from '../api/client';
import { useApiData } from '../hooks/useApiData';
import { LEVEL_COLORS, LEVEL_LABELS, STATUS_LABELS } from '../lib/battery';
import { formatDateTime, formatKm, formatPct, relativeTime } from '../lib/format';
import { estimateCost, formatPlan, planFor } from '../lib/reference';
import type { PricingPlan, VehicleType } from '../types';
import { Icon } from './Icon';

/** Durée de référence pour l'estimation du prix d'un trajet. */
export const SAMPLE_RIDE_MINUTES = 15;

interface VehicleCardProps {
  vehicleId: string;
  tick: number;
  pricing?: PricingPlan[];
  vehicleTypes?: VehicleType[];
  onClose: () => void;
  onLocate: (lon: number, lat: number) => void;
}

export function VehicleCard({ vehicleId, tick, pricing, vehicleTypes, onClose, onLocate }: VehicleCardProps) {
  const vehicle = useApiData((s) => api.vehicle(vehicleId, s), `${vehicleId}|${tick}`);
  const history = useApiData((s) => api.vehicleHistory(vehicleId, 24, s), `${vehicleId}|${tick}`);
  const v = vehicle.data;
  const color = v ? LEVEL_COLORS[v.battery_level] : LEVEL_COLORS.unknown;
  const plan = v ? planFor(pricing, v.vehicle_type_id) : undefined;
  const maxRange = vehicleTypes?.find((t) => t.vehicle_type_id === v?.vehicle_type_id)?.max_range_km ?? null;

  return (
    <aside className="panel vehicle-card" aria-label="Fiche véhicule">
      <header className="vehicle-card__header">
        <div>
          <p className="eyebrow">Vélo électrique Dott</p>
          <h2 className="mono vehicle-card__id" title={vehicleId}>
            {vehicleId.slice(0, 8)}…
          </h2>
        </div>
        <button type="button" className="icon-btn" onClick={onClose} aria-label="Fermer la fiche">
          <Icon name="close" />
        </button>
      </header>

      {vehicle.error && <p className="error-text">{vehicle.error}</p>}
      {v && (
        <>
          <div className="battery-gauge" aria-label={`Batterie ${formatPct(v.battery_pct)}`}>
            <div className="battery-gauge__fill" style={{ width: `${v.battery_pct ?? 0}%`, background: color }} />
            <span className="battery-gauge__label">
              {formatPct(v.battery_pct)} · {LEVEL_LABELS[v.battery_level]}
            </span>
          </div>
          <dl className="facts">
            <div>
              <dt>Autonomie</dt>
              <dd>{formatKm(v.range_km)}</dd>
            </div>
            <div>
              <dt>Statut</dt>
              <dd>
                <span className={`badge badge--${v.status}`}>{STATUS_LABELS[v.status]}</span>
              </dd>
            </div>
            <div>
              <dt>Type</dt>
              <dd>{v.vehicle_type_id ?? '—'}</dd>
            </div>
            <div>
              <dt>Autonomie max.</dt>
              <dd>{formatKm(maxRange, 0)}</dd>
            </div>
            <div>
              <dt>Remontée</dt>
              <dd title={formatDateTime(v.last_reported)}>
                {relativeTime(v.last_reported)}
                {v.is_stale && <span className="badge badge--stale">obsolète</span>}
              </dd>
            </div>
          </dl>
          {plan && (
            <div className="pricing" aria-label="Tarif">
              <p className="eyebrow">Tarif Dott</p>
              <p className="pricing__plan">{formatPlan(plan)}</p>
              {plan.per_minute_price !== null && (
                <p className="muted small">
                  Trajet de {SAMPLE_RIDE_MINUTES} min ≈ <strong>{estimateCost(plan, SAMPLE_RIDE_MINUTES)}</strong>
                </p>
              )}
            </div>
          )}
          <div className="sparkline">
            <p className="eyebrow">Batterie sur 24 h (Cassandra)</p>
            {history.error && <p className="muted small">Historique indisponible</p>}
            {history.data && history.data.points.length > 1 ? (
              <ResponsiveContainer width="100%" height={64}>
                <LineChart data={history.data.points}>
                  <YAxis hide domain={[0, 100]} />
                  <Tooltip
                    formatter={(value) => [`${value} %`, 'Batterie']}
                    labelFormatter={(_, payload) => formatDateTime(payload?.[0]?.payload?.ingested_at)}
                  />
                  <Line type="monotone" dataKey="battery_pct" stroke={color} strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            ) : (
              !history.error && <p className="muted small">Pas encore assez de points d’historique</p>
            )}
          </div>
          <button type="button" className="btn-ghost" onClick={() => onLocate(v.lon, v.lat)}>
            <Icon name="target" size={16} /> Centrer sur la carte
          </button>
        </>
      )}
    </aside>
  );
}
