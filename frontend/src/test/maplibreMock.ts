/** Double de test de maplibre-gl (WebGL indisponible dans jsdom). */
type Handler = (event?: unknown) => void;

export const mapInstances: FakeMap[] = [];

export class FakeMap {
  handlers: Record<string, Handler[]> = {};
  sources: Record<string, { data: unknown; setData: (d: unknown) => void }> = {};
  layers: Record<string, unknown> = {};
  filters: Record<string, unknown> = {};
  layout: Record<string, Record<string, unknown>> = {};
  /** Résultats de queryRenderedFeatures par couche (à défaut `rendered` pour « vehicles »). */
  renderedByLayer: Record<string, unknown[]> = {};
  images: Record<string, unknown> = {};
  style: string;
  canvas = { style: { cursor: '' } };
  calls: string[] = [];
  rendered: unknown[] = [];

  constructor(options: { style: string }) {
    this.style = options.style;
    this.sources.openmaptiles = { data: null, setData: () => {} };
    mapInstances.push(this);
  }
  on(event: string, layerOrHandler: string | Handler, maybeHandler?: Handler) {
    const key = typeof layerOrHandler === 'string' ? `${event}:${layerOrHandler}` : event;
    const handler = (typeof layerOrHandler === 'string' ? maybeHandler : layerOrHandler) as Handler;
    (this.handlers[key] ??= []).push(handler);
    return this;
  }
  emit(key: string, event?: unknown) {
    (this.handlers[key] ?? []).forEach((h) => h(event));
  }
  getSource(id: string) {
    return this.sources[id];
  }
  addSource(id: string, spec: { data: unknown }) {
    const source = { data: spec.data, setData: (d: unknown) => (source.data = d) };
    this.sources[id] = source;
  }
  getLayer(id: string) {
    return this.layers[id];
  }
  addLayer(spec: { id: string }) {
    this.layers[spec.id] = spec;
  }
  removeLayer(id: string) {
    delete this.layers[id];
  }
  hasImage(name: string) {
    return name in this.images;
  }
  addImage(name: string, image: unknown) {
    this.images[name] = image;
  }
  setFilter(id: string, filter: unknown) {
    this.filters[id] = filter;
  }
  setLayoutProperty(id: string, name: string, value: unknown) {
    (this.layout[id] ??= {})[name] = value;
  }
  getLayoutProperty(id: string, name: string) {
    return this.layout[id]?.[name];
  }
  setStyle(style: string) {
    this.style = style;
    this.layers = {};
    this.layout = {};
    this.images = {};
    this.sources = { openmaptiles: this.sources.openmaptiles };
    this.emit('style.load');
  }
  queryRenderedFeatures(_point?: unknown, options?: { layers?: string[] }) {
    const layers = options?.layers ?? ['vehicles'];
    return layers.flatMap((l) => this.renderedByLayer[l] ?? (l === 'vehicles' ? this.rendered : []));
  }
  getCanvas() {
    return this.canvas;
  }
  getZoom() {
    return 12;
  }
  zoomIn() {
    this.calls.push('zoomIn');
  }
  zoomOut() {
    this.calls.push('zoomOut');
  }
  flyTo(options: unknown) {
    this.calls.push(`flyTo:${JSON.stringify(options)}`);
  }
  easeTo(options: { pitch: number }) {
    this.calls.push(`easeTo:${options.pitch}`);
  }
  remove() {
    this.calls.push('remove');
  }
}

export const workerUrls: string[] = [];
export const maplibreModule = { Map: FakeMap, setWorkerUrl: (url: string) => workerUrls.push(url) };
