import { forwardRef, useEffect, useImperativeHandle, useRef } from 'react';
import {
  Map as MlMap,
  setWorkerUrl,
  type GeoJSONSource,
  type MapLayerMouseEvent,
  type MapMouseEvent,
} from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
// MapLibre v6 charge son worker via une URL calculée que Vite ne peut pas détecter :
// on l'émet explicitement comme asset et on la déclare au démarrage.
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url';
import type { Theme } from '../hooks/useTheme';
import { LEVEL_COLORS } from '../lib/battery';
import { BIKE_ICON_RATIO, STATION_ICON, bikeIconImages, iconNameFor, stationIconImage } from '../lib/bikeIcon';
import { DEFAULT_LAYERS, STATION_COLOR, ZONE_STYLES, visibleZoneCategories } from '../lib/reference';
import type {
  MapLayers,
  PlaceSelection,
  StationCollection,
  StationProps,
  VehicleCollection,
  ZoneCategory,
  ZoneCollection,
  ZoneProps,
} from '../types';

export const MAP_STYLES: Record<Theme, string> = {
  dark: 'https://tiles.openfreemap.org/styles/dark',
  light: 'https://tiles.openfreemap.org/styles/positron',
};
export const PARIS_CENTER: [number, number] = [2.3488, 48.8534];
const SOURCE_ID = 'vehicles';
const STATIONS_SOURCE = 'stations';
const ZONES_SOURCE = 'zones';
setWorkerUrl(workerUrl);
const EMPTY: VehicleCollection = { type: 'FeatureCollection', features: [], count: 0, ingested_at: null };
const EMPTY_FC: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] };
const asFc = (data: unknown) => (data ?? EMPTY_FC) as GeoJSON.FeatureCollection;

export interface MapHandle {
  zoomIn: () => void;
  zoomOut: () => void;
  recenter: () => void;
  flyTo: (lon: number, lat: number) => void;
  setThreeD: (enabled: boolean) => void;
}

interface MapViewProps {
  data: VehicleCollection | undefined;
  theme: Theme;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  stations?: StationCollection;
  zones?: ZoneCollection;
  layers?: MapLayers;
  onSelectPlace?: (place: PlaceSelection | null) => void;
}

function zoneMatch(key: 'color' | 'fill') {
  const pairs = (Object.keys(ZONE_STYLES) as ZoneCategory[]).flatMap((c) => [c, ZONE_STYLES[c][key]]);
  return ['match', ['get', 'category'], ...pairs, key === 'color' ? '#8e8e93' : 0.1];
}

const levelColorExpression = [
  'match',
  ['get', 'level'],
  'critical',
  LEVEL_COLORS.critical,
  'low',
  LEVEL_COLORS.low,
  'ok',
  LEVEL_COLORS.ok,
  LEVEL_COLORS.unknown,
];

const iconExpression = [
  'match',
  ['get', 'level'],
  'critical',
  iconNameFor('critical'),
  'low',
  iconNameFor('low'),
  'ok',
  iconNameFor('ok'),
  iconNameFor('unknown'),
];

// Taille de l'icône selon le zoom (1 = 22 px)
const iconSize = ['interpolate', ['linear'], ['zoom'], 10, 0.38, 13, 0.62, 16, 0.95, 19, 1.35];
// Les véhicules critiques sont dessinés au-dessus des autres
const sortKey = ['match', ['get', 'level'], 'critical', 3, 'low', 2, 1];

/** Enregistre les icônes vélo colorées (perdues à chaque changement de style). */
function addBikeIcons(map: MlMap, theme: Theme) {
  const halo = theme === 'dark' ? 'rgba(15, 20, 25, 0.85)' : 'rgba(255, 255, 255, 0.95)';
  for (const { name, image } of bikeIconImages(halo)) {
    if (!map.hasImage(name)) map.addImage(name, image, { pixelRatio: BIKE_ICON_RATIO });
  }
  const station = stationIconImage(STATION_COLOR, halo);
  if (station && !map.hasImage(STATION_ICON)) map.addImage(STATION_ICON, station, { pixelRatio: BIKE_ICON_RATIO });
}

/** Ajoute (ou rétablit après un changement de style) la source et les couches véhicules. */
export function installLayers(
  map: MlMap,
  data: VehicleCollection,
  theme: Theme,
  threeD: boolean,
  layers: MapLayers = DEFAULT_LAYERS,
  stations?: unknown,
  zones?: unknown,
) {
  if (!map.getSource(SOURCE_ID)) {
    map.addSource(SOURCE_ID, { type: 'geojson', data: data as unknown as GeoJSON.FeatureCollection });
  }
  addBikeIcons(map, theme);
  const accent = theme === 'dark' ? '#ffd60a' : '#111111';
  if (!map.getLayer('vehicles')) {
    map.addLayer({
      id: 'vehicles',
      type: 'symbol',
      source: SOURCE_ID,
      layout: {
        'icon-image': iconExpression as never,
        'icon-size': iconSize as never,
        'icon-allow-overlap': true,
        'icon-ignore-placement': true,
        'symbol-sort-key': sortKey as never,
      },
      paint: {
        'icon-opacity': ['case', ['get', 'stale'], 0.45, 1],
      },
    });
  }
  // Véhicule sélectionné : halo sous l'icône + icône agrandie au-dessus
  if (!map.getLayer('vehicle-selected-halo')) {
    map.addLayer(
      {
        id: 'vehicle-selected-halo',
        type: 'circle',
        source: SOURCE_ID,
        filter: ['==', ['get', 'id'], ''],
        paint: {
          'circle-color': levelColorExpression as never,
          'circle-opacity': 0.25,
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 10, 10, 16, 20],
          'circle-stroke-color': accent,
          'circle-stroke-width': 2.5,
        },
      },
      'vehicles',
    );
  }
  if (!map.getLayer('vehicle-selected')) {
    map.addLayer({
      id: 'vehicle-selected',
      type: 'symbol',
      source: SOURCE_ID,
      filter: ['==', ['get', 'id'], ''],
      layout: {
        'icon-image': iconExpression as never,
        'icon-size': ['interpolate', ['linear'], ['zoom'], 10, 0.8, 16, 1.4] as never,
        'icon-allow-overlap': true,
        'icon-ignore-placement': true,
      },
    });
  }
  installReferenceLayers(map, stations, zones);
  applyLayers(map, layers);
  toggleBuildings(map, threeD, theme);
}

/** Zones réglementées (remplissage + contour) et places de stationnement, sous les véhicules. */
function installReferenceLayers(map: MlMap, stations: unknown, zones: unknown) {
  if (!map.getSource(ZONES_SOURCE)) map.addSource(ZONES_SOURCE, { type: 'geojson', data: asFc(zones) });
  if (!map.getSource(STATIONS_SOURCE)) {
    map.addSource(STATIONS_SOURCE, { type: 'geojson', data: asFc(stations) });
  }
  const below = 'vehicle-selected-halo';
  if (!map.getLayer('zones-fill')) {
    map.addLayer(
      {
        id: 'zones-fill',
        type: 'fill',
        source: ZONES_SOURCE,
        paint: { 'fill-color': zoneMatch('color') as never, 'fill-opacity': zoneMatch('fill') as never },
      },
      below,
    );
  }
  if (!map.getLayer('zones-line')) {
    map.addLayer(
      {
        id: 'zones-line',
        type: 'line',
        source: ZONES_SOURCE,
        paint: {
          'line-color': zoneMatch('color') as never,
          'line-width': ['interpolate', ['linear'], ['zoom'], 11, 0.6, 16, 2] as never,
          'line-opacity': 0.85,
        },
      },
      below,
    );
  }
  // Périmètre « stationnement en station uniquement » : contour pointillé
  if (!map.getLayer('zones-line-dashed')) {
    map.addLayer(
      {
        id: 'zones-line-dashed',
        type: 'line',
        source: ZONES_SOURCE,
        paint: {
          'line-color': ZONE_STYLES.station_only.color,
          'line-width': ['interpolate', ['linear'], ['zoom'], 11, 1.2, 16, 2.5] as never,
          'line-dasharray': [3, 2],
        },
      },
      below,
    );
  }
  if (!map.getLayer('stations')) {
    map.addLayer(
      {
        id: 'stations',
        type: 'symbol',
        source: STATIONS_SOURCE,
        minzoom: 13.5,
        layout: {
          'icon-image': STATION_ICON,
          'icon-size': ['interpolate', ['linear'], ['zoom'], 13.5, 0.4, 16, 0.75, 19, 1.2] as never,
          'icon-allow-overlap': true,
          'icon-ignore-placement': true,
        },
        paint: { 'icon-opacity': 0.9 },
      },
      below,
    );
  }
}

/** Visibilité des calques optionnels et filtre des catégories de zones affichées. */
export function applyLayers(map: MlMap, layers: MapLayers) {
  if (!map.getLayer('stations')) return;
  const categories = visibleZoneCategories(layers);
  const visibility = (on: boolean) => (on ? 'visible' : 'none');
  map.setLayoutProperty('stations', 'visibility', visibility(layers.stations));
  const solid = categories.filter((c) => c !== 'station_only');
  const dashed = categories.filter((c) => c === 'station_only');
  const filters: [string, ZoneCategory[]][] = [
    ['zones-fill', categories],
    ['zones-line', solid],
    ['zones-line-dashed', dashed],
  ];
  for (const [id, shown] of filters) {
    map.setLayoutProperty(id, 'visibility', visibility(shown.length > 0));
    map.setFilter(id, ['in', ['get', 'category'], ['literal', shown]] as never);
  }
}

/** Ordre de priorité au clic : la zone la plus spécifique l'emporte sur le grand périmètre. */
const CLICK_PRIORITY: ZoneCategory[] = ['no_ride', 'slow', 'reduced', 'standard', 'station_only'];
export function pickZone(hits: { properties: unknown }[]): ZoneProps | undefined {
  const zones = hits.map((h) => h.properties as ZoneProps);
  return zones.sort((a, b) => CLICK_PRIORITY.indexOf(a.category) - CLICK_PRIORITY.indexOf(b.category))[0];
}

function selectVehicle(map: MlMap, id: string | null) {
  const filter = ['==', ['get', 'id'], id ?? ''] as never;
  map.setFilter('vehicle-selected', filter);
  map.setFilter('vehicle-selected-halo', filter);
}

function toggleBuildings(map: MlMap, enabled: boolean, theme: Theme) {
  const exists = !!map.getLayer('buildings-3d');
  if (enabled && !exists && map.getSource('openmaptiles')) {
    map.addLayer(
      {
        id: 'buildings-3d',
        type: 'fill-extrusion',
        source: 'openmaptiles',
        'source-layer': 'building',
        minzoom: 13,
        paint: {
          'fill-extrusion-color': theme === 'dark' ? '#2a333c' : '#d9d9de',
          'fill-extrusion-height': ['coalesce', ['get', 'render_height'], 12],
          'fill-extrusion-base': ['coalesce', ['get', 'render_min_height'], 0],
          'fill-extrusion-opacity': 0.75,
        },
      },
      'vehicles',
    );
  } else if (!enabled && exists) {
    map.removeLayer('buildings-3d');
  }
}

export const MapView = forwardRef<MapHandle, MapViewProps>(function MapView(
  { data, theme, selectedId, onSelect, stations, zones, layers = DEFAULT_LAYERS, onSelectPlace },
  ref,
) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MlMap | null>(null);
  const initial = { data: data ?? EMPTY, theme, threeD: false, selectedId, onSelect, stations, zones, layers, onSelectPlace };
  const stateRef = useRef(initial);
  stateRef.current = { ...initial, threeD: stateRef.current.threeD };

  useEffect(() => {
    if (!containerRef.current) return;
    const map = new MlMap({
      container: containerRef.current,
      style: MAP_STYLES[stateRef.current.theme],
      center: PARIS_CENTER,
      zoom: 12.2,
      minZoom: 9,
      maxZoom: 19,
      attributionControl: { compact: true },
    });
    mapRef.current = map;

    map.on('style.load', () => {
      const s = stateRef.current;
      installLayers(map, s.data, s.theme, s.threeD, s.layers, s.stations, s.zones);
      selectVehicle(map, s.selectedId);
    });
    map.on('click', 'vehicles', (event: MapLayerMouseEvent) => {
      const feature = event.features?.[0];
      const id = feature?.properties?.id as string | undefined;
      if (id) stateRef.current.onSelect(id);
    });
    map.on('click', (event: MapMouseEvent) => {
      const s = stateRef.current;
      if (map.queryRenderedFeatures(event.point, { layers: ['vehicles'] }).length) return;
      s.onSelect(null);
      const visible = (id: string) => map.getLayer(id) && map.getLayoutProperty(id, 'visibility') !== 'none';
      const [station] = visible('stations') ? map.queryRenderedFeatures(event.point, { layers: ['stations'] }) : [];
      if (station) {
        const [lon, lat] = (station.geometry as GeoJSON.Point).coordinates;
        s.onSelectPlace?.({ kind: 'station', station: station.properties as StationProps, lon, lat });
        return;
      }
      const zone = visible('zones-fill')
        ? pickZone(map.queryRenderedFeatures(event.point, { layers: ['zones-fill'] }))
        : undefined;
      s.onSelectPlace?.(zone ? { kind: 'zone', zone } : null);
    });
    for (const layer of ['vehicles', 'stations']) {
      map.on('mouseenter', layer, () => {
        map.getCanvas().style.cursor = 'pointer';
      });
      map.on('mouseleave', layer, () => {
        map.getCanvas().style.cursor = '';
      });
    }
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const source = mapRef.current?.getSource(SOURCE_ID) as GeoJSONSource | undefined;
    source?.setData((data ?? EMPTY) as unknown as GeoJSON.FeatureCollection);
  }, [data]);

  useEffect(() => {
    const source = mapRef.current?.getSource(STATIONS_SOURCE) as GeoJSONSource | undefined;
    source?.setData(asFc(stations));
  }, [stations]);

  useEffect(() => {
    const source = mapRef.current?.getSource(ZONES_SOURCE) as GeoJSONSource | undefined;
    source?.setData(asFc(zones));
  }, [zones]);

  useEffect(() => {
    if (mapRef.current) applyLayers(mapRef.current, layers);
  }, [layers]);

  useEffect(() => {
    mapRef.current?.setStyle(MAP_STYLES[theme]);
  }, [theme]);

  useEffect(() => {
    const map = mapRef.current;
    if (map?.getLayer('vehicle-selected')) selectVehicle(map, selectedId);
  }, [selectedId]);

  useImperativeHandle(ref, () => ({
    zoomIn: () => mapRef.current?.zoomIn(),
    zoomOut: () => mapRef.current?.zoomOut(),
    recenter: () => mapRef.current?.flyTo({ center: PARIS_CENTER, zoom: 12.2, pitch: 0, bearing: 0 }),
    flyTo: (lon, lat) => mapRef.current?.flyTo({ center: [lon, lat], zoom: Math.max(mapRef.current.getZoom(), 15.5) }),
    setThreeD: (enabled) => {
      const map = mapRef.current;
      if (!map) return;
      stateRef.current.threeD = enabled;
      map.easeTo({ pitch: enabled ? 55 : 0, bearing: enabled ? -17 : 0, duration: 900 });
      toggleBuildings(map, enabled, stateRef.current.theme);
    },
  }));

  return <div ref={containerRef} className="map" data-testid="map" aria-label="Carte des véhicules à Paris" />;
});
