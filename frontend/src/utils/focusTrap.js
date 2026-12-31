/**
 * Lightweight, framework-agnostic focus-trap and keyboard-navigation utilities
 * for Officer Command Center dialogs, drawers, and interactive lists.
 */

const FOCUSABLE_TAGS = new Set(['A', 'BUTTON', 'INPUT', 'SELECT', 'TEXTAREA']);
const FOCUSABLE_SELECTOR =
  'a[href], button, input, select, textarea, [contenteditable]:not([contenteditable="false"]), [tabindex]';

const activeTrapStack = [];

function hasHiddenOrInertAttribute(node) {
  if (!node) return false;
  if (node.inert === true || node.hidden === true) return true;
  if (typeof node.getAttribute === 'function') {
    if (node.getAttribute('aria-hidden') === 'true') return true;
    const hiddenAttr = node.getAttribute('hidden');
    if (hiddenAttr !== null && hiddenAttr !== undefined) return true;
    const inertAttr = node.getAttribute('inert');
    if (inertAttr !== null && inertAttr !== undefined) return true;
  }
  return false;
}

function hasInertOrHiddenAncestor(el) {
  let current = el?.parentElement ?? el?.parentNode ?? null;
  while (current) {
    if (hasHiddenOrInertAttribute(current)) {
      return true;
    }
    current = current.parentElement ?? current.parentNode ?? null;
  }
  return false;
}

function isEditableElement(el) {
  if (!el) return false;
  if (el.isContentEditable === true) return true;
  if (typeof el.getAttribute === 'function') {
    const val = el.getAttribute('contenteditable');
    if (val !== null && val !== undefined) {
      const normalized = String(val).toLowerCase();
      return normalized === '' || normalized === 'true' || normalized === 'plaintext-only';
    }
  }
  return false;
}

export function getActiveTrapStackSize() {
  return activeTrapStack.length;
}

export function isElementFocusable(el) {
  if (!el || el.disabled) return false;
  if (hasHiddenOrInertAttribute(el)) return false;
  if (hasInertOrHiddenAncestor(el)) return false;
  if (typeof el.getAttribute === 'function') {
    const tabIdx = el.getAttribute('tabindex');
    if (tabIdx === '-1') return false;
    if (tabIdx !== null && tabIdx !== undefined) return true;
  }
  if (typeof el.tabIndex === 'number' && el.tabIndex < 0) return false;
  if (isEditableElement(el)) return true;
  return FOCUSABLE_TAGS.has(String(el.tagName || '').toUpperCase()) || el.tabIndex >= 0;
}

export function getFocusableElements(container) {
  if (!container || typeof container.querySelectorAll !== 'function') return [];
  const candidates = Array.from(container.querySelectorAll(FOCUSABLE_SELECTOR));
  return candidates.filter(isElementFocusable);
}

export function createFocusTrap({
  container,
  initialFocus = null,
  fallbackFocus = null,
  onEscape = null,
  observeMutations = false,
} = {}) {
  let active = false;
  let previousTrigger = null;
  let observer = null;
  let activeDoc = null;

  const trapToken = {};

  function isTopTrap() {
    return activeTrapStack.length > 0 && activeTrapStack[activeTrapStack.length - 1] === trapToken;
  }

  function removeFromStack() {
    const idx = activeTrapStack.indexOf(trapToken);
    if (idx !== -1) {
      activeTrapStack.splice(idx, 1);
    }
  }

  function disconnectObserver() {
    if (observer && typeof observer.disconnect === 'function') {
      observer.disconnect();
    }
    observer = null;
  }

  function recoverFocus(doc = activeDoc ?? globalThis.document) {
    if (!active || !isTopTrap()) return false;
    const focusables = getFocusableElements(container);
    const current = doc?.activeElement ?? null;

    if (
      current &&
      current.isConnected !== false &&
      isElementFocusable(current) &&
      focusables.includes(current)
    ) {
      return false;
    }

    const target = focusables[0] ?? (fallbackFocus && isElementFocusable(fallbackFocus) ? fallbackFocus : null) ?? container;
    if (target && typeof target.focus === 'function') {
      target.focus();
      return true;
    }
    return false;
  }

  function attachObserver() {
    disconnectObserver();
    if (
      !observeMutations ||
      typeof globalThis.MutationObserver !== 'function' ||
      !container ||
      typeof container.nodeType !== 'number'
    ) {
      return;
    }
    observer = new globalThis.MutationObserver(() => {
      recoverFocus();
    });
    observer.observe(container, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ['disabled', 'hidden', 'inert', 'aria-hidden', 'tabindex'],
    });
  }

  function activate(triggerElement = null, doc = globalThis.document) {
    active = true;
    activeDoc = doc;
    previousTrigger = triggerElement ?? doc?.activeElement ?? null;

    removeFromStack();
    activeTrapStack.push(trapToken);

    const focusables = getFocusableElements(container);
    const target =
      (initialFocus && isElementFocusable(initialFocus) ? initialFocus : null) ??
      focusables[0] ??
      container;
    if (target && typeof target.focus === 'function') {
      target.focus();
    }
    attachObserver();
  }

  function handleKeyDown(event, doc = activeDoc ?? globalThis.document) {
    if (!active || !isTopTrap() || !event) return false;

    if (event.key === 'Escape') {
      if (typeof event.preventDefault === 'function') event.preventDefault();
      if (typeof onEscape === 'function') onEscape(event);
      return true;
    }

    if (event.key !== 'Tab') return false;

    const focusables = getFocusableElements(container);
    if (focusables.length === 0) {
      if (typeof event.preventDefault === 'function') event.preventDefault();
      return true;
    }

    const first = focusables[0];
    const last = focusables[focusables.length - 1];
    const current = doc?.activeElement ?? null;

    if (event.shiftKey) {
      if (current === first || !focusables.includes(current)) {
        if (typeof event.preventDefault === 'function') event.preventDefault();
        last.focus();
        return true;
      }
    } else if (current === last || !focusables.includes(current)) {
      if (typeof event.preventDefault === 'function') event.preventDefault();
      first.focus();
      return true;
    }

    return false;
  }

  function deactivate() {
    if (!active) return;
    const wasTop = isTopTrap();
    active = false;
    disconnectObserver();
    removeFromStack();

    if (wasTop) {
      const canRestore =
        previousTrigger &&
        previousTrigger.isConnected !== false &&
        isElementFocusable(previousTrigger) &&
        typeof previousTrigger.focus === 'function';

      if (canRestore) {
        previousTrigger.focus();
      } else if (fallbackFocus && typeof fallbackFocus.focus === 'function') {
        fallbackFocus.focus();
      }
    }
    previousTrigger = null;
    activeDoc = null;
  }

  return {
    activate,
    deactivate,
    handleKeyDown,
    recoverFocus,
    isActive: () => active,
    isTop: isTopTrap,
  };
}

export function handleRovingKeyDown(
  event,
  items,
  currentIndex,
  { orientation = 'vertical', loop = true, onSelect = null } = {}
) {
  if (!event || !Array.isArray(items) || items.length === 0) return currentIndex;

  const prevKey = orientation === 'horizontal' ? 'ArrowLeft' : 'ArrowUp';
  const nextKey = orientation === 'horizontal' ? 'ArrowRight' : 'ArrowDown';

  let nextIndex = currentIndex;
  if (event.key === nextKey) {
    nextIndex = currentIndex + 1 >= items.length ? (loop ? 0 : items.length - 1) : currentIndex + 1;
  } else if (event.key === prevKey) {
    nextIndex = currentIndex - 1 < 0 ? (loop ? items.length - 1 : 0) : currentIndex - 1;
  } else if (event.key === 'Home') {
    nextIndex = 0;
  } else if (event.key === 'End') {
    nextIndex = items.length - 1;
  } else if (event.key === 'Enter' || event.key === ' ') {
    if (typeof event.preventDefault === 'function') event.preventDefault();
    if (typeof onSelect === 'function') onSelect(items[currentIndex], currentIndex);
    return currentIndex;
  } else {
    return currentIndex;
  }

  if (typeof event.preventDefault === 'function') event.preventDefault();
  const target = items[nextIndex];
  if (target && typeof target.focus === 'function') {
    target.focus();
  }
  return nextIndex;
}
