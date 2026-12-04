import type { ReactNode } from 'react';

interface ChartCardProps {
  title: string;
  subtitle?: string;
  empty?: boolean;
  error?: string | null;
  children: ReactNode;
}

export function ChartCard({ title, subtitle, empty, error, children }: ChartCardProps) {
  return (
    <section className="chart-card" aria-label={title}>
      <header>
        <h3>{title}</h3>
        {subtitle && <p className="muted small">{subtitle}</p>}
      </header>
      {error ? (
        <p className="error-text">{error}</p>
      ) : empty ? (
        <p className="muted small chart-card__empty">Aucune donnée pour ces filtres</p>
      ) : (
        <div className="chart-card__body">{children}</div>
      )}
    </section>
  );
}

export const axisStyle = { fontSize: 11, fill: 'var(--muted)' };
export const gridStroke = 'var(--grid)';
export const tooltipStyle = {
  contentStyle: {
    background: 'var(--panel-solid)',
    border: '1px solid var(--border)',
    borderRadius: 10,
    color: 'var(--text)',
    fontSize: 12,
  },
  labelStyle: { color: 'var(--muted)' },
};
