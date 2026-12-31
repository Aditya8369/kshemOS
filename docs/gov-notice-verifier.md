# Government Notice Authenticity & Legal Obligation Verifier

## Overview

Analyzes uploaded government notices (`.pdf`, `.jpg`, `.jpeg`, `.png`, max 10 MB) for authenticity indicators, lookalike `.gov.in` domains, unofficial payment/UPI demands, coercive urgency language, extracted legal references, and trackable response obligations.

## API Endpoints (`/api/gov-notice-verifier`)

- `POST /api/gov-notice-verifier/analyze`
- `GET /api/gov-notice-verifier/history`
- `GET /api/gov-notice-verifier/{notice_id}`
- `PATCH /api/gov-notice-verifier/{notice_id}/obligations/{obligation_id}`
- `GET /api/gov-notice-verifier/{notice_id}/report`
- `DELETE /api/gov-notice-verifier/{notice_id}`

## Limitations

- Image OCR requires Tesseract/OCR runtime when not installed; PDF text streams and user-supplied text are supported natively.
- Extracted statutory references are labeled `unverified` until checked against an authoritative legal database.
- Automated analysis does not constitute legal advice or conclusive proof of fraud.
