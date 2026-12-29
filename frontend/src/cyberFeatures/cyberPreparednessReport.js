function normalize(text) { return (text || '').toLowerCase().trim(); }

export function generatePreparednessReport({ hasIncidentResponsePlan = false, hasDataBackup = false, hasCyberInsurance = false, knowsReportingProcess = false, hasSecuritySoftware = false, hasContactList = false, regularlyUpdatesSoftware = false, hasPasswordManager = false } = {}) {
  const signals = [];
  let score = 0;
  const preparedAreas = [hasIncidentResponsePlan, hasDataBackup, hasCyberInsurance, knowsReportingProcess, hasSecuritySoftware, hasContactList, regularlyUpdatesSoftware, hasPasswordManager].filter(Boolean).length;
  if (preparedAreas < 3) { score += 35; signals.push({ type: 'not_prepared', detail: `Only ${preparedAreas}/8 preparedness areas covered`, severity: 'high' }); }
  if (!hasIncidentResponsePlan) { score += 15; signals.push({ type: 'no_incident_plan', detail: 'No incident response plan in place', severity: 'high' }); }
  if (!hasDataBackup) { score += 12; signals.push({ type: 'no_backup', detail: 'No regular data backup system', severity: 'high' }); }
  if (!knowsReportingProcess) { score += 10; signals.push({ type: 'no_reporting', detail: 'Does not know how to report cyber incidents', severity: 'medium' }); }
  if (!hasSecuritySoftware) { score += 10; signals.push({ type: 'no_security_tools', detail: 'No security software or endpoint protection', severity: 'medium' }); }
  if (!hasContactList) { score += 8; signals.push({ type: 'no_contact_list', detail: 'No emergency contact list for cyber incidents', severity: 'medium' }); }
  if (!regularlyUpdatesSoftware) { score += 5; signals.push({ type: 'no_updates', detail: 'Software updates are not regular', severity: 'medium' }); }
  if (!hasPasswordManager) { score += 5; signals.push({ type: 'no_password_manager', detail: 'No password manager used', severity: 'medium' }); }
  const finalScore = Math.min(100, score);
  return { risk_score: finalScore, risk_band: finalScore >= 60 ? 'high' : finalScore >= 25 ? 'medium' : 'low', recommendation: 'Prepare for cyber incidents by creating a response plan, backing up data, and knowing how to report attacks.', signals, details: { preparednessScore: preparedAreas, totalAreas: 8 } };
}

export const CALIBRATED_PILLARS = {
  mfa_readiness: {
    weight: 30,
    priority: 'critical',
    title: 'Enable Multi-Factor Authentication (MFA)',
    action: 'Enable app-based or hardware MFA on primary email, banking, and UPI accounts.',
  },
  sim_lock_status: {
    weight: 25,
    priority: 'critical',
    title: 'Enable SIM Lock PIN',
    action: 'Set a carrier SIM PIN to reduce SIM-swap interception risk.',
  },
  upi_banking_hygiene: {
    weight: 25,
    priority: 'high',
    title: 'Harden UPI & Banking Controls',
    action: 'Set daily transaction limits, disable unused international cards, and never share UPI PIN.',
  },
  device_permissions: {
    weight: 20,
    priority: 'medium',
    title: 'Review Device & App Permissions',
    action: 'Revoke SMS/accessibility permissions from untrusted apps and remove remote-access tools.',
  },
};

const PRIORITY_RANK = { critical: 0, high: 1, medium: 2 };

export function evaluateCalibratedPreparedness(responses = {}) {
  const input = responses && typeof responses === 'object' ? responses : {};
  let readinessScore = 0;
  const missingFields = [];
  const categoryBreakdown = {};
  const remediationPlan = [];

  for (const [key, meta] of Object.entries(CALIBRATED_PILLARS)) {
    let enabled = false;
    if (!(key in input) || input[key] === undefined || input[key] === null) {
      missingFields.push(key);
    } else if (typeof input[key] === 'boolean') {
      enabled = input[key];
    } else {
      throw new Error(`Field "${key}" must be a boolean`);
    }

    const earnedPoints = enabled ? meta.weight : 0;
    readinessScore += earnedPoints;
    categoryBreakdown[key] = {
      enabled,
      weight: meta.weight,
      earned_points: earnedPoints,
    };

    if (!enabled) {
      remediationPlan.push({
        pillar: key,
        priority: meta.priority,
        title: meta.title,
        action: meta.action,
        estimated_score_gain: meta.weight,
      });
    }
  }

  remediationPlan.sort(
    (a, b) =>
      (PRIORITY_RANK[a.priority] ?? 9) - (PRIORITY_RANK[b.priority] ?? 9) ||
      b.estimated_score_gain - a.estimated_score_gain ||
      a.pillar.localeCompare(b.pillar)
  );

  const riskScore = 100 - readinessScore;
  const riskBand = riskScore >= 70 ? 'critical' : riskScore >= 45 ? 'high' : riskScore >= 20 ? 'medium' : 'low';

  return {
    readiness_score: readinessScore,
    risk_score: riskScore,
    risk_band: riskBand,
    missing_fields: missingFields,
    category_breakdown: categoryBreakdown,
    remediation_plan: remediationPlan,
  };
}

