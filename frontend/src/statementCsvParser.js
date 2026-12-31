export const SAMPLE_STATEMENT_CSV = `timestamp,account_id,counterparty,direction,amount,rail,utr
2026-12-25T23:10:00,ACC-MULE-77,VICTIM-01,IN,49000,UPI,436011000001
2026-12-25T23:14:00,ACC-MULE-77,EXCHANGE-P2P-1,OUT,48500,IMPS,436011000002
2026-12-25T23:20:00,ACC-MULE-77,VICTIM-02,IN,48000,UPI,436011000003
2026-12-25T23:25:00,ACC-MULE-77,EXCHANGE-P2P-2,OUT,47500,IMPS,436011000004
2026-12-25T23:31:00,ACC-MULE-77,VICTIM-03,IN,45000,UPI,436011000005
2026-12-25T23:34:00,ACC-MULE-77,EXCHANGE-P2P-3,OUT,44000,UPI,436011000006
2026-12-25T14:05:00,ACC-RETAIL-12,SALARY-CO,IN,65000,NEFT,436011000007
2026-12-25T18:40:00,ACC-RETAIL-12,GROCERY-MART,OUT,2450,UPI,436011000008`;

function parseDateSafe(raw) {
    const cleaned = String(raw || "").trim().replace(" ", "T");
    const d = new Date(cleaned);
    return Number.isNaN(d.getTime()) ? null : d;
}

// A comma or newline only ends a field when it is outside quotes.
function parseStatementRows(text) {
    const rows = [];
    let row = [];
    let field = "";
    let quoted = false;

    for (let i = 0; i < text.length; i += 1) {
        const char = text[i];
        if (char === '"' && quoted && text[i + 1] === '"') {
            field += '"';
            i += 1;
        } else if (char === '"' && (quoted || !field.trim())) {
            quoted = !quoted;
        } else if (!quoted && (char === "," || char === "\n" || char === "\r")) {
            row.push(field.trim());
            field = "";
            if (char !== ",") {
                if (row.some(Boolean)) rows.push(row);
                row = [];
                if (char === "\r" && text[i + 1] === "\n") i += 1;
            }
        } else {
            field += char;
        }
    }

    if (quoted) throw new Error("Unclosed quoted field in statement CSV.");
    row.push(field.trim());
    if (row.some(Boolean)) rows.push(row);
    return rows;
}

export function scanStatementCsvLocally({
    csvText,
    dwellThresholdMinutes = 15,
    structuringThresholdInr = 50000,
}) {
    const rows = parseStatementRows(String(csvText || "").trim());

    if (rows.length < 2) {
        throw new Error("CSV must include a header row and at least one transaction row.");
    }

    const headers = rows[0].map((h) => h.toLowerCase());
    const transactions = [];

    for (let i = 1; i < rows.length; i += 1) {
        const cols = rows[i];
        const row = {};
        headers.forEach((h, idx) => {
            row[h] = cols[idx] || "";
        });

        const amount = Math.abs(
            Number(String(row.amount || row.amount_inr || "0").replace(/,/g, "")) || 0
        );
        if (amount <= 0) continue;

        let direction = String(row.direction || row.type || "IN").toUpperCase();
        if (["CR", "CREDIT", "INFLOW", "DEPOSIT"].includes(direction)) direction = "IN";
        if (["DR", "DEBIT", "OUTFLOW", "WITHDRAWAL"].includes(direction)) direction = "OUT";

        const ts = parseDateSafe(row.timestamp || row.date || row.txn_time || "");
        transactions.push({
            timestamp: ts,
            timestamp_str: ts ? ts.toISOString() : row.timestamp || "N/A",
            account_id: String(row.account_id || row.account || "UNKNOWN-ACC").toUpperCase(),
            counterparty: String(row.counterparty || row.beneficiary || "UNKNOWN-PARTY"),
            direction,
            amount: Number(amount.toFixed(2)),
            rail: String(row.rail || row.mode || "UPI").toUpperCase(),
            utr: String(row.utr || row.ref || ""),
        });
    }

    if (transactions.length === 0) {
        throw new Error("No valid transactions found in CSV.");
    }

    const byAccount = new Map();
    transactions.forEach((tx) => {
        if (!byAccount.has(tx.account_id)) byAccount.set(tx.account_id, []);
        byAccount.get(tx.account_id).push(tx);
    });

    const lowerStruct = structuringThresholdInr * 0.8;
    const rankedAccounts = [];

    for (const [accId, accTxs] of byAccount.entries()) {
        accTxs.sort((a, b) => (a.timestamp?.getTime() || 0) - (b.timestamp?.getTime() || 0));
        const inflows = accTxs.filter((t) => t.direction === "IN");
        const outflows = accTxs.filter((t) => t.direction === "OUT");
        const totalIn = inflows.reduce((s, t) => s + t.amount, 0);
        const totalOut = outflows.reduce((s, t) => s + t.amount, 0);
        const uniqueSenders = new Set(inflows.map((t) => t.counterparty));
        const uniqueReceivers = new Set(outflows.map((t) => t.counterparty));

        const rapidPassthroughs = [];
        const usedOut = new Set();
        inflows.forEach((inc) => {
            if (!inc.timestamp) return;
            for (let idx = 0; idx < outflows.length; idx += 1) {
                if (usedOut.has(idx) || !outflows[idx].timestamp) continue;
                const deltaMin = (outflows[idx].timestamp.getTime() - inc.timestamp.getTime()) / 60000;
                if (deltaMin >= 0 && deltaMin <= dwellThresholdMinutes) {
                    const ratio = inc.amount > 0 ? outflows[idx].amount / inc.amount : 0;
                    if (ratio >= 0.7 && ratio <= 1.1) {
                        usedOut.add(idx);
                        rapidPassthroughs.push({
                            in_time: inc.timestamp_str,
                            out_time: outflows[idx].timestamp_str,
                            dwell_minutes: Number(deltaMin.toFixed(1)),
                            in_amount: inc.amount,
                            out_amount: outflows[idx].amount,
                            sender: inc.counterparty,
                            receiver: outflows[idx].counterparty,
                        });
                        break;
                    }
                }
            }
        });

        const structuringTxs = accTxs.filter(
            (t) => t.amount >= lowerStruct && t.amount < structuringThresholdInr
        );
        const nightTxs = accTxs.filter((t) => {
            if (!t.timestamp) return false;
            const hr = t.timestamp.getHours();
            return hr >= 22 || hr < 5;
        });

        let riskScore = 0;
        const flags = [];

        if (rapidPassthroughs.length > 0) {
            riskScore += Math.min(40, 20 + rapidPassthroughs.length * 10);
            const minDwell = Math.min(...rapidPassthroughs.map((p) => p.dwell_minutes));
            flags.push({
                code: "RAPID_PASSTHROUGH_DWELL",
                severity: "critical",
                title: `${rapidPassthroughs.length} Rapid In/Out Passthrough(s) (≤ ${dwellThresholdMinutes} min)`,
                detail: `Funds exited within minutes of arrival (fastest dwell: ${minDwell} min).`,
            });
        }

        if (structuringTxs.length >= 2) {
            riskScore += Math.min(30, 14 + structuringTxs.length * 6);
            flags.push({
                code: "STRUCTURING_BELOW_THRESHOLD",
                severity: "high",
                title: `Structuring Just Below INR ${structuringThresholdInr.toLocaleString("en-IN")} (${structuringTxs.length} Txns)`,
                detail: `Repeated transfers between INR ${lowerStruct.toLocaleString("en-IN")} and INR ${structuringThresholdInr.toLocaleString("en-IN")}.`,
            });
        }

        if (uniqueSenders.size >= 3 || uniqueReceivers.size >= 3) {
            riskScore += 22;
            flags.push({
                code: "COUNTERPARTY_FAN_SPIKE",
                severity: "high",
                title: `Counterparty Fan-In (${uniqueSenders.size}) / Fan-Out (${uniqueReceivers.size}) Spike`,
                detail: "High unique counterparty concentration indicates mule aggregation or layering.",
            });
        }

        if (nightTxs.length > 0) {
            riskScore += 12;
            flags.push({
                code: "LATE_NIGHT_BURST_ACTIVITY",
                severity: "medium",
                title: `${nightTxs.length} Off-Hours / Late-Night Transaction(s)`,
                detail: "Activity between 22:00 and 05:00 aligns with automated cash-out drains.",
            });
        }

        const clamped = Math.min(100, riskScore);
        rankedAccounts.push({
            account_id: accId,
            risk_score: clamped,
            risk_band: clamped >= 70 ? "critical" : clamped >= 40 ? "high" : clamped >= 20 ? "medium" : "low",
            transaction_count: accTxs.length,
            total_inflow_inr: totalIn,
            total_outflow_inr: totalOut,
            unique_fan_in: uniqueSenders.size,
            unique_fan_out: uniqueReceivers.size,
            rapid_passthrough_count: rapidPassthroughs.length,
            structuring_count: structuringTxs.length,
            rapid_passthroughs: rapidPassthroughs,
            flags,
        });
    }

    rankedAccounts.sort((a, b) => b.risk_score - a.risk_score);
    return {
        total_transactions: transactions.length,
        unique_accounts: rankedAccounts.length,
        dwell_threshold_minutes: dwellThresholdMinutes,
        structuring_threshold_inr: structuringThresholdInr,
        suspect_accounts_count: rankedAccounts.filter((a) => a.risk_score >= 40).length,
        ranked_accounts: rankedAccounts,
    };
}