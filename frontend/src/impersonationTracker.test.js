import test from 'node:test';
import assert from 'node:assert/strict';

import {
  analyzeSocialProfile,
  formatImpersonationReportText,
  identifyPlatformFromUrl,
} from './cyberFeatures/fakeSocialProfileInspector.js';

test('identifyPlatformFromUrl recognizes major platforms and rejects unsafe schemes', () => {
  assert.equal(identifyPlatformFromUrl('https://instagram.com/user').platform, 'instagram');
  assert.equal(identifyPlatformFromUrl('https://linkedin.com/in/user').platform, 'linkedin');
  assert.equal(identifyPlatformFromUrl('https://x.com/user').platform, 'x');
  assert.equal(identifyPlatformFromUrl('https://youtube.com/@user').platform, 'youtube');
  assert.equal(identifyPlatformFromUrl('javascript:alert(1)').valid, false);
});

test('analyzeSocialProfile remains backward compatible', () => {
  const res = analyzeSocialProfile({
    username: 'FreeCash_Winner',
    bio: 'Claim free cash prize!',
    followers: 10,
    verified: false,
    profilePhoto: false,
  });
  assert.ok(res.risk_score >= 40);
});

test('formatImpersonationReportText builds readable summary', () => {
  const text = formatImpersonationReportText({
    case_id: 'impcase-1',
    title: 'Fake IG Account',
    status: 'under_investigation',
    overall_risk_level: 'High',
    overall_risk_score: 70,
    platforms_involved: ['instagram'],
    evidence_references: [],
    recommendations: ['Report via platform form.'],
    disclaimer: 'Indicators only.',
  });
  assert.match(text, /impcase-1/);
  assert.match(text, /instagram/);
});
