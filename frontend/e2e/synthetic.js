import { createIncident, defaultStaffing } from '../src/incidentDashboard.js';

export const fixedNow = new Date('2026-01-15T12:00:00.000Z');
export const officerToken = 'synthetic-playwright-officer-token';
export const report = {
  reporter_name: 'Synthetic Citizen',
  language: 'English',
  category: 'scam_call',
  region: 'North Zone',
  description: 'Synthetic report for automated browser compatibility testing.',
};
export const receipt = {
  report_id: 'RPT-E2E-001',
  category: report.category,
  submitted_at: fixedNow.getTime(),
  status: 'received',
  timeline: [{ status: 'received', at: fixedNow.getTime() }],
};
export const scanResult = {
  verdict: 'unknown',
  quality_status: 'acceptable',
  quality_checks: { resolution: true },
  reasons: ['Synthetic image quality fixture'],
  model_version: 'synthetic-e2e',
  analysis_status: 'completed',
};
// An intentionally tiny generated PNG, not an image of real currency.
export const scanImage = {
  name: 'synthetic-note.png',
  mimeType: 'image/png',
  buffer: Buffer.from(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+W9uoAAAAASUVORK5CYII=',
    'base64',
  ),
};
export const incident = createIncident(
  { ...report, description: 'Synthetic incident for browser compatibility.', report_id: receipt.report_id },
  { id: 'INC-E2E-001', severity: 'medium', now: fixedNow.getTime() - 60_000 },
);
export const feed = { incidents: [incident], staffing: defaultStaffing() };
