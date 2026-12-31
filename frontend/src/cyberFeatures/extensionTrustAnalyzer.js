function normalize(text) {
  return (text || '').toLowerCase().trim();
}

const PERMISSION_WEIGHTS = {
  '<all_urls>': { weight: 28, severity: 'critical', reason: 'Grants access to read and modify data on all websites.' },
  '*://*/*': { weight: 26, severity: 'critical', reason: 'Wildcard host permission matches all HTTP and HTTPS origins.' },
  'http://*/*': { weight: 20, severity: 'high', reason: 'Wildcard host permission matches all HTTP origins.' },
  'https://*/*': { weight: 20, severity: 'high', reason: 'Wildcard host permission matches all HTTPS origins.' },
  debugger: { weight: 30, severity: 'critical', reason: 'Can attach DevTools protocol and inspect all tab traffic.' },
  webrequestblocking: { weight: 24, severity: 'critical', reason: 'Can intercept and modify network requests synchronously.' },
  webrequest: { weight: 16, severity: 'high', reason: 'Can observe network requests across permitted origins.' },
  clipboardread: { weight: 20, severity: 'high', reason: 'Can read clipboard contents including OTPs or crypto addresses.' },
  clipboardwrite: { weight: 8, severity: 'medium', reason: 'Can modify clipboard contents.' },
  cookies: { weight: 18, severity: 'high', reason: 'Can read or modify session cookies.' },
  proxy: { weight: 18, severity: 'high', reason: 'Can reroute browser traffic.' },
  nativemessaging: { weight: 20, severity: 'high', reason: 'Can communicate with native executables.' },
  history: { weight: 12, severity: 'medium', reason: 'Can read full browsing history.' },
  tabs: { weight: 10, severity: 'medium', reason: 'Can view URLs and titles of open tabs.' },
  downloads: { weight: 10, severity: 'medium', reason: 'Can initiate and manage downloads.' },
  notifications: { weight: 4, severity: 'low', reason: 'Can display desktop notifications.' },
  storage: { weight: 2, severity: 'low', reason: 'Stores extension-local state.' },
};

const SCRIPT_PATTERNS = [
  { id: 'dynamic_eval', regex: /\b(eval\s*\(|new\s+Function\s*\()/i, weight: 20, severity: 'high', detail: 'Dynamic code evaluation detected.' },
  { id: 'obfuscated_encoding', regex: /\b(atob\s*\(|String\.fromCharCode\s*\()/i, weight: 12, severity: 'medium', detail: 'String obfuscation helper detected.' },
  { id: 'cookie_access', regex: /\bdocument\.cookie\b/i, weight: 16, severity: 'high', detail: 'Direct document.cookie access indicator.' },
  { id: 'credential_field_scraping', regex: /input\[type=['"]?password['"]?\]/i, weight: 18, severity: 'high', detail: 'Password input selector indicator.' },
  { id: 'clipboard_exfil_indicator', regex: /navigator\.clipboard\.readText\s*\(/i, weight: 14, severity: 'high', detail: 'Programmatic clipboard readText indicator.' },
];

export function scoreManifestPermissions(permissions = [], hostPermissions = []) {
  const unique = [];
  const seen = new Set();
  for (const item of [...(permissions || []), ...(hostPermissions || [])]) {
    if (typeof item !== 'string') continue;
    const trimmed = item.trim();
    const key = trimmed.toLowerCase();
    if (!trimmed || seen.has(key)) continue;
    seen.add(key);
    unique.push(trimmed);
  }

  const deductions = [];
  let permissionScore = 0;
  for (const perm of unique) {
    const meta = PERMISSION_WEIGHTS[perm.toLowerCase()];
    if (meta) {
      permissionScore += meta.weight;
      deductions.push({ permission: perm, ...meta });
    }
  }

  const hasWildcard = seen.has('<all_urls>') || seen.has('*://*/*') || seen.has('https://*/*');
  const combinationFlags = [];
  if (hasWildcard && seen.has('clipboardread')) {
    permissionScore += 18;
    combinationFlags.push({ id: 'all_hosts_plus_clipboard_read', weight: 18, severity: 'critical', detail: 'Wildcard host access combined with clipboardRead.' });
  }
  if (hasWildcard && seen.has('webrequestblocking')) {
    permissionScore += 16;
    combinationFlags.push({ id: 'all_hosts_plus_blocking_webrequest', weight: 16, severity: 'critical', detail: 'Wildcard host access combined with webRequestBlocking.' });
  }

  return { permissionScore, deductions, combinationFlags, uniquePermissions: unique };
}

export function analyzeExtensionTrust({
  name = '',
  permissions = [],
  hostPermissions = [],
  scriptSnippets = [],
  publisher = '',
  rating = 0,
  verified = false,
} = {}) {
  const signals = [];
  let score = 0;
  const loweredName = normalize(name);

  if (!verified) {
    score += 25;
    signals.push({ type: 'unverified_publisher', detail: 'The extension publisher is not verified', severity: 'high' });
  }

  const { permissionScore, deductions, combinationFlags, uniquePermissions } = scoreManifestPermissions(permissions, hostPermissions);
  if (deductions.length > 0) {
    score += permissionScore;
    signals.push({ type: 'broad_permissions', detail: `Requested ${deductions.length} weighted permission(s)`, severity: permissionScore >= 25 ? 'high' : 'medium' });
  }

  const scriptFindings = [];
  for (let i = 0; i < (scriptSnippets || []).length; i += 1) {
    const snippet = scriptSnippets[i];
    if (typeof snippet !== 'string' || !snippet.trim()) continue;
    for (const rule of SCRIPT_PATTERNS) {
      if (rule.regex.test(snippet)) {
        score += rule.weight;
        scriptFindings.push({ snippet_index: i, rule_id: rule.id, weight: rule.weight, severity: rule.severity, detail: rule.detail });
      }
    }
  }
  if (scriptFindings.length > 0) {
    signals.push({ type: 'suspicious_script_patterns', detail: `Detected ${scriptFindings.length} static script indicator(s)`, severity: 'high' });
  }

  if (/ad|vpn|cashback|coupon|tracker|helper/i.test(loweredName)) {
    score += 15;
    signals.push({ type: 'suspicious_name', detail: 'The extension name resembles adware or helperware', severity: 'medium' });
  }
  if (rating < 4) {
    score += 10;
    signals.push({ type: 'low_rating', detail: 'The extension has a low user rating', severity: 'medium' });
  }

  const finalScore = Math.min(100, score);
  const riskBand = finalScore >= 75 ? 'critical' : finalScore >= 50 ? 'high' : finalScore >= 25 ? 'medium' : 'low';
  return {
    risk_score: finalScore,
    risk_band: riskBand,
    block_recommended: finalScore >= 70,
    recommendation: 'Prefer browser extensions from reputable publishers with minimal permissions.',
    signals,
    deductions,
    combination_flags: combinationFlags,
    script_findings: scriptFindings,
    details: { name, publisher: publisher || 'Unknown', permissions: uniquePermissions, rating, verified },
  };
}
