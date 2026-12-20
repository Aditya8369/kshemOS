import { useEffect, useMemo, useState } from 'react';
import { getRuleCoverageDefinitions } from '../ruleEngine';
import { readCoverage, getCoverageStats, clearCoverage } from '../ruleCoverageStore';

export default function RuleCoverageView() {
  const definitions = useMemo(() => getRuleCoverageDefinitions(), []);
  const [coverage, setCoverage] = useState(readCoverage);
  useEffect(() => {
    const refresh = () => setCoverage(readCoverage());
    window.addEventListener('rule-coverage-updated', refresh);
    return () => window.removeEventListener('rule-coverage-updated', refresh);
  }, []);
  const [filter, setFilter] = useState('all');

  const stats = useMemo(
    () => getCoverageStats(definitions, coverage),
    [definitions, coverage]
  );

  const visibleRules = stats.rows.filter((rule) =>
    filter === 'triggered' ? rule.count > 0 :
    filter === 'never' ? rule.count === 0 : true
  );

  function resetStats() {
    if (!window.confirm('Reset saved rule statistics?')) return;
    clearCoverage();
    setCoverage(readCoverage());
  }

  return (
    <section className="rounded-[2rem] border border-[var(--paper-line)] bg-white p-5 sm:p-8 shadow-sm space-y-7">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="font-mono text-xs uppercase tracking-widest text-[var(--saffron)]">
            Detection analytics
          </p>
          <h2 className="mt-2 text-2xl font-bold text-[var(--ink)]">
            Rule Coverage Dashboard
          </h2>
          <p className="mt-1 text-sm text-[var(--ink-text)]/65">
            Actual rule matches from analyzed transcripts in this browser.
          </p>
        </div>
        <button onClick={resetStats} className="rounded-full border px-4 py-2 text-sm font-semibold">
          Reset statistics
        </button>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {[
          ['Total rules', stats.total],
          ['Triggered rules', stats.triggered],
          ['Never triggered', stats.neverTriggered],
          ['Transcripts analyzed', coverage.analyses || 0],
        ].map(([label, value]) => (
          <div key={label} className="rounded-2xl bg-[var(--paper)] p-4">
            <p className="text-xs text-[var(--ink-text)]/65">{label}</p>
            <p className="mt-2 text-3xl font-bold text-[var(--ink)]">{value}</p>
          </div>
        ))}
      </div>

      <div className="rounded-2xl border p-5">
        <div className="flex justify-between gap-3">
          <h3 className="font-semibold text-[var(--ink)]">Overall rule coverage</h3>
          <span className="text-2xl font-bold text-[var(--saffron)]">
            {stats.coveragePercent}%
          </span>
        </div>
        <div
          className="mt-4 h-3 overflow-hidden rounded-full bg-[var(--paper)]"
          role="progressbar"
          aria-label="Rule coverage"
          aria-valuenow={stats.coveragePercent}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          <div className="h-full rounded-full bg-[var(--saffron)]" style={{ width: `${stats.coveragePercent}%` }} />
        </div>
        <p className="mt-2 text-xs text-[var(--ink-text)]/60">
          {stats.triggered} of {stats.total} rules triggered at least once.
        </p>
      </div>

      <div>
        <h3 className="mb-3 font-semibold text-[var(--ink)]">Category distribution</h3>
        <div className="grid sm:grid-cols-2 gap-3">
          {stats.categories.map((category) => (
            <div key={category.name} className="rounded-xl border p-4">
              <div className="flex justify-between text-sm gap-2">
                <span className="capitalize font-semibold">{category.name}</span>
                <span>{category.triggered}/{category.count}</span>
              </div>
              <div className="mt-3 h-2 rounded-full bg-[var(--paper)] overflow-hidden">
                <div
                  className="h-full bg-[var(--saffron)]"
                  style={{ width: `${category.count ? category.triggered / category.count * 100 : 0}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      </div>

      <div>
        <h3 className="mb-3 font-semibold text-[var(--ink)]">Most frequently triggered rules</h3>
        {stats.frequent.length ? stats.frequent.map((rule) => (
          <div key={rule.id} className="mb-2 flex justify-between gap-3 rounded-xl bg-[var(--paper)] p-3">
            <span className="text-sm capitalize">{rule.name}</span>
            <span className="shrink-0 text-xs font-bold">{rule.count} matches</span>
          </div>
        )) : (
          <p className="rounded-xl border border-dashed p-5 text-center text-sm text-[var(--ink-text)]/60">
            No rules triggered yet. Analyze transcripts to collect statistics.
          </p>
        )}
      </div>

      <div>
        <div className="mb-3 flex flex-wrap justify-between items-center gap-3">
          <h3 className="font-semibold text-[var(--ink)]">Rule registry</h3>
          <select value={filter} onChange={(e) => setFilter(e.target.value)} className="rounded-lg border p-2 text-sm">
            <option value="all">All rules</option>
            <option value="triggered">Triggered</option>
            <option value="never">Never triggered</option>
          </select>
        </div>
        <div className="max-h-80 overflow-y-auto space-y-2">
          {visibleRules.map((rule) => (
            <div key={rule.id} className="flex justify-between items-center gap-3 rounded-lg border p-3">
              <div className="min-w-0">
                <p className="break-words text-sm font-medium capitalize">{rule.name}</p>
                <p className="text-xs capitalize text-[var(--ink-text)]/60">{rule.category}</p>
              </div>
              <span className="shrink-0 text-xs font-semibold">
                {rule.count ? `${rule.count} matches` : 'Not triggered'}
              </span>
            </div>
          ))}
          {!visibleRules.length && (
            <p className="py-5 text-center text-sm">No rules match this filter.</p>
          )}
        </div>
      </div>

      <p className="text-xs text-[var(--ink-text)]/55">
        Statistics are stored locally in this browser, not as global usage statistics.
      </p>
    </section>
  );
}

