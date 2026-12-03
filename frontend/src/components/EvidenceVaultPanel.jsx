import React, { useState } from "react";

export default function EvidenceVaultPanel({ apiBase = "" }) {
  const [filename, setFilename] = useState("");
  const [contentText, setContentText] = useState("");
  const [actor, setActor] = useState("victim-intake");
  const [record, setRecord] = useState(null);
  const [verification, setVerification] = useState(null);

  async function handleIntake(e) {
    e.preventDefault();
    const res = await fetch(`${apiBase}/api/evidence-vault/intake`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filename, content_text: contentText, actor }),
    });
    if (res.ok) {
      setRecord(await res.json());
      setVerification(null);
    }
  }

  async function handleVerify() {
    if (!record?.artifact_id) return;
    const res = await fetch(`${apiBase}/api/evidence-vault/${record.artifact_id}/verify`);
    if (res.ok) setVerification(await res.json());
  }

  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900 p-5 text-slate-100">
      <h2 className="text-lg font-semibold">Encrypted Evidence Vault &amp; Custody Ledger</h2>
      <form onSubmit={handleIntake} className="mt-4 grid gap-3">
        <input
          placeholder="Artifact filename (e.g. upi_receipt.txt)"
          value={filename}
          onChange={(e) => setFilename(e.target.value)}
          className="rounded border border-slate-700 bg-slate-800 px-3 py-2 text-sm"
        />
        <textarea
          placeholder="Artifact payload / metadata..."
          value={contentText}
          onChange={(e) => setContentText(e.target.value)}
          className="rounded border border-slate-700 bg-slate-800 px-3 py-2 text-sm"
          rows={3}
        />
        <button
          type="submit"
          className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-500"
        >
          Hash &amp; Seal Evidence
        </button>
      </form>

      {record && (
        <div className="mt-4 rounded-lg border border-slate-700 bg-slate-800/70 p-4 text-xs">
          <p className="font-mono">Artifact ID: {record.artifact_id}</p>
          <p className="mt-1 font-mono break-all">SHA-256: {record.artifact_sha256}</p>
          <button
            type="button"
            onClick={handleVerify}
            className="mt-3 rounded bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white"
          >
            Verify Custody Chain
          </button>
          {verification && (
            <p className="mt-2 text-emerald-300">
              Chain Valid: {String(verification.valid)} ({verification.event_count} events)
            </p>
          )}
        </div>
      )}
    </div>
  );
}
