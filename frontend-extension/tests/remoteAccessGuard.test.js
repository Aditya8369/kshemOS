import test from 'node:test';
import assert from 'node:assert/strict';
import { isRemoteToolDownload, isSensitiveBankingTab } from '../src/background/remoteAccessGuard.js';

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
