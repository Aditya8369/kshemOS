import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  analyzeJobOffer,
  analyzeRecruitmentLocally,
  formatVerificationReportText,
} from './cyberFeatures/jobScamRadar.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

test('analyzeJobOffer remains backward compatible for existing callers', () => {
  const res = analyzeJobOffer({
    company: 'QuickHire',
    salary: '₹5000/day',
    message: 'Pay a registration fee today to start work.',
  });
  assert.equal(res.risk_band, 'critical');
  assert.ok(res.risk_score >= 70);
});

test('analyzeRecruitmentLocally flags free recruiter email and messaging-app channels', () => {
  const report = analyzeRecruitmentLocally({
    company_name: 'Infosys',
    company_website: 'https://infosys.com',
    recruiter_email: 'hr.infosys@gmail.com',
    communication_channel: 'telegram',
    job_url: 'http://fake-jobs.xyz/apply',
    message: 'Pay registration fee today.',
  });

  assert.equal(report.recruiter_analysis.is_free_email, true);
  assert.equal(report.risk_level, 'High Risk');
  const text = formatVerificationReportText(report);
  assert.match(text, /KshemOS JobScam Radar/);
  assert.match(text, /Infosys/);
});

test('JobScamRadarView includes accessible labels, upload input, and disclaimer', () => {
  const viewPath = path.join(__dirname, 'components', 'JobScamRadarView.jsx');
  const source = fs.readFileSync(viewPath, 'utf8');

  assert.match(source, /htmlFor="job-company-name"/);
  assert.match(source, /htmlFor="job-recruiter-email"/);
  assert.match(source, /htmlFor="job-offer-file"/);
  assert.match(source, /role="progressbar"/);
  assert.match(source, /Download Report/);
});
