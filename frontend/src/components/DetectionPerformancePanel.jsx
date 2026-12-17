import { useCallback, useEffect, useState } from 'react';

const API = '/api/admin/detection-performance';

export default function DetectionPerformancePanel({ analystToken = '' }) {
  const [metrics, setMetrics] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [latency, setLatency] = useState(2000);
  const [failureRate, setFailureRate] = useState(0.25);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const headers = {
    Authorization: `Bearer ${analystToken}`,
    'Content-Type': 'application/json',
  };

  const refresh = useCallback(async () => {
    if (!analystToken) {
      setError('An administrator access token is required.');
      setLoading(false);
      return;
    }

    try {
      const [metricResponse, alertResponse] = await Promise.all([
        fetch(`${API}/metrics`, { headers }),
        fetch(`${API}/alerts`, { headers }),
      ]);

      if (!metricResponse.ok || !alertResponse.ok) {
        throw new Error(`Monitoring API returned ${metricResponse.status}/${alertResponse.status}`);
      }

      const metricData = await metricResponse.json();
      const alertData = await alertResponse.json();

      setMetrics(metricData.metrics || []);
      setAlerts(alertData.alerts || []);
      setError('');
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [analystToken]);

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 15000);
    return () => clearInterval(timer);
  }, [refresh]);

  async function updateAlert(id, action) {
    try {
      const response = await fetch(`${API}/alerts/${id}/${action}`, {
        method: 'POST',
        headers,
      });
      if (!response.ok) throw new Error('Could not update alert.');
      await refresh();
    } catch (err) {
      setError(err.message);
    }
  }

  async function saveThresholds(event) {
    event.preventDefault();
    try {
      const response = await fetch(`${API}/thresholds`, {
        method: 'PATCH',
        headers,
        body: JSON.stringify({
          latency_threshold_ms: Number(latency),
          failure_rate_threshold: Number(failureRate),
        }),
      });
      if (!response.ok) throw new Error('Could not update thresholds.');
      await refresh();
    } catch (err) {
      setError(err.message);
    }
  }

  const card = 'rounded-xl border border-[var(--navy-line)] bg-[var(--navy-surface)] p-4';
  const value = 'mt-2 text-2xl font-bold text-[var(--cream)]';

  return (
    <section className="space-y-4" aria-label="Detection performance monitoring">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-xs uppercase tracking-widest text-[var(--saffron)]">System observability</p>
          <h2 className="text-xl font-bold text-[var(--cream)]">Detection Performance</h2>
          <p className="text-xs text-[var(--mist)]">Automatically refreshes every 15 seconds.</p>
        </div>
        <button onClick={refresh} className="rounded-lg border border-[var(--navy-line)] px-3 py-2 text-xs text-[var(--cream)]">
          Refresh
        </button>
      </div>

      {error && <p role="alert" className="rounded-lg bg-red-500/10 p-3 text-sm text-red-300">{error}</p>}

      {loading ? (
        <p className="text-sm text-[var(--mist)]">Loading performance metrics...</p>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <div className={card}>
              <p className="text-xs text-[var(--mist)]">Detection modules</p>
              <p className={value}>{metrics.length}</p>
            </div>
            <div className={card}>
              <p className="text-xs text-[var(--mist)]">Open alerts</p>
              <p className={value}>{alerts.filter(a => a.status === 'open').length}</p>
            </div>
            <div className={card}>
              <p className="text-xs text-[var(--mist)]">Average latency</p>
              <p className={value}>
                {metrics.length ? `${(metrics.reduce((s, m) => s + (m.avg_latency_ms || 0), 0) / metrics.length).toFixed(1)} ms` : '—'}
              </p>
            </div>
            <div className={card}>
              <p className="text-xs text-[var(--mist)]">Total observations</p>
              <p className={value}>{metrics.reduce((s, m) => s + (m.observations || 0), 0)}</p>
            </div>
          </div>

          <div className={card}>
            <h3 className="mb-3 font-semibold text-[var(--cream)]">Module performance</h3>
            {metrics.length === 0 ? (
              <p className="text-sm text-[var(--mist)]">No detection measurements recorded yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-[var(--mist)]">
                    <tr>
                      <th className="p-2">Module</th>
                      <th className="p-2">Avg latency</th>
                      <th className="p-2">Max latency</th>
                      <th className="p-2">Throughput/s</th>
                      <th className="p-2">Failure rate</th>
                      <th className="p-2">Availability</th>
                    </tr>
                  </thead>
                  <tbody>
                    {metrics.map(m => (
                      <tr key={m.module} className="border-t border-[var(--navy-line)] text-[var(--cream)]">
                        <td className="p-2 font-semibold">{m.module}</td>
                        <td className="p-2">{Number(m.avg_latency_ms || 0).toFixed(1)} ms</td>
                        <td className="p-2">{Number(m.max_latency_ms || 0).toFixed(1)} ms</td>
                        <td className="p-2">{Number(m.throughput_per_second || 0).toFixed(2)}</td>
                        <td className="p-2">{(Number(m.failure_rate || 0) * 100).toFixed(1)}%</td>
                        <td className="p-2">{m.availability ? 'Available' : 'Unavailable'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className={card}>
            <h3 className="mb-3 font-semibold text-[var(--cream)]">Performance alerts</h3>
            {alerts.length === 0 ? (
              <p className="text-sm text-[var(--mist)]">No alerts recorded.</p>
            ) : alerts.map(alert => (
              <div key={alert.id} className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--navy-line)] py-3">
                <div>
                  <p className="text-sm font-semibold text-[var(--cream)]">{alert.module} · {alert.type}</p>
                  <p className="text-xs text-[var(--mist)]">
                    {alert.status} · {alert.occurrences || 1} occurrence(s)
                  </p>
                </div>
                {alert.status === 'open' && (
                  <div className="flex gap-2">
                    <button onClick={() => updateAlert(alert.id, 'acknowledge')} className="rounded bg-amber-500/20 px-3 py-1.5 text-xs text-amber-200">
                      Acknowledge
                    </button>
                    <button onClick={() => updateAlert(alert.id, 'dismiss')} className="rounded bg-red-500/20 px-3 py-1.5 text-xs text-red-200">
                      Dismiss
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>

          <form onSubmit={saveThresholds} className={`${card} flex flex-wrap items-end gap-4`}>
            <div>
              <label className="mb-1 block text-xs text-[var(--mist)]">Latency threshold (ms)</label>
              <input type="number" min="0" value={latency} onChange={e => setLatency(e.target.value)} className="w-36 rounded border border-[var(--navy-line)] bg-transparent p-2 text-sm text-[var(--cream)]" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-[var(--mist)]">Failure rate threshold (0–1)</label>
              <input type="number" min="0" max="1" step="0.01" value={failureRate} onChange={e => setFailureRate(e.target.value)} className="w-36 rounded border border-[var(--navy-line)] bg-transparent p-2 text-sm text-[var(--cream)]" />
            </div>
            <button type="submit" className="rounded-lg bg-[var(--saffron)] px-4 py-2 text-xs font-bold text-black">
              Save thresholds
            </button>
          </form>
        </>
      )}
    </section>
  );
}
