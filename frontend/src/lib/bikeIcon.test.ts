import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  BIKE_ICON_PREFIX,
  StationIcon,
  bikeIconGeometry,
  bikeIconImages,
  drawBikeIcon,
  iconGeometry,
  iconNameFor,
  stationIconImage,
} from './bikeIcon';

describe('bikeIcon', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('extracts the pedal bike path from react-icons', () => {
    const { viewBox, paths } = bikeIconGeometry();
    expect(viewBox).toBe(24);
    expect(paths).toHaveLength(1); // le rectangle « fill=none » est ignoré
    expect(paths[0]).toMatch(/^m18\.18/);
    expect(bikeIconGeometry()).toBe(bikeIconGeometry()); // mis en cache
  });

  it('extracts the lightning icon used for parking stations', () => {
    const { viewBox, paths } = iconGeometry(StationIcon);
    expect(viewBox).toBe(16);
    expect(paths.length).toBeGreaterThan(0);
    expect(stationIconImage('#0a84ff', '#000')).toBeNull(); // jsdom : pas de Path2D
  });

  it('names one icon per battery level', () => {
    expect(iconNameFor('critical')).toBe(`${BIKE_ICON_PREFIX}critical`);
  });

  it('returns nothing when the canvas API is unavailable (jsdom)', () => {
    expect(drawBikeIcon('#ff3b30', '#000')).toBeNull();
    expect(bikeIconImages('#000')).toEqual([]);
  });

  it('paints the icon with the level color and a halo', () => {
    const ctx = {
      translate: vi.fn(),
      scale: vi.fn(),
      stroke: vi.fn(),
      fill: vi.fn(),
      getImageData: vi.fn((_x: number, _y: number, w: number, h: number) => ({ width: w, height: h })),
      lineJoin: '',
      lineWidth: 0,
      strokeStyle: '',
      fillStyle: '',
    };
    vi.stubGlobal('Path2D', class { constructor(public d: string) {} });
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(ctx as never);

    const image = drawBikeIcon('#30d158', '#111', 40);
    expect(image).toEqual({ width: 40, height: 40 });
    expect(ctx.fillStyle).toBe('#30d158');
    expect(ctx.strokeStyle).toBe('#111');
    expect(ctx.fill).toHaveBeenCalledTimes(1);

    ctx.lineWidth = 0;
    expect(stationIconImage('#0a84ff', '#111')).toEqual({ width: 44, height: 44 });
    expect(ctx.lineWidth).toBeCloseTo(1.6); // liseré proportionnel au viewBox 16

    const images = bikeIconImages('#111');
    expect(images.map((i) => i.name)).toEqual(['bike-critical', 'bike-low', 'bike-ok', 'bike-unknown']);
  });

  it('returns null when no 2D context can be created', () => {
    vi.stubGlobal('Path2D', class {});
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);
    expect(drawBikeIcon('#fff', '#000')).toBeNull();
  });
});
