import { api } from '../api/client';
import type { Filters, Period } from '../types';
import { useApiData } from './useApiData';

/** Regroupe toutes les ressources du tableau de bord ; `tick` force un rafraîchissement. */
export function useDashboardData(filters: Filters, period: Period, tick: number, withPanels: boolean) {
  const filterKey = `${JSON.stringify(filters)}|${tick}`;
  const geojson = useApiData((s) => api.vehiclesGeojson(filters, s), filterKey);
  const kpis = useApiData((s) => api.kpis(filters, s), filterKey);
  const weather = useApiData((s) => api.weather(s), `w|${tick}`);
  const panelKey = withPanels ? filterKey : 'off';
  const battery = useApiData(withPanels ? (s) => api.batteryDistribution(filters, s) : null, panelKey);
  const range = useApiData(withPanels ? (s) => api.rangeDistribution(filters, s) : null, panelKey);
  const status = useApiData(withPanels ? (s) => api.statusBreakdown(filters, s) : null, panelKey);
  const levels = useApiData(withPanels ? (s) => api.levelBreakdown(filters, s) : null, panelKey);
  const critical = useApiData(withPanels ? (s) => api.criticalVehicles(filters, s) : null, panelKey);
  const history = useApiData(
    withPanels ? (s) => api.fleetHistory(period, s) : null,
    withPanels ? `h|${period}|${tick}` : 'off',
  );
  return { geojson, kpis, weather, battery, range, status, levels, critical, history };
}

export type DashboardData = ReturnType<typeof useDashboardData>;
