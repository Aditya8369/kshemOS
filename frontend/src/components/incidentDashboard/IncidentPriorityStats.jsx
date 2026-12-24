import { AlertOctagon, AlertTriangle, Info, CircleAlert } from 'lucide-react';
import { calculatePriorityStats } from '../../incidentPriorityStats';

const PRIORITY_STYLES = [
  {
    key: 'critical',
    label: 'Critical',
    icon: AlertOctagon,
    style: 'border-rose-500/40 bg-rose-500/10 text-rose-300',
  },
  {
    key: 'high',
    label: 'High',
    icon: AlertTriangle,
    style: 'border-orange-500/40 bg-orange-500/10 text-orange-300',
  },
  {
    key: 'medium',
    label: 'Medium',
    icon: CircleAlert,
    style: 'border-amber-500/40 bg-amber-500/10 text-amber-300',
  },
  {
    key: 'low',
    label: 'Low',
    icon: Info,
    style: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300',
  },
];

export default function IncidentPriorityStats({ incidents = [] }) {
  const stats = calculatePriorityStats(incidents);

  return (
    <section
      aria-label="Incident priority statistics"
      className="grid grid-cols-2 lg:grid-cols-4 gap-3"
    >
      {PRIORITY_STYLES.map(({ key, label, icon: Icon, style }) => (
        <div
          key={key}
          className={`rounded-xl border p-4 ${style}`}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold uppercase tracking-wider">
              {label}
            </span>
            <Icon size={18} aria-hidden="true" />
          </div>
          <p className="mt-3 text-3xl font-bold" aria-live="polite">
            {stats[key]}
          </p>
          <p className="mt-1 text-xs opacity-75">
            {stats[key] === 1 ? 'Incident' : 'Incidents'}
          </p>
        </div>
      ))}
    </section>
  );
}
