# Cybercrime Victim Recovery Journey & Action Tracker

## Overview

The **Cybercrime Victim Recovery Journey & Action Tracker** helps citizens in India navigate post-incident recovery after experiencing cybercrime. It generates a prioritized, rule-based action plan, links directly to official Indian reporting channels (`1930`, `https://cybercrime.gov.in/`) and existing KshemOS tools, and persists real-time recovery progress, complaint references, and follow-up notes.

## Supported Incident Categories

- `upi_payment_fraud` — UPI / Payment Fraud
- `online_banking_fraud` — Online Banking Fraud
- `phishing_fake_website` — Phishing or Fake Websites
- `social_media_compromise` — Social Media Account Compromise
- `identity_theft` — Identity Theft (Aadhaar / PAN / KYC)
- `otp_credential_theft` — OTP or Credential Theft
- `remote_access_scam` — Remote Access / Screen-Sharing Scam
- `investment_job_scam` — Investment or Job Scam
- `other_cybercrime` — Other Cybercrime

## Recovery Workflow

1. **Incident Assessment**: Authenticated citizens select an incident category, approximate date, and impact flags (financial loss, account/device compromise, official complaint status).
2. **Personalized Action Plan**: Actions are generated across six categories: **Immediate Actions**, **Financial Protection**, **Official Reporting**, **Account Security**, **Device Security**, and **Follow-up Actions**.
3. **Module Integration**: Actions link directly to existing KshemOS tools (`emergency-killswitch`, `portal`, `evidence-upload`, `link-shield`, `personal-cyber-hygiene`, `cyber-preparedness-report`, `mfa-readiness-checker`, `account-takeover-estimator`).
4. **Progress Tracking**: Users update action statuses (`pending`, `in_progress`, `completed`), record official 1930/NCRP acknowledgement numbers, add follow-up notes, and view computed progress percentages and timelines.

## API Endpoints (`/api/recovery`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/recovery/categories` | Public | List supported incident categories, action groups, and safety disclaimer. |
| `POST` | `/api/recovery/journeys` | Required Bearer | Create a recovery journey and generate prioritized actions. |
| `GET` | `/api/recovery/journeys` | Required Bearer | List all recovery journeys owned by the authenticated user. |
| `GET` | `/api/recovery/journeys/{id}` | Required Bearer | Retrieve a specific owned recovery journey with actions, notes, and timeline. |
| `PATCH` | `/api/recovery/journeys/{id}` | Required Bearer | Update complaint reference, follow-up date, summary, or status. |
| `PATCH` | `/api/recovery/journeys/{id}/actions/{actionId}` | Required Bearer | Update action status and recalculate completion progress. |
| `POST` | `/api/recovery/journeys/{id}/notes` | Required Bearer | Add a follow-up note (and optional follow-up date). |
| `DELETE` | `/api/recovery/journeys/{id}` | Required Bearer | Delete an owned recovery journey. |

## Database Structure

Migration `0008_recovery_journeys` adds three tables:
- `recovery_journeys`: User-scoped journey metadata, incident flags, complaint reference, follow-up date, status, timestamps (`ix_recovery_journeys_user_created`).
- `recovery_actions`: Prioritized action items with step-by-step instructions, official resource URLs, KshemOS view keys, status, and `completed_at` (`ix_recovery_actions_journey_order`).
- `recovery_notes`: Follow-up notes and reminder dates (`ix_recovery_notes_journey_created`).

## Security & Privacy Considerations

- Every journey endpoint requires a valid Bearer token (`get_current_principal`) and enforces strict `user_subject` ownership (`404` on unauthorized or missing IDs).
- KshemOS never requests OTPs, UPI PINs, passwords, or CVVs, does not guarantee financial recovery, and does not claim automatic account freezes or transaction reversals.

## Testing

```bash
# Backend recovery journey tests
python -m pytest backend/tests/test_recovery_journey.py -v

# Frontend recovery service & UI tests
node --test frontend/src/recoveryService.test.js
```
