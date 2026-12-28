export const INCIDENT_PRIORITIES = ['critical', 'high', 'medium', 'low'];

export function calculatePriorityStats(incidents = []) {
  const stats = {
    critical: 0,
    high: 0,
    medium: 0,
    low: 0,
  };

  if (!Array.isArray(incidents)) return stats;

  for (const incident of incidents) {
    const severity = incident?.severity?.toLowerCase();

    if (Object.hasOwn(stats, severity)) {
      stats[severity] += 1;
    }
  }

  return stats;
}

// Configurable severity × urgency matrix.
// Rows represent incident severity; columns represent urgency.
export const DEFAULT_PRIORITY_MATRIX = {
  critical: { critical: 'critical', high: 'critical', medium: 'critical', low: 'critical' },
  high:     { critical: 'critical', high: 'critical', medium: 'high', low: 'high' },
  medium:   { critical: 'critical', high: 'high', medium: 'medium', low: 'medium' },
  low:      { critical: 'high', high: 'medium', medium: 'low', low: 'low' },
};

/**
 * Calculate incident priority using severity and urgency.
 * A custom matrix can be supplied without changing the default configuration.
 */
export function calculateIncidentPriority(
  severity,
  urgency,
  matrix = DEFAULT_PRIORITY_MATRIX,
) {
  const normalizedSeverity = String(severity || '').toLowerCase();
  const normalizedUrgency = String(urgency || '').toLowerCase();

  const priority = matrix?.[normalizedSeverity]?.[normalizedUrgency];

  return INCIDENT_PRIORITIES.includes(priority) ? priority : null;
}
