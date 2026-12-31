import test from 'node:test';
import assert from 'node:assert/strict';

import {
  calculateJurisdictionCoverage,
  jurisdictionCoverageToCsv,
} from './jurisdictionCoverageReport.js';

const jurisdictions = [
  { id: 'J1', name: 'North Authority', status: 'active', region_scope: ['North'] },
  { id: 'J2', name: 'South Authority', status: 'active', region_scope: ['South'] },
];

const areas = [
  { id: 'A1', name: 'North Desk', region: 'North', jurisdiction_id: 'J1', status: 'active' },
  { id: 'A2', name: 'Unassigned Desk', region: 'East', jurisdiction_id: null, status: 'active' },
  { id: 'A3', name: 'Wrong Scope Desk', region: 'West', jurisdiction_id: 'J1', status: 'active' },
];

test('calculates covered and uncovered service areas', () => {
  const report = calculateJurisdictionCoverage({ jurisdictions, serviceAreas: areas });

  assert.equal(report.totalAreas, 3);
  assert.equal(report.coveredCount, 1);
  assert.equal(report.uncoveredCount, 2);
  assert.equal(report.uncoveredAreas.length, 2);
});

test('detects overlapping jurisdiction region scopes', () => {
  const overlapping = [
    ...jurisdictions,
    { id: 'J3', name: 'Regional Authority', status: 'active', region_scope: ['North'] },
  ];

  const report = calculateJurisdictionCoverage({
    jurisdictions: overlapping,
    serviceAreas: areas,
  });

  assert.ok(report.overlaps.some((item) => item.region === 'North'));
});

test('detects service areas assigned to different jurisdictions in the same region', () => {
  const sameRegion = [
    { id: 'A1', region: 'North', jurisdiction_id: 'J1', status: 'active' },
    { id: 'A2', region: 'North', jurisdiction_id: 'J3', status: 'active' },
  ];

  const report = calculateJurisdictionCoverage({
    jurisdictions: [
      ...jurisdictions,
      { id: 'J3', name: 'Another Authority', status: 'active', region_scope: ['North'] },
    ],
    serviceAreas: sameRegion,
  });

  assert.ok(report.overlaps.some((item) => item.region === 'North'));
});

test('does not count inactive jurisdictions as coverage', () => {
  const report = calculateJurisdictionCoverage({
    jurisdictions: [
      { id: 'J1', status: 'inactive', region_scope: ['North'] },
    ],
    serviceAreas: [
      { id: 'A1', region: 'North', jurisdiction_id: 'J1', status: 'active' },
    ],
  });

  assert.equal(report.coveredCount, 0);
  assert.equal(report.uncoveredCount, 1);
});

test('exports filtered report rows as correctly escaped CSV', () => {
  const report = calculateJurisdictionCoverage({
    jurisdictions,
    serviceAreas: [
      { id: 'A1', name: 'North, Desk', region: 'North', jurisdiction_id: 'J1', status: 'active' },
    ],
  });

  const csv = jurisdictionCoverageToCsv(report);

  assert.ok(csv.includes('"Service Area ID"'));
  assert.ok(csv.includes('"North, Desk"'));
  assert.ok(csv.includes('"covered"'));
});
