import { useCallback, useEffect, useRef, useState } from 'react';
import { INCIDENTS_CHANGED_EVENT, fetchIncidentFeed } from '../../api';

// How often to re-fetch the feed. Changes in other tabs of this browser arrive instantly.
export const POLL_MS = 5 * 1000;

export default function useIncidentFeed({ enabled = true } = {}) {
  const [feed, setFeed] = useState(null);
  const [error, setError] = useState(null);
  const [now, setNow] = useState(() => Date.now());

  const requestSeqRef = useRef(0);

  const refresh = useCallback(async () => {
    const requestId = ++requestSeqRef.current;
    try {
      const next = await fetchIncidentFeed();
      // Drop superseded responses: a slower earlier poll must never
      // clobber state written by a newer refresh (e.g. post-edit).
      if (requestId !== requestSeqRef.current) return;
      setFeed(next);
      setError(null);
    } catch (e) {
      if (requestId !== requestSeqRef.current) return;
      setError(e.message);
    } finally {
      if (requestId === requestSeqRef.current) setNow(Date.now());
    }
  }, []);

  useEffect(() => {
    if (!enabled) return undefined;
    refresh();
    const id = setInterval(refresh, POLL_MS);
    window.addEventListener('storage', refresh);
    window.addEventListener(INCIDENTS_CHANGED_EVENT, refresh);
    return () => {
      clearInterval(id);
      requestSeqRef.current += 1;
      window.removeEventListener('storage', refresh);
      window.removeEventListener(INCIDENTS_CHANGED_EVENT, refresh);
    };
  }, [refresh, enabled]);

  // Provenance of the last successful fetch ('backend' | 'cached_offline' |
  // 'offline' | 'local', carried on the feed payload by incidentStore).
  const source = feed?.source || 'local';

  return { feed, error, now, refresh, source };
}
