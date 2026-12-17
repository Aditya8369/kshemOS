import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  getOfficerToken,
  promptForOfficerToken,
  clearOfficerToken,
  officerAuthHeaders,
  OFFICER_API_TOKEN_KEY,
} from './officerAuth.js';

const here = dirname(fileURLToPath(import.meta.url));

function installWindow({ promptValue = null } = {}) {
  const store = new Map();
  const sessionStorage = {
    getItem: (k) => store.get(k) ?? null,
    setItem: (k, v) => store.set(k, String(v)),
    removeItem: (k) => store.delete(k),
  };
  globalThis.window = {
    sessionStorage,
    prompt: () => promptValue,
  };
  globalThis.sessionStorage = sessionStorage;
  return store;
}

function cleanupWindow() {
  delete globalThis.window;
  delete globalThis.sessionStorage;
}

test('getOfficerToken reads the shared session key without prompting', () => {
  const store = installWindow({ promptValue: 'prompted-token' });
  try {
    store.set(OFFICER_API_TOKEN_KEY, 'stored-token');
    assert.equal(getOfficerToken(), 'stored-token');
    assert.deepEqual(officerAuthHeaders(), { Authorization: 'Bearer stored-token' });
  } finally {
    cleanupWindow();
  }
});

test('promptForOfficerToken prompts once, caches, and dedupes repeat calls', () => {
  let prompts = 0;
  const store = installWindow({});
  globalThis.window.prompt = () => {
    prompts += 1;
    return 'prompted-token';
  };
  try {
    assert.equal(promptForOfficerToken(), 'prompted-token');
    assert.equal(promptForOfficerToken(), 'prompted-token');
    assert.equal(prompts, 1);
    assert.equal(store.get(OFFICER_API_TOKEN_KEY), 'prompted-token');
  } finally {
    cleanupWindow();
  }
});

test('clearOfficerToken removes the key and re-enables prompting', () => {
  const store = installWindow({});
  store.set(OFFICER_API_TOKEN_KEY, 'stale-token');
  let prompts = 0;
  globalThis.window.prompt = () => {
    prompts += 1;
    return 'fresh-token';
  };
  try {
    clearOfficerToken();
    assert.equal(store.has(OFFICER_API_TOKEN_KEY), false);
    assert.equal(promptForOfficerToken(), 'fresh-token');
    assert.equal(prompts, 1);
  } finally {
    cleanupWindow();
  }
});

test('all gated stores route through the shared officer-auth helper', () => {
  const gated = [
    'evidenceStore.js',
    'incidentNotificationStore.js',
    'dpdpSanitizationStore.js',
    'syncQueue.js',
    'advisorySubscriptionStore.js',
    'incidentStore.js',
  ];
  for (const file of gated) {
    const source = readFileSync(join(here, file), 'utf8');
    assert.match(
      source,
      /from\s+['"]\.\/officerAuth\.js['"]/,
      `${file} must import the shared helper`,
    );
    assert.doesNotMatch(
      source,
      /'kshemos\.officer-api-token'/,
      `${file} must not hardcode the token key`,
    );
  }
});
