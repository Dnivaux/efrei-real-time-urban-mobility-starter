import {
  Area,
  AreaChart,
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { LEVEL_COLORS } from '../../lib/battery';
import { formatAxisTime, formatDateTime } from '../../lib/format';
import type { FleetHistory, Period } from '../../types';
import { ChartCard, axisStyle, gridStroke, tooltipStyle } from './ChartCard';

interface Props {
  history: FleetHistory | undefined;
  period: Period;
  error?: string | null;
}

const margin = { top: 8, right: 8, left: -18, bottom: 0 };

function subtitle(history: FleetHistory | undefined, text: string) {
  return history ? `${text} · source ${history.source === 'cassandra' ? 'Cassandra' : 'PostgreSQL (repli)'}` : text;
}

function xAxis(period: Period) {
  return (
    <XAxis
      dataKey="ingested_at"
      tickFormatter={(v: string) => formatAxisTime(v, period)}
      tick={axisStyle}
      tickLine={false}
      axisLine={false}
      minTickGap={28}
    />
  );
}

const labelFormatter = (label: unknown) => formatDateTime(String(label));

export function BatteryTrendChart({ history, period, error }: Props) {
  return (
    <ChartCard
      title="Évolution de la batterie moyenne"
      subtitle={subtitle(history, 'Moyenne par snapshot')}
      empty={!!history && history.points.length === 0}
      error={error}
    >
      <ResponsiveContainer width="100%" height={170}>
        <LineChart data={history?.points ?? []} margin={margin}>
          <CartesianGrid vertical={false} stroke={gridStroke} />
          {xAxis(period)}
          <YAxis tick={axisStyle} tickLine={false} axisLine={false} domain={[0, 100]} unit="%" />
          <ReferenceLine y={20} stroke={LEVEL_COLORS.critical} strokeDasharray="4 4" />
          <Tooltip {...tooltipStyle} labelFormatter={labelFormatter} formatter={(v) => [`${v} %`, 'Batterie moy.']} />
          <Line type="monotone" dataKey="avg_battery_pct" stroke="var(--accent)" strokeWidth={2.2} dot={false} />
        </LineChart>
      </ResponsiveContainer>
    </ChartCard>
  );
}

export function CriticalTrendChart({ history, period, error }: Props) {
  return (
    <ChartCard
      title="Évolution des véhicules critiques"
      subtitle={subtitle(history, 'Batterie < 20 %')}
      empty={!!history && history.points.length === 0}
      error={error}
    >
      <ResponsiveContainer width="100%" height={170}>
        <AreaChart data={history?.points ?? []} margin={margin}>
          <defs>
            <linearGradient id="criticalFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={LEVEL_COLORS.critical} stopOpacity={0.45} />
              <stop offset="100%" stopColor={LEVEL_COLORS.critical} stopOpacity={0.02} />
            </linearGradient>
          </defs>
          <CartesianGrid vertical={false} stroke={gridStroke} />
          {xAxis(period)}
          <YAxis tick={axisStyle} tickLine={false} axisLine={false} allowDecimals={false} />
          <Tooltip {...tooltipStyle} labelFormatter={labelFormatter} formatter={(v) => [v, 'Critiques']} />
          <Area type="monotone" dataKey="critical" stroke={LEVEL_COLORS.critical} fill="url(#criticalFill)" strokeWidth={2} />
        </AreaChart>
      </ResponsiveContainer>
    </ChartCard>
  );
}

export function WeatherTrendChart({ history, period, error }: Props) {
  return (
    <ChartCard
      title="Météo et disponibilité"
      subtitle="Température (°C), précipitations (mm) et véhicules disponibles"
      empty={!!history && history.points.length === 0}
      error={error}
    >
      <ResponsiveContainer width="100%" height={170}>
        <ComposedChart data={history?.points ?? []} margin={{ ...margin, right: -10 }}>
          <CartesianGrid vertical={false} stroke={gridStroke} />
          {xAxis(period)}
          <YAxis yAxisId="t" tick={axisStyle} tickLine={false} axisLine={false} unit="°" />
          <YAxis yAxisId="a" orientation="right" tick={axisStyle} tickLine={false} axisLine={false} />
          <Tooltip {...tooltipStyle} labelFormatter={labelFormatter} />
          <Bar yAxisId="t" dataKey="precipitation_mm" name="Pluie (mm)" fill="#0a84ff" opacity={0.6} />
          <Line yAxisId="t" type="monotone" dataKey="temperature_c" name="Température" stroke="#ff9f0a" dot={false} strokeWidth={2} />
          <Line yAxisId="a" type="monotone" dataKey="available" name="Disponibles" stroke={LEVEL_COLORS.ok} dot={false} strokeWidth={2} />
        </ComposedChart>
      </ResponsiveContainer>
    </ChartCard>
  );
}
