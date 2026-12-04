import type { MapLayers, PricingPlan, VehicleCollection, ZoneCategory } from '../types';

/** Couleur et libellé court de chaque catégorie de zone (règles : mobility_common/rules.py). */
export const ZONE_STYLES: Record<ZoneCategory, { color: string; label: string; fill: number }> = {
  no_ride: { color: '#ff375f', label: 'Circulation interdite', fill: 0.3 },
  station_only: { color: '#bf5af2', label: 'Stationnement en station uniquement', fill: 0.03 },
  slow: { color: '#5e5ce6', label: 'Zone lente ≤ 10 km/h', fill: 0.24 },
  reduced: { color: '#0a84ff', label: 'Vitesse réduite ≤ 16 km/h', fill: 0.17 },
  standard: { color: '#64d2ff', label: 'Vitesse limitée > 16 km/h', fill: 0.1 },
};

export const SPEED_CATEGORIES: ZoneCategory[] = ['slow', 'reduced', 'standard'];
export const RESTRICTED_CATEGORIES: ZoneCategory[] = ['no_ride', 'station_only'];
export const STATION_COLOR = '#0a84ff';

export const DEFAULT_LAYERS: MapLayers = { stations: false, speedZones: false, restrictedZones: false };

/** Catégories de zones visibles selon les calques activés. */
export function visibleZoneCategories(layers: MapLayers): ZoneCategory[] {
  return [
    ...(layers.restrictedZones ? RESTRICTED_CATEGORIES : []),
    ...(layers.speedZones ? SPEED_CATEGORIES : []),
  ];
}

const money = (value: number, currency: string) =>
  value.toLocaleString('fr-FR', { style: 'currency', currency, minimumFractionDigits: 2 });

/** « 1,00 € + 0,35 €/min ». */
export function formatPlan(plan: PricingPlan): string {
  const unlock = money(plan.unlock_price, plan.currency);
  return plan.per_minute_price === null
    ? `${unlock} le déverrouillage`
    : `${unlock} + ${money(plan.per_minute_price, plan.currency)}/min`;
}

/** Coût estimé d'un trajet de `minutes` minutes (minute entamée = minute due). */
export function estimateCost(plan: PricingPlan, minutes: number): string {
  const total = plan.unlock_price + (plan.per_minute_price ?? 0) * Math.ceil(minutes);
  return money(total, plan.currency);
}

/** Grille applicable à un type de véhicule (à défaut : la première grille publiée). */
export function planFor(plans: PricingPlan[] | undefined, typeId: string | null): PricingPlan | undefined {
  if (!plans?.length) return undefined;
  return plans.find((p) => typeId !== null && p.vehicle_type_ids.includes(typeId)) ?? plans[0];
}

/** Distance approximative en mètres (équirectangulaire, suffisante à l'échelle d'une rue). */
export function distanceMeters(lon1: number, lat1: number, lon2: number, lat2: number): number {
  const rad = Math.PI / 180;
  const x = (lon2 - lon1) * rad * Math.cos(((lat1 + lat2) / 2) * rad);
  const y = (lat2 - lat1) * rad;
  return Math.sqrt(x * x + y * y) * 6_371_000;
}

/** Véhicules affichés à moins de `radius` mètres d'un point. */
export function countNearby(data: VehicleCollection | undefined, lon: number, lat: number, radius = 30): number {
  if (!data) return 0;
  return data.features.filter((f) => {
    const [vLon, vLat] = f.geometry.coordinates;
    return distanceMeters(lon, lat, vLon, vLat) <= radius;
  }).length;
}
