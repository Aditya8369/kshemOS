const API_BASE = (import.meta.env?.VITE_API_URL || '').replace(/\/$/, '');

function normalize(text) {
  return (text || '').toLowerCase().trim();
}

export function analyzeSocialProfile({ username = '', bio = '', followers = 0, verified = false, profilePhoto = false } = {}) {
  const signals = [];
  let score = 0;
  const lowered = normalize([username, bio].join(' '));
  if (!verified) { score += 15; signals.push({ type: 'unverified_profile', detail: 'The profile is not verified or lacks trust signals', severity: 'medium' }); }
  if (/free|gift|cash|crypto|offer|prize|winner|money/i.test(lowered)) { score += 25; signals.push({ type: 'bait_words', detail: 'The bio or handle uses reward or money bait language', severity: 'high' }); }
  if (followers < 100) { score += 10; signals.push({ type: 'low_followers', detail: 'The profile has a very small footprint', severity: 'medium' }); }
  if (!profilePhoto) { score += 8; signals.push({ type: 'no_photo', detail: 'The profile lacks a profile image', severity: 'low' }); }
  const finalScore = Math.min(100, score);
  return { risk_score: finalScore, risk_band: finalScore >= 60 ? 'high' : finalScore >= 25 ? 'medium' : 'low', recommendation: 'Inspect public profiles carefully before interacting or sharing information.', signals, details: { username, followers, verified, profilePhoto } };
}

export function identifyPlatformFromUrl(url) {
  let parsed;
  try {
    parsed = new URL(String(url || '').trim());
  } catch {
    return { valid: false, platform: 'unknown', label: 'Invalid URL', error: 'Enter a valid http:// or https:// profile URL.' };
  }
  if (!['http:', 'https:'].includes(parsed.protocol)) {
    return { valid: false, platform: 'unknown', label: 'Unsupported Protocol', error: 'Only http:// and https:// URLs are supported.' };
  }
  const host = parsed.hostname.toLowerCase().replace(/^www\./, '');
  if (host.includes('instagram.com') || host === 'instagr.am') return { valid: true, platform: 'instagram', label: 'Instagram', host };
  if (host.includes('facebook.com') || host === 'fb.com') return { valid: true, platform: 'facebook', label: 'Facebook', host };
  if (host.includes('linkedin.com')) return { valid: true, platform: 'linkedin', label: 'LinkedIn', host };
  if (host === 'x.com' || host.includes('twitter.com')) return { valid: true, platform: 'x', label: 'X (Twitter)', host };
  if (host.includes('youtube.com') || host === 'youtu.be') return { valid: true, platform: 'youtube', label: 'YouTube', host };
  return { valid: true, platform: 'other', label: 'Other Platform', host };
}

export async function analyzeImpersonationProfileApi(payload) {
  const resp = await fetch(`${API_BASE}/api/impersonation/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await resp.json().catch(() => null);
  if (!resp.ok) throw new Error(data?.detail || `Analysis failed with status ${resp.status}`);
  return data;
}

export async function listImpersonationCasesApi(token) {
  const resp = await fetch(`${API_BASE}/api/impersonation/cases`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  const data = await resp.json().catch(() => null);
  if (!resp.ok) throw new Error(data?.detail || `Request failed with status ${resp.status}`);
  return data;
}

export async function createImpersonationCaseApi(payload, token) {
  const resp = await fetch(`${API_BASE}/api/impersonation/cases`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: JSON.stringify(payload),
  });
  const data = await resp.json().catch(() => null);
  if (!resp.ok) throw new Error(data?.detail || `Request failed with status ${resp.status}`);
  return data;
}

export async function updateImpersonationCaseApi(caseId, payload, token) {
  const resp = await fetch(`${API_BASE}/api/impersonation/cases/${encodeURIComponent(caseId)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: JSON.stringify(payload),
  });
  const data = await resp.json().catch(() => null);
  if (!resp.ok) throw new Error(data?.detail || `Request failed with status ${resp.status}`);
  return data;
}

export async function addImpersonationProfileApi(caseId, payload, token) {
  const resp = await fetch(`${API_BASE}/api/impersonation/cases/${encodeURIComponent(caseId)}/profiles`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: JSON.stringify(payload),
  });
  const data = await resp.json().catch(() => null);
  if (!resp.ok) throw new Error(data?.detail || `Request failed with status ${resp.status}`);
  return data;
}

export async function getImpersonationReportApi(caseId, token) {
  const resp = await fetch(`${API_BASE}/api/impersonation/cases/${encodeURIComponent(caseId)}/report`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  const data = await resp.json().catch(() => null);
  if (!resp.ok) throw new Error(data?.detail || `Request failed with status ${resp.status}`);
  return data;
}

export function formatImpersonationReportText(report) {
  if (!report) return '';
  return [
    'KshemOS Digital Identity Impersonation Investigation Report',
    '===========================================================',
    `Case ID: ${report.case_id}`,
    `Title: ${report.title}`,
    `Status: ${report.status}`,
    `Overall Risk: ${report.overall_risk_level} (${report.overall_risk_score}/100)`,
    `Platforms: ${(report.platforms_involved || []).join(', ') || 'None'}`,
    `Evidence Count: ${(report.evidence_references || []).length}`,
    '',
    'Recommended Actions:',
    ...(report.recommendations || []).map((r) => `  - ${r}`),
    '',
    `Disclaimer: ${report.disclaimer}`,
  ].join('\n');
}
