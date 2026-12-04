import { allRoutes, kpis, mockFetch } from '../test/fixtures';
import { ApiError, DEFAULT_FILTERS, api, countActiveFilters, getJson, toQuery } from './client';

describe('toQuery', () => {
  it('omits default values', () => {
    expect(toQuery(DEFAULT_FILTERS).toString()).toBe('');
    expect(countActiveFilters(DEFAULT_FILTERS)).toBe(0);
  });

  it('maps every filter to API parameters', () => {
    const params = toQuery({
      batteryMin: 10,
      batteryMax: 20,
      rangeMin: 5,
      availability: 'unavailable',
      levels: ['critical', 'low'],
      vehicleType: 'dott_bicycle',
      search: ' 4d ',
    });
    expect(params.get('battery_min')).toBe('10');
    expect(params.get('battery_max')).toBe('20');
    expect(params.get('range_min')).toBe('5');
    expect(params.get('available')).toBe('false');
    expect(params.getAll('level')).toEqual(['critical', 'low']);
    expect(params.get('vehicle_type')).toBe('dott_bicycle');
    expect(params.get('q')).toBe('4d');
  });

  it('ignores too-short searches and counts active filters without search', () => {
    const f = { ...DEFAULT_FILTERS, search: 'a', availability: 'available' as const };
    expect(toQuery(f).has('q')).toBe(false);
    expect(toQuery(f).get('available')).toBe('true');
    expect(countActiveFilters({ ...f, search: 'abcd' })).toBe(1);
  });
});

describe('getJson', () => {
  it('returns parsed JSON', async () => {
    vi.stubGlobal('fetch', mockFetch(allRoutes));
    await expect(api.kpis(DEFAULT_FILTERS)).resolves.toEqual(kpis);
  });

  it('raises ApiError with the API detail', async () => {
    vi.stubGlobal('fetch', mockFetch(allRoutes, ['/api/kpis']));
    await expect(getJson('/api/kpis')).rejects.toMatchObject({ status: 503, message: 'Service indisponible' });
  });

  it('falls back to HTTP status when body is not JSON', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('boom', { status: 500, statusText: 'Internal' })));
    await expect(getJson('/x')).rejects.toBeInstanceOf(ApiError);
    await expect(getJson('/x')).rejects.toThrow('Internal');
  });

  it('reports network failures and propagates aborts', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => Promise.reject(new TypeError('Failed to fetch'))));
    await expect(getJson('/x')).rejects.toMatchObject({ status: 0 });
    const abort = new DOMException('aborted', 'AbortError');
    vi.stubGlobal('fetch', vi.fn(async () => Promise.reject(abort)));
    await expect(getJson('/x')).rejects.toBe(abort);
  });

  it('builds the expected URLs', async () => {
    const fetchMock = mockFetch(allRoutes);
    vi.stubGlobal('fetch', fetchMock);
    const f = { ...DEFAULT_FILTERS, batteryMax: 50 };
    await Promise.allSettled([
      api.vehiclesGeojson(f),
      api.batteryDistribution(f),
      api.rangeDistribution(f),
      api.statusBreakdown(f),
      api.levelBreakdown(f),
      api.fleetHistory(6),
      api.criticalVehicles(f),
      api.vehicle('a b'),
      api.vehicleHistory('id', 12),
      api.weather(),
      api.vehicleTypes(),
      api.meta(),
    ]);
    const urls = fetchMock.mock.calls.map((c) => String(c[0]));
    expect(urls).toContain('/api/vehicles/geojson?battery_max=50');
    expect(urls).toContain('/api/history/fleet?hours=6&max_points=240');
    expect(urls).toContain('/api/vehicles?battery_max=20&limit=300&sort=battery_asc');
    expect(urls).toContain('/api/vehicles/a%20b');
    expect(urls).toContain('/api/vehicles/id/history?hours=12');
  });
});
