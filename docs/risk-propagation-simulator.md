# Scam Victim Risk Propagation Simulator

## Overview

Models direct and indirect secondary exposure paths from a scam incident across connected entities (`victim`, `phone`, `email`, `bank_account`, `upi`, `digital_account`, `suspicious_url`, `social_account`, `scam_incident`). Supports isolated what-if scenarios without modifying original incident data.

## Propagation & Scoring

- Traversal uses bounded BFS with cycle prevention and configurable `max_depth` (`1–6`).
- Relationships are tagged `verified` (`1.0x`), `suspected` (`0.7x`), or `hypothetical` (`0.5x`).
- Risk score decays with depth (`1 / (depth + 0.5)`) and tracks only the best path per entity to avoid duplicate-evidence inflation.
- Categories: `Low` (`0–24`), `Medium` (`25–49`), `High` (`50–74`), `Critical` (`75–100`).

## API Endpoints (`/api/risk-propagation`)

- `POST /api/risk-propagation/simulations`
- `GET /api/risk-propagation/simulations`
- `GET /api/risk-propagation/simulations/{simulation_id}`
- `POST /api/risk-propagation/simulations/{simulation_id}/run`
- `POST /api/risk-propagation/simulations/{simulation_id}/scenarios`
- `GET /api/risk-propagation/simulations/{simulation_id}/graph`
- `GET /api/risk-propagation/simulations/{simulation_id}/recommendations`
- `GET /api/risk-propagation/simulations/{simulation_id}/report`
- `DELETE /api/risk-propagation/simulations/{simulation_id}`

## Limitations

Simulation results are decision-support only and do not prove wrongdoing, compromise, or victimization.
