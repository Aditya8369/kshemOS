import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import {
  loadBookmarks,
  saveBookmarks,
  toggleBookmark,
  filterBookmarkedItems,
} from './safetyBookmarks.js';

function createMemoryStorage() {
  const store = new Map();
  return {
    getItem: (key) => (store.has(key) ? store.get(key) : null),
    setItem: (key, value) => store.set(key, String(value)),
  };
}

describe('safetyBookmarks', () => {
  it('toggles bookmark ids on and off without duplicates', () => {
    assert.deepEqual(toggleBookmark([], 'tip-1'), ['tip-1']);
    assert.deepEqual(toggleBookmark(['tip-1', 'tip-2'], 'tip-1'), ['tip-2']);
    assert.deepEqual(toggleBookmark(['tip-1', 'tip-1'], 'tip-2'), ['tip-1', 'tip-2']);
    assert.deepEqual(toggleBookmark(['tip-1'], ''), ['tip-1']);
  });

  it('persists and loads bookmarks safely', () => {
    const storage = createMemoryStorage();
    assert.equal(saveBookmarks('test-key', ['a', 'b', 'a'], storage), true);
    assert.deepEqual(loadBookmarks('test-key', storage), ['a', 'b']);
  });

  it('recovers gracefully from corrupt JSON or unavailable storage', () => {
    const corrupt = { getItem: () => '{bad json', setItem: () => { throw new Error('quota'); } };
    assert.deepEqual(loadBookmarks('test-key', corrupt), []);
    assert.equal(saveBookmarks('test-key', ['a'], corrupt), false);
    assert.deepEqual(loadBookmarks('test-key', null), []);
    assert.equal(saveBookmarks('test-key', ['a'], null), false);
  });

  it('filters items to only bookmarked ids', () => {
    const items = [{ id: 'x' }, { id: 'y' }, { id: 'z' }];
    assert.deepEqual(filterBookmarkedItems(items, ['z', 'x']), [{ id: 'x' }, { id: 'z' }]);
    assert.deepEqual(filterBookmarkedItems(items, []), []);
  });
});
