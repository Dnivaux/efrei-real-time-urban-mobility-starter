import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { DEFAULT_FILTERS } from '../api/client';
import {
  allRoutes,
  batteryDistribution,
  history,
  kpis,
  levelItems,
  mockFetch,
  rangeDistribution,
  statusItems,
  vehicle,
  weather,
  pricingPlans,
} from '../test/fixtures';
import type { DashboardData } from '../hooks/useDashboardData';
import { BrandPanel } from './BrandPanel';
import { CriticalList } from './CriticalList';
import { Dashboard } from './Dashboard';
import { FiltersPanel } from './FiltersPanel';
import { KpiGrid, buildKpis } from './KpiGrid';
import { Legend } from './Legend';
import { ToolRail } from './ToolRail';
import { VehicleCard } from './VehicleCard';
import { WeatherChip } from './WeatherChip';

const state = <T,>(data: T, error: string | null = null) => ({ data, error, loading: false });

describe('BrandPanel', () => {
  it('shows live status, counters and triggers actions', async () => {
    const onSearch = vi.fn();
    const onToggle = vi.fn();
    render(
      <BrandPanel kpis={kpis} loading={false} error={null} search="" onSearch={onSearch}
        criticalOnly={false} onToggleCritical={onToggle} refreshInterval={300} />,
    );
    expect(screen.getByText('PANAME MOBILITY')).toBeInTheDocument();
    expect(screen.getByText('Flux à jour')).toBeInTheDocument();
    expect(screen.getByText(/Dernière ingestion il y a/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Rechercher/), { target: { value: '4d39' } });
    expect(onSearch).toHaveBeenCalledWith('4d39');
    await userEvent.click(screen.getByRole('button', { name: /< 20 %/ }));
    expect(onToggle).toHaveBeenCalled();
  });

  it('reflects errors and loading', () => {
    const { rerender } = render(
      <BrandPanel kpis={undefined} loading error={null} search="" onSearch={() => {}}
        criticalOnly onToggleCritical={() => {}} refreshInterval={300} />,
    );
    expect(screen.getByText('Chargement')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /< 20 %/ })).toHaveAttribute('aria-pressed', 'true');
    rerender(
      <BrandPanel kpis={kpis} loading={false} error="API injoignable" search="" onSearch={() => {}}
        criticalOnly={false} onToggleCritical={() => {}} refreshInterval={300} />,
    );
    expect(screen.getByText('Flux interrompu')).toBeInTheDocument();
  });
});

describe('FiltersPanel', () => {
  it('edits every filter and resets', async () => {
    const onChange = vi.fn();
    const onPeriod = vi.fn();
    const filters = { ...DEFAULT_FILTERS, levels: ['low' as const], search: 'ab' };
    render(
      <FiltersPanel filters={filters} onChange={onChange} period={24} onPeriodChange={onPeriod}
        vehicleTypes={[{ vehicle_type_id: 'dott_bicycle', form_factor: 'bicycle', propulsion_type: null, max_range_km: 100, count: 5 }]} />,
    );
    await userEvent.click(screen.getByRole('button', { name: /Filtres/ }));
    expect(screen.getByText('1 actif')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Batterie minimale'), { target: { value: '30' } });
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ batteryMin: 30 }));
    fireEvent.change(screen.getByLabelText('Batterie maximale'), { target: { value: '60' } });
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ batteryMax: 60 }));
    fireEvent.change(screen.getByLabelText('Autonomie minimale'), { target: { value: '15' } });
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ rangeMin: 15 }));

    await userEvent.click(screen.getByRole('radio', { name: 'Disponibles' }));
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ availability: 'available' }));
    await userEvent.click(screen.getByRole('button', { name: /Critique/ }));
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ levels: ['low', 'critical'] }));
    await userEvent.click(screen.getByRole('button', { name: /Faible/ }));
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ levels: [] }));

    fireEvent.change(screen.getByDisplayValue('Tous les types'), { target: { value: 'dott_bicycle' } });
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ vehicleType: 'dott_bicycle' }));
    fireEvent.change(screen.getByDisplayValue('24 h'), { target: { value: '168' } });
    expect(onPeriod).toHaveBeenCalledWith(168);

    await userEvent.click(screen.getByRole('button', { name: 'Réinitialiser les filtres' }));
    expect(onChange).toHaveBeenLastCalledWith({ ...DEFAULT_FILTERS, search: 'ab' });
  });

  it('shows "aucun" when no filter is active', () => {
    render(<FiltersPanel filters={DEFAULT_FILTERS} onChange={() => {}} period={1} onPeriodChange={() => {}} vehicleTypes={[]} />);
    expect(screen.getByText('aucun')).toBeInTheDocument();
  });
});

describe('KpiGrid', () => {
  it('renders the eight indicators', () => {
    render(<KpiGrid kpis={kpis} />);
    expect(screen.getAllByRole('article')).toHaveLength(8);
    expect(screen.getByText('Critiques')).toBeInTheDocument();
    expect(screen.getByText('Autonomie moyenne')).toBeInTheDocument();
  });

  it('handles loading and missing rate', () => {
    const { container } = render(<KpiGrid kpis={undefined} />);
    expect(container.querySelector('[aria-busy="true"]')).not.toBeNull();
    expect(buildKpis({ ...kpis, availability_rate_pct: null })[1].hint).toBeUndefined();
  });
});

describe('ToolRail', () => {
  it('wires every tool', async () => {
    const handlers = {
      onToggleTheme: vi.fn(), onToggleAutoRefresh: vi.fn(), onRefresh: vi.fn(), onToggleThreeD: vi.fn(),
      onZoomIn: vi.fn(), onZoomOut: vi.fn(), onRecenter: vi.fn(), onToggleLayers: vi.fn(),
    };
    const { rerender } = render(<ToolRail theme="dark" autoRefresh refreshing threeD={false} layersOpen={false} shifted={false} {...handlers} />);
    for (const label of ['Passer en thème clair', 'Actualiser maintenant', 'Suspendre l’actualisation automatique', 'Calques : stationnement et zones', 'Vue 3D', 'Recentrer sur Paris', 'Zoomer', 'Dézoomer']) {
      await userEvent.click(screen.getByRole('button', { name: label }));
    }
    Object.values(handlers).forEach((h) => expect(h).toHaveBeenCalledTimes(1));
    rerender(<ToolRail theme="light" autoRefresh={false} refreshing={false} threeD layersOpen shifted {...handlers} />);
    expect(screen.getByRole('button', { name: 'Calques : stationnement et zones' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: 'Passer en thème sombre' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Reprendre/ })).toBeInTheDocument();
  });
});

describe('WeatherChip & Legend', () => {
  it('renders weather or nothing', () => {
    const { container, rerender } = render(<WeatherChip weather={undefined} />);
    expect(container).toBeEmptyDOMElement();
    rerender(<WeatherChip weather={weather} />);
    expect(screen.getByText('7°')).toBeInTheDocument();
    expect(screen.getByText('15 km/h')).toBeInTheDocument();
    rerender(<WeatherChip weather={{ ...weather, wind_speed_kmh: null, precipitation_mm: null, humidity_pct: null }} />);
    expect(screen.getAllByText('—').length).toBeGreaterThanOrEqual(2);
  });

  it('renders the color legend', () => {
    const { rerender } = render(<Legend version="1.2.3" />);
    expect(screen.getByText('Critique < 20 %')).toBeInTheDocument();
    expect(screen.getByText('v1.2.3')).toBeInTheDocument();
    rerender(<Legend version="v2" />);
    expect(screen.getByText('v2')).toBeInTheDocument();
  });
});

describe('VehicleCard', () => {
  it('loads the vehicle and its Cassandra history', async () => {
    vi.stubGlobal('fetch', mockFetch(allRoutes));
    const onClose = vi.fn();
    const onLocate = vi.fn();
    const types = [{ vehicle_type_id: 'dott_bicycle', form_factor: 'bicycle', propulsion_type: null, max_range_km: 100, count: 1 }];
    render(
      <VehicleCard vehicleId={vehicle.vehicle_id} tick={0} pricing={pricingPlans} vehicleTypes={types}
        onClose={onClose} onLocate={onLocate} />,
    );
    expect(await screen.findByText(/12 % · Critique/)).toBeInTheDocument();
    expect(screen.getByText(/1,00.€ \+ 0,35.€\/min/)).toBeInTheDocument();
    expect(screen.getByText(/6,25/)).toBeInTheDocument();
    expect(screen.getByText('100 km')).toBeInTheDocument();
    expect(screen.getByText('Disponible')).toBeInTheDocument();
    expect(screen.getByText('obsolète')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /Centrer sur la carte/ }));
    expect(onLocate).toHaveBeenCalledWith(2.35, 48.86);
    await userEvent.click(screen.getByRole('button', { name: 'Fermer la fiche' }));
    expect(onClose).toHaveBeenCalled();
  });

  it('shows errors when the API fails', async () => {
    vi.stubGlobal('fetch', mockFetch({}, ['/api/vehicles']));
    render(<VehicleCard vehicleId="x" tick={0} onClose={() => {}} onLocate={() => {}} />);
    expect(await screen.findByText('Service indisponible')).toBeInTheDocument();
  });

  it('explains missing history', async () => {
    vi.stubGlobal('fetch', mockFetch({ ...allRoutes, [`/api/vehicles/${vehicle.vehicle_id}/history`]: { vehicle_id: 'x', points: [] } }));
    render(<VehicleCard vehicleId={vehicle.vehicle_id} tick={0} onClose={() => {}} onLocate={() => {}} />);
    expect(await screen.findByText(/Pas encore assez de points/)).toBeInTheDocument();
  });
});

describe('CriticalList', () => {
  it('handles every state', async () => {
    const onSelect = vi.fn();
    const { rerender } = render(<CriticalList page={undefined} error={null} onSelect={onSelect} />);
    expect(screen.getByText('Chargement…')).toBeInTheDocument();
    rerender(<CriticalList page={undefined} error="oups" onSelect={onSelect} />);
    expect(screen.getByText('oups')).toBeInTheDocument();
    rerender(<CriticalList page={{ total: 0, limit: 300, offset: 0, items: [] }} error={null} onSelect={onSelect} />);
    expect(screen.getByText(/Aucun véhicule sous 20 %/)).toBeInTheDocument();
    rerender(<CriticalList page={{ total: 5, limit: 1, offset: 0, items: [vehicle] }} error={null} onSelect={onSelect} />);
    expect(screen.getByText(/5 véhicules sous 20 %/)).toBeInTheDocument();
    const row = screen.getByText(vehicle.vehicle_id.slice(0, 8)).closest('tr') as HTMLElement;
    await userEvent.click(row);
    fireEvent.keyDown(row, { key: 'Enter' });
    expect(onSelect).toHaveBeenCalledTimes(2);
  });
});

describe('Dashboard', () => {
  const data = {
    geojson: state(undefined),
    kpis: state(kpis),
    weather: state(weather),
    battery: state(batteryDistribution),
    range: state(rangeDistribution),
    status: state(statusItems),
    levels: state(levelItems),
    critical: state({ total: 1, limit: 300, offset: 0, items: [vehicle] }),
    history: state(history),
  } as unknown as DashboardData;

  it('renders KPIs, the seven charts and the critical tab', async () => {
    const onSelect = vi.fn();
    const onClose = vi.fn();
    render(<Dashboard data={data} period={24} onClose={onClose} onSelectVehicle={onSelect} />);
    for (const title of [
      'Répartition des niveaux de batterie', 'Distribution des autonomies', 'Répartition des statuts',
      'Niveaux de charge', 'Évolution de la batterie moyenne', 'Évolution des véhicules critiques',
      'Météo et disponibilité',
    ]) {
      expect(screen.getByRole('region', { name: title })).toBeInTheDocument();
    }
    expect(screen.getAllByText(/source Cassandra/).length).toBe(2);
    await userEvent.click(screen.getByRole('tab', { name: /Critiques/ }));
    await userEvent.click(screen.getByText(vehicle.vehicle_id.slice(0, 8)));
    expect(onSelect).toHaveBeenCalledWith(vehicle);
    await userEvent.click(screen.getByRole('button', { name: 'Fermer le tableau de bord' }));
    expect(onClose).toHaveBeenCalled();
  });

  it('shows empty states, errors and the PostgreSQL fallback', () => {
    const empty = {
      ...data,
      battery: state({ ...batteryDistribution, total: 0 }),
      range: state(undefined, 'Erreur distribution'),
      status: state([{ key: 'available', label: 'Disponibles', count: 0 }]),
      history: state({ ...history, source: 'postgres', points: [] }),
    } as unknown as DashboardData;
    render(<Dashboard data={empty} period={168} onClose={() => {}} onSelectVehicle={() => {}} />);
    expect(screen.getAllByText('Aucune donnée pour ces filtres').length).toBeGreaterThanOrEqual(3);
    expect(screen.getByText('Erreur distribution')).toBeInTheDocument();
    expect(screen.getAllByText(/PostgreSQL \(repli\)/).length).toBeGreaterThan(0);
  });
});

describe('fixtures sanity', () => {
  it('mockFetch returns 404 for unknown routes', async () => {
    const f = mockFetch({});
    const res = await f('/nope');
    await waitFor(() => expect(res.status).toBe(404));
  });
});
