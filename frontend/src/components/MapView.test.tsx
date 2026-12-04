import { act, render } from '@testing-library/react';
import { createRef } from 'react';
import { geojson, stations, zoneProps, zones } from '../test/fixtures';

vi.mock('maplibre-gl', async () => (await import('../test/maplibreMock')).maplibreModule);
vi.mock('maplibre-gl/dist/maplibre-gl-worker.mjs?url', () => ({ default: '/worker.mjs' }));

const { mapInstances } = await import('../test/maplibreMock');
const { MapView, MAP_STYLES, PARIS_CENTER, pickZone } = await import('./MapView');
type Handle = import('./MapView').MapHandle;

describe('MapView', () => {
  beforeEach(() => {
    mapInstances.length = 0;
  });

  it('installs layers on style load, updates data and handles selection', () => {
    const onSelect = vi.fn();
    const ref = createRef<Handle>();
    const { rerender, unmount } = render(
      <MapView ref={ref} data={undefined} theme="dark" selectedId={null} onSelect={onSelect} />,
    );
    const map = mapInstances[0];
    expect(map.style).toBe(MAP_STYLES.dark);
    act(() => map.emit('style.load'));
    expect(map.getLayer('vehicles')).toBeDefined();
    expect(map.getLayer('vehicle-selected')).toBeDefined();

    rerender(<MapView ref={ref} data={geojson} theme="dark" selectedId="abc" onSelect={onSelect} />);
    expect(map.getSource('vehicles').data).toBe(geojson);
    expect(map.filters['vehicle-selected']).toEqual(['==', ['get', 'id'], 'abc']);
    expect(map.filters['vehicle-selected-halo']).toEqual(['==', ['get', 'id'], 'abc']);

    map.emit('click:vehicles', { features: [{ properties: { id: 'v-1' } }] });
    expect(onSelect).toHaveBeenCalledWith('v-1');
    map.emit('click:vehicles', { features: [] });
    map.rendered = [];
    map.emit('click', { point: { x: 1, y: 1 } });
    expect(onSelect).toHaveBeenLastCalledWith(null);
    map.rendered = [{}];
    map.emit('click', { point: { x: 1, y: 1 } });
    expect(onSelect).toHaveBeenCalledTimes(2);

    map.emit('mouseenter:vehicles');
    expect(map.canvas.style.cursor).toBe('pointer');
    map.emit('mouseleave:vehicles');
    expect(map.canvas.style.cursor).toBe('');

    rerender(<MapView ref={ref} data={geojson} theme="light" selectedId="abc" onSelect={onSelect} />);
    expect(map.style).toBe(MAP_STYLES.light);
    expect(map.getLayer('vehicles')).toBeDefined(); // réinstallées après setStyle

    unmount();
    expect(map.calls).toContain('remove');
  });

  it('exposes imperative controls including 3D buildings', () => {
    const ref = createRef<Handle>();
    render(<MapView ref={ref} data={geojson} theme="light" selectedId={null} onSelect={() => {}} />);
    const map = mapInstances[0];
    act(() => map.emit('style.load'));
    ref.current?.zoomIn();
    ref.current?.zoomOut();
    ref.current?.recenter();
    ref.current?.flyTo(2.3, 48.8);
    ref.current?.setThreeD(true);
    expect(map.getLayer('buildings-3d')).toBeDefined();
    ref.current?.setThreeD(false);
    expect(map.getLayer('buildings-3d')).toBeUndefined();
    expect(map.calls).toEqual(
      expect.arrayContaining(['zoomIn', 'zoomOut', 'easeTo:55', 'easeTo:0']),
    );
    expect(map.calls.some((c) => c.includes(String(PARIS_CENTER[0])))).toBe(true);
  });

  it('draws vehicles as colored bike icons, re-registered after a theme change', () => {
    const ctx = {
      translate: vi.fn(), scale: vi.fn(), stroke: vi.fn(), fill: vi.fn(),
      getImageData: vi.fn(() => ({ width: 44, height: 44 })),
    };
    vi.stubGlobal('Path2D', class {});
    const spy = vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(ctx as never);

    const { rerender } = render(<MapView data={geojson} theme="dark" selectedId={null} onSelect={() => {}} />);
    const map = mapInstances[0];
    act(() => map.emit('style.load'));
    const layer = map.getLayer('vehicles') as { type: string; layout: Record<string, unknown> };
    expect(layer.type).toBe('symbol');
    expect(layer.layout['icon-image']).toEqual([
      'match', ['get', 'level'], 'critical', 'bike-critical', 'low', 'bike-low', 'ok', 'bike-ok', 'bike-unknown',
    ]);
    expect(Object.keys(map.images).sort()).toEqual(['bike-critical', 'bike-low', 'bike-ok', 'bike-unknown', 'station-charge']);
    const stationsLayer = map.getLayer('stations') as { type: string; layout: Record<string, unknown> };
    expect(stationsLayer.type).toBe('symbol');
    expect(stationsLayer.layout['icon-image']).toBe('station-charge');

    // Le changement de thème recharge le style : les icônes sont réenregistrées
    rerender(<MapView data={geojson} theme="light" selectedId={null} onSelect={() => {}} />);
    expect(Object.keys(map.images)).toHaveLength(5);

    spy.mockRestore();
    vi.unstubAllGlobals();
  });

  it('draws optional parking and zone layers and selects them on click', () => {
    const onSelect = vi.fn();
    const onSelectPlace = vi.fn();
    const off = { stations: false, speedZones: false, restrictedZones: false };
    const props = { data: geojson, theme: 'dark' as const, selectedId: null, onSelect, onSelectPlace };
    const { rerender } = render(<MapView {...props} layers={off} />);
    const map = mapInstances[0];
    act(() => map.emit('style.load'));
    for (const id of ['zones-fill', 'zones-line', 'zones-line-dashed', 'stations']) {
      expect(map.getLayer(id)).toBeDefined();
    }
    expect(map.layout.stations.visibility).toBe('none');
    expect(map.layout['zones-fill'].visibility).toBe('none');

    // Les données arrivent après l'activation des calques
    const on = { stations: true, speedZones: false, restrictedZones: true };
    rerender(<MapView {...props} layers={on} stations={stations} zones={zones} />);
    expect(map.getSource('stations').data).toBe(stations);
    expect(map.getSource('zones').data).toBe(zones);
    expect(map.layout.stations.visibility).toBe('visible');
    expect(map.filters['zones-fill']).toEqual(['in', ['get', 'category'], ['literal', ['no_ride', 'station_only']]]);
    expect(map.filters['zones-line']).toEqual(['in', ['get', 'category'], ['literal', ['no_ride']]]);
    expect(map.filters['zones-line-dashed']).toEqual(['in', ['get', 'category'], ['literal', ['station_only']]]);

    // Clic : véhicule > station > zone > rien
    map.renderedByLayer = { stations: [{ geometry: { coordinates: [2.35, 48.86] }, properties: stations.features[0].properties }] };
    map.emit('click', { point: { x: 1, y: 1 } });
    expect(onSelectPlace).toHaveBeenLastCalledWith({ kind: 'station', station: stations.features[0].properties, lon: 2.35, lat: 48.86 });
    expect(onSelect).toHaveBeenLastCalledWith(null);

    map.renderedByLayer = { 'zones-fill': [{ properties: zoneProps('station_only') }, { properties: zoneProps('no_ride') }] };
    map.emit('click', { point: { x: 1, y: 1 } });
    expect(onSelectPlace).toHaveBeenLastCalledWith({ kind: 'zone', zone: zoneProps('no_ride') });

    map.renderedByLayer = {};
    map.emit('click', { point: { x: 1, y: 1 } });
    expect(onSelectPlace).toHaveBeenLastCalledWith(null);

    // Calques masqués : pas de sélection même si l'élément est sous le curseur
    rerender(<MapView {...props} layers={off} stations={stations} zones={zones} />);
    map.renderedByLayer = { stations: [{}], 'zones-fill': [{ properties: zoneProps('slow') }] };
    map.emit('click', { point: { x: 1, y: 1 } });
    expect(onSelectPlace).toHaveBeenLastCalledWith(null);

    map.emit('mouseenter:stations');
    expect(map.canvas.style.cursor).toBe('pointer');
    map.emit('mouseleave:stations');
    expect(map.canvas.style.cursor).toBe('');

    // Après un changement de thème, les calques et leur visibilité sont rétablis
    rerender(<MapView {...props} theme="light" layers={on} stations={stations} zones={zones} />);
    expect(map.getLayer('stations')).toBeDefined();
    expect(map.layout.stations.visibility).toBe('visible');
  });

  it('prefers the most specific zone on click', () => {
    const hits = ['station_only', 'standard', 'slow'].map((c) => ({ properties: zoneProps(c as never) }));
    expect(pickZone(hits)?.category).toBe('slow');
    expect(pickZone([])).toBeUndefined();
  });
});
