import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';
import { LEVEL_COLORS, STATUS_COLORS } from '../../lib/battery';
import { formatInt } from '../../lib/format';
import type { BatteryLevel, CountItem } from '../../types';
import { ChartCard, tooltipStyle } from './ChartCard';

interface DonutProps {
  title: string;
  subtitle?: string;
  items: CountItem[] | undefined;
  colors: Record<string, string>;
  error?: string | null;
}

function Donut({ title, subtitle, items, colors, error }: DonutProps) {
  const data = items ?? [];
  const total = data.reduce((sum, i) => sum + i.count, 0);
  return (
    <ChartCard title={title} subtitle={subtitle} empty={!!items && total === 0} error={error}>
      <div className="donut">
        <ResponsiveContainer width="100%" height={150}>
          <PieChart>
            <Pie data={data} dataKey="count" nameKey="label" innerRadius={44} outerRadius={66} paddingAngle={2} stroke="none">
              {data.map((item) => (
                <Cell key={item.key} fill={colors[item.key] ?? '#8e8e93'} />
              ))}
            </Pie>
            <Tooltip {...tooltipStyle} />
          </PieChart>
        </ResponsiveContainer>
        <ul className="donut__legend">
          {data.map((item) => (
            <li key={item.key}>
              <span className="dot" style={{ background: colors[item.key] ?? '#8e8e93' }} />
              <span>{item.label}</span>
              <strong className="mono">{formatInt(item.count)}</strong>
              <span className="muted mono">{total ? Math.round((100 * item.count) / total) : 0} %</span>
            </li>
          ))}
        </ul>
      </div>
    </ChartCard>
  );
}

export function StatusChart({ items, error }: { items: CountItem[] | undefined; error?: string | null }) {
  return (
    <Donut
      title="Répartition des statuts"
      subtitle="Disponibilité estimée (ni désactivé, ni réservé)"
      items={items}
      colors={STATUS_COLORS}
      error={error}
    />
  );
}

export function LevelChart({ items, error }: { items: CountItem[] | undefined; error?: string | null }) {
  return (
    <Donut
      title="Niveaux de charge"
      subtitle="Critique / faible / correct"
      items={items}
      colors={LEVEL_COLORS as Record<BatteryLevel, string>}
      error={error}
    />
  );
}
