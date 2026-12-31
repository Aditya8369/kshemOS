export const SAFETY_TIPS_BOOKMARKS_KEY = 'kshemos.safety-tips-bookmarks.v1';
export const SCAM_EXAMPLES_BOOKMARKS_KEY = 'kshemos.scam-examples-bookmarks.v1';

function getDefaultStorage() {
  try {
    return typeof window !== 'undefined' ? window.localStorage : null;
  } catch {
    return null;
  }
}

export function loadBookmarks(storageKey, storage = getDefaultStorage()) {
  if (!storage || typeof storage.getItem !== 'function') return [];
  try {
    const raw = storage.getItem(storageKey);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return [...new Set(parsed.map((id) => String(id)).filter(Boolean))];
  } catch {
    return [];
  }
}

export function saveBookmarks(storageKey, ids, storage = getDefaultStorage()) {
  if (!storage || typeof storage.setItem !== 'function') return false;
  try {
    const unique = [...new Set((ids || []).map((id) => String(id)).filter(Boolean))];
    storage.setItem(storageKey, JSON.stringify(unique));
    return true;
  } catch {
    return false;
  }
}

export function toggleBookmark(ids, targetId) {
  const id = String(targetId || '');
  if (!id) return Array.isArray(ids) ? [...ids] : [];
  const list = [...new Set((ids || []).map((item) => String(item)).filter(Boolean))];
  return list.includes(id)
    ? list.filter((item) => item !== id)
    : [...list, id];
}

export function filterBookmarkedItems(items, bookmarkedIds) {
  const saved = new Set((bookmarkedIds || []).map((id) => String(id)));
  return (items || []).filter((item) => saved.has(String(item?.id)));
}
