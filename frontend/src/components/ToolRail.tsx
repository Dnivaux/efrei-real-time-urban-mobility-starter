import type { Theme } from '../hooks/useTheme';
import { Icon, type IconName } from './Icon';

interface ToolRailProps {
  theme: Theme;
  onToggleTheme: () => void;
  autoRefresh: boolean;
  onToggleAutoRefresh: () => void;
  onRefresh: () => void;
  refreshing: boolean;
  threeD: boolean;
  onToggleThreeD: () => void;
  onZoomIn: () => void;
  onZoomOut: () => void;
  onRecenter: () => void;
  layersOpen: boolean;
  onToggleLayers: () => void;
  shifted: boolean;
}

interface Tool {
  icon: IconName | '3D';
  label: string;
  onClick: () => void;
  active?: boolean;
  spinning?: boolean;
}

export function ToolRail(props: ToolRailProps) {
  const tools: Tool[] = [
    {
      icon: props.theme === 'dark' ? 'sun' : 'moon',
      label: props.theme === 'dark' ? 'Passer en thème clair' : 'Passer en thème sombre',
      onClick: props.onToggleTheme,
    },
    {
      icon: 'refresh',
      label: 'Actualiser maintenant',
      onClick: props.onRefresh,
      spinning: props.refreshing,
    },
    {
      icon: props.autoRefresh ? 'pause' : 'play',
      label: props.autoRefresh ? 'Suspendre l’actualisation automatique' : 'Reprendre l’actualisation automatique',
      onClick: props.onToggleAutoRefresh,
      active: props.autoRefresh,
    },
    { icon: 'layers', label: 'Calques : stationnement et zones', onClick: props.onToggleLayers, active: props.layersOpen },
    { icon: '3D', label: 'Vue 3D', onClick: props.onToggleThreeD, active: props.threeD },
    { icon: 'target', label: 'Recentrer sur Paris', onClick: props.onRecenter },
    { icon: 'plus', label: 'Zoomer', onClick: props.onZoomIn },
    { icon: 'minus', label: 'Dézoomer', onClick: props.onZoomOut },
  ];
  return (
    <nav className={`panel rail ${props.shifted ? 'rail--shifted' : ''}`} aria-label="Outils de la carte">
      {tools.map((tool) => (
        <button
          key={tool.label}
          type="button"
          className={`rail__btn ${tool.active ? 'is-active' : ''} ${tool.spinning ? 'is-spinning' : ''}`}
          onClick={tool.onClick}
          title={tool.label}
          aria-label={tool.label}
          aria-pressed={tool.active}
        >
          {tool.icon === '3D' ? <span className="rail__text">3D</span> : <Icon name={tool.icon} />}
        </button>
      ))}
    </nav>
  );
}
