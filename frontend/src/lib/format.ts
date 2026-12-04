const nf = new Intl.NumberFormat('fr-FR');

export function formatInt(value: number | null | undefined): string {
  return value === null || value === undefined ? '—' : nf.format(Math.round(value));
}

export function formatPct(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined) return '—';
  return `${value.toLocaleString('fr-FR', { maximumFractionDigits: digits, minimumFractionDigits: digits })} %`;
}

export function formatKm(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined) return '—';
  return `${value.toLocaleString('fr-FR', { maximumFractionDigits: digits })} km`;
}

export function formatTemp(value: number | null | undefined): string {
  return value === null || value === undefined ? '—' : `${Math.round(value)}°`;
}

/** « il y a 38 s », « il y a 4 min », « il y a 2 h ». */
export function relativeTime(iso: string | null | undefined, now: number = Date.now()): string {
  if (!iso) return 'jamais';
  const seconds = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (Number.isNaN(seconds)) return '—';
  if (seconds < 60) return `il y a ${seconds} s`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `il y a ${minutes} min`;
  const hours = Math.floor(minutes / 60);
  if (hours < 48) return `il y a ${hours} h`;
  return `il y a ${Math.floor(hours / 24)} j`;
}

export function formatClock(date: Date): string {
  return date.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  return new Date(iso).toLocaleString('fr-FR', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatAxisTime(iso: string, hours: number): string {
  const date = new Date(iso);
  if (hours > 48) {
    return date.toLocaleDateString('fr-FR', { weekday: 'short', day: '2-digit' });
  }
  return date.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
}

/** Fraîcheur des données : ok < 2 intervalles, retard < 6, sinon obsolète. */
export function freshness(ageSeconds: number | null | undefined, intervalSeconds = 300) {
  if (ageSeconds === null || ageSeconds === undefined) return 'unknown' as const;
  if (ageSeconds <= intervalSeconds * 2) return 'fresh' as const;
  if (ageSeconds <= intervalSeconds * 6) return 'late' as const;
  return 'stale' as const;
}
