function timestamp(value, endOfDay = false) {
  if (value == null || value === '') return null;
  if (typeof value === 'number') return Number.isFinite(value) ? value : null;

  const dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(value);
  const parsed = Date.parse(
    dateOnly && endOfDay ? `${value}T23:59:59.999Z` : value
  );

  return Number.isFinite(parsed) ? parsed : null;
}

export function calculateIncidentPerformance(incidents = [], filters = {}) {
  const records = Array.isArray(incidents) ? incidents.filter(Boolean) : [];
  const start = timestamp(filters.startDate);
  const end = timestamp(filters.endDate, true);
  const region = String(filters.region || '').toLowerCase();

  const filtered = records.filter((item) => {
    if (region && region !== 'all' &&
      String(item.region || '').toLowerCase() !== region) return false;

    const opened = timestamp(item.opened_at);
    return !(start !== null && (opened === null || opened < start)) &&
      !(end !== null && (opened === null || opened > end));
  });

  const resolved = filtered.filter(
    (item) => String(item.status || '').toLowerCase() === 'resolved'
  );

  const durations = resolved.map((item) => {
    const opened = timestamp(item.opened_at);
    const closed = timestamp(item.resolved_at);
    return opened !== null && closed !== null && closed >= opened
      ? (closed - opened) / 60000 : null;
  }).filter((value) => value !== null);

  const severity_breakdown = {};
  for (const item of filtered) {
    const severity = String(item.severity || 'unknown').toLowerCase();
    severity_breakdown[severity] = (severity_breakdown[severity] || 0) + 1;
  }

  return {
    total: filtered.length,
    resolved: resolved.length,
    pending: filtered.length - resolved.length,
    average_resolution_time_minutes: durations.length
      ? durations.reduce((sum, value) => sum + value, 0) / durations.length
      : null,
    severity_breakdown,
  };
}
