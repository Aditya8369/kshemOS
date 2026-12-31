# Android Permission Abuse & Spyware Risk Auditor

## Overview

Analyzes exported Android application permission JSON reports to classify sensitive permissions, detect suspicious permission combinations, compute explainable risk scores (`Low` / `Medium` / `High` / `Critical`), and generate actionable security recommendations.

## Input JSON Schema (`.json`, max 2 MB)

```json
{
  "device": { "platform": "Android" },
  "applications": [
    {
      "appName": "Example Application",
      "packageName": "com.example.application",
      "requestedPermissions": ["android.permission.READ_SMS"],
      "grantedPermissions": ["android.permission.READ_SMS"]
    }
  ]
}
```

## API Endpoints (`/api/permission-auditor`)

- `GET /api/permission-auditor/rules` — Permission catalog and suspicious combination rules.
- `POST /api/permission-auditor/analyze` — Upload and analyze `.json` report (saves to history when authenticated).
- `GET /api/permission-auditor/history` — List authenticated user's analysis history.
- `GET /api/permission-auditor/{analysis_id}` — Retrieve owned analysis details.
- `DELETE /api/permission-auditor/{analysis_id}` — Delete owned analysis record.

## Limitations

Permission analysis identifies potential permission-abuse risk from exported metadata and cannot independently prove spyware infection or active background abuse.
