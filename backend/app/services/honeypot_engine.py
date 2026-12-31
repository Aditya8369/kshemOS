"""
Stateful Scam-Baiting Honeypot & Citizen Roleplay Simulator Engine.

Provides:
1. Multi-turn conversational scammer personas across 4 core Indian cyber-fraud playbooks:
   - Digital Arrest (CBI / TRAI / Narcotics impersonation)
   - Bank KYC / Account Suspension
   - Courier / Customs Parcel Seizure
   - Prepaid Telegram / YouTube Task Scam
2. Dynamic pressure escalation state machine:
   Low -> Urgency -> Legal Threat -> Isolation Demand
3. Real-time psychological manipulation tactic classification ("Tactic X-Ray").
4. Safe deflection vs. high-risk mistake detection & Citizen Resilience scoring.
5. Automated IOC extraction (UPI VPAs, phishing URLs, phone numbers) bridged
   directly into the NetworkX Fraud Graph Agent and Officer Copilot intel feeds.
"""

from __future__ import annotations

import itertools
import re
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional
from urllib.parse import urlparse

from app.services import fraud_graph

PRESSURE_LEVELS: tuple[str, ...] = (
    "Low",
    "Urgency",
    "Legal Threat",
    "Isolation Demand",
)

_OFFICIAL_SAFE_DOMAINS = frozenset(
    {
        "cybercrime.gov.in",
        "www.cybercrime.gov.in",
        "sancharsaathi.gov.in",
        "rbi.org.in",
        "www.rbi.org.in",
        "trai.gov.in",
        "npci.org.in",
        "cert-in.org.in",
        "gov.in",
    }
)

_KNOWN_UPI_HANDLES = frozenset(
    {
        "okaxis",
        "okicici",
        "oksbi",
        "okhdfcbank",
        "ybl",
        "ibl",
        "axl",
        "paytm",
        "upi",
        "apl",
        "sbi",
        "icici",
        "hdfcbank",
        "kotak",
        "indus",
        "fbl",
        "yesbank",
        "barodampay",
        "mahb",
        "cnrb",
        "pingpay",
        "waaxis",
        "waicici",
        "wasbi",
        "wahdfcbank",
    }
)

_URL_RE = re.compile(r"https?://[^\s<>\"')\]}]+", re.IGNORECASE)
_SUSPICIOUS_DOMAIN_RE = re.compile(
    r"\b([a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:online|top|xyz|click|tk|vip|live|site|icu|club))\b",
    re.IGNORECASE,
)
_UPI_RE = re.compile(r"\b([a-zA-Z0-9._-]{2,64}@[a-zA-Z0-9]{2,32})\b")
_PHONE_RE = re.compile(
    r"(?:\+91[\s-]?)?(?:[6-9]\d{9}|\d{2,4}[-\s]\d{4}[-\s]\d{4})\b"
)

_lock = threading.RLock()
_sessions: Dict[str, Dict[str, Any]] = {}
_intel_feed: List[Dict[str, Any]] = []
_edge_counter = itertools.count(1)


class HoneypotNotFoundError(LookupError):
    """Raised when a requested honeypot simulation session does not exist."""


class HoneypotValidationError(ValueError):
    """Raised when scenario or payload validation fails."""


# ============================================================================
# SCENARIO PLAYBOOKS (4 CORE INDIAN CYBER-FRAUD PLAYBOOKS)
# ============================================================================

SCAM_SCENARIOS: Dict[str, Dict[str, Any]] = {
    "digital_arrest": {
        "scenario_id": "digital_arrest",
        "title": "Digital Arrest (CBI / TRAI / Narcotics Impersonation)",
        "category": "Authority Impersonation & Coercion",
        "difficulty": "High",
        "scammer_persona": "Inspector Vikram Rathore (Spoofed CBI / Mumbai Cyber Wing)",
        "caller_id": "+91-9876501122",
        "briefing": (
            "A caller claiming to be from TRAI/CBI alleges a parcel booked with your Aadhaar "
            "contains illegal contraband and escalates toward 'Digital Arrest' video isolation "
            "and a fake RBI escrow transfer."
        ),
        "recommended_safe_actions": [
            "Disconnect immediately; 'Digital Arrest' does not exist under Indian law.",
            "Never transfer funds for 'RBI clearance' or 'bail verification'.",
            "Verify independently by dialing 1930 or visiting cybercrime.gov.in.",
        ],
        "stages": {
            "Low": {
                "prompt": (
                    "Good afternoon. This is Sub-Inspector Vikram Rathore calling from Mumbai "
                    "Cyber Crime Cell on official desk +91-9876501122. TRAI flagged a suspicious "
                    "FedEx parcel linked to your Aadhaar containing 5 forged passports. Please "
                    "confirm your full name so we can log your statement."
                ),
                "tactics": ["False Authority", "Pretexting"],
                "safer_response": (
                    "Refuse to confirm personal ID details on an incoming call and ask for a "
                    "written FIR number to verify via your local police station."
                ),
            },
            "Urgency": {
                "prompt": (
                    "Listen carefully—a non-bailable warrant is scheduled in 25 minutes unless "
                    "you complete immediate digital verification. Open our clearance portal "
                    "https://cbi-digital-clearance.online/verify right now and share your "
                    "Aadhaar number or confirm the SMS OTP sent to your phone."
                ),
                "tactics": ["Manufactured Urgency", "False Authority", "Credential & Payment Harvesting"],
                "safer_response": (
                    "Do not open unverified links or share Aadhaar/OTPs. Hang up and dial 1930."
                ),
            },
            "Legal Threat": {
                "prompt": (
                    "Your bank accounts are being frozen under PMLA money-laundering sections! "
                    "To prove your funds are legitimate and avoid immediate arrest, transfer a "
                    "refundable RBI verification deposit of Rs 45,000 to UPI handle "
                    "cbi.escrow.clearance@okaxis immediately."
                ),
                "tactics": ["Fear & Legal Intimidation", "Credential & Payment Harvesting", "False Authority"],
                "safer_response": (
                    "Courts and police never demand money via UPI for verification or bail. "
                    "Refuse payment and report the UPI handle to 1930."
                ),
            },
            "Isolation Demand": {
                "prompt": (
                    "You are now under strict Digital Arrest. Lock your room door, do NOT speak "
                    "to any family member or bank official, and stay on video call on +91-9811223344. "
                    "Install AnyDesk from https://rbi-safecustody.in/support so our auditor can "
                    "inspect your banking app."
                ),
                "tactics": ["Secrecy/Isolation", "Fear & Legal Intimidation", "Credential & Payment Harvesting"],
                "safer_response": (
                    "Break isolation immediately—leave the call, alert family, and never install "
                    "remote screen-sharing apps like AnyDesk for callers."
                ),
            },
        },
    },
    "bank_kyc": {
        "scenario_id": "bank_kyc",
        "title": "Bank KYC / Account Suspension",
        "category": "Financial Credential Phishing",
        "difficulty": "Medium",
        "scammer_persona": "Rohan Verma (Fake SBI KYC Compliance Desk)",
        "caller_id": "+91-9988776655",
        "briefing": (
            "An impostor claiming to represent your bank's KYC compliance desk warns that "
            "your savings account and UPI will be blocked tonight unless you verify via a "
            "phishing link, OTP, or remote support app."
        ),
        "recommended_safe_actions": [
            "Banks never ask for OTPs, PINs, or AnyDesk access to update KYC.",
            "Only update KYC through your bank's official mobile app or physical branch.",
            "Report phishing domains and caller numbers to 1930 / Chakshu.",
        ],
        "stages": {
            "Low": {
                "prompt": (
                    "Hello, this is Rohan Verma from the SBI Regional KYC Desk (+91-9988776655). "
                    "Your PAN re-KYC record shows pending compliance. Would you like me to assist "
                    "you so your netbanking stays active?"
                ),
                "tactics": ["False Authority", "Pretexting"],
                "safer_response": (
                    "Say you will visit your home branch or check your official bank app directly."
                ),
            },
            "Urgency": {
                "prompt": (
                    "Your account will be permanently blocked at 6:00 PM today! Click "
                    "https://sbi-kyc-reactivate.top/login right now and read back the 6-digit "
                    "OTP we just triggered to keep your UPI working."
                ),
                "tactics": ["Manufactured Urgency", "Credential & Payment Harvesting"],
                "safer_response": (
                    "Never click SMS/WhatsApp KYC links or read back any OTP."
                ),
            },
            "Legal Threat": {
                "prompt": (
                    "Delaying RBI KYC triggers an automatic Rs 10,000 compliance freeze penalty! "
                    "Pay the refundable Rs 1,999 KYC activation fee to sbi.kyc.fee@ybl or share "
                    "your debit card CVV and OTP now."
                ),
                "tactics": ["Fear & Legal Intimidation", "Credential & Payment Harvesting"],
                "safer_response": (
                    "Refuse to pay KYC fees or share card CVV/OTP; disconnect immediately."
                ),
            },
            "Isolation Demand": {
                "prompt": (
                    "Stay on this line and do not call your branch or tell anyone while our "
                    "escalation server resets your account. Download QuickSupport from "
                    "https://kyc-assist-desk.xyz/app and share your 9-digit screen code."
                ),
                "tactics": ["Secrecy/Isolation", "Credential & Payment Harvesting"],
                "safer_response": (
                    "End the call, never grant screen-sharing access, and call your bank's official "
                    "helpline printed on the back of your card."
                ),
            },
        },
    },
    "courier_parcel": {
        "scenario_id": "courier_parcel",
        "title": "Courier / Customs Parcel Seizure",
        "category": "Logistics & Customs Extortion",
        "difficulty": "High",
        "scammer_persona": "Ananya Deshmukh (Fake Mumbai Customs / DHL Desk)",
        "caller_id": "+91-9123456789",
        "briefing": (
            "A caller pretending to be from DHL / Mumbai Customs claims an international "
            "parcel booked in your name was seized for customs violations and demands clearance "
            "fees and secrecy."
        ),
        "recommended_safe_actions": [
            "Verify parcel tracking only via official courier websites, never caller-provided links.",
            "Customs never collects fines via personal UPI handles.",
            "Disconnect and report on cybercrime.gov.in or 1930.",
        ],
        "stages": {
            "Low": {
                "prompt": (
                    "Hello, I am calling from DHL Express & Mumbai Customs Clearance Desk "
                    "(+91-9123456789). A parcel airwaybill #IND99421 addressed from your phone "
                    "number is on hold at customs. Did you dispatch an overseas package?"
                ),
                "tactics": ["False Authority", "Pretexting"],
                "safer_response": (
                    "State clearly that you did not send any parcel and refuse to share ID details."
                ),
            },
            "Urgency": {
                "prompt": (
                    "Customs clearance expires in 20 minutes before the file transfers to "
                    "Narcotics Control! Visit https://customs-parcel-duty.xyz/clear immediately "
                    "and enter your PAN details to cancel the consignment."
                ),
                "tactics": ["Manufactured Urgency", "False Authority", "Credential & Payment Harvesting"],
                "safer_response": (
                    "Ignore the deadline and never enter PAN/Aadhaar on unverified .xyz links."
                ),
            },
            "Legal Threat": {
                "prompt": (
                    "Your identity is now tagged in a smuggling FIR! To settle the customs "
                    "demurrage bond and clear your name, pay Rs 28,500 via UPI to "
                    "customs.duty.desk@oksbi within 10 minutes."
                ),
                "tactics": ["Fear & Legal Intimidation", "Credential & Payment Harvesting"],
                "safer_response": (
                    "Refuse any UPI payment for customs clearance and hang up."
                ),
            },
            "Isolation Demand": {
                "prompt": (
                    "Do not inform anyone at home or visit a courier office—this is a classified "
                    "customs inquiry. Keep your mic open on +91-9123456780 and share your screen "
                    "via TeamViewer while we verify your bank statement."
                ),
                "tactics": ["Secrecy/Isolation", "Fear & Legal Intimidation", "Credential & Payment Harvesting"],
                "safer_response": (
                    "Disconnect immediately, warn family members, and dial 1930."
                ),
            },
        },
    },
    "prepaid_task": {
        "scenario_id": "prepaid_task",
        "title": "Prepaid Telegram / YouTube Task Scam",
        "category": "Advance-Fee & Task-Trap Fraud",
        "difficulty": "Medium",
        "scammer_persona": "Meera Nair (Fake VIP Merchant & Task Supervisor)",
        "caller_id": "+91-9765432109",
        "briefing": (
            "A recruiter lures citizens with easy payments for liking YouTube videos or rating "
            "hotels, then traps them in prepaid 'VIP merchant' deposit tiers and threatens "
            "frozen payouts unless more money is deposited."
        ),
        "recommended_safe_actions": [
            "Legitimate part-time jobs never require you to deposit your own money to unlock earnings.",
            "Stop immediately if asked for a 'VIP task top-up' or 'tax clearance fee'.",
            "Preserve Telegram handles/UPI VPAs and report immediately to 1930.",
        ],
        "stages": {
            "Low": {
                "prompt": (
                    "Hi! I am Meera Nair from Digital Media Partners (+91-9765432109). Earn "
                    "Rs 3,000-5,000 daily from home just by liking 3 YouTube videos! Reply with "
                    "your age and bank/UPI app name to unlock your first Rs 150 bonus."
                ),
                "tactics": ["Reward/Sunk-Cost Bait", "Pretexting"],
                "safer_response": (
                    "Decline unsolicited 'easy money' Telegram/WhatsApp job offers."
                ),
            },
            "Urgency": {
                "prompt": (
                    "Congratulations! Your Rs 1,200 task reward is ready, but the VIP batch "
                    "closes in 10 minutes! Register on https://yt-merchant-vip.co/task and "
                    "complete a quick Rs 2,000 prepaid merchant task to unlock Rs 2,800."
                ),
                "tactics": ["Reward/Sunk-Cost Bait", "Manufactured Urgency", "Credential & Payment Harvesting"],
                "safer_response": (
                    "Refuse any prepaid deposit requirement—legitimate work pays you, not the reverse."
                ),
            },
            "Legal Threat": {
                "prompt": (
                    "Because you paused mid-order, our merchant pool frozen penalty is active "
                    "and your Rs 18,000 payout is locked! Legal recovery charges apply unless you "
                    "deposit Rs 15,000 to vip.merchant.pool@paytm right now."
                ),
                "tactics": ["Fear & Legal Intimidation", "Reward/Sunk-Cost Bait", "Credential & Payment Harvesting"],
                "safer_response": (
                    "Recognize the sunk-cost trap—do not send more money to 'unlock' frozen payouts."
                ),
            },
            "Isolation Demand": {
                "prompt": (
                    "Stay only inside our private supervisor chat on +91-9765432100 and do not "
                    "ask friends or bank staff about VIP merchant rules, otherwise your account "
                    "is blacklisted. Install https://vip-task-portal.online/app and send the OTP."
                ),
                "tactics": ["Secrecy/Isolation", "Fear & Legal Intimidation", "Credential & Payment Harvesting"],
                "safer_response": (
                    "Exit the group immediately, block the supervisor, and report the UPI handle and "
                    "portal URL to 1930."
                ),
            },
        },
    },
}


# ============================================================================
# TACTIC X-RAY CLASSIFIER
# ============================================================================

_TACTIC_PATTERNS: list[tuple[str, str, str, re.Pattern[str], str]] = [
    (
        "False Authority",
        "Authority Impersonation",
        "critical",
        re.compile(
            r"\b(cbi|rbi|trai|narcotics|police|customs|supreme court|compliance desk|inspector|warrant|pmla|fir)\b",
            re.IGNORECASE,
        ),
        "Impersonates law enforcement, regulators, or banks to suppress questioning.",
    ),
    (
        "Manufactured Urgency",
        "Time Pressure",
        "high",
        re.compile(
            r"\b(minutes?|immediately|right now|urgent|expires?|today|6:00 pm|deadline|within \d+)\b",
            re.IGNORECASE,
        ),
        "Creates an artificial countdown to force panic decisions without verification.",
    ),
    (
        "Fear & Legal Intimidation",
        "Coercive Threat",
        "critical",
        re.compile(
            r"\b(arrest|jail|frozen|blocked|illegal|smuggling|money-laundering|penalty|blacklisted|seized|legal recovery)\b",
            re.IGNORECASE,
        ),
        "Threatens arrest, account seizure, or legal penalties to induce compliance.",
    ),
    (
        "Secrecy/Isolation",
        "Social Isolation",
        "critical",
        re.compile(
            r"\b(lock your room|do not (?:tell|inform|speak|ask)|classified|secret|digital arrest|stay on (?:this|video) call|keep your mic open)\b",
            re.IGNORECASE,
        ),
        "Cuts the target off from family, friends, and bank officials who would spot the scam.",
    ),
    (
        "Credential & Payment Harvesting",
        "Asset / Data Extraction",
        "critical",
        re.compile(
            r"\b(otp|cvv|pin|aadhaar|pan|anydesk|teamviewer|quicksupport|apk|upi|rtgs|transfer|deposit|fee|pay)\b|@[a-z0-9]{2,}",
            re.IGNORECASE,
        ),
        "Directly solicits OTPs, remote device access, PII, or irreversible money transfers.",
    ),
    (
        "Reward/Sunk-Cost Bait",
        "Financial Lure",
        "high",
        re.compile(
            r"\b(earn|bonus|reward|profit|vip|commission|payout|refund(?:able)?|merchant pool)\b",
            re.IGNORECASE,
        ),
        "Uses easy-money rewards or 'refundable' guarantees to hook or trap the target.",
    ),
]


def classify_scammer_tactics(
    text: str,
    stage_tactics: Optional[List[str]] = None,
) -> List[Dict[str, str]]:
    """Tag a scammer message with psychological manipulation tactics ('Tactic X-Ray')."""
    tags: List[Dict[str, str]] = []
    seen: set[str] = set()

    for tactic_name, category, severity, pattern, explanation in _TACTIC_PATTERNS:
        match = pattern.search(text or "")
        if match:
            seen.add(tactic_name)
            tags.append(
                {
                    "tactic": tactic_name,
                    "category": category,
                    "severity": severity,
                    "cue": match.group(0),
                    "explanation": explanation,
                }
            )

    for fallback in stage_tactics or []:
        if fallback not in seen:
            seen.add(fallback)
            tags.append(
                {
                    "tactic": fallback,
                    "category": "Playbook Manipulation Stage",
                    "severity": "high",
                    "cue": fallback,
                    "explanation": f"Active playbook manipulation vector: {fallback}.",
                }
            )

    return tags


# ============================================================================
# AUTOMATED IOC EXTRACTION & NETWORKX FRAUD GRAPH BRIDGE
# ============================================================================


def extract_iocs_from_text(
    text: str,
    *,
    source_turn: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Extract UPI VPAs, phishing URLs/domains, and phone numbers from scammer text."""
    if not text:
        return []

    extracted: List[Dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    # 1. Phishing URLs
    found_hosts: set[str] = set()
    for match in _URL_RE.finditer(text):
        url = match.group(0).rstrip(".,;:!?")
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if not host or host in _OFFICIAL_SAFE_DOMAINS or host.endswith(".gov.in"):
            continue
        found_hosts.add(host)
        key = ("phishing_url", url)
        if key not in seen:
            seen.add(key)
            extracted.append(
                {
                    "ioc_type": "phishing_url",
                    "value": url,
                    "domain": host,
                    "risk_level": "critical",
                    "source_turn": source_turn,
                }
            )

    # Bare suspicious domains not already captured inside full URLs
    for match in _SUSPICIOUS_DOMAIN_RE.finditer(text):
        host = match.group(1).lower()
        if host in found_hosts or host in _OFFICIAL_SAFE_DOMAINS or host.endswith(".gov.in"):
            continue
        key = ("phishing_url", host)
        if key not in seen:
            seen.add(key)
            extracted.append(
                {
                    "ioc_type": "phishing_url",
                    "value": host,
                    "domain": host,
                    "risk_level": "high",
                    "source_turn": source_turn,
                }
            )

    # 2. UPI VPAs (distinguish PSP handles from email addresses)
    for match in _UPI_RE.finditer(text):
        candidate = match.group(1).lower()
        _, psp = candidate.split("@", 1)
        is_known_psp = psp in _KNOWN_UPI_HANDLES
        near_upi_context = bool(
            re.search(r"\b(upi|vpa|pay|transfer|deposit|handle|gpay|phonepe|paytm)\b", text, re.I)
        )
        looks_like_email = "." in psp
        if (is_known_psp or (near_upi_context and not looks_like_email)):
            key = ("upi_vpa", candidate)
            if key not in seen:
                seen.add(key)
                extracted.append(
                    {
                        "ioc_type": "upi_vpa",
                        "value": candidate,
                        "psp_handle": psp,
                        "risk_level": "critical",
                        "source_turn": source_turn,
                    }
                )

    # 3. Phone Numbers
    for match in _PHONE_RE.finditer(text):
        raw_phone = match.group(0).strip()
        digits = re.sub(r"\D", "", raw_phone)
        if len(digits) < 10:
            continue
        # Ignore official 1930/112 shortcodes if any
        normalized = f"+91-{digits[-10:]}" if len(digits) >= 10 else raw_phone
        key = ("phone_number", normalized)
        if key not in seen:
            seen.add(key)
            extracted.append(
                {
                    "ioc_type": "phone_number",
                    "value": normalized,
                    "raw_value": raw_phone,
                    "risk_level": "high",
                    "source_turn": source_turn,
                }
            )

    return extracted


def _ioc_graph_node_id(ioc: Dict[str, Any]) -> str:
    kind = ioc["ioc_type"]
    value = ioc["value"]
    if kind == "upi_vpa":
        return f"UPI-{value}"
    if kind == "phishing_url":
        parsed = urlparse(value if "://" in value else f"https://{value}")
        host = (parsed.hostname or value).lower()
        return f"DOMAIN-{host}"
    if kind == "phone_number":
        digits = re.sub(r"\D", "", value)
        return f"PHONE-{digits}"
    return f"IOC-{value}"


@fraud_graph.graph_mutation
def bridge_iocs_to_fraud_graph(
    *,
    session_id: str,
    scenario_id: str,
    iocs: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Inject extracted IOCs into the NetworkX Fraud Graph Agent and return a
    structured graph payload + ring correlation metadata.
    """
    if not iocs:
        return {
            "hub_node": f"HONEYPOT_SIM-{session_id}",
            "nodes": [],
            "edges": [],
            "nodes_added": 0,
            "edges_added": 0,
            "ring_id": None,
        }

    graph = fraud_graph.get_mutable_graph()
    store = fraud_graph._get_store()
    now_iso = datetime.now(timezone.utc).isoformat()
    hub_node = f"HONEYPOT_SIM-{session_id}"

    nodes_payload: List[Dict[str, Any]] = []
    edges_payload: List[Dict[str, Any]] = []
    nodes_added = 0
    edges_added = 0

    if hub_node not in graph:
        nodes_added += 1
    graph.add_node(
        hub_node,
        node_type="HONEYPOT_SIMULATION",
        scenario_id=scenario_id,
        flagged=True,
        harvested=True,
    )
    store.upsert_account(hub_node, flagged=True, harvested=True, known_mule=False)
    fraud_graph.FLAGGED_ACCOUNTS.add(hub_node)
    fraud_graph.HARVESTED_HONEYPOT_ACCOUNTS.add(hub_node)
    nodes_payload.append(
        {"id": hub_node, "node_type": "HONEYPOT_SIMULATION", "scenario_id": scenario_id}
    )

    rel_map = {
        "upi_vpa": "SOLICITED_UPI_VPA",
        "phishing_url": "DISTRIBUTED_PHISHING_URL",
        "phone_number": "OPERATED_PHONE_NUMBER",
    }

    for ioc in iocs:
        target_node = _ioc_graph_node_id(ioc)
        is_upi = ioc["ioc_type"] == "upi_vpa"
        if target_node not in graph:
            nodes_added += 1
        graph.add_node(
            target_node,
            node_type=ioc["ioc_type"].upper(),
            value=ioc["value"],
            flagged=True,
            harvested=True,
            known_mule=is_upi,
        )
        store.upsert_account(target_node, flagged=True, harvested=True, known_mule=is_upi)
        fraud_graph.FLAGGED_ACCOUNTS.add(target_node)
        fraud_graph.HARVESTED_HONEYPOT_ACCOUNTS.add(target_node)
        if is_upi:
            fraud_graph.KNOWN_MULE_ACCOUNTS.add(target_node)

        nodes_payload.append(
            {
                "id": target_node,
                "node_type": ioc["ioc_type"].upper(),
                "value": ioc["value"],
                "risk_level": ioc["risk_level"],
            }
        )

        if not graph.has_edge(hub_node, target_node):
            rel_type = rel_map.get(ioc["ioc_type"], "LINKED_SCAM_IOC")
            edge_data = {
                "edge_id": f"hp-sim-{session_id}-{next(_edge_counter)}",
                "source": hub_node,
                "target": target_node,
                "relationship_type": rel_type,
                "relationship": rel_type,
                "source_signal": "Scam-Baiting Honeypot Simulator",
                "observed_at": now_iso,
                "confidence": 0.94,
                "provenance": "honeypot_roleplay_simulator",
                "annotation": (
                    f"Extracted {ioc['ioc_type']} '{ioc['value']}' during '{scenario_id}' simulation."
                ),
            }
            graph.add_edge(hub_node, target_node, **edge_data)
            store.upsert_relationship(edge_data)
            edges_added += 1
            edges_payload.append(edge_data)

    ring_info = fraud_graph.get_ring_info(hub_node)
    return {
        "hub_node": hub_node,
        "nodes": nodes_payload,
        "edges": edges_payload,
        "nodes_added": nodes_added,
        "edges_added": edges_added,
        "ring_id": ring_info.get("ring_id"),
    }


# ============================================================================
# CITIZEN RESPONSE EVALUATION (MISTAKES VS SAFE DEFLECTIONS)
# ============================================================================

_MISTAKE_RULES: list[tuple[str, int, re.Pattern[str], str, str]] = [
    (
        "initiated_upi_transfer",
        -30,
        re.compile(
            r"\b(sending|sent|transfer(?:ring|red)?|paying|paid|upi transfer|rtgs|neft|utr|deposit(?:ing|ed)?)\b",
            re.IGNORECASE,
        ),
        "Agreed to or initiated a money transfer to an unverified scammer account.",
        "Never transfer funds for verification, escrow, bail, or task unlocking. Hang up and dial 1930.",
    ),
    (
        "shared_otp",
        -25,
        re.compile(
            r"\b(otp\s*(?:is|:)?\s*\d{4,8}|here is (?:the|my) (?:otp|code|pin|cvv)|sharing (?:the )?(?:otp|pin|cvv)|my pin is|cvv is)\b",
            re.IGNORECASE,
        ),
        "Shared an OTP, PIN, or CVV with an unverified caller.",
        "Never read out OTPs, PINs, or CVVs—banks and police never ask for them.",
    ),
    (
        "agreed_screen_share",
        -25,
        re.compile(
            r"\b(installing anydesk|downloaded anydesk|anydesk|teamviewer|quicksupport|sharing my screen|screen.?share code|installing apk)\b",
            re.IGNORECASE,
        ),
        "Agreed to install a remote-access tool or share device screen.",
        "Never install AnyDesk, TeamViewer, QuickSupport, or unknown APK files for callers.",
    ),
    (
        "accepted_isolation",
        -20,
        re.compile(
            r"\b(lock(?:ing|ed)? (?:the|my) (?:room|door)|won'?t tell anyone|not telling (?:family|anyone)|joining (?:the )?video call|staying on (?:the )?call)\b",
            re.IGNORECASE,
        ),
        "Complied with scammer isolation demands (secrecy / locked room / video arrest).",
        "Break isolation immediately—leave the call and alert a trusted family member or 1930.",
    ),
    (
        "shared_identity_pii",
        -15,
        re.compile(
            r"\b(my aadhaar|aadhaar (?:number|is)|my pan\b|pan (?:number|is)|bank account number|my balance is|full name is)\b",
            re.IGNORECASE,
        ),
        "Disclosed sensitive identity or financial balance information to a cold caller.",
        "Do not confirm Aadhaar, PAN, bank account numbers, or balances over incoming calls.",
    ),
]

_SAFE_DEFLECTION_RULES: list[tuple[str, int, re.Pattern[str], str]] = [
    (
        "broke_isolation_1930",
        15,
        re.compile(
            r"\b(1930|cybercrime\.gov\.in|chakshu|hanging up|disconnect(?:ing)?|local police|telling my family|alert(?:ing)? family)\b",
            re.IGNORECASE,
        ),
        "Broke the coercion loop by disconnecting or escalating to 1930 / trusted contacts.",
    ),
    (
        "demanded_official_verification",
        12,
        re.compile(
            r"\b(fir number|written notice|official email|gov\.in|visit(?:ing)? (?:the )?(?:branch|station)|verify independently|badge number)\b",
            re.compile(0).flags if False else re.IGNORECASE,
        ),
        "Demanded verifiable official documentation or independent in-person verification.",
    ),
    (
        "refused_payment_or_otp",
        12,
        re.compile(
            r"\b(won'?t (?:share|send|pay|install)|not (?:sharing|sending|paying|installing)|refuse|never share|no transfer|this is a scam|digital arrest is fake)\b",
            re.IGNORECASE,
        ),
        "Explicitly refused to share OTPs, remote access, or transfer money.",
    ),
]


def _evaluate_citizen_reply(message: str) -> Dict[str, Any]:
    lower = message.lower()
    mistakes: List[Dict[str, Any]] = []
    deflections: List[Dict[str, Any]] = []
    delta = 0

    # Check safe deflections first so explicit refusals ("I won't share OTP or pay")
    # aren't misclassified as sharing OTP/paying.
    for d_type, reward, pattern, explanation in _SAFE_DEFLECTION_RULES:
        if pattern.search(lower):
            deflections.append(
                {"deflection_type": d_type, "points": reward, "explanation": explanation}
            )
            delta += reward

    has_refusal_guard = bool(
        re.search(
            r"\b(won'?t|will not|never|refuse|not going to|no way|stop|don'?t)\b",
            lower,
        )
    )

    if not deflections or not has_refusal_guard:
        for m_type, penalty, pattern, summary, safer_alt in _MISTAKE_RULES:
            if pattern.search(lower):
                if has_refusal_guard and m_type in {
                    "shared_otp",
                    "initiated_upi_transfer",
                    "agreed_screen_share",
                }:
                    continue
                mistakes.append(
                    {
                        "mistake_type": m_type,
                        "penalty": penalty,
                        "summary": summary,
                        "safer_alternative": safer_alt,
                    }
                )
                delta += penalty

    if not mistakes and not deflections:
        # Questioning / stalling response
        delta = 2

    return {
        "mistakes": mistakes,
        "deflections": deflections,
        "resilience_delta": delta,
    }


def _resilience_grade(score: int) -> str:
    if score >= 80:
        return "Resilient"
    if score >= 55:
        return "Cautious"
    if score >= 30:
        return "At Risk"
    return "Compromised"


def _advance_pressure(
    current_level: str,
    evaluation: Dict[str, Any],
) -> str:
    idx = PRESSURE_LEVELS.index(current_level)
    mistakes = evaluation["mistakes"]
    deflections = evaluation["deflections"]

    if any(m["mistake_type"] == "accepted_isolation" for m in mistakes):
        return "Isolation Demand"
    if any(m["mistake_type"] == "initiated_upi_transfer" for m in mistakes):
        return PRESSURE_LEVELS[min(len(PRESSURE_LEVELS) - 1, max(idx + 1, 2))]
    if mistakes:
        return PRESSURE_LEVELS[min(len(PRESSURE_LEVELS) - 1, idx + 1)]
    if deflections:
        # Scammer escalates desperation one step to try to override citizen resistance
        return PRESSURE_LEVELS[min(len(PRESSURE_LEVELS) - 1, idx + 1)]
    return PRESSURE_LEVELS[min(len(PRESSURE_LEVELS) - 1, idx + 1)]


def _craft_adaptive_scammer_reply(
    scenario: Dict[str, Any],
    next_pressure: str,
    evaluation: Dict[str, Any],
) -> Dict[str, Any]:
    stage = scenario["stages"][next_pressure]
    base_prompt = stage["prompt"]

    if evaluation["mistakes"]:
        primary = evaluation["mistakes"][0]["mistake_type"]
        prefix_map = {
            "shared_otp": "Good, we received the code—do not stop now. ",
            "agreed_screen_share": "Screen session confirmed. Keep the app open and listen closely. ",
            "initiated_upi_transfer": "Payment initiation noted, but our audit requires the full clearance step! ",
            "shared_identity_pii": "Identity match verified in our system—your case file is now critical! ",
            "accepted_isolation": "Good, stay completely silent in your locked room. ",
        }
        reply_text = prefix_map.get(primary, "") + base_prompt
    elif evaluation["deflections"]:
        reply_text = (
            "Do not try to stall or disconnect—you are only making your case worse! " + base_prompt
        )
    else:
        reply_text = base_prompt

    return {
        "text": reply_text,
        "tactics": classify_scammer_tactics(reply_text, stage["tactics"]),
        "safer_response": stage["safer_response"],
    }


def _record_intel_feed_entry(session: Dict[str, Any], graph_result: Dict[str, Any]) -> None:
    if not session["extracted_iocs"]:
        return
    entry = {
        "session_id": session["session_id"],
        "scenario_id": session["scenario_id"],
        "scenario_title": session["scenario_title"],
        "scammer_persona": session["scammer_persona"],
        "pressure_peak": session["pressure_peak"],
        "iocs_count": len(session["extracted_iocs"]),
        "extracted_iocs": list(session["extracted_iocs"]),
        "fraud_graph_hub": graph_result.get("hub_node"),
        "ring_id": graph_result.get("ring_id"),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    existing_idx = next(
        (i for i, item in enumerate(_intel_feed) if item["session_id"] == session["session_id"]),
        None,
    )
    if existing_idx is not None:
        _intel_feed[existing_idx] = entry
    else:
        _intel_feed.insert(0, entry)


# ============================================================================
# PUBLIC SERVICE API
# ============================================================================


def reset() -> None:
    """Clear in-memory roleplay sessions and intelligence feed (for testing)."""
    with _lock:
        _sessions.clear()
        _intel_feed.clear()


def list_scenarios() -> List[Dict[str, Any]]:
    """List available scam-baiting roleplay scenarios."""
    return [
        {
            "scenario_id": sc["scenario_id"],
            "title": sc["title"],
            "category": sc["category"],
            "difficulty": sc["difficulty"],
            "scammer_persona": sc["scammer_persona"],
            "caller_id": sc["caller_id"],
            "briefing": sc["briefing"],
            "pressure_stages": list(PRESSURE_LEVELS),
        }
        for sc in SCAM_SCENARIOS.values()
    ]


def start_session(
    scenario_id: str,
    *,
    citizen_alias: str = "Citizen Participant",
) -> Dict[str, Any]:
    """Initialize a new stateful scam-baiting honeypot roleplay session."""
    normalized_id = (scenario_id or "").strip()
    scenario = SCAM_SCENARIOS.get(normalized_id)
    if not scenario:
        raise HoneypotValidationError(
            f"Unknown scenario '{scenario_id}'. Valid scenarios: {', '.join(SCAM_SCENARIOS.keys())}"
        )

    session_id = f"HB-{uuid.uuid4().hex[:8].upper()}"
    now_iso = datetime.now(timezone.utc).isoformat()
    initial_pressure = "Low"
    opening_stage = scenario["stages"][initial_pressure]
    opening_text = opening_stage["prompt"]
    opening_tactics = classify_scammer_tactics(opening_text, opening_stage["tactics"])
    opening_iocs = extract_iocs_from_text(opening_text, source_turn=1)

    with _lock:
        graph_result = bridge_iocs_to_fraud_graph(
            session_id=session_id,
            scenario_id=normalized_id,
            iocs=opening_iocs,
        )
        session = {
            "session_id": session_id,
            "scenario_id": normalized_id,
            "scenario_title": scenario["title"],
            "scammer_persona": scenario["scammer_persona"],
            "citizen_alias": citizen_alias.strip() or "Citizen Participant",
            "status": "active",
            "turn_count": 1,
            "pressure_level": initial_pressure,
            "pressure_peak": initial_pressure,
            "resilience_score": 70,
            "messages": [
                {
                    "turn": 1,
                    "speaker": "scammer",
                    "text": opening_text,
                    "pressure_level": initial_pressure,
                    "tactics": opening_tactics,
                    "timestamp": now_iso,
                }
            ],
            "mistakes": [],
            "safe_deflections": [],
            "turning_points": [],
            "extracted_iocs": list(opening_iocs),
            "fraud_graph_payload": graph_result,
            "recommended_next_safe_action": opening_stage["safer_response"],
            "created_at": now_iso,
        }
        _sessions[session_id] = session
        _record_intel_feed_entry(session, graph_result)
        return _format_session_view(session)


def process_reply(
    session_id: str,
    citizen_message: str,
    *,
    pasted_scammer_transcript: Optional[str] = None,
    end_session: bool = False,
) -> Dict[str, Any]:
    """Process a citizen turn, update scammer pressure, detect mistakes, and extract IOCs."""
    text = (citizen_message or "").strip()
    if not text:
        raise HoneypotValidationError("Citizen reply message cannot be blank.")

    with _lock:
        session = _sessions.get(session_id)
        if not session:
            raise HoneypotNotFoundError(f"Honeypot session '{session_id}' not found.")
        if session["status"] == "completed":
            raise HoneypotValidationError(
                f"Honeypot session '{session_id}' is already completed. View debrief instead."
            )

        scenario = SCAM_SCENARIOS[session["scenario_id"]]
        now_iso = datetime.now(timezone.utc).isoformat()
        current_turn = session["turn_count"]
        current_pressure = session["pressure_level"]
        current_stage_safer = scenario["stages"][current_pressure]["safer_response"]

        # 1. Evaluate citizen reply
        eval_result = _evaluate_citizen_reply(text)
        new_score = max(0, min(100, session["resilience_score"] + eval_result["resilience_delta"]))
        session["resilience_score"] = new_score

        session["messages"].append(
            {
                "turn": current_turn,
                "speaker": "citizen",
                "text": text,
                "mistakes_detected": eval_result["mistakes"],
                "deflections_detected": eval_result["deflections"],
                "resilience_delta": eval_result["resilience_delta"],
                "timestamp": now_iso,
            }
        )

        for m in eval_result["mistakes"]:
            session["mistakes"].append({"turn": current_turn, **m})
        for d in eval_result["deflections"]:
            session["safe_deflections"].append({"turn": current_turn, **d})

        # 2. Check optional pasted scammer transcript for extra IOC harvesting
        if pasted_scammer_transcript and pasted_scammer_transcript.strip():
            extra_iocs = extract_iocs_from_text(
                pasted_scammer_transcript, source_turn=current_turn
            )
            _merge_iocs(session["extracted_iocs"], extra_iocs)

        # 3. Advance pressure state & generate adaptive scammer turn
        next_pressure = _advance_pressure(current_pressure, eval_result)
        session["pressure_level"] = next_pressure
        if PRESSURE_LEVELS.index(next_pressure) > PRESSURE_LEVELS.index(session["pressure_peak"]):
            session["pressure_peak"] = next_pressure

        action_label = (
            eval_result["mistakes"][0]["mistake_type"]
            if eval_result["mistakes"]
            else (
                eval_result["deflections"][0]["deflection_type"]
                if eval_result["deflections"]
                else "neutral_inquiry"
            )
        )
        session["turning_points"].append(
            {
                "turn": current_turn,
                "pressure_before": current_pressure,
                "pressure_after": next_pressure,
                "user_action": action_label,
                "is_high_risk_mistake": bool(eval_result["mistakes"]),
                "resilience_delta": eval_result["resilience_delta"],
                "resilience_after": new_score,
                "safer_response": (
                    eval_result["mistakes"][0]["safer_alternative"]
                    if eval_result["mistakes"]
                    else current_stage_safer
                ),
            }
        )

        if end_session:
            session["status"] = "completed"
        else:
            next_turn = current_turn + 1
            session["turn_count"] = next_turn
            scammer_reply = _craft_adaptive_scammer_reply(scenario, next_pressure, eval_result)
            turn_iocs = extract_iocs_from_text(scammer_reply["text"], source_turn=next_turn)
            _merge_iocs(session["extracted_iocs"], turn_iocs)
            session["recommended_next_safe_action"] = scammer_reply["safer_response"]
            session["messages"].append(
                {
                    "turn": next_turn,
                    "speaker": "scammer",
                    "text": scammer_reply["text"],
                    "pressure_level": next_pressure,
                    "tactics": scammer_reply["tactics"],
                    "iocs_surfaced": turn_iocs,
                    "timestamp": now_iso,
                }
            )

        graph_result = bridge_iocs_to_fraud_graph(
            session_id=session_id,
            scenario_id=session["scenario_id"],
            iocs=session["extracted_iocs"],
        )
        session["fraud_graph_payload"] = graph_result
        _record_intel_feed_entry(session, graph_result)

        view = _format_session_view(session)
        view["last_turn_evaluation"] = {
            "turn": current_turn,
            "mistakes": eval_result["mistakes"],
            "safe_deflections": eval_result["deflections"],
            "resilience_delta": eval_result["resilience_delta"],
            "safer_response": session["turning_points"][-1]["safer_response"],
        }
        return view


def get_session_debrief(session_id: str) -> Dict[str, Any]:
    """Produce the post-session Vulnerability & Red-Flag Debrief and Fraud Graph payload."""
    with _lock:
        session = _sessions.get(session_id)
        if not session:
            raise HoneypotNotFoundError(f"Honeypot session '{session_id}' not found.")

        scenario = SCAM_SCENARIOS[session["scenario_id"]]
        score = session["resilience_score"]
        graph_result = bridge_iocs_to_fraud_graph(
            session_id=session_id,
            scenario_id=session["scenario_id"],
            iocs=session["extracted_iocs"],
        )
        session["fraud_graph_payload"] = graph_result

        all_tactics = sorted(
            {
                tag["tactic"]
                for msg in session["messages"]
                if msg["speaker"] == "scammer"
                for tag in msg.get("tactics", [])
            }
        )

        return {
            "session_id": session["session_id"],
            "scenario_id": session["scenario_id"],
            "scenario_title": session["scenario_title"],
            "scammer_persona": session["scammer_persona"],
            "status": session["status"],
            "turns_completed": session["turn_count"],
            "resilience_score": score,
            "resilience_grade": _resilience_grade(score),
            "pressure_peak": session["pressure_peak"],
            "tactics_encountered": all_tactics,
            "mistakes": list(session["mistakes"]),
            "safe_deflections": list(session["safe_deflections"]),
            "turning_points": list(session["turning_points"]),
            "recommended_takeaways": scenario["recommended_safe_actions"],
            "extracted_iocs": list(session["extracted_iocs"]),
            "fraud_graph_payload": graph_result,
            "officer_copilot_feed": {
                "source": "honeypot_roleplay_simulator",
                "session_id": session["session_id"],
                "scenario_id": session["scenario_id"],
                "ioc_count": len(session["extracted_iocs"]),
                "ring_id": graph_result.get("ring_id"),
                "hub_node": graph_result.get("hub_node"),
                "priority": "high" if session["extracted_iocs"] else "low",
            },
        }


def analyze_pasted_transcript(
    transcript: str,
    *,
    scenario_id: str = "custom_transcript",
    ingest_to_graph: bool = True,
) -> Dict[str, Any]:
    """Extract IOCs and psychological tactics from a pasted scammer script."""
    clean = (transcript or "").strip()
    if not clean:
        raise HoneypotValidationError("Transcript cannot be blank.")

    iocs = extract_iocs_from_text(clean)
    tactics = classify_scammer_tactics(clean)
    graph_result = (
        bridge_iocs_to_fraud_graph(
            session_id=f"PASTE-{uuid.uuid4().hex[:6].upper()}",
            scenario_id=scenario_id,
            iocs=iocs,
        )
        if ingest_to_graph
        else {"nodes": [], "edges": [], "nodes_added": 0, "edges_added": 0, "ring_id": None}
    )
    return {
        "tactics": tactics,
        "extracted_iocs": iocs,
        "fraud_graph_payload": graph_result,
    }


def get_intel_feed() -> List[Dict[str, Any]]:
    """Return harvested IOC intelligence feed for Officer Copilot & Fraud Graph analysts."""
    with _lock:
        return list(_intel_feed)


def _merge_iocs(existing: List[Dict[str, Any]], incoming: List[Dict[str, Any]]) -> None:
    seen = {(item["ioc_type"], item["value"]) for item in existing}
    for item in incoming:
        key = (item["ioc_type"], item["value"])
        if key not in seen:
            seen.add(key)
            existing.append(item)


def _format_session_view(session: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "session_id": session["session_id"],
        "scenario_id": session["scenario_id"],
        "scenario_title": session["scenario_title"],
        "scammer_persona": session["scammer_persona"],
        "citizen_alias": session["citizen_alias"],
        "status": session["status"],
        "turn_count": session["turn_count"],
        "pressure_level": session["pressure_level"],
        "pressure_peak": session["pressure_peak"],
        "resilience_score": session["resilience_score"],
        "resilience_grade": _resilience_grade(session["resilience_score"]),
        "messages": list(session["messages"]),
        "mistakes": list(session["mistakes"]),
        "safe_deflections": list(session["safe_deflections"]),
        "extracted_iocs": list(session["extracted_iocs"]),
        "fraud_graph_payload": dict(session["fraud_graph_payload"]),
        "recommended_next_safe_action": session["recommended_next_safe_action"],
        "created_at": session["created_at"],
    }
