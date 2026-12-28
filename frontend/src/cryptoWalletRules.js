const EVM_REGEX = /^0x[a-fA-F0-9]{40}$/;
const TRON_REGEX = /^T[1-9A-HJ-NP-Za-km-z]{33}$/;
const BTC_BECH32_REGEX = /^(bc1)[ac-hj-np-z02-9]{25,87}$/i;
const BTC_BASE58_REGEX = /^[13][a-km-zA-HJ-NP-Z1-9]{25,34}$/;

export const LOCAL_WATCHLIST = {
    T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb: {
        chain: "TRON (TRC-20)",
        risk_level: "critical",
        label: "Known P2P Cash-Out Aggregator",
        cluster: "MULE-USDT-CLUSTER-04",
        notes: "Linked to multiple task-scam and digital-arrest USDT consolidations.",
    },
    "0x71c7656ec7ab88b098defb751b7401b5f6d8976f": {
        chain: "EVM (Ethereum/BSC/Polygon)",
        risk_level: "high",
        label: "Cross-Chain Bridge Router (Flagged)",
        cluster: "BRIDGE-HOP-09",
        notes: "Observed rapid swaps from stolen stablecoins into privacy pools.",
    },
    bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh: {
        chain: "Bitcoin (Bech32)",
        risk_level: "high",
        label: "Reported Ransomware / Sextortion Sink",
        cluster: "BTC-EXTORT-12",
        notes: "Flagged in multiple extortion and phishing complaint packets.",
    },
};

const P2P_ESCROW_KEYWORDS = [
    "usdt trc20",
    "trc-20",
    "binance p2p",
    "release crypto",
    "no bank remark",
    "do not write crypto",
    "third party payment",
    "escrow release",
    "buy usdt",
    "send hash",
    "txid",
    "okx p2p",
    "bybit",
    "kucoin",
    "cross-chain",
    "bridge to",
    "swap to monero",
    "xmr",
    "tornado",
    "mixer",
    "tumbler",
];

const CROSS_CHAIN_HOP_CUES = [
    "bridge",
    "swap",
    "tron to eth",
    "eth to btc",
    "erc20 to trc20",
    "trc20 to erc20",
    "changenow",
    "fixedfloat",
    "sideshift",
    "cross-chain",
];

export const SAMPLE_WALLET_SCANS = [
    {
        label: "Flagged TRON TRC-20 P2P Sink",
        wallet_address: "T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb",
        context_notes:
            "Buy USDT TRC20 on Binance P2P, do not write crypto in bank remark, send hash immediately so escrow release completes and bridge to ERC20.",
        tx_hash: "0x4e1a8f90d2b44c11a8b90e3f21c07d44e119b2a8",
    },
    {
        label: "Valid EVM Address (Clean Context)",
        wallet_address: "0xAb5801a7D398351b8bE11C439e05C5B3259aeC9B",
        context_notes: "Public donation address check.",
        tx_hash: "",
    },
    {
        label: "Flagged Bitcoin Bech32 Sink",
        wallet_address: "bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh",
        context_notes: "Demanded swap to Monero after deposit via mixer.",
        tx_hash: "",
    },
];

function detectChainLocally(address) {
    const clean = String(address || "").trim();
    if (EVM_REGEX.test(clean)) {
        const body = clean.slice(2);
        const isMixed = body !== body.toLowerCase() && body !== body.toUpperCase();
        return {
            chain: "EVM (Ethereum / BSC / Polygon)",
            format: "Hex-40",
            is_valid_format: true,
            checksum_status: isMixed
                ? "eip55_mixed_case_present"
                : "valid_hex_no_case_checksum",
        };
    }
    if (TRON_REGEX.test(clean)) {
        return {
            chain: "TRON (TRC-20)",
            format: "Base58",
            is_valid_format: true,
            checksum_status: "valid_tron_syntax",
        };
    }
    if (BTC_BECH32_REGEX.test(clean)) {
        const uniform =
            clean === clean.toLowerCase() || clean === clean.toUpperCase();
        return {
            chain: "Bitcoin (Native SegWit / Bech32)",
            format: "Bech32",
            is_valid_format: uniform,
            checksum_status: uniform
                ? "valid_bech32_syntax"
                : "mixed_case_bech32_error",
        };
    }
    if (BTC_BASE58_REGEX.test(clean)) {
        return {
            chain: "Bitcoin (Legacy / P2SH Base58)",
            format: "Base58",
            is_valid_format: true,
            checksum_status: "valid_base58_syntax",
        };
    }
    return {
        chain: "Unknown / Unsupported",
        format: "Unrecognized",
        is_valid_format: false,
        checksum_status: "invalid",
    };
}

export function screenCryptoWalletLocally({
    walletAddress = "",
    contextNotes = "",
    txHash = "",
}) {
    const cleanAddr = String(walletAddress || "").trim();
    if (!cleanAddr) {
        throw new Error("Enter a blockchain wallet address to screen.");
    }

    const chainInfo = detectChainLocally(cleanAddr);
    const lowerAddr = cleanAddr.toLowerCase();
    const lowerNotes = `${contextNotes} ${txHash}`.toLowerCase();

    let watchlistMatch = null;
    for (const [watchAddr, meta] of Object.entries(LOCAL_WATCHLIST)) {
        if (watchAddr.toLowerCase() === lowerAddr) {
            watchlistMatch = { address: watchAddr, ...meta };
            break;
        }
    }

    let riskScore = 0;
    const flags = [];

    if (!chainInfo.is_valid_format) {
        riskScore += 20;
        flags.push({
            code: "INVALID_WALLET_FORMAT",
            severity: "medium",
            title: "Unrecognized or Malformed Wallet Format",
            detail:
                "Address does not match standard EVM, TRON TRC-20, or Bitcoin Bech32/Base58 formats.",
        });
    }

    if (watchlistMatch) {
        riskScore += watchlistMatch.risk_level === "critical" ? 65 : 50;
        flags.push({
            code: "LOCAL_WATCHLIST_HIT",
            severity: watchlistMatch.risk_level,
            title: `Local Watchlist Match: ${watchlistMatch.label}`,
            detail: `Cluster ${watchlistMatch.cluster} — ${watchlistMatch.notes}`,
        });
    }

    const p2pCues = [
        ...new Set(P2P_ESCROW_KEYWORDS.filter((kw) => lowerNotes.includes(kw))),
    ].sort();
    if (p2pCues.length > 0) {
        riskScore += Math.min(35, 15 + p2pCues.length * 6);
        flags.push({
            code: "HIGH_RISK_P2P_ESCROW_INSTRUCTIONS",
            severity: "high",
            title: "High-Risk P2P / Off-Ramp Escrow Instructions",
            detail: `Detected cash-out or bank-evasion cues: ${p2pCues.join(", ")}.`,
        });
    }

    const crossChainCues = [
        ...new Set(CROSS_CHAIN_HOP_CUES.filter((kw) => lowerNotes.includes(kw))),
    ].sort();
    if (crossChainCues.length > 0) {
        riskScore += 25;
        flags.push({
            code: "CROSS_CHAIN_HOP_INDICATOR",
            severity: "critical",
            title: "Cross-Chain Bridge / Mixer Hop Detected",
            detail: `Detected obfuscation/bridging cues (${crossChainCues.join(", ")}). Flag for expedited VASP subpoena packet.`,
        });
    }

    const clampedScore = Math.min(100, riskScore);
    let riskBand = "low";
    let subpoenaPriority = false;
    let recommendation =
        "No local watchlist hits or P2P laundering cues matched. Always verify recipient identity before irreversible crypto transfers.";

    if (clampedScore >= 65) {
        riskBand = "critical";
        subpoenaPriority = true;
        recommendation =
            "CRITICAL CASH-OUT RISK. Include this address, chain type, and transaction hash in an urgent VASP/Exchange freeze & KYC subpoena packet under 1930 / FIU-IND coordination.";
    } else if (clampedScore >= 35) {
        riskBand = "high";
        subpoenaPriority = true;
        recommendation =
            "Elevated P2P laundering indicators. Preserve chat instructions and verify on an official block explorer before disbursing funds.";
    }

    return {
        wallet_address: cleanAddr,
        tx_hash: String(txHash || "").trim() || null,
        chain_analysis: chainInfo,
        watchlist_match: watchlistMatch,
        risk_score: clampedScore,
        risk_band: riskBand,
        subpoena_priority: subpoenaPriority,
        p2p_cues: p2pCues,
        cross_chain_cues: crossChainCues,
        recommendation,
        flags,
    };
}