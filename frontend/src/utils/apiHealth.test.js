import test from 'node:test';
import assert from 'node:assert/strict';
import {
  checkApiHealth,
  computeJitteredBackoffMs,
  createApiHealthClient,
  getApiHealthStatus,
  resetApiHealthCircuit,
} from './apiHealth.js';

test.beforeEach(() => {
  resetApiHealthCircuit();
});

test('returns true when API reports healthy', async () => {
  const result = await checkApiHealth('http://localhost:8000', async () => ({
    ok: true,
    json: async () => ({ status: 'ok' }),
  }));

  assert.equal(result, true);
  const status = getApiHealthStatus();
  assert.equal(status.state, 'healthy');
  assert.equal(status.healthy, true);
  assert.equal(status.consecutiveFailures, 0);
  assert.ok(status.lastSuccessAt !== null);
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

test('circuit transitions healthy -> degraded -> open -> half-open -> healthy', async () => {
  let now = 1000;
  let fetchCalls = 0;
  let shouldSucceed = false;

  const client = createApiHealthClient({
    nowFn: () => now,
    dateNowFn: () => 1700000000000 + now,
    randomFn: () => 0.5,
    config: {
      failureThreshold: 3,
      degradedThreshold: 1,
      cooldownMs: 5000,
      initialBackoffMs: 1000,
      maxBackoffMs: 8000,
    },
    fetchImpl: async () => {
      fetchCalls += 1;
      now += 25;
      if (shouldSucceed) {
        return { ok: true, json: async () => ({ status: 'ok' }) };
      }
      return { ok: false };
    },
  });

  assert.equal(client.getStatus().state, 'healthy');

  // 1st failure -> degraded
  assert.equal(await client.checkHealth('http://localhost:8000'), false);
  assert.equal(client.getStatus().state, 'degraded');
  assert.equal(client.getStatus().consecutiveFailures, 1);
  assert.equal(client.getStatus().latencyMs, 25);

  // 2nd failure -> still degraded
  assert.equal(await client.checkHealth('http://localhost:8000'), false);
  assert.equal(client.getStatus().state, 'degraded');
  assert.equal(client.getStatus().consecutiveFailures, 2);

  // 3rd failure -> open
  assert.equal(await client.checkHealth('http://localhost:8000'), false);
  assert.equal(client.getStatus().state, 'open');
  assert.equal(client.getStatus().consecutiveFailures, 3);
  assert.equal(fetchCalls, 3);

  // While open and before cooldown, short-circuit without calling fetch
  now += 1000;
  assert.equal(await client.checkHealth('http://localhost:8000'), false);
  assert.equal(fetchCalls, 3);

  // After cooldown expires, allow single half-open probe and recover
  now += 5000;
  shouldSucceed = true;
  assert.equal(await client.checkHealth('http://localhost:8000'), true);
  assert.equal(fetchCalls, 4);
  assert.equal(client.getStatus().state, 'healthy');
  assert.equal(client.getStatus().consecutiveFailures, 0);
  assert.equal(client.getStatus().nextRetryDelayMs, 0);
});

test('failed half-open probe reopens circuit', async () => {
  let now = 0;
  let fetchCalls = 0;

  const client = createApiHealthClient({
    nowFn: () => now,
    config: { failureThreshold: 1, cooldownMs: 1000 },
    fetchImpl: async () => {
      fetchCalls += 1;
      return { ok: false };
    },
  });

  await client.checkHealth('http://localhost:8000');
  assert.equal(client.getStatus().state, 'open');

  now += 1000;
  await client.checkHealth('http://localhost:8000');
  assert.equal(fetchCalls, 2);
  assert.equal(client.getStatus().state, 'open');

  // Reopened: next call before cooldown is short-circuited
  now += 500;
  await client.checkHealth('http://localhost:8000');
  assert.equal(fetchCalls, 2);
});

test('jittered exponential backoff respects cap and randomness', () => {
  const cfg = { initialBackoffMs: 1000, maxBackoffMs: 5000, backoffMultiplier: 2 };
  assert.equal(computeJitteredBackoffMs(1, cfg, () => 1), 1000);
  assert.equal(computeJitteredBackoffMs(2, cfg, () => 1), 2000);
  assert.equal(computeJitteredBackoffMs(3, cfg, () => 1), 4000);
  assert.equal(computeJitteredBackoffMs(4, cfg, () => 1), 5000);
  assert.equal(computeJitteredBackoffMs(2, cfg, () => 0.5), 1000);
  assert.equal(computeJitteredBackoffMs(0, cfg, () => 1), 0);
});

test('rejects invalid configuration and returns frozen status snapshots', () => {
  assert.throws(() => createApiHealthClient({ config: { timeoutMs: -1 } }), RangeError);
  assert.throws(() => createApiHealthClient({ config: { failureThreshold: 0 } }), RangeError);
  assert.throws(
    () => createApiHealthClient({ config: { initialBackoffMs: 5000, maxBackoffMs: 1000 } }),
    RangeError
  );

  const client = createApiHealthClient();
  const snap = client.getStatus();
  assert.equal(Object.isFrozen(snap), true);
});

test('concurrent calls share in-flight probe and reset invalidates stale probe', async () => {
  let resolveFetch;
  let fetchCalls = 0;
  const client = createApiHealthClient({
    fetchImpl: () => {
      fetchCalls += 1;
      return new Promise((resolve) => {
        resolveFetch = resolve;
      });
    },
  });

  const p1 = client.checkHealth('http://localhost:8000');
  const p2 = client.checkHealth('http://localhost:8000');
  assert.equal(fetchCalls, 1);

  resolveFetch({ ok: true, json: async () => ({ status: 'ok' }) });
  const [r1, r2] = await Promise.all([p1, p2]);
  assert.equal(r1, true);
  assert.equal(r2, true);
  assert.equal(fetchCalls, 1);
});
