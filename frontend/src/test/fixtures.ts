import type {
  CountItem,
  Distribution,
  FleetHistory,
  Kpis,
  PricingPlan,
  StationCollection,
  Vehicle,
  VehicleCollection,
  Weather,
  ZoneCollection,
  ZoneProps,
} from '../types';

export const kpis: Kpis = {
  total_vehicles: 4922,
  available_vehicles: 4800,
  average_battery_pct: 61.4,
  critical_vehicles: 312,
  low_vehicles: 540,
  disabled_vehicles: 70,
  reserved_vehicles: 52,
  average_range_km: 41.2,
  availability_rate_pct: 97.5,
  last_ingestion_at: new Date(Date.now() - 40_000).toISOString(),
  data_age_seconds: 40,
};

export const vehicle: Vehicle = {
  vehicle_id: '4d39fca2-3c47-4647-85f0-00d344e2eb51',
  vehicle_type_id: 'dott_bicycle',
  lat: 48.86,
  lon: 2.35,
  battery_pct: 12,
  range_km: 8.4,
  is_disabled: false,
  is_reserved: false,
  is_available: true,
  battery_level: 'critical',
  status: 'available',
  is_stale: true,
  last_reported: new Date(Date.now() - 120_000).toISOString(),
  ingested_at: new Date().toISOString(),
};

export const geojson: VehicleCollection = {
  type: 'FeatureCollection',
  count: 1,
  ingested_at: new Date().toISOString(),
  features: [
    {
      type: 'Feature',
      id: 0,
      geometry: { type: 'Point', coordinates: [2.35, 48.86] },
      properties: { id: vehicle.vehicle_id, battery: 12, range: 8.4, level: 'critical', status: 'available', type: 'dott_bicycle', stale: false },
    },
  ],
};

export const batteryDistribution: Distribution = {
  unit: '%',
  total: 10,
  buckets: [
    { label: '0–10 %', min: 0, max: 10, count: 4, level: 'critical' },
    { label: '10–20 %', min: 10, max: 20, count: 6, level: 'critical' },
  ],
};

export const rangeDistribution: Distribution = {
  unit: 'km',
  total: 3,
  buckets: [{ label: '0–10 km', min: 0, max: 10, count: 3 }],
};

export const statusItems: CountItem[] = [
  { key: 'available', label: 'Disponibles', count: 90 },
  { key: 'reserved', label: 'Réservés', count: 6 },
  { key: 'disabled', label: 'Désactivés', count: 4 },
];

export const levelItems: CountItem[] = [
  { key: 'critical', label: 'Critique', count: 10 },
  { key: 'low', label: 'Faible', count: 20 },
  { key: 'ok', label: 'Correct', count: 70 },
];

export const history: FleetHistory = {
  source: 'cassandra',
  start: new Date(Date.now() - 3_600_000).toISOString(),
  end: new Date().toISOString(),
  points: [0, 1].map((i) => ({
    ingested_at: new Date(Date.now() - (2 - i) * 300_000).toISOString(),
    total: 100,
    available: 90,
    critical: 10 + i,
    low: 20,
    ok: 70,
    disabled: 4,
    reserved: 6,
    avg_battery_pct: 60 + i,
    avg_range_km: 40,
    temperature_c: 7,
    precipitation_mm: 0.1,
  })),
};

export const weather: Weather = {
  observed_at: new Date().toISOString(),
  temperature_c: 7.4,
  humidity_pct: 81,
  precipitation_mm: 0.2,
  wind_speed_kmh: 14.6,
};

export const stations: StationCollection = {
  type: 'FeatureCollection',
  count: 2,
  refreshed_at: new Date().toISOString(),
  features: [
    { type: 'Feature', id: 0, geometry: { type: 'Point', coordinates: [2.35, 48.86] }, properties: { id: 's1', name: 'id_1', capacity: 3 } },
    { type: 'Feature', id: 1, geometry: { type: 'Point', coordinates: [2.4, 48.9] }, properties: { id: 's2', name: null, capacity: null } },
  ],
};

const square: GeoJSON.Polygon = { type: 'Polygon', coordinates: [[[2.35, 48.85], [2.36, 48.85], [2.36, 48.86], [2.35, 48.85]]] };

export const zoneProps = (category: ZoneProps['category'], extra: Partial<ZoneProps> = {}): ZoneProps => ({
  id: `z-${category}`,
  name: null,
  category,
  label: category,
  max_speed_kph: category === 'slow' ? 10 : null,
  ride_allowed: category !== 'no_ride' && category !== 'station_only',
  ride_through_allowed: category !== 'no_ride',
  station_parking: category === 'station_only',
  ...extra,
});

export const zones: ZoneCollection = {
  type: 'FeatureCollection',
  count: 3,
  refreshed_at: new Date().toISOString(),
  features: (['no_ride', 'slow', 'station_only'] as const).map((category, id) => ({
    type: 'Feature',
    id,
    geometry: square,
    properties: zoneProps(category),
  })),
};

export const pricingPlans: PricingPlan[] = [
  {
    plan_id: 'p1',
    name: 'paris',
    currency: 'EUR',
    unlock_price: 1,
    per_minute_price: 0.35,
    description: null,
    vehicle_type_ids: ['dott_bicycle'],
    refreshed_at: null,
  },
];

/** Routeur fetch factice : associe un préfixe d'URL à une réponse JSON. */
export function mockFetch(routes: Record<string, unknown>, fail: string[] = []) {
  return vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    const key = Object.keys(routes)
      .sort((a, b) => b.length - a.length)
      .find((prefix) => url.startsWith(prefix));
    if (fail.some((f) => url.startsWith(f))) {
      return new Response(JSON.stringify({ detail: 'Service indisponible' }), { status: 503 });
    }
    if (!key) return new Response(JSON.stringify({ detail: 'Not found' }), { status: 404 });
    return new Response(JSON.stringify(routes[key]), { status: 200, headers: { 'Content-Type': 'application/json' } });
  });
}

export const allRoutes = {
  '/api/vehicles/geojson': geojson,
  '/api/kpis': kpis,
  '/api/weather/current': weather,
  '/api/stats/battery-distribution': batteryDistribution,
  '/api/stats/range-distribution': rangeDistribution,
  '/api/stats/status': statusItems,
  '/api/stats/battery-levels': levelItems,
  '/api/history/fleet': history,
  '/api/vehicles?': { total: 1, limit: 300, offset: 0, items: [vehicle] },
  [`/api/vehicles/${vehicle.vehicle_id}/history`]: {
    vehicle_id: vehicle.vehicle_id,
    points: [
      { ingested_at: history.points[0].ingested_at, battery_pct: 14, range_km: 9, status: 'available' },
      { ingested_at: history.points[1].ingested_at, battery_pct: 12, range_km: 8, status: 'available' },
    ],
  },
  [`/api/vehicles/${vehicle.vehicle_id}`]: vehicle,
  '/api/vehicle-types': [{ vehicle_type_id: 'dott_bicycle', form_factor: 'bicycle', propulsion_type: 'electric_assist', max_range_km: 100, count: 4922 }],
  '/api/stations': stations,
  '/api/zones': zones,
  '/api/pricing': pricingPlans,
  '/api/meta': { version: '1.0.0', environment: 'test', refresh_interval_seconds: 300, thresholds: { critical: 20, low: 40 }, availability_rule: 'règle' },
};
