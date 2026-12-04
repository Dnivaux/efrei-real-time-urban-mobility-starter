import { MdOutlinePedalBike } from 'react-icons/md';
import { LEVEL_COLORS } from '../lib/battery';

const ITEMS = [
  { level: 'critical', label: 'Critique < 20 %' },
  { level: 'low', label: 'Faible 20–40 %' },
  { level: 'ok', label: 'Correct ≥ 40 %' },
] as const;

export function Legend({ version }: { version?: string }) {
  return (
    <div className="panel legend" aria-label="Légende des niveaux de batterie">
      {ITEMS.map((item) => (
        <span key={item.level} className="legend__item">
          <MdOutlinePedalBike className="legend__icon" style={{ color: LEVEL_COLORS[item.level] }} aria-hidden />
          {item.label}
        </span>
      ))}
      {version && <span className="legend__version mono">{version.startsWith('v') ? version : `v${version}`}</span>}
    </div>
  );
}
