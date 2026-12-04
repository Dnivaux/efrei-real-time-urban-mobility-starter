import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { allRoutes, mockFetch, vehicle, zones } from './test/fixtures';

vi.mock('maplibre-gl', async () => (await import('./test/maplibreMock')).maplibreModule);
vi.mock('maplibre-gl/dist/maplibre-gl-worker.mjs?url', () => ({ default: '/worker.mjs' }));

const { default: App, UI_REFRESH_MS } = await import('./App');
const { mapInstances } = await import('./test/maplibreMock');

describe('App', () => {
  beforeEach(() => {
    mapInstances.length = 0;
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1400 });
  });

  it('loads the dashboard from the API and drives the UI', async () => {
    const fetchMock = mockFetch(allRoutes);
    vi.stubGlobal('fetch', fetchMock);
    render(<App />);

    expect(await screen.findByText('Vue d’ensemble')).toBeInTheDocument();
    await waitFor(() => expect(screen.getAllByText('4 922').length).toBeGreaterThan(0));
    expect(await screen.findByText(/7°/)).toBeInTheDocument();

    // Cas d'usage : véhicules < 20 %
    await userEvent.click(screen.getByRole('button', { name: /< 20 %/ }));
    await waitFor(() =>
      expect(fetchMock.mock.calls.some((c) => String(c[0]).includes('/api/kpis?battery_max=20'))).toBe(true),
    );
    await userEvent.click(screen.getByRole('button', { name: /< 20 %/ }));

    // Sélection d'un véhicule depuis la liste des critiques
    await userEvent.click(screen.getByRole('tab', { name: /Critiques/ }));
    await userEvent.click(await screen.findByText(vehicle.vehicle_id.slice(0, 8)));
    expect(await screen.findByRole('complementary', { name: 'Fiche véhicule' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /Centrer sur la carte/ }));
    await userEvent.click(screen.getByRole('button', { name: 'Fermer la fiche' }));

    // Barre d'outils
    const before = fetchMock.mock.calls.length;
    await userEvent.click(screen.getByRole('button', { name: 'Actualiser maintenant' }));
    await waitFor(() => expect(fetchMock.mock.calls.length).toBeGreaterThan(before));
    // Calques Dott : chargés à la première activation
    expect(fetchMock.mock.calls.some((c) => String(c[0]).startsWith('/api/stations'))).toBe(false);
    await userEvent.click(screen.getByRole('button', { name: 'Calques : stationnement et zones' }));
    await userEvent.click(screen.getByLabelText(/Places de stationnement/));
    await userEvent.click(screen.getByLabelText(/Zones réglementées/));
    await waitFor(() => expect(screen.getByText('Circulation interdite')).toBeInTheDocument());
    expect(fetchMock.mock.calls.some((c) => String(c[0]).startsWith('/api/stations'))).toBe(true);
    expect(fetchMock.mock.calls.some((c) => String(c[0]).startsWith('/api/zones'))).toBe(true);
    // Sélection d'une zone puis d'un véhicule : une seule fiche à la fois
    const map = mapInstances[0];
    map.renderedByLayer = { 'zones-fill': [{ properties: zones.features[0].properties }] };
    act(() => map.emit('click', { point: { x: 1, y: 1 } }));
    expect(await screen.findByRole('complementary', { name: 'Zone réglementée' })).toBeInTheDocument();
    act(() => map.emit('click:vehicles', { features: [{ properties: { id: vehicle.vehicle_id } }] }));
    expect(await screen.findByRole('complementary', { name: 'Fiche véhicule' })).toBeInTheDocument();
    expect(screen.queryByRole('complementary', { name: 'Zone réglementée' })).not.toBeInTheDocument();
    act(() => map.emit('click', { point: { x: 1, y: 1 } }));
    expect(await screen.findByRole('complementary', { name: 'Zone réglementée' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Fermer la fiche' }));
    await userEvent.click(screen.getByLabelText(/Zones réglementées/));
    await userEvent.click(screen.getByRole('button', { name: 'Fermer les calques' }));
    map.renderedByLayer = {};

    await userEvent.click(screen.getByRole('button', { name: 'Vue 3D' }));
    await userEvent.click(screen.getByRole('button', { name: 'Zoomer' }));
    await userEvent.click(screen.getByRole('button', { name: 'Dézoomer' }));
    await userEvent.click(screen.getByRole('button', { name: 'Recentrer sur Paris' }));
    await userEvent.click(screen.getByRole('button', { name: /Suspendre/ }));
    await userEvent.click(screen.getByRole('button', { name: /thème/ }));
    fireSearch('4d39');

    await userEvent.click(screen.getByRole('button', { name: 'Fermer le tableau de bord' }));
    expect(screen.queryByText('Vue d’ensemble')).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /Tableau de bord/ }));
    expect(screen.getByText('Vue d’ensemble')).toBeInTheDocument();
  });

  it('shows an alert when the API is unreachable', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => Promise.reject(new TypeError('Failed to fetch'))));
    render(<App />);
    expect(await screen.findByRole('alert')).toHaveTextContent(/API injoignable/);
  });

  it('auto-refreshes periodically', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const fetchMock = mockFetch(allRoutes);
    vi.stubGlobal('fetch', fetchMock);
    render(<App />);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000);
    });
    const before = fetchMock.mock.calls.length;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(UI_REFRESH_MS + 500);
    });
    expect(fetchMock.mock.calls.length).toBeGreaterThan(before);
    vi.useRealTimers();
  });
});

function fireSearch(value: string) {
  const input = screen.getByLabelText(/Rechercher/);
  act(() => {
    (input as HTMLInputElement).focus();
  });
  return userEvent.type(input, value);
}
