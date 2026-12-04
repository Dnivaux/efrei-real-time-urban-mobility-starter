import { colorFor, levelOf, LEVEL_COLORS } from './battery';
import {
  formatAxisTime,
  formatClock,
  formatDateTime,
  formatInt,
  formatKm,
  formatPct,
  formatTemp,
  freshness,
  relativeTime,
} from './format';

describe('battery rules', () => {
  it.each([
    [0, 'critical'],
    [19.9, 'critical'],
    [20, 'low'],
    [39.9, 'low'],
    [40, 'ok'],
    [null, 'unknown'],
    [undefined, 'unknown'],
    [Number.NaN, 'unknown'],
  ])('levelOf(%s) = %s', (value, expected) => {
    expect(levelOf(value as number | null)).toBe(expected);
  });

  it('maps colors to levels', () => {
    expect(colorFor(10)).toBe(LEVEL_COLORS.critical);
    expect(colorFor(90)).toBe(LEVEL_COLORS.ok);
  });
});

describe('formatters', () => {
  it('formats numbers with French conventions', () => {
    expect(formatInt(4922).replace(/\s/g, ' ')).toBe('4 922');
    expect(formatInt(null)).toBe('—');
    expect(formatPct(61.44, 1)).toMatch(/61,4\s%/);
    expect(formatPct(undefined)).toBe('—');
    expect(formatKm(41.25)).toMatch(/41,3 km|41,2 km/);
    expect(formatKm(null)).toBe('—');
    expect(formatTemp(7.4)).toBe('7°');
    expect(formatTemp(null)).toBe('—');
  });

  it('formats relative times', () => {
    const now = Date.parse('2026-12-04T10:00:00Z');
    expect(relativeTime('2026-12-04T09:59:22Z', now)).toBe('il y a 38 s');
    expect(relativeTime('2026-12-04T09:55:00Z', now)).toBe('il y a 5 min');
    expect(relativeTime('2026-12-04T07:00:00Z', now)).toBe('il y a 3 h');
    expect(relativeTime('2026-11-30T10:00:00Z', now)).toBe('il y a 4 j');
    expect(relativeTime(null, now)).toBe('jamais');
    expect(relativeTime('pas une date', now)).toBe('—');
  });

  it('formats dates and axis labels', () => {
    expect(formatClock(new Date('2026-12-04T10:06:46'))).toBe('10:06:46');
    expect(formatDateTime(null)).toBe('—');
    expect(formatDateTime('2026-12-04T10:06:46Z')).toMatch(/04/);
    expect(formatAxisTime('2026-12-04T10:06:46', 24)).toBe('10:06');
    expect(formatAxisTime('2026-12-04T10:06:46', 168)).toMatch(/04/);
  });

  it('classifies data freshness', () => {
    expect(freshness(null)).toBe('unknown');
    expect(freshness(100, 300)).toBe('fresh');
    expect(freshness(1200, 300)).toBe('late');
    expect(freshness(5000, 300)).toBe('stale');
  });
});
