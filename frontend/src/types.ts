export type BatteryLevel = 'critical' | 'low' | 'ok' | 'unknown';
export type VehicleStatus = 'available' | 'reserved' | 'disabled';
export type Availability = 'all' | 'available' | 'unavailable';
export type Period = 1 | 6 | 24 | 168;

export interface Filters {
  batteryMin: number;
  batteryMax: number;
  rangeMin: number;
  availability: Availability;
  levels: BatteryLevel[];
  vehicleType: string;
  search: string;
}

export interface Kpis {
  total_vehicles: number;
  available_vehicles: number;
  average_battery_pct: number | null;
  critical_vehicles: number;
  low_vehicles: number;
  disabled_vehicles: number;
  reserved_vehicles: number;
  average_range_km: number | null;
  availability_rate_pct: number | null;
  last_ingestion_at: string | null;
  data_age_seconds: number | null;
}

export interface VehicleFeatureProps {
  id: string;
  battery: number | null;
  range: number | null;
  level: BatteryLevel;
  status: VehicleStatus;
  type: string | null;
  stale: boolean;
}

export interface VehicleFeature {
  type: 'Feature';
  id: number;
  geometry: { type: 'Point'; coordinates: [number, number] };
  properties: VehicleFeatureProps;
}

export interface VehicleCollection {
  type: 'FeatureCollection';
  features: VehicleFeature[];
  count: number;
  ingested_at: string | null;
}

export interface Vehicle {
  vehicle_id: string;
  vehicle_type_id: string | null;
  lat: number;
  lon: number;
  battery_pct: number | null;
  range_km: number | null;
  is_disabled: boolean;
  is_reserved: boolean;
  is_available: boolean;
  battery_level: BatteryLevel;
  status: VehicleStatus;
  is_stale: boolean;
  last_reported: string | null;
  ingested_at: string;
}

export interface VehiclePage {
  total: number;
  limit: number;
  offset: number;
  items: Vehicle[];
}

export interface Bucket {
  label: string;
  min: number;
  max: number;
  count: number;
  level?: BatteryLevel | null;
}

export interface Distribution {
  unit: string;
  buckets: Bucket[];
  total: number;
}

export interface CountItem {
  key: string;
  label: string;
  count: number;
}

export interface FleetPoint {
  ingested_at: string;
  total: number;
  available: number;
  critical: number;
  low: number;
  ok: number;
  disabled: number;
  reserved: number;
  avg_battery_pct: number | null;
  avg_range_km: number | null;
  temperature_c: number | null;
  precipitation_mm: number | null;
}

export interface FleetHistory {
  source: 'cassandra' | 'postgres';
  start: string;
  end: string;
  points: FleetPoint[];
}

export interface VehicleHistoryPoint {
  ingested_at: string;
  battery_pct: number | null;
  range_km: number | null;
  status: string | null;
}

export interface VehicleHistory {
  vehicle_id: string;
  points: VehicleHistoryPoint[];
}

export interface Weather {
  observed_at: string;
  temperature_c: number | null;
  humidity_pct: number | null;
  precipitation_mm: number | null;
  wind_speed_kmh: number | null;
}

export interface VehicleType {
  vehicle_type_id: string;
  form_factor: string | null;
  propulsion_type: string | null;
  max_range_km: number | null;
  count: number;
}

export interface Meta {
  version: string;
  environment: string;
  refresh_interval_seconds: number;
  thresholds: { critical: number; low: number };
  availability_rule: string;
}

/* --- Référentiels Dott : places de stationnement, zones réglementées, tarifs --- */
export type ZoneCategory = 'no_ride' | 'station_only' | 'slow' | 'reduced' | 'standard';

export interface StationProps {
  id: string;
  name: string | null;
  capacity: number | null;
}

export interface ZoneProps {
  id: string;
  name: string | null;
  category: ZoneCategory;
  label: string;
  max_speed_kph: number | null;
  ride_allowed: boolean;
  ride_through_allowed: boolean;
  station_parking: boolean;
}

export interface ReferenceCollection<P, G = GeoJSON.Geometry> {
  type: 'FeatureCollection';
  features: { type: 'Feature'; id: number; geometry: G; properties: P }[];
  count: number;
  refreshed_at: string | null;
}

export type StationCollection = ReferenceCollection<StationProps, GeoJSON.Point>;
export type ZoneCollection = ReferenceCollection<ZoneProps>;

export interface PricingPlan {
  plan_id: string;
  name: string | null;
  currency: string;
  unlock_price: number;
  per_minute_price: number | null;
  description: string | null;
  vehicle_type_ids: string[];
  refreshed_at: string | null;
}

/** Calques optionnels de la carte. */
export interface MapLayers {
  stations: boolean;
  speedZones: boolean;
  restrictedZones: boolean;
}

/** Élément de référentiel sélectionné sur la carte (hors véhicules). */
export type PlaceSelection =
  | { kind: 'station'; station: StationProps; lon: number; lat: number }
  | { kind: 'zone'; zone: ZoneProps };
