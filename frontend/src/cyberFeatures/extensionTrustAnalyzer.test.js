import test from 'node:test';
import assert from 'node:assert/strict';

import { analyzeExtensionTrust, scoreManifestPermissions } from './extensionTrustAnalyzer.js';

test('scoreManifestPermissions weights dangerous permissions and combinations', () => {
  const result = scoreManifestPermissions(['clipboardRead', 'webRequestBlocking'], ['<all_urls>']);
  assert.ok(result.permissionScore >= 90);
  assert.equal(result.deductions.length, 3);
  assert.ok(result.combinationFlags.some((c) => c.id === 'all_hosts_plus_clipboard_read'));
  assert.ok(result.combinationFlags.some((c) => c.id === 'all_hosts_plus_blocking_webrequest'));
});

test('analyzeExtensionTrust flags suspicious scripts and recommends blocking over-privileged extension', () => {
  const res = analyzeExtensionTrust({
    name: 'Free Coupon Helper',
    permissions: ['clipboardRead', '<all_urls>'],
    scriptSnippets: ["const c = document.cookie; eval(atob('MQ=='));"],
    verified: false,
    rating: 2.5,
  });
  assert.equal(res.risk_band, 'critical');
  assert.equal(res.block_recommended, true);
  assert.ok(res.script_findings.length >= 2);
  assert.ok(res.deductions.length >= 2);
});

test('analyzeExtensionTrust keeps benign verified extension low risk', () => {
  const res = analyzeExtensionTrust({
    name: 'Pomodoro Clock',
    permissions: ['storage'],
    verified: true,
    rating: 4.8,
  });
  assert.equal(res.risk_band, 'low');
  assert.equal(res.block_recommended, false);
});
