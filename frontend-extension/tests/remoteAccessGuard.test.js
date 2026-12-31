import test from 'node:test';
import assert from 'node:assert/strict';
import {
  correlateDownloadWithActiveTabs,
  inspectDownloadRisk,
  isRemoteToolDownload,
  isSensitiveBankingTab,
} from '../src/background/remoteAccessGuard.js';

test('detects remote-access tool downloads and installers', () => {
  assert.equal(isRemoteToolDownload('https://download.anydesk.com/AnyDesk.exe'), true);
  assert.equal(isRemoteToolDownload('TeamViewer_Setup.exe'), true);
  assert.equal(isRemoteToolDownload('https://remotedesktop.google.com/access'), true);
  assert.equal(isRemoteToolDownload('invoice.pdf'), false);
});

test('matches exact banking hostnames and subdomains only', () => {
  assert.equal(isSensitiveBankingTab('https://retail.onlinesbi.sbi/retail/login.htm'), true);
  assert.equal(isSensitiveBankingTab('https://hdfcbank.com/'), true);
  assert.equal(isSensitiveBankingTab('https://evil.example/?redirect=sbi.co.in'), false);
  assert.equal(isSensitiveBankingTab('not-a-url'), false);
});

test('inspectDownloadRisk decodes obfuscated filenames and classifies installers', () => {
  const encoded = inspectDownloadRisk('https://example.invalid/Any%20Desk_Setup.exe');
  assert.equal(encoded.suspicious, true);
  assert.equal(encoded.tool, 'anydesk');
  assert.equal(encoded.extension, '.exe');
  assert.equal(encoded.isInstaller, true);
  assert.equal(encoded.severity, 'high');
  assert.ok(encoded.reasons.includes('url_encoded_filename'));

  const article = inspectDownloadRisk('https://docs.example/how-to-uninstall-anydesk', {
    requireInstaller: true,
  });
  assert.equal(article.suspicious, false);
  assert.equal(article.severity, 'none');
});

test('correlateDownloadWithActiveTabs escalates risk alongside active banking tabs', () => {
  const info = inspectDownloadRisk('RustDesk.msi');
  const correlated = correlateDownloadWithActiveTabs(info, [
    'https://news.example/',
    'https://retail.onlinesbi.sbi/login',
  ]);
  assert.equal(correlated.hasActiveBankingTab, true);
  assert.equal(correlated.severity, 'critical');
  assert.ok(correlated.reasons.includes('active_banking_tab_correlation'));
});
