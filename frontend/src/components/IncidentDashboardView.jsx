import DetectionPerformancePanel from './DetectionPerformancePanel';
import { useEffect, useMemo, useRef, useState } from 'react';
import { checkApiHealth } from '../utils/apiHealth';
import { appendLocalAuditEvent } from '../auditVerifier';

import { Clock, Inbox, Radio, WifiOff, ShieldAlert, Users, Network, ArrowRightLeft, Mail, X, Filter, RotateCcw, Download } from 'lucide-react';
import MutualAidRebalanceView from './jurisdiction/MutualAidRebalanceView';
import IncidentNotificationConsole from './incidentDashboard/IncidentNotificationConsole';
import {
  getSavedIncidentFilters,
  saveIncidentFilter,
  updateIncidentFilter,
  deleteIncidentFilter,
} from '../savedIncidentFilters';


import {
  getSyncQueue,
  setRegionStaffing,
  updateIncident,
} from '../api';

import {
  CASE_CAPACITY_PER_OFFICER,
  SEVERITY_WEIGHT,
  filterIncidents,
  getDashboardSnapshot,
  incidentsToCsv,
} from '../incidentDashboard';

import { formatClock } from './incidentDashboard/display';
import { Panel, StatTile } from './incidentDashboard/ui';
import SeverityRegionTable from './incidentDashboard/SeverityRegionTable';
import EscalationList from './incidentDashboard/EscalationList';
import CoverageTable from './incidentDashboard/CoverageTable';
import IncidentDetail from './incidentDashboard/IncidentDetail';
import useIncidentFeed, { POLL_MS } from './incidentDashboard/useIncidentFeed';
import { FilterChips, IncidentList } from './incidentDashboard/CaseList';
import SyncStatusBanner from './incidentDashboard/SyncStatusBanner';
import SecurityCampaignPanel from './incidentDashboard/SecurityCampaignPanel';
import SyncQueueDrawer from './incidentDashboard/SyncQueueDrawer';
import ConflictResolutionModal from './incidentDashboard/ConflictResolutionModal';

const NO_FILTERS = {
  region: null,
  severity: null,
  status: null,
  category: null,
  department: null,
  dateFrom: '',
  dateTo: '',
  escalatingOnly: false,
  unassignedOnly: false,
  query: '',
  sortBy: 'priority',
};

const DASHBOARD_WIDGETS = [
  { id: 'security', label: 'Security campaigns' },
  { id: 'sync', label: 'Sync status' },
  { id: 'staffing', label: 'Staffing coverage' },
];
const DEFAULT_WIDGET_LAYOUT = {
  security: true,
  sync: true,
  staffing: true,
};
const WIDGET_LAYOUT_KEY = 'kshemOS_dashboard_widgets_v1';

const FILTER_STRING_KEYS = [
  'region',
  'severity',
  'status',
  'category',
  'department',
  'dateFrom',
  'dateTo',
  'query',
  'sortBy',
];

const FILTER_BOOL_KEYS = ['escalatingOnly', 'unassignedOnly'];

function readFiltersFromUrl() {
  if (typeof window === 'undefined') return NO_FILTERS;
  const params = new URLSearchParams(window.location.search);
  const restored = { ...NO_FILTERS };

  FILTER_STRING_KEYS.forEach((key) => {
    if (params.has(key)) restored[key] = params.get(key);
  });

  FILTER_BOOL_KEYS.forEach((key) => {
    if (params.has(key)) restored[key] = params.get(key) === 'true';
  });

  return restored;
}

function FeedStatus({ source, now, error }) {
  const live = source === 'backend';
  const [apiHealth, setApiHealth] = useState('checking');

  useEffect(() => {
    let active = true;

    const checkHealth = async () => {
      const baseUrl = import.meta.env.VITE_API_URL || '';
      const healthy = await checkApiHealth(baseUrl);

      if (active) {
        setApiHealth(healthy ? 'connected' : 'unavailable');
      }
    };

    checkHealth();
    const interval = setInterval(checkHealth, 30000);

    return () => {
      active = false;
      clearInterval(interval);
    };
  }, []);

  return (
    <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--mist)]">
      <span className="inline-flex items-center gap-1">
        <Clock size={12} aria-hidden="true" />
        Updated {formatClock(now)} · refreshes every {POLL_MS / 1000}s
      </span>

      <span
        role="status"
        aria-live="polite"
        className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono uppercase tracking-wide ${
          apiHealth === 'connected'
            ? 'border-[var(--safe)] text-[var(--safe)]'
            : 'border-[var(--caution)] text-[var(--caution)]'
        }`}
      >
        <span
          aria-hidden="true"
          className={`h-1.5 w-1.5 rounded-full ${
            apiHealth === 'connected' ? 'bg-[var(--safe)]' : 'bg-[var(--caution)]'
          }`}
        />
        API {apiHealth}
      </span>

      {error ? (
        <span className="text-[var(--alert)]">Feed warning: {error}</span>
      ) : (
        <span
          className={`inline-flex items-center gap-1 font-mono uppercase tracking-wide border rounded-full px-2 py-0.5 ${
            live
              ? 'border-[var(--safe)] text-[var(--safe)]'
              : 'border-[var(--caution)] text-[var(--caution)]'
          }`}
          title={
            live
              ? 'Incidents come from the KshemOS backend and are synchronized with all field units.'
              : 'Field offline mode: Incidents are cached locally in this browser. Queued changes will sync once connection restores.'
          }
        >
          {live ? <Radio size={12} aria-hidden="true" /> : <WifiOff size={12} aria-hidden="true" />}
          {live ? 'Live · HQ Synced Feed' : 'Field Mode · Local Cache Active'}
        </span>
      )}
    </div>
  );
}

function buildDepartmentAnalytics(incidents, fromDate, toDate) {
  const start = fromDate ? new Date(`${fromDate}T00:00:00`).getTime() : -Infinity;
  const end = toDate ? new Date(`${toDate}T23:59:59.999`).getTime() : Infinity;

  const filtered = incidents.filter((incident) => {
    const opened = Number(incident.opened_at);
    return Number.isFinite(opened) && opened >= start && opened <= end;
  });

  const groups = new Map();

  for (const incident of filtered) {
    const department = incident.department?.trim() || 'Unassigned';

    if (!groups.has(department)) {
      groups.set(department, {
        department,
        total: 0,
        assigned: 0,
        resolved: 0,
        pending: 0,
        resolutionTime: 0,
        resolutionCount: 0,
      });
    }

    const row = groups.get(department);
    row.total += 1;
    if (incident.assigned_to) row.assigned += 1;

    if (incident.status === 'resolved' || incident.resolved_at != null) {
      row.resolved += 1;
      const duration = Number(incident.resolved_at) - Number(incident.opened_at);
      if (Number.isFinite(duration) && duration >= 0) {
        row.resolutionTime += duration;
        row.resolutionCount += 1;
      }
    } else {
      row.pending += 1;
    }
  }


  return [...groups.values()].map((row) => ({
    ...row,
    averageResolutionHours: row.resolutionCount
      ? (row.resolutionTime / row.resolutionCount / 3600000).toFixed(1)
      : '—',
  }));
}

export default function IncidentDashboardView({ analystToken = '', externalFeed = null }) {
  const ownFeed = useIncidentFeed({ enabled: !externalFeed });
  const feed = externalFeed?.feed ?? ownFeed.feed;
  const error = externalFeed?.error ?? ownFeed.error;
  const now = externalFeed?.now ?? ownFeed.now;
  const refresh = externalFeed?.refresh ?? ownFeed.refresh;
  const source = externalFeed?.source ?? ownFeed.source;

  const [savedFilters, setSavedFilters] = useState([]);
  const [selectedSavedFilterId, setSelectedSavedFilterId] = useState('');
  const [savedFilterName, setSavedFilterName] = useState('');
  const [savedFilterError, setSavedFilterError] = useState('');

  const [filters, setFilters] = useState(readFiltersFromUrl);
  const [analyticsFrom, setAnalyticsFrom] = useState('');
  const [analyticsTo, setAnalyticsTo] = useState('');


  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    [...FILTER_STRING_KEYS, ...FILTER_BOOL_KEYS].forEach((key) => {
      params.delete(key);
      const value = filters[key];
      if (value !== null && value !== undefined && value !== '' && value !== false) {
        params.set(key, String(value));
      }
    });
    const queryString = params.toString();
    const nextUrl = `${window.location.pathname}${queryString ? `?${queryString}` : ''}${window.location.hash}`;
    window.history.replaceState({}, '', nextUrl);
  }, [filters]);

  useEffect(() => {
    const restoreFromUrl = () => setFilters(readFiltersFromUrl());
    window.addEventListener('popstate', restoreFromUrl);
    return () => window.removeEventListener('popstate', restoreFromUrl);
  }, []);

  const [selectedId, setSelectedId] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [outboxOpen, setOutboxOpen] = useState(false);
  const [activeConflict, setActiveConflict] = useState(null);
  const [mutualAidModalOpen, setMutualAidModalOpen] = useState(false);
  const [notificationConsoleOpen, setNotificationConsoleOpen] = useState(false);
  const [jointTaskforceMode, setJointTaskforceMode] = useState(false);
  const [bulkTag, setBulkTag] = useState('');
  const [bulkBusy, setBulkBusy] = useState(false);
  const [bulkSelectedIds, setBulkSelectedIds] = useState([]);
  const [bulkMessage, setBulkMessage] = useState('');

  const [widgetLayout, setWidgetLayout] = useState(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(WIDGET_LAYOUT_KEY) || '{}');
      return { ...DEFAULT_WIDGET_LAYOUT, ...saved };
    } catch {
      return DEFAULT_WIDGET_LAYOUT;
    }
  });

  useEffect(() => {
    setSavedFilters(getSavedIncidentFilters(analystToken));
    setSelectedSavedFilterId('');
    setSavedFilterName('');
    setSavedFilterError('');
  }, [analystToken]);

  useEffect(() => {
    localStorage.setItem(WIDGET_LAYOUT_KEY, JSON.stringify(widgetLayout));
  }, [widgetLayout]);


  const restoreWidgetLayout = () => setWidgetLayout(DEFAULT_WIDGET_LAYOUT);

  const casesRef = useRef(null);

  const rawIncidents = useMemo(() => feed?.incidents ?? [], [feed]);
  const incidents = useMemo(() => {
    if (jointTaskforceMode) {
      return rawIncidents.filter((i) => i.region === 'Central Zone' || i.region === 'South Zone');
    }
    return rawIncidents;
  }, [rawIncidents, jointTaskforceMode]);

  const departmentAnalytics = useMemo(
    () => buildDepartmentAnalytics(incidents, analyticsFrom, analyticsTo),
    [incidents, analyticsFrom, analyticsTo]
  );

  const staffing = useMemo(() => feed?.staffing ?? [], [feed]);
  const snapshot = useMemo(() => getDashboardSnapshot(incidents, staffing, now), [incidents, staffing, now]);
  const visible = useMemo(() => filterIncidents(incidents, filters, now), [incidents, filters, now]);
  const selected = incidents.find((i) => i.id === selectedId) || null;
  const { headline } = snapshot;

  if (!feed) {
    return (
      <p className="text-sm text-[var(--mist)] py-10 text-center">
        {error ? `Could not load incidents: ${error}` : 'Connecting to the incident feed…'}
      </p>
    );
  }

  function handleExportCsv() {
    const csv = incidentsToCsv(visible);
    const blob = new Blob(['\uFEFF', csv], {
      type: 'text/csv;charset=utf-8;',
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');

    link.href = url;
    link.download = `incidents-${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function handleUpdate(id, changes, baseIncident = null) {
    try {
      const res = await updateIncident(id, changes, source, baseIncident);
      if (res?._syncStatus === 'conflict') {
        const queue = getSyncQueue();
        const conflictItem = queue.find((q) => q.incidentId === id && q.status === 'conflict');
        if (conflictItem) {
          setActiveConflict(conflictItem);
        }
      }
    } finally {
      await refresh();
    }
  }

  async function handleBulkTag(operation) {
    const tag = bulkTag.trim().slice(0, 32);
    if (!tag || bulkSelectedIds.length === 0) {
      setBulkMessage('Enter a tag and select at least one incident.');
      return;
    }
    setBulkBusy(true);
    setBulkMessage('');
    try {
      for (const id of bulkSelectedIds) {
        const incident = incidents.find((item) => item.id === id);
        if (!incident) continue;
        const currentTags = Array.isArray(incident.tags) ? incident.tags : [];
        const nextTags = operation === 'add'
          ? [...new Set([...currentTags, tag])]
          : currentTags.filter((item) => item !== tag);
        await handleUpdate(id, { tags: nextTags }, incident);
      }
      setBulkMessage(operation === 'add' ? 'Tag added to selected incidents.' : 'Tag removed from selected incidents.');
      setBulkSelectedIds([]);
    } catch (error) {
      setBulkMessage(error?.message || 'Bulk tagging failed.');
    } finally {
      setBulkBusy(false);
    }
  }

  async function handleStaffing(region, officersOnDuty) {
    setActionError(null);
    try {
      await setRegionStaffing(region, Math.max(0, officersOnDuty), source);
      await refresh();
    } catch (e) {
      setActionError(e.message);
    }
  }

  function drillDown(next) {
    setFilters({ ...NO_FILTERS, ...next });
    setSelectedId(null);
    casesRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function openCase(id) {
    setSelectedId(id);
    casesRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function toggleFilter(key) {
    setFilters((f) => {
      if (typeof f[key] === 'boolean') {
        return { ...f, [key]: !f[key] };
      }
      if (key === 'query' || key === 'dateFrom' || key === 'dateTo') {
        return { ...f, [key]: '' };
      }
      return { ...f, [key]: null };
    });
  }

  function handleFilterChange(key, value) {
    setFilters((f) => ({ ...f, [key]: value }));
  }

  function handleResetFilters() {
    setFilters(NO_FILTERS);
    setSelectedId(null);
  }


  function handleSaveIncidentFilter() {
    try {
      const saved = saveIncidentFilter(analystToken, savedFilterName, filters);
      setSavedFilters((current) => [...current, saved]);
      setSelectedSavedFilterId(saved.id);
      setSavedFilterName(saved.name);
      setSavedFilterError('');
    } catch (error) {
      setSavedFilterError(error.message);
    }
  }

  function handleApplyIncidentFilter() {
    const saved = savedFilters.find((item) => item.id === selectedSavedFilterId);
    if (!saved) return;
    setFilters({ ...NO_FILTERS, ...saved.filters });
    setSelectedId(null);
    setSavedFilterName(saved.name);
    setSavedFilterError('');
  }

  function handleUpdateIncidentFilter() {
    try {
      const updated = updateIncidentFilter(
        analystToken,
        selectedSavedFilterId,
        savedFilterName,
        filters
      );
      setSavedFilters((current) =>
        current.map((item) => item.id === updated.id ? updated : item)
      );
      setSavedFilterError('');
    } catch (error) {
      setSavedFilterError(error.message);
    }
  }

  function handleDeleteIncidentFilter() {
    if (!selectedSavedFilterId) return;
    try {
      const next = deleteIncidentFilter(analystToken, selectedSavedFilterId);
      setSavedFilters(next);
      setSelectedSavedFilterId('');
      setSavedFilterName('');
      setSavedFilterError('');
    } catch (error) {
      setSavedFilterError(error.message);
    }
  }

  const hasActiveFilters = Boolean(
    filters.region ||
      filters.severity ||
      filters.status ||
      filters.category ||
      filters.department ||
      filters.dateFrom ||
      filters.dateTo ||
      filters.escalatingOnly ||
      filters.unassignedOnly ||
      (filters.query && filters.query.trim())
  );

  function handleOpenConflict(incidentOrItem) {
    const queue = getSyncQueue();
    const item =
      queue.find((q) => q.queueId === incidentOrItem.queueId || q.incidentId === incidentOrItem.id) ||
      incidentOrItem;
    setActiveConflict(item);
  }

  return (
    <div className="space-y-5">
      <FeedStatus source={source} now={now} error={error} />

      <section className="rounded-xl border border-[var(--navy-line)] bg-[var(--navy)]/40 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-bold text-white">Department Resolution Analytics</h2>
            <p className="text-xs text-[var(--mist)]">Incident workload and resolution performance</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <label className="text-xs text-[var(--mist)]">
              From
              <input
                aria-label="Analytics start date"
                type="date"
                value={analyticsFrom}
                onChange={(event) => setAnalyticsFrom(event.target.value)}
                className="ml-2 rounded border border-[var(--navy-line)] bg-black/30 p-1 text-white"
              />
            </label>
            <label className="text-xs text-[var(--mist)]">
              To
              <input
                aria-label="Analytics end date"
                type="date"
                value={analyticsTo}
                onChange={(event) => setAnalyticsTo(event.target.value)}
                className="ml-2 rounded border border-[var(--navy-line)] bg-black/30 p-1 text-white"
              />
            </label>
          </div>
        </div>
        {analyticsFrom && analyticsTo && analyticsFrom > analyticsTo ? (
          <p role="alert" className="text-xs text-[var(--alert)]">Start date must be before end date.</p>
        ) : departmentAnalytics.length === 0 ? (
          <p className="text-xs text-[var(--mist)]">No incidents found for this date range.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-[var(--mist)]">
                <tr>
                  <th className="p-2">Department</th>
                  <th className="p-2">Total</th>
                  <th className="p-2">Assigned</th>
                  <th className="p-2">Resolved</th>
                  <th className="p-2">Pending</th>
                  <th className="p-2">Avg. resolution (hrs)</th>
                </tr>
              </thead>
              <tbody>
                {departmentAnalytics.map((row) => (
                  <tr key={row.department} className="border-t border-[var(--navy-line)] text-white">
                    <td className="p-2">{row.department}</td>
                    <td className="p-2">{row.total}</td>
                    <td className="p-2">{row.assigned}</td>
                    <td className="p-2">{row.resolved}</td>
                    <td className="p-2">{row.pending}</td>
                    <td className="p-2">{row.averageResolutionHours}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <DetectionPerformancePanel analystToken={analystToken} />

      {/* Cross-Jurisdiction Mutual Aid & Taskforce Switcher Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--navy-line)] pb-3">
        <div className="flex items-center gap-2">
          <button
            onClick={() => setJointTaskforceMode(false)}
            className={`px-3 py-1 rounded-full text-xs font-semibold transition-colors ${
              !jointTaskforceMode
                ? 'bg-[var(--saffron)] text-black'
                : 'text-[var(--mist)] hover:text-white'
            }`}
          >
            Standard Precinct Feed
          </button>
          <button
            onClick={() => setJointTaskforceMode(true)}
            className={`px-3 py-1 rounded-full text-xs font-semibold flex items-center gap-1.5 transition-colors ${
              jointTaskforceMode
                ? 'bg-indigo-600 text-white shadow-sm'
                : 'text-[var(--mist)] hover:text-white'
            }`}
          >
            <Network size={13} />
            Joint Taskforce: Interstate Syndicate (Delhi &harr; NCR South)
          </button>
        </div>

        <button
          onClick={() => setMutualAidModalOpen(true)}
          className="text-xs text-indigo-300 hover:text-indigo-200 flex items-center gap-1 px-2.5 py-1 rounded border border-indigo-500/30 bg-indigo-500/10"
        >
          <Users size={13} />
          Mutual Aid &amp; Guest Units
        </button>
        <button
          onClick={() => setNotificationConsoleOpen(true)}
          className="text-xs text-indigo-300 hover:text-indigo-200 flex items-center gap-1 px-2.5 py-1 rounded border border-indigo-500/30 bg-indigo-500/10"
        >
          <Mail size={13} />
          Notifications &amp; Escalations
        </button>
      </div>

      {/* Automated 150% Workload Surge Alert Banner */}
      {snapshot.coverage.some((c) => c.load_ratio >= 1.5) && (
        <div className="p-3.5 rounded-xl bg-[var(--alert)]/15 border border-[var(--alert)]/40 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
          <div className="flex items-center gap-2.5">
            <ShieldAlert className="text-[var(--alert)] shrink-0" size={20} />
            <div>
              <span className="font-bold text-[var(--alert)] uppercase font-mono tracking-wider">
                Workload Surge Alert: Operational Capacity Exceeded (150%+)
              </span>
              <div className="text-[var(--cream)] mt-0.5">
                {snapshot.coverage
                  .filter((c) => c.load_ratio >= 1.5)
                  .map((c) => `${c.region} (${Math.round(c.load_ratio * 100)}% load, ${c.weighted_load} pts)`)
                  .join(' · ')} — Reinforcement from adjacent commands recommended.
              </div>
            </div>
          </div>
          <button
            onClick={() => setMutualAidModalOpen(true)}
            className="shrink-0 px-3 py-1.5 rounded-lg bg-[var(--alert)] text-white font-semibold hover:bg-[var(--alert)]/90 flex items-center gap-1.5 transition-colors"
          >
            <ArrowRightLeft size={13} />
            Declare Aid &amp; Rebalance
          </button>
        </div>
      )}

      {jointTaskforceMode && (
        <div className="p-3 rounded-lg bg-indigo-500/10 border border-indigo-500/30 text-xs flex items-center justify-between text-indigo-300">
          <span className="flex items-center gap-2">
            <Network size={14} />
            <strong>Joint Taskforce Workspace Active:</strong> Displaying aggregated cross-zone incidents for Central Zone (JUR-DELHI-METRO) &amp; South Zone (JUR-NCR-SOUTH).
          </span>
          <span className="font-mono text-[11px] bg-indigo-500/20 px-2 py-0.5 rounded text-indigo-200">
            JTF-NCR-METRO-01
          </span>
        </div>
      )}

      {/* Field Units Offline Sync & Connectivity Banner */}
      {widgetLayout.security && <SecurityCampaignPanel />}

      {widgetLayout.sync && (
        <SyncStatusBanner
          onOpenOutbox={() => setOutboxOpen(true)}
          onOpenConflict={handleOpenConflict}
        />
      )}

      <div className="flex justify-end">
        <button
          type="button"
          onClick={handleExportCsv}
          className="inline-flex items-center gap-2 rounded-lg border border-[var(--navy-line)] px-3 py-2 text-xs font-semibold text-[var(--cream)] hover:bg-white/5 transition-colors"
          aria-label={`Export ${visible.length} visible incidents as CSV`}
        >
          <Download size={14} aria-hidden="true" />
          Export CSV ({visible.length})
        </button>
      </div>

      <section className="rounded-xl border border-[var(--navy-line)] p-3" aria-label="Dashboard widget customization">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-xs font-semibold text-[var(--cream)]">Customize dashboard</span>
          <button
            type="button"
            onClick={restoreWidgetLayout}
            className="inline-flex items-center gap-1 rounded-lg border border-[var(--navy-line)] px-2 py-1 text-xs hover:bg-white/5"
          >
            <RotateCcw size={12} aria-hidden="true" />
            Restore defaults
          </button>
        </div>
        <div className="mt-2 flex flex-wrap gap-3">
          {DASHBOARD_WIDGETS.map((widget) => (
            <label key={widget.id} className="inline-flex items-center gap-2 text-xs text-[var(--mist)]">
              <input
                type="checkbox"
                checked={widgetLayout[widget.id]}
                onChange={(event) => setWidgetLayout((current) => ({
                  ...current,
                  [widget.id]: event.target.checked,
                }))}
              />
              {widget.label}
            </label>
          ))}
        </div>
      </section>

      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        <StatTile
          label="Active incidents"
          value={headline.active}
          hint={`${headline.officers_on_duty} officers on duty`}
          onClick={() => drillDown({})}
        />
        <StatTile
          label="Critical"
          value={headline.critical}
          onClick={() => drillDown({ severity: 'critical' })}
          active={filters.severity === 'critical' && !filters.region}
        />
        <StatTile
          label="Escalating"
          value={headline.escalating}
          onClick={() => drillDown({ escalatingOnly: true })}
          active={filters.escalatingOnly}
        />
        <StatTile
          label="Unassigned"
          value={headline.unassigned}
          onClick={() => drillDown({ unassignedOnly: true })}
          active={filters.unassignedOnly}
        />
        <StatTile
          label="Regions over capacity"
          value={`${headline.regions_over_capacity}/${staffing.length}`}
          hint={`${CASE_CAPACITY_PER_OFFICER} pts per officer`}
        />
      </div>

      {hasActiveFilters && (
        <div
          className="flex flex-wrap items-center justify-between gap-3 p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-xs"
          role="status"
          aria-label="Active filter status summary"
        >
          <div className="flex items-center gap-2 text-amber-200">
            <Filter size={14} className="text-[var(--saffron)] shrink-0" aria-hidden="true" />
            <span>
              Active filter view: Showing <strong>{visible.length}</strong> of <strong>{incidents.length}</strong> active cases.
            </span>
          </div>
          <button
            onClick={handleResetFilters}
            className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-[var(--saffron)] text-black font-semibold hover:bg-[var(--saffron)]/90 transition-colors text-xs cursor-pointer"
            aria-label="Reset all filters to unfiltered feed"
          >
            <RotateCcw size={12} aria-hidden="true" />
            Reset to unfiltered feed
          </button>
        </div>
      )}

      {incidents.length === 0 ? (
        <Panel eyebrow="Operational picture" title="No incidents reported yet">
          <div className="flex items-start gap-3 text-sm text-[var(--mist)]">
            <Inbox size={20} className="shrink-0 text-[var(--saffron)]" aria-hidden="true" />
            <p>
              Reports filed through the Citizen Portal (Verify → File a report) appear here within{' '}
              {POLL_MS / 1000} seconds, grouped by severity and region. Set how many officers are on duty in each
              region below so coverage is measured against real staffing.
            </p>
          </div>
        </Panel>
      ) : (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          <Panel eyebrow="Operational picture" title="Active incidents by severity and region">
            <SeverityRegionTable breakdown={snapshot.breakdown} filters={filters} onSelect={drillDown} />
            <p className="text-xs text-[var(--mist)] mt-3">Select a count to open those cases below.</p>
          </Panel>

          <Panel eyebrow="Needs attention" title={`Escalating incidents (${snapshot.escalations.length})`}>
            <EscalationList escalations={snapshot.escalations} now={now} selectedId={selectedId} onSelect={openCase} />
          </Panel>
        </div>
      )}

      {widgetLayout.staffing && (
        <Panel eyebrow="Staffing pressure" title="Coverage and workload by region">
          <p className="text-xs text-[var(--mist)] mb-2">
            Load = severity-weighted open cases (critical {SEVERITY_WEIGHT.critical}, high {SEVERITY_WEIGHT.high}, medium{' '}
            {SEVERITY_WEIGHT.medium}, low {SEVERITY_WEIGHT.low}) ÷ officers on duty × {CASE_CAPACITY_PER_OFFICER}. Trend
            lines show the last 12 hours at current staffing.
          </p>
          {actionError && <p className="text-sm text-[var(--alert)] mb-2">{actionError}</p>}
          <CoverageTable
            coverage={snapshot.coverage}
            demand={snapshot.demand}
            loadTrend={snapshot.loadTrend}
            now={now}
            filters={filters}
            onSelectRegion={(region) => drillDown({ region })}
            onStaffingChange={handleStaffing}
          />
        </Panel>
      )}

      {incidents.length > 0 && (
        <div ref={casesRef} className="scroll-mt-20">
          <Panel
            eyebrow="Drill-down"
            title={`Active cases (${visible.length}${visible.length !== incidents.length ? ` of ${incidents.length}` : ''})`}
          >

            <div className="mb-4 rounded-xl border border-[var(--navy-line)] bg-[var(--navy-surface)] p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-[var(--cream)]">Saved incident filters</h3>
              <span className="text-xs text-[var(--mist)]">
                {savedFilters.length} saved
              </span>
            </div>

            <div className="flex flex-wrap gap-2">
              <input
                aria-label="Saved filter name"
                value={savedFilterName}
                onChange={(event) => setSavedFilterName(event.target.value)}
                placeholder="Enter filter name"
                maxLength={60}
                disabled={!analystToken}
                className="min-w-0 flex-1 rounded-lg border border-[var(--navy-line)] bg-transparent px-3 py-2 text-sm text-[var(--cream)]"
              />
              <button
                type="button"
                onClick={handleSaveIncidentFilter}
                disabled={!analystToken}
                className="rounded-lg bg-[var(--saffron)] px-3 py-2 text-sm font-semibold text-black disabled:opacity-40"
              >
                Save current
              </button>
            </div>

            <div className="flex flex-wrap gap-2">
              <select
                aria-label="Choose saved incident filter"
                value={selectedSavedFilterId}
                onChange={(event) => {
                  const id = event.target.value;
                  setSelectedSavedFilterId(id);
                  const selectedFilter = savedFilters.find((item) => item.id === id);
                  setSavedFilterName(selectedFilter?.name || '');
                  setSavedFilterError('');
                }}
                className="min-w-0 flex-1 rounded-lg border border-[var(--navy-line)] bg-[var(--navy-surface)] px-3 py-2 text-sm text-[var(--cream)]"
              >
                <option value="">Choose a saved filter</option>
                {savedFilters.map((item) => (
                  <option key={item.id} value={item.id}>{item.name}</option>
                ))}
              </select>

              <button type="button" onClick={handleApplyIncidentFilter}
                disabled={!selectedSavedFilterId}
                className="rounded-lg border border-[var(--navy-line)] px-3 py-2 text-sm text-[var(--cream)] disabled:opacity-40">
                Apply
              </button>
              <button type="button" onClick={handleUpdateIncidentFilter}
                disabled={!selectedSavedFilterId}
                className="rounded-lg border border-[var(--navy-line)] px-3 py-2 text-sm text-[var(--cream)] disabled:opacity-40">
                Update
              </button>
              <button type="button" onClick={handleDeleteIncidentFilter}
                disabled={!selectedSavedFilterId}
                className="rounded-lg border border-red-500/50 px-3 py-2 text-sm text-red-400 disabled:opacity-40">
                Delete
              </button>
            </div>

            {!analystToken && (
              <p className="text-xs text-[var(--caution)]">
                Sign in as an analyst to save personal filters.
              </p>
            )}
            {savedFilterError && (
              <p role="alert" className="text-sm text-red-400">{savedFilterError}</p>
            )}
          </div>

          <FilterChips

              filters={filters}
              totalCount={incidents.length}
              matchingCount={visible.length}
              categories={[...new Set(incidents.map((i) => i.category).filter(Boolean))].sort()}
              departments={[
                ...new Set(
                  incidents.flatMap((i) => [i.department, i.assigned_department, i.department_name]).filter(Boolean)
                ),
              ].sort()}
              onClear={handleResetFilters}
              onToggle={toggleFilter}
              onFilterChange={handleFilterChange}
            />

            <section className="my-5 rounded-xl border border-[var(--navy-line)] p-4" aria-label="Bulk incident tagging">
              <h3 className="mb-3 font-semibold">Bulk incident tagging</h3>

              <div className="mb-3 flex flex-wrap gap-2">
                <input
                  value={bulkTag}
                  onChange={(event) => setBulkTag(event.target.value)}
                  placeholder="Tag (max 32 characters)"
                  maxLength={32}
                  aria-label="Tag name"
                  className="rounded-lg border border-[var(--navy-line)] bg-transparent px-3 py-2"
                />
                <button
                  type="button"
                  disabled={bulkBusy}
                  onClick={() => handleBulkTag('add')}
                  className="rounded-lg bg-blue-700 px-4 py-2 text-white disabled:opacity-50"
                >
                  Add tag
                </button>
                <button
                  type="button"
                  disabled={bulkBusy}
                  onClick={() => handleBulkTag('remove')}
                  className="rounded-lg border px-4 py-2 disabled:opacity-50"
                >
                  Remove tag
                </button>
                <button
                  type="button"
                  onClick={() => setBulkSelectedIds(visible.map((item) => item.id))}
                  className="rounded-lg border px-4 py-2"
                >
                  Select visible
                </button>
                <button
                  type="button"
                  onClick={() => setBulkSelectedIds([])}
                  className="rounded-lg border px-4 py-2"
                >
                  Clear selection
                </button>
              </div>

              <div className="grid max-h-48 gap-2 overflow-y-auto sm:grid-cols-2">
                {visible.map((incident) => (
                  <label key={incident.id} className="flex items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={bulkSelectedIds.includes(incident.id)}
                      onChange={(event) => setBulkSelectedIds((current) =>
                        event.target.checked
                          ? [...current, incident.id]
                          : current.filter((id) => id !== incident.id)
                      )}
                    />
                    <span>{incident.title || incident.id}</span>
                  </label>
                ))}
              </div>

              <p className="mt-2 text-sm" role="status">
                {bulkSelectedIds.length} incidents selected. {bulkBusy ? 'Updating...' : bulkMessage}
              </p>
            </section>
            <div className={`grid gap-5 ${selected ? 'lg:grid-cols-2' : ''}`}>
              <IncidentList
                incidents={visible}
                totalCount={incidents.length}
                filters={filters}
                onResetFilters={handleResetFilters}
                onToggleFilter={toggleFilter}
                now={now}
                selectedId={selectedId}
                onSelect={setSelectedId}
              />

              {selected && (
                <div className="lg:border-l lg:border-[var(--navy-line)] lg:pl-5">
                  <IncidentDetail
                    key={selected.id}
                    incident={selected}
                    now={now}
                    onClose={() => setSelectedId(null)}
                    onUpdate={handleUpdate}
                    onOpenConflict={handleOpenConflict}
                    onOpenOutbox={() => setOutboxOpen(true)}
                    analystToken={analystToken}
                  />
                </div>
              )}
            </div>
          </Panel>
        </div>
      )}

      {/* Sync Outbox Drawer */}
      <SyncQueueDrawer
        isOpen={outboxOpen}
        onClose={() => setOutboxOpen(false)}
        onResolveConflict={(item) => {
          setOutboxOpen(false);
          setActiveConflict(item);
        }}
      />

      {/* Mutual Aid & Dynamic Rebalancing Modal */}
      {mutualAidModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 overflow-y-auto">
          <div className="bg-[var(--navy-surface)] border border-[var(--navy-line)] rounded-2xl max-w-5xl w-full p-6 space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between border-b border-[var(--navy-line)] pb-3">
              <h2 className="text-lg font-bold text-[var(--cream)] flex items-center gap-2">
                <ArrowRightLeft className="text-[var(--saffron)]" size={20} />
                Cross-Jurisdiction Mutual Aid &amp; Dynamic Resource Rebalancing
              </h2>
              <button
                onClick={() => setMutualAidModalOpen(false)}
                className="text-[var(--mist)] hover:text-white p-1 rounded hover:bg-gray-800"
              >
                <X size={20} />
              </button>
            </div>

            <MutualAidRebalanceView
              serviceAreas={[
                { id: 'SA-CENTRAL-01', name: 'Central Secretariat Cyber Command', region: 'Central Zone', jurisdiction_id: 'JUR-DELHI-METRO', capacity_limit_points: 30 },
                { id: 'SA-NORTH-01', name: 'North University & Transit Sector', region: 'North Zone', jurisdiction_id: 'JUR-DELHI-METRO', capacity_limit_points: 24 },
                { id: 'SA-SOUTH-01', name: 'South Financial Corridors', region: 'South Zone', jurisdiction_id: 'JUR-NCR-SOUTH', capacity_limit_points: 36 },
                { id: 'SA-EAST-01', name: 'East Trans-Yamuna Safety Sector', region: 'East Zone', jurisdiction_id: 'JUR-DELHI-METRO', capacity_limit_points: 20 },
                { id: 'SA-WEST-01', name: 'West Commercial & Industrial Division', region: 'West Zone', jurisdiction_id: 'JUR-NCR-SOUTH', capacity_limit_points: 24 },
              ]}
              incidents={rawIncidents}
            />
          </div>
        </div>
      )}

      {/* Incident Notifications Modal */}
      {notificationConsoleOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 overflow-y-auto">
          <div className="bg-[var(--navy-surface)] border border-[var(--navy-line)] rounded-2xl max-w-6xl w-full p-6 space-y-4 max-h-[90vh] overflow-y-auto">
            <IncidentNotificationConsole onClose={() => setNotificationConsoleOpen(false)} />
          </div>
        </div>
      )}

      {/* Conflict Resolution Modal */}
      <ConflictResolutionModal
        conflictItem={activeConflict}
        onClose={() => setActiveConflict(null)}
      />
    </div>
  );

}
