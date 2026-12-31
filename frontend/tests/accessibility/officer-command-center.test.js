import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  createFocusTrap,
  getActiveTrapStackSize,
  getFocusableElements,
  handleRovingKeyDown,
  isElementFocusable,
} from '../../src/utils/focusTrap.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_SRC = path.resolve(__dirname, '../../src');

function createMockElement(tagName, attrs = {}) {
  const el = {
    tagName,
    disabled: Boolean(attrs.disabled),
    tabIndex: attrs.tabIndex ?? 0,
    isConnected: attrs.isConnected ?? true,
    _attrs: { ...attrs },
    getAttribute(name) {
      return name in this._attrs ? this._attrs[name] : null;
    },
    focus() {
      if (this._doc) {
        this._doc.activeElement = this;
      }
    },
  };
  return el;
}

function createMockDocument(elements = []) {
  const doc = { activeElement: null };
  for (const el of elements) {
    el._doc = doc;
  }
  return doc;
}

function createMockContainer(elements) {
  return {
    querySelectorAll() {
      return elements;
    },
    focus() {},
  };
}

test('focus trap sets initial focus, wraps Tab/Shift+Tab, and restores focus on Escape', () => {
  const triggerBtn = createMockElement('BUTTON');
  const firstBtn = createMockElement('BUTTON');
  const disabledBtn = createMockElement('BUTTON', { disabled: true });
  const hiddenBtn = createMockElement('BUTTON', { 'aria-hidden': 'true' });
  const lastBtn = createMockElement('BUTTON');
  const doc = createMockDocument([triggerBtn, firstBtn, disabledBtn, hiddenBtn, lastBtn]);

  const container = createMockContainer([firstBtn, disabledBtn, hiddenBtn, lastBtn]);
  let escaped = false;
  const trap = createFocusTrap({
    container,
    onEscape: () => {
      escaped = true;
      trap.deactivate();
    },
  });

  // Excluded disabled/hidden elements
  assert.deepEqual(getFocusableElements(container), [firstBtn, lastBtn]);

  // Activate from trigger
  triggerBtn.focus();
  trap.activate(triggerBtn, doc);
  assert.equal(doc.activeElement, firstBtn);

  // Forward Tab from last wraps to first
  lastBtn.focus();
  let prevented = false;
  trap.handleKeyDown({ key: 'Tab', shiftKey: false, preventDefault: () => { prevented = true; } }, doc);
  assert.equal(prevented, true);
  assert.equal(doc.activeElement, firstBtn);

  // Backward Shift+Tab from first wraps to last
  prevented = false;
  trap.handleKeyDown({ key: 'Tab', shiftKey: true, preventDefault: () => { prevented = true; } }, doc);
  assert.equal(prevented, true);
  assert.equal(doc.activeElement, lastBtn);

  // Escape closes and restores focus to trigger
  trap.handleKeyDown({ key: 'Escape', preventDefault: () => {} }, doc);
  assert.equal(escaped, true);
  assert.equal(trap.isActive(), false);
  assert.equal(doc.activeElement, triggerBtn);
});

test('focus trap falls back when original trigger is disconnected', () => {
  const triggerBtn = createMockElement('BUTTON');
  const fallbackBtn = createMockElement('BUTTON');
  const modalBtn = createMockElement('BUTTON');
  const doc = createMockDocument([triggerBtn, fallbackBtn, modalBtn]);

  const trap = createFocusTrap({
    container: createMockContainer([modalBtn]),
    fallbackFocus: fallbackBtn,
  });

  trap.activate(triggerBtn, doc);
  assert.equal(doc.activeElement, modalBtn);

  triggerBtn.isConnected = false;
  trap.deactivate();
  assert.equal(doc.activeElement, fallbackBtn);
});

test('roving keydown navigates incident list with ArrowDown/ArrowUp/Home/End/Enter', () => {
  const items = [
    createMockElement('BUTTON'),
    createMockElement('BUTTON'),
    createMockElement('BUTTON'),
  ];
  const doc = createMockDocument(items);
  let selected = -1;

  let idx = handleRovingKeyDown({ key: 'ArrowDown', preventDefault: () => {} }, items, 0);
  assert.equal(idx, 1);
  assert.equal(doc.activeElement, items[1]);

  idx = handleRovingKeyDown({ key: 'End', preventDefault: () => {} }, items, idx);
  assert.equal(idx, 2);

  idx = handleRovingKeyDown({ key: 'ArrowDown', preventDefault: () => {} }, items, idx);
  assert.equal(idx, 0);

  handleRovingKeyDown(
    { key: 'Enter', preventDefault: () => {} },
    items,
    idx,
    { onSelect: (_el, i) => { selected = i; } }
  );
  assert.equal(selected, 0);
});

test('Officer Command Center incidentDashboard components expose required ARIA contracts', () => {
  const caseListSrc = fs.readFileSync(
    path.join(FRONTEND_SRC, 'components/incidentDashboard/CaseList.jsx'),
    'utf8'
  );
  assert.match(caseListSrc, /role="region"\s+aria-label="Incident feed filters"/);
  assert.match(caseListSrc, /aria-pressed=\{Boolean\(filters\.escalatingOnly\)\}/);
  assert.match(caseListSrc, /aria-current=\{selectedId === incident\.id\}/);

  const bannerSrc = fs.readFileSync(
    path.join(FRONTEND_SRC, 'components/incidentDashboard/SyncStatusBanner.jsx'),
    'utf8'
  );
  assert.match(bannerSrc, /role="region"/);
  assert.match(bannerSrc, /role="alert"/);
  assert.match(bannerSrc, /role="status"/);
});

test('nested focus traps delegate Escape and Tab exclusively to the topmost trap', () => {
  const triggerBtn = createMockElement('BUTTON');
  const outerBtn = createMockElement('BUTTON');
  const innerBtn = createMockElement('BUTTON');
  const doc = createMockDocument([triggerBtn, outerBtn, innerBtn]);

  let outerEscaped = false;
  let innerEscaped = false;

  const outerTrap = createFocusTrap({
    container: createMockContainer([outerBtn]),
    onEscape: () => {
      outerEscaped = true;
      outerTrap.deactivate();
    },
  });
  const innerTrap = createFocusTrap({
    container: createMockContainer([innerBtn]),
    onEscape: () => {
      innerEscaped = true;
      innerTrap.deactivate();
    },
  });

  triggerBtn.focus();
  outerTrap.activate(triggerBtn, doc);
  assert.equal(getActiveTrapStackSize(), 1);
  assert.equal(outerTrap.isTop(), true);
  assert.equal(doc.activeElement, outerBtn);

  innerTrap.activate(outerBtn, doc);
  assert.equal(getActiveTrapStackSize(), 2);
  assert.equal(outerTrap.isTop(), false);
  assert.equal(innerTrap.isTop(), true);
  assert.equal(doc.activeElement, innerBtn);

  // Outer trap ignores Escape while inner trap is on top
  const outerHandled = outerTrap.handleKeyDown({ key: 'Escape', preventDefault: () => {} }, doc);
  assert.equal(outerHandled, false);
  assert.equal(outerEscaped, false);

  // Inner trap handles Escape and restores focus to outerBtn
  const innerHandled = innerTrap.handleKeyDown({ key: 'Escape', preventDefault: () => {} }, doc);
  assert.equal(innerHandled, true);
  assert.equal(innerEscaped, true);
  assert.equal(getActiveTrapStackSize(), 1);
  assert.equal(outerTrap.isTop(), true);
  assert.equal(doc.activeElement, outerBtn);

  // Outer trap now handles Escape and restores focus to triggerBtn
  outerTrap.handleKeyDown({ key: 'Escape', preventDefault: () => {} }, doc);
  assert.equal(outerEscaped, true);
  assert.equal(getActiveTrapStackSize(), 0);
  assert.equal(doc.activeElement, triggerBtn);
});

test('getFocusableElements excludes inert/hidden ancestors and includes contenteditable', () => {
  const inertAncestor = createMockElement('DIV', { inert: '' });
  const childInInert = createMockElement('BUTTON');
  childInInert.parentElement = inertAncestor;

  const hiddenAncestor = createMockElement('DIV', { hidden: '' });
  const childInHidden = createMockElement('BUTTON');
  childInHidden.parentElement = hiddenAncestor;

  const ariaHiddenAncestor = createMockElement('DIV', { 'aria-hidden': 'true' });
  const childInAriaHidden = createMockElement('INPUT');
  childInAriaHidden.parentElement = ariaHiddenAncestor;

  const editableDiv = createMockElement('DIV', { contenteditable: 'true' });
  const disabledEditableDiv = createMockElement('DIV', { contenteditable: 'false', tabIndex: -1 });
  const normalBtn = createMockElement('BUTTON');

  assert.equal(isElementFocusable(childInInert), false);
  assert.equal(isElementFocusable(childInHidden), false);
  assert.equal(isElementFocusable(childInAriaHidden), false);
  assert.equal(isElementFocusable(editableDiv), true);
  assert.equal(isElementFocusable(disabledEditableDiv), false);

  const container = createMockContainer([
    childInInert,
    childInHidden,
    childInAriaHidden,
    editableDiv,
    disabledEditableDiv,
    normalBtn,
  ]);
  assert.deepEqual(getFocusableElements(container), [editableDiv, normalBtn]);
});

test('recoverFocus moves focus to remaining element when active element is disabled or removed', () => {
  const firstBtn = createMockElement('BUTTON');
  const secondBtn = createMockElement('BUTTON');
  const doc = createMockDocument([firstBtn, secondBtn]);

  const trap = createFocusTrap({
    container: createMockContainer([firstBtn, secondBtn]),
  });

  trap.activate(null, doc);
  assert.equal(doc.activeElement, firstBtn);

  // Active element is still valid — no recovery needed
  assert.equal(trap.recoverFocus(doc), false);

  // Disable active element and recover focus
  firstBtn.disabled = true;
  assert.equal(trap.recoverFocus(doc), true);
  assert.equal(doc.activeElement, secondBtn);

  // Disconnect active element — no focusables remain
  secondBtn.isConnected = false;
  trap.deactivate();
});
