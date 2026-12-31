import { useState } from "react";
import { generateSafetyCardLocally } from "../safetyCardTemplates";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

function downloadHtmlFile(content, filename) {
    const blob = new Blob([content], { type: "text/html" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
    URL.revokeObjectURL(url);
}

export default function SafetyCardGenerator() {
    const [householdLabel, setHouseholdLabel] = useState("Family Emergency Safety Sheet");
    const [bankHelpline, setBankHelpline] = useState("1800-1234 / Back of Debit Card");
    const [layout, setLayout] = useState("poster");
    const [contacts, setContacts] = useState([
        { name: "Rohan Deshmukh", relation: "Son", phone: "+91-9822011223" },
        { name: "Meera Deshmukh", relation: "Daughter", phone: "+91-9822044556" },
    ]);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [bundle, setBundle] = useState(() =>
        generateSafetyCardLocally({
            householdLabel: "Family Emergency Safety Sheet",
            primaryBankHelpline: "1800-1234 / Back of Debit Card",
            familyContacts: [
                { name: "Rohan Deshmukh", relation: "Son", phone: "+91-9822011223" },
                { name: "Meera Deshmukh", relation: "Daughter", phone: "+91-9822044556" },
            ],
            layout: "poster",
        })
    );

    function updateContact(index, field, value) {
        setContacts((prev) =>
            prev.map((c, idx) => (idx === index ? { ...c, [field]: value } : c))
        );
    }

    function addContact() {
        if (contacts.length >= 5) return;
        setContacts((prev) => [...prev, { name: "", relation: "Family", phone: "" }]);
    }

    function removeContact(index) {
        if (contacts.length <= 1) return;
        setContacts((prev) => prev.filter((_, idx) => idx !== index));
    }

    async function handleGenerate(e) {
        e.preventDefault();
        const payload = {
            household_label: householdLabel,
            primary_bank_helpline: bankHelpline,
            layout,
            family_contacts: contacts,
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/safety-cards/generate`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload),
                });
                if (res.ok) {
                    setBundle(await res.json());
                    setEngineMode("backend");
                    setLoading(false);
                    return;
                }
            } catch {
                setEngineMode("local");
            }
            setLoading(false);
        }

        setBundle(
            generateSafetyCardLocally({
                householdLabel,
                primaryBankHelpline: bankHelpline,
                familyContacts: contacts,
                layout,
            })
        );
        setEngineMode("local");
    }

    const { card } = bundle;

    return (
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-amber-500/20 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-amber-300">
                        Offline Print-Ready Safety Collateral
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Printable Safety Poster & Pocket Wallet-Card Generator
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Generate self-contained, high-contrast HTML/CSS emergency cards with 1930, Sanchar Saathi, family contacts, and the top 5 red-flag checks.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Renderer: {engineMode === "backend" ? "FastAPI Live" : "Local Templates"}
                </span>
            </div>

            <form onSubmit={handleGenerate} className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Household / Senior Label
                        </label>
                        <input
                            type="text"
                            value={householdLabel}
                            onChange={(e) => setHouseholdLabel(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Primary Bank Helpline
                        </label>
                        <input
                            type="text"
                            value={bankHelpline}
                            onChange={(e) => setBankHelpline(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Default Print Layout
                        </label>
                        <select
                            value={layout}
                            onChange={(e) => setLayout(e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                        >
                            <option value="poster">A4 Large-Font Wall Poster</option>
                            <option value="wallet">CR80 Pocket Wallet Card (Front/Back)</option>
                        </select>
                    </div>
                </div>

                <div className="space-y-2.5">
                    <div className="flex items-center justify-between">
                        <span className="text-xs font-bold uppercase tracking-wider text-slate-300">
                            Trusted Family Emergency Contacts ({contacts.length}/5)
                        </span>
                        {contacts.length < 5 && (
                            <button
                                type="button"
                                onClick={addContact}
                                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1 text-xs font-semibold text-cyan-300 hover:border-cyan-500"
                            >
                                + Add Contact
                            </button>
                        )}
                    </div>

                    {contacts.map((c, idx) => (
                        <div key={idx} className="grid grid-cols-1 gap-2 sm:grid-cols-12">
                            <input
                                type="text"
                                placeholder="Name"
                                value={c.name}
                                onChange={(e) => updateContact(idx, "name", e.target.value)}
                                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white sm:col-span-4"
                            />
                            <input
                                type="text"
                                placeholder="Relation"
                                value={c.relation}
                                onChange={(e) => updateContact(idx, "relation", e.target.value)}
                                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white sm:col-span-3"
                            />
                            <input
                                type="text"
                                placeholder="Phone Number"
                                value={c.phone}
                                onChange={(e) => updateContact(idx, "phone", e.target.value)}
                                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-xs text-white sm:col-span-4"
                            />
                            <button
                                type="button"
                                onClick={() => removeContact(idx)}
                                disabled={contacts.length <= 1}
                                className="rounded-lg border border-slate-800 text-xs text-slate-400 hover:text-red-400 disabled:opacity-30 sm:col-span-1"
                            >
                                ✕
                            </button>
                        </div>
                    ))}
                </div>

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Rendering Cards..." : "Generate Printable Cards"}
                    </button>
                </div>
            </form>

            <div className="space-y-4 rounded-2xl border border-emerald-500/40 bg-emerald-950/15 p-6">
                <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                        <span className="rounded bg-emerald-500/20 px-2.5 py-0.5 font-mono text-xs font-bold text-emerald-300">
                            {card.card_id}
                        </span>
                        <h3 className="mt-1 text-lg font-bold text-white">
                            Ready-to-Print HTML/CSS Emergency Cards
                        </h3>
                    </div>
                    <div className="flex flex-wrap gap-2">
                        <button
                            type="button"
                            onClick={() =>
                                downloadHtmlFile(bundle.poster_html, `${card.card_id}-a4-poster.html`)
                            }
                            className="rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
                        >
                            Download A4 Poster (HTML)
                        </button>
                        <button
                            type="button"
                            onClick={() =>
                                downloadHtmlFile(bundle.wallet_html, `${card.card_id}-wallet-card.html`)
                            }
                            className="rounded-lg border border-slate-600 bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:border-cyan-400"
                        >
                            Download Wallet Card (HTML)
                        </button>
                    </div>
                </div>

                <div className="rounded-xl border-4 border-slate-900 bg-white p-5 text-slate-900">
                    <div className="rounded-lg bg-red-700 p-3 text-center text-white">
                        <div className="text-xl font-black">STOP! CHECK BEFORE YOU PAY</div>
                        <div className="text-xs font-semibold">{card.household_label}</div>
                    </div>
                    <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
                        <div className="rounded-lg border-2 border-slate-900 bg-slate-50 p-2.5 text-center">
                            <div className="text-[10px] font-extrabold uppercase text-slate-600">
                                Cyber Fraud Helpline
                            </div>
                            <div className="font-mono text-2xl font-black text-red-700">1930</div>
                            <div className="text-xs font-bold">{card.helplines.cyber_portal}</div>
                        </div>
                        <div className="rounded-lg border-2 border-slate-900 bg-slate-50 p-2.5 text-center">
                            <div className="text-[10px] font-extrabold uppercase text-slate-600">
                                Report Scam Calls / SMS
                            </div>
                            <div className="text-sm font-black text-red-700">
                                {card.helplines.sanchar_saathi}
                            </div>
                            <div className="text-xs font-bold">
                                Police Emergency: {card.helplines.police_emergency}
                            </div>
                        </div>
                    </div>
                    <ol className="mt-3 space-y-1.5 text-xs">
                        {card.red_flags.map((item) => (
                            <li
                                key={item.number}
                                className="rounded border border-slate-300 bg-amber-50 px-3 py-1.5"
                            >
                                <strong>
                                    {item.number}. {item.title}:
                                </strong>{" "}
                                {item.rule}
                            </li>
                        ))}
                    </ol>
                </div>
            </div>
        </section>
    );
}