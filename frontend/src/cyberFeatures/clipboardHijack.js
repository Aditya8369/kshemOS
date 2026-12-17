function normalize(text) { return String(text || '').toLowerCase().trim(); }

export function analyzeClipboardRisk({ copiedText = '', hasClipboardAccess = false, browser = '' } = {}) {
  const rawText = String(copiedText || '').trim();
  const text = normalize(rawText);
  const signals = [];
  let score = 0;
  if (hasClipboardAccess) { score += 35; signals.push({ type: 'clipboard_access', detail: 'The app can read clipboard data', severity: 'high' }); }
  if (/otp|password|bank|upi|aadhaar|pan|secret|token/i.test(text)) { score += 35; signals.push({ type: 'sensitive_clipboard', detail: 'Clipboard contains sensitive credential-like content', severity: 'high' }); }
  if (/\b0x[a-f0-9]{40}\b|\bT[1-9A-HJ-NP-Za-km-z]{33}\b|\bbc1[a-z0-9]{25,39}\b/i.test(rawText)) {
    score += 30;
    signals.push({ type: 'crypto_wallet_target', detail: 'Clipboard contains a cryptocurrency wallet address vulnerable to address-swapper malware', severity: 'high' });
  }
  if (/\b[a-zA-Z0-9._-]{2,}@[a-zA-Z]{2,32}\b/.test(rawText) && !rawText.includes('.com')) {
    score += 20;
    signals.push({ type: 'upi_vpa_target', detail: 'Clipboard contains a UPI VPA handle', severity: 'medium' });
  }
  if (/http|https|verify|login|reset/i.test(text)) { score += 10; signals.push({ type: 'suspicious_content', detail: 'Clipboard content looks like a credential or login prompt', severity: 'medium' }); }
  const finalScore = Math.min(100, score);
  return { risk_score: finalScore, risk_band: finalScore >= 60 ? 'high' : finalScore >= 25 ? 'medium' : 'low', recommendation: 'Avoid pasting sensitive information into unknown sites or extensions.', signals, details: { browser: browser || 'Unknown', copiedTextLength: rawText.length } };
}
