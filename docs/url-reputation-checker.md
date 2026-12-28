# Scam Website & URL Reputation Checker (`LinkShield`)

## Overview

The **Scam Website & URL Reputation Checker** enables citizens to evaluate suspicious links (from SMS, WhatsApp, emails, or QR codes) before interacting with them. It combines deterministic phishing heuristics, SSRF-safe redirect and TLS inspection, optional external threat-intelligence integrations, and user-isolated analysis history.

## API Endpoints

<!-- api-routes:check -->
| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/api/url-check/analyze` | Optional Bearer | Validates and analyzes an `http://` or `https://` URL. Saves to history when authenticated. |
| `GET` | `/api/url-check/history` | Required Bearer | Lists paginated analysis summaries owned by the authenticated user (`limit`, `offset`). |
| `GET` | `/api/url-check/history/{id}` | Required Bearer | Returns the full saved analysis report if owned by the authenticated user. |
| `DELETE` | `/api/url-check/history/{id}` | Required Bearer | Deletes a saved analysis record owned by the authenticated user. |

## OpenAPI-validated example

The following synthetic URL is illustrative input for the real URL reputation endpoint.

```api-contract
POST /api/url-check/analyze
{"url":"https://example.invalid"}
```

## Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `GOOGLE_SAFE_BROWSING_API_KEY` | `""` | Google Safe Browsing API v4 key (optional). |
| `VIRUSTOTAL_API_KEY` | `""` | VirusTotal API v3 key (optional). |
| `URL_CHECK_EXTERNAL_TIMEOUT_SECONDS` | `4.0` | Timeout (seconds) for external threat-intelligence requests. |
| `URL_CHECK_LIVE_PROBE` | `1` | Set to `0` to disable live SSRF-safe HEAD/TLS probing. |
| `URL_CHECK_RATE_LIMIT_MAX` | `30` | Maximum requests per sliding window per user/IP. |
| `URL_CHECK_RATE_LIMIT_WINDOW` | `60` | Rate-limit sliding window duration in seconds. |

## External API Setup

1. **Google Safe Browsing API v4**: Enable the Safe Browsing API in Google Cloud Console, create an API key, and set `GOOGLE_SAFE_BROWSING_API_KEY` in the backend environment.
2. **VirusTotal API v3**: Create a VirusTotal API key and set `VIRUSTOTAL_API_KEY` in the backend environment.
3. Never expose these keys in `frontend/` or commit them to version control. When keys are unset, unavailable, or rate-limited (`429`), the service reports `not_configured`, `quota_exceeded`, `timeout`, or `error` transparently without fabricating results.

## Risk Assessment Methodology

- **Three Risk Levels**:
  - **Low Risk** (`0–29`)
  - **Medium Risk** (`30–64`)
  - **High Risk** (`65–100`)
- **Single-Indicator Guard**: A single local heuristic indicator alone is capped below High Risk (`<= 59`) so one weak signal never classifies a domain as malicious on its own.
- **Safety Disclaimer**: A `Low Risk` score does not guarantee that a website is safe. Citizens are always advised to verify official domains manually and never share OTPs or UPI PINs.

## Security & SSRF Limitations

- Only `http://` and `https://` protocols are accepted; `javascript:`, `file:`, `data:`, and malformed URLs are rejected.
- All hostnames and DNS-resolved IPs (including every `3xx` redirect hop) are checked against loopback, private (`RFC 1918`), link-local / cloud metadata (`169.254.0.0/16`), CGNAT (`100.64.0.0/10`), and internal suffixes (`.local`, `.internal`, `.localhost`).
- Live probing uses `HEAD` requests with pinned validated IPs, strict timeouts, max 5 redirect hops, and bounded response reads; untrusted HTML/JS is never executed or rendered.
- Sensitive query parameter values (`token`, `otp`, `password`, `aadhaar`, `pan`, etc.) are redacted to `[REDACTED]` before persistence or display.

## Testing

```bash
# Backend URL checker tests
python -m pytest backend/tests/test_url_check.py -v

# Frontend URL checker tests
npm --workspace=frontend exec -- node --test src/urlCheckService.test.js
```
