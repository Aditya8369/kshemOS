const GSTIN_REGEX = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$/;

const DISPOSABLE_TLDS = [
    ".xyz",
    ".top",
    ".shop",
    ".site",
    ".online",
    ".club",
    ".store",
    ".click",
    ".icu",
    ".live",
    ".tk",
    ".ml",
];

const TEMPLATE_POLICY_PHRASES = [
    "lorem ipsum",
    "insert company name",
    "[store name]",
    "yourstore.myshopify.com",
    "no returns or exchanges under any circumstances",
    "refund not applicable on sale items",
    "email us at gmail.com",
    "we reserve the right to change policy without notice",
];

const HIGH_PRESSURE_CHECKOUT_CUES = [
    "prepaid only",
    "no cod",
    "cod not available",
    "pay via upi screenshot",
    "send payment screenshot on whatsapp",
    "only 2 left",
    "offer ends in 10 minutes",
    "hurry sale ends tonight",
    "limited stock grab fast",
];

const FREEMAIL_DOMAINS = [
    "gmail.com",
    "yahoo.com",
    "yahoo.in",
    "outlook.com",
    "hotmail.com",
    "rediffmail.com",
];

export const SAMPLE_STOREFRONTS = [
    {
        label: "Suspicious 85% Off Instagram Store",
        store_name: "Royal Silk Factory Outlet",
        store_url: "https://royalsilk-sale.shop",
        gstin: "",
        registered_address: "",
        support_email: "royalsilkorders99@gmail.com",
        return_policy_text:
            "Prepaid only, no COD. Hurry sale ends tonight! No returns or exchanges under any circumstances. Email us at gmail.com or send payment screenshot on WhatsApp.",
        mrp_inr: 9999,
        sale_price_inr: 1299,
        prepaid_only: true,
        cod_available: false,
        whatsapp_checkout_only: true,
        has_social_proof_only: true,
    },
    {
        label: "Verified Merchant Disclosures",
        store_name: "Deccan Electronics Pvt Ltd",
        store_url: "https://www.deccanelectronics.in",
        gstin: "27AABCU9603R1ZM",
        registered_address: "Plot 14, Paud Road, Kothrud, Pune, Maharashtra 411038",
        support_email: "support@deccanelectronics.in",
        return_policy_text:
            "7-day replacement guarantee for defective items with full GST tax invoice and gateway-backed refund.",
        mrp_inr: 4999,
        sale_price_inr: 3999,
        prepaid_only: false,
        cod_available: true,
        whatsapp_checkout_only: false,
        has_social_proof_only: false,
    },
];

export function auditStorefrontLocally(input) {
    const cleanName = String(input.store_name || "").trim();
    const cleanUrl = String(input.store_url || "").trim();
    const cleanPolicy = String(input.return_policy_text || "").trim();
    const cleanAddress = String(input.registered_address || "").trim();
    const cleanEmail = String(input.support_email || "").trim().toLowerCase();
    const cleanGstin = String(input.gstin || "").trim().toUpperCase();

    if (!cleanName && !cleanUrl) {
        throw new Error("Provide a storefront name or URL to audit.");
    }

    let riskScore = 0;
    const flags = [];

    const gstinProvided = Boolean(cleanGstin);
    const gstinValid = gstinProvided && GSTIN_REGEX.test(cleanGstin);
    const stateCode =
        gstinProvided && /^\d{2}/.test(cleanGstin) ? cleanGstin.slice(0, 2) : null;

    if (!gstinProvided) {
        riskScore += 22;
        flags.push({
            code: "MISSING_GSTIN_DISCLOSURE",
            severity: "high",
            title: "Missing GSTIN / Tax Registration Disclosure",
            detail:
                "Indian e-commerce entities under Consumer Protection (E-Commerce) Rules must disclose legal entity details and GSTIN.",
        });
    } else if (!gstinValid) {
        riskScore += 25;
        flags.push({
            code: "MALFORMED_GSTIN",
            severity: "critical",
            title: `Invalid GSTIN Format (${cleanGstin})`,
            detail:
                "GSTIN does not conform to the 15-character Indian tax registration pattern.",
        });
    }

    if (cleanAddress.length < 12) {
        riskScore += 18;
        flags.push({
            code: "MISSING_REGISTERED_ADDRESS",
            severity: "high",
            title: "Missing or Incomplete Physical Registered Address",
            detail:
                "Storefront lacks a verifiable street-level registered business address.",
        });
    }

    let hostname = "";
    if (cleanUrl) {
        try {
            const parsed = new URL(
                cleanUrl.includes("://") ? cleanUrl : `https://${cleanUrl}`
            );
            hostname = parsed.hostname.toLowerCase();
            if (DISPOSABLE_TLDS.some((tld) => hostname.endsWith(tld))) {
                riskScore += 20;
                flags.push({
                    code: "DISPOSABLE_STOREFRONT_TLD",
                    severity: "medium",
                    title: `High-Risk Storefront TLD (${hostname})`,
                    detail:
                        "Uses a low-cost TLD frequently seen in short-lived fake Instagram/Shopify stores.",
                });
            }
            if (parsed.protocol === "http:") {
                riskScore += 15;
                flags.push({
                    code: "UNENCRYPTED_HTTP_CHECKOUT",
                    severity: "medium",
                    title: "Unencrypted HTTP Storefront URL",
                    detail:
                        "Legitimate payment checkouts operate exclusively over HTTPS.",
                });
            }
        } catch {
            hostname = cleanUrl;
        }
    }

    if (
        cleanEmail &&
        FREEMAIL_DOMAINS.some((dom) => cleanEmail.endsWith(`@${dom}`))
    ) {
        riskScore += 12;
        flags.push({
            code: "FREEMAIL_SUPPORT_ADDRESS",
            severity: "medium",
            title: "Generic Freemail Used for Customer Support",
            detail: `Support email '${cleanEmail}' uses a free personal provider instead of a domain-matched address.`,
        });
    }

    if (input.prepaid_only || input.cod_available === false) {
        riskScore += 22;
        flags.push({
            code: "PREPAID_ONLY_CHECKOUT",
            severity: "high",
            title: "Prepaid-Only Checkout / No Cash-on-Delivery",
            detail:
                "Refusal of COD combined with new or unverified store disclosures elevates non-delivery fraud risk.",
        });
    }

    if (input.whatsapp_checkout_only) {
        riskScore += 28;
        flags.push({
            code: "WHATSAPP_DIRECT_UPI_CHECKOUT",
            severity: "critical",
            title: "Off-Platform WhatsApp / Direct UPI Payment Only",
            detail:
                "Direct personal UPI transfers bypass payment-gateway chargeback and buyer-protection mechanisms.",
        });
    }

    if (input.has_social_proof_only) {
        riskScore += 12;
        flags.push({
            code: "SOCIAL_DM_STOREFRONT_ONLY",
            severity: "medium",
            title: "Instagram / Social DM Storefront Without Independent Reviews",
            detail:
                "Scammers disable comments and recycle curated story highlights to fake credibility.",
        });
    }

    const mrp = Number(input.mrp_inr) || 0;
    const sale = Number(input.sale_price_inr) || 0;
    let discountPct = 0;
    if (mrp > 0 && sale > 0 && sale < mrp) {
        discountPct = Number((((mrp - sale) / mrp) * 100).toFixed(1));
        if (discountPct >= 75) {
            riskScore += 30;
            flags.push({
                code: "UNREALISTIC_DEEP_DISCOUNT",
                severity: "critical",
                title: `Unrealistic Deep Discount (${discountPct}% Off MRP)`,
                detail: `Priced at INR ${sale.toLocaleString(
                    "en-IN"
                )} vs. MRP INR ${mrp.toLocaleString(
                    "en-IN"
                )} — classic bait pricing in non-delivery storefronts.`,
            });
        } else if (discountPct >= 60) {
            riskScore += 16;
            flags.push({
                code: "STEEP_BAIT_DISCOUNT",
                severity: "medium",
                title: `Steep Discount Ratio (${discountPct}% Off MRP)`,
                detail:
                    "Verify brand authorization and seller ratings before placing prepaid orders.",
            });
        }
    }

    const lowerPolicy = cleanPolicy.toLowerCase();
    const copiedHits = [
        ...new Set(
            TEMPLATE_POLICY_PHRASES.filter((p) => lowerPolicy.includes(p))
        ),
    ].sort();
    const pressureHits = [
        ...new Set(
            HIGH_PRESSURE_CHECKOUT_CUES.filter((p) => lowerPolicy.includes(p))
        ),
    ].sort();

    if (copiedHits.length > 0) {
        riskScore += 22;
        flags.push({
            code: "COPIED_OR_HOSTILE_RETURN_POLICY",
            severity: "high",
            title: "Template / Placeholder or No-Refund Policy Detected",
            detail: `Matched suspicious policy text: ${copiedHits.join(", ")}.`,
        });
    }

    if (pressureHits.length > 0) {
        riskScore += 18;
        flags.push({
            code: "HIGH_PRESSURE_CHECKOUT_COPY",
            severity: "high",
            title: "Urgency / Prepaid Pressure Language Detected",
            detail: `Detected pressure phrases: ${pressureHits.join(", ")}.`,
        });
    }

    const clampedScore = Math.min(100, riskScore);
    let riskBand = "low";
    let verdict = "baseline_disclosures_present";
    let recommendation =
        "Core business disclosures look present. Still prefer gateway-backed payment methods over direct personal UPI.";

    if (clampedScore >= 65) {
        riskBand = "critical";
        verdict = "high_risk_fake_storefront";
        recommendation =
            "DO NOT PAY VIA UPI OR PREPAID CARD. Store exhibits multiple non-delivery fraud signatures. Report suspicious URL/handle on NCH (1915) / 1930.";
    } else if (clampedScore >= 35) {
        riskBand = "high";
        verdict = "unverified_merchant_caution";
        recommendation =
            "Use Cash-on-Delivery only if available, or verify GSTIN on the official GST portal before ordering.";
    }

    return {
        store_name: cleanName || hostname || "Unnamed Storefront",
        hostname: hostname || null,
        gstin_validation: {
            provided: gstinProvided,
            gstin: cleanGstin || null,
            is_valid: gstinValid,
            state_code: stateCode,
        },
        discount_pct: discountPct,
        merchant_risk_score: clampedScore,
        risk_band: riskBand,
        verdict,
        recommendation,
        flags,
    };
}