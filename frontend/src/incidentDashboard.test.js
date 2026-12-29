import test from 'node:test';
import assert from 'node:assert/strict';
import {
  REGIONS,
  UNSPECIFIED_REGION,
  applyIncidentUpdate,
  computeCoverage,
  coverageStatus,
  computeDemandTrend,
  computeLoadTrend,
  createIncident,
  defaultStaffing,
  deriveTitle,
  escalationReasons,
  pauseIncidentSla,
  resumeIncidentSla,
  getIncidentSlaPausedDuration,
  filterIncidents,
  findEscalations,
  findPotentialDuplicates,
  forecastIncidentDemand,
  formatDuration,
  getDashboardSnapshot,
  incidentsToCsv,
  summarizeBySeverityAndRegion,
  summarizeOfficerWorkloads,
  validateIncidentCsv,
} from './incidentDashboard.js';
import { createLocalIncidentStore } from './incidentStore.js';

const NOW = Date.UTC(2026, 10, 1, 12, 0);
const MIN = 60 * 1000;
const HOUR = 60 * MIN;

function incident(overrides) {
  return {
    id: 'INC-1',
    title: 'Test incident',
    category: 'scam_call',
    severity: 'medium',
    region: 'North',
    status: 'triaged',
    assigned_to: 'OFF-1',
    opened_at: NOW - 30 * MIN,
    first_response_at: NOW - 20 * MIN,
    resolved_at: null,
    previous_severity: null,
    linked_account: null,
    ...overrides,
  };
}

test('groups only active incidents by severity and region', () => {
  const incidents = [
    incident({ id: 'a', region: 'North', severity: 'critical' }),
    incident({ id: 'b', region: 'North', severity: 'low' }),
    incident({ id: 'c', region: 'South', severity: 'critical' }),
    incident({ id: 'd', region: 'South', severity: 'high', status: 'resolved', resolved_at: NOW - MIN }),
  ];

  const { rows, totals } = summarizeBySeverityAndRegion(incidents, ['North', 'South', 'East']);

  assert.deepEqual(rows.North, { critical: 1, high: 0, medium: 0, low: 1, total: 2 });
  assert.deepEqual(rows.South, { critical: 1, high: 0, medium: 0, low: 0, total: 1 });
  assert.equal(rows.East.total, 0, 'regions with no incidents still appear');
  assert.equal(totals.total, 3);
  assert.equal(totals.critical, 2);
});

test('computes severity-weighted load against officer capacity', () => {
  const incidents = [
    incident({ id: 'a', severity: 'critical' }), // 3
    incident({ id: 'b', severity: 'critical' }), // 3
    incident({ id: 'c', severity: 'high', assigned_to: null }), // 2
    incident({ id: 'd', severity: 'high', status: 'resolved' }), // ignored
  ];

  const [north] = computeCoverage(incidents, [{ region: 'North', officers_on_duty: 1 }]);

  assert.equal(north.weighted_load, 8);
  assert.equal(north.capacity, 6);
  assert.equal(north.active_count, 3);
  assert.equal(north.unassigned_count, 1);
  assert.equal(north.status, 'overloaded');
});

test('classifies coverage as covered, stretched, or overloaded', () => {
  const staffing = [{ region: 'North', officers_on_duty: 1 }];
  const status = (severities) =>
    computeCoverage(severities.map((severity, n) => incident({ id: `i${n}`, severity })), staffing)[0].status;

  assert.equal(status(['high', 'high']), 'covered'); // 4 / 6
  assert.equal(status(['critical', 'high']), 'stretched'); // 5 / 6
  assert.equal(status(['critical', 'critical']), 'stretched'); // exactly at capacity
  assert.equal(status(['critical', 'critical', 'low']), 'overloaded'); // 6.5 / 6
});

test('treats a region with open work and no officers as overloaded', () => {
  const [region] = computeCoverage([incident({ severity: 'low' })], [{ region: 'North', officers_on_duty: 0 }]);
  assert.equal(region.status, 'overloaded');
});

test('flags missed response targets, raised severity, and manual escalation', () => {
  const late = incident({ severity: 'critical', opened_at: NOW - 45 * MIN, first_response_at: null });
  const onTime = incident({ severity: 'critical', opened_at: NOW - 10 * MIN, first_response_at: null });
  const raised = incident({ severity: 'high', previous_severity: 'medium' });
  const escalated = incident({ status: 'escalated' });
  const resolved = incident({ status: 'resolved', previous_severity: 'low', severity: 'high' });

  assert.match(escalationReasons(late, NOW)[0], /No response for 45m \(target 30m\)/);
  assert.deepEqual(escalationReasons(onTime, NOW), []);
  assert.deepEqual(escalationReasons(raised, NOW), ['Severity raised from medium to high']);
  assert.deepEqual(escalationReasons(escalated, NOW), ['Escalated by responding officer']);
  assert.deepEqual(escalationReasons(resolved, NOW), [], 'resolved incidents never escalate');
});

test('orders escalations by severity, then oldest first', () => {
  const list = findEscalations(
    [
      incident({ id: 'medium-old', status: 'escalated', severity: 'medium', opened_at: NOW - 5 * HOUR }),
      incident({ id: 'critical-new', status: 'escalated', severity: 'critical', opened_at: NOW - HOUR }),
      incident({ id: 'critical-old', status: 'escalated', severity: 'critical', opened_at: NOW - 2 * HOUR }),
    ],
    NOW
  );

  assert.deepEqual(
    list.map((e) => e.incident.id),
    ['critical-old', 'critical-new', 'medium-old']
  );
});

test('reconstructs backlog over time from open and resolve timestamps', () => {
  const incidents = [
    incident({ id: 'a', severity: 'critical', opened_at: NOW - 3 * HOUR, resolved_at: NOW - HOUR, status: 'resolved' }),
    incident({ id: 'b', severity: 'critical', opened_at: NOW - 30 * MIN }),
  ];

  const [north] = computeLoadTrend(incidents, [{ region: 'North', officers_on_duty: 1 }], NOW, 4);
  const counts = north.points.map((p) => p.active_count);

  // Points at now-4h, -3h, -2h, -1h, now.
  assert.deepEqual(counts, [0, 1, 1, 0, 1]);
  assert.equal(north.points.at(-1).load_ratio, 0.5);
});

test('marks demand as rising only when recent intake clearly exceeds the prior window', () => {
  const opened = (hoursAgo) => incident({ id: `${hoursAgo}`, opened_at: NOW - hoursAgo * HOUR });
  const incidents = [opened(1), opened(2), opened(3), opened(4), opened(7), opened(8)];

  const [north] = computeDemandTrend(incidents, ['North'], NOW);
  assert.deepEqual(north, { region: 'North', recent: 4, previous: 2, rising: true });

  const [noise] = computeDemandTrend([opened(1), opened(2), opened(3), opened(7), opened(8)], ['North'], NOW);
  assert.equal(noise.rising, false, 'one extra incident is noise, not a trend');

  const [fromZero] = computeDemandTrend([opened(1)], ['North'], NOW);
  assert.equal(fromZero.rising, false, 'a single new incident is not a trend');
});

test('filters the drill-down list without losing active-only scope', () => {
  const incidents = [
    incident({ id: 'a', title: 'Digital arrest coercion scam', region: 'North', severity: 'critical', assigned_to: null }),
    incident({ id: 'b', title: 'Fake electricity bill SMS', region: 'North', severity: 'low', assigned_to: 'OFF-1' }),
    incident({ id: 'c', title: 'Part-time job Ponzi lure', region: 'South', severity: 'critical', assigned_to: null }),
    incident({ id: 'd', title: 'Phishing refund email', region: 'North', severity: 'critical', status: 'resolved' }),
  ];

  assert.deepEqual(filterIncidents(incidents, { region: 'North' }, NOW).map((i) => i.id), ['a', 'b']);
  assert.deepEqual(filterIncidents(incidents, { region: 'North', severity: 'critical' }, NOW).map((i) => i.id), ['a']);
  assert.deepEqual(filterIncidents(incidents, { unassignedOnly: true }, NOW).map((i) => i.id), ['a', 'c']);
  assert.deepEqual(filterIncidents(incidents, { query: 'digital arrest' }, NOW).map((i) => i.id), ['a']);
  assert.deepEqual(filterIncidents(incidents, { query: 'OFF-1' }, NOW).map((i) => i.id), ['b']);
  assert.deepEqual(filterIncidents(incidents, { region: 'North', query: 'electricity' }, NOW).map((i) => i.id), ['b']);
  assert.deepEqual(filterIncidents(incidents, { region: 'South', query: 'electricity' }, NOW), [], 'returns empty array when filters match no incidents');
});

test('searches incidents by report ID and description case-insensitively', () => {
  const incidents = [
    incident({
      id: 'INC-101',
      report_id: 'RPT-ABC-123',
      description: 'Online banking fraud complaint',
    }),
    incident({
      id: 'INC-102',
      report_id: 'RPT-XYZ-456',
      description: 'Fake investment scheme',
    }),
  ];

  assert.deepEqual(
    filterIncidents(incidents, { query: 'rpt-abc-123' }, NOW).map((i) => i.id),
    ['INC-101']
  );

  assert.deepEqual(
    filterIncidents(incidents, { query: '  RPT-XYZ-456  ' }, NOW).map((i) => i.id),
    ['INC-102']
  );

  assert.deepEqual(
    filterIncidents(incidents, { query: 'ONLINE BANKING FRAUD' }, NOW).map((i) => i.id),
    ['INC-101']
  );

  assert.deepEqual(
    filterIncidents(incidents, { query: '   ' }, NOW).map((i) => i.id),
    ['INC-101', 'INC-102']
  );
});

test('creates new incidents from citizen reports with no response yet', () => {
  const created = createIncident(
    { category: 'scam_call', description: 'CBI caller says I am under digital arrest. He wants money.', region: 'West Zone', report_id: 'RPT-1' },
    { id: 'INC-1', severity: 'critical', now: NOW }
  );

  assert.equal(created.title, 'CBI caller says I am under digital arrest');
  assert.equal(created.status, 'new');
  assert.equal(created.opened_at, NOW);
  assert.equal(created.first_response_at, null);
  assert.equal(created.report_id, 'RPT-1');

  const nowhere = createIncident({ category: 'other', description: 'x', region: 'Mars' }, { id: 'INC-2', severity: 'low', now: NOW });
  assert.equal(nowhere.region, UNSPECIFIED_REGION);
});

test('truncates long titles', () => {
  const title = deriveTitle('word '.repeat(40));
  assert.equal(title.length, 80);
  assert.ok(title.endsWith(String.fromCharCode(0x2026)));
});

test('applies officer updates: first response, raised severity, resolve and reopen', () => {
  const opened = incident({ status: 'new', assigned_to: null, first_response_at: null, severity: 'medium' });

  const assigned = applyIncidentUpdate(opened, { assigned_to: ' OFF-1 ' }, NOW);
  assert.equal(assigned.assigned_to, 'OFF-1');
  assert.equal(assigned.first_response_at, NOW, 'assignment counts as the first response');

  const raised = applyIncidentUpdate(assigned, { severity: 'critical' }, NOW + MIN);
  assert.equal(raised.previous_severity, 'medium');
  assert.deepEqual(escalationReasons(raised, NOW + MIN), ['Severity raised from medium to critical']);

  const resolved = applyIncidentUpdate(raised, { status: 'resolved', resolution_notes: 'Investigation completed.' }, NOW + 2 * MIN);
  assert.equal(resolved.resolved_at, NOW + 2 * MIN);

  const reopened = applyIncidentUpdate(resolved, { status: 'in_progress', reopen_reason: 'Issue persists.' }, NOW + 3 * MIN);
  assert.equal(reopened.resolved_at, null);

  const unassigned = applyIncidentUpdate(reopened, { assigned_to: '' }, NOW + 4 * MIN);
  assert.equal(unassigned.assigned_to, null);
  assert.equal(unassigned.first_response_at, NOW, 'first response time is kept');

  const triaged = applyIncidentUpdate(opened, { status: 'triaged' }, NOW);
  assert.equal(triaged.first_response_at, NOW, 'leaving "new" counts as the first response');
});
test('pauses and resumes incident SLA with mandatory reason and audit history', () => {
  const opened = incident({
    status: 'in_progress',
    opened_at: NOW - 60 * MIN,
    first_response_at: null,
  });

  assert.throws(
    () => pauseIncidentSla(opened, '   ', NOW),
    /reason is required/
  );

  const paused = pauseIncidentSla(opened, 'Awaiting external evidence', NOW);
  assert.equal(paused.sla_pause.started_at, NOW);
  assert.equal(paused.sla_history.length, 1);
  assert.equal(getIncidentSlaPausedDuration(paused, NOW + 20 * MIN), 20 * MIN);

  assert.throws(
    () => pauseIncidentSla(paused, 'Duplicate pause', NOW + MIN),
    /already paused/
  );

  const resumed = resumeIncidentSla(paused, NOW + 20 * MIN);
  assert.equal(resumed.sla_pause, null);
  assert.equal(resumed.sla_history.length, 2);
  assert.equal(resumed.sla_history[1].action, 'resumed');
  assert.equal(getIncidentSlaPausedDuration(resumed, NOW + 30 * MIN), 20 * MIN);

  assert.throws(
    () => resumeIncidentSla(resumed, NOW + 31 * MIN),
    /not currently paused/
  );
});

test('excludes paused duration from incident response SLA escalation', () => {
  const opened = incident({
    status: 'in_progress',
    severity: 'critical',
    opened_at: NOW - 40 * MIN,
    first_response_at: null,
  });

  const paused = pauseIncidentSla(opened, 'External dependency', NOW - 20 * MIN);

  // 40 minutes elapsed, but 20 were paused: only 20 count toward the 30-minute SLA.
  assert.deepEqual(escalationReasons(paused, NOW), []);

  const resumed = resumeIncidentSla(paused, NOW + 15 * MIN);
  const afterResume = NOW + 30 * MIN;
  assert.match(
    escalationReasons(resumed, afterResume).join(' '),
    /No response for 35m/
  );
});

test('rejects invalid incident status transitions and missing required reasons', () => {
  const opened = incident({ status: 'new' });

  assert.throws(
    () => applyIncidentUpdate(opened, { status: 'unknown' }, NOW),
    /Invalid incident status/
  );

  assert.throws(
    () => applyIncidentUpdate(opened, { status: 'resolved' }, NOW),
    /Resolution notes are required/
  );

  const resolved = incident({ status: 'resolved', resolved_at: NOW });

  assert.throws(
    () => applyIncidentUpdate(resolved, { status: 'in_progress' }, NOW + MIN),
    /reopening reason is required/
  );
});

test('records valid incident status transitions in history', () => {
  const opened = incident({ status: 'new' });

  const triaged = applyIncidentUpdate(opened, { status: 'triaged' }, NOW);
  assert.deepEqual(triaged.status_history[0], {
    from: 'new',
    to: 'triaged',
    timestamp: NOW,
    reason: '',
  });

  const resolved = applyIncidentUpdate(
    triaged,
    { status: 'resolved', resolution_notes: 'Investigation completed.' },
    NOW + MIN
  );

  assert.equal(resolved.status_history.length, 2);
  assert.equal(resolved.status_history[1].reason, 'Investigation completed.');

});

function memoryStorage() {
  const data = new Map();
  return { getItem: (k) => data.get(k) ?? null, setItem: (k, v) => data.set(k, String(v)) };
}

test('local fallback store starts empty and records reports, updates, and staffing', () => {
  const store = createLocalIncidentStore(memoryStorage());

  const empty = store.feed();
  assert.deepEqual(empty.incidents, []);
  assert.deepEqual(empty.staffing, defaultStaffing());
  assert.deepEqual(empty.regions, REGIONS);

  const created = store.create(
    {
      category: 'scam_call',
      region: 'North Zone',
      description: 'This is the CBI. You are under digital arrest and must transfer the verification amount now.',
    },
    NOW
  );
  assert.equal(created.id, 'INC-L0001');
  assert.equal(created.severity, 'critical', 'severity comes from the scam rule engine');

  store.update(created.id, { assigned_to: 'OFF-N1' }, NOW + MIN);
  store.setStaffing('North Zone', 2);

  const feed = store.feed();
  assert.equal(feed.incidents[0].assigned_to, 'OFF-N1');
  assert.equal(feed.staffing.find((s) => s.region === 'North Zone').officers_on_duty, 2);
  assert.equal(store.create({ category: 'other', description: 'x' }, NOW).id, 'INC-L0002');

  assert.throws(() => store.update('INC-NOPE', { status: 'triaged' }), /not found/);
  assert.throws(() => store.setStaffing('Mars', 1), /Unknown region/);
});

test('headline counts match the breakdown and coverage for the same feed', () => {
  const incidents = [
    incident({ id: 'a', region: 'North Zone', severity: 'critical' }),
    incident({ id: 'b', region: 'West Zone', severity: 'low', assigned_to: null }),
    incident({ id: 'c', region: 'West Zone', status: 'resolved', resolved_at: NOW - MIN }),
  ];
  const staffing = defaultStaffing();

  const snapshot = getDashboardSnapshot(incidents, staffing, NOW);
  assert.equal(snapshot.headline.active, 2);
  assert.equal(snapshot.headline.active, snapshot.breakdown.totals.total);
  assert.equal(snapshot.headline.active, snapshot.coverage.reduce((sum, c) => sum + c.active_count, 0));
  assert.equal(snapshot.headline.unassigned, 1);
  assert.equal(snapshot.headline.regions_over_capacity, 2, 'open work with nobody on duty is over capacity');
});

test('combines status, category, severity and region filters', () => {
  const incidents = [
    incident({ id: 'a', region: 'North', severity: 'critical', status: 'new', category: 'scam_call' }),
    incident({ id: 'b', region: 'North', severity: 'critical', status: 'triaged', category: 'scam_call' }),
    incident({ id: 'c', region: 'South', severity: 'critical', status: 'new', category: 'scam_call' }),
    incident({ id: 'd', region: 'North', severity: 'low', status: 'new', category: 'phishing' }),
  ];

  assert.deepEqual(
    filterIncidents(incidents, {
      region: 'North',
      severity: 'critical',
      status: 'new',
      category: 'scam_call',
    }, NOW).map((i) => i.id),
    ['a']
  );
});

test('sorts active incidents by newest, oldest and priority', () => {
  const incidents = [
    incident({ id: 'old', severity: 'low', opened_at: NOW - 5000 }),
    incident({ id: 'new', severity: 'low', opened_at: NOW - 1000 }),
    incident({ id: 'critical', severity: 'critical', opened_at: NOW - 3000 }),
  ];

  assert.deepEqual(
    filterIncidents(incidents, { sortBy: 'newest' }, NOW).map((i) => i.id),
    ['new', 'critical', 'old']
  );

  assert.deepEqual(
    filterIncidents(incidents, { sortBy: 'oldest' }, NOW).map((i) => i.id),
    ['old', 'critical', 'new']
  );

  assert.deepEqual(
    filterIncidents(incidents, { sortBy: 'priority' }, NOW).map((i) => i.id),
    ['critical', 'old', 'new']
  );
});

test('exports incident records as correctly escaped CSV', () => {
  const incidents = [
    incident({
      report_id: 'RPT-001',
      category: 'scam_call',
      severity: 'critical',
      status: 'triaged',
      opened_at: NOW,
    }),
    incident({
      report_id: 'RPT-"002", extra',
      category: 'other\nfraud',
      severity: 'high',
      status: 'new',
      opened_at: NOW - MIN,
    }),
  ];

  const csv = incidentsToCsv(incidents);

  assert.ok(csv.startsWith('"Report ID","Incident Type","Severity","Status","Timestamp"'));
  assert.ok(csv.includes('"RPT-001","scam_call","critical","triaged"'));
  assert.ok(csv.includes('"RPT-""002"", extra"'));
  assert.ok(csv.includes('"other\nfraud"'));
  assert.ok(csv.includes(new Date(NOW).toISOString()));
});

test('returns CSV headers when there are no incidents', () => {
  assert.equal(
    incidentsToCsv([]),
    '"Report ID","Incident Type","Severity","Status","Timestamp"'
  );
});

// Issue #327: explicit severity and status filter coverage.
test('filters independently by every severity level', () => {
  const severities = ['critical', 'high', 'medium', 'low'];
  const incidents = severities.map((severity) =>
    incident({ id: severity, severity })
  );

  for (const severity of severities) {
    assert.deepEqual(
      filterIncidents(incidents, { severity }, NOW).map((i) => i.id),
      [severity],
      `only ${severity} incidents should be returned`
    );
  }
});

test('filters independently by every active incident status', () => {
  const statuses = ['new', 'triaged', 'in_progress', 'escalated'];
  const incidents = [
    ...statuses.map((status) => incident({ id: status, status })),
    incident({ id: 'resolved', status: 'resolved', resolved_at: NOW }),
  ];

  for (const status of statuses) {
    assert.deepEqual(
      filterIncidents(incidents, { status }, NOW).map((i) => i.id),
      [status],
      `only ${status} incidents should be returned`
    );
  }

  assert.deepEqual(
    filterIncidents(incidents, { status: 'resolved' }, NOW),
    [],
    'resolved incidents must remain outside the active incident feed'
  );
});

test('combines severity and status filters using AND logic', () => {
  const incidents = [
    incident({ id: 'a', severity: 'critical', status: 'new' }),
    incident({ id: 'b', severity: 'critical', status: 'triaged' }),
    incident({ id: 'c', severity: 'low', status: 'new' }),
    incident({ id: 'd', severity: 'high', status: 'escalated' }),
  ];

  assert.deepEqual(
    filterIncidents(incidents, {
      severity: 'critical',
      status: 'new',
    }, NOW).map((i) => i.id),
    ['a']
  );
});
test('summarizes officer workloads, status counts, and high-load flags', () => {
  const officers = [
    { officer_id: 'OFF-1', name: 'Officer One', region: 'North', department: 'Cyber' },
    { officer_id: 'OFF-2', name: 'Officer Two', region: 'South', department: 'Traffic' },
  ];

  const incidents = [
    incident({ id: 'a', assigned_to: 'OFF-1', severity: 'critical', status: 'new' }),
    incident({ id: 'b', assigned_to: 'OFF-1', severity: 'critical', status: 'in_progress' }),
    incident({ id: 'c', assigned_to: 'OFF-1', severity: 'high', status: 'escalated' }),
    incident({ id: 'd', assigned_to: 'OFF-1', severity: 'low', status: 'resolved' }),
    incident({ id: 'e', assigned_to: 'OFF-2', severity: 'medium', status: 'triaged', region: 'South' }),
  ];

  const result = summarizeOfficerWorkloads(incidents, officers);
  const first = result.find((officer) => officer.officer_id === 'OFF-1');

  assert.equal(first.assigned_count, 4);
  assert.equal(first.pending_count, 1);
  assert.equal(first.active_count, 2);
  assert.equal(first.resolved_count, 1);
  assert.equal(first.weighted_load, 8);
  assert.equal(first.capacity, 6);
  assert.equal(first.workload_status, 'overloaded');
  assert.equal(first.is_high_workload, true);
});

test('filters officer workloads by region and department', () => {
  const officers = [
    { officer_id: 'OFF-1', region: 'North', department: 'Cyber' },
    { officer_id: 'OFF-2', region: 'South', department: 'Traffic' },
  ];

  const result = summarizeOfficerWorkloads([], officers, {
    region: 'North',
    department: 'Cyber',
  });

  assert.equal(result.length, 1);
  assert.equal(result[0].officer_id, 'OFF-1');
});

test('returns an empty workload list when no officers match', () => {
  assert.deepEqual(
    summarizeOfficerWorkloads([], [], {}),
    []
  );
});

test('finds potential duplicate incidents using category, region, and reporting time', () => {
  const candidate = incident({
    id: 'INC-NEW',
    category: 'scam_call',
    region: 'North',
    opened_at: NOW,
  });

  const existing = [
    incident({ id: 'INC-MATCH', category: 'scam_call', region: 'North', opened_at: NOW - 30 * MIN }),
    incident({ id: 'INC-WRONG-CATEGORY', category: 'phishing', region: 'North', opened_at: NOW }),
    incident({ id: 'INC-WRONG-REGION', category: 'scam_call', region: 'South', opened_at: NOW }),
    incident({ id: 'INC-TOO-OLD', category: 'scam_call', region: 'North', opened_at: NOW - 2 * HOUR }),
    candidate,
  ];

  const matches = findPotentialDuplicates(candidate, existing);

  assert.deepEqual(matches.map((match) => match.incident.id), ['INC-MATCH']);
  assert.equal(matches[0].time_difference_minutes, 30);
  assert.deepEqual(matches[0].match_reasons, ['category', 'region', 'reporting_time']);
  assert.equal(existing[0].status, 'triaged', 'original report remains unchanged');
});

test('supports a configurable duplicate detection time window', () => {
  const candidate = incident({ id: 'NEW', opened_at: NOW });
  const existing = incident({ id: 'OLD', opened_at: NOW - 90 * MIN });

  assert.equal(findPotentialDuplicates(candidate, [existing]).length, 0);
  assert.equal(findPotentialDuplicates(candidate, [existing], 120).length, 1);
});

test('returns no duplicate suggestions for invalid or empty input', () => {
  assert.deepEqual(findPotentialDuplicates(null, []), []);
  assert.deepEqual(findPotentialDuplicates(incident({ opened_at: null }), []), []);
  assert.deepEqual(findPotentialDuplicates(incident({ id: 'NEW' }), []), []);

});

test('coverageStatus classifies load thresholds accurately', () => {
  assert.equal(coverageStatus(0), 'covered');
  assert.equal(coverageStatus(0.79), 'covered');
  assert.equal(coverageStatus(0.8), 'stretched');
  assert.equal(coverageStatus(1.0), 'stretched');
  assert.equal(coverageStatus(1.01), 'overloaded');
});

test('formatDuration formats minutes and hours cleanly', () => {
  assert.equal(formatDuration(0), '0m');
  assert.equal(formatDuration(45), '45m');
  assert.equal(formatDuration(60), '1h');
  assert.equal(formatDuration(135), '2h 15m');
});

test('forecastIncidentDemand flags insufficient data and predicts steady demand', () => {
  const sparse = forecastIncidentDemand(
    [incident({ region: 'North', opened_at: NOW - HOUR })],
    ['North'],
    NOW,
    6
  );
  assert.equal(sparse[0].predicted, null);
  assert.equal(sparse[0].confidence, 'insufficient_data');

  const steadyIncidents = [0, 1, 2, 3].map((idx) =>
    incident({ id: `F-${idx}`, region: 'North', opened_at: NOW - (idx * 6 + 1) * HOUR })
  );
  const steady = forecastIncidentDemand(steadyIncidents, ['North'], NOW, 6);
  assert.equal(steady[0].predicted, 1);
  assert.equal(steady[0].confidence, 'high');
  assert.deepEqual(steady[0].historical_counts, [1, 1, 1, 1]);
});

test('validateIncidentCsv validates headers, duplicates, and malformed rows', () => {
  assert.equal(validateIncidentCsv('').errors[0].reason, 'CSV contains no incident records.');
  assert.match(
    validateIncidentCsv('Report ID,Severity\nRPT-1,high').errors[0].reason,
    /Missing columns/
  );

  const csv = [
    '\uFEFFReport ID,Incident Type,Severity,Status,Timestamp',
    'RPT-1,scam_call,high,new,2026-12-01T10:00:00Z',
    'RPT-1,scam_call,high,new,2026-12-01T11:00:00Z',
    'RPT-EXISTING,phishing,low,triaged,2026-12-01T12:00:00Z',
    ',scam_call,urgent,unknown,bad-date',
  ].join('\n');

  const res = validateIncidentCsv(csv, ['RPT-EXISTING']);
  assert.equal(res.validRows.length, 1);
  assert.equal(res.validRows[0].report_id, 'RPT-1');
  assert.equal(res.errors.length, 3);
  assert.match(res.errors[0].reason, /Duplicate report ID/);
  assert.match(res.errors[1].reason, /Duplicate report ID/);
  assert.match(res.errors[2].reason, /Report ID is required.*Invalid severity.*Invalid status.*Invalid timestamp/);
}); 
