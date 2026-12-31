const ACTIVE = 'active';

export function calculateJurisdictionCoverage({
  jurisdictions = [],
  serviceAreas = [],
} = {}) {
  const activeJurisdictions = jurisdictions.filter(
    (jurisdiction) => jurisdiction.status === ACTIVE
  );

  const jurisdictionMap = new Map(
    jurisdictions.map((jurisdiction) => [jurisdiction.id, jurisdiction])
  );

  const regionClaims = new Map();

  activeJurisdictions.forEach((jurisdiction) => {
    (jurisdiction.region_scope || []).forEach((region) => {
      if (!regionClaims.has(region)) regionClaims.set(region, new Set());
      regionClaims.get(region).add(jurisdiction.id);
    });
  });

  const rows = serviceAreas.map((area) => {
    const jurisdiction = jurisdictionMap.get(area.jurisdiction_id);
    const assigned = Boolean(jurisdiction);
    const active = jurisdiction?.status === ACTIVE;
    const regionInScope = Boolean(
      jurisdiction?.region_scope?.includes(area.region)
    );

    return {
      ...area,
      jurisdiction_name: jurisdiction?.name || 'Unassigned',
      jurisdiction_status: jurisdiction?.status || 'missing',
      covered: assigned && active && regionInScope,
      coverage_status: !assigned
        ? 'unassigned'
        : !active
          ? 'inactive jurisdiction'
          : !regionInScope
            ? 'region outside jurisdiction scope'
            : 'covered',
    };
  });

  const serviceAreaRegions = new Map();

  rows.filter((row) => row.status === ACTIVE).forEach((row) => {
    if (!serviceAreaRegions.has(row.region)) {
      serviceAreaRegions.set(row.region, []);
    }
    serviceAreaRegions.get(row.region).push(row);
  });

  const overlappingRegions = new Set();

  regionClaims.forEach((claims, region) => {
    if (claims.size > 1) overlappingRegions.add(region);
  });

  serviceAreaRegions.forEach((areas, region) => {
    const assignedJurisdictions = new Set(
      areas.map((area) => area.jurisdiction_id).filter(Boolean)
    );
    if (assignedJurisdictions.size > 1) overlappingRegions.add(region);
  });

  const uncoveredAreas = rows.filter((row) => !row.covered);

  const overlaps = [...overlappingRegions].map((region) => ({
    region,
    jurisdictions: [...(regionClaims.get(region) || [])],
    serviceAreas: (serviceAreaRegions.get(region) || []).map((area) => area.id),
  }));

  const regions = [...new Set([
    ...rows.map((row) => row.region).filter(Boolean),
    ...regionClaims.keys(),
  ])].sort();

  const regionSummaries = regions.map((region) => {
    const regionRows = rows.filter((row) => row.region === region);
    return {
      region,
      total: regionRows.length,
      covered: regionRows.filter((row) => row.covered).length,
      uncovered: regionRows.filter((row) => !row.covered).length,
      overlapping: overlappingRegions.has(region),
    };
  });

  return {
    jurisdictions,
    rows,
    uncoveredAreas,
    overlaps,
    regionSummaries,
    totalAreas: rows.length,
    coveredCount: rows.filter((row) => row.covered).length,
    uncoveredCount: uncoveredAreas.length,
    overlapCount: overlaps.length,
  };
}

export function jurisdictionCoverageToCsv(report) {
  const headers = [
    'Service Area ID',
    'Service Area Name',
    'Region',
    'Jurisdiction ID',
    'Jurisdiction Name',
    'Jurisdiction Status',
    'Coverage Status',
    'Covered',
  ];

  const escape = (value) =>
    `"${String(value ?? '').replace(/"/g, '""')}"`;

  const records = (report.rows || []).map((row) => [
    row.id,
    row.name,
    row.region,
    row.jurisdiction_id,
    row.jurisdiction_name,
    row.jurisdiction_status,
    row.coverage_status,
    row.covered ? 'Yes' : 'No',
  ]);

  return [headers, ...records].map((record) => record.map(escape).join(',')).join('\r\n');
}
