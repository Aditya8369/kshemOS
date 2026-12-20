import { useEffect, useRef, useState } from 'react';
import { getSyncQueue, resolveConflict, INCIDENTS_CHANGED_EVENT } from '../../api';
import { planIncidentMerge } from '../../incidentDashboard';

const labels = {
  status: 'Status', severity: 'Severity', assigned_to: 'Assigned officer',
  linked_account: 'Linked account', notes: 'Note to append',
};

function display(value) {
  if (value === undefined) return 'Unavailable';
  return value || 'None';
}

export default function ConflictResolutionModal({ conflictItem, onClose }) {
  if (!conflictItem) return null;
  return <ConflictReview key={conflictItem.queueId} initial={conflictItem} onClose={onClose} />;
}

function ConflictReview({ initial, onClose }) {
  const [item, setItem] = useState(initial);
  return <Review key={item.operationId} item={item} onClose={onClose} onRefresh={setItem} />;
}

function Review({ item, onClose, onRefresh }) {
  const dialog = useRef(null);
  const [choices, setChoices] = useState({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const server = item.serverConflictData?.serverIncident || {};
  const { patch, conflicts } = planIncidentMerge(item.changes, server, item.baseSnapshot);
  const fields = Object.values(conflicts);
  const ready = fields.every(({ field }) => choices[field]);

  useEffect(() => {
    const element = dialog.current;
    element.showModal();
    return () => element.close();
  }, []);

  async function submit(mode) {
    setBusy(true);
    try {
      await resolveConflict(item.queueId, mode, choices, server.version);
      window.dispatchEvent(new Event(INCIDENTS_CHANGED_EVENT));
      const current = getSyncQueue().find(entry => entry.queueId === item.queueId);
      if (current?.status === 'conflict') {
        onRefresh(current);
        return;
      }
      onClose();
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <dialog ref={dialog} aria-labelledby="merge-title" onCancel={onClose}
      className="m-auto w-full max-w-xl rounded-xl border border-slate-600 bg-slate-950 p-6 text-slate-100 backdrop:bg-black/70">
      <h2 id="merge-title" className="text-xl font-semibold">Review incident {item.incidentId}</h2>
      <p className="my-3 text-sm text-slate-300">
        Original v{item.baseVersion} · HQ v{server.version ?? '?'}.
        Custom Merge keeps independent edits and applies your choices below.
      </p>
      {item.resolutions?.length > 0 && (
        <p role="alert" className="my-2 text-amber-300">HQ changed again. Review the latest values before retrying.</p>
      )}
      {Object.entries(patch).map(([field, value]) => (
        <p key={field} className="break-words py-1 text-emerald-300">{labels[field]} · {display(value)}</p>
      ))}
      {!fields.length && <p>Review the latest version before continuing.</p>}
      {fields.map(({ field, baseValue, localValue, serverValue }) => (
        <fieldset key={field} className="my-4 rounded-lg border border-slate-600 p-3">
          <legend className="px-1 font-semibold">{labels[field]}</legend>
          <p className="break-words text-sm text-slate-300">Original · {display(baseValue)}</p>
          {['local', 'server'].map(source => (
            <label key={source} className="block cursor-pointer break-words py-2">
              <input type="radio" name={field} disabled={busy} checked={choices[field] === source}
                onChange={() => setChoices(previous => ({ ...previous, [field]: source }))} />
              {source === 'local' ? ' Field · ' + display(localValue) : ' HQ · ' + display(serverValue)}
            </label>
          ))}
        </fieldset>
      ))}
      <p className="my-3 text-sm text-slate-300">Accept HQ Version discards all local edits, including notes. Keep Field Update uses your values for every conflict.</p>
      {error && <p role="alert" className="text-red-300">{error}</p>}
      <div className="mt-4 flex flex-wrap gap-3">
        <button disabled={busy || !ready} className="rounded bg-blue-600 px-3 py-2 disabled:opacity-50" onClick={() => submit('fields')}>Custom Merge</button>
        <button disabled={busy} onClick={() => submit('keep_mine')}>Keep Field Update</button>
        <button disabled={busy} onClick={() => submit('keep_server')}>Accept HQ Version</button>
        <button disabled={busy} onClick={onClose}>Cancel</button>
      </div>
    </dialog>
  );
}
