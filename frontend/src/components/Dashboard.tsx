import { useState } from 'react';
import type { DashboardData } from '../hooks/useDashboardData';
import type { Period, Vehicle } from '../types';
import { CriticalList } from './CriticalList';
import { Icon } from './Icon';
import { KpiGrid } from './KpiGrid';
import { LevelChart, StatusChart } from './charts/BreakdownCharts';
import { BatteryDistributionChart, RangeDistributionChart } from './charts/DistributionCharts';
import { BatteryTrendChart, CriticalTrendChart, WeatherTrendChart } from './charts/TrendCharts';

interface DashboardProps {
  data: DashboardData;
  period: Period;
  onClose: () => void;
  onSelectVehicle: (vehicle: Vehicle) => void;
}

type Tab = 'overview' | 'critical';

export function Dashboard({ data, period, onClose, onSelectVehicle }: DashboardProps) {
  const [tab, setTab] = useState<Tab>('overview');
  const criticalCount = data.kpis.data?.critical_vehicles;

  return (
    <aside className="panel drawer" aria-label="Tableau de bord">
      <header className="drawer__header">
        <div className="tabs" role="tablist">
          <button type="button" role="tab" aria-selected={tab === 'overview'} onClick={() => setTab('overview')}>
            Vue d’ensemble
          </button>
          <button type="button" role="tab" aria-selected={tab === 'critical'} onClick={() => setTab('critical')}>
            Critiques{criticalCount !== undefined && <span className="tab-badge">{criticalCount}</span>}
          </button>
        </div>
        <button type="button" className="icon-btn" onClick={onClose} aria-label="Fermer le tableau de bord">
          <Icon name="close" />
        </button>
      </header>

      <div className="drawer__body">
        {tab === 'overview' ? (
          <>
            <KpiGrid kpis={data.kpis.data} />
            <BatteryDistributionChart data={data.battery.data} error={data.battery.error} />
            <RangeDistributionChart data={data.range.data} error={data.range.error} />
            <div className="chart-row">
              <StatusChart items={data.status.data} error={data.status.error} />
              <LevelChart items={data.levels.data} error={data.levels.error} />
            </div>
            <BatteryTrendChart history={data.history.data} period={period} error={data.history.error} />
            <CriticalTrendChart history={data.history.data} period={period} error={data.history.error} />
            <WeatherTrendChart history={data.history.data} period={period} error={data.history.error} />
          </>
        ) : (
          <CriticalList page={data.critical.data} error={data.critical.error} onSelect={onSelectVehicle} />
        )}
      </div>
    </aside>
  );
}
