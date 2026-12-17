const STORAGE_KEY = 'kshemos-rule-coverage-v1';

export function createEmptyCoverage() {
  return { analyses: 0, ruleCounts: {}, lastUpdated: null };
}

export function applyCoverageAnalysis(current, matchedRuleIds = []) {
  const next = {
    ...current,
    analyses: (current.analyses || 0) + 1,
    ruleCounts: { ...(current.ruleCounts || {}) },
    lastUpdated: new Date().toISOString(),
  };

  [...new Set(matchedRuleIds)].forEach((id) => {
    next.ruleCounts[id] = (next.ruleCounts[id] || 0) + 1;
  });

  return next;
}

export function getCoverageStats(definitions, coverage) {
  const counts = coverage?.ruleCounts || {};
  const rows = definitions.map((rule) => ({
    ...rule,
    count: counts[rule.id] || 0,
  }));

  const triggered = rows.filter((rule) => rule.count > 0);

  return {
    total: rows.length,
    triggered: triggered.length,
    neverTriggered: rows.length - triggered.length,
    coveragePercent: rows.length
      ? Math.round((triggered.length / rows.length) * 100)
      : 0,
    rows,
    frequent: [...triggered].sort((a, b) => b.count - a.count).slice(0, 8),
    categories: Object.entries(
      rows.reduce((result, rule) => {
        result[rule.category] = (result[rule.category] || 0) + 1;
        return result;
      }, {})
    ).map(([name, count]) => ({
      name,
      count,
      triggered: rows.filter(
        (rule) => rule.category === name && rule.count > 0
      ).length,
    })),
  };
}

export function readCoverage() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY)) || createEmptyCoverage();
  } catch {
    return createEmptyCoverage();
  }
}

export function recordRuleAnalysis(ids) {
  const next = applyCoverageAnalysis(readCoverage(), ids);
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  } catch {
    // Analysis should continue if storage is unavailable.
  }
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event('rule-coverage-updated'));
  }
  return next;
}

export function clearCoverage() {
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch {
    // Ignore storage errors.
  }
}
