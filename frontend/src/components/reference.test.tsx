import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {
  DEFAULT_LAYERS,
  countNearby,
  distanceMeters,
  estimateCost,
  formatPlan,
  planFor,
  visibleZoneCategories,
} from '../lib/reference';
import { geojson, pricingPlans, stations, zoneProps, zones } from '../test/fixtures';
import { LayersPanel } from './LayersPanel';
import { PlaceCard } from './PlaceCard';

describe('lib/reference', () => {
  it('maps layers to zone categories', () => {
    expect(visibleZoneCategories(DEFAULT_LAYERS)).toEqual([]);
    expect(visibleZoneCategories({ ...DEFAULT_LAYERS, restrictedZones: true })).toEqual(['no_ride', 'station_only']);
    expect(visibleZoneCategories({ stations: true, speedZones: true, restrictedZones: false })).toEqual([
      'slow',
      'reduced',
      'standard',
    ]);
  });

  it('formats prices and estimates a ride', () => {
    const [plan] = pricingPlans;
    expect(formatPlan(plan)).toMatch(/^1,00.€ \+ 0,35.€\/min$/);
    expect(estimateCost(plan, 14.2)).toMatch(/^6,25.€$/); // minute entamée due
    const flat = { ...plan, per_minute_price: null };
    expect(formatPlan(flat)).toMatch(/le déverrouillage$/);
    expect(estimateCost(flat, 30)).toMatch(/^1,00.€$/);
  });

  it('picks the plan of a vehicle type', () => {
    const other = { ...pricingPlans[0], plan_id: 'p2', vehicle_type_ids: ['scooter'] };
    expect(planFor(undefined, 'x')).toBeUndefined();
    expect(planFor([], 'x')).toBeUndefined();
    expect(planFor([pricingPlans[0], other], 'scooter')?.plan_id).toBe('p2');
    expect(planFor([other, pricingPlans[0]], null)?.plan_id).toBe('p2');
  });

  it('counts vehicles nearby', () => {
    expect(Math.round(distanceMeters(2.35, 48.86, 2.35, 48.861))).toBe(111);
    expect(countNearby(geojson, 2.35, 48.86)).toBe(1);
    expect(countNearby(geojson, 2.36, 48.86)).toBe(0);
    expect(countNearby(undefined, 2.35, 48.86)).toBe(0);
  });
});

describe('LayersPanel', () => {
  it('toggles layers and shows counts and legend', async () => {
    const onToggle = vi.fn();
    const onClose = vi.fn();
    const props = { onToggle, onClose, loading: false, shifted: false, stations, zones };
    const { rerender } = render(<LayersPanel layers={DEFAULT_LAYERS} {...props} />);
    await userEvent.click(screen.getByLabelText(/Places de stationnement/));
    expect(onToggle).toHaveBeenCalledWith('stations');
    await userEvent.click(screen.getByLabelText(/Zones de vitesse/));
    expect(onToggle).toHaveBeenCalledWith('speedZones');
    expect(screen.queryByText('Circulation interdite')).not.toBeInTheDocument();

    rerender(<LayersPanel layers={{ stations: true, speedZones: true, restrictedZones: true }} {...props} shifted />);
    expect(screen.getByText('Circulation interdite')).toBeInTheDocument();
    expect(screen.getByText('Zone lente ≤ 10 km/h')).toBeInTheDocument();
    expect(screen.getByText(/visibles à partir du zoom/)).toBeInTheDocument();
    expect(screen.getAllByText('2')).toHaveLength(2); // 2 stations, 2 zones réglementées
    expect(screen.getByLabelText('Calques de la carte')).toHaveClass('layers--shifted');

    rerender(<LayersPanel layers={{ ...DEFAULT_LAYERS, stations: true }} {...props} stations={undefined} loading />);
    expect(screen.getByText('…')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Fermer les calques' }));
    expect(onClose).toHaveBeenCalled();
  });
});

describe('PlaceCard', () => {
  it('describes a parking station with nearby bikes', async () => {
    const onClose = vi.fn();
    const station = { kind: 'station' as const, station: stations.features[0].properties, lon: 2.35, lat: 48.86 };
    const { rerender } = render(<PlaceCard place={station} vehicles={geojson} onClose={onClose} />);
    expect(screen.getByText('Place de stationnement Dott')).toBeInTheDocument();
    expect(screen.getByText('3 vélos')).toBeInTheDocument();
    expect(screen.getByText('1')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Fermer la fiche' }));
    expect(onClose).toHaveBeenCalled();

    rerender(<PlaceCard place={{ ...station, station: stations.features[1].properties }} vehicles={undefined} onClose={onClose} />);
    expect(screen.getByText('Place Dott')).toBeInTheDocument();
    expect(screen.getByText('—')).toBeInTheDocument();
  });

  it('describes zone rules', () => {
    const { rerender } = render(
      <PlaceCard place={{ kind: 'zone', zone: zoneProps('slow', { label: 'Zone lente' }) }} vehicles={undefined} onClose={() => {}} />,
    );
    expect(screen.getByText('Zone lente')).toBeInTheDocument();
    expect(screen.getByText('10 km/h')).toBeInTheDocument();
    expect(screen.getAllByText('Autorisé')).toHaveLength(2);
    expect(screen.getByText('Libre (hors interdictions)')).toBeInTheDocument();

    rerender(<PlaceCard place={{ kind: 'zone', zone: zoneProps('station_only') }} vehicles={undefined} onClose={() => {}} />);
    expect(screen.getByText('Non limitée')).toBeInTheDocument();
    expect(screen.getByText('Interdit')).toBeInTheDocument();
    expect(screen.getByText('En station uniquement')).toBeInTheDocument();
  });
});
