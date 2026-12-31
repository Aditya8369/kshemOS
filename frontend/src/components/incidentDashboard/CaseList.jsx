import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Filter,
  FilterX,
  MapPin,
  Radio,
  RotateCcw,
  Search,
  UserX,
  X,
} from 'lucide-react';
import { REGIONS, SEVERITIES, STATUSES, formatDuration } from '../../incidentDashboard';
import { SEVERITY_COLOR, STATUS_LABEL, minutesSince } from './display';
import { SeverityBadge } from './ui';

/**
 * Build a structured array of active filters with descriptive labels and categories.
 */
function getActiveFilterChips(filters = {}) {
  const chips = [];
  if (filters.query && filters.query.trim()) {
    chips.push({
      key: 'query',
      category: 'Search',
      label: `"${filters.query.trim()}"`,
      fullLabel: `Search: "${filters.query.trim()}"`,
      type: 'query',
    });
  }
  if (filters.region) {
    chips.push({
      key: 'region',
      category: 'Region',
      label: filters.region,
      fullLabel: `Region: ${filters.region}`,
      type: 'region',
    });
  }
  if (filters.severity) {
    chips.push({
      key: 'severity',
      category: 'Severity',
      label: `${filters.severity}`,
      fullLabel: `Severity: ${filters.severity}`,
      type: 'severity',
      severity: filters.severity,
    });
  }
  if (filters.status) {
    chips.push({
      key: 'status',
      category: 'Status',
      label: STATUS_LABEL[filters.status] || filters.status,
      fullLabel: `Status: ${STATUS_LABEL[filters.status] || filters.status}`,
      type: 'status',
    });
  }
  if (filters.category) {
    chips.push({
      key: 'category',
      category: 'Category',
      label: filters.category,
      fullLabel: `Category: ${filters.category}`,
      type: 'category',
    });
  }
  if (filters.department) {
    chips.push({
      key: 'department',
      category: 'Department',
      label: filters.department,
      fullLabel: `Department: ${filters.department}`,
      type: 'department',
    });
  }
  if (filters.dateFrom) {
    chips.push({
      key: 'dateFrom',
      category: 'Date',
      label: `From ${filters.dateFrom}`,
      fullLabel: `From date: ${filters.dateFrom}`,
      type: 'date',
    });
  }
  if (filters.dateTo) {
    chips.push({
      key: 'dateTo',
      category: 'Date',
      label: `Until ${filters.dateTo}`,
      fullLabel: `Until date: ${filters.dateTo}`,
      type: 'date',
    });
  }
  if (filters.escalatingOnly) {
    chips.push({
      key: 'escalatingOnly',
      category: 'Status',
      label: 'Escalating only',
      fullLabel: 'Escalating only',
      type: 'escalating',
    });
  }
  if (filters.unassignedOnly) {
    chips.push({
      key: 'unassignedOnly',
      category: 'Assignment',
      label: 'Unassigned only',
      fullLabel: 'Unassigned only',
      type: 'unassigned',
    });
  }
  return chips;
}

/**
 * Filter bar component displaying interactive controls, removable chips, matching counts,
 * and a one-action reset button.
 */
export function FilterChips({
  filters = {},
  onClear,
  onToggle,
  onFilterChange,
  totalCount = 0,
  matchingCount = 0,
  categories = [],
  departments = [],
}) {
  const chips = getActiveFilterChips(filters);
  const hasActiveFilters = chips.length > 0;

  return (
    <div className="space-y-3 mb-4" role="region" aria-label="Incident feed filters">
      {/* Interactive Filter Controls Bar */}
      <div className="flex flex-wrap items-center gap-2 p-2.5 rounded-xl bg-[var(--navy-surface)]/70 border border-[var(--navy-line)]">
        {/* Search Input */}
        <div className="relative flex-1 min-w-[180px] sm:min-w-[220px]">
          <Search
            size={14}
            className="absolute left-2.5 top-1/2 -translate-y-1/2 text-[var(--mist)] pointer-events-none"
            aria-hidden="true"
          />
          <input
            type="text"
            value={filters.query || ''}
            onChange={(e) => onFilterChange && onFilterChange('query', e.target.value)}
            placeholder="Search ID, title, description or location..."
            className="w-full bg-[var(--ink)] border border-[var(--navy-line)] rounded-lg pl-8 pr-7 py-1.5 text-xs text-white placeholder:text-[var(--mist)]/60 focus:outline-none focus:border-[var(--saffron)] transition-colors"
            aria-label="Filter incidents by keyword or ID"
          />
          {filters.query && (
            <button
              onClick={() => onToggle('query')}
              className="absolute right-2 top-1/2 -translate-y-1/2 text-[var(--mist)] hover:text-white p-0.5"
              aria-label="Clear search input"
            >
              <X size={12} aria-hidden="true" />
            </button>
          )}
        </div>

        {/* Region Dropdown Selector */}
        <div className="shrink-0">
          <select
            value={filters.region || ''}
            onChange={(e) => onFilterChange && onFilterChange('region', e.target.value || null)}
            className="bg-[var(--ink)] border border-[var(--navy-line)] rounded-lg px-2.5 py-1.5 text-xs text-white/90 focus:outline-none focus:border-[var(--saffron)] transition-colors cursor-pointer"
            aria-label="Filter by region"
          >
            <option value="">All Regions</option>
            {REGIONS.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </div>

        {/* Severity Dropdown Selector */}
        <div className="shrink-0">
          <select
            value={filters.severity || ''}
            onChange={(e) => onFilterChange && onFilterChange('severity', e.target.value || null)}
            className="bg-[var(--ink)] border border-[var(--navy-line)] rounded-lg px-2.5 py-1.5 text-xs text-white/90 focus:outline-none focus:border-[var(--saffron)] transition-colors capitalize cursor-pointer"
            aria-label="Filter by severity"
          >
            <option value="">All Severities</option>
            {SEVERITIES.map((s) => (
              <option key={s} value={s}>
                {s.charAt(0).toUpperCase() + s.slice(1)}
              </option>
            ))}
          </select>
        </div>

        {/* Status Dropdown */}
        <div className="shrink-0">
          <select
            value={filters.status || ''}
            onChange={(e) => onFilterChange && onFilterChange('status', e.target.value || null)}
            className="bg-[var(--ink)] border border-[var(--navy-line)] rounded-lg px-2.5 py-1.5 text-xs text-white/90 focus:outline-none focus:border-[var(--saffron)] transition-colors cursor-pointer"
            aria-label="Filter by status"
          >
            <option value="">All Statuses</option>
            {STATUSES.filter((s) => s !== 'resolved').map((s) => (
              <option key={s} value={s}>{STATUS_LABEL[s] || s}</option>
            ))}
          </select>
        </div>

        {/* Category Dropdown */}
        <div className="shrink-0">
          <select
            value={filters.category || ''}
            onChange={(e) => onFilterChange && onFilterChange('category', e.target.value || null)}
            className="bg-[var(--ink)] border border-[var(--navy-line)] rounded-lg px-2.5 py-1.5 text-xs text-white/90 focus:outline-none focus:border-[var(--saffron)] transition-colors cursor-pointer"
            aria-label="Filter by category"
          >
            <option value="">All Categories</option>
            {categories.map((category) => (
              <option key={category} value={category}>
                {category.replace(/_/g, ' ')}
              </option>
            ))}
          </select>
        </div>

        {/* Department Dropdown */}
        <div className="shrink-0">
          <select
            value={filters.department || ''}
            onChange={(e) => onFilterChange?.('department', e.target.value || null)}
            className="bg-[var(--ink)] border border-[var(--navy-line)] rounded-lg px-2.5 py-1.5 text-xs text-white/90 focus:outline-none focus:border-[var(--saffron)] transition-colors cursor-pointer"
            aria-label="Filter by department"
          >
            <option value="">All Departments</option>
            {departments.map((department) => (
              <option key={department} value={department}>
                {department}
              </option>
            ))}
          </select>
        </div>

        {/* Date Range Filters */}
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="date"
            value={filters.dateFrom || ''}
            max={filters.dateTo || undefined}
            onChange={(e) => onFilterChange?.('dateFrom', e.target.value)}
            aria-label="Filter incidents from date"
            className="bg-[var(--ink)] border border-[var(--navy-line)] rounded-lg px-2 py-1.5 text-xs text-white"
          />
          <input
            type="date"
            value={filters.dateTo || ''}
            min={filters.dateFrom || undefined}
            onChange={(e) => onFilterChange?.('dateTo', e.target.value)}
            aria-label="Filter incidents until date"
            className="bg-[var(--ink)] border border-[var(--navy-line)] rounded-lg px-2 py-1.5 text-xs text-white"
          />
        </div>

        {/* Sorting Dropdown */}
        <div className="shrink-0">
          <select
            value={filters.sortBy || 'priority'}
            onChange={(e) => onFilterChange && onFilterChange('sortBy', e.target.value)}
            className="bg-[var(--ink)] border border-[var(--navy-line)] rounded-lg px-2.5 py-1.5 text-xs text-white/90 focus:outline-none focus:border-[var(--saffron)] transition-colors cursor-pointer"
            aria-label="Sort incidents"
          >
            <option value="priority">Sort: Priority</option>
            <option value="newest">Sort: Newest</option>
            <option value="oldest">Sort: Oldest</option>
          </select>
        </div>

        {/* Escalating Quick Toggle */}
        <button
          onClick={() => onToggle('escalatingOnly')}
          aria-pressed={Boolean(filters.escalatingOnly)}
          className={`shrink-0 inline-flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg border transition-colors ${
            filters.escalatingOnly
              ? 'bg-[var(--caution)]/20 border-[var(--caution)] text-amber-200 font-semibold'
              : 'border-[var(--navy-line)] bg-[var(--ink)] text-[var(--mist)] hover:text-white hover:border-[var(--saffron)]'
          }`}
          aria-label="Toggle escalating incidents only"
        >
          <AlertTriangle size={13} aria-hidden="true" />
          Escalating
        </button>

        {/* Unassigned Quick Toggle */}
        <button
          onClick={() => onToggle('unassignedOnly')}
          aria-pressed={Boolean(filters.unassignedOnly)}
          className={`shrink-0 inline-flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg border transition-colors ${
            filters.unassignedOnly
              ? 'bg-sky-500/20 border-sky-400 text-sky-200 font-semibold'
              : 'border-[var(--navy-line)] bg-[var(--ink)] text-[var(--mist)] hover:text-white hover:border-[var(--saffron)]'
          }`}
          aria-label="Toggle unassigned incidents only"
        >
          <UserX size={13} aria-hidden="true" />
          Unassigned
        </button>
      </div>

      {/* Active Filter Chips & Matching Feedback Row */}
      <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
        <div className="flex flex-wrap items-center gap-2">
          {hasActiveFilters && (
            <span className="text-xs font-mono uppercase tracking-wider text-[var(--mist)] flex items-center gap-1">
              <Filter size={12} aria-hidden="true" />
              Active filters:
            </span>
          )}

          {!hasActiveFilters && (
            <span className="text-xs text-[var(--mist)]">
              Showing all active incidents. Use the filters or matrix above to narrow down.
            </span>
          )}

          {chips.map((chip) => (
            <button
              key={chip.key}
              onClick={() => onToggle(chip.key)}
              className="inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full border border-[var(--saffron)] bg-[var(--ink)] text-white hover:bg-[var(--saffron)]/15 transition-colors group shadow-sm"
              aria-label={`Remove filter ${chip.fullLabel}`}
              title={`Remove filter ${chip.fullLabel}`}
            >
              {chip.type === 'region' && <MapPin size={11} className="text-[var(--saffron)]" aria-hidden="true" />}
              {chip.type === 'severity' && (
                <span
                  className="w-2 h-2 rounded-full"
                  style={{ background: SEVERITY_COLOR[chip.severity] }}
                  aria-hidden="true"
                />
              )}
              {chip.type === 'escalating' && (
                <AlertTriangle size={11} className="text-[var(--caution)]" aria-hidden="true" />
              )}
              {chip.type === 'unassigned' && <UserX size={11} className="text-sky-400" aria-hidden="true" />}
              {chip.type === 'query' && <Search size={11} className="text-[var(--saffron)]" aria-hidden="true" />}

              <span>{chip.fullLabel}</span>
              <X
                size={12}
                className="text-[var(--mist)] group-hover:text-white transition-colors ml-0.5 shrink-0"
                aria-hidden="true"
              />
            </button>
          ))}

          {/* One-action reset button */}
          {hasActiveFilters && (
            <button
              onClick={onClear}
              className="inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full border border-[var(--navy-line)] bg-white/5 hover:bg-white/10 text-[var(--cream)] hover:text-white transition-colors"
              aria-label="Reset all filters to unfiltered feed"
            >
              <RotateCcw size={11} aria-hidden="true" />
              Reset all filters
            </button>
          )}
        </div>

        {/* Quantitative Match Counter */}
        <div className="text-xs font-mono">
          {hasActiveFilters ? (
            <span className="text-[var(--saffron)] font-medium">
              Showing {matchingCount} of {totalCount} active cases
              {totalCount > matchingCount && (
                <span className="text-[var(--mist)] ml-1 font-normal">
                  ({totalCount - matchingCount} hidden)
                </span>
              )}
            </span>
          ) : (
            <span className="text-[var(--mist)]">
              {totalCount} active {totalCount === 1 ? 'case' : 'cases'} in feed
            </span>
          )}
        </div>
      </div>
    </div>
  );
}

/**
 * Rich, actionable no-results empty state explaining active filters and offering
 * immediate recovery actions.
 */
export function IncidentEmptyState({
  filters = {},
  totalCount = 0,
  onResetFilters,
  onToggleFilter,
}) {
  const chips = getActiveFilterChips(filters);
  const hasActiveFilters = chips.length > 0;

  if (!hasActiveFilters) {
    return (
      <div className="rounded-2xl border border-[var(--navy-line)] bg-[var(--navy-surface)]/50 p-8 text-center space-y-3">
        <p className="text-sm text-[var(--mist)]">No active incidents reported in the precinct feed.</p>
      </div>
    );
  }

  return (
    <div
      className="rounded-2xl border border-[var(--navy-line)] bg-[var(--navy-surface)]/80 p-8 text-center space-y-4"
      role="region"
      aria-label="No matching incidents feedback"
    >
      <div className="w-12 h-12 mx-auto rounded-full bg-amber-500/10 border border-amber-500/30 flex items-center justify-center text-[var(--saffron)] shadow-sm">
        <FilterX size={24} aria-hidden="true" />
      </div>

      <div className="space-y-1">
        <h3 className="font-display text-base font-semibold text-white">
          No matching incidents found
        </h3>
        <p className="text-xs text-[var(--mist)] max-w-md mx-auto">
          No active incidents match all applied filters (0 matching out of {totalCount} total active cases).
        </p>
      </div>

      {/* List active filter chips with individual removal */}
      <div className="space-y-2">
        <div className="text-[11px] font-mono uppercase tracking-wider text-[var(--mist)]">
          Active filter criteria:
        </div>
        <div className="flex flex-wrap items-center justify-center gap-2 max-w-lg mx-auto">
          {chips.map((chip) => (
            <button
              key={chip.key}
              onClick={() => onToggleFilter && onToggleFilter(chip.key)}
              className="inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full bg-rose-500/15 border border-rose-500/40 text-rose-200 hover:bg-rose-500/25 transition-colors group cursor-pointer"
              aria-label={`Remove filter ${chip.fullLabel}`}
              title={`Remove ${chip.fullLabel}`}
            >
              <span>{chip.fullLabel}</span>
              <X size={12} className="text-rose-300 group-hover:text-white transition-colors" aria-hidden="true" />
            </button>
          ))}
        </div>
      </div>

      <p className="text-xs text-[var(--mist)] max-w-md mx-auto">
        Adjust or remove specific filters above, or reset to view the entire unfiltered incident feed.
      </p>

      {/* Primary One-Action Reset Button */}
      <div className="pt-2">
        <button
          onClick={onResetFilters}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[var(--saffron)] text-black font-semibold hover:bg-[var(--saffron)]/90 transition-colors shadow-md text-xs cursor-pointer"
          aria-label={`Clear all filters and view all ${totalCount} active cases`}
        >
          <RotateCcw size={14} aria-hidden="true" />
          Reset all filters ({totalCount} active cases)
        </button>
      </div>
    </div>
  );
}

/**
 * List of incidents with active status badges, conflict sync indicators,
 * and empty state handling.
 */
export function IncidentList({
  incidents = [],
  now = Date.now(),
  selectedId,
  onSelect,
  totalCount = 0,
  filters = {},
  onResetFilters,
  onToggleFilter,
}) {
  const [currentPage, setCurrentPage] = useState(1);
  const PAGE_SIZE = 10;

  useEffect(() => {
    setCurrentPage(1);
  }, [filters]);

  const totalPages = Math.max(1, Math.ceil(incidents.length / PAGE_SIZE));
  const safePage = Math.min(currentPage, totalPages);
  const paginatedIncidents = incidents.slice(
    (safePage - 1) * PAGE_SIZE,
    safePage * PAGE_SIZE
  );
  if (incidents.length === 0) {
    return (
      <IncidentEmptyState
        filters={filters}
        totalCount={totalCount || incidents.length}
        onResetFilters={onResetFilters}
        onToggleFilter={onToggleFilter}
      />
    );
  }

  return (
    <>
    <ul className="space-y-1.5 max-h-[32rem] overflow-y-auto pr-1" aria-label="Incident cases list">
      {paginatedIncidents.map((incident) => (
        <li key={incident.id}>
          <button
            onClick={() => onSelect(incident.id)}
            aria-current={selectedId === incident.id}
            className={`w-full text-left rounded-xl border px-3 py-2 transition-colors ${
              selectedId === incident.id
                ? 'border-[var(--saffron)] bg-[var(--ink)]'
                : 'border-[var(--navy-line)] hover:border-[var(--saffron)]'
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <SeverityBadge severity={incident.severity} />
                {incident._syncStatus === 'pending' ? (
                  <span
                    className="px-2 py-0.5 rounded-full text-[9px] font-mono font-bold bg-amber-500/20 text-amber-300 border border-amber-500/50 flex items-center gap-1"
                    title="Saved locally on device — has NOT reached Headquarters yet"
                    aria-label="Pending Sync: Saved locally on this device only, not yet confirmed by headquarters"
                  >
                    <Clock size={10} aria-hidden="true" />
                    <span className="uppercase text-[8px] opacity-75" aria-hidden="true">[LOCAL]</span>
                    <span>Queued</span>
                  </span>
                ) : incident._syncStatus === 'conflict' ? (
                  <span
                    className="px-2 py-0.5 rounded-full text-[9px] font-mono font-bold bg-rose-500/20 text-rose-300 border border-rose-500 animate-pulse flex items-center gap-1"
                    title="HQ conflict — requires manual resolution"
                    aria-label="Sync Conflict: Headquarters version differs from local field update"
                  >
                    <AlertTriangle size={10} aria-hidden="true" />
                    <span className="uppercase text-[8px]" aria-hidden="true">[CONFLICT]</span>
                    <span>Conflict</span>
                  </span>
                ) : incident._syncStatus === 'failed' ? (
                  <span
                    className="px-2 py-0.5 rounded-full text-[9px] font-mono font-bold bg-rose-950/40 text-rose-300 border border-rose-500/40 flex items-center gap-1"
                    title="Push to HQ failed — click Outbox to retry"
                    aria-label="Push Failed: Local change could not be delivered to headquarters"
                  >
                    <AlertTriangle size={10} aria-hidden="true" />
                    <span className="uppercase text-[8px]" aria-hidden="true">[FAILED]</span>
                    <span>Push Failed</span>
                  </span>
                ) : (
                  <span
                    className="px-2 py-0.5 rounded-full text-[9px] font-mono font-semibold bg-emerald-950/30 text-emerald-400 border border-emerald-500/40 flex items-center gap-1"
                    title="Confirmed on Headquarters server"
                    aria-label="HQ Confirmed: Synchronized with headquarters"
                  >
                    <CheckCircle2 size={10} aria-hidden="true" />
                    <span className="uppercase text-[8px] opacity-75" aria-hidden="true">[HQ]</span>
                    <span>Confirmed</span>
                  </span>
                )}
              </div>
              <span className="text-[11px] font-mono text-[var(--mist)]">{incident.id}</span>
            </div>
            <div className="text-sm text-white mt-0.5">{incident.title}</div>
            {incident.voiceprint_match?.is_repeat_speaker && (
              <div
                className="mt-1 flex flex-wrap items-center gap-1.5 px-2 py-0.5 rounded-md bg-purple-950/60 border border-purple-500/60 text-[10px] text-purple-200 font-mono"
                title={incident.voiceprint_match.alert_summary || 'Repeat syndicate speaker detected matching past cases'}
                aria-label="Repeat syndicate speaker detected"
              >
                <Radio size={11} className="text-purple-400 shrink-0 animate-pulse" aria-hidden="true" />
                <span className="font-bold text-purple-300">Repeat Syndicate Speaker Detected</span>
                {incident.voiceprint_match.speaker_alias && (
                  <span className="text-purple-200/90 truncate max-w-[150px]">
                    · {incident.voiceprint_match.speaker_alias.split(' (')[0]}
                  </span>
                )}
                {incident.voiceprint_match.linked_cases && incident.voiceprint_match.linked_cases.length > 0 && (
                  <span className="ml-auto text-purple-300 font-mono text-[9px] bg-purple-900/60 px-1.5 py-0.5 rounded border border-purple-400/40 shrink-0">
                    Past: {incident.voiceprint_match.linked_cases.join(', ')}
                  </span>
                )}
              </div>
            )}
            <div className="text-[11px] text-[var(--mist)] mt-0.5">
              {incident.region} · {STATUS_LABEL[incident.status]} · {incident.assigned_to || 'Unassigned'} ·{' '}
              {formatDuration(minutesSince(incident.opened_at, now))} open
            </div>
          </button>
        </li>
      ))}
    </ul>
    {totalPages > 1 && (
      <div className="mt-3 flex items-center justify-between gap-3 rounded-lg border border-[var(--navy-line)] bg-[var(--navy)]/40 px-3 py-2 text-[11px] font-mono">
        <span className="text-[var(--mist)]">
          Showing {(safePage - 1) * PAGE_SIZE + 1}–{Math.min(safePage * PAGE_SIZE, incidents.length)} of {incidents.length}
        </span>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
            disabled={safePage <= 1}
            className="rounded-md border border-[var(--navy-line)] px-2.5 py-1 text-white disabled:opacity-40"
          >
            Previous
          </button>
          <span className="text-[var(--mist)]">Page {safePage} / {totalPages}</span>
          <button
            type="button"
            onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
            disabled={safePage >= totalPages}
            className="rounded-md border border-[var(--navy-line)] px-2.5 py-1 text-white disabled:opacity-40"
          >
            Next
          </button>
        </div>
      </div>
    )}
    </>
  );
}
