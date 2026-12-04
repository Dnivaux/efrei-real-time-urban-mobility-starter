import { formatTemp } from '../lib/format';
import type { Weather } from '../types';
import { Icon } from './Icon';

export function WeatherChip({ weather }: { weather: Weather | undefined }) {
  if (!weather) return null;
  return (
    <div className="panel chip-panel weather" title="Météo à Paris (Open-Meteo)">
      <span className="weather__temp">{formatTemp(weather.temperature_c)}</span>
      <span className="weather__item">
        <Icon name="wind" size={14} />
        {weather.wind_speed_kmh === null ? '—' : `${Math.round(weather.wind_speed_kmh)} km/h`}
      </span>
      <span className="weather__item">
        <Icon name="drop" size={14} />
        {weather.precipitation_mm === null ? '—' : `${weather.precipitation_mm} mm`}
      </span>
      <span className="weather__item muted">{weather.humidity_pct ?? '—'} % HR</span>
    </div>
  );
}
