import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { LEVEL_COLORS } from '../../lib/battery';
import type { Distribution } from '../../types';
import { ChartCard, axisStyle, gridStroke, tooltipStyle } from './ChartCard';

interface Props {
  data: Distribution | undefined;
  error?: string | null;
}

const shortLabel = (label: string) => label.split('–')[0];

export function BatteryDistributionChart({ data, error }: Props) {
  return (
    <ChartCard title="Répartition des niveaux de batterie" subtitle="Tranches de 10 %" empty={data?.total === 0} error={error}>
      <ResponsiveContainer width="100%" height={180}>
        <BarChart data={data?.buckets ?? []} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={gridStroke} />
          <XAxis dataKey="label" tickFormatter={shortLabel} tick={axisStyle} tickLine={false} axisLine={false} />
          <YAxis tick={axisStyle} tickLine={false} axisLine={false} allowDecimals={false} />
          <Tooltip {...tooltipStyle} formatter={(v) => [v, 'Véhicules']} cursor={{ fill: 'var(--hover)' }} />
          <Bar dataKey="count" radius={[6, 6, 0, 0]}>
            {(data?.buckets ?? []).map((b) => (
              <Cell key={b.label} fill={LEVEL_COLORS[b.level ?? 'unknown']} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  );
}

export function RangeDistributionChart({ data, error }: Props) {
  return (
    <ChartCard title="Distribution des autonomies" subtitle="Tranches de 10 km" empty={data?.total === 0} error={error}>
      <ResponsiveContainer width="100%" height={180}>
        <BarChart data={data?.buckets ?? []} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={gridStroke} />
          <XAxis dataKey="label" tickFormatter={shortLabel} tick={axisStyle} tickLine={false} axisLine={false} />
          <YAxis tick={axisStyle} tickLine={false} axisLine={false} allowDecimals={false} />
          <Tooltip {...tooltipStyle} formatter={(v) => [v, 'Véhicules']} cursor={{ fill: 'var(--hover)' }} />
          <Bar dataKey="count" fill="var(--accent)" radius={[6, 6, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  );
}
