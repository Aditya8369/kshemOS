import React, { useState } from "react";

function authHeaders() {
  const token =
    globalThis.sessionStorage?.getItem("kshemos.officer-api-token")?.trim() || "";
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export default function EvidenceVaultPanel({ apiBase = "" }) {
  const [filename, setFilename] = useState("");
  const [contentText, setContentText] = useState("");
  const [actor, setActor] = useState("victim-intake");
  const [record, setRecord] = useState(null);
  const [verification, setVerification] = useState(null);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  async function handleIntake(e) {
    e.preventDefault();
    setError("");
    try {
      const res = await fetch(`${apiBase}/api/evidence-vault/intake`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({ filename, content_text: contentText, actor }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Intake failed (${res.status})`);
      }
      setRecord(await res.json());
      setVerification(null);
    } catch (err) {
      setError(err.message || "Evidence intake failed.");
    }
  }

  async function handleVerify() {
    if (!record?.artifact_id) return;
    setError("");
    try {
      const res = await fetch(`${apiBase}/api/evidence-vault/${record.artifact_id}/verify`, {
        headers: { ...authHeaders() },
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Verification failed (${res.status})`);
      }
      setVerification(await res.json());
    } catch (err) {
      setError(err.message || "Custody verification failed.");
    }
  }

  async function handleCopyHash() {
    if (!record?.artifact_sha256) return;

    try {
      await navigator.clipboard.writeText(record.artifact_sha256);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setError("Unable to copy the SHA-256 hash. Please copy it manually.");
    }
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

      {error && (
        <p className="mt-3 text-sm text-red-300" role="alert">
          {error}
        </p>
      )}

      {record && (
        <div className="mt-4 rounded-lg border border-slate-700 bg-slate-800/70 p-4 text-xs">
          <p className="font-mono">Artifact ID: {record.artifact_id}</p>
          <p className="mt-1 font-mono break-all">SHA-256: {record.artifact_sha256}</p>
          <button
            type="button"
            onClick={handleCopyHash}
            className="mt-3 mr-2 rounded bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white"
          >
            {copied ? "Hash Copied!" : "Copy SHA-256"}
          </button>          <button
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
