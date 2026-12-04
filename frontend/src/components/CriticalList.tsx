import { formatKm, formatPct, relativeTime } from '../lib/format';
import type { Vehicle, VehiclePage } from '../types';

interface CriticalListProps {
  page: VehiclePage | undefined;
  error: string | null;
  onSelect: (vehicle: Vehicle) => void;
}

export function CriticalList({ page, error, onSelect }: CriticalListProps) {
  if (error) return <p className="error-text">{error}</p>;
  if (!page) return <p className="muted small">Chargement…</p>;
  if (page.total === 0) return <p className="muted small">Aucun véhicule sous 20 % avec ces filtres 🎉</p>;
  return (
    <div className="critical-list">
      <p className="muted small">
        {page.total} véhicule{page.total > 1 ? 's' : ''} sous 20 % · triés par batterie croissante
        {page.total > page.items.length && ` (${page.items.length} affichés)`}
      </p>
      <table>
        <thead>
          <tr>
            <th scope="col">Véhicule</th>
            <th scope="col">Batterie</th>
            <th scope="col">Autonomie</th>
            <th scope="col">Remontée</th>
          </tr>
        </thead>
        <tbody>
          {page.items.map((v) => (
            <tr key={v.vehicle_id} onClick={() => onSelect(v)} tabIndex={0} onKeyDown={(e) => e.key === 'Enter' && onSelect(v)}>
              <td className="mono">{v.vehicle_id.slice(0, 8)}</td>
              <td className="mono text-critical">{formatPct(v.battery_pct)}</td>
              <td className="mono">{formatKm(v.range_km)}</td>
              <td className="muted">{relativeTime(v.last_reported)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
