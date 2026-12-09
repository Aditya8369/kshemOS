# Interactive Scam-Baiting Honeypot & Citizen Roleplay Simulator

## Overview

The **Scam-Baiting Honeypot & Citizen Roleplay Simulator** provides a safe, stateful sandbox for citizens to practice resisting high-pressure social-engineering scripts across core Indian cyber-fraud playbooks while extracting scammer Indicators of Compromise (IOCs) into the `kshemOS` NetworkX Fraud Graph and Officer Copilot intelligence feeds.

## Supported Playbooks

| `scenario_id` | Playbook |
| --- | --- |
| `digital_arrest` | Digital Arrest (CBI / TRAI / Narcotics impersonation) |
| `bank_kyc` | Bank KYC / Account Suspension |
| `courier_parcel` | Courier / Customs Parcel Seizure |
| `prepaid_task` | Prepaid Telegram / YouTube Task Scam |

## Pressure Escalation & Resilience Scoring

Each session starts at `Low` pressure with a baseline Citizen Resilience score of `70/100` and adapts across:

`Low` → `Urgency` → `Legal Threat` → `Isolation Demand`

- **High-risk mistakes detected:** `shared_otp`, `agreed_screen_share`, `initiated_upi_transfer`, `accepted_isolation`, `shared_identity_pii`.
- **Safe deflections rewarded:** `broke_isolation_1930`, `demanded_official_verification`, `refused_payment_or_otp`.
- **Tactic X-Ray:** Tags every scammer turn with psychological manipulation techniques (`False Authority`, `Manufactured Urgency`, `Fear & Legal Intimidation`, `Secrecy/Isolation`, `Credential & Payment Harvesting`, `Reward/Sunk-Cost Bait`).

## API Endpoints

- `GET /api/honeypot/scenarios` — List available roleplay scenarios.
- `POST /api/honeypot/session` — Start a session (`{"scenario_id": "digital_arrest"}`).
- `POST /api/honeypot/session/{id}/reply` — Submit a citizen reply (and optional `pasted_scammer_transcript`, `end_session`).
- `GET /api/honeypot/session/{id}/debrief` — Retrieve the Vulnerability & Red-Flag Debrief, resilience score, turning points, extracted IOCs, and Fraud Graph payload.
- `POST /api/honeypot/extract-iocs` — Extract UPI VPAs, phishing URLs, and phone numbers from a pasted scammer script and inject them into the NetworkX Fraud Graph.
- `GET /api/honeypot/intel-feed` — View harvested IOC intelligence for Officer Copilot & Fraud Graph analysts.
