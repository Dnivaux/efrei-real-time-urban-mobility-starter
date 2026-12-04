import type {
  CountItem,
  Distribution,
  Filters,
  FleetHistory,
  Kpis,
  Meta,
  Period,
  PricingPlan,
  StationCollection,
  VehicleCollection,
  Vehicle,
  VehicleHistory,
  VehiclePage,
  VehicleType,
  Weather,
  ZoneCollection,
} from '../types';

/** Base de l'API : même origine par défaut (nginx / proxy Vite redirigent /api). */
export const API_BASE: string = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? '';

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

export const DEFAULT_FILTERS: Filters = {
  batteryMin: 0,
  batteryMax: 100,
  rangeMin: 0,
  availability: 'all',
  levels: [],
  vehicleType: '',
  search: '',
};

/** Traduit les filtres de l'interface en paramètres de requête de l'API FastAPI. */
export function toQuery(filters: Filters): URLSearchParams {
  const params = new URLSearchParams();
  if (filters.batteryMin > 0) params.set('battery_min', String(filters.batteryMin));
  if (filters.batteryMax < 100) params.set('battery_max', String(filters.batteryMax));
  if (filters.rangeMin > 0) params.set('range_min', String(filters.rangeMin));
  if (filters.availability !== 'all') {
    params.set('available', String(filters.availability === 'available'));
  }
  filters.levels.forEach((level) => params.append('level', level));
  if (filters.vehicleType) params.set('vehicle_type', filters.vehicleType);
  const search = filters.search.trim();
  if (search.length >= 2) params.set('q', search);
  return params;
}

export function countActiveFilters(filters: Filters): number {
  return Array.from(toQuery(filters).keys()).filter((k) => k !== 'q').length;
}

export async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { signal, headers: { Accept: 'application/json' } });
  } catch (error) {
    if ((error as Error).name === 'AbortError') throw error;
    throw new ApiError("API injoignable : vérifiez que le backend est démarré", 0);
  }
  if (!response.ok) {
    let detail = response.statusText || `HTTP ${response.status}`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === 'string') detail = body.detail;
    } catch {
      /* corps non JSON : on garde le statut HTTP */
    }
    throw new ApiError(detail, response.status);
  }
  return (await response.json()) as T;
}

const withQuery = (path: string, params: URLSearchParams) => {
  const qs = params.toString();
  return qs ? `${path}?${qs}` : path;
};

export const api = {
  vehiclesGeojson: (f: Filters, s?: AbortSignal) =>
    getJson<VehicleCollection>(withQuery('/api/vehicles/geojson', toQuery(f)), s),
  kpis: (f: Filters, s?: AbortSignal) => getJson<Kpis>(withQuery('/api/kpis', toQuery(f)), s),
  batteryDistribution: (f: Filters, s?: AbortSignal) =>
    getJson<Distribution>(withQuery('/api/stats/battery-distribution', toQuery(f)), s),
  rangeDistribution: (f: Filters, s?: AbortSignal) =>
    getJson<Distribution>(withQuery('/api/stats/range-distribution', toQuery(f)), s),
  statusBreakdown: (f: Filters, s?: AbortSignal) =>
    getJson<CountItem[]>(withQuery('/api/stats/status', toQuery(f)), s),
  levelBreakdown: (f: Filters, s?: AbortSignal) =>
    getJson<CountItem[]>(withQuery('/api/stats/battery-levels', toQuery(f)), s),
  fleetHistory: (hours: Period, s?: AbortSignal) =>
    getJson<FleetHistory>(`/api/history/fleet?hours=${hours}&max_points=240`, s),
  criticalVehicles: (f: Filters, s?: AbortSignal) => {
    const params = toQuery({ ...f, batteryMin: 0, batteryMax: Math.min(f.batteryMax, 20) });
    params.set('limit', '300');
    params.set('sort', 'battery_asc');
    return getJson<VehiclePage>(withQuery('/api/vehicles', params), s);
  },
  vehicle: (id: string, s?: AbortSignal) =>
    getJson<Vehicle>(`/api/vehicles/${encodeURIComponent(id)}`, s),
  vehicleHistory: (id: string, hours = 24, s?: AbortSignal) =>
    getJson<VehicleHistory>(`/api/vehicles/${encodeURIComponent(id)}/history?hours=${hours}`, s),
  weather: (s?: AbortSignal) => getJson<Weather>('/api/weather/current', s),
  vehicleTypes: (s?: AbortSignal) => getJson<VehicleType[]>('/api/vehicle-types', s),
  meta: (s?: AbortSignal) => getJson<Meta>('/api/meta', s),
  stations: (s?: AbortSignal) => getJson<StationCollection>('/api/stations', s),
  zones: (s?: AbortSignal) => getJson<ZoneCollection>('/api/zones', s),
  pricing: (s?: AbortSignal) => getJson<PricingPlan[]>('/api/pricing', s),
};
