import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const read = (rel) => readFileSync(join(here, rel), 'utf8');

const ROUTES = [
  { key: 'regional-heatmap', component: 'RegionalHeatmapPanel' },
  { key: 'case-audit', component: 'CaseAuditPage' },
  { key: 'guardian-sos', component: 'GuardianPanicWidget' },
  { key: 'transfer-cooloff', component: 'TransferCoolOffPage' },
  { key: 'shift-handover', component: 'ShiftHandoverBoard' },
  { key: 'bank-freeze-notice', component: 'BankFreezeNoticePage' },
];

test('every shipped view is imported and routed in App.jsx', () => {
  const app = read('App.jsx');
  for (const { key, component } of ROUTES) {
    assert.match(app, new RegExp(component), `${component} must be referenced in App.jsx`);
    assert.match(
      app,
      new RegExp(`activeView === '${key}'`),
      `${key} route branch must exist`,
    );
  }
  const wrappers = read('components/MountedModalPages.jsx');
  for (const modal of ['CaseAuditDrawer', 'TransferCoolOffModal', 'BankFreezeNoticeModal']) {
    assert.match(wrappers, new RegExp(`<${modal}`), `${modal} must be rendered by its wrapper page`);
  }
});


test('every mounted route has Shell nav + navigationMeta entries', () => {
  const shell = read('components/Shell.jsx');
  const meta = read('navigationMeta.js');
  const CITIZEN = ['regional-heatmap', 'guardian-sos', 'transfer-cooloff'];
  const OFFICER = ['case-audit', 'shift-handover', 'bank-freeze-notice'];
  for (const { key } of ROUTES) {
    // Both responsive menus (mobile list + desktop dropdown) must carry each key.
    const occurrences = shell.split(`key: '${key}'`).length - 1;
    assert.equal(occurrences, 2, `${key} must appear exactly twice (mobile + desktop), found ${occurrences}`);
    assert.match(meta, new RegExp(`'${key}':\\s*\\{`), `${key} missing from navigationMeta`);
  }
  void CITIZEN; void OFFICER;
});

test('modal components dismiss via onClose or Escape', () => {
  for (const file of [
    'components/CaseAuditDrawer.jsx',
    'components/TransferCoolOffModal.jsx',
    'components/BankFreezeNoticeModal.jsx',
  ]) {
    const source = read(file);
    assert.match(source, /onClose|Escape/, `${file} must be dismissible`);
  }
});
