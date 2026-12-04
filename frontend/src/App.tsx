import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { DEFAULT_FILTERS, api } from './api/client';
import { BrandPanel } from './components/BrandPanel';
import { Dashboard } from './components/Dashboard';
import { FiltersPanel } from './components/FiltersPanel';
import { Icon } from './components/Icon';
import { LayersPanel } from './components/LayersPanel';
import { Legend } from './components/Legend';
import { MapView, type MapHandle } from './components/MapView';
import { PlaceCard } from './components/PlaceCard';
import { ToolRail } from './components/ToolRail';
import { VehicleCard } from './components/VehicleCard';
import { WeatherChip } from './components/WeatherChip';
import { useApiData } from './hooks/useApiData';
import { useDashboardData } from './hooks/useDashboardData';
import { useDebounced } from './hooks/useDebounced';
import { useTheme } from './hooks/useTheme';
import { CRITICAL_THRESHOLD } from './lib/battery';
import { DEFAULT_LAYERS } from './lib/reference';
import type { Filters, MapLayers, Period, PlaceSelection, Vehicle } from './types';

/** Les référentiels (stations, zones) changent peu : rechargés toutes les 60 actualisations. */
const REFERENCE_REFRESH_TICKS = 60;

/** Fréquence de rafraîchissement de l'interface (l'ETL collecte toutes les 5 min). */
export const UI_REFRESH_MS = 60_000;

export default function App() {
  const [theme, toggleTheme] = useTheme();
  const [filters, setFilters] = useState<Filters>(DEFAULT_FILTERS);
  const [period, setPeriod] = useState<Period>(24);
  const [tick, setTick] = useState(0);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [dashboardOpen, setDashboardOpen] = useState(() => window.innerWidth >= 1100);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [threeD, setThreeD] = useState(false);
  const [layers, setLayers] = useState<MapLayers>(DEFAULT_LAYERS);
  const [layersOpen, setLayersOpen] = useState(false);
  const [place, setPlace] = useState<PlaceSelection | null>(null);
  const mapRef = useRef<MapHandle>(null);

  const debouncedFilters = useDebounced(filters, 250);
  const data = useDashboardData(debouncedFilters, period, tick, dashboardOpen);
  const meta = useApiData((s) => api.meta(s), 'meta');
  const types = useApiData((s) => api.vehicleTypes(s), `types|${Math.floor(tick / 10)}`);
  const pricing = useApiData((s) => api.pricing(s), 'pricing');
  // Chargement à la première activation du calque, puis conservé (bascule instantanée)
  const [wanted, setWanted] = useState({ stations: false, zones: false });
  const referenceKey = Math.floor(tick / REFERENCE_REFRESH_TICKS);
  const stations = useApiData(wanted.stations ? (s) => api.stations(s) : null, `st|${wanted.stations}|${referenceKey}`);
  const zones = useApiData(wanted.zones ? (s) => api.zones(s) : null, `zn|${wanted.zones}|${referenceKey}`);

  const toggleLayer = useCallback((layer: keyof MapLayers) => {
    setLayers((current) => ({ ...current, [layer]: !current[layer] }));
  }, []);
  useEffect(() => {
    setWanted((w) => {
      const next = {
        stations: w.stations || layers.stations,
        zones: w.zones || layers.speedZones || layers.restrictedZones,
      };
      return next.stations === w.stations && next.zones === w.zones ? w : next;
    });
  }, [layers]);

  const selectVehicleId = useCallback((id: string | null) => {
    setSelectedId(id);
    if (id) setPlace(null);
  }, []);
  const selectPlace = useCallback((next: PlaceSelection | null) => {
    setPlace(next);
    if (next) setSelectedId(null);
  }, []);

  useEffect(() => {
    if (!autoRefresh) return;
    const id = window.setInterval(() => setTick((t) => t + 1), UI_REFRESH_MS);
    return () => window.clearInterval(id);
  }, [autoRefresh]);

  const criticalOnly = filters.batteryMax === CRITICAL_THRESHOLD && filters.batteryMin === 0;
  const toggleCritical = useCallback(() => {
    setFilters((f) =>
      f.batteryMax === CRITICAL_THRESHOLD && f.batteryMin === 0
        ? { ...f, batteryMax: 100 }
        : { ...f, batteryMin: 0, batteryMax: CRITICAL_THRESHOLD },
    );
  }, []);

  const selectVehicle = useCallback((vehicle: Vehicle) => {
    setSelectedId(vehicle.vehicle_id);
    setPlace(null);
    mapRef.current?.flyTo(vehicle.lon, vehicle.lat);
  }, []);

  const refreshing = data.geojson.loading || data.kpis.loading;
  const apiError = data.geojson.error ?? data.kpis.error;
  const refreshInterval = meta.data?.refresh_interval_seconds ?? 300;
  const vehicleTypes = useMemo(() => types.data ?? [], [types.data]);

  return (
    <div className={`app ${dashboardOpen ? 'has-drawer' : ''}`}>
      <MapView
        ref={mapRef}
        data={data.geojson.data}
        theme={theme}
        selectedId={selectedId}
        onSelect={selectVehicleId}
        stations={stations.data}
        zones={zones.data}
        layers={layers}
        onSelectPlace={selectPlace}
      />

      <div className="top-left">
        <BrandPanel
          kpis={data.kpis.data}
          loading={data.kpis.loading}
          error={apiError}
          search={filters.search}
          onSearch={(search) => setFilters((f) => ({ ...f, search }))}
          criticalOnly={criticalOnly}
          onToggleCritical={toggleCritical}
          refreshInterval={refreshInterval}
        >
          <FiltersPanel
            filters={filters}
            onChange={setFilters}
            period={period}
            onPeriodChange={setPeriod}
            vehicleTypes={vehicleTypes}
          />
          <button type="button" className="row-button" onClick={() => setDashboardOpen((o) => !o)} aria-expanded={dashboardOpen}>
            <Icon name="chart" size={16} />
            <span className="row-button__label">Tableau de bord</span>
            <span className="muted">KPI · graphiques · critiques</span>
          </button>
        </BrandPanel>
        {selectedId && (
          <VehicleCard
            vehicleId={selectedId}
            tick={tick}
            pricing={pricing.data}
            vehicleTypes={vehicleTypes}
            onClose={() => setSelectedId(null)}
            onLocate={(lon, lat) => mapRef.current?.flyTo(lon, lat)}
          />
        )}
        {place && <PlaceCard place={place} vehicles={data.geojson.data} onClose={() => setPlace(null)} />}
      </div>

      <div className="top-right">
        <WeatherChip weather={data.weather.data} />
      </div>

      {apiError && (
        <div className="toast" role="alert">
          <Icon name="alert" size={16} /> {apiError}
        </div>
      )}

      {dashboardOpen && (
        <Dashboard data={data} period={period} onClose={() => setDashboardOpen(false)} onSelectVehicle={selectVehicle} />
      )}

      <ToolRail
        theme={theme}
        onToggleTheme={toggleTheme}
        autoRefresh={autoRefresh}
        onToggleAutoRefresh={() => setAutoRefresh((a) => !a)}
        onRefresh={() => setTick((t) => t + 1)}
        refreshing={refreshing}
        threeD={threeD}
        onToggleThreeD={() => {
          mapRef.current?.setThreeD(!threeD);
          setThreeD(!threeD);
        }}
        onZoomIn={() => mapRef.current?.zoomIn()}
        onZoomOut={() => mapRef.current?.zoomOut()}
        onRecenter={() => mapRef.current?.recenter()}
        layersOpen={layersOpen}
        onToggleLayers={() => setLayersOpen((o) => !o)}
        shifted={dashboardOpen}
      />
      {layersOpen && (
        <LayersPanel
          layers={layers}
          onToggle={toggleLayer}
          stations={stations.data}
          zones={zones.data}
          loading={stations.loading || zones.loading}
          shifted={dashboardOpen}
          onClose={() => setLayersOpen(false)}
        />
      )}
      <Legend version={meta.data?.version} />
    </div>
  );
}
