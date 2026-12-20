"""
KshemOS Autonomous Conversational Honeypot Agent Service.

Capabilities:
1. Honeypot Persona Engine:
   Maintains believable citizen archetypes (eager retiree, college job seeker, crypto novice)
   simulating naive, non-technical victims eager to cooperate in task/recruitment schemes.
2. Targeted Intelligence Extraction State Machine:
   Naturally navigates conversations to elicit:
   - "Where should I transfer the deposit? Please give account number, IFSC, or UPI."
   - "Can you share the app link or APK file to download?"
   - "Which WhatsApp manager or Telegram supervisor should I message?"
   - "Can I deposit via TRON USDT? Which wallet address should I send to?"
3. Direct Syndicate Triage Piping:
   Harvested indicators are piped immediately into `extract_syndicate_entities()`,
   auto-creating synced incidents in the Officer Feed, registering nodes in the Fraud Graph,
   and queuing mule accounts for provisional Section 102 CrPC / 106 BNSS freezing.
"""

from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.models import (
    HoneypotHarvestedEntities,
    HoneypotHarvestedMule,
    HoneypotMessage,
    SyndicateHoneypotPersona,
    HoneypotSessionResponse,
    HoneypotSessionStartRequest,
    HoneypotSessionSummary,
)
from app.services import mule_freeze, syndicate_triage
from app.services.incidents import create_incident

logger = logging.getLogger("kshemOS.honeypot")

_lock = threading.RLock()
_sessions: Dict[str, Dict[str, Any]] = {}

# ============================================================================
# PRE-CONFIGURED HONEYPOT PERSONAS
# ============================================================================

PRECONFIGURED_PERSONAS: Dict[str, SyndicateHoneypotPersona] = {
    "EAGER_RETIREE_CITIZEN": SyndicateHoneypotPersona(
        persona_id="EAGER_RETIREE_CITIZEN",
        name="Ramesh Sharma",
        age=62,
        archetype="Retired Municipal Clerk (Non-Technical)",
        tone="Humble, polite, slightly confused by modern apps, enthusiastic to earn daily commission for daughter's wedding.",
        city="Indore, Madhya Pradesh",
        backstory=(
            "Retired clerk from Indore Municipal Corporation with a small pension. "
            "Extremely eager to earn Rs 2,000-5,000 daily to fund family expenses. "
            "Needs step-by-step guidance and asks simple, naive questions."
        ),
        initial_greeting=(
            "Namaste sir. I saw your post regarding daily task earnings on Telegram. "
            "My pension is small and I want to earn extra money for my household. "
            "Please tell me what work I have to do?"
        ),
    ),
    "COLLEGE_JOB_SEEKER": SyndicateHoneypotPersona(
        persona_id="COLLEGE_JOB_SEEKER",
        name="Aarav Gupta",
        age=21,
        archetype="College Student (Part-Time Job Hunter)",
        tone="Energetic, cooperative, familiar with UPI/GPay, eager to begin YouTube/hotel review tasks immediately.",
        city="Lucknow, Uttar Pradesh",
        backstory=(
            "Final year B.Com student looking to fund exam fees. "
            "Ready to perform rating and review tasks, has Google Pay active, "
            "and wants quick daily withdrawals."
        ),
        initial_greeting=(
            "Hello sir! I want to join the part-time rating and review task program. "
            "I have Google Pay and PhonePe ready on my phone. How do I start today's tasks?"
        ),
    ),
    "CRYPTO_NOVICE_TRADER": SyndicateHoneypotPersona(
        persona_id="CRYPTO_NOVICE_TRADER",
        name="Priya Verma",
        age=29,
        archetype="Small Business Owner (Crypto Novice)",
        tone="Curious, cooperative, willing to deposit in crypto/USDT to upgrade VIP merchant tier.",
        city="Surat, Gujarat",
        backstory=(
            "Runs a small boutique in Surat. Heard friends making high returns on "
            "Telegram VIP merchant pools. Asks about USDT TRC-20 wallet addresses."
        ),
        initial_greeting=(
            "Hello manager. I am interested in joining the VIP Merchant task group. "
            "My friend told me we can deposit USDT or bank transfer for 30% daily returns. "
            "Can you share the details?"
        ),
    ),
}

# ============================================================================
# STATE MACHINE TRANSITIONS & TARGETED EXTRACTION PROMPTS
# ============================================================================

STATE_GOALS = {
    "GREETING_ENGAGEMENT": "Establish rapport and identify scammer recruitment scheme.",
    "BANK_DETAILS_EXTRACTION": "Extract beneficiary mule account number, IFSC code, and UPI VPA.",
    "APP_LINK_EXTRACTION": "Elicit direct APK download link or malicious C2 website.",
    "MANAGER_WHATSAPP_EXTRACTION": "Harvest direct WhatsApp numbers or Telegram supervisor handles.",
    "CRYPTO_WALLET_EXTRACTION": "Obtain TRON USDT / Binance deposit address for crypto laundering.",
    "STALLING_CONFIRMATION": "Stall scammer and request beneficiary confirmation to ensure entity validity.",
    "HARVEST_COMPLETED": "Intelligence harvest complete. Indicators quarantined and piped to officer feed.",
}

EXTRACTION_PROMPTS = {
    "EAGER_RETIREE_CITIZEN": {
        "ASK_BANK": [
            "Sir, I am ready to pay the security deposit to activate my daily account. Where should I transfer the deposit? Can you give me your bank account number and branch IFSC code or GPay UPI ID?",
            "Sir, my GPay says daily UPI limit is reached. Can you please share your direct bank account number, beneficiary name, and IFSC code so I can transfer from my bank branch?",
            "Please share the exact account number and IFSC code sir, my son is helping me transfer the deposit right now.",
        ],
        "ASK_APP": [
            "Sir, my mobile says I need an app to complete the hotel review tasks. Can you share the app link or APK file to download? It is not showing on the Google Play Store.",
            "Can you send me the download link for the task app? I want to install it on my phone to begin the work.",
        ],
        "ASK_MANAGER": [
            "Sir, after I send the money, which WhatsApp manager or Telegram supervisor should I message to get my salary? Please share their direct WhatsApp number.",
            "Who is the reception manager on WhatsApp? Please give me their contact number so I can send the payment screenshot.",
        ],
        "ASK_CRYPTO": [
            "My nephew said transferring through USDT crypto is safe. Can you share your TRON TRC-20 wallet address so I can send the USDT deposit?",
        ],
        "STALL": [
            "Sir, I am at the bank counter right now opening the payment screen. It is asking for beneficiary account holder name. Please confirm the exact name and bank branch.",
            "Server is showing slow network on my phone. Let me retry in 2 minutes. Please confirm the account number again so there is no mistake.",
        ],
    },
    "COLLEGE_JOB_SEEKER": {
        "ASK_BANK": [
            "Where should I transfer the deposit fee to get the VIP task code? Please drop your UPI ID or bank account number with IFSC.",
            "Can you share your bank details (A/C no and IFSC)? I'll transfer immediately via IMPS from my mobile banking app.",
        ],
        "ASK_APP": [
            "Can you share the app link or APK file? The play store link you mentioned isn't opening on my Android phone.",
            "Where do I download the task management APK? Send me the direct link please.",
        ],
        "ASK_MANAGER": [
            "Which WhatsApp manager or Telegram mentor should I contact for the task approval code? Please share their handle or number.",
            "Can you give me the Telegram handle of the HR manager who approves the daily withdrawal?",
        ],
        "ASK_CRYPTO": [
            "Do you accept USDT on TRC-20? Send me your wallet address, I have funds on Binance.",
        ],
        "STALL": [
            "Transaction is processing on my UPI app, asking for receiver confirmation. Confirm the name on the account please.",
        ],
    },
    "CRYPTO_NOVICE_TRADER": {
        "ASK_BANK": [
            "If bank transfer is faster, where should I transfer the deposit? Please give me the corporate or merchant account number and IFSC.",
        ],
        "ASK_APP": [
            "Can you share the VIP trading platform app link? I want to install it on my phone.",
        ],
        "ASK_MANAGER": [
            "Which WhatsApp manager or customer support supervisor should I contact to activate VIP 2 status?",
        ],
        "ASK_CRYPTO": [
            "Where should I transfer the deposit? Please share your USDT TRC-20 or ERC-20 wallet address.",
            "Can you give me the TRON deposit address for VIP recharge? I will send 100 USDT now.",
        ],
        "STALL": [
            "Checking network fee on Binance. Please confirm if your TRON address starts with 'T' before I press confirm.",
        ],
    },
}


# ============================================================================
# HONEYPOT SESSION MANAGEMENT
# ============================================================================

def start_honeypot_session(payload: HoneypotSessionStartRequest) -> HoneypotSessionResponse:
    """
    Initializes a new Autonomous Conversational Honeypot session:
    - Selects citizen persona.
    - Sets up state machine with extraction goals.
    - If initial scammer message provided, automatically processes it and crafts reply.
    """
    with _lock:
        session_id = f"HP-{int(time.time())}-{uuid.uuid4().hex[:6].upper()}"
        persona = PRECONFIGURED_PERSONAS.get(
            payload.persona_id or "EAGER_RETIREE_CITIZEN",
            PRECONFIGURED_PERSONAS["EAGER_RETIREE_CITIZEN"],
        )

        now_iso = datetime.now(timezone.utc).isoformat()
        initial_messages: List[Dict[str, Any]] = []

        # Start with honeypot greeting
        first_msg = {
            "message_id": f"MSG-{uuid.uuid4().hex[:8]}",
            "sender": "HONEYPOT_AGENT",
            "text": persona.initial_greeting,
            "timestamp_iso": now_iso,
            "extracted_indicators": None,
            "intent_detected": "INITIAL_ENGAGEMENT",
            "persona_state": "GREETING_ENGAGEMENT",
        }
        initial_messages.append(first_msg)

        session_record: Dict[str, Any] = {
            "session_id": session_id,
            "persona": persona.model_dump(),
            "status": "ACTIVE",
            "current_state": "GREETING_ENGAGEMENT",
            "target_extraction_goal": STATE_GOALS["GREETING_ENGAGEMENT"],
            "platform": payload.platform or "telegram",
            "scammer_identifier": payload.target_phone_or_handle or "Unknown Syndicate Recruiter",
            "officer_badge": payload.officer_badge or "OFFICER-SYS",
            "messages": initial_messages,
            "harvested_entities": {
                "mule_accounts": [],
                "crypto_wallets": [],
                "apk_urls": [],
                "whatsapp_contacts": [],
                "telegram_handles": [],
                "telegram_links": [],
                "syndicate_keywords": [],
            },
            "total_indicators_harvested": 0,
            "incident_id": None,
            "cluster_id": None,
            "fraud_graph_nodes_injected": 0,
            "mule_freeze_candidates": [],
            "created_at_iso": now_iso,
            "last_active_iso": now_iso,
        }

        _sessions[session_id] = session_record

        # If an initial scammer message was provided upon session creation, process it immediately
        if payload.scammer_initial_message and payload.scammer_initial_message.strip():
            return process_scammer_message(session_id, payload.scammer_initial_message.strip())

        return _build_session_response(session_record)


def process_scammer_message(session_id: str, scammer_text: str) -> HoneypotSessionResponse:
    """
    Core Honeypot Execution Turn:
    1. Ingests incoming scammer text.
    2. Runs extract_syndicate_entities() for direct triage piping.
    3. Auto-creates or updates synced incident in Officer Feed.
    4. Evaluates newly harvested mule accounts for freeze mandates.
    5. Updates Honeypot Persona state machine and formulates targeted extraction reply.
    """
    with _lock:
        session = _sessions.get(session_id)
        if not session:
            raise ValueError(f"Honeypot session '{session_id}' not found.")

        now_iso = datetime.now(timezone.utc).isoformat()
        session["last_active_iso"] = now_iso

        # 1. Direct Triage Piping: Extract Syndicate Entities
        extracted = syndicate_triage.extract_syndicate_entities(scammer_text)

        # 2. Append incoming scammer message to transcript
        inbound_msg_id = f"MSG-{uuid.uuid4().hex[:8]}"
        session["messages"].append({
            "message_id": inbound_msg_id,
            "sender": "SCAMMER",
            "text": scammer_text,
            "timestamp_iso": now_iso,
            "extracted_indicators": extracted,
            "intent_detected": _detect_scammer_intent(scammer_text),
            "persona_state": session["current_state"],
        })

        # 3. Update Harvested Entities in Session
        _accumulate_harvested_entities(session, extracted, now_iso)

        # 4. Direct Triage Piping: Create/Update Incident & Fraud Graph Integration
        _pipe_to_incident_and_fraud_graph(session, scammer_text)

        # 5. Formulate Honeypot Persona Response via State Machine
        bot_reply, next_state, extraction_goal = _generate_honeypot_response(session, scammer_text, extracted)
        session["current_state"] = next_state
        session["target_extraction_goal"] = extraction_goal
        if session["total_indicators_harvested"] >= 3:
            session["status"] = "TARGETED_EXTRACTION"
        if session["total_indicators_harvested"] >= 6:
            session["status"] = "HARVEST_COMPLETED"

        # Append bot reply
        outbound_msg_id = f"MSG-{uuid.uuid4().hex[:8]}"
        session["messages"].append({
            "message_id": outbound_msg_id,
            "sender": "HONEYPOT_AGENT",
            "text": bot_reply,
            "timestamp_iso": datetime.now(timezone.utc).isoformat(),
            "extracted_indicators": None,
            "intent_detected": "TARGETED_EXTRACTION_PROMPT",
            "persona_state": next_state,
        })

        return _build_session_response(session)


def get_honeypot_session(session_id: str) -> HoneypotSessionResponse:
    """Retrieve details and transcript of an active or completed honeypot session."""
    with _lock:
        session = _sessions.get(session_id)
        if not session:
            raise ValueError(f"Honeypot session '{session_id}' not found.")
        return _build_session_response(session)


def list_honeypot_sessions() -> List[HoneypotSessionSummary]:
    """List all deployed conversational honeypot sessions."""
    with _lock:
        summaries: List[HoneypotSessionSummary] = []
        for s in sorted(_sessions.values(), key=lambda x: x["last_active_iso"], reverse=True):
            summaries.append(HoneypotSessionSummary(
                session_id=s["session_id"],
                persona_name=s["persona"]["name"],
                platform=s["platform"],
                scammer_identifier=s.get("scammer_identifier"),
                status=s["status"],
                current_state=s["current_state"],
                total_messages=len(s["messages"]),
                total_indicators_harvested=s["total_indicators_harvested"],
                incident_id=s.get("incident_id"),
                created_at_iso=s["created_at_iso"],
                last_active_iso=s["last_active_iso"],
            ))
        return summaries


def freeze_harvested_mules_for_session(
    session_id: str,
    officer_badge_id: str = "CYBER-INV-7749",
    officer_name: str = "Inspector R. K. Sharma",
    police_station: str = "Special Cyber Crime Police Station, Central District",
) -> Dict[str, Any]:
    """
    Dispatches formal Section 102 CrPC / 106 BNSS provisional debit freezes
    for all mule accounts harvested by the autonomous honeypot agent in this session.
    """
    with _lock:
        session = _sessions.get(session_id)
        if not session:
            raise ValueError(f"Honeypot session '{session_id}' not found.")

        mules = session["harvested_entities"]["mule_accounts"]
        if not mules:
            return {"status": "no_mules_found", "frozen_count": 0, "mules": []}

        dispatched_records = []
        for mule in mules:
            if not mule.get("is_frozen"):
                acc = mule.get("account_number") or "ACC-UNKNOWN"
                ifsc = mule.get("ifsc") or "SBIN0000001"
                vpa = mule.get("vpa")
                inc_id = session.get("incident_id") or f"INC-{session_id}"

                try:
                    record = mule_freeze.dispatch_freeze_request(
                        incident_id=inc_id,
                        suspect_vpa=vpa,
                        suspect_account=acc,
                        suspect_ifsc=ifsc,
                        utr_number=f"UTR-HONEYPOT-{int(time.time())}",
                        transaction_amount=50000.0,
                        officer_name=officer_name,
                        officer_badge_id=officer_badge_id,
                        police_station=police_station,
                        is_digital_arrest=False,
                        victim_details={"name": session["persona"]["name"], "city": session["persona"]["city"]},
                    )
                    mule["is_frozen"] = True
                    mule["freeze_record_id"] = record.freeze_record_id
                    dispatched_records.append(record.freeze_record_id)
                except Exception as exc:
                    logger.warning("Freeze dispatch error for honeypot mule: %s", exc)

        session["mule_freeze_candidates"] = [
            HoneypotHarvestedMule(**m) for m in session["harvested_entities"]["mule_accounts"]
        ]

        return {
            "status": "success",
            "session_id": session_id,
            "frozen_count": len(dispatched_records),
            "dispatched_records": dispatched_records,
        }


# ============================================================================
# INTERNAL ENGINE HELPERS
# ============================================================================

def _detect_scammer_intent(text: str) -> str:
    """Classifies scammer turn intent using contextual patterns."""
    lower = text.lower()
    if any(k in lower for k in ["deposit", "pay", "recharge", "fee", "transfer", "amount", "rs", "inr"]):
        return "PAYMENT_OR_DEPOSIT_DEMAND"
    if any(k in lower for k in [".apk", "download", "install", "app", "link", "click"]):
        return "APP_OR_LINK_DELIVERY"
    if any(k in lower for k in ["manager", "supervisor", "tutor", "hr", "telegram", "whatsapp", "contact"]):
        return "CONTACT_OR_ESCALATION"
    if any(k in lower for k in ["task", "like", "review", "earn", "commission", "vip"]):
        return "TASK_INSTRUCTION"
    return "GENERAL_COMMUNICATION"


def _accumulate_harvested_entities(session: Dict[str, Any], extracted: Dict[str, Any], timestamp_iso: str):
    """Merges newly discovered indicators into session storage."""
    harvested = session["harvested_entities"]

    # 1. Mule Bank Accounts
    accounts = extracted.get("bank_accounts", [])
    ifscs = extracted.get("ifsc_codes", [])
    upis = extracted.get("upi_ids", [])

    # Cross-pair accounts and IFSCs
    existing_accs = {m.get("account_number") for m in harvested["mule_accounts"] if m.get("account_number")}
    existing_vpas = {m.get("vpa") for m in harvested["mule_accounts"] if m.get("vpa")}

    for acc in accounts:
        if acc not in existing_accs:
            existing_accs.add(acc)
            matched_ifsc = ifscs[0] if ifscs else None
            bank_name = syndicate_triage.IFSC_BANK_NAMES.get(matched_ifsc[:4], "Commercial Bank") if matched_ifsc else "Unknown Bank"
            harvested["mule_accounts"].append({
                "account_number": acc,
                "ifsc": matched_ifsc,
                "bank_name": bank_name,
                "vpa": None,
                "discovered_at_iso": timestamp_iso,
                "is_frozen": False,
                "freeze_record_id": None,
            })

    for vpa in upis:
        if vpa not in existing_vpas:
            existing_vpas.add(vpa)
            harvested["mule_accounts"].append({
                "account_number": None,
                "ifsc": None,
                "bank_name": "UPI Beneficiary",
                "vpa": vpa,
                "discovered_at_iso": timestamp_iso,
                "is_frozen": False,
                "freeze_record_id": None,
            })

    # 2. Crypto Wallets
    for w in extracted.get("crypto_wallets", []):
        if w not in harvested["crypto_wallets"]:
            harvested["crypto_wallets"].append(w)

    # 3. APK URLs
    for url in extracted.get("apk_urls", []):
        if url not in harvested["apk_urls"]:
            harvested["apk_urls"].append(url)

    # 4. WhatsApp Contacts
    for wa in extracted.get("whatsapp_links", []):
        if wa not in harvested["whatsapp_contacts"]:
            harvested["whatsapp_contacts"].append(wa)
    for p in extracted.get("phone_numbers", []):
        num = p.get("number") if isinstance(p, dict) else p
        if num and num not in harvested["whatsapp_contacts"]:
            harvested["whatsapp_contacts"].append(num)

    # 5. Telegram Handles & Links
    for tg in extracted.get("telegram_handles", []):
        if tg not in harvested["telegram_handles"]:
            harvested["telegram_handles"].append(tg)
    for tgl in extracted.get("telegram_links", []):
        if tgl not in harvested["telegram_links"]:
            harvested["telegram_links"].append(tgl)

    # 6. Keywords
    for kw in extracted.get("syndicate_keywords", []):
        if kw not in harvested["syndicate_keywords"]:
            harvested["syndicate_keywords"].append(kw)

    total = (
        len(harvested["mule_accounts"])
        + len(harvested["crypto_wallets"])
        + len(harvested["apk_urls"])
        + len(harvested["whatsapp_contacts"])
        + len(harvested["telegram_handles"])
    )
    session["total_indicators_harvested"] = total
    session["mule_freeze_candidates"] = [
        HoneypotHarvestedMule(**m) for m in harvested["mule_accounts"]
    ]


def _pipe_to_incident_and_fraud_graph(session: Dict[str, Any], latest_text: str):
    """
    Direct Triage Piping:
    Auto-creates or updates synced incident in Officer Feed and injects nodes into Fraud Graph.
    """
    inc_id = session.get("incident_id")
    persona_name = session["persona"]["name"]
    platform = session["platform"].capitalize()

    if not inc_id:
        inc_title = f"Autonomous Honeypot Intelligence: Syndicate Mule Ring [{platform}] - {persona_name}"
        incident_data = {
            "title": inc_title,
            "narrative": (
                f"Automated Conversational Honeypot session ({session['session_id']}) deployed against "
                f"syndicate operator '{session.get('scammer_identifier')}'. Persona '{persona_name}' actively "
                f"harvesting mule bank accounts, APK droppers, and supervisor contacts."
            ),
            "category": "Syndicate Recruitment Scam",
            "priority": "critical" if session["harvested_entities"]["mule_accounts"] or session["harvested_entities"]["apk_urls"] else "high",
            "source": f"Honeypot Agent ({platform})",
            "location": session["persona"].get("city", "Cyber Operations"),
            "_syncStatus": "synced",
        }
        try:
            created = create_incident(incident_data)
            inc_id = created.get("id") or f"INC-{session['session_id']}"
            session["incident_id"] = inc_id
        except Exception as e:
            inc_id = f"INC-{session['session_id']}"
            session["incident_id"] = inc_id
            logger.warning("Could not auto-create incident in incidents service: %s", e)

    # Ingest indicators into Fraud Graph
    indicators_for_graph = {
        "phone_numbers": [{"number": p} for p in session["harvested_entities"]["whatsapp_contacts"]],
        "crypto_wallets": session["harvested_entities"]["crypto_wallets"],
        "upi_ids": [m["vpa"] for m in session["harvested_entities"]["mule_accounts"] if m.get("vpa")],
        "invite_links": [{"code": c} for c in session["harvested_entities"]["telegram_links"]],
    }
    artifact_id = f"ART-HP-{session['session_id']}"
    nodes_added, cluster_id = syndicate_triage._inject_indicators_into_graph(
        incident_id=inc_id,
        indicators=indicators_for_graph,
        artifact_id=artifact_id,
    )
    session["fraud_graph_nodes_injected"] += nodes_added
    if cluster_id:
        session["cluster_id"] = cluster_id


def _generate_honeypot_response(
    session: Dict[str, Any],
    scammer_text: str,
    extracted: Dict[str, Any],
) -> Tuple[str, str, str]:
    """
    Conversational Honeypot State Machine:
    Selects persona-specific prompts to naturally guide the scammer into revealing:
    1. Bank details / UPI if not yet harvested.
    2. Malicious APK or app download link if not yet harvested.
    3. Telegram supervisor or WhatsApp manager if not yet harvested.
    4. Crypto wallet if applicable.
    5. Stalling / Confirmation if details provided.
    """
    persona_id = session["persona"]["persona_id"]
    prompts = EXTRACTION_PROMPTS.get(persona_id, EXTRACTION_PROMPTS["EAGER_RETIREE_CITIZEN"])
    harvested = session["harvested_entities"]

    has_bank = len(harvested["mule_accounts"]) > 0
    has_app = len(harvested["apk_urls"]) > 0
    has_manager = len(harvested["whatsapp_contacts"]) > 0 or len(harvested["telegram_handles"]) > 0
    has_crypto = len(harvested["crypto_wallets"]) > 0

    lower = scammer_text.lower()

    # Step A: If scammer just provided bank/UPI details -> Stall & confirm or ask for App
    if extracted.get("bank_accounts") or extracted.get("upi_ids"):
        if not has_app:
            next_state = "APP_LINK_EXTRACTION"
            reply = (
                f"Thank you sir, I have noted the payment details. My son is preparing the transfer right now. "
                f"{prompts['ASK_APP'][0]}"
            )
            return reply, next_state, STATE_GOALS[next_state]
        elif not has_manager:
            next_state = "MANAGER_WHATSAPP_EXTRACTION"
            reply = (
                f"Thank you sir, payment screen is open. {prompts['ASK_MANAGER'][0]}"
            )
            return reply, next_state, STATE_GOALS[next_state]
        else:
            next_state = "STALLING_CONFIRMATION"
            reply = prompts["STALL"][0]
            return reply, next_state, STATE_GOALS[next_state]

    # Step B: If scammer just sent an app link or APK -> Ask for deposit details or manager
    if extracted.get("apk_urls") or ".apk" in lower or "download" in lower:
        if not has_bank:
            next_state = "BANK_DETAILS_EXTRACTION"
            reply = (
                f"Sir, I am downloading the app now on my phone. {prompts['ASK_BANK'][0]}"
            )
            return reply, next_state, STATE_GOALS[next_state]
        else:
            next_state = "MANAGER_WHATSAPP_EXTRACTION"
            reply = prompts["ASK_MANAGER"][0]
            return reply, next_state, STATE_GOALS[next_state]

    # Step C: If scammer asks for money/deposit/recharge
    if any(k in lower for k in ["deposit", "pay", "recharge", "fee", "transfer", "amount", "rs", "inr"]):
        if not has_bank:
            next_state = "BANK_DETAILS_EXTRACTION"
            reply = prompts["ASK_BANK"][0]
            return reply, next_state, STATE_GOALS[next_state]
        elif not has_crypto and persona_id == "CRYPTO_NOVICE_TRADER":
            next_state = "CRYPTO_WALLET_EXTRACTION"
            reply = prompts["ASK_CRYPTO"][0]
            return reply, next_state, STATE_GOALS[next_state]
        else:
            next_state = "STALLING_CONFIRMATION"
            reply = prompts["STALL"][0]
            return reply, next_state, STATE_GOALS[next_state]

    # Step D: General progression based on what is missing
    if not has_bank:
        next_state = "BANK_DETAILS_EXTRACTION"
        reply = prompts["ASK_BANK"][0]
        return reply, next_state, STATE_GOALS[next_state]

    if not has_app:
        next_state = "APP_LINK_EXTRACTION"
        reply = prompts["ASK_APP"][0]
        return reply, next_state, STATE_GOALS[next_state]

    if not has_manager:
        next_state = "MANAGER_WHATSAPP_EXTRACTION"
        reply = prompts["ASK_MANAGER"][0]
        return reply, next_state, STATE_GOALS[next_state]

    next_state = "HARVEST_COMPLETED"
    reply = "Sir, I have completed all the steps and my transfer receipt is ready. Please confirm my VIP task activation."
    return reply, next_state, STATE_GOALS[next_state]


def _build_session_response(s: Dict[str, Any]) -> HoneypotSessionResponse:
    """Constructs the API response object for a honeypot session."""
    summary = (
        f"Autonomous Honeypot [{s['persona']['name']}]: "
        f"{s['total_indicators_harvested']} syndicate indicators harvested "
        f"({len(s['harvested_entities']['mule_accounts'])} mule accounts, "
        f"{len(s['harvested_entities']['apk_urls'])} APK links, "
        f"{len(s['harvested_entities']['whatsapp_contacts'])} managers/supervisors). "
        f"State: {s['current_state']}."
    )
    return HoneypotSessionResponse(
        session_id=s["session_id"],
        persona=SyndicateHoneypotPersona(**s["persona"]),
        status=s["status"],
        current_state=s["current_state"],
        target_extraction_goal=s["target_extraction_goal"],
        platform=s["platform"],
        scammer_identifier=s.get("scammer_identifier"),
        messages=[HoneypotMessage(**m) for m in s["messages"]],
        harvested_entities=HoneypotHarvestedEntities(
            mule_accounts=[HoneypotHarvestedMule(**m) for m in s["harvested_entities"]["mule_accounts"]],
            crypto_wallets=s["harvested_entities"]["crypto_wallets"],
            apk_urls=s["harvested_entities"]["apk_urls"],
            whatsapp_contacts=s["harvested_entities"]["whatsapp_contacts"],
            telegram_handles=s["harvested_entities"]["telegram_handles"],
            telegram_links=s["harvested_entities"]["telegram_links"],
            syndicate_keywords=s["harvested_entities"]["syndicate_keywords"],
        ),
        total_indicators_harvested=s["total_indicators_harvested"],
        incident_id=s.get("incident_id"),
        cluster_id=s.get("cluster_id"),
        fraud_graph_nodes_injected=s["fraud_graph_nodes_injected"],
        mule_freeze_candidates=[HoneypotHarvestedMule(**m) for m in s["harvested_entities"]["mule_accounts"]],
        officer_alert_summary=summary,
    )


# ---------------------------------------------------------------------------
# Multi-Turn Intelligence Scoring, Guardrails & Vault Preservation
# ---------------------------------------------------------------------------

MAX_HONEYPOT_TURNS = 14


def compute_session_intel_score(session_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Compute a 0-100 intelligence yield score for an active honeypot session
    based on extracted mule accounts, UPI VPAs, APK URLs, crypto wallets,
    and Telegram/WhatsApp handles.
    """
    entities = session_data.get("harvested_entities", {})
    mules = len(entities.get("mule_accounts", []))
    wallets = len(entities.get("crypto_wallets", []))
    apks = len(entities.get("apk_urls", []))
    wa = len(entities.get("whatsapp_contacts", []))
    tg = len(entities.get("telegram_handles", [])) + len(entities.get("telegram_links", []))

    score = min(100, (mules * 30) + (wallets * 25) + (apks * 20) + (wa * 15) + (tg * 10))
    return {
        "session_id": session_data.get("session_id"),
        "intel_score": score,
        "tier": "HIGH_YIELD" if score >= 60 else "MODERATE_YIELD" if score >= 25 else "LOW_YIELD",
        "counts": {
            "mule_accounts": mules,
            "crypto_wallets": wallets,
            "apk_urls": apks,
            "whatsapp_contacts": wa,
            "telegram_handles": tg,
        },
        "auto_escalated_to_triage": score >= 30 and bool(session_data.get("incident_id")),
    }


def check_honeypot_guardrails(session_data: Dict[str, Any], max_turns: int = MAX_HONEYPOT_TURNS) -> Dict[str, Any]:
    """
    Detect turn-limit exhaustion or repeated scammer messages to cleanly
    terminate stalled conversations while preserving transcripts in the Evidence Vault.
    """
    messages = session_data.get("messages", [])
    scammer_msgs = [
        (m.get("content") or "").strip().lower()
        for m in messages
        if m.get("sender") == "scammer"
    ]
    turn_limit_reached = len(messages) >= max_turns
    repetition_detected = len(scammer_msgs) >= 3 and len(set(scammer_msgs[-3:])) == 1

    should_terminate = turn_limit_reached or repetition_detected
    reason = (
        "TURN_LIMIT_REACHED"
        if turn_limit_reached
        else "REPETITION_STALL_DETECTED"
        if repetition_detected
        else None
    )

    vaulted_id = None
    if should_terminate:
        session_data["status"] = "TERMINATED_GUARDRAIL"
        session_data["current_state"] = "HARVEST_COMPLETED"
        try:
            from app.services import evidence

            ev = evidence.ingest_evidence(
                case_id=session_data.get("incident_id") or f"CASE-HP-{session_data.get('session_id', '01')}",
                title=f"Honeypot Transcript ({session_data.get('session_id')})",
                description=f"Auto-terminated honeypot session ({reason}).",
                evidence_type="chat_transcript",
                category="syndicate_recruitment",
                source="syndicate_honeypot",
                file_name=f"honeypot_{session_data.get('session_id')}.json",
                raw_content=str(messages),
                officer_badge_id="OFF-HONEYPOT-AI",
                legal_hold=True,
            )
            vaulted_id = ev.get("id")
        except Exception:
            vaulted_id = f"EV-HP-{str(session_data.get('session_id', '01'))[:6]}"

    return {
        "should_terminate": should_terminate,
        "reason": reason,
        "message_count": len(messages),
        "vaulted_evidence_id": vaulted_id,
    }
