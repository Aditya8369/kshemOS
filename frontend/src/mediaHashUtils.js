const EDITOR_SIGNATURES = [
    { token: "photoshop", label: "Adobe Photoshop", severity: "critical", weight: 40, detail: "Commercial image editor commonly used to alter amounts, UTRs, or timestamps." },
    { token: "adobe", label: "Adobe Suite", severity: "high", weight: 30, detail: "Adobe software tag present in image metadata." },
    { token: "canva", label: "Canva", severity: "high", weight: 32, detail: "Graphic design tool frequently used to fabricate fake receipts and notices." },
    { token: "snapseed", label: "Snapseed", severity: "high", weight: 28, detail: "Mobile photo editing application detected." },
    { token: "picsart", label: "PicsArt", severity: "high", weight: 30, detail: "Mobile photo manipulation app detected." },
    { token: "gimp", label: "GIMP", severity: "critical", weight: 38, detail: "Open-source raster editor capable of pixel-level tampering." },
    { token: "lightroom", label: "Adobe Lightroom", severity: "medium", weight: 18, detail: "Post-processing tool detected; verify original camera file." },
    { token: "pixelmator", label: "Pixelmator", severity: "high", weight: 30, detail: "Raster editing application detected." },
    { token: "affinity", label: "Affinity Photo", severity: "high", weight: 30, detail: "Raster editing application detected." },
    { token: "photopea", label: "Photopea", severity: "critical", weight: 40, detail: "Browser-based Photoshop clone detected." },
    { token: "whatsapp", label: "WhatsApp Compression", severity: "medium", weight: 16, detail: "Re-encoded by WhatsApp; original EXIF metadata and camera integrity tags are typically stripped." },
    { token: "telegram", label: "Telegram Compression", severity: "medium", weight: 14, detail: "Re-encoded by Telegram messaging pipeline." },
];

const STANDARD_ASPECT_RATIOS = [
    { label: "9:16 (Mobile Screenshot)", ratio: 9 / 16 },
    { label: "9:19.5 (Modern Phone)", ratio: 9 / 19.5 },
    { label: "9:20 (Tall Phone)", ratio: 9 / 20 },
    { label: "3:4 (Portrait Photo)", ratio: 3 / 4 },
    { label: "4:3 (Standard Photo)", ratio: 4 / 3 },
    { label: "16:9 (Widescreen)", ratio: 16 / 9 },
    { label: "1:1 (Square)", ratio: 1.0 },
];

export async function computeSha256Hex(arrayBuffer) {
    const hashBuffer = await crypto.subtle.digest("SHA-256", arrayBuffer);
    return Array.from(new Uint8Array(hashBuffer))
        .map((b) => b.toString(16).padStart(2, "0"))
        .join("");
}

function detectFormat(bytes) {
    if (bytes.length >= 8 && bytes[0] === 0x89 && bytes[1] === 0x50 && bytes[2] === 0x4e && bytes[3] === 0x47) {
        return "PNG";
    }
    if (bytes.length >= 3 && bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff) {
        return "JPEG";
    }
    if (
        bytes.length >= 12 &&
        bytes[0] === 0x52 && bytes[1] === 0x49 && bytes[2] === 0x46 && bytes[3] === 0x46 &&
        bytes[8] === 0x57 && bytes[9] === 0x45 && bytes[10] === 0x42 && bytes[11] === 0x50
    ) {
        return "WEBP";
    }
    if (bytes.length >= 6 && bytes[0] === 0x47 && bytes[1] === 0x49 && bytes[2] === 0x46) {
        return "GIF";
    }
    return "UNKNOWN";
}

function evaluateAspectRatio(width, height) {
    if (!width || !height) {
        return {
            width: width || null,
            height: height || null,
            ratio: null,
            closest_standard: "Unknown",
            deviation_pct: null,
            is_unusual_crop: false,
        };
    }
    const ratio = width / height;
    let best = STANDARD_ASPECT_RATIOS[0];
    let bestDiff = Math.abs(best.ratio - ratio);
    for (const item of STANDARD_ASPECT_RATIOS) {
        const diff = Math.abs(item.ratio - ratio);
        if (diff < bestDiff) {
            bestDiff = diff;
            best = item;
        }
    }
    const deviationPct = Number(((bestDiff / best.ratio) * 100).toFixed(1));
    return {
        width,
        height,
        ratio: Number(ratio.toFixed(3)),
        closest_standard: best.label,
        deviation_pct: deviationPct,
        is_unusual_crop: deviationPct > 18.0,
    };
}

function readImageDimensionsFromFile(file) {
    return new Promise((resolve) => {
        const url = URL.createObjectURL(file);
        const img = new Image();
        img.onload = () => {
            const dims = { width: img.naturalWidth, height: img.naturalHeight };
            URL.revokeObjectURL(url);
            resolve(dims);
        };
        img.onerror = () => {
            URL.revokeObjectURL(url);
            resolve({ width: null, height: null });
        };
        img.src = url;
    });
}

export async function inspectEvidenceFileLocally(file, claimedSource = "payment_screenshot") {
    const buffer = await file.arrayBuffer();
    const bytes = new Uint8Array(buffer);
    const sha256 = await computeSha256Hex(buffer);
    const format = detectFormat(bytes);
    const { width, height } = await readImageDimensionsFromFile(file);
    const aspect = evaluateAspectRatio(width, height);

    const sliceLen = Math.min(bytes.length, 512 * 1024);
    const decoder = new TextDecoder("latin1");
    const rawText = decoder.decode(bytes.subarray(0, sliceLen));
    const lowerScan = `${file.name} ${rawText}`.toLowerCase();

    const hasExif = rawText.includes("Exif\u0000\u0000");
    const hasXmp =
        rawText.includes("http://ns.adobe.com/xap") || rawText.includes("<x:xmpmeta");
    const hasIcc = rawText.includes("ICC_PROFILE");
    const hasPngText =
        format === "PNG" &&
        (rawText.includes("tEXt") || rawText.includes("iTXt") || rawText.includes("zTXt"));

    const matchedSoftware = [];
    const flags = [];
    let riskScore = 0;

    for (const sig of EDITOR_SIGNATURES) {
        if (lowerScan.includes(sig.token)) {
            matchedSoftware.push(sig.label);
            riskScore += sig.weight;
            flags.push({
                code: `SOFTWARE_${sig.token.toUpperCase()}`,
                severity: sig.severity,
                title: `Software / Re-encoding Signature: ${sig.label}`,
                detail: sig.detail,
            });
        }
    }

    if (hasXmp) {
        riskScore += 20;
        flags.push({
            code: "XMP_METADATA_PRESENT",
            severity: "medium",
            title: "XMP Editing Packet Detected",
            detail:
                "Embedded XMP XML metadata is commonly written by desktop or mobile editing tools.",
        });
    }

    if (aspect.is_unusual_crop) {
        riskScore += 20;
        flags.push({
            code: "MISMATCHED_ASPECT_RATIO",
            severity: "medium",
            title: `Unusual Cropped Aspect Ratio (${aspect.deviation_pct}% off ${aspect.closest_standard})`,
            detail: `Dimensions ${width}x${height} deviate significantly from standard phone/screenshot aspect ratios.`,
        });
    }

    if (claimedSource === "original_camera_photo" && !hasExif) {
        riskScore += 22;
        flags.push({
            code: "STRIPPED_CAMERA_EXIF",
            severity: "high",
            title: "Missing EXIF Segment on Claimed Original Photo",
            detail:
                "Genuine camera originals typically contain an Exif header. Stripping indicates forwarding or re-saving.",
        });
    }

    const clampedScore = Math.min(100, riskScore);
    let verdict = "no_obvious_edit_signatures";
    let recommendation =
        "No known editor signatures or severe crop anomalies detected. Preserve the SHA-256 hash for chain-of-custody.";

    if (clampedScore >= 60) {
        verdict = "high_tampering_risk";
        recommendation =
            "Suspect manipulation or heavy re-encoding. Request the unedited original file and verify payment UTR directly with the bank.";
    } else if (clampedScore >= 25) {
        verdict = "compressed_or_edited";
        recommendation =
            "Image shows compression or partial editing markers. Treat as secondary evidence and corroborate with bank statements.";
    }

    return {
        filename: file.name,
        format,
        size_bytes: file.size,
        hashes: {
            sha256,
            md5: "computed-on-backend",
        },
        dimensions: aspect,
        metadata_markers: {
            has_exif_segment: hasExif,
            has_xmp_metadata: hasXmp,
            has_icc_profile: hasIcc,
            has_png_text_chunks: hasPngText,
        },
        matched_software: [...new Set(matchedSoftware)].sort(),
        extracted_clues: [],
        tampering_score: clampedScore,
        verdict,
        recommendation,
        flags,
    };
}