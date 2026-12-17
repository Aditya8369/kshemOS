const COERCIVE_PAYMENT_CLAUSES = [
    "upi",
    "rtgs",
    "neft",
    "imps",
    "escrow account",
    "bail amount",
    "clearance fee",
    "verification deposit",
    "transfer immediately",
    "security deposit",
    "rbi safe account",
    "supreme court account",
    "pay fine online",
];

const DIGITAL_ARREST_MARKERS = [
    "digital arrest",
    "skype",
    "whatsapp video",
    "do not inform anyone",
    "keep camera on",
    "non-bailable arrest warrant",
    "money laundering act",
    "narcotics control bureau",
    "fedex parcel",
    "customs seizure",
];

const AUTHORITY_HEADERS = [
    "supreme court of india",
    "central bureau of investigation",
    "cbi",
    "enforcement directorate",
    "reserve bank of india",
    "ministry of home affairs",
    "cyber crime cell",
    "mumbai police",
    "trai",
];

const VALID_CASE_PATTERNS = [
    /\b(?:FIR|CR|RC|ECIR|WP|SLP|CRL\.?A|CC)\s*(?:NO\.?|#|:)?\s*\d{1,5}\s*\/\s*(?:19|20)\d{2}\b/i,
    /\bCNR\s*:\s*[A-Z]{4}\d{12}\b/i,
];

const FAKE_CASE_PATTERNS = [
    /\b(?:CBI|ED|RBI|NCB|SC)[-/]?(?:ARREST|WARRANT|DIGITAL|LOCK|FREEZE)[-/]?\d+\b/gi,
    /\bCASE\s*(?:ID|NO)\s*:\s*[A-Z]{2,5}-\d{6,}\b/gi,
];

export const SAMPLE_NOTICES = [
    {
        label: "Forged CBI Digital Arrest Warrant",
        filename: "CBI_Digital_Arrest_Order_994.pdf",
        text: `CENTRAL BUREAU OF INVESTIGATION (CBI) - CYBER CRIME WING
CASE ID: CBI-ARREST-884920
NON-BAILABLE ARREST WARRANT & DIGITAL ARREST ORDER
Whereas a FedEx parcel containing illegal items was seized under the Money Laundering Act, you are placed under immediate Digital Arrest via WhatsApp video. Do not inform anyone.
To suspend immediate arrest, transfer a refundable security deposit of INR 1,85,000 via RTGS / UPI to the Supreme Court Account / RBI Safe Account within 30 minutes.`,
    },
    {
        label: "Fake RBI Account Freeze Notice",
        filename: "RBI_Freeze_Notice.png",
        text: `RESERVE BANK OF INDIA — VIGILANCE DEPARTMENT
Case No: RBI-FREEZE-771209
Your bank accounts are flagged for suspicious transactions. Pay clearance fee of Rs. 49,500 via UPI immediately to avoid permanent debit freeze.`,
    },
    {
        label: "Standard Court Summons Format",
        filename: "eCourts_Summons_Sample.pdf",
        text: `IN THE COURT OF JUDICIAL MAGISTRATE FIRST CLASS, PUNE
CNR: MHPU030041292026 | CC No. 412/2026
Summons to Witness under Section 63 BNSS. You are hereby required to appear in person before this Court on 18/12/2026 at 11:00 AM.`,
    },
];

export function extractTextFromPdfBytes(arrayBuffer) {
    const bytes = new Uint8Array(arrayBuffer);
    const latin = new TextDecoder("latin1").decode(bytes);
    const matches = latin.match(/[A-Za-z0-9@:/.,\-_()\s]{8,}/g) || [];
    return matches
        .filter((chunk) => /[A-Za-z]{3,}/.test(chunk))
        .slice(0, 140)
        .join(" ")
        .replace(/\s+/g, " ")
        .trim();
}

export async function analyzeImageLayoutInBrowser(file) {
    const objectUrl = URL.createObjectURL(file);
    try {
        const img = await new Promise((resolve, reject) => {
            const el = new Image();
            el.onload = () => resolve(el);
            el.onerror = () => reject(new Error("Could not decode image file."));
            el.src = objectUrl;
        });

        const width = img.naturalWidth || img.width;
        const height = img.naturalHeight || img.height;
        const canvas = document.createElement("canvas");
        const scale = Math.min(1, 480 / Math.max(width, height));
        canvas.width = Math.max(1, Math.round(width * scale));
        canvas.height = Math.max(1, Math.round(height * scale));

        const ctx = canvas.getContext("2d");
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        const { data } = ctx.getImageData(0, 0, canvas.width, canvas.height);

        const totalPixels = canvas.width * canvas.height;
        let whiteCount = 0;
        let darkCount = 0;
        let goldHeaderCount = 0;
        let redStampCount = 0;
        const topCutoff = Math.floor(canvas.height * 0.25);
        const bottomCutoff = Math.floor(canvas.height * 0.65);

        for (let y = 0; y < canvas.height; y += 1) {
            for (let x = 0; x < canvas.width; x += 1) {
                const idx = (y * canvas.width + x) * 4;
                const r = data[idx];
                const g = data[idx + 1];
                const b = data[idx + 2];
                const lum = (r + g + b) / 3;

                if (lum > 225) whiteCount += 1;
                if (lum < 70) darkCount += 1;
                if (y < topCutoff && r > 150 && g > 110 && b < 95) {
                    goldHeaderCount += 1;
                }
                if ((y < topCutoff || y > bottomCutoff) && r > 155 && g < 85 && b < 85) {
                    redStampCount += 1;
                }
            }
        }

        const topPixels = Math.max(1, canvas.width * topCutoff);
        return {
            width,
            height,
            aspect_ratio: Number((height / Math.max(1, width)).toFixed(3)),
            white_background_ratio: Number((whiteCount / totalPixels).toFixed(3)),
            dark_ink_ratio: Number((darkCount / totalPixels).toFixed(3)),
            header_emblem_gold_ratio: Number((goldHeaderCount / topPixels).toFixed(4)),
            stamp_red_ink_ratio: Number((redStampCount / topPixels).toFixed(4)),
        };
    } finally {
        URL.revokeObjectURL(objectUrl);
    }
}

export function verifyWarrantLocally({
    filename = "notice.pdf",
    text = "",
    layoutMetrics = null,
    documentType = "text_submission",
}) {
    const combinedText = String(text || "").trim();
    const lowerText = combinedText.toLowerCase();

    if (!combinedText && !layoutMetrics) {
        throw new Error("Upload a PDF/image notice or paste document text first.");
    }

    let riskScore = 0;
    const findings = [];

    const matchedPayment = COERCIVE_PAYMENT_CLAUSES.filter((clause) =>
        lowerText.includes(clause)
    );
    if (matchedPayment.length > 0) {
        riskScore += 45;
        findings.push({
            code: "COERCIVE_PAYMENT_DEMAND",
            severity: "critical",
            title: "Unlawful Payment / Bail Transfer Demand",
            detail: `Document demands financial settlement (${[
                ...new Set(matchedPayment),
            ].join(", ")}). Indian courts, CBI, ED, and RBI never demand UPI, RTGS, or escrow transfers via notices.`,
        });
    }

    const matchedArrest = DIGITAL_ARREST_MARKERS.filter((marker) =>
        lowerText.includes(marker)
    );
    if (matchedArrest.length > 0) {
        riskScore += 35;
        findings.push({
            code: "FABRICATED_DIGITAL_ARREST_SCRIPT",
            severity: "critical",
            title: "Fabricated 'Digital Arrest' / Coercive Isolation Language",
            detail: `Contains known extortion script terminology: ${[
                ...new Set(matchedArrest),
            ].join(", ")}.`,
        });
    }

    const claimedAuthorities = AUTHORITY_HEADERS.filter((auth) =>
        lowerText.includes(auth)
    );
    const hasValidCourtDocket = VALID_CASE_PATTERNS.some((pat) =>
        pat.test(combinedText)
    );

    const detectedDockets = [];
    for (const pat of FAKE_CASE_PATTERNS) {
        const found = combinedText.match(pat);
        if (found) detectedDockets.push(...found);
    }

    if (
        detectedDockets.length > 0 ||
        (claimedAuthorities.length > 0 && combinedText && !hasValidCourtDocket)
    ) {
        riskScore += 25;
        findings.push({
            code: "INVALID_DOCKET_FORMAT",
            severity: "high",
            title: "Invalid or Synthetic Case / Warrant Number Format",
            detail:
                detectedDockets.length > 0
                    ? `Detected synthetic docket identifier(s): ${detectedDockets.join(", ")}.`
                    : "Invokes official agency authority without a standard FIR / Cr.No / CNR court docket format.",
        });
    }

    if (layoutMetrics) {
        if (layoutMetrics.aspect_ratio < 1.15 || layoutMetrics.aspect_ratio > 1.75) {
            riskScore += 18;
            findings.push({
                code: "NON_STANDARD_PAGE_ASPECT",
                severity: "medium",
                title: "Non-Standard Document Aspect Ratio",
                detail: `Aspect ratio ${layoutMetrics.aspect_ratio} deviates from standard A4/Legal court summons proportions (~1.41).`,
            });
        }

        if (layoutMetrics.white_background_ratio < 0.45) {
            riskScore += 18;
            findings.push({
                code: "LOW_PAPER_CONTRAST_ANOMALY",
                severity: "medium",
                title: "Low-Contrast / Heavily Altered Background",
                detail: `Bright paper background ratio is ${(
                    layoutMetrics.white_background_ratio * 100
                ).toFixed(0)}%, indicating screenshot cropping or template overlay.`,
            });
        }

        if (
            layoutMetrics.header_emblem_gold_ratio > 0.008 &&
            layoutMetrics.stamp_red_ink_ratio > 0.012
        ) {
            riskScore += 20;
            findings.push({
                code: "OVERSATURATED_EMBLEM_STAMP_COMPOSITE",
                severity: "high",
                title: "Clip-Art Emblem & Oversaturated Digital Stamp Overlay",
                detail:
                    "Detected high-saturation gold header emblem paired with bright crimson digital seal pixels typical of WhatsApp-forged warrants.",
            });
        }
    }

    riskScore = Math.min(100, riskScore);

    let verdict = "no_forgery_markers_detected";
    let recommendation =
        "No common extortion clauses or synthetic docket patterns found. Always confirm official summons through formal physical service or eCourts.";

    if (riskScore >= 65) {
        verdict = "forged_scam_document";
        recommendation =
            "CONFIRMED FORGERY INDICATORS. Do not transfer money or join video calls. Report this document on cybercrime.gov.in or dial 1930.";
    } else if (riskScore >= 35) {
        verdict = "suspicious_unverified_notice";
        recommendation =
            "Document exhibits structural or textual anomalies. Verify directly with the issuing police station or court registry before acting.";
    }

    return {
        filename,
        document_type: documentType,
        verdict,
        forgery_score: riskScore,
        recommendation,
        claimed_authorities: claimedAuthorities,
        detected_dockets: detectedDockets,
        has_valid_court_docket: hasValidCourtDocket,
        layout_metrics: layoutMetrics,
        extracted_preview: combinedText.slice(0, 600),
        findings,
    };
}