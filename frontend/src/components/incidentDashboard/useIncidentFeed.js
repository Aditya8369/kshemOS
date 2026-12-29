import { useCallback, useEffect, useRef, useState } from 'react';
import { INCIDENTS_CHANGED_EVENT, fetchIncidentFeed } from '../../api';

// How often to re-fetch the feed. Changes in other tabs of this browser arrive instantly.
export const POLL_MS = 5 * 1000;

export default function useIncidentFeed({ enabled = true } = {}) {
  const [feed, setFeed] = useState(null);
  const [error, setError] = useState(null);
  const [now, setNow] = useState(() => Date.now());
  const [wsConnected, setWsConnected] = useState(false);
  const [latestAlert, setLatestAlert] = useState(null);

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

    // Connect to /api/ws/officer-feed with automatic reconnect
    let ws = null;
    let reconnectTimer = null;
    let closed = false;

    function connectWs() {
      if (closed || typeof WebSocket === 'undefined') return;
      try {
        const apiBase = (import.meta.env.VITE_API_URL || window.location.origin).replace(/^http/, 'ws').replace(/\/$/, '');
        ws = new WebSocket(`${apiBase}/api/ws/officer-feed`);
        ws.onopen = () => setWsConnected(true);
        ws.onmessage = (evt) => {
          try {
            const msg = JSON.parse(evt.data);
            if (msg?.event_type === 'NEW_INCIDENT' || msg?.event_type === 'FREEZE_ACK') {
              setLatestAlert(msg);
              refresh();
            }
          } catch {
            // Ignore malformed frame
          }
        };
        ws.onclose = () => {
          setWsConnected(false);
          if (!closed) reconnectTimer = setTimeout(connectWs, 3000);
        };
        ws.onerror = () => ws?.close();
      } catch {
        setWsConnected(false);
      }
    }
    connectWs();

    return () => {
      closed = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (ws) ws.close();
      clearInterval(id);
      requestSeqRef.current += 1;
      window.removeEventListener('storage', refresh);
      window.removeEventListener(INCIDENTS_CHANGED_EVENT, refresh);
    };
  }, [refresh, enabled]);

  // Provenance of the last successful fetch ('backend' | 'cached_offline' |
  // 'offline' | 'local', carried on the feed payload by incidentStore).
  const source = feed?.source || 'local';

  return { feed, error, now, refresh, source, wsConnected, latestAlert };
}
