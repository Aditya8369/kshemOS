export const VALID_DENOMINATIONS = [10, 20, 50, 100, 200, 500];

const SERIAL_REGEX = /^(\d[A-Z]{2})\s*(\d{6})$/;
const DISALLOWED_PREFIX_LETTERS = new Set(["I", "O", "X", "Y", "Z"]);

export const KNOWN_COUNTERFEIT_SERIES = [
    {
        series_id: "CF-500-9AC",
        denomination: 500,
        prefix: "9AC",
        range_start: 440100,
        range_end: 440999,
        advisory:
            "High-frequency counterfeit 500-rupee batch reported in western Maharashtra & Gujarat seizures.",
    },
    {
        series_id: "CF-500-2BN",
        denomination: 500,
        prefix: "2BN",
        range_start: 781000,
        range_end: 782500,
        advisory:
            "Cloned 2BN series lacking latent floral numeral & micro-lettering alignment.",
    },
    {
        series_id: "CF-200-4KD",
        denomination: 200,
        prefix: "4KD",
        range_start: 112000,
        range_end: 112450,
        advisory:
            "Known counterfeit 200-rupee serial block flagged in transit cash seizures.",
    },
    {
        series_id: "CF-100-7PL",
        denomination: 100,
        prefix: "7PL",
        range_start: 550000,
        range_end: 550300,
        advisory:
            "Synthetic 7PL series with non-fluorescent security thread.",
    },
];

export const SAMPLE_BATCH_NOTES = [
    { serial_number: "9AC 440512", denomination: 500 },
    { serial_number: "4GP 819204", denomination: 500 },
    { serial_number: "4GP 819204", denomination: 500 },
    { serial_number: "4KD 112305", denomination: 200 },
    { serial_number: "3IO 009120", denomination: 500 },
    { serial_number: "6TR 392811", denomination: 100 },
];

export function normalizeSerialNumber(raw) {
    const cleaned = String(raw || "")
        .trim()
        .toUpperCase()
        .replace(/[\s-]+/g, "");
    const match = cleaned.match(SERIAL_REGEX);
    if (!match) return cleaned;
    return `${match[1]} ${match[2]}`;
}

function escapeHtml(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}

function renderSeizureLogHtml(report) {
    const rowsHtml = report.audited_notes
        .map(
            (item) =>
                `<tr>` +
                `<td>${item.index}</td>` +
                `<td><code>${escapeHtml(item.normalized_serial)}</code></td>` +
                `<td>INR ${item.denomination}</td>` +
                `<td><strong>${escapeHtml(item.status.toUpperCase())}</strong></td>` +
                `<td>${escapeHtml(item.flags.join(", ") || "None")}</td>` +
                `<td>${escapeHtml(item.detail)}</td>` +
                `</tr>`
        )
        .join("");

    return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>KshemOS Currency Batch Seizure & Audit Log — ${escapeHtml(
        report.batch_id
    )}</title>
<style>
  body { font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 980px; margin: 28px auto; padding: 24px; line-height: 1.45; }
  .head { border-bottom: 2px solid #0f172a; padding-bottom: 14px; margin-bottom: 18px; }
  .tag { display: inline-block; background: #fee2e2; color: #991b1b; font-weight: 700; padding: 3px 10px; border-radius: 4px; font-size: 12px; }
  .grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px 18px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; margin-bottom: 18px; font-size: 13px; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; }
  th, td { border: 1px solid #cbd5e1; padding: 8px; text-align: left; vertical-align: top; }
  th { background: #f1f5f9; }
  code { font-family: ui-monospace, SFMono-Regular, monospace; }
</style>
</head>
<body>
  <div class="head">
    <span class="tag">COUNTERFEIT CURRENCY BATCH SEIZURE LOG</span>
    <h1>Indian Currency Serial-Number & Denomination Audit Report</h1>
    <div><strong>Batch ID:</strong> <code>${escapeHtml(
        report.batch_id
    )}</code> • <strong>Audited (UTC):</strong> <code>${escapeHtml(
        report.audited_at
    )}</code></div>
  </div>
  <div class="grid">
    <div><strong>Officer / Handler:</strong> ${escapeHtml(
        report.officer_name
    )}</div>
    <div><strong>Seizure / Branch Location:</strong> ${escapeHtml(
        report.location
    )}</div>
    <div><strong>Total Notes Audited:</strong> ${report.summary.total_notes
        }</div>
    <div><strong>Flagged / Suspect Notes:</strong> ${report.summary.flagged_count
        }</div>
    <div><strong>Duplicate Serials Found:</strong> ${report.summary.duplicate_count
        }</div>
    <div><strong>Suspect Face Value:</strong> INR ${Number(
            report.summary.flagged_face_value_inr
        ).toLocaleString("en-IN", { minimumFractionDigits: 2 })}</div>
  </div>
  <table>
    <thead>
      <tr>
        <th>#</th>
        <th>Serial Number</th>
        <th>Denomination</th>
        <th>Verdict</th>
        <th>Anomaly Codes</th>
        <th>Forensic Notes</th>
      </tr>
    </thead>
    <tbody>${rowsHtml}</tbody>
  </table>
</body>
</html>`;
}

export function auditCurrencyBatchLocally({
    notes = [],
    officerName = "Duty Officer — Cash Forensics Desk",
    location = "Pune Cyber & Economic Offences Unit",
}) {
    if (!Array.isArray(notes) || notes.length === 0) {
        throw new Error("Add at least one currency note entry to audit.");
    }

    const seenCounts = new Map();
    const prepared = notes.map((item, idx) => {
        const denom = Number(item.denomination) || 500;
        const normSerial = normalizeSerialNumber(item.serial_number);
        const key = `${denom}:${normSerial}`;
        seenCounts.set(key, (seenCounts.get(key) || 0) + 1);
        return { index: idx + 1, denom, normSerial, key };
    });

    let flaggedCount = 0;
    let duplicateCount = 0;
    let invalidFormatCount = 0;
    let knownRangeHits = 0;
    let totalFaceValue = 0;
    let flaggedFaceValue = 0;

    const auditedNotes = prepared.map(({ index, denom, normSerial, key }) => {
        const flags = [];
        const details = [];

        if (VALID_DENOMINATIONS.includes(denom)) {
            totalFaceValue += denom;
        } else {
            flags.push("INVALID_DENOMINATION");
            details.push(
                `INR ${denom} is not an active Mahatma Gandhi (New) series denomination.`
            );
        }

        const compact = normSerial.replace(/\s+/g, "");
        const match = compact.match(SERIAL_REGEX);

        if (!match) {
            invalidFormatCount += 1;
            flags.push("MALFORMED_SERIAL_FORMAT");
            details.push(
                "Expected RBI format: 1 inset digit + 2 uppercase letters + 6 digits (e.g., 4AB 123456)."
            );
        } else {
            const [, prefix, digitsStr] = match;
            const serialNum = Number(digitsStr);
            const letters = prefix.slice(1).split("");

            if (letters.some((ch) => DISALLOWED_PREFIX_LETTERS.has(ch))) {
                invalidFormatCount += 1;
                flags.push("NON_STANDARD_PREFIX_LETTER");
                details.push(
                    `Prefix '${prefix}' contains restricted/ambiguous RBI inset letters (I, O, X, Y, Z).`
                );
            }

            if (serialNum === 0) {
                invalidFormatCount += 1;
                flags.push("ZERO_SERIAL_NUMBER");
                details.push(
                    "All-zero serial number (000000) is invalid for circulation notes."
                );
            }

            for (const entry of KNOWN_COUNTERFEIT_SERIES) {
                if (
                    entry.denomination === denom &&
                    entry.prefix === prefix &&
                    serialNum >= entry.range_start &&
                    serialNum <= entry.range_end
                ) {
                    knownRangeHits += 1;
                    flags.push(`KNOWN_FAKE_RANGE:${entry.series_id}`);
                    details.push(entry.advisory);
                }
            }
        }

        if ((seenCounts.get(key) || 0) > 1) {
            duplicateCount += 1;
            flags.push("DUPLICATE_BATCH_SERIAL");
            details.push(
                `Serial '${normSerial}' (INR ${denom}) appears ${seenCounts.get(
                    key
                )} times in the same batch — strong cloning indicator.`
            );
        }

        const isFlagged = flags.length > 0;
        if (isFlagged) {
            flaggedCount += 1;
            if (VALID_DENOMINATIONS.includes(denom)) {
                flaggedFaceValue += denom;
            }
        }

        return {
            index,
            normalized_serial: normSerial || "EMPTY",
            denomination: denom,
            status: isFlagged ? "suspect_counterfeit" : "valid_format",
            flags,
            detail:
                details.length > 0
                    ? details.join(" ")
                    : "Valid RBI prefix structure; unique serial within batch.",
        };
    });

    const now = new Date();
    const dateStamp = now.toISOString().slice(0, 10).replace(/-/g, "");
    const batchId = `CUR-${dateStamp}-${Math.random()
        .toString(16)
        .slice(2, 8)
        .toUpperCase()}`;

    const report = {
        batch_id: batchId,
        audited_at: now.toISOString(),
        officer_name: String(officerName || "Duty Officer").trim(),
        location: String(location || "Field Seizure Desk").trim(),
        summary: {
            total_notes: auditedNotes.length,
            valid_count: auditedNotes.length - flaggedCount,
            flagged_count: flaggedCount,
            duplicate_count: duplicateCount,
            invalid_format_count: invalidFormatCount,
            known_range_hits: knownRangeHits,
            total_face_value_inr: totalFaceValue,
            flagged_face_value_inr: flaggedFaceValue,
        },
        audited_notes: auditedNotes,
    };

    return {
        report,
        html: renderSeizureLogHtml(report),
    };
}