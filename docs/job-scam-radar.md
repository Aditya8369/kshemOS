# Job Scam Radar — Company, Recruiter & Offer Verification

## Overview

Job Scam Radar extends KshemOS's phrase-based recruitment scam detector with multi-signal verification across:
1. **Company Verification**: Cross-checks claimed company names against official domains, detects impersonation mismatches, and checks public DNS reachability with SSRF protection.
2. **Recruiter Authenticity**: Flags free webmail providers (`gmail.com`, `yahoo.com`, etc.), email-domain mismatches, lookalike email domains, and messaging-only (`WhatsApp`/`Telegram`) hiring channels.
3. **Offer-Letter Analysis**: Safely extracts text from `.pdf`, `.docx`, and `.txt` files (max 2 MB) without executing embedded content, flagging upfront fee clauses, unrealistic promises, and contact mismatches.
4. **Recruitment Website Risk**: Reuses KshemOS's SSRF-safe URL phishing engine and checks for job-portal impersonation (`naukri`, `linkedin`, `indeed`, `ncs.gov.in`, etc.).
5. **Verification Report**: Generates an explainable 0–100 risk assessment and downloadable `.txt` verification report.

## API Endpoints (`/api/job-verify`)

- `POST /api/job-verify/analyze` — Analyze JSON payload (`company_name`, `company_website`, `recruiter_name`, `recruiter_email`, `communication_channel`, `salary`, `message`, `job_url`).
- `POST /api/job-verify/analyze-offer` — `multipart/form-data` endpoint supporting optional `offer_file` (`.pdf`, `.docx`, `.txt`, max 2 MB).

## Testing

```bash
python -m pytest backend/tests/test_job_verify.py -v
node --test frontend/src/jobScamRadarEnhanced.test.js frontend/src/cyberFeatures/cyberFeatures.test.js
```
