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
