import { useCallback, useEffect, useState } from 'react';

const API = import.meta.env.VITE_API_URL || '';

function authHeaders() {
  const token = sessionStorage.getItem('kshemos.officer-api-token') || '';
  return {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

export default function SecurityCampaignPanel() {
  const [campaigns, setCampaigns] = useState([]);
  const [history, setHistory] = useState([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');

  const refresh = useCallback(async () => {
    try {
      const headers = authHeaders();
      const [campaignResponse, auditResponse] = await Promise.all([
        fetch(`${API}/api/security-events/campaigns`, { headers }),
        fetch(`${API}/api/security-events/audit`, { headers }),
      ]);

      if (!campaignResponse.ok || !auditResponse.ok) {
        throw new Error('Unable to load security campaigns. Check admin access.');
      }

      const campaignData = await campaignResponse.json();
      const auditData = await auditResponse.json();

      setCampaigns(campaignData.campaigns || []);
      setHistory(auditData.history || []);
      setError('');
    } catch (err) {
      setError(err.message || 'Security campaign service unavailable.');
    }
  }, []);

  useEffect(() => {
    refresh();
    const timer = window.setInterval(refresh, 15000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  async function review(campaignId, action) {
    setBusy(campaignId);
    try {
      const response = await fetch(
        `${API}/api/security-events/campaigns/${encodeURIComponent(campaignId)}/review`,
        {
          method: 'POST',
          headers: authHeaders(),
          body: JSON.stringify({ action, notes: `Reviewed from admin dashboard: ${action}` }),
        },
      );

      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.detail || 'Campaign review failed.');
      }

      await refresh();
    } catch (err) {
      setError(err.message || 'Review failed.');
    } finally {
      setBusy('');
    }
  }

  return (
    <section className="rounded-xl border border-[var(--navy-line)] bg-[var(--navy-surface)] p-4 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-[var(--cream)]">
            Security Event Correlation
          </h2>
          <p className="text-xs text-[var(--mist)]">
            Correlated security events, coordinated campaigns and review history.
          </p>
        </div>
        <button
          type="button"
          onClick={refresh}
          className="rounded-lg border border-[var(--navy-line)] px-3 py-2 text-xs text-[var(--cream)] hover:bg-white/5"
        >
          Refresh
        </button>
      </div>

      {error && (
        <p role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">
          {error}
        </p>
      )}

      <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
        <div className="rounded-lg bg-white/5 p-3">
          <p className="text-xs text-[var(--mist)]">Total campaigns</p>
          <p className="text-2xl font-bold text-[var(--cream)]">{campaigns.length}</p>
        </div>
        <div className="rounded-lg bg-white/5 p-3">
          <p className="text-xs text-[var(--mist)]">Pending review</p>
          <p className="text-2xl font-bold text-amber-400">
            {campaigns.filter((item) => item.status === 'PENDING_REVIEW').length}
          </p>
        </div>
        <div className="rounded-lg bg-white/5 p-3">
          <p className="text-xs text-[var(--mist)]">Audit entries</p>
          <p className="text-2xl font-bold text-[var(--cream)]">{history.length}</p>
        </div>
      </div>

      {campaigns.length === 0 ? (
        <p className="py-6 text-center text-sm text-[var(--mist)]">
          No correlated campaigns detected yet.
        </p>
      ) : (
        <div className="space-y-3">
          {campaigns.map((campaign) => (
            <article
              key={campaign.campaign_id}
              className="rounded-lg border border-[var(--navy-line)] p-3 space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono text-xs text-[var(--cream)]">
                  {campaign.campaign_id}
                </span>
                <span className="rounded-full bg-white/10 px-2 py-1 text-xs text-[var(--cream)]">
                  {campaign.status}
                </span>
              </div>

              <div className="grid grid-cols-2 md:grid-cols-3 gap-2 text-xs">
                <div>
                  <p className="text-[var(--mist)]">Confidence</p>
                  <p className="text-base font-semibold text-amber-300">
                    {Math.round((campaign.confidence || 0) * 100)}%
                  </p>
                </div>
                <div>
                  <p className="text-[var(--mist)]">Events</p>
                  <p className="text-base font-semibold text-[var(--cream)]">
                    {(campaign.event_ids || []).length}
                  </p>
                </div>
                <div>
                  <p className="text-[var(--mist)]">First detected</p>
                  <p className="text-[var(--cream)]">
                    {campaign.first_seen ? new Date(campaign.first_seen).toLocaleString() : '—'}
                  </p>
                </div>
              </div>

              <div>
                <p className="mb-2 text-xs font-semibold text-[var(--mist)]">Attack timeline</p>
                <ol className="space-y-2 border-l border-[var(--navy-line)] pl-3">
                  {(campaign.timeline || []).map((event) => (
                    <li key={event.event_id} className="text-xs text-[var(--cream)]">
                      <span className="font-semibold">{event.event_type}</span>
                      <span className="text-[var(--mist)]"> · {event.source}</span>
                      <p className="text-[var(--mist)]">
                        {new Date(event.occurred_at).toLocaleString()}
                      </p>
                    </li>
                  ))}
                </ol>
              </div>

              {campaign.status === 'PENDING_REVIEW' && (
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={busy === campaign.campaign_id}
                    onClick={() => review(campaign.campaign_id, 'confirm')}
                    className="rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white disabled:opacity-50"
                  >
                    Confirm campaign
                  </button>
                  <button
                    type="button"
                    disabled={busy === campaign.campaign_id}
                    onClick={() => review(campaign.campaign_id, 'dismiss')}
                    className="rounded-lg border border-red-500/40 px-3 py-2 text-xs text-red-300 disabled:opacity-50"
                  >
                    Dismiss
                  </button>
                </div>
              )}
            </article>
          ))}
        </div>
      )}

      <div className="border-t border-[var(--navy-line)] pt-3">
        <h3 className="mb-2 text-sm font-semibold text-[var(--cream)]">Review audit history</h3>
        {history.length === 0 ? (
          <p className="text-xs text-[var(--mist)]">No review actions recorded.</p>
        ) : (
          <div className="space-y-2">
            {[...history].reverse().slice(0, 10).map((entry, index) => (
              <div key={`${entry.campaign_id}-${entry.timestamp}-${index}`} className="text-xs text-[var(--mist)]">
                <span className="text-[var(--cream)]">{entry.action}</span>
                {' '}· {entry.actor} · {entry.campaign_id}
                <p>{new Date(entry.timestamp).toLocaleString()}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
