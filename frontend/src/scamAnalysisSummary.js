export function buildScamAnalysisSummary(result, evidenceSpans = []) {
  const matchedPatterns = [
    ...evidenceSpans.map((item) => item.keyword || item.category),
    ...(result.rule_trace || [])
      .filter((rule) => rule.matched)
      .map((rule) => rule.label),
  ].filter(Boolean);

  return [
    'Scam Analysis Summary',
    '=====================',
    `Risk Score: ${result.risk_score ?? 'N/A'}`,
    `Risk Category: ${result.risk_band ?? 'N/A'}`,
    `Matched Patterns: ${[...new Set(matchedPatterns)].join(', ') || 'None detected'}`,
    `Recommendation: ${result.recommendation || 'No recommendation available'}`,
  ].join('\n');
}