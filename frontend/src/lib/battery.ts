import type { BatteryLevel } from '../types';

export const CRITICAL_THRESHOLD = 20;
export const LOW_THRESHOLD = 40;

/** Couleurs du cahier des charges : rouge < 20 %, orange 20–40 %, vert ≥ 40 %. */
export const LEVEL_COLORS: Record<BatteryLevel, string> = {
  critical: '#ff3b30',
  low: '#ff9f0a',
  ok: '#30d158',
  unknown: '#8e8e93',
};

export const LEVEL_LABELS: Record<BatteryLevel, string> = {
  critical: 'Critique',
  low: 'Faible',
  ok: 'Correct',
  unknown: 'Inconnu',
};

export const STATUS_LABELS: Record<string, string> = {
  available: 'Disponible',
  reserved: 'Réservé',
  disabled: 'Désactivé',
};

export const STATUS_COLORS: Record<string, string> = {
  available: '#30d158',
  reserved: '#0a84ff',
  disabled: '#8e8e93',
};

export function levelOf(battery: number | null | undefined): BatteryLevel {
  if (battery === null || battery === undefined || Number.isNaN(battery)) return 'unknown';
  if (battery < CRITICAL_THRESHOLD) return 'critical';
  if (battery < LOW_THRESHOLD) return 'low';
  return 'ok';
}

export const colorFor = (battery: number | null | undefined) => LEVEL_COLORS[levelOf(battery)];
