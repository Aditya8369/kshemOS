# Security Headers & Content Security Policy (CSP) Baseline

## Recommended Response Headers

- `X-Content-Type-Options: nosniff`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `X-Frame-Options: DENY`
- `Content-Security-Policy-Report-Only`:
  ```text
  default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self' https: wss:; frame-ancestors 'none'; report-uri /api/security/csp-report
  ```

## Rollout & Rollback

1. Deploy in `Content-Security-Policy-Report-Only` mode first.
2. Monitor `/api/security/csp-report` (query strings are stripped and payloads >8KB are rejected).
3. Promote to `Content-Security-Policy` once zero legitimate violations remain; revert to `Report-Only` if a regression occurs.
