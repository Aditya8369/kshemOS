import { useMemo, useState } from 'react';
import {
  calculateJurisdictionCoverage,
  jurisdictionCoverageToCsv,
} from '../../jurisdictionCoverageReport.js';

export default function JurisdictionCoverageReport({
  jurisdictions = [],
  serviceAreas = [],
}) {
  const [jurisdictionFilter, setJurisdictionFilter] = useState('all');
  const [regionFilter, setRegionFilter] = useState('all');

  const report = useMemo(
    () => calculateJurisdictionCoverage({ jurisdictions, serviceAreas }),
    [jurisdictions, serviceAreas]
  );

  const regions = report.regionSummaries.map((item) => item.region);

  const filteredRows = report.rows.filter((row) => {
    const matchesJurisdiction =
      jurisdictionFilter === 'all' ||
      row.jurisdiction_id === jurisdictionFilter;
    const matchesRegion =
      regionFilter === 'all' || row.region === regionFilter;
    return matchesJurisdiction && matchesRegion;
  });

  const exportCsv = () => {
    const csv = jurisdictionCoverageToCsv({
      ...report,
      rows: filteredRows,
    });
    const blob = new Blob([`\uFEFF${csv}`], {
      type: 'text/csv;charset=utf-8;',
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'jurisdiction-coverage-report.csv';
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <section className="space-y-5 text-white">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="font-mono text-xs uppercase tracking-wider text-[var(--saffron)]">
            Operational Intelligence
          </div>
          <h2 className="font-display text-xl font-semibold mt-1">
            Jurisdiction Coverage Gap Report
          </h2>
          <p className="text-xs text-[var(--mist)] mt-1">
            Review service-area assignments, regional coverage and overlapping jurisdiction scopes.
          </p>
        </div>
        <button
          type="button"
          onClick={exportCsv}
          className="px-4 py-2 rounded-lg bg-[var(--saffron)] text-white text-xs font-semibold hover:brightness-110"
        >
          Download CSV
        </button>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {[
          ['Jurisdictions', report.jurisdictions.length],
          ['Service Areas', report.totalAreas],
          ['Covered Areas', report.coveredCount],
          ['Coverage Gaps', report.uncoveredCount],
        ].map(([label, value]) => (
          <div key={label} className="rounded-xl border border-[var(--navy-line)] bg-[var(--navy)] p-4">
            <div className="text-[10px] uppercase font-mono text-[var(--mist)]">{label}</div>
            <div className="text-2xl font-bold mt-1">{value}</div>
          </div>
        ))}
      </div>

      <div className="rounded-xl border border-[var(--navy-line)] bg-[var(--navy)] p-4 space-y-3">
        <h3 className="font-semibold text-sm">Report Filters</h3>
        <div className="flex flex-wrap gap-3">
          <label className="text-xs text-[var(--mist)]">
            Jurisdiction
            <select
              value={jurisdictionFilter}
              onChange={(event) => setJurisdictionFilter(event.target.value)}
              className="block mt-1 rounded-lg border border-[var(--navy-line)] bg-[var(--ink)] text-white p-2 min-w-48"
            >
              <option value="all">All jurisdictions</option>
              {jurisdictions.map((item) => (
                <option key={item.id} value={item.id}>{item.name}</option>
              ))}
            </select>
          </label>
          <label className="text-xs text-[var(--mist)]">
            Region
            <select
              value={regionFilter}
              onChange={(event) => setRegionFilter(event.target.value)}
              className="block mt-1 rounded-lg border border-[var(--navy-line)] bg-[var(--ink)] text-white p-2 min-w-40"
            >
              <option value="all">All regions</option>
              {regions.map((region) => (
                <option key={region} value={region}>{region}</option>
              ))}
            </select>
          </label>
        </div>
      </div>

      <div className="rounded-xl border border-[var(--navy-line)] bg-[var(--navy)] p-4 space-y-3">
        <h3 className="font-semibold text-sm">Configured Jurisdictions</h3>
        {jurisdictions.length === 0 ? (
          <p className="text-xs text-[var(--mist)]">No jurisdictions configured.</p>
        ) : jurisdictions.map((item) => (
          <div key={item.id} className="flex flex-wrap justify-between gap-2 border-b border-[var(--navy-line)] pb-2 text-xs">
            <div>
              <div className="font-semibold">{item.name}</div>
              <div className="text-[var(--mist)]">{item.id} · {(item.region_scope || []).join(', ') || 'No regions assigned'}</div>
            </div>
            <span className={item.status === 'active' ? 'text-emerald-400' : 'text-amber-400'}>
              {item.status || 'unknown'}
            </span>
          </div>
        ))}
      </div>

      <div className="rounded-xl border border-[var(--navy-line)] bg-[var(--navy)] p-4 space-y-3">
        <h3 className="font-semibold text-sm">Coverage by Region</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-[var(--mist)]">
              <tr>
                <th className="p-2">Region</th>
                <th className="p-2">Areas</th>
                <th className="p-2">Covered</th>
                <th className="p-2">Gaps</th>
                <th className="p-2">Overlap</th>
              </tr>
            </thead>
            <tbody>
              {report.regionSummaries.map((item) => (
                <tr key={item.region} className="border-t border-[var(--navy-line)]">
                  <td className="p-2">{item.region}</td>
                  <td className="p-2">{item.total}</td>
                  <td className="p-2 text-emerald-400">{item.covered}</td>
                  <td className="p-2 text-red-400">{item.uncovered}</td>
                  <td className="p-2">{item.overlapping ? 'Yes' : 'No'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="rounded-xl border border-[var(--navy-line)] bg-[var(--navy)] p-4 space-y-3">
        <h3 className="font-semibold text-sm">
          Service Area Assignments ({filteredRows.length})
        </h3>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-[var(--mist)]">
              <tr>
                <th className="p-2">Service Area</th>
                <th className="p-2">Region</th>
                <th className="p-2">Jurisdiction</th>
                <th className="p-2">Coverage Status</th>
              </tr>
            </thead>
            <tbody>
              {filteredRows.map((row) => (
                <tr key={row.id} className="border-t border-[var(--navy-line)]">
                  <td className="p-2">
                    <div className="font-semibold">{row.name}</div>
                    <div className="text-[var(--mist)]">{row.id}</div>
                  </td>
                  <td className="p-2">{row.region}</td>
                  <td className="p-2">{row.jurisdiction_name}</td>
                  <td className={`p-2 ${row.covered ? 'text-emerald-400' : 'text-red-400'}`}>
                    {row.coverage_status}
                  </td>
                </tr>
              ))}
              {filteredRows.length === 0 && (
                <tr><td colSpan="4" className="p-4 text-center text-[var(--mist)]">No matching service areas.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className="rounded-xl border border-amber-500/30 bg-amber-950/20 p-4 space-y-2">
        <h3 className="font-semibold text-sm text-amber-300">
          Overlapping Assignments ({report.overlapCount})
        </h3>
        {report.overlaps.length === 0 ? (
          <p className="text-xs text-[var(--mist)]">No overlapping jurisdiction scopes or cross-jurisdiction service-area assignments detected.</p>
        ) : report.overlaps.map((item) => (
          <div key={item.region} className="text-xs border-t border-amber-500/20 pt-2">
            <strong>{item.region}</strong>
            <div className="text-[var(--mist)]">
              Jurisdictions: {item.jurisdictions.join(', ') || '—'} · Service areas: {item.serviceAreas.join(', ') || '—'}
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
