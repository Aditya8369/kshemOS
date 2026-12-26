import { useState } from "react";
import {
    SAMPLE_STOREFRONTS,
    auditStorefrontLocally,
} from "../storefrontRules";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export default function StorefrontRiskAuditor() {
    const [formState, setFormState] = useState(SAMPLE_STOREFRONTS[0]);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(() =>
        auditStorefrontLocally(SAMPLE_STOREFRONTS[0])
    );

    function updateField(field, value) {
        setFormState((prev) => ({ ...prev, [field]: value }));
    }

    function applySample(sample) {
        setFormState({ ...sample });
        setError("");
        setResult(auditStorefrontLocally(sample));
        setEngineMode("local");
    }

    async function handleAudit(e) {
        e.preventDefault();
        setError("");

        const payload = {
            ...formState,
            mrp_inr: Number(formState.mrp_inr) || 0,
            sale_price_inr: Number(formState.sale_price_inr) || 0,
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/storefront/audit`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload),
                });
                if (res.ok) {
                    setResult(await res.json());
                    setEngineMode("backend");
                    setLoading(false);
                    return;
                }
                const errJson = await res.json().catch(() => ({}));
                if (res.status === 400 && errJson.detail) {
                    setError(errJson.detail);
                    setLoading(false);
                    return;
                }
            } catch {
                setEngineMode("local");
            }
            setLoading(false);
        }

        try {
            setResult(auditStorefrontLocally(payload));
            setEngineMode("local");
        } catch (err) {
            setError(err.message || "Storefront audit failed.");
        }
    }

    const score = result?.merchant_risk_score ?? 0;
    const badgeStyle =
        score >= 65
            ? "border-red-500/40 bg-red-500/15 text-red-300"
            : score >= 35
                ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                : "border-emerald-500/40 bg-emerald-500/15 text-emerald-300";

    return (
        <section className="mx-auto max-w-4xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        E-Commerce & Social Storefront Defense
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Fake Storefront Risk Auditor
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Verify GSTIN and registered address disclosures, catch prepaid-only checkout pressure, spot copied return policies, and flag unrealistic discounts.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Auditor: {engineMode === "backend" ? "FastAPI Live" : "Local Rules"}
                </span>
            </div>

            <div className="flex flex-wrap gap-2">
                {SAMPLE_STOREFRONTS.map((sample) => (
                    <button
                        key={sample.label}
                        type="button"
                        onClick={() => applySample(sample)}
                        className="rounded-lg border border-slate-700 bg-slate-900/80 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-cyan-500/60 hover:text-cyan-300"
                    >
                        {sample.label}
                    </button>
                ))}
            </div>

            <form
                onSubmit={handleAudit}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Storefront / Instagram Page Name
                        </label>
                        <input
                            type="text"
                            value={formState.store_name}
                            onChange={(e) => updateField("store_name", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Storefront URL
                        </label>
                        <input
                            type="text"
                            value={formState.store_url}
                            onChange={(e) => updateField("store_url", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Disclosed GSTIN (Optional)
                        </label>
                        <input
                            type="text"
                            value={formState.gstin}
                            onChange={(e) => updateField("gstin", e.target.value.toUpperCase())}
                            placeholder="e.g. 27AABCU9603R1ZM"
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Support Email
                        </label>
                        <input
                            type="text"
                            value={formState.support_email}
                            onChange={(e) => updateField("support_email", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div className="sm:col-span-2">
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Registered Business Address
                        </label>
                        <input
                            type="text"
                            value={formState.registered_address}
                            onChange={(e) => updateField("registered_address", e.target.value)}
                            placeholder="Leave blank if missing on website..."
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Claimed MRP (INR)
                        </label>
                        <input
                            type="number"
                            min={0}
                            value={formState.mrp_inr}
                            onChange={(e) => updateField("mrp_inr", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Listed Sale Price (INR)
                        </label>
                        <input
                            type="number"
                            min={0}
                            value={formState.sale_price_inr}
                            onChange={(e) => updateField("sale_price_inr", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                </div>

                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                    {[
                        { key: "prepaid_only", label: "Prepaid-only (No COD)" },
                        { key: "whatsapp_checkout_only", label: "WhatsApp / Direct UPI only" },
                        { key: "has_social_proof_only", label: "Instagram/DM highlights only" },
                        { key: "cod_available", label: "COD available" },
                    ].map((item) => (
                        <label
                            key={item.key}
                            className="flex cursor-pointer items-center gap-2 rounded-xl border border-slate-800 bg-slate-950/70 p-2.5 text-xs text-slate-200"
                        >
                            <input
                                type="checkbox"
                                checked={Boolean(formState[item.key])}
                                onChange={(e) => updateField(item.key, e.target.checked)}
                                className="h-4 w-4 accent-cyan-400"
                            />
                            <span>{item.label}</span>
                        </label>
                    ))}
                </div>

                <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-400">
                        Return / Checkout Policy Text
                    </label>
                    <textarea
                        rows={3}
                        value={formState.return_policy_text}
                        onChange={(e) => updateField("return_policy_text", e.target.value)}
                        className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-xs text-white"
                    />
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Auditing Storefront..." : "Audit Merchant Risk"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                Merchant Risk Score ({result.store_name})
                            </div>
                            <div className="mt-1 flex items-baseline gap-3">
                                <span className="text-4xl font-extrabold text-white">
                                    {result.merchant_risk_score}
                                    <span className="text-base font-normal text-slate-500">/100</span>
                                </span>
                                <span
                                    className={`rounded-full border px-3 py-0.5 font-mono text-xs font-semibold uppercase ${badgeStyle}`}
                                >
                                    {result.verdict.replace(/_/g, " ")}
                                </span>
                            </div>
                        </div>
                        <div className="text-right font-mono text-xs text-slate-300">
                            Discount: <strong>{result.discount_pct}%</strong> • GSTIN:{" "}
                            <strong>
                                {result.gstin_validation.is_valid
                                    ? `Valid (${result.gstin_validation.state_code})`
                                    : result.gstin_validation.provided
                                        ? "Invalid"
                                        : "Missing"}
                            </strong>
                        </div>
                    </div>

                    <div className="rounded-xl border border-slate-700 bg-slate-950/80 p-4 text-sm text-slate-200">
                        {result.recommendation}
                    </div>

                    {result.flags.length > 0 && (
                        <ul className="space-y-2.5">
                            {result.flags.map((flag) => (
                                <li
                                    key={flag.code}
                                    className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5 text-xs"
                                >
                                    <div className="flex items-center justify-between gap-2">
                                        <span className="font-semibold text-white">{flag.title}</span>
                                        <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] uppercase text-slate-300">
                                            {flag.severity}
                                        </span>
                                    </div>
                                    <p className="mt-1 text-slate-400">{flag.detail}</p>
                                </li>
                            ))}
                        </ul>
                    )}
                </div>
            )}
        </section>
    );
}