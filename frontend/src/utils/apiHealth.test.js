import test from 'node:test';
import assert from 'node:assert/strict';
import { checkApiHealth } from './apiHealth.js';

test('returns true when API reports healthy', async () => {
  const result = await checkApiHealth('http://localhost:8000', async () => ({
    ok: true,
    json: async () => ({ status: 'ok' }),
  }));

  assert.equal(result, true);
});

test('returns false when API responds unsuccessfully', async () => {
  const result = await checkApiHealth('http://localhost:8000', async () => ({
    ok: false,
  }));

  assert.equal(result, false);
});

test('returns false when API connection fails', async () => {
  const result = await checkApiHealth('http://localhost:8000', async () => {
    throw new Error('Connection failed');
  });

  assert.equal(result, false);
});

test('returns false when API payload is unhealthy', async () => {
  const result = await checkApiHealth('http://localhost:8000', async () => ({
    ok: true,
    json: async () => ({ status: 'error' }),
  }));

  assert.equal(result, false);
});
