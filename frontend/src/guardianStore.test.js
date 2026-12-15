import test from 'node:test';
import assert from 'node:assert/strict';

import {
  exchangeCitizenToken,
  getGuardianToken,
  refreshSosAlert,
  setGuardianToken,
} from './guardianStore.js';

function installStorage() {
  const session = new Map();
  const local = new Map();
  globalThis.sessionStorage = {
    getItem: (k) => session.get(k) ?? null,
    setItem: (k, v) => session.set(k, String(v)),
    removeItem: (k) => session.delete(k),
  };
  globalThis.localStorage = {
    getItem: (k) => local.get(k) ?? null,
    setItem: (k, v) => local.set(k, String(v)),
    removeItem: (k) => local.delete(k),
  };
  return { session, local };
}

test('refreshSosAlert without a token fails clearly without calling the API', async () => {
  installStorage();
  setGuardianToken('');
  let called = false;
  globalThis.fetch = async () => {
    called = true;
    return { ok: true, json: async () => ({}) };
  };
  await assert.rejects(() => refreshSosAlert('SOS-1'), /token/i);
  assert.equal(called, false);
});

test('exchangeCitizenToken mints and stores a citizen JWT from the presented credential', async () => {
  installStorage();
  let captured;
  globalThis.fetch = async (url, options) => {
    captured = { url, options };
    return {
      ok: true,
      status: 200,
      json: async () => ({ access_token: 'citizen-jwt-123', token_type: 'bearer' }),
    };
  };

  const token = await exchangeCitizenToken('supervisor-credential');
  assert.equal(token, 'citizen-jwt-123');
  assert.equal(getGuardianToken(), 'citizen-jwt-123');
  assert.match(captured.url, /\/api\/auth\/token$/);
  assert.equal(captured.options.headers.Authorization, 'Bearer supervisor-credential');
  assert.deepEqual(JSON.parse(captured.options.body), {
    subject: 'citizen-guardian',
    role: 'citizen',
  });
});

test('backend SOS requests never send an empty Bearer header', async () => {
  installStorage();
  setGuardianToken('citizen-jwt-123');
  let captured;
  globalThis.fetch = async (url, options) => {
    captured = { url, options };
    return { ok: true, status: 200, json: async () => ({ alert_id: 'SOS-1' }) };
  };

  await refreshSosAlert('SOS-1');
  assert.equal(captured.options.headers.Authorization, 'Bearer citizen-jwt-123');
});
