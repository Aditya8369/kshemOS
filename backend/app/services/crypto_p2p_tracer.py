from datetime import datetime, timezone
from html import escape
import re
from uuid import uuid4

TRON_ADDR_PATTERN = re.compile(r"^T[1-9A-HJ-NP-Za-km-z]{33}$")
EVM_ADDR_PATTERN = re.compile(r"^0x[a-fA-F0-9]{40}$")
TX_HASH_PATTERN = re.compile(r"^(?:0x)?[a-fA-F0-9]{64}$")

KNOWN_EXCHANGE_TAGS = {
    "T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb": {
        "label": "Offshore P2P Escrow Desk (Hot Wallet)",
        "entity": "Unverified Offshore VASP Cluster",
        "risk_weight": 42,
        "fiu_registered": False,
        "vasp_contact": "compliance@offshore-vasp-escalation.example",
    },
    "TJDENsfBJs4RFETt1X1W8wMDc8M5XnJhCe": {
        "label": "Binance Hot Wallet 2 (TRC-20)",
        "entity": "Binance (Global Deposit Cluster)",
        "risk_weight": 20,
        "fiu_registered": True,
        "vasp_contact": "lawenforcement@binance.com",
    },
    "0x28c6c06298d514db089934071355e5743bf21d60": {
        "label": "Binance 14 (ERC-20 Deposit Aggregator)",
        "entity": "Binance",
        "risk_weight": 20,
        "fiu_registered": True,
        "vasp_contact": "lawenforcement@binance.com",
    },
    "0x71c7656ec7ab88b098defb751b7401b5f6d8976f": {
        "label": "Flagged Cross-Chain Bridge Router",
        "entity": "DeFi Bridge / Swap Pool",
        "risk_weight": 48,
        "fiu_registered": False,
        "vasp_contact": "security@bridge-router.example",
    },
    "0x21a31ee1afc51d94c2efccaa2092ad1028285549": {
        "label": "KuCoin / Offshore Deposit Hot Wallet",
        "entity": "KuCoin",
        "risk_weight": 26,
        "fiu_registered": True,
        "vasp_contact": "lawenforcement@kucoin.com",
    },
}

DEFAULT_VDA_STATUTES = [
    "Section 106, Bharatiya Nagarik Suraksha Sanhita (BNSS), 2023 (legacy Sec 102 CrPC) — Seizure/freezing of Virtual Digital Assets (VDAs) suspected to be proceeds of cyber crime.",
    "Section 94, BNSS, 2023 (legacy Sec 91 CrPC) — Production of exchange KYC, linked bank/UPI handles, login IP logs, device fingerprints, and counterparty order books.",
    "Prevention of Money Laundering Act (PMLA), 2002 — Reporting Entity / FIU-IND VDA Service Provider obligations for suspicious cross-border off-ramp transactions.",
]


def _detect_network(address: str) -> str:
    clean = (address or "").strip()
    if TRON_ADDR_PATTERN.match(clean):
        return "TRON_TRC20"
    if EVM_ADDR_PATTERN.match(clean):
        return "ETH_ERC20"
    return "UNKNOWN"


def _lookup_tag(address: str) -> dict | None:
    clean = (address or "").strip()
    if clean in KNOWN_EXCHANGE_TAGS:
        return KNOWN_EXCHANGE_TAGS[clean]
    lower = clean.lower()
    for known_addr, meta in KNOWN_EXCHANGE_TAGS.items():
        if known_addr.lower() == lower:
            return meta
    return None


def trace_crypto_p2p_flow(
    indian_mule_account: str = "",
    indian_mule_ifsc: str = "",
    ncrp_ack_number: str = "",
    asset: str = "USDT",
    hops: list[dict] | None = None,
) -> dict:
    if not hops:
        raise ValueError("Provide at least one blockchain wallet hop to trace.")

    annotated_hops = []
    cumulative_taint = 20.0
    total_usdt_traced = 0.0
    offshore_vasp_hits = []
    fiu_registered_hits = []

    for idx, hop in enumerate(hops, start=1):
        from_addr = (hop.get("from_address") or "").strip()
        to_addr = (hop.get("to_address") or "").strip()
        tx_hash = (hop.get("tx_hash") or "").strip()
        amount_usdt = round(max(0.0, float(hop.get("amount_usdt", 0) or 0)), 2)
        dwell_min = max(0.0, float(hop.get("dwell_minutes", 10) or 0))
        exchange_hint = (hop.get("exchange_tag") or "").strip()

        network = _detect_network(to_addr) if _detect_network(to_addr) != "UNKNOWN" else _detect_network(from_addr)
        valid_tx_hash = bool(TX_HASH_PATTERN.match(tx_hash)) if tx_hash else False

        tag_meta = _lookup_tag(to_addr)
        hop_taint_delta = 10.0
        hop_flags = []

        if network == "UNKNOWN":
            hop_flags.append("unrecognized_wallet_format")
            hop_taint_delta += 8.0

        if dwell_min <= 10.0:
            hop_flags.append("rapid_peeling_hop")
            hop_taint_delta += 14.0

        if tag_meta:
            hop_taint_delta += float(tag_meta["risk_weight"]) * 0.65
            if not tag_meta["fiu_registered"]:
                hop_flags.append("offshore_unregistered_vasp")
                offshore_vasp_hits.append(
                    {
                        "hop_index": idx,
                        "address": to_addr,
                        "entity": tag_meta["entity"],
                        "label": tag_meta["label"],
                        "vasp_contact": tag_meta["vasp_contact"],
                    }
                )
            else:
                hop_flags.append("fiu_reporting_exchange_deposit")
                fiu_registered_hits.append(
                    {
                        "hop_index": idx,
                        "address": to_addr,
                        "entity": tag_meta["entity"],
                        "label": tag_meta["label"],
                        "vasp_contact": tag_meta["vasp_contact"],
                    }
                )
        elif exchange_hint:
            hop_flags.append("manual_exchange_tag")
            hop_taint_delta += 12.0

        if idx == 1 and indian_mule_account:
            hop_flags.append("linked_inr_mule_offramp")
            hop_taint_delta += 12.0

        # Slight natural decay only on slower hops; rapid peeling preserves near-full taint
        retention = 0.96 if dwell_min <= 15 else 0.88
        cumulative_taint = min(100.0, round(cumulative_taint * retention + hop_taint_delta, 1))
        total_usdt_traced = round(total_usdt_traced + amount_usdt, 2)

        annotated_hops.append(
            {
                "hop_index": idx,
                "network": network,
                "from_address": from_addr,
                "to_address": to_addr,
                "tx_hash": tx_hash or None,
                "tx_hash_valid": valid_tx_hash,
                "amount_usdt": amount_usdt,
                "dwell_minutes": dwell_min,
                "exchange_label": tag_meta["label"] if tag_meta else (exchange_hint or "Unhosted / Unknown Wallet"),
                "entity": tag_meta["entity"] if tag_meta else "Unknown",
                "fiu_registered": tag_meta["fiu_registered"] if tag_meta else False,
                "hop_taint_score": cumulative_taint,
                "flags": hop_flags,
            }
        )

    final_taint = annotated_hops[-1]["hop_taint_score"] if annotated_hops else 0.0
    if final_taint >= 70:
        risk_band = "critical"
    elif final_taint >= 45:
        risk_band = "high"
    else:
        risk_band = "medium"

    return {
        "trace_id": f"VDA-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}",
        "traced_at": datetime.now(timezone.utc).isoformat(),
        "ncrp_ack_number": (ncrp_ack_number or "PENDING-1930").strip(),
        "indian_mule_account": (indian_mule_account or "UNSPECIFIED").strip(),
        "indian_mule_ifsc": (indian_mule_ifsc or "UNSPECIFIED").strip().upper(),
        "asset": (asset or "USDT").strip().upper(),
        "hop_count": len(annotated_hops),
        "total_usdt_volume": total_usdt_traced,
        "terminal_taint_score": final_taint,
        "risk_band": risk_band,
        "offshore_vasp_hits": offshore_vasp_hits,
        "fiu_registered_hits": fiu_registered_hits,
        "hops": annotated_hops,
    }


def build_vda_freeze_notice(
    trace_result: dict,
    investigating_officer: str = "PI Cyber Cell",
    police_station: str = "Cyber Crime Police Station, Pune",
    officer_email: str = "cybercell.pune@mahapolice.gov.in",
    target_vasp_name: str = "Exchange Compliance & Law Enforcement Desk",
    target_vasp_email: str = "lawenforcement@exchange-compliance.example",
) -> dict:
    notice_id = f"VDA-FRZ-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"
    generated_at = datetime.now(timezone.utc).isoformat()
    hops = trace_result.get("hops") or []

    lines = [
        f"URGENT: VDA / CRYPTO ASSET FREEZE & KYC PRESERVATION NOTICE — REF: {notice_id}",
        f"GENERATED (UTC): {generated_at}",
        f"NCRP / 1930 ACK: {trace_result.get('ncrp_ack_number', 'PENDING-1930')}",
        f"TO: {target_vasp_name} ({target_vasp_email})",
        f"FROM: {investigating_officer}, {police_station} ({officer_email})",
        f"ORIGINATING INR MULE ACCOUNT: {trace_result.get('indian_mule_account')} (IFSC: {trace_result.get('indian_mule_ifsc')})",
        f"ASSET / TOTAL TRACED VOLUME: {trace_result.get('asset', 'USDT')} {trace_result.get('total_usdt_volume', 0):,.2f}",
        f"TERMINAL TAINT SCORE: {trace_result.get('terminal_taint_score', 0)}/100 ({str(trace_result.get('risk_band', 'high')).upper()})",
        "",
        "1. STATUTORY AUTHORITY",
        *[f"   - {s}" for s in DEFAULT_VDA_STATUTES],
        "",
        "2. HOP-BY-HOP ON-CHAIN TRAIL",
    ]
    for h in hops:
        lines.append(
            f"   Hop #{h['hop_index']} [{h['network']}] | {h['amount_usdt']:,.2f} {trace_result.get('asset', 'USDT')} | "
            f"From: {h['from_address']} -> To: {h['to_address']} ({h['exchange_label']}) | "
            f"TXID: {h.get('tx_hash') or 'N/A'} | Taint: {h['hop_taint_score']}/100"
        )

    lines.extend(
        [
            "",
            "3. REQUIRED ACTION FROM VASP / FIU-IND REPORTING ENTITY",
            "   (a) Immediately freeze the flagged deposit wallet / linked user UID and halt outbound withdrawals.",
            "   (b) Preserve full KYC, PAN/identity verification, linked INR bank/UPI accounts, and IP login logs.",
            f"   (c) Transmit FIU-IND STR/CTR reference and hold confirmation to {officer_email}.",
        ]
    )

    hop_rows = "".join(
        f"<tr>"
        f"<td>{h['hop_index']}</td>"
        f"<td><code>{escape(h['network'])}</code></td>"
        f"<td><code>{escape(h['from_address'])}</code></td>"
        f"<td><code>{escape(h['to_address'])}</code><br/><small>{escape(h['exchange_label'])}</small></td>"
        f"<td><code>{escape(h.get('tx_hash') or 'N/A')}</code></td>"
        f"<td>{h['amount_usdt']:,.2f}</td>"
        f"<td><strong>{h['hop_taint_score']}/100</strong></td>"
        f"</tr>"
        for h in hops
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>FIU-IND / VDA Freeze Notice — {escape(notice_id)}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 1020px; margin: 28px auto; padding: 24px; line-height: 1.45; }}
  .head {{ border-bottom: 2px solid #0f172a; padding-bottom: 12px; margin-bottom: 18px; }}
  .tag {{ display: inline-block; background: #fee2e2; color: #991b1b; font-weight: 700; padding: 3px 10px; border-radius: 4px; font-size: 12px; }}
  .grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px 20px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; margin-bottom: 16px; font-size: 13px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 11px; margin-top: 10px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 7px; text-align: left; vertical-align: top; word-break: break-all; }}
  th {{ background: #f1f5f9; }}
  code {{ font-family: ui-monospace, SFMono-Regular, monospace; }}
</style>
</head>
<body>
  <div class="head">
    <span class="tag">FIU-IND / VASP URGENT FREEZE NOTICE • BNSS SEC 106 & 94</span>
    <h1>Virtual Digital Asset (VDA) Off-Ramp Freeze Request</h1>
    <div><strong>Notice Ref:</strong> <code>{escape(notice_id)}</code> • <strong>NCRP / 1930 Ack:</strong> <code>{escape(str(trace_result.get('ncrp_ack_number')))}</code></div>
  </div>
  <div class="grid">
    <div><strong>To VASP:</strong> {escape(target_vasp_name)}</div>
    <div><strong>Compliance Email:</strong> <code>{escape(target_vasp_email)}</code></div>
    <div><strong>Originating INR Mule A/C:</strong> <code>{escape(str(trace_result.get('indian_mule_account')))}</code> ({escape(str(trace_result.get('indian_mule_ifsc')))})</div>
    <div><strong>Terminal Taint Score:</strong> <strong>{trace_result.get('terminal_taint_score')}/100 ({escape(str(trace_result.get('risk_band')).upper())})</strong></div>
    <div><strong>Investigating Officer:</strong> {escape(investigating_officer)}</div>
    <div><strong>Police Station:</strong> {escape(police_station)} ({escape(officer_email)})</div>
  </div>
  <h2>Statutory Authority</h2>
  <ul>{"".join(f"<li>{escape(s)}</li>" for s in DEFAULT_VDA_STATUTES)}</ul>
  <h2>On-Chain Hop-by-Hop Trail ({escape(str(trace_result.get('asset', 'USDT')))} {trace_result.get('total_usdt_volume', 0):,.2f})</h2>
  <table>
    <thead><tr><th>Hop</th><th>Network</th><th>From Address</th><th>To Address / Tag</th><th>TX Hash</th><th>Amount</th><th>Taint</th></tr></thead>
    <tbody>{hop_rows}</tbody>
  </table>
</body>
</html>"""

    return {
        "notice_id": notice_id,
        "generated_at": generated_at,
        "target_vasp_name": target_vasp_name,
        "target_vasp_email": target_vasp_email,
        "plain_text": "\n".join(lines),
        "html": html,
    }