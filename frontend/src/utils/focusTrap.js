/**
 * Lightweight, framework-agnostic focus-trap and keyboard-navigation utilities
 * for Officer Command Center dialogs, drawers, and interactive lists.
 */

const FOCUSABLE_TAGS = new Set(['A', 'BUTTON', 'INPUT', 'SELECT', 'TEXTAREA']);

export function isElementFocusable(el) {
  if (!el || el.disabled) return false;
  if (typeof el.getAttribute === 'function') {
    if (el.getAttribute('aria-hidden') === 'true') return false;
    if (el.getAttribute('hidden') !== null && el.getAttribute('hidden') !== undefined) return false;
    const tabIdx = el.getAttribute('tabindex');
    if (tabIdx === '-1') return false;
    if (tabIdx !== null && tabIdx !== undefined) return true;
  }
  if (typeof el.tabIndex === 'number' && el.tabIndex < 0) return false;
  return FOCUSABLE_TAGS.has(String(el.tagName || '').toUpperCase()) || el.tabIndex >= 0;
}

export function getFocusableElements(container) {
  if (!container || typeof container.querySelectorAll !== 'function') return [];
  const candidates = Array.from(
    container.querySelectorAll('a[href], button, input, select, textarea, [tabindex]')
  );
  return candidates.filter(isElementFocusable);
}

export function createFocusTrap({
  container,
  initialFocus = null,
  fallbackFocus = null,
  onEscape = null,
} = {}) {
  let active = false;
  let previousTrigger = null;

  function activate(triggerElement = null, doc = globalThis.document) {
    active = true;
    previousTrigger = triggerElement ?? doc?.activeElement ?? null;
    const focusables = getFocusableElements(container);
    const target =
      (initialFocus && isElementFocusable(initialFocus) ? initialFocus : null) ??
      focusables[0] ??
      container;
    if (target && typeof target.focus === 'function') {
      target.focus();
    }
  }

  function handleKeyDown(event, doc = globalThis.document) {
    if (!active || !event) return false;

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
    active = false;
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
    previousTrigger = null;
  }

  return {
    activate,
    deactivate,
    handleKeyDown,
    isActive: () => active,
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
