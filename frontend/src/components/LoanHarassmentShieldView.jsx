import { useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const LOCAL_NBFC_REGISTRY = [
    { key: "bajaj finance", legal_name: "Bajaj Finance Limited", cor: "N-13.02096", category: "NBFC-ICC" },
    { key: "krazybee", legal_name: "Krazybee Services Pvt Ltd (KreditBee)", cor: "N-02.00281", category: "NBFC" },
    { key: "navi finserv", legal_name: "Navi Finserv Limited", cor: "N-02.00321", category: "NBFC" },
    { key: "bhanix", legal_name: "Bhanix Finance and Investment Ltd (CASHe)", cor: "N-13.02180", category: "NBFC" },
    { key: "tata capital", legal_name: "Tata Capital Limited", cor: "N-13.01900", category: "NBFC" },
    { key: "hdfc bank", legal_name: "HDFC Bank Limited", cor: "SCB-HDFC", category: "Scheduled Commercial Bank" },
    { key: "icici bank", legal_name: "ICICI Bank Limited", cor: "SCB-ICIC", category: "Scheduled Commercial Bank" },
];

const REVOCATION_GUIDE = [
    "Android: Settings -> Apps -> [Loan App] -> Permissions -> Deny Contacts, Camera, Photos/Media, SMS, Phone, and Location.",
    "Android: Settings -> Apps -> Special app access -> Display over other apps -> Turn OFF for the loan app.",
    "Do NOT uninstall before saving screenshots of App Info, APK package ID, loan ID, and harassment chats.",
    "Restrict WhatsApp 'Who can add me to groups' to 'My Contacts' (Settings -> Privacy -> Groups).",
    "Alert close contacts proactively if the app already accessed your address book.",
];

const SAMPLE_CASE = {
    app_name: "FastRupee Instant Loan",
    apk_package: "com.fastrupee.quickcash.loan",
    play_store_url: "",
    claimed_nbfc: "Apex Global FinTech Pvt Ltd",
    harassment_contact: "+92-301-7721902 / fastrupee99@ybl",
    demanded_amount_inr: 18000,
    evidence_text:
        "Your 7-day loan is overdue. Pay INR 18,000 to personal UPI fastrupee99@ybl and send screenshot immediately or we will morph your gallery photo into nude image and viral it to your contact list and WhatsApp group.",
};

function downloadPacket(content, filename, mimeType) {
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

function triageLocally(input) {
    const lower = String(input.evidence_text || "").toLowerCase();
    const nbfcMatch = LOCAL_NBFC_REGISTRY.find((r) =>
        String(input.claimed_nbfc || "").toLowerCase().includes(r.key)
    );
    const findings = [];
    let score = nbfcMatch ? 0 : 22;

    if (/morph|nude|edited photo|obscene|viral|deepfake|gallery/.test(lower)) {
        score += 42;
        findings.push({
            code: "MORPHED_PHOTO_BLACKMAIL",
            severity: "critical",
            title: "Morphed / Obscene Photo Blackmail Threat",
            statutes: ["IT Act Sec 66E / 67 / 67A", "BNS Sec 308 (Extortion)"],
        });
    }
    if (/contact list|all contacts|whatsapp group|family|boss|defame/.test(lower)) {
        score += 34;
        findings.push({
            code: "CONTACT_LIST_EXTORTION",
            severity: "critical",
            title: "Contact-List Scraping & Public Shaming",
            statutes: ["IT Act Sec 43A / 66", "BNS Sec 356 (Defamation)"],
        });
    }
    if (/7-day|7 day|processing fee|hourly penalty|repay today/.test(lower)) {
        score += 22;
        findings.push({
            code: "PREDATORY_7DAY_TERMS",
            severity: "high",
            title: "Predatory 7-Day Tenure / Hidden Deduction",
            statutes: ["RBI Key Fact Statement Mandate", "BNS Sec 318"],
        });
    }
    if (/personal upi|send screenshot|no receipt/.test(lower)) {
        score += 20;
        findings.push({
            code: "PERSONAL_UPI_REPAYMENT",
            severity: "high",
            title: "Coercive Personal UPI Demand",
            statutes: ["RBI Digital Lending Directions"],
        });
    }

    const clamped = Math.min(100, score);
    const packetId = `SHIELD-LOCAL-${Date.now().toString().slice(-6)}`;
    const pkgs = input.apk_package ? [input.apk_package.trim()] : [];
    const rbiDraft = `RBI SACHET DRAFT (${packetId})\nApp: ${input.app_name}\nPackage: ${pkgs.join(", ") || "N/A"}\nClaimed NBFC: ${input.claimed_nbfc || "Undisclosed"}\nContact/UPI: ${input.harassment_contact}\nAmount: INR ${input.demanded_amount_inr}\nEvidence: ${input.evidence_text}`;
    const playDraft = `GOOGLE PLAY ABUSE REPORT (${packetId})\nApp: ${input.app_name}\nPackage: ${pkgs.join(", ") || "N/A"}\nStore URL: ${input.play_store_url || "Sideloaded APK"}\nEvidence: ${input.evidence_text}`;
    const cyberDraft = `NCRP 1930 / CYBER-CELL DRAFT (${packetId})\nApp: ${input.app_name}\nPackage: ${pkgs.join(", ") || "N/A"}\nContact/UPI: ${input.harassment_contact}\nAmount: INR ${input.demanded_amount_inr}\nStatement: ${input.evidence_text}`;

    return {
        packet_id: packetId,
        triaged_at: new Date().toISOString(),
        app_name: input.app_name || "Unnamed Loan App",
        extracted_apk_packages: pkgs,
        nbfc_check: {
            claimed: input.claimed_nbfc || null,
            status: nbfcMatch ? "matched_known_re_pattern" : "unverified_nbfc_mismatch",
            matched_entity: nbfcMatch || null,
            note: nbfcMatch
                ? `Matches ${nbfcMatch.legal_name} (${nbfcMatch.cor}).`
                : "Not found in local regulated NBFC registry. Verify on rbi.org.in.",
        },
        risk_score: clamped,
        risk_band: clamped >= 65 ? "critical" : clamped >= 35 ? "high" : "medium",
        findings,
        permission_revocation_guide: REVOCATION_GUIDE,
        packets: {
            rbi_sachet_draft: rbiDraft,
            play_store_abuse_draft: playDraft,
            cyber_cell_draft: cyberDraft,
            html: `<pre>${rbiDraft}\n\n---\n\n${playDraft}\n\n---\n\n${cyberDraft}</pre>`,
        },
    };
}

export default function LoanHarassmentShieldView() {
    const [form, setForm] = useState(SAMPLE_CASE);
    const [nbfcSearch, setNbfcSearch] = useState("");
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [activeTab, setActiveTab] = useState("rbi_sachet_draft");
    const [result, setResult] = useState(() => triageLocally(SAMPLE_CASE));

    function updateField(field, value) {
        setForm((prev) => ({ ...prev, [field]: value }));
    }

    async function handleTriage(e) {
        e.preventDefault();
        const payload = {
            ...form,
            demanded_amount_inr: Number(form.demanded_amount_inr) || 0,
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/loan-shield/triage`, {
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
            } catch {
                setEngineMode("local");
            }
            setLoading(false);
        }

        setResult(triageLocally(payload));
        setEngineMode("local");
    }

    const filteredNbfcs = LOCAL_NBFC_REGISTRY.filter((n) =>
        `${n.legal_name} ${n.cor}`.toLowerCase().includes(nbfcSearch.toLowerCase())
    );

    return (
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-red-500/20 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-red-300">
                        RBI Sachet + Google Play Takedown Shield
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Loan Harassment Shield & Extortion Triage
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Triage predatory instant-loan apps, detect morphed-photo blackmail threats, revoke risky permissions, and export RBI Sachet + Google Play takedown drafts.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Engine: {engineMode === "backend" ? "FastAPI Live" : "Local Rules"}
                </span>
            </div>

            <form onSubmit={handleTriage} className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <input
                        type="text"
                        value={form.app_name}
                        onChange={(e) => updateField("app_name", e.target.value)}
                        placeholder="Loan App Name"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                    />
                    <input
                        type="text"
                        value={form.apk_package}
                        onChange={(e) => updateField("apk_package", e.target.value)}
                        placeholder="APK Package (com.example.loan)"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                    />
                    <input
                        type="text"
                        value={form.claimed_nbfc}
                        onChange={(e) => updateField("claimed_nbfc", e.target.value)}
                        placeholder="Claimed NBFC / Lender"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                    />
                    <input
                        type="text"
                        value={form.play_store_url}
                        onChange={(e) => updateField("play_store_url", e.target.value)}
                        placeholder="Google Play URL (Optional)"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                    />
                    <input
                        type="text"
                        value={form.harassment_contact}
                        onChange={(e) => updateField("harassment_contact", e.target.value)}
                        placeholder="Harassment Phone / UPI"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                    />
                    <input
                        type="number"
                        min={0}
                        value={form.demanded_amount_inr}
                        onChange={(e) => updateField("demanded_amount_inr", e.target.value)}
                        placeholder="Demanded Amount (INR)"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                    />
                </div>
                <textarea
                    rows={3}
                    value={form.evidence_text}
                    onChange={(e) => updateField("evidence_text", e.target.value)}
                    placeholder="Paste extortion messages, morphed-photo threats, or UPI demands..."
                    className="w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-xs text-white"
                />
                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Triaging..." : "Triage & Compile Takedown Packets"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="font-mono text-xs text-cyan-300">{result.packet_id}</div>
                            <div className="mt-1 text-3xl font-extrabold text-white">
                                Risk Score: {result.risk_score}
                                <span className="text-base font-normal text-slate-500">/100</span>
                            </div>
                        </div>
                        <button
                            type="button"
                            onClick={() =>
                                downloadPacket(result.packets.html, `${result.packet_id}.html`, "text/html")
                            }
                            className="rounded-lg bg-emerald-500 px-4 py-2 text-xs font-bold text-slate-950 hover:bg-emerald-400"
                        >
                            Download Full Takedown Packet (HTML)
                        </button>
                    </div>

                    <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/80 p-4 text-xs">
                        <div className="font-bold uppercase tracking-wider text-amber-300">
                            NBFC Check: {result.nbfc_check.status.replace(/_/g, " ")}
                        </div>
                        <p className="text-slate-300">{result.nbfc_check.note}</p>
                    </div>

                    <div className="space-y-2">
                        <div className="flex flex-wrap gap-2">
                            {[
                                { key: "rbi_sachet_draft", label: "RBI Sachet Draft" },
                                { key: "play_store_abuse_draft", label: "Google Play Takedown" },
                                { key: "cyber_cell_draft", label: "1930 / Cyber-Cell Draft" },
                            ].map((tab) => (
                                <button
                                    key={tab.key}
                                    type="button"
                                    onClick={() => setActiveTab(tab.key)}
                                    className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${activeTab === tab.key
                                            ? "bg-cyan-500 text-slate-950"
                                            : "border border-slate-700 bg-slate-950 text-slate-300"
                                        }`}
                                >
                                    {tab.label}
                                </button>
                            ))}
                        </div>
                        <pre className="whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950 p-4 font-mono text-xs text-slate-200">
                            {result.packets[activeTab]}
                        </pre>
                    </div>

                    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                        <div className="space-y-2 rounded-xl border border-cyan-500/30 bg-cyan-950/15 p-4 text-xs">
                            <div className="font-bold uppercase tracking-wider text-cyan-300">
                                Permission Revocation Guide
                            </div>
                            <ol className="list-decimal space-y-1 pl-4 text-slate-200">
                                {result.permission_revocation_guide.map((step, idx) => (
                                    <li key={idx}>{step}</li>
                                ))}
                            </ol>
                        </div>

                        <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/75 p-4 text-xs">
                            <div className="font-bold uppercase tracking-wider text-emerald-300">
                                Quick RBI NBFC Lookup (Local Reference)
                            </div>
                            <input
                                type="text"
                                value={nbfcSearch}
                                onChange={(e) => setNbfcSearch(e.target.value)}
                                placeholder="Search NBFC or CoR..."
                                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                            />
                            <ul className="max-h-36 space-y-1 overflow-y-auto pt-1">
                                {filteredNbfcs.map((n) => (
                                    <li key={n.cor} className="flex justify-between rounded bg-slate-900 px-2 py-1 font-mono text-[11px]">
                                        <span className="text-slate-200">{n.legal_name}</span>
                                        <span className="text-emerald-400">{n.cor}</span>
                                    </li>
                                ))}
                            </ul>
                        </div>
                    </div>
                </div>
            )}
        </section>
    );
}