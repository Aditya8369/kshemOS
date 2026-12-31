import assert from 'node:assert/strict';
import test from 'node:test';

import {
  ApiRequestAbortedError,
  ApiRequestTimeoutError,
  fetchWithTimeout,
  isRequestInterruption,
} from './apiRequest.js';

async function withFetch(fetchImplementation, callback) {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = fetchImplementation;
  try {
    return await callback();
  } finally {
    globalThis.fetch = originalFetch;
  }
}

test('fetchWithTimeout forwards request options and returns successful responses', async () => {
  const response = { ok: true };

  await withFetch(async (_url, options) => {
    assert.equal(options.method, 'POST');
    assert.deepEqual(options.headers, { Authorization: 'Bearer token' });
    assert.equal(options.timeoutMs, undefined);
    assert.ok(options.signal instanceof AbortSignal);
    return response;
  }, async () => {
    assert.equal(
      await fetchWithTimeout('/api/resource', {
        method: 'POST',
        headers: { Authorization: 'Bearer token' },
        timeoutMs: 100,
      }),
      response
    );
  });
});

test('fetchWithTimeout propagates caller cancellation as an AbortError', async () => {
  const controller = new AbortController();
  let startFetch;
  const fetchStarted = new Promise((resolve) => {
    startFetch = resolve;
  });

  await withFetch(
    (_url, { signal }) =>
      new Promise((_, reject) => {
        startFetch();
        if (signal.aborted) {
          reject(signal.reason);
        } else {
          signal.addEventListener('abort', () => reject(signal.reason), {
            once: true,
          });
        }
      }),
    async () => {
      const request = fetchWithTimeout('/api/resource', {
        signal: controller.signal,
      });
      await fetchStarted;
      controller.abort('user cancelled');

      await assert.rejects(request, (error) => {
        assert.ok(error instanceof ApiRequestAbortedError);
        assert.equal(error.name, 'AbortError');
        assert.equal(error.cause, 'user cancelled');
        assert.equal(isRequestInterruption(error), true);
        return true;
      });
    }
  );
});

test('fetchWithTimeout reports a distinct error when the timeout expires', async () => {
  await withFetch(
    (_url, { signal }) =>
      new Promise((_, reject) => {
        if (signal.aborted) {
          reject(signal.reason);
        } else {
          signal.addEventListener('abort', () => reject(signal.reason), {
            once: true,
          });
        }
      }),
    async () => {
      await assert.rejects(
        fetchWithTimeout('/api/resource', { timeoutMs: 5 }),
        (error) => {
          assert.ok(error instanceof ApiRequestTimeoutError);
          assert.equal(error.name, 'TimeoutError');
          assert.equal(error.code, 'API_REQUEST_TIMEOUT');
          assert.equal(isRequestInterruption(error), true);
          return true;
        }
      );
    }
  );
});
