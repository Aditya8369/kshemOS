import React, { useState } from "react";

export default function NcrpComplaintWizard({ apiBase = "" }) {
  const [form, setForm] = useState({
    complainant_name: "",
    complainant_phone: "",
    incident_category: "UPI / Digital Arrest Fraud",
    incident_timestamp: "",
    amount_inr: "",
    utr_number: "",
    suspect_vpa_or_account: "",
    suspect_phone: "",
    summary: "",
  });
  const [packet, setPacket] = useState(null);
  const [error, setError] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    try {
      const res = await fetch(`${apiBase}/api/ncrp-drafter/draft`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...form, amount_inr: Number(form.amount_inr || 0) }),
      });
      if (!res.ok) throw new Error(`Drafting failed (${res.status})`);
      setPacket(await res.json());
    } catch (err) {
      setError(err.message || "Unable to draft complaint");
    }
  }

  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900 p-5 text-slate-100">
      <h2 className="text-lg font-semibold">1930 NCRP &amp; Cyber-Cell FIR Drafter</h2>
      <form onSubmit={handleSubmit} className="mt-4 grid gap-3 sm:grid-cols-2">
        <input
          placeholder="Complainant Name"
          value={form.complainant_name}
          onChange={(e) => setForm({ ...form, complainant_name: e.target.value })}
          className="rounded border border-slate-700 bg-slate-800 px-3 py-2 text-sm"
        />
        <input
          placeholder="Complainant Phone"
          value={form.complainant_phone}
          onChange={(e) => setForm({ ...form, complainant_phone: e.target.value })}
          className="rounded border border-slate-700 bg-slate-800 px-3 py-2 text-sm"
        />
        <input
          placeholder="Incident Timestamp (ISO / Date-Time)"
          value={form.incident_timestamp}
          onChange={(e) => setForm({ ...form, incident_timestamp: e.target.value })}
          className="rounded border border-slate-700 bg-slate-800 px-3 py-2 text-sm"
        />
        <input
          type="number"
          placeholder="Amount (INR)"
          value={form.amount_inr}
          onChange={(e) => setForm({ ...form, amount_inr: e.target.value })}
          className="rounded border border-slate-700 bg-slate-800 px-3 py-2 text-sm"
        />
        <input
          placeholder="UTR / Transaction Ref"
          value={form.utr_number}
          onChange={(e) => setForm({ ...form, utr_number: e.target.value })}
          className="rounded border border-slate-700 bg-slate-800 px-3 py-2 text-sm"
        />
        <input
          placeholder="Suspect VPA / Account"
          value={form.suspect_vpa_or_account}
          onChange={(e) => setForm({ ...form, suspect_vpa_or_account: e.target.value })}
          className="rounded border border-slate-700 bg-slate-800 px-3 py-2 text-sm"
        />
        <textarea
          placeholder="Incident summary..."
          value={form.summary}
          onChange={(e) => setForm({ ...form, summary: e.target.value })}
          className="sm:col-span-2 rounded border border-slate-700 bg-slate-800 px-3 py-2 text-sm"
          rows={3}
        />
        <button
          type="submit"
          className="sm:col-span-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500"
        >
          Generate 1930 / FIR Packet
        </button>
      </form>

      {error && <p className="mt-3 text-sm text-rose-400">{error}</p>}

      {packet && (
        <pre className="mt-4 whitespace-pre-wrap rounded-lg border border-slate-700 bg-slate-950 p-4 text-xs text-slate-200">
          {packet.narrative_text}
        </pre>
      )}
    </div>
  );
}
