import { useRef, useState } from 'react';
import { FileJson, FileSpreadsheet, Upload, Database, AlertCircle, CheckCircle2 } from 'lucide-react';
import {
  parseJsonDataset,
  mergeDatasetRecords,
  exportDatasetJson,
  exportDatasetCsv,
  saveCustomDataset,
} from '../utils/datasetManager';

function downloadFile(content, filename, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export default function DatasetManager({ records, baseRecords = [], onImport }) {
  const inputRef = useRef(null);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  async function handleImport(event) {
    const file = event.target.files?.[0];
    if (!file) return;

    setMessage('');
    setError('');

    try {
      if (!file.name.toLowerCase().endsWith('.json')) {
        throw new Error('Please select a .json dataset file.');
      }

      const text = await file.text();
      const incoming = parseJsonDataset(text);
      const result = mergeDatasetRecords(records, incoming);

      const baseIds = new Set(baseRecords.map((record) => record.id.toLowerCase()));
      const customRecords = result.records.filter(
        (record) => !baseIds.has(record.id.toLowerCase())
      );
      saveCustomDataset(customRecords);
      onImport(customRecords);

      setMessage(
        `Import successful: ${result.added} added, ${result.skipped} duplicate(s) skipped.`
      );
    } catch (err) {
      setError(err.message || 'Dataset import failed.');
    } finally {
      event.target.value = '';
    }
  }

  return (
    <section className="rounded-2xl border border-[var(--paper-line)] bg-white p-5 shadow-sm space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="rounded-xl bg-blue-50 p-2.5 text-blue-700">
            <Database size={21} />
          </div>
          <div>
            <h3 className="font-bold text-[var(--ink-text)]">Dataset Import & Export</h3>
            <p className="text-xs text-[var(--ink-muted)]">
              Manage custom scam examples without modifying the built-in dataset.
            </p>
          </div>
        </div>
        <span className="rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-700">
          {records.length} total examples
        </span>
      </div>

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          className="inline-flex items-center gap-2 rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-800"
        >
          <Upload size={16} /> Import JSON
        </button>
        <input
          ref={inputRef}
          type="file"
          accept=".json,application/json"
          className="hidden"
          onChange={handleImport}
        />

        <button
          type="button"
          onClick={() => downloadFile(exportDatasetJson(records), 'scam-dataset.json', 'application/json')}
          className="inline-flex items-center gap-2 rounded-lg border border-[var(--paper-line)] px-4 py-2.5 text-sm font-semibold text-[var(--ink-text)] hover:bg-slate-50"
        >
          <FileJson size={16} /> Export JSON
        </button>

        <button
          type="button"
          onClick={() => downloadFile(exportDatasetCsv(records), 'scam-dataset.csv', 'text/csv;charset=utf-8')}
          className="inline-flex items-center gap-2 rounded-lg border border-[var(--paper-line)] px-4 py-2.5 text-sm font-semibold text-[var(--ink-text)] hover:bg-slate-50"
        >
          <FileSpreadsheet size={16} /> Export CSV
        </button>
      </div>

      {message && (
        <p role="status" className="flex items-center gap-2 text-sm text-green-700">
          <CheckCircle2 size={16} /> {message}
        </p>
      )}
      {error && (
        <p role="alert" className="flex items-start gap-2 text-sm text-red-700">
          <AlertCircle size={16} className="mt-0.5 shrink-0" /> {error}
        </p>
      )}
      <p className="text-xs text-[var(--ink-muted)]">
        Imports are validated before saving. Duplicate IDs are never overwritten, and the original examples remain unchanged.
      </p>
    </section>
  );
}

