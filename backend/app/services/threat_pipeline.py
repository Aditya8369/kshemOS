"""Cross-engine threat correlation, IOC normalization, OCC graph ingestion, and human-gated safeguard orchestration."""

from __future__ import annotations

import hashlib
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from app.services.cfcfrms_outbox import CFCFRMSOutboxService
from app.services.entity_resolution import (
    entity_registry,
    normalize_ifsc,
    normalize_phone,
    normalize_vpa,
)
from app.services.fraud_graph import FLAGGED_ACCOUNTS, mutate_graph
from app.services.graph_occ_store import graph_occ_store
from app.services.privacy_threat_bloom import k_anon_index, regional_bloom
from app.services.scam_detection import analyze_transcript
from app.services.velocity_smurf_detector import analyze_velocity_splits
from app.services.detection_performance import detection_monitor

_PHONE_RE = re.compile(r"(?:\+?91[-.\s]?)?([6-9]\d{4}[-.\s]?\d{5})")
_VPA_RE = re.compile(r"\b([a-zA-Z0-9._-]{2,}@[a-zA-Z]{2,32})\b")
_IFSC_RE = re.compile(r"\b([A-Za-z]{4}0[A-Za-z0-9]{6})\b")
_ACCT_RE = re.compile(r"\b(?:ACC[-_ ]?\d{3,10}|\d{9,18})\b")
_URL_RE = re.compile(r"https?://[^\s<>'\"]+", re.IGNORECASE)

_MODAL_WEIGHTS: dict[str, float] = {
    "transcript": 0.85,
    "audio_deepfake": 0.82,
    "velocity_smurf": 0.90,
    "domain_intel": 0.78,
    "telecom_cli": 0.75,
    "upi_risk": 0.80,
}

_lock = threading.RLock()
_proposals: dict[str, dict[str, Any]] = {}
_outbox_service = CFCFRMSOutboxService()


def reset_pipeline_state() -> None:
    with _lock:
        _proposals.clear()
    entity_registry.reset()
    graph_occ_store.reset()


def extract_canonical_iocs(
    *,
    transcript: str = "",
    suspect_phone: str | None = None,
    suspect_vpa: str | None = None,
    beneficiary_account: str | None = None,
    beneficiary_ifsc: str | None = None,
    urls: list[str] | None = None,
) -> dict[str, list[str]]:
    """Extract and canonicalize typed indicators across text and structured fields."""
    phones: set[str] = set()
    vpas: set[str] = set()
    ifscs: set[str] = set()
    accounts: set[str] = set()
    domains: set[str] = set()

    if suspect_phone:
        np_val = normalize_phone(suspect_phone)
        if np_val:
            phones.add(np_val)
    for m in _PHONE_RE.findall(transcript or ""):
        np_val = normalize_phone(m)
        if np_val:
            phones.add(np_val)

    if suspect_vpa:
        nv = normalize_vpa(suspect_vpa)
        if nv:
            vpas.add(nv)
    for m in _VPA_RE.findall(transcript or ""):
        nv = normalize_vpa(m)
        if nv:
            vpas.add(nv)

    if beneficiary_ifsc:
        ni = normalize_ifsc(beneficiary_ifsc)
        if ni:
            ifscs.add(ni)
    for m in _IFSC_RE.findall(transcript or ""):
        ni = normalize_ifsc(m)
        if ni:
            ifscs.add(ni)

    if beneficiary_account:
        accounts.add(re.sub(r"\s+", "", beneficiary_account).upper())
    for m in _ACCT_RE.findall(transcript or ""):
        accounts.add(re.sub(r"\s+", "", m).upper())

    all_urls = list(urls or []) + _URL_RE.findall(transcript or "")
    for u in all_urls:
        parsed = urlparse(u if "://" in u else f"https://{u}")
        host = (parsed.hostname or "").strip().lower()
        if host:
            domains.add(host)

    return {
        "phones": sorted(phones),
        "vpas": sorted(vpas),
        "ifscs": sorted(ifscs),
        "accounts": sorted(accounts),
        "domains": sorted(domains),
    }


def fuse_modal_risk(signals: dict[str, float]) -> dict[str, Any]:
    """Compute bounded [0, 1] monotonic Noisy-OR probability with corroboration boost."""
    surviving = 1.0
    strong_modalities = 0
    weighted_contributions: dict[str, float] = {}

    for modality, raw_p in sorted(signals.items()):
        p = max(0.0, min(1.0, float(raw_p)))
        w = _MODAL_WEIGHTS.get(modality, 0.70)
        eff = max(0.0, min(1.0, p * w))
        weighted_contributions[modality] = round(eff, 4)
        surviving *= 1.0 - eff
        if p >= 0.50:
            strong_modalities += 1

    base_prob = 1.0 - surviving
    corroboration_bonus = min(0.12, max(0, strong_modalities - 1) * 0.04) if base_prob > 0 else 0.0
    fused_prob = max(0.0, min(1.0, base_prob + corroboration_bonus))

    if fused_prob >= 0.80:
        band = "critical"
    elif fused_prob >= 0.60:
        band = "high"
    elif fused_prob >= 0.35:
        band = "medium"
    else:
        band = "low"

    return {
        "fused_probability": round(fused_prob, 4),
        "fused_score_100": round(fused_prob * 100.0, 2),
        "risk_band": band,
        "corroborating_modalities": strong_modalities,
        "corroboration_bonus": round(corroboration_bonus, 4),
        "contributions": weighted_contributions,
    }


def _hash_indicator_for_mesh(kind: str, value: str) -> str:
    return hashlib.sha256(f"ioc:{kind}:{value.strip().lower()}".encode("utf-8")).hexdigest()[:32]


def _ingest_to_graphs(
    *,
    incident_id: str,
    jurisdiction: str,
    iocs: dict[str, list[str]],
    confidence: float,
    source_engine: str,
) -> dict[str, Any]:
    observed_at = datetime.now(timezone.utc).isoformat()
    edges_added = 0
    total_retries = 0
    latest_version = graph_occ_store.get_snapshot().version

    targets: list[tuple[str, str]] = []
    for ph in iocs["phones"]:
        targets.append((f"PHONE:{ph}", "SUSPECT_PHONE_LINK"))
    for vpa in iocs["vpas"]:
        targets.append((f"VPA:{vpa}", "SUSPECT_VPA_LINK"))
    for acct in iocs["accounts"]:
        targets.append((acct, "SUSPECT_ACCOUNT_LINK"))
    for dom in iocs["domains"]:
        targets.append((f"DOMAIN:{dom}", "PHISHING_DOMAIN_LINK"))

    for target_node, rel_type in targets:
        snap, retries = graph_occ_store.add_edge_with_retry(
            source=f"INCIDENT:{incident_id}",
            target=target_node,
            relationship_type=rel_type,
            jurisdiction=jurisdiction,
            case_id=incident_id,
            confidence=confidence,
            source_engine=source_engine,
            observed_at=observed_at,
        )
        edges_added += 1
        total_retries += retries
        latest_version = snap.version
        with mutate_graph() as nx_graph:
            nx_graph.add_edge(
                f"INCIDENT:{incident_id}",
                target_node,
                relationship_type=rel_type,
                confidence=confidence,
                source_engine=source_engine,
            )
            if confidence >= 0.72 and target_node.startswith("ACC"):
                FLAGGED_ACCOUNTS.add(target_node)

    return {
        "edges_ingested": edges_added,
        "occ_retries": total_retries,
        "graph_version": latest_version,
    }


def _correlate_threat_impl(payload: dict[str, Any]) -> dict[str, Any]:
    """Run full multi-engine correlation, entity blocking, OCC graph ingestion, and safeguard staging."""
    incident_id = str(payload.get("incident_id") or f"INC-PIPE-{uuid.uuid4().hex[:6].upper()}")
    jurisdiction = str(payload.get("jurisdiction") or "Central Zone")
    transcript = str(payload.get("transcript") or "")
    suspect_name = str(payload.get("suspect_name") or "")
    suspect_phone = payload.get("suspect_phone")
    suspect_vpa = payload.get("suspect_vpa")
    beneficiary_account = payload.get("beneficiary_account")
    beneficiary_ifsc = payload.get("beneficiary_ifsc")
    utr_number = payload.get("utr_number")
    urls = list(payload.get("urls") or [])
    transfers = list(payload.get("transfers") or [])

    iocs = extract_canonical_iocs(
        transcript=transcript,
        suspect_phone=suspect_phone,
        suspect_vpa=suspect_vpa,
        beneficiary_account=beneficiary_account,
        beneficiary_ifsc=beneficiary_ifsc,
        urls=urls,
    )

    signals: dict[str, float] = {}
    if transcript.strip():
        scam_res = analyze_transcript(transcript)
        signals["transcript"] = round(min(1.0, float(scam_res.get("risk_score", 0)) / 100.0), 4)

    if transfers:
        src = beneficiary_account or (iocs["accounts"][0] if iocs["accounts"] else incident_id)
        vel_res = analyze_velocity_splits(source_account=src, transfers=transfers)
        signals["velocity_smurf"] = round(min(1.0, float(vel_res.get("risk_score", 0)) / 100.0), 4)

    for key in ("audio_deepfake", "domain_intel", "telecom_cli", "upi_risk"):
        val = payload.get(f"{key}_score")
        if val is not None:
            signals[key] = max(0.0, min(1.0, float(val)))

    fusion = fuse_modal_risk(signals)

    entity_cluster = entity_registry.ingest_record(
        {
            "report_id": incident_id,
            "phone": iocs["phones"][0] if iocs["phones"] else "",
            "vpa": iocs["vpas"][0] if iocs["vpas"] else "",
            "ifsc": iocs["ifscs"][0] if iocs["ifscs"] else "",
            "account": iocs["accounts"][0] if iocs["accounts"] else "",
            "name": suspect_name,
        }
    )

    graph_ingest = _ingest_to_graphs(
        incident_id=incident_id,
        jurisdiction=jurisdiction,
        iocs=iocs,
        confidence=fusion["fused_probability"],
        source_engine="threat_pipeline",
    )

    # Publish anonymized IOC tokens to Bloom filter / k-anonymity buckets above threshold (no raw PII)
    bloom_published: list[str] = []
    if fusion["fused_probability"] >= 0.65:
        for ph in iocs["phones"]:
            token = _hash_indicator_for_mesh("phone", ph)
            regional_bloom.add(token)
            k_anon_index.add_indicator(token)
            bloom_published.append(f"phone:{token[:10]}")
        for vpa in iocs["vpas"]:
            token = _hash_indicator_for_mesh("vpa", vpa)
            regional_bloom.add(token)
            k_anon_index.add_indicator(token)
            bloom_published.append(f"vpa:{token[:10]}")
        for dom in iocs["domains"]:
            token = _hash_indicator_for_mesh("domain", dom)
            regional_bloom.add(token)
            k_anon_index.add_indicator(token)
            bloom_published.append(f"domain:{token[:10]}")

    # Human-gated CFCFRMS 1930 / freeze staging when high risk + financial identifiers exist
    staged_proposal = None
    has_fin_target = bool(iocs["ifscs"] and (utr_number or iocs["accounts"] or iocs["vpas"]))
    if fusion["fused_probability"] >= 0.72 and has_fin_target:
        prop_id = f"PROP-{uuid.uuid4().hex[:8].upper()}"
        target_ifsc = iocs["ifscs"][0]
        target_utr = str(utr_number or (iocs["accounts"][0] if iocs["accounts"] else iocs["vpas"][0]))
        staged_proposal = {
            "proposal_id": prop_id,
            "incident_id": incident_id,
            "jurisdiction": jurisdiction,
            "action_type": "CFCFRMS_1930_FREEZE_STAGE",
            "requires_human_approval": True,
            "status": "PENDING_HUMAN_APPROVAL",
            "utr_number": target_utr,
            "beneficiary_ifsc": target_ifsc,
            "fused_probability": fusion["fused_probability"],
            "created_at": datetime.now(timezone.utc).isoformat(),
            "approved_by": None,
            "outbox_receipt": None,
        }
        with _lock:
            _proposals[prop_id] = staged_proposal

    return {
        "incident_id": incident_id,
        "jurisdiction": jurisdiction,
        "iocs": iocs,
        "signals": signals,
        "fusion": fusion,
        "entity_cluster": entity_cluster,
        "graph_ingestion": graph_ingest,
        "bloom_indicators_published": bloom_published,
        "staged_proposal": staged_proposal,
    }



def correlate_threat(payload: dict[str, Any]) -> dict[str, Any]:
    """Run threat correlation while recording payload-free performance metrics."""
    started = time.perf_counter()
    success = False

    try:
        result = _correlate_threat_impl(payload)
        success = True
        return result
    finally:
        duration_ms = (time.perf_counter() - started) * 1000
        detection_monitor.record(
            "threat_pipeline",
            duration_ms,
            success=success,
            available=True,
        )


def list_proposals(status_filter: str | None = None) -> list[dict[str, Any]]:
    with _lock:
        items = list(_proposals.values())
    if status_filter:
        items = [p for p in items if p["status"] == status_filter]
    return [dict(p) for p in items]


def approve_safeguard_proposal(
    proposal_id: str,
    *,
    officer_id: str,
    notes: str = "",
) -> dict[str, Any]:
    with _lock:
        prop = _proposals.get(proposal_id)
        if prop is None:
            raise KeyError(f"Unknown safeguard proposal: {proposal_id}")
        if prop["status"] == "APPROVED_AND_STAGED":
            return dict(prop)

        receipt = _outbox_service.submit_or_deduplicate(
            incident_id=prop["incident_id"],
            utr_number=prop["utr_number"],
            beneficiary_ifsc=prop["beneficiary_ifsc"],
            payload={"proposal_id": proposal_id, "approved_by": officer_id, "notes": notes},
        )
        prop["status"] = "APPROVED_AND_STAGED"
        prop["approved_by"] = officer_id
        prop["approval_notes"] = notes
        prop["approved_at"] = datetime.now(timezone.utc).isoformat()
        prop["outbox_receipt"] = receipt
        return dict(prop)
