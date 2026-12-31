import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  History,
  Inbox,
  RefreshCw,
  Trash2,
  X,
} from 'lucide-react';
import {
  clearOfflineData,
  clearSyncDiagnostics,
  clearSyncHistory,
  discardQueueItem,
  getSyncHistory,
  getSyncDiagnostics,
  getSyncQueue,
  getSecureDraftWriteStatus,
  isOnline,
  processSyncQueue,
  retryFailedSecureDraftWrites,
  retryQueueItem,
  ENCRYPTED_DRAFT_KEYS,
  INCIDENTS_CHANGED_EVENT,
  SECURE_DRAFT_WRITE_STATUS_CHANGED_EVENT,
  SYNC_STATUS_CHANGED_EVENT,
} from '../../api';
import { STATUS_LABEL } from './display';

export default function SyncQueueDrawer({ isOpen, onClose, onResolveConflict }) {
  const [activeTab, setActiveTab] = useState('queue');
  const [queue, setQueue] = useState(() => getSyncQueue());
  const [history, setHistory] = useState(() => getSyncHistory());
  const [diagnostics, setDiagnostics] = useState(() => getSyncDiagnostics());
  const [draftWriteStatus, setDraftWriteStatus] = useState(() =>
    getSecureDraftWriteStatus(ENCRYPTED_DRAFT_KEYS),
  );
  const [syncing, setSyncing] = useState(false);
  const [notice, setNotice] = useState(null);

  useEffect(() => {
    if (!isOpen) return undefined;

    const refreshFromSync = () => {
      setQueue(getSyncQueue());
      setHistory(getSyncHistory());
      setDiagnostics(getSyncDiagnostics());
      setDraftWriteStatus(getSecureDraftWriteStatus(ENCRYPTED_DRAFT_KEYS));
    };

    refreshFromSync();
    globalThis.addEventListener?.(SYNC_STATUS_CHANGED_EVENT, refreshFromSync);
    globalThis.addEventListener?.(
      SECURE_DRAFT_WRITE_STATUS_CHANGED_EVENT,
      refreshFromSync,
    );

    return () => {
      globalThis.removeEventListener?.(SYNC_STATUS_CHANGED_EVENT, refreshFromSync);
      globalThis.removeEventListener?.(
        SECURE_DRAFT_WRITE_STATUS_CHANGED_EVENT,
        refreshFromSync,
      );
    };
  }, [isOpen]);

  if (!isOpen) return null;

  function refresh() {
    setQueue(getSyncQueue());
    setHistory(getSyncHistory());
    setDiagnostics(getSyncDiagnostics());
    setDraftWriteStatus(getSecureDraftWriteStatus(ENCRYPTED_DRAFT_KEYS));
  }

  async function handleSyncAll() {
    if (!isOnline()) return;
    setSyncing(true);
    try {
      await processSyncQueue();
      refresh();
      globalThis.dispatchEvent?.(new Event(INCIDENTS_CHANGED_EVENT));
    } finally {
      setSyncing(false);
    }
  }

  async function handleRetry(queueId) {
    await retryQueueItem(queueId);
    refresh();
    globalThis.dispatchEvent?.(new Event(INCIDENTS_CHANGED_EVENT));
  }

  function handleDiscard(queueId) {
    discardQueueItem(queueId);
    refresh();
    globalThis.dispatchEvent?.(new Event(INCIDENTS_CHANGED_EVENT));
  }

  function handleClearHistory() {
    clearSyncHistory();
    refresh();
  }

  function handleClearDiagnostics() {
    clearSyncDiagnostics();
    refresh();
  }

  async function handleRetryDraftWrites() {
    await retryFailedSecureDraftWrites(ENCRYPTED_DRAFT_KEYS);
    refresh();
  }

  async function handleWipeDevice() {
    const confirmed = globalThis.confirm?.(
      'Sign out and erase all local field drafts, sync history, sync diagnostics, and cached incidents from this device?',
    );

    if (globalThis.confirm && !confirmed) return;

    const result = await clearOfflineData('logout');
    refresh();
    globalThis.dispatchEvent?.(new Event(INCIDENTS_CHANGED_EVENT));
    setNotice(result.message);
  }

  const draftStorageUnavailable =
    draftWriteStatus.status === 'failed' || draftWriteStatus.status === 'memory_only';
  const draftStoragePending = draftWriteStatus.status === 'pending';

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="outbox-drawer-title"
      className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-sm animate-fade-in"
    >
      <div className="bg-[var(--navy)] border-l border-[var(--navy-line)] w-full max-w-lg h-full p-6 shadow-2xl flex flex-col justify-between text-white overflow-hidden">
        {/* Top Header */}
        <div className="space-y-4">
          <div className="flex items-center justify-between border-b border-[var(--navy-line)] pb-3">
            <div className="flex items-center gap-2">
              <Inbox size={20} className="text-[var(--saffron)]" />
              <div>
                <h2 id="outbox-drawer-title" className="font-display font-semibold text-lg">
                  Field Outbox & Sync Center
                </h2>
                <div className="text-xs text-[var(--mist)]">Reliable offline queue for field operations</div>
              </div>
            </div>
            <button
              onClick={onClose}
              className="p-1 rounded-full text-[var(--mist)] hover:text-white hover:bg-[var(--navy-line)]"
            >
              <X size={20} />
            </button>
          </div>

          {/* Navigation Tabs */}
          <div className="flex gap-2">
            <button
              onClick={() => setActiveTab('queue')}
              className={`flex-1 py-2 text-xs font-semibold rounded-xl border transition-colors flex items-center justify-center gap-1.5 ${
                activeTab === 'queue'
                  ? 'bg-[var(--saffron)] text-[var(--ink)] border-[var(--saffron)] font-bold'
                  : 'bg-[var(--ink)] border-[var(--navy-line)] text-[var(--mist)] hover:text-white'
              }`}
            >
              <Inbox size={14} />
              <span>Pending Queue ({queue.length})</span>
            </button>
            <button
              onClick={() => setActiveTab('history')}
              className={`flex-1 py-2 text-xs font-semibold rounded-xl border transition-colors flex items-center justify-center gap-1.5 ${
                activeTab === 'history'
                  ? 'bg-[var(--saffron)] text-[var(--ink)] border-[var(--saffron)] font-bold'
                  : 'bg-[var(--ink)] border-[var(--navy-line)] text-[var(--mist)] hover:text-white'
              }`}
            >
              <History size={14} />
              <span>Sync Audit Log ({history.length})</span>
            </button>
            <button
              onClick={() => setActiveTab('diagnostics')}
              className={`flex-1 py-2 text-xs font-semibold rounded-xl border transition-colors flex items-center justify-center gap-1.5 ${
                activeTab === 'diagnostics'
                  ? 'bg-[var(--saffron)] text-[var(--ink)] border-[var(--saffron)] font-bold'
                  : 'bg-[var(--ink)] border-[var(--navy-line)] text-[var(--mist)] hover:text-white'
              }`}
            >
              <Clock size={14} />
              <span>Diagnostics ({diagnostics.length})</span>
            </button>
          </div>
        </div>

        {/* Tab Content List */}
        <div className="flex-1 overflow-y-auto py-4 space-y-3">
          {draftWriteStatus.status !== 'saved' && (
            <div
              role={draftWriteStatus.status === 'failed' ? 'alert' : 'status'}
              className={`rounded-xl border p-3 text-xs space-y-2 ${
                draftWriteStatus.status === 'failed'
                  ? 'bg-rose-950/40 border-rose-500/60 text-rose-200'
                  : 'bg-amber-950/40 border-amber-500/60 text-amber-200'
              }`}
            >
              <div className="font-semibold">
                {draftWriteStatus.status === 'failed'
                  ? draftWriteStatus.category === 'quota'
                    ? 'Encrypted draft storage is full.'
                    : 'Encrypted draft storage failed.'
                  : draftWriteStatus.status === 'memory_only'
                    ? 'Encrypted draft storage is unavailable.'
                    : 'Saving encrypted drafts.'}
              </div>
              <p>
                {draftWriteStatus.status === 'failed'
                  ? draftWriteStatus.category === 'quota'
                    ? 'Free browser storage, copy important work, then retry. Existing drafts were not deleted; newest changes may only be in memory.'
                    : 'Check browser storage availability, copy important work, then retry. Existing drafts were not deleted; newest changes may only be in memory.'
                  : draftWriteStatus.status === 'memory_only'
                    ? 'Offline drafts exist only for this page session and may be lost when it closes.'
                    : 'Keep this page open until encrypted storage confirms the writes.'}
              </p>
              {draftWriteStatus.status === 'failed' && (
                <button
                  type="button"
                  onClick={handleRetryDraftWrites}
                  className="px-3 py-1.5 bg-rose-600 hover:bg-rose-500 text-white font-semibold rounded-lg transition-colors"
                >
                  Retry encrypted save
                </button>
              )}
            </div>
          )}
          {activeTab === 'queue' ? (
            queue.length === 0 ? (
              <div className="py-16 text-center text-sm text-[var(--mist)] space-y-2">
                <CheckCircle2 size={32} className="mx-auto text-emerald-400 opacity-80" />
                <div>Outbox is empty.</div>
                <div className="text-xs text-[var(--mist)]/70">
                  All status updates and notes are verified and synced with Command Center.
                </div>
              </div>
            ) : (
              <>
                {/* Truth-in-State Disclaimer Notice */}
                <div
                  role="status"
                  className="bg-amber-950/30 border border-amber-500/40 rounded-xl p-3 text-xs text-amber-200/90 space-y-1"
                >
                  <div className="flex items-center gap-1.5 font-semibold text-amber-300">
                    <AlertTriangle size={13} aria-hidden="true" />
                    <span>
                      {draftWriteStatus.status === 'failed'
                        ? 'Encrypted Draft Storage Failed'
                        : draftWriteStatus.status === 'memory_only'
                          ? 'Session-only Draft Storage'
                          : draftWriteStatus.status === 'pending'
                            ? 'Saving Encrypted Drafts'
                            : 'Local Device Storage Only'}
                    </span>
                  </div>
                  <p className="text-[11px] leading-relaxed text-[var(--mist)]">
                    {draftStorageUnavailable
                      ? 'Items in this outbox may not be durably stored. Keep this page open and resolve the storage warning before leaving.'
                      : draftStoragePending
                        ? 'Encrypted writes are still in progress. Keep this page open until saving completes.'
                        : <>Items in this outbox are <strong>stored locally on this device only</strong>. They have <strong>not</strong> reached Headquarters until successfully confirmed by the server.</>}
                  </p>
                </div>

                {queue.map((item) => (
                  <div
                    key={item.queueId}
                    className={`bg-[var(--ink)] border rounded-2xl p-4 space-y-2.5 text-xs ${
                      item.status === 'conflict'
                        ? 'border-rose-500/80 ring-1 ring-rose-500/40'
                        : item.status === 'failed'
                        ? 'border-amber-500/70'
                        : 'border-[var(--navy-line)]'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-white">
                        {item.action === 'create' ? 'New Field Incident' : `Update · ${item.incidentId}`}
                      </span>
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-mono uppercase font-bold flex items-center gap-1 ${
                          item.status === 'conflict'
                            ? 'bg-rose-500/20 text-rose-300 border border-rose-500'
                            : item.status === 'failed'
                            ? 'bg-amber-500/20 text-amber-300 border border-amber-500'
                            : item.status === 'syncing'
                            ? 'bg-blue-500/20 text-blue-300 border border-blue-500'
                            : 'bg-yellow-500/20 text-yellow-300 border border-yellow-500/50'
                        }`}
                        aria-label={`Queue Status: ${item.status}. ${
                          item.status === 'conflict'
                            ? 'Conflict with server'
                            : item.status === 'pending' && draftStorageUnavailable
                              ? 'Encrypted draft storage needs attention'
                              : item.status === 'pending' && draftStoragePending
                                ? 'Encrypted draft write is pending'
                                : item.status === 'failed'
                                  ? 'Sync failed; draft remains in the queue'
                                  : 'Saved locally, not yet at headquarters'
                        }`}
                      >
                        {item.status === 'syncing' && <RefreshCw size={10} className="animate-spin" aria-hidden="true" />}
                        {item.status === 'conflict' && <AlertTriangle size={10} aria-hidden="true" />}
                        {item.status === 'pending' && <Clock size={10} aria-hidden="true" />}
                        <span className="text-[9px] opacity-75">
                          {item.status === 'pending' && draftStorageUnavailable
                            ? '[STORAGE ISSUE]'
                            : item.status === 'pending' && draftStoragePending
                              ? '[SAVING]'
                              : item.status === 'conflict'
                            ? '[CONFLICT]'
                            : item.status === 'failed'
                            ? '[FAILED]'
                            : item.status === 'syncing'
                            ? '[SYNCING]'
                            : '[LOCAL ONLY]'}
                        </span>
                        <span>
                          {item.status === 'pending' && draftStorageUnavailable
                            ? 'Storage issue'
                            : item.status === 'pending' && draftStoragePending
                              ? 'Saving'
                              : item.status === 'pending'
                                ? 'Queued'
                                : item.status}
                        </span>
                      </span>
                    </div>

                    {/* Truth-in-State Item Line */}
                    <div className="text-[10px] font-mono">
                      {item.status === 'conflict' ? (
                        <span className="text-rose-300 font-semibold">
                          ⚠️ HQ conflict: Server has differing version. Review required.
                        </span>
                      ) : draftWriteStatus.status === 'failed' ||
                        draftWriteStatus.status === 'memory_only' ? (
                        <span className="text-rose-300 font-semibold">
                          Encrypted draft storage needs attention; see the warning above before leaving this page.
                        </span>
                      ) : draftWriteStatus.status === 'pending' ? (
                        <span className="text-amber-300/80">
                          Encrypted save is in progress; keep this page open until it completes.
                        </span>
                      ) : (
                        <span className="text-amber-300/80">
                          ℹ️ Stored locally on device &bull; Not confirmed by HQ
                        </span>
                      )}
                    </div>

                    {/* Changes Summary */}
                    <div className="space-y-1 bg-[var(--navy)]/60 p-2.5 rounded-xl text-[11px] text-[var(--mist)]">
                      {item.changes?.status && (
                        <div>
                          Status: <span className="text-white font-medium capitalize">{STATUS_LABEL[item.changes.status] || item.changes.status}</span>
                        </div>
                      )}
                      {item.changes?.severity && (
                        <div>
                          Severity: <span className="text-white font-medium capitalize">{item.changes.severity}</span>
                        </div>
                      )}
                      {item.changes?.assigned_to != null && (
                        <div>
                          Assignee: <span className="text-white font-mono">{item.changes.assigned_to || '(Unassigned)'}</span>
                        </div>
                      )}
                      {item.changes?.notes && (
                        <div>
                          Note: <span className="text-white italic">"{item.changes.notes}"</span>
                        </div>
                      )}
                      {item.input?.description && (
                        <div className="line-clamp-2">
                          Description: <span className="text-white">{item.input.description}</span>
                        </div>
                      )}
                    </div>

                    {item.error && (
                      <div className="p-2 bg-rose-950/40 border border-rose-500/40 rounded-xl text-rose-300 text-[11px]">
                        {item.error}
                      </div>
                    )}

                    {/* Item Actions */}
                    <div className="flex items-center justify-between pt-1 text-[11px]">
                      <span className="text-[var(--mist)] font-mono text-[10px]">
                        Queued {new Date(item.queuedAt).toLocaleTimeString()}
                      </span>

                      <div className="flex items-center gap-2">
                        {item.status === 'conflict' ? (
                          <button
                            onClick={() => {
                              onClose();
                              onResolveConflict(item);
                            }}
                            className="px-2.5 py-1 bg-rose-500 hover:bg-rose-600 text-white font-semibold rounded-lg transition-colors cursor-pointer shadow-sm"
                          >
                            Resolve Conflict
                          </button>
                        ) : (
                          <button
                            onClick={() => handleRetry(item.queueId)}
                            className="px-2.5 py-1 bg-[var(--navy-line)] text-white hover:text-[var(--saffron)] rounded-lg transition-colors cursor-pointer"
                          >
                            Retry
                          </button>
                        )}
                        <button
                          onClick={() => handleDiscard(item.queueId)}
                          className="p-1 text-[var(--mist)] hover:text-rose-400 transition-colors cursor-pointer"
                          title="Discard this local change"
                          aria-label="Discard local change"
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </>
            )
          ) : activeTab === 'history' ? (
            history.length === 0 ? (
              <div className="py-16 text-center text-sm text-[var(--mist)]">
                No sync history recorded yet.
              </div>
            ) : (
              <div className="space-y-2">
                <div className="flex justify-between items-center pb-1">
                  <span className="text-[11px] text-[var(--mist)]">Recent successful pushes</span>
                  <button
                    onClick={handleClearHistory}
                    className="text-[11px] text-[var(--mist)] hover:text-white underline"
                  >
                    Clear log
                  </button>
                </div>
                {history.map((record, index) => (
                  <div
                    key={index}
                    className="bg-[var(--ink)] border border-emerald-900/40 rounded-xl p-3 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-emerald-400 font-semibold flex items-center gap-1">
                        <CheckCircle2 size={12} />
                        {record.incidentId || record.confirmedIncident?.id || 'Report Intake'}
                      </span>
                      <span className="text-[10px] text-[var(--mist)] font-mono">
                        {new Date(record.syncedAt).toLocaleTimeString()}
                      </span>
                    </div>
                    <div className="text-[11px] text-[var(--mist)]">
                      {record.resolution ? (
                        record.resolution === 'already_current' ? 'Already current at HQ' : 'Kept HQ version without writing'
                      ) : (
                        <>
                          {record.resolutions?.length > 0 && 'Merged · '}
                          {record.changes?.status && `Status: ${STATUS_LABEL[record.changes.status] || record.changes.status} · `}
                          {record.changes?.assigned_to && `Assigned: ${record.changes.assigned_to} · `}
                          Confirmed on HQ server (v{record.confirmedIncident?.version || 1})
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )
          ) : (
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2 pb-1">
                <div className="text-[11px] text-[var(--mist)]">
                  Bounded, encrypted replay metadata. Incident content and raw errors are excluded.
                </div>
                <button
                  onClick={handleClearDiagnostics}
                  disabled={diagnostics.length === 0}
                  className="text-[11px] text-[var(--mist)] hover:text-white underline disabled:opacity-40 disabled:no-underline"
                >
                  Clear diagnostics
                </button>
              </div>
              {diagnostics.length === 0 ? (
                <div className="py-16 text-center text-sm text-[var(--mist)]">
                  No sync diagnostics recorded yet.
                </div>
              ) : (
                diagnostics.slice().reverse().map((record, index) => (
                  <div
                    key={`${record.queueId}-${record.timestamp}-${index}`}
                    className={`bg-[var(--ink)] border rounded-xl p-3 text-xs space-y-1 ${
                      record.outcome === 'conflict_requires_resolution'
                        ? 'border-rose-900/60'
                        : 'border-[var(--navy-line)]'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-white capitalize">
                        {record.outcome.replace(/_/g, ' ')}
                      </span>
                      <span className="text-[10px] text-[var(--mist)] font-mono">
                        {new Date(record.timestamp).toLocaleString()}
                      </span>
                    </div>
                    <div className="text-[11px] text-[var(--mist)]">
                      {record.action} · {record.fromStatus} → {record.toStatus} · Retry count: {record.retryCount}
                    </div>
                    <div className="text-[10px] text-[var(--mist)]/80 font-mono">
                      Operation {record.queueId.slice(-8)}
                      {record.errorCategory && ` · ${record.errorCategory.replace(/_/g, ' ')}`}
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </div>

        {/* Bottom Drawer Bar */}
        <div className="pt-3 border-t border-[var(--navy-line)] space-y-2">
          {notice && (
            <div
              role="status"
              className="text-[11px] text-emerald-300 bg-emerald-950/40 border border-emerald-800/50 rounded-lg px-2.5 py-1.5"
            >
              {notice}
            </div>
          )}
          <div className="flex items-center justify-between gap-3">
            <div className="text-xs text-[var(--mist)]">
              {isOnline() ? '🟢 HQ Backend reachable' : '🟡 Field offline mode'}
            </div>
            <div className="flex items-center gap-3">
              <button
                onClick={handleWipeDevice}
                className="text-[11px] text-[var(--mist)] hover:text-rose-300 underline"
                title="Erase local drafts, sync history, diagnostics, and cached incidents"
              >
                Sign out &amp; wipe device data
              </button>
              {activeTab === 'queue' && queue.length > 0 && (
                <button
                  onClick={handleSyncAll}
                  disabled={!isOnline() || syncing}
                  className="px-4 py-2 bg-[var(--saffron)] text-[var(--ink)] font-semibold text-xs rounded-full hover:brightness-110 disabled:opacity-40 transition-all flex items-center gap-1.5"
                >
                  <RefreshCw size={13} className={syncing ? 'animate-spin' : ''} />
                  <span>{syncing ? 'Syncing Outbox…' : 'Sync All Pending'}</span>
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}