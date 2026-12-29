# Multimedia Manipulation & Context Verification Engine

## Overview

Validates, hashes, preserves (via Digital Evidence Vault), extracts metadata from, and analyzes uploaded image (`.jpg`, `.jpeg`, `.png`, `.webp`), video (`.mp4`, `.mov`, `.webm`), and audio (`.mp3`, `.wav`, `.m4a`) files against incident context.

## API Endpoints (`/api/multimedia-verification`)

- `POST /api/multimedia-verification/upload`
- `POST /api/multimedia-verification/{evidence_id}/analyze`
- `GET /api/multimedia-verification/history`
- `GET /api/multimedia-verification/{evidence_id}`
- `GET /api/multimedia-verification/{evidence_id}/status`
- `GET /api/multimedia-verification/{evidence_id}/metadata`
- `GET /api/multimedia-verification/{evidence_id}/findings`
- `GET /api/multimedia-verification/{evidence_id}/context`
- `GET /api/multimedia-verification/{evidence_id}/report`
- `DELETE /api/multimedia-verification/{evidence_id}`

## Limitations

- Video frame extraction and deep codec inspection require `ffmpeg`/`ffprobe`, which are not bundled in this runtime.
- Automated findings are investigative indicators and do not replace expert forensic examination. Missing metadata is not penalized as manipulation.
