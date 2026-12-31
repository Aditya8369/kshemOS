import { useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const LOCAL_PORTALS = {
    ceir_block: "https://www.ceir.gov.in/Request/CeirUserBlockRequestDirect.jsp",
    tafcop_sim_check: "https://tafcop.sancharsaathi.gov.in",
    sanchar_saathi: "https://sancharsaathi.gov.in",
    cybercrime_portal: "https://cybercrime.gov.in",
};

const LOCAL_CHECKLIST = [
    "Block the lost SIM immediately and get a duplicate SIM on the same number to receive the CEIR OTP.",
    "File a Police Lost Report / e-FIR and save the complaint number and PDF copy.",
    "Keep the 15-digit IMEI 1 (and IMEI 2 if dual-SIM) plus the purchase invoice handy.",
    "Submit the block request directly on ceir.gov.in and keep the CEIR Request ID for future unblocking.",
    "Check all SIMs registered under your name on TAFCOP (tafcop.sancharsaathi.gov.in).",
];

function validateImeiLuhn(raw) {
    const digits = String(raw || "").replace(/\D/g, "");
    if (!digits) return { provided: false, imei: null, luhn_valid: false, note: "No IMEI provided." };
    if (digits.length !== 15) {
        return {
            provided: true,
            imei: digits,
            luhn_valid: false,
            note: `IMEI must be exactly 15 digits (found ${digits.length}).`,
        };
    }
    let sum = 0;
    for (let i = 0; i < 14; i += 1) {
        let d = Number(digits[i]);
        if (i % 2 === 1) {
            d *= 2;
            if (d > 9) d -= 9;
        }
        sum += d;
    }
    const expected = (10 - (sum % 10)) % 10;
    const actual = Number(digits[14]);
    const valid = expected === actual;
    return {
        provided: true,
        imei: digits,
        luhn_valid: valid,
        tac: digits.slice(0, 8),
        note: valid
            ? "Valid 15-digit IMEI (Luhn checksum passed)."
            : `Invalid Luhn checksum (expected final digit ${expected}, found ${actual}).`,
    };
}

function downloadFile(content, filename, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
}

function prepareLocally(form) {
    const imei1Check = validateImeiLuhn(form.imei_1);
    const imei2Check = form.imei_2 ? validateImeiLuhn(form.imei_2) : null;
    const warnings = [];
    if (!imei1Check.luhn_valid) warnings.push(`IMEI 1: ${imei1Check.note}`);
    if (imei2Check && !imei2Check.luhn_valid) warnings.push(`IMEI 2: ${imei2Check.note}`);
    if (!form.has_duplicate_sim_otp) {
        warnings.push("Obtain a duplicate SIM for the lost number to receive the CEIR OTP.");
    }
    if (!form.has_invoice) {
        warnings.push("Purchase invoice is typically required on ceir.gov.in.");
    }
    if (!form.police_complaint_no) {
        warnings.push("File a Police Lost Report / e-FIR before submitting on ceir.gov.in.");
    }

    const packetId = `CEIR-LOCAL-${Date.now().toString().slice(-6)}`;
    const stateCode = String(form.state || "MH").slice(0, 2).toUpperCase();
    const normRef = form.police_complaint_no
        ? `${stateCode}-${form.police_complaint_no.toUpperCase()}`
        : "PENDING-FIR";

    const plainText = [
        `SANCHAR SAATHI / CEIR IMEI BLOCK PACKET — REF: ${packetId}`,
        `SUBMIT AT: ${LOCAL_PORTALS.ceir_block}`,
        `TAFCOP SIM CHECK: ${LOCAL_PORTALS.tafcop_sim_check}`,
        `OWNER: ${form.owner_name || "Device Owner"} | ${form.device_brand} ${form.device_model}`,
        `IMEI 1: ${imei1Check.imei} (${imei1Check.luhn_valid ? "VALID" : "INVALID"})`,
        `IMEI 2: ${imei2Check ? `${imei2Check.imei} (${imei2Check.luhn_valid ? "VALID" : "INVALID"})` : "Not provided"}`,
        `LOST MOBILE: +91-${String(form.mobile_number_1 || "").replace(/\D/g, "").slice(-10)}`,
        `POLICE REF: ${normRef} (${form.police_station || "Unspecified Station"})`,
    ].join("\n");

    return {
        packet_id: packetId,
        ready_to_submit: warnings.length === 0,
        imei_1_check: imei1Check,
        imei_2_check: imei2Check,
        police_reference: { normalized_ref: normRef },
        warnings,
        portals: LOCAL_PORTALS,
        checklist: LOCAL_CHECKLIST,
        exports: {
            plain_text: plainText,
            html: `<pre>${plainText}</pre>`,
        },
    };
}

export default function CeirImeiHelperView() {
    const [form, setForm] = useState({
        owner_name: "Aditya Mahajan",
        mobile_number_1: "9822000000",
        mobile_number_2: "",
        imei_1: "356938035643809",
        imei_2: "",
        device_brand: "OnePlus",
        device_model: "12R",
        lost_date: "2026-12-30",
        lost_place: "FC Road, Pune",
        state: "Maharashtra",
        district: "Pune",
        police_station: "Deccan Gymkhana Police Station",
        police_complaint_no: "LR20269910",
        has_invoice: true,
        has_duplicate_sim_otp: true,
    });
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [checkedSteps, setCheckedSteps] = useState({});
    const [result, setResult] = useState(() =>
        prepareLocally({
            owner_name: "Aditya Mahajan",
            mobile_number_1: "9822000000",
            imei_1: "356938035643809",
            imei_2: "",
            device_brand: "OnePlus",
            device_model: "12R",
            state: "Maharashtra",
            police_station: "Deccan Gymkhana Police Station",
            police_complaint_no: "LR20269910",
            has_invoice: true,
            has_duplicate_sim_otp: true,
        })
    );

    function updateField(field, value) {
        setForm((prev) => ({ ...prev, [field]: value }));
    }

    async function handlePrepare(e) {
        e.preventDefault();
        setError("");
        if (!String(form.imei_1 || "").trim()) {
            setError("Primary 15-digit IMEI 1 is required.");
            return;
        }

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/ceir/prepare-block`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(form),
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

        setResult(prepareLocally(form));
        setEngineMode("local");
    }

    const liveImei1 = validateImeiLuhn(form.imei_1);

    return (
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        Sanchar Saathi • CEIR • TAFCOP
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        IMEI Block & Linked-SIM Helper (CEIR)
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Validate 15-digit IMEI Luhn checksums, format police lost-report references, prepare CEIR block packets, and jump straight to TAFCOP SIM checks.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Mode: {engineMode === "backend" ? "FastAPI Live" : "Local Rules"}
                </span>
            </div>

            <div className="flex flex-wrap gap-2">
                <a
                    href={LOCAL_PORTALS.ceir_block}
                    target="_blank"
                    rel="noreferrer"
                    className="rounded-lg bg-cyan-500 px-3.5 py-1.5 text-xs font-bold text-slate-950 hover:bg-cyan-400"
                >
                    Open Official CEIR Block Portal
                </a>
                <a
                    href={LOCAL_PORTALS.tafcop_sim_check}
                    target="_blank"
                    rel="noreferrer"
                    className="rounded-lg border border-emerald-500/40 bg-emerald-950/20 px-3.5 py-1.5 text-xs font-bold text-emerald-300 hover:border-emerald-400"
                >
                    Check Linked SIMs (TAFCOP)
                </a>
            </div>

            <form
                onSubmit={handlePrepare}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            IMEI 1 (15 Digits)
                        </label>
                        <input
                            type="text"
                            value={form.imei_1}
                            onChange={(e) => updateField("imei_1", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                        <span
                            className={`mt-1 block font-mono text-[10px] ${liveImei1.luhn_valid ? "text-emerald-400" : "text-amber-300"
                                }`}
                        >
                            {liveImei1.note}
                        </span>
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            IMEI 2 (Dual-SIM Optional)
                        </label>
                        <input
                            type="text"
                            value={form.imei_2}
                            onChange={(e) => updateField("imei_2", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Lost Mobile Number
                        </label>
                        <input
                            type="text"
                            value={form.mobile_number_1}
                            onChange={(e) => updateField("mobile_number_1", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Device Brand
                        </label>
                        <input
                            type="text"
                            value={form.device_brand}
                            onChange={(e) => updateField("device_brand", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Device Model
                        </label>
                        <input
                            type="text"
                            value={form.device_model}
                            onChange={(e) => updateField("device_model", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Police Complaint / Lost Report No.
                        </label>
                        <input
                            type="text"
                            value={form.police_complaint_no}
                            onChange={(e) => updateField("police_complaint_no", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            State
                        </label>
                        <input
                            type="text"
                            value={form.state}
                            onChange={(e) => updateField("state", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div className="sm:col-span-2">
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Police Station
                        </label>
                        <input
                            type="text"
                            value={form.police_station}
                            onChange={(e) => updateField("police_station", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                </div>

                <div className="flex flex-wrap gap-4 text-xs text-slate-200">
                    <label className="flex cursor-pointer items-center gap-2">
                        <input
                            type="checkbox"
                            checked={Boolean(form.has_invoice)}
                            onChange={(e) => updateField("has_invoice", e.target.checked)}
                            className="h-4 w-4 accent-cyan-400"
                        />
                        Purchase Invoice Ready
                    </label>
                    <label className="flex cursor-pointer items-center gap-2">
                        <input
                            type="checkbox"
                            checked={Boolean(form.has_duplicate_sim_otp)}
                            onChange={(e) => updateField("has_duplicate_sim_otp", e.target.checked)}
                            className="h-4 w-4 accent-cyan-400"
                        />
                        Duplicate SIM Ready for CEIR OTP
                    </label>
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Preparing Packet..." : "Validate IMEI & Prepare CEIR Packet"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                        <div>
                            <span className="rounded bg-cyan-500/20 px-2.5 py-0.5 font-mono text-xs font-bold text-cyan-300">
                                {result.packet_id} • Ref: {result.police_reference.normalized_ref}
                            </span>
                            <h3 className="mt-1 text-lg font-bold text-white">
                                {result.ready_to_submit
                                    ? "Ready for CEIR Submission"
                                    : "Action Needed Before Submitting"}
                            </h3>
                        </div>
                        <div className="flex gap-2">
                            <button
                                type="button"
                                onClick={() =>
                                    downloadFile(result.exports.plain_text, `${result.packet_id}.txt`, "text/plain")
                                }
                                className="rounded-lg border border-slate-600 bg-slate-900 px-3 py-1.5 text-xs font-bold text-white"
                            >
                                Download .TXT
                            </button>
                            <button
                                type="button"
                                onClick={() =>
                                    downloadFile(result.exports.html, `${result.packet_id}.html`, "text/html")
                                }
                                className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-bold text-slate-950"
                            >
                                Download HTML
                            </button>
                        </div>
                    </div>

                    {result.warnings.length > 0 && (
                        <ul className="space-y-1.5 rounded-xl border border-amber-500/35 bg-amber-950/20 p-3.5 text-xs text-amber-200">
                            {result.warnings.map((w, i) => (
                                <li key={i}>• {w}</li>
                            ))}
                        </ul>
                    )}

                    <pre className="whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950 p-4 font-mono text-xs text-slate-200">
                        {result.exports.plain_text}
                    </pre>

                    <div className="space-y-2 rounded-xl border border-emerald-500/35 bg-emerald-950/15 p-4 text-xs">
                        <div className="font-bold uppercase tracking-wider text-emerald-300">
                            CEIR & TAFCOP Submission Checklist
                        </div>
                        <div className="space-y-1.5">
                            {result.checklist.map((step, idx) => (
                                <label
                                    key={idx}
                                    className="flex cursor-pointer items-start gap-2 rounded-lg border border-slate-800 bg-slate-950/75 p-2 text-slate-200"
                                >
                                    <input
                                        type="checkbox"
                                        checked={Boolean(checkedSteps[idx])}
                                        onChange={() =>
                                            setCheckedSteps((prev) => ({ ...prev, [idx]: !prev[idx] }))
                                        }
                                        className="mt-0.5 h-3.5 w-3.5 accent-emerald-400"
                                    />
                                    <span>{step}</span>
                                </label>
                            ))}
                        </div>
                    </div>
                </div>
            )}
        </section>
    );
}