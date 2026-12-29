/**
 * Client service for Scam Victim Risk Propagation Simulator (/api/risk-propagation).
 */

const API_BASE = (import.meta.env?.VITE_API_URL || '').replace(/\/$/, '');

function authHeaders(token, isJson = true) {
  const headers = {};
  if (isJson) headers['Content-Type'] = 'application/json';
  const clean = String(token || '').trim();
  if (clean) headers.Authorization = `Bearer ${clean}`;
  return headers;
}

async function parseJson(resp) {
  const data = await resp.json().catch(() => null);
  if (!resp.ok) {
    const detail = data?.detail || data?.message || `Request failed with status ${resp.status}`;
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
  }
  return data;
}

export async function createRiskSimulationApi(payload, token) {
  return parseJson(
    await fetch(`${API_BASE}/api/risk-propagation/simulations`, {
      method: 'POST',
      headers: authHeaders(token),
      body: JSON.stringify(payload),
    })
  );
}

export async function listRiskSimulationsApi({ limit = 20, offset = 0 } = {}, token = '') {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  return parseJson(
    await fetch(`${API_BASE}/api/risk-propagation/simulations?${params.toString()}`, {
      headers: authHeaders(token, false),
    })
  );
}

export async function runRiskSimulationApi(simulationId, maxDepth = null, token = '') {
  return parseJson(
    await fetch(`${API_BASE}/api/risk-propagation/simulations/${encodeURIComponent(simulationId)}/run`, {
      method: 'POST',
      headers: authHeaders(token),
      body: JSON.stringify(maxDepth !== null ? { max_depth: maxDepth } : {}),
    })
  );
}

export async function addWhatIfScenarioApi(simulationId, payload, token) {
  return parseJson(
    await fetch(`${API_BASE}/api/risk-propagation/simulations/${encodeURIComponent(simulationId)}/scenarios`, {
      method: 'POST',
      headers: authHeaders(token),
      body: JSON.stringify(payload),
    })
  );
}

export async function getRiskSimulationGraphApi(simulationId, token) {
  return parseJson(
    await fetch(`${API_BASE}/api/risk-propagation/simulations/${encodeURIComponent(simulationId)}/graph`, {
      headers: authHeaders(token, false),
    })
  );
}

export async function getRiskSimulationReportApi(simulationId, token) {
  return parseJson(
    await fetch(`${API_BASE}/api/risk-propagation/simulations/${encodeURIComponent(simulationId)}/report`, {
      headers: authHeaders(token, false),
    })
  );
}

export async function deleteRiskSimulationApi(simulationId, token) {
  return parseJson(
    await fetch(`${API_BASE}/api/risk-propagation/simulations/${encodeURIComponent(simulationId)}`, {
      method: 'DELETE',
      headers: authHeaders(token, false),
    })
  );
}
