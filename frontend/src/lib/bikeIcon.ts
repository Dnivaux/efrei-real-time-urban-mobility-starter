import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { BsFillLightningChargeFill } from 'react-icons/bs';
import type { IconType } from 'react-icons';
import { MdOutlinePedalBike } from 'react-icons/md';
import type { BatteryLevel } from '../types';
import { LEVEL_COLORS } from './battery';

/**
 * Icône vélo (react-icons « MdOutlinePedalBike ») convertie en images pour MapLibre.
 * MapLibre dessine des milliers de points en WebGL : il n'affiche pas de composants React,
 * mais des images enregistrées via `map.addImage`. On extrait donc le tracé SVG de l'icône
 * et on le peint dans un canvas, une image par niveau de batterie.
 */
export const BIKE_ICON_PREFIX = 'bike-';
export const BIKE_ICON_SIZE = 22; // taille logique (px) à icon-size = 1
export const BIKE_ICON_RATIO = 2; // rendu net sur écrans haute densité

export interface IconGeometry {
  viewBox: number;
  paths: string[];
}

const geometries = new Map<IconType, IconGeometry>();

/** Extrait le viewBox et les tracés utiles (hors rectangle « fill=none ») d'une icône react-icons. */
export function iconGeometry(icon: IconType): IconGeometry {
  const known = geometries.get(icon);
  if (known) return known;
  const svg = renderToStaticMarkup(createElement(icon));
  const viewBox = Number(/viewBox="0 0 (\d+(?:\.\d+)?)/.exec(svg)?.[1] ?? 24);
  const paths = [...svg.matchAll(/<path([^>]*)>/g)]
    .filter((m) => !m[1].includes('fill="none"'))
    .map((m) => /\sd="([^"]+)"/.exec(m[1])?.[1])
    .filter((d): d is string => !!d);
  const geometry = { viewBox, paths };
  geometries.set(icon, geometry);
  return geometry;
}

export const bikeIconGeometry = () => iconGeometry(MdOutlinePedalBike);

/** Peint une icône dans `color` avec un liseré `halo` pour rester lisible sur le fond de carte. */
export function drawIcon(
  icon: IconType,
  color: string,
  halo: string,
  size = BIKE_ICON_SIZE * BIKE_ICON_RATIO,
): ImageData | null {
  if (typeof document === 'undefined' || typeof Path2D === 'undefined') return null;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');
  if (!ctx) return null;
  const { viewBox, paths } = iconGeometry(icon);
  const padding = size * 0.08;
  const scale = (size - 2 * padding) / viewBox;
  ctx.translate(padding, padding);
  ctx.scale(scale, scale);
  ctx.lineJoin = 'round';
  ctx.lineWidth = 2.4 * (viewBox / 24); // liseré d'épaisseur constante quel que soit le viewBox
  ctx.strokeStyle = halo;
  ctx.fillStyle = color;
  for (const d of paths) {
    const path = new Path2D(d);
    ctx.stroke(path);
    ctx.fill(path);
  }
  return ctx.getImageData(0, 0, size, size);
}

export const drawBikeIcon = (color: string, halo: string, size?: number) =>
  drawIcon(MdOutlinePedalBike, color, halo, size);

/** Places de stationnement Dott : éclair (react-icons « BsFillLightningChargeFill »). */
export const STATION_ICON = 'station-charge';
export const StationIcon = BsFillLightningChargeFill;

export function stationIconImage(color: string, halo: string): ImageData | null {
  return drawIcon(StationIcon, color, halo);
}

export const iconNameFor = (level: BatteryLevel) => `${BIKE_ICON_PREFIX}${level}`;

/** Images à enregistrer dans la carte : une par niveau (rouge, orange, vert, gris). */
export function bikeIconImages(halo: string): { name: string; image: ImageData }[] {
  return (Object.keys(LEVEL_COLORS) as BatteryLevel[]).flatMap((level) => {
    const image = drawBikeIcon(LEVEL_COLORS[level], halo);
    return image ? [{ name: iconNameFor(level), image }] : [];
  });
}
