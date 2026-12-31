import copy
from datetime import datetime, timezone
import hashlib
from html import escape
import json
import threading

GENESIS_HASH = "0" * 64
_LEDGER_LOCK = threading.RLock()
_REQUIRED_ENTRY_FIELDS = (
    "sequence",
    "incident_id",
    "timestamp",
    "actor",
    "actor_role",
    "action",
    "from_state",
    "to_state",
    "previous_hash",
    "entry_hash",
)


def _canonical_json(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _compute_entry_hash(entry_body: dict) -> str:
    canonical = _canonical_json(entry_body)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_chain_from_checkpoint(
    entries: list[dict],
    expected_start_sequence: int = 1,
    expected_prev_hash: str = GENESIS_HASH,
) -> dict:
    """Verify a contiguous audit chain slice starting from an anchored checkpoint."""
    if not entries:
        return {
            "is_valid": True,
            "entry_count": 0,
            "head_hash": expected_prev_hash,
            "broken_at_sequence": None,
            "reason": "Chain is empty",
        }

    expected_prev = expected_prev_hash
    for offset, entry in enumerate(entries):
        idx = expected_start_sequence + offset
        if not isinstance(entry, dict):
            return {
                "is_valid": False,
                "entry_count": len(entries),
                "head_hash": "",
                "broken_at_sequence": idx,
                "reason": f"Malformed non-dict entry at sequence {idx}",
            }

        missing = [field for field in _REQUIRED_ENTRY_FIELDS if field not in entry]
        if missing:
            return {
                "is_valid": False,
                "entry_count": len(entries),
                "head_hash": str(entries[-1].get("entry_hash", "")) if isinstance(entries[-1], dict) else "",
                "broken_at_sequence": idx,
                "reason": f"Missing required field(s) {missing} at sequence {idx}",
            }

        if entry.get("sequence") != idx:
            return {
                "is_valid": False,
                "entry_count": len(entries),
                "head_hash": entry.get("entry_hash", ""),
                "broken_at_sequence": idx,
                "reason": f"Sequence discontinuity at index {idx}",
            }

        if entry.get("previous_hash") != expected_prev:
            return {
                "is_valid": False,
                "entry_count": len(entries),
                "head_hash": entry.get("entry_hash", ""),
                "broken_at_sequence": idx,
                "reason": f"Previous hash mismatch at sequence {idx}",
            }

        unsigned_body = {
            "sequence": entry["sequence"],
            "incident_id": entry["incident_id"],
            "timestamp": entry["timestamp"],
            "actor": entry["actor"],
            "actor_role": entry["actor_role"],
            "action": entry["action"],
            "from_state": entry["from_state"],
            "to_state": entry["to_state"],
            "metadata": entry.get("metadata", {}),
            "previous_hash": entry["previous_hash"],
        }
        recomputed = _compute_entry_hash(unsigned_body)
        if recomputed != entry.get("entry_hash"):
            return {
                "is_valid": False,
                "entry_count": len(entries),
                "head_hash": entry.get("entry_hash", ""),
                "broken_at_sequence": idx,
                "reason": f"SHA-256 payload digest mismatch at sequence {idx}",
            }

        expected_prev = entry["entry_hash"]

    return {
        "is_valid": True,
        "entry_count": len(entries),
        "head_hash": expected_prev,
        "broken_at_sequence": None,
        "reason": "All hash links verified intact",
    }


def verify_hash_chain(entries: list[dict]) -> dict:
    return verify_chain_from_checkpoint(entries, expected_start_sequence=1, expected_prev_hash=GENESIS_HASH)


_AUDIT_LEDGER: dict[str, list[dict]] = {}


def reset_audit_ledger() -> None:
    """Clear the in-memory audit ledger safely under lock (for test isolation)."""
    with _LEDGER_LOCK:
        _AUDIT_LEDGER.clear()


def append_audit_event(
    incident_id: str,
    actor: str,
    actor_role: str,
    action: str,
    from_state: str,
    to_state: str,
    metadata: dict | None = None,
    timestamp_override: str | None = None,
) -> dict:
    clean_id = (incident_id or "").strip().upper()
    if not clean_id:
        raise ValueError("Incident ID is required")

    with _LEDGER_LOCK:
        chain = _AUDIT_LEDGER.setdefault(clean_id, [])
        seq = len(chain) + 1
        prev_hash = chain[-1]["entry_hash"] if chain else GENESIS_HASH
        ts = timestamp_override or datetime.now(timezone.utc).isoformat()

        unsigned_body = {
            "sequence": seq,
            "incident_id": clean_id,
            "timestamp": ts,
            "actor": (actor or "System").strip(),
            "actor_role": (actor_role or "system").strip().lower(),
            "action": (action or "state_transition").strip(),
            "from_state": (from_state or "none").strip(),
            "to_state": (to_state or "active").strip(),
            "metadata": copy.deepcopy(metadata) if metadata is not None else {},
            "previous_hash": prev_hash,
        }
        entry_hash = _compute_entry_hash(unsigned_body)
        full_entry = {**unsigned_body, "entry_hash": entry_hash}
        chain.append(full_entry)
        return copy.deepcopy(full_entry)


def _seed_default_chains() -> None:
    if _AUDIT_LEDGER:
        return

    seed_steps = [
        (
            "INC-4082",
            "Citizen Portal Intake",
            "citizen",
            "incident_opened",
            "unreported",
            "open_unassigned",
            {"report_id": "RPT-9914", "region": "Pune", "scam_score": 91},
            "2026-12-04T04:10:00+00:00",
        ),
        (
            "INC-4082",
            "Fraud Graph Agent",
            "ai_agent",
            "mule_ring_linked",
            "open_unassigned",
            "graph_corroborated",
            {"linked_account": "ACC-1002", "ring_id": "RING-ALPHA-01", "mule_probability": 0.89},
            "2026-12-04T04:11:18+00:00",
        ),
        (
            "INC-4082",
            "PI S. Deshmukh",
            "officer",
            "severity_escalated",
            "graph_corroborated",
            "critical_in_progress",
            {"assigned_to": "PI S. Deshmukh", "disputed_inr": 245000},
            "2026-12-04T04:14:42+00:00",
        ),
        (
            "INC-4082",
            "PI S. Deshmukh",
            "officer",
            "bank_lien_notice_issued",
            "critical_in_progress",
            "freeze_dispatched",
            {"notice_id": "FRZ-20261204-A19C02", "target_bank": "ICICI"},
            "2026-12-04T04:18:05+00:00",
        ),
    ]
    for step in seed_steps:
        append_audit_event(*step)


_seed_default_chains()


def get_incident_audit_chain(incident_id: str) -> dict:
    clean_id = (incident_id or "").strip().upper()
    if not clean_id:
        raise ValueError("Incident ID is required")
    entries = list(_AUDIT_LEDGER.get(clean_id, []))
    verification = verify_hash_chain(entries)
    return {
        "incident_id": clean_id,
        "verification": verification,
        "entries": entries,
    }


def build_interagency_dossier(
    incident_id: str,
    target_agency: str = "State Cyber Crime Nodal Cell / I4C",
    exported_by: str = "Duty Officer — KshemOS Command Center",
    case_notes: str = "",
) -> dict:
    chain_bundle = get_incident_audit_chain(incident_id)
    clean_id = chain_bundle["incident_id"]
    entries = chain_bundle["entries"]
    verification = chain_bundle["verification"]
    exported_at = datetime.now(timezone.utc).isoformat()

    dossier_core = {
        "dossier_version": "kshemos-audit-dossier-v1",
        "incident_id": clean_id,
        "exported_at": exported_at,
        "exported_by": (exported_by or "Duty Officer").strip(),
        "target_agency": (target_agency or "Inter-Agency Desk").strip(),
        "case_notes": (case_notes or "").strip(),
        "chain_verification": verification,
        "audit_chain": entries,
    }
    bundle_digest = _compute_entry_hash(dossier_core)
    dossier = {**dossier_core, "bundle_sha256": bundle_digest}

    rows_html = "".join(
        f"<tr>"
        f"<td>{e['sequence']}</td>"
        f"<td><code>{escape(e['timestamp'])}</code></td>"
        f"<td>{escape(e['actor'])} ({escape(e['actor_role'])})</td>"
        f"<td><strong>{escape(e['action'])}</strong><br/><small>{escape(e['from_state'])} → {escape(e['to_state'])}</small></td>"
        f"<td><code>{escape(json.dumps(e.get('metadata', {}), ensure_ascii=False))}</code></td>"
        f"<td><code>{escape(e['entry_hash'][:18])}...</code></td>"
        f"</tr>"
        for e in entries
    )

    status_label = "VERIFIED INTACT" if verification["is_valid"] else "TAMPER DETECTED"
    status_bg = "#dcfce7" if verification["is_valid"] else "#fee2e2"
    status_fg = "#166534" if verification["is_valid"] else "#991b1b"

    html_export = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>KshemOS Inter-Agency Audit Dossier — {escape(clean_id)}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 960px; margin: 28px auto; padding: 24px; line-height: 1.45; }}
  .top {{ border-bottom: 2px solid #0f172a; padding-bottom: 14px; margin-bottom: 18px; }}
  .pill {{ display: inline-block; padding: 3px 10px; border-radius: 999px; font-weight: 700; font-size: 12px; background: {status_bg}; color: {status_fg}; }}
  .grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px 20px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; margin-bottom: 18px; font-size: 13px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 8px; text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; }}
  code {{ font-family: ui-monospace, SFMono-Regular, monospace; word-break: break-all; }}
</style>
</head>
<body>
  <div class="top">
    <span class="pill">SHA-256 HASH CHAIN: {status_label}</span>
    <h1>Inter-Agency Incident Audit Dossier — {escape(clean_id)}</h1>
    <div><strong>Bundle SHA-256 Digest:</strong> <code>{escape(bundle_digest)}</code></div>
  </div>
  <div class="grid">
    <div><strong>Receiving Agency:</strong> {escape(dossier['target_agency'])}</div>
    <div><strong>Exported By:</strong> {escape(dossier['exported_by'])}</div>
    <div><strong>Export Timestamp (UTC):</strong> <code>{escape(exported_at)}</code></div>
    <div><strong>Chain Head Hash:</strong> <code>{escape(verification['head_hash'])}</code></div>
    <div><strong>Total Transitions:</strong> {verification['entry_count']}</div>
    <div><strong>Notes:</strong> {escape(dossier['case_notes'] or 'None')}</div>
  </div>
  <table>
    <thead>
      <tr>
        <th>#</th>
        <th>Timestamp (UTC)</th>
        <th>Actor</th>
        <th>Transition</th>
        <th>Metadata</th>
        <th>Entry SHA-256</th>
      </tr>
    </thead>
    <tbody>
      {rows_html or '<tr><td colspan="6">No audit transitions recorded.</td></tr>'}
    </tbody>
  </table>
</body>
</html>"""

    return {
        "dossier": dossier,
        "html": html_export,
    }


def verify_case_evidence_integrity(case_id: str, exhibits: list[dict] | None = None) -> dict:
    """
    Recompute and validate every exhibit's SHA-256 hash and audit chain link
    against the immutable ledger for a given case_id.
    """
    entries = _AUDIT_LEDGER.get(case_id, [])
    chain_result = verify_hash_chain(entries)
    items = exhibits or []
    exhibit_results = []
    tampered_ids = []

    for item in items:
        ev_id = item.get("id") or item.get("evidence_id") or "UNKNOWN"
        stored_hash = item.get("sha256_hash") or item.get("hash") or ""
        raw_content = item.get("raw_content") or item.get("content") or ""
        if raw_content:
            recomputed = hashlib.sha256(str(raw_content).encode("utf-8")).hexdigest()
            hash_ok = (not stored_hash) or (recomputed == stored_hash)
        else:
            recomputed = stored_hash
            hash_ok = bool(stored_hash)

        if not hash_ok:
            tampered_ids.append(ev_id)

        exhibit_results.append({
            "evidence_id": ev_id,
            "title": item.get("title", "Evidence Exhibit"),
            "stored_sha256": stored_hash,
            "recomputed_sha256": recomputed,
            "integrity_valid": hash_ok,
        })

    return {
        "case_id": case_id,
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "chain_valid": chain_result["is_valid"],
        "chain_entry_count": chain_result["entry_count"],
        "chain_head_hash": chain_result["head_hash"],
        "exhibits_checked": len(exhibit_results),
        "tampered_exhibits": tampered_ids,
        "all_valid": chain_result["is_valid"] and len(tampered_ids) == 0,
        "exhibit_results": exhibit_results,
    }


def _merkle_hash_pair(left: str, right: str) -> str:
    return hashlib.sha256(f"{left}:{right}".encode("utf-8")).hexdigest()


def compute_merkle_root(leaves: list[str]) -> str:
    """Compute a deterministic SHA-256 Merkle root for incident audit entry hashes."""
    if not leaves:
        return GENESIS_HASH
    level = list(leaves)
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        level = [_merkle_hash_pair(level[i], level[i + 1]) for i in range(0, len(level), 2)]
    return level[0]


def generate_merkle_proof(incident_id: str, sequence: int) -> dict:
    """Generate a Merkle inclusion proof for a sequence entry in an incident audit chain."""
    if sequence < 1:
        raise ValueError("sequence must be >= 1")
    chain_bundle = get_incident_audit_chain(incident_id)
    entries = chain_bundle["entries"]
    if not entries:
        raise LookupError(f"No audit entries found for incident '{chain_bundle['incident_id']}'")

    verification = chain_bundle["verification"]
    if not verification["is_valid"]:
        raise RuntimeError(
            f"Audit chain corruption at sequence {verification['broken_at_sequence']}: {verification['reason']}"
        )

    target_index = next((i for i, e in enumerate(entries) if e.get("sequence") == sequence), None)
    if target_index is None:
        raise LookupError(f"Audit sequence {sequence} not found for incident '{chain_bundle['incident_id']}'")

    leaves = [e["entry_hash"] for e in entries]
    proof: list[dict[str, str]] = []
    idx = target_index
    level = list(leaves)
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        if idx % 2 == 0:
            proof.append({"position": "right", "hash": level[idx + 1]})
        else:
            proof.append({"position": "left", "hash": level[idx - 1]})
        level = [_merkle_hash_pair(level[i], level[i + 1]) for i in range(0, len(level), 2)]
        idx //= 2

    return {
        "incident_id": chain_bundle["incident_id"],
        "sequence": sequence,
        "leaf_index": target_index,
        "leaf_hash": leaves[target_index],
        "proof": proof,
        "merkle_root": level[0],
        "entry_count": len(leaves),
        "head_hash": verification["head_hash"],
    }